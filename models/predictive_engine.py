"""
predictive_engine.py — Unified Predictive Analytics Engine

Hosts all ML models and exposes a single predict() API that returns
structured fault predictions with:
  - fault_type
  - confidence score
  - estimated time-to-impact (TTI) in minutes
  - contributing signals (feature importances)
  - affected devices

Models:
  1. LSTMForecaster    — congestion & utilization saturation
  2. ProphetForecaster — latency/jitter drift trends
  3. IsolationForest   — multivariate anomaly scoring
  4. EnsembleClassifier— XGBoost fault type classification
"""

import os
import json
import time
import sqlite3
import pickle
import numpy as np
import pandas as pd
from simulation.topology import get_topology
from prophet import Prophet
import networkx as nx
import random
import warnings
warnings.filterwarnings("ignore")

from datetime import datetime
from typing import Dict, List, Optional, Tuple

# ── Constants ─────────────────────────────────────────────────────────────────

FAULT_CLASSES = [
    "NORMAL",
    "PROGRESSIVE_CONGESTION",
    "BGP_ROUTE_FLAP",
    "MPLS_UNDERLAY_FAILURE",
    "LATENCY_DRIFT",
    "POLICY_DRIFT",
    "TUNNEL_DEGRADATION",
    "CHAOS_MULTIVARIATE_ANOMALY"
]

HIGH_UTIL_THRESHOLD   = 75.0   # % — early warning
CRITICAL_UTIL         = 90.0   # % — imminent saturation
LATENCY_DRIFT_MS      = 20.0   # ms above baseline → drift alert
JITTER_THRESHOLD_MS   = 5.0    # ms
LOSS_THRESHOLD_PCT    = 1.0    # %

MODEL_DIR = "data/models_saved"
DB_PATH   = "data/telemetry_db/metrics.db"

os.makedirs(MODEL_DIR, exist_ok=True)

# ── Prediction Result ─────────────────────────────────────────────────────────

class Prediction:
    def __init__(self):
        self.device_id: str = ""
        self.fault_type: str = "NORMAL"
        self.confidence: float = 0.0
        self.severity: str = "LOW"            # LOW | MEDIUM | HIGH | CRITICAL
        self.tti_minutes: Optional[float] = None   # Time-to-impact
        self.contributing_signals: List[str] = []
        self.evidence_chain: List[str] = []
        self.historical_similarity: str = ""
        self.affected_devices: List[str] = []
        self.affected_services: List[str] = []
        self.raw_metrics: Dict = {}
        self.timestamp: int = int(time.time())
        self.formatted_datetime: str = datetime.fromtimestamp(self.timestamp).strftime("%Y-%m-%d %H:%M:%S")
        self.exact_counts: Dict[str, int] = {}
        self.correlated_context: Dict[str, str] = {}
        self.model_source: str = ""
        self.recommended_actions: List[str] = []
        # Precursor audit trail — answers "at what level did you detect this?"
        self.detection_util_pct: Optional[float] = None  # utilization % at detection time
        self.trend_slope_per_min: Optional[float] = None  # rising slope that triggered the alert

    def to_dict(self) -> dict:
        return {
            "device_id": self.device_id,
            "fault_type": self.fault_type,
            "confidence": round(self.confidence, 3),
            "severity": self.severity,
            "tti_minutes": self.tti_minutes,
            "contributing_signals": self.contributing_signals,
            "evidence_chain": self.evidence_chain,
            "historical_similarity": self.historical_similarity,
            "affected_devices": self.affected_devices,
            "affected_services": self.affected_services,
            "timestamp": self.timestamp,
            "formatted_datetime": self.formatted_datetime,
            "exact_counts": self.exact_counts,
            "correlated_context": self.correlated_context,
            "model_source": self.model_source,
            "recommended_actions": self.recommended_actions,
            "detection_util_pct": self.detection_util_pct,
            "trend_slope_per_min": self.trend_slope_per_min,
        }

    def severity_from_confidence(self):
        if self.fault_type == "NORMAL":
            self.severity = "LOW"
        elif self.confidence >= 0.85:
            self.severity = "CRITICAL"
        elif self.confidence >= 0.70:
            self.severity = "HIGH"
        elif self.confidence >= 0.50:
            self.severity = "MEDIUM"
        else:
            self.severity = "LOW"

# ── LSTM Forecaster ───────────────────────────────────────────────────────────

