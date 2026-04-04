import { useState, useMemo } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Cell, AreaChart, Area,
  ReferenceArea
} from 'recharts'
import { Lightbulb, SlidersHorizontal, Target, TrendingDown } from 'lucide-react'
import Alert from '../components/common/Alert'
import RiskScoreRing from '../components/common/RiskScoreRing'
import { mockExplanations, generateMockTimeSeriesData } from '../data/mockData'

function SHAPTooltip({ active, payload }) {
  if (!active || !payload?.length) return null
  const d = payload[0].payload
  return (
    <div style={{
      background: 'var(--surface-card)',
      border: '1px solid var(--border-default)',
      borderRadius: 'var(--radius-sm)',
      padding: '12px 16px',
      boxShadow: 'var(--shadow-lg)',
    }}>
      <div style={{ fontWeight: 700, marginBottom: 4 }}>{d.feature}</div>
      <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
        Current value: <strong>{d.value}</strong>
      </div>
      <div style={{
        fontSize: '0.8rem',
        marginTop: 4,
        fontWeight: 600,
        color: d.shap > 0 ? 'var(--risk-high)' : 'var(--risk-low)',
      }}>
        SHAP impact: {d.shap > 0 ? '+' : ''}{d.shap.toFixed(3)}
        {d.shap > 0 ? ' (increases risk)' : ' (decreases risk)'}
      </div>
    </div>
  )
}

