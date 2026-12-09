import { useState, type ChangeEvent } from "react";
import { api, describeError } from "../api";
import ChatView, { makeMessage, type ChatMessage } from "../components/ChatView";
import { useAsync, useSession, type ChannelChatConfig } from "../lib";
import type { ChannelMessagePayload } from "../types";

const newMessageId = () => globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`;

export default function ChannelChat() {
  const {
    channelKey,
    setChannelKey,
    channelChat: state,
    setChannelChat: setState,
    pendingChannelStart,
    setPendingChannelStart,
  } = useSession();
  const [busy, setBusy] = useState(false);
  const [showConfig, setShowConfig] = useState(true);
  const [linkUserId, setLinkUserId] = useState("");
  const [linkError, setLinkError] = useState<string | null>(null);
  const users = useAsync(() => api.listUsers(), []);

  const cfg = state.config;
  const setCfg = (key: keyof ChannelChatConfig) => (e: ChangeEvent<HTMLInputElement>) =>
    setState((s) => ({ ...s, config: { ...s.config, [key]: e.target.value } }));
  const push = (...msgs: ChatMessage[]) => setState((s) => ({ ...s, messages: [...s.messages, ...msgs] }));

  function buildPayload(text: string): ChannelMessagePayload {
    return {
      channel: "telegram",
      external_user_id: cfg.externalUser.trim(),
      external_chat_id: cfg.externalChat.trim(),
      external_message_id: cfg.externalMessage.trim() || newMessageId(),
      message_date: Math.floor(Date.now() / 1000),
      message_type: "text",
      message: text,
    };
  }

  async function send(text: string, { count = 1, replay = false } = {}) {
    if (busy) return;
    const body = replay ? state.lastPayload : buildPayload(text);
    const key = channelKey.trim();
    if (!body?.message || !body.external_user_id || !body.external_chat_id || !key) {
      push(makeMessage("notice", "Informe a chave, os IDs e a mensagem."));
      return;
    }
    const label = count === 2 ? " [2 envios]" : replay ? " [reenvio]" : "";
    setState((s) => ({ ...s, lastPayload: body, messages: [...s.messages, makeMessage("user", body.message + label)] }));
    setBusy(true);
    try {
      const results = await Promise.allSettled(Array.from({ length: count }, () => api.channelMessage(body, key)));
      const replies = results.map((r) => {
        if (r.status !== "fulfilled") return makeMessage("assistant", String(r.reason), { failed: true });
        const result = r.value;
        if (!result.ok || typeof result.data?.response !== "string") {
          return makeMessage("assistant", `HTTP ${result.status}: ${describeError(result.data)}`, { failed: true });
        }
        return makeMessage("assistant", result.data.response, {
          meta: `${result.data.response_type === "voice" ? "🔊 voz · " : ""}${(result.duration / 1000).toFixed(1)}s`,
          responseType: result.data.response_type,
          conversationId: result.data.conversation_id,
        });
      });
      const lastConv = [...replies].reverse().find((m) => m.conversationId)?.conversationId;
      setState((s) => ({
        ...s,
        conversationId: lastConv ?? s.conversationId,
        messages: [...s.messages, ...replies],
      }));
    } finally {
      setBusy(false);
    }
  }

  async function speak(message: ChatMessage) {
    const result = await api.synthesize(message.text, channelKey.trim());
    if (!result.ok) {
      push(makeMessage("notice", `Falha ao sintetizar: HTTP ${result.status} ${describeError(result.data)}`));
      return;
    }
    const url = URL.createObjectURL(result.data);
    setState((s) => ({ ...s, messages: s.messages.map((m) => (m.id === message.id ? { ...m, audioUrl: url } : m)) }));
  }

  async function generateAndLink() {
    setLinkError(null);
    try {
      const link = await api.telegramLink(linkUserId);
      const token = new URL(link.link).searchParams.get("start");
      await send(`/start ${token}`);
    } catch (error) {
      setLinkError((error as Error).message);
    }
  }

  // Respostas do tipo voz podem ser sintetizadas via /audio/synthesize (como faz a Lambda).
  const voicePending = state.messages.filter((m) => m.responseType === "voice" && !m.audioUrl);

  return (
    <section className="chat-page">
      <header className="chat-header">
        <div className="avatar telegram">T</div>
        <div className="identity">
          <strong>Chat via canal (Telegram simulado)</strong>
          <span className="subtitle">POST /channel-messages · X-Channel-API-Key</span>
        </div>
        <div className="row wrap">
          <input className="mono conv-id" readOnly value={state.conversationId ?? ""} placeholder="Conversa definida pelo backend" aria-label="Conversation ID" />
          <button
            className="secondary small"
            disabled={busy}
            onClick={() => setState((s) => ({ ...s, messages: [makeMessage("notice", "Tela limpa (a conversa no backend continua)")] }))}
          >
            Limpar tela
          </button>
          <button className="secondary small" onClick={() => setShowConfig((v) => !v)} aria-expanded={showConfig}>
            {showConfig ? "Ocultar configurações" : "Mostrar configurações"}
          </button>
        </div>
      </header>

      {showConfig && (
        <section className="chat-toolbar">
          <div className="config-grid">
            <label>
              X-Channel-API-Key
              <input type="password" autoComplete="off" value={channelKey} onChange={(e) => setChannelKey(e.target.value)} placeholder="CHANNEL_API_KEY local" />
            </label>
            <label>
              external_user_id
              <input className="mono" value={cfg.externalUser} onChange={setCfg("externalUser")} disabled={busy} />
            </label>
            <label>
              external_chat_id
              <input className="mono" value={cfg.externalChat} onChange={setCfg("externalChat")} disabled={busy} />
            </label>
            <label>
              external_message_id
              <input className="mono" value={cfg.externalMessage} onChange={setCfg("externalMessage")} placeholder="automático se vazio" disabled={busy} />
            </label>
          </div>
          <div className="row wrap">
            <select value={linkUserId} onChange={(e) => setLinkUserId(e.target.value)} disabled={busy}>
              <option value="">Vincular este ID externo a um usuário...</option>
              {(users.data ?? []).map((u) => (
                <option key={u.id} value={u.id}>
                  {u.email}
                </option>
              ))}
            </select>
            <button className="small" disabled={!linkUserId || busy || !channelKey} onClick={generateAndLink}>
              Gerar token e enviar /start
            </button>
            {linkError && <span className="error">{linkError}</span>}
          </div>
          <p className="subtitle">
            O login web não define a identidade no canal: o vínculo external_user_id → usuário no banco é que define.
          </p>
        </section>
      )}

      {pendingChannelStart && (
        <div className="banner">
          <span>
            Token gerado: <code>{pendingChannelStart}</code>
          </span>
          <button
            className="small"
            disabled={busy || !channelKey}
            onClick={() => {
              send(pendingChannelStart);
              setPendingChannelStart(null);
            }}
          >
            Enviar agora
          </button>
          <button className="secondary small" onClick={() => setPendingChannelStart(null)}>
            Descartar
          </button>
          {!channelKey && <span className="subtitle">Informe a X-Channel-API-Key acima.</span>}
        </div>
      )}

      {voicePending.length > 0 && (
        <div className="banner">
          <span>Resposta marcada como voz.</span>
          <button className="small" disabled={!channelKey} onClick={() => speak(voicePending[voicePending.length - 1])}>
            Sintetizar áudio da última
          </button>
        </div>
      )}

      <ChatView
        messages={state.messages}
        busy={busy}
        onSend={(text) => send(text)}
        extraActions={(draft, clear) => (
          <>
            <button className="secondary small" disabled={busy || !state.lastPayload} onClick={() => send("", { replay: true })}>
              Reenviar último payload
            </button>
            <button
              className="secondary small"
              disabled={busy || !draft.trim()}
              onClick={() => {
                send(draft.trim(), { count: 2 });
                clear();
              }}
            >
              Enviar duas vezes simultaneamente
            </button>
          </>
        )}
      />
    </section>
  );
}
