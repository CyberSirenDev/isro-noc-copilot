# ARCHITECTURE.md — Technical Deep-Dive

## System Overview

The system is composed of five independently runnable subsystems connected by a shared SQLite database and an in-process event bus:

| Subsystem | Entry point | Responsibility |
|---|---|---|
| Simulation | `simulation/` | Topology, telemetry generation, fault injection |
| Predictive Models | `models/` | Time-series forecasting, anomaly detection, classification |
| RAG Pipeline | `llm/rag_pipeline.py` | Knowledge base indexing, retrieval |
| LLM Copilot | `llm/copilot_engine.py` | Prompt assembly, inference, structured output |
| Backend API | `backend/main.py` | REST + WebSocket, orchestration, audit logging |

---

## Component Responsibilities and Interfaces

### simulation/topology.py

**Responsibilities:** Define the network topology as Python dataclasses. Load from JSON on startup. Expose singleton `get_topology()`.

**Key classes:**
- `Device(device_id, hostname, role, site, loopback_ip, interfaces, bgp_asn, sdwan_enabled)`
- `Interface(name, ip, mask, bandwidth_mbps, connected_to, mpls_enabled, ospf_area, vrf)`
- `Link(link_id, src_device, src_intf, dst_device, dst_intf, bandwidth_mbps, mpls_enabled)`
- `Tunnel(tunnel_id, src_device, dst_device, protocol="IPSec", encryption="AES-256-GCM", rekey_interval_sec=3600)`
- `MPLSTopology` — loads `data/custom_topology.json` or `data/default_topology.json`

**Topology defined (default):**
- 3 Branch CE routers: br1-ce01, br2-ce01, br3-ce01 (sites: BRANCH-1/2/3, subnets: 10.1.x.0/24)
- 1 Hub PE router: hub-pe01 (site: HUB, subnet: 10.10.0.0/24)
- 2 DC routers: dc-p01 (P core), dc-pe01 (PE, subnet: 10.100.0.0/24)
- Link capacities: Branch-Hub = 50–200 Mbps; Hub-DC = 1 Gbps; DC-internal = 10 Gbps
- VRFs: VPN-CORP (65000:100), VPN-VOICE (65000:200), VPN-MGMT (65000:900)
- BGP AS 65000, OSPF Area 0, LDP label distribution

**Interface to other components:** Read-only. All other modules call `get_topology()`.

---

### simulation/telemetry_simulator.py

**Responsibilities:** Generate realistic streaming telemetry every `interval_sec` (default: 10 s). Write to SQLite. Publish to event bus.

**Telemetry streams produced:**

| Stream | Table | Key fields |
|---|---|---|
| Interface utilisation | `interface_metrics` | ts, device_id, interface, util_in_bps, util_out_bps, util_in_pct, util_out_pct, errors_in, errors_out, drops, bandwidth_mbps, fault_label |
| Latency probes | `latency_metrics` | ts, src_device, dst_device, rtt_ms, jitter_ms, packet_loss_pct, fault_label |
| BGP state events | `bgp_events` | ts, device_id, peer, old_state, new_state, reason, fault_label |
| OSPF events | `ospf_events` | ts, link_id, src_device, dst_device, event, reason, fault_label |
| Tunnel SA metrics | `tunnel_metrics` | ts, tunnel_id, src_device, dst_device, state, packet_loss_pct, jitter_ms, rekey_pending, sa_age_sec, fault_label |
| QoS queue stats | `qos_metrics` | ts, device_id, interface, ef_queue_depth, af41_drops, be_drops, total_drops, fault_label |

**Fault interaction:** Each tick checks `FAULT_STATE.is_device_affected(device_id)` and applies multipliers per fault type:
- `congestion`: `base_util * buildup_factor` (sigmoid-driven, 1.0→4.5)
- `latency_drift`: `base_rtt += drift_ms`; jitter multiplied 3x
- `tunnel_degraded`: packet_loss_pct set to `loss_pct` field from fault config
- `bgp_flap`: BGP state flipped to IDLE with probability `flap_prob`
- `policy_drift`: `ef_queue_depth` elevated; `af41_drops` increased
- `link_down`: `base_rtt = 9999`; util = 0
- `chaos`: random util in [0.1, 0.99]; random RTT +50–300 ms

