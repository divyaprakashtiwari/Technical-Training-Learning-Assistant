"""Show which Gemini models your API key can use, so you know what to put in .env.

Run it from the project folder:   python scripts/list_models.py
"""
import os

import requests
from dotenv import load_dotenv

load_dotenv()
key = os.getenv("GEMINI_API_KEY")
if not key:
    raise SystemExit("GEMINI_API_KEY is empty. Fill in your .env file first.")

URL = "https://generativelanguage.googleapis.com/v1beta/models"
models = []
page = None
while True:
    params = {"pageSize": 100}
    if page:
        params["pageToken"] = page
    r = requests.get(URL, headers={"x-goog-api-key": key}, params=params, timeout=30)
    if r.status_code != 200:
        raise SystemExit(f"Google answered {r.status_code}: {r.text[:300]}")
    data = r.json()
    models += data.get("models", [])
    page = data.get("nextPageToken")
    if not page:
        break

# models that can write text but are meant for images, speech and so on are no use here
NOT_FOR_US = ("image", "imagen", "veo", "tts", "live", "audio", "transcribe", "embedding", "robotics",
              "banana", "lyria", "omni", "antigravity", "deep-research", "computer-use")


def show(title, method, skip=()):
    print("\n" + title)
    found = False
    for m in models:
        name = m["name"].replace("models/", "")
        if method in m.get("supportedGenerationMethods", []) and not any(w in name for w in skip):
            print("   ", name)
            found = True
    if not found:
        print("    (nothing found)")


show("Text models (pick one for LLM_MODEL):", "generateContent", NOT_FOR_US)
show("Embedding models (pick one for EMBED_MODEL):", "embedContent")
print("\nCopy the names exactly, without the 'models/' part.")