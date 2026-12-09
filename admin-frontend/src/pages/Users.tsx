import { useMemo, useState } from "react";
import { api } from "../api";
import type { User } from "../types";
import { CopyButton, ErrorBox, Link, Modal, navigate, shortId, useAction, useAsync } from "../lib";

interface UserFormProps {
  initial?: User;
  onSubmit: (data: Partial<User> & { password?: string }) => Promise<void>;
  onCancel?: () => void;
  submitLabel: string;
}

export function UserForm({ initial, onSubmit, onCancel, submitLabel }: UserFormProps) {
  const editing = Boolean(initial);
  const [email, setEmail] = useState(initial?.email ?? "");
  const [password, setPassword] = useState("");
  const [isActive, setIsActive] = useState(initial?.is_active ?? true);
  const { busy, error, run } = useAction();

  return (
    <form
      className="form"
      onSubmit={async (e) => {
        e.preventDefault();
        const data: Partial<User> & { password?: string } = initial ? {} : { email, password, is_active: isActive };
        if (initial) {
          if (email !== initial.email) data.email = email;
          if (password) data.password = password;
          if (isActive !== initial.is_active) data.is_active = isActive;
        }
        await run(() => onSubmit(data)).catch(() => {});
      }}
    >
      <label>
        E-mail
        <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="off" />
      </label>
      <label>
        Senha {editing && <span className="subtitle">(deixe em branco para manter)</span>}
        <input
          type="password"
          required={!editing}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="new-password"
        />
      </label>
      <label className="checkbox">
        <input type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} />
        Usuário ativo
      </label>
      <p className="subtitle">
        A API não permite definir administrador; use <code>scripts/bootstrap_admin.py</code>.
      </p>
      <ErrorBox error={error} />
      <div className="form-actions">
        {onCancel && (
          <button type="button" className="secondary" onClick={onCancel}>
            Cancelar
          </button>
        )}
        <button type="submit" disabled={busy}>
          {busy ? "Salvando..." : submitLabel}
        </button>
      </div>
    </form>
  );
}

export default function Users() {
  const users = useAsync(() => api.listUsers(), []);
  const [creating, setCreating] = useState(false);
  const [filter, setFilter] = useState("");

  const visible = useMemo(() => {
    const term = filter.trim().toLowerCase();
    return (users.data ?? [])
      .filter((u) => !term || u.email.toLowerCase().includes(term) || u.id.includes(term))
      .sort((a, b) => a.email.localeCompare(b.email));
  }, [users.data, filter]);

  return (
    <section className="page">
      <header className="page-head">
        <div>
          <h1>Usuários</h1>
          <p className="subtitle">GET/POST /users</p>
        </div>
        <div className="row">
          <input className="search" placeholder="Filtrar por e-mail ou ID" value={filter} onChange={(e) => setFilter(e.target.value)} />
          <button className="secondary" onClick={users.reload}>
            Atualizar
          </button>
          <button onClick={() => setCreating(true)}>Novo usuário</button>
        </div>
      </header>

      <ErrorBox error={users.error} />
      {users.loading && !users.data ? (
        <p className="subtitle">Carregando...</p>
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th>E-mail</th>
              <th>ID</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {visible.map((u) => (
              <tr key={u.id} className="clickable" onClick={() => navigate(`/users/${u.id}`)}>
                <td>
                  <Link to={`/users/${u.id}`} onClick={(e) => e.stopPropagation()}>
                    {u.email}
                  </Link>
                </td>
                <td className="mono" title={u.id}>
                  {shortId(u.id)}
                </td>
                <td>
                  <span className={`badge ${u.is_active ? "green" : "gray"}`}>{u.is_active ? "Ativo" : "Inativo"}</span>
                </td>
                <td className="actions" onClick={(e) => e.stopPropagation()}>
                  <CopyButton value={u.id} label="Copiar ID" />
                </td>
              </tr>
            ))}
            {visible.length === 0 && (
              <tr>
                <td colSpan={4} className="empty">
                  Nenhum usuário encontrado.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      )}

      {creating && (
        <Modal title="Novo usuário" onClose={() => setCreating(false)}>
          <UserForm
            submitLabel="Criar"
            onCancel={() => setCreating(false)}
            onSubmit={async (data) => {
              const user = await api.createUser(data);
              setCreating(false);
              navigate(`/users/${user.id}`);
            }}
          />
        </Modal>
      )}
    </section>
  );
}
