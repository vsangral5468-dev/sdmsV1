const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://127.0.0.1:8000";

export type Draft = {
  id: string;
  draft_number: string;
  draft_nature: string;
  draft_title: string;
  draft_status: string;
  reply_type_id?: string | null;
  communication_type_id?: string | null;
  language_id?: string | null;
  recipient_type_id?: string | null;
  category_id?: string | null;
  source_receipt_id?: string | null;
  office_file_id?: string | null;
  draft_format?: string | null;
  approval_required?: boolean;
  enable_multi_sign?: boolean;
  current_version_id?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  reply_type?: string | null;
  communication_type?: string | null;
  language?: string | null;
};

export type DraftVersion = {
  id: string;
  version_number: number;
  version_status: string;
  change_summary?: string | null;
  created_at?: string | null;
  created_by_user_id?: string | null;
  submitted_at?: string | null;
  approved_at?: string | null;
  is_immutable?: boolean;
  draft_content?: string | null;
  content_plain_text?: string | null;
};

export type DraftList = { items: Draft[]; count: number; limit?: number; offset?: number };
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

export function listDrafts(params: { q?: string; limit?: number; offset?: number } = {}): Promise<DraftList> {
  const query = new URLSearchParams();
  if (params.q?.trim()) query.set("q", params.q.trim());
  query.set("limit", String(params.limit ?? 50));
  query.set("offset", String(params.offset ?? 0));
  return request<DraftList>(`/api/drafts?${query.toString()}`);
}

export function getDraft(id: string): Promise<{ draft: Draft; versions: DraftVersion[] }> {
  return request(`/api/drafts/${encodeURIComponent(id)}`);
}

export function listDraftMaster(name: string): Promise<MasterList> {
  return request(`/api/drafts/masters/${encodeURIComponent(name)}`);
}

export type CreateDraft = {
  draft_nature: string;
  draft_title: string;
  reply_type_id?: string | null;
  communication_type_id?: string | null;
  language_id?: string | null;
  recipient_type_id?: string | null;
  category_id?: string | null;
  source_receipt_id?: string | null;
  office_file_id?: string | null;
  draft_format?: string;
  approval_required?: boolean;
  enable_multi_sign?: boolean;
  content?: string | null;
  change_summary?: string | null;
};

export function createDraft(payload: CreateDraft): Promise<Draft> {
  return request<Draft>("/api/drafts", { method: "POST", body: JSON.stringify(payload) });
}

export function createDraftVersion(draftId: string, payload: { content?: string | null; change_summary?: string | null }): Promise<DraftVersion> {
  return request<DraftVersion>(`/api/drafts/${encodeURIComponent(draftId)}/versions`, { method: "POST", body: JSON.stringify(payload) });
}
export type OfficeFileRef = { id: string; file_number: string; file_title: string };
export type ReceiptRef = { id: string; diary_number: string; subject: string };

export function listOfficeFiles(): Promise<{ items: OfficeFileRef[]; count: number }> {
  return request(`/api/drafts/lookup/office-files`);
}
export function listSourceReceipts(): Promise<{ items: ReceiptRef[]; count: number }> {
  return request(`/api/drafts/lookup/receipts`);
}