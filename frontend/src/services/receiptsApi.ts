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

export type ReceiptAttachment = {
  id: string;
  original_filename: string;
  mime_type?: string | null;
  file_extension?: string | null;
  file_size_bytes?: number | null;
  attachment_role?: string | null;
  is_primary?: boolean;
  page_count?: number | null;
  uploaded_at?: string | null;
  scan_status?: string | null;
  ocr_status?: string | null;
  document_asset_id?: string | null;
  retention_type?: 'TEMP' | 'PERM' | string | null;
  open_path?: string | null;
};

export type ReceiptDetail = {
  receipt: Receipt;
  attachments: ReceiptAttachment[];
  movements: unknown[];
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
  subcategory_id?: string | null;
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
  sender_type_id?: string | null;
  sender_name_snapshot?: string | null;
  sender_designation_snapshot?: string | null;
  sender_organization_snapshot?: string | null;
  section_id?: string | null;
  created_for_user_id?: string | null;
  assigned_post_id?: string | null;
  office_file_id?: string | null;
  category_id?: string | null;
  security_classification_id: string;
  language_id?: string | null;
  enclosure_details?: string | null;
  remarks?: string | null;
};

export type OfficeFileOption = { 
  id: string; 
  file_number: string; 
  file_title: string; 
};

export type ContactOption = { 
  id: string; 
  contact_name: string; 
  contact_rank: string | null; 
  contact_type: string; 
  organization: string | null; 
  designation: string | null; 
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

export function getReceipt(id: string): Promise<ReceiptDetail> {
  return request<ReceiptDetail>(`/api/receipts/${encodeURIComponent(id)}`);
}

export function listReceiptMaster(name: string): Promise<MasterList> {
  return request(`/api/receipts/masters/${encodeURIComponent(name)}`);
}

export function createReceipt(payload: CreateReceipt): Promise<Receipt> {
  return request<Receipt>("/api/receipts", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listOfficeFiles(): Promise<{ items: OfficeFileOption[] }> {
  return request(`/api/office-files?limit=200`);
}

export function listContactsForDropdown(): Promise<{ items: ContactOption[] }> {
  return request(`/api/contacts?active_only=true&limit=500`);
}
