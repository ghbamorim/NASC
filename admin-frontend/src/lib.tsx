import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type AnchorHTMLAttributes,
  type DependencyList,
  type Dispatch,
  type ReactNode,
  type SetStateAction,
} from "react";
import { ApiError } from "./api";
import type { ChatMessage } from "./components/ChatView";
import type { ChannelMessagePayload, PatientRelationship, RaceColor, Sex } from "./types";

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

export function navigate(path: string) {
  window.location.hash = path;
}

type LinkProps = AnchorHTMLAttributes<HTMLAnchorElement> & { to: string };

export function Link({ to, children, ...props }: LinkProps) {
  return (
    <a href={`#${to}`} {...props}>
      {children}
    </a>
  );
}

// ---------- Estado de sessão compartilhado ----------
// A chave de canal fica só em memória (não é persistida), como no simulador original.

export interface DirectChatState {
  conversationId: string | null;
  messages: ChatMessage[];
}

export interface ChannelChatConfig {
  externalUser: string;
  externalChat: string;
  externalMessage: string;
}

export interface ChannelChatState {
  conversationId: string | null;
  lastPayload: ChannelMessagePayload | null;
  config: ChannelChatConfig;
  messages: ChatMessage[];
}

export interface Session {
  me: { email: string } | null;
  isAdmin: boolean;
  channelKey: string;
  setChannelKey: Dispatch<SetStateAction<string>>;
  directChat: DirectChatState;
  setDirectChat: Dispatch<SetStateAction<DirectChatState>>;
  channelChat: ChannelChatState;
  setChannelChat: Dispatch<SetStateAction<ChannelChatState>>;
  pendingChannelStart: string | null;
  setPendingChannelStart: Dispatch<SetStateAction<string | null>>;
}

export const SessionContext = createContext<Session | null>(null);

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) throw new Error("useSession fora de SessionContext.Provider");
  return session;
}

// ---------- Carregamento assíncrono ----------

interface AsyncState<T> {
  loading: boolean;
  data: T | null;
  error: Error | null;
}

export function useAsync<T>(fn: () => Promise<T>, deps: DependencyList = []) {
  const [state, setState] = useState<AsyncState<T>>({ loading: true, data: null, error: null });
  const load = useCallback(async () => {
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const data = await fn();
      setState({ loading: false, data, error: null });
    } catch (error) {
      setState({ loading: false, data: null, error: error as Error });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => {
    load();
  }, [load]);
  return { ...state, reload: load };
}

// ---------- Componentes utilitários ----------

export function ErrorBox({ error }: { error: Error | string | null | undefined }) {
  if (!error) return null;
  const message = typeof error === "string" ? error : error.message;
  const status = error instanceof ApiError ? `HTTP ${error.status}: ` : "";
  return (
    <p className="error" role="alert">
      {status}
      {message}
    </p>
  );
}

interface ModalProps {
  title: string;
  onClose: () => void;
  children: ReactNode;
}

export function Modal({ title, onClose, children }: ModalProps) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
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
  const [error, setError] = useState<Error | null>(null);
  const run = useCallback(async <T,>(fn: () => Promise<T>): Promise<T> => {
    setBusy(true);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      setError(e as Error);
      throw e;
    } finally {
      setBusy(false);
    }
  }, []);
  return { busy, error, setError, run };
}

export function CopyButton({ value, label = "Copiar" }: { value: string | null | undefined; label?: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className="secondary small"
      disabled={!value}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value ?? "");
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

export const SEX_LABELS: Record<Sex, string> = { male: "Masculino", female: "Feminino" };
export const RELATIONSHIP_LABELS: Record<PatientRelationship, string> = {
  self: "O próprio usuário",
  child: "Filho(a)",
  sibling: "Irmão(ã)",
  grandchild: "Neto(a)",
  nephew_niece: "Sobrinho(a)",
  ward: "Sob cuidado",
};

export function RelationshipSelect({
  value,
  onChange,
  disabled,
}: {
  value: PatientRelationship | "";
  onChange: (value: PatientRelationship) => void;
  disabled?: boolean;
}) {
  return (
    <select required value={value} disabled={disabled} onChange={(e) => onChange(e.target.value as PatientRelationship)}>
      {value === "" && <option value="">Vínculo...</option>}
      {Object.entries(RELATIONSHIP_LABELS).map(([v, l]) => (
        <option key={v} value={v}>
          {l}
        </option>
      ))}
    </select>
  );
}
export const RACE_LABELS: Record<RaceColor, string> = {
  white: "Branca",
  black: "Preta",
  brown: "Parda",
  yellow: "Amarela",
  indigenous: "Indígena",
};

export function ageFrom(birthDate: string | null | undefined) {
  if (!birthDate) return null;
  const [y, m, d] = birthDate.split("-").map(Number);
  const today = new Date();
  let age = today.getFullYear() - y;
  if (today.getMonth() + 1 < m || (today.getMonth() + 1 === m && today.getDate() < d)) age -= 1;
  return age;
}

export function formatDate(iso: string | null | undefined) {
  if (!iso) return "—";
  if (/^\d{4}-\d{2}-\d{2}$/.test(iso)) {
    const [y, m, d] = iso.split("-");
    return `${d}/${m}/${y}`;
  }
  return new Date(iso).toLocaleString("pt-BR");
}

export const shortId = (id: string | null | undefined) => (id ? id.slice(0, 8) : "");
