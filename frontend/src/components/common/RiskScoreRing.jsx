export default function RiskScoreRing({ score, size = 180, strokeWidth = 12 }) {
  const radius = (size - strokeWidth) / 2
  const circumference = 2 * Math.PI * radius
  const progress = (score / 100) * circumference
  const offset = circumference - progress

  const getColor = (s) => {
    if (s < 40) return 'var(--risk-low)'
    if (s < 65) return 'var(--risk-moderate)'
    return 'var(--risk-high)'
  }

  const getLabel = (s) => {
    if (s < 40) return 'Low Risk'
    if (s < 65) return 'Moderate'
    return 'High Risk'
  }

  const color = getColor(score)

  return (
    <div className="risk-ring-container" style={{ width: size, height: size }}>
      <svg width={size} height={size}>
        {/* Track */}
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="var(--border-default)"
          strokeWidth={strokeWidth}
          opacity={0.4}
        />
        {/* Progress */}
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={color}
          strokeWidth={strokeWidth}
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          strokeLinecap="round"
          style={{
            transition: 'stroke-dashoffset 1s ease-out, stroke 0.3s ease',
            filter: `drop-shadow(0 0 8px ${color}40)`,
          }}
        />
      </svg>
      <div className="risk-ring-label">
        <div className="risk-ring-value" style={{ color }}>
          {score}%
        </div>
        <div className="risk-ring-text">{getLabel(score)}</div>
      </div>
    </div>
  )
}
