import { useState, useEffect } from "react";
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
  created_at: string;
  office_file_number?: string;
  source_diary_number?: string;
  section_name?: string;
  category_name?: string;
  subcategory_name?: string;
  priority_name?: string;
  communication_type_name?: string;
  recipients?: DraftRecipient[];
}

interface ReferenceItem {
  id: string;
  diary_number?: string;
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

  // Form state
  const [draftTitle, setDraftTitle] = useState("");
  const [subject, setSubject] = useState("");
  const [draftFormat, setDraftFormat] = useState("LETTER");
  const [referenceType, setReferenceType] = useState("NONE");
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
  const [dakReceipts, setDakReceipts] = useState<ReferenceItem[]>([]);
  const [officeFiles, setOfficeFiles] = useState<ReferenceItem[]>([]);

  useEffect(() => { void Promise.resolve().then(() => { loadDrafts(); loadAllMasters(); }); }, []);

  useEffect(() => {
    if (sectionId) loadCategories(sectionId);
    else { queueMicrotask(() => { setCategories([]); setCategoryId(""); setSubcategories([]); setSubcategoryId(""); }); }
  }, [sectionId]);

  useEffect(() => {
    if (categoryId) loadSubcategories(categoryId);
    else { queueMicrotask(() => { setSubcategories([]); setSubcategoryId(""); }); }
  }, [categoryId]);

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