**Output interface:** `metric_queue` (in-memory queue), SQLite `data/telemetry_db/metrics.db`, event bus `telemetry.tick`.

---

### simulation/netflow_generator.py

**Responsibilities:** Generate per-application NetFlow/IPFIX synthetic records every 30 seconds.

**Applications simulated:**
- VoIP-SIP (UDP/5060, DSCP=46/EF, 8 concurrent calls/site)
- Video-Conference (UDP/3478, DSCP=34/AF41, 3 streams/site)
- SAP-ERP (TCP/3200, DSCP=34/AF41, 25 flows/site)
- Web-HTTPS (TCP/443, DSCP=18/AF21, 60 flows/site)
- DB-Replication (TCP/5432, DSCP=0/BE, 10 flows/site)

Written to SQLite `flow_records` table with `fault_label`. EF-class traffic is dropped during congestion faults.

---

### simulation/sdwan_controller_sim.py

**Responsibilities:** Simulate SD-WAN controller telemetry (path quality, SLA compliance, failover events, policy pushes).

**Edges simulated:** br1-ce01, br2-ce01, br3-ce01, each with `biz-internet` (primary) and `lte-backup` paths.

**SLA thresholds:**
- VOICE: latency 50 ms, jitter 10 ms, loss 1.0%
- VIDEO: latency 80 ms, jitter 20 ms, loss 0.5%
- DATA: latency 200 ms, jitter 50 ms, loss 2.0%

Written to SQLite `sdwan_path_metrics` and `sdwan_events` tables.

---

### simulation/fault_injector.py

**Responsibilities:** Orchestrate fault scenarios. Manage `FAULT_STATE`. Record events to DB and log file.

**Fault scenarios:**

| Class | Label | Key mechanism |
|---|---|---|
| ProgressiveCongestionScenario | PROGRESSIVE_CONGESTION | Sigmoid `buildup_factor` 1.0→4.5 over 900 s on br2-ce01→hub-pe01; optional Docker `tc netem loss N%` |
| BGPRouteFlapScenario | BGP_ROUTE_FLAP | Cyclic IDLE/ESTABLISHED state on br3-ce01; optional `vtysh neighbor shutdown` |
| MPLSUnderlayFailureScenario | MPLS_UNDERLAY_FAILURE | LDP failure + 8.5% loss on br1 tunnel + 12% loss on br2 tunnel; optional `ip link set eth4 down` |
| PolicyDriftScenario | POLICY_DRIFT | DSCP remarking fault on hub-pe01 |
| SDWANControllerCascadeScenario | SDWAN_CONTROLLER_CASCADE | 45–50% packet loss on hub-pe01 eth1/eth2 + BGP shutdown to br2/br3 |
| LatencyDriftScenario | LATENCY_DRIFT | +45 ms RTT drift on br1-ce01 |
| DynamicChaosScenario | CHAOS_<type> | Parameterised; injects `type=chaos` into FAULT_STATE |

**Events recorded:** fault_events table in SQLite + `logs/fault_injections.log`.

**Event bus:** Publishes `fault.injected` and `fault.cleared` events.

---

### models/predictive_engine.py

**Responsibilities:** Aggregate signals from all models into ranked `Prediction` objects.

#### LSTMForecaster

| Attribute | Value |
|---|---|
| Input | 60-min utilisation series per device (sampled from SQLite at 1-min buckets) |
| Architecture | 2-layer LSTM, hidden_size=64, input_size=3 (util, delta, delta2) |
| Horizon | 6 steps = 6 minutes |
| TTI computation | Linear extrapolation: `steps_to_95 = (0.95 - current) / trend`; converted to minutes |
| Trend gate | `TREND_GATE = 0.0008` per step (~0.5%/min). Flat-but-high links do not trigger alerts. |
| Fallback | Linear trend extrapolation when PyTorch unavailable |

