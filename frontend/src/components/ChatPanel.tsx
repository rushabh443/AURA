import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import type { MessageResponse } from "../types/api";

interface ChatPanelProps {
  userId: string;
  conversationId: string | null;
  messages: MessageResponse[];
  loadingMessages: boolean;
  sending: boolean;
  error: string | null;
  onDismissError: () => void;
  onSendMessage: (message: string) => Promise<void>;
}

export function ChatPanel({
  userId,
  conversationId,
  messages,
  loadingMessages,
  sending,
  error,
  onDismissError,
  onSendMessage,
}: ChatPanelProps) {
  const [draft, setDraft] = useState("");
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, sending]);

  async function submitDraft() {
    const trimmed = draft.trim();
    if (!trimmed || sending) return;
    setDraft("");
    await onSendMessage(trimmed);
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    void submitDraft();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void submitDraft();
    }
  }

  return (
    <main className="chat-panel">
      <div className="chat-status-strip">
        <span>
          Active user: <strong>{userId}</strong>
        </span>
        <span>{conversationId ? `Thread: ${conversationId.slice(0, 12)}` : "New thread"}</span>
      </div>

      {error && (
        <div className="error-banner" role="alert">
          <span>{error}</span>
          <button type="button" className="btn-icon" onClick={onDismissError} aria-label="Dismiss error">
            ✕
          </button>
        </div>
      )}

      <div className="messages-scroll">
        {loadingMessages && <div className="muted-note">Loading messages...</div>}
        {!loadingMessages && messages.length === 0 && (
          <div className="empty-chat">
            <h3>Start a conversation with AURA</h3>
            <p>
              Try stating a preference (e.g. &ldquo;Keep answers concise&rdquo;), overriding it
              temporarily, asking a math question, or querying indexed documents.
            </p>
          </div>
        )}

        {messages.map((msg) => {
          const isUser = msg.role === "user";
          const tool = msg.metadata?.selected_tool;
          const model = msg.metadata?.model_used;
          const latency = msg.metadata?.latency_seconds;
          const memCount = Array.isArray(msg.metadata?.retrieved_memory)
            ? msg.metadata.retrieved_memory.length
            : 0;

          return (
            <article key={msg.id} className={`message-row ${isUser ? "row-user" : "row-assistant"}`}>
              <div className={`message-bubble ${isUser ? "bubble-user" : "bubble-assistant"}`}>
                <div className="message-role">{isUser ? userId : "AURA"}</div>
                <div className="message-content">{msg.content}</div>
                {!isUser && (tool || model || typeof latency === "number") && (
                  <div className="message-meta">
                    {tool && <span className="chip">tool: {tool}</span>}
                    {memCount > 0 && <span className="chip">memory: {memCount}</span>}
                    {model && <span className="chip">{model}</span>}
                    {typeof latency === "number" && (
                      <span className="chip">{latency.toFixed(2)}s</span>
                    )}
                  </div>
                )}
              </div>
            </article>
          );
        })}

        {sending && (
          <div className="message-row row-assistant">
            <div className="message-bubble bubble-assistant bubble-loading">
              <div className="message-role">AURA</div>
              <div className="typing-indicator">Extracting state, checking memory, and generating...</div>
            </div>
          </div>
        )}
        <div ref={endRef} />
      </div>

      <form className="composer" onSubmit={handleSubmit}>
        <textarea
          rows={2}
          placeholder="Message AURA (Enter to send, Shift+Enter for newline)..."
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={sending}
        />
        <button type="submit" className="btn-primary" disabled={sending || !draft.trim()}>
          {sending ? "Sending..." : "Send"}
        </button>
      </form>
    </main>
  );
}
