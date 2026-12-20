import { API_BASE_URL } from './smartdmsApi';

export interface SearchResult {
  asset_id: string;
  filename: string;
  mime_type: string;
  location: string;
  match_snippet: string;
  context_type: string | null;
  context_id: string | null;
  file_size_bytes: number;
}

export async function searchDocuments(
  token: string,
  params: { query?: string; context_type?: string; mime_type?: string; section_id?: string; category_id?: string; subcategory_id?: string; retention_type?: 'TEMP' | 'PERM'; pertains_to_type?: 'EXTERNAL' | 'INTERNAL'; pertains_to_name?: string; office_file_id?: string; mode?: 'all' | 'and' | 'phrase' | 'fuzzy' },
): Promise<{ total: number; results: SearchResult[] }> {
  const qs = new URLSearchParams();
  if (params.query) qs.set('query', params.query);
  if (params.context_type) qs.set('context_type', params.context_type);
  if (params.mime_type) qs.set('mime_type', params.mime_type);
  if (params.section_id) qs.set('section_id', params.section_id);
  if (params.category_id) qs.set('category_id', params.category_id);
  if (params.subcategory_id) qs.set('subcategory_id', params.subcategory_id);
  if (params.retention_type) qs.set('retention_type', params.retention_type);
  if (params.pertains_to_type) qs.set('pertains_to_type', params.pertains_to_type);
  if (params.pertains_to_name) qs.set('pertains_to_name', params.pertains_to_name);
  if (params.office_file_id) qs.set('office_file_id', params.office_file_id);
  if (params.mode) qs.set('mode', params.mode);

  const response = await fetch(`${API_BASE_URL}/api/search/documents?${qs.toString()}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) throw new Error(`Search failed (${response.status})`);
  return response.json();
}

export async function downloadFile(token: string, assetId: string, filename: string): Promise<void> {
  if (!assetId) throw new Error('Document asset ID is missing.');
  const response = await fetch(`${API_BASE_URL}/api/ingestion/files/${encodeURIComponent(assetId)}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) throw new Error('Download failed');
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}