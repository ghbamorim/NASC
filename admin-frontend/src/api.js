// Cliente HTTP da API NASC. Autenticação por cookie httpOnly (POST /auth),
// rotas de canal por header X-Channel-API-Key.

const listeners = new Set();
let history = [];

export function subscribeDebug(fn) {
  listeners.add(fn);
  fn(history);
  return () => listeners.delete(fn);
}

export function clearDebug() {
  history = [];
  listeners.forEach((fn) => fn(history));
}

function record(entry) {
  history = [entry, ...history].slice(0, 50);
  listeners.forEach((fn) => fn(history));
}

let onUnauthorized = null;
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn;
}

export class ApiError extends Error {
  constructor(status, data) {
    super(describeError(data) || `HTTP ${status}`);
    this.status = status;
    this.data = data;
  }
}

export function describeError(data) {
  if (data == null) return "";
  if (typeof data === "string") return data;
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail)) {
    return data.detail
      .map((d) => `${(d.loc ?? []).filter((l) => l !== "body").join(".")}: ${d.msg}`)
      .join("\n");
  }
  return JSON.stringify(data, null, 2);
}

/**
 * Faz uma requisição e retorna { ok, status, data, duration }.
 * Não lança erro em status HTTP != 2xx; use request() para isso.
 */
export async function raw(method, path, { body, headers = {}, binary = false, silent401 = false } = {}) {
  const options = { method, credentials: "same-origin", cache: "no-store", headers: { ...headers } };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }

  const started = performance.now();
  const entry = { id: crypto.randomUUID?.() ?? String(Math.random()), method, path, request: body ?? null, at: new Date() };

  let response;
  try {
    response = await fetch(path, options);
  } catch (error) {
    record({ ...entry, status: "Erro", duration: performance.now() - started, response: error.message });
    throw error;
  }

  let data = null;
  if (binary && response.ok) {
    data = await response.blob();
  } else {
    const text = await response.text();
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = text;
      }
    }
  }
  const duration = performance.now() - started;
  record({
    ...entry,
    status: response.status,
    duration,
    response: data instanceof Blob ? `<${data.type} ${data.size} bytes>` : data,
  });

  if (response.status === 401 && !silent401 && !headers["X-Channel-API-Key"] && onUnauthorized) {
    onUnauthorized();
  }

  return { ok: response.ok, status: response.status, data, duration };
}

export async function request(method, path, opts) {
  const result = await raw(method, path, opts);
  if (!result.ok) throw new ApiError(result.status, result.data);
  return result.data;
}

const channelHeaders = (key) => ({ "X-Channel-API-Key": key });

export const api = {
  health: () => request("GET", "/health"),

  login: (email, password) => request("POST", "/auth", { body: { email, password }, silent401: true }),
  logout: () => request("DELETE", "/auth"),

  // Usuários
  listUsers: (opts) => request("GET", "/users", opts),
  getUser: (id) => request("GET", `/users/${id}`),
  createUser: (data) => request("POST", "/users", { body: data }),
  patchUser: (id, data) => request("PATCH", `/users/${id}`, { body: data }),
  deleteUser: (id) => request("DELETE", `/users/${id}`),
  userChildren: (id) => request("GET", `/users/${id}/children`),

  // Canais do usuário
  userChannels: (id) => request("GET", `/users/${id}/channels`),
  telegramLink: (id) => request("POST", `/users/${id}/channels/telegram/link`),
  revokeChannelTokens: (id, channel) => request("DELETE", `/users/${id}/channels/${channel}/token`),
  unlinkChannel: (id, channel) => request("DELETE", `/users/${id}/channels/${channel}`),

  // Crianças
  listChildren: () => request("GET", "/children"),
  getChild: (id) => request("GET", `/children/${id}`),
  createChild: (data) => request("POST", "/children", { body: data }),
  patchChild: (id, data) => request("PATCH", `/children/${id}`, { body: data }),
  deleteChild: (id) => request("DELETE", `/children/${id}`),
  childUsers: (id) => request("GET", `/children/${id}/users`),
  linkChildUser: (childId, userId) => request("PUT", `/children/${childId}/users/${userId}`),
  unlinkChildUser: (childId, userId) => request("DELETE", `/children/${childId}/users/${userId}`),

  // Condições clínicas
  listConditions: () => request("GET", "/clinical-conditions"),
  createCondition: (data) => request("POST", "/clinical-conditions", { body: data }),
  updateCondition: (id, data) => request("PUT", `/clinical-conditions/${id}`, { body: data }),
  deleteCondition: (id) => request("DELETE", `/clinical-conditions/${id}`),
  listCategories: () => request("GET", "/clinical-conditions/categories"),
  createCategory: (data) => request("POST", "/clinical-conditions/categories", { body: data }),
  updateCategory: (id, data) => request("PUT", `/clinical-conditions/categories/${id}`, { body: data }),
  deleteCategory: (id) => request("DELETE", `/clinical-conditions/categories/${id}`),

  // Chat
  chat: (message, conversationId) =>
    raw("POST", "/chat", { body: { message, conversation_id: conversationId ?? null } }),
  channelMessage: (payload, key) =>
    raw("POST", "/channel-messages", { body: payload, headers: channelHeaders(key) }),

  // Áudio
  synthesize: (text, key) =>
    raw("POST", "/audio/synthesize", { body: { text }, headers: channelHeaders(key), binary: true }),
};
