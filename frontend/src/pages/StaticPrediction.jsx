import { useState } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Cell
} from 'recharts'
import { Send, Loader2, CheckCircle } from 'lucide-react'
import RiskScoreRing from '../components/common/RiskScoreRing'
import Alert from '../components/common/Alert'
import { mockStaticPrediction } from '../data/mockData'
import { predictStatic } from '../services/api'

const defaultForm = {
  age_years: '',
  gender: 'Male',
  height_cm: '',
  weight_kg: '',
  bmi: '',
  neck_circumference_cm: '',
  snoring_frequency_nights_per_week: '',
  snoring_intensity: '',
  sleep_duration_hours: '',
  sleep_efficiency_pct: '',
  daytime_sleepiness_score: '',
  resting_heart_rate_bpm: '',
  heart_rate_variability_ms: '',
  exercise_days_per_week: '',
  smoking_status: 'Never',
  alcohol_frequency: 'Never',
  activity_level: 'Sedentary',
}

const formFields = [
  { key: 'age_years', label: 'Age (years)', type: 'number', min: 18, max: 100, placeholder: 'e.g. 45' },
  { key: 'gender', label: 'Gender', type: 'select', options: ['Male', 'Female'] },
  { key: 'height_cm', label: 'Height (cm)', type: 'number', min: 100, max: 250, placeholder: 'e.g. 175' },
  { key: 'weight_kg', label: 'Weight (kg)', type: 'number', min: 30, max: 300, placeholder: 'e.g. 85' },
  { key: 'bmi', label: 'BMI', type: 'number', min: 10, max: 60, placeholder: 'Auto or manual', step: '0.1' },
  { key: 'neck_circumference_cm', label: 'Neck Circumference (cm)', type: 'number', min: 20, max: 60, placeholder: 'e.g. 42' },
  { key: 'snoring_frequency_nights_per_week', label: 'Snoring Frequency (nights/week)', type: 'number', min: 0, max: 7, placeholder: '0–7' },
  { key: 'snoring_intensity', label: 'Snoring Intensity (1–10)', type: 'number', min: 0, max: 10, placeholder: '0–10' },
  { key: 'sleep_duration_hours', label: 'Sleep Duration (hours)', type: 'number', min: 2, max: 14, placeholder: 'e.g. 6.5', step: '0.5' },
  { key: 'sleep_efficiency_pct', label: 'Sleep Efficiency (%)', type: 'number', min: 0, max: 100, placeholder: 'e.g. 78' },
  { key: 'daytime_sleepiness_score', label: 'Daytime Sleepiness (0–24)', type: 'number', min: 0, max: 24, placeholder: 'Epworth scale' },
  { key: 'resting_heart_rate_bpm', label: 'Resting Heart Rate (bpm)', type: 'number', min: 40, max: 120, placeholder: 'e.g. 72' },
  { key: 'heart_rate_variability_ms', label: 'HRV (ms)', type: 'number', min: 5, max: 200, placeholder: 'e.g. 35' },
  { key: 'exercise_days_per_week', label: 'Exercise (days/week)', type: 'number', min: 0, max: 7, placeholder: '0–7' },
  { key: 'smoking_status', label: 'Smoking Status', type: 'select', options: ['Never', 'Former', 'Current'] },
  { key: 'alcohol_frequency', label: 'Alcohol Frequency', type: 'select', options: ['Never', 'Occasionally', 'Weekly', 'Daily'] },
  { key: 'activity_level', label: 'Activity Level', type: 'select', options: ['Sedentary', 'Light', 'Moderate', 'Vigorous'] },
]

function ImportanceTooltip({ active, payload }) {
  if (!active || !payload?.length) return null
  const d = payload[0].payload
  return (
    <div style={{
      background: 'var(--surface-card)',
      border: '1px solid var(--border-default)',
      borderRadius: 'var(--radius-sm)',
      padding: '10px 14px',
      boxShadow: 'var(--shadow-lg)',
    }}>
      <div style={{ fontWeight: 600, fontSize: '0.85rem' }}>{d.feature}</div>
      <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
        Importance: {(d.importance * 100).toFixed(1)}%
      </div>
      <div style={{
        fontSize: '0.75rem',
        color: d.direction === 'risk' ? 'var(--risk-high)' : 'var(--risk-low)',
        fontWeight: 600,
      }}>
        {d.direction === 'risk' ? '↑ Increases risk' : '↓ Protective factor'}
      </div>
    </div>
  )
}

