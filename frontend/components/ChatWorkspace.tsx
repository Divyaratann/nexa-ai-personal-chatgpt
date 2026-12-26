"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  Bot,
  ChevronDown,
  Copy,
  Download,
  FileText,
  Globe,
  Image as ImageIcon,
  Menu,
  Mic,
  MicOff,
  Paperclip,
  Send,
  Sparkles,
  Square,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import MarkdownRenderer from "@/components/MarkdownRenderer";
import {
  API_BASE,
  apiFetch,
  downloadProtectedFile,
  getStoredToken,
  makeIsoTimestamp,
  makeTempId,
  streamChatRequest,
} from "@/lib/api";
import { getSpeechLocale, t } from "@/lib/i18n";
import {
  AgentMode,
  AgentStep,
  ArtifactItem,
  Citation,
  Conversation,
  DocumentItem,
  Message,
  ModelInfo,
  WebResult,
} from "@/lib/types";

interface ChatWorkspaceProps {
  activeConversation: Conversation | null;
  messages: Message[];
  models: ModelInfo[];
  selectedModel: string;
  selectedAgent: AgentMode;
  language: string;
  onChangeModel: (modelId: string) => void;
  onChangeAgent: (mode: AgentMode) => void;
  onOpenMobileSidebar: () => void;
  onMessagesChange: React.Dispatch<React.SetStateAction<Message[]>>;
  onConversationCreatedOrUpdated: (convId: string) => Promise<void>;
}

const AGENT_OPTIONS: { id: AgentMode; label: string; desc: string }[] = [
  { id: "assistant", label: "General Assistant", desc: "Balanced chat + memory + RAG" },
  { id: "research", label: "Research Agent", desc: "Live web + docs cited report" },
  { id: "coder", label: "Coding Assistant", desc: "Code gen, debug & Python sandbox" },
  { id: "analyst", label: "Data Analyst", desc: "CSV/Excel stats & calculations" },
  { id: "supervisor", label: "Multi-Agent Team", desc: "Combined Research + Analyst + Coder" },
];

