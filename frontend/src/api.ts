const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

export type LoginResponse = {
  access_token: string;
  token_type: string;
};

export type DocumentRecord = {
  id: string;
  registry_number: string;
  title: string;
  description?: string | null;
  classification?: string;
  status?: string;
  created_at?: string;
  updated_at?: string;
  current_version_id?: string | null;
};

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string,
): Promise<T> {
  const headers = new Headers(options.headers);

  if (token) headers.set("Authorization", `Bearer ${token}`);

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    const message = await response.text();
    throw new Error(`API ${response.status}: ${message}`);
  }

  return response.json() as Promise<T>;
}

export async function login(
  username: string,
  password: string,
): Promise<LoginResponse> {
  const body = new URLSearchParams({ username, password });

  return request<LoginResponse>("/auth/login", {
    method: "POST",
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body,
  });
}

export function getCurrentUser(token: string) {
  return request<Record<string, unknown>>("/auth/me", {}, token);
}

export function getDocuments(token: string) {
  return request<DocumentRecord[]>("/documents", {}, token);
}

export async function uploadDocument(
  token: string,
  file: File,
  metadata: {
    registry_number: string;
    title: string;
    description?: string;
    classification?: string;
  },
) {
  const body = new FormData();
  body.append("file", file);
  body.append("registry_number", metadata.registry_number);
  body.append("title", metadata.title);
  body.append("description", metadata.description ?? "");
  body.append("classification", metadata.classification ?? "internal");

  return request<Record<string, unknown>>(
    "/documents/upload",
    { method: "POST", body },
    token,
  );
}
