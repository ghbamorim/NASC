import { useMemo, useState, type ChangeEvent } from "react";
import { api } from "../api";
import type { Child } from "../types";
import {
  ageFrom,
  CopyButton,
  ErrorBox,
  formatDate,
  Link,
  Modal,
  navigate,
  RACE_LABELS,
  SEX_LABELS,
  shortId,
  useAction,
  useAsync,
} from "../lib";

const FIELDS = ["name", "birth_date", "nickname", "sex", "race_color"] as const;
type ChildField = (typeof FIELDS)[number];
type ChildData = Partial<Record<ChildField, string | null>>;
const today = () => new Date().toISOString().slice(0, 10);

interface ChildFormProps {
  initial?: Child;
  onSubmit: (data: ChildData) => Promise<void>;
  onCancel?: () => void;
  submitLabel: string;
}

export function ChildForm({ initial, onSubmit, onCancel, submitLabel }: ChildFormProps) {
  const [form, setForm] = useState<Record<ChildField, string>>(() => ({
    name: initial?.name ?? "",
    birth_date: initial?.birth_date ?? "",
    nickname: initial?.nickname ?? "",
    sex: initial?.sex ?? "",
    race_color: initial?.race_color ?? "",
  }));
  const { busy, error, run } = useAction();
  const set = (key: ChildField) => (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  return (
    <form
      className="form"
      onSubmit={async (e) => {
        e.preventDefault();
        const normalized: ChildData = Object.fromEntries(FIELDS.map((k) => [k, form[k].trim() || null]));
        let data = normalized;
        if (initial) {
          // PATCH: envia só o que mudou.
          data = Object.fromEntries(FIELDS.filter((k) => normalized[k] !== (initial[k] ?? null)).map((k) => [k, normalized[k]]));
        }
        await run(() => onSubmit(data)).catch(() => {});
      }}
    >
      <label>
        Nome
        <input required maxLength={255} value={form.name} onChange={set("name")} />
      </label>
      <label>
        Apelido
        <input maxLength={100} value={form.nickname} onChange={set("nickname")} />
      </label>
      <label>
        Data de nascimento
        <input type="date" required max={today()} value={form.birth_date} onChange={set("birth_date")} />
      </label>
      <div className="grid-2 tight">
        <label>
          Sexo
          <select value={form.sex} onChange={set("sex")}>
            <option value="">Não informado</option>
            {Object.entries(SEX_LABELS).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
        <label>
          Raça/cor
          <select value={form.race_color} onChange={set("race_color")}>
            <option value="">Não informado</option>
            {Object.entries(RACE_LABELS).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
      </div>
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

export default function Children() {
  const children = useAsync(() => api.listChildren(), []);
  const [creating, setCreating] = useState(false);
  const [filter, setFilter] = useState("");

  const visible = useMemo(() => {
    const term = filter.trim().toLowerCase();
    return (children.data ?? [])
      .filter(
        (c) =>
          !term ||
          c.name.toLowerCase().includes(term) ||
          (c.nickname ?? "").toLowerCase().includes(term) ||
          c.id.includes(term),
      )
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [children.data, filter]);

  return (
    <section className="page">
      <header className="page-head">
        <div>
          <h1>Crianças</h1>
          <p className="subtitle">GET/POST /children</p>
        </div>
        <div className="row">
          <input className="search" placeholder="Filtrar por nome, apelido ou ID" value={filter} onChange={(e) => setFilter(e.target.value)} />
          <button className="secondary" onClick={children.reload}>
            Atualizar
          </button>
          <button onClick={() => setCreating(true)}>Nova criança</button>
        </div>
      </header>

      <ErrorBox error={children.error} />
      {children.loading && !children.data ? (
        <p className="subtitle">Carregando...</p>
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th>Nome</th>
              <th>Apelido</th>
              <th>Nascimento</th>
              <th>Idade</th>
              <th>Sexo</th>
              <th>Raça/cor</th>
              <th>ID</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((c) => (
              <tr key={c.id} className="clickable" onClick={() => navigate(`/children/${c.id}`)}>
                <td>
                  <Link to={`/children/${c.id}`} onClick={(e) => e.stopPropagation()}>
                    {c.name}
                  </Link>
                </td>
                <td>{c.nickname ?? "—"}</td>
                <td>{formatDate(c.birth_date)}</td>
                <td>{ageFrom(c.birth_date)}</td>
                <td>{c.sex ? SEX_LABELS[c.sex] : "—"}</td>
                <td>{c.race_color ? RACE_LABELS[c.race_color] : "—"}</td>
                <td className="mono" title={c.id}>
                  {shortId(c.id)}
                </td>
              </tr>
            ))}
            {visible.length === 0 && (
              <tr>
                <td colSpan={7} className="empty">
                  Nenhuma criança encontrada.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      )}

      {creating && (
        <Modal title="Nova criança" onClose={() => setCreating(false)}>
          <ChildForm
            submitLabel="Criar"
            onCancel={() => setCreating(false)}
            onSubmit={async (data) => {
              const child = await api.createChild(data);
              setCreating(false);
              navigate(`/children/${child.id}`);
            }}
          />
        </Modal>
      )}
    </section>
  );
}

function ChildConditions({ childId }: { childId: string }) {
  const linked = useAsync(() => api.childConditions(childId), [childId]);
  const all = useAsync(() => api.listConditions(), []);
  const [selected, setSelected] = useState("");
  const [filter, setFilter] = useState("");
  const action = useAction();

  const linkedIds = new Set((linked.data ?? []).map((c) => c.condition.id));
  const term = filter.trim().toLowerCase();
  const available = (all.data ?? []).filter(
    (c) =>
      c.is_active &&
      !linkedIds.has(c.id) &&
      (!term ||
        c.name.toLowerCase().includes(term) ||
        c.code.toLowerCase().includes(term) ||
        (c.abbreviation ?? "").toLowerCase().includes(term)),
  );

  return (
    <div className="card">
      <h2>Condições</h2>
      <p className="subtitle">PUT/DELETE /children/&#123;id&#125;/conditions/&#123;condition_id&#125;</p>
      <ErrorBox error={linked.error || all.error || action.error} />
      <ul className="list">
        {(linked.data ?? []).map(({ condition: cond, created_by, created_at }) => (
          <li key={cond.id}>
            <span className="wrap-text">
              <span className="mono">
                {cond.system} {cond.code}
              </span>{" "}
              {cond.name}
            </span>
            <span className="subtitle">
              por {created_by?.email ?? "usuário removido"} em {formatDate(created_at)}
            </span>
            <button
              className="danger small"
              disabled={action.busy}
              onClick={() =>
                action
                  .run(async () => {
                    await api.removeChildCondition(childId, cond.id);
                    linked.reload();
                  })
                  .catch(() => {})
              }
            >
              Desassociar
            </button>
          </li>
        ))}
        {linked.data?.length === 0 && <li className="empty">Nenhuma condição associada.</li>}
      </ul>
      <form
        className="row wrap"
        onSubmit={(e) => {
          e.preventDefault();
          if (!selected) return;
          action
            .run(async () => {
              await api.addChildCondition(childId, selected);
              setSelected("");
              linked.reload();
            })
            .catch(() => {});
        }}
      >
        <input
          className="grow"
          placeholder="Filtrar por nome, sigla ou código"
          value={filter}
          onChange={(e) => {
            setFilter(e.target.value);
            setSelected("");
          }}
        />
        <select value={selected} onChange={(e) => setSelected(e.target.value)}>
          <option value="">
            {available.length ? `Selecione uma condição (${available.length})...` : "Nenhuma condição encontrada"}
          </option>
          {available.map((c) => (
            <option key={c.id} value={c.id}>
              {c.system} {c.code} · {c.abbreviation ? `${c.abbreviation} · ` : ""}
              {c.name}
            </option>
          ))}
        </select>
        <button type="submit" disabled={!selected || action.busy}>
          Associar
        </button>
      </form>
    </div>
  );
}

export function ChildDetail({ id }: { id: string }) {
  const child = useAsync(() => api.getChild(id), [id]);
  const users = useAsync(() => api.childUsers(id), [id]);
  const allUsers = useAsync(() => api.listUsers(), []);
  const [editing, setEditing] = useState(false);
  const [selected, setSelected] = useState("");
  const action = useAction();

  if (child.error) {
    return (
      <section className="page">
        <Link to="/children">← Crianças</Link>
        <ErrorBox error={child.error} />
      </section>
    );
  }
  if (!child.data) return <section className="page subtitle">Carregando...</section>;
  const c = child.data;
  const linkedIds = new Set((users.data ?? []).map((u) => u.id));
  const available = (allUsers.data ?? []).filter((u) => !linkedIds.has(u.id)).sort((a, b) => a.email.localeCompare(b.email));

  return (
    <section className="page">
      <Link to="/children">← Crianças</Link>
      <header className="page-head">
        <div>
          <h1>
            {c.name} {c.nickname && <span className="subtitle">“{c.nickname}”</span>}
          </h1>
          <div className="row">
            <code className="mono">{c.id}</code>
            <CopyButton value={c.id} label="Copiar ID" />
          </div>
        </div>
        <div className="row">
          <button className="secondary" onClick={() => setEditing(true)}>
            Editar
          </button>
          <button
            className="danger"
            disabled={action.busy}
            onClick={() => {
              if (!window.confirm(`Excluir ${c.name}? Esta ação não pode ser desfeita.`)) return;
              action
                .run(async () => {
                  await api.deleteChild(c.id);
                  navigate("/children");
                })
                .catch(() => {});
            }}
          >
            Excluir
          </button>
        </div>
      </header>
      <ErrorBox error={action.error || users.error} />

      <div className="grid-2">
        <div className="card">
          <h2>Dados</h2>
          <dl className="details">
            <dt>Nascimento</dt>
            <dd>
              {formatDate(c.birth_date)} ({ageFrom(c.birth_date)} anos)
            </dd>
            <dt>Sexo</dt>
            <dd>{c.sex ? SEX_LABELS[c.sex] : "—"}</dd>
            <dt>Raça/cor</dt>
            <dd>{c.race_color ? RACE_LABELS[c.race_color] : "—"}</dd>
          </dl>
        </div>

        <div className="card">
          <h2>Usuários responsáveis</h2>
          <p className="subtitle">GET /children/&#123;id&#125;/users</p>
          <ul className="list">
            {(users.data ?? []).map((u) => (
              <li key={u.id}>
                <Link to={`/users/${u.id}`}>{u.email}</Link>
                <button
                  className="danger small"
                  disabled={action.busy}
                  onClick={() =>
                    action
                      .run(async () => {
                        await api.unlinkChildUser(c.id, u.id);
                        users.reload();
                      })
                      .catch(() => {})
                  }
                >
                  Desassociar
                </button>
              </li>
            ))}
            {users.data?.length === 0 && <li className="empty">Nenhum usuário associado.</li>}
          </ul>
          <form
            className="row"
            onSubmit={(e) => {
              e.preventDefault();
              if (!selected) return;
              action
                .run(async () => {
                  await api.linkChildUser(c.id, selected);
                  setSelected("");
                  users.reload();
                })
                .catch(() => {});
            }}
          >
            <select value={selected} onChange={(e) => setSelected(e.target.value)}>
              <option value="">Selecione um usuário...</option>
              {available.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.email}
                </option>
              ))}
            </select>
            <button type="submit" disabled={!selected || action.busy}>
              Associar
            </button>
          </form>
        </div>

        <ChildConditions childId={id} />
      </div>

      {editing && (
        <Modal title="Editar criança" onClose={() => setEditing(false)}>
          <ChildForm
            initial={c}
            submitLabel="Salvar"
            onCancel={() => setEditing(false)}
            onSubmit={async (data) => {
              if (Object.keys(data).length) await api.patchChild(c.id, data);
              setEditing(false);
              child.reload();
            }}
          />
        </Modal>
      )}
    </section>
  );
}
