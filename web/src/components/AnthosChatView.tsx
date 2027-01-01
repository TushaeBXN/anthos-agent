import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  Check,
  Code2,
  Copy,
  Eye,
  ImagePlus,
  Sparkles,
  Square,
  Terminal,
  X,
} from "lucide-react";
import { AnthosLogo } from "@/components/AnthosLogo";
import { ANTHOS_BASE_PATH, getSessionToken } from "@/lib/api";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  imageUrl?: string;
  visionNote?: string;
  elapsedMs?: number;
  model?: string;
}

interface CodeArtifact {
  lang: string;
  code: string;
}

const THINKING_PHRASES = [
  "Thinking in streams…",
  "Coagulating…",
  "Synthesizing…",
  "Connecting threads…",
  "Weaving context…",
  "Distilling…",
  "Reasoning…",
  "Crystallizing…",
  "Germinating…",
  "Pollinating ideas…",
  "Branching…",
  "Percolating…",
  "Cross-checking…",
  "Triangulating…",
  "Calibrating…",
  "Composing…",
  "Unfurling…",
  "Mapping signals…",
  "Refining…",
  "Sifting…",
  "Converging…",
  "Blooming…",
  "Aligning…",
  "Verifying…",
  "Vibing…",
  "Politic'n…",
  "Plotting…",
  "Marinate'n…",
  "Let me cook…",
  "Peeping game…",
  "Brainstorming…",
  "Pondering…",
  "Contemplating…",
  "Musing…",
  "Deliberating…",
  "Reflecting…",
  "Processing…",
  "Analyzing…",
  "Computing…",
  "Formulating…",
  "Ruminating…",
  "Mulling…",
  "Cogitating…",
];

function extractFirstCodeBlock(text: string): CodeArtifact | null {
  const match = text.match(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/);
  if (!match) return null;
  return {
    lang: match[1] || "text",
    code: match[2].trimEnd(),
  };
}

