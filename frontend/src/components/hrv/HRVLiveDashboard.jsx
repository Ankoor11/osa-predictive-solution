import { useEffect, useState } from 'react'
import { LineChart, Line, YAxis, ResponsiveContainer } from 'recharts'
import { Activity, Clock, Heart, AlertTriangle, Hand, Zap } from 'lucide-react'

function formatTime(seconds) {
  const m = Math.floor(seconds / 60).toString().padStart(2, '0')
  const s = (seconds % 60).toString().padStart(2, '0')
  return `${m}:${s}`
}

// Signal quality guidance messages
const QUALITY_CONFIG = {
  CALIBRATING: {
    color: 'var(--text-tertiary)',
    bg: 'rgba(148, 163, 184, 0.1)',
    icon: null,
    guidance: 'Calibrating sensor... hold steady.',
  },
  NO_FINGER: {
    color: 'var(--risk-high)',
    bg: 'rgba(239, 68, 68, 0.1)',
    icon: Hand,
    guidance: 'Place your fingertip firmly over the camera lens and flash.',
  },
  SATURATED: {
    color: 'var(--risk-moderate)',
    bg: 'rgba(234, 179, 8, 0.1)',
    icon: Zap,
    guidance: 'Pressing too hard — ease finger pressure slightly.',
  },
  POOR: {
    color: 'var(--risk-high)',
    bg: 'rgba(239, 68, 68, 0.1)',
    icon: AlertTriangle,
    guidance: 'Weak signal. Adjust finger position to fully cover the camera.',
  },
  FAIR: {
    color: 'var(--risk-moderate)',
    bg: 'rgba(234, 179, 8, 0.1)',
    icon: null,
    guidance: 'Signal detected — hold steady for best accuracy.',
  },
  GOOD: {
    color: 'var(--risk-low)',
    bg: 'rgba(34, 197, 94, 0.1)',
    icon: null,
    guidance: null,
  },
}

