# webcam-vlm-demo

A minimal Vision-Language-Model demo: webcam → FastAPI → Gemini 2.5 Flash → structured JSON.

**This is the single-tier version.** Every captured frame goes straight to the cloud VLM. Cheap and simple for low-frame-rate prototypes, but not cost-efficient at scale — for that, see the [two-tier version](https://github.com/dpkdhingra91/two-tier-vlm) that adds a local motion-detection gate.

## What it does

- Browser captures a frame from your webcam every N seconds.
- Sends it as base64 to a tiny FastAPI backend.
- Backend forwards to Gemini 2.5 Flash with a structured JSON output prompt.
- Result renders in the log panel: incident / routine, category, confidence, description, latency.

## Quickstart

```bash
git clone https://github.com/dpkdhingra91/webcam-vlm-demo
cd webcam-vlm-demo

# Backend
cd backend
pip install -r requirements.txt
export GOOGLE_API_KEY=AIzaSy...   # free key from https://aistudio.google.com/app/apikey
uvicorn main:app --reload --port 8000

# Frontend — in another terminal
cd ../frontend
python -m http.server 5500
# open http://localhost:5500
```

In the browser:
1. Backend URL — `http://localhost:8000`
2. Domain — change to whatever you're monitoring (`office security`, `retail store`, `loading dock`, etc.)
3. Interval — 5s default; lower = costlier
4. Click **Start**. Allow camera access. Watch the log.

## Layout

```
webcam-vlm-demo/
├── backend/
│   ├── main.py             FastAPI app (one /analyze endpoint, ~120 lines)
│   └── requirements.txt
└── frontend/
    └── index.html          plain HTML+JS, no build step
```

That's the whole thing.

## Cost math

At Gemini 2.5 Flash @ 384×384, each frame is ~$0.005. Run it 24×7 at:

- 1 frame / 5 sec → ~$86/day = **$30k/year** per camera
- 1 frame / 30 sec → ~$14/day = **$5k/year** per camera
- 1 frame / 5 min → ~$1.4/day = **$500/year** per camera

This is what motivates the [two-tier version](https://github.com/dpkdhingra91/two-tier-vlm) — for cameras where >90% of frames are empty, a free local motion gate drops the bill 10-20×.

## Domain prompt

The `domain` field gets inlined into the system prompt:

```
You are a {domain} monitoring assistant analyzing a single video frame.
```

So `domain=retail store theft detection` → the model focuses on shoplifting cues. `domain=accessibility — wheelchair user navigation` → it focuses on obstacles. Etc.

## Endpoints

```
GET  /health     — { "status": "ok" }
POST /analyze    — { "image_b64": "...", "domain": "office security" }
                    → { is_incident, category, description, confidence, recommended_action, latency_ms }
```

## Security

The included CORS config is `allow_origins=["*"]` — fine for a localhost demo, **lock this down** before deploying anywhere public. Likewise, `/analyze` accepts arbitrary image bytes and burns your Gemini quota — don't expose it without rate limiting and auth.

## License

MIT — see [LICENSE](LICENSE).
