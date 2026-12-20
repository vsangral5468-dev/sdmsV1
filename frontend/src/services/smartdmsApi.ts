import type { DocumentRecord, UploadMetadata, UserInfo } from '../types';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? 'http://127.0.0.1:8000';

async function request<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  const headers = new Headers(options.headers);
  
  // Robust token retrieval: use the passed prop, but fallback to localStorage if it's empty
  const authToken = (token && token.trim()) || localStorage.getItem('smartdms_access_token');
  if (authToken) {
    headers.set('Authorization', `Bearer ${authToken}`);
  }
  
  // Automatically set Content-Type for JSON payloads
  if (options.body && typeof options.body === 'string') {
    headers.set('Content-Type', 'application/json');
  }
  
  const response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });
  
  if (!response.ok) {
    let detail: string;
    try {
      const body = await response.json();
      detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      detail = await response.text().catch(() => '');
    }
    throw new Error(`API ${response.status}${detail ? `: ${detail}` : ''}`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export async function login(username: string, password: string): Promise<{ access_token: string; token_type: string }> {
  const body = new URLSearchParams({ username, password });
  return request('/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body });
}
export function getCurrentUser(token: string): Promise<UserInfo> {
  return request<UserInfo>('/auth/me', {}, token);
}
export function refreshAccessToken(token: string): Promise<{ access_token: string; token_type: string; expires_in: number }> {
  return request('/auth/refresh', { method: 'POST' }, token);
}
export async function getDocuments(token: string): Promise<DocumentRecord[]> {
  const result = await request<DocumentRecord[] | { items?: DocumentRecord[]; results?: DocumentRecord[] }>('/documents', {}, token);
  if (Array.isArray(result)) return result;
  return result.items ?? result.results ?? [];
}
export function uploadDocument(token: string, file: File, metadata: UploadMetadata): Promise<DocumentRecord> {
  const body = new FormData();
  body.append('file', file);
  body.append('registry_number', metadata.registry_number);
  body.append('title', metadata.title);
  body.append('description', metadata.description ?? '');
  body.append('classification', metadata.classification ?? 'internal');
  return request<DocumentRecord>('/documents/upload', { method: 'POST', body }, token);
}
export async function getHealth(): Promise<boolean> {
  try { const r = await fetch(`${API_BASE_URL}/health`); return r.ok; } catch { return false; }
}
export { API_BASE_URL };

export interface ReceiptRecord {
  id: string;
  diary_number: string;
  nature_of_receipt: string;
  document_title: string;
  subject: string;
  letter_reference_number?: string | null;
  letter_date?: string | null;
  received_at?: string | null;
  diary_received_date?: string | null;
  due_date?: string | null;
  sender_name_snapshot?: string | null;
  sender_organization_snapshot?: string | null;
  receipt_status?: string | null;
  communication_type?: string | null;
  delivery_mode?: string | null;
  section_name?: string | null;
  security_classification?: string | null;
  remarks?: string | null;
}

export interface ReceiptListResponse {
  items: ReceiptRecord[];
  count: number;
  limit: number;
  offset: number;
}

export interface ReceiptMasterItem {
  id: string;
  name: string;
}

export async function getReceipts(
  token: string,
  q = '',
  limit = 100,
  offset = 0
): Promise<ReceiptListResponse> {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset)
  });
  if (q.trim()) params.set('q', q.trim());
  return request<ReceiptListResponse>(`/api/receipts?${params}`, {}, token);
}

export async function getReceiptMaster(
  token: string,
  masterName: string
): Promise<ReceiptMasterItem[]> {
  const result = await request<{ items: ReceiptMasterItem[] }>(
    `/api/receipts/masters/${encodeURIComponent(masterName)}`,
    {},
    token
  );
  return result.items ?? [];
}

export interface ReceiptDetailResponse {
  receipt: ReceiptRecord;
  attachments: Array<Record<string, unknown>>;
  movements: Array<Record<string, unknown>>;
}

export async function getReceiptDetail(
  token: string,
  receiptId: string
): Promise<ReceiptDetailResponse> {
  return request<ReceiptDetailResponse>(
    `/api/receipts/${encodeURIComponent(receiptId)}`,
    {},
    token
  );
}
// --- Admin Master Data API ---
export function getMasterData(
  _token: string,
  table: string,
  params: Record<string, string> = {},
): Promise<{ items: Record<string, unknown>[] }> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v) qs.set(k, v);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return request(`/api/admin/master-data/${table}${suffix}`);
}

export async function createMasterData(
  token: string,
  tableName: string,
  data: Record<string, unknown>
): Promise<{ id: string; status: string }> {
  return request<{ id: string; status: string }>(
    `/api/admin/master-data/${tableName}`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    },
    token
  );
}

