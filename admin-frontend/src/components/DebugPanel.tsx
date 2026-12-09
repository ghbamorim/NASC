import { useEffect, useState } from "react";
import { clearDebug, subscribeDebug, type DebugEntry } from "../api";

function pretty(value: unknown) {
  if (value == null) return "—";
  if (typeof value === "string") return value;
  return JSON.stringify(value, null, 2);
}

export default function DebugPanel({ onClose }: { onClose: () => void }) {
  const [entries, setEntries] = useState<DebugEntry[]>([]);
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => subscribeDebug(setEntries), []);

  const current = entries.find((e) => e.id === selected) ?? entries[0];

  return (
    <aside className="debug-panel">
      <div className="debug-head">
        <h2>Debug da API</h2>
        <button className="ghost" onClick={onClose} aria-label="Ocultar painel">
          ✕
        </button>
      </div>

      {current ? (
        <>
          <div className="metrics">
            <div className="metric">
              <span>HTTP</span>
              <strong className={typeof current.status === "number" && current.status < 400 ? "ok" : "bad"}>
                {current.status}
              </strong>
            </div>
            <div className="metric">
              <span>Duração</span>
              <strong>{(current.duration / 1000).toFixed(2)}s</strong>
            </div>
          </div>

          <h3>Endpoint</h3>
          <pre>
            {current.method} {current.path}
          </pre>
          <h3>Request</h3>
          <pre>{pretty(current.request)}</pre>
          <h3>Response</h3>
          <pre>{pretty(current.response)}</pre>
        </>
      ) : (
        <p className="subtitle">Nenhuma requisição ainda.</p>
      )}

      <h3>Histórico</h3>
      <ul className="debug-history">
        {entries.map((e) => (
          <li key={e.id}>
            <button
              className={`ghost history-item ${current?.id === e.id ? "active" : ""}`}
              onClick={() => setSelected(e.id)}
            >
              <span className={typeof e.status === "number" && e.status < 400 ? "ok" : "bad"}>{e.status}</span>
              <span className="method">{e.method}</span>
              <span className="path">{e.path}</span>
            </button>
          </li>
        ))}
      </ul>
      <button className="secondary small" onClick={clearDebug}>
        Limpar debug
      </button>
    </aside>
  );
}
