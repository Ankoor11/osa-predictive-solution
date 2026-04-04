# OSA Predictive Solution – Backend API

Production-grade FastAPI backend for Obstructive Sleep Apnea (OSA) risk
prediction using XGBoost (static) + time-series models with sigmoid fusion.

---

## Architecture Overview

```
backend/
├── app/
│   ├── main.py                    # FastAPI app, lifespan, CORS, error handler
│   ├── core/
│   │   └── config.py              # Pydantic-Settings v2 – all env vars
│   ├── routes/
│   │   ├── predict.py             # POST /predict-static, POST /predict-final
│   │   ├── timeseries.py          # POST /predict-timeseries, WS /ws/stream
│   │   └── explain.py             # GET /explain
│   ├── services/
│   │   ├── model_loader.py        # Singleton registry – load once at startup
│   │   ├── preprocessing.py       # Label encoding + feature ordering
│   │   ├── prediction_service.py  # Inference logic (static + TS)
│   │   └── fusion_service.py      # Sigmoid combiner
│   ├── schemas/
│   │   ├── request_models.py      # Pydantic v2 request bodies
│   │   └── response_models.py     # Pydantic v2 response shapes
│   └── utils/
│       ├── feature_extraction.py  # Pure HRV + actigraphy feature computation
│       └── csv_parser.py          # Multipart CSV validation + cleaning
├── models/
│   └── ts_model.pkl               # (place trained TS model here)
├── tests/
│   ├── test_backend.py            # Unit tests (pytest)
│   └── sample_sleep_data.csv      # 10-row test CSV
├── .env                           # Configuration
├── requirements.txt
└── run.py                         # Uvicorn launcher
```

---

## Setup

### 1. Create virtual environment

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment

Edit `.env`:

```
STATIC_MODEL_PATH=../model_artifacts/xgboost_model.pkl
TS_MODEL_PATH=../models/ts_model.pkl
CORS_ORIGINS=http://localhost:5173,http://localhost:3000
```

### 4. Start the server

```bash
python run.py
# OR
uvicorn app.main:app --reload --port 8000
```

The API will be available at `http://localhost:8000`.  
Interactive docs: `http://localhost:8000/docs`

---

## API Reference

### `POST /predict-static`

Run the XGBoost model on a health profile.

**Request body:**
```json
{
  "bmi": 29.8,
  "age_years": 48,
  "gender": "Male",
  "snoring_frequency_nights_per_week": 5,
  "sleep_duration_hours": 6.0,
  "smoking_status": "Former",
  "smoking_intensity_cigarettes_per_day": 0,
  "alcohol_frequency": "Weekly",
  "alcohol_drinks_per_week": 5,
  "exercise_days_per_week": 2,
  "exercise_duration_minutes": 30
}
```

**Response:**
```json
{
  "static_risk": 0.7821,
  "risk_score": 78.2,
  "risk_level": "high",
  "risk_label": "High Risk",
  "model_version": "1.0.0",
  "feature_importance": [
    {"feature": "gender", "importance": 0.293, "direction": "risk"},
    {"feature": "snoring_frequency_nights_per_week", "importance": 0.287, "direction": "risk"}
  ],
  "explanation": "Your profile indicates a high OSA risk (78.2%). The most influential factor is 'gender'..."
}
```

**curl:**
```bash
curl -s -X POST http://localhost:8000/predict-static \
  -H "Content-Type: application/json" \
  -d '{
    "bmi": 29.8,
    "age_years": 48,
    "gender": "Male",
    "snoring_frequency_nights_per_week": 5,
    "sleep_duration_hours": 6.0,
    "smoking_status": "Former",
    "smoking_intensity_cigarettes_per_day": 0,
    "alcohol_frequency": "Weekly",
    "alcohol_drinks_per_week": 5,
    "exercise_days_per_week": 2,
    "exercise_duration_minutes": 30
  }' | python3 -m json.tool
```

---

### `POST /predict-timeseries`

