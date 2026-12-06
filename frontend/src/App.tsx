import { useCallback, useEffect, useState } from "react";
import { apiClient, AuraApiError } from "./api/client";
import { ChatPanel } from "./components/ChatPanel";
import { ConversationSidebar } from "./components/ConversationSidebar";
import { MemoryInspector } from "./components/MemoryInspector";
import { UserBar } from "./components/UserBar";
import type {
  ChatResponse,
  ConversationResponse,
  HealthResponse,
  MemoryInspectionResponse,
  MessageResponse,
  UserResponse,
} from "./types/api";

const DEFAULT_USER_ID = "demo_user";

function describeError(err: unknown): string {
  if (err instanceof AuraApiError) {
    return `${err.message} (${err.errorCode})`;
  }
  if (err instanceof Error) {
    return err.message;
  }
  return "An unexpected error occurred.";
}

export function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [users, setUsers] = useState<UserResponse[]>([]);
  const [activeUserId, setActiveUserId] = useState<string>(DEFAULT_USER_ID);
  const [selectedModel, setSelectedModel] = useState<string>("");

  const [conversations, setConversations] = useState<ConversationResponse[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageResponse[]>([]);

  const [memory, setMemory] = useState<MemoryInspectionResponse | null>(null);
  const [lastTurn, setLastTurn] = useState<ChatResponse | null>(null);
  const [includeInactive, setIncludeInactive] = useState(false);
  const [includeHistory, setIncludeHistory] = useState(false);

  const [loadingConversations, setLoadingConversations] = useState(false);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [loadingMemory, setLoadingMemory] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [inspectorOpen, setInspectorOpen] = useState(false);

  const refreshMemory = useCallback(
    async (userId: string, inactive: boolean, history: boolean) => {
      setLoadingMemory(true);
      try {
        const res = await apiClient.inspectMemory(userId, {
          includeInactive: inactive,
          includeHistory: history,
        });
        setMemory(res);
      } catch (err) {
        setError(describeError(err));
      } finally {
        setLoadingMemory(false);
      }
    },
    []
  );

  const refreshConversations = useCallback(async (userId: string) => {
    setLoadingConversations(true);
    try {
      const res = await apiClient.listConversations(userId);
      setConversations(res.conversations);
    } catch (err) {
      setError(describeError(err));
    } finally {
      setLoadingConversations(false);
    }
  }, []);

  const loadConversationDetail = useCallback(
    async (conversationId: string, userId: string) => {
      setLoadingMessages(true);
      try {
        const detail = await apiClient.getConversation(conversationId, userId);
        setActiveConversationId(detail.conversation.id);
        setMessages(detail.messages);
      } catch (err) {
        setError(describeError(err));
      } finally {
        setLoadingMessages(false);
      }
    },
    []
  );

  useEffect(() => {
    let active = true;
    async function bootstrap() {
      try {
        const [healthData, userList] = await Promise.all([
          apiClient.getHealth(),
          apiClient.listUsers(),
        ]);
        if (!active) return;
        setHealth(healthData);
        setUsers(userList.users);
        if (userList.users.length > 0) {
          setActiveUserId(userList.users[0].user_id);
        }
      } catch (err) {
        if (!active) return;
        setError(describeError(err));
      }
    }
    void bootstrap();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    setActiveConversationId(null);
    setMessages([]);
    setLastTurn(null);
    void refreshConversations(activeUserId);
  }, [activeUserId, refreshConversations]);

  useEffect(() => {
    void refreshMemory(activeUserId, includeInactive, includeHistory);
  }, [activeUserId, includeInactive, includeHistory, refreshMemory]);

  async function handleCreateUser(userId: string, displayName?: string) {
    setError(null);
    try {
      const created = await apiClient.upsertUser(userId, displayName);
      setUsers((prev) => {
        const filtered = prev.filter((u) => u.user_id !== created.user_id);
        return [created, ...filtered];
      });
      setActiveUserId(created.user_id);
    } catch (err) {
      setError(describeError(err));
      throw err;
    }
  }

  async function handleSendMessage(message: string) {
    setError(null);
    setSending(true);
    const optimisticId = -Date.now();
    const optimisticMsg: MessageResponse = {
      id: optimisticId,
      conversation_id: activeConversationId ?? "pending",
      role: "user",
      content: message,
      metadata: {},
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticMsg]);

    try {
      const reply = await apiClient.sendChat({
        user_id: activeUserId,
        message,
        conversation_id: activeConversationId,
        model: selectedModel || null,
      });
      setLastTurn(reply);
      setActiveConversationId(reply.conversation_id);
      await Promise.all([
        loadConversationDetail(reply.conversation_id, activeUserId),
        refreshConversations(activeUserId),
        refreshMemory(activeUserId, includeInactive, includeHistory),
        apiClient.listUsers().then((res) => setUsers(res.users)),
      ]);
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== optimisticId));
      setError(describeError(err));
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="app-shell">
      <UserBar
        users={users}
        activeUserId={activeUserId}
        selectedModel={selectedModel}
        health={health}
        onSelectUser={(uid) => {
          setError(null);
          setActiveUserId(uid);
        }}
        onCreateUser={handleCreateUser}
        onSelectModel={setSelectedModel}
        onToggleSidebar={() => setSidebarOpen((prev) => !prev)}
        onToggleInspector={() => setInspectorOpen((prev) => !prev)}
      />

      <div className="workspace-grid">
        <ConversationSidebar
          conversations={conversations}
          activeConversationId={activeConversationId}
          loading={loadingConversations}
          openMobile={sidebarOpen}
          onSelectConversation={(cid) => {
            setError(null);
            void loadConversationDetail(cid, activeUserId);
          }}
          onNewConversation={() => {
            setError(null);
            setActiveConversationId(null);
            setMessages([]);
            setLastTurn(null);
            setSidebarOpen(false);
          }}
          onCloseMobile={() => setSidebarOpen(false)}
        />

        <ChatPanel
          userId={activeUserId}
          conversationId={activeConversationId}
          messages={messages}
          loadingMessages={loadingMessages}
          sending={sending}
          error={error}
          onDismissError={() => setError(null)}
          onSendMessage={handleSendMessage}
        />

        <MemoryInspector
          memory={memory}
          lastTurn={lastTurn}
          loading={loadingMemory}
          includeInactive={includeInactive}
          includeHistory={includeHistory}
          openMobile={inspectorOpen}
          onToggleInactive={setIncludeInactive}
          onToggleHistory={setIncludeHistory}
          onRefresh={() => void refreshMemory(activeUserId, includeInactive, includeHistory)}
          onCloseMobile={() => setInspectorOpen(false)}
        />
      </div>
    </div>
  );
}

export default App;