class LSTMForecaster:
    """
    LSTM-based time-series forecaster for interface utilization.
    Predicts utilization N steps ahead and estimates time-to-saturation.
    Falls back to statistical heuristics if PyTorch unavailable.
    """

    def __init__(self, window: int = 30, horizon: int = 6):
        self.window = window      # look-back steps
        self.horizon = horizon    # forecast steps (60s each = 6min)
        self.model = None
        self.scaler = None
        self._use_pytorch = self._check_pytorch()
        if self._use_pytorch:
            self._init_model()

    def _check_pytorch(self) -> bool:
        try:
            import torch
            return True
        except ImportError:
            return False

    def _init_model(self):
        try:
            import torch
            import torch.nn as nn

            class LSTMNet(nn.Module):
                def __init__(self):
                    super().__init__()
                    self.lstm = nn.LSTM(input_size=3, hidden_size=64,
                                       num_layers=2, batch_first=True, dropout=0.2)
                    self.fc = nn.Linear(64, 1)

                def forward(self, x):
                    out, _ = self.lstm(x)
                    return self.fc(out[:, -1, :])

            model_path = os.path.join(MODEL_DIR, "lstm_forecaster.pt")
            self.model = LSTMNet()
            if os.path.exists(model_path):
                self.model.load_state_dict(torch.load(model_path, map_location="cpu"))
                self.model.eval()
        except Exception as e:
            print(f"[LSTM] Warning: {e}")
            self._use_pytorch = False

    def predict_tti(self, series: List[float], bandwidth_mbps: int,
                    interval_sec: int = 10) -> Tuple[float, Optional[float], List[str]]:
        """
        Predict current utilization risk and time-to-saturation.
        
        Returns: (confidence, tti_minutes, contributing_signals)
        """
        if len(series) < 5:
            return 0.0, None, []

        arr = np.array(series[-self.window:] if len(series) >= self.window else series)
        current = arr[-1]
        mean_recent = np.mean(arr[-10:]) if len(arr) >= 10 else np.mean(arr)
        trend = np.polyfit(range(len(arr)), arr, 1)[0] if len(arr) > 2 else 0.0

        signals = []

        if self._use_pytorch and self.model and len(arr) >= self.window:
            predicted_util = self._lstm_forecast(arr)
        else:
            # Statistical extrapolation: linear trend projection
            predicted_util = current + trend * self.horizon

        predicted_util = max(0.0, min(1.05, predicted_util))

        # Time-to-saturation (linear extrapolation)
        tti_minutes = None
        if trend > 0.001 and current < 0.95:
            steps_to_95 = max(0, (0.95 - current) / (trend + 1e-9))
            tti_minutes = round(steps_to_95 * interval_sec / 60, 1)

        # Slope-gate: only treat as a genuine PRECURSOR if utilization is rising
        # A flat-but-high link is a threshold breach, not a leading indicator
        TREND_GATE = 0.0008  # minimum slope per step (~0.5%/min) to qualify as rising trend
        is_rising = trend > TREND_GATE

        # Confidence based on trend strength and current level
        confidence = 0.0
        if current > 0.90:
            if is_rising:
                confidence = 0.90 + min(0.09, (current - 0.90) * 9)
                signals.append(f"util_critical_rising_{current*100:.0f}pct")
            else:
                # High but flat — lower confidence, mark as sustained-high not precursor
                confidence = 0.50
                signals.append(f"util_critical_flat_{current*100:.0f}pct")
        elif current > HIGH_UTIL_THRESHOLD / 100:
            if is_rising:
                confidence = 0.50 + (current - 0.75) * 2.0
                signals.append(f"util_elevated_rising_{current*100:.0f}pct")
            else:
                # Elevated but not rising — below alert threshold
                signals.append(f"util_elevated_stable_{current*100:.0f}pct")
                return 0.0, None, signals   # no precursor alert

        if trend > 0.002:
            confidence = min(0.95, confidence + 0.15)
            signals.append(f"slope_{trend*6000:.1f}pct_per_min")

        if predicted_util > 0.95:
            confidence = min(0.95, confidence + 0.10)
            signals.append(f"util_forecast_saturation_{predicted_util*100:.0f}pct")

        return min(0.95, confidence), tti_minutes, signals

    def _lstm_forecast(self, arr: np.ndarray) -> float:
        try:
            import torch
            # Build 3-feature input: [util, delta, delta2]
            arr_norm = arr / 100.0
            delta = np.diff(arr_norm, prepend=arr_norm[0])
            delta2 = np.diff(delta, prepend=delta[0])
            seq = np.stack([arr_norm, delta, delta2], axis=1)[-self.window:]
            x = torch.FloatTensor(seq).unsqueeze(0)
            with torch.no_grad():
                pred = self.model(x).item()
            return pred * 100.0
        except Exception:
            return arr[-1]


# ── Statistical Latency Forecaster ────────────────────────────────────────────

class ProphetForecaster:
    """
    Detects latency drift and jitter anomalies using Facebook Prophet.
    Handles diurnal seasonality and outputs confidence intervals.
    """

    def __init__(self):
        self.models: Dict[str, Prophet] = {}

    def fit_baseline(self, pair_key: str, series: List[float]):
        if len(series) < 10:
            return
        df = pd.DataFrame({
            'ds': pd.date_range(start='2025-01-01', periods=len(series), freq='10s'),
            'y': series
        })
        m = Prophet(yearly_seasonality=False, weekly_seasonality=False, daily_seasonality=True)
        # Suppress prophet logs for cleaner output
        import logging
        logging.getLogger('cmdstanpy').setLevel(logging.ERROR)
        m.fit(df)
        self.models[pair_key] = m

    def predict(self, pair_key: str, recent_series: List[float]) -> Tuple[float, Optional[float], List[str]]:
        if len(recent_series) < 5 or pair_key not in self.models:
            return 0.0, None, []
        
        m = self.models[pair_key]
        future = m.make_future_dataframe(periods=30, freq='10s') # Forecast 5 mins
        forecast = m.predict(future)
        
        current = recent_series[-1]
        yhat = forecast['yhat'].iloc[-31]
        yhat_upper = forecast['yhat_upper'].iloc[-31]
        
        signals = []
        confidence = 0.0
        tti = None
        
        if current > yhat_upper:
            confidence = min(0.95, 0.6 + (current - yhat_upper) / yhat_upper)
            signals.append(f"latency_prophet_anomaly_{current - yhat_upper:.1f}ms_over_expected")
            
        # TTI calculation based on forecast trajectory
        future_yhat = forecast['yhat'].iloc[-30:]
        breach_points = future_yhat[future_yhat > LATENCY_DRIFT_MS + yhat]
        if not breach_points.empty:
            idx = breach_points.index[0]
            steps = idx - (len(forecast) - 30)
            tti = round((steps * 10) / 60, 1)
            confidence = min(0.95, confidence + 0.2)
            signals.append(f"prophet_forecasts_sla_breach_in_{tti}m")
            
        return confidence, tti, signals


