import { useState, useEffect, useRef, useCallback } from 'react'
import {
  Camera, Video, Activity, AlertTriangle, 
  RefreshCw, BarChart3, Settings, Play, Square, Download
} from 'lucide-react'
import { 
  LineChart, Line, XAxis, YAxis, CartesianGrid, 
  Tooltip, ResponsiveContainer, AreaChart, Area 
} from 'recharts'
import { createStreamConnection } from '../services/api'
import Alert from '../components/common/Alert'

export default function Actigraphy() {
  const [isStreaming, setIsStreaming] = useState(false)
  const [metrics, setMetrics] = useState(null)
  const [stats, setStats] = useState(null)
  const [history, setHistory] = useState([])
  const [alerts, setAlerts] = useState([])
  const [loading, setLoading] = useState(false)
  
  const videoRef = useRef(null)
  const canvasRef = useRef(null)
  const wsRef = useRef(null)
  const streamRef = useRef(null)

  const stopStreaming = useCallback(() => {
    setIsStreaming(false)
    if (wsRef.current) {
      wsRef.current.close()
      wsRef.current = null
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(track => track.stop())
      streamRef.current = null
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null
    }
  }, [])

  const startStreaming = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ 
        video: { width: 640, height: 480, frameRate: 15 } 
      })
      
      streamRef.current = stream
      if (videoRef.current) {
        videoRef.current.srcObject = stream
      }

      const onMessage = (data) => {
        if (data.status === 'success' && data.metrics) {
          setMetrics(data.metrics)
          setHistory(prev => {
            const next = [...prev, {
              time: new Date().toLocaleTimeString([], { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' }),
              intensity: data.metrics.motion_intensity,
              disruption: data.metrics.sleep_disruption_score
            }]
            return next.slice(-30)
          })

          if (data.metrics.sleep_disruption_score > 0.7) {
            setAlerts(prev => [
              { 
                id: Date.now(), 
                type: 'warning', 
                message: `High disruption detected: ${(data.metrics.sleep_disruption_score * 100).toFixed(0)}%`,
                time: new Date().toLocaleTimeString()
              },
              ...prev
            ].slice(0, 5))
          }
        }
      }

      wsRef.current = createStreamConnection(onMessage, (err) => {
        console.error('WS Error:', err)
        stopStreaming()
      }, '/api/v1/actigraphy/ws/stream-camera')

      setIsStreaming(true)

      // Polling interval to send frames
      const sendFrame = () => {
        if (!isStreaming && !streamRef.current) return
        
        if (canvasRef.current && videoRef.current && wsRef.current?.readyState === WebSocket.OPEN) {
          const ctx = canvasRef.current.getContext('2d')
          ctx.drawImage(videoRef.current, 0, 0, 640, 480)
          const base64 = canvasRef.current.toDataURL('image/jpeg', 0.5).split(',')[1]
          wsRef.current.send(JSON.stringify({ frame: base64 }))
        }
        
        if (streamRef.current) {
          setTimeout(sendFrame, 100) // ~10 FPS
        }
      }

      sendFrame()
    } catch (err) {
      console.error('Failed to start camera:', err)
      setAlerts(prev => [{ 
        id: Date.now(), 
        type: 'danger', 
        message: 'Camera access denied or unavailable.' 
      }, ...prev])
    }
  }, [isStreaming, stopStreaming])

  useEffect(() => {
    return () => stopStreaming()
  }, [stopStreaming])

  const fetchStats = async () => {
    setLoading(true)
    try {
      const response = await fetch('/api/v1/actigraphy/window-statistics')
      const data = await response.json()
      if (data.status === 'success') {
        setStats(data.statistics)
      }
    } catch (err) {
      console.error('Error fetching stats:', err)
    } finally {
      setLoading(false)
    }
  }

  const resetAnalyzer = async () => {
    try {
      await fetch('/api/v1/actigraphy/reset-analyzer', { method: 'POST' })
      setStats(null)
      setHistory([])
      setMetrics(null)
    } catch (err) {
      console.error('Error resetting:', err)
    }
  }

  const downloadCSV = async () => {
    try {
      window.open('/api/v1/actigraphy/export-csv', '_blank')
    } catch (err) {
      console.error('Error downloading CSV:', err)
    }
  }

  return (
    <div className="animate-fade-in">
      <div className="page-header">
        <h1 className="page-title">Real-Time Actigraphy</h1>
        <p className="page-subtitle">Motion detection and sleep disruption analysis using computer vision</p>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 340px', gap: 24 }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
          {/* Main Feed Card */}
          <div className="card" style={{ position: 'relative', overflow: 'hidden', padding: 0 }}>
            <div style={{ padding: '16px 24px', borderBottom: '1px solid var(--border-default)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <Camera size={18} color="var(--brand-500)" />
                <span style={{ fontWeight: 700 }}>Live Analysis Feed</span>
              </div>
              <div style={{ display: 'flex', gap: 8 }}>
                <button 
                  className="btn btn-secondary" 
                  onClick={downloadCSV}
                  title="Download session data as CSV"
                >
                  <Download size={14} /> Export CSV
                </button>
                {isStreaming ? (
                  <button className="btn btn-danger" onClick={stopStreaming}>
                    <Square size={14} /> Stop Feed
                  </button>
                ) : (
                  <button className="btn btn-primary" onClick={startStreaming}>
                    <Play size={14} /> Start Real-Time
                  </button>
                )}
              </div>
            </div>
            
            <div style={{ 
              height: 480, 
              background: '#000', 
              position: 'relative',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center'
            }}>
              {!isStreaming && (
                <div style={{ textAlign: 'center', color: 'var(--text-tertiary)' }}>
                  <Video size={48} style={{ opacity: 0.2, marginBottom: 16 }} />
                  <p>Feed inactive. Press start to begin analysis.</p>
                </div>
              )}
              <video 
                ref={videoRef} 
                autoPlay 
                playsInline 
                muted 
                style={{ width: '100%', height: '100%', objectFit: 'cover', display: isStreaming ? 'block' : 'none' }}
              />
              <canvas ref={canvasRef} width="640" height="480" style={{ display: 'none' }} />
              
              {metrics && isStreaming && (
                <div style={{ 
                  position: 'absolute', 
                  top: 20, 
                  right: 20, 
                  background: 'rgba(15, 23, 42, 0.8)', 
                  backdropFilter: 'blur(8px)',
                  padding: '12px 16px',
                  borderRadius: 'var(--radius-md)',
                  border: '1px solid rgba(255,255,255,0.1)',
                  minWidth: 160
                }}>
                  <div style={{ fontSize: '0.65rem', color: '#94a3b8', textTransform: 'uppercase', fontWeight: 700, marginBottom: 8 }}>Instance Metrics</div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    <div>
                      <div style={{ fontSize: '0.7rem', color: '#64748b' }}>Disruption</div>
                      <div style={{ fontSize: '1.2rem', fontWeight: 800, color: metrics.sleep_disruption_score > 0.6 ? 'var(--risk-high)' : 'var(--risk-low)' }}>
                        {(metrics.sleep_disruption_score * 100).toFixed(0)}%
                      </div>
                    </div>
                    <div>
                      <div style={{ fontSize: '0.7rem', color: '#64748b' }}>Intensity</div>
                      <div style={{ fontSize: '0.9rem', fontWeight: 600 }}>{metrics.motion_intensity.toFixed(3)}</div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Charts Row */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 24 }}>
            <div className="card">
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 16 }}>
                <Activity size={16} color="var(--brand-500)" />
                <span style={{ fontWeight: 700 }}>Motion Intensity</span>
              </div>
              <ResponsiveContainer width="100%" height={180}>
                <AreaChart data={history}>
                  <defs>
                    <linearGradient id="colorIntensity" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="var(--brand-500)" stopOpacity={0.3}/>
                      <stop offset="95%" stopColor="var(--brand-500)" stopOpacity={0}/>
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border-default)" opacity={0.5} />
                  <XAxis dataKey="time" hide />
                  <YAxis hide domain={[0, 1]} />
                  <Tooltip 
                    contentStyle={{ background: 'var(--surface-card)', border: '1px solid var(--border-default)', fontSize: '12px' }}
                  />
                  <Area type="monotone" dataKey="intensity" stroke="var(--brand-500)" fillOpacity={1} fill="url(#colorIntensity)" isAnimationActive={false} />
                </AreaChart>
              </ResponsiveContainer>
            </div>

            <div className="card">
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 16 }}>
                <AlertTriangle size={16} color="var(--risk-high)" />
                <span style={{ fontWeight: 700 }}>Disruption Score</span>
              </div>
              <ResponsiveContainer width="100%" height={180}>
                <LineChart data={history}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border-default)" opacity={0.5} />
                  <XAxis dataKey="time" hide />
                  <YAxis hide domain={[0, 1]} />
                  <Tooltip 
                    contentStyle={{ background: 'var(--surface-card)', border: '1px solid var(--border-default)', fontSize: '12px' }}
                  />
                  <Line type="stepAfter" dataKey="disruption" stroke="var(--risk-high)" strokeWidth={2} dot={false} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        {/* Sidebar Column */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
          {/* Analysis Results Card */}
          <div className="card" style={{ background: 'linear-gradient(to bottom, var(--surface-card), var(--bg-primary))' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 20 }}>
              <BarChart3 size={18} color="var(--brand-500)" />
              <span style={{ fontWeight: 700 }}>Window Summary</span>
              <button 
                onClick={fetchStats} 
                disabled={loading}
                style={{ marginLeft: 'auto', background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-tertiary)' }}
              >
                <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
              </button>
            </div>

            {stats ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                <div style={{ padding: '12px', background: 'var(--bg-tertiary)', borderRadius: 'var(--radius-sm)' }}>
                  <div style={{ fontSize: '0.7rem', color: 'var(--text-tertiary)', textTransform: 'uppercase', fontWeight: 600 }}>Avg Intensity</div>
                  <div style={{ fontSize: '1.25rem', fontWeight: 800 }}>{stats.mean_motion_intensity.toFixed(4)}</div>
                </div>
                <div style={{ padding: '12px', background: 'var(--bg-tertiary)', borderRadius: 'var(--radius-sm)' }}>
                  <div style={{ fontSize: '0.7rem', color: 'var(--text-tertiary)', textTransform: 'uppercase', fontWeight: 600 }}>Acceleration Peaks</div>
                  <div style={{ fontSize: '1.25rem', fontWeight: 800 }}>{stats.acceleration_peaks}</div>
                </div>
                <div style={{ padding: '12px', background: 'var(--bg-tertiary)', borderRadius: 'var(--radius-sm)' }}>
                  <div style={{ fontSize: '0.7rem', color: 'var(--text-tertiary)', textTransform: 'uppercase', fontWeight: 600 }}>High Disruption Events</div>
                  <div style={{ fontSize: '1.25rem', fontWeight: 800, color: stats.disruption_above_threshold > 0 ? 'var(--risk-high)' : 'inherit' }}>
                    {stats.disruption_above_threshold}
                  </div>
                </div>
              </div>
            ) : (
              <div style={{ textAlign: 'center', padding: '32px 0', color: 'var(--text-tertiary)', border: '1px dashed var(--border-default)', borderRadius: 'var(--radius-md)' }}>
                <p style={{ fontSize: '0.875rem' }}>No session data yet.</p>
              </div>
            )}

            <div style={{ marginTop: 24, display: 'flex', gap: 8 }}>
              <button className="btn btn-secondary" style={{ flex: 1 }} onClick={resetAnalyzer}>
                Reset
              </button>
            </div>
          </div>

          {/* Alerts Card */}
          <div className="card">
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 16 }}>
              <AlertTriangle size={18} color="var(--risk-moderate)" />
              <span style={{ fontWeight: 700 }}>Event Feed</span>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12, maxHeight: 300, overflowY: 'auto' }}>
              {alerts.length === 0 ? (
                <p style={{ fontSize: '0.8rem', color: 'var(--text-tertiary)', textAlign: 'center', padding: '20px 0' }}>
                  No significant events detected.
                </p>
              ) : (
                alerts.map(alert => (
                  <Alert key={alert.id} type={alert.type}>
                    <div style={{ fontSize: '0.7rem', opacity: 0.7 }}>{alert.time}</div>
                    <div style={{ fontWeight: 600, fontSize: '0.85rem' }}>{alert.message}</div>
                  </Alert>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
