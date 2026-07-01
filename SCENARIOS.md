# SCENARIOS.md — Fault Scenarios and Validation

This document describes each fault scenario implemented in `simulation/fault_injector.py`, the precursor signals each one generates, the expected copilot output, and actual observed results where available.

---

## Scenario 1: Progressive Congestion

**Class:** `ProgressiveCongestionScenario`
**Label:** `PROGRESSIVE_CONGESTION`
**Affected link:** br2-ce01 → hub-pe01 (GigabitEthernet0/0 → GigabitEthernet0/2)

### Injection Mechanism

A background thread applies a sigmoid traffic buildup factor over 900 seconds (15 minutes):

```
buildup = 1.0 + 3.5 * sigmoid(-10 * (t - 0.5))
```

Where `t = elapsed / 900`. This starts near 1.0 (normal), accelerates through the inflection at 450 s, and plateaus near 4.5. The telemetry simulator multiplies `base_util * buildup`, capping at 98%.

If running with Containerlab, the injector also runs:
```
docker exec clab-isro-noc-simulator-br2-ce01 tc qdisc replace dev eth1 root netem loss N%
```
where `N` scales with the buildup factor.

### Expected Precursor Signals

| Time from inject | Expected signal |
|---|---|
| T+0 to T+180 s | Utilisation rising but below 75% — no alert |
| T+180 to T+450 s | util_elevated_rising_XX% signal; LSTM confidence 0.50–0.70 |
| T+450 to T+700 s | util_critical_rising_XX%; slope_XX.X%_per_min; MEDIUM to HIGH |
| T+700 to T+900 s | util_forecast_saturation_XXX%; CRITICAL; TTI estimated |

### Expected Copilot Output

```json
{
  "predicted_issue": "Progressive Congestion on br2-ce01",
  "confidence_score": 0.88,
  "root_cause_hypothesis": "Traffic volume building steadily toward interface saturation. Key indicators: interface utilisation elevated to 83%. Estimated time to impact: 8 minutes.",
  "affected_scope": ["br2-ce01", "hub-pe01", "VPN-CORP", "VPN-VOICE"],
  "estimated_tti": "8 minutes",
  "recommended_actions": [
    "Reroute high-volume VPN-CORP flows via secondary MPLS path",
    "Apply rate-limiting on BE class traffic on affected interface",
    "Contact application owner to defer non-critical bulk transfers"
  ],
  "urgency": "HIGH"
}
```

### Observed Results

A live run was captured in `alerts_out.json`. Key observations:
- At hub-pe01 (which aggregates br2 traffic), confidence = 0.666, signal = "util_elevated_83pct".
- Evidence chain included causal engine match: "Backup traffic spike (70%)".
- tti_minutes was null at that point (utilisation elevated but slope not yet crossing TTI threshold).
- 800 impacted users computed by DigitalTwin for hub-pe01.

**Note:** TTI was not computed at the time of capture because the LSTM uses linear slope extrapolation in fallback mode when the trained PyTorch model is absent, and the slope had not yet crossed the TTI trigger threshold.

---

## Scenario 2: BGP Route Flap

**Class:** `BGPRouteFlapScenario`
**Label:** `BGP_ROUTE_FLAP`
**Affected device:** br3-ce01

### Injection Mechanism

A thread executes `num_flaps` (default: 5) cycles:
1. Sets `FAULT_STATE["bgp_flap_br3"].flap_prob = 0.6` — telemetry simulator flips br3-ce01 BGP state to IDLE with 60% probability each tick.
2. Optionally runs `vtysh -c "neighbor 172.16.3.1 shutdown"` to kill the real BGP session.
3. Holds for 30 seconds (flap active period).
4. Clears fault + runs `no neighbor ... shutdown`.
5. Waits recovery window (default 30 s).

### Expected Precursor Signals

BGP flaps are detected reactively within one telemetry tick (10 s). The precursor characteristic is the *repeated* flapping pattern that the ensemble classifier detects before the network fully stabilises.