# ── Graph-Based Routing Anomaly Detector ──────────────────────────────────────

class GraphAnomalyDetector:
    def __init__(self):
        self.baseline_graph = nx.DiGraph()
        self._build_baseline()
        
    def _build_baseline(self):
        try:
            from simulation.topology import get_topology
            topo = get_topology()
            for link in topo.links.values():
                self.baseline_graph.add_edge(link.src_device, link.dst_device)
                self.baseline_graph.add_edge(link.dst_device, link.src_device)
        except Exception as e:
            # Fallback
            self.baseline_graph.add_edges_from([
                ("br1-ce01", "hub-pe01"), ("hub-pe01", "br1-ce01"),
                ("br2-ce01", "hub-pe01"), ("hub-pe01", "br2-ce01"),
                ("br3-ce01", "hub-pe01"), ("hub-pe01", "br3-ce01"),
                ("hub-pe01", "dc-p01"),   ("dc-p01", "hub-pe01"),
                ("dc-p01", "dc-pe01"),    ("dc-pe01", "dc-p01")
            ])
        
    def detect_asymmetry(self, snapshot: dict) -> Tuple[float, List[str]]:
        if not snapshot:
            return 0.0, []
            
        current_graph = self.baseline_graph.copy()
        signals = []
        
        # 1. BGP-driven edge removal (existing)
        if snapshot.get("bgp_state") != "ESTABLISHED":
            try:
                current_graph.remove_edge("br3-ce01", "hub-pe01")
                current_graph.remove_edge("hub-pe01", "br3-ce01")
                signals.append("bgp_session_down_br3")
            except: pass
            
        # 2. NEW: High-loss edge weight degradation
        for link_key, lat_stats in snapshot.get("latency", {}).items():
            loss = lat_stats.get("packet_loss_pct", 0)
            if loss > 5.0:
                # Parse "src→dst" format
                parts = link_key.split("→")
                if len(parts) == 2 and current_graph.has_edge(parts[0], parts[1]):
                    # Weight the edge by inverse loss (higher loss = less traversable)
                    current_graph[parts[0]][parts[1]]["weight"] = 1.0 / (1.0 + loss)
                    signals.append(f"high_loss_{parts[0]}_to_{parts[1]}_{loss:.1f}pct")
                    
        # 3. NEW: Saturated link removal (>95% utilization)
        for dev_id, util_stats in snapshot.get("utilization", {}).items():
            if util_stats.get("util_out_pct", 0) > 95:
                # Remove outbound edges from saturated device
                edges_to_remove = list(current_graph.out_edges(dev_id)) if current_graph.has_node(dev_id) else []
                for edge in edges_to_remove:
                    try:
                        current_graph.remove_edge(*edge)
                        if f"saturated_uplink_{dev_id}" not in signals:
                            signals.append(f"saturated_uplink_{dev_id}")
                    except: pass
                    
        baseline_centrality = nx.edge_betweenness_centrality(self.baseline_graph)
        current_centrality = nx.edge_betweenness_centrality(current_graph)
        
        diff = sum(abs(current_centrality.get(e, 0) - baseline_centrality.get(e, 0)) 
                   for e in set(baseline_centrality) | set(current_centrality))
                   
        if diff > 0.1:
            return min(0.9, diff * 2.0), [f"graph_asymmetry_detected_score_{diff:.2f}"]
        return 0.0, []


# ── Isolation Forest Anomaly Detector ─────────────────────────────────────────

