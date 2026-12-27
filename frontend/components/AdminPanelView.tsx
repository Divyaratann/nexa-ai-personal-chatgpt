"use client";

import React, { useEffect, useState } from "react";
import { Save, Shield, Users } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface AdminOverview {
  total_users: number;
  active_users: number;
  total_conversations: number;
  total_messages: number;
  total_documents: number;
  total_artifacts: number;
  total_tokens: number;
}

interface AdminUser {
  id: string;
  email: string;
  username: string;
  role: "user" | "admin";
  is_active: boolean;
  conversations: number;
  documents: number;
}

interface AdminSettings {
  allow_registration: boolean;
  rate_limit_per_minute: number;
  max_upload_mb: number;
  sandbox_enabled: boolean;
  web_search_enabled: boolean;
  default_model: string;
  ollama_base_url: string;
  api_keys: Record<string, { configured: boolean; masked: string }>;
}

interface UsageLogItem {
  id: string;
  user_email: string;
  endpoint: string;
  model_id: string;
  total_tokens: number;
  status_code: number;
  created_at: string;
}

export default function AdminPanelView({ onModelsRefresh }: { onModelsRefresh: () => Promise<void> }) {
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [settings, setSettings] = useState<AdminSettings | null>(null);
  const [logs, setLogs] = useState<UsageLogItem[]>([]);

  const [openaiKey, setOpenaiKey] = useState("");
  const [geminiKey, setGeminiKey] = useState("");
  const [claudeKey, setClaudeKey] = useState("");
  const [tavilyKey, setTavilyKey] = useState("");
  const [saved, setSaved] = useState(false);

  const loadAll = async () => {
    const [ov, us, st, lg] = await Promise.all([
      apiFetch<AdminOverview>("/api/admin/overview"),
      apiFetch<AdminUser[]>("/api/admin/users"),
      apiFetch<AdminSettings>("/api/admin/settings"),
      apiFetch<UsageLogItem[]>("/api/admin/logs"),
    ]);
    setOverview(ov);
    setUsers(us);
    setSettings(st);
    setLogs(lg);
  };

  useEffect(() => {
    let active = true;
    Promise.all([
      apiFetch<AdminOverview>("/api/admin/overview"),
      apiFetch<AdminUser[]>("/api/admin/users"),
      apiFetch<AdminSettings>("/api/admin/settings"),
      apiFetch<UsageLogItem[]>("/api/admin/logs"),
    ])
      .then(([ov, us, st, lg]) => {
        if (!active) return;
        setOverview(ov);
        setUsers(us);
        setSettings(st);
        setLogs(lg);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const toggleUserActive = async (u: AdminUser) => {
    await apiFetch(`/api/admin/users/${u.id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_active: !u.is_active }),
    });
    await loadAll();
  };

  const toggleUserRole = async (u: AdminUser) => {
    await apiFetch(`/api/admin/users/${u.id}`, {
      method: "PATCH",
      body: JSON.stringify({ role: u.role === "admin" ? "user" : "admin" }),
    });
    await loadAll();
  };

  const saveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    const payload: Record<string, unknown> = {
      allow_registration: settings.allow_registration,
      rate_limit_per_minute: settings.rate_limit_per_minute,
      max_upload_mb: settings.max_upload_mb,
      sandbox_enabled: settings.sandbox_enabled,
      web_search_enabled: settings.web_search_enabled,
      ollama_base_url: settings.ollama_base_url,
    };
    if (openaiKey.trim()) payload.openai_api_key = openaiKey.trim();
    if (geminiKey.trim()) payload.gemini_api_key = geminiKey.trim();
    if (claudeKey.trim()) payload.anthropic_api_key = claudeKey.trim();
    if (tavilyKey.trim()) payload.tavily_api_key = tavilyKey.trim();

    const updated = await apiFetch<AdminSettings>("/api/admin/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
    setSettings(updated);
    setOpenaiKey("");
    setGeminiKey("");
    setClaudeKey("");
    setTavilyKey("");
    setSaved(true);
    await onModelsRefresh();
    setTimeout(() => setSaved(false), 2500);
  };

  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-4 pb-[max(1.5rem,env(safe-area-inset-bottom))] sm:p-6">
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex items-center gap-2.5">
          <Shield className="h-6 w-6 text-indigo-500" />
          <div>
            <h1 className="text-xl font-bold">NEXA AI Admin Panel</h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Manage users, encrypted AI provider keys, security rate limits, sandbox toggles, and audit logs.
            </p>
          </div>
        </div>

        {overview && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6">
            {[
              ["Users", `${overview.active_users}/${overview.total_users}`],
              ["Chats", overview.total_conversations],
              ["Messages", overview.total_messages],
              ["Documents", overview.total_documents],
              ["Artifacts", overview.total_artifacts],
              ["Tokens", overview.total_tokens],
            ].map(([label, val]) => (
              <div
                key={String(label)}
                className="rounded-xl border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-950"
              >
                <div className="text-[11px] text-slate-400">{label}</div>
                <div className="mt-1 text-xl font-bold">{val}</div>
              </div>
            ))}
          </div>
        )}

        {settings && (
          <form
            onSubmit={saveSettings}
            className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4 dark:border-slate-800 dark:bg-slate-950"
          >
            <h2 className="text-sm font-semibold">Provider API Keys & System Controls</h2>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium">
                  OpenAI API Key ({settings.api_keys.openai?.configured ? settings.api_keys.openai.masked : "not set"})
                </label>
                <input
                  type="password"
                  value={openaiKey}
                  onChange={(e) => setOpenaiKey(e.target.value)}
                  placeholder="sk-..."
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">
                  Gemini API Key ({settings.api_keys.gemini?.configured ? settings.api_keys.gemini.masked : "not set"})
                </label>
                <input
                  type="password"
                  value={geminiKey}
                  onChange={(e) => setGeminiKey(e.target.value)}
                  placeholder="AIza..."
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">
                  Anthropic Claude Key ({settings.api_keys.anthropic?.configured ? settings.api_keys.anthropic.masked : "not set"})
                </label>
                <input
                  type="password"
                  value={claudeKey}
                  onChange={(e) => setClaudeKey(e.target.value)}
                  placeholder="sk-ant-..."
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Ollama Base URL</label>
                <input
                  value={settings.ollama_base_url}
                  onChange={(e) => setSettings({ ...settings, ollama_base_url: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Rate Limit (Requests / Min)</label>
                <input
                  type="number"
                  value={settings.rate_limit_per_minute}
                  onChange={(e) => setSettings({ ...settings, rate_limit_per_minute: Number(e.target.value) })}
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">
                  Tavily Search Key ({settings.api_keys.tavily?.configured ? settings.api_keys.tavily.masked : "optional — DuckDuckGo free"})
                </label>
                <input
                  type="password"
                  value={tavilyKey}
                  onChange={(e) => setTavilyKey(e.target.value)}
                  placeholder="tvly-..."
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900"
                />
              </div>
            </div>

            <div className="flex flex-wrap gap-5 pt-1 text-xs">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={settings.allow_registration}
                  onChange={(e) => setSettings({ ...settings, allow_registration: e.target.checked })}
                />
                Allow New Registrations
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={settings.sandbox_enabled}
                  onChange={(e) => setSettings({ ...settings, sandbox_enabled: e.target.checked })}
                />
                Enable Python Sandbox
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={settings.web_search_enabled}
                  onChange={(e) => setSettings({ ...settings, web_search_enabled: e.target.checked })}
                />
                Enable Web Search
              </label>
            </div>

            <div className="flex items-center gap-3">
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
              >
                <Save className="h-3.5 w-3.5" /> Save Settings
              </button>
              {saved && <span className="text-xs font-medium text-emerald-500">Settings updated!</span>}
            </div>
          </form>
        )}

        {/* User Management */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-950">
          <div className="mb-3 flex items-center gap-2 text-sm font-semibold">
            <Users className="h-4 w-4 text-indigo-500" /> User Management
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-400 dark:border-slate-800">
                <tr>
                  <th className="py-2 pr-4">User</th>
                  <th className="py-2 pr-4">Role</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Chats / Docs</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="py-2.5 pr-4">
                      <div className="font-semibold">{u.username}</div>
                      <div className="text-[11px] text-slate-400">{u.email}</div>
                    </td>
                    <td className="py-2.5 pr-4 uppercase">{u.role}</td>
                    <td className="py-2.5 pr-4">
                      <span className={u.is_active ? "text-emerald-500" : "text-rose-500"}>
                        {u.is_active ? "Active" : "Suspended"}
                      </span>
                    </td>
                    <td className="py-2.5 pr-4">
                      {u.conversations} / {u.documents}
                    </td>
                    <td className="py-2.5 space-x-2">
                      <button
                        type="button"
                        onClick={() => void toggleUserRole(u)}
                        className="rounded-lg border border-slate-200 px-2 py-1 text-[11px] dark:border-slate-700"
                      >
                        Toggle Role
                      </button>
                      <button
                        type="button"
                        onClick={() => void toggleUserActive(u)}
                        className="rounded-lg border border-slate-200 px-2 py-1 text-[11px] dark:border-slate-700"
                      >
                        {u.is_active ? "Suspend" : "Activate"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Usage Audit Logs */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-950">
          <h2 className="mb-3 text-sm font-semibold">Recent Usage & Audit Logs</h2>
          <div className="max-h-64 overflow-auto text-xs">
            <table className="w-full text-left">
              <thead className="border-b border-slate-200 text-slate-400 dark:border-slate-800">
                <tr>
                  <th className="py-1.5 pr-3">User</th>
                  <th className="py-1.5 pr-3">Endpoint</th>
                  <th className="py-1.5 pr-3">Model</th>
                  <th className="py-1.5 pr-3">Tokens</th>
                  <th className="py-1.5">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {logs.slice(0, 30).map((l) => (
                  <tr key={l.id}>
                    <td className="py-1.5 pr-3">{l.user_email}</td>
                    <td className="py-1.5 pr-3 font-mono">{l.endpoint}</td>
                    <td className="py-1.5 pr-3">{l.model_id}</td>
                    <td className="py-1.5 pr-3">{l.total_tokens}</td>
                    <td className="py-1.5">{l.status_code}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
