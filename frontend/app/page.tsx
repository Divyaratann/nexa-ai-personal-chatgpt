"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Menu } from "lucide-react";
import AdminPanelView from "@/components/AdminPanelView";
import AuthScreen from "@/components/AuthScreen";
import ChatWorkspace from "@/components/ChatWorkspace";
import DashboardView from "@/components/DashboardView";
import KnowledgeHub from "@/components/KnowledgeHub";
import MemoryAndProfileView from "@/components/MemoryAndProfileView";
import SandboxAndToolsView from "@/components/SandboxAndToolsView";
import { DeveloperApiView, SmartSearchView } from "@/components/SearchAndDevView";
import Sidebar from "@/components/Sidebar";
import StudiosView from "@/components/StudiosView";
import { apiFetch, getStoredToken, setStoredToken } from "@/lib/api";
import { AgentMode, Conversation, Message, ModelInfo, User, WorkspaceTab } from "@/lib/types";

export default function HomePage() {
  const [booting, setBooting] = useState(true);
  const [user, setUser] = useState<User | null>(null);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConv, setActiveConv] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [activeTab, setActiveTab] = useState<WorkspaceTab>("chat");
  const [selectedModel, setSelectedModel] = useState("nexa-demo-pro");
  const [selectedAgent, setSelectedAgent] = useState<AgentMode>("assistant");
  const [language, setLanguage] = useState("en");
  const [mobileOpen, setMobileOpen] = useState(false);

  const loadWorkspaceData = useCallback(async () => {
    const [modelsRes, convsRes] = await Promise.all([
      apiFetch<{ models: ModelInfo[] }>("/api/models"),
      apiFetch<Conversation[]>("/api/conversations"),
    ]);
    setModels(modelsRes.models);
    setConversations(convsRes);
  }, []);

  useEffect(() => {
    let active = true;
    const boot = async () => {
      const token = getStoredToken();
      if (!token) {
        if (active) setBooting(false);
        return;
      }
      try {
        const u = await apiFetch<User>("/api/auth/me");
        if (!active) return;
        setUser(u);
        setSelectedModel(u.default_model || "nexa-demo-pro");
        setLanguage(u.preferred_language || "en");
        await loadWorkspaceData();
      } catch {
        setStoredToken(null);
        if (active) setUser(null);
      } finally {
        if (active) setBooting(false);
      }
    };
    void boot();
    return () => {
      active = false;
    };
  }, [loadWorkspaceData]);

  const handleAuthenticated = async (u: User) => {
    setUser(u);
    setSelectedModel(u.default_model || "nexa-demo-pro");
    setLanguage(u.preferred_language || "en");
    await loadWorkspaceData();
  };

  const openConversation = async (convId: string) => {
    const data = await apiFetch<{ conversation: Conversation; messages: Message[] }>(`/api/conversations/${convId}`);
    setActiveConv(data.conversation);
    setMessages(data.messages);
    setSelectedModel(data.conversation.model_id || user?.default_model || "nexa-demo-pro");
    setSelectedAgent(data.conversation.agent_mode || "assistant");
    setActiveTab("chat");
  };

  const handleNewChat = () => {
    setActiveConv(null);
    setMessages([]);
    setActiveTab("chat");
  };

  const handleRenameConv = async (id: string, title: string) => {
    const updated = await apiFetch<Conversation>(`/api/conversations/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ title }),
    });
    setConversations((prev) => prev.map((c) => (c.id === id ? updated : c)));
    if (activeConv?.id === id) setActiveConv(updated);
  };

  const handlePinConv = async (conv: Conversation) => {
    const updated = await apiFetch<Conversation>(`/api/conversations/${conv.id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_pinned: !conv.is_pinned }),
    });
    await loadWorkspaceData();
    if (activeConv?.id === conv.id) setActiveConv(updated);
  };

  const handleDeleteConv = async (id: string) => {
    await apiFetch(`/api/conversations/${id}`, { method: "DELETE" });
    setConversations((prev) => prev.filter((c) => c.id !== id));
    if (activeConv?.id === id) {
      setActiveConv(null);
      setMessages([]);
    }
  };

  const handleLogout = async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      // ignore
    }
    setStoredToken(null);
    setUser(null);
    setConversations([]);
    setMessages([]);
    setActiveConv(null);
  };

  if (booting) {
    return (
      <div className="flex h-dvh w-full items-center justify-center bg-slate-50 text-sm text-slate-500">
        Loading NEXA AI...
      </div>
    );
  }

  if (!user) {
    return <AuthScreen onAuthenticated={(u) => void handleAuthenticated(u)} />;
  }

  return (
    <div className="flex h-dvh w-full max-w-full overflow-hidden bg-white text-slate-900">
      <Sidebar
        user={user}
        conversations={conversations}
        activeConversationId={activeConv?.id ?? null}
        activeTab={activeTab}
        language={language}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
        onSelectTab={setActiveTab}
        onNewChat={handleNewChat}
        onSelectConversation={(c) => void openConversation(c.id)}
        onRenameConversation={(id, title) => void handleRenameConv(id, title)}
        onTogglePinConversation={(c) => void handlePinConv(c)}
        onDeleteConversation={(id) => void handleDeleteConv(id)}
        onChangeLanguage={setLanguage}
        onLogout={() => void handleLogout()}
      />

      <main className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
        {activeTab !== "chat" && (
          <div className="flex shrink-0 items-center gap-2 border-b border-slate-200 px-3 pt-[max(0.5rem,env(safe-area-inset-top))] pb-2 md:hidden">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="text-xs font-bold uppercase tracking-wider text-indigo-500">NEXA AI</span>
          </div>
        )}

        {activeTab === "chat" && (
          <ChatWorkspace
            activeConversation={activeConv}
            messages={messages}
            models={models}
            selectedModel={selectedModel}
            selectedAgent={selectedAgent}
            language={language}
            onChangeModel={setSelectedModel}
            onChangeAgent={setSelectedAgent}
            onOpenMobileSidebar={() => setMobileOpen(true)}
            onMessagesChange={setMessages}
            onConversationCreatedOrUpdated={async (convId) => {
              const convsRes = await apiFetch<Conversation[]>("/api/conversations");
              setConversations(convsRes);
              const found = convsRes.find((c) => c.id === convId);
              if (found) setActiveConv(found);
            }}
          />
        )}

        {activeTab === "dashboard" && (
          <DashboardView
            models={models}
            onSelectConversationId={(id) => void openConversation(id)}
          />
        )}

        {activeTab === "knowledge" && <KnowledgeHub />}

        {activeTab === "studios" && <StudiosView models={models} defaultModel={selectedModel} />}

        {activeTab === "sandbox" && <SandboxAndToolsView defaultModel={selectedModel} language={language} />}

        {activeTab === "search" && <SmartSearchView onJumpToChat={(id) => void openConversation(id)} />}

        {activeTab === "memory" && (
          <MemoryAndProfileView
            user={user}
            models={models}
            onUserUpdated={(updated) => {
              setUser(updated);
              setLanguage(updated.preferred_language);
              setSelectedModel(updated.default_model);
            }}
          />
        )}

        {activeTab === "developer" && <DeveloperApiView />}

        {activeTab === "admin" && user.role === "admin" && (
          <AdminPanelView onModelsRefresh={loadWorkspaceData} />
        )}
      </main>
    </div>
  );
}
