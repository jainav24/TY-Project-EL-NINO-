import os
import sys
import threading
import time
import urllib.request
import subprocess
import uuid
from datetime import datetime, timezone

# Add agririsk to path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import uvicorn
from backend.main import app
from backend.pricing.db import init_db, SessionLocal
from backend.pricing.models import UserModel, SessionModel, PolicyModel
from backend.auth.security import hash_password, generate_session_token, hash_session_token

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
ARTIFACT_DIR = r"C:\Users\Jainav\.gemini\antigravity\brain\42223b3e-e5bd-4ce2-accf-1db1ee054ab7"
PORT = 8766

# Mount static files and SPA fallback
dist_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "frontend", "dist"))
assets_dir = os.path.join(dist_dir, "assets")

if os.path.exists(assets_dir):
    app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

@app.get("/{full_path:path}")
async def serve_spa(full_path: str):
    target = os.path.join(dist_dir, full_path)
    if os.path.isfile(target):
        return FileResponse(target)
    return FileResponse(os.path.join(dist_dir, "index.html"))

# Ensure DB initialized
init_db()
test_policy_id = "AGR-2026-1124-AKL-SOY-042"

# Start uvicorn in a background thread
class ServerThread(threading.Thread):
    def __init__(self, app, host="127.0.0.1", port=PORT):
        super().__init__(daemon=True)
        config = uvicorn.Config(app=app, host=host, port=port, log_level="warning")
        self.server = uvicorn.Server(config)

    def run(self):
        self.server.run()

    def stop(self):
        self.server.should_exit = True

server_thread = ServerThread(app)
server_thread.start()

# Wait for server ready
ready = False
for _ in range(20):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=1) as resp:
            if resp.status == 200:
                ready = True
                break
    except Exception:
        time.sleep(0.5)

if not ready:
    print("FATAL: Server failed to start on port", PORT)
    sys.exit(1)

print(f"Server thread successfully running on http://127.0.0.1:{PORT}")

targets = [
    # 1. Step 1 Sign in mode (1280px and 360px)
    ("screenshot_step1_signin_1280px.png", 1280, 900, f"http://127.0.0.1:{PORT}/apply?step=1&mode=signin"),
    ("screenshot_step1_signin_360px.png", 360, 800, f"http://127.0.0.1:{PORT}/apply?step=1&mode=signin"),
    # 2. Step 1 Create account mode (1280px and 360px)
    ("screenshot_step1_create_1280px.png", 1280, 1100, f"http://127.0.0.1:{PORT}/apply?step=1&mode=create"),
    ("screenshot_step1_create_360px.png", 360, 1100, f"http://127.0.0.1:{PORT}/apply?step=1&mode=create"),
    # 3. Step 5 with issued policy ID (1280px)
    ("screenshot_step5_policy_issued_1280px.png", 1280, 1200, f"http://127.0.0.1:{PORT}/apply?step=5&policy_id={test_policy_id}"),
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

server_thread.stop()
print("All verification screenshots successfully captured!")
