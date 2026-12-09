import { useEffect, useState, type FormEvent } from "react";
import { api, describeError } from "../api";
import { ErrorBox, useSession } from "../lib";

export default function Audio() {
  const { channelKey, setChannelKey } = useSession();
  const [text, setText] = useState("Olá! Este é um teste de síntese de voz do NASC.");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [audio, setAudio] = useState<{ url: string; size: number; duration: number } | null>(null);

  useEffect(
    () => () => {
      if (audio) URL.revokeObjectURL(audio.url);
    },
    [audio],
  );

  async function synthesize(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await api.synthesize(text, channelKey.trim());
      if (!result.ok) {
        setError(`HTTP ${result.status}: ${describeError(result.data)}`);
        return;
      }
      setAudio({ url: URL.createObjectURL(result.data), size: result.data.size, duration: result.duration });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="page">
      <header className="page-head">
        <div>
          <h1>Síntese de áudio</h1>
          <p className="subtitle">POST /audio/synthesize · X-Channel-API-Key · retorna audio/ogg</p>
        </div>
      </header>
      <form className="card form" onSubmit={synthesize}>
        <label>
          X-Channel-API-Key
          <input type="password" autoComplete="off" value={channelKey} onChange={(e) => setChannelKey(e.target.value)} />
        </label>
        <label>
          Texto ({text.length}/4096)
          <textarea rows={5} maxLength={4096} value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        <ErrorBox error={error} />
        <div className="form-actions">
          <button type="submit" disabled={busy || !text.trim() || !channelKey.trim()}>
            {busy ? "Sintetizando..." : "Sintetizar"}
          </button>
        </div>
        {audio && (
          <div className="audio-result">
            <audio controls autoPlay src={audio.url} />
            <span className="subtitle">
              {(audio.size / 1024).toFixed(1)} KB · {(audio.duration / 1000).toFixed(2)}s
            </span>
            <a className="button secondary small" href={audio.url} download="nasc-audio.ogg">
              Baixar .ogg
            </a>
          </div>
        )}
      </form>
    </section>
  );
}