**Confidence formula:**
- util > 90% + rising: 0.90 + (util - 0.90) * 9, capped at 0.95
- util > 75% + rising: 0.50 + (util - 0.75) * 2.0
- flat-but-elevated: 0.0 (no alert)

#### ProphetForecaster

| Attribute | Value |
|---|---|
| Input | 60-min latency (RTT) series per link pair from SQLite |
| Baseline fitting | Normal-period rows only (fault_label IS NULL); daily seasonality enabled |
| Alert condition | current RTT > yhat_upper (upper confidence interval) |
| TTI | First forecasted step where yhat > LATENCY_DRIFT_MS + baseline yhat |
| Pairs monitored | br1-ce01→hub-pe01, br2-ce01→hub-pe01, br3-ce01→hub-pe01, hub-pe01→dc-p01 |

#### GraphAnomalyDetector

| Attribute | Value |
|---|---|
| Baseline | NetworkX DiGraph built from topology links |
| Current graph | Modified by: BGP state (remove edges), high-loss links (weight by 1/(1+loss)), saturated links (remove outbound edges at >95% util) |
| Score | Sum of absolute edge betweenness centrality deltas; threshold 0.1; confidence = min(0.9, diff * 2.0) |

#### AnomalyDetector (Isolation Forest)

| Attribute | Value |
|---|---|
| Model | IsolationForest(n_estimators=100, contamination=0.05) |
| Feature vector | [max_util_out, avg_util_out, max_util_in, total_drops, max_rtt, max_loss, avg_loss, max_jitter, max_tun_loss, down_tunnels, bgp_established, hour_sin, hour_cos] — 13 features |
| Normalization | StandardScaler |
| Score | -IsolationForest.score_samples() * 0.5, clipped to [0, 1] |
| Persistence | data/models_saved/isolation_forest.pkl |

#### EnsembleFaultClassifier

| Attribute | Value |
|---|---|
| Models | GradientBoostingClassifier + RandomForestClassifier (both n_estimators=100) |
| Feature vector | Same 13-feature vector as AnomalyDetector |
| Ensemble | Averaged probability vectors from both classifiers |
| Override | Rule-based classifier can override ML if confidence > 0.6 |
| Fault classes | NORMAL, PROGRESSIVE_CONGESTION, BGP_ROUTE_FLAP, MPLS_UNDERLAY_FAILURE, LATENCY_DRIFT, POLICY_DRIFT, TUNNEL_DEGRADATION, CHAOS_MULTIVARIATE_ANOMALY |
| Persistence | data/models_saved/ensemble_classifier.pkl |

#### CausalEngine

Performs two-pass root cause attribution:
1. **LCA graph traversal:** For multiple affected devices, finds the shared upstream neighbor in the topology graph (e.g., if br2 and br3 both fail, hub-pe01 is the LCA). Confidence: 95%.
2. **Heuristic signal matching:** Matches signal strings against keyword dictionaries for four cause categories (QoS policy mismatch, backup traffic spike, routing asymmetry, ISP path instability). Confidence: base_prob + 5 per matched signal.

#### DigitalTwin

Uses NetworkX graph (devices + services + users). `get_impact_prediction(failure_point)` removes the failure node from the graph and checks which user→service paths break. Counts affected users per branch.

**Limitation:** `time_to_impact` is hardcoded "18 minutes".

---

### llm/rag_pipeline.py

**Responsibilities:** Index the knowledge base into ChromaDB and retrieve relevant context for each prediction.

#### EmbeddingModel

| Attribute | Value |
|---|---|
| Primary model | all-MiniLM-L6-v2 (sentence-transformers) |
| Cache path | data/embedding_model/all-MiniLM-L6-v2 |
| Download trigger | NOC_SETUP_MODE=1 environment variable only |
| Fallback | TF-IDF vectorizer (max_features=256) or character-hash as last resort |
| Output | List of float vectors |

#### LocalVectorStore

| Attribute | Value |
|---|---|
| Primary backend | ChromaDB PersistentClient (data/vector_db/) |
| Collection | "noc_knowledge_base", HNSW cosine space |
| Fallback | NumPy cosine similarity over in-memory array |
| Batch size | 100 documents per upsert |
| Returns | Documents sorted by 1 - cosine_distance |

