export const MENTION_LABELS = {
  PASSABLE: "Passable",
  ASSEZ_BIEN: "Assez Bien",
  BIEN: "Bien",
  TRES_BIEN: "Très Bien",
  FELICITATIONS: "Félicitations du Jury",
};

export const STATUS_LABELS = {
  BROUILLON: "Brouillon",
  EN_VALIDATION: "En validation",
  VALIDE: "Validé",
  IMPRIME: "Imprimé",
  REMIS: "Remis",
  REJETE: "Rejeté",
};

export const DIPLOMA_TYPES = [
  "DUT",
  "LICENCE",
  "MASTER",
  "DOCTORAT",
  "BTS",
  "INGENIEUR",
  "MANAGEMENT",
];

const LS_API_KEY = "ist_api_base";
const LS_TOKEN_KEY = "ist_auth_token";
const LS_USER_KEY = "ist_auth_user";
const LS_EMAIL_KEY = "ist_last_email";

function defaultApiBase() {
  if (typeof window !== "undefined" && window.location.port === "5173") {
    return "http://127.0.0.1:8000/api/v1";
  }
  return (import.meta.env.VITE_API_BASE_URL || "/api/v1").trim().replace(/\/+$/, "");
}

export function normalizeApiBase(raw) {
  let cleaned = String(raw || "").trim().replace(/\/+$/, "");
  if (!cleaned) return defaultApiBase();
  if (cleaned === "/api/v1") return cleaned;
  if (!cleaned.startsWith("/") && !/^https?:\/\//i.test(cleaned)) {
    cleaned = `https://${cleaned}`;
  }
  if (!cleaned.endsWith("/api/v1")) {
    cleaned = `${cleaned}/api/v1`;
  }
  return cleaned;
}

export function getApiBase() {
  try {
    const saved = localStorage.getItem(LS_API_KEY);
    if (saved) return normalizeApiBase(saved);
  } catch {
    // ignore storage errors
  }
  return defaultApiBase();
}

export function setApiBase(raw) {
  const normalized = normalizeApiBase(raw);
  try {
    localStorage.setItem(LS_API_KEY, normalized);
  } catch {
    // ignore
  }
  return normalized;
}

export function resetApiBase() {
  try {
    localStorage.removeItem(LS_API_KEY);
  } catch {
    // ignore
  }
  return defaultApiBase();
}

export function getServerRoot() {
  const base = getApiBase();
  if (base.startsWith("/")) {
    return typeof window !== "undefined" ? window.location.origin : "";
  }
  return base.replace(/\/api\/v1$/, "").replace(/\/+$/, "");
}

export function getLastEmail() {
  try {
    return localStorage.getItem(LS_EMAIL_KEY) || "admin@ist.edu";
  } catch {
    return "admin@ist.edu";
  }
}

export function saveLastEmail(email) {
  try {
    if (email) localStorage.setItem(LS_EMAIL_KEY, email.trim());
  } catch {
    // ignore
  }
}

export function getToken() {
  try {
    return localStorage.getItem(LS_TOKEN_KEY) || "";
  } catch {
    return "";
  }
}

