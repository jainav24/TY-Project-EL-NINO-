import os
import subprocess
import sys
import time
import urllib.request
import uuid

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
ARTIFACT_DIR = r"C:\Users\Jainav\.gemini\antigravity\brain\42223b3e-e5bd-4ce2-accf-1db1ee054ab7"

# 1. Start backend server (Uvicorn)
print("Starting backend uvicorn server...")
backend_proc = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "backend.main:app", "--port", "8000"],
    cwd="agririsk",
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
)

# 2. Start frontend dev server (Vite)
print("Starting frontend vite dev server...")
frontend_proc = subprocess.Popen(
    ["npm", "run", "dev"],
    cwd="agririsk/frontend",
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    shell=True,
)

def wait_for_url(url, timeout=20):
    start = time.time()
    while time.time() - start < timeout:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False

try:
    print("Waiting for servers to become ready...")
    if not wait_for_url("http://localhost:8000/api/health", timeout=15):
        print("Backend failed to start in time!")
    if not wait_for_url("http://localhost:5173", timeout=15):
        print("Frontend failed to start in time!")

    # Create a custom user-added scheme via API so it exists in DB for screenshot (d)
    custom_scheme_id = None
    try:
        import json
        req_data = json.dumps({
            "name": "Vidarbha Water Resilience Scheme",
            "type": "government",
            "share_percent": 42.0,
            "description": "Custom pilot subvention for micro-irrigation adopters",
        }).encode("utf-8")
        req = urllib.request.Request(
            "http://localhost:8000/api/schemes",
            data=req_data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode())
            custom_scheme_id = data.get("id")
            print(f"Created custom scheme: {custom_scheme_id}")
    except Exception as exc:
        print(f"Could not create custom scheme: {exc}")

    targets = [
        ("screenshot_step3_none_1280px.png", 1280, 950, "http://localhost:5173/apply?step=3"),
        ("screenshot_step3_g4_p1_1280px.png", 1280, 950, "http://localhost:5173/apply?step=3&gov=G4&priv=P1"),
        ("screenshot_step3_warning_1280px.png", 1280, 950, "http://localhost:5173/apply?step=3&gov=G10&priv=P10"),
        ("screenshot_step3_custom_scheme_1280px.png", 1280, 950, f"http://localhost:5173/apply?step=3&gov={custom_scheme_id or 'G1'}&priv=P1"),
        ("screenshot_step3_360px.png", 360, 800, "http://localhost:5173/apply?step=3"),
    ]

    for filename, w, h, url in targets:
        out_path = os.path.join(ARTIFACT_DIR, filename)
        cmd = [
            CHROME,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            f"--window-size={w},{h}",
            f"--screenshot={out_path}",
            url,
        ]
        print(f"Capturing {filename} ({w}x{h}) from {url}...")
        subprocess.run(cmd, check=True)
        time.sleep(1.5)
        if os.path.exists(out_path):
            size_kb = os.path.getsize(out_path) / 1024
            print(f"-> Saved {filename} ({size_kb:.1f} KB)")
        else:
            print(f"-> FAILED: {filename}")

finally:
    print("Terminating dev servers...")
    backend_proc.terminate()
    frontend_proc.terminate()
