const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://127.0.0.1:8000";

export type Note = {
  id: string;
  note_number: number;
  note_type: string;
  note_title?: string | null;
  note_status: string;
  created_at?: string | null;
  sent_at?: string | null;
  confirmed_at?: string | null;
  current_version_id?: string | null;
  content_plain_text?: string | null;
  content_html?: string | null;
  version_number?: number | null;
  is_finalized?: boolean;
  change_summary?: string | null;
};

export type NoteList = { items: Note[]; count: number };
export type MasterItem = { id: string; name: string };
export type MasterList = { items: MasterItem[]; count: number };

function getToken(): string {
  const token = localStorage.getItem("smartdms_access_token");
  if (!token) throw new Error("Your login session is missing. Sign in again.");
  return token;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${getToken()}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { ...init, headers });
  } catch {
    throw new Error(`Cannot reach SmartDMS API at ${API_BASE_URL}. Check that the backend is running.`);
  }
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (body.detail) detail = JSON.stringify(body.detail);
    } catch {
      const bodyText = await response.text().catch(() => "");
      if (bodyText) detail = bodyText;
    }
    throw new Error(detail);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function listNotesForFile(fileId: string): Promise<NoteList> {
  return request<NoteList>(`/api/office-notes/file/${encodeURIComponent(fileId)}`);
}

export function listNoteMaster(name: string): Promise<MasterList> {
  return request<MasterList>(`/api/office-notes/masters/${encodeURIComponent(name)}`);
}

export type CreateNote = {
  office_file_id: string;
  note_type: string;
  note_title?: string | null;
  content: string;
  change_summary?: string | null;
};

export function createNote(payload: CreateNote): Promise<Note> {
  return request<Note>("/api/office-notes", { method: "POST", body: JSON.stringify(payload) });
}

export function addNoteVersion(noteId: string, payload: { content: string; change_summary?: string | null }): Promise<unknown> {
  return request(`/api/office-notes/${encodeURIComponent(noteId)}/versions`, { method: "POST", body: JSON.stringify(payload) });
}

export function sendNote(noteId: string): Promise<Note> {
  return request<Note>(`/api/office-notes/${encodeURIComponent(noteId)}/send`, { method: "POST" });
}

export function confirmNote(noteId: string): Promise<Note> {
  return request<Note>(`/api/office-notes/${encodeURIComponent(noteId)}/confirm`, { method: "POST" });
}