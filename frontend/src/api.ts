export type Dict = Record<string, any>;

const BASE = "/api/v1";

export class ApiError extends Error {
  status: number;
  payload: Dict;
  constructor(status: number, payload: Dict) {
    super(typeof payload?.message === "string" ? payload.message : "请求失败");
    this.status = status;
    this.payload = payload || {};
  }
}

export function currentRole(): string {
  return localStorage.getItem("evt.role") || "owner";
}

export function currentActor(): string {
  return localStorage.getItem("evt.actor") || "ui-owner";
}

export function setSession(role: string, actor: string): void {
  localStorage.setItem("evt.role", role);
  localStorage.setItem("evt.actor", actor);
}

export function eventCode(): string {
  const fromQuery = new URLSearchParams(window.location.search).get("event");
  return fromQuery || localStorage.getItem("evt.event") || "EVT-2026-DEMO";
}

export function setEventCode(code: string): void {
  localStorage.setItem("evt.event", code);
}

async function request(path: string, init: RequestInit = {}): Promise<any> {
  const headers: Record<string, string> = {
    "X-Actor-Id": currentActor(),
    "X-Actor-Role": currentRole(),
    ...(init.headers as Record<string, string> | undefined),
  };
  if (init.body && !(init.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(BASE + path, { ...init, headers });
  const text = await response.text();
  let body: any = text;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = text;
  }
  if (!response.ok) {
    throw new ApiError(response.status, body);
  }
  return body;
}

export const api = {
  get: (path: string) => request(path),
  post: (path: string, body?: unknown) =>
    request(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) }),
  put: (path: string, body?: unknown) =>
    request(path, { method: "PUT", body: JSON.stringify(body) }),
  upload: (path: string, form: FormData) => request(path, { method: "POST", body: form }),
  async download(path: string, fallbackName: string): Promise<void> {
    const response = await fetch(BASE + path, {
      headers: { "X-Actor-Id": currentActor(), "X-Actor-Role": currentRole() },
    });
    if (!response.ok) {
      const text = await response.text();
      throw new ApiError(response.status, { message: text });
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = fallbackName;
    link.click();
    URL.revokeObjectURL(url);
  },
};
