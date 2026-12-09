import { useMemo, useState, type ChangeEvent } from "react";
import { api } from "../api";
import { ErrorBox, Modal, useAction, useAsync } from "../lib";
import type { ClinicalCondition, ConditionCategory } from "../types";

const CODE_SYSTEMS = ["CID-10", "CID-11"];
const nullIfBlank = (v: string) => (v.trim() === "" ? null : v.trim());

type ConditionData = Omit<ClinicalCondition, "id">;

interface ConditionFormProps {
  initial: ClinicalCondition | null;
  categories: ConditionCategory[];
  onSubmit: (data: ConditionData) => Promise<void>;
  onCancel: () => void;
  onDelete?: () => Promise<void>;
}

function ConditionForm({ initial, categories, onSubmit, onCancel, onDelete }: ConditionFormProps) {
  const [form, setForm] = useState(() => ({
    system: initial?.system ?? CODE_SYSTEMS[0],
    code: initial?.code ?? "",
    name: initial?.name ?? "",
    abbreviation: initial?.abbreviation ?? "",
    category_id: initial?.category_id ?? categories[0]?.id ?? "",
    guidance: initial?.guidance ?? "",
    guidance_source: initial?.guidance_source ?? "",
    is_active: initial?.is_active ?? true,
  }));
  const { busy, error, run } = useAction();
  type TextField = Exclude<keyof typeof form, "is_active">;
  const set =
    (key: TextField) => (e: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
      setForm((f) => ({ ...f, [key]: e.target.value }));

  return (
    <form
      className="form"
      onSubmit={async (e) => {
        e.preventDefault();
        const data: ConditionData = {
          ...form,
          code: form.code.trim(),
          name: form.name.trim(),
          abbreviation: nullIfBlank(form.abbreviation),
          guidance: nullIfBlank(form.guidance),
          guidance_source: nullIfBlank(form.guidance_source),
        };
        await run(() => onSubmit(data)).catch(() => {});
      }}
    >
      <div className="grid-2 tight">
        <label>
          Classificação
          <select value={form.system} onChange={set("system")}>
            {CODE_SYSTEMS.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        <label>
          Código
          <input required maxLength={20} value={form.code} onChange={set("code")} />
        </label>
        <label>
          Sigla
          <input maxLength={20} value={form.abbreviation} onChange={set("abbreviation")} />
        </label>
        <label>
          Categoria
          <select required value={form.category_id} onChange={set("category_id")}>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <label>
        Nome
        <input required maxLength={255} value={form.name} onChange={set("name")} />
      </label>
      <label>
        Orientação para o modelo
        <textarea rows={10} value={form.guidance} onChange={set("guidance")} />
      </label>
      <label>
        Fonte da orientação
        <input maxLength={500} value={form.guidance_source} onChange={set("guidance_source")} />
      </label>
      <label className="row">
        <input
          type="checkbox"
          checked={form.is_active}
          onChange={(e) => setForm((f) => ({ ...f, is_active: e.target.checked }))}
        />
        Ativa
      </label>

      <ErrorBox error={error} />
      <div className="form-actions">
        {onDelete && (
          <button
            type="button"
            className="danger"
            disabled={busy}
            onClick={() => {
              if (window.confirm(`Excluir ${initial?.system} ${initial?.code}? Esta ação não pode ser desfeita.`)) {
                run(onDelete).catch(() => {});
              }
            }}
          >
            Excluir
          </button>
        )}
        <button type="button" className="secondary" onClick={onCancel}>
          Cancelar
        </button>
        <button type="submit" disabled={busy}>
          {busy ? "Salvando..." : "Salvar"}
        </button>
      </div>
    </form>
  );
}

interface CategoriesProps {
  categories: ConditionCategory[];
  onChange: () => void;
}

function Categories({ categories, onChange }: CategoriesProps) {
  const [draft, setDraft] = useState({ slug: "", name: "" });
  const [editing, setEditing] = useState<ConditionCategory | null>(null);
  const { busy, error, run } = useAction();
  const act = (fn: () => Promise<unknown>) =>
    run(async () => {
      await fn();
      onChange();
    }).catch(() => {});

  return (
    <div className="form">
      <ul className="list">
        {categories.map((c) =>
          editing?.id === c.id ? (
            <li key={c.id}>
              <input value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} />
              <input value={editing.slug} onChange={(e) => setEditing({ ...editing, slug: e.target.value })} />
              <button
                className="small"
                disabled={busy}
                onClick={() =>
                  act(async () => {
                    await api.updateCategory(c.id, { slug: editing.slug.trim(), name: editing.name.trim() });
                    setEditing(null);
                  })
                }
              >
                Salvar
              </button>
            </li>
          ) : (
            <li key={c.id}>
              <span>
                {c.name} <span className="subtitle mono">{c.slug}</span>
              </span>
              <span className="row">
                <button className="secondary small" onClick={() => setEditing(c)}>
                  Editar
                </button>
                <button
                  className="danger small"
                  disabled={busy}
                  onClick={() => window.confirm(`Excluir a categoria ${c.name}?`) && act(() => api.deleteCategory(c.id))}
                >
                  Excluir
                </button>
              </span>
            </li>
          ),
        )}
      </ul>
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          act(async () => {
            await api.createCategory({ slug: draft.slug.trim(), name: draft.name.trim() });
            setDraft({ slug: "", name: "" });
          });
        }}
      >
        <input required placeholder="Nome" maxLength={100} value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
        <input
          required
          placeholder="slug"
          maxLength={50}
          pattern="[a-z0-9]+([_\-][a-z0-9]+)*"
          value={draft.slug}
          onChange={(e) => setDraft({ ...draft, slug: e.target.value })}
        />
        <button type="submit" disabled={busy}>
          Adicionar
        </button>
      </form>
      <ErrorBox error={error} />
    </div>
  );
}

