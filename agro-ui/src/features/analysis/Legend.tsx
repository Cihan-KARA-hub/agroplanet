/** Map colour scale: low to high from left to right. */
export function Legend({ gradient, min, max }: { gradient: string; min: string; max: string }) {
  return (
    <div className="legend">
      <span>{min}</span>
      <span className="legend-bar" style={{ background: gradient }} />
      <span>{max}</span>
    </div>
  )
}
