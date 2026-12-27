"use client";

import React, { useEffect, useState } from "react";
import { Brain, Plus, Save, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { LANGUAGES } from "@/lib/i18n";
import { MemoryItem, ModelInfo, User } from "@/lib/types";

export default function MemoryAndProfileView({
  user,
  models,
  onUserUpdated,
}: {
  user: User;
  models: ModelInfo[];
  onUserUpdated: (u: User) => void;
}) {
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [newContent, setNewContent] = useState("");
  const [newCategory, setNewCategory] = useState("preference");

  const [username, setUsername] = useState(user.username);
  const [personality, setPersonality] = useState(user.ai_personality);
  const [style, setStyle] = useState(user.response_style);
  const [defaultModel, setDefaultModel] = useState(user.default_model);
  const [language, setLanguage] = useState(user.preferred_language);
  const [instructions, setInstructions] = useState(user.custom_instructions);
  const [savedNotice, setSavedNotice] = useState(false);

  useEffect(() => {
    let active = true;
    apiFetch<MemoryItem[]>("/api/memories")
      .then((list) => {
        if (active) setMemories(list);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const handleAddMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newContent.trim()) return;
    const item = await apiFetch<MemoryItem>("/api/memories", {
      method: "POST",
      body: JSON.stringify({ category: newCategory, content: newContent }),
    });
    setMemories((prev) => [item, ...prev]);
    setNewContent("");
  };

  const handleDeleteMemory = async (id: string) => {
    await apiFetch(`/api/memories/${id}`, { method: "DELETE" });
    setMemories((prev) => prev.filter((m) => m.id !== id));
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    const updated = await apiFetch<User>("/api/auth/profile", {
      method: "PUT",
      body: JSON.stringify({
        username,
        ai_personality: personality,
        response_style: style,
        default_model: defaultModel,
        preferred_language: language,
        custom_instructions: instructions,
      }),
    });
    onUserUpdated(updated);
    setSavedNotice(true);
    setTimeout(() => setSavedNotice(false), 2500);
  };

  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-4 pb-[max(1.5rem,env(safe-area-inset-bottom))] sm:p-6">
      <div className="mx-auto max-w-5xl space-y-6">
        <div>
          <h1 className="text-xl font-bold">Long-Term Memory & AI Personalization</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Configure how NEXA AI behaves across conversations and manage persistent facts remembered about you.
          </p>
        </div>

        <form
          onSubmit={handleSaveProfile}
          className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4 dark:border-slate-800 dark:bg-slate-950"
        >
          <h2 className="text-sm font-semibold">Personalization & Custom Instructions</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium">Display Name</label>
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">AI Personality</label>
              <select
                value={personality}
                onChange={(e) => setPersonality(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900"
              >
                <option value="balanced">Balanced</option>
                <option value="concise">Concise & Direct</option>
                <option value="tutor">Socratic Tutor</option>
                <option value="engineer">Principal Engineer</option>
                <option value="creative">Creative Writer</option>
                <option value="analyst">Executive Analyst</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Response Style</label>
              <select
                value={style}
                onChange={(e) => setStyle(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900"
              >
                <option value="detailed">Detailed</option>
                <option value="concise">Concise</option>
                <option value="step-by-step">Step-by-Step</option>
                <option value="bullets">Bullet Lists</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Default Model</label>
              <select
                value={defaultModel}
                onChange={(e) => setDefaultModel(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900"
              >
                {models.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Default Language</label>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900"
              >
                {LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium">Custom System Instructions</label>
            <textarea
              rows={3}
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
              placeholder="Example: Always write TypeScript examples with strict types. Prefer concise architectural trade-offs."
              className="w-full rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-800 dark:bg-slate-900"
            />
          </div>

          <div className="flex items-center gap-3">
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
            >
              <Save className="h-3.5 w-3.5" />
              Save Personalization
            </button>
            {savedNotice && <span className="text-xs font-medium text-emerald-500">Saved!</span>}
          </div>
        </form>

        {/* Long-Term Memories */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4 dark:border-slate-800 dark:bg-slate-950">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Brain className="h-4 w-4 text-violet-500" />
            Long-Term Memory Vault ({memories.length})
          </div>

          <form onSubmit={handleAddMemory} className="flex flex-wrap gap-2">
            <select
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value)}
              className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900"
            >
              <option value="preference">Preference</option>
              <option value="identity">Identity</option>
              <option value="project">Project</option>
              <option value="fact">Fact</option>
            </select>
            <input
              value={newContent}
              onChange={(e) => setNewContent(e.target.value)}
              placeholder="Add a memory (e.g., I prefer Python FastAPI and Hindi explanations)..."
              className="min-w-0 w-full sm:flex-1 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-base sm:text-xs"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1 rounded-xl bg-violet-600 px-3.5 py-2 text-xs font-semibold text-white"
            >
              <Plus className="h-3.5 w-3.5" /> Add Memory
            </button>
          </form>

          <div className="space-y-2">
            {memories.map((m) => (
              <div
                key={m.id}
                className="flex items-center justify-between rounded-xl border border-slate-100 bg-slate-50 px-3.5 py-2.5 text-xs dark:border-slate-800 dark:bg-slate-900"
              >
                <div>
                  <span className="mr-2 rounded bg-violet-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase text-violet-600 dark:text-violet-300">
                    {m.category}
                  </span>
                  <span>{m.content}</span>
                </div>
                <button
                  type="button"
                  onClick={() => void handleDeleteMemory(m.id)}
                  className="rounded p-1 text-rose-500 hover:bg-rose-500/10"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
            {memories.length === 0 && (
              <div className="py-4 text-center text-xs text-slate-400">
                No saved memories yet. Say &quot;Remember that...&quot; in chat or add one above.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