export default function Conditions() {
  const conditions = useAsync(() => api.listConditions(), []);
  const categories = useAsync(() => api.listCategories(), []);
  // null: fechado; {}: nova condição; objeto: edição.
  const [editing, setEditing] = useState<Partial<ClinicalCondition> | null>(null);
  const [managingCategories, setManagingCategories] = useState(false);
  const [filter, setFilter] = useState("");

  const categoryNames = useMemo(
    () => Object.fromEntries((categories.data ?? []).map((c) => [c.id, c.name])),
    [categories.data],
  );
  const visible = useMemo(() => {
    const term = filter.trim().toLowerCase();
    return (conditions.data ?? []).filter(
      (c) =>
        !term ||
        c.name.toLowerCase().includes(term) ||
        c.code.toLowerCase().includes(term) ||
        (c.abbreviation ?? "").toLowerCase().includes(term),
    );
  }, [conditions.data, filter]);

  const close = () => setEditing(null);
  const saved = () => {
    close();
    conditions.reload();
  };

  return (
    <section className="page">
      <header className="page-head">
        <div>
          <h1>Condições clínicas</h1>
          <p className="subtitle">GET/POST /clinical-conditions</p>
        </div>
        <div className="row">
          <input className="search" placeholder="Filtrar por nome, sigla ou código" value={filter} onChange={(e) => setFilter(e.target.value)} />
          <button className="secondary" onClick={conditions.reload}>
            Atualizar
          </button>
          <button className="secondary" onClick={() => setManagingCategories(true)}>
            Categorias
          </button>
          <button disabled={!categories.data?.length} onClick={() => setEditing({})}>
            Nova condição
          </button>
        </div>
      </header>

      <ErrorBox error={conditions.error || categories.error} />
      {conditions.loading && !conditions.data ? (
        <p className="subtitle">Carregando...</p>
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th>Classificação</th>
              <th>Código</th>
              <th>Nome</th>
              <th>Sigla</th>
              <th>Categoria</th>
              <th>Orientação</th>
              <th>Ativa</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((c) => (
              <tr key={c.id} className="clickable" onClick={() => setEditing(c)}>
                <td>{c.system}</td>
                <td className="mono">{c.code}</td>
                <td>{c.name}</td>
                <td>{c.abbreviation ?? "—"}</td>
                <td>{categoryNames[c.category_id] ?? "—"}</td>
                <td>{c.guidance ? "Sim" : "—"}</td>
                <td>{c.is_active ? "Sim" : "Não"}</td>
              </tr>
            ))}
            {visible.length === 0 && (
              <tr>
                <td colSpan={7} className="empty">
                  Nenhuma condição encontrada.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      )}

      {editing && (
        <Modal title={editing.id ? "Editar condição" : "Nova condição"} onClose={close}>
          <ConditionForm
            initial={editing.id ? (editing as ClinicalCondition) : null}
            categories={categories.data ?? []}
            onCancel={close}
            onSubmit={async (data) => {
              if (editing.id) await api.updateCondition(editing.id, data);
              else await api.createCondition(data);
              saved();
            }}
            onDelete={
              editing.id
                ? async () => {
                    await api.deleteCondition(editing.id!);
                    saved();
                  }
                : undefined
            }
          />
        </Modal>
      )}

      {managingCategories && (
        <Modal title="Categorias" onClose={() => setManagingCategories(false)}>
          <Categories categories={categories.data ?? []} onChange={categories.reload} />
        </Modal>
      )}
    </section>
  );
}
