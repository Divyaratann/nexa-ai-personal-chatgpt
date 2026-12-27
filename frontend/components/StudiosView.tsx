"use client";

import React, { useEffect, useState } from "react";
import { Download, Eye, FileSpreadsheet, FileText, Image as ImageIcon, Presentation, Sparkles } from "lucide-react";
import MarkdownRenderer from "@/components/MarkdownRenderer";
import { apiFetch, downloadProtectedFile, fetchProtectedBlobUrl } from "@/lib/api";
import { ArtifactItem, ModelInfo } from "@/lib/types";

function ProtectedImage({ downloadUrl, alt }: { downloadUrl: string; alt: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    fetchProtectedBlobUrl(downloadUrl)
      .then((u) => {
        objectUrl = u;
        if (active) setSrc(u);
      })
      .catch(() => {});
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [downloadUrl]);

  if (!src) return <div className="h-48 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />;
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={src} alt={alt} className="h-48 w-full rounded-xl object-cover" />;
}

export default function StudiosView({ models, defaultModel }: { models: ModelInfo[]; defaultModel: string }) {
  const [tab, setTab] = useState<"image" | "vision" | "document">("image");
  const [imgPrompt, setImgPrompt] = useState("");
  const [imgStyle, setImgStyle] = useState("digital-art");
  const [imgHistory, setImgHistory] = useState<ArtifactItem[]>([]);
  const [docHistory, setDocHistory] = useState<ArtifactItem[]>([]);
  const [docType, setDocType] = useState<"pdf" | "docx" | "pptx" | "xlsx">("pdf");
  const [docTitle, setDocTitle] = useState("");
  const [docPrompt, setDocPrompt] = useState("");
  const [visionFile, setVisionFile] = useState<File | null>(null);
  const [visionQuestion, setVisionQuestion] = useState("Describe this image and extract key details.");
  const [visionModel, setVisionModel] = useState(defaultModel);
  const [visionAnswer, setVisionAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      apiFetch<ArtifactItem[]>("/api/images/history"),
      apiFetch<ArtifactItem[]>("/api/documents/generated"),
    ])
      .then(([imgs, docs]) => {
        if (!active) return;
        setImgHistory(imgs);
        setDocHistory(docs);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const handleGenerateImage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!imgPrompt.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const art = await apiFetch<ArtifactItem>("/api/images/generate", {
        method: "POST",
        body: JSON.stringify({ prompt: imgPrompt, style: imgStyle }),
      });
      setImgHistory((prev) => [art, ...prev]);
      setImgPrompt("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Image generation failed");
    } finally {
      setBusy(false);
    }
  };

  const handleUnderstandImage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!visionFile) return;
    setBusy(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", visionFile);
      fd.append("question", visionQuestion);
      fd.append("model_id", visionModel);
      const res = await apiFetch<{ answer: string; artifact: ArtifactItem }>("/api/images/understand", {
        method: "POST",
        body: fd,
      });
      setVisionAnswer(res.answer);
      setImgHistory((prev) => [res.artifact, ...prev]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Vision analysis failed");
    } finally {
      setBusy(false);
    }
  };

  const handleGenerateDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!docTitle.trim() || !docPrompt.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const art = await apiFetch<ArtifactItem>("/api/documents/generate", {
        method: "POST",
        body: JSON.stringify({
          doc_type: docType,
          title: docTitle,
          prompt: docPrompt,
          model_id: defaultModel,
        }),
      });
      setDocHistory((prev) => [art, ...prev]);
      setDocTitle("");
      setDocPrompt("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Document generation failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-4 pb-[max(1.5rem,env(safe-area-inset-bottom))] sm:p-6">
      <div className="mx-auto max-w-5xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold">Image & Document Studios</h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Generate images, inspect visual uploads with Vision AI, and export real PDF, Word, PowerPoint, and Excel files.
            </p>
          </div>
          <div className="flex rounded-xl border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-slate-950">
            {[
              { id: "image" as const, label: "Image Gen" },
              { id: "vision" as const, label: "Vision Q&A" },
              { id: "document" as const, label: "Doc Studio" },
            ].map((tItem) => (
              <button
                key={tItem.id}
                type="button"
                onClick={() => setTab(tItem.id)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  tab === tItem.id ? "bg-indigo-600 text-white" : "text-slate-600 dark:text-slate-400"
                }`}
              >
                {tItem.label}
              </button>
            ))}
          </div>
        </div>

        {error && <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-500">{error}</div>}

        {tab === "image" && (
          <div className="space-y-6">
            <form
              onSubmit={handleGenerateImage}
              className="rounded-2xl border border-slate-200 bg-white p-4 space-y-3 dark:border-slate-800 dark:bg-slate-950"
            >
              <div className="flex flex-wrap gap-3">
                <input
                  value={imgPrompt}
                  onChange={(e) => setImgPrompt(e.target.value)}
                  placeholder="Describe the image to generate (e.g., Futuristic neural network glass architecture at sunset)..."
                  className="min-w-0 w-full sm:flex-1 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-base sm:text-sm"
                />
                <select
                  value={imgStyle}
                  onChange={(e) => setImgStyle(e.target.value)}
                  className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900"
                >
                  <option value="digital-art">Digital Art</option>
                  <option value="photorealistic">Photorealistic</option>
                  <option value="cyberpunk">Cyberpunk</option>
                  <option value="minimal-vector">Minimal Vector</option>
                  <option value="watercolor">Watercolor</option>
                </select>
                <button
                  type="submit"
                  disabled={busy}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
                >
                  <Sparkles className="h-4 w-4" />
                  {busy ? "Generating..." : "Generate Image"}
                </button>
              </div>
            </form>

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {imgHistory.map((img) => (
                <div
                  key={img.id}
                  className="rounded-2xl border border-slate-200 bg-white p-3 space-y-2 dark:border-slate-800 dark:bg-slate-950"
                >
                  <ProtectedImage downloadUrl={img.download_url} alt={img.title} />
                  <div className="flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <div className="truncate text-xs font-semibold">{img.title}</div>
                      <div className="text-[10px] text-slate-400">
                        {String(img.metadata?.provider || img.artifact_type)}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => void downloadProtectedFile(img.download_url, `${img.id}.png`)}
                      className="rounded-lg bg-slate-100 p-1.5 text-slate-700 hover:bg-indigo-600 hover:text-white dark:bg-slate-800 dark:text-slate-200"
                    >
                      <Download className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {tab === "vision" && (
          <div className="space-y-4">
            <form
              onSubmit={handleUnderstandImage}
              className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4 dark:border-slate-800 dark:bg-slate-950"
            >
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1.5 block text-xs font-semibold">Upload Image</label>
                  <input
                    type="file"
                    accept=".png,.jpg,.jpeg,.webp,.gif"
                    onChange={(e) => setVisionFile(e.target.files?.[0] || null)}
                    className="w-full rounded-xl border border-slate-200 p-2 text-xs dark:border-slate-800"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-xs font-semibold">Vision Model</label>
                  <select
                    value={visionModel}
                    onChange={(e) => setVisionModel(e.target.value)}
                    className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900"
                  >
                    {models
                      .filter((m) => m.supports_vision && m.enabled)
                      .map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.name}
                        </option>
                      ))}
                  </select>
                </div>
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-semibold">Question about image</label>
                <input
                  value={visionQuestion}
                  onChange={(e) => setVisionQuestion(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm dark:border-slate-800 dark:bg-slate-900"
                />
              </div>
              <button
                type="submit"
                disabled={busy || !visionFile}
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
              >
                <Eye className="h-4 w-4" />
                {busy ? "Analyzing..." : "Analyze Image"}
              </button>
            </form>

            {visionAnswer && (
              <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-950">
                <MarkdownRenderer content={visionAnswer} />
              </div>
            )}
          </div>
        )}

        {tab === "document" && (
          <div className="space-y-6">
            <form
              onSubmit={handleGenerateDoc}
              className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4 dark:border-slate-800 dark:bg-slate-950"
            >
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold">Document Title</label>
                  <input
                    required
                    value={docTitle}
                    onChange={(e) => setDocTitle(e.target.value)}
                    placeholder="2027 Enterprise AI Strategy"
                    className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm dark:border-slate-800 dark:bg-slate-900"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold">Format</label>
                  <select
                    value={docType}
                    onChange={(e) => setDocType(e.target.value as "pdf" | "docx" | "pptx" | "xlsx")}
                    className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm dark:border-slate-800 dark:bg-slate-900"
                  >
                    <option value="pdf">PDF Report (.pdf)</option>
                    <option value="docx">Word Document (.docx)</option>
                    <option value="pptx">PowerPoint Deck (.pptx)</option>
                    <option value="xlsx">Excel Workbook (.xlsx)</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold">Prompt / Outline</label>
                <textarea
                  required
                  rows={4}
                  value={docPrompt}
                  onChange={(e) => setDocPrompt(e.target.value)}
                  placeholder="Include executive summary, architecture milestones, budget table, and key risks..."
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm dark:border-slate-800 dark:bg-slate-900"
                />
              </div>
              <button
                type="submit"
                disabled={busy}
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
              >
                <FileText className="h-4 w-4" />
                {busy ? "Generating File..." : `Generate .${docType.toUpperCase()}`}
              </button>
            </form>

            <div className="space-y-2">
              {docHistory.map((doc) => (
                <div
                  key={doc.id}
                  className="flex items-center justify-between rounded-xl border border-slate-200 bg-white px-4 py-3 dark:border-slate-800 dark:bg-slate-950"
                >
                  <div className="flex items-center gap-3">
                    {doc.artifact_type === "xlsx" ? (
                      <FileSpreadsheet className="h-5 w-5 text-emerald-500" />
                    ) : doc.artifact_type === "pptx" ? (
                      <Presentation className="h-5 w-5 text-amber-500" />
                    ) : (
                      <ImageIcon className="hidden" />
                    )}
                    {doc.artifact_type !== "xlsx" && doc.artifact_type !== "pptx" && (
                      <FileText className="h-5 w-5 text-indigo-500" />
                    )}
                    <div>
                      <div className="text-sm font-semibold">{doc.title}</div>
                      <div className="text-[11px] uppercase text-slate-400">{doc.artifact_type}</div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => void downloadProtectedFile(doc.download_url, `${doc.title}.${doc.artifact_type}`)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600/10 px-3 py-1.5 text-xs font-semibold text-indigo-600 hover:bg-indigo-600 hover:text-white dark:text-indigo-300"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
