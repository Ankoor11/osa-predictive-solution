import { NavLink } from 'react-router-dom'
import {
  LayoutDashboard, Brain, Upload, Radio,
  Lightbulb, HeartPulse, Settings, Activity, Camera
} from 'lucide-react'
import { useTheme } from '../../context/ThemeContext'

const navItems = [
  { to: '/', icon: LayoutDashboard, label: 'Dashboard' },
  { to: '/predict', icon: Brain, label: 'Static Prediction' },
  { to: '/timeseries', icon: Upload, label: 'Time-Series Data' },
  { to: '/monitoring', icon: Radio, label: 'Real-Time Monitor' },
  { to: '/sensor', icon: Camera, label: 'Live Sensor' },
  { to: '/explainability', icon: Lightbulb, label: 'XAI Insights' },
  { to: '/recommendations', icon: HeartPulse, label: 'Recommendations' },
  { to: '/actigraphy', icon: Activity, label: 'Actigraphy' },
  { to: '/settings', icon: Settings, label: 'Settings' },
]

export default function Sidebar() {
  const { theme } = useTheme()

  return (
    <aside className="sidebar" style={{
      position: 'fixed',
      top: 0,
      left: 0,
      width: 'var(--sidebar-width)',
      height: '100vh',
      background: 'var(--sidebar-bg)',
      borderRight: '1px solid var(--border-default)',
      display: 'flex',
      flexDirection: 'column',
      zIndex: 50,
      transition: 'transform var(--transition-normal)',
    }}>
      {/* Brand */}
      <div style={{
        padding: '24px 20px',
        borderBottom: '1px solid rgba(255,255,255,0.06)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <div style={{
            width: 40,
            height: 40,
            borderRadius: 'var(--radius-md)',
            background: 'linear-gradient(135deg, #3381ff, #8b5cf6)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            boxShadow: '0 4px 12px rgba(51, 129, 255, 0.3)',
          }}>
            <Activity size={22} color="white" />
          </div>
          <div>
            <div style={{
              fontSize: '1.1rem',
              fontWeight: 800,
              color: '#f1f5f9',
              letterSpacing: '-0.02em',
              lineHeight: 1.2,
            }}>
              ArogyaAI
            </div>
            <div style={{
              fontSize: '0.7rem',
              color: '#64748b',
              fontWeight: 500,
              letterSpacing: '0.04em',
              textTransform: 'uppercase',
            }}>
              OSA Risk Platform
            </div>
          </div>
        </div>
      </div>

      {/* Nav */}
      <nav style={{ flex: 1, padding: '16px 12px', overflowY: 'auto' }}>
        <div style={{
          fontSize: '0.65rem',
          fontWeight: 600,
          color: '#475569',
          textTransform: 'uppercase',
          letterSpacing: '0.08em',
          padding: '8px 12px 12px',
        }}>
          Navigation
        </div>
        {navItems.map(({ to, icon: Icon, label }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            style={({ isActive }) => ({
              display: 'flex',
              alignItems: 'center',
              gap: '12px',
              padding: '10px 14px',
              borderRadius: 'var(--radius-sm)',
              color: isActive ? '#ffffff' : 'var(--sidebar-text)',
              background: isActive ? 'var(--sidebar-active-bg)' : 'transparent',
              textDecoration: 'none',
              fontSize: '0.875rem',
              fontWeight: isActive ? 600 : 400,
              transition: 'all var(--transition-fast)',
              marginBottom: 2,
              position: 'relative',
            })}
          >
            {({ isActive }) => (
              <>
                {isActive && (
                  <div style={{
                    position: 'absolute',
                    left: 0,
                    top: '50%',
                    transform: 'translateY(-50%)',
                    width: 3,
                    height: 20,
                    borderRadius: 999,
                    background: 'var(--sidebar-active)',
                  }} />
                )}
                <Icon size={18} style={{
                  color: isActive ? 'var(--sidebar-active)' : 'inherit',
                  flexShrink: 0,
                }} />
                <span>{label}</span>
              </>
            )}
          </NavLink>
        ))}
      </nav>

      {/* Footer */}
      <div style={{
        padding: '16px 20px',
        borderTop: '1px solid rgba(255,255,255,0.06)',
        fontSize: '0.7rem',
        color: '#475569',
      }}>
        <div>v1.0.0 · ArogyaAI</div>
        <div style={{ marginTop: 2 }}>© 2026 OSA Research</div>
      </div>

      {/* Mobile overlay hide */}
      <style>{`
        @media (max-width: 1024px) {
          .sidebar { transform: translateX(-100%); }
        }
      `}</style>
    </aside>
  )
}
