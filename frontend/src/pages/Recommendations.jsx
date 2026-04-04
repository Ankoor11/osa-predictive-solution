import {
  Moon, Activity, Stethoscope, Watch,
  AlertTriangle, ArrowRight, CheckCircle, ChevronRight
} from 'lucide-react'
import Alert from '../components/common/Alert'
import { mockRecommendations } from '../data/mockData'

const iconMap = {
  moon: Moon,
  activity: Activity,
  stethoscope: Stethoscope,
  watch: Watch,
}

const priorityConfig = {
  high: { label: 'High Priority', color: 'var(--risk-high)', bg: 'var(--risk-high-bg)' },
  medium: { label: 'Medium', color: 'var(--risk-moderate)', bg: 'var(--risk-moderate-bg)' },
  low: { label: 'Low', color: 'var(--risk-low)', bg: 'var(--risk-low-bg)' },
}

export default function Recommendations() {
  const data = mockRecommendations

  return (
    <div className="animate-fade-in">
      <div className="page-header">
        <h1 className="page-title">Personalized Recommendations</h1>
        <p className="page-subtitle">Evidence-based suggestions tailored to your risk profile</p>
      </div>

      {/* High risk alert */}
      {data.riskLevel === 'high' && (
        <Alert type="danger" style={{ marginBottom: 24 }}>
          <div>
            <strong style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 4 }}>
              <AlertTriangle size={16} />
              Immediate Medical Consultation Recommended
            </strong>
            Your risk assessment indicates a high probability of OSA. We strongly recommend scheduling an appointment with a sleep medicine specialist for a professional evaluation and possible polysomnography.
          </div>
        </Alert>
      )}

      <div className="stagger-children" style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
        {data.categories.map((cat, ci) => {
          const Icon = iconMap[cat.icon] || Activity

          return (
            <div key={ci} className="card animate-fade-in">
              <div style={{
                display: 'flex',
                alignItems: 'center',
                gap: 14,
                marginBottom: 20,
                paddingBottom: 16,
                borderBottom: '1px solid var(--border-default)',
              }}>
                <div style={{
                  width: 44,
                  height: 44,
                  borderRadius: 'var(--radius-md)',
                  background: 'var(--bg-tertiary)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  flexShrink: 0,
                }}>
                  <Icon size={22} color="var(--brand-500)" />
                </div>
                <div>
                  <div style={{ fontWeight: 700, fontSize: '1.1rem' }}>{cat.title}</div>
                  <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                    {cat.items.length} recommendations
                  </div>
                </div>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                {cat.items.map((item, ii) => {
                  const p = priorityConfig[item.priority]
                  return (
                    <div
                      key={ii}
                      style={{
                        display: 'flex',
                        alignItems: 'flex-start',
                        gap: 14,
                        padding: '14px 16px',
                        borderRadius: 'var(--radius-md)',
                        background: 'var(--bg-primary)',
                        border: '1px solid var(--border-default)',
                        transition: 'all var(--transition-fast)',
                      }}
                    >
                      <ChevronRight
                        size={18}
                        color={p.color}
                        style={{ marginTop: 2, flexShrink: 0 }}
                      />
                      <div style={{ flex: 1 }}>
                        <div style={{
                          fontSize: '0.9rem',
                          color: 'var(--text-primary)',
                          lineHeight: 1.6,
                        }}>
                          {item.text}
                        </div>
                      </div>
                      <span style={{
                        fontSize: '0.65rem',
                        fontWeight: 600,
                        textTransform: 'uppercase',
                        letterSpacing: '0.04em',
                        padding: '3px 8px',
                        borderRadius: 999,
                        background: p.bg,
                        color: p.color,
                        whiteSpace: 'nowrap',
                        flexShrink: 0,
                      }}>
                        {p.label}
                      </span>
                    </div>
                  )
                })}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
