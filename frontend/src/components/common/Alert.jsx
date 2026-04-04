import { AlertTriangle, Info, CheckCircle, AlertCircle } from 'lucide-react'

const icons = {
  info: Info,
  warning: AlertTriangle,
  danger: AlertCircle,
  success: CheckCircle,
}

const classMap = {
  info: 'alert-info',
  warning: 'alert-warning',
  danger: 'alert-danger',
  success: 'alert-success',
}

export default function Alert({ type = 'info', children, style }) {
  const Icon = icons[type]
  return (
    <div className={`alert ${classMap[type]}`} style={style}>
      <Icon size={18} style={{ flexShrink: 0, marginTop: 1 }} />
      <div>{children}</div>
    </div>
  )
}
