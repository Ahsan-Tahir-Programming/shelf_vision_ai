import { Store } from "lucide-react";

export default function Header({ stats, storeStats, activeStore, onSelectStore }) {
  const stores = stats?.stores || [];
  const displayedStats = storeStats || stats;

  return (
    <header className="border-b border-dark-600 bg-dark-800 px-4 sm:px-8 py-4">
      <div className="max-w-[1560px] mx-auto flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-brand-500 flex items-center justify-center shadow-lg shadow-brand-500/20">
            <span className="text-white text-sm font-bold font-display">SV</span>
          </div>
          <div>
            <h1 className="font-display font-bold text-white text-lg leading-none">
              ShelfVision AI
            </h1>
            <p className="text-xs text-zinc-500 mt-0.5">
              Planogram &amp; Retail Compliance Agent
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-4 sm:gap-6">
          {stores.length > 0 && (
            <div className="flex items-center gap-2 bg-dark-700 border border-dark-500 rounded-lg px-2.5 py-1.5">
              <Store className="w-3.5 h-3.5 text-brand-400" />
              <select
                value={activeStore || ""}
                onChange={(e) => onSelectStore?.(e.target.value)}
                aria-label="Select store"
                className="bg-transparent text-xs text-zinc-200 focus:outline-none capitalize cursor-pointer"
              >
                {stores.map((s) => (
                  <option key={s} value={s} className="bg-dark-800 text-white">
                    {s}
                  </option>
                ))}
              </select>
            </div>
          )}

          {displayedStats && (
            <div className="flex items-center gap-5">
              <Stat label="Store Audits" value={displayedStats.total_audits} />
              <Stat
                label="Avg Score"
                value={`${displayedStats.average_score}/100`}
              />
              <Stat
                label="Best"
                value={`${displayedStats.highest_score}/100`}
                className="hidden sm:block"
              />
              <div className="flex items-center gap-1.5">
                <div className="w-2 h-2 rounded-full bg-green-400 animate-pulse" />
                <span className="text-xs text-zinc-400 font-mono hidden sm:inline">
                  API Live
                </span>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}

function Stat({ label, value, className = "" }) {
  return (
    <div className={`text-right ${className}`}>
      <div className="font-display font-bold text-white text-sm">{value}</div>
      <div className="text-xs text-zinc-500">{label}</div>
    </div>
  );
}