#### Option A – JSON body
```bash
curl -s -X POST http://localhost:8000/predict-timeseries \
  -H "Content-Type: application/json" \
  -d '{
    "data": [
      {"timestamp":"2024-01-15T23:00:00Z","heart_rate":68,"rr_interval":882,"accel_x":0.02,"accel_y":-0.01,"accel_z":9.79},
      {"timestamp":"2024-01-15T23:00:01Z","heart_rate":69,"rr_interval":870,"accel_x":0.01,"accel_y":0.00,"accel_z":9.80},
      {"timestamp":"2024-01-15T23:00:02Z","heart_rate":67,"rr_interval":895,"accel_x":0.03,"accel_y":-0.02,"accel_z":9.78},
      {"timestamp":"2024-01-15T23:00:03Z","heart_rate":71,"rr_interval":845,"accel_x":0.00,"accel_y":0.01,"accel_z":9.81},
      {"timestamp":"2024-01-15T23:00:04Z","heart_rate":73,"rr_interval":822,"accel_x":-0.01,"accel_y":0.02,"accel_z":9.82},
      {"timestamp":"2024-01-15T23:00:05Z","heart_rate":70,"rr_interval":857,"accel_x":0.02,"accel_y":-0.01,"accel_z":9.80},
      {"timestamp":"2024-01-15T23:00:06Z","heart_rate":68,"rr_interval":882,"accel_x":0.01,"accel_y":0.00,"accel_z":9.79},
      {"timestamp":"2024-01-15T23:00:07Z","heart_rate":66,"rr_interval":909,"accel_x":-0.02,"accel_y":0.01,"accel_z":9.81},
      {"timestamp":"2024-01-15T23:00:08Z","heart_rate":65,"rr_interval":923,"accel_x":0.00,"accel_y":-0.01,"accel_z":9.80},
      {"timestamp":"2024-01-15T23:00:09Z","heart_rate":67,"rr_interval":895,"accel_x":0.01,"accel_y":0.00,"accel_z":9.79}
    ]
  }' | python3 -m json.tool
```

#### Option B – CSV upload
```bash
curl -s -X POST http://localhost:8000/predict-timeseries \
  -F "file=@tests/sample_sleep_data.csv" | python3 -m json.tool
```

**Response:**
```json
{
  "ts_risk": 0.3241,
  "risk_score": 32.4,
  "risk_level": "low",
  "features": {
    "mean_hr": 68.4,
    "std_hr": 2.5,
    "min_hr": 65.0,
    "max_hr": 73.0,
    "rmssd": 34.2,
    "sdnn": 24.1,
    "pnn50": 0.22,
    "movement_intensity": 0.014,
    "movement_variance": 0.0001,
    "spikes_count": 0,
    "window_count": 1
  },
  "window_count": 1,
  "model_version": "1.0.0"
}
```

---

### `GET /explain`

```bash
curl -s "http://localhost:8000/explain?include_shap=true" | python3 -m json.tool
```

**Response:**
```json
{
  "static_feature_importance": [
    {"feature": "gender", "importance": 0.29346, "direction": "risk"},
    {"feature": "snoring_frequency_nights_per_week", "importance": 0.28716, "direction": "risk"}
  ],
  "shap_values": [
    {"feature": "gender", "value": 1.0, "shap": 0.182, "direction": "risk"},
    {"feature": "bmi", "value": 27.5, "shap": -0.043, "direction": "protective"}
  ],
  "ts_feature_importance": null,
  "model_version": "1.0.0",
  "note": ""
}
```

---

### `POST /predict-final`

