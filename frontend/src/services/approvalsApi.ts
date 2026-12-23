const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://127.0.0.1:8000";

export type ApprovalRoute = {
  route_name: string;
  draft_nature: string | null;
  category_id: string | null;
  unit_id: string | null;
  step_count: number;
};

export type RouteStep = {
  step_number: number;
  approver_post_id: string;
  required_action: string;
  is_mandatory: boolean;
  approver_post_name: string | null;
};

export type PendingApproval = {
  id: string;
  draft_id: string;
  approval_sequence: number;
  assigned_at: string | null;
  draft_number: string;
  draft_title: string;
  draft_nature: string;
  draft_status: string;
  approver_post_name: string | null;
};

export type PostOption = { id: string; post_name: string; post_code: string };

export type SubmittableDraft = {
  id: string;
  draft_number: string;
  draft_title: string;
  draft_nature: string;
  draft_status: string;
};

export type RouteCreate = {
  route_name: string;
  draft_nature?: string | null;
  category_id?: string | null;
  unit_id?: string | null;
  steps: { approver_post_id: string; required_action?: string; is_mandatory?: boolean }[];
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

export function listRoutes(): Promise<{ items: ApprovalRoute[]; count: number }> {
  return request(`/api/approvals/routes`);
}

export function getRouteSteps(routeName: string): Promise<{ items: RouteStep[]; count: number }> {
  return request(`/api/approvals/routes/${encodeURIComponent(routeName)}/steps`);
}

export function createRoute(payload: RouteCreate): Promise<{ status: string; route_name: string; steps: number }> {
  return request(`/api/approvals/routes`, { method: "POST", body: JSON.stringify(payload) });
}

export function submitDraft(draftId: string): Promise<{ status: string; route: string; steps: number }> {
  return request(`/api/approvals/drafts/${encodeURIComponent(draftId)}/submit`, { method: "POST" });
}

export function listPending(): Promise<{ items: PendingApproval[]; count: number; note?: string }> {
  return request(`/api/approvals/pending`);
}

export function decideApproval(approvalId: string, decision: string, decision_remarks?: string | null): Promise<{ decision: string; draft_status: string }> {
  return request(`/api/approvals/${encodeURIComponent(approvalId)}/decide`, {
    method: "POST",
    body: JSON.stringify({ decision, decision_remarks: decision_remarks || null }),
  });
}

export function listPosts(): Promise<{ items: PostOption[]; count: number }> {
  return request(`/api/organization/posts`);
}

export function listSubmittableDrafts(): Promise<{ items: SubmittableDraft[]; count: number }> {
  return request(`/api/drafts?limit=200`);
}
export type DraftReview = {
  id: string; draft_number: string; draft_title: string; subject?: string | null;
  draft_status: string; draft_origin_type?: string | null; draft_nature?: string | null;
  content?: string; reference_number?: string | null; office_file_id?: string | null;
  office_file_number?: string | null; source_receipt_id?: string | null;
  source_diary_number?: string | null; work_task_id?: string | null; work_task_number?: string | number | null; work_task_title?: string | null;
  section_name?: string | null; priority_name?: string | null; priority_id?: string | null;
  pertains_to?: { id: string; name_snapshot: string; designation_snapshot?: string | null; organization_snapshot?: string | null; identity_scope: string }[];
};
export function getDraftReview(draftId: string): Promise<DraftReview> {
  return request(`/api/drafts/${encodeURIComponent(draftId)}`);
}
export function saveAdminDraftRevision(draftId: string, payload: { content: string; draft_title: string; subject: string; priority_id?: string | null }): Promise<{ id: string; status: string; updated: boolean }> {
  const body = new FormData();
  body.set("content", payload.content);
  body.set("draft_title", payload.draft_title);
  body.set("subject", payload.subject);
  body.set("priority_id", payload.priority_id ?? "");
  body.set("change_summary", "Admin revision before approval");
  return request(`/api/drafts/${encodeURIComponent(draftId)}/admin-edit`, { method: "PATCH", body });
}
