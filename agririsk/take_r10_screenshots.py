import os
import subprocess
import time

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
ARTIFACT_DIR = r"C:\Users\Jainav\.gemini\antigravity\brain\42223b3e-e5bd-4ce2-accf-1db1ee054ab7"

targets = [
    ("screenshot_help_collapsed_1280px.png", 1280, 850, "http://localhost:5173/apply"),
    ("screenshot_help_expanded_1280px.png", 1280, 850, "http://localhost:5173/apply?help=open"),
    ("screenshot_help_bottomsheet_360px.png", 360, 740, "http://localhost:5173/apply?help=open"),
    ("screenshot_help_ai_reply.png", 1280, 850, "http://localhost:5173/apply?help=ai"),
    ("screenshot_help_fallback_reply.png", 1280, 850, "http://localhost:5173/apply?help=fallback"),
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
    print(f"Capturing {filename} ({w}x{h})...")
    subprocess.run(cmd, check=True)
    time.sleep(1)
    if os.path.exists(out_path):
        size_kb = os.path.getsize(out_path) / 1024
        print(f"-> Saved {filename} ({size_kb:.1f} KB)")
    else:
        print(f"-> FAILED: {filename}")
