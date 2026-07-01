"""
setup.py — One-Click Setup Script

Installs all dependencies, generates training data, trains ML models,
builds the RAG knowledge base index, and starts the platform.

Usage:
  python setup.py              # Full setup + start
  python setup.py --skip-train # Skip ML training (use existing models)
  python setup.py --data-only  # Generate data only
"""

import subprocess
import sys
import os
import argparse
import time

BANNER = r"""
╔═══════════════════════════════════════════════════════════════════╗
║      NOC COPILOT — Air-Gapped Predictive Analytics Platform       ║
║          Problem Statement 13 · ISRO Hackathon 2026               ║
╚═══════════════════════════════════════════════════════════════════╝
"""

def run(cmd, desc="", check=True, shell=True):
    print(f"\n{'='*60}")
    print(f"  {desc or cmd}")
    print(f"{'='*60}")
    result = subprocess.run(cmd, shell=shell, check=False)
    if check and result.returncode != 0:
        print(f"  ⚠️  Command failed (code {result.returncode}) — continuing...")
    return result.returncode == 0

def check_python():
    v = sys.version_info
    if v < (3, 9):
        print(f"❌ Python 3.9+ required. Found: {v.major}.{v.minor}")
        sys.exit(1)
    print(f"✅ Python {v.major}.{v.minor}.{v.micro}")

def install_deps():
    print("\n📦 Installing Python dependencies...")
    run(f"{sys.executable} -m pip install -q --upgrade pip", "Upgrading pip")
    run(f"{sys.executable} -m pip install -q -r requirements.txt", "Installing requirements")
    # Try optional deps
    run(f"{sys.executable} -m pip install -q scikit-learn pandas numpy", "Core ML libs")

def install_frontend():
    if not os.path.exists("frontend/node_modules"):
        print("\n🎨 Installing frontend dependencies...")
        run("npm install --prefix frontend", "npm install")
    else:
        print("\n🎨 Frontend deps already installed")

def generate_data():
    print("\n🔧 Generating synthetic training data (72h)...")
    os.makedirs("data/training", exist_ok=True)
    os.makedirs("data/telemetry_db", exist_ok=True)
    os.makedirs("data/models_saved", exist_ok=True)
    os.makedirs("data/vector_db", exist_ok=True)
    os.makedirs("data/llm_model", exist_ok=True)
    result = run(f"{sys.executable} -m simulation.data_generator 72", "Generating 72h dataset")
    return result

def train_models():
    print("\n🧠 Training ML models...")
    result = run(f"{sys.executable} -m models.model_trainer --skip-generate", "Training models")
    return result

def build_rag_index():
    print("\n🔍 Building RAG vector index...")
    script = """
import sys, os
sys.path.insert(0, '.')
from llm.rag_pipeline import RAGPipeline
rag = RAGPipeline()
rag.rebuild_index()
print(f"Index built: {rag.store.count()} documents")
"""
    result = subprocess.run([sys.executable, "-c", script], check=False)
    return result.returncode == 0

def start_platform():
    print("\n" + "="*60)
    print("  🚀 Starting NOC Copilot Platform")
    print("="*60)
    print("\n  Starting services:")
    print("  1. FastAPI backend   → http://localhost:8000")
    print("  2. API docs          → http://localhost:8000/api/docs")
    print("  3. React dashboard   → http://localhost:3000")
    print("\n  Press Ctrl+C to stop all services\n")

    import threading

    def run_backend():
        subprocess.run([sys.executable, "-m", "uvicorn", "backend.main:app",
                        "--host", "0.0.0.0", "--port", "8000", "--reload"],
                       check=False)

    def run_frontend():
        time.sleep(2)
        subprocess.run("npm run dev --prefix frontend", shell=True, check=False)

    t_backend  = threading.Thread(target=run_backend,  daemon=True)
    t_frontend = threading.Thread(target=run_frontend, daemon=True)

    t_backend.start()
    t_frontend.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n\n  Shutting down NOC Copilot Platform...")


def main():
    print(BANNER)
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-train",    action="store_true", help="Skip ML model training")
    parser.add_argument("--skip-frontend", action="store_true", help="Skip frontend install")
    parser.add_argument("--data-only",     action="store_true", help="Generate data and exit")
    parser.add_argument("--no-start",      action="store_true", help="Setup only, don't start")
    args = parser.parse_args()

    check_python()
    install_deps()

    if not args.skip_frontend:
        install_frontend()

    data_ok = generate_data()

    if not args.data_only:
        if not args.skip_train:
            if data_ok:
                train_models()
            else:
                print("\n⚠️  Skipping model training (data generation failed)")
        build_rag_index()

    if args.data_only or args.no_start:
        print("\n✅ Setup complete!")
        return

    print("\n" + "="*60)
    print("  ✅ Setup complete!")
    print("="*60)
    start_platform()


if __name__ == "__main__":
    main()
