import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { API_BASE_URL } from "../services/smartdmsApi";
import type { ToastFn } from "../types";
import { getDraftReviewDetail, reviseDraftContent } from "../services/approvalsApi";

type Option = { id: string; name?: string; file_number?: string; file_title?: string; diary_number?: string; subject?: string; task_number?: string; task_title?: string; status?: string; identity_scope?: string; designation?: string; organization?: string; kind?: "CONTACT" | "OFFICE" | "POST" };
type OriginType = "DAK_REPLY" | "FILE_CORRESPONDENCE" | "TASK_CORRESPONDENCE";
type Draft = {
  id: string; draft_number: string; draft_title: string; subject?: string | null;
  draft_origin_type?: OriginType | null; draft_status: string; created_at: string;
  office_file_id?: string | null; office_file_number?: string | null; source_receipt_id?: string | null;
  source_diary_number?: string | null; work_task_id?: string | null; draft_nature?: string | null;
  section_name?: string | null; priority_name?: string | null; reference_number?: string | null;
  work_task_number?: string | null;
  recipients?: { id: string; recipient_name_snapshot: string; designation_snapshot?: string | null; recipient_role?: string | null }[];
  versions?: { id: string; version_number: number; content_text?: string | null; version_status: string }[];
};

const ORIGINS: { value: OriginType; label: string }[] = [
  { value: "DAK_REPLY", label: "Reply to Registered Correspondence" },
  { value: "FILE_CORRESPONDENCE", label: "New Correspondence on Office File" },
  { value: "TASK_CORRESPONDENCE", label: "Draft Related to Work Task" },
];

