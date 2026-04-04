import { useTheme } from '../context/ThemeContext'
import {
  Sun, Moon, Shield, Info, Heart
} from 'lucide-react'

export default function Settings() {
  const { theme, toggleTheme } = useTheme()

  return (
    <div className="animate-fade-in">
      <div className="page-header">
        <h1 className="page-title">Settings</h1>
        <p className="page-subtitle">Application preferences and information</p>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 24, maxWidth: 700 }}>
        {/* Theme Toggle */}
        <div className="card">
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
              {theme === 'dark' ? <Moon size={22} color="var(--brand-500)" /> : <Sun size={22} color="var(--risk-moderate)" />}
              <div>
                <div style={{ fontWeight: 700, fontSize: '1rem' }}>Appearance</div>
                <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                  {theme === 'dark' ? 'Dark mode is active' : 'Light mode is active'}
                </div>
              </div>
            </div>
            <button
              className="btn btn-secondary"
              onClick={toggleTheme}
              style={{ display: 'flex', alignItems: 'center', gap: 8 }}
            >
              {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
              Switch to {theme === 'dark' ? 'Light' : 'Dark'}
            </button>
          </div>
        </div>

        {/* About */}
        <div className="card">
          <div style={{ display: 'flex', alignItems: 'center', gap: 14, marginBottom: 20 }}>
            <div style={{
              width: 48,
              height: 48,
              borderRadius: 'var(--radius-md)',
              background: 'linear-gradient(135deg, #3381ff, #8b5cf6)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}>
              <Heart size={24} color="white" />
            </div>
            <div>
              <div style={{ fontWeight: 800, fontSize: '1.2rem', letterSpacing: '-0.02em' }}>
                ArogyaAI OSA Platform
              </div>
              <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                Version 1.0.0 · Built with React + Vite
              </div>
            </div>
          </div>

          <p style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', lineHeight: 1.7, marginBottom: 16 }}>
            ArogyaAI is an AI-powered platform for predicting Obstructive Sleep Apnea (OSA) risk using
            both static health data and time-series physiological signals. The system uses a dual-model
            architecture combining XGBoost for static features and LSTM networks for time-series analysis
            of heart rate variability, RR intervals, and actigraphy data from wearable devices.
          </p>

          <div style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
            gap: 12,
          }}>
            {[
              { label: 'Static Model', value: 'XGBoost (96.5% accuracy)', icon: '🧠' },
              { label: 'Time-Series Model', value: 'LSTM Neural Network', icon: '📈' },
              { label: 'Explainability', value: 'SHAP + Counterfactual', icon: '💡' },
              { label: 'Backend', value: 'FastAPI + Python', icon: '⚙️' },
            ].map(({ label, value, icon }) => (
              <div
                key={label}
                style={{
                  padding: '14px 16px',
                  background: 'var(--bg-tertiary)',
                  borderRadius: 'var(--radius-sm)',
                  border: '1px solid var(--border-default)',
                }}
              >
                <div style={{ fontSize: '1.2rem', marginBottom: 4 }}>{icon}</div>
                <div style={{ fontSize: '0.7rem', fontWeight: 600, color: 'var(--text-tertiary)', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                  {label}
                </div>
                <div style={{ fontSize: '0.85rem', fontWeight: 600, color: 'var(--text-primary)', marginTop: 2 }}>
                  {value}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Data Privacy */}
        <div className="card">
          <div style={{ display: 'flex', alignItems: 'center', gap: 14, marginBottom: 16 }}>
            <Shield size={22} color="var(--risk-low)" />
            <div style={{ fontWeight: 700, fontSize: '1rem' }}>Data Privacy & Security</div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {[
              '🔒 All physiological data is processed locally and transmitted over encrypted connections (TLS 1.3)',
              '🗂️ Uploaded CSV files are not permanently stored — they are processed in-memory and discarded after analysis',
              '🛡️ No personal health data is shared with third parties or used for advertising purposes',
              '📊 Aggregate, de-identified analytics may be used to improve model accuracy',
              '🔑 Future releases will support end-to-end encryption and HIPAA-compliant data handling',
              '⚕️ This tool is for informational purposes only and does not constitute medical advice',
            ].map((text, i) => (
              <div
                key={i}
                style={{
                  padding: '12px 16px',
                  background: 'var(--bg-primary)',
                  borderRadius: 'var(--radius-sm)',
                  fontSize: '0.85rem',
                  color: 'var(--text-secondary)',
                  lineHeight: 1.6,
                  border: '1px solid var(--border-default)',
                }}
              >
                {text}
              </div>
            ))}
          </div>
        </div>

        {/* Disclaimer */}
        <div style={{
          padding: '20px 24px',
          background: 'var(--bg-tertiary)',
          borderRadius: 'var(--radius-lg)',
          border: '1px solid var(--border-default)',
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
            <Info size={16} color="var(--text-tertiary)" />
            <span style={{ fontWeight: 600, fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
              Medical Disclaimer
            </span>
          </div>
          <p style={{ fontSize: '0.8rem', color: 'var(--text-tertiary)', lineHeight: 1.6 }}>
            ArogyaAI is a research and screening tool and is not intended to diagnose, treat, or
            prevent any medical condition. The risk predictions generated by this platform are
            based on statistical models and should not replace professional medical evaluation.
            Always consult a qualified healthcare provider for diagnosis and treatment decisions.
          </p>
        </div>
      </div>
    </div>
  )
}