export default function StaticPrediction() {
  const [form, setForm] = useState(defaultForm)
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)

  const handleChange = (key, val) => {
    const next = { ...form, [key]: val }
    // Auto-calculate BMI
    if ((key === 'height_cm' || key === 'weight_kg') && next.height_cm && next.weight_kg) {
      const h = parseFloat(next.height_cm) / 100
      const w = parseFloat(next.weight_kg)
      if (h > 0) next.bmi = (w / (h * h)).toFixed(1)
    }
    setForm(next)
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    setResult(null)

    // Convert numeric fields to numbers; keep select as strings
    const payload = { ...form }
    formFields.forEach(field => {
      if (field.type === 'number') {
        const val = payload[field.key]
        payload[field.key] = val === '' ? 0 : parseFloat(val)
      }
    })

    try {
      // Try real API first
      const res = await predictStatic(payload)
      setResult(res)
    } catch (err) {
      console.error('Prediction failed:', err)
      setError(err.message || 'Failed to connect to the prediction server.')
      // Fallback to mock data for demonstration
      await new Promise(r => setTimeout(r, 1500))
      setResult({
        ...mockStaticPrediction,
        risk_score: mockStaticPrediction.riskScore,
        risk_level: mockStaticPrediction.riskLevel,
        feature_importance: mockStaticPrediction.featureImportance
      })
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="animate-fade-in">
      <div className="page-header">
        <h1 className="page-title">Static Risk Prediction</h1>
        <p className="page-subtitle">Enter your health profile to assess OSA risk using our AI model</p>
      </div>

      <div style={{
        display: 'grid',
        gridTemplateColumns: result ? '1fr 1fr' : '1fr',
        gap: 24,
        alignItems: 'start',
      }}>
        {/* Form */}
        <div className="card">
          <form onSubmit={handleSubmit}>
            <div style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
              gap: 16,
            }}>
              {formFields.map(({ key, label, type, options, ...rest }) => (
                <div key={key} className="form-group">
                  <label className="form-label" htmlFor={`field-${key}`}>{label}</label>
                  {type === 'select' ? (
                    <select
                      id={`field-${key}`}
                      className="form-select"
                      value={form[key]}
                      onChange={(e) => handleChange(key, e.target.value)}
                    >
                      {options.map(o => <option key={o} value={o}>{o}</option>)}
                    </select>
                  ) : (
                    <input
                      id={`field-${key}`}
                      className="form-input"
                      type="number"
                      value={form[key]}
                      onChange={(e) => handleChange(key, e.target.value)}
                      {...rest}
                    />
                  )}
                </div>
              ))}
            </div>

            {error && (
              <Alert type="danger" style={{ marginTop: 16 }}>{error}</Alert>
            )}

            <button
              type="submit"
              className="btn btn-primary btn-lg"
              disabled={loading}
              style={{ marginTop: 24, width: '100%' }}
            >
              {loading ? (
                <>
                  <Loader2 size={18} style={{ animation: 'spin 1s linear infinite' }} />
                  Analyzing...
                </>
              ) : (
                <>
                  <Send size={18} />
                  Run Prediction
                </>
              )}
            </button>
          </form>
          <style>{`@keyframes spin { to { transform: rotate(360deg) } }`}</style>
        </div>

        {/* Result */}
        {result && (
          <div className="animate-slide-in-up" style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
            {/* Score */}
            <div className="card" style={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              gap: 16,
            }}>
              <div style={{
                display: 'flex',
                alignItems: 'center',
                gap: 8,
                color: 'var(--risk-low)',
                fontSize: '0.8rem',
                fontWeight: 600,
              }}>
                <CheckCircle size={16} />
                Analysis Complete
              </div>
              <RiskScoreRing score={result.risk_score} size={160} strokeWidth={12} />
              <div className={`risk-badge ${result.risk_level}`}>
                {result.risk_level} risk
              </div>
              <p style={{
                fontSize: '0.875rem',
                color: 'var(--text-secondary)',
                textAlign: 'center',
                lineHeight: 1.6,
                maxWidth: 400,
              }}>
                {result.explanation}
              </p>
            </div>

            {/* Feature Importance Chart */}
            <div className="card">
              <div style={{ fontWeight: 700, marginBottom: 16, fontSize: '1rem' }}>
                Feature Importance
              </div>
              <ResponsiveContainer width="100%" height={320}>
                <BarChart
                  data={result.feature_importance}
                  layout="vertical"
                  margin={{ top: 0, right: 10, left: 0, bottom: 0 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border-default)" opacity={0.5} horizontal={false} />
                  <XAxis
                    type="number"
                    tick={{ fill: 'var(--text-tertiary)', fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                    tickFormatter={(v) => `${(v * 100).toFixed(0)}%`}
                  />
                  <YAxis
                    type="category"
                    dataKey="feature"
                    width={130}
                    tick={{ fill: 'var(--text-secondary)', fontSize: 12 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip content={<ImportanceTooltip />} />
                  <Bar dataKey="importance" radius={[0, 6, 6, 0]} barSize={20}>
                    {result.feature_importance.map((entry, i) => (
                      <Cell
                        key={i}
                        fill={entry.direction === 'risk' ? 'var(--risk-high)' : 'var(--risk-low)'}
                        opacity={0.85}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
              <div style={{
                display: 'flex',
                gap: 20,
                marginTop: 12,
                fontSize: '0.75rem',
                color: 'var(--text-tertiary)',
              }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <div style={{ width: 10, height: 10, borderRadius: 2, background: 'var(--risk-high)' }} />
                  Risk factors
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <div style={{ width: 10, height: 10, borderRadius: 2, background: 'var(--risk-low)' }} />
                  Protective factors
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
