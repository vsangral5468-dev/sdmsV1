import { API_BASE_URL } from './smartdmsApi';

async function request<T>(path: string, token: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set('Authorization', 'Bearer ' + token);
  if (options.body && !(options.body instanceof FormData)) headers.set('Content-Type', 'application/json');
  const response = await fetch(API_BASE_URL + path, { ...options, headers });
  if (!response.ok) {
    const body = await response.text();
    try { throw new Error(String(JSON.parse(body).detail || body)); } catch (error) {
      if (error instanceof Error && error.message !== body) throw error;
      throw new Error(body || ('Request failed: ' + response.status));
    }
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
const json = (method: string, value?: unknown): RequestInit => ({ method, ...(value === undefined ? {} : { body: JSON.stringify(value) }) });
const base = '/api/miscellaneous';
export const miscellaneousApi = {
  categories: (token: string) => request<any>(base + '/categories', token),
  createCategory: (token: string, name: string) => request<any>(base + '/categories', token, json('POST', { name })),
  createSubcategory: (token: string, category_id: string, name: string) => request<any>(base + '/subcategories', token, json('POST', { category_id, name })),
  tables: (token: string, category: string, subcategory?: string, from?: string, to?: string) => {
    const q = new URLSearchParams({ category_id: category });
    if (subcategory) q.set('subcategory_id', subcategory);
    if (from) q.set('date_from', from);
    if (to) q.set('date_to', to);
    return request<any>(base + '/tables?' + q.toString(), token);
  },
  createTable: (token: string, value: unknown) => request<any>(base + '/tables', token, json('POST', value)),
  table: (token: string, id: string) => request<any>(base + '/tables/' + id, token),
  deleteTable: (token: string, id: string) => request<any>(base + '/tables/' + id, token, json('DELETE')),
  addColumn: (token: string, id: string, value: unknown) => request<any>(base + '/tables/' + id + '/columns', token, json('POST', value)),
  deleteColumn: (token: string, id: string) => request<any>(base + '/columns/' + id, token, json('DELETE')),
  addRow: (token: string, id: string) => request<any>(base + '/tables/' + id + '/rows', token, json('POST', { values: {} })),
  updateRow: (token: string, id: string, values: unknown) => request<any>(base + '/rows/' + id, token, json('PATCH', { values })),
  deleteRow: (token: string, id: string) => request<any>(base + '/rows/' + id, token, json('DELETE')),
  upload: async (token: string, rowId: string, file: File) => {
    const body = new FormData(); body.append('file', file);
    const response = await fetch(API_BASE_URL + base + '/rows/' + rowId + '/attachments', { method: 'POST', headers: { Authorization: 'Bearer ' + token }, body });
    if (!response.ok) throw new Error(await response.text());
    return response.json();
  },
  file: async (token: string, id: string) => {
    const response = await fetch(API_BASE_URL + base + '/attachments/' + id, { headers: { Authorization: 'Bearer ' + token } });
    if (!response.ok) throw new Error(await response.text());
    return response.blob();
  },
  exportUrl: (id: string, from?: string, to?: string) => {
    const q = new URLSearchParams();
    if (from) q.set('date_from', from);
    if (to) q.set('date_to', to);
    return API_BASE_URL + base + '/tables/' + id + '/export.csv' + (q.size ? '?' + q.toString() : '');
  },
};
