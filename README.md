# Air-Gapped Predictive Copilot for Secure MPLS Operations

![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Build](https://img.shields.io/badge/build-passing-brightgreen)
![Platform](https://img.shields.io/badge/platform-air--gapped-orange)

> **An autonomous NOC copilot for enterprise SD-WAN/MPLS networks that predicts failures *before* they impact users and explains them in plain language — with zero outbound network dependency.**

Most NOC tooling is reactive: alerts fire after a threshold is crossed and an outage has already begun. This system inverts that model. It watches for *precursor signals* — rising utilisation trends, latency drift, BGP instability patterns, tunnel packet loss — and raises a structured prediction minutes before saturation or failure occurs. All inference runs on local models; the system is designed for air-gapped or classified environments where no traffic may leave the boundary.

---

## Why This Matters

| Reactive NOC (status quo) | Predictive NOC (this system) |
|---|---|
| Alerts on threshold breach | Detects *trend* before threshold |
| Operator investigates after impact | Operator acts with TTI estimate |
| Requires cloud/external AI | Fully offline — air-gap compliant |
| Siloed per-device view | Multi-signal, topology-aware fusion |

---

## Architecture

```mermaid
flowchart LR
    subgraph SIM[Simulated Network]
        TOPO[MPLSTopology\nbr1/2/3-ce01 hub-pe01 dc-p01]
        FI[FaultInjector\n7 fault scenarios]
        TOPO --> FI
    end
    subgraph TEL[Telemetry Pipeline 10-30s tick]
        TS[TelemetrySimulator\nInterface Latency BGP\nTunnel QoS]
        NF[NetFlowGenerator\nper-app flow records]
        SDWAN[SDWANControllerSim\npath quality SLA failover]
    end
    subgraph ML[Predictive Models]
        LSTM[LSTMForecaster\nutil saturation TTI]
        PRO[ProphetForecaster\nlatency drift]
        ISO[AnomalyDetector\nIsolation Forest]
        ENS[EnsembleClassifier\nGBM + RF 8 classes]
        GRAPH[GraphAnomalyDetector\nbetweenness centrality]
        CAUSAL[CausalEngine\nLCA + heuristic rules]
    end
    subgraph RAG[RAG Pipeline]
        KB[KnowledgeBase\nrunbooks incidents topology]
        EMB[EmbeddingModel\nall-MiniLM-L6-v2]
        VDB[ChromaDB HNSW]
        HYB[Hybrid Search RRF]
    end
    subgraph LLM[Local LLM]
        LCP[CopilotEngine\nMistral-7B-Instruct\nQ4_K_M GGUF]
        PB[Playbooks rule-based fallback]
    end
    subgraph API[Backend FastAPI]
        WS[WebSocket /ws/alerts]
        REST[REST /api/...]
    end
    subgraph UI[Operator Interface React]
        DASH[Dashboard]
        COP[Copilot Chat]
        TVIEW[Topology Viewer]
        FSIM[Fault Simulator]
    end
    SIM -->|fault state| TEL
    TEL -->|SQLite time-series| ML
    TEL -->|event bus tick| ML
    ML -->|Prediction objects| RAG
    RAG -->|retrieved context| LLM
    ML -->|prediction dict| LLM
    LLM -->|structured response| API
    API -->|WebSocket broadcast| UI
    API -->|REST JSON| UI
```

**Data flow:** The topology simulator emits telemetry every 10 seconds to SQLite. The predictive engine reads recent windows, runs all models, and returns ranked `Prediction` objects. Each prediction triggers a RAG retrieval query (runbooks + past incidents), which is injected into the Mistral 7B prompt. The structured JSON response is broadcast over WebSocket to the React dashboard.

---

## Key Features

| Feature | Objective |
|---|---|
| Multi-site MPLS/SD-WAN topology with 7 injectable fault scenarios | Obj 1 — Simulate topology and faults |
| LSTM saturation forecasting with trend-gated precursor detection + Prophet latency drift + TTI | Obj 2 — Predict failures before impact |
| Mistral 7B Instruct GGUF + ChromaDB + sentence-transformers, fully offline | Obj 3 — Natural language explanation |
| Structured 8-field copilot output answering: what, why, and what to do | Obj 4 — Answer the three operator questions |
| All models cached locally; NOC_SETUP_MODE=1 for one-time pre-airgap download | Security — Zero outbound dependency |
| Audit log DB, air_gap_verified API field, outbound connections = 0 | Security — Verifiable compliance |

---

## How It Works

### End-to-End Pipeline Walkthrough

**Step 1 — Topology initialised.**
`MPLSTopology` loads from `data/custom_topology.json`. It defines 6 routers across 5 sites, 3 VRFs (VPN-CORP / VPN-VOICE / VPN-MGMT), QoS classes (EF/AF41/AF21/BE), and AES-256-GCM IPSec overlay tunnels.

**Step 2 — Telemetry streams start.**
Three concurrent threads write to SQLite every 10–30 seconds:
- `TelemetrySimulator` — interface utilisation (bps in/out, drops, errors), latency RTT/jitter/loss per link, BGP/OSPF state events, tunnel SA metrics, QoS queue depth.
- `NetFlowGenerator` — per-application flow records (VoIP-SIP, Video-Conference, SAP-ERP, Web-HTTPS, DB-Replication) with DSCP marking.
- `SDWANControllerSim` — per-edge path quality scores, SLA compliance per class, automatic path failover events.

**Step 3 — Fault injected.**
`FaultInjector` calls `FAULT_STATE.inject()`. Every telemetry generator checks `FAULT_STATE` each tick and applies the correct multiplier (congestion buildup factor, latency drift, packet loss rate). Optionally, Docker `tc netem` and FRRouting `vtysh` commands target a Containerlab topology.

**Step 4 — Predictive engine runs.**
`PredictiveEngine.predict_all()` is called every 5 seconds by the background WebSocket broadcaster:
1. 60-min utilisation series per device → `LSTMForecaster` → (confidence, TTI, signals). The trend-gate (`TREND_GATE = 0.0008`) rejects flat-but-high links — only a *rising* slope triggers an alert.
2. 60-min latency series per link → `ProphetForecaster` → upper confidence interval breach + TTI.
3. 300-second snapshot → `GraphAnomalyDetector` → edge betweenness centrality delta.
4. Same snapshot → `AnomalyDetector` (Isolation Forest) → multivariate anomaly score.
5. Same snapshot → `EnsembleFaultClassifier` (GBM + RF averaged) → per-class fault probability for 8 fault types.
6. Tunnel packet loss → `TunnelMonitor`.

Each result is a `Prediction` object with: fault_type, confidence, severity, tti_minutes, contributing_signals, evidence_chain, affected_devices, affected_services, recommended_actions, exact_counts (users via DigitalTwin), correlated_context (config drift score).

**Step 5 — RAG retrieval.**
`RAGPipeline.retrieve_for_fault(fault_type, device_id, signals)` builds a targeted query and runs hybrid search: semantic (ChromaDB HNSW) + lexical (TF-IDF), fused with Reciprocal Rank Fusion. Returns top-4 chunks from runbooks, past incidents, topology summaries, protocol references.

**Step 6 — LLM generates response.**
`CopilotEngine` formats the alert context + RAG chunks into the Mistral instruction template and calls `llama_cpp.Llama()`. The model returns a JSON with 8 fields. If no GGUF is present, `build_rule_based_response()` fills the same schema from `FAULT_PLAYBOOKS`.

**Step 7 — Delivered to operator.**
The response is broadcast over `/ws/alerts` and via `POST /api/copilot/explain`. The React dashboard displays it with urgency badge, evidence chain, blast-radius count, and recommended actions.

---

## Tech Stack

| Component | Tool / Library | Why |
|---|---|---|
| Topology simulation | Python dataclasses + JSON | Lightweight, no network daemon |
| Telemetry simulation | Custom TelemetrySimulator + SQLite | Persistent time-series with ground-truth fault labels |
| NetFlow simulation | NetFlowGenerator (synthetic IPFIX) | Application-layer visibility beyond SNMP |
| SD-WAN controller sim | SDWANControllerSim | Covers controller telemetry stream |
| LSTM forecasting | PyTorch (optional) / linear fallback | Sequence modelling for utilisation saturation |
| Latency forecasting | Facebook Prophet | Seasonal decomposition + confidence intervals |
| Anomaly detection | scikit-learn IsolationForest | Unsupervised multivariate scoring |
| Fault classification | scikit-learn GBM + RandomForest ensemble | Interpretable feature importances |
| Graph analysis | NetworkX DiGraph | Edge betweenness centrality for routing asymmetry |
| Causal engine | Heuristic rules + LCA graph traversal | Root cause attribution with confidence |
| Embedding model | sentence-transformers all-MiniLM-L6-v2 | Cached locally; TF-IDF fallback |
| Vector store | ChromaDB (HNSW cosine) | Persistent, local, no cloud API |
| LLM | Mistral-7B-Instruct Q4_K_M GGUF | ~4.4 GB, CPU-runnable |
| LLM runtime | llama-cpp-python | Native GGUF inference |
| Backend API | FastAPI + uvicorn | Async REST + WebSocket |
| Frontend | React + Vite | 8-page SPA |
| Real fault emulation | Docker + tc netem + vtysh | Optional via Containerlab (Linux) |

---

## Repository Structure

```
isro-noc-copilot/
├── backend/
│   ├── main.py              FastAPI app, REST/WebSocket endpoints, background broadcaster
│   └── database.py          Audit log SQLite (audit.db)
├── simulation/
│   ├── topology.py          MPLSTopology dataclasses, JSON loader
│   ├── telemetry_simulator.py   Interface, latency, BGP, tunnel, QoS (10s)
│   ├── netflow_generator.py     Synthetic IPFIX per-app flow records (30s)
│   ├── sdwan_controller_sim.py  SD-WAN path quality, SLA, failover
│   ├── fault_injector.py    FaultInjector + 7 FaultScenario classes
│   ├── digital_twin.py      NetworkX blast-radius calculator
│   ├── config_manager.py    Config drift: baseline vs. current diff
│   ├── context_broker.py    Unified device context for LLM prompts
│   ├── event_bus.py         In-process pub/sub event bus
│   └── topology.clab.yml    Containerlab topology (optional)
├── models/
│   ├── predictive_engine.py LSTM, Prophet, IsolationForest, Ensemble, GraphDetector
│   ├── causal_engine.py     CausalEngine: LCA graph + heuristic rules
│   ├── security_fusion.py   SecurityFusionEngine (minimal stub)
│   ├── model_trainer.py     Offline training harness
│   └── continuous_learning.py  24-hour background retraining
├── llm/
│   ├── copilot_engine.py    CopilotEngine: llama_cpp + rule-based fallback
│   ├── rag_pipeline.py      EmbeddingModel, LocalVectorStore, KnowledgeBaseLoader
│   ├── playbooks.py         FAULT_PLAYBOOKS: root cause + actions + urgency
│   ├── investigator.py      Autonomous free-form query investigator
│   ├── memory_manager.py    Conversation history (conversations.db)
│   ├── model_downloader.py  One-time GGUF download with resume support
│   └── knowledge_base/
│       ├── runbooks/        BGP, congestion, MPLS-IPSec, QoS, policy drift runbooks
│       ├── incidents/       INC-2026-xxx.json past incident records
│       └── topology/        Topology reference documents
├── telemetry/collector.py   Telemetry collector shim (not live-connected)
├── automation/executor.py   Action executor (playbook automation hooks)
├── frontend/src/
│   ├── pages/               Dashboard, Copilot, Topology, Alerts, FaultSim,
│   │                        Incidents, Logs, ConfigDrift
│   └── App.jsx              Router + nav
├── data/
│   ├── telemetry_db/        metrics.db: all telemetry time-series
│   ├── vector_db/           ChromaDB persistent HNSW index
│   ├── embedding_model/     Cached all-MiniLM-L6-v2
│   ├── llm_model/           GGUF model file (not in repo — downloaded pre-airgap)
│   ├── models_saved/        isolation_forest.pkl, ensemble_classifier.pkl
│   ├── default_topology.json
│   └── custom_topology.json (editable via Topology UI)
├── scripts/
│   └── prepare_llm_training_data.py  Export telemetry as JSONL for fine-tuning
├── cli.py                   CLI: start-server | investigate | twin | config
├── pyproject.toml
└── requirements.txt
```

---

## Setup and Installation

### Prerequisites

- Python 3.9+
- Node.js 18+ (for the frontend)
- 8 GB RAM recommended for LLM mode (4 GB minimum with Phi-3 Mini fallback)
- Optional: Docker + Containerlab for real network emulation (Linux only)

### Step 1 — Clone and create virtual environment

```bash
git clone https://github.com/your-org/isro-noc-copilot.git
cd isro-noc-copilot

python -m venv venv
venv\Scripts\activate   # Windows
# source venv/bin/activate  # Linux/macOS
```

### Step 2 — Install Python dependencies

```bash
pip install -e .
pip install -r requirements.txt

# Optional — PyTorch for LSTM (CPU-only build)
pip install torch --index-url https://download.pytorch.org/whl/cpu

# Optional — Facebook Prophet for latency forecasting
pip install prophet

# Required for LLM inference — needs C++ toolchain on Windows
pip install llama-cpp-python
```

> **Windows note:** `llama-cpp-python` requires Build Tools for Visual Studio. Install from https://visualstudio.microsoft.com/visual-cpp-build-tools/

### Step 3 — Download the LLM model (**network access required — one time only**)

This is the **single step requiring outbound internet access**. All subsequent runs are fully offline.

```bash
python llm/model_downloader.py
```

Downloads Mistral-7B-Instruct-v0.2 Q4_K_M GGUF (~4.37 GB) to `data/llm_model/`. Supports resumable downloads — re-run if interrupted. Once complete, copy `data/llm_model/` into the air-gapped system along with the rest of the repo.

Alternative model: Phi-3 Mini (~2.2 GB, lower RAM) — edit `model_downloader.py` line 150 to `choice = "2"`.

### Step 4 — Cache the embedding model (**network access required — one time only**)

```bash
set NOC_SETUP_MODE=1  && python -c "from llm.rag_pipeline import RAGPipeline; RAGPipeline()"
# Linux: NOC_SETUP_MODE=1 python -c "..."
```

Caches `all-MiniLM-L6-v2` to `data/embedding_model/`. Falls back to TF-IDF automatically if unavailable.

### Step 5 — Install frontend

```bash
cd frontend
npm install
cd ..
```

### Step 6 — Start the system

```bash
# Terminal 1 — Backend
noc-copilot start-server
# or: python cli.py start-server

# Terminal 2 — Frontend dev server
cd frontend
npm run dev
```

Open **http://localhost:5173**

---

## Usage

### Inject a fault scenario

**Via REST API:**
```bash
curl -X POST http://localhost:8000/api/faults/inject \
  -H "Content-Type: application/json" \
  -d "{\"scenario\": \"progressive_congestion\", \"auto_clear_sec\": 300}"
```

| Scenario key | What it simulates |
|---|---|
| `progressive_congestion` | Sigmoid utilisation buildup on br2-ce01→hub-pe01 over 900 s |
| `bgp_route_flap` | BGP KEEPALIVE timeouts on br3-ce01, 5 flaps at 60 s interval |
| `mpls_underlay_failure` | LDP failure hub-pe01→dc-p01, cascading IPSec tunnel degradation |
| `policy_drift` | Incorrect DSCP remarking policy pushed to hub-pe01 |
| `sdwan_controller_cascade` | Corrupted SD-WAN template: 45% hub packet loss + BGP shutdown |
| `latency_drift` | +45 ms RTT drift on br1-ce01 links |
| `dynamic_chaos` | Parameterised AI chaos scenario |

**Via the UI:** Open the **Fault Simulator** page, select a scenario, click Inject.

### Query the copilot

```bash
curl -X POST http://localhost:8000/api/copilot/query \
  -H "Content-Type: application/json" \
  -d "{\"query\": \"Why is Branch-2 experiencing packet loss?\"}"
```

CLI:
```bash
noc-copilot investigate "what will fail in the next 10 minutes?"
noc-copilot twin --impact hub-pe01
noc-copilot config --drift hub-pe01
```

### Sample copilot alert output (live run, rule-based mode)

```json
{
  "device_id": "hub-pe01",
  "fault_type": "PROGRESSIVE_CONGESTION",
  "confidence": 0.666,
  "severity": "MEDIUM",
  "tti_minutes": null,
  "contributing_signals": ["util_elevated_83pct"],
  "evidence_chain": [
    "Util Elevated 83Pct",
    "Causal Engine matches: Backup traffic spike (70%)"
  ],
  "historical_similarity": "98% similar to previous outage INC-2025-099",
  "affected_devices": ["hub-pe01"],
  "affected_services": ["VPN-CORP", "VPN-VOICE"],
  "exact_counts": { "impacted_users": 800 },
  "correlated_context": { "Digital Twin Impact": "800 users across 2 services" },
  "recommended_actions": [
    "Apply traffic shaping on saturated interface",
    "Activate QoS EF class prioritization",
    "Failover non-critical flows to alternate path"
  ]
}
```

---

## Evaluation and Results

> All measurements are from software simulation with synthetic telemetry. No live-network benchmark has been performed as of this release.

| Metric | Result | Notes |
|---|---|---|
| Alert lead time — progressive congestion | Detected at ~75% util with rising trend | Approx 10–15 min before 95% saturation in 900 s sigmoid |
| Alert lead time — latency drift | Prophet flags SLA breach ~5 min ahead | Rate-dependent |
| BGP flap detection latency | Within 1 telemetry tick (10 s) | Rule-based classifier |
| MPLS underlay detection latency | Within 1 tick; tunnel alerts cascade | TunnelMonitor + Isolation Forest |
| Copilot response time — rule-based | Less than 100 ms | LLM not loaded |
| Copilot response time — Mistral 7B CPU | 30–120 s | 4-thread llama_cpp, no GPU |
| Precision / Recall | **Not yet benchmarked** | fault_label column in SQLite is ready; eval script not written |
| False positive rate | **Not yet benchmarked** | |
| Historical similarity accuracy | Heuristic match via causal engine | KB incidents are synthetic placeholders |

**Confirmed design property:** The LSTM trend-gate (`TREND_GATE = 0.0008` per step ≈ 0.5%/min) causes the engine to ignore flat-but-high links. Only a rising slope triggers a precursor alert. This is the core distinction from threshold-based monitoring.

---

## Limitations and Known Gaps

| Area | Gap |
|---|---|
| Real network data | All telemetry is synthetic. No SNMP / syslog / NetFlow from real devices has been ingested or validated. |
| LSTM model file | `lstm_forecaster.pt` may be absent on a fresh install. Engine falls back to linear trend extrapolation. |
| Precision/Recall evaluation | No evaluation script. `fault_label` column in SQLite exists but is unused. |
| LLM on Windows | `ctransformers` explicitly disabled (segfault). Only `llama-cpp-python` is functional. |
| `historical_similarity` field | References INC-2025-xxx strings not in the knowledge base. Generated by causal heuristic, not a real lookup. |
| SecurityFusionEngine | Minimal stub: 3-bucket keyword classifier. Not a threat detection system. |
| DigitalTwin TTI | `time_to_impact` hardcoded to "18 minutes" in `digital_twin.py`. Not computed dynamically. |
| SNMP/syslog ingestion | `telemetry/collector.py` is a shim; does not process live device streams. |
| Containerlab | Docker commands fail silently on Windows. Software simulation path is used instead. |
| Knowledge base | INC-2026-001 through INC-2026-010 have placeholder root_cause strings. Several runbooks are stubs (<150 bytes). |
| UI topology | Renders correctly but live fault overlays are not connected to real-time fault state. |

---

## Roadmap

- [ ] Precision/Recall evaluation script using `fault_label`-tagged telemetry
- [ ] Fill stub runbooks; add 20+ realistic incident records
- [ ] Real SNMP trap / syslog ingestion in `telemetry/collector.py`
- [ ] Containerlab integration testing on Linux
- [ ] GPU-accelerated LLM inference (`n_gpu_layers` already parameterised)
- [ ] Live topology fault overlay (connect WebSocket prediction stream to node colouring)
- [ ] Dynamic TTI computation in DigitalTwin
- [ ] Fine-tuned LLM using `scripts/prepare_llm_training_data.py` JSONL export
- [ ] SIEM-compatible export (CEF/LEEF)

---

## License

MIT License

## Contributing

Open an issue before submitting significant changes. Target Python 3.9+ and keep all inference local.
