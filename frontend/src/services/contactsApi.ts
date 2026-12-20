const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://127.0.0.1:8000";

// ============================================================================
// TYPES
// ============================================================================

export type Contact = {
  id: string;
  contact_name: string;
  contact_rank: string | null;
  contact_type: string;
  organization: string | null;
  designation: string | null;
  address: string | null;
  phone: string | null;
  email: string | null;
  is_active: boolean;
  // New fields from the updated backend
  organization_id?: string | null;
  rank_id?: string | null;
  organization_name?: string | null;
  rank_name?: string | null;
  identity_scope?: "INTERNAL" | "EXTERNAL";
  organization_unit_id?: string | null;
  internal_unit_name?: string | null;
};

export type ContactType = { id: string; name: string };

export type OrganizationOption = {
  id: string;
  name: string;
  code?: string;
};

export type RankOption = {
  id: string;
  name: string;
  code?: string;
};

export type CreateContact = {
  contact_name: string;
  contact_rank?: string | null;
  contact_type: string;
  organization?: string | null;
  designation?: string | null;
  organization_id?: string | null;
  rank_id?: string | null;
  address?: string | null;
  phone?: string | null;
  email?: string | null;
  identity_scope?: "INTERNAL" | "EXTERNAL";
  organization_unit_id?: string | null;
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
      const text = await response.text().catch(() => "");
      if (text) detail = text;
    }
    throw new Error(detail);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

// ============================================================================
// ENDPOINTS
// ============================================================================

/** List all contacts with optional search and type filter */
export function listContacts(params: { q?: string; contact_type?: string; identity_scope?: "INTERNAL" | "EXTERNAL"; active_only?: boolean } = {}): Promise<{ items: Contact[]; count: number }> {
  const query = new URLSearchParams();
  if (params.q?.trim()) query.set("q", params.q.trim());
  if (params.contact_type) query.set("contact_type", params.contact_type);
  if (params.identity_scope) query.set("identity_scope", params.identity_scope);
  if (params.active_only === false) query.set("active_only", "false");
  query.set("limit", "200");
  return request(`/api/contacts?${query.toString()}`);
}

/** Get a single contact by ID */
export function getContact(id: string): Promise<{ contact: Contact }> {
  return request(`/api/contacts/${encodeURIComponent(id)}`);
}

/** Create a new contact */
export function createContact(payload: CreateContact): Promise<Contact> {
  return request<Contact>("/api/contacts", { method: "POST", body: JSON.stringify(payload) });
}

/** Update an existing contact */
export function updateContact(id: string, payload: Partial<CreateContact> & { is_active?: boolean }): Promise<{ status: string }> {
  return request(`/api/contacts/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(payload) });
}

/** Deactivate a contact (soft delete) */
export function deactivateContact(id: string): Promise<{ status: string }> {
  return request(`/api/contacts/${encodeURIComponent(id)}/deactivate`, { method: "POST" });
}

/** List all contact types (from sender_types master) */
export function listContactTypes(): Promise<{ items: ContactType[]; count: number }> {
  return request("/api/contacts/types");
}

/** List all organizations for the Organization dropdown */
export function listOrganizations(): Promise<{ items: OrganizationOption[]; count: number }> {
  return request("/api/contacts/organizations");
}

/** List all ranks for the Rank dropdown */
export function listRanks(): Promise<{ items: RankOption[]; count: number }> {
  return request("/api/contacts/ranks");
}