```bash
curl -s -X POST http://localhost:8000/predict-final \
  -H "Content-Type: application/json" \
  -d '{
    "bmi": 29.8,
    "age_years": 48,
    "gender": "Male",
    "snoring_frequency_nights_per_week": 5,
    "sleep_duration_hours": 6.0,
    "smoking_status": "Former",
    "smoking_intensity_cigarettes_per_day": 0,
    "alcohol_frequency": "Weekly",
    "alcohol_drinks_per_week": 5,
    "exercise_days_per_week": 2,
    "exercise_duration_minutes": 30,
    "fusion_w1": 0.6,
    "fusion_w2": 0.4,
    "timeseries": [
      {"heart_rate":68,"rr_interval":882,"accel_x":0.02,"accel_y":-0.01,"accel_z":9.79},
      {"heart_rate":69,"rr_interval":870,"accel_x":0.01,"accel_y":0.00,"accel_z":9.80},
      {"heart_rate":67,"rr_interval":895,"accel_x":0.03,"accel_y":-0.02,"accel_z":9.78},
      {"heart_rate":71,"rr_interval":845,"accel_x":0.00,"accel_y":0.01,"accel_z":9.81},
      {"heart_rate":73,"rr_interval":822,"accel_x":-0.01,"accel_y":0.02,"accel_z":9.82},
      {"heart_rate":70,"rr_interval":857,"accel_x":0.02,"accel_y":-0.01,"accel_z":9.80},
      {"heart_rate":68,"rr_interval":882,"accel_x":0.01,"accel_y":0.00,"accel_z":9.79},
      {"heart_rate":66,"rr_interval":909,"accel_x":-0.02,"accel_y":0.01,"accel_z":9.81},
      {"heart_rate":65,"rr_interval":923,"accel_x":0.00,"accel_y":-0.01,"accel_z":9.80},
      {"heart_rate":67,"rr_interval":895,"accel_x":0.01,"accel_y":0.00,"accel_z":9.79}
    ]
  }' | python3 -m json.tool
```

**Response:**
```json
{
  "final_risk": 0.6403,
  "risk_score": 64.0,
  "risk_level": "moderate",
  "risk_label": "High Risk",
  "static_risk": 0.7821,
  "ts_risk": 0.3241,
  "static_contribution": 0.784,
  "ts_contribution": 0.216,
  "fusion_weights": {"w1": 0.6, "w2": 0.4, "bias": 0.0},
  "model_version": "1.0.0"
}
```

---

### WebSocket `/ws/stream`

Connect and stream frames (Python example):

```python
import asyncio
import websockets
import json

async def stream():
    uri = "ws://localhost:8000/ws/stream"
    async with websockets.connect(uri) as ws:
        for _ in range(100):
            frame = {
                "heart_rate": 72,
                "rr_interval": 833,
                "accel_x": 0.01,
                "accel_y": -0.02,
                "accel_z": 9.80
            }
            await ws.send(json.dumps(frame))
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=0.1)
                print(json.loads(msg))
            except asyncio.TimeoutError:
                pass

asyncio.run(stream())
```

---

## Running Tests

```bash
cd backend
pytest tests/test_backend.py -v
```

---

## Architectural Issues Fixed

| Issue | Fix |
|---|---|
| Model loaded per-request | Singleton `ModelRegistry` + lifespan startup hook |
| No input normalisation | `preprocessing.py` applies label-encoding + feature ordering |
| CORS blocking frontend | `CORSMiddleware` configured from `.env` CORS_ORIGINS |
| Unhandled 500s | Global `exception_handler` + per-route `try/except` with `ErrorResponse` |
| CSV vs JSON inconsistency | `predict-timeseries` auto-detects Content-Type |
| Schema mismatch with frontend | Response models match `api.js` field names exactly |
| Missing feature extraction | `feature_extraction.py` – 30+ HRV + actigraphy features |
| No env config | `pydantic-settings` + `.env` for all tunable values |

---

## Frontend Integration

The Vite dev-server already proxies `/api → http://localhost:8000` (see `vite.config.js`).

The frontend `api.js` calls:
- `predictStatic(form)` → hits `/api/predict-static` → proxied to `/predict-static`
- `predictTimeSeries({data})` → `/api/predict-timeseries`
- `getExplanations()` → `/api/explain` *(note: updated from `/explanations` to `/explain`)*
- `createStreamConnection()` → `ws://.../ws/stream` (via Vite's `ws` proxy)
