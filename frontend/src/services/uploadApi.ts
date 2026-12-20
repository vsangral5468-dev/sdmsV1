import { API_BASE_URL } from './smartdmsApi';

export type UploadContext = 'DAK' | 'TASK' | 'TASK_NOTE' | 'DIRECT_UPLOAD';

export async function uploadAndIndexFile(
  file: File,
  token: string,
  contextType: UploadContext,
  contextId: string,
  retentionType: 'TEMP' | 'PERM' = 'TEMP',
  indexInSearch = true,
): Promise<{ asset_id: string; chunks_indexed: number; status: string }> {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('context_type', contextType);
  formData.append('context_id', contextId);
  formData.append('retention_type', retentionType);
  formData.append('index_in_search', String(indexInSearch));

  const response = await fetch(`${API_BASE_URL}/api/ingestion/upload-and-index`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
    body: formData,
  });

  if (!response.ok) {
    const detail = await response.text();
    throw new Error(`Upload failed (${response.status}): ${detail}`);
  }
  return response.json();
}