export default function Explainability() {
  const [bmiSlider, setBmiSlider] = useState(mockExplanations.counterfactual.currentBMI)
  const data = mockExplanations

  // Calculate counterfactual risk from slider
  const cfRisk = useMemo(() => {
    const scenarios = data.counterfactual.scenarios
    if (bmiSlider >= data.counterfactual.currentBMI) return data.counterfactual.currentRisk
    // Linear interpolation
    for (let i = 0; i < scenarios.length - 1; i++) {
      if (bmiSlider >= scenarios[i + 1].bmi && bmiSlider <= scenarios[i].bmi) {
        const ratio = (bmiSlider - scenarios[i + 1].bmi) / (scenarios[i].bmi - scenarios[i + 1].bmi)
        return Math.round(scenarios[i + 1].risk + ratio * (scenarios[i].risk - scenarios[i + 1].risk))
      }
    }
    return scenarios[scenarios.length - 1].risk
  }, [bmiSlider, data])

  // Generate time-series for segment highlighting
  const tsData = useMemo(() => {
    return generateMockTimeSeriesData(480)
      .filter((_, i) => i % 4 === 0)
      .map((d, i) => ({
        idx: i,
        hr: d.heart_rate,
        time: new Date(d.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      }))
  }, [])

  const shapData = data.shapValues.map(d => ({
    ...d,
    absShap: Math.abs(d.shap),
  }))

  return (
    <div className="animate-fade-in">
      <div className="page-header">
        <h1 className="page-title">Explainability — XAI Insights</h1>
        <p className="page-subtitle">Understand why the model made its predictions using SHAP analysis and counterfactual reasoning</p>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 24, alignItems: 'start' }}>
        {/* SHAP Feature Importance */}
        <div className="card" style={{ gridColumn: '1 / -1' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 20 }}>
            <div style={{
              width: 36, height: 36, borderRadius: 'var(--radius-sm)',
              background: 'linear-gradient(135deg, #f59e0b, #ef4444)',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}>
              <Target size={18} color="white" />
            </div>
            <div>
              <div style={{ fontWeight: 700, fontSize: '1.05rem' }}>SHAP Feature Importance</div>
              <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                Top contributing factors to your risk prediction
              </div>
            </div>
          </div>

          <ResponsiveContainer width="100%" height={380}>
            <BarChart
              data={shapData}
              layout="vertical"
              margin={{ top: 0, right: 20, left: 10, bottom: 0 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border-default)" opacity={0.4} horizontal={false} />
              <XAxis
                type="number"
                tick={{ fill: 'var(--text-tertiary)', fontSize: 11 }}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                type="category"
                dataKey="feature"
                width={160}
                tick={{ fill: 'var(--text-secondary)', fontSize: 12 }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip content={<SHAPTooltip />} />
              <Bar dataKey="absShap" radius={[0, 6, 6, 0]} barSize={22}>
                {shapData.map((entry, i) => (
                  <Cell
                    key={i}
                    fill={entry.direction === 'risk' ? 'var(--risk-high)' : 'var(--risk-low)'}
                    opacity={0.85}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>

          <div style={{ display: 'flex', gap: 20, marginTop: 12, fontSize: '0.75rem', color: 'var(--text-tertiary)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <div style={{ width: 10, height: 10, borderRadius: 2, background: 'var(--risk-high)' }} />
              Increases OSA risk
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <div style={{ width: 10, height: 10, borderRadius: 2, background: 'var(--risk-low)' }} />
              Decreases OSA risk (protective)
            </div>
          </div>
        </div>

        {/* Time-Series Explanation */}
        <div className="card">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 16 }}>
            <Lightbulb size={18} color="var(--risk-moderate)" />
            <div style={{ fontWeight: 700 }}>Risky Segments in Sleep Data</div>
          </div>

          <ResponsiveContainer width="100%" height={250}>
            <AreaChart data={tsData} margin={{ top: 5, right: 10, left: -20, bottom: 0 }}>
              <defs>
                <linearGradient id="hrGradXai" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="var(--brand-500)" stopOpacity={0.2} />
                  <stop offset="95%" stopColor="var(--brand-500)" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border-default)" opacity={0.3} />
              <XAxis dataKey="time" tick={{ fill: 'var(--text-tertiary)', fontSize: 9 }} axisLine={false} tickLine={false} interval="preserveStartEnd" />
              <YAxis tick={{ fill: 'var(--text-tertiary)', fontSize: 10 }} axisLine={false} tickLine={false} />
              <Tooltip contentStyle={{ background: 'var(--surface-card)', border: '1px solid var(--border-default)', borderRadius: 'var(--radius-sm)' }} />
              {/* Highlight risky segments */}
              {data.timeSeriesExplanation.riskySegments.map((seg, i) => (
                <ReferenceArea
                  key={i}
                  x1={tsData[Math.min(seg.start / 4, tsData.length - 1)]?.time}
                  x2={tsData[Math.min(seg.end / 4, tsData.length - 1)]?.time}
                  fill={seg.severity === 'high' ? 'var(--risk-high)' : 'var(--risk-moderate)'}
                  fillOpacity={0.12}
                  stroke={seg.severity === 'high' ? 'var(--risk-high)' : 'var(--risk-moderate)'}
                  strokeOpacity={0.3}
                  strokeDasharray="4 4"
                />
              ))}
              <Area type="monotone" dataKey="hr" stroke="var(--brand-500)" strokeWidth={1.5} fill="url(#hrGradXai)" dot={false} />
            </AreaChart>
          </ResponsiveContainer>

          <div style={{ marginTop: 12, display: 'flex', flexDirection: 'column', gap: 6 }}>
            {data.timeSeriesExplanation.riskySegments.map((seg, i) => (
              <Alert key={i} type={seg.severity === 'high' ? 'danger' : 'warning'}>
                {seg.label}
              </Alert>
            ))}
          </div>
        </div>

        {/* Counterfactual Panel */}
        <div className="card">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 20 }}>
            <SlidersHorizontal size={18} color="var(--brand-500)" />
            <div>
              <div style={{ fontWeight: 700 }}>Counterfactual Analysis</div>
              <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                See how changing BMI affects your risk
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', marginBottom: 24 }}>
            <RiskScoreRing score={cfRisk} size={140} strokeWidth={10} />
          </div>

          <div style={{ padding: '0 8px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem', marginBottom: 8 }}>
              <span style={{ color: 'var(--text-secondary)' }}>BMI</span>
              <span style={{ fontWeight: 700, fontSize: '1.1rem', color: 'var(--text-primary)', fontFamily: 'monospace' }}>
                {bmiSlider.toFixed(1)}
              </span>
            </div>
            <input
              type="range"
              min="18"
              max={data.counterfactual.currentBMI}
              step="0.5"
              value={bmiSlider}
              onChange={(e) => setBmiSlider(parseFloat(e.target.value))}
              style={{
                width: '100%',
                accentColor: 'var(--brand-500)',
                height: 6,
              }}
            />
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.7rem', color: 'var(--text-tertiary)', marginTop: 6 }}>
              <span>18.0 (healthy)</span>
              <span>{data.counterfactual.currentBMI} (current)</span>
            </div>
          </div>

          {bmiSlider < data.counterfactual.currentBMI && (
            <Alert type="success" style={{ marginTop: 16 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <TrendingDown size={14} />
                Reducing BMI from {data.counterfactual.currentBMI} to {bmiSlider.toFixed(1)} could
                lower your risk by <strong>{data.counterfactual.currentRisk - cfRisk} points</strong>
              </div>
            </Alert>
          )}
        </div>
      </div>
    </div>
  )
}
