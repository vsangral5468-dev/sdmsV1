const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://127.0.0.1:8000";

// ============================================================================
// TYPES
// ============================================================================

export type Receipt = {
  id: string;
  diary_number: string;
  nature_of_receipt: string;
  document_title: string;
  subject: string;
  subject_description?: string | null;
  letter_reference_number?: string | null;
  letter_date?: string | null;
  received_at?: string | null;
  diary_received_date?: string | null;
  due_date?: string | null;
  communication_type_id?: string | null;
  delivery_mode_id?: string | null;
  sender_contact_id?: string | null;
  sender_identity_type?: "CONTACT" | "INTERNAL_OFFICE" | "NONE" | null;
  sender_unit_id?: string | null;
  sender_type_id?: string | null;
  sender_name_snapshot?: string | null;
  sender_designation_snapshot?: string | null;
  sender_organization_snapshot?: string | null;
  section_id?: string | null;
  created_for_user_id?: string | null;
  assigned_post_id?: string | null;
  office_file_id?: string | null;
  category_id?: string | null;
  subcategory_id?: string | null;
  security_classification_id?: string | null;
  language_id?: string | null;
  enclosure_details?: string | null;
  remarks?: string | null;
  receipt_status?: string | null;
  created_at?: string | null;
};

export type ReceiptList = {
  items: Receipt[];
  count: number;
  limit?: number;
  offset?: number;
};

export type MasterItem = { id: string; [key: string]: unknown };
export type MasterList = { items: MasterItem[]; count: number };

export type CreateReceipt = {
  nature_of_receipt: string;
  document_title: string;
  subject: string;
  subject_description?: string | null;
  letter_reference_number?: string | null;
  letter_date?: string | null;
  received_at?: string | null;
  diary_received_date: string;
  due_date?: string | null;
  communication_type_id?: string | null;
  delivery_mode_id?: string | null;
  sender_contact_id?: string | null;
  sender_identity_type?: "CONTACT" | "INTERNAL_OFFICE" | "NONE" | null;
  sender_unit_id?: string | null;
  sender_type_id?: string | null;
  sender_name_snapshot?: string | null;
  sender_designation_snapshot?: string | null;
  sender_organization_snapshot?: string | null;
  section_id?: string | null;
  created_for_user_id?: string | null;
  assigned_post_id?: string | null;
  office_file_id?: string | null;
  category_id?: string | null;
  subcategory_id?: string | null;
  security_classification_id: string;
  language_id?: string | null;
  enclosure_details?: string | null;
  remarks?: string | null;
  purpose?: "ACTIONABLE" | "FOR_INFORMATION" | null;
};

export type OfficeFileOption = { 
  id: string; 
  file_number: string; 
  file_title: string; 
  section_name?: string;
  section_id?: string | null;
  category_id?: string | null;
  subcategory_id?: string | null;
  pertains_to_type?: string | null;
  pertains_to_name?: string | null;
  pertains_to_rank_snapshot?: string | null;
  pertains_to_org_snapshot?: string | null;
};

export type InternalOfficeOption = { id: string; name: string; code?: string | null; unit_type?: string | null };

export type ContactOption = { 
  id: string; 
  contact_name: string; 
  contact_rank: string | null; 
  contact_type: string; 
  organization: string | null; 
  designation: string | null; 
  identity_scope?: "INTERNAL" | "EXTERNAL";
};

// ============================================================================
// API HELPERS
// ============================================================================

function getToken(): string {
  const token = localStorage.getItem("smartdms_access_token");
  if (!token) throw new Error("Your login session is missing. Sign in again.");
  return token;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${getToken()}`);
  if (init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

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

// ============================================================================
// ENDPOINTS
// ============================================================================

export function listReceipts(params: { q?: string; limit?: number; offset?: number } = {}): Promise<ReceiptList> {
  const query = new URLSearchParams();
  if (params.q?.trim()) query.set("q", params.q.trim());
  query.set("limit", String(params.limit ?? 50));
  query.set("offset", String(params.offset ?? 0));
  return request<ReceiptList>(`/api/receipts?${query.toString()}`);
}

export function getReceipt(id: string): Promise<{
  receipt: Receipt; 
  attachments: unknown[]; 
  movements: unknown[];
}> {
  return request(`/api/receipts/${encodeURIComponent(id)}`);
}

export function listReceiptMaster(name: string, params: Record<string, string> = {}): Promise<{ items: MasterItem[] }> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v) qs.set(k, v);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return request(`/api/receipts/masters/${encodeURIComponent(name)}${suffix}`);
}

export function createReceipt(payload: CreateReceipt): Promise<Receipt> {
  return request<Receipt>("/api/receipts", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listOfficeFiles(sectionId?: string): Promise<{ items: OfficeFileOption[] }> {
  const params = new URLSearchParams();
  if (sectionId) params.set('section_id', sectionId);
  
  const token = localStorage.getItem('smartdms_access_token');
  const headers: Record<string, string> = {};
  if (token) headers['Authorization'] = `Bearer ${token}`;

  const response = await fetch(`${API_BASE_URL}/api/office-files?${params.toString()}`, { headers });
  if (!response.ok) throw new Error("Failed to load office files");
  return response.json();
}

export function listInternalOfficesForDak(): Promise<{ items: InternalOfficeOption[] }> {
  return request("/api/office-files/internal-offices");
}

export function listContactsForDropdown(): Promise<{ items: ContactOption[] }> {
  return request(`/api/contacts?active_only=true&limit=500`);
}
