import { useState, type FormEvent } from "react";
import type { HealthResponse, UserResponse } from "../types/api";

interface UserBarProps {
  users: UserResponse[];
  activeUserId: string;
  selectedModel: string;
  health: HealthResponse | null;
  onSelectUser: (userId: string) => void;
  onCreateUser: (userId: string, displayName?: string) => Promise<void>;
  onSelectModel: (model: string) => void;
  onToggleSidebar: () => void;
  onToggleInspector: () => void;
}

const MODEL_OPTIONS = [
  { value: "", label: "Server default" },
  { value: "qwen2.5:1.5b", label: "qwen2.5:1.5b" },
  { value: "qwen2.5:3b", label: "qwen2.5:3b" },
];

export function UserBar({
  users,
  activeUserId,
  selectedModel,
  health,
  onSelectUser,
  onCreateUser,
  onSelectModel,
  onToggleSidebar,
  onToggleInspector,
}: UserBarProps) {
  const [creating, setCreating] = useState(false);
  const [newUserId, setNewUserId] = useState("");
  const [newDisplayName, setNewDisplayName] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    const trimmed = newUserId.trim();
    if (!trimmed || submitting) return;
    setSubmitting(true);
    try {
      await onCreateUser(trimmed, newDisplayName.trim() || undefined);
      setNewUserId("");
      setNewDisplayName("");
      setCreating(false);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <header className="topbar">
      <div className="topbar-left">
        <button
          type="button"
          className="btn-icon mobile-only"
          onClick={onToggleSidebar}
          aria-label="Toggle conversations"
        >
          Chats
        </button>
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            A
          </span>
          <div>
            <div className="brand-title">AURA</div>
            <div className="brand-subtitle">Adaptive User-aware Reasoning Assistant</div>
          </div>
        </div>
      </div>

      <div className="topbar-controls">
        <label className="control-group">
          <span className="control-label">User</span>
          <select
            value={activeUserId}
            onChange={(e) => onSelectUser(e.target.value)}
            aria-label="Select active user"
          >
            {users.length === 0 && <option value={activeUserId}>{activeUserId}</option>}
            {users.map((u) => (
              <option key={u.user_id} value={u.user_id}>
                {u.display_name ? `${u.display_name} (${u.user_id})` : u.user_id}
              </option>
            ))}
          </select>
        </label>

        <button
          type="button"
          className="btn-secondary"
          onClick={() => setCreating((prev) => !prev)}
        >
          {creating ? "Cancel" : "+ User"}
        </button>

        <label className="control-group">
          <span className="control-label">Model</span>
          <select
            value={selectedModel}
            onChange={(e) => onSelectModel(e.target.value)}
            aria-label="Select Ollama model"
          >
            {MODEL_OPTIONS.map((opt) => (
              <option key={opt.value || "default"} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </label>

        <div className="health-pill" title={health ? `Ollama: ${health.ollama_host}` : "Checking API"}>
          <span
            className={`status-dot ${
              health === null ? "dot-idle" : health.database_ok ? "dot-ok" : "dot-warn"
            }`}
          />
          <span>
            {health === null
              ? "API..."
              : health.database_ok
                ? "API + DB OK"
                : "DB Offline"}
          </span>
        </div>

        <button
          type="button"
          className="btn-icon mobile-only"
          onClick={onToggleInspector}
          aria-label="Toggle memory and trace panel"
        >
          Memory
        </button>
      </div>

      {creating && (
        <form className="new-user-popover" onSubmit={handleCreate}>
          <input
            type="text"
            placeholder="User ID (e.g. alice)"
            value={newUserId}
            onChange={(e) => setNewUserId(e.target.value)}
            required
          />
          <input
            type="text"
            placeholder="Display name (optional)"
            value={newDisplayName}
            onChange={(e) => setNewDisplayName(e.target.value)}
          />
          <button type="submit" className="btn-primary" disabled={submitting || !newUserId.trim()}>
            {submitting ? "Saving..." : "Save"}
          </button>
        </form>
      )}
    </header>
  );
}
