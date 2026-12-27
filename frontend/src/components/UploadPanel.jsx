import { useState, useRef, useEffect } from "react";
import {
  Sparkles,
  Upload,
  SlidersHorizontal,
  ChevronDown,
  ChevronUp,
  Play,
} from "lucide-react";
import { resolveImageUrl } from "../api";

export default function UploadPanel({
  onAnalyze,
  onAnalyzeSample,
  loading,
  planograms = [],
  samples = [],
}) {
  const [storeName, setStoreName] = useState("");
  const [notes, setNotes] = useState("");
  const [planogramPreset, setPlanogramPreset] = useState("general");
  const [customRules, setCustomRules] = useState("");
  const [showRulesEditor, setShowRulesEditor] = useState(false);
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef();

  useEffect(() => {
    const selected = planograms.find((p) => p.id === planogramPreset);
    if (selected && planogramPreset !== "custom") {
      setCustomRules(selected.rules || "");
    } else if (planogramPreset === "custom") {
      setShowRulesEditor(true);
    }
  }, [planogramPreset, planograms]);

  // Revoke local object URLs to prevent browser memory leaks
  useEffect(() => {
    return () => {
      if (preview && preview.startsWith("blob:")) {
        URL.revokeObjectURL(preview);
      }
    };
  }, [preview]);

  const handleFile = (f) => {
    if (!f || !f.type.startsWith("image/")) return;
    setFile(f);
    setPreview(URL.createObjectURL(f));
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragging(false);
    handleFile(e.dataTransfer.files[0]);
  };

  const handleSubmit = () => {
    if (!file || !storeName.trim()) return;
    const selectedPresetObj = planograms.find((p) => p.id === planogramPreset);
    const rulesChanged =
      selectedPresetObj && customRules.trim() !== (selectedPresetObj.rules || "").trim();
    const rulesToSend =
      planogramPreset === "custom" || rulesChanged ? customRules.trim() : "";

    onAnalyze(
      file,
      storeName.trim().toLowerCase(),
      notes,
      planogramPreset,
      rulesToSend,
    );
  };

  const handleSampleClick = (sample, live = false) => {
    if (loading) return;
    setStoreName(sample.store_name);
    setPlanogramPreset(sample.planogram_preset);
    setNotes(sample.notes);
    setPreview(resolveImageUrl(sample.image_url));
    setFile(null);
    onAnalyzeSample?.(sample, live);
  };

  return (
    <div className="bg-dark-800 border border-dark-600 rounded-2xl p-5 animate-fade-up space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="font-display font-bold text-white text-lg">
          New Shelf Audit
        </h2>
        <span className="text-[11px] font-mono text-brand-400 bg-brand-500/10 border border-brand-500/20 px-2 py-0.5 rounded-full">
          Vision + Rules
        </span>
      </div>

      {/* 1-Click Sample Shelves */}
      {samples.length > 0 && (
        <div>
          <div className="flex items-center justify-between mb-2">
            <p className="text-[11px] font-mono uppercase tracking-wider text-zinc-500 flex items-center gap-1.5">
              <Sparkles className="w-3 h-3 text-brand-400" />
              1-Click Sample Demo
            </p>
            <span className="text-[10px] text-zinc-500">Saved or Live</span>
          </div>
          <div className="grid grid-cols-3 gap-2">
            {samples.map((s) => (
              <div
                key={s.id}
                className="bg-dark-700 border border-dark-500 hover:border-brand-500/60 rounded-xl p-1.5 transition-all flex flex-col"
              >
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => handleSampleClick(s, false)}
                  title={`Load saved result: ${s.subtitle}`}
                  className="group text-left disabled:opacity-40 w-full"
                >
                  <div className="h-12 w-full rounded-lg overflow-hidden mb-1 bg-dark-900">
                    <img
                      src={resolveImageUrl(s.image_url)}
                      alt={s.title}
                      className="w-full h-full object-cover group-hover:scale-105 transition-transform"
                    />
                  </div>
                  <p className="text-[11px] font-medium text-white truncate">
                    {s.title}
                  </p>
                  <p className="text-[9px] text-zinc-500 truncate">
                    {s.store_name}
                  </p>
                </button>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => handleSampleClick(s, true)}
                  className="mt-1.5 w-full flex items-center justify-center gap-1 text-[10px] font-mono text-brand-400 hover:text-white bg-dark-800 hover:bg-brand-500 border border-dark-500 rounded-md py-0.5 transition-colors disabled:opacity-40"
                >
                  <Play className="w-2.5 h-2.5" />
                  Run live
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Image Drop Zone */}
      <div>
        <div
          onClick={() => inputRef.current.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
          className={`
            relative border-2 border-dashed rounded-xl cursor-pointer
            transition-all duration-200 overflow-hidden
            ${
              dragging
                ? "border-brand-500 bg-brand-500/10"
                : "border-dark-500 hover:border-dark-400 bg-dark-700"
            }
          `}
          style={{ height: preview ? "150px" : "110px" }}
        >
          {preview ? (
            <img
              src={preview}
              alt="shelf preview"
              className="w-full h-full object-cover"
            />
          ) : (
            <div className="flex flex-col items-center justify-center h-full gap-1.5 px-3 text-center">
              <div className="w-9 h-9 rounded-full bg-dark-600 flex items-center justify-center">
                <Upload className="w-4 h-4 text-zinc-400" />
              </div>
              <p className="text-xs text-zinc-400">
                Drop shelf photo or <span className="text-brand-400">browse</span>
              </p>
            </div>
          )}
          <input
            ref={inputRef}
            type="file"
            accept="image/*"
            className="hidden"
            onChange={(e) => handleFile(e.target.files[0])}
          />
        </div>
        <p className="text-[11px] text-amber-400/90 mt-1.5">
          ⚠ Don&apos;t upload private or client photos.
        </p>
      </div>

      {/* Store Name */}
      <input
        type="text"
        placeholder="Store name (e.g. lahore flagship mart)"
        value={storeName}
        onChange={(e) => setStoreName(e.target.value)}
        className="w-full bg-dark-700 border border-dark-500 rounded-lg px-3.5 py-2.5
                   text-sm text-white placeholder-zinc-500
                   focus:outline-none focus:border-brand-500 transition-colors"
      />

      {/* Planogram Preset + Rules */}
      <div className="bg-dark-700 border border-dark-500 rounded-xl p-3 space-y-2">
        <div className="flex items-center justify-between gap-2">
          <label className="text-xs text-zinc-400 flex items-center gap-1.5">
            <SlidersHorizontal className="w-3.5 h-3.5 text-brand-400" />
            Planogram Rules
          </label>
          <button
            type="button"
            onClick={() => setShowRulesEditor((v) => !v)}
            className="text-[11px] text-zinc-400 hover:text-white flex items-center gap-1"
          >
            {showRulesEditor ? "Hide" : "Customize"}
            {showRulesEditor ? (
              <ChevronUp className="w-3 h-3" />
            ) : (
              <ChevronDown className="w-3 h-3" />
            )}
          </button>
        </div>

        <select
          value={planogramPreset}
          onChange={(e) => setPlanogramPreset(e.target.value)}
          className="w-full bg-dark-800 border border-dark-500 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-brand-500"
        >
          {planograms.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>

        {showRulesEditor && (
          <textarea
            rows={4}
            value={customRules}
            onChange={(e) => setCustomRules(e.target.value)}
            placeholder="Enter custom shelf compliance rules..."
            className="w-full bg-dark-800 border border-dark-500 rounded-lg px-3 py-2 text-xs text-zinc-200 placeholder-zinc-600 focus:outline-none focus:border-brand-500 resize-y"
          />
        )}
      </div>

      {/* Notes */}
      <input
        type="text"
        placeholder="Notes (optional — e.g. morning audit)"
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
        className="w-full bg-dark-700 border border-dark-500 rounded-lg px-3.5 py-2.5
                   text-sm text-white placeholder-zinc-500
                   focus:outline-none focus:border-brand-500 transition-colors"
      />

      {/* Submit */}
      <button
        onClick={handleSubmit}
        disabled={!file || !storeName.trim() || loading}
        className="w-full bg-brand-500 hover:bg-brand-600 disabled:opacity-40
                   disabled:cursor-not-allowed text-white font-display font-semibold
                   py-2.5 rounded-lg transition-all duration-200 text-sm"
      >
        {loading ? (
          <span className="flex items-center justify-center gap-2">
            <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
              <circle
                className="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                strokeWidth="4"
              />
              <path
                className="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8v8z"
              />
            </svg>
            Analyzing Shelf...
          </span>
        ) : (
          "Analyze Uploaded Shelf"
        )}
      </button>
    </div>
  );
}
