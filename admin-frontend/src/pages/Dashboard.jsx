import { api } from "../api.js";
import { Link, useAsync } from "../lib.jsx";

export default function Dashboard() {
  const health = useAsync(() => api.health(), []);
  const users = useAsync(() => api.listUsers(), []);
  const children = useAsync(() => api.listChildren(), []);

  const activeUsers = users.data?.filter((u) => u.is_active).length;

  return (
    <section className="page">
      <header className="page-head">
        <div>
          <h1>Painel</h1>
          <p className="subtitle">Visão geral da API NASC</p>
        </div>
      </header>
      <div className="stats">
        <div className="stat">
          <span>API</span>
          <strong className={health.data?.status === "ok" ? "ok" : "bad"}>
            {health.loading ? "…" : health.data?.status ?? "offline"}
          </strong>
        </div>
        <Link to="/users" className="stat">
          <span>Usuários</span>
          <strong>{users.data?.length ?? "…"}</strong>
          {activeUsers != null && <small>{activeUsers} ativos</small>}
        </Link>
        <Link to="/children" className="stat">
          <span>Crianças</span>
          <strong>{children.data?.length ?? "…"}</strong>
        </Link>
      </div>

      <div className="grid-2">
        <div className="card">
          <h2>Atalhos</h2>
          <ul className="list plain">
            <li>
              <Link to="/users">Criar e gerenciar usuários</Link>
            </li>
            <li>
              <Link to="/children">Cadastrar crianças e associar a usuários</Link>
            </li>
            <li>
              <Link to="/chat">Chat direto (POST /chat)</Link>
            </li>
            <li>
              <Link to="/channel">Chat via canal (POST /channel-messages)</Link>
            </li>
            <li>
              <Link to="/audio">Síntese de áudio (POST /audio/synthesize)</Link>
            </li>
          </ul>
        </div>
        <div className="card">
          <h2>Ferramentas</h2>
          <ul className="list plain">
            <li>
              <a href="/docs" target="_blank" rel="noreferrer">
                Swagger UI (/docs)
              </a>
            </li>
            <li>
              <a href="/redoc" target="_blank" rel="noreferrer">
                ReDoc (/redoc)
              </a>
            </li>
            <li>
              <a href="./legacy.html">Simulador HTML original</a>
            </li>
          </ul>
        </div>
      </div>
    </section>
  );
}
