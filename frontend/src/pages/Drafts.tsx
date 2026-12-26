import { useEffect, useMemo, useState, type FormEvent } from "react";
import { API_BASE_URL } from "../services/smartdmsApi";
import type { ToastFn } from "../types";

type Option = { id: string; name: string; [key: string]: unknown };
type ReferenceItem = {
  id: string;
  diary_number?: string;
  file_number?: string;
  file_title?: string;
  subject?: string;
  sender_name_snapshot?: string;
  task_number?: string;
  title?: string;
  status?: string;
};
type Recipient = {
  id: string;
  recipient_name_snapshot: string;
  designation_snapshot?: string | null;
  recipient_role?: string | null;
};
type Draft = {
  id: string;
  draft_number: string;
  draft_title: string;
  subject?: string | null;
  reference_number?: string | null;
  reference_type?: string | null;
  draft_type?: string | null;
  draft_status: string;
  created_at: string;
  office_file_id?: string | null;
  source_receipt_id?: string | null;
  linked_work_task_id?: string | null;
  office_file_number?: string | null;
  source_diary_number?: string | null;
  work_task_number?: string | null;
  section_name?: string | null;
  category_name?: string | null;
  subcategory_name?: string | null;
  priority_name?: string | null;
  draft_nature?: string | null;
  approval_required?: boolean;
  current_version_id?: string | null;
  current_version?: { draft_content?: string; content_plain_text?: string; version_number?: number; version_status?: string } | null;
  recipients?: Recipient[];
  versions?: Array<{ id: string; version_number: number; version_status: string; draft_content?: string; created_at?: string; change_summary?: string }>;
  [key: string]: unknown;
};
type StagedRecipient = {
  key: string;
  name: string;
  designation: string;
  role: string;
  kind: "INTERNAL_CONTACT" | "EXTERNAL_CONTACT";
};

const inputClass = "w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:cursor-not-allowed disabled:bg-slate-100";
const labelClass = "mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-600";
const sectionClass = "rounded-xl border border-slate-200 bg-white p-5 shadow-sm";
const primaryButton = "inline-flex items-center justify-center rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-50";
const secondaryButton = "inline-flex items-center justify-center rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50";

function statusClass(status: string) {
  switch (status) {
    case "APPROVED": return "bg-emerald-50 text-emerald-700 ring-emerald-200";
    case "PENDING_APPROVAL": return "bg-amber-50 text-amber-700 ring-amber-200";
    case "REJECTED": return "bg-rose-50 text-rose-700 ring-rose-200";
    default: return "bg-slate-100 text-slate-700 ring-slate-200";
  }
}

