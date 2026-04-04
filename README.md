# 💤 ArogyaAI — OSA Predictive Solution

[![FastAPI](https://img.shields.io/badge/FastAPI-005571?style=for-the-badge&logo=fastapi)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)](https://reactjs.org/)
[![XGBoost](https://img.shields.io/badge/XGBoost-black?style=for-the-badge&logo=xgboost)](https://xgboost.readthedocs.io/)
[![TailwindCSS](https://img.shields.io/badge/TailwindCSS-38B2AC?style=for-the-badge&logo=tailwind-css&logoColor=white)](https://tailwindcss.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](https://opensource.org/licenses/MIT)

**ArogyaAI** is a production-grade healthcare analytics platform designed for the early detection and real-time monitoring of **Obstructive Sleep Apnea (OSA)** risk. By combining clinical tabular data with high-frequency physiological signals from wearables, ArogyaAI provides a holistic view of a patient's sleep health.

---

## 🚀 Key Features

*   **Static Risk Assessment**: Uses a sophisticated XGBoost model to predict OSA risk based on clinical health profiles (BMI, age, smoking habits, etc.).
*   **Real-Time Monitoring**: Stream physiological data (Heart Rate, RR Interval, Accelerometry) via WebSockets for live apnea event detection.
*   **Time-Series Analysis**: Advanced feature extraction from sleep windows, providing insights into HRV (Heart Rate Variability) and movement intensity.
*   **Explainable AI (XAI)**: Understand *why* the model made a prediction using SHAP (SHapley Additive exPlanations) values and clinical feature importance.
*   **Premium Dashboard**: A beautiful, responsive interface built with React 19 and TailwindCSS 4, featuring dynamic charts and a dark-mode-ready design.

---

## 📂 Project Structure

```text
osa-predictive-solution/
├── backend/               # FastAPI Application
│   ├── app/               # Main logic, routes, and services
│   ├── models/            # ML model artifacts (TS models)
│   ├── tests/             # Unit and integration tests
│   └── run.py             # Server entry point
├── frontend/              # Vite + React Application
│   ├── src/               # UI components, pages, and API services
│   └── public/            # Static assets
├── model_artifacts/       # Shared ML models and metadata (joblib/pkl)
└── training_notebooks/    # Jupyter notebooks for model training (Coming soon)
```

---

## 🛠️ Tech Stack

*   **Frontend**: React 19, Vite 6, TailwindCSS 4, Recharts, Lucide React.
*   **Backend**: FastAPI, Pydantic v2, Uvicorn, Python 3.10+.
*   **Machine Learning**: XGBoost, Scikit-Learn, Pandas, NumPy, SHAP.
*   **Streaming**: WebSockets for real-time data flow.

---

## 🏁 Getting Started

### Prerequisites

*   Python 3.10 or higher
*   Node.js 18.x or higher
*   npm or yarn

### 1. Backend Setup

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

*The API will be available at `http://localhost:8000`. Documentation at `http://localhost:8000/docs`.*

### 2. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

*The Dashboard will be available at `http://localhost:5173`.*

---

## 📈 API Reference

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/predict-static` | `POST` | Tabular OSA risk prediction. |
| `/predict-timeseries`| `POST` | Batch physiological data analysis. |
| `/explain` | `GET` | SHAP and feature importance metadata. |
| `/ws/stream` | `WS` | Real-time sensor data streaming. |
| `/health` | `GET` | System and model registry status. |

---

## 📝 License

Distributed under the MIT License. See `LICENSE` for more information.

---

## 🤝 Acknowledgements

*   Built with [FastAPI](https://fastapi.tiangolo.com/) for extreme performance.
*   Styled with [TailwindCSS](https://tailwindcss.com/) for modern aesthetics.
*   Charts powered by [Recharts](https://recharts.org/).
