const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://127.0.0.1:8000";

export type Task = {
  id: string;
  target_id: string;
  task_type: string;
  task_status: string;
  assigned_at: string | null;
  due_at: string | null;
  completed_at: string | null;
  task_remarks: string | null;
  assigned_to_post_id: string | null;
  assigned_post_name: string | null;
  diary_number: string | null;
  subject: string | null;
  document_title: string | null;
  sender_name_snapshot?: string | null;
  priority_name: string | null;
};

export type TaskComment = {
  id: string;
  comment_text: string;
  created_at: string;
  created_by_user_id: string | null;
  author_name: string | null;
};

export type TaskDetail = {
  task: Task;
  comments: TaskComment[];
  allowed_next: string[];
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

export function listTasks(scope: "mine" | "all" = "mine"): Promise<{ items: Task[]; count: number }> {
  return request(`/api/task-workbench/tasks?scope=${encodeURIComponent(scope)}`);
}

export function getTask(id: string): Promise<TaskDetail> {
  return request(`/api/task-workbench/tasks/${encodeURIComponent(id)}`);
}

export function addComment(id: string, comment_text: string): Promise<{ id: string; created_at: string }> {
  return request(`/api/task-workbench/tasks/${encodeURIComponent(id)}/comments`, {
    method: "POST",
    body: JSON.stringify({ comment_text }),
  });
}

export function transitionTask(id: string, new_status: string, comment_text?: string | null): Promise<{ status: string; from: string }> {
  return request(`/api/task-workbench/tasks/${encodeURIComponent(id)}/transition`, {
    method: "POST",
    body: JSON.stringify({ new_status, comment_text: comment_text || null }),
  });
}
export type MyTask = {
  task_id: string;
  receipt_id: string;
  diary_number: string;
  subject: string;
  task_status: string;
  assigned_at: string;
  due_at: string | null;
  instructions: string | null;
  assigned_by_username: string;
};

export function getMyTasks(): Promise<{ items: MyTask[]; count: number }> {
  return request<{ items: MyTask[]; count: number }>("/api/tasks/my-tasks");
}