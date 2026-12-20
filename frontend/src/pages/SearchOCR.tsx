import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import type { ToastFn } from '../types';
import { Badge } from '../components/Badge';
import { searchDocuments, downloadFile } from '../services/searchApi';
import { isDesktopOfficeFile, openInDesktopOffice } from '../services/officeOpenApi';
import { API_BASE_URL } from '../services/smartdmsApi';
import { listReceiptMaster } from '../services/dak/receiptsApi';
import { listSubcategories } from '../services/adminMasterDataApi';

type LookupOption = { id: string; name?: string; unit_name?: string; category_name?: string; subcategory_name?: string };
type SearchResult = {
  asset_id?: string; document_id?: string; filename?: string; title?: string; mime_type?: string;
  context_type?: string; document_type?: string; location?: string; section_id?: string;
  pertains_to_type?: string; pertains_to_name?: string; pertains_to_rank?: string; pertains_to_organization?: string; office_file_id?: string;
  file_size_bytes?: number; size_bytes?: number; match_snippet?: string;
  highlights?: { content?: string[]; title?: string[] };
  matched_chunks?: Array<string | { text?: string; content?: string }>;
};
type DirectUpload = {
  id: string; original_filename: string; title?: string; mime_type?: string;
  size_bytes?: number; created_at?: string; status?: string; ocr_status?: string;
  ocr_error?: string | null; indexed_at?: string | null; chunk_count?: number;
  section_name?: string; category_name?: string; subcategory_name?: string;
  office_file_id?: string | null; pertains_to_type?: string | null; pertains_to_name?: string | null;
};