export function AnthosChatView({
  onSwitchToTerminal,
}: {
  onSwitchToTerminal: () => void;
}) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [attachedImage, setAttachedImage] = useState<string | null>(null);
  const [activeArtifact, setActiveArtifact] = useState<CodeArtifact | null>(null);
  const [copiedArtifact, setCopiedArtifact] = useState(false);
  const [activeModel, setActiveModel] = useState("Anthos (Local)");
  const [thinkingIdx, setThinkingIdx] = useState(0);
  const [artifactWidth, setArtifactWidth] = useState(480);
  const draggingRef = useRef(false);

  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      if (!draggingRef.current) return;
      const next = Math.min(760, Math.max(320, window.innerWidth - e.clientX));
      setArtifactWidth(next);
    };
    const onUp = () => {
      draggingRef.current = false;
      document.body.style.cursor = "";
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    return () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
  }, []);

  useEffect(() => {
    if (!sending) {
      return;
    }
    const pickNext = (current: number) => {
      let next = Math.floor(Math.random() * THINKING_PHRASES.length);
      if (next === current && THINKING_PHRASES.length > 1) {
        next = (next + 1) % THINKING_PHRASES.length;
      }
      return next;
    };
    setThinkingIdx((prev) => pickNext(prev));
    const timer = window.setInterval(() => {
      setThinkingIdx((prev) => pickNext(prev));
    }, 2200);
    return () => window.clearInterval(timer);
  }, [sending]);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const handleStop = useCallback(() => {
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
    setSending(false);
  }, []);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, sending]);

  const handleImageFile = useCallback((file: File) => {
    if (!file.type.startsWith("image/")) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        setAttachedImage(reader.result);
      }
    };
    reader.readAsDataURL(file);
  }, []);

  const handleSend = useCallback(async () => {
    const trimmed = input.trim();
    if ((!trimmed && !attachedImage) || sending) return;

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: trimmed || "Describe this image.",
      imageUrl: attachedImage || undefined,
    };

    const nextMessages = [...messages, userMsg];
    setMessages(nextMessages);
    setInput("");
    const imgPayload = attachedImage;
    setAttachedImage(null);
    setError(null);
    setSending(true);

    const controller = new AbortController();
    abortRef.current = controller;
    let timedOut = false;
    const timeoutId = window.setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, 90_000);

    try {
      const token = await getSessionToken();
      const headers: Record<string, string> = {
        "Content-Type": "application/json",
      };
      if (token) {
        headers["Authorization"] = `Bearer ${token}`;
      }
      const res = await fetch(`${ANTHOS_BASE_PATH}/api/chat/send`, {
        method: "POST",
        headers,
        signal: controller.signal,
        body: JSON.stringify({
          messages: nextMessages.map((m) => ({
            role: m.role,
            content: m.content,
          })),
          image_data_url: imgPayload || undefined,
        }),
      });
      window.clearTimeout(timeoutId);
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || `HTTP ${res.status}`);
      }
      const data = await res.json();
      const replyText = String(data.reply || "");
      const assistantMsg: ChatMessage = {
        id: `a-${Date.now()}`,
        role: "assistant",
        content: replyText,
        visionNote: data.vision_note || undefined,
        elapsedMs: typeof data.elapsed_ms === "number" ? data.elapsed_ms : undefined,
        model: data.model || undefined,
      };
      if (data.model) {
        setActiveModel(String(data.model));
      }
      setMessages((prev) => [...prev, assistantMsg]);

      const artifact = extractFirstCodeBlock(replyText);
      if (artifact) {
        setActiveArtifact(artifact);
      }
    } catch (err) {
      window.clearTimeout(timeoutId);
      if (err instanceof DOMException && err.name === "AbortError") {
        if (timedOut) {
          setError("Request timed out after 90s — make sure Ollama is running and your Anthos model is loaded.");
        } else {
          setMessages((prev) => [
            ...prev,
            {
              id: `a-${Date.now()}`,
              role: "assistant",
              content: "Stopped.",
            },
          ]);
        }
      } else {
        setError(err instanceof Error ? err.message : String(err));
      }
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
      setSending(false);
    }
  }, [attachedImage, input, messages, sending]);

  const handleCopyArtifact = useCallback(() => {
    if (!activeArtifact) return;
    navigator.clipboard.writeText(activeArtifact.code);
    setCopiedArtifact(true);
    setTimeout(() => setCopiedArtifact(false), 1500);
  }, [activeArtifact]);

  return (
    <div
      className="flex h-full w-full min-h-0 overflow-hidden"
      style={{ backgroundColor: "#080A0F", color: "#F0F4FF" }}
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        const file = e.dataTransfer.files?.[0];
        if (file) handleImageFile(file);
      }}
    >
      {/* Main chat column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Quiet top bar */}
        <div
          className="flex h-12 shrink-0 items-center justify-between px-5"
          style={{ borderBottom: "1px solid rgba(201, 168, 76, 0.12)" }}
        >
          <div className="flex items-center gap-2 text-xs" style={{ color: "#8B9BB4" }}>
            <span
              className="h-2 w-2 rounded-full"
              style={{ backgroundColor: "#C9A84C" }}
            />
            <span>{activeModel}</span>
          </div>
          <div className="flex items-center gap-2">
            {messages.length > 0 && (
              <button
                type="button"
                onClick={() => {
                  setMessages([]);
                  setActiveArtifact(null);
                  setError(null);
                }}
                className="rounded-md px-2.5 py-1 text-xs transition-colors hover:text-[#F0F4FF]"
                style={{ color: "#8B9BB4" }}
              >
                Clear
              </button>
            )}
            <button
              type="button"
              onClick={onSwitchToTerminal}
              className="flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs transition-colors hover:text-[#F0F4FF]"
              style={{
                color: "#8B9BB4",
                backgroundColor: "rgba(21, 27, 46, 0.7)",
                border: "1px solid rgba(139, 155, 180, 0.15)",
              }}
              title="Switch to full TUI terminal"
            >
              <Terminal className="h-3.5 w-3.5" />
              <span>Terminal</span>
            </button>
          </div>
        </div>

        {/* Messages area */}
        <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 py-8">
          <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
            {messages.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-20 text-center">
                <AnthosLogo className="mb-4 h-12 w-12" />
                <h1
                  className="text-2xl font-medium tracking-tight"
                  style={{ color: "#F0F4FF" }}
                >
                  What are you working on?
                </h1>
                <p
                  className="mt-2 max-w-md text-sm"
                  style={{ color: "#8B9BB4" }}
                >
                  Ask anything, drop a screenshot for local image-to-text, or switch to Terminal for full agent tools.
                </p>
              </div>
            ) : (
              messages.map((m) => (
                <div
                  key={m.id}
                  className={
                    m.role === "user"
                      ? "ml-auto flex max-w-[85%] flex-col items-end gap-2"
                      : "mr-auto flex max-w-[92%] flex-col items-start gap-2"
                  }
                >
                  {m.imageUrl && (
                    <img
                      src={m.imageUrl}
                      alt="Attached"
                      className="max-h-48 rounded-lg object-cover"
                      style={{ border: "1px solid rgba(201, 168, 76, 0.2)" }}
                    />
                  )}
                  {m.role === "assistant" && (m.visionNote || m.elapsedMs != null) && (
                    <div
                      className="flex items-center gap-2 rounded-full px-3 py-1 text-[11px]"
                      style={{
                        backgroundColor: "#111520",
                        border: "1px solid rgba(201, 168, 76, 0.18)",
                        color: "#8B9BB4",
                      }}
                    >
                      {m.visionNote ? (
                        <Eye className="h-3 w-3" style={{ color: "#C9A84C" }} />
                      ) : (
                        <Sparkles className="h-3 w-3" style={{ color: "#C9A84C" }} />
                      )}
                      <span>
                        {m.visionNote ? `${m.visionNote} · ` : ""}
                        {m.elapsedMs != null ? `${(m.elapsedMs / 1000).toFixed(1)}s` : ""}
                      </span>
                    </div>
                  )}
                  <div
                    className="whitespace-pre-wrap rounded-2xl px-4 py-3 text-sm leading-relaxed"
                    style={
                      m.role === "user"
                        ? {
                            backgroundColor: "#151B2E",
                            color: "#F0F4FF",
                            border: "1px solid rgba(139, 155, 180, 0.16)",
                          }
                        : {
                            backgroundColor: "transparent",
                            color: "#F0F4FF",
                            paddingLeft: "0.25rem",
                          }
                    }
                  >
                    {m.content}
                  </div>
                </div>
              ))
            )}

            {sending && (
              <div className="flex items-center gap-2.5 pl-1 text-xs" style={{ color: "#C9A84C" }}>
                <span
                  className="inline-flex items-center justify-center animate-pulse"
                  style={{
                    filter: "drop-shadow(0 0 8px rgba(201, 168, 76, 0.75))",
                  }}
                >
                  <AnthosLogo gold className="h-4 w-4" />
                </span>
                <span className="tracking-wide transition-opacity duration-300">
                  {THINKING_PHRASES[thinkingIdx]}
                </span>
              </div>
            )}

            {error && (
              <div
                className="rounded-lg px-4 py-2.5 text-xs"
                style={{
                  backgroundColor: "rgba(220, 38, 38, 0.12)",
                  border: "1px solid rgba(220, 38, 38, 0.3)",
                  color: "#FCA5A5",
                }}
              >
                {error}
              </div>
            )}
          </div>
        </div>

        {/* Floating prompt bar */}
        <div className="shrink-0 px-4 pb-5 pt-2">
          <div
            className="mx-auto flex w-full max-w-3xl flex-col gap-2 rounded-2xl p-3"
            style={{
              backgroundColor: "#151B2E",
              border: "1px solid rgba(201, 168, 76, 0.20)",
              boxShadow: "0 12px 32px rgba(0, 0, 0, 0.35)",
            }}
          >
            {attachedImage && (
              <div className="relative inline-block w-fit">
                <img
                  src={attachedImage}
                  alt="Preview"
                  className="h-16 rounded-lg object-cover"
                  style={{ border: "1px solid rgba(201, 168, 76, 0.3)" }}
                />
                <button
                  type="button"
                  onClick={() => setAttachedImage(null)}
                  className="absolute -right-1.5 -top-1.5 flex h-5 w-5 items-center justify-center rounded-full bg-[#080A0F] text-[#F0F4FF]"
                  aria-label="Remove image"
                >
                  <X className="h-3 w-3" />
                </button>
              </div>
            )}

            <textarea
              rows={2}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSend();
                }
              }}
              placeholder="Ask Anthos anything… (or drop an image)"
              className="w-full resize-none bg-transparent px-1 text-sm outline-none placeholder:text-[#8B9BB4]/70"
              style={{ color: "#F0F4FF" }}
            />

            <div className="flex items-center justify-between pt-1">
              <div className="flex items-center gap-2">
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) handleImageFile(file);
                    e.target.value = "";
                  }}
                />
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs transition-colors hover:text-[#F0F4FF]"
                  style={{
                    color: "#8B9BB4",
                    backgroundColor: "rgba(17, 21, 32, 0.7)",
                  }}
                  title="Attach image for local vision"
                >
                  <ImagePlus className="h-3.5 w-3.5" />
                  <span>Image</span>
                </button>
              </div>

              {sending ? (
                <button
                  type="button"
                  onClick={handleStop}
                  className="flex h-8 w-8 items-center justify-center rounded-full transition-opacity hover:opacity-90"
                  style={{
                    backgroundColor: "rgba(201, 168, 76, 0.2)",
                    border: "1px solid #C9A84C",
                    color: "#C9A84C",
                  }}
                  title="Stop generating"
                  aria-label="Stop generating"
                >
                  <Square className="h-3.5 w-3.5 fill-current" />
                </button>
              ) : (
                <button
                  type="button"
                  disabled={!input.trim() && !attachedImage}
                  onClick={handleSend}
                  className="flex h-8 w-8 items-center justify-center rounded-full transition-opacity disabled:opacity-35"
                  style={{
                    backgroundColor: "#C9A84C",
                    color: "#0A0800",
                  }}
                  aria-label="Send message"
                >
                  <ArrowUp className="h-4 w-4" />
                </button>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Resizable Artifact Side-Pane */}
      {activeArtifact && (
        <>
          <div
            role="separator"
            aria-orientation="vertical"
            aria-label="Resize artifact panel"
            onMouseDown={() => {
              draggingRef.current = true;
              document.body.style.cursor = "col-resize";
            }}
            className="hidden w-1.5 shrink-0 cursor-col-resize transition-colors hover:bg-[#C9A84C]/30 lg:block"
            style={{ backgroundColor: "rgba(201, 168, 76, 0.12)" }}
          />
          <aside
            className="hidden shrink-0 flex-col lg:flex"
            style={{
              width: `${artifactWidth}px`,
              backgroundColor: "#111520",
            }}
          >
            <div
              className="flex h-12 items-center justify-between px-4"
              style={{ borderBottom: "1px solid rgba(201, 168, 76, 0.12)" }}
            >
              <div className="flex items-center gap-2 text-xs font-medium" style={{ color: "#F0F4FF" }}>
                <Code2 className="h-3.5 w-3.5" style={{ color: "#C9A84C" }} />
                <span>Artifact · {activeArtifact.lang}</span>
              </div>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={handleCopyArtifact}
                  className="rounded p-1.5 text-xs transition-colors hover:text-[#F0F4FF]"
                  style={{ color: "#8B9BB4" }}
                  title="Copy code"
                >
                  {copiedArtifact ? (
                    <Check className="h-3.5 w-3.5" style={{ color: "#C9A84C" }} />
                  ) : (
                    <Copy className="h-3.5 w-3.5" />
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => setActiveArtifact(null)}
                  className="rounded p-1.5 text-xs transition-colors hover:text-[#F0F4FF]"
                  style={{ color: "#8B9BB4" }}
                  title="Close artifact"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
            <pre
              className="flex-1 overflow-auto p-4 font-mono text-xs leading-relaxed whitespace-pre-wrap break-words"
              style={{ color: "#F0F4FF", backgroundColor: "transparent" }}
            >
              <code style={{ backgroundColor: "transparent", color: "#F0F4FF", padding: 0 }}>
                {activeArtifact.code}
              </code>
            </pre>
          </aside>
        </>
      )}
    </div>
  );
}
