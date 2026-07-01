"""
continuous_learning.py — Automated AI Improvement Engine

Periodically runs in the background to:
1. Retrain the EnsembleFaultClassifier and AnomalyDetector on new telemetry data.
2. Ingest operator audit logs and new JSONL datasets into the LLM's RAG memory.
"""

import time
import os
import json
import sqlite3
import numpy as np
import threading
from datetime import datetime

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from models.predictive_engine import get_engine, DB_PATH
from llm.rag_pipeline import get_rag

class ContinuousLearningEngine:
    def __init__(self, interval_hours: int = 24):
        self.interval_hours = interval_hours
        self._running = False
        self._thread = None
        self.last_trained = None

    def start(self):
        if self._running: return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        print(f"[ContinuousLearning] Engine started. Cycle interval: {self.interval_hours} hours.")

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)

    def _run_loop(self):
        # Initial wait so we don't block server startup heavily
        time.sleep(30)
        while self._running:
            try:
                self.trigger_training_cycle()
            except Exception as e:
                print(f"[ContinuousLearning] Error in training loop: {e}")
            
            # Wait for next cycle
            sleep_time = self.interval_hours * 3600
            for _ in range(int(sleep_time / 10)):
                if not self._running: break
                time.sleep(10)

    def trigger_training_cycle(self):
        """Forces an immediate training cycle."""
        print("[ContinuousLearning] Starting automated training cycle...")
        
        # 1. Train ML Models
        self._train_predictive_models()
        
        # 2. Ingest RAG Knowledge
        self._ingest_rag_data()
        
        self.last_trained = datetime.now().isoformat()
        print(f"[ContinuousLearning] Cycle complete at {self.last_trained}")
        
    def _train_predictive_models(self):
        engine = get_engine()
        # Create fresh models to train
        ensemble = engine.ensemble
        anomaly = engine.anomaly_detector
        
        # We need historical snapshots and labels.
        # This is a simplified extraction of historical windows for training.
        try:
            conn = sqlite3.connect(DB_PATH)
            conn.row_factory = sqlite3.Row
            c = conn.cursor()
            
            # Get distinct timestamps where we have data
            c.execute("SELECT DISTINCT ts, fault_label FROM interface_metrics ORDER BY ts DESC LIMIT 1000")
            rows = c.fetchall()
            
            X_list = []
            y_list = []
            
            for row in rows:
                ts = row["ts"]
                label = row["fault_label"] or "NORMAL"
                # Mock a snapshot structure to use the engine's feature builder
                snapshot = {
                    "utilization": {},
                    "latency": {},
                    "tunnels": {},
                    "bgp_state": "ESTABLISHED",
                    "hour": datetime.fromtimestamp(ts).hour
                }
                
                # Interface
                c.execute("SELECT device_id, util_out_pct, util_in_pct, drops FROM interface_metrics WHERE ts=?", (ts,))
                for i_row in c.fetchall():
                    snapshot["utilization"][i_row["device_id"]] = {
                        "util_out_pct": i_row["util_out_pct"],
                        "util_in_pct": i_row["util_in_pct"],
                        "drops": i_row["drops"],
                        "util_trend": 0.0
                    }
                    
                # Latency
                c.execute("SELECT src_device, dst_device, rtt_ms, jitter_ms, packet_loss_pct FROM latency_metrics WHERE ts=?", (ts,))
                for l_row in c.fetchall():
                    skey = f"{l_row['src_device']}→{l_row['dst_device']}".replace("ce01→", "").replace("-pe01","").replace("-ce01","")
                    snapshot["latency"][skey] = {
                        "rtt_ms": l_row["rtt_ms"],
                        "jitter_ms": l_row["jitter_ms"],
                        "packet_loss_pct": l_row["packet_loss_pct"],
                        "rtt_trend": 0.0
                    }
                    
                # Tunnels
                c.execute("SELECT tunnel_id, state, packet_loss_pct, jitter_ms, rekey_pending FROM tunnel_metrics WHERE ts=?", (ts,))
                for t_row in c.fetchall():
                    tkey = t_row["tunnel_id"].replace("tunnel-","").replace("-hub","")
                    snapshot["tunnels"][tkey] = {
                        "state": t_row["state"],
                        "packet_loss_pct": t_row["packet_loss_pct"],
                        "jitter_ms": t_row["jitter_ms"],
                        "rekey_pending": t_row["rekey_pending"]
                    }
                
                # Build features
                features, _ = ensemble.build_features(snapshot)
                X_list.append(features)
                y_list.append(label)
                
            conn.close()
            
            if X_list:
                X = np.array(X_list)
                y = np.array(y_list)
                
                print(f"[ContinuousLearning] Training Ensemble & Anomaly on {len(X)} samples...")
                ensemble.fit(X, y)
                anomaly.fit(X)
                print("[ContinuousLearning] Predictive ML models updated and saved.")
                
        except Exception as e:
            print(f"[ContinuousLearning] Failed to train models: {e}")


    def _ingest_rag_data(self):
        # Parse the JSONL dataset and ingest into RAG Memory
        dataset_path = "data/training/llm_dataset.jsonl"
        if not os.path.exists(dataset_path):
            return
            
        print("[ContinuousLearning] Ingesting new RAG knowledge...")
        rag = get_rag()
        
        docs_to_add = []
        try:
            with open(dataset_path, "r") as f:
                lines = f.readlines()
                for idx, line in enumerate(lines):
                    data = json.loads(line)
                    text = f"Instruction: {data.get('instruction')}\nInput: {data.get('input')}\nOutput: {data.get('output')}"
                    
                    doc = {
                        "id": f"autolearn_dataset_{idx}",
                        "text": text[:3000],  # cap length to avoid embedding limit
                        "metadata": {"source": "continuous_learning", "type": "dataset"}
                    }
                    docs_to_add.append(doc)
                    
            if docs_to_add:
                # Add in batches
                batch_size = 50
                for i in range(0, len(docs_to_add), batch_size):
                    batch = docs_to_add[i:i+batch_size]
                    texts = [d["text"] for d in batch]
                    emb = rag.embedder.encode(texts)
                    rag.store.add_documents(batch, emb)
                    
                print(f"[ContinuousLearning] Successfully ingested {len(docs_to_add)} examples into RAG Vector DB.")
        except Exception as e:
            print(f"[ContinuousLearning] Failed to ingest RAG data: {e}")

_cle_engine = None
def get_continuous_learning_engine() -> ContinuousLearningEngine:
    global _cle_engine
    if _cle_engine is None:
        _cle_engine = ContinuousLearningEngine(interval_hours=24) # run daily
    return _cle_engine
