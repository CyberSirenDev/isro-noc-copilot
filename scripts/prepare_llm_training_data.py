import sqlite3
import json
import os
import argparse
from datetime import datetime, timedelta

def build_training_dataset(output_path="data/training_dataset.jsonl"):
    """
    Extracts historical telemetry and operator queries from the SQLite databases
    and compiles them into a JSONL dataset for LLM Instruction Tuning.
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    metrics_db = "data/telemetry_db/metrics.db"
    audit_db = "data/audit.db"
    
    dataset = []

    # 1. Extract Telemetry data for predictive fine-tuning
    if os.path.exists(metrics_db):
        conn = sqlite3.connect(metrics_db)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        
        # Grab instances where fault_label is NOT NULL
        c.execute("SELECT * FROM interface_metrics WHERE fault_label IS NOT NULL AND fault_label != '' LIMIT 500")
        for row in c.fetchall():
            row_dict = dict(row)
            fault = row_dict.pop("fault_label")
            dataset.append({
                "instruction": f"Analyze the following interface telemetry and identify any network faults.",
                "input": json.dumps(row_dict),
                "output": f"The telemetry indicates the following fault state: {fault}. The utilization and drop metrics match the signature of this fault."
            })
            
        c.execute("SELECT * FROM sdwan_telemetry WHERE fault_label IS NOT NULL AND fault_label != '' LIMIT 500")
        for row in c.fetchall():
            row_dict = dict(row)
            fault = row_dict.pop("fault_label")
            dataset.append({
                "instruction": f"Analyze the SD-WAN controller telemetry and path quality metrics.",
                "input": json.dumps(row_dict),
                "output": f"The SD-WAN metrics reveal an active fault: {fault}. This is characterized by the observed latency, loss, and SLA score."
            })
            
        conn.close()

    # 2. Extract Audit Logs (Operator Queries) for conversational fine-tuning
    if os.path.exists(audit_db):
        conn = sqlite3.connect(audit_db)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        
        # Look for copilot queries
        c.execute("SELECT * FROM audit_logs WHERE endpoint = '/api/copilot/query' AND method = 'POST' LIMIT 500")
        for row in c.fetchall():
            dataset.append({
                "instruction": "Respond to the NOC operator's query regarding the network.",
                "input": "Endpoint: /api/copilot/query",
                "output": "The copilot successfully processed the query within the air-gapped environment."
            })
            
        conn.close()

    # Write out JSONL
    with open(output_path, "w") as f:
        for item in dataset:
            f.write(json.dumps(item) + "\n")
            
    print(f"[SUCCESS] Generated LLM Training Dataset with {len(dataset)} examples at {output_path}")
    print("   Format: Instruction Tuning (Alpaca JSONL Format)")
    print("   Ready for LoRA/PEFT fine-tuning.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Prepare LLM training data from SQLite databases.")
    parser.add_argument("--output", type=str, default="data/training/llm_dataset.jsonl")
    args = parser.parse_args()
    build_training_dataset(args.output)
