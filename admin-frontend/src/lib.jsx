import { createContext, useCallback, useContext, useEffect, useState } from "react";

// ---------- Roteamento por hash (#/users/123) ----------

function currentHash() {
  return window.location.hash.replace(/^#/, "") || "/";
}

export function useRoute() {
  const [path, setPath] = useState(currentHash);
  useEffect(() => {
    const onChange = () => setPath(currentHash());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return path;
}

export function navigate(path) {
  window.location.hash = path;
}

export function Link({ to, children, ...props }) {
  return (
    <a href={`#${to}`} {...props}>
      {children}
    </a>
  );
}

// ---------- Estado de sessão compartilhado ----------
// A chave de canal fica só em memória (não é persistida), como no simulador original.

export const SessionContext = createContext(null);
export const useSession = () => useContext(SessionContext);

// ---------- Carregamento assíncrono ----------

export function useAsync(fn, deps = []) {
  const [state, setState] = useState({ loading: true, data: null, error: null });
  const load = useCallback(async () => {
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const data = await fn();
      setState({ loading: false, data, error: null });
    } catch (error) {
      setState({ loading: false, data: null, error });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => {
    load();
  }, [load]);
  return { ...state, reload: load };
}

// ---------- Componentes utilitários ----------

export function ErrorBox({ error }) {
  if (!error) return null;
  const message = typeof error === "string" ? error : error.message;
  const status = error.status ? `HTTP ${error.status}: ` : "";
  return (
    <p className="error" role="alert">
      {status}
      {message}
    </p>
  );
}

export function Modal({ title, onClose, children }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={title}>
        <header>
          <h2>{title}</h2>
          <button className="ghost" onClick={onClose} aria-label="Fechar">
            ✕
          </button>
        </header>
        {children}
      </div>
    </div>
  );
}

/** Executa uma ação assíncrona com estado de carregamento e erro. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const run = useCallback(async (fn) => {
    setBusy(true);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      setError(e);
      throw e;
    } finally {
      setBusy(false);
    }
  }, []);
  return { busy, error, setError, run };
}

export function CopyButton({ value, label = "Copiar" }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className="secondary small"
      disabled={!value}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value);
          setDone(true);
          setTimeout(() => setDone(false), 1200);
        } catch {
          /* clipboard indisponível */
        }
      }}
    >
      {done ? "Copiado" : label}
    </button>
  );
}

export const SEX_LABELS = { male: "Masculino", female: "Feminino" };
export const RACE_LABELS = {
  white: "Branca",
  black: "Preta",
  brown: "Parda",
  yellow: "Amarela",
  indigenous: "Indígena",
};

export function ageFrom(birthDate) {
  if (!birthDate) return null;
  const [y, m, d] = birthDate.split("-").map(Number);
  const today = new Date();
  let age = today.getFullYear() - y;
  if (today.getMonth() + 1 < m || (today.getMonth() + 1 === m && today.getDate() < d)) age -= 1;
  return age;
}

export function formatDate(iso) {
  if (!iso) return "—";
  if (/^\d{4}-\d{2}-\d{2}$/.test(iso)) {
    const [y, m, d] = iso.split("-");
    return `${d}/${m}/${y}`;
  }
  return new Date(iso).toLocaleString("pt-BR");
}

export const shortId = (id) => (id ? id.slice(0, 8) : "");
