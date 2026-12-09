import { useMemo, useState, type ChangeEvent } from "react";
import { api } from "../api";
import type { Patient, PatientRelationship } from "../types";
import {
  ageFrom,
  CopyButton,
  ErrorBox,
  formatDate,
  Link,
  Modal,
  navigate,
  RACE_LABELS,
  RelationshipSelect,
  SEX_LABELS,
  shortId,
  useAction,
  useAsync,
} from "../lib";

const FIELDS = ["name", "birth_date", "nickname", "sex", "race_color"] as const;
type PatientField = (typeof FIELDS)[number];
type PatientData = Partial<Record<PatientField | "user_id" | "relationship", string | null>>;
const today = () => new Date().toISOString().slice(0, 10);

interface PatientFormProps {
  initial?: Patient;
  onSubmit: (data: PatientData) => Promise<void>;
  onCancel?: () => void;
  submitLabel: string;
  /** Creation also links the patient to a user (the logged-in one by default). */
  withLink?: boolean;
}

export function PatientForm({ initial, onSubmit, onCancel, submitLabel, withLink }: PatientFormProps) {
  const [userId, setUserId] = useState("");
  const [relationship, setRelationship] = useState<PatientRelationship | "">("");
  const users = useAsync(() => (withLink ? api.listUsers() : Promise.resolve([])), [withLink]);
  const [form, setForm] = useState<Record<PatientField, string>>(() => ({
    name: initial?.name ?? "",
    birth_date: initial?.birth_date ?? "",
    nickname: initial?.nickname ?? "",
    sex: initial?.sex ?? "",
    race_color: initial?.race_color ?? "",
  }));
  const { busy, error, run } = useAction();
  const set = (key: PatientField) => (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  return (
    <form
      className="form"
      onSubmit={async (e) => {
        e.preventDefault();
        const normalized: PatientData = Object.fromEntries(FIELDS.map((k) => [k, form[k].trim() || null]));
        let data = normalized;
        if (initial) {
          // PATCH: envia só o que mudou.
          data = Object.fromEntries(FIELDS.filter((k) => normalized[k] !== (initial[k] ?? null)).map((k) => [k, normalized[k]]));
        }
        if (withLink) data = { ...data, user_id: userId || null, relationship: relationship || null };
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
      {withLink && (
        <div className="grid-2 tight">
          <label>
            Usuário associado
            <select value={userId} onChange={(e) => setUserId(e.target.value)}>
              <option value="">Eu (usuário logado)</option>
              {(users.data ?? []).map((u) => (
                <option key={u.id} value={u.id}>
                  {u.email}
                </option>
              ))}
            </select>
          </label>
          <label>
            Vínculo
            <RelationshipSelect value={relationship} onChange={setRelationship} />
          </label>
        </div>
      )}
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

export default function Patients() {
  const patients = useAsync(() => api.listPatients(), []);
  const [creating, setCreating] = useState(false);
  const [filter, setFilter] = useState("");

  const visible = useMemo(() => {
    const term = filter.trim().toLowerCase();
    return (patients.data ?? [])
      .filter(
        (c) =>
          !term ||
          c.name.toLowerCase().includes(term) ||
          (c.nickname ?? "").toLowerCase().includes(term) ||
          c.id.includes(term),
      )
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [patients.data, filter]);

  return (
    <section className="page">
      <header className="page-head">
        <div>
          <h1>Pacientes</h1>
          <p className="subtitle">GET/POST /patients</p>
        </div>
        <div className="row">
          <input className="search" placeholder="Filtrar por nome, apelido ou ID" value={filter} onChange={(e) => setFilter(e.target.value)} />
          <button className="secondary" onClick={patients.reload}>
            Atualizar
          </button>
          <button onClick={() => setCreating(true)}>Novo paciente</button>
        </div>
      </header>

      <ErrorBox error={patients.error} />
      {patients.loading && !patients.data ? (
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
              <tr key={c.id} className="clickable" onClick={() => navigate(`/patients/${c.id}`)}>
                <td>
                  <Link to={`/patients/${c.id}`} onClick={(e) => e.stopPropagation()}>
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
                  Nenhum paciente encontrado.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      )}

      {creating && (
        <Modal title="Novo paciente" onClose={() => setCreating(false)}>
          <PatientForm
            withLink
            submitLabel="Criar"
            onCancel={() => setCreating(false)}
            onSubmit={async (data) => {
              const patient = await api.createPatient(data);
              setCreating(false);
              navigate(`/patients/${patient.id}`);
            }}
          />
        </Modal>
      )}
    </section>
  );
}

function PatientConditions({ patientId }: { patientId: string }) {
  const linked = useAsync(() => api.patientConditions(patientId), [patientId]);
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
      <p className="subtitle">PUT/DELETE /patients/&#123;id&#125;/conditions/&#123;condition_id&#125;</p>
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
                    await api.removePatientCondition(patientId, cond.id);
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
              await api.addPatientCondition(patientId, selected);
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

export function PatientDetail({ id }: { id: string }) {
  const patient = useAsync(() => api.getPatient(id), [id]);
  const users = useAsync(() => api.patientUsers(id), [id]);
  const allUsers = useAsync(() => api.listUsers(), []);
  const [editing, setEditing] = useState(false);
  const [selected, setSelected] = useState("");
  const [relationship, setRelationship] = useState<PatientRelationship | "">("");
  const action = useAction();

  if (patient.error) {
    return (
      <section className="page">
        <Link to="/patients">← Pacientes</Link>
        <ErrorBox error={patient.error} />
      </section>
    );
  }
  if (!patient.data) return <section className="page subtitle">Carregando...</section>;
  const c = patient.data;
  const linkedIds = new Set((users.data ?? []).map((u) => u.id));
  const available = (allUsers.data ?? []).filter((u) => !linkedIds.has(u.id)).sort((a, b) => a.email.localeCompare(b.email));

  return (
    <section className="page">
      <Link to="/patients">← Pacientes</Link>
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
                  await api.deletePatient(c.id);
                  navigate("/patients");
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
          <p className="subtitle">GET /patients/&#123;id&#125;/users</p>
          <ul className="list">
            {(users.data ?? []).map((u) => (
              <li key={u.id}>
                <Link to={`/users/${u.id}`}>{u.email}</Link>
                <RelationshipSelect
                  value={u.relationship}
                  disabled={action.busy}
                  onChange={(value) =>
                    action
                      .run(async () => {
                        await api.linkPatientUser(c.id, u.id, value);
                        users.reload();
                      })
                      .catch(() => {})
                  }
                />
                <button
                  className="danger small"
                  disabled={action.busy}
                  onClick={() =>
                    action
                      .run(async () => {
                        await api.unlinkPatientUser(c.id, u.id);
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
              if (!selected || !relationship) return;
              action
                .run(async () => {
                  await api.linkPatientUser(c.id, selected, relationship);
                  setSelected("");
                  setRelationship("");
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
            <RelationshipSelect value={relationship} onChange={setRelationship} />
            <button type="submit" disabled={!selected || !relationship || action.busy}>
              Associar
            </button>
          </form>
        </div>

        <PatientConditions patientId={id} />
      </div>

      {editing && (
        <Modal title="Editar paciente" onClose={() => setEditing(false)}>
          <PatientForm
            initial={c}
            submitLabel="Salvar"
            onCancel={() => setEditing(false)}
            onSubmit={async (data) => {
              if (Object.keys(data).length) await api.patchPatient(c.id, data);
              setEditing(false);
              patient.reload();
            }}
          />
        </Modal>
      )}
    </section>
  );
}
