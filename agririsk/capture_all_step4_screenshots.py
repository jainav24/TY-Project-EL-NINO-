import os
import sys
import threading
import time
import urllib.request
import subprocess
from datetime import datetime, timezone

# Add agririsk to path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import uvicorn
from backend.main import app
from backend.pricing.db import init_db, SessionLocal
from backend.pricing.models import UserModel
from backend.auth.security import hash_password

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
ARTIFACT_DIR = r"C:\Users\Jainav\.gemini\antigravity\brain\42223b3e-e5bd-4ce2-accf-1db1ee054ab7"
PORT = 8769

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

# Ensure DB initialized with demo user
init_db()
db = SessionLocal()
try:
    user = db.query(UserModel).filter(UserModel.email == "farmer_demo@example.com").first()
    if not user:
        user = UserModel(
            name="तुकाराम शिंदे",
            email="farmer_demo@example.com",
            password_hash=hash_password("DemoPassword123!"),
            role="farmer",
            consent_at=datetime.now(timezone.utc),
            consent_text_version="v1.0",
            age=45,
            gender="Male",
            mobile="9876543210",
            preferred_language="mr",
            land_reference="Gat No. 142/2, Akola",
        )
        db.add(user)
        db.commit()
finally:
    db.close()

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
for _ in range(25):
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
    # 1. PMFME only (1280px)
    ("screenshot_step4_pmfme_only.png", 1280, 3000, f"http://127.0.0.1:{PORT}/apply?step=4&gov=LG6"),
    # 2. No scheme (1280px)
    ("screenshot_step4_no_scheme.png", 1280, 3000, f"http://127.0.0.1:{PORT}/apply?step=4"),
    # 3. PM-KISAN + Mahindra (warning, 1280px)
    ("screenshot_step4_warning_pmkisan_mahindra.png", 1280, 3200, f"http://127.0.0.1:{PORT}/apply?step=4&gov=LG4&priv=LP4"),
    # 4. PM-KMY + Tata Trusts (100%, 1280px)
    ("screenshot_step4_pmkmy_tatatrusts_100pct.png", 1280, 3000, f"http://127.0.0.1:{PORT}/apply?step=4&gov=LG2&priv=LP3"),
    # 5. 360px layout (PMFME only)
    ("screenshot_step4_360px.png", 360, 4200, f"http://127.0.0.1:{PORT}/apply?step=4&gov=LG6"),
]

for filename, w, h, url in targets:
    out_path = os.path.join(ARTIFACT_DIR, filename)
    cmd = [
        CHROME,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        f"--window-size={w},{h}",
        f"--virtual-time-budget=7000",
        f"--screenshot={out_path}",
        url,
    ]
    print(f"Capturing {filename} ({w}x{h}) from {url}...")
    subprocess.run(cmd, check=True)
    time.sleep(1)
    if os.path.exists(out_path):
        size_kb = os.path.getsize(out_path) / 1024
        print(f"-> Saved {filename} ({size_kb:.1f} KB)")
    else:
        print(f"-> FAILED: {filename}")

server_thread.stop()
print("All Step 4 screenshots successfully captured!")