class AnomalyDetector:
    """
    Multivariate anomaly detection using Isolation Forest.
    Scores each telemetry snapshot as anomalous or normal.
    """

    def __init__(self):
        self.model = None
        self.scaler = None
        self._fitted = False
        self._load_or_create()

    def _load_or_create(self):
        path = os.path.join(MODEL_DIR, "isolation_forest.pkl")
        if os.path.exists(path):
            with open(path, "rb") as f:
                saved = pickle.load(f)
            self.model = saved["model"]
            self.scaler = saved["scaler"]
            self._fitted = True
        else:
            try:
                from sklearn.ensemble import IsolationForest
                from sklearn.preprocessing import StandardScaler
                self.model = IsolationForest(n_estimators=100, contamination=0.05,
                                             random_state=42, n_jobs=-1)
                self.scaler = StandardScaler()
            except ImportError:
                self.model = None

    def fit(self, X: np.ndarray):
        if self.model is None:
            return
        X_scaled = self.scaler.fit_transform(X)
        self.model.fit(X_scaled)
        self._fitted = True
        self._save()

    def score(self, features: np.ndarray) -> float:
        """Returns anomaly score: 0=normal, 1=maximally anomalous."""
        if not self._fitted or self.model is None:
            return self._heuristic_score(features)
        try:
            X = self.scaler.transform(features.reshape(1, -1))
            # IsolationForest score: negative = anomalous
            raw = self.model.score_samples(X)[0]
            # Normalize to [0, 1]
            return float(np.clip(-raw * 0.5, 0, 1))
        except Exception:
            return self._heuristic_score(features)

    def _heuristic_score(self, features: np.ndarray) -> float:
        if features.size == 0: return 0.0
        score = 0.0
        # features[0] = max_util_out
        if features[0] > 85: score += 0.3
        if features[0] > 95: score += 0.3
        # features[4] = max_rtt
        if features[4] > 30: score += 0.2
        # features[5] = max_loss
        if features[5] > 1.0: score += 0.3
        return min(1.0, score)

    def _save(self):
        path = os.path.join(MODEL_DIR, "isolation_forest.pkl")
        with open(path, "wb") as f:
            pickle.dump({"model": self.model, "scaler": self.scaler}, f)


# ── Ensemble Fault Classifier ─────────────────────────────────────────────────

class EnsembleFaultClassifier:
    """
    XGBoost + Random Forest ensemble classifier for fault type identification.
    Input: multivariate feature vector from latest telemetry window.
    Output: fault class probabilities for all FAULT_CLASSES.
    """

    def __init__(self):
        self.xgb = None
        self.rf = None
        self.scaler = None
        self._fitted = False
        self._feature_names: List[str] = []
        self._load_or_create()

    def _load_or_create(self):
        path = os.path.join(MODEL_DIR, "ensemble_classifier.pkl")
        if os.path.exists(path):
            with open(path, "rb") as f:
                saved = pickle.load(f)
            self.xgb = saved.get("xgb")
            self.rf = saved.get("rf")
            self.scaler = saved.get("scaler")
            self._feature_names = saved.get("feature_names", [])
            self._fitted = True
        else:
            self._create_fresh()

    def _create_fresh(self):
        try:
            from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
            from sklearn.preprocessing import StandardScaler
            self.rf = RandomForestClassifier(n_estimators=100, random_state=42, n_jobs=-1)
            self.xgb = GradientBoostingClassifier(n_estimators=100, random_state=42)
            self.scaler = StandardScaler()
        except ImportError:
            pass

    def build_features(self, snapshot: dict) -> Tuple[np.ndarray, List[str]]:
        feats = []
        names = []
        
        # We use aggregate features so feature vector size is constant regardless of topology
        utils_out = [v.get("util_out_pct", 0.0) for v in snapshot.get("utilization", {}).values()]
        utils_in = [v.get("util_in_pct", 0.0) for v in snapshot.get("utilization", {}).values()]
        drops = [v.get("drops", 0.0) for v in snapshot.get("utilization", {}).values()]
        
        feats += [
            max(utils_out) if utils_out else 0.0,
            sum(utils_out) / len(utils_out) if utils_out else 0.0,
            max(utils_in) if utils_in else 0.0,
            sum(drops) if drops else 0.0
        ]
        names += ["max_util_out", "avg_util_out", "max_util_in", "total_drops"]
        
        rtts = [v.get("rtt_ms", 0.0) for v in snapshot.get("latency", {}).values()]
        losses = [v.get("packet_loss_pct", 0.0) for v in snapshot.get("latency", {}).values()]
        jitters = [v.get("jitter_ms", 0.0) for v in snapshot.get("latency", {}).values()]
        
        feats += [
            max(rtts) if rtts else 0.0,
            max(losses) if losses else 0.0,
            sum(losses) / len(losses) if losses else 0.0,
            max(jitters) if jitters else 0.0
        ]
        names += ["max_rtt", "max_loss", "avg_loss", "max_jitter"]
        
        tun_losses = [v.get("packet_loss_pct", 0.0) for v in snapshot.get("tunnels", {}).values()]
        down_tuns = sum(1 for v in snapshot.get("tunnels", {}).values() if v.get("state") != "UP")
        
        feats += [
            max(tun_losses) if tun_losses else 0.0,
            float(down_tuns)
        ]
        names += ["max_tun_loss", "down_tunnels"]
        
        feats.append(1.0 if snapshot.get("bgp_state", "ESTABLISHED") == "ESTABLISHED" else 0.0)
        names.append("bgp_established")
        
        hour = snapshot.get("hour", datetime.now().hour)
        feats += [math.sin(2 * math.pi * hour / 24), math.cos(2 * math.pi * hour / 24)]
        names += ["hour_sin", "hour_cos"]

        self._feature_names = names
        return np.array(feats, dtype=np.float32), names

    def fit(self, X: np.ndarray, y: np.ndarray):
        if self.xgb is None:
            return
        X_s = self.scaler.fit_transform(X)
        self.xgb.fit(X_s, y)
        self.rf.fit(X_s, y)
        self._fitted = True
        self._save()

    def predict_proba(self, features: np.ndarray) -> Dict[str, float]:
        """Returns dict of fault_class → probability."""
        result = self._rule_based_classify(features)
        
        if self._fitted:
            try:
                X = self.scaler.transform(features.reshape(1, -1))
                xgb_proba = self.xgb.predict_proba(X)[0]
                rf_proba  = self.rf.predict_proba(X)[0]
                classes = self.xgb.classes_
                # Ensemble: average
                ensemble = (xgb_proba + rf_proba) / 2
                ml_result = {str(c): float(p) for c, p in zip(classes, ensemble)}
                
                # Merge ML with rule-based overrides
                for k, v in result.items():
                    if v > 0.6:  # If rule-based is highly confident, let it override
                        ml_result[k] = max(ml_result.get(k, 0.0), v)
                        ml_result["NORMAL"] = min(ml_result.get("NORMAL", 1.0), 1.0 - v)
                result = ml_result
            except Exception:
                pass
                
        return result

    def _rule_based_classify(self, features: np.ndarray) -> Dict[str, float]:
        result = {c: 0.0 for c in FAULT_CLASSES}
        if features.size == 0:
            result["NORMAL"] = 1.0
            return result
            
        max_util = float(features[0]) if len(features) > 0 else 0.0
        max_loss = float(features[5]) if len(features) > 5 else 0.0
        bgp_established = float(features[-3]) if len(features) >= 3 else 1.0
        
        if bgp_established < 1.0:
            result["BGP_ROUTE_FLAP"] = 0.90
        
        if max_loss > 5.0:
            result["MPLS_UNDERLAY_FAILURE"] = 0.85
            
        if max_util > 90:
            result["PROGRESSIVE_CONGESTION"] = max(result.get("PROGRESSIVE_CONGESTION", 0.0), 0.75)
        elif max_util > 75:
            result["PROGRESSIVE_CONGESTION"] = max(result.get("PROGRESSIVE_CONGESTION", 0.0), 0.45)
            
        if max_loss > 15.0 and max_util > 90:
            result["CHAOS_MULTIVARIATE_ANOMALY"] = 0.85
            
        if not any(v > 0.0 for k, v in result.items() if k != "NORMAL"):
            result["NORMAL"] = 0.85
            result["LATENCY_DRIFT"] = 0.15
            
        return result

    def _save(self):
        path = os.path.join(MODEL_DIR, "ensemble_classifier.pkl")
        with open(path, "wb") as f:
            pickle.dump({
                "xgb": self.xgb, "rf": self.rf, "scaler": self.scaler,
                "feature_names": self._feature_names,
            }, f)

    def get_feature_importances(self) -> List[Tuple[str, float]]:
        if not self._fitted or self.rf is None:
            return []
        try:
            imp = self.rf.feature_importances_
            pairs = sorted(zip(self._feature_names, imp), key=lambda x: -x[1])
            return [(n, float(v)) for n, v in pairs[:10]]
        except Exception:
            return []


