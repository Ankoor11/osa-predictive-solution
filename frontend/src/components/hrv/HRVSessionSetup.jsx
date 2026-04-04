import { useState, useEffect } from 'react'
import { Smartphone, MonitorPlay, ArrowRight } from 'lucide-react'

export default function HRVSessionSetup({ onStart }) {
  const [mode, setMode] = useState('desktop')

  // Auto-detect mobile vs desktop
  useEffect(() => {
    const isMobileUserAgent = /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini/i.test(navigator.userAgent)
    if (isMobileUserAgent || window.innerWidth < 768) {
      setMode('mobile')
    }
  }, [])

  return (
    <div className="card animate-fade-in" style={{ padding: '2rem', maxWidth: 600, margin: '0 auto' }}>
      <h2 style={{ fontSize: '1.25rem', marginBottom: 8, fontWeight: 700 }}>Select Capture Mode</h2>
      <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', marginBottom: 24 }}>
        Choose your device type. Mobile mode will attempt to activate the rear camera flash (torch) for better rPPG signal quality.
      </p>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16, marginBottom: 32 }}>
        <button
          onClick={() => setMode('desktop')}
          style={{
            display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 12,
            padding: '24px 16px',
            borderRadius: 'var(--radius-md)',
            border: `2px solid ${mode === 'desktop' ? 'var(--brand-500)' : 'var(--border-default)'}`,
            background: mode === 'desktop' ? 'rgba(51,129,255,0.05)' : 'transparent',
            cursor: 'pointer',
            transition: 'all 0.2s ease',
            color: 'inherit'
          }}
        >
          <MonitorPlay size={32} color={mode === 'desktop' ? 'var(--brand-500)' : 'var(--text-tertiary)'} />
          <div style={{ fontWeight: 600 }}>Desktop / Laptop</div>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-tertiary)', textAlign: 'center' }}>
            Uses front-facing webcam
          </div>
        </button>

        <button
          onClick={() => setMode('mobile')}
          style={{
            display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 12,
            padding: '24px 16px',
            borderRadius: 'var(--radius-md)',
            border: `2px solid ${mode === 'mobile' ? 'var(--brand-500)' : 'var(--border-default)'}`,
            background: mode === 'mobile' ? 'rgba(51,129,255,0.05)' : 'transparent',
            cursor: 'pointer',
            transition: 'all 0.2s ease',
            color: 'inherit'
          }}
        >
          <Smartphone size={32} color={mode === 'mobile' ? 'var(--brand-500)' : 'var(--text-tertiary)'} />
          <div style={{ fontWeight: 600 }}>Mobile Phone</div>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-tertiary)', textAlign: 'center' }}>
            Uses rear camera + Torch
          </div>
        </button>
      </div>

      <div style={{ background: 'var(--surface-bg)', padding: 16, borderRadius: 8, marginBottom: 24, fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
        <strong>Instructions:</strong> Once started, place your index fingertip gently but completely over the camera lens {mode === 'mobile' && 'and flash'}. Do not press too hard.
      </div>

      <button className="btn btn-primary" style={{ width: '100%', padding: '16px', fontSize: '1rem' }} onClick={() => onStart(mode)}>
        Start Sensor Session <ArrowRight size={18} style={{ marginLeft: 8 }} />
      </button>
    </div>
  )
}
