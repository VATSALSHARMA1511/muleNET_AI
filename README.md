# MuleNet AI — Real-Time Mule Account Hunter using Graph + Cyber Alert Fusion

## Overview

MuleNet AI is a real-time fraud intelligence and mule account detection platform designed to identify suspicious banking networks using graph analytics, synthetic cyber-alert fusion, and live transaction monitoring.

The system simulates how financial institutions and regulatory agencies can collaboratively detect and prevent fraudulent fund circulation across interconnected mule accounts.

Unlike traditional account-level fraud systems, MuleNet models the banking ecosystem as a dynamic transaction graph, enabling detection of hidden mule rings, suspicious transaction communities, and rapid money movement patterns.

---

# Problem Statement

Cyber fraud networks often distribute stolen money through multiple mule accounts across banks within minutes.

Traditional systems struggle because:

* Fraud detection is usually account-centric instead of network-centric
* Cross-bank transaction intelligence is fragmented
* Regulatory cyber alerts are underutilized in real time
* Fraudulent proceeds circulate rapidly before intervention

MuleNet addresses these challenges using:

* Real-time graph intelligence
* CERT-In style alert fusion
* Risk propagation across transaction networks
* Live fraud visualization and preventive simulation

---

# Core Features

## Real-Time Transaction Graph

* Directed transaction graph using NetworkX
* Dynamic edge creation from live synthetic streams
* Cross-bank simulation using account metadata

## Mule Account Detection

* Risk-scored flagged accounts
* Community detection using Louvain clustering
* Detection of suspicious account clusters

## Alert Fusion Engine

* Simulated CERT-In cyber alerts
* Automatic graph expansion via 2-hop neighbor analysis
* Real-time risk propagation through connected accounts

## Live Dashboard

* Interactive PyVis transaction graph
* Live transaction feed
* Live alert stream
* Account investigation panel
* Simulated account blocking workflow

## Fraud Prevention Simulation

* Risk escalation engine
* Preventive block action simulation
* Visualization of prevented fund circulation

---

# Tech Stack

| Layer                | Technologies              |
| -------------------- | ------------------------- |
| Backend API          | FastAPI                   |
| Graph Engine         | NetworkX                  |
| Graph Visualization  | PyVis                     |
| Dashboard            | Streamlit                 |
| Data Processing      | Pandas                    |
| Community Detection  | python-louvain            |
| Synthetic Data       | Faker + Custom Generators |
| Real-Time Simulation | threading + asyncio       |

---

# System Architecture

```text
               ┌────────────────────┐
               │ CERT-In Alerts     │
               └─────────┬──────────┘
                         │
                         ▼
               ┌────────────────────┐
               │ Alert Fusion Engine│
               └─────────┬──────────┘
                         │
                         ▼
┌──────────────┐   ┌────────────────────┐   ┌──────────────┐
│ Transactions │──▶│ Graph Engine       │──▶│ Risk Engine  │
└──────────────┘   │ (NetworkX DiGraph) │   └──────────────┘
                   └─────────┬──────────┘
                             │
                             ▼
                   ┌────────────────────┐
                   │ Streamlit Dashboard│
                   └────────────────────┘
```

---

# Risk Propagation Logic

| Hop Distance    | Risk Applied |
| --------------- | ------------ |
| Alerted Account | 1.0          |
| 1-Hop Neighbor  | 0.4 × base   |
| 2-Hop Neighbor  | 0.16 × base  |

Additional heuristic boosts:

* High transaction velocity
* Rapid inbound → outbound transfers
* Circular transaction patterns
* Small-value test transactions

---

# API Endpoints

## Health Check

```http
GET /health
```

## Graph Snapshot

```http
GET /graph/snapshot
```

## Account Investigation

```http
GET /accounts/{account_id}/risk
```

## Block Account

```http
POST /accounts/{account_id}/block
```

## Recent Transactions

```http
GET /transactions/recent
```

## Recent Alerts

```http
GET /alerts/recent
```

---

# Project Structure

```text
muleNET_AI/
│
├── backend.py
├── dashboard.py
├── graph_engine.py
├── synthetic_stream.py
├── mule_candidates.json
├── risk_scores.csv
├── requirements.txt
├── README.md
└── assets/
```

---

# Installation

## Clone Repository

```bash
git clone https://github.com/VATSALSHARMA1511/muleNET_AI.git
cd muleNET_AI
```

## Install Dependencies

```bash
pip install -r requirements.txt
```

---

# Running the Project

## Step 1 — Start Backend

```bash
python backend.py
```

Backend starts at:

```text
http://localhost:8000
```

---

## Step 2 — Launch Dashboard

```bash
streamlit run dashboard.py
```

Dashboard opens in browser automatically.

---

# Demo Workflow

1. Synthetic transactions stream into the graph
2. CERT-In style alert is generated
3. Suspicious account gets highlighted
4. Risk propagates through connected nodes
5. Mule communities become visible
6. Dashboard visualizes the fraud network
7. High-risk accounts can be blocked
8. Prevented circulation is logged

---

# Why MuleNet Matters

MuleNet demonstrates how graph intelligence and real-time cyber alert fusion can help financial institutions:

* Detect coordinated fraud rings
* Track suspicious money movement
* Prevent circulation of fraudulent proceeds
* Improve fraud response speed
* Visualize hidden financial crime networks

---

# Future Scope

* Kafka + Flink real-time streaming
* Federated inter-bank fraud intelligence
* Graph Neural Networks (GCN / GraphSAGE)
* Real CERT-In integration
* Automated Suspicious Transaction Reports (STRs)
* Production-grade fraud scoring pipelines

---

# Team

Built during a hackathon focused on financial fraud detection, graph intelligence, and cyber-security analytics.

---

# License

MIT License
