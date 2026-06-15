# pip install streamlit streamlit-autorefresh requests pyvis pandas

"""
dashboard.py  —  MuleNet live fraud-intelligence dashboard
"""

import os
import tempfile

import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network
from streamlit_autorefresh import st_autorefresh

# ---------------------------------------------------------------------------
# Page config  (must be first Streamlit call)
# ---------------------------------------------------------------------------
API_BASE = "http://localhost:8000"

st.set_page_config(layout="wide", page_title="MuleNet", page_icon="🕸️")

st.markdown(
    """
    <style>
    [data-testid="stAppViewContainer"] { background:#0b0f1a; }
    [data-testid="stHeader"]           { background:transparent; }
    #MainMenu, footer                  { visibility:hidden; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Auto-refresh
# ---------------------------------------------------------------------------
st_autorefresh(interval=5000, key="main_refresh")

# ---------------------------------------------------------------------------
# Banner
# ---------------------------------------------------------------------------
st.markdown(
    """<div style="display:flex;align-items:baseline;gap:12px;
                   padding:12px 0 10px;border-bottom:1px solid #1e2d45;
                   margin-bottom:18px;">
        <span style="font-size:1.55rem;font-weight:700;color:#38bdf8;
                     letter-spacing:.07em;">🕸️ MuleNet</span>
        <span style="font-size:.7rem;color:#64748b;letter-spacing:.14em;
                     text-transform:uppercase;">
            Fraud Intelligence Platform &nbsp;·&nbsp; Live
        </span>
       </div>""",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def api_get(path):
    try:
        r = requests.get(f"{API_BASE}{path}", timeout=4)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None

def api_post(path):
    try:
        r = requests.post(f"{API_BASE}{path}", timeout=4)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None

# ---------------------------------------------------------------------------
# ① Metrics  — fetch /health only (fast, always first)
# ---------------------------------------------------------------------------
health = api_get("/health")

c1, c2, c3 = st.columns(3)
with c1:
    st.metric("🖥️ Accounts Monitored",
              f"{health['node_count']:,}" if health else "—")
with c2:
    st.metric("🔗 Transaction Edges",
              f"{health['edge_count']:,}" if health else "—")
with c3:
    # alerts count filled in below after fetch
    alerts_placeholder = st.empty()

st.divider()

# ---------------------------------------------------------------------------
# ② Fetch remaining data  (after metrics already painted)
# ---------------------------------------------------------------------------
alerts   = api_get("/alerts/recent") or []
snapshot = api_get("/graph/snapshot")
txns     = api_get("/transactions/recent") or []

# fill in alert count metric now that we have it
alerts_placeholder.metric("🚨 Alerts Fired Today", len(alerts))

# Flagged count banner  (below divider so page isn't blocked)
if snapshot:
    flagged = sum(1 for n in snapshot["nodes"] if n.get("flagged"))
    st.caption(f"🚩 **{flagged}** flagged mule accounts in current snapshot  "
               f"({len(snapshot['nodes'])} nodes shown, "
               f"{len(snapshot['edges'])} edges)")

# ---------------------------------------------------------------------------
# ③ Two-column body
# ---------------------------------------------------------------------------
left, right = st.columns([3, 2])

# ── LEFT ─────────────────────────────────────────────────────────────────
with left:

    # Graph
    st.subheader("🕸️ Live Transaction Graph")

    if not snapshot:
        st.warning("⚠️ Backend offline — retrying…")
    elif not snapshot.get("nodes"):
        st.info("Graph is empty — transactions will appear shortly.")
    else:
        nodes = snapshot["nodes"]
        edges = snapshot["edges"]

        with st.spinner(f"Rendering {len(nodes)} nodes …"):
            net = Network(
                height="540px", width="100%",
                bgcolor="#0d1117", font_color="white",
                directed=True,
            )
            net.set_options("""{
              "physics":{"enabled":true,"stabilization":{"iterations":60}},
              "interaction":{"hover":true},
              "edges":{"smooth":{"type":"continuous"}}
            }""")

            for node in nodes:
                risk  = float(node.get("risk_score", 0.0))
                color = "#ef4444" if risk > 0.8 else ("#f97316" if risk >= 0.5 else "#4682b4")
                net.add_node(
                    node["id"],
                    label=str(node["id"]),
                    color=color,
                    size=risk * 30 + 10,
                    title=(f"<b>{node['id']}</b><br>"
                           f"Risk: {risk:.3f}<br>"
                           f"Flagged: {node.get('flagged',False)}<br>"
                           f"Type: {node.get('account_type','N/A')}"),
                )

            for edge in edges:
                amt = edge.get("amount", "")
                tip = f"${amt:,.2f}" if isinstance(amt, (int, float)) else ""
                net.add_edge(edge["src"], edge["dst"],
                             title=tip, arrows="to", color="#334155")

            with tempfile.NamedTemporaryFile(
                suffix=".html", delete=False, mode="w", encoding="utf-8"
            ) as tmp:
                net.save_graph(tmp.name)
                tmp_path = tmp.name

            html = open(tmp_path, encoding="utf-8").read()
            components.html(html, height=560, scrolling=False)
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    # Transactions table
    st.divider()
    st.subheader("⚡ Recent Transactions")

    if not txns:
        st.caption("No transactions yet.")
    else:
        df = pd.DataFrame(txns)[["src", "dst", "amount", "timestamp"]]
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")

        def hi(row):
            if pd.notna(row["amount"]) and row["amount"] > 100_000:
                return ["background-color:#3b1212;color:#fca5a5"] * 4
            return [""] * 4

        st.dataframe(
            df.style.apply(hi, axis=1).format({"amount": "${:,.2f}"}),
            use_container_width=True,
            hide_index=True,
        )

# ── RIGHT ─────────────────────────────────────────────────────────────────
with right:

    # Alert feed
    st.subheader("🚨 Live Alert Feed")

    COLORS = {
        "mule_account":        "#f87171",
        "suspicious_transfer": "#fb923c",
        "smishing_linked":     "#facc15",
    }
    LABELS = {
        "mule_account":        "🔴 Mule Account",
        "suspicious_transfer": "🟠 Suspicious Transfer",
        "smishing_linked":     "🟡 Smishing Linked",
    }

    if not alerts:
        st.caption("No alerts yet — check back in a few seconds.")
    else:
        for item in reversed(alerts[-10:]):
            a      = item.get("alert", {})
            nb     = item.get("expanded_neighbors", [])
            atype  = a.get("type", "unknown")
            ts     = a.get("timestamp", "")[:19].replace("T", " ")
            border = COLORS.get(atype, "#64748b")
            label  = LABELS.get(atype, atype)
            st.markdown(
                f"""<div style="border-left:4px solid {border};
                                background:#111827;border-radius:6px;
                                padding:10px 14px;margin-bottom:8px;">
                      <div style="font-weight:700;font-size:.82rem;
                                  color:#e2e8f0;">{label}</div>
                      <div style="font-size:.74rem;color:#94a3b8;margin-top:4px;">
                        Account: <b style="color:#e2e8f0;">{a.get('account_id','—')}</b><br>
                        {ts} &nbsp;·&nbsp; {len(nb)} neighbours expanded
                      </div>
                    </div>""",
                unsafe_allow_html=True,
            )

    st.divider()

    # Investigation panel
    st.subheader("🔍 Account Investigation")

    acct_input = st.text_input("Account ID", placeholder="e.g. ACC_00001")

    if st.button("Investigate", use_container_width=True):
        st.session_state["inv_id"] = acct_input.strip()

    inv_id = st.session_state.get("inv_id", "")

    if inv_id:
        rd = api_get(f"/accounts/{inv_id}/risk")
        if rd is None:
            st.warning("⚠️ Backend offline — retrying…")
        elif "detail" in rd:
            st.error(f"Account **{inv_id}** not found in graph.")
        else:
            risk_score = float(rd.get("risk_score", 0.0))
            flagged    = rd.get("flagged", False)
            comm_size  = rd.get("community_size", 0)
            two_hop    = rd.get("two_hop_count", 0)

            ma, mb = st.columns(2)
            with ma:
                st.metric("Risk Score",      f"{risk_score:.3f}")
                st.metric("Community Size",  comm_size)
            with mb:
                st.metric("Flagged",         "Yes 🚩" if flagged else "No ✓")
                st.metric("2-Hop Neighbours", two_hop)

            threshold = st.slider("Block threshold", 0.0, 1.0, 0.8, 0.01)

            if risk_score >= threshold:
                st.warning(
                    f"⚠️ Risk **{risk_score:.3f}** ≥ threshold **{threshold:.2f}**"
                )
                if st.button("🚫 Block Account", type="primary",
                             use_container_width=True):
                    res = api_post(f"/accounts/{inv_id}/block")
                    if res is None:
                        st.warning("⚠️ Backend offline — retrying…")
                    else:
                        aff = res.get("affected_neighbors", [])
                        st.success(
                            f"✅ **{inv_id}** blocked — "
                            f"{len(aff)} neighbour score(s) zeroed."
                        )
                        if aff:
                            with st.expander("Affected neighbours"):
                                st.write(aff)