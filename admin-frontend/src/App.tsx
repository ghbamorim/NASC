import { useCallback, useEffect, useMemo, useState, type ReactElement } from "react";
import { api, ApiError, raw, setUnauthorizedHandler } from "./api";
import DebugPanel from "./components/DebugPanel";
import { makeMessage } from "./components/ChatView";
import {
  ErrorBox,
  Link,
  SessionContext,
  useRoute,
  type ChannelChatState,
  type DirectChatState,
  type Session,
} from "./lib";
import Audio from "./pages/Audio";
import ChannelChat from "./pages/ChannelChat";
import Patients, { PatientDetail } from "./pages/Patients";
import Conditions from "./pages/Conditions";
import Dashboard from "./pages/Dashboard";
import DirectChat from "./pages/DirectChat";
import UserDetail from "./pages/UserDetail";
import Users from "./pages/Users";

const NAV = [
  { to: "/", label: "Painel", icon: "◧", admin: true },
  { to: "/users", label: "Usuários", icon: "👤", admin: true },
  { to: "/patients", label: "Pacientes", icon: "🧒", admin: true },
  { to: "/conditions", label: "Condições", icon: "🩺", admin: true },
  { to: "/chat", label: "Chat direto", icon: "💬" },
  { to: "/channel", label: "Chat via canal", icon: "✈" },
  { to: "/audio", label: "Áudio", icon: "🔊" },
];

const EMAIL_KEY = "nasc-admin-email";

function initialDirectChat(): DirectChatState {
  return { conversationId: null, messages: [makeMessage("notice", "Nova conversa")] };
}
function initialChannelChat(): ChannelChatState {
  return {
    conversationId: null,
    lastPayload: null,
    config: { externalUser: "900000001", externalChat: "900000001", externalMessage: "" },
    messages: [makeMessage("notice", "Telegram simulado")],
  };
}

interface LoginProps {
  onLoggedIn: (email: string) => void;
  message: string | null;
}

function Login({ onLoggedIn, message }: LoginProps) {
  const [email, setEmail] = useState(() => sessionStorage.getItem(EMAIL_KEY) ?? "");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(message);

  return (
    <section className="login-screen">
      <form
        className="login-card"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError(null);
          try {
            await api.login(email.trim(), password);
            sessionStorage.setItem(EMAIL_KEY, email.trim());
            onLoggedIn(email.trim());
          } catch (err) {
            setError(err instanceof ApiError ? err.message : `Falha de conexão: ${(err as Error).message}`);
          } finally {
            setBusy(false);
          }
        }}
      >
        <div className="avatar big">N</div>
        <h1>NASC</h1>
        <p className="subtitle">Painel administrativo</p>
        <label>
          E-mail
          <input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label>
          Senha
          <input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        <button type="submit" disabled={busy}>
          {busy ? "Entrando..." : "Entrar"}
        </button>
        <ErrorBox error={error} />
      </form>
    </section>
  );
}

function matchRoute(path: string, isAdmin: boolean) {
  const parts = path.split("/").filter(Boolean);
  const adminOnly = (el: ReactElement) =>
    isAdmin ? el : <section className="page"><p className="error">Esta área exige privilégios de administrador.</p></section>;
  if (parts[0] === "users" && parts[1]) return adminOnly(<UserDetail key={parts[1]} id={parts[1]} />);
  if (parts[0] === "users") return adminOnly(<Users />);
  if (parts[0] === "patients" && parts[1]) return adminOnly(<PatientDetail key={parts[1]} id={parts[1]} />);
  if (parts[0] === "patients") return adminOnly(<Patients />);
  if (parts[0] === "conditions") return adminOnly(<Conditions />);
  if (parts[0] === "chat") return <DirectChat />;
  if (parts[0] === "channel") return <ChannelChat />;
  if (parts[0] === "audio") return <Audio />;
  return isAdmin ? <Dashboard /> : <DirectChat />;
}

