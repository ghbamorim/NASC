import { useState } from "react";
import { api } from "../api";
import type { ChannelLink, PatientRelationship } from "../types";
import {
  ageFrom,
  CopyButton,
  ErrorBox,
  formatDate,
  Link,
  Modal,
  navigate,
  RelationshipSelect,
  useAction,
  useAsync,
  useSession,
} from "../lib";
import { UserForm } from "./Users";

function LinkedPatients({ userId }: { userId: string }) {
  const linked = useAsync(() => api.userPatients(userId), [userId]);
  const all = useAsync(() => api.listPatients(), []);
  const [selected, setSelected] = useState("");
  const [relationship, setRelationship] = useState<PatientRelationship | "">("");
  const action = useAction();

  const linkedIds = new Set((linked.data ?? []).map((c) => c.id));
  const available = (all.data ?? []).filter((c) => !linkedIds.has(c.id));

  return (
    <div className="card">
      <h2>Pacientes associados</h2>
      <p className="subtitle">PUT/DELETE /patients/&#123;patient_id&#125;/users/&#123;user_id&#125;</p>
      <ErrorBox error={linked.error || action.error} />
      <ul className="list">
        {(linked.data ?? []).map((c) => (
          <li key={c.id}>
            <Link to={`/patients/${c.id}`}>{c.name}</Link>
            <span className="subtitle">
              {c.nickname ? `“${c.nickname}” · ` : ""}
              {ageFrom(c.birth_date)} anos
            </span>
            <RelationshipSelect
              value={c.relationship}
              disabled={action.busy}
              onChange={(value) =>
                action
                  .run(async () => {
                    await api.linkPatientUser(c.id, userId, value);
                    linked.reload();
                  })
                  .catch(() => {})
              }
            />
            <button
              className="danger small"
              disabled={action.busy}
              onClick={() =>
                action.run(async () => {
                  await api.unlinkPatientUser(c.id, userId);
                  linked.reload();
                }).catch(() => {})
              }
            >
              Desassociar
            </button>
          </li>
        ))}
        {linked.data?.length === 0 && <li className="empty">Nenhum paciente associado.</li>}
      </ul>
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          if (!selected || !relationship) return;
          action
            .run(async () => {
              await api.linkPatientUser(selected, userId, relationship);
              setSelected("");
              setRelationship("");
              linked.reload();
            })
            .catch(() => {});
        }}
      >
        <select value={selected} onChange={(e) => setSelected(e.target.value)}>
          <option value="">Selecione um paciente...</option>
          {available.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name} ({formatDate(c.birth_date)})
            </option>
          ))}
        </select>
        <RelationshipSelect value={relationship} onChange={setRelationship} />
        <button type="submit" disabled={!selected || !relationship || action.busy}>
          Associar
        </button>
      </form>
    </div>
  );
}

function Channels({ userId }: { userId: string }) {
  const channels = useAsync(() => api.userChannels(userId), [userId]);
  const [link, setLink] = useState<ChannelLink | null>(null);
  const action = useAction();
  const { setPendingChannelStart } = useSession();

  const token = link ? new URL(link.link).searchParams.get("start") : null;
  const telegram = (channels.data ?? []).find((c) => c.channel === "telegram");

  return (
    <div className="card">
      <h2>Canais</h2>
      <p className="subtitle">/users/&#123;user_id&#125;/channels</p>
      <ErrorBox error={channels.error || action.error} />
      <ul className="list">
        {(channels.data ?? []).map((c) => (
          <li key={c.id}>
            <span className="badge blue">{c.channel}</span>
            <span className="mono">external_user_id: {c.external_user_id}</span>
            <span className="subtitle">desde {formatDate(c.created_at)}</span>
          </li>
        ))}
        {channels.data?.length === 0 && <li className="empty">Nenhum canal vinculado.</li>}
      </ul>

      <div className="row wrap">
        <button
          disabled={action.busy}
          onClick={() =>
            action.run(async () => setLink(await api.telegramLink(userId))).catch(() => {})
          }
        >
          Gerar link Telegram
        </button>
        <button
          className="secondary"
          disabled={action.busy}
          onClick={() =>
            action
              .run(async () => {
                await api.revokeChannelTokens(userId, "telegram");
                setLink(null);
              })
              .catch(() => {})
          }
        >
          Revogar tokens pendentes
        </button>
        <button
          className="danger"
          disabled={action.busy || !telegram}
          onClick={() => {
            if (!window.confirm("Remover o vínculo Telegram deste usuário?")) return;
            action
              .run(async () => {
                await api.unlinkChannel(userId, "telegram");
                channels.reload();
              })
              .catch(() => {});
          }}
        >
          Desvincular Telegram
        </button>
      </div>

      {link && (
        <div className="link-box">
          <div className="row wrap">
            <code className="mono grow">{link.link}</code>
            <CopyButton value={link.link} label="Copiar link" />
          </div>
          <div className="row wrap">
            <span>
              Token: <code>{token}</code>
            </span>
            <CopyButton value={`/start ${token}`} label="Copiar /start" />
            <span className="subtitle">expira em {Math.round(link.expires_in_seconds / 60)} min</span>
          </div>
          <button
            onClick={() => {
              setPendingChannelStart(`/start ${token}`);
              navigate("/channel");
            }}
          >
            Vincular no chat de canal simulado →
          </button>
          <p className="subtitle">Não abra o link no Telegram real ao testar localmente.</p>
        </div>
      )}
    </div>
  );
}

export default function UserDetail({ id }: { id: string }) {
  const user = useAsync(() => api.getUser(id), [id]);
  const [editing, setEditing] = useState(false);
  const del = useAction();

  if (user.error) {
    return (
      <section className="page">
        <Link to="/users">← Usuários</Link>
        <ErrorBox error={user.error} />
      </section>
    );
  }
  if (!user.data) return <section className="page subtitle">Carregando...</section>;
  const u = user.data;

  return (
    <section className="page">
      <Link to="/users">← Usuários</Link>
      <header className="page-head">
        <div>
          <h1>{u.email}</h1>
          <div className="row">
            <code className="mono">{u.id}</code>
            <CopyButton value={u.id} label="Copiar ID" />
            <span className={`badge ${u.is_active ? "green" : "gray"}`}>{u.is_active ? "Ativo" : "Inativo"}</span>
          </div>
        </div>
        <div className="row">
          <button className="secondary" onClick={() => setEditing(true)}>
            Editar
          </button>
          <button
            className="danger"
            disabled={del.busy}
            onClick={() => {
              if (!window.confirm(`Excluir o usuário ${u.email}? Esta ação não pode ser desfeita.`)) return;
              del
                .run(async () => {
                  await api.deleteUser(u.id);
                  navigate("/users");
                })
                .catch(() => {});
            }}
          >
            Excluir
          </button>
        </div>
      </header>
      <ErrorBox error={del.error} />

      <div className="grid-2">
        <LinkedPatients userId={id} />
        <Channels userId={id} />
      </div>

      {editing && (
        <Modal title="Editar usuário" onClose={() => setEditing(false)}>
          <UserForm
            initial={u}
            submitLabel="Salvar"
            onCancel={() => setEditing(false)}
            onSubmit={async (data) => {
              if (Object.keys(data).length) await api.patchUser(u.id, data);
              setEditing(false);
              user.reload();
            }}
          />
        </Modal>
      )}
    </section>
  );
}
