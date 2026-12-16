import { useState, useEffect, useCallback } from "react";
import {
  analyzeShelf,
  analyzeSample,
  getAuditDetail,
  getHistory,
  getPlanograms,
  getSamples,
  getStats,
  sendChatMessage,
} from "./api";
import Header from "./components/Header";
import UploadPanel from "./components/UploadPanel";
import ScoreCard from "./components/ScoreCard";
import ChatPanel from "./components/ChatPanel";
import HistoryPanel from "./components/HistoryPanel";

export default function App() {
  const [stats, setStats] = useState(null);
  const [planograms, setPlanograms] = useState([]);
  const [samples, setSamples] = useState([]);
  const [analysis, setAnalysis] = useState(null);
  const [history, setHistory] = useState(null);
  const [messages, setMessages] = useState([]);
  const [storeName, setStoreName] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [chatLoading, setChatLoading] = useState(false);
  const [error, setError] = useState(null);

  const loadStoreContext = useCallback(async (targetStore) => {
    if (!targetStore) return;
    setError(null);
    setMessages([]);
    setStoreName(targetStore);
    try {
      const hist = await getHistory(targetStore);
      setHistory(hist);
      if (hist.audits?.length > 0) {
        const latest = await getAuditDetail(hist.audits[0].audit_id);
        setAnalysis(latest);
      } else {
        setAnalysis(null);
      }
    } catch (e) {
      setError(e.response?.data?.detail || "Failed to load store history.");
    }
  }, []);

  useEffect(() => {
    const init = async () => {
      try {
        const [statsRes, planogramRes, sampleRes] = await Promise.all([
          getStats(),
          getPlanograms(),
          getSamples(),
        ]);
        setStats(statsRes);
        setPlanograms(planogramRes.presets || []);
        setSamples(sampleRes.samples || []);

        if (statsRes.stores?.length > 0) {
          await loadStoreContext(statsRes.stores[0]);
        }
      } catch (e) {
        console.error(e);
      }
    };
    init();
  }, [loadStoreContext]);

  const handleAnalyze = async (
    file,
    store,
    notes,
    planogramPreset,
    planogramRules,
  ) => {
    setAnalyzing(true);
    setError(null);
    setMessages([]);
    try {
      const result = await analyzeShelf(
        file,
        store,
        notes,
        planogramPreset,
        planogramRules,
      );
      setAnalysis(result);
      setStoreName(result.store_name);
      const [hist, updatedStats] = await Promise.all([
        getHistory(result.store_name),
        getStats(),
      ]);
      setHistory(hist);
      setStats(updatedStats);
    } catch (e) {
      setError(
        e.response?.data?.detail || "Analysis failed. Is the server running?",
      );
    } finally {
      setAnalyzing(false);
    }
  };

  const handleAnalyzeSample = async (sample) => {
    setAnalyzing(true);
    setError(null);
    setMessages([]);
    try {
      const result = await analyzeSample(sample.id, {
        storeName: sample.store_name,
        planogramPreset: sample.planogram_preset,
        notes: sample.notes,
      });
      setAnalysis(result);
      setStoreName(result.store_name);
      const [hist, updatedStats] = await Promise.all([
        getHistory(result.store_name),
        getStats(),
      ]);
      setHistory(hist);
      setStats(updatedStats);
    } catch (e) {
      setError(
        e.response?.data?.detail || "Sample analysis failed. Check API key/server.",
      );
    } finally {
      setAnalyzing(false);
    }
  };

  const handleSelectAudit = async (auditId) => {
    setError(null);
    try {
      const detail = await getAuditDetail(auditId);
      setAnalysis(detail);
      setStoreName(detail.store_name);
    } catch (e) {
      setError(e.response?.data?.detail || "Could not load audit detail.");
    }
  };

  const handleChat = async (message) => {
    if (!storeName) return;
    setMessages((prev) => [...prev, { role: "user", content: message }]);
    setChatLoading(true);
    try {
      const result = await sendChatMessage(storeName, message);
      setMessages((prev) => [
        ...prev,
        {
          role: "ai",
          content: result.response,
          toolsUsed: result.tools_used || [],
        },
      ]);
    } catch (e) {
      setMessages((prev) => [
        ...prev,
        {
          role: "ai",
          content:
            "Error: " + (e.response?.data?.detail || "Something went wrong"),
        },
      ]);
    } finally {
      setChatLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-dark-900">
      <Header
        stats={stats}
        activeStore={storeName}
        onSelectStore={loadStoreContext}
      />

      <main className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-8">
        <div className="mb-6 sm:mb-8 animate-fade-up">
          <h2 className="font-display font-bold text-2xl sm:text-3xl text-white mb-1">
            Shelf Compliance Dashboard
          </h2>
          <p className="text-zinc-500 text-sm sm:text-base">
            Audit retail shelves against planogram rules with visual overlays and a stateful RAG agent
          </p>
        </div>

        {error && (
          <div
            className="mb-6 bg-red-500/10 border border-red-500/30 rounded-xl px-4 py-3
                          text-red-400 text-sm animate-fade-up"
          >
            ⚠ {error}
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* Left Column */}
          <div className="lg:col-span-3 space-y-5">
            <UploadPanel
              onAnalyze={handleAnalyze}
              onAnalyzeSample={handleAnalyzeSample}
              loading={analyzing}
              planograms={planograms}
              samples={samples}
            />
            <HistoryPanel
              history={history}
              selectedAuditId={analysis?.audit_id}
              onSelectAudit={handleSelectAudit}
            />
          </div>

          {/* Middle Column */}
          <div className="lg:col-span-5">
            {analysis ? (
              <ScoreCard analysis={analysis} />
            ) : (
              <div
                className="bg-dark-800 border border-dark-600 rounded-2xl
                              flex flex-col items-center justify-center animate-fade-up p-6"
                style={{ minHeight: "460px" }}
              >
                <div
                  className="w-16 h-16 rounded-2xl bg-dark-700 border border-dark-600
                                flex items-center justify-center mb-4"
                >
                  <span className="text-2xl">🏪</span>
                </div>
                <p className="font-display font-semibold text-white text-lg mb-1">
                  No Analysis Yet
                </p>
                <p className="text-zinc-500 text-sm text-center max-w-xs">
                  Click a 1-click sample shelf or upload a photo to inspect planogram compliance
                </p>
              </div>
            )}
          </div>

          {/* Right Column */}
          <div className="lg:col-span-4">
            <ChatPanel
              onSend={handleChat}
              messages={messages}
              loading={chatLoading}
              storeName={storeName}
            />
          </div>
        </div>
      </main>
    </div>
  );
}