export default function ChatWorkspace({
  activeConversation,
  messages,
  models,
  selectedModel,
  selectedAgent,
  language,
  onChangeModel,
  onChangeAgent,
  onOpenMobileSidebar,
  onMessagesChange,
  onConversationCreatedOrUpdated,
}: ChatWorkspaceProps) {
  const [input, setInput] = useState("");
  const [useRag, setUseRag] = useState(true);
  const [useWeb, setUseWeb] = useState(false);
  const [autoVoice, setAutoVoice] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [liveSteps, setLiveSteps] = useState<AgentStep[]>([]);
  const [attachedDocs, setAttachedDocs] = useState<DocumentItem[]>([]);
  const [attachedImages, setAttachedImages] = useState<ArtifactItem[]>([]);
  const [listening, setListening] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [exportOpen, setExportOpen] = useState(false);

  const abortRef = useRef<AbortController | null>(null);
  const scrollEndRef = useRef<HTMLDivElement | null>(null);
  const docInputRef = useRef<HTMLInputElement | null>(null);
  const imgInputRef = useRef<HTMLInputElement | null>(null);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const recognitionRef = useRef<any>(null);

  useEffect(() => {
    scrollEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, liveSteps]);

  const speakText = async (text: string) => {
    const clean = text.replace(/```[\s\S]*?```/g, " code block omitted ").replace(/[#*_`]/g, "").slice(0, 1200);
    if (!clean.trim()) return;
    try {
      const token = getStoredToken();
      const resp = await fetch(`${API_BASE}/api/voice/synthesize`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ text: clean, language }),
      });
      const contentType = resp.headers.get("content-type") || "";
      if (resp.ok && contentType.includes("audio/")) {
        const blob = await resp.blob();
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        audio.play();
        return;
      }
    } catch {
      // fall back to browser TTS
    }

    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(clean);
      utter.lang = getSpeechLocale(language);
      window.speechSynthesis.speak(utter);
    }
  };

  const toggleVoiceInput = () => {
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }
    if (typeof window === "undefined") return;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const win = window as any;
    const SpeechRec = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!SpeechRec) {
      setErrorBanner("Browser SpeechRecognition is unavailable here. Please use Chrome/Edge or type your prompt.");
      return;
    }
    const rec = new SpeechRec();
    rec.lang = getSpeechLocale(language);
    rec.interimResults = true;
    rec.continuous = false;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    rec.onresult = (event: any) => {
      let transcript = "";
      for (let i = 0; i < event.results.length; i++) {
        transcript += event.results[i][0].transcript;
      }
      setInput(transcript);
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    recognitionRef.current = rec;
    setListening(true);
    rec.start();
  };

  const handleUploadDoc = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setErrorBanner(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      if (activeConversation?.id) fd.append("conversation_id", activeConversation.id);
      const doc = await apiFetch<DocumentItem>("/api/documents/upload", { method: "POST", body: fd });
      setAttachedDocs((prev) => [...prev, doc]);
      setUseRag(true);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Document upload failed");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleUploadImage = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setErrorBanner(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      if (activeConversation?.id) fd.append("conversation_id", activeConversation.id);
      const art = await apiFetch<ArtifactItem>("/api/images/upload", { method: "POST", body: fd });
      setAttachedImages((prev) => [...prev, art]);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Image upload failed");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const sendPrompt = async (customPrompt?: string) => {
    const text = (customPrompt ?? input).trim();
    if (!text || streaming) return;

    setErrorBanner(null);
    if (!customPrompt) setInput("");
    setStreaming(true);
    setLiveSteps([]);

    const tempUserId = makeTempId("tmp-user");
    const tempAiId = makeTempId("tmp-ai");
    const nowIso = makeIsoTimestamp();

    const optimisticUser: Message = {
      id: tempUserId,
      conversation_id: activeConversation?.id || "pending",
      role: "user",
      content: text,
      created_at: nowIso,
    };
    const optimisticAi: Message = {
      id: tempAiId,
      conversation_id: activeConversation?.id || "pending",
      role: "assistant",
      content: "",
      model_used: selectedModel,
      agent_used: selectedAgent,
      metadata: {},
      created_at: nowIso,
    };

    onMessagesChange((prev) => [...prev, optimisticUser, optimisticAi]);

    const controller = new AbortController();
    abortRef.current = controller;
    let resolvedConvId = activeConversation?.id || "";
    let finalAssistantText = "";

    try {
      await streamChatRequest(
        {
          conversation_id: activeConversation?.id || null,
          message: text,
          model_id: selectedModel,
          agent_mode: selectedAgent,
          use_rag: useRag,
          use_web_search: useWeb,
          document_ids: attachedDocs.map((d) => d.id),
          image_artifact_ids: attachedImages.map((img) => img.id),
          language,
        },
        {
          onMeta: (data) => {
            if (typeof data.conversation_id === "string") {
              resolvedConvId = data.conversation_id;
            }
          },
          onStep: (step) => {
            setLiveSteps((prev) => [...prev, step]);
          },
          onToken: (tok) => {
            finalAssistantText += tok;
            onMessagesChange((prev) =>
              prev.map((m) => (m.id === tempAiId ? { ...m, content: m.content + tok } : m))
            );
          },
          onError: (detail) => {
            setErrorBanner(detail);
          },
          onDone: (data) => {
            onMessagesChange((prev) =>
              prev.map((m) =>
                m.id === tempAiId
                  ? {
                      ...m,
                      id: (data.message_id as string) || m.id,
                      tokens_used: (data.tokens_used as number) || 0,
                      metadata: {
                        citations: (data.citations as Citation[]) || [],
                        web_results: (data.web_results as WebResult[]) || [],
                        agent_steps: (data.agent_steps as AgentStep[]) || [],
                      },
                    }
                  : m
              )
            );
          },
        },
        controller.signal
      );

      setAttachedDocs([]);
      setAttachedImages([]);
      if (resolvedConvId) {
        await onConversationCreatedOrUpdated(resolvedConvId);
      }
      if (autoVoice && finalAssistantText) {
        void speakText(finalAssistantText);
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setErrorBanner(err instanceof Error ? err.message : "Streaming interrupted");
      }
    } finally {
      setStreaming(false);
      setLiveSteps([]);
      abortRef.current = null;
    }
  };

  const handleExport = async (fmt: "pdf" | "docx" | "txt") => {
    if (!activeConversation) return;
    setExportOpen(false);
    try {
      await downloadProtectedFile(
        `/api/conversations/${activeConversation.id}/export?format=${fmt}`,
        `${activeConversation.title.slice(0, 40) || "nexa_chat"}.${fmt}`
      );
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Export failed");
    }
  };

  const enabledModels = models.filter((m) => m.enabled);

  return (
    <div className="flex h-full flex-col bg-white text-slate-900 dark:bg-slate-900 dark:text-slate-100">
      {/* Header Bar */}
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-3 py-2.5 sm:px-5 dark:border-slate-800">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onOpenMobileSidebar}
            className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 md:hidden dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <Menu className="h-5 w-5" />
          </button>

          <select
            value={selectedModel}
            onChange={(e) => onChangeModel(e.target.value)}
            className="max-w-[190px] sm:max-w-xs rounded-xl border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-800 focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
          >
            {enabledModels.map((m) => (
              <option key={m.id} value={m.id}>
                {m.configured ? "● " : "○ "}
                {m.name}
              </option>
            ))}
          </select>

          <select
            value={selectedAgent}
            onChange={(e) => onChangeAgent(e.target.value as AgentMode)}
            className="rounded-xl border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-indigo-700 focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-indigo-300"
          >
            {AGENT_OPTIONS.map((a) => (
              <option key={a.id} value={a.id}>
                {a.label}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setAutoVoice(!autoVoice)}
            title={t(language, "autoVoice")}
            className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${
              autoVoice
                ? "bg-indigo-600 text-white"
                : "border border-slate-200 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            }`}
          >
            {autoVoice ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
            <span className="hidden sm:inline">{t(language, "autoVoice")}</span>
          </button>

          {activeConversation && (
            <div className="relative">
              <button
                type="button"
                onClick={() => setExportOpen(!exportOpen)}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                <Download className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Export</span>
                <ChevronDown className="h-3 w-3" />
              </button>
              {exportOpen && (
                <div className="absolute right-0 z-20 mt-1 w-36 rounded-xl border border-slate-200 bg-white p-1 shadow-lg dark:border-slate-700 dark:bg-slate-900">
                  {(["pdf", "docx", "txt"] as const).map((fmt) => (
                    <button
                      key={fmt}
                      type="button"
                      onClick={() => handleExport(fmt)}
                      className="flex w-full items-center gap-2 rounded-lg px-3 py-1.5 text-left text-xs uppercase hover:bg-slate-100 dark:hover:bg-slate-800"
                    >
                      <FileText className="h-3.5 w-3.5 text-indigo-500" />
                      Download .{fmt}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </header>

      {errorBanner && (
        <div className="mx-4 mt-2 flex items-center justify-between rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2 text-xs text-rose-600 dark:text-rose-300">
          <span>{errorBanner}</span>
          <button type="button" onClick={() => setErrorBanner(null)}>
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* Message Feed */}
      <div className="flex-1 overflow-y-auto px-3 py-5 sm:px-6">
        <div className="mx-auto max-w-3xl space-y-5">
          {messages.length === 0 ? (
            <div className="py-10 text-center">
              <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-600 to-violet-600 text-white shadow-lg shadow-indigo-500/25">
                <Sparkles className="h-7 w-7" />
              </div>
              <h2 className="text-xl font-bold sm:text-2xl">{t(language, "welcomeTitle")}</h2>
              <p className="mx-auto mt-2 max-w-xl text-xs text-slate-500 sm:text-sm dark:text-slate-400">
                {t(language, "welcomeSub")}
              </p>

              <div className="mt-8 grid gap-3 text-left sm:grid-cols-2">
                {[
                  {
                    title: "Daily Work & Writing",
                    prompt: "Write a polite, concise email to a client confirming tomorrow's 11 AM meeting.",
                    agent: "assistant" as AgentMode,
                  },
                  {
                    title: "Hindi & English Help",
                    prompt: "Explain SIP mutual fund investing in simple Hindi with a quick monthly example.",
                    agent: "assistant" as AgentMode,
                  },
                  {
                    title: "Write & Run Python",
                    prompt: "Write a Python function to compute compound growth and test it with sample values.",
                    agent: "coder" as AgentMode,
                  },
                  {
                    title: "Research with Citations",
                    prompt: "Search latest AI news and summarize the top 3 breakthroughs with source links.",
                    agent: "research" as AgentMode,
                  },
                ].map((card) => (
                  <button
                    key={card.title}
                    type="button"
                    onClick={() => {
                      onChangeAgent(card.agent);
                      if (card.agent === "research") setUseWeb(true);
                      void sendPrompt(card.prompt);
                    }}
                    className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 transition hover:border-indigo-500/60 hover:bg-indigo-50/40 dark:border-slate-800 dark:bg-slate-950/60 dark:hover:bg-indigo-950/30"
                  >
                    <div className="text-xs font-semibold text-indigo-600 dark:text-indigo-400">{card.title}</div>
                    <div className="mt-1 line-clamp-2 text-xs text-slate-600 dark:text-slate-400">{card.prompt}</div>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => {
              const isUser = msg.role === "user";
              return (
                <div key={msg.id} className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}>
                  {!isUser && (
                    <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-violet-600 text-white">
                      <Bot className="h-4 w-4" />
                    </div>
                  )}

                  <div
                    className={`max-w-[88%] rounded-2xl px-4 py-3 sm:max-w-[82%] ${
                      isUser
                        ? "bg-indigo-600 text-white shadow-sm"
                        : "border border-slate-200 bg-slate-50/80 text-slate-900 dark:border-slate-800 dark:bg-slate-950/70 dark:text-slate-100"
                    }`}
                  >
                    {!isUser && msg.metadata?.agent_steps && msg.metadata.agent_steps.length > 0 && (
                      <details className="mb-2.5 rounded-xl border border-slate-200 bg-white/70 px-3 py-1.5 text-[11px] dark:border-slate-800 dark:bg-slate-900/70">
                        <summary className="cursor-pointer font-medium text-indigo-600 dark:text-indigo-400">
                          Agent Workflow ({msg.metadata.agent_steps.length} steps)
                        </summary>
                        <ul className="mt-1.5 space-y-1 text-slate-600 dark:text-slate-400">
                          {msg.metadata.agent_steps.map((s, idx) => (
                            <li key={idx}>
                              <strong>{s.agent}:</strong> {s.detail}
                            </li>
                          ))}
                        </ul>
                      </details>
                    )}

                    {isUser ? (
                      <div className="whitespace-pre-wrap text-sm">{msg.content}</div>
                    ) : msg.content ? (
                      <MarkdownRenderer content={msg.content} />
                    ) : (
                      <span className="animate-pulse text-xs text-slate-400">Thinking...</span>
                    )}

                    {!isUser && msg.metadata?.citations && msg.metadata.citations.length > 0 && (
                      <div className="mt-3 flex flex-wrap gap-1.5 border-t border-slate-200/80 pt-2 dark:border-slate-800">
                        {msg.metadata.citations.map((c, idx) => (
                          <span
                            key={idx}
                            className="inline-flex items-center gap-1 rounded-md bg-indigo-500/10 px-2 py-0.5 text-[11px] font-medium text-indigo-700 dark:text-indigo-300"
                          >
                            <FileText className="h-3 w-3" />
                            {c.filename} ({c.section})
                          </span>
                        ))}
                      </div>
                    )}

                    {!isUser && msg.metadata?.web_results && msg.metadata.web_results.length > 0 && (
                      <div className="mt-2.5 flex flex-wrap gap-1.5">
                        {msg.metadata.web_results.slice(0, 4).map((w, idx) => (
                          <a
                            key={idx}
                            href={w.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex max-w-[230px] items-center gap-1 truncate rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-700 hover:border-indigo-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
                          >
                            <Globe className="h-3 w-3 shrink-0 text-emerald-500" />
                            <span className="truncate">{w.title}</span>
                          </a>
                        ))}
                      </div>
                    )}

                    {!isUser && msg.content && (
                      <div className="mt-2 flex items-center gap-2 text-[11px] text-slate-400">
                        <button
                          type="button"
                          onClick={() => navigator.clipboard.writeText(msg.content)}
                          className="inline-flex items-center gap-1 hover:text-slate-600 dark:hover:text-slate-200"
                        >
                          <Copy className="h-3 w-3" /> Copy
                        </button>
                        <button
                          type="button"
                          onClick={() => void speakText(msg.content)}
                          className="inline-flex items-center gap-1 hover:text-slate-600 dark:hover:text-slate-200"
                        >
                          <Volume2 className="h-3 w-3" /> Listen
                        </button>
                        {msg.model_used && <span className="ml-auto font-mono text-[10px]">{msg.model_used}</span>}
                      </div>
                    )}
                  </div>
                </div>
              );
            })
          )}

          {streaming && liveSteps.length > 0 && (
            <div className="mx-auto max-w-xl rounded-xl border border-indigo-500/30 bg-indigo-500/5 px-3.5 py-2 text-xs text-indigo-600 dark:text-indigo-300">
              {liveSteps[liveSteps.length - 1].agent}: {liveSteps[liveSteps.length - 1].detail}
            </div>
          )}
          <div ref={scrollEndRef} />
        </div>
      </div>

      {/* Composer */}
      <div className="border-t border-slate-200 bg-white px-3 py-3 sm:px-6 dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto max-w-3xl">
          {(attachedDocs.length > 0 || attachedImages.length > 0) && (
            <div className="mb-2 flex flex-wrap gap-1.5">
              {attachedDocs.map((d) => (
                <span
                  key={d.id}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-500/15 px-2.5 py-1 text-xs text-indigo-700 dark:text-indigo-300"
                >
                  <FileText className="h-3.5 w-3.5" />
                  {d.filename}
                  <button
                    type="button"
                    onClick={() => setAttachedDocs((prev) => prev.filter((x) => x.id !== d.id))}
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))}
              {attachedImages.map((img) => (
                <span
                  key={img.id}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500/15 px-2.5 py-1 text-xs text-emerald-700 dark:text-emerald-300"
                >
                  <ImageIcon className="h-3.5 w-3.5" />
                  {img.title}
                  <button
                    type="button"
                    onClick={() => setAttachedImages((prev) => prev.filter((x) => x.id !== img.id))}
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))}
            </div>
          )}

          <div className="rounded-2xl border border-slate-300 bg-slate-50 p-2 shadow-xs focus-within:border-indigo-500 dark:border-slate-700 dark:bg-slate-950">
            <textarea
              rows={2}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void sendPrompt();
                }
              }}
              placeholder={uploading ? "Uploading attachment..." : t(language, "askAnything")}
              className="w-full resize-none bg-transparent px-2 py-1 text-sm text-slate-900 placeholder-slate-400 focus:outline-none dark:text-slate-100"
            />

            <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 px-1">
              <div className="flex flex-wrap items-center gap-1.5">
                <input
                  ref={docInputRef}
                  type="file"
                  accept=".pdf,.docx,.txt,.md,.csv,.xlsx,.xls,.json"
                  className="hidden"
                  onChange={handleUploadDoc}
                />
                <input
                  ref={imgInputRef}
                  type="file"
                  accept=".png,.jpg,.jpeg,.webp,.gif"
                  className="hidden"
                  onChange={handleUploadImage}
                />

                <button
                  type="button"
                  disabled={uploading}
                  onClick={() => docInputRef.current?.click()}
                  title="Attach PDF, DOCX, TXT, CSV, or Excel"
                  className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs text-slate-600 hover:bg-slate-200/70 dark:text-slate-300 dark:hover:bg-slate-800"
                >
                  <Paperclip className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">File</span>
                </button>

                <button
                  type="button"
                  disabled={uploading}
                  onClick={() => imgInputRef.current?.click()}
                  title="Attach Image for Vision Q&A"
                  className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs text-slate-600 hover:bg-slate-200/70 dark:text-slate-300 dark:hover:bg-slate-800"
                >
                  <ImageIcon className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Image</span>
                </button>

                <button
                  type="button"
                  onClick={() => setUseRag(!useRag)}
                  className={`rounded-lg px-2 py-1 text-xs font-medium transition ${
                    useRag
                      ? "bg-indigo-600/15 text-indigo-700 dark:text-indigo-300"
                      : "text-slate-500 hover:bg-slate-200/70 dark:hover:bg-slate-800"
                  }`}
                >
                  {t(language, "ragEnabled")}
                </button>

                <button
                  type="button"
                  onClick={() => setUseWeb(!useWeb)}
                  className={`inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium transition ${
                    useWeb
                      ? "bg-emerald-600/15 text-emerald-700 dark:text-emerald-300"
                      : "text-slate-500 hover:bg-slate-200/70 dark:hover:bg-slate-800"
                  }`}
                >
                  <Globe className="h-3 w-3" />
                  {t(language, "webSearch")}
                </button>
              </div>

              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={toggleVoiceInput}
                  title="Voice Input"
                  className={`rounded-xl p-2 transition ${
                    listening
                      ? "animate-pulse bg-rose-600 text-white"
                      : "text-slate-500 hover:bg-slate-200/70 dark:text-slate-300 dark:hover:bg-slate-800"
                  }`}
                >
                  {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                </button>

                {streaming ? (
                  <button
                    type="button"
                    onClick={() => abortRef.current?.abort()}
                    className="inline-flex items-center gap-1 rounded-xl bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-500"
                  >
                    <Square className="h-3.5 w-3.5" />
                    {t(language, "stop")}
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => void sendPrompt()}
                    disabled={!input.trim() || uploading}
                    className="inline-flex items-center gap-1 rounded-xl bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-500 disabled:opacity-50"
                  >
                    <Send className="h-3.5 w-3.5" />
                    {t(language, "send")}
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
