import { useState, useEffect } from "react";
import {
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Eye,
  EyeOff,
  Download,
  ChevronDown,
  ChevronUp,
  Maximize2,
  X,
  Play,
} from "lucide-react";
import { resolveImageUrl } from "../api";

const ANNOTATION_STYLES = {
  compliant: {
    border: "border-emerald-400",
    bg: "bg-emerald-500/15",
    badge: "bg-emerald-500 text-white",
    chip: "border-emerald-500/40 text-emerald-300 bg-emerald-500/10",
  },
  violation: {
    border: "border-red-400",
    bg: "bg-red-500/15",
    badge: "bg-red-500 text-white",
    chip: "border-red-500/40 text-red-300 bg-red-500/10",
  },
  gap: {
    border: "border-amber-400",
    bg: "bg-amber-500/15",
    badge: "bg-amber-500 text-black",
    chip: "border-amber-500/40 text-amber-300 bg-amber-500/10",
  },
  zone: {
    border: "border-sky-400",
    bg: "bg-sky-500/15",
    badge: "bg-sky-500 text-white",
    chip: "border-sky-500/40 text-sky-300 bg-sky-500/10",
  },
};

function buildMarkdownReport(analysis) {
  const zonesMd = Object.entries(analysis.zones || {})
    .map(
      ([z, d]) =>
        `- **${z.replace("_", " ").toUpperCase()}**: ${d.status.toUpperCase()} | Products: ${(d.products_present || []).join(", ")}\n  - ${d.details}`,
    )
    .join("\n");

  const rulesMd = (analysis.rule_checks || [])
    .map((r) => `- **[${r.status.toUpperCase()}]** ${r.rule} — _${r.evidence}_`)
    .join("\n");

  const violationsMd =
    (analysis.violations || []).map((v) => `- ${v}`).join("\n") || "- None";
  const positivesMd =
    (analysis.positive_observations || []).map((p) => `- ${p}`).join("\n") ||
    "- None";
  const recsMd = (analysis.recommendations || [])
    .map((r, i) => `${i + 1}. ${r}`)
    .join("\n");

  return `# ShelfVision AI — Compliance Audit Report

- **Audit ID:** ${analysis.audit_id}
- **Store:** ${analysis.store_name}
- **Date:** ${analysis.audit_date}
- **Planogram Preset:** ${analysis.planogram_preset || "general"}
- **Compliance Score:** ${analysis.compliance_score}/100

## Summary
${analysis.summary}

## Brands Detected
${(analysis.brands_detected || []).join(", ")}

## Planogram Rule Checks
${rulesMd || "- General evaluation"}

## Zone Breakdown
${zonesMd}

## Violations
${violationsMd}

## Positive Observations
${positivesMd}

## Prioritized Recommendations
${recsMd}
`;
}

