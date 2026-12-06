import type { ConversationResponse } from "../types/api";

interface ConversationSidebarProps {
  conversations: ConversationResponse[];
  activeConversationId: string | null;
  loading: boolean;
  openMobile: boolean;
  onSelectConversation: (conversationId: string) => void;
  onNewConversation: () => void;
  onCloseMobile: () => void;
}

function formatTimestamp(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return "";
  return parsed.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function ConversationSidebar({
  conversations,
  activeConversationId,
  loading,
  openMobile,
  onSelectConversation,
  onNewConversation,
  onCloseMobile,
}: ConversationSidebarProps) {
  return (
    <aside className={`sidebar ${openMobile ? "panel-open" : ""}`} aria-label="Conversation history">
      <div className="panel-header">
        <h2>Conversations</h2>
        <div className="panel-header-actions">
          <button type="button" className="btn-primary btn-sm" onClick={onNewConversation}>
            + New Chat
          </button>
          <button
            type="button"
            className="btn-icon mobile-only"
            onClick={onCloseMobile}
            aria-label="Close conversations"
          >
            ✕
          </button>
        </div>
      </div>

      <div className="sidebar-list">
        {loading && <div className="muted-note">Loading conversations...</div>}
        {!loading && conversations.length === 0 && (
          <div className="muted-note">
            No conversations yet. Send a message to start a new thread.
          </div>
        )}
        {conversations.map((conv) => {
          const active = conv.id === activeConversationId;
          return (
            <button
              key={conv.id}
              type="button"
              className={`conv-item ${active ? "conv-item-active" : ""}`}
              onClick={() => {
                onSelectConversation(conv.id);
                onCloseMobile();
              }}
            >
              <span className="conv-title">{conv.title || "New conversation"}</span>
              <span className="conv-time">{formatTimestamp(conv.updated_at)}</span>
            </button>
          );
        })}
      </div>
    </aside>
  );
}
