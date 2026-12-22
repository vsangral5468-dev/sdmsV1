const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://127.0.0.1:8000";

export type Note = {
  id: string;
  note_number: number;
  note_type: string;
  note_title?: string | null;
  note_status: string;
  created_by_name?: string | null;
  created_at?: string | null;
  sent_at?: string | null;
  confirmed_at?: string | null;
  current_version_id?: string | null;
  content_plain_text?: string | null;
  content_html?: string | null;
  version_number?: number | null;
  is_finalized?: boolean;
  change_summary?: string | null;
  attachments?: NoteAttachment[];
};

export type NoteAttachment = {
  id: string;
  document_asset_id: string;
  original_filename: string;
  mime_type?: string | null;
  size_bytes?: number | null;
  description?: string | null;
  attachment_role?: string | null;
  version_number?: number | null;
};

export type NoteVersion = {
  id: string;
  version_number: number;
  content_plain_text?: string | null;
  content_html?: string | null;
  created_at?: string | null;
  change_summary?: string | null;
  is_finalized: boolean;
  created_by_name?: string | null;
  finalized_by_name?: string | null;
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

export function listNoteVersions(noteId: string): Promise<{ items: NoteVersion[]; count: number }> {
  return request(`/api/office-notes/${encodeURIComponent(noteId)}/versions`);
}

export async function uploadNoteAttachment(noteId: string, file: File): Promise<{ id: string; status?: string }> {
  const form = new FormData();
  form.append("file", file);
  form.append("context_type", "OFFICE_NOTE");
  form.append("context_id", noteId);
  form.append("retention_type", "PERM");
  form.append("index_in_search", "true");
  const response = await fetch(`${API_BASE_URL}/api/ingestion/upload-and-index`, {
    method: "POST",
    headers: { Authorization: `Bearer ${getToken()}` },
    body: form,
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : `Attachment upload failed (HTTP ${response.status}).`);
  }
  return response.json();
}

export async function downloadNoteAttachment(assetId: string, filename: string): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/ingestion/files/${encodeURIComponent(assetId)}`, {
    headers: { Authorization: `Bearer ${getToken()}` },
  });
  if (!response.ok) throw new Error(`Attachment download failed (HTTP ${response.status}).`);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}
