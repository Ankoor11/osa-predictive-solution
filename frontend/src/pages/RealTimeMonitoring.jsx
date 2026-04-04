import { useState, useEffect, useRef, useCallback } from 'react'
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer
} from 'recharts'
import {
  Radio, Play, Square, AlertTriangle, AlertCircle,
  Heart, Activity, Zap
} from 'lucide-react'
import RiskScoreRing from '../components/common/RiskScoreRing'
import Alert from '../components/common/Alert'
import { createStreamConnection } from '../services/api'
import { generateLiveDataPoint } from '../data/mockData'

const MAX_POINTS = 60

export default function RealTimeMonitoring() {
  const [isStreaming, setIsStreaming] = useState(false)
  const [hrData, setHrData] = useState([])
  const [rrData, setRrData] = useState([])
  const [currentData, setCurrentData] = useState(null)
  const [alerts, setAlerts] = useState([])
  const [liveRisk, setLiveRisk] = useState(45)
  const intervalRef = useRef(null)
  const prevPointRef = useRef(null)
  const wsRef = useRef(null)

  const startStreaming = useCallback(() => {
    setIsStreaming(true)
    setAlerts([])

    const onMessage = (data) => {
      // Handle error messages from server
      if (data.error) {
        setAlerts(prev => [
          { type: 'danger', message: data.detail, time: new Date().toLocaleTimeString(), id: Date.now() },
          ...prev
        ])
        return
      }

      // Handle risk updates
      if (data.risk_score !== undefined) {
        setLiveRisk(data.risk_score)

        const timeLabel = new Date().toLocaleTimeString([], {
          hour: '2-digit', minute: '2-digit', second: '2-digit'
        })

        setHrData(prev => {
          const next = [...prev, { time: timeLabel, hr: data.features?.mean_hr || 0 }]
          return next.length > MAX_POINTS ? next.slice(-MAX_POINTS) : next
        })

        setRrData(prev => {
          const next = [...prev, { time: timeLabel, rr: data.features?.rmssd || 0 }]
          return next.length > MAX_POINTS ? next.slice(-MAX_POINTS) : next
        })

        // Add alerts if risk is high
        if (data.risk_level === 'high') {
          setAlerts(prev => [
            { type: 'danger', message: 'High OSA risk detected in current window!', time: timeLabel, id: Date.now() },
            ...prev
          ].slice(0, 20))
        }
      }
    }

    const onError = (err) => {
      console.error('WS Error:', err)
      setIsStreaming(false)
    }

    wsRef.current = createStreamConnection(onMessage, onError)

    // Simulate sending data if no real wearable available
    intervalRef.current = setInterval(() => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        const point = generateLiveDataPoint(prevPointRef.current)
        prevPointRef.current = point
        setCurrentData(point)

        // Push raw frame to backend
        wsRef.current.send(JSON.stringify({
          heart_rate: point.heart_rate,
          rr_interval: point.rr_interval,
          accel_x: point.accel_x,
          accel_y: point.accel_y,
          accel_z: point.accel_z
        }))
      }
    }, 1000)
  }, [])

  const stopStreaming = useCallback(() => {
    setIsStreaming(false)
    if (intervalRef.current) {
      clearInterval(intervalRef.current)
      intervalRef.current = null
    }
    if (wsRef.current) {
      wsRef.current.close()
      wsRef.current = null
    }
  }, [])

  useEffect(() => {
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current)
    }
  }, [])

  return (
    <div className="animate-fade-in">
      <div className="page-header" style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', flexWrap: 'wrap', gap: 16 }}>
        <div>
          <h1 className="page-title">Real-Time Monitoring</h1>
          <p className="page-subtitle">Live physiological data stream with apnea event detection</p>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          {isStreaming ? (
            <button className="btn btn-danger" onClick={stopStreaming}>
              <Square size={16} /> Stop
            </button>
          ) : (
            <button className="btn btn-primary" onClick={startStreaming}>
              <Play size={16} /> Start Monitoring
            </button>
          )}
        </div>
      </div>

      {/* Status indicator */}
      <div className="card" style={{
        display: 'flex',
        alignItems: 'center',
        gap: 12,
        marginBottom: 24,
        padding: '14px 20px',
      }}>
        <div style={{
          width: 10,
          height: 10,
          borderRadius: '50%',
          background: isStreaming ? 'var(--risk-low)' : 'var(--text-tertiary)',
          boxShadow: isStreaming ? '0 0 8px var(--risk-low)' : 'none',
          animation: isStreaming ? 'pulse-ring 2s ease-out infinite' : 'none',
        }} />
        <span style={{ fontSize: '0.85rem', fontWeight: 600, color: 'var(--text-secondary)' }}>
          {isStreaming ? 'Streaming live data — simulating wearable sensor feed' : 'Monitoring paused — press Start to begin'}
        </span>
        {isStreaming && (
          <Radio size={16} color="var(--risk-low)" style={{ marginLeft: 'auto' }} />
        )}
      </div>

      <div style={{
        display: 'grid',
        gridTemplateColumns: 'minmax(200px, 280px) 1fr',
        gap: 24,
        alignItems: 'start',
      }}>
        {/* Left: Risk + vitals */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
          {/* Live risk ring */}
          <div className="card" style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: 12,
          }}>
            <div style={{ fontSize: '0.7rem', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.06em', color: 'var(--text-secondary)' }}>
              Live Risk Score
            </div>
            <RiskScoreRing score={liveRisk} size={140} strokeWidth={10} />
          </div>

          {/* Vitals */}
          {currentData && (
            <div className="card animate-fade-in" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              {[
                { icon: Heart, label: 'Heart Rate', value: `${currentData.heart_rate} bpm`, color: 'var(--risk-high)' },
                { icon: Activity, label: 'RR Interval', value: `${currentData.rr_interval} ms`, color: 'var(--brand-500)' },
                { icon: Zap, label: 'Movement', value: `${Math.sqrt(currentData.accel_x ** 2 + currentData.accel_y ** 2 + (currentData.accel_z - 9.81) ** 2).toFixed(2)} g`, color: 'var(--risk-moderate)' },
              ].map(({ icon: Icon, label, value, color }) => (
                <div key={label} style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 12,
                  padding: '10px 14px',
                  background: 'var(--bg-tertiary)',
                  borderRadius: 'var(--radius-sm)',
                }}>
                  <Icon size={18} color={color} />
                  <div>
                    <div style={{ fontSize: '0.65rem', color: 'var(--text-tertiary)', textTransform: 'uppercase', fontWeight: 600, letterSpacing: '0.04em' }}>{label}</div>
                    <div style={{ fontSize: '1.1rem', fontWeight: 700, color: 'var(--text-primary)', fontFamily: 'monospace' }}>{value}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Right: Charts + Alerts */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
          {/* HR Chart */}
          <div className="card">
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 16 }}>
              <Heart size={16} color="var(--risk-high)" />
              <span style={{ fontWeight: 700 }}>Heart Rate</span>
              <span style={{ fontSize: '0.75rem', color: 'var(--text-tertiary)', marginLeft: 'auto' }}>
                {hrData.length} samples
              </span>
            </div>
            <ResponsiveContainer width="100%" height={200}>
              <LineChart data={hrData} margin={{ top: 5, right: 10, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border-default)" opacity={0.3} />
                <XAxis
                  dataKey="time"
                  tick={{ fill: 'var(--text-tertiary)', fontSize: 9 }}
                  axisLine={false}
                  tickLine={false}
                  interval="preserveEnd"
                  minTickGap={50}
                />
                <YAxis
                  domain={['dataMin - 5', 'dataMax + 5']}
                  tick={{ fill: 'var(--text-tertiary)', fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  contentStyle={{
                    background: 'var(--surface-card)',
                    border: '1px solid var(--border-default)',
                    borderRadius: 'var(--radius-sm)',
                    fontSize: '0.8rem',
                  }}
                />
                <Line
                  type="monotone"
                  dataKey="hr"
                  stroke="var(--risk-high)"
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>

          {/* RR Interval Chart */}
          <div className="card">
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 16 }}>
              <Activity size={16} color="var(--brand-500)" />
              <span style={{ fontWeight: 700 }}>RR Interval</span>
            </div>
            <ResponsiveContainer width="100%" height={200}>
              <LineChart data={rrData} margin={{ top: 5, right: 10, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border-default)" opacity={0.3} />
                <XAxis
                  dataKey="time"
                  tick={{ fill: 'var(--text-tertiary)', fontSize: 9 }}
                  axisLine={false}
                  tickLine={false}
                  interval="preserveEnd"
                  minTickGap={50}
                />
                <YAxis
                  domain={['dataMin - 30', 'dataMax + 30']}
                  tick={{ fill: 'var(--text-tertiary)', fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  contentStyle={{
                    background: 'var(--surface-card)',
                    border: '1px solid var(--border-default)',
                    borderRadius: 'var(--radius-sm)',
                    fontSize: '0.8rem',
                  }}
                />
                <Line
                  type="monotone"
                  dataKey="rr"
                  stroke="var(--brand-500)"
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>

          {/* Alerts Feed */}
          <div className="card">
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 16 }}>
              <AlertTriangle size={16} color="var(--risk-moderate)" />
              <span style={{ fontWeight: 700 }}>Alert Feed</span>
              <span className="risk-badge moderate" style={{ marginLeft: 'auto', fontSize: '0.65rem' }}>
                {alerts.length} events
              </span>
            </div>

            {alerts.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '24px 0', color: 'var(--text-tertiary)', fontSize: '0.85rem' }}>
                {isStreaming ? 'Monitoring for events...' : 'No alerts yet — start monitoring to detect events'}
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 300, overflowY: 'auto' }}>
                {alerts.map((alert) => (
                  <Alert key={alert.id} type={alert.type}>
                    <span style={{ fontWeight: 600 }}>[{alert.time}]</span> {alert.message}
                  </Alert>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