| Signal | Expected value |
|---|---|
| bgp_session_down_br3 | Present in GraphAnomalyDetector signals |
| bgp_established (feature) | 0.0 in EnsembleClassifier feature vector |
| EnsembleFaultClassifier | BGP_ROUTE_FLAP confidence 0.90 (rule-based override) |
| Routing instability | GraphAnomalyDetector raises ROUTING_INSTABILITY if betweenness centrality delta > 0.1 |

### Expected Copilot Output

```json
{
  "predicted_issue": "BGP Route Flap on br3-ce01",
  "confidence_score": 0.90,
  "root_cause_hypothesis": "BGP session instability detected — KEEPALIVE failures or route policy mismatches causing repeated route withdrawal and re-advertisement.",
  "affected_scope": ["br3-ce01", "hub-pe01", "dc-pe01", "VPN-CORP"],
  "estimated_tti": "imminent (< 5 minutes)",
  "recommended_actions": [
    "Check BGP session logs for NOTIFICATION messages on br3-ce01",
    "Verify BGP keepalive timers and holdtime with peer hub-pe01",
    "Apply route dampening: bgp dampening 10 2000 3000 60",
    "Pre-position static failover route in VRF VPN-CORP"
  ],
  "urgency": "HIGH"
}
```

### Observed Results

**Not yet captured in a saved output file.** The rule-based classifier assigns BGP_ROUTE_FLAP confidence = 0.90 when `bgp_established < 1.0` in the feature vector. This triggers within 10 seconds of `FAULT_STATE` injection. A runbook (`bgp_runbook.md`) with full diagnosis commands is indexed in ChromaDB and retrieved when this scenario is active.

---

## Scenario 3: MPLS Underlay Failure

**Class:** `MPLSUnderlayFailureScenario`
**Label:** `MPLS_UNDERLAY_FAILURE`
**Affected devices:** hub-pe01, dc-p01
**Secondary impact:** br1-ce01 (8.5% tunnel loss), br2-ce01 (12% tunnel loss)

### Injection Mechanism

Injects three simultaneous fault states:
1. `mpls_failure_hub_dc`: type=mpls_failure on hub-pe01 and dc-p01 (labels link GigabitEthernet1/0 as failed).
2. `tunnel_degraded_br1`: type=tunnel_degraded on br1-ce01, loss_pct=8.5.
3. `tunnel_degraded_br2`: type=tunnel_degraded on br2-ce01, loss_pct=12.0.

Optionally runs `docker exec ... ip link set eth4 down` on hub-pe01 to kill the physical link.

### Expected Precursor Signals

| Component | Signal |
|---|---|
| TelemetrySimulator | tunnel_metrics: br1 tunnel loss = 8.5%, br2 tunnel loss = 12% |
| TunnelMonitor | TUNNEL_DEGRADATION alerts for both tunnels; confidence 0.50 + loss*0.04 |
| AnomalyDetector | max_tun_loss = 12% → anomaly score elevated |
| EnsembleClassifier | MPLS_UNDERLAY_FAILURE confidence 0.85 (rule: max_loss > 5.0) |
| GraphAnomalyDetector | high_loss_br1-ce01_to_hub-pe01_8.5pct; betweenness centrality delta raised |

### Expected Copilot Output

```json
{
  "predicted_issue": "MPLS Underlay Failure — hub-pe01 to dc-p01",
  "confidence_score": 0.85,
  "root_cause_hypothesis": "MPLS label distribution failure on HUB-DC underlay. LDP sessions dropped, causing label switching interruption. IPSec overlay tunnels degraded.",
  "affected_scope": ["hub-pe01", "dc-p01", "br1-ce01", "br2-ce01", "VPN-CORP"],
  "estimated_tti": "imminent (< 5 minutes)",
  "recommended_actions": [
    "Check MPLS LDP session: show mpls ldp neighbor on hub-pe01 and dc-p01",
    "Verify physical link state on GigabitEthernet1/0 (hub-pe01)",
    "Failover SD-WAN tunnels to backup MPLS path or Internet breakout"
  ],
  "urgency": "CRITICAL"
}
```

