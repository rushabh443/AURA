import { useState } from "react";
import type { ChatResponse, MemoryInspectionResponse } from "../types/api";

interface MemoryInspectorProps {
  memory: MemoryInspectionResponse | null;
  lastTurn: ChatResponse | null;
  loading: boolean;
  includeInactive: boolean;
  includeHistory: boolean;
  openMobile: boolean;
  onToggleInactive: (next: boolean) => void;
  onToggleHistory: (next: boolean) => void;
  onRefresh: () => void;
  onCloseMobile: () => void;
}

type InspectorTab = "memory" | "trace" | "history";

export function MemoryInspector({
  memory,
  lastTurn,
  loading,
  includeInactive,
  includeHistory,
  openMobile,
  onToggleInactive,
  onToggleHistory,
  onRefresh,
  onCloseMobile,
}: MemoryInspectorProps) {
  const [tab, setTab] = useState<InspectorTab>("memory");

  return (
    <aside className={`inspector ${openMobile ? "panel-open" : ""}`} aria-label="Memory and execution trace">
      <div className="panel-header">
        <h2>Memory &amp; Trace</h2>
        <div className="panel-header-actions">
          <button type="button" className="btn-secondary btn-sm" onClick={onRefresh} disabled={loading}>
            {loading ? "..." : "Refresh"}
          </button>
          <button
            type="button"
            className="btn-icon mobile-only"
            onClick={onCloseMobile}
            aria-label="Close memory panel"
          >
            ✕
          </button>
        </div>
      </div>

      <div className="tab-strip" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "memory"}
          className={`tab-btn ${tab === "memory" ? "tab-active" : ""}`}
          onClick={() => setTab("memory")}
        >
          State ({memory?.effective_state.length ?? 0})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "trace"}
          className={`tab-btn ${tab === "trace" ? "tab-active" : ""}`}
          onClick={() => setTab("trace")}
        >
          Last Turn
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "history"}
          className={`tab-btn ${tab === "history" ? "tab-active" : ""}`}
          onClick={() => setTab("history")}
        >
          History
        </button>
      </div>

      <div className="inspector-body">
        {tab === "memory" && (
          <div className="stack">
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={includeInactive}
                onChange={(e) => onToggleInactive(e.target.checked)}
              />
              <span>Show deactivated / overridden items</span>
            </label>

            {(!memory || memory.effective_state.length === 0) && !includeInactive && (
              <div className="muted-note">No active user-state items stored yet.</div>
            )}

            {(includeInactive ? memory?.all_items : memory?.effective_state)?.map((item) => (
              <div key={item.id} className={`state-card ${item.active ? "" : "state-inactive"}`}>
                <div className="state-card-top">
                  <span className="state-field">{item.field}</span>
                  <span className={`scope-badge scope-${item.scope}`}>{item.scope}</span>
                </div>
                <div className="state-value">{item.value}</div>
                <div className="state-meta">
                  <span>{item.source}</span>
                  <span>conf {item.confidence.toFixed(2)}</span>
                  <span>prio {item.priority}</span>
                  {!item.active && <span className="inactive-tag">inactive</span>}
                </div>
              </div>
            ))}
          </div>
        )}

        {tab === "trace" && (
          <div className="stack">
            {!lastTurn && (
              <div className="muted-note">
                Send a message to inspect retrieved memory, planner output, and tool execution metadata.
              </div>
            )}
            {lastTurn && (
              <>
                <section className="trace-section">
                  <h3>Planner &amp; Tool</h3>
                  <dl className="kv-list">
                    <div>
                      <dt>Intent</dt>
                      <dd>{lastTurn.plan.user_intent}</dd>
                    </div>
                    <div>
                      <dt>Style</dt>
                      <dd>{lastTurn.plan.response_style}</dd>
                    </div>
                    <div>
                      <dt>Selected Tool</dt>
                      <dd>
                        {lastTurn.tool_result.tool_name} ({lastTurn.execution_metadata.tool_status})
                      </dd>
                    </div>
                    <div>
                      <dt>Model</dt>
                      <dd>{lastTurn.execution_metadata.model_used}</dd>
                    </div>
                    <div>
                      <dt>Latency</dt>
                      <dd>{lastTurn.execution_metadata.latency_seconds.toFixed(3)}s</dd>
                    </div>
                    <div>
                      <dt>Tokens</dt>
                      <dd>
                        {lastTurn.execution_metadata.input_tokens} in /{" "}
                        {lastTurn.execution_metadata.output_tokens} out
                      </dd>
                    </div>
                  </dl>
                  <p className="rationale">{lastTurn.plan.rationale}</p>
                  {lastTurn.tool_result.output && (
                    <pre className="tool-output">{lastTurn.tool_result.output}</pre>
                  )}
                  {lastTurn.tool_result.error && (
                    <div className="tool-error">{lastTurn.tool_result.error}</div>
                  )}
                </section>

                <section className="trace-section">
                  <h3>Retrieved Memory ({lastTurn.retrieved_memory.length})</h3>
                  {lastTurn.retrieved_memory.length === 0 ? (
                    <div className="muted-note">No memory injected for this turn.</div>
                  ) : (
                    lastTurn.retrieved_memory.map((mem) => (
                      <div key={mem.id} className="state-card">
                        <div className="state-card-top">
                          <span className="state-field">{mem.field}</span>
                          <span className={`scope-badge scope-${mem.scope}`}>{mem.scope}</span>
                        </div>
                        <div className="state-value">{mem.value}</div>
                        <div className="state-meta">
                          <span>{mem.reason}</span>
                        </div>
                      </div>
                    ))
                  )}
                </section>

                {lastTurn.execution_metadata.conflict_decisions.length > 0 && (
                  <section className="trace-section">
                    <h3>Conflict Decisions</h3>
                    <ul className="decision-list">
                      {lastTurn.execution_metadata.conflict_decisions.map((decision, idx) => (
                        <li key={idx}>{decision}</li>
                      ))}
                    </ul>
                  </section>
                )}
              </>
            )}
          </div>
        )}

        {tab === "history" && (
          <div className="stack">
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={includeHistory}
                onChange={(e) => onToggleHistory(e.target.checked)}
              />
              <span>Load state transition history</span>
            </label>
            {!includeHistory && (
              <div className="muted-note">Enable the checkbox above to inspect state transitions.</div>
            )}
            {includeHistory && (!memory || memory.history.length === 0) && (
              <div className="muted-note">No state transitions recorded for this user yet.</div>
            )}
            {includeHistory &&
              memory?.history.map((entry, idx) => (
                <div key={`${entry.changed_at}-${idx}`} className="state-card">
                  <div className="state-card-top">
                    <span className="state-field">{entry.field ?? "state"}</span>
                    <span className="chip">
                      v{entry.version} · {entry.action}
                    </span>
                  </div>
                  <div className="state-value">
                    {entry.previous_value ? `${entry.previous_value} → ` : ""}
                    {entry.new_value ?? "(deactivated)"}
                  </div>
                </div>
              ))}
          </div>
        )}
      </div>
    </aside>
  );
}