export default function App() {
  // auth: "checking" | "out" | "in"
  const [auth, setAuth] = useState<"checking" | "out" | "in">("checking");
  const [isAdmin, setIsAdmin] = useState(false);
  const [email, setEmail] = useState(() => sessionStorage.getItem(EMAIL_KEY));
  const [loginMessage, setLoginMessage] = useState<string | null>(null);
  const [debugOpen, setDebugOpen] = useState(() => window.innerWidth > 1200);
  const [navOpen, setNavOpen] = useState(false);
  const [channelKey, setChannelKey] = useState("");
  const [directChat, setDirectChat] = useState(initialDirectChat);
  const [channelChat, setChannelChat] = useState(initialChannelChat);
  const [pendingChannelStart, setPendingChannelStart] = useState<string | null>(null);
  const path = useRoute();

  // Não existe GET /me: GET /users identifica sessão (401) e privilégio de admin (403).
  const probe = useCallback(async () => {
    try {
      const result = await raw("GET", "/users", { silent401: true });
      if (result.status === 401) {
        setAuth("out");
        return;
      }
      setIsAdmin(result.ok);
      setAuth("in");
    } catch {
      setAuth("out");
      setLoginMessage("API indisponível.");
    }
  }, []);

  useEffect(() => {
    probe();
  }, [probe]);

  const signOut = useCallback((message: string | null = null) => {
    setAuth("out");
    setIsAdmin(false);
    setLoginMessage(message);
    setChannelKey("");
    setDirectChat(initialDirectChat());
    setChannelChat(initialChannelChat());
    setPendingChannelStart(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => signOut("Sessão expirada. Entre novamente."));
  }, [signOut]);

  useEffect(() => setNavOpen(false), [path]);

  const session = useMemo<Session>(
    () => ({
      me: email ? { email } : null,
      isAdmin,
      channelKey,
      setChannelKey,
      directChat,
      setDirectChat,
      channelChat,
      setChannelChat,
      pendingChannelStart,
      setPendingChannelStart,
    }),
    [email, isAdmin, channelKey, directChat, channelChat, pendingChannelStart],
  );

  if (auth === "checking") return <div className="login-screen subtitle">Carregando...</div>;
  if (auth === "out") {
    return (
      <Login
        message={loginMessage}
        onLoggedIn={(e) => {
          setEmail(e);
          setLoginMessage(null);
          probe();
        }}
      />
    );
  }

  const active = "/" + (path.split("/").filter(Boolean)[0] ?? "");

  return (
    <SessionContext.Provider value={session}>
      <div className={`app ${debugOpen ? "with-debug" : ""}`}>
        <nav className={`sidebar ${navOpen ? "open" : ""}`}>
          <div className="brand">
            <div className="avatar">N</div>
            <div>
              <strong>NASC</strong>
              <span className="subtitle">{isAdmin ? "Admin" : "Usuário"}</span>
            </div>
          </div>
          <ul>
            {NAV.filter((n) => isAdmin || !n.admin).map((n) => (
              <li key={n.to}>
                <Link to={n.to} className={active === n.to ? "active" : ""}>
                  <span className="nav-icon">{n.icon}</span>
                  {n.label}
                </Link>
              </li>
            ))}
          </ul>
          <div className="sidebar-foot">
            {email && <span className="subtitle ellipsis" title={email}>{email}</span>}
            <button className="secondary small" onClick={() => setDebugOpen((v) => !v)}>
              {debugOpen ? "Ocultar debug" : "Debug"}
            </button>
            <button
              className="secondary small"
              onClick={async () => {
                try {
                  await api.logout();
                } finally {
                  signOut();
                }
              }}
            >
              Sair
            </button>
          </div>
        </nav>
        <button className="nav-toggle secondary" onClick={() => setNavOpen((v) => !v)} aria-label="Menu">
          ☰
        </button>
        <main className="main">{matchRoute(path, isAdmin)}</main>
        {debugOpen && <DebugPanel onClose={() => setDebugOpen(false)} />}
      </div>
    </SessionContext.Provider>
  );
}
