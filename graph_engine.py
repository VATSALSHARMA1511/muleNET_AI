"""
graph_engine.py
---------------
Core graph engine for MuleNet — a fraud intelligence platform.

Exposes:
    build_graph(mule_json_path, risk_csv_path) -> nx.DiGraph
    add_transaction(G, src, dst, amount, timestamp) -> None
    two_hop_neighbors(G, account_id) -> list[str]
    propagate_risk(G, account_id, base_score, hop_decay=0.4) -> dict[str, float]
    get_community(G, account_id) -> list[str]
    graph_to_pyvis(G) -> pyvis.network.Network
"""

from __future__ import annotations

import json
from collections import deque
from typing import Any

import community as community_louvain  # python-louvain
import networkx as nx
import pandas as pd
from pyvis.network import Network


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------

def build_graph(mule_json_path: str, risk_csv_path: str) -> nx.DiGraph:
    """
    Build a directed graph from mule candidates and risk scores.

    Parameters
    ----------
    mule_json_path:
        Path to mule_candidates.json — list of {account_id, risk_score}.
    risk_csv_path:
        Path to risk_scores.csv — columns: account_id, risk_score,
        anomaly_flag, account_type, occupation, gender, segment, age.

    Returns
    -------
    nx.DiGraph with node attributes populated from both sources.
    """
    G: nx.DiGraph = nx.DiGraph()

    # --- Step 1: load mule candidates (flagged nodes) ---
    with open(mule_json_path, "r", encoding="utf-8") as fh:
        mule_candidates: list[dict] = json.load(fh)

    for entry in mule_candidates:
        acct = str(entry["account_id"])
        G.add_node(acct, risk_score=float(entry["risk_score"]), flagged=True)

    # --- Step 2: load risk_scores.csv (all accounts) ---
    df = pd.read_csv(risk_csv_path, dtype={"account_id": str})

    for _, row in df.iterrows():
        acct = str(row["account_id"])
        attrs: dict[str, Any] = {
            "risk_score": float(row["risk_score"]),
            "anomaly_flag": row.get("anomaly_flag"),
            "account_type": row.get("account_type"),
            "occupation": row.get("occupation"),
            "gender": row.get("gender"),
            "segment": row.get("segment"),
            "age": row.get("age"),
        }
        if G.has_node(acct):
            # Keep flagged=True for mule candidates; update remaining attrs
            existing = G.nodes[acct]
            attrs["flagged"] = existing.get("flagged", False)
            # Prefer the mule-candidate risk_score when already set
            attrs["risk_score"] = existing.get("risk_score", attrs["risk_score"])
        else:
            attrs["flagged"] = False

        G.add_node(acct, **attrs)

    return G


# ---------------------------------------------------------------------------
# Transaction management
# ---------------------------------------------------------------------------

def add_transaction(
    G: nx.DiGraph,
    src: str,
    dst: str,
    amount: float,
    timestamp: str,
) -> None:
    """
    Add a directed edge from *src* to *dst* with the given amount and
    timestamp.  Missing nodes are created with flagged=False, risk_score=0.0.
    """
    for node in (src, dst):
        if not G.has_node(node):
            G.add_node(node, flagged=False, risk_score=0.0)

    G.add_edge(src, dst, amount=amount, timestamp=timestamp)


# ---------------------------------------------------------------------------
# Neighbourhood queries
# ---------------------------------------------------------------------------

def two_hop_neighbors(G: nx.DiGraph, account_id: str) -> list[str]:
    """
    Return all nodes reachable within 2 hops from *account_id*, considering
    both outgoing and incoming edges.  The source node itself is excluded.

    Raises
    ------
    ValueError if *account_id* is not present in G.
    """
    if account_id not in G:
        raise ValueError(
            f"Account '{account_id}' not found in graph. "
            "Ensure the node exists before querying neighbours."
        )

    visited: set[str] = set()
    # BFS up to depth 2 over the undirected view
    queue: deque[tuple[str, int]] = deque([(account_id, 0)])
    seen: set[str] = {account_id}

    undirected = G.to_undirected(as_view=True)

    while queue:
        node, depth = queue.popleft()
        if depth >= 2:
            continue
        for neighbour in undirected.neighbors(node):
            if neighbour not in seen:
                seen.add(neighbour)
                visited.add(neighbour)
                queue.append((neighbour, depth + 1))

    return list(visited)


# ---------------------------------------------------------------------------
# Risk propagation
# ---------------------------------------------------------------------------

