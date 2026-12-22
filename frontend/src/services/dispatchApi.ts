const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://127.0.0.1:8000";

export type ApprovedDraft = {
  id: string;
  draft_number: string;
  draft_title: string;
  draft_status: string;
  current_version_id: string | null;
};

export type DispatchMode = { id: string; mode_name: string };
export type AssetOption = { id: string; title: string };
export type DispatchUser = { id: string; display_name: string };

export type DispatchLookups = {
  approved_drafts: ApprovedDraft[];
  dispatch_modes: DispatchMode[];
  assets: AssetOption[];
  users: DispatchUser[];
};

export type DispatchRecipientInput = {
  recipient_name_snapshot: string;
  recipient_address_snapshot?: string | null;
  delivery_mode: string;
  tracking_number?: string | null;
};

export type CreateDispatch = {
  draft_id: string;
  draft_version_id: string;
  issued_asset_id: string;
  dispatch_mode: string;
  delivery_mode_id?: string | null;
  delivery_reference?: string | null;
  delivery_remarks?: string | null;
  recipients: DispatchRecipientInput[];
};

export type DispatchRow = {
  id: string;
  dispatch_id?: string | null;
  dispatch_number: string;
  dispatch_mode: string;
  dispatch_status: string;
  dispatched_at: string | null;
  delivery_reference: string | null;
  delivery_status: string | null;
  draft_number: string | null;
  draft_title: string | null;
  recipient_count: number;
  communication_number?: string | null;
  communication_date?: string | null;
  communication_date_is_manual?: boolean;
  received_mode?: string | null;
  received_date?: string | null;
  assigned_to_user_id?: string | null;
  disposed_by_user_id?: string | null;
  assigned_to_name?: string | null;
  disposed_by_name?: string | null;
  disposed_date?: string | null;
  reference_no?: string | null;
  previous_reference_no?: string | null;
  remarks?: string | null;
  communication_type_name?: string | null;
  subject?: string | null;
  file_number?: string | null;
  file_title?: string | null;
  file_name_snapshot?: string | null;
  diary_number?: string | null;
  diary_received_date?: string | null;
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

export function getDispatchLookups(): Promise<DispatchLookups> {
  return request<DispatchLookups>("/api/dispatch/lookups");
}

export function listDispatches(q?: string): Promise<{ items: DispatchRow[]; count: number }> {
  const query = new URLSearchParams();
  if (q?.trim()) query.set("q", q.trim());
  query.set("limit", "100");
  return request(`/api/dispatch/register?${query.toString()}`);
}

export function getDispatch(id: string): Promise<{ dispatch: Record<string, unknown>; recipients: Record<string, unknown>[] }> {
  return request(`/api/dispatch/${encodeURIComponent(id)}`);
}

export function createDispatch(payload: CreateDispatch): Promise<{ id: string; dispatch_number: string; recipient_count: number }> {
  return request("/api/dispatch", { method: "POST", body: JSON.stringify(payload) });
}
export type DispatchRegisterUpdate = {
  communication_number?: string | null;
  communication_date?: string | null;
  received_mode?: string | null;
  received_date?: string | null;
  assigned_to_user_id?: string | null;
  disposed_by_user_id?: string | null;
  disposed_date?: string | null;
  reference_no?: string | null;
  previous_reference_no?: string | null;
  remarks?: string | null;
};

export function updateDispatchRegister(id: string, payload: DispatchRegisterUpdate): Promise<{ id: string; updated: boolean }> {
  return request(`/api/dispatch/register/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(payload) });
}

export function deleteDispatchRegisterEntry(id: string): Promise<{ id: string; deleted: boolean }> {
  return request(`/api/dispatch/register/${encodeURIComponent(id)}`, { method: "DELETE" });
}
