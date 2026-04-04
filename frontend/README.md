# 🩺 ArogyaAI Dashboard — Frontend Client

The frontend client for **ArogyaAI**, a modern healthcare analytics platform for OSA (Obstructive Sleep Apnea) risk prediction. Built on the modern React 19 stack, it provides dynamic visualizations and highly responsive interactions.

---

## 🎨 Design Philosophy

*   **Aesthetic-First**: Leverages a curated HSL color palette to provide a "premium clinic" vibe.
*   **Dynamic UI**: Smooth animations via CSS and hover effects for critical health indicators.
*   **Actionable Data**: Uses Recharts to turn raw medical numbers into intuitive trend graphs and risk rings.
*   **Real-Time Ready**: Full support for bi-directional WebSocket streaming to visualize live data points.

---

## 🏗️ Technology Stack

| Library | Purpose |
| :--- | :--- |
| **React 19** | Core UI library for component-based architecture. |
| **Vite 6** | Modern build tool for blazing-fast development. |
| **TailwindCSS 4** | Atomic CSS framework for scalable styling. |
| **Recharts** | Composible charting library for health metrics. |
| **Lucide React** | Beautiful, lightweight icon set. |
| **Axios** | Robust HTTP client for backend communication. |

---

## 🚀 Key Features

*   **Static Risk Predictions**: Interactive form with numeric parsing and real-time validation.
*   **Wearable Data Import**: Parse and analyze sleep CSV files locally using `PapaParse`.
*   **Live Monitoring**: WebSocket-powered visualizer for heart rate and breathing variability.
*   **XAI Insights**: Visual representation of SHAP values to explain model decisions.
*   **Dark Mode Support**: Seamless theme switching (OS-preference ready).

---

## 🛠️ Setup & Development

### 1. Install dependencies
```bash
npm install
```

### 2. Run the development server
```bash
npm run dev
```

### 3. Build for production
```bash
npm run build
```

The app will be accessible at `http://localhost:5173`.

---

## 🔗 Connection Configuration

The frontend is configured to proxy all `/api` and `/ws` calls to the local FastAPI backend (default: `localhost:8000`).

Check `vite.config.js` for proxy rules:
```javascript
server: {
  proxy: {
    '/api': 'http://localhost:8000',
    '/ws': {
      target: 'ws://localhost:8000',
      ws: true
    }
  }
}
```