export function getUser() {
  try {
    const raw = localStorage.getItem(LS_USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function saveSession(data) {
  try {
    localStorage.setItem(LS_TOKEN_KEY, data.access_token || "");
    localStorage.setItem(
      LS_USER_KEY,
      JSON.stringify({
        user_id: data.user_id,
        role: data.role,
        full_name: data.full_name,
      }),
    );
  } catch {
    // ignore
  }
}

export function updateStoredUser(partial) {
  const current = getUser() || {};
  try {
    localStorage.setItem(LS_USER_KEY, JSON.stringify({ ...current, ...partial }));
  } catch {
    // ignore
  }
}

export function clearSession() {
  try {
    localStorage.removeItem(LS_TOKEN_KEY);
    localStorage.removeItem(LS_USER_KEY);
  } catch {
    // ignore
  }
}

export function isAuthenticated() {
  return Boolean(getToken() && getUser());
}

export function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

export function formatDateFr(value) {
  if (!value) return "—";
  const str = String(value).slice(0, 10);
  const m = str.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (m) return `${m[3]}/${m[2]}/${m[1]}`;
  return str;
}

export function extractErrorMessage(body, status, statusText) {
  if (body && typeof body === "object") {
    const detail = body.detail;
    if (typeof detail === "string" && detail.trim()) return detail;
    if (Array.isArray(detail) && detail.length) {
      return detail
        .map((err) => {
          const loc = Array.isArray(err.loc) ? err.loc.join(" → ") : "";
          return loc ? `${loc}: ${err.msg}` : err.msg;
        })
        .join(" | ");
    }
    if (typeof body.message === "string" && body.message.trim()) return body.message;
  }
  return `Erreur serveur (${status}${statusText ? ` ${statusText}` : ""})`;
}

let onUnauthorizedHandler = null;
export function setOnUnauthorized(fn) {
  onUnauthorizedHandler = fn;
}

export async function apiFetch(path, options = {}) {
  const {
    method = "GET",
    body,
    headers = {},
    skipAuth = false,
    rawResponse = false,
  } = options;

  const finalHeaders = { ...headers };
  const token = getToken();
  if (!skipAuth && token) {
    finalHeaders.Authorization = `Bearer ${token}`;
  }

  const isFormData = typeof FormData !== "undefined" && body instanceof FormData;
  let finalBody = body;
  if (body !== undefined && body !== null && !isFormData && typeof body !== "string") {
    finalHeaders["Content-Type"] = finalHeaders["Content-Type"] || "application/json";
    finalBody = JSON.stringify(body);
  }

  const url = path.startsWith("http") ? path : `${getApiBase()}${path}`;
  let response;
  try {
    response = await fetch(url, {
      method,
      headers: finalHeaders,
      body: finalBody,
    });
  } catch {
    throw new Error(
      `Impossible de joindre le serveur API (${getApiBase()}). Vérifiez que l'API backend est déployée et que son URL est bien configurée.`,
    );
  }

  if (response.status === 401 && !skipAuth && path !== "/auth/login") {
    clearSession();
    if (typeof onUnauthorizedHandler === "function") {
      onUnauthorizedHandler();
    }
  }

  if (!response.ok) {
    let parsed = null;
    try {
      parsed = await response.json();
    } catch {
      parsed = null;
    }
    throw new Error(extractErrorMessage(parsed, response.status, response.statusText));
  }

  if (rawResponse) return response;

  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return response.json();
  }
  return response.text();
}

export const apiGet = (path, params) => {
  let fullPath = path;
  if (params && typeof params === "object") {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.append(k, String(v));
    });
    const q = qs.toString();
    if (q) fullPath = `${path}${path.includes("?") ? "&" : "?"}${q}`;
  }
  return apiFetch(fullPath, { method: "GET" });
};

export const apiPost = (path, body) => apiFetch(path, { method: "POST", body });
export const apiPut = (path, body) => apiFetch(path, { method: "PUT", body });
export const apiDelete = (path, body) => apiFetch(path, { method: "DELETE", body });

export function apiUpload(path, file, fieldName = "file") {
  const fd = new FormData();
  fd.append(fieldName, file);
  return apiFetch(path, { method: "POST", body: fd });
}

export async function apiDownloadBlob(path, options = {}, fallbackFilename = "telechargement") {
  const response = await apiFetch(path, { ...options, rawResponse: true });
  const blob = await response.blob();
  const disposition = response.headers.get("content-disposition") || "";
  const match = disposition.match(/filename="?([^";]+)"?/i);
  const filename = match && match[1] ? match[1] : fallbackFilename;

  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
  return filename;
}

export async function apiPreviewBlob(path, options = {}) {
  const response = await apiFetch(path, { ...options, rawResponse: true });
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  window.open(url, "_blank", "noopener,noreferrer");
  setTimeout(() => URL.revokeObjectURL(url), 60000);
  return url;
}

export function pickFiles({ accept = "*/*", multiple = false } = {}) {
  return new Promise((resolve) => {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = accept;
    input.multiple = multiple;
    input.style.display = "none";

    let settled = false;
    const finish = (files) => {
      if (settled) return;
      settled = true;
      input.remove();
      resolve(files);
    };

    input.addEventListener("change", () => {
      finish(Array.from(input.files || []));
    });
    input.addEventListener("cancel", () => finish([]));

    document.body.appendChild(input);
    input.click();
  });
}

export async function login(email, password) {
  const data = await apiFetch("/auth/login", {
    method: "POST",
    body: { email: email.trim(), password },
    skipAuth: true,
  });
  saveSession(data);
  saveLastEmail(email);
  return data;
}

export async function testHealth() {
  const response = await fetch(`${getApiBase()}/health`, {
    headers: { Accept: "application/json" },
  });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
}
