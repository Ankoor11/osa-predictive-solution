import { NavLink } from 'react-router-dom'
import {
  LayoutDashboard, Brain, Upload, Radio,
  Lightbulb, HeartPulse, Settings, Activity
} from 'lucide-react'

const items = [
  { to: '/', icon: LayoutDashboard, label: 'Home' },
  { to: '/predict', icon: Brain, label: 'Predict' },
  { to: '/timeseries', icon: Upload, label: 'Upload' },
  { to: '/monitoring', icon: Radio, label: 'Live' },
  { to: '/explainability', icon: Lightbulb, label: 'XAI' },
  { to: '/recommendations', icon: HeartPulse, label: 'Tips' },
  { to: '/actigraphy', icon: Activity, label: 'Motion' },
  { to: '/settings', icon: Settings, label: 'More' },
]

export default function BottomNav() {
  return (
    <>
      <nav className="bottom-nav" style={{
        position: 'fixed',
        bottom: 0,
        left: 0,
        right: 0,
        height: 64,
        background: 'var(--surface-card)',
        borderTop: '1px solid var(--border-default)',
        display: 'none',
        alignItems: 'center',
        justifyContent: 'space-around',
        zIndex: 50,
        backdropFilter: 'blur(20px)',
        WebkitBackdropFilter: 'blur(20px)',
        padding: '0 4px',
      }}>
        {items.map(({ to, icon: Icon, label }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            style={({ isActive }) => ({
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              gap: 2,
              padding: '6px 8px',
              borderRadius: 'var(--radius-sm)',
              color: isActive ? 'var(--brand-500)' : 'var(--text-tertiary)',
              textDecoration: 'none',
              fontSize: '0.625rem',
              fontWeight: isActive ? 600 : 500,
              transition: 'color var(--transition-fast)',
              minWidth: 44,
            })}
          >
            <Icon size={20} />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>
      <style>{`
        @media (max-width: 1024px) {
          .bottom-nav { display: flex !important; }
        }
      `}</style>
    </>
  )
}