const MIME_OPTIONS = [
  { value: '', label: 'All formats' },
  { value: 'application/pdf', label: 'PDF' },
  { value: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', label: 'Word (DOCX)' },
  { value: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', label: 'Excel (XLSX)' },
  { value: 'application/vnd.ms-excel', label: 'Excel (XLS)' },
  { value: 'text/csv', label: 'CSV' },
  { value: 'application/vnd.openxmlformats-officedocument.presentationml.presentation', label: 'PowerPoint (PPTX)' },
  { value: 'text/markdown', label: 'Markdown' },
  { value: 'image/png', label: 'PNG image' },
  { value: 'image/jpeg', label: 'JPEG image' },
  { value: 'image/tiff', label: 'TIFF image' },
  { value: 'image/bmp', label: 'BMP image' },
  { value: 'text/plain', label: 'Text' },
];

function formatSize(bytes?: number) {
  if (!bytes) return '—';
  return bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export function SearchOCR({ token, toast }: { token: string; toast: ToastFn }) {
  const [activeTab, setActiveTab] = useState<'search' | 'uploads'>('search');
  const [directUploads, setDirectUploads] = useState<DirectUpload[]>([]);
  const [uploadsLoading, setUploadsLoading] = useState(false);
  const [q, setQ] = useState('');
  const [contextType, setContextType] = useState('');
  const [mime, setMime] = useState('');
  const [sectionId, setSectionId] = useState('');
  const [categoryId, setCategoryId] = useState('');
  const [subcategoryId, setSubcategoryId] = useState('');
  const [retentionType, setRetentionType] = useState<'TEMP' | 'PERM' | ''>('');
  const [pertainsToType, setPertainsToType] = useState<'EXTERNAL' | 'INTERNAL' | ''>('');
  const [pertainsToName, setPertainsToName] = useState('');
  const [sections, setSections] = useState<LookupOption[]>([]);
  const [categories, setCategories] = useState<LookupOption[]>([]);
  const [subcategories, setSubcategories] = useState<LookupOption[]>([]);
  const [searchMode, setSearchMode] = useState<'all' | 'and' | 'phrase' | 'fuzzy'>('all');
  const [results, setResults] = useState<SearchResult[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);
  const [downloadingId, setDownloadingId] = useState('');
  const [openingId, setOpeningId] = useState('');
  const [previewUrl, setPreviewUrl] = useState('');
  const [previewName, setPreviewName] = useState('');
  const [previewMime, setPreviewMime] = useState('');

  const loadDirectUploads = useCallback(async () => {
    setUploadsLoading(true);
    try {
      const response = await fetch(`${API_BASE_URL}/documents`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) throw new Error(`Could not load direct uploads (${response.status}).`);
      const items = await response.json() as DirectUpload[];
      setDirectUploads(items);
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not load direct uploads.', 'error');
    } finally {
      setUploadsLoading(false);
    }
  }, [token, toast]);

  useEffect(() => {
    let active = true;
    listReceiptMaster('organization-units')
      .then(res => { if (active) setSections((res.items || []) as LookupOption[]); })
      .catch(err => toast(err instanceof Error ? err.message : 'Unable to load sections.', 'error'));
    return () => { active = false; };
  }, [toast]);

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      setCategoryId('');
      setSubcategoryId('');
      setCategories([]);
      setSubcategories([]);
    });
    if (sectionId) {
      listReceiptMaster('subject-categories', { section_id: sectionId })
        .then(res => { if (active) setCategories((res.items || []) as LookupOption[]); })
        .catch(err => toast(err instanceof Error ? err.message : 'Unable to load categories.', 'error'));
    }
    return () => { active = false; };
  }, [sectionId, toast]);

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      setSubcategoryId('');
      setSubcategories([]);
    });
    if (categoryId) {
      listSubcategories(categoryId)
        .then(res => { if (active) setSubcategories((res.items || []) as LookupOption[]); })
        .catch(err => toast(err instanceof Error ? err.message : 'Unable to load subcategories.', 'error'));
    }
    return () => { active = false; };
  }, [categoryId, toast]);

  const runSearch = useCallback(async (e?: FormEvent) => {
    e?.preventDefault();
    setLoading(true);
    try {
      const res = await searchDocuments(token, {
        query: q.trim() || undefined,
        context_type: contextType || undefined,
        mime_type: mime || undefined,
        section_id: sectionId || undefined,
        category_id: categoryId || undefined,
        subcategory_id: subcategoryId || undefined,
        retention_type: retentionType || undefined,
        pertains_to_type: pertainsToType || undefined,
        pertains_to_name: pertainsToName.trim() || undefined,
        mode: searchMode,
      }) as { items?: SearchResult[]; results?: SearchResult[]; count?: number; total?: number };
      
      // Handle both legacy and current OpenSearch response shapes
      const safeResults = res.items ?? res.results ?? [];
      const safeTotal = res.count ?? res.total ?? safeResults.length;
      
      setResults(safeResults);
      setTotal(safeTotal);
      setSearched(true);
      
      if (safeTotal === 0) toast('No documents matched your search.', 'info');
    } catch (err) {
      console.error("Search error:", err);
      toast(err instanceof Error ? err.message : 'Search failed.', 'error');
    } finally {
      setLoading(false);
    }
  }, [token, q, contextType, mime, sectionId, categoryId, subcategoryId, retentionType, pertainsToType, pertainsToName, searchMode, toast]);

  const handleDownload = async (r: SearchResult) => {
    const id = r.asset_id || r.document_id;
    const name = r.filename || r.title || 'document';
    if (!id) { toast('This result has no document asset ID.', 'error'); return; }
    setDownloadingId(id);
    try {
      const isDirectUpload = ['DIRECT_UPLOAD', 'MANUAL_UPLOAD'].includes((r.context_type || '').toUpperCase());
      if (isDirectUpload) {
        const response = await fetch(`${API_BASE_URL}/documents/${encodeURIComponent(id)}/file`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!response.ok) throw new Error(`Download failed (${response.status}).`);
        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const anchor = document.createElement('a');
        anchor.href = url;
        anchor.download = name;
        anchor.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      } else {
        await downloadFile(token, id, name);
      }
      toast(`Downloaded ${name}`, 'success');
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Download failed.', 'error');
    } finally {
      setDownloadingId('');
    }
  };

  const handleOpenInOffice = async (r: SearchResult) => {
    const id = r.asset_id || r.document_id;
    if (!id) { toast('This result has no document asset ID.', 'error'); return; }
    setOpeningId(id);
    try {
      const target = ['DIRECT_UPLOAD', 'MANUAL_UPLOAD'].includes((r.context_type || '').toUpperCase()) ? 'document_asset' : 'central_document';
      const openedName = await openInDesktopOffice(target, id, token);
      toast(`Handing ${openedName} to the desktop office bridge.`, 'info');
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Unable to open in desktop Office.', 'error');
    } finally {
      setOpeningId('');
    }
  };

  const handlePreview = async (r: SearchResult) => {
    const id = r.asset_id || r.document_id;
    if (!id) { toast('This result has no document asset ID.', 'error'); return; }
    try {
      const isDirectUpload = ['DIRECT_UPLOAD', 'MANUAL_UPLOAD'].includes((r.context_type || '').toUpperCase());
      const fileUrl = isDirectUpload
        ? `${API_BASE_URL}/documents/${encodeURIComponent(id)}/file?inline=true`
        : `${API_BASE_URL}/api/ingestion/files/${encodeURIComponent(id)}`;
      const response = await fetch(fileUrl, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) throw new Error(`Preview failed (${response.status}).`);
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const matchedChunk = r.matched_chunks?.[0];
      const matchedText = [
        r.match_snippet,
        ...(r.highlights?.content ?? []),
        ...(typeof matchedChunk === 'string' ? [matchedChunk] : [matchedChunk?.text, matchedChunk?.content]),
      ].filter(Boolean).join(' ');
      const pageMatch = matchedText.match(/\[Page\s+(\d+)\]/i);
      const isPdf = (blob.type || r.mime_type || '').toLowerCase() === 'application/pdf';
      setPreviewUrl(isPdf && pageMatch ? `${url}#page=${Math.max(1, Number(pageMatch[1]))}` : url);
      setPreviewName(r.filename || r.title || 'Document preview');
      setPreviewMime(blob.type || r.mime_type || 'application/octet-stream');
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Unable to preview this document.', 'error');
    }
  };

  const closePreview = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl('');
    setPreviewName('');
    setPreviewMime('');
  };

  const getContextLabel = (v: string | null | undefined) => {
    if (v === 'DAK') return 'Incoming Dak';
    if (v === 'TASK_NOTE') return 'Work Task';
    if (v === 'DIRECT_UPLOAD' || v === 'MANUAL_UPLOAD' || v === 'DOCUMENT') return 'Direct Upload';
    return v ?? '—';
  };

  return (
    <>
      <div className="page-heading">
        <div>
          <span className="eyebrow">INTELLIGENCE / RETRIEVAL</span>
          <h1>Search &amp; OCR</h1>
          <p>Full-text search across every indexed document, powered by OpenSearch.</p>
        </div>
        <span className="environment-chip">OpenSearch 2.x · Live</span>
      </div>

      <div className="action-row" style={{ display: 'flex', gap: '8px', marginBottom: '16px' }}>
        <button className={`button ${activeTab === 'search' ? 'primary' : 'secondary'}`} type="button" onClick={() => setActiveTab('search')}>Search</button>
        <button className={`button ${activeTab === 'uploads' ? 'primary' : 'secondary'}`} type="button" onClick={() => { setActiveTab('uploads'); void loadDirectUploads(); }}>Direct Uploads &amp; Status</button>
      </div>

      {activeTab === 'search' && <>
      <section className="panel search-panel">
        <div className="search-hero">
          <span>⌕</span>
          <h2>Search office records</h2>
          <p>Searches extracted text across indexed office documents and scanned records.</p>
          <form className="global-search" onSubmit={runSearch}>
            <span>⌕</span>
            <input
              value={q}
              onChange={e => setQ(e.target.value)}
              placeholder="Enter any word found inside a document…"
            />
            <button className="button primary" type="submit" disabled={loading}>
              {loading ? 'Searching…' : 'Search'}
            </button>
          </form>
        </div>
        <div className="search-controls">
          <label>Record scope
            <select value={contextType} onChange={e => setContextType(e.target.value)}>
              <option value="">All records</option>
              <option value="DAK">Incoming Dak</option>
              <option value="TASK_NOTE">Work Task notes</option>
              <option value="DIRECT_UPLOAD">Direct uploads</option>
            </select>
          </label>
          <label>File format
            <select value={mime} onChange={e => setMime(e.target.value)}>
              {MIME_OPTIONS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </label>
          <label>Section
            <select value={sectionId} onChange={e => setSectionId(e.target.value)}>
              <option value="">All sections</option>
              {sections.map(section => <option key={section.id} value={section.id}>{section.name || section.unit_name}</option>)}
            </select>
          </label>
          <label>Category
            <select value={categoryId} onChange={e => setCategoryId(e.target.value)} disabled={!sectionId}>
              <option value="">All categories</option>
              {categories.map(category => <option key={category.id} value={category.id}>{category.name || category.category_name}</option>)}
            </select>
          </label>
          <label>Subcategory
            <select value={subcategoryId} onChange={e => setSubcategoryId(e.target.value)} disabled={!categoryId}>
              <option value="">All subcategories</option>
              {subcategories.map(subcategory => <option key={subcategory.id} value={subcategory.id}>{subcategory.subcategory_name}</option>)}
            </select>
          </label>
          <label>Retention
            <select value={retentionType} onChange={e => setRetentionType(e.target.value as 'TEMP' | 'PERM' | '')}>
              <option value="">All retention</option>
              <option value="TEMP">Temporary</option>
              <option value="PERM">Permanent</option>
            </select>
          </label>
          <label>Pertains To type
            <select value={pertainsToType} onChange={e => setPertainsToType(e.target.value as 'EXTERNAL' | 'INTERNAL' | '')}>
              <option value="">All identities</option><option value="EXTERNAL">Outside contact</option><option value="INTERNAL">Internal office</option>
            </select>
          </label>
          <label>Pertains To name
            <input value={pertainsToName} onChange={e => setPertainsToName(e.target.value)} placeholder="Contact or office name" />
          </label>
          <label>Search mode
            <select value={searchMode} onChange={e => setSearchMode(e.target.value as 'all' | 'and' | 'phrase' | 'fuzzy')}>
              <option value="all">Any words</option>
              <option value="and">All words</option>
              <option value="phrase">Exact phrase</option>
              <option value="fuzzy">Fuzzy (typos)</option>
            </select>
          </label>
          <label>&nbsp;
            <button className="button secondary" type="button" onClick={() => void runSearch()} disabled={loading}>
              ↻ Run search
            </button>
          </label>
        </div>
      </section>

      <section className="panel">
        <div className="panel-heading">
          <div>
            <h2>Search results</h2>
            <p>{loading ? 'Querying OpenSearch…' : searched ? `${total} document(s) matched` : 'Run a search to see results'}</p>
          </div>
          <Badge tone={loading ? 'amber' : 'blue'}>{loading ? 'Searching' : 'OpenSearch'}</Badge>
        </div>

        {!searched || loading ? (
          <div className="empty-state"><span>⌕</span><b>{loading ? 'Searching…' : 'Awaiting query'}</b></div>
        ) : (results || []).length === 0 ? (
          <div className="empty-state">
            <span>⌕</span>
            <b>No matching documents</b>
            <p>Try a different word, or upload documents from Dak Register / Documents tab first.</p>
          </div>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>DOCUMENT</th>
                  <th>CONTEXT</th>
                  <th>LOCATION</th>
                  <th>PERTAINS TO</th>
                  <th>MATCHING TEXT</th>
                  <th>SIZE</th>
                  <th>ACTIONS</th>
                </tr>
              </thead>
              <tbody>
                {(results || []).map((r, idx) => {
                  const docId = r.asset_id || r.document_id || `row-${idx}`;
                  const fileName = r.filename || r.title || 'Unknown';
                  const ext = (fileName.split('.').pop() ?? 'FILE').slice(0, 4).toUpperCase();
                  const matchedChunk = r.matched_chunks?.[0];
                  const snippet = r.match_snippet || r.highlights?.content?.[0] || r.highlights?.title?.[0] || (typeof matchedChunk === 'string' ? matchedChunk : matchedChunk?.text || matchedChunk?.content) || '—';
                  
                  return (
                  <tr key={docId}>
                    <td>
                      <div className="document-name">
                        <span className="filetype">{ext}</span>
                        <span><b>{fileName}</b><small>{String(docId).slice(0, 8)}</small></span>
                      </div>
                    </td>
                    <td><Badge tone="violet">{getContextLabel(r.context_type || r.document_type)}</Badge></td>
                    <td>{r.location || r.section_id || '—'}</td>
                    <td>{r.pertains_to_name ? <><strong>{r.pertains_to_name}</strong><small style={{ display: 'block' }}>{r.pertains_to_rank || r.pertains_to_organization || r.pertains_to_type || ''}</small></> : '—'}</td>
                    <td style={{ whiteSpace: 'normal', maxWidth: '420px' }}>
                      <span>{String(snippet).replace(/<\/?mark>/gi, '').replace(/<[^>]*>/g, '')}</span>
                    </td>
                    <td>{formatSize(r.file_size_bytes || r.size_bytes)}</td>
                    <td>
                      <div className="action-row" style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                        <button className="button tiny secondary" type="button" onClick={() => void handlePreview(r)}>Preview</button>
                        <button className="button tiny secondary" type="button"
                          disabled={downloadingId === docId}
                          onClick={() => void handleDownload(r)}>
                          {downloadingId === docId ? '…' : '↓ Download'}
                        </button>
                        {isDesktopOfficeFile(fileName) && (
                          <button className="button tiny secondary" type="button"
                            disabled={openingId === docId}
                            onClick={() => void handleOpenInOffice(r)}>
                            {openingId === docId ? 'Opening…' : 'Open in Office'}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                )})}
              </tbody>
            </table>
          </div>
        )}
      </section>

      </>}

      {activeTab === 'uploads' && (
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Directly uploaded documents</h2>
              <p>{uploadsLoading ? 'Loading uploads…' : `${directUploads.length} document(s) · extraction and indexing status`}</p>
            </div>
            <button className="button secondary" type="button" disabled={uploadsLoading} onClick={() => void loadDirectUploads()}>Refresh</button>
          </div>
          {uploadsLoading ? <div className="empty-state"><b>Loading documents…</b></div> : directUploads.length === 0 ? (
            <div className="empty-state"><b>No direct uploads found</b><p>Upload documents from the Documents page first.</p></div>
          ) : (
            <div className="table-scroll">
              <table>
                <thead><tr><th>Title / Filename</th><th>Format</th><th>Section</th><th>Category</th><th>Subcategory</th><th>Pertains To</th><th>Size</th><th>Uploaded</th><th>Index / OCR status</th><th>Actions</th></tr></thead>
                <tbody>{directUploads.map(doc => (
                  <tr key={doc.id}>
                    <td><b>{doc.original_filename}</b></td>
                    <td>{doc.mime_type || '—'}</td>
                    <td>{doc.section_name || '—'}</td>
                    <td>{doc.category_name || '—'}</td>
                    <td>{doc.subcategory_name || '—'}</td>
                    <td>{doc.pertains_to_name || '—'}</td>
                    <td>{formatSize(doc.size_bytes)}</td>
                    <td>{doc.created_at ? new Date(doc.created_at).toLocaleString() : '—'}</td>
                    <td>
                      <Badge tone={doc.ocr_status === 'INDEXED' ? 'green' : doc.ocr_status === 'FAILED' ? 'red' : 'amber'}>{doc.ocr_status || doc.status || 'PENDING'}</Badge>
                      {doc.chunk_count ? <small style={{ display: 'block' }}>{doc.chunk_count} chunks</small> : null}
                      {doc.ocr_error ? <small style={{ display: 'block', color: '#b91c1c' }}>{doc.ocr_error}</small> : null}
                    </td>
                    <td><div className="action-row" style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                      <button className="button tiny secondary" type="button" onClick={() => void handlePreview({ asset_id: doc.id, filename: doc.original_filename, mime_type: doc.mime_type, context_type: 'DIRECT_UPLOAD' })}>Preview</button>
                      <button className="button tiny secondary" type="button" disabled={downloadingId === doc.id} onClick={() => void handleDownload({ asset_id: doc.id, filename: doc.original_filename, context_type: 'DIRECT_UPLOAD' })}>{downloadingId === doc.id ? '…' : '↓ Download'}</button>
                    </div></td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {previewUrl && (
        <div role="dialog" aria-modal="true" aria-label={`Preview ${previewName}`} className="preview-overlay" style={{ position: 'fixed', inset: 0, zIndex: 1000, background: 'rgba(0,0,0,.72)', display: 'grid', placeItems: 'center', padding: '24px' }}>
          <section className="panel" style={{ width: 'min(1100px, 96vw)', height: 'min(850px, 92vh)', display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
            <div className="panel-heading">
              <div><h2>{previewName}</h2><p>{previewMime || 'Document'}</p></div>
              <button className="button secondary" type="button" onClick={closePreview}>Close</button>
            </div>
            <div style={{ flex: 1, minHeight: 0, overflow: 'auto' }}>
              {previewMime.startsWith('image/') ? <img src={previewUrl} alt={previewName} style={{ display: 'block', maxWidth: '100%', maxHeight: '100%', margin: 'auto', objectFit: 'contain' }} /> : previewMime === 'application/pdf' ? <iframe title={previewName} src={previewUrl} style={{ width: '100%', height: '100%', minHeight: '600px', border: 0 }} /> : <div className="empty-state"><b>Inline preview is not available for this format.</b><p>Close this window and use Download to open the original file.</p></div>}
            </div>
          </section>
        </div>
      )}

      <div className="notice info">
        <b>Pipeline status</b>
        <span>Upload → format detection → local text extraction → chunking (1500 chars) → OpenSearch indexing → filtered search. Original files are never modified.</span>
      </div>
    </>
  );
}