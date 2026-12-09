import { useEffect, useRef, useState, type ReactNode } from "react";
import Markdown from "./Markdown";

const time = (d: Date) => d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });

export type MessageRole = "user" | "assistant" | "notice";

export interface ChatMessage {
  id: string;
  role: MessageRole;
  text: string;
  at: Date;
  failed?: boolean;
  meta?: string;
  audioUrl?: string;
  responseType?: string;
  conversationId?: string;
}

interface ChatViewProps {
  messages: ChatMessage[];
  busy: boolean;
  onSend: (text: string) => void;
  extraActions?: (draft: string, clear: () => void) => ReactNode;
  placeholder?: string;
}

/** Lista de mensagens + compositor, no estilo do simulador original. */
export default function ChatView({ messages, busy, onSend, extraActions, placeholder }: ChatViewProps) {
  const [draft, setDraft] = useState("");
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, busy]);

  useEffect(() => {
    if (!busy) inputRef.current?.focus();
  }, [busy]);

  function autosize() {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 180) + "px";
  }

  function submit(text = draft) {
    const value = text.trim();
    if (!value || busy) return;
    onSend(value);
    if (text === draft) {
      setDraft("");
      requestAnimationFrame(autosize);
    }
  }

  return (
    <div className="chat">
      <div className="messages" ref={listRef} aria-live="polite">
        {messages.map((m) =>
          m.role === "notice" ? (
            <div key={m.id} className="notice">
              {m.text}
            </div>
          ) : (
            <div key={m.id} className={`bubble ${m.role}${m.failed ? " failed" : ""}`}>
              <div className="message-content">
                {m.role === "assistant" ? <Markdown text={m.text} /> : m.text}
              </div>
              {m.audioUrl && <audio controls src={m.audioUrl} className="bubble-audio" />}
              <div className="message-time">
                {m.meta && <span className="message-meta">{m.meta} · </span>}
                {time(m.at)}
              </div>
            </div>
          ),
        )}
      </div>

      {busy && <div className="typing">NASC está processando...</div>}

      <footer className="composer">
        <div className="quick-actions">
          <button className="secondary small" disabled={busy} onClick={() => submit("Confirmar")}>
            Confirmar
          </button>
          <button className="secondary small" disabled={busy} onClick={() => submit("Cancelar")}>
            Cancelar
          </button>
          {extraActions?.(draft, () => setDraft(""))}
        </div>
        <form
          className="compose-row"
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <textarea
            ref={inputRef}
            rows={1}
            value={draft}
            placeholder={placeholder ?? "Escreva uma mensagem..."}
            aria-label="Mensagem"
            onChange={(e) => {
              setDraft(e.target.value);
              autosize();
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                submit();
              }
            }}
          />
          <button className="send-button" type="submit" disabled={busy || !draft.trim()} aria-label="Enviar mensagem">
            ➤
          </button>
        </form>
      </footer>
    </div>
  );
}

let seq = 0;
export function makeMessage(role: MessageRole, text: string, extra: Partial<ChatMessage> = {}): ChatMessage {
  seq += 1;
  return { id: `${Date.now()}-${seq}`, role, text, at: new Date(), ...extra };
}
