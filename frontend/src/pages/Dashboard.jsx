import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, Area, AreaChart
} from 'recharts'
import {
  TrendingUp, TrendingDown, Clock, Play,
  Upload, ArrowRight, Heart, Activity, Moon, Volume2, Camera
} from 'lucide-react'
import RiskScoreRing from '../components/common/RiskScoreRing'
import { SkeletonCard, SkeletonRing } from '../components/common/Skeleton'
import { mockDashboardData } from '../data/mockData'

const statIcons = {
  'Avg Heart Rate': Heart,
  'HRV Index': Activity,
  'Sleep Duration': Moon,
  'Snoring Nights': Volume2,
}

function CustomTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null
  return (
    <div className="custom-tooltip" style={{
      background: 'var(--surface-card)',
      border: '1px solid var(--border-default)',
      borderRadius: 'var(--radius-sm)',
      padding: '12px 16px',
      boxShadow: 'var(--shadow-lg)',
    }}>
      <div style={{ fontSize: '0.75rem', color: 'var(--text-tertiary)', marginBottom: 4 }}>{label}</div>
      <div style={{ fontSize: '1.1rem', fontWeight: 700, color: 'var(--text-primary)' }}>
        Risk: {payload[0].value}%
      </div>
    </div>
  )
}

export default function Dashboard() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)

  const [backendStatus, setBackendStatus] = useState(null)

  useEffect(() => {
    // Check backend health
    const healthUrl = import.meta.env.VITE_API_BASE_URL 
      ? `${import.meta.env.VITE_API_BASE_URL}/health`
      : '/api/health'
      
    fetch(healthUrl)
      .then(res => res.json())
      .then(status => setBackendStatus(status))
      .catch(err => {
        console.error('Backend unreachable:', err)
        setBackendStatus({ status: 'error' })
      })

    // Simulate API call for data
    const timer = setTimeout(() => {
      setData(mockDashboardData)
      setLoading(false)
    }, 800)
    return () => clearTimeout(timer)
  }, [])

  if (loading) {
    return (
      <div>
        <div className="page-header">
          <h1 className="page-title">Dashboard</h1>
          <p className="page-subtitle">Your OSA risk overview</p>
        </div>
        <div className="grid-cards grid-cards-2" style={{ marginBottom: 24 }}>
          <SkeletonCard height={280} />
          <SkeletonCard height={280} />
        </div>
        <div className="grid-cards grid-cards-4">
          <SkeletonCard height={120} />
          <SkeletonCard height={120} />
          <SkeletonCard height={120} />
          <SkeletonCard height={120} />
        </div>
      </div>
    )
  }

  const riskColor = data.riskLevel === 'high' ? 'var(--risk-high)' :
    data.riskLevel === 'moderate' ? 'var(--risk-moderate)' : 'var(--risk-low)'

  return (
    <div className="animate-fade-in">
      <div className="page-header">
        <h1 className="page-title">Dashboard</h1>
        <p className="page-subtitle">Your OSA risk overview and health insights</p>

        {backendStatus && (
          <div style={{
            marginTop: 12,
            display: 'inline-flex',
            alignItems: 'center',
            gap: 8,
            padding: '4px 12px',
            borderRadius: 999,
            fontSize: '0.75rem',
            fontWeight: 600,
            background: backendStatus.status === 'ok' ? 'var(--risk-low-bg)' : 'var(--risk-high-bg)',
            color: backendStatus.status === 'ok' ? 'var(--risk-low)' : 'var(--risk-high)',
          }}>
            <div style={{
              width: 6, height: 6, borderRadius: '50%',
              background: backendStatus.status === 'ok' ? 'var(--risk-low)' : 'var(--risk-high)',
              boxShadow: `0 0 4px ${backendStatus.status === 'ok' ? 'var(--risk-low)' : 'var(--risk-high)'}`
            }} />
            {backendStatus.status === 'ok'
              ? `System Online (Models: ${backendStatus.models})`
              : 'System Offline — Backend Unreachable'}
          </div>
        )}
      </div>

      {/* Top cards */}
      <div className="grid-cards stagger-children" style={{
        display: 'grid',
        gridTemplateColumns: 'minmax(300px, 1fr) 2fr',
        gap: 24,
        marginBottom: 24,
      }}>
        {/* Risk Score Card */}
        <div className="card animate-fade-in" style={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          gap: 20,
          background: `linear-gradient(135deg, var(--surface-card), var(--surface-card))`,
          position: 'relative',
          overflow: 'hidden',
        }}>
          {/* Decorative glow */}
          <div style={{
            position: 'absolute',
            top: -60,
            right: -60,
            width: 180,
            height: 180,
            borderRadius: '50%',
            background: `${riskColor}10`,
            filter: 'blur(40px)',
          }} />

          <div style={{
            fontSize: '0.7rem',
            fontWeight: 600,
            textTransform: 'uppercase',
            letterSpacing: '0.08em',
            color: 'var(--text-secondary)',
          }}>
            Overall OSA Risk
          </div>

          <RiskScoreRing score={data.riskScore} size={200} strokeWidth={14} />

          <div className={`risk-badge ${data.riskLevel}`}>
            {data.riskLevel === 'high' && <TrendingUp size={14} />}
            {data.riskLevel} risk
          </div>

          <div style={{
            display: 'flex',
            alignItems: 'center',
            gap: 6,
            fontSize: '0.75rem',
            color: 'var(--text-tertiary)',
          }}>
            <Clock size={12} />
            Last updated: {new Date(data.lastAnalysis).toLocaleString()}
          </div>
        </div>

        {/* Trend Chart + Summary */}
        <div className="card animate-fade-in" style={{ display: 'flex', flexDirection: 'column' }}>
          <div style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            marginBottom: 20,
          }}>
            <div>
              <div style={{ fontWeight: 700, fontSize: '1.1rem' }}>Risk Trend</div>
              <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>Last 7 days</div>
            </div>
            <span className={`risk-badge ${data.riskLevel}`} style={{ fontSize: '0.7rem' }}>
              <TrendingUp size={12} /> +27pts this week
            </span>
          </div>

          <div style={{ flex: 1, minHeight: 200 }}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.trendData} margin={{ top: 5, right: 10, left: -20, bottom: 0 }}>
                <defs>
                  <linearGradient id="riskGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor={riskColor} stopOpacity={0.3} />
                    <stop offset="95%" stopColor={riskColor} stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border-default)" opacity={0.5} />
                <XAxis
                  dataKey="date"
                  tick={{ fill: 'var(--text-tertiary)', fontSize: 12 }}
                  axisLine={{ stroke: 'var(--border-default)' }}
                  tickLine={false}
                />
                <YAxis
                  domain={[0, 100]}
                  tick={{ fill: 'var(--text-tertiary)', fontSize: 12 }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip content={<CustomTooltip />} />
                <Area
                  type="monotone"
                  dataKey="score"
                  stroke={riskColor}
                  strokeWidth={3}
                  fill="url(#riskGrad)"
                  dot={{ r: 4, fill: riskColor, stroke: 'var(--surface-card)', strokeWidth: 2 }}
                  activeDot={{ r: 6 }}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>

          {/* Summary */}
          <div style={{
            marginTop: 16,
            padding: '14px 18px',
            background: `${riskColor}08`,
            border: `1px solid ${riskColor}20`,
            borderRadius: 'var(--radius-md)',
            fontSize: '0.85rem',
            color: 'var(--text-secondary)',
            lineHeight: 1.6,
          }}>
            💡 {data.summary}
          </div>
        </div>
      </div>

      {/* Quick Stats */}
      <div className="grid-cards grid-cards-4 stagger-children" style={{ marginBottom: 24 }}>
        {data.quickStats.map((stat, i) => {
          const Icon = statIcons[stat.label] || Activity
          return (
            <div key={i} className="card card-hoverable animate-fade-in" style={{
              display: 'flex',
              alignItems: 'center',
              gap: 16,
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
                <Icon size={20} color="var(--brand-500)" />
              </div>
              <div>
                <div style={{
                  fontSize: '0.7rem',
                  fontWeight: 600,
                  color: 'var(--text-tertiary)',
                  textTransform: 'uppercase',
                  letterSpacing: '0.04em',
                }}>
                  {stat.label}
                </div>
                <div style={{
                  fontSize: '1.25rem',
                  fontWeight: 700,
                  color: 'var(--text-primary)',
                  letterSpacing: '-0.02em',
                }}>
                  {stat.value}
                </div>
              </div>
              <div style={{ marginLeft: 'auto' }}>
                {stat.trend === 'up' ? (
                  <TrendingUp size={16} color="var(--risk-high)" />
                ) : (
                  <TrendingDown size={16} color="var(--risk-moderate)" />
                )}
              </div>
            </div>
          )
        })}
      </div>

      {/* CTA Buttons */}
      <div className="grid-cards grid-cards-3">
        <Link to="/predict" className="card card-hoverable animate-fade-in" style={{
          textDecoration: 'none',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          background: 'linear-gradient(135deg, rgba(51,129,255,0.08), rgba(139,92,246,0.05))',
          borderColor: 'rgba(51,129,255,0.2)',
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
            <div style={{
              width: 48,
              height: 48,
              borderRadius: 'var(--radius-md)',
              background: 'linear-gradient(135deg, #3381ff, #8b5cf6)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}>
              <Play size={22} color="white" />
            </div>
            <div>
              <div style={{ fontWeight: 700, color: 'var(--text-primary)', fontSize: '1rem' }}>
                Run New Prediction
              </div>
              <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                Enter health data for risk analysis
              </div>
            </div>
          </div>
          <ArrowRight size={20} color="var(--brand-500)" />
        </Link>

        <Link to="/timeseries" className="card card-hoverable animate-fade-in" style={{
          textDecoration: 'none',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          background: 'linear-gradient(135deg, rgba(34,197,94,0.08), rgba(16,185,129,0.05))',
          borderColor: 'rgba(34,197,94,0.2)',
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
            <div style={{
              width: 48,
              height: 48,
              borderRadius: 'var(--radius-md)',
              background: 'linear-gradient(135deg, #22c55e, #10b981)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}>
              <Upload size={22} color="white" />
            </div>
            <div>
              <div style={{ fontWeight: 700, color: 'var(--text-primary)', fontSize: '1rem' }}>
                Upload Wearable Data
              </div>
              <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                Import CSV from your health app
              </div>
            </div>
          </div>
          <ArrowRight size={20} color="var(--risk-low)" />
        </Link>

        <Link to="/actigraphy" className="card card-hoverable animate-fade-in" style={{
          textDecoration: 'none',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          background: 'linear-gradient(135deg, rgba(239,68,68,0.08), rgba(245,158,11,0.05))',
          borderColor: 'rgba(239,68,68,0.2)',
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
            <div style={{
              width: 48,
              height: 48,
              borderRadius: 'var(--radius-md)',
              background: 'linear-gradient(135deg, #ef4444, #f59e0b)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}>
              <Camera size={22} color="white" />
            </div>
            <div>
              <div style={{ fontWeight: 700, color: 'var(--text-primary)', fontSize: '1rem' }}>
                Motion Monitoring
              </div>
              <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                Real-time camera actigraphy analysis
              </div>
            </div>
          </div>
          <ArrowRight size={20} color="var(--risk-high)" />
        </Link>
      </div>
    </div>
  )
}
