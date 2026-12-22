import { useState, useEffect, useCallback, useRef } from "react";
import { API_BASE_URL } from "../services/smartdmsApi";
import type { ToastFn } from "../types";

interface DraftRecipient { id: string; recipient_name_snapshot: string; designation_snapshot?: string | null; recipient_role?: string | null; }

type MasterOption = { id: string; name?: string; unit_name?: string; category_name?: string; subcategory_name?: string; [key: string]: string | number | boolean | null | undefined };

interface Draft {
  id: string;
  draft_number: string;
  draft_title: string;
  subject?: string;
  reference_number?: string;
  reference_type?: string;
  draft_status: string;
  draft_format?: string;
  draft_nature?: string;
  origin_type?: string;
  linked_work_task_number?: string | null;
  linked_work_task_title?: string | null;
  approval_history?: { id: string; approval_sequence: number; approval_status: string; assigned_at?: string | null; decided_at?: string | null; decision_remarks?: string | null; approver_name?: string | null }[];
  enable_multi_sign?: boolean;
  approval_required?: boolean;
  language_name?: string;
  recipient_type_name?: string;
  created_at: string;
  office_file_number?: string;
  source_diary_number?: string;
  section_name?: string;
  category_name?: string;
  subcategory_name?: string;
  priority_name?: string;
  communication_type_name?: string;
  recipients?: DraftRecipient[];
  versions?: { id: string; version_number: number; version_status: string; draft_content?: string | null; content_plain_text?: string | null; created_at?: string; change_summary?: string | null; attachments?: { id: string; document_asset_id: string; original_filename: string; mime_type?: string | null; size_bytes?: number | null; description?: string | null }[] }[];
  pertains_to?: { id: string; contact_name_snapshot: string; designation_snapshot?: string | null; organization_snapshot?: string | null; identity_scope: string }[];
}

interface ReferenceItem {
  id: string;
  diary_number?: string;
  task_number?: string;
  title?: string;
  status?: string;
  file_number?: string;
  subject?: string;
  file_title?: string;
  sender_name_snapshot?: string;
}

