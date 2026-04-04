export function SkeletonCard({ height = 200 }) {
  return (
    <div className="skeleton skeleton-card" style={{ height }} />
  )
}

export function SkeletonText({ width = '100%', height = 16, lines = 1 }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      {Array.from({ length: lines }, (_, i) => (
        <div
          key={i}
          className="skeleton"
          style={{
            height,
            width: i === lines - 1 && lines > 1 ? '60%' : width,
          }}
        />
      ))}
    </div>
  )
}

export function SkeletonRing({ size = 180 }) {
  return (
    <div
      className="skeleton skeleton-circle"
      style={{ width: size, height: size }}
    />
  )
}