### Observed Results

**Not yet captured in a saved output file.** TunnelMonitor raises TUNNEL_DEGRADATION alerts as soon as `FAULT_STATE` injects tunnel loss above the 1% threshold. The MPLS-IPSec runbook (`mpls_ipsec_runbook.md`) is indexed in ChromaDB and retrieved for this fault type.

---

## Scenario 4: Policy Drift

**Class:** `PolicyDriftScenario`
**Label:** `POLICY_DRIFT`
**Affected device:** hub-pe01

### Injection Mechanism

Injects `type=policy_drift` fault on hub-pe01. The telemetry simulator responds by elevating `ef_queue_depth` and `af41_drops` in QoS metrics. The ConfigManager detects a QoS drift when `class_EF.bandwidth_pct` drops from 30 to 10 (applied dynamically from the fault state).

### Expected Precursor Signals

| Component | Signal |
|---|---|
| QoS metrics | ef_queue_depth elevated; af41_drops increasing |
| ConfigManager | drift_score > 0: EF class bandwidth reduced |
| EnsembleClassifier | POLICY_DRIFT may appear; confidence typically 0.45–0.60 |
| Prediction enrichment | Config Drift entry appears in correlated_context |

### Expected Copilot Output

```json
{
  "predicted_issue": "Policy Drift on hub-pe01",
  "confidence_score": 0.65,
  "root_cause_hypothesis": "SD-WAN controller pushed incorrect QoS policy. Voice and video traffic receiving incorrect priority treatment.",
  "affected_scope": ["hub-pe01", "VPN-VOICE", "VPN-CORP"],
  "estimated_tti": "imminent (< 5 minutes)",
  "recommended_actions": [
    "Review SD-WAN controller audit log for recent policy push events",
    "Compare QoS policy against last known-good configuration baseline",
    "Roll back policy to previous version from controller backup"
  ],
  "urgency": "MEDIUM"
}
```

### Observed Results

**Not yet captured in a saved output file.** The ConfigManager correctly detects the EF class bandwidth drop from the fault state. The `policy_drift_runbook.md` is currently a stub (<150 bytes) in the knowledge base and provides limited RAG context for this scenario.

---

## Scenario 5: Latency Drift

**Class:** `LatencyDriftScenario`
**Label:** `LATENCY_DRIFT`
**Affected device:** br1-ce01

### Injection Mechanism

Injects `type=latency_drift` with `drift_ms=45.0` on br1-ce01. The telemetry simulator adds 45 ms to `base_rtt` and multiplies `base_jitter` by 3 for all links involving br1-ce01.

### Expected Precursor Signals

| Component | Signal |
|---|---|
| latency_metrics | br1-ce01 → hub-pe01 RTT rises from ~5 ms baseline to ~50+ ms |
| ProphetForecaster | If baseline fitted: latency_prophet_anomaly_XX.Xms_over_expected |
| ProphetForecaster | prophet_forecasts_sla_breach_in_Xm if RTT trajectory crosses 50 ms SLA |
| EnsembleClassifier | LATENCY_DRIFT confidence raised if max_rtt > baseline |

### Expected Copilot Output

```json
{
  "predicted_issue": "Latency Drift on br1-ce01",
  "confidence_score": 0.72,
  "root_cause_hypothesis": "Progressive RTT increase on branch link. Possible causes: upstream provider congestion, QoS misconfiguration, or physical layer degradation.",
  "affected_scope": ["br1-ce01", "hub-pe01", "VPN-VOICE"],
  "estimated_tti": "5 minutes",
  "recommended_actions": [
    "Run extended ping and traceroute to isolate delay injection point",
    "Check interface error counters for CRC/input errors",
    "Review QoS queue stats for EF/AF41 class drops"
  ],
  "urgency": "HIGH"
}
```

### Observed Results

**Not yet captured in a saved output file.** Prophet TTI prediction requires a fitted baseline from at least 10 normal-period latency samples, which accumulates after ~2 minutes of normal operation. The `latency_sla_runbook.md` is currently a stub in the knowledge base.