export function Drafts({ toast }: { toast: ToastFn }) {
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [selected, setSelected] = useState<Draft | null>(null);
  const [editingSelected, setEditingSelected] = useState(false);
  const [selectedDraftContent, setSelectedDraftContent] = useState("");
  const [savingVersion, setSavingVersion] = useState(false);
  const [uploadingDraftAttachment, setUploadingDraftAttachment] = useState(false);

  // Form state
  const [draftTitle, setDraftTitle] = useState("");
  const [subject, setSubject] = useState("");
  const [draftFormat, setDraftFormat] = useState("LETTER");
  const [originType, setOriginType] = useState("FILE_CORRESPONDENCE");
  const [draftNature, setDraftNature] = useState("");
  const [linkedWorkTaskId, setLinkedWorkTaskId] = useState("");
  const [draftContent, setDraftContent] = useState("");
  const [contactSearch, setContactSearch] = useState("");
  const [contacts, setContacts] = useState<MasterOption[]>([]);
  const [selectedContactIds, setSelectedContactIds] = useState<string[]>([]);
  const [workTasks, setWorkTasks] = useState<ReferenceItem[]>([]);
  const [sourceReceiptId, setSourceReceiptId] = useState("");
  const [officeFileId, setOfficeFileId] = useState("");
  const [referenceNumber, setReferenceNumber] = useState("");
  const [sectionId, setSectionId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [subcategoryId, setSubcategoryId] = useState("");
  const [priorityId, setPriorityId] = useState("");
  const [communicationTypeId, setCommunicationTypeId] = useState("");
  const [languageId, setLanguageId] = useState("");
  const [recipientTypeId, setRecipientTypeId] = useState("");
  const [enableMultiSign, setEnableMultiSign] = useState(false);
  const [approvalRequired, setApprovalRequired] = useState(false);

  // Master data
  const [sections, setSections] = useState<MasterOption[]>([]);
  const [categories, setCategories] = useState<MasterOption[]>([]);
  const [subcategories, setSubcategories] = useState<MasterOption[]>([]);
  const [priorities, setPriorities] = useState<MasterOption[]>([]);
  const [communicationTypes, setCommunicationTypes] = useState<MasterOption[]>([]);
  const [languages, setLanguages] = useState<MasterOption[]>([]);
  const [recipientTypes, setRecipientTypes] = useState<MasterOption[]>([]);
  const [draftNatures, setDraftNatures] = useState<MasterOption[]>([]);
  const [dakReceipts, setDakReceipts] = useState<ReferenceItem[]>([]);
  const [officeFiles, setOfficeFiles] = useState<ReferenceItem[]>([]);
  const [officeFilesLoading, setOfficeFilesLoading] = useState(false);
  const officeFileRequestId = useRef(0);

  useEffect(() => { void Promise.resolve().then(() => { loadDrafts(); loadAllMasters(); }); }, []);

  async function loadDrafts() {
    setLoading(true);
    const token = localStorage.getItem('smartdms_access_token');
    if (!token) { setLoading(false); return; }
    try {
      const res = await fetch(`${API_BASE_URL}/api/drafts`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) {
        const data = await res.json();
        setDrafts(data.items || []);
      }
    } catch (err) {
      console.error("Failed to load drafts", err);
    } finally {
      setLoading(false);
    }
  }

  async function loadAllMasters() {
    const token = localStorage.getItem('smartdms_access_token');
    if (!token) return;
    const headers = { 'Authorization': `Bearer ${token}` };
    const load = async (name: string, setter: (v: MasterOption[]) => void, params = "") => {
      try {
        const res = await fetch(`${API_BASE_URL}/api/drafts/masters/${name}${params}`, { headers });
        if (res.ok) { const d = await res.json() as { items?: MasterOption[] }; setter(d.items || []); }
      } catch (err) { console.error(`Failed to load ${name}`, err); }
    };
    await Promise.all([
      load("organization-units", setSections),
      load("priority-levels", setPriorities),
      load("communication-types", setCommunicationTypes),
      load("languages", setLanguages),
      load("recipient-types", setRecipientTypes),
      load("draft-natures", setDraftNatures),
    ]);
  }

  async function loadCategories(sid: string) {
    const token = localStorage.getItem('smartdms_access_token');
    if (!token) return;
    try {
      const res = await fetch(`${API_BASE_URL}/api/drafts/masters/subject-categories?section_id=${sid}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) { const d = await res.json(); setCategories(d.items || []); }
    } catch (err) { console.error(err); }
  }

  async function loadSubcategories(cid: string) {
    const token = localStorage.getItem('smartdms_access_token');
    if (!token) return;
    try {
      const res = await fetch(`${API_BASE_URL}/api/drafts/masters/subcategories?section_id=${cid}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) { const d = await res.json(); setSubcategories(d.items || []); }
    } catch (err) { console.error(err); }
  }

  async function searchDakReceipts(q: string, fileId = officeFileId) {
    const token = localStorage.getItem('smartdms_access_token');
    if (!token) return;
    try {
      const res = await fetch(`${API_BASE_URL}/api/drafts/references/dak-receipts?q=${encodeURIComponent(q)}&office_file_id=${encodeURIComponent(fileId)}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) { const d = await res.json(); setDakReceipts(d.items || []); }
    } catch (err) { console.error(err); }
  }

  const searchOfficeFiles = useCallback(async (q: string, sid = sectionId) => {
    const requestId = ++officeFileRequestId.current;
    const token = localStorage.getItem('smartdms_access_token');
    if (!token || !sid) { setOfficeFiles([]); setOfficeFilesLoading(false); return; }
    setOfficeFilesLoading(true);
    try {
      const params = new URLSearchParams({ q, section_id: sid });
      const res = await fetch(`${API_BASE_URL}/api/drafts/references/office-files?${params.toString()}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) { const d = await res.json(); if (requestId === officeFileRequestId.current) setOfficeFiles(d.items || []); }
      else {
        const d = await res.json().catch(() => ({}));
        throw new Error(d.detail || `Could not load Office Files (HTTP ${res.status}).`);
      }
    } catch (err) {
      if (requestId === officeFileRequestId.current) {
        setOfficeFiles([]);
        toast(err instanceof Error ? err.message : 'Could not load Office Files.', 'error');
      }
    } finally {
      if (requestId === officeFileRequestId.current) setOfficeFilesLoading(false);
    }
  }, [sectionId, toast]);


  async function searchContacts(q: string) {
    const token = localStorage.getItem('smartdms_access_token');
    if (!token) return;
    try {
      const res = await fetch(`${API_BASE_URL}/api/drafts/references/contacts?q=${encodeURIComponent(q)}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) { const d = await res.json(); setContacts(d.items || []); }
    } catch (err) { console.error(err); }
  }

  async function loadTasksForFile(fileId: string) {
    const token = localStorage.getItem('smartdms_access_token');
    if (!token || !fileId) { setWorkTasks([]); return; }
    try {
      const res = await fetch(`${API_BASE_URL}/api/drafts/references/work-tasks?office_file_id=${encodeURIComponent(fileId)}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) { const d = await res.json(); setWorkTasks(d.items || []); }
    } catch (err) { console.error(err); }
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    const token = localStorage.getItem('smartdms_access_token');
    if (!token) { toast("Please sign in again.", "error"); return; }

    setCreating(true);
    const formData = new FormData();
    formData.append("draft_title", draftTitle);
    if (subject) formData.append("subject", subject);
    formData.append("draft_format", draftFormat);
    formData.append("reference_type", originType === "DAK_REPLY" ? "DAK_RECEIPT" : "OFFICE_FILE");
    formData.append("office_file_id", officeFileId);
    formData.append("draft_nature", draftNature);
    formData.append("origin_type", originType);
    formData.append("content", draftContent);
    if (sourceReceiptId) formData.append("source_receipt_id", sourceReceiptId);
    if (originType === "TASK_CORRESPONDENCE" && linkedWorkTaskId) formData.append("linked_work_task_id", linkedWorkTaskId);
    selectedContactIds.forEach(id => formData.append("pertains_to_contact_ids", id));
    if (referenceNumber) formData.append("reference_number", referenceNumber);
    if (sectionId) formData.append("section_id", sectionId);
    if (categoryId) formData.append("category_id", categoryId);
    if (subcategoryId) formData.append("subcategory_id", subcategoryId);
    if (priorityId) formData.append("priority_id", priorityId);
    if (communicationTypeId) formData.append("communication_type_id", communicationTypeId);
    if (languageId) formData.append("language_id", languageId);
    if (recipientTypeId) formData.append("recipient_type_id", recipientTypeId);
    formData.append("enable_multi_sign", String(enableMultiSign));
    formData.append("approval_required", String(approvalRequired));

    try {
      const res = await fetch(`${API_BASE_URL}/api/drafts`, {
        method: "POST",
        headers: { 'Authorization': `Bearer ${token}` },
        body: formData,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to create draft");
      }
      const data = await res.json();
      toast(`Draft created: ${data.draft_number}`, "success");
      resetForm();
      setFormOpen(false);
      loadDrafts();
    } catch (err: unknown) {
      toast(`Failed: ${err instanceof Error ? err.message : String(err)}`, "error");
    } finally {
      setCreating(false);
    }
  }

  function resetForm() {
    setDraftTitle(""); setSubject(""); setDraftFormat("LETTER");
    setOriginType("FILE_CORRESPONDENCE"); setDraftNature("");
    setSourceReceiptId(""); setOfficeFileId(""); setReferenceNumber(""); setLinkedWorkTaskId("");
    setDraftContent(""); setSelectedContactIds([]);
    setSectionId(""); setCategoryId(""); setSubcategoryId("");
    setPriorityId(""); setCommunicationTypeId(""); setLanguageId(""); setRecipientTypeId("");
    setEnableMultiSign(false); setApprovalRequired(false);
  }


  async function submitDraft(draft: Draft) {
    const token = localStorage.getItem('smartdms_access_token');
    if (!token) { toast("Please sign in again.", "error"); return; }
    try {
      const res = await fetch(`${API_BASE_URL}/api/approvals/drafts/${encodeURIComponent(draft.id)}/submit`, {
        method: "POST",
        headers: { 'Authorization': `Bearer ${token}` },
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Could not submit draft.");
      toast(data.status === "PENDING_APPROVAL" ? "Sent to Admin for approval." : "Draft approved; approval was not required.", "success");
      await loadDrafts();
    } catch (err) {
      toast(`Failed: ${err instanceof Error ? err.message : String(err)}`, "error");
    }
  }

  async function openDetails(draft: Draft) {
    const token = localStorage.getItem('smartdms_access_token');
    if (!token) return;
    try {
      const res = await fetch(`${API_BASE_URL}/api/drafts/${draft.id}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) {
        const data = await res.json();
        setSelected(data);
        setSelectedDraftContent(data.versions?.[0]?.content_plain_text || data.versions?.[0]?.draft_content || "");
        setEditingSelected(false);
      }
    } catch (err) { console.error(err); }
  }

  async function uploadDraftAttachment(file: File) {
    if (!selected?.versions?.[0]?.id) {
      toast("Save the draft content before attaching a file.", "error");
      return;
    }
    const token = localStorage.getItem("smartdms_access_token");
    if (!token) { toast("Please sign in again.", "error"); return; }
    const form = new FormData();
    form.append("file", file);
    form.append("context_type", "DRAFT_VERSION");
    form.append("context_id", selected.versions[0].id);
    form.append("retention_type", "PERM");
    form.append("index_in_search", "true");
    setUploadingDraftAttachment(true);
    try {
      const response = await fetch(`${API_BASE_URL}/api/ingestion/upload-and-index`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.detail || "Draft attachment upload failed.");
      toast("Attachment uploaded and linked to this draft version.", "success");
      await openDetails(selected);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Draft attachment upload failed.", "error");
    } finally {
      setUploadingDraftAttachment(false);
    }
  }

  async function downloadDraftAttachment(assetId: string, filename: string) {
    const token = localStorage.getItem("smartdms_access_token");
    if (!token) { toast("Please sign in again.", "error"); return; }
    try {
      const response = await fetch(`${API_BASE_URL}/api/ingestion/files/${encodeURIComponent(assetId)}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) throw new Error(`Attachment download failed (HTTP ${response.status}).`);
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Attachment download failed.", "error");
    }
  }

  async function saveSelectedVersion() {
    if (!selected || !selectedDraftContent.trim()) {
      toast("Draft content cannot be empty.", "error");
      return;
    }
    const token = localStorage.getItem("smartdms_access_token");
    if (!token) { toast("Please sign in again.", "error"); return; }
    setSavingVersion(true);
    try {
      const response = await fetch(`${API_BASE_URL}/api/drafts/${encodeURIComponent(selected.id)}/versions`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({ content: selectedDraftContent, change_summary: "Edited from Drafts & Notes" }),
      });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.detail || "Draft revision could not be saved.");
      toast(`Draft version ${body.version_number} saved.`, "success");
      setEditingSelected(false);
      await openDetails(selected);
      await loadDrafts();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Draft revision could not be saved.", "error");
    } finally {
      setSavingVersion(false);
    }
  }

  return (
    <div className="p-6 max-w-7xl mx-auto">
      <div className="flex justify-between items-center mb-6">
        <h1 className="text-2xl font-bold">Outgoing Drafts</h1>
        <button
          onClick={() => setFormOpen(!formOpen)}
          className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700"
        >
          {formOpen ? "Close Form" : "+ New Draft"}
        </button>
      </div>

      {/* Create Form */}
      {formOpen && (
        <div className="bg-white rounded-lg shadow p-6 mb-6 border border-gray-200">
          <h2 className="text-lg font-semibold mb-4">Create New Draft</h2>
          <form onSubmit={handleCreate} className="space-y-4">
            
            {/* Step 1: Section, then Step 2: Office File scoped to that section */}
            <div className="border-b pb-4">
              <h3 className="text-sm font-semibold text-gray-700 mb-2">Step 1 — Select Section *</h3>
              <select required value={sectionId} onChange={e => {
                  const nextSectionId = e.target.value;
                  setSectionId(nextSectionId);
                  setOfficeFileId("");
                  setOfficeFiles([]);
                  setSourceReceiptId("");
                  setDakReceipts([]);
                  setLinkedWorkTaskId("");
                  setWorkTasks([]);
                  setCategoryId("");
                  setSubcategoryId("");
                  setCategories([]);
                  setSubcategories([]);
                  if (nextSectionId) {
                    void loadCategories(nextSectionId);
                    void searchOfficeFiles("", nextSectionId);
                  }
                }} className="w-full border border-gray-300 rounded px-3 py-2">
                <option value="">— Select Section —</option>
                {sections.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
              <label className="block text-sm font-medium text-gray-700 mt-3 mb-1">Step 2 — Select Office File *</label>
              <input type="text" disabled={!sectionId} placeholder={sectionId ? "Search this section's files by number or title..." : "Select a section first"} onChange={e => searchOfficeFiles(e.target.value, sectionId)} className="w-full border border-gray-300 rounded px-3 py-2 mb-2 disabled:bg-gray-100" />
              <select required disabled={!sectionId} value={officeFileId} onChange={e => { const nextFileId = e.target.value; setOfficeFileId(nextFileId); setSourceReceiptId(""); setDakReceipts([]); setLinkedWorkTaskId(""); void loadTasksForFile(nextFileId); if ((originType === "DAK_REPLY" || originType === "TASK_CORRESPONDENCE" || originType === "OTHER_FILE_CORRESPONDENCE") && nextFileId) void searchDakReceipts("", nextFileId); }} className="w-full border border-gray-300 rounded px-3 py-2 disabled:bg-gray-100">
                <option value="">{sectionId ? "— Select Office File —" : "— Select Section First —"}</option>
                {officeFiles.map(f => <option key={f.id} value={f.id}>{f.file_number} — {f.file_title}</option>)}
              </select>
              {sectionId && officeFilesLoading && <p className="text-xs text-gray-500 mt-1">Loading registered Office Files for this section…</p>}
              {sectionId && !officeFilesLoading && officeFiles.length === 0 && <p className="text-xs text-amber-700 mt-1">No registered Office Files found in this section. Check the selected section or file registration.</p>}
              {sectionId && !officeFilesLoading && officeFiles.length > 0 && <p className="text-xs text-gray-500 mt-1">{officeFiles.length} registered file(s) available in this section.</p>}
            </div>

            {/* Row 1: Title, Subject, Format */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Draft Title *</label>
                <input
                  type="text"
                  value={draftTitle}
                  onChange={(e) => setDraftTitle(e.target.value)}
                  required
                  className="w-full border border-gray-300 rounded px-3 py-2"
                  placeholder="e.g., Reply to Leave Application"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Subject</label>
                <input
                  type="text"
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                  className="w-full border border-gray-300 rounded px-3 py-2"
                  placeholder="Brief subject line"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Draft Format *</label>
                <select
                  value={draftFormat}
                  onChange={(e) => setDraftFormat(e.target.value)}
                  className="w-full border border-gray-300 rounded px-3 py-2"
                >
                  <option value="LETTER">Letter</option>
                  <option value="MEMO">Memo</option>
                  <option value="NOTE">Note</option>
                  <option value="ORDER">Order</option>
                  <option value="REPORT">Report</option>
                </select>
              </div>
            </div>

            {/* Step 2: Draft Origin / Nature of Correspondence */}
            <div className="border-t pt-4">
              <h3 className="text-sm font-semibold text-gray-700 mb-2">Step 3 — Draft Origin / Nature of Correspondence</h3>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div><label className="block text-sm font-medium text-gray-700 mb-1">Drafting Type *</label>
                  <select required value={originType} onChange={e => { const next = e.target.value; setOriginType(next); setSourceReceiptId(""); setLinkedWorkTaskId(""); setReferenceNumber(""); if ((next === "DAK_REPLY" || next === "TASK_CORRESPONDENCE" || next === "OTHER_FILE_CORRESPONDENCE") && officeFileId) void searchDakReceipts("", officeFileId); }} className="w-full border border-gray-300 rounded px-3 py-2">
                    <option value="DAK_REPLY">Reply to Registered Correspondence</option>
                    <option value="TASK_CORRESPONDENCE">Task-Related Correspondence</option>
                    <option value="FILE_CORRESPONDENCE">New Correspondence on Office File</option>
                    <option value="OTHER_FILE_CORRESPONDENCE">Other File-Related Correspondence</option>
                  </select>
                </div>
                <div><label className="block text-sm font-medium text-gray-700 mb-1">Draft Nature *</label>
                  <select required value={draftNature} onChange={e => setDraftNature(e.target.value)} className="w-full border border-gray-300 rounded px-3 py-2">
                    <option value="">— Select nature —</option>
                    {draftNatures.map(n => <option key={n.id} value={n.name}>{n.name}</option>)}
                  </select>
                </div>

              </div>
              {(originType === "DAK_REPLY" || originType === "TASK_CORRESPONDENCE" || originType === "OTHER_FILE_CORRESPONDENCE") && <div className="mt-3">
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  {originType === "DAK_REPLY" ? "Registered DAK *" : "Related Registered DAK (Optional)"}
                </label>
                <input type="text" disabled={!officeFileId} placeholder="Search diary number, subject or sender..." onChange={e => searchDakReceipts(e.target.value, officeFileId)} className="w-full border border-gray-300 rounded px-3 py-2 mb-2 disabled:bg-gray-100" />
                <select required={originType === "DAK_REPLY"} disabled={!officeFileId} value={sourceReceiptId} onChange={e => setSourceReceiptId(e.target.value)} className="w-full border border-gray-300 rounded px-3 py-2 disabled:bg-gray-100">
                  <option value="">{officeFileId ? "— Select registered DAK —" : "— Select Office File First —"}</option>
                  {dakReceipts.map(r => <option key={r.id} value={r.id}>{r.diary_number} — {r.subject || ""}</option>)}
                </select>
              </div>}
              {originType === "OTHER_FILE_CORRESPONDENCE" && <div className="mt-3">
                <label className="block text-sm font-medium text-gray-700 mb-1">Related Reference No. (Optional)</label>
                <input value={referenceNumber} onChange={e => setReferenceNumber(e.target.value)}
                  maxLength={250} placeholder="Enter an external or previous correspondence reference"
                  className="w-full border border-gray-300 rounded px-3 py-2" />
              </div>}
              {originType === "TASK_CORRESPONDENCE" && <div className="mt-3">
                <label className="block text-sm font-medium text-gray-700 mb-1">Related Work Task *</label>
                <select required value={linkedWorkTaskId} onChange={e => setLinkedWorkTaskId(e.target.value)} disabled={!officeFileId} className="w-full border border-gray-300 rounded px-3 py-2">
                  <option value="">— Select task from this Office File —</option>
                  {workTasks.map(t => <option key={t.id} value={t.id}>{t.task_number || t.id} — {t.title || ""} ({t.status || ""})</option>)}
                </select>
              </div>}
              <div className="mt-3">
                <label className="block text-sm font-medium text-gray-700 mb-1">Pertains To (Internal / External Contacts)</label>
                <input value={contactSearch} onChange={e => { setContactSearch(e.target.value); void searchContacts(e.target.value); }} placeholder="Search contact name, designation or organisation..." className="w-full border border-gray-300 rounded px-3 py-2 mb-2" />
                {selectedContactIds.length > 0 && <div className="flex flex-wrap gap-2 mb-2">
                  {selectedContactIds.map(id => {
                    const contact = contacts.find(item => item.id === id);
                    return <span key={id} className="inline-flex items-center gap-2 rounded-full bg-blue-50 text-blue-800 px-3 py-1 text-xs">
                      {contact?.contact_name || id}
                      <button type="button" aria-label="Remove contact" onClick={() => setSelectedContactIds(items => items.filter(value => value !== id))}>×</button>
                    </span>;
                  })}
                </div>}
                <div className="w-full border border-gray-200 rounded-md max-h-52 overflow-y-auto divide-y">
                  {contacts.length === 0 ? <p className="p-3 text-sm text-gray-500">Search to find internal or external contacts.</p> :
                    contacts.map(contact => <label key={contact.id} className="flex items-center gap-3 px-3 py-2 text-sm hover:bg-gray-50 cursor-pointer">
                      <input type="checkbox" checked={selectedContactIds.includes(contact.id)}
                        onChange={event => setSelectedContactIds(items => event.target.checked
                          ? [...items, contact.id]
                          : items.filter(value => value !== contact.id))} />
                      <span>{contact.contact_name} <span className="text-gray-500">— {contact.designation || contact.organization_name || contact.identity_scope}</span></span>
                    </label>)}
                </div>
                <small className="text-gray-500">{selectedContactIds.length} contact(s) selected. Multiple selection is supported without keyboard shortcuts.</small>
              </div>
            </div>

            {/* Category and Subcategory are dependent on the Step 1 Section */}
            <div className="border-t pt-4">
              <h3 className="text-sm font-semibold text-gray-700 mb-2">Classification</h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Category</label>
                  <select
                    value={categoryId}
                    onChange={(e) => { const nextCategoryId = e.target.value; setCategoryId(nextCategoryId); setSubcategoryId(""); setSubcategories([]); if (nextCategoryId) void loadSubcategories(nextCategoryId); }}
                    disabled={!sectionId}
                    className="w-full border border-gray-300 rounded px-3 py-2 disabled:bg-gray-100"
                  >
                    <option value="">— Select Category —</option>
                    {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Subcategory</label>
                  <select
                    value={subcategoryId}
                    onChange={(e) => setSubcategoryId(e.target.value)}
                    disabled={!categoryId}
                    className="w-full border border-gray-300 rounded px-3 py-2 disabled:bg-gray-100"
                  >
                    <option value="">— Select Subcategory —</option>
                    {subcategories.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </select>
                </div>
              </div>
            </div>

            {/* Row 4: Communication / Priority / Language / Recipient Type */}
            <div className="border-t pt-4">
              <h3 className="text-sm font-semibold text-gray-700 mb-2">Correspondence Details</h3>
              <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Communication Type</label>
                  <select
                    required
                    value={communicationTypeId}
                    onChange={(e) => setCommunicationTypeId(e.target.value)}
                    className="w-full border border-gray-300 rounded px-3 py-2"
                  >
                    <option value="">— Select —</option>
                    {communicationTypes.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Priority</label>
                  <select
                    value={priorityId}
                    onChange={(e) => setPriorityId(e.target.value)}
                    className="w-full border border-gray-300 rounded px-3 py-2"
                  >
                    <option value="">— Select —</option>
                    {priorities.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Language</label>
                  <select
                    value={languageId}
                    onChange={(e) => setLanguageId(e.target.value)}
                    className="w-full border border-gray-300 rounded px-3 py-2"
                  >
                    <option value="">— Select —</option>
                    {languages.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Recipient Type</label>
                  <select
                    value={recipientTypeId}
                    onChange={(e) => setRecipientTypeId(e.target.value)}
                    className="w-full border border-gray-300 rounded px-3 py-2"
                  >
                    <option value="">— Select —</option>
                    {recipientTypes.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
                  </select>
                </div>
              </div>
            </div>

            <div className="border-t pt-4">
              <h3 className="text-sm font-semibold text-gray-700 mb-2">Draft Content *</h3>
              <textarea required minLength={1} rows={18} value={draftContent} onChange={e => setDraftContent(e.target.value)} className="w-full border border-gray-300 rounded px-3 py-3 min-h-[28rem] leading-7" placeholder="Write or paste the complete draft content here..." />
              <p className="text-xs text-gray-500 mt-1">AI-assisted drafting can be integrated here in a future phase.</p>
            </div>

            {/* Row 5: Flags */}
            <div className="border-t pt-4 flex gap-6">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={enableMultiSign}
                  onChange={(e) => setEnableMultiSign(e.target.checked)}
                />
                <span className="text-sm">Enable multi-sign</span>
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={approvalRequired}
                  onChange={(e) => setApprovalRequired(e.target.checked)}
                />
                <span className="text-sm">Approval required</span>
              </label>
            </div>

            {/* Submit */}
            <div className="border-t pt-4 flex gap-3">
              <button
                type="submit"
                disabled={creating || !draftTitle || !officeFileId || !draftNature || !communicationTypeId || !draftContent.trim()}
                className="bg-blue-600 text-white px-6 py-2 rounded hover:bg-blue-700 disabled:bg-gray-400"
              >
                {creating ? "Creating..." : "Create Draft"}
              </button>
              <button
                type="button"
                onClick={() => { resetForm(); setFormOpen(false); }}
                className="bg-gray-200 text-gray-700 px-6 py-2 rounded hover:bg-gray-300"
              >
                Cancel
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Drafts List */}
      <div className="bg-white rounded-lg shadow border border-gray-200">
        <div className="p-4 border-b flex justify-between items-center">
          <h2 className="text-lg font-semibold">All Drafts ({drafts.length})</h2>
          <button onClick={loadDrafts} className="text-sm text-blue-600 hover:underline">Refresh</button>
        </div>
        {loading ? (
          <div className="p-8 text-center text-gray-500">Loading...</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-gray-50">
                <tr>
                  <th className="px-4 py-3">Draft Number</th>
                  <th className="px-4 py-3">Title / Subject</th>
                  <th className="px-4 py-3">Reference</th>
                  <th className="px-4 py-3">Section</th>
                  <th className="px-4 py-3">Priority</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Created</th>
                  <th className="px-4 py-3">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {drafts.map((d) => (
                  <tr key={d.id} className="hover:bg-gray-50">
                    <td className="px-4 py-3 font-mono text-xs">{d.draft_number}</td>
                    <td className="px-4 py-3">
                      <div className="font-medium">{d.draft_title}</div>
                      {d.subject && <div className="text-xs text-gray-500">{d.subject}</div>}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {d.office_file_number && (
                        <span className="block text-green-700">File: {d.office_file_number}</span>
                      )}
                      {d.source_diary_number && (
                        <span className="block text-blue-700">DAK: {d.source_diary_number}</span>
                      )}
                      {!d.office_file_number && !d.source_diary_number && d.reference_number && (
                        <span className="text-gray-600">Ref: {d.reference_number}</span>
                      )}
                      {!d.office_file_number && !d.source_diary_number && !d.reference_number && (
                        <span className="text-gray-400">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3">{d.section_name || "—"}</td>
                    <td className="px-4 py-3">{d.priority_name || "—"}</td>
                    <td className="px-4 py-3">
                      <span className={`inline-flex items-center px-2 py-1 rounded-full text-xs font-medium ${
                        d.draft_status === "DRAFT" ? "bg-gray-100 text-gray-800" :
                        d.draft_status === "PENDING_APPROVAL" ? "bg-yellow-100 text-yellow-800" :
                        d.draft_status === "APPROVED" ? "bg-green-100 text-green-800" :
                        d.draft_status === "DISPATCHED" ? "bg-blue-100 text-blue-800" :
                        "bg-red-100 text-red-800"
                      }`}>
                        {d.draft_status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-xs">{new Date(d.created_at).toLocaleDateString()}</td>
                    <td className="px-4 py-3">
                      <button
                        onClick={() => openDetails(d)}
                        className="text-blue-600 hover:underline text-xs"
                      >
                        Open
                      </button>
                      {(d.draft_status === "DRAFT" || d.draft_status === "WORKING") && (
                        <button onClick={() => void submitDraft(d)} className="ml-3 text-green-700 hover:underline text-xs">
                          {d.approval_required ? "Send to Admin Approval" : "Finalize Draft"}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
                {drafts.length === 0 && (
                  <tr>
                    <td colSpan={8} className="px-4 py-12 text-center text-gray-500">
                      No drafts yet. Click "+ New Draft" to create one.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Detail Panel */}
      {selected && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-lg shadow-xl max-w-3xl w-full max-h-[90vh] overflow-y-auto p-6">
            <div className="flex justify-between items-start mb-4">
              <div>
                <h2 className="text-xl font-bold">{selected.draft_title}</h2>
                <p className="text-sm text-gray-500 font-mono">{selected.draft_number}</p>
              </div>
              <div className="flex items-center gap-3">
                <button onClick={() => toast("Digital signing is not available yet. This draft has not been signed.", "info")} className="px-3 py-1 rounded border border-amber-500 text-amber-700 text-sm">Sign</button>
                {["DRAFT", "WORKING", "REJECTED"].includes(selected.draft_status) && <button onClick={() => setEditingSelected(true)} className="px-3 py-1 rounded border text-sm">Edit Draft</button>}
                <button onClick={() => setSelected(null)} className="text-gray-500 hover:text-gray-700 text-2xl">×</button>
              </div>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm">
              <div><strong>Subject:</strong> {selected.subject || "—"}</div>
              <div><strong>Draft Format:</strong> {selected.draft_format || "—"}</div>
              <div><strong>Drafting Type:</strong> {selected.origin_type || "—"}</div>
              <div><strong>Draft Nature:</strong> {selected.draft_nature || "—"}</div>
              <div><strong>Office File:</strong> {selected.office_file_number || "—"}</div>
              <div><strong>Registered DAK:</strong> {selected.source_diary_number || "—"}</div>
              <div><strong>Related Work Task:</strong> {selected.linked_work_task_number ? `${selected.linked_work_task_number} — ${selected.linked_work_task_title || ""}` : "—"}</div>
              <div><strong>Section:</strong> {selected.section_name || "—"}</div>
              <div><strong>Category:</strong> {selected.category_name || "—"}</div>
              <div><strong>Subcategory:</strong> {selected.subcategory_name || "—"}</div>
              <div><strong>Communication Type:</strong> {selected.communication_type_name || "—"}</div>
              <div><strong>Priority:</strong> {selected.priority_name || "—"}</div>
              <div><strong>Language:</strong> {selected.language_name || "—"}</div>
              <div><strong>Recipient Type:</strong> {selected.recipient_type_name || "—"}</div>
              <div><strong>Approval Required:</strong> {selected.approval_required ? "Yes" : "No"}</div>
              <div><strong>Multi-sign Required:</strong> {selected.enable_multi_sign ? "Yes" : "No"}</div>
              <div><strong>Status:</strong> {selected.draft_status}</div>
            </div>
            {selected.pertains_to && selected.pertains_to.length > 0 && (
              <div className="mt-4">
                <h3 className="font-semibold mb-2">Pertains To</h3>
                <ul className="text-sm space-y-1">
                  {selected.pertains_to.map(p => <li key={p.id} className="border-l-2 border-indigo-400 pl-2">
                    {p.contact_name_snapshot} {p.designation_snapshot ? `· ${p.designation_snapshot}` : ""} {p.organization_snapshot ? `· ${p.organization_snapshot}` : ""}
                    <span className="text-gray-500 ml-2">[{p.identity_scope}]</span>
                  </li>)}
                </ul>
              </div>
            )}
            <div className="mt-5">
              <h3 className="font-semibold mb-2">Draft Content {selected.versions?.[0] ? `· Version ${selected.versions[0].version_number}` : ""}</h3>
              {editingSelected ? <>
                <textarea rows={18} value={selectedDraftContent} onChange={e => setSelectedDraftContent(e.target.value)}
                  className="w-full border rounded-md p-4 text-sm min-h-[28rem] leading-7" />
                <div className="flex gap-2 mt-3">
                  <button type="button" className="px-4 py-2 rounded border" disabled={savingVersion}
                    onClick={() => { setEditingSelected(false); setSelectedDraftContent(selected.versions?.[0]?.content_plain_text || selected.versions?.[0]?.draft_content || ""); }}>Cancel</button>
                  <button type="button" className="px-4 py-2 rounded bg-blue-600 text-white" disabled={savingVersion || !selectedDraftContent.trim()}
                    onClick={() => void saveSelectedVersion()}>{savingVersion ? "Saving…" : "Save New Version"}</button>
                </div>
              </> : <div className="border rounded-md p-4 bg-gray-50 whitespace-pre-wrap text-sm max-h-96 overflow-y-auto">
                {selected.versions?.[0]?.content_plain_text || selected.versions?.[0]?.draft_content || "No content saved."}
              </div>}
            </div>
            {selected.versions?.[0] && (
              <div className="mt-4 border rounded-md p-4">
                <div className="flex items-center justify-between gap-3 flex-wrap">
                  <h3 className="font-semibold">Draft Attachments · Version {selected.versions[0].version_number}</h3>
                  {["DRAFT", "WORKING", "REJECTED"].includes(selected.draft_status) && (
                    <label className="px-3 py-2 rounded border text-sm cursor-pointer">
                      {uploadingDraftAttachment ? "Uploading…" : "Attach Supporting File"}
                      <input type="file" hidden disabled={uploadingDraftAttachment}
                        accept=".pdf,.doc,.docx,.odt,.xls,.xlsx,.ppt,.pptx,.txt"
                        onChange={event => {
                          const file = event.target.files?.[0];
                          event.target.value = "";
                          if (file) void uploadDraftAttachment(file);
                        }} />
                    </label>
                  )}
                </div>
                {(selected.versions[0].attachments ?? []).length === 0 ?
                  <p className="text-sm text-gray-500 mt-2">No supporting files attached to this version.</p> :
                  <ul className="mt-2 space-y-2">
                    {selected.versions[0].attachments?.map(attachment => (
                      <li key={attachment.id} className="flex items-center justify-between gap-3 flex-wrap text-sm">
                        <span>📎 {attachment.original_filename} {attachment.size_bytes ? <span className="text-gray-500">({Math.ceil(attachment.size_bytes / 1024)} KB)</span> : null}</span>
                        <button type="button" className="text-blue-700 hover:underline"
                          onClick={() => void downloadDraftAttachment(attachment.document_asset_id, attachment.original_filename)}>Download</button>
                      </li>
                    ))}
                  </ul>}
              </div>
            )}
            {selected.versions && selected.versions.length > 0 && (
              <div className="mt-4 border rounded-md p-4">
                <h3 className="font-semibold mb-2">Version History</h3>
                <div className="space-y-2">
                  {selected.versions.map(version => (
                    <div key={version.id} className="flex items-start justify-between gap-3 border-b last:border-b-0 pb-2">
                      <div>
                        <strong>Version {version.version_number}</strong>
                        <div className="text-xs text-gray-500">
                          {version.created_at ? new Date(version.created_at).toLocaleString() : ""}
                          {version.change_summary ? ` · ${version.change_summary}` : ""}
                        </div>
                      </div>
                      <span className="text-xs rounded-full bg-gray-100 px-2 py-1">{version.version_status}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
            {selected.approval_history && selected.approval_history.length > 0 && (
              <div className="mt-4 border rounded-md p-4">
                <h3 className="font-semibold mb-2">Admin Approval History</h3>
                <div className="space-y-2">
                  {selected.approval_history.map(item => (
                    <div key={item.id} className="border-b last:border-b-0 pb-2 text-sm">
                      <div className="flex flex-wrap justify-between gap-2">
                        <strong>Submission {item.approval_sequence} · {item.approval_status}</strong>
                        <span className="text-xs text-gray-500">{item.decided_at ? new Date(item.decided_at).toLocaleString() : `Submitted ${item.assigned_at ? new Date(item.assigned_at).toLocaleString() : "—"}`}</span>
                      </div>
                      {item.approver_name && <div className="text-xs text-gray-500">Decided by {item.approver_name}</div>}
                      {item.decision_remarks && <p className="mt-1 text-gray-700">{item.decision_remarks}</p>}
                    </div>
                  ))}
                </div>
              </div>
            )}
            {selected.recipients && selected.recipients.length > 0 && (
              <div className="mt-4">
                <h3 className="font-semibold mb-2">Recipients ({selected.recipients.length})</h3>
                <ul className="text-sm space-y-1">
                  {selected.recipients.map(r => (
                    <li key={r.id} className="border-l-2 border-blue-400 pl-2">
                      {r.recipient_name_snapshot} {r.designation_snapshot && `(${r.designation_snapshot})`}
                      <span className="text-gray-500 ml-2">[{r.recipient_role}]</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}