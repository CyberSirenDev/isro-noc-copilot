"""
model_downloader.py — One-Time LLM Model Download Script (with Resume Support)

Downloads the Mistral 7B Instruct GGUF model (quantized Q4_K_M)
for local air-gapped deployment.

Supports RESUMABLE downloads — if the connection drops, re-run the
script and it will continue from where it left off.

Run ONCE before air-gapping the system:
  python llm/model_downloader.py

Model: Mistral 7B Instruct v0.2 (Q4_K_M) — ~4.37 GB
Source: huggingface.co/TheBloke/Mistral-7B-Instruct-v0.2-GGUF

After download, the system runs fully offline with zero outbound connections.
"""

import os
import sys
import time
import urllib.request

if sys.stdout.encoding.lower() != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except AttributeError:
        pass

MODEL_DIR  = "data/llm_model"
MODEL_NAME = "mistral-7b-instruct-v0.2.Q4_K_M.gguf"
MODEL_URL  = "https://huggingface.co/TheBloke/Mistral-7B-Instruct-v0.2-GGUF/resolve/main/mistral-7b-instruct-v0.2.Q4_K_M.gguf"
MODEL_SIZE_BYTES = 4_368_439_584  # exact expected size

PHI3_NAME = "Phi-3-mini-4k-instruct-q4.gguf"
PHI3_URL  = "https://huggingface.co/microsoft/Phi-3-mini-4k-instruct-gguf/resolve/main/Phi-3-mini-4k-instruct-q4.gguf"
PHI3_SIZE_BYTES = 2_200_000_000

os.makedirs(MODEL_DIR, exist_ok=True)


def format_size(b):
    return f"{b/1e9:.2f} GB" if b >= 1e9 else f"{b/1e6:.0f} MB"


def get_remote_size(url):
    """Get the total file size from the server using a HEAD request."""
    try:
        req = urllib.request.Request(url, method='HEAD')
        with urllib.request.urlopen(req, timeout=15) as r:
            return int(r.headers.get('Content-Length', 0))
    except Exception:
        return 0


def download_resumable(url: str, dest: str, expected_size: int):
    """
    Download with HTTP Range support for resuming interrupted downloads.
    If a partial file exists, it resumes from where it stopped.
    """
    existing_bytes = 0
    if os.path.exists(dest):
        existing_bytes = os.path.getsize(dest)
        if existing_bytes >= expected_size:
            print(f"\n✅ File already complete: {dest} ({format_size(existing_bytes)})")
            return True
        print(f"\n⏩  Resuming download from {format_size(existing_bytes)} / {format_size(expected_size)}")

    print(f"\nDownloading: {os.path.basename(dest)}")
    print(f"Destination: {dest}")
    print(f"Total size:  {format_size(expected_size)}")
    if existing_bytes == 0:
        print("This is a one-time download for air-gapped deployment.\n")

    headers = {}
    if existing_bytes > 0:
        headers['Range'] = f'bytes={existing_bytes}-'

    req = urllib.request.Request(url, headers=headers)

    max_retries = 5
    for attempt in range(1, max_retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                chunk_size = 1024 * 1024  # 1 MB chunks
                downloaded = existing_bytes
                start_time = time.time()

                with open(dest, 'ab' if existing_bytes > 0 else 'wb') as f:
                    while True:
                        chunk = response.read(chunk_size)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)

                        # Progress bar
                        elapsed = time.time() - start_time
                        speed = (downloaded - existing_bytes) / elapsed if elapsed > 0 else 0
                        pct = min(100, int(downloaded * 100 / expected_size))
                        bar  = '\u2588' * (pct // 2) + '\u2591' * (50 - pct // 2)
                        eta  = int((expected_size - downloaded) / speed) if speed > 0 else 0
                        eta_str = f"{eta//60}m{eta%60:02d}s" if eta > 0 else "almost done"
                        spd_str = f"{speed/1e6:.1f} MB/s"
                        print(
                            f"\r  [{bar}] {pct}%  "
                            f"{format_size(downloaded)}/{format_size(expected_size)}  "
                            f"{spd_str}  ETA {eta_str}    ",
                            end='', flush=True
                        )

            final_size = os.path.getsize(dest)
            if final_size >= expected_size * 0.99:   # allow 1% tolerance
                print(f"\n\n✅ Downloaded: {os.path.basename(dest)} ({format_size(final_size)})")
                return True
            else:
                print(f"\n⚠️  Incomplete ({format_size(final_size)}). Retrying... ({attempt}/{max_retries})")
                existing_bytes = final_size
                headers['Range'] = f'bytes={existing_bytes}-'
                req = urllib.request.Request(url, headers=headers)

        except Exception as e:
            existing_bytes = os.path.getsize(dest) if os.path.exists(dest) else 0
            print(f"\n⚠️  Connection dropped at {format_size(existing_bytes)}: {e}")
            if attempt < max_retries:
                wait = attempt * 5
                print(f"   Retrying in {wait}s... (attempt {attempt}/{max_retries})")
                time.sleep(wait)
                headers['Range'] = f'bytes={existing_bytes}-'
                req = urllib.request.Request(url, headers=headers)
            else:
                print(f"\n❌ Failed after {max_retries} attempts.")
                return False

    return False


def main():
    print("=" * 60)
    print("  NOC Copilot — LLM Model Downloader (Resume-Enabled)")
    print("=" * 60)

    print("\nAvailable models:")
    print(f"  [1] Mistral 7B Instruct Q4_K_M  (~4.37 GB) — Recommended")
    print(f"      Best quality, requires 8+ GB RAM")
    print(f"  [2] Phi-3 Mini 4K Q4             (~2.2 GB)  — Faster/smaller")
    print(f"      Good for limited RAM (4 GB)")
    print()

    choice = "1"

    if choice == "2":
        name, url, expected = PHI3_NAME, PHI3_URL, PHI3_SIZE_BYTES
    else:
        name, url, expected = MODEL_NAME, MODEL_URL, MODEL_SIZE_BYTES

    dest = os.path.join(MODEL_DIR, name)

    # Check if already fully downloaded
    if os.path.exists(dest):
        fsize = os.path.getsize(dest)
        if fsize >= expected * 0.99:
            print(f"\n✅ Model already complete: {dest} ({format_size(fsize)})")
            print("   System is ready for offline inference.")
            return
        else:
            print(f"\n⏩  Partial file found: {format_size(fsize)} of {format_size(expected)}")
            print("   Resuming download automatically...")
    else:
        print(f"\nWill download {name} ({format_size(expected)})")
        print("⚠️  This is a one-time operation — system runs fully offline after this.")

    success = download_resumable(url, dest, expected)

    if success:
        print(f"\n{'=' * 60}")
        print(f"  ✅ Model ready for air-gapped offline use!")
        print(f"  Path: {dest}")
        print(f"\n  Restart the backend server to activate LLM mode:")
        print(f"    .\\venv\\Scripts\\noc-copilot start-server")
        print(f"{'=' * 60}")
    else:
        print("\nFallback: System will use rule-based copilot (no LLM required).")
        print("The rule-based mode provides structured NOC responses without neural inference.")
        print(f"\nTip: The partial file is kept at {dest}")
        print("     Re-run this script to resume where it left off.")


if __name__ == "__main__":
    main()
