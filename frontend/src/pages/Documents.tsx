import { useState, useEffect } from "react";
import "./Documents.css";
import { listReceiptMaster, listOfficeFiles, type OfficeFileOption } from "../services/dak/receiptsApi";
import { listSubcategories } from "../services/adminMasterDataApi";
import { API_BASE_URL } from "../services/smartdmsApi";
import { isDesktopOfficeFile, openInDesktopOffice } from "../services/officeOpenApi";
import type { ToastFn } from "../types";

type DocumentMasterOption = { id: string; name: string };

interface DocumentAsset {
  id: string;
  original_filename: string;
  title: string;
  size_bytes: number;
  mime_type: string;
  created_at: string;
  section_name?: string;
  category_name?: string;
  subcategory_name?: string;
  office_file_id?: string | null;
  pertains_to_type?: string | null;
  pertains_to_name?: string | null;
  pertains_to_rank?: string | null;
  pertains_to_organization?: string | null;
  chunk_count: number;
  status: string;
  ocr_status?: string | null;
  ocr_error?: string | null;
}

export function Documents({ toast }: { toast: ToastFn }) {
  const [documents, setDocuments] = useState<DocumentAsset[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [openingId, setOpeningId] = useState("");
  const [downloadingId, setDownloadingId] = useState("");
  const [previewUrl, setPreviewUrl] = useState("");
  const [previewName, setPreviewName] = useState("");
  const [previewMime, setPreviewMime] = useState("");
  const [listQuery, setListQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  
  // Form state
  const [title, setTitle] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [sectionId, setSectionId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [subcategoryId, setSubcategoryId] = useState("");
  const [officeFileId, setOfficeFileId] = useState("");
  const [officeFiles, setOfficeFiles] = useState<OfficeFileOption[]>([]);

  // Dropdown options
  const [sections, setSections] = useState<DocumentMasterOption[]>([]);
  const [categories, setCategories] = useState<DocumentMasterOption[]>([]);
  const [subcategories, setSubcategories] = useState<DocumentMasterOption[]>([]);

  useEffect(() => { void Promise.resolve().then(() => { loadDocuments(); loadSections(); }); }, []);

  useEffect(() => {
    let active = true;
    listOfficeFiles(sectionId || undefined)
      .then(result => { if (active) setOfficeFiles(result.items ?? []); })
      .catch(() => { if (active) setOfficeFiles([]); });
    return () => { active = false; };
  }, [sectionId]);

  useEffect(() => {
    if (sectionId) {
      loadCategories(sectionId);
    } else {
      queueMicrotask(() => { setCategories([]); setCategoryId(""); setSubcategories([]); setSubcategoryId(""); });
    }
  }, [sectionId]);

  useEffect(() => {
    if (categoryId) {
      loadSubcategories(categoryId);
    } else {
      queueMicrotask(() => { setSubcategories([]); setSubcategoryId(""); });
    }
  }, [categoryId]);

  async function loadDocuments() {
    setLoading(true);
    const token = localStorage.getItem('smartdms_access_token');
    if (!token) {
      setLoading(false);
      return;
    }
    
    try {
      const res = await fetch(`${API_BASE_URL}/documents`, {
        headers: {
          'Authorization': `Bearer ${token}`
        }
      });
      if (res.ok) {
        const data = await res.json();
        setDocuments(data);
      } else {
        console.error("Failed to load documents:", res.status);
      }
    } catch (err) {
      console.error("Failed to load documents", err);
    } finally {
      setLoading(false);
    }
  }

  async function previewDocument(doc: DocumentAsset) {
    try {
      const token = localStorage.getItem("smartdms_access_token");
      if (!token) throw new Error("Please sign in again.");
      const response = await fetch(API_BASE_URL + "/documents/" + encodeURIComponent(doc.id) + "/file?inline=true", { headers: { Authorization: "Bearer " + token } });
      if (!response.ok) throw new Error("Preview failed (" + response.status + ").");
      const blob = await response.blob();
      setPreviewUrl(URL.createObjectURL(blob)); setPreviewName(doc.original_filename); setPreviewMime(blob.type || doc.mime_type);
    } catch (err) { toast(err instanceof Error ? err.message : "Could not preview the document.", "error"); }
  }

  function closePreview() {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(""); setPreviewName(""); setPreviewMime("");
  }

  async function downloadDocument(doc: DocumentAsset) {
    setDownloadingId(doc.id);
    try {
      const token = localStorage.getItem("smartdms_access_token");
      if (!token) throw new Error("Please sign in again.");
      const response = await fetch(API_BASE_URL + "/documents/" + encodeURIComponent(doc.id) + "/file", { headers: { Authorization: "Bearer " + token } });
      if (!response.ok) throw new Error("Download failed (" + response.status + ").");
      const blob = await response.blob(); const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a"); anchor.href = url; anchor.download = doc.original_filename; anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      toast("Downloaded " + doc.original_filename + ".", "success");
    } catch (err) { toast(err instanceof Error ? err.message : "Could not download the document.", "error"); }
    finally { setDownloadingId(""); }
  }

  async function reindexDocument(doc: DocumentAsset) {
    const token = localStorage.getItem("smartdms_access_token");
    if (!token) { toast("Please sign in again.", "error"); return; }
    try {
      const response = await fetch(`${API_BASE_URL}/documents/${encodeURIComponent(doc.id)}/reindex`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || `Reindex request failed (${response.status}).`);
      }
      toast(`Reindex queued for ${doc.original_filename}. Refresh status in a few seconds.`, "success");
      await loadDocuments();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not queue reindex.", "error");
    }
  }

  async function openDesktopDocument(doc: DocumentAsset) {
    setOpeningId(doc.id);
    try {
      const filename = await openInDesktopOffice("document_asset", doc.id);
      toast(`Opening ${filename} in your desktop office application.`, "info");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not open the document.", "error");
    } finally {
      setOpeningId("");
    }
  }


  async function loadSections() {
    try {
      const res = await listReceiptMaster("organization-units");
      setSections((res.items || []).map(item => ({ id: String(item.id), name: String(item.unit_name ?? item.name ?? "") })));
    } catch (err) {
      console.error("Failed to load sections", err);
    }
  }

  async function loadCategories(sid: string) {
    try {
      const res = await listReceiptMaster("subject-categories", { section_id: sid });
      setCategories((res.items || []).map(item => ({ id: String(item.id), name: String(item.category_name ?? item.name ?? "") })));
    } catch (err) {
      console.error("Failed to load categories", err);
    }
  }

  async function loadSubcategories(cid: string) {
    try {
      const res = await listSubcategories(cid);
      setSubcategories((res.items || []).map(item => ({ id: String(item.id), name: String(item.subcategory_name ?? "") })));
    } catch (err) {
      console.error("Failed to load subcategories", err);
    }
  }

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (files.length === 0 || !title.trim()) return;

    const token = localStorage.getItem('smartdms_access_token');
    if (!token) {
      toast("Please sign in again.", "error");
      return;
    }

    setUploading(true);
    const failures: string[] = [];
    let uploaded = 0;

    try {
      // The existing backend endpoint accepts one file per request, so submit
      // each selected file separately while reusing the chosen classification.
      for (const selectedFile of files) {
        const formData = new FormData();
        formData.append("file", selectedFile);
        formData.append("title", files.length === 1 ? title.trim() : `${title.trim()} - ${selectedFile.name}`);
        if (sectionId) formData.append("section_id", sectionId);
        if (categoryId) formData.append("category_id", categoryId);
        if (subcategoryId) formData.append("subcategory_id", subcategoryId);
        if (officeFileId) formData.append("office_file_id", officeFileId);

        try {
          const res = await fetch(`${API_BASE_URL}/documents/upload`, {
            method: "POST",
            headers: { 'Authorization': `Bearer ${token}` },
            body: formData,
          });
          if (!res.ok) {
            const errData = await res.json().catch(() => ({}));
            throw new Error(errData.detail || `Upload failed with status ${res.status}`);
          }
          uploaded += 1;
        } catch (err) {
          failures.push(`${selectedFile.name}: ${err instanceof Error ? err.message : String(err)}`);
        }
      }

      if (uploaded > 0) {
        toast(`${uploaded} document(s) uploaded successfully.`, failures.length ? "info" : "success");
        setTitle("");
        setFiles([]);
        setSectionId("");
        setCategoryId("");
        setSubcategoryId("");
        setOfficeFileId("");
        await loadDocuments();
      }
      if (failures.length) {
        toast(`Could not upload ${failures.length} file(s): ${failures.join("; ")}`, "error");
      }
    } finally {
      setUploading(false);
    }
  }

  function formatSize(bytes: number): string {
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
    return (bytes / (1024 * 1024)).toFixed(1) + " MB";
  }

  const indexedCount = documents.filter(doc => (doc.ocr_status ?? doc.status) === "INDEXED").length;
  const failedCount = documents.filter(doc => (doc.ocr_status ?? doc.status) === "FAILED").length;
  const pendingCount = documents.filter(doc => ["PENDING", "PROCESSING"].includes(doc.ocr_status ?? doc.status)).length;
  const visibleDocuments = documents.filter(doc => {
    const status = doc.ocr_status ?? doc.status ?? "PENDING";
    const matchesStatus = statusFilter === "ALL" || (statusFilter === "PENDING" ? ["PENDING", "PROCESSING"].includes(status) : status === statusFilter);
    const haystack = [doc.original_filename, doc.title, doc.section_name, doc.category_name, doc.subcategory_name, doc.pertains_to_name].join(" ").toLowerCase();
    return matchesStatus && haystack.includes(listQuery.trim().toLowerCase());
  });

  return (
    <>
    <div className="documents-page min-h-full bg-slate-50 p-4 text-slate-900 dark:bg-slate-950 dark:text-slate-100 md:p-6">
      <div className="mx-auto max-w-7xl">
      <header className="mb-6 flex flex-wrap items-end justify-between gap-3"><div><h1 className="text-2xl font-bold tracking-tight">Documents</h1><p className="mt-1 text-sm text-slate-600 dark:text-slate-400">Upload, preview and download individual files. Link uploads to an Office File to inherit its Pertains To identity.</p></div><span className="rounded-full border border-slate-300 px-3 py-1 text-xs text-slate-600 dark:border-slate-700 dark:text-slate-300">PDF &amp; image preview · Individual downloads</span></header>

      <section className="mb-5 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 dark:border-emerald-900 dark:bg-emerald-950/40"><div className="text-xs font-semibold uppercase tracking-wide text-emerald-700 dark:text-emerald-300">Indexed</div><div className="mt-1 text-2xl font-bold text-emerald-900 dark:text-emerald-100">{indexedCount}</div><div className="text-xs text-emerald-700 dark:text-emerald-300">Ready for text search</div></div>
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 dark:border-amber-900 dark:bg-amber-950/40"><div className="text-xs font-semibold uppercase tracking-wide text-amber-700 dark:text-amber-300">Pending / processing</div><div className="mt-1 text-2xl font-bold text-amber-900 dark:text-amber-100">{pendingCount}</div><div className="text-xs text-amber-700 dark:text-amber-300">Waiting for indexing</div></div>
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 dark:border-red-900 dark:bg-red-950/40"><div className="text-xs font-semibold uppercase tracking-wide text-red-700 dark:text-red-300">Failed</div><div className="mt-1 text-2xl font-bold text-red-900 dark:text-red-100">{failedCount}</div><div className="text-xs text-red-700 dark:text-red-300">Needs retry or investigation</div></div>
      </section>

      {/* Upload Form with Guided Metadata */}
      <div className="documents-panel documents-upload-panel bg-white dark:bg-slate-900 rounded-lg shadow p-6 mb-8 border border-gray-200 dark:border-slate-700">
        <h2 className="text-lg font-semibold mb-4 text-gray-800 dark:text-gray-100">Upload New Document</h2>
        <form onSubmit={handleUpload} className="space-y-4">
          
          {/* Row 1: Title and File */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-200 mb-1">Document Title *</label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
                className="w-full border border-gray-300 dark:border-slate-600 dark:bg-slate-800 dark:text-white rounded px-3 py-2 focus:ring-2 focus:ring-blue-500 focus:outline-none"
                placeholder="e.g., Q3 Financial Report"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-200 mb-1">File *</label>
              <input
                type="file"
                multiple
                onChange={(e) => setFiles(Array.from(e.target.files || []))}
                required
                accept=".pdf,.docx,.xlsx,.xls,.csv,.pptx,.txt,.md,.png,.jpg,.jpeg,.tif,.tiff,.bmp"
                className="w-full border border-gray-300 dark:border-slate-600 rounded px-3 py-2 bg-white dark:bg-slate-800 dark:text-white"
              />
              {files.length > 0 && (
                <p className="mt-1 text-xs text-gray-600 dark:text-gray-300">{files.length} file(s) selected: {files.map((item) => item.name).join(", ")}</p>
              )}
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                Allowed: PDF, DOCX, Excel, CSV, PPT, TXT, MD. Max 2GB.
              </p>
            </div>
          </div>

          {/* Row 2: Section, Category, Subcategory (Guided Metadata) */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-200 dark:text-gray-200 mb-1">Section</label>
              <select
                value={sectionId}
                onChange={(e) => { setSectionId(e.target.value); setOfficeFileId(""); }}
                className="w-full border border-gray-300 dark:border-slate-600 rounded px-3 py-2 bg-white dark:bg-slate-800 dark:text-white focus:ring-2 focus:ring-blue-500 focus:outline-none"
              >
                <option value="">— Select Section —</option>
                {sections.map((s) => (
                  <option key={s.id} value={s.id}>{s.name}</option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-200 dark:text-gray-200 mb-1">Subject Category</label>
              <select
                value={categoryId}
                onChange={(e) => setCategoryId(e.target.value)}
                disabled={!sectionId}
                className="w-full border border-gray-300 dark:border-slate-600 rounded px-3 py-2 bg-white dark:bg-slate-800 dark:text-white disabled:bg-gray-100 disabled:text-gray-400 focus:ring-2 focus:ring-blue-500 focus:outline-none"
              >
                <option value="">— Select Category —</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-200 dark:text-gray-200 mb-1">Subject Subcategory</label>
              <select
                value={subcategoryId}
                onChange={(e) => setSubcategoryId(e.target.value)}
                disabled={!categoryId}
                className="w-full border border-gray-300 dark:border-slate-600 rounded px-3 py-2 bg-white dark:bg-slate-800 dark:text-white disabled:bg-gray-100 disabled:text-gray-400 focus:ring-2 focus:ring-blue-500 focus:outline-none"
              >
                <option value="">— Select Subcategory —</option>
                {subcategories.map((s) => (
                  <option key={s.id} value={s.id}>{s.name}</option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-200 dark:text-gray-200 mb-1">Link to Office File</label>
              <select value={officeFileId} onChange={e => {
                const selectedFile = officeFiles.find(file => file.id === e.target.value);
                setOfficeFileId(e.target.value);
                if (selectedFile) {
                  setSectionId(selectedFile.section_id || "");
                  setCategoryId(selectedFile.category_id || "");
                  setSubcategoryId(selectedFile.subcategory_id || "");
                }
              }} className="w-full border border-gray-300 dark:border-slate-600 rounded px-3 py-2 bg-white dark:bg-slate-800 dark:text-white">
                <option value="">— No Office File selected —</option>
                {officeFiles.map(file => <option key={file.id} value={file.id}>{file.file_number} — {file.file_title}</option>)}
              </select>
            </div>
            <div className="text-sm text-gray-600 dark:text-gray-300 self-end pb-2">
              {officeFiles.find(file => file.id === officeFileId)?.pertains_to_name
                ? <>Pertains To: <strong>{officeFiles.find(file => file.id === officeFileId)?.pertains_to_name}</strong>{officeFiles.find(file => file.id === officeFileId)?.pertains_to_rank_snapshot ? ` — ${officeFiles.find(file => file.id === officeFileId)?.pertains_to_rank_snapshot}` : ""}{officeFiles.find(file => file.id === officeFileId)?.pertains_to_org_snapshot ? ` — ${officeFiles.find(file => file.id === officeFileId)?.pertains_to_org_snapshot}` : ""}. Section and classification will follow the selected file.</>
                : "Choose an Office File to inherit its section, classification and Pertains To identity."}
            </div>
          </div>

          {/* Submit Button */}
          <div className="pt-2">
            <button
              type="submit"
              disabled={uploading || files.length === 0 || !title.trim()}
              className="bg-blue-600 text-white px-6 py-2 rounded hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed transition-colors font-medium"
            >
              {uploading ? "Uploading..." : "Upload Document"}
            </button>
          </div>
        </form>
      </div>

      {/* Documents List */}
      <div className="documents-panel documents-list-panel bg-white dark:bg-slate-900 rounded-lg shadow border border-gray-200 dark:border-slate-700">
        <div className="p-4 border-b border-gray-200 dark:border-slate-700 flex justify-between items-center">
          <div><h2 className="text-lg font-semibold text-gray-800 dark:text-gray-100">Uploaded Documents ({visibleDocuments.length} of {documents.length})</h2><p className="text-xs text-slate-500 dark:text-slate-400">Status, searchable chunks and original-file actions</p></div>
          <div className="flex flex-wrap items-center gap-2">
            <input value={listQuery} onChange={e => setListQuery(e.target.value)} placeholder="Filter filename, category, identity…" className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100" />
            <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"><option value="ALL">All statuses</option><option value="INDEXED">Indexed</option><option value="PENDING">Pending / processing</option><option value="FAILED">Failed</option></select>
            <button onClick={loadDocuments} className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-blue-600 dark:border-slate-600 dark:text-blue-400">Refresh</button>
          </div>
        </div>
        
        {loading ? (
          <div className="p-8 text-center text-gray-500 dark:text-gray-400 dark:text-gray-400">Loading documents...</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left text-gray-800 dark:text-gray-100">
              <thead className="bg-gray-50 dark:bg-slate-800 text-gray-700 dark:text-gray-200 dark:text-gray-200 font-semibold">
                <tr>
                  <th className="px-4 py-3">Title / Filename</th>
                  <th className="px-4 py-3">Section</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">Subcategory</th>
                  <th className="px-4 py-3">Pertains To</th>
                  <th className="px-4 py-3">Size</th>
                  <th className="px-4 py-3">Uploaded</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200 dark:divide-slate-700">
                {visibleDocuments.map((doc) => (
                  <tr key={doc.id} className="hover:bg-gray-50 dark:hover:bg-slate-800 transition-colors">
                    <td className="px-4 py-3">
                      <div className="font-medium text-gray-900 dark:text-gray-100">{doc.title || doc.original_filename}</div>
                      <div className="text-xs text-gray-500 dark:text-gray-400 dark:text-gray-400">{doc.mime_type}</div>
                    </td>
                    <td className="px-4 py-3 text-gray-700 dark:text-gray-200">{doc.section_name || <span className="text-gray-400">—</span>}</td>
                    <td className="px-4 py-3 text-gray-700 dark:text-gray-200">{doc.category_name || <span className="text-gray-400">—</span>}</td>
                    <td className="px-4 py-3 text-gray-700 dark:text-gray-200">{doc.subcategory_name || <span className="text-gray-400">—</span>}</td>
                    <td className="px-4 py-3 text-gray-700 dark:text-gray-200 dark:text-gray-200">{doc.pertains_to_name ? <><span className="mr-1 text-xs text-slate-500">{doc.pertains_to_type ?? ""}</span>{doc.pertains_to_name}</> : <span className="text-gray-400">—</span>}</td>
                    <td className="px-4 py-3 text-gray-700 dark:text-gray-200">{formatSize(doc.size_bytes)}</td>
                    <td className="px-4 py-3 text-gray-700 dark:text-gray-200">
                      {new Date(doc.created_at).toLocaleDateString()}
                    </td>
                     <td className="px-4 py-3">
                      <span
                        title={doc.ocr_error || ''}
                        className={`inline-flex items-center px-2 py-1 rounded-full text-xs font-medium ${
                          (doc.ocr_status ?? doc.status) === 'INDEXED' ? 'bg-green-100 text-green-800' :
                          (doc.ocr_status ?? doc.status) === 'FAILED' ? 'bg-red-100 text-red-800' :
                          (doc.ocr_status ?? doc.status) === 'PROCESSING' ? 'bg-amber-100 text-amber-800' :
                          'bg-yellow-100 text-yellow-800'
                        }`}
                      >
                        {doc.ocr_status ?? doc.status ?? 'PENDING'}
                      </span>
                      <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">{Number(doc.chunk_count || 0)} searchable chunks</div>
                      {doc.ocr_error && <div className="mt-1 max-w-xs text-xs text-red-700 dark:text-red-300">{doc.ocr_error}</div>}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-3">
                        {(doc.mime_type === "application/pdf" || doc.mime_type.startsWith("image/")) && <button type="button" className="text-blue-600 dark:text-blue-400 hover:underline" onClick={() => void previewDocument(doc)}>Preview</button>}
                        {isDesktopOfficeFile(doc.original_filename) && <button type="button" className="text-blue-600 dark:text-blue-400 hover:underline disabled:opacity-50" disabled={openingId === doc.id} onClick={() => void openDesktopDocument(doc)}>{openingId === doc.id ? "Opening…" : "Open in Office"}</button>}
                        {(doc.ocr_status ?? doc.status) !== "INDEXED" && <button type="button" className="text-amber-700 dark:text-amber-300 hover:underline disabled:opacity-50" onClick={() => void reindexDocument(doc)}>Retry indexing</button>}
                        <button type="button" className="text-gray-600 dark:text-gray-300 hover:underline disabled:opacity-50" disabled={downloadingId === doc.id || openingId === doc.id} onClick={() => void downloadDocument(doc)}>{downloadingId === doc.id ? "Downloading…" : "Download"}</button>
                      </div>
                    </td>
                  </tr>
                ))}
                {visibleDocuments.length === 0 && (
                  <tr>
                    <td colSpan={9} className="px-4 py-12 text-center text-gray-500 dark:text-gray-400">
                      No documents uploaded yet. Use the form above to add one.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
      </div>
    </div>
    {previewUrl && <div role="dialog" aria-modal="true" aria-label={"Preview " + previewName} className="fixed inset-0 z-50 grid place-items-center bg-black/70 p-4">
      <section className="flex h-[90vh] w-full max-w-6xl flex-col overflow-hidden rounded-xl border border-slate-700 bg-white shadow-2xl dark:bg-slate-900">
        <header className="flex items-center justify-between gap-4 border-b border-slate-200 p-4 dark:border-slate-700">
          <div className="min-w-0"><h2 className="truncate font-semibold text-slate-900 dark:text-slate-100">{previewName}</h2><p className="text-xs text-slate-500 dark:text-slate-400">{previewMime}</p></div>
          <button type="button" onClick={closePreview} className="rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-700 hover:bg-slate-100 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800">Close</button>
        </header>
        <div className="min-h-0 flex-1 overflow-auto bg-slate-100 dark:bg-slate-950">
          {previewMime.startsWith("image/") ? <img src={previewUrl} alt={previewName} className="mx-auto block max-h-full max-w-full object-contain" /> : <iframe title={previewName} src={previewUrl} className="h-full min-h-[70vh] w-full border-0" />}
        </div>
      </section>
    </div>}
    </>
  );
}