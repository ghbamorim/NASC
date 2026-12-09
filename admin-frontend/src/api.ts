// Cliente HTTP da API NASC. Autenticação por cookie httpOnly (POST /auth),
// rotas de canal por header X-Channel-API-Key.

import type {
  ChannelLink,
  ChannelMessagePayload,
  ChannelMessageResponse,
  ChatResponse,
  LinkedPatient,
  LinkedUser,
  Patient,
  PatientRelationship,
  PatientCondition,
  ClinicalCondition,
  ConditionCategory,
  User,
  UserChannel,
} from "./types";

export interface DebugEntry {
  id: string;
  method: string;
  path: string;
  request: unknown;
  at: Date;
  status: number | "Erro";
  duration: number;
  response: unknown;
}

type DebugListener = (entries: DebugEntry[]) => void;

const listeners = new Set<DebugListener>();
let history: DebugEntry[] = [];

export function subscribeDebug(fn: DebugListener) {
  listeners.add(fn);
  fn(history);
  return () => {
    listeners.delete(fn);
  };
}

export function clearDebug() {
  history = [];
  listeners.forEach((fn) => fn(history));
}

function record(entry: DebugEntry) {
  history = [entry, ...history].slice(0, 50);
  listeners.forEach((fn) => fn(history));
}

let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

export class ApiError extends Error {
  status: number;
  data: unknown;

  constructor(status: number, data: unknown) {
    super(describeError(data) || `HTTP ${status}`);
    this.status = status;
    this.data = data;
  }
}

interface ValidationIssue {
  loc?: (string | number)[];
  msg: string;
}

export function describeError(data: unknown): string {
  if (data == null) return "";
  if (typeof data === "string") return data;
  const detail = (data as { detail?: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return (detail as ValidationIssue[])
      .map((d) => `${(d.loc ?? []).filter((l) => l !== "body").join(".")}: ${d.msg}`)
      .join("\n");
  }
  return JSON.stringify(data, null, 2);
}

export interface RequestOptions {
  body?: unknown;
  headers?: Record<string, string>;
  binary?: boolean;
  silent401?: boolean;
}

export interface RawResult<T = unknown> {
  ok: boolean;
  status: number;
  data: T;
  duration: number;
}

/**
 * Faz uma requisição e retorna { ok, status, data, duration }.
 * Não lança erro em status HTTP != 2xx; use request() para isso.
 * T descreve o corpo esperado em caso de sucesso.
 */
export async function raw<T = unknown>(
  method: string,
  path: string,
  { body, headers = {}, binary = false, silent401 = false }: RequestOptions = {},
): Promise<RawResult<T>> {
  const requestHeaders: Record<string, string> = { ...headers };
  const options: RequestInit = { method, credentials: "same-origin", cache: "no-store", headers: requestHeaders };
  if (body !== undefined) {
    requestHeaders["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }

  const started = performance.now();
  const entry = { id: crypto.randomUUID?.() ?? String(Math.random()), method, path, request: body ?? null, at: new Date() };

  let response: Response;
  try {
    response = await fetch(path, options);
  } catch (error) {
    record({ ...entry, status: "Erro", duration: performance.now() - started, response: (error as Error).message });
    throw error;
  }

  let data: unknown = null;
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

  return { ok: response.ok, status: response.status, data: data as T, duration };
}

export async function request<T = unknown>(method: string, path: string, opts?: RequestOptions): Promise<T> {
  const result = await raw<T>(method, path, opts);
  if (!result.ok) throw new ApiError(result.status, result.data);
  return result.data;
}

const channelHeaders = (key: string) => ({ "X-Channel-API-Key": key });

type Body = Record<string, unknown>;

export const api = {
  health: () => request<{ status: string }>("GET", "/health"),

  login: (email: string, password: string) =>
    request("POST", "/auth", { body: { email, password }, silent401: true }),
  logout: () => request("DELETE", "/auth"),

  // Usuários
  listUsers: (opts?: RequestOptions) => request<User[]>("GET", "/users", opts),
  getUser: (id: string) => request<User>("GET", `/users/${id}`),
  createUser: (data: Body) => request<User>("POST", "/users", { body: data }),
  patchUser: (id: string, data: Body) => request<User>("PATCH", `/users/${id}`, { body: data }),
  deleteUser: (id: string) => request("DELETE", `/users/${id}`),
  userPatients: (id: string) => request<LinkedPatient[]>("GET", `/users/${id}/patients`),

  // Canais do usuário
  userChannels: (id: string) => request<UserChannel[]>("GET", `/users/${id}/channels`),
  telegramLink: (id: string) => request<ChannelLink>("POST", `/users/${id}/channels/telegram/link`),
  revokeChannelTokens: (id: string, channel: string) => request("DELETE", `/users/${id}/channels/${channel}/token`),
  unlinkChannel: (id: string, channel: string) => request("DELETE", `/users/${id}/channels/${channel}`),

  // Pacientes
  listPatients: () => request<Patient[]>("GET", "/patients"),
  getPatient: (id: string) => request<Patient>("GET", `/patients/${id}`),
  createPatient: (data: Body) => request<Patient>("POST", "/patients", { body: data }),
  patchPatient: (id: string, data: Body) => request<Patient>("PATCH", `/patients/${id}`, { body: data }),
  deletePatient: (id: string) => request("DELETE", `/patients/${id}`),
  patientUsers: (id: string) => request<LinkedUser[]>("GET", `/patients/${id}/users`),
  linkPatientUser: (patientId: string, userId: string, relationship: PatientRelationship) =>
    request("PUT", `/patients/${patientId}/users/${userId}`, { body: { relationship } }),
  unlinkPatientUser: (patientId: string, userId: string) => request("DELETE", `/patients/${patientId}/users/${userId}`),
  patientConditions: (id: string) => request<PatientCondition[]>("GET", `/patients/${id}/conditions`),
  addPatientCondition: (patientId: string, conditionId: string) =>
    request<PatientCondition>("PUT", `/patients/${patientId}/conditions/${conditionId}`),
  removePatientCondition: (patientId: string, conditionId: string) =>
    request("DELETE", `/patients/${patientId}/conditions/${conditionId}`),

  // Condições clínicas
  listConditions: () => request<ClinicalCondition[]>("GET", "/clinical-conditions"),
  createCondition: (data: Body) => request<ClinicalCondition>("POST", "/clinical-conditions", { body: data }),
  updateCondition: (id: string, data: Body) =>
    request<ClinicalCondition>("PUT", `/clinical-conditions/${id}`, { body: data }),
  deleteCondition: (id: string) => request("DELETE", `/clinical-conditions/${id}`),
  listCategories: () => request<ConditionCategory[]>("GET", "/clinical-conditions/categories"),
  createCategory: (data: Body) =>
    request<ConditionCategory>("POST", "/clinical-conditions/categories", { body: data }),
  updateCategory: (id: string, data: Body) =>
    request<ConditionCategory>("PUT", `/clinical-conditions/categories/${id}`, { body: data }),
  deleteCategory: (id: string) => request("DELETE", `/clinical-conditions/categories/${id}`),

  // Chat
  chat: (message: string, conversationId: string | null) =>
    raw<ChatResponse>("POST", "/chat", { body: { message, conversation_id: conversationId ?? null } }),
  channelMessage: (payload: ChannelMessagePayload, key: string) =>
    raw<ChannelMessageResponse>("POST", "/channel-messages", { body: payload, headers: channelHeaders(key) }),

  // Áudio
  synthesize: (text: string, key: string) =>
    raw<Blob>("POST", "/audio/synthesize", { body: { text }, headers: channelHeaders(key), binary: true }),
};
