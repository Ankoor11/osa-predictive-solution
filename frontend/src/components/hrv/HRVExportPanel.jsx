import { Download, CheckCircle, ArrowLeft } from 'lucide-react'

export default function HRVExportPanel({ hrvWindows, rawRRIntervals, tsRows, onDownloadHRV, onDownloadRR, onDownloadTS, onReset }) {
  const windowCount = hrvWindows.length
  const rrCount = rawRRIntervals.length

  return (
    <div className="card animate-fade-in" style={{ padding: '2rem', maxWidth: 600, margin: '0 auto', textAlign: 'center' }}>
      <div style={{ display: 'inline-flex', padding: 16, borderRadius: '50%', background: 'rgba(34,197,94,0.1)', marginBottom: 24 }}>
        <CheckCircle size={48} color="var(--risk-low)" />
      </div>
      
      <h2 style={{ fontSize: '1.5rem', fontWeight: 800, marginBottom: 8 }}>Session Completed</h2>
      <p style={{ color: 'var(--text-secondary)', marginBottom: 32 }}>
        Successfully recorded {rrCount} cardiac cycles across {windowCount > 0 ? windowCount : '< 1'} minute(s).
      </p>

      {/* Summary Stats */}
      {windowCount > 0 && (
        <div style={{ background: 'var(--surface-bg)', padding: '24px', borderRadius: 'var(--radius-md)', marginBottom: 32, textAlign: 'left' }}>
          <div style={{ fontWeight: 700, marginBottom: 16, color: 'var(--text-primary)' }}>Session Averages</div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
            {['mean_HR', 'SDNN', 'RMSSD', 'LF_HF_ratio'].map(key => {
               const avg = hrvWindows.reduce((sum, w) => sum + w[key], 0) / windowCount
               return (
                 <div key={key} style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-default)', paddingBottom: 8 }}>
                   <span style={{ color: 'var(--text-secondary)', fontSize: '0.85rem' }}>{key.replace('_', ' ')}</span>
                   <span style={{ fontWeight: 600 }}>{avg.toFixed(1)}</span>
                 </div>
               )
            })}
          </div>
        </div>
      )}

      {windowCount === 0 && (
        <div style={{ background: 'rgba(239, 68, 68, 0.05)', color: 'var(--risk-high)', padding: 16, borderRadius: 8, marginBottom: 32, fontSize: '0.85rem' }}>
          Warning: Session was too short (less than 60 seconds) to generate complete HRV window metrics. You can still download the raw RR intervals below.
        </div>
      )}

      <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        {tsRows && tsRows.length > 0 && (
          <button 
            className="btn btn-primary" 
            style={{ width: '100%', padding: 16, display: 'flex', justifyContent: 'center', gap: 12, background: 'var(--brand-500)' }} 
            onClick={onDownloadTS}
          >
            <Download size={18} /> Export Time-Series Model Data ({tsRows.length} points)
          </button>
        )}

        <button 
          className="btn btn-secondary" 
          style={{ width: '100%', padding: 16, display: 'flex', justifyContent: 'center', gap: 12 }} 
          onClick={onDownloadHRV}
          disabled={windowCount === 0}
        >
          <Download size={18} /> Export Windowed HRV Metrics
        </button>
        
        <button 
          className="btn btn-secondary" 
          style={{ width: '100%', padding: 16, display: 'flex', justifyContent: 'center', gap: 12 }} 
          onClick={onDownloadRR}
          disabled={rrCount === 0}
        >
           Export Raw RR Intervals
        </button>
      </div>

      <button onClick={onReset} style={{ background: 'none', border: 'none', color: 'var(--text-tertiary)', fontSize: '0.85rem', marginTop: 32, display: 'inline-flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
        <ArrowLeft size={14} /> Start New Session
      </button>
    </div>
  )
}
