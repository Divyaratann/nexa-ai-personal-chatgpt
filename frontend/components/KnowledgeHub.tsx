"use client";

import React, { useEffect, useState } from "react";
import { FileText, Search, Trash2, Upload } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { DocumentItem } from "@/lib/types";

interface RagHit {
  chunk_id: string;
  document_id: string;
  filename: string;
  page_or_section: string;
  content: string;
  score: number;
}

export default function KnowledgeHub() {
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [uploading, setUploading] = useState(false);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<RagHit[]>([]);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadDocs = async () => {
    try {
      const list = await apiFetch<DocumentItem[]>("/api/documents");
      setDocs(list);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load documents");
    }
  };

  useEffect(() => {
    let active = true;
    apiFetch<DocumentItem[]>("/api/documents")
      .then((list) => {
        if (active) setDocs(list);
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : "Failed to load documents");
      });
    return () => {
      active = false;
    };
  }, []);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      await apiFetch("/api/documents/upload", { method: "POST", body: fd });
      await loadDocs();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleDelete = async (id: string) => {
    await apiFetch(`/api/documents/${id}`, { method: "DELETE" });
    setDocs((prev) => prev.filter((d) => d.id !== id));
  };

  const handleRagSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setSearching(true);
    try {
      const res = await apiFetch<{ results: RagHit[] }>("/api/documents/query", {
        method: "POST",
        body: JSON.stringify({ query, top_k: 6 }),
      });
      setHits(res.results);
    } finally {
      setSearching(false);
    }
  };

  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-4 pb-[max(1.5rem,env(safe-area-inset-bottom))] sm:p-6">
      <div className="mx-auto max-w-5xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold">Knowledge Base & RAG System</h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Upload PDF, DOCX, TXT, CSV, or Excel files. All uploads are automatically chunked and indexed for citation-backed chat answers.
            </p>
          </div>
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow hover:bg-indigo-500">
            <Upload className="h-4 w-4" />
            {uploading ? "Indexing..." : "Upload Document"}
            <input
              type="file"
              accept=".pdf,.docx,.txt,.md,.csv,.xlsx,.xls,.json"
              onChange={handleUpload}
              className="hidden"
            />
          </label>
        </div>

        {error && (
          <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-500">{error}</div>
        )}

        <form onSubmit={handleRagSearch} className="flex gap-2">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Test hybrid semantic + keyword retrieval across your documents..."
            className="flex-1 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm dark:border-slate-800 dark:bg-slate-950"
          />
          <button
            type="submit"
            disabled={searching}
            className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white dark:bg-indigo-600"
          >
            <Search className="h-4 w-4" />
            {searching ? "Retrieving..." : "Query RAG"}
          </button>
        </form>

        {hits.length > 0 && (
          <div className="space-y-2.5 rounded-2xl border border-indigo-500/30 bg-indigo-500/5 p-4">
            <h2 className="text-xs font-bold uppercase tracking-wider text-indigo-600 dark:text-indigo-400">
              Top Retrieved Chunks
            </h2>
            {hits.map((h) => (
              <div
                key={h.chunk_id}
                className="rounded-xl border border-slate-200 bg-white p-3 text-xs dark:border-slate-800 dark:bg-slate-900"
              >
                <div className="mb-1 flex items-center justify-between font-semibold">
                  <span>
                    {h.filename} · <span className="text-indigo-500">{h.page_or_section}</span>
                  </span>
                  <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-[11px] text-emerald-600 dark:text-emerald-400">
                    score {h.score.toFixed(3)}
                  </span>
                </div>
                <p className="whitespace-pre-wrap text-slate-600 dark:text-slate-300">{h.content}</p>
              </div>
            ))}
          </div>
        )}

        <div className="grid gap-3 sm:grid-cols-2">
          {docs.map((doc) => (
            <div
              key={doc.id}
              className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-950"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <FileText className="h-5 w-5 text-indigo-500" />
                    <div>
                      <div className="text-sm font-semibold">{doc.filename}</div>
                      <div className="text-[11px] uppercase text-slate-400">
                        {doc.file_type} · {doc.chunk_count} chunks · {doc.page_count} sections · {(doc.file_size / 1024).toFixed(1)} KB
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleDelete(doc.id)}
                    className="rounded-lg p-1.5 text-rose-500 hover:bg-rose-500/10"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
                <p className="mt-3 line-clamp-3 rounded-lg bg-slate-50 p-2.5 text-xs text-slate-600 dark:bg-slate-900 dark:text-slate-400">
                  {doc.preview_text}
                </p>
              </div>
            </div>
          ))}
          {docs.length === 0 && (
            <div className="col-span-full rounded-2xl border border-dashed border-slate-300 py-12 text-center text-sm text-slate-400 dark:border-slate-700">
              No documents indexed yet. Upload a PDF, Word doc, CSV, or Excel sheet to start chatting with your data.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
