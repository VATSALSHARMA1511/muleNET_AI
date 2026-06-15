"""
synthetic_stream.py
-------------------
Background transaction generator for MuleNet.

Exposes:
    start_synthetic_stream(G, mule_ids, interval_seconds=2) -> threading.Thread
    get_recent_transactions(n=20) -> list[dict]
"""

from __future__ import annotations

import random
import string
import threading
from collections import deque
from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import networkx as nx

from graph_engine import add_transaction

# ---------------------------------------------------------------------------
# Internal state  (module-level, protected by a lock)
# ---------------------------------------------------------------------------

_lock = threading.Lock()
_recent_transactions: deque[dict] = deque(maxlen=1000)  # rolling buffer


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def get_recent_transactions(n: int = 20) -> list[dict]:
    """
    Return the last *n* transactions as a list of dicts.

    Keys: src, dst, amount, timestamp.
    Thread-safe.
    """
    with _lock:
        items = list(_recent_transactions)
    return items[-n:]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _random_non_mule_id() -> str:
    """Generate a plausible synthetic account ID like 'ACC_A3F7K'."""
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=5))
    return f"ACC_{suffix}"


def _generate_transaction(
    G: "nx.DiGraph",
    mule_ids: list[str],
) -> dict:
    """
    Build and record one synthetic transaction.

    src / dst selection:
        70 % chance  → chosen from mule_ids
        30 % chance  → random non-mule account string
    """
    def pick_account() -> str:
        if random.random() < 0.70 and mule_ids:
            return random.choice(mule_ids)
        return _random_non_mule_id()

    src = pick_account()
    dst = pick_account()
    # Avoid self-loops but don't block — just re-roll dst once if equal
    if dst == src:
        dst = pick_account()

    amount = round(random.uniform(1_000.0, 500_000.0), 2)
    timestamp = datetime.now(timezone.utc).isoformat()

    add_transaction(G, src, dst, amount, timestamp)

    tx = {"src": src, "dst": dst, "amount": amount, "timestamp": timestamp}
    with _lock:
        _recent_transactions.append(tx)

    return tx


def _stream_worker(
    G: "nx.DiGraph",
    mule_ids: list[str],
    interval_seconds: float,
    stop_event: threading.Event,
) -> None:
    """Background worker — runs until stop_event is set."""
    while not stop_event.wait(timeout=interval_seconds):
        _generate_transaction(G, mule_ids)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def start_synthetic_stream(
    G: "nx.DiGraph",
    mule_ids: list[str],
    interval_seconds: float = 2.0,
) -> threading.Thread:
    """
    Start a daemon thread that injects a synthetic transaction into *G*
    every *interval_seconds* seconds.

    Parameters
    ----------
    G:
        The live NetworkX DiGraph to mutate.
    mule_ids:
        List of known mule account IDs.  At least one is required for the
        70 % mule-preference logic to have any effect.
    interval_seconds:
        Pause between transactions (default 2 s).

    Returns
    -------
    threading.Thread  (already started, daemon=True).
    The caller can hold onto it but does not need to join it — it will die
    when the main program exits.
    """
    if not mule_ids:
        raise ValueError(
            "mule_ids must contain at least one account ID so the stream "
            "can target mule accounts with 70 % probability."
        )

    stop_event = threading.Event()

    thread = threading.Thread(
        target=_stream_worker,
        args=(G, list(mule_ids), interval_seconds, stop_event),
        daemon=True,
        name="MuleNet-SyntheticStream",
    )
    thread.start()
    return thread


# ---------------------------------------------------------------------------
# Quick smoke-test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import time
    import networkx as nx

    print("Smoke-testing synthetic stream (5 seconds) …")
    G_test: nx.DiGraph = nx.DiGraph()
    fake_mules = ["MULE_001", "MULE_002", "MULE_003"]
    for m in fake_mules:
        G_test.add_node(m, risk_score=0.9, flagged=True)

    t = start_synthetic_stream(G_test, mule_ids=fake_mules, interval_seconds=0.5)

    time.sleep(5)
    recent = get_recent_transactions(n=10)
    print(f"Generated {len(_recent_transactions)} transactions total.")
    print("Last 10:")
    for tx in recent:
        print(f"  {tx['src']} → {tx['dst']}  ${tx['amount']:>12,.2f}  {tx['timestamp']}")
    print(f"Graph now has {G_test.number_of_nodes()} nodes, {G_test.number_of_edges()} edges.")