"use client";

import React, { useState } from "react";
import {
  Brain,
  Check,
  Code2,
  FileText,
  Globe,
  KeyRound,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  Palette,
  Pencil,
  Pin,
  Plus,
  Search,
  Shield,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { LANGUAGES, t } from "@/lib/i18n";
import { Conversation, User, WorkspaceTab } from "@/lib/types";

interface SidebarProps {
  user: User;
  conversations: Conversation[];
  activeConversationId: string | null;
  activeTab: WorkspaceTab;
  language: string;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  onSelectTab: (tab: WorkspaceTab) => void;
  onNewChat: () => void;
  onSelectConversation: (conv: Conversation) => void;
  onRenameConversation: (id: string, title: string) => void;
  onTogglePinConversation: (conv: Conversation) => void;
  onDeleteConversation: (id: string) => void;
  onChangeLanguage: (lang: string) => void;
  onLogout: () => void;
}

export default function Sidebar({
  user,
  conversations,
  activeConversationId,
  activeTab,
  language,
  mobileOpen,
  onCloseMobile,
  onSelectTab,
  onNewChat,
  onSelectConversation,
  onRenameConversation,
  onTogglePinConversation,
  onDeleteConversation,
  onChangeLanguage,
  onLogout,
}: SidebarProps) {
  const [filterText, setFilterText] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");

  const filteredConvs = conversations.filter((c) =>
    c.title.toLowerCase().includes(filterText.trim().toLowerCase())
  );

  const navItems: { id: WorkspaceTab; label: string; icon: React.ReactNode; adminOnly?: boolean }[] = [
    { id: "chat", label: t(language, "chatWorkspace"), icon: <MessageSquare className="h-4 w-4" /> },
    { id: "dashboard", label: t(language, "dashboard"), icon: <LayoutDashboard className="h-4 w-4" /> },
    { id: "knowledge", label: t(language, "knowledge"), icon: <FileText className="h-4 w-4" /> },
    { id: "studios", label: t(language, "studios"), icon: <Palette className="h-4 w-4" /> },
    { id: "sandbox", label: t(language, "sandbox"), icon: <Code2 className="h-4 w-4" /> },
    { id: "search", label: t(language, "search"), icon: <Search className="h-4 w-4" /> },
    { id: "memory", label: t(language, "memory"), icon: <Brain className="h-4 w-4" /> },
    { id: "developer", label: t(language, "developer"), icon: <KeyRound className="h-4 w-4" /> },
    { id: "admin", label: t(language, "admin"), icon: <Shield className="h-4 w-4" />, adminOnly: true },
  ];

  const handleSaveRename = (id: string) => {
    if (editTitle.trim()) {
      onRenameConversation(id, editTitle.trim());
    }
    setEditingId(null);
  };

  const sidebarBody = (
    <aside className="flex h-dvh w-72 max-w-[85vw] flex-col border-r border-slate-200 bg-slate-50 pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)] text-slate-800">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3.5 dark:border-slate-800">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-600 to-violet-600 text-white shadow">
            <Sparkles className="h-4 w-4" />
          </div>
          <div>
            <div className="text-sm font-bold leading-none">NEXA AI</div>
            <div className="text-[10px] text-slate-500 dark:text-slate-400">Personal ChatGPT</div>
          </div>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-200/70 md:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="p-3">
        <button
          type="button"
          onClick={() => {
            onNewChat();
            onCloseMobile();
          }}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-3 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-500"
        >
          <Plus className="h-4 w-4" />
          {t(language, "newChat")}
        </button>
      </div>

      <nav className="space-y-0.5 px-2.5 pb-2">
        {navItems
          .filter((item) => !item.adminOnly || user.role === "admin")
          .map((item) => {
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onSelectTab(item.id);
                  onCloseMobile();
                }}
                className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${
                  active
                    ? "bg-indigo-600/15 text-indigo-600 dark:bg-indigo-500/20 dark:text-indigo-300"
                    : "text-slate-600 hover:bg-slate-200/60 dark:text-slate-400 dark:hover:bg-slate-800/70 dark:hover:text-slate-200"
                }`}
              >
                {item.icon}
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
      </nav>

      <div className="border-t border-slate-200 px-3 pt-2.5 dark:border-slate-800">
        <div className="relative mb-2">
          <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
          <input
            type="text"
            value={filterText}
            onChange={(e) => setFilterText(e.target.value)}
            placeholder={t(language, "searchChats")}
            className="w-full rounded-lg border border-slate-200 bg-white py-1.5 pl-8 pr-2.5 text-xs text-slate-800 placeholder-slate-400 focus:border-indigo-500 focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200"
          />
        </div>
      </div>

      <div className="min-h-0 flex-1 space-y-1 overflow-y-auto px-2.5 pb-3">
        {filteredConvs.length === 0 ? (
          <div className="px-2 py-4 text-center text-[11px] text-slate-400">No conversations yet.</div>
        ) : (
          filteredConvs.map((c) => {
            const isSelected = activeTab === "chat" && activeConversationId === c.id;
            return (
              <div
                key={c.id}
                className={`group flex items-center gap-1 rounded-lg px-2 py-1.5 text-xs transition ${
                  isSelected
                    ? "bg-slate-200/90 font-medium text-slate-900 dark:bg-slate-800 dark:text-white"
                    : "text-slate-600 hover:bg-slate-200/50 dark:text-slate-400 dark:hover:bg-slate-900"
                }`}
              >
                {editingId === c.id ? (
                  <div className="flex flex-1 items-center gap-1">
                    <input
                      autoFocus
                      value={editTitle}
                      onChange={(e) => setEditTitle(e.target.value)}
                      onKeyDown={(e) => e.key === "Enter" && handleSaveRename(c.id)}
                      className="w-full rounded border border-indigo-500 bg-white px-1.5 py-0.5 text-xs dark:bg-slate-900"
                    />
                    <button type="button" onClick={() => handleSaveRename(c.id)} className="text-emerald-500">
                      <Check className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ) : (
                  <>
                    <button
                      type="button"
                      onClick={() => {
                        onSelectConversation(c);
                        onCloseMobile();
                      }}
                      className="flex flex-1 items-center gap-1.5 truncate text-left"
                    >
                      {c.is_pinned && <Pin className="h-3 w-3 shrink-0 text-amber-500" />}
                      <span className="truncate">{c.title}</span>
                    </button>
                    <div className="hidden shrink-0 items-center gap-0.5 group-hover:flex">
                      <button
                        type="button"
                        title="Pin"
                        onClick={() => onTogglePinConversation(c)}
                        className="rounded p-1 hover:bg-slate-300/60 dark:hover:bg-slate-700"
                      >
                        <Pin className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        title="Rename"
                        onClick={() => {
                          setEditingId(c.id);
                          setEditTitle(c.title);
                        }}
                        className="rounded p-1 hover:bg-slate-300/60 dark:hover:bg-slate-700"
                      >
                        <Pencil className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        title="Delete"
                        onClick={() => onDeleteConversation(c.id)}
                        className="rounded p-1 text-rose-500 hover:bg-rose-500/15"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </>
                )}
              </div>
            );
          })
        )}
      </div>

      <div className="border-t border-slate-200 p-3 space-y-2.5 dark:border-slate-800">
        <div className="flex items-center gap-2">
          <Globe className="h-3.5 w-3.5 text-slate-400" />
          <select
            value={language}
            onChange={(e) => onChangeLanguage(e.target.value)}
            className="flex-1 rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs text-slate-700 focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200"
          >
            {LANGUAGES.map((l) => (
              <option key={l.code} value={l.code}>
                {l.label}
              </option>
            ))}
          </select>
        </div>
        <div className="flex items-center justify-between">
          <div className="min-w-0">
            <div className="truncate text-xs font-semibold">{user.username}</div>
            <div className="truncate text-[10px] text-slate-500">
              {user.email} · <span className="uppercase text-indigo-500">{user.role}</span>
            </div>
          </div>
          <button
            type="button"
            onClick={onLogout}
            title={t(language, "logout")}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-rose-500/10 hover:text-rose-500"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </aside>
  );

  return (
    <>
      <div className="hidden h-full md:block">{sidebarBody}</div>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div className="fixed inset-0 bg-black/50 backdrop-blur-xs" onClick={onCloseMobile} />
          <div className="relative z-10 h-full">{sidebarBody}</div>
        </div>
      )}
    </>
  );
}
