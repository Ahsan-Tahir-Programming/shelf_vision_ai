import { useState, useRef, useEffect } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { SendHorizontal, Wrench } from "lucide-react";

export default function ChatPanel({ onSend, messages, loading, storeName }) {
  const [input, setInput] = useState("");
  const bottomRef = useRef();

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const handleSend = () => {
    if (!input.trim() || loading || !storeName) return;
    onSend(input.trim());
    setInput("");
  };

  const suggestions = [
    "Calculate the compliance trend",
    "Which zones fail most often?",
    "Search past violations in RAG",
    "Generate a full audit report",
  ];

  return (
    <div
      className="bg-dark-800 border border-dark-600 rounded-2xl flex flex-col animate-fade-up delay-200 h-[560px] lg:h-[680px] lg:sticky lg:top-6"
    >
      {/* Header */}
      <div className="px-5 py-4 border-b border-dark-600 flex items-center gap-3">
        <div
          className="w-8 h-8 rounded-full bg-brand-500/20 border border-brand-500/30
                        flex items-center justify-center"
        >
          <span className="text-brand-400 text-xs font-bold">AI</span>
        </div>
        <div className="min-w-0">
          <p className="text-sm font-display font-semibold text-white">
            ShelfVision Agent
          </p>
          <p className="text-xs text-zinc-500 truncate capitalize">
            {storeName ? `Active store: ${storeName}` : "No shelf loaded"}
          </p>
        </div>
        <div className="ml-auto flex items-center gap-1.5">
          <div className="w-1.5 h-1.5 rounded-full bg-green-400 animate-pulse" />
          <span className="text-xs text-zinc-500">LangGraph</span>
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4">
        {messages.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full gap-4 px-2">
            <p className="text-zinc-500 text-sm text-center">
              {storeName
                ? `Ask questions about ${storeName} or run agentic tools`
                : "Analyze or pick a sample shelf to start chatting"}
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 w-full">
              {suggestions.map((s) => (
                <button
                  key={s}
                  onClick={() => onSend(s)}
                  disabled={!storeName || loading}
                  className="text-xs text-zinc-400 bg-dark-700 border border-dark-500
                             hover:border-brand-500 hover:text-brand-400 rounded-lg
                             px-3 py-2 text-left transition-colors disabled:opacity-30
                             disabled:cursor-not-allowed"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg, i) => (
            <div
              key={i}
              className={`flex flex-col ${
                msg.role === "user" ? "items-end" : "items-start"
              }`}
            >
              {msg.role === "ai" && msg.toolsUsed?.length > 0 && (
                <div className="flex flex-wrap gap-1 mb-1.5">
                  {msg.toolsUsed.map((toolName) => (
                    <span
                      key={toolName}
                      className="inline-flex items-center gap-1 text-[10px] font-mono text-brand-400 bg-brand-500/10 border border-brand-500/25 px-2 py-0.5 rounded-full"
                    >
                      <Wrench className="w-2.5 h-2.5" />
                      {toolName}
                    </span>
                  ))}
                </div>
              )}

              <div
                className={`max-w-[88%] rounded-xl px-4 py-2.5 text-sm leading-relaxed
                ${
                  msg.role === "user"
                    ? "bg-brand-500 text-white rounded-br-sm"
                    : "bg-dark-700 text-zinc-200 rounded-bl-sm border border-dark-500"
                }`}
              >
                {msg.role === "ai" ? (
                  <div className="prose prose-invert prose-sm max-w-none space-y-2">
                    <ReactMarkdown
                      remarkPlugins={[remarkGfm]}
                      components={{
                        p: ({ children }) => (
                          <p className="mb-1.5 last:mb-0 leading-relaxed">
                            {children}
                          </p>
                        ),
                        ul: ({ children }) => (
                          <ul className="list-disc pl-4 space-y-1 my-1">
                            {children}
                          </ul>
                        ),
                        ol: ({ children }) => (
                          <ol className="list-decimal pl-4 space-y-1 my-1">
                            {children}
                          </ol>
                        ),
                        strong: ({ children }) => (
                          <strong className="text-white font-semibold">
                            {children}
                          </strong>
                        ),
                        code: ({ children }) => (
                          <code className="font-mono text-xs bg-dark-900 px-1.5 py-0.5 rounded text-brand-400">
                            {children}
                          </code>
                        ),
                        table: ({ children }) => (
                          <div className="overflow-x-auto my-2 rounded-lg border border-dark-500">
                            <table className="min-w-full text-xs text-left border-collapse">
                              {children}
                            </table>
                          </div>
                        ),
                        thead: ({ children }) => (
                          <thead className="bg-dark-800 text-zinc-300 font-semibold">
                            {children}
                          </thead>
                        ),
                        th: ({ children }) => (
                          <th className="px-2.5 py-1.5 border-b border-dark-500 whitespace-nowrap">
                            {children}
                          </th>
                        ),
                        td: ({ children }) => (
                          <td className="px-2.5 py-1.5 border-b border-dark-600 text-zinc-300">
                            {children}
                          </td>
                        ),
                      }}
                    >
                      {msg.content}
                    </ReactMarkdown>
                  </div>
                ) : (
                  msg.content
                )}
              </div>
            </div>
          ))
        )}

        {loading && (
          <div className="flex justify-start">
            <div
              className="bg-dark-700 border border-dark-500 rounded-xl rounded-bl-sm
                            px-4 py-3 flex items-center gap-2"
            >
              <div className="flex gap-1">
                {[0, 1, 2].map((i) => (
                  <div
                    key={i}
                    className="w-1.5 h-1.5 rounded-full bg-zinc-400 animate-bounce"
                    style={{ animationDelay: `${i * 0.15}s` }}
                  />
                ))}
              </div>
              <span className="text-xs text-zinc-500">Agent reasoning...</span>
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="px-4 py-3 border-t border-dark-600">
        <div className="flex gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleSend()}
            placeholder={
              storeName ? "Ask about this shelf or history..." : "Analyze a shelf first"
            }
            disabled={!storeName || loading}
            className="flex-1 bg-dark-700 border border-dark-500 rounded-lg px-3.5 py-2.5
                       text-sm text-white placeholder-zinc-600
                       focus:outline-none focus:border-brand-500 transition-colors
                       disabled:opacity-40 disabled:cursor-not-allowed"
          />
          <button
            onClick={handleSend}
            disabled={!input.trim() || !storeName || loading}
            aria-label="Send message"
            className="bg-brand-500 hover:bg-brand-600 disabled:opacity-40
                       disabled:cursor-not-allowed text-white px-4 py-2.5
                       rounded-lg transition-colors flex items-center justify-center"
          >
            <SendHorizontal className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
}
