import { useState } from "react";
import { api, describeError } from "../api";
import ChatView, { makeMessage, type ChatMessage } from "../components/ChatView";
import { CopyButton, useSession } from "../lib";

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export default function DirectChat() {
  const { directChat: state, setDirectChat: setState, me } = useSession();
  const [busy, setBusy] = useState(false);
  const [resumeId, setResumeId] = useState("");

  const push = (...msgs: ChatMessage[]) => setState((s) => ({ ...s, messages: [...s.messages, ...msgs] }));

  async function send(text: string) {
    push(makeMessage("user", text));
    setBusy(true);
    try {
      const result = await api.chat(text, state.conversationId);
      if (!result.ok || typeof result.data?.response !== "string") {
        push(makeMessage("assistant", `HTTP ${result.status}: ${describeError(result.data)}`, { failed: true }));
        return;
      }
      setState((s) => ({
        ...s,
        conversationId: result.data.conversation_id,
        messages: [...s.messages, makeMessage("assistant", result.data.response, { meta: `${(result.duration / 1000).toFixed(1)}s` })],
      }));
    } catch (error) {
      push(makeMessage("assistant", `Falha de conexão: ${(error as Error).message}`, { failed: true }));
    } finally {
      setBusy(false);
    }
  }

  function reset(id: string | null = null, notice = "Nova conversa") {
    setState({ conversationId: id, messages: [makeMessage("notice", notice)] });
  }

  return (
    <section className="chat-page">
      <header className="chat-header">
        <div className="avatar">N</div>
        <div className="identity">
          <strong>Chat direto</strong>
          <span className="subtitle">POST /chat · como {me?.email ?? "usuário logado"}</span>
        </div>
        <div className="row wrap">
          <input className="mono conv-id" readOnly value={state.conversationId ?? ""} placeholder="Nova conversa" aria-label="Conversation ID" />
          <CopyButton value={state.conversationId} label="Copiar ID" />
          <button className="secondary small" disabled={busy} onClick={() => reset()}>
            Nova conversa
          </button>
        </div>
      </header>
      <form
        className="chat-toolbar row wrap"
        onSubmit={(e) => {
          e.preventDefault();
          const id = resumeId.trim();
          if (!UUID_RE.test(id)) {
            setState((s) => ({ ...s, messages: [...s.messages, makeMessage("notice", "Informe um UUID válido.")] }));
            return;
          }
          reset(id, "ID definido. A API validará a conversa no próximo envio.");
          setResumeId("");
        }}
      >
        <input className="mono grow" placeholder="Retomar conversa existente (UUID)" value={resumeId} onChange={(e) => setResumeId(e.target.value)} />
        <button className="secondary small" type="submit" disabled={busy}>
          Utilizar conversa
        </button>
        <span className="subtitle">O chat usa o usuário autenticado (cookie). Histórico anterior fica só no backend.</span>
      </form>
      <ChatView messages={state.messages} busy={busy} onSend={send} />
    </section>
  );
}