  async function searchDakReceipts(q: string) {
    const token = localStorage.getItem('smartdms_access_token');
    if (!token) return;
    try {
      const res = await fetch(`${API_BASE_URL}/api/drafts/references/dak-receipts?q=${encodeURIComponent(q)}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) { const d = await res.json(); setDakReceipts(d.items || []); }
    } catch (err) { console.error(err); }
  }

  async function searchOfficeFiles(q: string) {
    const token = localStorage.getItem('smartdms_access_token');
    if (!token) return;
    try {
      const res = await fetch(`${API_BASE_URL}/api/drafts/references/office-files?q=${encodeURIComponent(q)}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) { const d = await res.json(); setOfficeFiles(d.items || []); }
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
    formData.append("reference_type", referenceType);
    if (referenceType === "DAK_RECEIPT" && sourceReceiptId) formData.append("source_receipt_id", sourceReceiptId);
    if (referenceType === "OFFICE_FILE" && officeFileId) formData.append("office_file_id", officeFileId);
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
    setReferenceType("NONE"); setSourceReceiptId(""); setOfficeFileId(""); setReferenceNumber("");
    setSectionId(""); setCategoryId(""); setSubcategoryId("");
    setPriorityId(""); setCommunicationTypeId(""); setLanguageId(""); setRecipientTypeId("");
    setEnableMultiSign(false); setApprovalRequired(false);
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
      }
    } catch (err) { console.error(err); }
  }

  return (
    <div className="p-6 max-w-7xl mx-auto">
      <div className="flex justify-between items-center mb-6">
        <h1 className="text-2xl font-bold">Drafts & Notes</h1>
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

            {/* Row 2: Draft For (Reference) */}
            <div className="border-t pt-4">
              <h3 className="text-sm font-semibold text-gray-700 mb-2">Draft For (Reference)</h3>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Reference Type</label>
                  <select
                    value={referenceType}
                    onChange={(e) => {
                      setReferenceType(e.target.value);
                      setSourceReceiptId("");
                      setOfficeFileId("");
                    }}
                    className="w-full border border-gray-300 rounded px-3 py-2"
                  >
                    <option value="NONE">No reference</option>
                    <option value="DAK_RECEIPT">Incoming Dak (receipt)</option>
                    <option value="OFFICE_FILE">Office File</option>
                  </select>
                </div>
                {referenceType === "DAK_RECEIPT" && (
                  <div className="md:col-span-2">
                    <label className="block text-sm font-medium text-gray-700 mb-1">Select Dak Receipt *</label>
                    <input
                      type="text"
                      placeholder="Search by diary number, subject, or sender..."
                      onChange={(e) => searchDakReceipts(e.target.value)}
                      className="w-full border border-gray-300 rounded px-3 py-2 mb-2"
                    />
                    <select
                      value={sourceReceiptId}
                      onChange={(e) => setSourceReceiptId(e.target.value)}
                      required
                      className="w-full border border-gray-300 rounded px-3 py-2"
                    >
                      <option value="">— Select Dak —</option>
                      {dakReceipts.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.diary_number} — {r.subject?.slice(0, 60) || "(no subject)"}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
                {referenceType === "OFFICE_FILE" && (
                  <div className="md:col-span-2">
                    <label className="block text-sm font-medium text-gray-700 mb-1">Select Office File *</label>
                    <input
                      type="text"
                      placeholder="Search by file number or title..."
                      onChange={(e) => searchOfficeFiles(e.target.value)}
                      className="w-full border border-gray-300 rounded px-3 py-2 mb-2"
                    />
                    <select
                      value={officeFileId}
                      onChange={(e) => setOfficeFileId(e.target.value)}
                      required
                      className="w-full border border-gray-300 rounded px-3 py-2"
                    >
                      <option value="">— Select File —</option>
                      {officeFiles.map((f) => (
                        <option key={f.id} value={f.id}>
                          {f.file_number} — {f.file_title?.slice(0, 60) || "(no title)"}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
                {referenceType === "NONE" && (
                  <div className="md:col-span-2">
                    <label className="block text-sm font-medium text-gray-700 mb-1">External Reference Number</label>
                    <input
                      type="text"
                      value={referenceNumber}
                      onChange={(e) => setReferenceNumber(e.target.value)}
                      className="w-full border border-gray-300 rounded px-3 py-2"
                      placeholder="e.g., External letter ref, case number"
                    />
                  </div>
                )}
              </div>
            </div>

            {/* Row 3: Section / Category / Subcategory */}
            <div className="border-t pt-4">
              <h3 className="text-sm font-semibold text-gray-700 mb-2">Classification</h3>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Section</label>
                  <select
                    value={sectionId}
                    onChange={(e) => setSectionId(e.target.value)}
                    className="w-full border border-gray-300 rounded px-3 py-2"
                  >
                    <option value="">— Select Section —</option>
                    {sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Category</label>
                  <select
                    value={categoryId}
                    onChange={(e) => setCategoryId(e.target.value)}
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
                disabled={creating || !draftTitle}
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
                      {d.reference_type === "DAK_RECEIPT" && d.source_diary_number && (
                        <span className="text-blue-700">Dak: {d.source_diary_number}</span>
                      )}
                      {d.reference_type === "OFFICE_FILE" && d.office_file_number && (
                        <span className="text-green-700">File: {d.office_file_number}</span>
                      )}
                      {d.reference_type === "NONE" && d.reference_number && (
                        <span className="text-gray-600">Ref: {d.reference_number}</span>
                      )}
                      {d.reference_type === "NONE" && !d.reference_number && (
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
              <button onClick={() => setSelected(null)} className="text-gray-500 hover:text-gray-700 text-2xl">×</button>
            </div>
            <div className="grid grid-cols-2 gap-4 text-sm">
              <div><strong>Subject:</strong> {selected.subject || "—"}</div>
              <div><strong>Format:</strong> {selected.draft_format}</div>
              <div><strong>Section:</strong> {selected.section_name || "—"}</div>
              <div><strong>Category:</strong> {selected.category_name || "—"}</div>
              <div><strong>Subcategory:</strong> {selected.subcategory_name || "—"}</div>
              <div><strong>Priority:</strong> {selected.priority_name || "—"}</div>
              <div><strong>Communication:</strong> {selected.communication_type_name || "—"}</div>
              <div><strong>Status:</strong> {selected.draft_status}</div>
            </div>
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