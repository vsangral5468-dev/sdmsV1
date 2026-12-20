const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://127.0.0.1:8000";

export type MasterItem = { id: string; name: string; code?: string | null; category_id?: string | null };
export type MasterList = { items: MasterItem[]; count: number };
export type FileContact = {
  id: string; contact_name: string; contact_type?: string | null;
  organization_id?: string | null; organization?: string | null; rank_label?: string | null;
};
export type SuggestedFile = {
  id: string; file_number: string; file_title: string;
  section_name?: string | null; subject_category?: string | null; subcategory?: string | null;
  pertains_to_type?: string | null; pertains_to_contact_id?: string | null; pertains_to_unit_id?: string | null;
  pertains_to_name_snapshot?: string | null; pertains_to_rank_snapshot?: string | null; pertains_to_org_snapshot?: string | null;
  section_code3?: string | null; category_code3?: string | null; subcategory_code3?: string | null;
};
export type FileHead = { id: string; head_code: string; head_name: string; level: string; parent_id: string | null };
export type LinkedDak = { id: string; diary_number?: string | null; subject?: string | null; sender_name_snapshot?: string | null; receipt_status?: string | null; created_at?: string | null };
export type LinkedNote = { id: string; note_number?: number | null; note_type?: string | null; note_title?: string | null; note_status?: string | null; content_plain_text?: string | null; version_number?: number | null; created_at?: string | null };
export type LinkedDraft = { id: string; draft_number?: string | null; draft_title?: string | null; draft_status?: string | null; created_at?: string | null };
export type FileDocument = { id: string; original_filename: string; mime_type?: string | null; file_size_bytes?: number | null; context_type?: string | null; retention_type?: string | null; attachment_role?: string | null; es_index_status?: string | null; created_at?: string | null };

export type OfficeFile = {
  id: string; file_number: string; file_type: string; file_nature?: string | null;
  file_title: string; file_status: string;
  opened_on?: string | null; closed_on?: string | null; computer_number?: string | null;
  file_year?: number | null;
  pertains_to_type?: "NONE" | "EXTERNAL" | "INTERNAL" | null;
  pertains_to_contact_id?: string | null; pertains_to_name?: string | null; pertains_to_name_snapshot?: string | null;
  pertains_to_rank_snapshot?: string | null; pertains_to_org_snapshot?: string | null;
  section_id?: string | null; section_name?: string | null; section_code?: string | null;
  subject_category_id?: string | null; subject_category?: string | null;
  subcategory_id?: string | null; subcategory?: string | null;
  section_code3?: string | null; category_code3?: string | null; subcategory_code3?: string | null;
  security_classification_id?: string | null; security_classification?: string | null;
  language_id?: string | null; language?: string | null;
  retention_category_id?: string | null; retention_category?: string | null;
  previous_reference?: string | null; later_reference?: string | null; file_remarks?: string | null;
  linked_daks?: LinkedDak[]; linked_notes?: LinkedNote[];
  linked_drafts?: LinkedDraft[]; documents?: FileDocument[];
};
export type OfficeFileList = { items: OfficeFile[]; count: number; limit?: number; offset?: number };

export type CreateOfficeFile = {
  file_type: 'SFS' | 'Non-SFS';
  file_nature: string;
  pertains_to_contact_id?: string | null;
  pertains_to_type?: "NONE" | "EXTERNAL" | "INTERNAL" | null;
  pertains_to_unit_id?: string | null;
  section_id: string;
  subject_category_id: string;
  subcategory_id: string;
  file_number?: string | null;
  file_year?: number | null;
  file_title: string;
  computer_number?: string | null;
  opened_on: string;
  retention_category_id?: string | null;
  security_classification_id?: string | null;
  language_id?: string | null;
  previous_reference?: string | null;
  later_reference?: string | null;
  file_remarks?: string | null;
};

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
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      const text = await response.text().catch(() => "");
      if (text) detail = text;
    }
    throw new Error(detail);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function listFiles(params: {
  q?: string; status?: string; section_id?: string; category_id?: string;
  subcategory_id?: string; limit?: number; offset?: number;
} = {}): Promise<OfficeFileList> {
  const qs = new URLSearchParams();
  if (params.q?.trim()) qs.set("q", params.q.trim());
  if (params.status) qs.set("status", params.status);
  if (params.section_id) qs.set("section_id", params.section_id);
  if (params.category_id) qs.set("category_id", params.category_id);
  if (params.subcategory_id) qs.set("subcategory_id", params.subcategory_id);
  qs.set("limit", String(params.limit ?? 50));
  qs.set("offset", String(params.offset ?? 0));
  return request<OfficeFileList>(`/api/office-files?${qs.toString()}`);
}

export function getFile(id: string): Promise<{ file: OfficeFile }> {
  return request(`/api/office-files/${encodeURIComponent(id)}`);
}

export function listFileMaster(name: string, params: Record<string, string> = {}): Promise<MasterList> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v) qs.set(k, v);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return request(`/api/office-files/masters/${encodeURIComponent(name)}${suffix}`);
}

export function listFileSubcategories(categoryId: string): Promise<MasterList> {
  return request(`/api/office-files/masters/subject-subcategories?category_id=${encodeURIComponent(categoryId)}`);
}

export function listInternalOffices(): Promise<MasterList> {
  return request(`/api/office-files/internal-offices`);
}

export function getPertainsToSummary(): Promise<{ items: Array<{ pertains_to_type: string; identity_id: string; name: string; rank?: string | null; organization?: string | null; file_count: number; files: Array<{ id: string; file_number: string; file_title: string; file_status: string }> }>; count: number }> {
  return request(`/api/office-files/pertains-to/summary`);
}

export function listFileOrganizations(): Promise<MasterList> {
  return request(`/api/office-files/organizations`);
}

export function listFileContacts(organizationId?: string, identityScope?: "INTERNAL" | "EXTERNAL"): Promise<{ items: FileContact[]; count: number }> {
  const qs = new URLSearchParams();
  if (organizationId) qs.set("organization_id", organizationId);
  if (identityScope) qs.set("identity_scope", identityScope);
  return request(`/api/office-files/contacts?${qs.toString()}`);
}

export function suggestFiles(params: {
  section_id?: string; category_id?: string; subcategory_id?: string; q?: string;
} = {}): Promise<{ items: SuggestedFile[]; count: number }> {
  const qs = new URLSearchParams();
  if (params.section_id) qs.set("section_id", params.section_id);
  if (params.category_id) qs.set("category_id", params.category_id);
  if (params.subcategory_id) qs.set("subcategory_id", params.subcategory_id);
  if (params.q?.trim()) qs.set("q", params.q.trim());
  return request(`/api/office-files/suggest?${qs.toString()}`);
}

export function listFileHeads(level?: string, parentId?: string): Promise<{ items: FileHead[]; count: number }> {
  const qs = new URLSearchParams();
  if (level) qs.set("level", level);
  if (parentId) qs.set("parent_id", parentId);
  return request(`/api/office-files/file-heads?${qs.toString()}`);
}

export function createFile(payload: CreateOfficeFile): Promise<OfficeFile> {
  return request<OfficeFile>("/api/office-files", { method: "POST", body: JSON.stringify(payload) });
}