export function Drafts({ toast, onOpenSource }: { toast: ToastFn; onOpenSource?: (kind: "file" | "dak" | "task", id: string) => void }) {
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [selected, setSelected] = useState<Draft | null>(null);
  const [editing, setEditing] = useState<{ id: string; draft_title: string; subject: string; draft_content: string } | null>(null);
  const [savingEdit, setSavingEdit] = useState(false);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [sections, setSections] = useState<Option[]>([]);
  const [natures, setNatures] = useState<Option[]>([]);
  const [priorities, setPriorities] = useState<Option[]>([]);
  const [pertainsToContacts, setPertainsToContacts] = useState<Option[]>([]);
  const [selectedPertainsTo, setSelectedPertainsTo] = useState<string[]>([]);
  const [officeFiles, setOfficeFiles] = useState<Option[]>([]);
  const [officeFileSearch, setOfficeFileSearch] = useState("");
  const [receiptSearch, setReceiptSearch] = useState("");
  const [taskSearch, setTaskSearch] = useState("");
  const [receipts, setReceipts] = useState<Option[]>([]);
  const [tasks, setTasks] = useState<Option[]>([]);
  const [sectionId, setSectionId] = useState("");
  const [originType, setOriginType] = useState<OriginType | "">("");
  const [officeFileId, setOfficeFileId] = useState("");
  const [receiptId, setReceiptId] = useState("");
  const [workTaskId, setWorkTaskId] = useState("");
  const [referenceNumber, setReferenceNumber] = useState("");
  const [draftNature, setDraftNature] = useState("");
  const [draftTitle, setDraftTitle] = useState("");
  const [subject, setSubject] = useState("");
  const [priorityId, setPriorityId] = useState("");
  const [draftContent, setDraftContent] = useState("");
  const [approvalRequired, setApprovalRequired] = useState(true);

  const token = () => localStorage.getItem("smartdms_access_token") || "";
  const authHeaders = useCallback(() => ({ Authorization: `Bearer ${token()}` }), []);

  const getItems = useCallback(async (path: string): Promise<Option[]> => {
    const response = await fetch(`${API_BASE_URL}${path}`, { headers: authHeaders() });
    if (!response.ok) throw new Error(`Could not load ${path}`);
    const body = await response.json();
    return body.items || [];
  }, [authHeaders]);

  const loadDrafts = useCallback(async () => {
    setLoading(true);
    try {
      const response = await fetch(`${API_BASE_URL}/api/drafts?limit=300`, { headers: authHeaders() });
      if (!response.ok) throw new Error("Could not load outgoing drafts");
      const body = await response.json();
      setDrafts(body.items || []);
    } catch (error) {
      toast(error instanceof Error ? error.message : "Could not load drafts.", "error");
    } finally { setLoading(false); }
  }, [authHeaders, toast]);

  // Load master data and drafts after the initial render.
  useEffect(() => {
    void Promise.all([
      getItems("/api/drafts/masters/organization-units").then(setSections),
      getItems("/api/drafts/masters/draft-natures").then(setNatures),
      getItems("/api/drafts/masters/priority-levels").then(setPriorities),
      getItems("/api/drafts/masters/pertains-to").then(setPertainsToContacts),
      Promise.resolve().then(loadDrafts),
    ]).catch(error => toast(error instanceof Error ? error.message : "Could not load draft master data.", "error"));
  }, [getItems, loadDrafts, toast]);

  useEffect(() => {
    void Promise.resolve().then(() => {
      if (!sectionId) { setOfficeFiles([]); setOfficeFileId(""); return; }
      setOfficeFileId(""); setReceiptId(""); setWorkTaskId("");
      return getItems(`/api/drafts/references/office-files?section_id=${encodeURIComponent(sectionId)}&q=${encodeURIComponent(officeFileSearch)}`)
        .then(setOfficeFiles).catch(error => toast(error instanceof Error ? error.message : "Could not load Office Files.", "error"));
    });
  }, [getItems, sectionId, officeFileSearch, toast]);

  useEffect(() => {
    void Promise.resolve().then(() => {
      if (!officeFileId || originType !== "DAK_REPLY") { setReceipts([]); setReceiptId(""); return; }
      setReceiptId("");
      return getItems(`/api/drafts/references/dak-receipts?office_file_id=${encodeURIComponent(officeFileId)}&q=${encodeURIComponent(receiptSearch)}`)
        .then(setReceipts).catch(error => toast(error instanceof Error ? error.message : "Could not load registered correspondence.", "error"));
    });
  }, [getItems, officeFileId, originType, receiptSearch, toast]);

  useEffect(() => {
    void Promise.resolve().then(() => {
      if (!officeFileId || originType !== "TASK_CORRESPONDENCE") { setTasks([]); setWorkTaskId(""); return; }
      setWorkTaskId("");
      return getItems(`/api/drafts/references/work-tasks?office_file_id=${encodeURIComponent(officeFileId)}&q=${encodeURIComponent(taskSearch)}`)
        .then(setTasks).catch(error => toast(error instanceof Error ? error.message : "Could not load Work Tasks.", "error"));
    });
  }, [getItems, officeFileId, originType, taskSearch, toast]);

  const visibleDrafts = useMemo(() => statusFilter === "ALL" ? drafts : drafts.filter(d => d.draft_status === statusFilter), [drafts, statusFilter]);
  const sourceReady = Boolean(sectionId && originType && officeFileId &&
    (originType !== "DAK_REPLY" || receiptId) &&
    (originType !== "TASK_CORRESPONDENCE" || workTaskId));

  function resetForm() {
    setSectionId(""); setOriginType(""); setOfficeFileId(""); setReceiptId(""); setWorkTaskId("");
    setReferenceNumber(""); setDraftNature(""); setDraftTitle(""); setSubject(""); setPriorityId("");
    setDraftContent(""); setSelectedPertainsTo([]); setApprovalRequired(true);
  }

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    if (!token()) { toast("Please sign in again.", "error"); return; }
    setCreating(true);
    const form = new FormData();
    form.append("draft_title", draftTitle.trim());
    form.append("draft_nature", draftNature);
    form.append("draft_origin_type", originType);
    form.append("section_id", sectionId);
    form.append("office_file_id", officeFileId);
    form.append("draft_content", draftContent);
    form.append("approval_required", String(approvalRequired));
    if (subject.trim()) form.append("subject", subject.trim());
    if (priorityId) form.append("priority_id", priorityId);
    selectedPertainsTo.forEach(id => form.append("pertains_to_items", id));
    if (referenceNumber.trim()) form.append("reference_number", referenceNumber.trim());
    if (originType === "DAK_REPLY") form.append("source_receipt_id", receiptId);
    if (originType === "TASK_CORRESPONDENCE") form.append("work_task_id", workTaskId);

    try {
      const response = await fetch(`${API_BASE_URL}/api/drafts`, { method: "POST", headers: authHeaders(), body: form });
      if (!response.ok) {
        const error = await response.json().catch(() => ({}));
        throw new Error(typeof error.detail === "string" ? error.detail : "Draft could not be created");
      }
      const created = await response.json();
      toast(`Draft created: ${created.draft_number}`, "success");
      resetForm(); setFormOpen(false); await loadDrafts();
    } catch (error) {
      toast(error instanceof Error ? error.message : "Draft could not be created.", "error");
    } finally { setCreating(false); }
  }

  async function openDetails(draft: Draft) {
    try {
      const response = await fetch(`${API_BASE_URL}/api/drafts/${draft.id}`, { headers: authHeaders() });
      if (!response.ok) throw new Error("Could not open draft details");
      setSelected(await response.json());
    } catch (error) { toast(error instanceof Error ? error.message : "Could not open draft.", "error"); }
  }

  async function openEditDraft(draftId: string) {
    try {
      const detail = await getDraftReviewDetail(draftId);
      setEditing({ id: detail.id, draft_title: detail.draft_title, subject: detail.subject || "", draft_content: detail.versions?.[0]?.content_text || "" });
    } catch (error) { toast(error instanceof Error ? error.message : "Could not open draft for editing.", "error"); }
  }

  async function saveEdit(event: FormEvent) {
    event.preventDefault();
    if (!editing) return;
    setSavingEdit(true);
    try {
      const result = await reviseDraftContent(editing.id, editing);
      toast(result.draft_status === "PENDING_APPROVAL" ? "Revised draft resubmitted to Admin approval." : "New draft version saved.", "success");
      setEditing(null);
      await loadDrafts();
    } catch (error) { toast(error instanceof Error ? error.message : "Draft could not be saved.", "error"); }
    finally { setSavingEdit(false); }
  }

  const originLabel = (value?: string | null) => ORIGINS.find(item => item.value === value)?.label || "—";

  return (
    <div className="p-6 max-w-7xl mx-auto">
      <div className="flex flex-wrap justify-between items-center gap-3 mb-6">
        <div><h1 className="text-2xl font-bold">Outgoing Drafts</h1><p className="text-sm text-gray-500">Create, review and track official correspondence drafts.</p></div>
        <button onClick={() => setFormOpen(open => !open)} className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700">{formOpen ? "Close Form" : "+ New Draft"}</button>
      </div>

      {formOpen && <section className="bg-white rounded-lg shadow p-6 mb-6 border border-gray-200">
        <h2 className="text-lg font-semibold mb-4">Create New Outgoing Draft</h2>
        <form onSubmit={handleCreate} className="space-y-5">
          <div className="border-b pb-4">
            <h3 className="font-semibold mb-3">1. Select Section</h3>
            <label className="block text-sm font-medium mb-1" htmlFor="draftSection">Section *</label>
            <select id="draftSection" required value={sectionId} onChange={event => { setSectionId(event.target.value); setOfficeFileId(""); }} className="w-full border rounded px-3 py-2">
              <option value="">— Select Section —</option>
              {sections.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </div>

          <div className="border-b pb-4">
            <h3 className="font-semibold mb-3">2. Draft Origin / Nature of Correspondence</h3>
            <label className="block text-sm font-medium mb-1" htmlFor="draftOrigin">Draft Type *</label>
            <select id="draftOrigin" required value={originType} onChange={event => { setOriginType(event.target.value as OriginType); setOfficeFileId(""); setReceiptId(""); setWorkTaskId(""); }} disabled={!sectionId} className="w-full border rounded px-3 py-2 disabled:bg-gray-100">
              <option value="">— Select Draft Type —</option>
              {ORIGINS.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
            </select>
          </div>

          {originType && <div className="border-b pb-4">
            <h3 className="font-semibold mb-3">3. Select Office File</h3>
            <label className="block text-sm font-medium mb-1" htmlFor="draftOfficeFileSearch">Search Office Files</label>
            <input id="draftOfficeFileSearch" value={officeFileSearch} onChange={event => setOfficeFileSearch(event.target.value)} className="w-full border rounded px-3 py-2 mb-2" placeholder="Search file number or title…" />
            <label className="block text-sm font-medium mb-1" htmlFor="draftOfficeFile">Office File *</label>
            <select id="draftOfficeFile" required value={officeFileId} onChange={event => setOfficeFileId(event.target.value)} disabled={!sectionId || officeFiles.length === 0} className="w-full border rounded px-3 py-2 disabled:bg-gray-100">
              <option value="">— Select Office File —</option>
              {officeFiles.map(item => <option key={item.id} value={item.id}>{item.file_number} — {item.file_title}</option>)}
            </select>
            {sectionId && officeFiles.length === 0 && <p className="text-xs text-amber-700 mt-1">No Office Files found for this section.</p>}
          </div>}

          {originType === "DAK_REPLY" && officeFileId && <div className="border-b pb-4">
            <h3 className="font-semibold mb-3">4. Select Registered Correspondence</h3>
            <label className="block text-sm font-medium mb-1" htmlFor="draftDakSearch">Search Registered DAK</label>
            <input id="draftDakSearch" value={receiptSearch} onChange={event => setReceiptSearch(event.target.value)} className="w-full border rounded px-3 py-2 mb-2" placeholder="Search diary number or subject…" />
            <label className="block text-sm font-medium mb-1" htmlFor="draftDak">Registered DAK *</label>
            <select id="draftDak" required value={receiptId} onChange={event => setReceiptId(event.target.value)} className="w-full border rounded px-3 py-2">
              <option value="">— Select DAK —</option>
              {receipts.map(item => <option key={item.id} value={item.id}>{item.diary_number} — {item.subject || "No subject"}</option>)}
            </select>
          </div>}

          {originType === "TASK_CORRESPONDENCE" && officeFileId && <div className="border-b pb-4">
            <h3 className="font-semibold mb-3">4. Select Work Task</h3>
            <label className="block text-sm font-medium mb-1" htmlFor="draftTaskSearch">Search Work Tasks</label>
            <input id="draftTaskSearch" value={taskSearch} onChange={event => setTaskSearch(event.target.value)} className="w-full border rounded px-3 py-2 mb-2" placeholder="Search task number or title…" />
            <label className="block text-sm font-medium mb-1" htmlFor="draftTask">Work Task *</label>
            <select id="draftTask" required value={workTaskId} onChange={event => setWorkTaskId(event.target.value)} className="w-full border rounded px-3 py-2">
              <option value="">— Select Work Task —</option>
              {tasks.map(item => <option key={item.id} value={item.id}>{item.task_number} — {item.task_title} ({item.status})</option>)}
            </select>
            <p className="text-xs text-gray-500 mt-1">Tasks are listed regardless of approval status.</p>
          </div>}

          {originType === "FILE_CORRESPONDENCE" && officeFileId && <div className="border-b pb-4">
            <label className="block text-sm font-medium mb-1" htmlFor="draftReference">Reference Number (optional)</label>
            <input id="draftReference" value={referenceNumber} onChange={event => setReferenceNumber(event.target.value)} maxLength={250} className="w-full border rounded px-3 py-2" placeholder="Enter external or previous reference number" />
          </div>}

          {sourceReady && <>
          <div className="border-b pb-4">
            <h3 className="font-semibold mb-3">5. Draft Information</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div><label className="block text-sm font-medium mb-1" htmlFor="draftNature">Draft Nature *</label>
                <select id="draftNature" required value={draftNature} onChange={event => setDraftNature(event.target.value)} className="w-full border rounded px-3 py-2">
                  <option value="">— Select Draft Nature —</option>
                  {natures.map(item => <option key={item.id} value={item.name}>{item.name}</option>)}
                </select>
              </div>
              <div><label className="block text-sm font-medium mb-1" htmlFor="draftPriority">Priority</label>
                <select id="draftPriority" value={priorityId} onChange={event => setPriorityId(event.target.value)} className="w-full border rounded px-3 py-2">
                  <option value="">— Select Priority —</option>
                  {priorities.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
                </select>
              </div>
              <div><label className="block text-sm font-medium mb-1" htmlFor="draftTitle">Draft Title *</label>
                <input id="draftTitle" required maxLength={500} value={draftTitle} onChange={event => setDraftTitle(event.target.value)} className="w-full border rounded px-3 py-2" placeholder="Enter draft title" />
              </div>
              <div><label className="block text-sm font-medium mb-1" htmlFor="draftSubject">Subject</label>
                <input id="draftSubject" maxLength={500} value={subject} onChange={event => setSubject(event.target.value)} className="w-full border rounded px-3 py-2" placeholder="Enter subject" />
              </div>
            </div>
          </div>

          <div className="border-b pb-4">
            <h3 className="font-semibold mb-2">6. Pertains To</h3>
            <p className="text-xs text-gray-500 mb-3">Select one or more offices, posts, internal contacts or external contacts.</p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2 max-h-56 overflow-y-auto border rounded p-3">
              {pertainsToContacts.map(contact => {
                const key = `${contact.kind || "CONTACT"}:${contact.id}`;
                return <label key={key} className="flex items-start gap-2 text-sm">
                  <input type="checkbox" checked={selectedPertainsTo.includes(key)} onChange={event => setSelectedPertainsTo(current => event.target.checked ? [...current, key] : current.filter(id => id !== key))} />
                  <span><span className="font-medium">{contact.name}</span><span className="block text-xs text-gray-500">{contact.kind === "OFFICE" ? "Office" : contact.kind === "POST" ? "Post" : (contact.identity_scope || "EXTERNAL")}{contact.designation ? ` · ${contact.designation}` : ""}{contact.organization ? ` · ${contact.organization}` : ""}</span></span>
                </label>;
              })}
              {pertainsToContacts.length === 0 && <p className="text-sm text-gray-500">No active offices, posts or contacts available.</p>}
            </div>
            <p className="text-xs text-gray-500 mt-2">{selectedPertainsTo.length} identity/identities selected.</p>
            {selectedPertainsTo.length > 0 && <div className="flex flex-wrap gap-2 mt-2">{selectedPertainsTo.map(key => {
              const item = pertainsToContacts.find(contact => `${contact.kind || "CONTACT"}:${contact.id}` === key);
              return item ? <span key={key} className="rounded-full bg-blue-50 text-blue-800 px-3 py-1 text-xs">{item.name} ×</span> : null;
            })}</div>}
          </div>

          <div>
            <label className="block text-sm font-semibold mb-1" htmlFor="draftContent">7. Draft Content *</label>
            <textarea id="draftContent" required minLength={1} rows={14} value={draftContent} onChange={event => setDraftContent(event.target.value)} className="w-full border rounded px-3 py-3 font-serif leading-7" placeholder="Write or paste the complete outgoing correspondence here…" />
          </div>

          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={approvalRequired} onChange={event => setApprovalRequired(event.target.checked)} /> Submit this draft for Admin approval</label>
          </>}
          <div className="flex justify-end gap-2">
            <button type="button" onClick={resetForm} className="border px-4 py-2 rounded">Reset</button>
            <button type="submit" disabled={creating || !sectionId || !originType || !officeFileId || !draftNature || !draftTitle.trim() || !draftContent.trim() || (originType === "DAK_REPLY" && !receiptId) || (originType === "TASK_CORRESPONDENCE" && !workTaskId)} className="bg-blue-600 text-white px-5 py-2 rounded disabled:opacity-50">{creating ? "Saving…" : "Create Draft"}</button>
          </div>
        </form>
      </section>}

      <div className="bg-white rounded-lg shadow border border-gray-200">
        <div className="flex flex-wrap justify-between items-center gap-3 p-4 border-b">
          <h2 className="font-semibold">Outgoing Drafts ({visibleDrafts.length})</h2>
          <select aria-label="Filter drafts by status" value={statusFilter} onChange={event => setStatusFilter(event.target.value)} className="border rounded px-3 py-2 text-sm">
            {["ALL", "DRAFT", "WORKING", "PENDING_APPROVAL", "APPROVED", "REJECTED"].map(status => <option key={status} value={status}>{status === "ALL" ? "All statuses" : status.replaceAll("_", " ")}</option>)}
          </select>
        </div>
        {loading ? <p className="p-8 text-center text-gray-500">Loading drafts…</p> : <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-gray-50"><tr>{["Draft Number", "Draft Title", "Subject", "Draft Type", "Reference", "Section", "Priority", "Status", "Created", "Action"].map(label => <th key={label} className="text-left px-3 py-3 whitespace-nowrap">{label}</th>)}</tr></thead>
            <tbody>
              {visibleDrafts.map(draft => <tr key={draft.id} className="border-t">
                <td className="px-3 py-3 font-mono whitespace-nowrap">{draft.draft_number}</td>
                <td className="px-3 py-3">{draft.draft_title}</td><td className="px-3 py-3">{draft.subject || "—"}</td>
                <td className="px-3 py-3">{originLabel(draft.draft_origin_type)}</td>
                <td className="px-3 py-3 whitespace-nowrap">
                  {draft.source_receipt_id && <button className="text-blue-600 hover:underline mr-2" onClick={() => onOpenSource?.("dak", draft.source_receipt_id!)}>{draft.source_diary_number || "Open DAK"}</button>}
                  {draft.work_task_id && <button className="text-blue-600 hover:underline mr-2" onClick={() => onOpenSource?.("task", draft.work_task_id!)}>{draft.work_task_number || "Open Task"}</button>}
                  {draft.office_file_id && <button className="text-blue-600 hover:underline" onClick={() => onOpenSource?.("file", draft.office_file_id!)}>{draft.office_file_number || "Open File"}</button>}
                  {!draft.source_receipt_id && !draft.work_task_id && !draft.office_file_id && (draft.reference_number || "—")}
                </td>
                <td className="px-3 py-3">{draft.section_name || "—"}</td><td className="px-3 py-3">{draft.priority_name || "—"}</td>
                <td className="px-3 py-3"><span className="rounded bg-gray-100 px-2 py-1 text-xs">{draft.draft_status}</span></td>
                <td className="px-3 py-3 whitespace-nowrap">{draft.created_at ? new Date(draft.created_at).toLocaleDateString() : "—"}</td>
                <td className="px-3 py-3 whitespace-nowrap"><button onClick={() => void openDetails(draft)} className="text-blue-600 hover:underline">View</button>{["WORKING", "DRAFT", "REJECTED"].includes(draft.draft_status) && <>{" · "}<button onClick={() => void openEditDraft(draft.id)} className="text-blue-600 hover:underline">Edit</button></>}</td>
              </tr>)}
              {visibleDrafts.length === 0 && <tr><td colSpan={10} className="px-4 py-10 text-center text-gray-500">No drafts match this filter.</td></tr>}
            </tbody>
          </table>
        </div>}
      </div>

      {editing && <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
        <form onSubmit={saveEdit} className="bg-white rounded-lg shadow-xl w-full max-w-4xl max-h-[90vh] overflow-y-auto p-6 space-y-4">
          <div className="flex justify-between items-center"><h2 className="text-xl font-semibold">Edit Outgoing Draft</h2><button type="button" className="text-2xl" onClick={() => setEditing(null)}>×</button></div>
          <p className="text-sm text-gray-600">Saving creates a new version. A rejected draft is resubmitted to Admin approval.</p>
          <div><label className="block text-sm font-medium mb-1" htmlFor="editDraftTitle">Draft Title *</label><input id="editDraftTitle" required maxLength={500} className="w-full border rounded px-3 py-2" value={editing.draft_title} onChange={event => setEditing(current => current ? { ...current, draft_title: event.target.value } : current)} /></div>
          <div><label className="block text-sm font-medium mb-1" htmlFor="editDraftSubject">Subject</label><input id="editDraftSubject" maxLength={500} className="w-full border rounded px-3 py-2" value={editing.subject} onChange={event => setEditing(current => current ? { ...current, subject: event.target.value } : current)} /></div>
          <div><label className="block text-sm font-medium mb-1" htmlFor="editDraftContent">Draft Content *</label><textarea id="editDraftContent" required rows={18} className="w-full border rounded px-3 py-3 font-serif leading-7" value={editing.draft_content} onChange={event => setEditing(current => current ? { ...current, draft_content: event.target.value } : current)} /></div>
          <div className="flex justify-end gap-2"><button type="button" className="border px-4 py-2 rounded" onClick={() => setEditing(null)}>Cancel</button><button type="submit" className="bg-blue-600 text-white px-4 py-2 rounded" disabled={savingEdit || !editing.draft_content.trim()}>{savingEdit ? "Saving…" : "Save New Version"}</button></div>
        </form>
      </div>}

      {selected && <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" onClick={() => setSelected(null)}>
        <div className="bg-white rounded-lg shadow-xl w-full max-w-4xl max-h-[90vh] overflow-y-auto p-6" onClick={event => event.stopPropagation()}>
          <div className="flex justify-between items-start gap-3 mb-5"><div><h2 className="text-xl font-bold">{selected.draft_title}</h2><p className="text-sm text-gray-500 font-mono">{selected.draft_number}</p></div><button onClick={() => setSelected(null)} className="text-2xl text-gray-500" aria-label="Close">×</button></div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm mb-5">
            <p><strong>Subject:</strong> {selected.subject || "—"}</p><p><strong>Draft Nature:</strong> {selected.draft_nature || "—"}</p>
            <p><strong>Draft Type:</strong> {originLabel(selected.draft_origin_type)}</p><p><strong>Office File:</strong> {selected.office_file_number || "—"}</p>
            <p><strong>DAK:</strong> {selected.source_diary_number || "—"}</p><p><strong>Work Task:</strong> {selected.work_task_number || "—"}</p><p><strong>Reference:</strong> {selected.reference_number || "—"}</p>
            <p><strong>Section:</strong> {selected.section_name || "—"}</p><p><strong>Status:</strong> {selected.draft_status}</p>
            <p><strong>Office File:</strong> {selected.office_file_id ? <button className="text-blue-600 underline" onClick={() => onOpenSource?.("file", selected.office_file_id!)}>{selected.office_file_number || "Open Office File"}</button> : "—"}</p>
            <p><strong>Registered DAK:</strong> {selected.source_receipt_id ? <button className="text-blue-600 underline" onClick={() => onOpenSource?.("dak", selected.source_receipt_id!)}>{selected.source_diary_number || "Open DAK"}</button> : "—"}</p>
            <p><strong>Work Task:</strong> {selected.work_task_id ? <button className="text-blue-600 underline" onClick={() => onOpenSource?.("task", selected.work_task_id!)}>{selected.work_task_number || "Open Task"}</button> : "—"}</p>
          </div>
          {selected.recipients && selected.recipients.length > 0 && <div className="mb-5"><h3 className="font-semibold mb-2">Pertains To</h3><ul className="space-y-1 text-sm">{selected.recipients.map(person => <li key={person.id}>{person.recipient_name_snapshot}{person.designation_snapshot ? ` — ${person.designation_snapshot}` : ""}</li>)}</ul></div>}
          <h3 className="font-semibold mb-2">Draft Content</h3>
          <div className="whitespace-pre-wrap border rounded p-4 bg-gray-50 font-serif leading-7">{selected.versions?.[0]?.content_text || "No content available in this version."}</div>
          <p className="text-xs text-gray-500 mt-3">Version {selected.versions?.[0]?.version_number || 1}</p>
        </div>
      </div>}
    </div>
  );
}
