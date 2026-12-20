const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://127.0.0.1:8000";

export type PostOption = { id: string; post_name: string; post_code: string };
export type ActionOption = { id: string; action_name: string };
export type PriorityOption = { id: string; priority_name: string };

export type MarkingLookups = {
  posts: PostOption[];
  actions: ActionOption[];
  priorities: PriorityOption[];
};

export type Movement = {
  id: string;
  to_post_id: string;
  to_post_name?: string | null;
  action_id: string;
  action_name?: string | null;
  priority_id: string;
  priority_name?: string | null;
  instructions?: string | null;
  movement_status?: string | null;
  assigned_at?: string | null;
  due_at?: string | null;
  received_at?: string | null;
  completed_at?: string | null;
};

export type MarkAssignment = {
  to_post_id: string;
  assigned_to_user_id?: string; // <-- ADD THIS LINE
  action_id: string;
  priority_id: string;
  instructions?: string | null;
  due_at?: string | null;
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
  return response.json() as Promise<T>;
}

export function getMarkingLookups(): Promise<MarkingLookups> {
  return request<MarkingLookups>("/api/marking/lookups");
}

export function listMovements(receiptId: string): Promise<{ items: Movement[]; count: number }> {
  return request(`/api/marking/receipts/${encodeURIComponent(receiptId)}/movements`);
}

export function markReceipt(receiptId: string, assignments: MarkAssignment[]): Promise<{ status: string; count: number }> {
  return request(`/api/marking/receipts/${encodeURIComponent(receiptId)}/mark`, {
    method: "POST",
    body: JSON.stringify({ assignments }),
  });
}