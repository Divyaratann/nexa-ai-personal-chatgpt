"use client";

import React, { useEffect, useState } from "react";
import { Activity, Brain, Cpu, FileText, MessageSquare, Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { DashboardStats, ModelInfo } from "@/lib/types";

export default function DashboardView({
  models,
  onSelectConversationId,
}: {
  models: ModelInfo[];
  onSelectConversationId: (id: string) => void;
}) {
  const [stats, setStats] = useState<DashboardStats | null>(null);

  useEffect(() => {
    apiFetch<DashboardStats>("/api/dashboard/stats")
      .then(setStats)
      .catch(() => {});
  }, []);

  const cards = [
    { label: "Conversations", value: stats?.counts.conversations ?? 0, icon: <MessageSquare className="h-4 w-4 text-indigo-500" /> },
    { label: "Messages", value: stats?.counts.messages ?? 0, icon: <Activity className="h-4 w-4 text-emerald-500" /> },
    { label: "RAG Documents", value: stats?.counts.documents ?? 0, icon: <FileText className="h-4 w-4 text-amber-500" /> },
    { label: "Long-Term Memories", value: stats?.counts.memories ?? 0, icon: <Brain className="h-4 w-4 text-violet-500" /> },
    { label: "Generated Assets", value: stats?.counts.artifacts ?? 0, icon: <Sparkles className="h-4 w-4 text-pink-500" /> },
    { label: "Estimated Tokens", value: stats?.counts.total_tokens ?? 0, icon: <Cpu className="h-4 w-4 text-cyan-500" /> },
  ];

  const maxModelToks = Math.max(1, ...(stats?.usage_by_model.map((m) => m.tokens) || [1]));

  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-4 pb-[max(1.5rem,env(safe-area-inset-bottom))] sm:p-6">
      <div className="mx-auto max-w-5xl space-y-6">
        <div>
          <h1 className="text-xl font-bold">NEXA AI Usage Dashboard</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Overview of your activity, token consumption, configured models, and recent workspaces.
          </p>
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {cards.map((c) => (
            <div
              key={c.label}
              className="rounded-2xl border border-slate-200 bg-white p-3.5 shadow-xs dark:border-slate-800 dark:bg-slate-950"
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] text-slate-500">{c.label}</span>
                {c.icon}
              </div>
              <div className="mt-2 text-2xl font-bold">{c.value.toLocaleString()}</div>
            </div>
          ))}
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-950">
            <h2 className="mb-3 text-sm font-semibold">Usage by Model</h2>
            {stats && stats.usage_by_model.length > 0 ? (
              <div className="space-y-2.5">
                {stats.usage_by_model.map((item) => (
                  <div key={item.model}>
                    <div className="mb-1 flex justify-between text-xs">
                      <span className="font-mono">{item.model}</span>
                      <span className="text-slate-400">{item.tokens.toLocaleString()} tok</span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                      <div
                        className="h-full rounded-full bg-indigo-600"
                        style={{ width: `${Math.max(6, (item.tokens / maxModelToks) * 100)}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="py-6 text-center text-xs text-slate-400">Start chatting to see model analytics.</div>
            )}
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-950">
            <h2 className="mb-3 text-sm font-semibold">Recent Activity</h2>
            <div className="space-y-2">
              {stats?.recent_conversations.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => onSelectConversationId(c.id)}
                  className="flex w-full items-center justify-between rounded-xl border border-slate-100 px-3 py-2 text-left text-xs hover:border-indigo-500/50 dark:border-slate-800"
                >
                  <span className="truncate font-medium">{c.title}</span>
                  <span className="ml-2 shrink-0 rounded bg-slate-100 px-2 py-0.5 text-[10px] text-slate-500 dark:bg-slate-800">
                    {c.agent_mode}
                  </span>
                </button>
              ))}
              {(!stats || stats.recent_conversations.length === 0) && (
                <div className="py-6 text-center text-xs text-slate-400">No recent conversations yet.</div>
              )}
            </div>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-950">
          <h2 className="mb-3 text-sm font-semibold">Model Availability Matrix</h2>
          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
            {models.map((m) => (
              <div
                key={m.id}
                className="rounded-xl border border-slate-200 p-3 text-xs dark:border-slate-800"
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{m.name}</span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                      m.configured
                        ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400"
                        : "bg-slate-200 text-slate-500 dark:bg-slate-800"
                    }`}
                  >
                    {m.configured ? "Ready" : "Needs Key"}
                  </span>
                </div>
                <div className="mt-1 text-[11px] text-slate-400">
                  Provider: {m.provider} · Vision: {m.supports_vision ? "Yes" : "No"}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
