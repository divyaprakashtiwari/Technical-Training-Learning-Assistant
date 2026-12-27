"""Small helpers for talking to the Gemini API with plain HTTP requests."""
import os
import time

import numpy as np
import requests
from dotenv import load_dotenv

load_dotenv()

BASE = "https://generativelanguage.googleapis.com/v1beta"
EMBED_DIM = 768     # size of each embedding vector
BATCH = 50          # texts per embedding request (the API allows up to 100)


class ApiError(Exception):
    pass


def _setting(name):
    value = os.getenv(name, "").strip()
    if not value:
        raise ApiError(f"{name} is empty. Fill it in your .env file.")
    return value


def _model_name(setting):
    return _setting(setting).replace("models/", "")


def _explain(response):
    try:
        message = response.json()["error"]["message"]
    except Exception:
        message = response.text[:300]
    hints = {
        400: "The request or the API key was not accepted.",
        403: "The key was refused. Check GEMINI_API_KEY, or this model may not be allowed for your key.",
        404: "Google does not know that model name. Check LLM_MODEL and EMBED_MODEL in .env.",
        429: "The free limit was reached (per minute or per day). Wait a bit, or try another model.",
    }
    return f"Google answered {response.status_code}. {hints.get(response.status_code, '')} Details: {message}"


def _post(path, body, tries=6):
    key = _setting("GEMINI_API_KEY")
    wait = 5
    for attempt in range(tries):
        last = attempt == tries - 1
        try:
            r = requests.post(f"{BASE}/{path}", json=body, headers={"x-goog-api-key": key}, timeout=60)
        except requests.RequestException as e:
            if last:
                raise ApiError(f"Could not reach Google: {e}")
            time.sleep(wait)
            wait = min(wait * 2, 60)
            continue
        if r.status_code == 200:
            return r.json()
        if r.status_code in (429, 500, 503) and not last:
            print(f"  Google said {r.status_code}, waiting {wait}s and trying again...")
            time.sleep(wait)
            wait = min(wait * 2, 60)
            continue
        raise ApiError(_explain(r))


def _normalise(vectors):
    lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
    lengths[lengths == 0] = 1
    return vectors / lengths


def embed_texts(texts, task="RETRIEVAL_DOCUMENT"):
    """Turn texts into unit-length vectors. Use task RETRIEVAL_QUERY for a user's question."""
    model = _model_name("EMBED_MODEL")
    vectors = []
    for start in range(0, len(texts), BATCH):
        part = texts[start:start + BATCH]
        body = {"requests": [
            {"model": f"models/{model}", "content": {"parts": [{"text": t}]},
             "taskType": task, "outputDimensionality": EMBED_DIM}
            for t in part]}
        data = _post(f"models/{model}:batchEmbedContents", body)
        vectors.extend(e["values"] for e in data["embeddings"])
    return _normalise(np.array(vectors, dtype="float32"))


def generate(prompt, system=None, temperature=0.2, max_tokens=2048, json_mode=False):
    model = _model_name("LLM_MODEL")
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
    }
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    data = _post(f"models/{model}:generateContent", body)
    candidates = data.get("candidates") or []
    if not candidates:
        raise ApiError("Google returned no answer. The request may have been blocked: "
                       + str(data.get("promptFeedback", "")))
    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()