#!/usr/bin/env python3
"""
cli.py - Command Line Interface for NOC Copilot
"""

import argparse
import sys
import os
import json

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(PROJECT_ROOT)

if sys.stdout.encoding.lower() != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except AttributeError:
        pass


def investigate(args):
    from llm.investigator import get_investigator
    inv = get_investigator()
    print(f"\n🔍 Investigating: '{args.query}'...\n")
    res = inv.investigate(args.query)
    print(f"===========================================================")
    print(f"INCIDENT:   {res['incident']}")
    print(f"ROOT CAUSE: {res['root_cause']}")
    print(f"CONFIDENCE: {res['confidence']}%")
    print(f"===========================================================\n")
    print("EVIDENCE CHAIN:")
    for e in res['evidence']:
        print(f"  {e}")
    print("\nRECOMMENDED ACTION:")
    print(f"  {res['recommended']}\n")

def twin(args):
    from simulation.digital_twin import get_digital_twin
    dt = get_digital_twin()
    print(f"\n🌐 Querying Digital Twin for impact of failure at: {args.impact}...\n")
    res = dt.get_impact_prediction(args.impact)
    print(json.dumps(res, indent=2))
    print()

def config(args):
    from simulation.config_manager import get_config_manager
    cm = get_config_manager()
    print(f"\n📜 Checking Config Intelligence for device: {args.drift}...\n")
    if not cm.get_drift(args.drift).get("drift_detected"):
        cm.simulate_drift(args.drift, {"qos_policy": {"class_EF": {"priority": False, "bandwidth_pct": 20}}})
    res = cm.get_drift(args.drift)
    print(json.dumps(res, indent=2))
    print()

def start_server(args):
    import uvicorn
    print("\n🚀 Starting NOC Copilot Dashboard Server...\n")
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=False)

def main():
    parser = argparse.ArgumentParser(description="NOC Copilot - Air-Gapped Network AI")
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    subparsers.required = True

    # investigate
    parser_inv = subparsers.add_parser("investigate", help="Run autonomous investigation")
    parser_inv.add_argument("query", type=str, help="Natural language query (e.g. 'why is branch-2 slow?')")
    parser_inv.set_defaults(func=investigate)

    # twin
    parser_twin = subparsers.add_parser("twin", help="Query the Network Digital Twin")
    parser_twin.add_argument("--impact", type=str, required=True, help="Simulate failure at device/node (e.g., 'hub-pe01')")
    parser_twin.set_defaults(func=twin)

    # config
    parser_config = subparsers.add_parser("config", help="Configuration Intelligence")
    parser_config.add_argument("--drift", type=str, required=True, help="Check drift for device (e.g., 'hub-pe01')")
    parser_config.set_defaults(func=config)

    # start-server
    parser_serve = subparsers.add_parser("start-server", help="Start the FastAPI backend server")
    parser_serve.set_defaults(func=start_server)

    args = parser.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()
