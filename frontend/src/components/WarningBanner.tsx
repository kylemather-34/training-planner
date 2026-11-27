export function WarningBanner({ warnings }: { warnings: string[] }) {
  if (warnings.length === 0) return null
  return (
    <div className="warning-banner">
      {warnings.map((w) => (
        <p key={w}>{w}</p>
      ))}
    </div>
  )
}
