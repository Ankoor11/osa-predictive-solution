import { Routes, Route } from 'react-router-dom'
import Sidebar from './components/layout/Sidebar'
import BottomNav from './components/layout/BottomNav'
import Dashboard from './pages/Dashboard'
import StaticPrediction from './pages/StaticPrediction'
import TimeSeriesUpload from './pages/TimeSeriesUpload'
import RealTimeMonitoring from './pages/RealTimeMonitoring'
import Explainability from './pages/Explainability'
import Recommendations from './pages/Recommendations'
import Settings from './pages/Settings'
import WebSensor from './pages/WebSensor'
import Actigraphy from './pages/Actigraphy'

export default function App() {
  return (
    <div className="app-layout">
      <Sidebar />
      <main className="main-content">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/predict" element={<StaticPrediction />} />
          <Route path="/timeseries" element={<TimeSeriesUpload />} />
          <Route path="/monitoring" element={<RealTimeMonitoring />} />
          <Route path="/sensor" element={<WebSensor />} />
          <Route path="/explainability" element={<Explainability />} />
          <Route path="/recommendations" element={<Recommendations />} />
          <Route path="/actigraphy" element={<Actigraphy />} />
          <Route path="/settings" element={<Settings />} />
        </Routes>
      </main>
      <BottomNav />
    </div>
  )
}