# ── Unified Predictive Engine ─────────────────────────────────────────────────

import math

class PredictiveEngine:
    """
    Main entry point for all predictions.
    Aggregates signals from all models into a ranked list of Prediction objects.
    """

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self.lstm = LSTMForecaster()
        self.prophet_forecaster = ProphetForecaster()
        self.graph_detector = GraphAnomalyDetector()
        self.anomaly_detector = AnomalyDetector()
        self.ensemble = EnsembleFaultClassifier()
        self._baselines_fitted = False

    def initialize(self):
        """Fit baselines from historical data in DB."""
        self._fit_latency_baselines()
        self._baselines_fitted = True
        print("[PredictiveEngine] Initialized with baseline telemetry")

    def _fit_latency_baselines(self):
        try:
            conn = sqlite3.connect(self.db_path)
            c = conn.cursor()
            pairs = [("br1-ce01","hub-pe01"), ("br2-ce01","hub-pe01"),
                     ("br3-ce01","hub-pe01"), ("hub-pe01","dc-p01")]
            for src, dst in pairs:
                c.execute("""SELECT rtt_ms FROM latency_metrics
                             WHERE src_device=? AND dst_device=? 
                             AND fault_label IS NULL
                             ORDER BY ts DESC LIMIT 500""", (src, dst))
                rows = [r[0] for r in c.fetchall()]
                if rows:
                    rows.reverse()
                    key = f"{src}→{dst}"
                    self.prophet_forecaster.fit_baseline(key, rows)
            conn.close()
        except Exception as e:
            print(f"[PredictiveEngine] Warning fitting baselines: {e}")

    def predict_all(self) -> List[Prediction]:
        """Run all models and return ranked predictions."""
        predictions = []
        snapshot = self._build_snapshot()

        # 1. Interface utilization (LSTM)
        topo = get_topology()
        for device_id, device in topo.devices.items():
            raw_series = self._get_util_series(device_id)
            if raw_series:
                # Scale percentages (0-100) to fractions (0-1) for the LSTM model
                util_series = [u / 100.0 for u in raw_series]
                bw = next(iter(device.interfaces.values())).bandwidth_mbps if device.interfaces else 100
                conf, tti, signals = self.lstm.predict_tti(util_series, bw)
                if conf > 0.4:
                    p = Prediction()
                    p.device_id = device_id
                    p.fault_type = "PROGRESSIVE_CONGESTION"
                    p.confidence = conf
                    p.tti_minutes = tti
                    p.contributing_signals = signals
                    p.affected_devices = [device_id, "hub-pe01"]
                    p.affected_services = ["VPN-CORP", "VPN-VOICE"]
                    p.model_source = "LSTM"
                    # Audit trail: record detection level and slope
                    p.detection_util_pct = round(util_series[-1] * 100, 1) if util_series else None
                    # Extract slope from signal string if present
                    slope_sig = next((s for s in signals if "slope" in s), None)
                    if slope_sig:
                        try:
                            p.trend_slope_per_min = float(slope_sig.split("slope_")[1].split("pct")[0])
                        except Exception:
                            pass
                    p.severity_from_confidence()
                    predictions.append(p)

        # 2. Latency drift (Prophet)
        for link_id, link in topo.links.items():
            src, dst = link.src_device, link.dst_device
            pair_key = f"{src}→{dst}"
            lat_series = self._get_latency_series(src, dst)
            if lat_series:
                conf, tti, signals = self.prophet_forecaster.predict(pair_key, lat_series)
                if conf > 0.4:
                    p = Prediction()
                    p.device_id = src
                    p.fault_type = "LATENCY_DRIFT"
                    p.confidence = conf
                    p.tti_minutes = tti
                    p.contributing_signals = signals
                    p.affected_devices = [src, dst]
                    p.affected_services = ["VoIP", "VPN-VOICE"]
                    p.model_source = "ProphetForecaster"
                    p.severity_from_confidence()
                    predictions.append(p)

        # 2.5 Graph Anomaly Detection
        graph_conf, graph_signals = self.graph_detector.detect_asymmetry(snapshot)
        if graph_conf > 0.5:
            p = Prediction()
            p.device_id = "network"
            p.fault_type = "ROUTING_INSTABILITY"
            p.confidence = graph_conf
            p.tti_minutes = None
            p.contributing_signals = graph_signals
            p.affected_devices = ["br3-ce01", "hub-pe01"]
            p.affected_services = ["VPN-CORP"]
            p.model_source = "GraphAnomalyDetector"
            p.severity_from_confidence()
            predictions.append(p)

        # 3. Anomaly detection (multivariate)
        if snapshot:
            features, _ = self.ensemble.build_features(snapshot)
            anomaly_score = self.anomaly_detector.score(features)
            if anomaly_score > 0.5:
                p = Prediction()
                p.device_id = "hub-pe01"
                p.fault_type = "CHAOS_MULTIVARIATE_ANOMALY"
                p.confidence = anomaly_score
                p.tti_minutes = None
                p.contributing_signals = [f"anomaly_score_{anomaly_score:.2f}"]
                p.affected_devices = list(snapshot.get("utilization", {}).keys())
                p.model_source = "IsolationForest"
                p.severity_from_confidence()
                predictions.append(p)

        # 4. Ensemble classification
        if snapshot:
            features, feature_names = self.ensemble.build_features(snapshot)
            proba = self.ensemble.predict_proba(features)
            for fault_cls, conf in proba.items():
                if fault_cls != "NORMAL" and conf > 0.45:
                    importances = self.ensemble.get_feature_importances()
                    p = Prediction()
                    p.device_id = "network"
                    p.fault_type = fault_cls
                    p.confidence = conf
                    p.tti_minutes = self._estimate_tti_ensemble(fault_cls, snapshot)
                    p.contributing_signals = [f"{n} ({v:.2f})" for n, v in importances[:5]]
                    p.affected_devices = self._get_affected_devices(fault_cls)
                    p.affected_services = ["VPN-CORP", "VPN-VOICE"]
                    p.model_source = "EnsembleClassifier"
                    p.severity_from_confidence()
                    predictions.append(p)

        # Tunnel health check
        tunnel_preds = self._check_tunnel_health(snapshot)
        predictions.extend(tunnel_preds)

        # Enrich with Explainable AI Layer (Evidence Chain & Historical Similarity)
        try:
            from models.causal_engine import get_causal_engine
            causal = get_causal_engine()
            for p in predictions:
                if p.fault_type == "NORMAL": continue
                p.evidence_chain = [f"✓ {s.replace('_', ' ').title()}" for s in p.contributing_signals]
                causes = causal.infer_root_cause(p.contributing_signals)
                if causes and causes[0]["confidence"] > 50:
                    p.evidence_chain.append(f"✓ Causal Engine matches: {causes[0]['cause']} ({causes[0]['confidence']}%)")
                # Look up real past incidents from RAG knowledge base
                try:
                    from llm.rag_pipeline import get_rag
                    rag = get_rag()
                    _, docs = rag.retrieve(p.fault_type.replace("_", " "), n_results=1)
                    if docs:
                        meta = docs[0].get("metadata", {})
                        src  = meta.get("source", "")
                        if src == "incident":
                            p.historical_similarity = f"Matches past incident — type: {meta.get('fault_type', p.fault_type)}"
                        elif src == "runbook":
                            p.historical_similarity = f"Runbook match: {meta.get('file', 'known procedure')}"
                        else:
                            p.historical_similarity = "Similar pattern found in knowledge base"
                    else:
                        p.historical_similarity = "No similar past incident on record"
                except Exception:
                    p.historical_similarity = "Incident lookup unavailable"
        except Exception as e:
            print(f"[PredictiveEngine] Warning enriching predictions: {e}")

        # Enrich with Exact Counts & Correlated Context
        try:
            from simulation.digital_twin import get_digital_twin
            from simulation.config_manager import get_config_manager
            dt = get_digital_twin()
            cm = get_config_manager()
            for p in predictions:
                if p.fault_type == "NORMAL": continue
                
                # Config Drift Correlation
                drift = cm.get_drift(p.device_id)
                drift_score = drift.get("drift_score", 0.0)
                if drift_score > 0:
                    p.correlated_context["Config Drift"] = f"Detected ({drift_score}%)"
                    p.correlated_context["config_drift_score"] = int(drift_score * 100)
                    p.evidence_chain.append(f"✓ Correlated: Config Drift of {drift_score}% detected on {p.device_id}")
                else:
                    p.correlated_context["Config Drift"] = "None"
                    p.correlated_context["config_drift_score"] = 0
                    
                # Digital Twin Impact Correlation
                impact = dt.get_impact_prediction(p.device_id)
                impacted_users = impact.get("total_users_affected", 0)
                
                p.exact_counts = {
                    "impacted_users": impacted_users,
                    "affected_devices_count": len(p.affected_devices),
                    "affected_services_count": len(p.affected_services)
                }
                
                
                p.correlated_context["Digital Twin Impact"] = f"{impacted_users} users across {len(p.affected_services)} services"
                
                # Dynamic recommendations
                if p.fault_type == 'BGP_ROUTE_FLAP':
                    p.recommended_actions = ['Check BGP neighbor state on affected router', 'Review route advertisements for instability', 'Verify MPLS LDP session health']
                elif p.fault_type == 'PROGRESSIVE_CONGESTION':
                    p.recommended_actions = ['Apply traffic shaping on saturated interface', 'Activate QoS EF class prioritization', 'Failover non-critical flows to alternate path']
                elif p.fault_type == 'MPLS_UNDERLAY_FAILURE':
                    p.recommended_actions = ['Verify LDP session on Hub→DC link', 'Check for RSVP-TE tunnel reroutes', 'Activate backup underlay path if available']
                elif p.fault_type == 'LATENCY_DRIFT':
                    p.recommended_actions = ['Inspect QoS markings on ingress interface', 'Check for microbursts on upstream links', 'Review jitter buffer on voice/video flows']
                else:
                    p.recommended_actions = ['Review device logs for anomalies', 'Check recent configuration changes', 'Run synthetic tests to verify impact']
        except Exception as e:
            print(f"[PredictiveEngine] Warning correlating context: {e}")

        # Sort by confidence
        predictions.sort(key=lambda x: x.confidence, reverse=True)
        return predictions

    def _build_snapshot(self) -> dict:
        """Extract recent DB telemetry for inference."""
        snap = {"utilization": {}, "latency": {}, "tunnels": {}}
        topo = get_topology()
        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            c = conn.cursor()
            
            since = int(time.time()) - 300
            
            # Utilization per device
            c.execute("""SELECT device_id, AVG(util_out_pct) as util_out, AVG(util_in_pct) as util_in, SUM(drops) as drops
                         FROM interface_metrics WHERE ts > ?
                         GROUP BY device_id""", (since,))
            for row in c.fetchall():
                snap["utilization"][row["device_id"]] = {
                    "util_out_pct": row["util_out"] or 0,
                    "util_in_pct": row["util_in"] or 0,
                    "drops": row["drops"] or 0,
                    "util_trend": 0.0,
                }

            # Latest latency per pair dynamically
            for link_id, link in topo.links.items():
                src, dst = link.src_device, link.dst_device
                key = f"{src}→{dst}"
                c.execute("""SELECT AVG(rtt_ms), AVG(jitter_ms), AVG(packet_loss_pct)
                             FROM latency_metrics WHERE src_device=? AND dst_device=? AND ts>?""",
                          (src, dst, since))
                row = c.fetchone()
                if row and row[0] is not None:
                    snap["latency"][key] = {
                        "rtt_ms": row[0], "jitter_ms": row[1] or 0,
                        "packet_loss_pct": row[2] or 0, "rtt_trend": 0.0,
                    }

            # Tunnel stats
            c.execute("""SELECT tunnel_id, state, AVG(packet_loss_pct), AVG(jitter_ms), MAX(rekey_pending)
                         FROM tunnel_metrics WHERE ts > ? GROUP BY tunnel_id""", (since,))
            for row in c.fetchall():
                snap["tunnels"][row[0]] = {
                    "state": row[1], "packet_loss_pct": row[2] or 0,
                    "jitter_ms": row[3] or 0, "rekey_pending": row[4] or 0,
                }

            # BGP state: if ANY state in the window is non-ESTABLISHED, mark network as unstable
            c.execute("""
                SELECT new_state 
                FROM bgp_events 
                WHERE ts > ? 
            """, (since,))
            
            snap["bgp_state"] = "ESTABLISHED"
            for r in c.fetchall():
                if r[0] != "ESTABLISHED":
                    snap["bgp_state"] = r[0]
                    break

            conn.close()
            return snap
        except Exception as e:
            print(f"[PredictiveEngine] Warning building snapshot: {e}")
            return None

    def _get_util_series(self, device_id: str, minutes: int = 60) -> List[float]:
        try:
            since = int(time.time()) - minutes * 60
            conn = sqlite3.connect(self.db_path)
            c = conn.cursor()
            c.execute("""SELECT AVG(util_out_pct) FROM interface_metrics
                         WHERE device_id=? AND ts>?
                         GROUP BY (ts/60) ORDER BY ts ASC""", (device_id, since))
            series = [r[0] for r in c if r[0] is not None]
            conn.close()
            return series
        except Exception:
            return []

    def _get_latency_series(self, src: str, dst: str, minutes: int = 60) -> List[float]:
        try:
            since = int(time.time()) - minutes * 60
            conn = sqlite3.connect(self.db_path)
            c = conn.cursor()
            c.execute("""SELECT rtt_ms FROM latency_metrics
                         WHERE src_device=? AND dst_device=? AND ts>?
                         ORDER BY ts ASC""", (src, dst, since))
            series = [r[0] for r in c if r[0] is not None]
            conn.close()
            return series
        except Exception:
            return []

    def _check_tunnel_health(self, snapshot: Optional[dict]) -> List[Prediction]:
        preds = []
        if not snapshot:
            return preds
        for tun_key, stats in snapshot.get("tunnels", {}).items():
            if stats.get("packet_loss_pct", 0) > LOSS_THRESHOLD_PCT:
                p = Prediction()
                p.device_id = f"{tun_key}-ce01"
                p.fault_type = "TUNNEL_DEGRADATION"
                loss = stats["packet_loss_pct"]
                p.confidence = min(0.90, 0.50 + loss * 0.04)
                p.tti_minutes = None
                p.contributing_signals = [
                    f"tunnel_loss_{loss:.1f}pct",
                    f"tunnel_jitter_{stats.get('jitter_ms',0):.1f}ms",
                ]
                p.affected_devices = [f"{tun_key}-ce01", "hub-pe01"]
                p.affected_services = ["VPN-CORP", "IPSec"]
                p.model_source = "TunnelMonitor"
                p.severity_from_confidence()
                preds.append(p)
            if stats.get("rekey_pending", 0):
                p = Prediction()
                p.device_id = f"{tun_key}-ce01"
                p.fault_type = "TUNNEL_REKEY_ANOMALY"
                p.confidence = 0.55
                p.contributing_signals = ["rekey_pending"]
                p.affected_devices = [f"{tun_key}-ce01", "hub-pe01"]
                p.model_source = "TunnelMonitor"
                p.severity = "LOW"
                preds.append(p)
        return preds

    def _estimate_tti_ensemble(self, fault_type: str, snapshot: dict) -> Optional[float]:
        if fault_type == "PROGRESSIVE_CONGESTION":
            utils = [v.get("util_out_pct", 0) for v in snapshot.get("utilization", {}).values()]
            max_util = max(utils) if utils else 0
            if max_util < 95:
                return round((95 - max_util) / max(1, max_util - 75) * 2, 1)
        elif fault_type == "LATENCY_DRIFT":
            # Derive TTI from actual RTT trend: every 5ms above baseline ≈ 1 min to SLA threshold
            rtts = [v.get("rtt_ms", 0) for v in snapshot.get("latency", {}).values()]
            if rtts:
                max_rtt = max(rtts)
                baseline_rtt = 15.0   # ms — expected normal RTT
                sla_breach   = 50.0   # ms — SLA threshold
                if max_rtt > baseline_rtt:
                    rate = max(0.1, max_rtt - baseline_rtt)  # ms above baseline
                    tti  = round((sla_breach - max_rtt) / rate, 1) if max_rtt < sla_breach else 0.5
                    return max(0.5, tti)
            return None
        return None

    def _get_affected_devices(self, fault_type: str) -> List[str]:
        mapping = {
            "PROGRESSIVE_CONGESTION": ["br2-ce01", "hub-pe01"],
            "BGP_ROUTE_FLAP": ["br3-ce01", "hub-pe01", "dc-pe01"],
            "MPLS_UNDERLAY_FAILURE": ["hub-pe01", "dc-p01"],
            "LATENCY_DRIFT": ["br1-ce01", "hub-pe01"],
            "POLICY_DRIFT": ["hub-pe01"],
        }
        return mapping.get(fault_type, ["hub-pe01"])


# Singleton instance
_engine: Optional[PredictiveEngine] = None

def get_engine() -> PredictiveEngine:
    global _engine
    if _engine is None:
        _engine = PredictiveEngine()
    return _engine


if __name__ == "__main__":
    print("Testing PredictiveEngine with mock data...")
    engine = PredictiveEngine()
    preds = engine.predict_all()
    print(f"Predictions: {len(preds)}")
    for p in preds:
        print(f"  [{p.severity}] {p.fault_type} on {p.device_id} "
              f"(conf={p.confidence:.2f}, TTI={p.tti_minutes}min)")
