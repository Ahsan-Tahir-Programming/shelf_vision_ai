export default function HistoryPanel({
  history,
  selectedAuditId,
  onSelectAudit,
}) {
  if (!history || history.audits?.length === 0) {
    return (
      <div className="bg-dark-800 border border-dark-600 rounded-2xl p-5 animate-fade-up delay-300">
        <h2 className="font-display font-bold text-white text-lg mb-3">
          Audit History
        </h2>
        <p className="text-zinc-500 text-sm text-center py-6">
          No audit history yet
        </p>
      </div>
    );
  }

  return (
    <div className="bg-dark-800 border border-dark-600 rounded-2xl p-5 animate-fade-up delay-300">
      <div className="flex items-center justify-between mb-3">
        <h2 className="font-display font-bold text-white text-lg">
          Audit History
        </h2>
        <span className="text-xs font-mono text-zinc-500 bg-dark-700 px-2.5 py-1 rounded-full">
          {history.total_audits} audits
        </span>
      </div>

      {/* Mini trend chart */}
      <div className="flex items-end gap-1.5 h-12 mb-4 bg-dark-700 rounded-lg px-3 py-2">
        {[...history.audits].reverse().map((audit) => {
          const h = Math.max(12, audit.compliance_score);
          const color =
            audit.compliance_score >= 90
              ? "#22c55e"
              : audit.compliance_score >= 70
                ? "#f97316"
                : "#ef4444";
          return (
            <button
              key={audit.audit_id}
              type="button"
              onClick={() => onSelectAudit?.(audit.audit_id)}
              className="flex-1 rounded-sm transition-all hover:opacity-100"
              style={{
                height: `${h}%`,
                backgroundColor: color,
                opacity: selectedAuditId === audit.audit_id ? 1 : 0.65,
              }}
              title={`${audit.audit_date}: ${audit.compliance_score}/100`}
            />
          );
        })}
      </div>

      {/* Clickable audit list */}
      <div className="space-y-2 max-h-56 overflow-y-auto pr-0.5">
        {history.audits.map((audit) => {
          const isSelected = selectedAuditId === audit.audit_id;
          const color =
            audit.compliance_score >= 90
              ? "text-green-400"
              : audit.compliance_score >= 70
                ? "text-brand-400"
                : "text-red-400";
          return (
            <button
              key={audit.audit_id}
              type="button"
              onClick={() => onSelectAudit?.(audit.audit_id)}
              className={`w-full text-left flex items-center justify-between rounded-lg px-3 py-2.5 border transition-colors ${
                isSelected
                  ? "bg-dark-600 border-brand-500/60"
                  : "bg-dark-700 border-dark-600 hover:border-dark-400"
              }`}
            >
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-mono text-zinc-400">
                    {audit.audit_date}
                  </span>
                  {audit.violations_count > 0 && (
                    <span className="text-[11px] text-red-400">
                      {audit.violations_count} violation
                      {audit.violations_count > 1 ? "s" : ""}
                    </span>
                  )}
                </div>
                {audit.notes && (
                  <p className="text-[11px] text-zinc-500 truncate mt-0.5">
                    {audit.notes}
                  </p>
                )}
              </div>
              <span
                className={`font-display font-bold text-sm ml-2 flex-shrink-0 ${color}`}
              >
                {audit.compliance_score}/100
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