function downloadBlob(content, filename, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function computeLabelPositions(annotations) {
  const placed = [];
  return annotations.map((ann) => {
    const [ymin, xmin, ymax, xmax] = ann.box_2d || [0, 0, 0, 0];
    const horizClass = xmin > 550 ? "right-0" : "left-0";
    const xKey = xmin > 550 ? xmax : xmin;

    const candidates =
      ymin < 90
        ? [
            { cls: "top-1", y: ymin + 35 },
            { cls: "bottom-1", y: ymax - 35 },
            { cls: "-bottom-5", y: ymax + 35 },
            { cls: "top-6", y: ymin + 90 },
          ]
        : [
            { cls: "-top-5", y: ymin - 35 },
            { cls: "top-1", y: ymin + 35 },
            { cls: "bottom-1", y: ymax - 35 },
            { cls: "-bottom-5", y: ymax + 35 },
            { cls: "top-6", y: ymin + 90 },
            { cls: "bottom-6", y: ymax - 90 },
          ];

    let chosen = candidates[0];
    for (const cand of candidates) {
      const collides = placed.some(
        (p) => Math.abs(p.y - cand.y) < 95 && Math.abs(p.x - xKey) < 380,
      );
      if (!collides) {
        chosen = cand;
        break;
      }
    }
    placed.push({ x: xKey, y: chosen.y });
    return { verticalClass: chosen.cls, horizClass };
  });
}

function AnnotatedImage({
  imageSrc,
  annotations,
  showOverlays,
  activeAnnotationIdx,
  setActiveAnnotationIdx,
  imgClassName,
  onImageClick,
}) {
  const labelPositions = computeLabelPositions(annotations);

  return (
    <div className="flex justify-center bg-black rounded-lg p-1 overflow-hidden">
      <div className="relative inline-block max-w-full">
        <img
          src={imageSrc}
          alt="Analyzed shelf"
          onClick={onImageClick}
          className={`${imgClassName} ${onImageClick ? "cursor-zoom-in" : ""}`}
        />
        {showOverlays &&
          annotations.map((ann, idx) => {
            const [ymin, xmin, ymax, xmax] = ann.box_2d || [0, 0, 0, 0];
            const style =
              ANNOTATION_STYLES[ann.category] || ANNOTATION_STYLES.zone;
            const isActive = activeAnnotationIdx === idx;
            const isFocused = activeAnnotationIdx === null || isActive;
            const { verticalClass, horizClass } = labelPositions[idx] || {
              verticalClass: "-top-5",
              horizClass: "left-0",
            };
            return (
              <div
                key={`${ann.label}-${idx}`}
                onMouseEnter={() => setActiveAnnotationIdx(idx)}
                onMouseLeave={() => setActiveAnnotationIdx(null)}
                style={{
                  top: `${ymin / 10}%`,
                  left: `${xmin / 10}%`,
                  height: `${Math.max(4, (ymax - ymin) / 10)}%`,
                  width: `${Math.max(4, (xmax - xmin) / 10)}%`,
                }}
                className={`absolute border-2 rounded ${style.border} ${style.bg} transition-opacity duration-150 ${
                  isActive ? "z-30 opacity-100" : isFocused ? "z-10 opacity-100" : "z-0 opacity-20"
                }`}
              >
                <span
                  className={`absolute ${verticalClass} ${horizClass} text-[10px] leading-tight font-mono px-1.5 py-0.5 rounded whitespace-nowrap shadow ${style.badge}`}
                >
                  {ann.label}
                </span>
              </div>
            );
          })}
      </div>
    </div>
  );
}

export default function ScoreCard({
  analysis,
  onRunLiveSample,
  matchedSample,
  loading,
}) {
  const [activeTab, setActiveTab] = useState("visual");
  const [showOverlays, setShowOverlays] = useState(true);
  const [activeAnnotationIdx, setActiveAnnotationIdx] = useState(null);
  const [expandedZone, setExpandedZone] = useState(null);
  const [zoomOpen, setZoomOpen] = useState(false);

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key === "Escape") setZoomOpen(false);
    };
    if (zoomOpen) window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [zoomOpen]);

  const score = analysis.compliance_score;
  const color = score >= 90 ? "#22c55e" : score >= 70 ? "#f97316" : "#ef4444";
  const label = score >= 90 ? "Excellent" : score >= 70 ? "Good" : "Critical";
  const circumference = 2 * Math.PI * 45;
  const offset = circumference - (score / 100) * circumference;

  const annotations = analysis.annotations || [];
  const ruleChecks = analysis.rule_checks || [];
  const positives = analysis.positive_observations || [];
  const imageSrc = resolveImageUrl(analysis.image_url);

  return (
    <>
      <div className="bg-dark-800 border border-dark-600 rounded-2xl p-6 animate-fade-up delay-100 space-y-5">
        {/* Top Bar: Score Ring + Actions */}
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-center gap-5">
            <div className="relative w-24 h-24 flex-shrink-0">
              <svg className="w-24 h-24 -rotate-90" viewBox="0 0 100 100">
                <circle
                  cx="50"
                  cy="50"
                  r="45"
                  fill="none"
                  stroke="#242424"
                  strokeWidth="8"
                />
                <circle
                  cx="50"
                  cy="50"
                  r="45"
                  fill="none"
                  stroke={color}
                  strokeWidth="8"
                  strokeDasharray={circumference}
                  strokeDashoffset={offset}
                  strokeLinecap="round"
                  style={{ transition: "stroke-dashoffset 1s ease" }}
                />
              </svg>
              <div className="absolute inset-0 flex flex-col items-center justify-center">
                <span className="font-display font-bold text-white text-xl leading-none">
                  {score}
                </span>
                <span className="text-xs text-zinc-500">/100</span>
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-2 mb-1">
                <span className="font-display font-bold text-white text-2xl">
                  {label}
                </span>
                <span
                  className="text-xs px-2 py-0.5 rounded-full font-mono"
                  style={{ background: color + "20", color }}
                >
                  {score >= 90 ? "✓ Pass" : score >= 70 ? "⚠ Review" : "✗ Fail"}
                </span>
                {analysis.is_saved_sample && (
                  <span className="text-[11px] px-2 py-0.5 rounded-full font-mono bg-sky-500/15 text-sky-300 border border-sky-500/30">
                    Saved sample result
                  </span>
                )}
              </div>
              <p className="text-sm text-zinc-300 leading-relaxed">
                {analysis.summary}
              </p>
              <p className="text-xs text-zinc-500 mt-1 font-mono">
                ID: {analysis.audit_id} · {analysis.audit_date} ·{" "}
                <span className="text-brand-400">
                  {analysis.planogram_preset || "general"}
                </span>
              </p>
              <p className="text-[11px] text-zinc-500 mt-0.5">
                AI-assisted results. Please verify.
              </p>
            </div>
          </div>

          {/* Export + Run Live Buttons */}
          <div className="flex flex-wrap items-center gap-2">
            {matchedSample && (
              <button
                type="button"
                disabled={loading}
                onClick={() => onRunLiveSample?.(matchedSample, true)}
                className="flex items-center gap-1.5 text-xs bg-brand-500 hover:bg-brand-600 disabled:opacity-40 text-white rounded-lg px-2.5 py-1.5 transition-colors font-medium"
              >
                <Play className="w-3 h-3" />
                {loading ? "Running..." : "Run live"}
              </button>
            )}
            <button
              type="button"
              onClick={() =>
                downloadBlob(
                  buildMarkdownReport(analysis),
                  `shelfvision-${analysis.audit_id}.md`,
                  "text/markdown",
                )
              }
              className="flex items-center gap-1.5 text-xs bg-dark-700 hover:bg-dark-600 text-zinc-300 border border-dark-500 rounded-lg px-2.5 py-1.5 transition-colors"
            >
              <Download className="w-3.5 h-3.5 text-brand-400" />
              .MD
            </button>
            <button
              type="button"
              onClick={() =>
                downloadBlob(
                  JSON.stringify(analysis, null, 2),
                  `shelfvision-${analysis.audit_id}.json`,
                  "application/json",
                )
              }
              className="flex items-center gap-1.5 text-xs bg-dark-700 hover:bg-dark-600 text-zinc-300 border border-dark-500 rounded-lg px-2.5 py-1.5 transition-colors"
            >
              <Download className="w-3.5 h-3.5 text-zinc-400" />
              JSON
            </button>
          </div>
        </div>

        {/* Tab Switcher */}
        <div className="grid grid-cols-3 gap-1.5 bg-dark-900 p-1 rounded-xl border border-dark-600">
          {[
            { id: "visual", label: "Visual & Zones" },
            { id: "rules", label: `Rules (${ruleChecks.length})` },
            {
              id: "findings",
              label: `Findings (${(analysis.violations?.length || 0) + (analysis.recommendations?.length || 0)})`,
            },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`text-xs font-medium py-2 px-2 rounded-lg transition-colors ${
                activeTab === tab.id
                  ? "bg-brand-500 text-white shadow"
                  : "text-zinc-400 hover:text-white"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* TAB 1: Annotated Image + Expandable Zones */}
        {activeTab === "visual" && (
          <div className="space-y-4">
            {imageSrc && (
              <div className="bg-dark-900 border border-dark-600 rounded-xl p-3 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-mono uppercase tracking-wider text-zinc-400">
                    Visual Inspection ({annotations.length} Overlays)
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setZoomOpen(true)}
                      className="flex items-center gap-1.5 text-xs text-zinc-300 hover:text-white bg-dark-700 border border-dark-500 rounded-lg px-2.5 py-1"
                    >
                      <Maximize2 className="w-3.5 h-3.5 text-brand-400" />
                      Zoom
                    </button>
                    {annotations.length > 0 && (
                      <button
                        type="button"
                        onClick={() => setShowOverlays((v) => !v)}
                        className="flex items-center gap-1.5 text-xs text-zinc-300 hover:text-white bg-dark-700 border border-dark-500 rounded-lg px-2.5 py-1"
                      >
                        {showOverlays ? (
                          <>
                            <EyeOff className="w-3.5 h-3.5 text-brand-400" />
                            Hide Boxes
                          </>
                        ) : (
                          <>
                            <Eye className="w-3.5 h-3.5 text-brand-400" />
                            Show Boxes
                          </>
                        )}
                      </button>
                    )}
                  </div>
                </div>

                <AnnotatedImage
                  imageSrc={imageSrc}
                  annotations={annotations}
                  showOverlays={showOverlays}
                  activeAnnotationIdx={activeAnnotationIdx}
                  setActiveAnnotationIdx={setActiveAnnotationIdx}
                  imgClassName="block max-h-80 w-auto max-w-full h-auto rounded"
                  onImageClick={() => setZoomOpen(true)}
                />

                {annotations.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {annotations.map((ann, idx) => {
                      const style =
                        ANNOTATION_STYLES[ann.category] ||
                        ANNOTATION_STYLES.zone;
                      return (
                        <button
                          key={`${ann.label}-chip-${idx}`}
                          type="button"
                          onMouseEnter={() => setActiveAnnotationIdx(idx)}
                          onMouseLeave={() => setActiveAnnotationIdx(null)}
                          onClick={() =>
                            setActiveAnnotationIdx((cur) =>
                              cur === idx ? null : idx,
                            )
                          }
                          className={`text-[11px] font-mono px-2 py-0.5 rounded-full border transition-all ${style.chip}`}
                        >
                          {ann.category}: {ann.label}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            <div>
              <p className="text-xs text-zinc-500 mb-2 font-mono uppercase tracking-wider">
                Zone Assessment (click to inspect)
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 items-start">
                {Object.entries(analysis.zones || {}).map(([zone, data]) => {
                  const isOpen = expandedZone === zone;
                  return (
                    <div
                      key={zone}
                      className="bg-dark-700 border border-dark-600 rounded-lg overflow-hidden"
                    >
                      <button
                        type="button"
                        onClick={() => setExpandedZone(isOpen ? null : zone)}
                        className="w-full px-3 py-2 flex items-center justify-between text-left hover:bg-dark-600/50 transition-colors"
                      >
                        <span className="text-xs text-zinc-200 capitalize font-medium">
                          {zone.replace("_", " ")}
                        </span>
                        <div className="flex items-center gap-2">
                          <span
                            className={`text-xs font-mono font-medium ${
                              data.status === "pass"
                                ? "text-green-400"
                                : "text-red-400"
                            }`}
                          >
                            {data.status === "pass" ? "✓ Pass" : "✗ Fail"}
                          </span>
                          {isOpen ? (
                            <ChevronUp className="w-3.5 h-3.5 text-zinc-500" />
                          ) : (
                            <ChevronDown className="w-3.5 h-3.5 text-zinc-500" />
                          )}
                        </div>
                      </button>
                      {isOpen && (
                        <div className="px-3 pb-2.5 pt-1 border-t border-dark-600 space-y-1.5">
                          <p className="text-xs text-zinc-400 leading-relaxed">
                            {data.details}
                          </p>
                          {data.products_present?.length > 0 && (
                            <div className="flex flex-wrap gap-1">
                              {data.products_present.map((p) => (
                                <span
                                  key={p}
                                  className="text-[10px] bg-dark-800 text-zinc-300 px-2 py-0.5 rounded border border-dark-500"
                                >
                                  {p}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: Planogram Rule Checks + Brands */}
        {activeTab === "rules" && (
          <div className="space-y-4">
            {ruleChecks.length > 0 ? (
              <div>
                <p className="text-xs text-zinc-500 mb-2 font-mono uppercase tracking-wider">
                  Planogram Rule Verification
                </p>
                <div className="space-y-2">
                  {ruleChecks.map((rc, i) => {
                    const Icon =
                      rc.status === "pass"
                        ? CheckCircle2
                        : rc.status === "fail"
                          ? XCircle
                          : AlertTriangle;
                    const tone =
                      rc.status === "pass"
                        ? "text-green-400 border-green-500/20 bg-green-500/5"
                        : rc.status === "fail"
                          ? "text-red-400 border-red-500/20 bg-red-500/5"
                          : "text-amber-400 border-amber-500/20 bg-amber-500/5";
                    return (
                      <div
                        key={i}
                        className={`flex items-start gap-2.5 rounded-lg border px-3 py-2.5 text-xs ${tone}`}
                      >
                        <Icon className="w-4 h-4 flex-shrink-0 mt-0.5" />
                        <div>
                          <p className="font-medium text-zinc-200">{rc.rule}</p>
                          <p className="text-zinc-400 mt-0.5">{rc.evidence}</p>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : (
              <p className="text-xs text-zinc-500 py-4 text-center">
                No individual rule checks recorded for this audit.
              </p>
            )}

            <div>
              <p className="text-xs text-zinc-500 mb-2 font-mono uppercase tracking-wider">
                Brands Detected
              </p>
              <div className="flex flex-wrap gap-1.5">
                {(analysis.brands_detected || []).map((brand) => (
                  <span
                    key={brand}
                    className="text-xs bg-dark-600 text-zinc-300 px-2.5 py-1 rounded-full border border-dark-500"
                  >
                    {brand}
                  </span>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* TAB 3: Violations, Positives & Recommendations */}
        {activeTab === "findings" && (
          <div className="space-y-4">
            {analysis.violations?.length > 0 ? (
              <div>
                <p className="text-xs text-zinc-500 mb-2 font-mono uppercase tracking-wider">
                  Violations
                </p>
                {analysis.violations.map((v, i) => (
                  <div
                    key={i}
                    className="flex gap-2 text-sm text-red-300 bg-red-500/10 border border-red-500/20 rounded-lg px-3 py-2 mb-1.5"
                  >
                    <span className="text-red-400 flex-shrink-0">⚠</span>
                    {v}
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-xs text-emerald-300 bg-emerald-500/10 border border-emerald-500/20 rounded-lg px-3 py-2.5">
                ✓ Zero violations detected on this shelf.
              </div>
            )}

            {positives.length > 0 && (
              <div>
                <p className="text-xs text-zinc-500 mb-2 font-mono uppercase tracking-wider">
                  Positive Observations
                </p>
                {positives.map((obs, i) => (
                  <div
                    key={i}
                    className="flex gap-2 text-sm text-emerald-300 bg-emerald-500/10 border border-emerald-500/20 rounded-lg px-3 py-2 mb-1.5"
                  >
                    <span className="text-emerald-400 flex-shrink-0">✓</span>
                    {obs}
                  </div>
                ))}
              </div>
            )}

            <div>
              <p className="text-xs text-zinc-500 mb-2 font-mono uppercase tracking-wider">
                Prioritized Recommendations
              </p>
              {(analysis.recommendations || []).map((r, i) => (
                <div key={i} className="flex gap-2 text-sm text-zinc-300 mb-1.5">
                  <span className="text-brand-400 flex-shrink-0 font-mono">
                    {i + 1}.
                  </span>
                  {r}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Click-to-Zoom Image Modal */}
      {zoomOpen && imageSrc && (
        <div
          onClick={() => setZoomOpen(false)}
          className="fixed inset-0 z-50 bg-black/85 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-dark-800 border border-dark-600 rounded-2xl max-w-5xl w-full p-4 space-y-3 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <span className="text-sm font-display font-semibold text-white capitalize">
                  {analysis.store_name} — Visual Inspection
                </span>
                {annotations.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setShowOverlays((v) => !v)}
                    className="flex items-center gap-1.5 text-xs text-zinc-300 hover:text-white bg-dark-700 border border-dark-500 rounded-lg px-2.5 py-1"
                  >
                    {showOverlays ? (
                      <>
                        <EyeOff className="w-3.5 h-3.5 text-brand-400" />
                        Hide Boxes
                      </>
                    ) : (
                      <>
                        <Eye className="w-3.5 h-3.5 text-brand-400" />
                        Show Boxes
                      </>
                    )}
                  </button>
                )}
              </div>
              <button
                type="button"
                onClick={() => setZoomOpen(false)}
                aria-label="Close zoom modal"
                className="p-1.5 rounded-lg bg-dark-700 hover:bg-dark-600 text-zinc-300 hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <AnnotatedImage
              imageSrc={imageSrc}
              annotations={annotations}
              showOverlays={showOverlays}
              activeAnnotationIdx={activeAnnotationIdx}
              setActiveAnnotationIdx={setActiveAnnotationIdx}
              imgClassName="block max-h-[76vh] w-auto max-w-full h-auto rounded"
            />
          </div>
        </div>
      )}
    </>
  );
}
