"use client";

import React, { useEffect, useState } from "react";
import { Copy, FileText, KeyRound, MessageSquare, Plus, Search, Trash2 } from "lucide-react";
import { API_BASE, apiFetch } from "@/lib/api";
import { ApiKeyItem } from "@/lib/types";

interface SmartSearchResult {
  chats: { type: string; conversation_id: string; title: string; snippet: string }[];
  documents: { document_id: string; filename: string; page_or_section: string; content: string; score: number }[];
}

export function SmartSearchView({ onJumpToChat }: { onJumpToChat: (conversationId: string) => void }) {
  const [query, setQuery] = useState("");
  const [scope, setScope] = useState<"all" | "chats" | "documents">("all");
  const [result, setResult] = useState<SmartSearchResult | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    try {
      const res = await apiFetch<SmartSearchResult>(
        `/api/search/smart?q=${encodeURIComponent(query)}&scope=${scope}`
      );
      setResult(res);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-4 pb-[max(1.5rem,env(safe-area-inset-bottom))] sm:p-6">
      <div className="mx-auto max-w-4xl space-y-6">
        <div>
          <h1 className="text-xl font-bold">Smart Unified Search</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Search across all your past conversations, messages, and uploaded knowledge base documents at once.
          </p>
        </div>

        <form onSubmit={handleSearch} className="flex flex-wrap gap-2">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search chats and uploaded PDF/DOCX/CSV/Excel files..."
            className="min-w-0 w-full sm:flex-1 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-base sm:text-sm"
          />
          <select
            value={scope}
            onChange={(e) => setScope(e.target.value as "all" | "chats" | "documents")}
            className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-950"
          >
            <option value="all">Chats & Docs</option>
            <option value="chats">Chats Only</option>
            <option value="documents">Documents Only</option>
          </select>
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white"
          >
            <Search className="h-4 w-4" />
            {loading ? "Searching..." : "Search"}
          </button>
        </form>

        {result && (
          <div className="grid gap-5 md:grid-cols-2">
            <div className="space-y-2.5">
              <h2 className="text-xs font-bold uppercase text-slate-500">Chat Matches ({result.chats.length})</h2>
              {result.chats.map((c, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => onJumpToChat(c.conversation_id)}
                  className="w-full rounded-xl border border-slate-200 bg-white p-3 text-left transition hover:border-indigo-500 dark:border-slate-800 dark:bg-slate-950"
                >
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-indigo-600 dark:text-indigo-400">
                    <MessageSquare className="h-3.5 w-3.5" />
                    {c.title}
                  </div>
                  <p className="mt-1 line-clamp-2 text-xs text-slate-600 dark:text-slate-400">{c.snippet}</p>
                </button>
              ))}
              {result.chats.length === 0 && <p className="text-xs text-slate-400">No matching chats.</p>}
            </div>

            <div className="space-y-2.5">
              <h2 className="text-xs font-bold uppercase text-slate-500">Document Matches ({result.documents.length})</h2>
              {result.documents.map((d, idx) => (
                <div
                  key={idx}
                  className="rounded-xl border border-slate-200 bg-white p-3 text-xs dark:border-slate-800 dark:bg-slate-950"
                >
                  <div className="flex items-center justify-between font-semibold">
                    <span className="flex items-center gap-1.5 text-emerald-600 dark:text-emerald-400">
                      <FileText className="h-3.5 w-3.5" />
                      {d.filename} ({d.page_or_section})
                    </span>
                    <span className="text-[10px] text-slate-400">{d.score.toFixed(2)}</span>
                  </div>
                  <p className="mt-1 line-clamp-3 text-slate-600 dark:text-slate-400">{d.content}</p>
                </div>
              ))}
              {result.documents.length === 0 && <p className="text-xs text-slate-400">No matching documents.</p>}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export function DeveloperApiView() {
  const [keys, setKeys] = useState<ApiKeyItem[]>([]);
  const [keyName, setKeyName] = useState("");
  const [newlyCreatedKey, setNewlyCreatedKey] = useState<string | null>(null);

  const loadKeys = async () => {
    const list = await apiFetch<ApiKeyItem[]>("/api/keys");
    setKeys(list);
  };

  useEffect(() => {
    let active = true;
    apiFetch<ApiKeyItem[]>("/api/keys")
      .then((list) => {
        if (active) setKeys(list);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const createKey = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!keyName.trim()) return;
    const created = await apiFetch<ApiKeyItem & { raw_key: string }>("/api/keys", {
      method: "POST",
      body: JSON.stringify({ name: keyName, scopes: "chat,rag,models" }),
    });
    setNewlyCreatedKey(created.raw_key);
    setKeyName("");
    await loadKeys();
  };

  const revokeKey = async (id: string) => {
    await apiFetch(`/api/keys/${id}`, { method: "DELETE" });
    setKeys((prev) => prev.filter((k) => k.id !== id));
  };

  const curlSnippet = `curl -X POST "${API_BASE}/api/v1/chat/completions" \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: ${newlyCreatedKey || "nx_your_api_key"}" \\
  -d '{"model":"nexa-demo-pro","messages":[{"role":"user","content":"Summarize my uploaded docs"}],"use_rag":true}'`;

  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-4 pb-[max(1.5rem,env(safe-area-inset-bottom))] sm:p-6">
      <div className="mx-auto max-w-4xl space-y-6">
        <div>
          <h1 className="text-xl font-bold">External API Integration</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Generate scoped API keys (`nx_...`) to connect external apps, bots, or scripts to NEXA AI&apos;s `/api/v1/*` endpoints.
          </p>
        </div>

        <form onSubmit={createKey} className="flex gap-2">
          <input
            value={keyName}
            onChange={(e) => setKeyName(e.target.value)}
            placeholder="Key label (e.g., Production Mobile App)"
            className="flex-1 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm dark:border-slate-800 dark:bg-slate-950"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white"
          >
            <Plus className="h-4 w-4" /> Create API Key
          </button>
        </form>

        {newlyCreatedKey && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3.5 text-xs">
            <div className="font-semibold text-emerald-800">
              Copy your new API key now — it will not be shown again:
            </div>
            <div className="mt-1.5 flex items-center justify-between gap-2 rounded-lg border border-emerald-200 bg-white px-3 py-2 font-mono text-emerald-700">
              <span className="truncate">{newlyCreatedKey}</span>
              <button type="button" onClick={() => navigator.clipboard.writeText(newlyCreatedKey)}>
                <Copy className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}

        <div className="space-y-2">
          {keys.map((k) => (
            <div
              key={k.id}
              className="flex items-center justify-between rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs dark:border-slate-800 dark:bg-slate-950"
            >
              <div className="flex items-center gap-2.5">
                <KeyRound className="h-4 w-4 text-indigo-500" />
                <div>
                  <div className="font-semibold">{k.name}</div>
                  <div className="font-mono text-[11px] text-slate-400">
                    {k.key_prefix}... · scopes: {k.scopes}
                  </div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => void revokeKey(k.id)}
                className="rounded-lg p-1.5 text-rose-500 hover:bg-rose-500/10"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          ))}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 text-slate-800">
          <div className="mb-2 flex items-center justify-between text-xs font-semibold text-slate-600">
            <span>cURL Quickstart (/api/v1/chat/completions)</span>
            <button type="button" onClick={() => navigator.clipboard.writeText(curlSnippet)}>
              <Copy className="h-3.5 w-3.5" />
            </button>
          </div>
          <pre className="overflow-x-auto font-mono text-xs text-indigo-700">{curlSnippet}</pre>
        </div>
      </div>
    </div>
  );
}
