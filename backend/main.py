"""FastAPI backend: receive a base64 JPEG frame, ask Gemini what it sees, return JSON.

This is the single-tier reference — every frame goes straight to the cloud VLM.
For a cost-efficient version with a local motion gate in front, see
https://github.com/dpkdhingra91/two-tier-vlm
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import time
from typing import Any

import google.generativeai as genai
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image
from pydantic import BaseModel


GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY")
if not GOOGLE_API_KEY:
    raise RuntimeError(
        "GOOGLE_API_KEY not set. Get a free key at https://aistudio.google.com/app/apikey"
    )
genai.configure(api_key=GOOGLE_API_KEY)


SYSTEM_PROMPT = """You are a {domain} monitoring assistant analyzing a single video frame.

Output ONLY a JSON object with these fields:
{{
  "is_incident": bool,        // is something happening that warrants an alert?
  "category": string,         // short class: "person", "vehicle", "package", "anomaly", "routine", etc.
  "description": string,      // one-sentence factual description of what you see
  "confidence": float,        // 0.0 - 1.0, your confidence in is_incident
  "recommended_action": string  // "alert", "log", "ignore"
}}

Do not output any text outside the JSON object."""


app = FastAPI(title="webcam-vlm-demo", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # demo only — lock down for real deployments
    allow_methods=["POST", "GET"],
    allow_headers=["*"],
)


class FrameRequest(BaseModel):
    image_b64: str  # base64-encoded JPEG (with or without `data:image/jpeg;base64,` prefix)
    domain: str = "general security"


class FrameResponse(BaseModel):
    is_incident: bool
    category: str
    description: str
    confidence: float
    recommended_action: str
    latency_ms: int


def _strip_data_url(s: str) -> str:
    if s.startswith("data:"):
        _, _, rest = s.partition(",")
        return rest
    return s


def _parse_json(text: str) -> dict[str, Any]:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.MULTILINE).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
    return {}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/analyze", response_model=FrameResponse)
def analyze(req: FrameRequest):
    """Send one frame to Gemini 2.5 Flash, return structured JSON."""
    try:
        raw = base64.b64decode(_strip_data_url(req.image_b64))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"invalid base64: {exc}") from exc

    try:
        img = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"could not decode image: {exc}") from exc

    img.thumbnail((384, 384))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)

    model = genai.GenerativeModel(
        "gemini-2.5-flash",
        system_instruction=SYSTEM_PROMPT.format(domain=req.domain),
        generation_config={"response_mime_type": "application/json"},
    )

    start = time.monotonic()
    response = model.generate_content([
        "Analyze this frame and respond per the JSON schema.",
        {"mime_type": "image/jpeg", "data": buf.getvalue()},
    ])
    latency_ms = round((time.monotonic() - start) * 1000)

    parsed = _parse_json(response.text or "")
    return FrameResponse(
        is_incident=bool(parsed.get("is_incident", False)),
        category=str(parsed.get("category", "unknown")),
        description=str(parsed.get("description", "")),
        confidence=float(parsed.get("confidence", 0.0)),
        recommended_action=str(parsed.get("recommended_action", "log")),
        latency_ms=latency_ms,
    )