export function Drafts({ toast }: { toast: ToastFn }) {
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [approvalQueue, setApprovalQueue] = useState<Draft[]>([]);
  const [masters, setMasters] = useState<{ sections: Option[]; categories: Option[]; subcategories: Option[]; natures: Option[]; priorities: Option[] }>({
    sections: [], categories: [], subcategories: [], natures: [], priorities: [],
  });
  const [officeFiles, setOfficeFiles] = useState<ReferenceItem[]>([]);
  const [dakReceipts, setDakReceipts] = useState<ReferenceItem[]>([]);
  const [workTasks, setWorkTasks] = useState<ReferenceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [queueLoading, setQueueLoading] = useState(false);
  const [creating, setCreating] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [view, setView] = useState<"drafts" | "approval">("drafts");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Draft | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [reviewBusy, setReviewBusy] = useState(false);
  const [editingReview, setEditingReview] = useState(false);
  const [editTitle, setEditTitle] = useState("");
  const [editSubject, setEditSubject] = useState("");
  const [editContent, setEditContent] = useState("");

  // Draft form state — follows the agreed field sequence.
  const [sectionId, setSectionId] = useState("");
  const [draftType, setDraftType] = useState("DAK_REPLY");
  const [categoryId, setCategoryId] = useState("");
  const [subcategoryId, setSubcategoryId] = useState("");
  const [officeFileId, setOfficeFileId] = useState("");
  const [dakId, setDakId] = useState("");
  const [workTaskId, setWorkTaskId] = useState("");
  const [referenceNumber, setReferenceNumber] = useState("");
  const [draftNatureId, setDraftNatureId] = useState("");
  const [draftTitle, setDraftTitle] = useState("");
  const [subject, setSubject] = useState("");
  const [priorityId, setPriorityId] = useState("");
  const [draftContent, setDraftContent] = useState("");
  const [approvalRequired, setApprovalRequired] = useState(true);
  const [fileQuery, setFileQuery] = useState("");
  const [dakQuery, setDakQuery] = useState("");
  const [taskQuery, setTaskQuery] = useState("");

  // Recipient chips are staged before draft creation. The current API supports
  // contact snapshots; Office/Post IDs require a backend post_id field/lookup.
  const [stagedRecipients, setStagedRecipients] = useState<StagedRecipient[]>([]);
  const [recipientKind, setRecipientKind] = useState<StagedRecipient["kind"]>("INTERNAL_CONTACT");
  const [recipientName, setRecipientName] = useState("");
  const [recipientDesignation, setRecipientDesignation] = useState("");
  const [recipientRole, setRecipientRole] = useState("TO");

  const token = () => localStorage.getItem("smartdms_access_token");
 

 async function requestJson<T>(
  url: string,
  init: RequestInit = {}
): Promise<T> {
  const headers = new Headers(init.headers);

  const accessToken = token();

  if (accessToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }

  if (
    init.body &&
    !(init.body instanceof FormData) &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE_URL}${url}`, {
    ...init,
    headers,
  });

  const responseText = await response.text();

  let data: any = null;

  try {
    data = responseText ? JSON.parse(responseText) : null;
  } catch {
    data = responseText;
  }

  if (!response.ok) {
    const message =
      data?.detail ||
      data?.message ||
      data ||
      `Request failed (${response.status})`;

    throw new Error(
      typeof message === "string"
        ? message
        : JSON.stringify(message)
    );
  }

  return data as T;
}

  async function loadDrafts() {
    setLoading(true);
    try {
      const data = await requestJson<{ items?: Draft[] }>(`/api/drafts?limit=300`);
      setDrafts(data.items || []);
    } catch (error) {
      toast(`Could not load drafts: ${error instanceof Error ? error.message : String(error)}`, "error");
    } finally {
      setLoading(false);
    }
  }

  async function loadMasters() {
    try {
      const [sections, natures, priorities] = await Promise.all([
        requestJson<{ items?: Option[] }>("/api/drafts/masters/organization-units"),
        requestJson<{ items?: Option[] }>("/api/drafts/masters/draft-natures"),
        requestJson<{ items?: Option[] }>("/api/drafts/masters/priority-levels"),
      ]);
      setMasters((old) => ({
        ...old,
        sections: sections.items || [],
        natures: natures.items || [],
        priorities: priorities.items || [],
      }));
    } catch (error) {
      toast(`Could not load draft masters: ${error instanceof Error ? error.message : String(error)}`, "error");
    }
  }

  async function loadCategories(id: string) {
    if (!id) { setMasters((m) => ({ ...m, categories: [], subcategories: [] })); return; }
    try {
      const data = await requestJson<{ items?: Option[] }>(`/api/drafts/masters/subject-categories?section_id=${encodeURIComponent(id)}`);
      setMasters((m) => ({ ...m, categories: data.items || [], subcategories: [] }));
    } catch (error) {
      toast(`Could not load categories: ${error instanceof Error ? error.message : String(error)}`, "error");
    }
  }

  async function loadSubcategories(id: string) {
    if (!id) { setMasters((m) => ({ ...m, subcategories: [] })); return; }
    try {
      const data = await requestJson<{ items?: Option[] }>(`/api/drafts/masters/subcategories?section_id=${encodeURIComponent(id)}`);
      setMasters((m) => ({ ...m, subcategories: data.items || [] }));
    } catch (error) {
      toast(`Could not load subcategories: ${error instanceof Error ? error.message : String(error)}`, "error");
    }
  }

  async function searchFiles(query: string) {
    setFileQuery(query);
    if (!query.trim() || !sectionId) { setOfficeFiles([]); return; }
    try {
      const data = await requestJson<{ items?: ReferenceItem[] }>(`/api/drafts/references/office-files?q=${encodeURIComponent(query)}&section_id=${encodeURIComponent(sectionId)}`);
      setOfficeFiles(data.items || []);
    } catch (error) {
      toast(`Office File search failed: ${error instanceof Error ? error.message : String(error)}`, "error");
    }
  }

  async function searchDaks(query: string) {
    setDakQuery(query);
    if (!query.trim() || !officeFileId) { setDakReceipts([]); return; }
    try {
      const data = await requestJson<{ items?: ReferenceItem[] }>(`/api/drafts/references/dak-receipts?q=${encodeURIComponent(query)}&office_file_id=${encodeURIComponent(officeFileId)}`);
      setDakReceipts(data.items || []);
    } catch (error) {
      toast(`DAK search failed: ${error instanceof Error ? error.message : String(error)}`, "error");
    }
  }

  async function searchTasks(query: string) {
    setTaskQuery(query);
    if (!query.trim() || !officeFileId) { setWorkTasks([]); return; }
    try {
      const data = await requestJson<{ items?: ReferenceItem[] }>(`/api/drafts/references/work-tasks/${encodeURIComponent(officeFileId)}?q=${encodeURIComponent(query)}`);
      setWorkTasks(data.items || []);
    } catch (error) {
      toast(`Work Task search failed: ${error instanceof Error ? error.message : String(error)}`, "error");
    }
  }

  async function loadApprovalQueue() {
    setQueueLoading(true);
    try {
      const data = await requestJson<{ items?: Draft[] }>("/api/drafts/admin/approval-queue?limit=300");
      setApprovalQueue(data.items || []);
    } catch (error) {
      toast(`Approval queue unavailable: ${error instanceof Error ? error.message : String(error)}`, "error");
    } finally {
      setQueueLoading(false);
    }
  }

  useEffect(() => {
    void loadDrafts();
    void loadMasters();
  }, []);

  useEffect(() => { void loadCategories(sectionId); }, [sectionId]);
  useEffect(() => { void loadSubcategories(categoryId); }, [categoryId]);

  const visibleDrafts = useMemo(() => drafts.filter((draft) => {
    const matchesStatus = statusFilter === "ALL" || draft.draft_status === statusFilter;
    const text = `${draft.draft_number} ${draft.draft_title} ${draft.subject || ""}`.toLowerCase();
    return matchesStatus && text.includes(search.toLowerCase());
  }), [drafts, statusFilter, search]);

  function resetForm() {
    setSectionId(""); setDraftType("DAK_REPLY"); setCategoryId(""); setSubcategoryId("");
    setOfficeFileId(""); setDakId(""); setWorkTaskId(""); setReferenceNumber("");
    setDraftNatureId(""); setDraftTitle(""); setSubject(""); setPriorityId("");
    setDraftContent(""); setApprovalRequired(true); setFileQuery(""); setDakQuery(""); setTaskQuery("");
    setOfficeFiles([]); setDakReceipts([]); setWorkTasks([]); setStagedRecipients([]);
    setRecipientName(""); setRecipientDesignation(""); setRecipientRole("TO");
  }

  function addStagedRecipient() {
    const name = recipientName.trim();
    if (!name) { toast("Enter a recipient name.", "error"); return; }
    if (stagedRecipients.some((r) => r.name.toLowerCase() === name.toLowerCase() && r.kind === recipientKind)) {
      toast("This recipient is already selected.", "error"); return;
    }
    setStagedRecipients((items) => [...items, {
      key: `${Date.now()}-${items.length}`, name, designation: recipientDesignation.trim(),
      role: recipientRole, kind: recipientKind,
    }]);
    setRecipientName(""); setRecipientDesignation("");
  }

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!sectionId || !officeFileId || !draftNatureId || !draftTitle.trim() || !draftContent.trim()) {
      toast("Complete all required fields before creating the draft.", "error"); return;
    }
    if (draftType === "DAK_REPLY" && !dakId) { toast("Select the registered DAK for this reply.", "error"); return; }
    if (draftType === "WORK_TASK" && !workTaskId) { toast("Select the related Work Task.", "error"); return; }
    if (draftType === "FILE_CORRESPONDENCE" && !referenceNumber.trim()) {
      // The reference number is optional by the agreed workflow.
    }
    const form = new FormData();
    form.append("draft_title", draftTitle.trim());
    form.append("draft_content", draftContent);
    form.append("draft_type", draftType);
    form.append("draft_nature_id", draftNatureId);
    form.append("section_id", sectionId);
    form.append("office_file_id", officeFileId);
    form.append("category_id", categoryId);
    form.append("subcategory_id", subcategoryId);
    if (subject.trim()) form.append("subject", subject.trim());
    if (priorityId) form.append("priority_id", priorityId);
    if (draftType === "DAK_REPLY") form.append("source_receipt_id", dakId);
    if (draftType === "WORK_TASK") form.append("linked_work_task_id", workTaskId);
    if (draftType === "FILE_CORRESPONDENCE" && referenceNumber.trim()) form.append("reference_number", referenceNumber.trim());
    form.append("approval_required", String(approvalRequired));

    setCreating(true);
    try {
      const created = await requestJson<{ id: string; draft_number: string; draft_status: string }>("/api/drafts", { method: "POST", body: form });
      // Persist staged contact recipients after the draft exists. This API stores
      // recipient snapshots; directory-backed Office/Post selection needs backend support.
      const recipientFailures: string[] = [];
      for (const recipient of stagedRecipients) {
        if (recipient.kind === "INTERNAL_CONTACT" || recipient.kind === "EXTERNAL_CONTACT") {
          const body = new FormData();
          body.append("recipient_name_snapshot", recipient.name);
          body.append("recipient_role", recipient.role);
          body.append("designation_snapshot", recipient.designation);
          try {
            await requestJson(`/api/drafts/${created.id}/recipients`, { method: "POST", body });
          } catch {
            recipientFailures.push(recipient.name);
          }
        }
      }
      if (recipientFailures.length) {
        toast(`Draft ${created.draft_number} was created, but these recipients could not be saved: ${recipientFailures.join(", ")}. Open the draft before retrying.`, "error");
      } else {
        toast(`Draft ${created.draft_number} created successfully.`, "success");
      }
      resetForm(); setFormOpen(false);
      await loadDrafts();
      if (approvalRequired) await loadApprovalQueue();
    } catch (error) {
      toast(`Draft creation failed: ${error instanceof Error ? error.message : String(error)}`, "error");
    } finally {
      setCreating(false);
    }
  }

  async function openDetails(draft: Draft) {
    try {
      const data = await requestJson<Draft>(`/api/drafts/${draft.id}`);
      setSelected(data);
      setRejectReason("");
      setEditingReview(false);
      setEditTitle(data.draft_title || "");
      setEditSubject(data.subject || "");
      setEditContent(data.current_version?.draft_content || data.current_version?.content_plain_text || data.versions?.[0]?.draft_content || "");
    } catch (error) {
      toast(`Could not open draft: ${error instanceof Error ? error.message : String(error)}`, "error");
    }
  }

  async function saveAdminRevision(draft: Draft) {
    if (!editTitle.trim() || !editContent.trim()) {
      toast("Draft title and content are required for a revision.", "error");
      return;
    }
    setReviewBusy(true);
    try {
      const body = new FormData();
      body.append("draft_title", editTitle.trim());
      body.append("subject", editSubject.trim());
      body.append("draft_content", editContent);
      body.append("change_summary", "Revised by Admin");
      await requestJson(`/api/drafts/${draft.id}/review/edit`, { method: "PATCH", body });
      toast("New draft version saved and returned to the approval queue.", "success");
      setEditingReview(false);
      setSelected(null);
      await loadApprovalQueue();
      await loadDrafts();
    } catch (error) {
      toast(`Could not save revision: ${error instanceof Error ? error.message : String(error)}`, "error");
    } finally {
      setReviewBusy(false);
    }
  }

  async function approveDraft(draft: Draft) {
    setReviewBusy(true);
    try {
      await requestJson(`/api/drafts/${draft.id}/review/approve`, { method: "POST" });
      toast("Draft version approved.", "success");
      setSelected(null); await loadApprovalQueue(); await loadDrafts();
    } catch (error) {
      toast(`Approval failed: ${error instanceof Error ? error.message : String(error)}`, "error");
    } finally { setReviewBusy(false); }
  }

  async function rejectDraft(draft: Draft) {
    if (rejectReason.trim().length < 3) { toast("Enter a rejection reason (at least 3 characters).", "error"); return; }
    setReviewBusy(true);
    try {
      const body = new FormData(); body.append("reason", rejectReason.trim());
      await requestJson(`/api/drafts/${draft.id}/review/reject`, { method: "POST", body });
      toast("Draft rejected with reason recorded.", "success");
      setSelected(null); setRejectReason(""); await loadApprovalQueue(); await loadDrafts();
    } catch (error) {
      toast(`Rejection failed: ${error instanceof Error ? error.message : String(error)}`, "error");
    } finally { setReviewBusy(false); }
  }

  const count = (status: string) => drafts.filter((draft) => draft.draft_status === status).length;

  return (
    <div className="mx-auto w-full max-w-[1500px] space-y-6 p-4 md:p-6">
      <header className="flex flex-col gap-4 border-b border-slate-200 pb-5 md:flex-row md:items-center md:justify-between">
        <div>
          <div className="mb-1 text-xs font-semibold uppercase tracking-[0.18em] text-blue-700">SmartDMS · Correspondence</div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 md:text-3xl">Outgoing Drafts</h1>
          <p className="mt-1 text-sm text-slate-500">Prepare, review and track official correspondence drafts.</p>
        </div>
        <button className={primaryButton} onClick={() => setFormOpen((open) => !open)}>
          {formOpen ? "Close form" : "+ Create new draft"}
        </button>
      </header>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {[
          { label: "All drafts", value: drafts.length },
          { label: "Working", value: count("WORKING") + count("DRAFT") },
          { label: "Pending approval", value: count("PENDING_APPROVAL") },
          { label: "Approved", value: count("APPROVED") },
        ].map((item) => (
          <div key={item.label} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-xs font-medium text-slate-500">{item.label}</div>
            <div className="mt-2 text-2xl font-bold tabular-nums text-slate-900">{item.value}</div>
          </div>
        ))}
      </div>

      <nav className="flex flex-wrap gap-2 border-b border-slate-200">
        <button onClick={() => setView("drafts")} className={`border-b-2 px-4 py-3 text-sm font-semibold ${view === "drafts" ? "border-blue-700 text-blue-800" : "border-transparent text-slate-500 hover:text-slate-800"}`}>Draft register</button>
        <button onClick={() => { setView("approval"); void loadApprovalQueue(); }} className={`border-b-2 px-4 py-3 text-sm font-semibold ${view === "approval" ? "border-blue-700 text-blue-800" : "border-transparent text-slate-500 hover:text-slate-800"}`}>Admin approval queue</button>
      </nav>

      {formOpen && view === "drafts" && (
        <form onSubmit={handleCreate} className="space-y-5">
          <div className="rounded-xl border border-blue-100 bg-blue-50/70 p-4">
            <div className="text-sm font-semibold text-blue-950">Create new outgoing draft</div>
            <p className="mt-1 text-xs text-blue-800">Complete the fields in sequence. Fields marked * are required.</p>
          </div>

          <section className={sectionClass}>
            <div className="mb-4 flex items-center gap-3">
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-blue-100 text-xs font-bold text-blue-800">01</span>
              <div><h2 className="font-semibold text-slate-900">Classification and draft type</h2><p className="text-xs text-slate-500">Choose the responsible section and correspondence workflow.</p></div>
            </div>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
              <div><label className={labelClass}>Section *</label><select className={inputClass} value={sectionId} required onChange={(e) => { setSectionId(e.target.value); setCategoryId(""); setSubcategoryId(""); setOfficeFileId(""); setOfficeFiles([]); }}><option value="">Select section</option>{masters.sections.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></div>
              <div><label className={labelClass}>Draft type *</label><select className={inputClass} value={draftType} required onChange={(e) => { setDraftType(e.target.value); setDakId(""); setWorkTaskId(""); setReferenceNumber(""); }}><option value="DAK_REPLY">Reply to Registered Correspondence (DAK)</option><option value="FILE_CORRESPONDENCE">New Correspondence on Office File</option><option value="WORK_TASK">Draft Related to Work Task</option></select></div>
              <div><label className={labelClass}>Category *</label><select className={inputClass} value={categoryId} disabled={!sectionId} onChange={(e) => { setCategoryId(e.target.value); setSubcategoryId(""); }}><option value="">Select category</option>{masters.categories.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></div>
              <div><label className={labelClass}>Subcategory *</label><select className={inputClass} value={subcategoryId} disabled={!categoryId} onChange={(e) => setSubcategoryId(e.target.value)}><option value="">Select subcategory</option>{masters.subcategories.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></div>
            </div>
          </section>

          <section className={sectionClass}>
            <div className="mb-4 flex items-center gap-3">
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-blue-100 text-xs font-bold text-blue-800">02</span>
              <div><h2 className="font-semibold text-slate-900">Office file and source reference</h2><p className="text-xs text-slate-500">References are restricted to the selected section and office file.</p></div>
            </div>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div>
                <label className={labelClass}>Search office file *</label>
                <input className={inputClass} value={fileQuery} onChange={(e) => void searchFiles(e.target.value)} placeholder="Search by file number or title…" disabled={!sectionId} />
                <select className={`${inputClass} mt-2`} value={officeFileId} required onChange={(e) => { setOfficeFileId(e.target.value); setDakId(""); setWorkTaskId(""); setDakReceipts([]); setWorkTasks([]); }}><option value="">Select office file</option>{officeFiles.map((f) => <option key={f.id} value={f.id}>{f.file_number} — {f.file_title}</option>)}</select>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <div className="text-xs font-semibold uppercase tracking-wide text-slate-600">Selected source workflow</div>
                <p className="mt-1 text-sm font-medium text-slate-800">{draftType === "DAK_REPLY" ? "Reply to a registered DAK" : draftType === "WORK_TASK" ? "Draft linked to a Work Task" : "New correspondence on this Office File"}</p>
                {draftType === "DAK_REPLY" && <><label className={`${labelClass} mt-3`}>Search registered DAK *</label><input className={inputClass} value={dakQuery} onChange={(e) => void searchDaks(e.target.value)} disabled={!officeFileId} placeholder="Search diary number, subject or sender…" /><select className={`${inputClass} mt-2`} value={dakId} required onChange={(e) => setDakId(e.target.value)}><option value="">Select registered DAK</option>{dakReceipts.map((r) => <option key={r.id} value={r.id}>{r.diary_number} — {r.subject || "No subject"}</option>)}</select></>}
                {draftType === "WORK_TASK" && <><label className={`${labelClass} mt-3`}>Search work task *</label><input className={inputClass} value={taskQuery} onChange={(e) => void searchTasks(e.target.value)} disabled={!officeFileId} placeholder="Search task number or title…" /><select className={`${inputClass} mt-2`} value={workTaskId} required onChange={(e) => setWorkTaskId(e.target.value)}><option value="">Select work task</option>{workTasks.map((t) => <option key={t.id} value={t.id}>{t.task_number} — {t.title} ({t.status})</option>)}</select><p className="mt-1 text-xs text-slate-500">Both approved and unapproved tasks are included.</p></>}
                {draftType === "FILE_CORRESPONDENCE" && <><label className={`${labelClass} mt-3`}>Manual reference number (optional)</label><input className={inputClass} value={referenceNumber} onChange={(e) => setReferenceNumber(e.target.value)} placeholder="Enter an external reference number" /></>}
              </div>
            </div>
          </section>

          <section className={sectionClass}>
            <div className="mb-4 flex items-center gap-3"><span className="flex h-7 w-7 items-center justify-center rounded-full bg-blue-100 text-xs font-bold text-blue-800">03</span><div><h2 className="font-semibold text-slate-900">Draft nature and Pertains To</h2><p className="text-xs text-slate-500">Identify the nature of the draft and the intended recipients.</p></div></div>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div><label className={labelClass}>Draft nature *</label><select className={inputClass} value={draftNatureId} required onChange={(e) => setDraftNatureId(e.target.value)}><option value="">Select draft nature</option>{masters.natures.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></div>
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-3"><div className="text-xs font-semibold text-amber-900">Office / Post recipient selection</div><p className="mt-1 text-xs leading-5 text-amber-800">The current recipient API has no post_id field or post-directory lookup. Office/Post selection is deliberately not simulated. It needs a small backend/schema addition before it can be saved correctly.</p></div>
            </div>
            <div className="mt-4 rounded-lg border border-slate-200 p-4">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2"><div><h3 className="text-sm font-semibold text-slate-800">Pertains To · Internal and External Contacts</h3><p className="text-xs text-slate-500">Add contact snapshots; selected recipients appear as removable chips.</p></div><span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-600">{stagedRecipients.length} selected</span></div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
                <div><label className={labelClass}>Recipient category</label><select className={inputClass} value={recipientKind} onChange={(e) => setRecipientKind(e.target.value as StagedRecipient["kind"])}><option value="INTERNAL_CONTACT">Internal contact</option><option value="EXTERNAL_CONTACT">External contact</option></select></div>
                <div><label className={labelClass}>Recipient name</label><input className={inputClass} value={recipientName} onChange={(e) => setRecipientName(e.target.value)} placeholder="Full name" /></div>
                <div><label className={labelClass}>Designation</label><input className={inputClass} value={recipientDesignation} onChange={(e) => setRecipientDesignation(e.target.value)} placeholder="Designation (optional)" /></div>
                <div><label className={labelClass}>Recipient role</label><select className={inputClass} value={recipientRole} onChange={(e) => setRecipientRole(e.target.value)}><option value="TO">To</option><option value="CC">CC</option><option value="BCC">BCC</option></select></div>
              </div>
              <button type="button" className={`${secondaryButton} mt-3`} onClick={addStagedRecipient}>Add recipient</button>
              {stagedRecipients.length > 0 && <div className="mt-3 flex flex-wrap gap-2">{stagedRecipients.map((r) => <span key={r.key} className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3 py-1.5 text-xs text-blue-900">{r.name}{r.designation ? ` · ${r.designation}` : ""}<span className="text-blue-600">({r.kind === "INTERNAL_CONTACT" ? "Internal" : "External"} / {r.role})</span><button type="button" className="font-bold text-blue-700 hover:text-red-600" aria-label={`Remove ${r.name}`} onClick={() => setStagedRecipients((items) => items.filter((x) => x.key !== r.key))}>×</button></span>)}</div>}
            </div>
          </section>

          <section className={sectionClass}>
            <div className="mb-4 flex items-center gap-3"><span className="flex h-7 w-7 items-center justify-center rounded-full bg-blue-100 text-xs font-bold text-blue-800">04</span><div><h2 className="font-semibold text-slate-900">Correspondence content</h2><p className="text-xs text-slate-500">Enter the subject and prepare the draft text.</p></div></div>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              <div className="md:col-span-2"><label className={labelClass}>Draft title *</label><input className={inputClass} value={draftTitle} required maxLength={500} onChange={(e) => setDraftTitle(e.target.value)} placeholder="Enter a clear draft title" /></div>
              <div><label className={labelClass}>Priority</label><select className={inputClass} value={priorityId} onChange={(e) => setPriorityId(e.target.value)}><option value="">Select priority</option>{masters.priorities.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></div>
              <div className="md:col-span-3"><label className={labelClass}>Subject</label><input className={inputClass} value={subject} maxLength={500} onChange={(e) => setSubject(e.target.value)} placeholder="Subject of the correspondence" /></div>
              <div className="md:col-span-3"><label className={labelClass}>Draft content *</label><textarea className={`${inputClass} min-h-[280px] resize-y leading-7`} value={draftContent} required onChange={(e) => setDraftContent(e.target.value)} placeholder="Write the complete draft correspondence here…" /></div>
            </div>
          </section>

          <section className={`${sectionClass} flex flex-col gap-4 md:flex-row md:items-center md:justify-between`}>
            <label className="flex cursor-pointer items-start gap-3"><input type="checkbox" className="mt-0.5 h-4 w-4 rounded border-slate-300 text-blue-700 focus:ring-blue-500" checked={approvalRequired} onChange={(e) => setApprovalRequired(e.target.checked)} /><span><span className="block text-sm font-semibold text-slate-800">Approval required</span><span className="block text-xs text-slate-500">Submit this draft to the Admin Approval Queue.</span></span></label>
            <div className="flex flex-wrap gap-2"><button type="button" className={secondaryButton} onClick={() => { resetForm(); setFormOpen(false); }}>Cancel</button><button type="submit" className={primaryButton} disabled={creating}>{creating ? "Saving draft…" : approvalRequired ? "Create and submit for approval" : "Save working draft"}</button></div>
          </section>
        </form>
      )}

      {view === "drafts" && (
        <section className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="flex flex-col gap-3 border-b border-slate-200 p-4 md:flex-row md:items-center md:justify-between">
            <div><h2 className="font-semibold text-slate-900">Draft register</h2><p className="text-xs text-slate-500">{visibleDrafts.length} drafts shown · approved drafts remain here for reference</p></div>
            <div className="flex flex-col gap-2 sm:flex-row"><input className={`${inputClass} sm:w-64`} value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search draft number or title…" /><select className={`${inputClass} sm:w-48`} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}><option value="ALL">All statuses</option><option value="WORKING">Working</option><option value="PENDING_APPROVAL">Pending approval</option><option value="APPROVED">Approved</option><option value="REJECTED">Rejected</option></select><button className={secondaryButton} onClick={() => void loadDrafts()}>Refresh</button></div>
          </div>
          {loading ? <div className="p-12 text-center text-sm text-slate-500">Loading drafts…</div> : visibleDrafts.length === 0 ? <div className="p-12 text-center"><div className="text-sm font-semibold text-slate-700">No drafts found</div><p className="mt-1 text-xs text-slate-500">Create a draft or adjust your search and status filters.</p></div> : <div className="overflow-x-auto"><table className="w-full min-w-[850px] text-left text-sm"><thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500"><tr><th className="px-4 py-3">Draft number</th><th className="px-4 py-3">Title / subject</th><th className="px-4 py-3">Office file / source</th><th className="px-4 py-3">Section</th><th className="px-4 py-3">Priority</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Created</th><th className="px-4 py-3"> </th></tr></thead><tbody className="divide-y divide-slate-100">{visibleDrafts.map((draft) => <tr key={draft.id} className="transition hover:bg-slate-50"><td className="whitespace-nowrap px-4 py-3 font-mono text-xs font-semibold text-slate-700">{draft.draft_number}</td><td className="max-w-xs px-4 py-3"><div className="font-semibold text-slate-800">{draft.draft_title}</div><div className="mt-0.5 truncate text-xs text-slate-500">{draft.subject || "No subject"}</div></td><td className="px-4 py-3 text-xs text-slate-600"><div>{draft.office_file_number || "Office file"}</div><div className="mt-0.5 text-slate-400">{draft.source_diary_number ? `DAK ${draft.source_diary_number}` : draft.work_task_number ? `Task ${draft.work_task_number}` : draft.reference_number || "—"}</div></td><td className="px-4 py-3 text-slate-600">{draft.section_name || "—"}</td><td className="px-4 py-3 text-slate-600">{draft.priority_name || "—"}</td><td className="px-4 py-3"><span className={`inline-flex rounded-full px-2.5 py-1 text-[11px] font-semibold ring-1 ring-inset ${statusClass(draft.draft_status)}`}>{draft.draft_status.replaceAll("_", " ")}</span></td><td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">{draft.created_at ? new Date(draft.created_at).toLocaleDateString() : "—"}</td><td className="px-4 py-3"><button className="text-xs font-semibold text-blue-700 hover:text-blue-900" onClick={() => void openDetails(draft)}>View details →</button></td></tr>)}</tbody></table></div>}
        </section>
      )}

      {view === "approval" && (
        <section className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="flex items-center justify-between border-b border-slate-200 p-4"><div><h2 className="font-semibold text-slate-900">Admin Approval Queue</h2><p className="text-xs text-slate-500">Review submitted content, source references and recipients before deciding.</p></div><button className={secondaryButton} onClick={() => void loadApprovalQueue()}>Refresh queue</button></div>
          {queueLoading ? <div className="p-10 text-center text-sm text-slate-500">Loading approval queue…</div> : approvalQueue.length === 0 ? <div className="p-10 text-center text-sm text-slate-500">No drafts are waiting for approval.</div> : <div className="divide-y divide-slate-100">{approvalQueue.map((draft) => <div key={draft.id} className="flex flex-col gap-3 p-4 md:flex-row md:items-center md:justify-between"><div><div className="font-semibold text-slate-900">{draft.draft_title}</div><div className="mt-1 text-xs text-slate-500">{draft.draft_number} · {draft.office_file_number || "Office file"} · {draft.section_name || "Section not set"}</div><div className="mt-1 text-xs text-slate-500">{draft.subject || "No subject"}</div></div><button className={primaryButton} onClick={() => void openDetails(draft)}>Review draft</button></div>)}</div>}
        </section>
      )}

      {selected && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-3 md:p-6" role="dialog" aria-modal="true" aria-label="Draft details">
          <div className="flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
            <div className="flex items-start justify-between border-b border-slate-200 p-5"><div><div className="text-xs font-semibold uppercase tracking-wider text-blue-700">{selected.draft_number}</div><h2 className="mt-1 text-xl font-bold text-slate-900">{selected.draft_title}</h2><p className="mt-1 text-sm text-slate-500">{selected.subject || "No subject"}</p></div><button className="rounded-lg px-3 py-1 text-2xl text-slate-400 hover:bg-slate-100 hover:text-slate-700" onClick={() => setSelected(null)} aria-label="Close details">×</button></div>
            <div className="overflow-y-auto p-5">
              <div className="grid grid-cols-1 gap-3 rounded-xl bg-slate-50 p-4 text-sm md:grid-cols-3"><div><span className="text-xs text-slate-500">Status</span><div className="mt-1"><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${statusClass(selected.draft_status)}`}>{selected.draft_status.replaceAll("_", " ")}</span></div></div><div><span className="text-xs text-slate-500">Office File</span><div className="mt-1 font-medium text-slate-800">{selected.office_file_number || "—"}</div></div><div><span className="text-xs text-slate-500">Source</span><div className="mt-1 font-medium text-slate-800">{selected.source_diary_number ? `DAK ${selected.source_diary_number}` : selected.work_task_number ? `Work Task ${selected.work_task_number}` : selected.reference_number || "Office File"}</div></div><div><span className="text-xs text-slate-500">Section</span><div className="mt-1 font-medium text-slate-800">{selected.section_name || "—"}</div></div><div><span className="text-xs text-slate-500">Classification</span><div className="mt-1 font-medium text-slate-800">{selected.category_name || "—"} / {selected.subcategory_name || "—"}</div></div><div><span className="text-xs text-slate-500">Draft Nature / Priority</span><div className="mt-1 font-medium text-slate-800">{selected.draft_nature || "—"} / {selected.priority_name || "—"}</div></div></div>
              <div className="mt-5"><h3 className="mb-2 text-sm font-semibold text-slate-900">Draft content · Version {selected.current_version?.version_number || selected.versions?.[0]?.version_number || "—"}</h3>{editingReview ? <div className="space-y-3"><div><label className={labelClass}>Draft title *</label><input className={inputClass} value={editTitle} onChange={(e) => setEditTitle(e.target.value)} /></div><div><label className={labelClass}>Subject</label><input className={inputClass} value={editSubject} onChange={(e) => setEditSubject(e.target.value)} /></div><div><label className={labelClass}>Draft content *</label><textarea className={`${inputClass} min-h-[280px] leading-7`} value={editContent} onChange={(e) => setEditContent(e.target.value)} /></div><div className="flex justify-end gap-2"><button className={secondaryButton} onClick={() => setEditingReview(false)}>Cancel edit</button><button className={primaryButton} disabled={reviewBusy} onClick={() => void saveAdminRevision(selected)}>Save new version</button></div></div> : <div className="min-h-40 whitespace-pre-wrap rounded-xl border border-slate-200 bg-white p-4 text-sm leading-7 text-slate-800">{selected.current_version?.draft_content || selected.current_version?.content_plain_text || selected.versions?.[0]?.draft_content || "Draft content is not available in this response."}</div>}</div>
              <div className="mt-5"><h3 className="mb-2 text-sm font-semibold text-slate-900">Pertains To ({selected.recipients?.length || 0})</h3>{selected.recipients?.length ? <div className="flex flex-wrap gap-2">{selected.recipients.map((r) => <span key={r.id} className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs text-slate-700">{r.recipient_name_snapshot}{r.designation_snapshot ? ` · ${r.designation_snapshot}` : ""}{r.recipient_role ? ` · ${r.recipient_role}` : ""}</span>)}</div> : <p className="text-xs text-slate-500">No recipients recorded.</p>}</div>
              <div className="mt-5"><h3 className="mb-2 text-sm font-semibold text-slate-900">Version history</h3><div className="space-y-2">{selected.versions?.map((v) => <div key={v.id} className="flex flex-wrap items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-xs"><span className="font-semibold text-slate-700">Version {v.version_number}</span><span className="text-slate-500">{v.version_status.replaceAll("_", " ")}</span><span className="text-slate-400">{v.created_at ? new Date(v.created_at).toLocaleString() : ""}</span></div>) || <p className="text-xs text-slate-500">No version history returned.</p>}</div></div>
              {view === "approval" && selected.draft_status === "PENDING_APPROVAL" && !editingReview && <div className="mt-6 rounded-xl border border-amber-200 bg-amber-50 p-4"><h3 className="text-sm font-semibold text-amber-950">Admin decision</h3><label className={`${labelClass} mt-3`}>Rejection reason (required to reject)</label><textarea className={`${inputClass} min-h-20`} value={rejectReason} onChange={(e) => setRejectReason(e.target.value)} placeholder="Explain what needs correction…" /><div className="mt-3 flex flex-wrap justify-end gap-2"><button className={secondaryButton} disabled={reviewBusy} onClick={() => { setEditingReview(true); setEditTitle(selected.draft_title); setEditSubject(selected.subject || ""); setEditContent(selected.current_version?.draft_content || selected.current_version?.content_plain_text || selected.versions?.[0]?.draft_content || ""); }}>Edit and create revision</button><button className={secondaryButton} disabled={reviewBusy} onClick={() => void rejectDraft(selected)}>Reject draft</button><button className={primaryButton} disabled={reviewBusy} onClick={() => void approveDraft(selected)}>{reviewBusy ? "Processing…" : "Approve current version"}</button></div></div>}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