#### KnowledgeBaseLoader

Loads from four sources:

| Source | Location | Format | Chunking |
|---|---|---|---|
| Runbooks | llm/knowledge_base/runbooks/*.md | Markdown | 600-char chunks, 20-word overlap |
| Incidents | llm/knowledge_base/incidents/*.json | JSON | Single doc per incident |
| Topology | llm/knowledge_base/topology/*.md,*.json | Mixed | 500-char chunks + hardcoded summary |
| Protocol refs | Built-in strings | Plain text | BGP, MPLS, IPSec, QoS guides |

**Hardcoded topology summary** included as always-present document covering: site subnets, MPLS underlay, BGP AS, VRF RTs, QoS class percentages, link capacities.

#### Hybrid Retrieval

1. Semantic search: encode query with EmbeddingModel → ChromaDB HNSW → top-10 candidates.
2. Lexical search: TF-IDF transform query → cosine against TF-IDF matrix → top-10 candidates (threshold: 0.05).
3. Reciprocal Rank Fusion (k=60): `score(doc) += 1.0 / (k + rank)` for each list.
4. Return top-N by RRF score.

**Query construction for alerts:**
```
Network fault {fault_type} on {device_id}.
Signals: {signals[:3]}.
Troubleshooting runbook remediation steps.
```

---

### llm/copilot_engine.py

**Responsibilities:** Assemble prompts, run local LLM inference, parse structured output, provide rule-based fallback.

#### Model Loading

Priority order:
1. `llama_cpp.Llama` with the GGUF file found in `data/llm_model/` — preferred.
2. `ctransformers.AutoModelForCausalLM` — disabled in current code (segfault workaround on Windows).
3. Rule-based fallback using `FAULT_PLAYBOOKS`.

Model parameters (llama_cpp): `n_ctx=4096, n_threads=4, n_gpu_layers=0` (configurable).

#### Prompt Template (Mistral Instruct format)

```
<s>[INST] {SYSTEM_PROMPT}

PREDICTIVE ALERT:
Device: {device_id}
Fault Type: {fault_type}
Confidence: {confidence}%
Contributing Signals: {signals}
Affected Devices: {affected_devices}
Estimated Time-to-Impact: {tti}

RETRIEVED CONTEXT:
SYSTEM CONTEXT MATRIX:
{unified_device_context}

RAG KNOWLEDGE:
{retrieved_context[:2000]}

Based on this alert and context, provide a structured NOC Copilot response.
Explain root cause, affected scope, and 3 specific remediation actions.
[/INST]
```

#### Required Output Schema

The system prompt instructs the model to return JSON with these fields:

| Field | Type | Description |
|---|---|---|
| `predicted_issue` | string | Human-readable fault description |
| `confidence_score` | float | 0.0–1.0 |
| `root_cause_hypothesis` | string | Causal explanation |
| `affected_scope` | list | Sites and services affected |
| `estimated_tti` | string | e.g., "8 minutes" |
| `recommended_actions` | list | 3+ specific actions |
| `urgency` | string | LOW / MEDIUM / HIGH / CRITICAL |
| `supporting_evidence` | list | Signal strings |

#### Rule-Based Fallback

`build_rule_based_response()` populates the same schema from `FAULT_PLAYBOOKS[fault_type]` enriched by `build_dynamic_root_cause()` (signal-specific language) and `get_urgency_from_confidence()` (threshold lookup with cached sorted keys).

---

### llm/memory_manager.py and Conversation History

Free-form queries support multi-turn conversation. Previous turns (up to 4) are prepended as Mistral instruction pairs in the prompt:
```
<s>[INST] user_message [/INST] assistant_response </s><s>[INST] current_query [/INST]
```

Stored in `data/conversations.db` (SQLite).

---

### backend/main.py

**Key endpoints:**

| Method | Path | Description |
|---|---|---|
| GET | /api/status | Component health; air_gap_verified; outbound_connections=0 |
| GET | /api/topology | Full topology graph (devices, links, tunnels, VRFs, QoS classes) |
| GET | /api/metrics/live | Latest telemetry snapshot (interface, latency, tunnel, QoS, BGP) |
| GET | /api/alerts | Predictive alert feed (all current predictions) |
| POST | /api/copilot/query | Free-form NOC operator query |
| POST | /api/copilot/explain | Explain a specific prediction dict |
| GET | /api/incidents | Historical incidents from knowledge base |
| POST | /api/faults/inject | Inject a fault scenario |
| DELETE | /api/faults/{id} | Clear a fault scenario |
| WS | /ws/alerts | Real-time alert + global_metrics WebSocket stream |

**Audit logging:** Every HTTP request logged to `data/audit.db` with method, endpoint, status code, response time, client IP.

**Startup sequence:** TelemetrySimulator thread → NetFlowGenerator thread → SDWANControllerSim thread → ContinuousLearningEngine → alert_broadcaster async task.

---

## Security and Offline Design

### Air-Gap Boundary

| Component | Network access | When |
|---|---|---|
| LLM model | Download from HuggingFace | One time, pre-airgap (model_downloader.py) |
| Embedding model | Download from HuggingFace | One time, NOC_SETUP_MODE=1 |
| ChromaDB | None — local file store | Never |
| All inference | None | Never |

### Verification

- `GET /api/status` returns `"air_gap_verified": true` and `"outbound_connections": 0`.
- The API reports whether the GGUF model file is present (`data/llm_model/*.gguf`), the vector DB is populated, and the embedding model cache exists — three independently checkable artefacts.
- All Python dependencies are installed from wheels, with no runtime calls to package indexes.

### Threat Model

The system assumes the air-gap boundary is enforced at the network level (no outbound routing). Within the boundary:
- The FastAPI server binds to 0.0.0.0:8000. In production, restrict to loopback or internal interface.
- CORS is currently `allow_origins=["*"]` — must be tightened to dashboard origin in deployment.
- Audit log captures all API calls with client IP for operator accountability.
- No authentication middleware is implemented in the MVP.

---

## Sequence Diagram: Alert to Copilot Recommendation

```mermaid
sequenceDiagram
    participant TS as TelemetrySimulator
    participant DB as SQLite DB
    participant PE as PredictiveEngine
    participant RAG as RAGPipeline
    participant LLM as CopilotEngine
    participant WS as WebSocket
    participant UI as React Dashboard

    loop Every 10 s
        TS->>DB: Write interface/latency/tunnel/QoS metrics
    end

    loop Every 5 s
        PE->>DB: Read 60-min util series per device
        PE->>PE: LSTMForecaster.predict_tti()
        PE->>DB: Read 60-min latency series per link
        PE->>PE: ProphetForecaster.predict()
        PE->>DB: Read 300-s snapshot
        PE->>PE: IsolationForest.score()
        PE->>PE: EnsembleClassifier.predict_proba()
        PE->>PE: GraphAnomalyDetector.detect_asymmetry()
        PE->>PE: TunnelMonitor check
        PE->>PE: CausalEngine.infer_root_cause()
        PE->>PE: DigitalTwin.get_impact_prediction()
        PE->>PE: ConfigManager.get_drift()
        PE->>RAG: retrieve_for_fault(fault_type, device_id, signals)
        RAG->>RAG: Embed query (all-MiniLM-L6-v2)
        RAG->>RAG: ChromaDB HNSW semantic search
        RAG->>RAG: TF-IDF lexical search
        RAG->>RAG: RRF fusion, return top-4 chunks
        RAG-->>PE: retrieved_context string
        PE->>LLM: generate_alert_response(prediction, context)
        LLM->>LLM: Format Mistral prompt
        LLM->>LLM: llama_cpp inference or rule-based fallback
        LLM-->>PE: structured response dict
        PE->>WS: broadcast {type: prediction, data: ...}
        WS->>UI: JSON over WebSocket
    end

    UI->>UI: Display alert with urgency, evidence, recommended_actions
```