---

## Scenario 6: SD-WAN Controller Cascade

**Class:** `SDWANControllerCascadeScenario`
**Label:** `SDWAN_CONTROLLER_CASCADE`
**Affected devices:** hub-pe01, br2-ce01, br3-ce01

### Injection Mechanism

Simultaneously injects:
1. `type=policy_drift` on hub-pe01 with `loss_pct=50.0` (catastrophic QoS failure).
2. `type=bgp_flap` on hub-pe01, br2-ce01, br3-ce01.

With Containerlab:
- `tc netem loss 45%` on eth1 and eth2 of hub-pe01.
- `vtysh` BGP shutdown to 172.16.2.1 (br2) and 172.16.3.1 (br3).

### Expected Precursor Signals

This is the highest-severity scenario. Multiple simultaneous signals:
- QoS: massive EF/AF41 drops on hub-pe01
- BGP: sessions to br2 and br3 both down
- Tunnel: degradation on all branch tunnels
- Anomaly: CHAOS_MULTIVARIATE_ANOMALY score > 0.8

### Expected Copilot Output

```json
{
  "predicted_issue": "SD-WAN Controller Cascade on hub-pe01",
  "confidence_score": 0.92,
  "root_cause_hypothesis": "Corrupted SD-WAN controller template causing cascading QoS and routing failures. Multiple correlated signals across QoS, BGP, and tunnel metrics.",
  "affected_scope": ["hub-pe01", "br2-ce01", "br3-ce01", "VPN-CORP", "VPN-VOICE"],
  "estimated_tti": "imminent (< 5 minutes)",
  "recommended_actions": [
    "Immediately roll back SD-WAN controller template to previous version",
    "Restore BGP sessions to br2 and br3 manually",
    "Verify QoS queue configuration post-rollback"
  ],
  "urgency": "CRITICAL"
}
```

### Observed Results

**Not yet captured in a saved output file.** The simultaneous multi-signal injection is the most challenging scenario for the system to correctly classify as a single root cause (controller misconfiguration) rather than multiple independent faults. This is a known gap in the MVP — each sub-fault may generate a separate prediction rather than a fused cascade alert.

---

## Scenario 7: Dynamic Chaos

**Class:** `DynamicChaosScenario`
**Label:** `CHAOS_<type>`
**Affected device:** Parameterised

### Injection Mechanism

Accepts `location`, `failure`, and `duration` parameters via the REST API. Injects `type=chaos` into `FAULT_STATE`, which causes:
- Random util in [0.1, 0.99]
- Random RTT +50–300 ms
- Random jitter multiplied 5–20x

This scenario is intended for stress testing and evaluator-defined failure modes.

### Expected Precursor Signals

Depends on random values, but typically triggers:
- AnomalyDetector (Isolation Forest) high score
- CHAOS_MULTIVARIATE_ANOMALY prediction

### Observed Results

**Not yet captured in a saved output file.** By design, this scenario produces unpredictable metrics, testing the system's ability to surface anomalies without a predefined fault signature.

---

## Summary Table

| Scenario | Detection model | Precursor lead time | Knowledge base coverage | Live results |
|---|---|---|---|---|
| Progressive Congestion | LSTM + Ensemble | 10–15 min | Substantive runbook | Captured in alerts_out.json |
| BGP Route Flap | Ensemble (rule override) + Graph | Within 10 s | Substantive runbook | Not yet captured |
| MPLS Underlay Failure | TunnelMonitor + Isolation Forest | Within 10 s | Partial runbook | Not yet captured |
| Policy Drift | ConfigManager + Ensemble | Within 10 s | Stub runbook | Not yet captured |
| Latency Drift | Prophet + Ensemble | 3–5 min | Stub runbook | Not yet captured |
| SD-WAN Controller Cascade | All models (multi-signal) | Within 10 s | Partial coverage | Not yet captured |
| Dynamic Chaos | Isolation Forest | Within 10 s | Generic fallback | Not yet captured |
