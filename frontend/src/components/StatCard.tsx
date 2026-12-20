export function StatCard({ label, value, sub, icon, tone = 'violet' }: { label: string; value: string | number; sub: string; icon: string; tone?: string }) {
  return <article className="stat-card"><div className="stat-top"><span>{label}</span><span className={`stat-icon ${tone}`}>{icon}</span></div><strong>{value}</strong><small>{sub}</small></article>;
}
