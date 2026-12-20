const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://127.0.0.1:8000";

export interface SubcategoryItem {
  id: string;
  subcategory_name: string;
  description: string | null;
  category_id: string;
  is_active: boolean;
  parent_category_name: string;
  section_id?: string | null;
  section_name?: string | null;
}

function getToken(): string {
  const token = localStorage.getItem("smartdms_access_token");
  if (!token) throw new Error("Your login session is missing. Sign in again.");
  return token;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${getToken()}`);
  if (init.body) headers.set("Content-Type", "application/json");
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

const PREFIX = "/api/admin/master-data"; // <-- replace with your actual prefix

export function listAllSubcategories(): Promise<{ items: SubcategoryItem[]; count: number }> {
  return request<{ items: SubcategoryItem[]; count: number }>(`${PREFIX}/subcategories/list`);
}

export function addSubcategory(data: { category_id: string; subcategory_name: string; description?: string }): Promise<{ status: string }> {
  return request<{ status: string }>(`${PREFIX}/subcategories/add`, {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export function deleteSubcategory(id: string): Promise<{ status: string }> {
  return request<{ status: string }>(`${PREFIX}/subcategories/${id}`, {
    method: "DELETE",
  });
}
export function listSubcategories(categoryId: string): Promise<{ items: SubcategoryItem[]; count: number }> {
  return request<{ items: SubcategoryItem[]; count: number }>(
    `/api/receipts/subcategories?category_id=${encodeURIComponent(categoryId)}`
  );
}

// --- Document Categories & Subcategories (For Direct Uploads) ---

export interface DocCategory {
  id: string;
  category_name: string;
  category_code: string;
}

export interface DocSubcategory {
  id: string;
  category_id: string;
  subcategory_name: string;
  subcategory_code: string;
}
// --- Document Categories & Subcategories (For Direct Uploads) ---

export interface DocCategory {
  id: string;
  category_name: string;
  category_code: string;
}

export interface DocSubcategory {
  id: string;
  category_id: string;
  subcategory_name: string;
  subcategory_code: string;
}


export async function listDocCategories(token: string): Promise<{ items: DocCategory[] }> {
  // FIXED URL: Added /master-data
  const res = await fetch(`${API_BASE_URL}/api/admin/master-data/document-categories`, {
    headers: { 'Authorization': `Bearer ${token}` }
  });
  if (!res.ok) throw new Error("Failed to load document categories");
  return res.json();
}

export async function createDocCategory(token: string, data: { category_name: string; category_code: string }): Promise<DocCategory> {
  // FIXED URL: Added /master-data
  const res = await fetch(`${API_BASE_URL}/api/admin/master-data/document-categories`, {
    method: 'POST',
    headers: { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify(data)
  });
  if (!res.ok) throw new Error("Failed to create category");
  return res.json();
}

export async function listDocSubcategories(token: string, categoryId: string): Promise<{ items: DocSubcategory[] }> {
  // FIXED URL: Added /master-data
  const res = await fetch(`${API_BASE_URL}/api/admin/master-data/document-subcategories?category_id=${categoryId}`, {
    headers: { 'Authorization': `Bearer ${token}` }
  });
  if (!res.ok) throw new Error("Failed to load subcategories");
  return res.json();
}

export async function createDocSubcategory(token: string, data: { category_id: string; subcategory_name: string; subcategory_code: string }): Promise<DocSubcategory> {
  // FIXED URL: Added /master-data
  const res = await fetch(`${API_BASE_URL}/api/admin/master-data/document-subcategories`, {
    method: 'POST',
    headers: { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify(data)
  });
  if (!res.ok) throw new Error("Failed to create subcategory");
  return res.json();
}