export async function updateMasterData(
  token: string,
  tableName: string,
  id: string,
  data: Record<string, unknown>
): Promise<{ id: string; status: string }> {
  return request<{ id: string; status: string }>(
    `/api/admin/master-data/${tableName}/${id}`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    },
    token
  );
}
export type UserOption = { id: string; username: string; role: string };

export function listActiveUsers(): Promise<{ items: UserOption[] }> {
  return request<{ items: UserOption[] }>("/api/admin/users/active-users");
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
  return request<{ items: MyTask[]; count: number }>("/api/tasks/my-tasks"); // Adjust path if your router prefix is different
}
export type NGHelpDeskRecord = { id:string; serial_no:number; occurred_at:string; office_name:string; purpose:'Query'|'Troubleshoot'|'Configure'|'Request'|'Other'; response:string; remarks?:string|null };
export type NGHelpDeskPayload = { occurred_at:string; office_name:string; purpose:NGHelpDeskRecord['purpose']; response:string; remarks?:string|null };
export function listNGHelpDesk(params:{date_from?:string;date_to?:string}={}):Promise<{items:NGHelpDeskRecord[];count:number}> {
 const q=new URLSearchParams(); if(params.date_from)q.set('date_from',params.date_from); if(params.date_to)q.set('date_to',params.date_to);
 return request('/api/reports/ng-help-desk'+(q.size?'?'+q.toString():''));
}
export function createNGHelpDesk(data:NGHelpDeskPayload):Promise<NGHelpDeskRecord>{return request('/api/reports/ng-help-desk',{method:'POST',body:JSON.stringify(data)});}
export function updateNGHelpDesk(id:string,data:NGHelpDeskPayload):Promise<NGHelpDeskRecord>{return request('/api/reports/ng-help-desk/'+encodeURIComponent(id),{method:'PATCH',body:JSON.stringify(data)});}
export function deleteNGHelpDesk(id:string):Promise<void>{return request('/api/reports/ng-help-desk/'+encodeURIComponent(id),{method:'DELETE'});}
export async function exportNGHelpDesk(format:'pdf'|'csv',params:{date_from?:string;date_to?:string}={}):Promise<Blob>{
 const q=new URLSearchParams();if(params.date_from)q.set('date_from',params.date_from);if(params.date_to)q.set('date_to',params.date_to);
 const token=localStorage.getItem('smartdms_access_token')||'';const response=await fetch(API_BASE_URL+'/api/reports/ng-help-desk/export.'+format+(q.size?'?'+q.toString():''),{headers:token?{Authorization:'Bearer '+token}:{}});
 if(!response.ok)throw new Error('Export failed (HTTP '+response.status+').');return response.blob();
}

export type RequestedDataRecord = {
 id:string; serial_no:number; requested_at:string; identifier_type:string; identifier_detail:string;
 identifier_value:string; device_name:string|null; data_type:string; tsp:string; date_from:string;
 date_to:string; received_date:string|null; request_id:string|null; originator:string|null;
 person_name:string|null; remarks:string|null; action_status:'Submitted'|'Pending';
};
export type RequestedDataPayload = Omit<RequestedDataRecord,'id'|'serial_no'>;
export type RequestedDataOption = {id:string;category:'data_type'|'device_name';value:string};
export function listRequestedData(params:Record<string,string>={}):Promise<{items:RequestedDataRecord[];count:number}>{
 const q=new URLSearchParams(params);return request('/api/reports/requested-data'+(q.size?'?'+q.toString():''));
}
export function getRequestedDataOptions(category?:string):Promise<{items:RequestedDataOption[]}>{
 const q=new URLSearchParams();if(category)q.set('category',category);
 return request('/api/reports/requested-data/options'+(q.size?'?'+q.toString():''));
}
export function addRequestedDataOption(category:'data_type'|'device_name',value:string):Promise<RequestedDataOption>{
 return request('/api/reports/requested-data/options?category='+encodeURIComponent(category),{method:'POST',body:JSON.stringify({value})});
}
export function createRequestedData(data:RequestedDataPayload):Promise<RequestedDataRecord>{return request('/api/reports/requested-data',{method:'POST',body:JSON.stringify(data)});}
export function updateRequestedData(id:string,data:RequestedDataPayload):Promise<RequestedDataRecord>{return request('/api/reports/requested-data/'+encodeURIComponent(id),{method:'PATCH',body:JSON.stringify(data)});}
export function deleteRequestedData(id:string):Promise<void>{return request('/api/reports/requested-data/'+encodeURIComponent(id),{method:'DELETE'});}
export async function exportRequestedData(format:'pdf'|'csv',params:Record<string,string>={}):Promise<Blob>{
 const q=new URLSearchParams(params);const token=localStorage.getItem('smartdms_access_token')||'';
 const response=await fetch(API_BASE_URL+'/api/reports/requested-data/export.'+format+(q.size?'?'+q.toString():''),{headers:token?{Authorization:'Bearer '+token}:{}});
 if(!response.ok)throw new Error('Export failed (HTTP '+response.status+').');return response.blob();
}
