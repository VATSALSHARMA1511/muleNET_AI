"""
backend.py
----------
FastAPI backend for MuleNet — fraud intelligence platform.

Startup sequence (lifespan):
    1. build_graph from data files → module-level G
    2. extract mule_ids from mule_candidates.json
    3. start_synthetic_stream(G, mule_ids, interval_seconds=2)
    4. launch alert_fusion_loop() as a background asyncio task
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import uuid
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from random import choice
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from graph_engine import (
    build_graph,
    get_community,
    propagate_risk,
    two_hop_neighbors,
)
from synthetic_stream import get_recent_transactions, start_synthetic_stream

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
)
log = logging.getLogger("mulenet.backend")

# ---------------------------------------------------------------------------
# Module-level shared state
# ---------------------------------------------------------------------------

G = None                            # nx.DiGraph — set during lifespan startup
mule_ids: list[str] = []
graph_lock = threading.Lock()       # serialises all G mutations
alert_store: deque[dict] = deque(maxlen=100)

ALERT_TYPES = ["mule_account", "suspicious_transfer", "smishing_linked"]

# ---------------------------------------------------------------------------
# Alert fusion background task
# ---------------------------------------------------------------------------

async def alert_fusion_loop() -> None:
    """
    Every 8 s, synthesise a CERT-In alert, expand its neighbours, and
    propagate risk.  Silently skips alerts whose account_id is absent from G.
    """
    while True:
        await asyncio.sleep(8)

        if not mule_ids:
            continue

        alert: dict[str, Any] = {
            "alert_id": str(uuid.uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "type": choice(ALERT_TYPES),
            "account_id": choice(mule_ids),
        }

        acct = alert["account_id"]

        try:
            # two_hop_neighbors is read-only — no lock needed
            neighbours = two_hop_neighbors(G, acct)

            with graph_lock:
                propagate_risk(G, acct, base_score=0.95, hop_decay=0.4)

            alert_store.append({"alert": alert, "expanded_neighbors": neighbours})
            log.info(
                "Alert %s | type=%s | account=%s | neighbours=%d",
                alert["alert_id"][:8],
                alert["type"],
                acct,
                len(neighbours),
            )

        except ValueError as exc:
            log.warning("Alert fusion skipped — %s", exc)

# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    global G, mule_ids

    log.info("Building graph from data files …")
    G = build_graph("mule_candidates.json", "risk_scores.csv")
    log.info("Graph ready: %d nodes, %d edges", G.number_of_nodes(), G.number_of_edges())

    with open("mule_candidates.json", "r", encoding="utf-8") as fh:
        mule_ids = [str(entry["account_id"]) for entry in json.load(fh)]
    log.info("Mule IDs loaded: %d accounts", len(mule_ids))

    start_synthetic_stream(G, mule_ids, interval_seconds=2)
    log.info("Synthetic transaction stream started (interval=2 s).")

    fusion_task = asyncio.create_task(alert_fusion_loop())
    log.info("Alert fusion loop started (interval=8 s).")

    yield  # application runs

    fusion_task.cancel()
    try:
        await fusion_task
    except asyncio.CancelledError:
        pass
    log.info("Shutdown complete.")

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="MuleNet API",
    description="Fraud intelligence graph backend",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health", tags=["ops"])
def health() -> dict:
    """Liveness check — returns graph size."""
    return {
        "status": "ok",
        "node_count": G.number_of_nodes(),
        "edge_count": G.number_of_edges(),
    }


@app.get("/graph/snapshot", tags=["graph"])
def graph_snapshot() -> dict:
    """
    JSON-serialisable snapshot of the graph.

    Capped at 500 highest-risk nodes and 1 000 edges to keep payload sane.
    """
    MAX_NODES = 500
    MAX_EDGES = 1_000

    # Sort nodes by risk_score descending, cap at MAX_NODES
    all_nodes = [
        {"id": n, **{k: _serialise(v) for k, v in attrs.items()}}
        for n, attrs in G.nodes(data=True)
    ]
    all_nodes.sort(key=lambda x: x.get("risk_score", 0.0), reverse=True)
    top_nodes = all_nodes[:MAX_NODES]
    top_node_ids = {n["id"] for n in top_nodes}

    # Only include edges whose both endpoints are in the top node set
    edges = []
    for src, dst, attrs in G.edges(data=True):
        if len(edges) >= MAX_EDGES:
            break
        if src in top_node_ids and dst in top_node_ids:
            edges.append({
                "src": src,
                "dst": dst,
                "amount": _serialise(attrs.get("amount")),
                "timestamp": _serialise(attrs.get("timestamp")),
            })

    return {"nodes": top_nodes, "edges": edges}


@app.get("/accounts/{account_id}/risk", tags=["accounts"])
def account_risk(account_id: str) -> dict:
    """
    Per-account risk summary.  Returns risk_score, flagged status,
    community size, and two-hop neighbour count.
    """
    if account_id not in G:
        raise HTTPException(status_code=404, detail=f"Account '{account_id}' not found.")

    attrs = G.nodes[account_id]

    community = get_community(G, account_id)
    two_hop = two_hop_neighbors(G, account_id)

    return {
        "account_id": account_id,
        "risk_score": float(attrs.get("risk_score", 0.0)),
        "flagged": bool(attrs.get("flagged", False)),
        "community_size": len(community),
        "two_hop_count": len(two_hop),
    }


@app.post("/accounts/{account_id}/block", tags=["accounts"])
def block_account(account_id: str) -> dict:
    """
    Block an account: set blocked=True, then zero-out inherited risk scores
    of its neighbours via propagate_risk(base_score=0).
    """
    if account_id not in G:
        raise HTTPException(status_code=404, detail=f"Account '{account_id}' not found.")

    with graph_lock:
        G.nodes[account_id]["blocked"] = True
        affected = propagate_risk(G, account_id, base_score=0.0, hop_decay=0.4)

    log.info("Blocked %s — zeroed risk for %d neighbours.", account_id, len(affected))

    return {
        "blocked": account_id,
        "affected_neighbors": list(affected.keys()),
    }


@app.get("/transactions/recent", tags=["transactions"])
def recent_transactions() -> list[dict]:
    """Last 20 transactions from the synthetic stream."""
    return get_recent_transactions(n=20)


@app.get("/alerts/recent", tags=["alerts"])
def recent_alerts() -> list[dict]:
    """Last 20 CERT-In simulated alerts from the fusion engine."""
    items = list(alert_store)
    return items[-20:]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _serialise(value: Any) -> Any:
    """Coerce non-JSON-native types to safe primitives."""
    if isinstance(value, float):
        return value
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if value is None:
        return None
    # numpy scalars, pandas NA, etc.
    try:
        import math
        f = float(value)
        return None if math.isnan(f) else f
    except (TypeError, ValueError):
        pass
    return str(value)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    uvicorn.run(
        "backend:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info",
    )