export default function HRVLiveDashboard({ 
  videoRef, canvasRef, 
  liveSignal, signalQuality, fingerDetected,
  currentHR, currentRR, 
  hrvWindows, 
  onStop 
}) {
  const [elapsed, setElapsed] = useState(0)

  useEffect(() => {
    const timer = setInterval(() => setElapsed(s => s + 1), 1000)
    return () => clearInterval(timer)
  }, [])

  const latestHRV = hrvWindows.length > 0 ? hrvWindows[hrvWindows.length - 1] : null
  const qConfig = QUALITY_CONFIG[signalQuality] || QUALITY_CONFIG.CALIBRATING

  // Only show HR/RR values when finger is actually detected
  const displayHR = fingerDetected && currentHR > 0 ? currentHR : '--'
  const displayRR = fingerDetected && currentRR > 0 ? currentRR : '--'

  return (
    <div className="animate-fade-in" style={{ display: 'grid', gridTemplateColumns: 'minmax(300px, 1fr) 2fr', gap: 24, alignItems: 'start' }}>
      
      {/* Visuals column */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 700 }}>
              <div style={{ 
                width: 10, height: 10, borderRadius: '50%', 
                background: fingerDetected ? 'var(--brand-500)' : 'var(--risk-high)', 
                animation: fingerDetected ? 'pulse 2s infinite' : 'none' 
              }} />
              {fingerDetected ? 'Live Sensor Feed' : 'Waiting for Signal'}
            </div>
            <div style={{ fontSize: '1.2rem', fontFamily: 'monospace', fontWeight: 600 }}>{formatTime(elapsed)}</div>
          </div>
          
          <div style={{ position: 'relative', width: '100%', aspectRatio: '4/3', borderRadius: 'var(--radius-md)', overflow: 'hidden', background: '#000' }}>
            <video ref={videoRef} playsInline autoPlay muted style={{ width: '100%', height: '100%', objectFit: 'cover', opacity: 0.3 }} />
            <canvas ref={canvasRef} width={50} height={50} style={{ display: 'none' }} />
          </div>

          <div style={{ marginTop: 16 }}>
            <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: 8, textTransform: 'uppercase' }}>
              Signal Quality
            </div>
            <div style={{ 
              display: 'flex', alignItems: 'center', gap: 8, padding: '8px 12px', borderRadius: 8,
              background: qConfig.bg,
              color: qConfig.color,
            }}>
              {qConfig.icon && (() => { const Icon = qConfig.icon; return <Icon size={16} /> })()}
              <span style={{ fontWeight: 700 }}>{signalQuality}</span>
            </div>
            {qConfig.guidance && (
               <p style={{ fontSize: '0.75rem', color: 'var(--text-tertiary)', marginTop: 8 }}>
                 {qConfig.guidance}
               </p>
            )}
          </div>
        </div>

        <button className="btn btn-danger" style={{ width: '100%', padding: 16 }} onClick={onStop}>
          Stop Recording & View Analysis
        </button>
      </div>

      {/* Metrics column */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
        
        <div className="grid-cards grid-cards-2">
          <div className="card" style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', padding: 32 }}>
            <Heart size={24} color="var(--risk-high)" style={{ marginBottom: 12, animation: fingerDetected && currentHR > 0 ? 'pulse 1s infinite' : 'none' }} />
            <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', fontWeight: 600, textTransform: 'uppercase' }}>Current Heart Rate</div>
            <div style={{ fontSize: '3rem', fontWeight: 800, color: fingerDetected ? 'var(--text-primary)' : 'var(--text-tertiary)' }}>{displayHR}</div>
            <div style={{ fontSize: '0.9rem', color: 'var(--text-tertiary)' }}>BPM</div>
          </div>
          
          <div className="card" style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', padding: 32 }}>
            <Clock size={24} color="var(--brand-500)" style={{ marginBottom: 12 }} />
            <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', fontWeight: 600, textTransform: 'uppercase' }}>Latest RR Interval</div>
            <div style={{ fontSize: '3rem', fontWeight: 800, color: fingerDetected ? 'var(--text-primary)' : 'var(--text-tertiary)' }}>{displayRR}</div>
            <div style={{ fontSize: '0.9rem', color: 'var(--text-tertiary)' }}>ms</div>
          </div>
        </div>

        <div className="card">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 16 }}>
            <Activity size={18} color="var(--risk-moderate)" />
            <div style={{ fontWeight: 700 }}>Live PPG Waveform (rPPG)</div>
          </div>
          <div style={{ height: 180, width: '100%' }}>
            <ResponsiveContainer>
               <LineChart data={liveSignal} margin={{ top: 5, right: 0, bottom: 5, left: -20 }}>
                  <YAxis domain={['auto', 'auto']} tick={false} axisLine={false} />
                  <Line type="monotone" dataKey="value" stroke="var(--risk-high)" strokeWidth={2} dot={false} isAnimationActive={false} />
               </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
           <div style={{ fontWeight: 700, marginBottom: 16 }}>Latest HRV Window Metrics (updates every 60s)</div>
           {latestHRV ? (
             <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 16 }}>
               <div><div style={{ fontSize: '0.75rem', color: 'var(--text-tertiary)' }}>SDNN</div><div style={{ fontWeight: 700 }}>{latestHRV.SDNN}ms</div></div>
               <div><div style={{ fontSize: '0.75rem', color: 'var(--text-tertiary)' }}>RMSSD</div><div style={{ fontWeight: 700 }}>{latestHRV.RMSSD}ms</div></div>
               <div><div style={{ fontSize: '0.75rem', color: 'var(--text-tertiary)' }}>pNN50</div><div style={{ fontWeight: 700 }}>{latestHRV.pNN50}%</div></div>
               <div><div style={{ fontSize: '0.75rem', color: 'var(--text-tertiary)' }}>LF/HF Ratio</div><div style={{ fontWeight: 700 }}>{latestHRV.LF_HF_ratio}</div></div>
             </div>
           ) : (
             <div style={{ padding: '24px 0', textAlign: 'center', color: 'var(--text-tertiary)', fontSize: '0.85rem' }}>
               {fingerDetected 
                 ? 'Gathering sufficient data... hold steady for at least 60 seconds.'
                 : 'Waiting for valid finger signal before computing HRV metrics.'
               }
             </div>
           )}
        </div>

      </div>
    </div>
  )
}