def propagate_risk(
    G: nx.DiGraph,
    account_id: str,
    base_score: float,
    hop_decay: float = 0.4,
) -> dict[str, float]:
    """
    Propagate risk from *account_id* outwards.

    - 1-hop neighbours receive ``base_score * hop_decay``.
    - 2-hop neighbours receive ``base_score * hop_decay ** 2``.

    Node attribute ``risk_score`` is updated in-place for all affected nodes.

    Raises
    ------
    ValueError if *account_id* is not present in G.

    Returns
    -------
    dict mapping account_id → new_risk_score for every affected node.
    """
    if account_id not in G:
        raise ValueError(
            f"Account '{account_id}' not found in graph. "
            "Cannot propagate risk from a non-existent node."
        )

    undirected = G.to_undirected(as_view=True)
    affected: dict[str, float] = {}

    # BFS up to depth 2
    queue: deque[tuple[str, int]] = deque([(account_id, 0)])
    seen: set[str] = {account_id}

    while queue:
        node, depth = queue.popleft()
        if depth >= 2:
            continue
        for neighbour in undirected.neighbors(node):
            if neighbour not in seen:
                seen.add(neighbour)
                hop = depth + 1
                new_score = base_score * (hop_decay ** hop)
                # Take the max so we don't lower an already-higher score
                current = G.nodes[neighbour].get("risk_score", 0.0)
                final_score = max(current, new_score)
                G.nodes[neighbour]["risk_score"] = final_score
                affected[neighbour] = final_score
                queue.append((neighbour, hop))

    return affected


# ---------------------------------------------------------------------------
# Community detection
# ---------------------------------------------------------------------------

def get_community(G: nx.DiGraph, account_id: str) -> list[str]:
    """
    Detect communities on the undirected version of *G* using the Louvain
    method and return all node IDs that share a community with *account_id*.

    Raises
    ------
    ValueError if *account_id* is not present in G.
    """
    if account_id not in G:
        raise ValueError(
            f"Account '{account_id}' not found in graph. "
            "Cannot determine community for a non-existent node."
        )

    undirected: nx.Graph = G.to_undirected()
    partition: dict[str, int] = community_louvain.best_partition(undirected)
    target_community: int = partition[account_id]

    return [
        node for node, comm_id in partition.items()
        if comm_id == target_community
    ]


# ---------------------------------------------------------------------------
# Pyvis visualisation
# ---------------------------------------------------------------------------

def graph_to_pyvis(G: nx.DiGraph) -> Network:
    """
    Convert *G* to a Pyvis Network ready for dashboard rendering.

    Node colour encodes risk:
        risk_score > 0.8  → red
        0.5 – 0.8         → orange
        < 0.5             → steelblue

    Node size = risk_score * 30 + 10.

    Returns
    -------
    pyvis.network.Network  (``show()`` is NOT called — caller decides output).
    """
    net = Network(
        height="750px",
        width="100%",
        bgcolor="#0d1117",
        font_color="white",
        directed=True,
    )

    for node_id, attrs in G.nodes(data=True):
        risk: float = float(attrs.get("risk_score", 0.0))

        if risk > 0.8:
            colour = "red"
        elif risk >= 0.5:
            colour = "orange"
        else:
            colour = "steelblue"

        size: float = risk * 30 + 10

        label = str(node_id)
        title = (
            f"ID: {node_id}<br>"
            f"Risk: {risk:.3f}<br>"
            f"Flagged: {attrs.get('flagged', False)}<br>"
            f"Type: {attrs.get('account_type', 'N/A')}"
        )

        net.add_node(
            node_id,
            label=label,
            color=colour,
            size=size,
            title=title,
        )

    for src, dst, edge_attrs in G.edges(data=True):
        amount = edge_attrs.get("amount", "")
        timestamp = edge_attrs.get("timestamp", "")
        title = f"Amount: {amount}<br>Time: {timestamp}"
        net.add_edge(src, dst, title=title, arrows="to")

    return net


# ---------------------------------------------------------------------------
# CLI demo
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys

    mule_json = "mule_candidates.json"
    risk_csv = "risk_scores.csv"

    print(f"Loading graph from '{mule_json}' and '{risk_csv}' …")
    G = build_graph(mule_json, risk_csv)

    print(f"  Nodes : {G.number_of_nodes()}")
    print(f"  Edges : {G.number_of_edges()}")

    # Find the highest-risk flagged account
    flagged_nodes = [
        (n, d["risk_score"])
        for n, d in G.nodes(data=True)
        if d.get("flagged") and "risk_score" in d
    ]

    if not flagged_nodes:
        print("No flagged mule accounts found — cannot demonstrate propagation.")
        sys.exit(0)

    top_account, top_score = max(flagged_nodes, key=lambda x: x[1])
    print(f"\nTop-risk mule account : {top_account}  (score={top_score:.4f})")
    print(f"Running propagate_risk(base_score={top_score:.4f}, hop_decay=0.4) …")

    affected = propagate_risk(G, top_account, base_score=top_score, hop_decay=0.4)

    top5 = sorted(affected.items(), key=lambda x: x[1], reverse=True)[:5]
    print("\nTop 5 affected neighbours by propagated risk score:")
    for rank, (acct, score) in enumerate(top5, start=1):
        print(f"  {rank}. {acct}  →  {score:.4f}")