import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { API_BASE_URL } from "../services/smartdmsApi";
import type { ToastFn } from "../types";

type Item = { id: string; name?: string; unit_name?: string; file_number?: string; file_title?: string; diary_number?: string; subject?: string; task_number?: string; title?: string; status?: string; designation?: string; organization?: string; identity_scope?: string; identity_type?: string };
type Draft = { id: string; draft_number: string; draft_title: string; subject?: string; draft_status: string; draft_nature?: string; draft_origin_type?: string; office_file_id?: string; source_receipt_id?: string; work_task_id?: string; work_task_number?: string | number; reference_number?: string; office_file_number?: string; source_diary_number?: string; section_name?: string; priority_name?: string; priority_id?: string; approval_required?: boolean; created_at: string };
type DraftDetail = Draft & { content?: string; pertains_to?: { id: string; name_snapshot: string; designation_snapshot?: string; organization_snapshot?: string; identity_scope: string; organization_post_id?: string; organization_unit_id?: string }[] };

const ORIGINS = [
  { value: "DAK_REPLY", label: "Reply to Registered Correspondence" },
  { value: "NEW_CORRESPONDENCE", label: "New Correspondence on Office File" },
  { value: "TASK_RELATED", label: "Draft Related to Work Task" },
];

export function Drafts({ toast }: { toast: ToastFn }) {
  const token = localStorage.getItem("smartdms_access_token") ?? "";
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [sections, setSections] = useState<Item[]>([]);
  const [files, setFiles] = useState<Item[]>([]);
  const [daks, setDaks] = useState<Item[]>([]);
  const [tasks, setTasks] = useState<Item[]>([]);
  const [contacts, setContacts] = useState<Item[]>([]);
  const [natures, setNatures] = useState<Item[]>([]);
  const [priorities, setPriorities] = useState<Item[]>([]);
  const [loading, setLoading] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [origin, setOrigin] = useState("DAK_REPLY");
  const [sectionId, setSectionId] = useState("");
  const [fileId, setFileId] = useState("");
  const [dakId, setDakId] = useState("");
  const [taskId, setTaskId] = useState("");
  const [referenceNumber, setReferenceNumber] = useState("");
  const [nature, setNature] = useState("");
  const [pertains, setPertains] = useState<string[]>([]);
  const [title, setTitle] = useState("");
  const [subject, setSubject] = useState("");
  const [priorityId, setPriorityId] = useState("");
  const [content, setContent] = useState("");
  const [approvalRequired, setApprovalRequired] = useState(true);
  const [contactSearch, setContactSearch] = useState("");
  const [draftSearch, setDraftSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [selectedDraft, setSelectedDraft] = useState<DraftDetail | null>(null);
  const [editingDraft, setEditingDraft] = useState(false);
  const [editTitle, setEditTitle] = useState("");
  const [editSubject, setEditSubject] = useState("");
  const [editPriority, setEditPriority] = useState("");
  const [editContent, setEditContent] = useState("");

  const request = useCallback(async (path: string) => {
    const response = await fetch(`${API_BASE_URL}${path}`, { headers: { Authorization: `Bearer ${token}` } });
    if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail || `Request failed (${response.status})`);
    return response.json();
  }, [token]);

  const loadDrafts = useCallback(async () => {
    setLoading(true);
    try {
      const data = await request(`/api/drafts?q=${encodeURIComponent(draftSearch)}&status_filter=${encodeURIComponent(statusFilter)}`);
      setDrafts(data.items ?? []);
    } catch (error) { toast(error instanceof Error ? error.message : "Unable to load drafts.", "error"); }
    finally { setLoading(false); }
  }, [request, draftSearch, statusFilter, toast]);

  useEffect(() => {
    void Promise.all([
      request("/api/drafts/masters/organization-units"),
      request("/api/drafts/masters/draft-natures"),
      request("/api/drafts/masters/priority-levels"),
    ]).then(([s, n, p]) => { setSections(s.items ?? []); setNatures(n.items ?? []); setPriorities(p.items ?? []); })
      .catch(error => toast(error instanceof Error ? error.message : "Unable to load draft masters.", "error"));
    void Promise.resolve().then(() => loadDrafts());
  }, [loadDrafts, request, toast]);

  const chooseSection = async (id: string) => {
    setSectionId(id); setFileId(""); setDakId(""); setTaskId(""); setFiles([]); setDaks([]); setTasks([]);
    if (!id) return;
    try {
      const data = await request(`/api/drafts/references/office-files?section_id=${encodeURIComponent(id)}&q=`);
      setFiles(data.items ?? []);
    } catch (error) { toast(error instanceof Error ? error.message : "Unable to load Office Files.", "error"); }
  };

  const chooseFile = async (id: string) => {
    setFileId(id); setDakId(""); setTaskId(""); setDaks([]); setTasks([]);
    if (!id) return;
    try {
      const [dakData, taskData] = await Promise.all([
        request(`/api/drafts/references/dak-receipts?office_file_id=${encodeURIComponent(id)}&q=`),
        request(`/api/drafts/references/work-tasks?office_file_id=${encodeURIComponent(id)}`),
      ]);
      setDaks((dakData.items ?? []).filter((item: Item & { office_file_id?: string }) => item.office_file_id === id));
      setTasks(taskData.items ?? []);
    } catch (error) { toast(error instanceof Error ? error.message : "Unable to load linked references.", "error"); }
  };

  const openForm = async () => {
    setFormOpen(true);
    try {
      const data = await request("/api/drafts/references/contacts");
      setContacts(data.items ?? []);
    } catch (error) { toast(error instanceof Error ? error.message : "Unable to load contacts.", "error"); }
  };

  const openDraft = async (id: string, edit: boolean) => {
    try {
      const response = await request(`/api/drafts/${encodeURIComponent(id)}`);
      setSelectedDraft(response);
      setEditingDraft(edit);
      setEditTitle(response.draft_title ?? "");
      setEditSubject(response.subject ?? "");
      setEditPriority(response.priority_id ?? "");
      setEditContent(response.content ?? "");
    } catch (error) { toast(error instanceof Error ? error.message : "Draft details could not be loaded.", "error"); }
  };

  const submitForApproval = async (draftId: string) => {
    setLoading(true);
    try {
      const response = await fetch(`${API_BASE_URL}/api/approvals/drafts/${encodeURIComponent(draftId)}/submit`, {
        method: "POST", headers: { Authorization: `Bearer ${token}` }
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || "Draft could not be submitted.");
      toast("Draft submitted to Admin Approval.", "success");
      await loadDrafts(); await openDraft(draftId, false);
    } catch (error) { toast(error instanceof Error ? error.message : "Draft could not be submitted.", "error"); }
    finally { setLoading(false); }
  };

  const saveDraftEdit = async () => {
    if (!selectedDraft || !editTitle.trim() || !editContent.trim()) {
      toast("Draft Title and Draft Content are required.", "error"); return;
    }
    const body = new FormData();
    body.set("draft_title", editTitle); body.set("subject", editSubject);
    body.set("priority_id", editPriority); body.set("content", editContent);
    setLoading(true);
    try {
      const response = await fetch(`${API_BASE_URL}/api/drafts/${encodeURIComponent(selectedDraft.id)}`, {
        method: "PATCH", headers: { Authorization: `Bearer ${token}` }, body
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || "Draft could not be saved.");
      toast("Draft revision saved.", "success");
      setEditingDraft(false); await loadDrafts(); await openDraft(selectedDraft.id, false);
    } catch (error) { toast(error instanceof Error ? error.message : "Draft could not be saved.", "error"); }
    finally { setLoading(false); }
  };

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!sectionId || !fileId || !nature || !title.trim() || !content.trim()) {
      toast("Complete Section, Office File, Draft Nature, Title and Draft Content.", "error"); return;
    }
    if (origin === "DAK_REPLY" && !dakId) { toast("Select the Registered DAK.", "error"); return; }
    if (origin === "TASK_RELATED" && !taskId) { toast("Select a Work Task.", "error"); return; }
    setLoading(true);
    const body = new FormData();
    body.set("draft_title", title); body.set("subject", subject); body.set("draft_nature", nature);
    body.set("draft_origin_type", origin); body.set("section_id", sectionId); body.set("office_file_id", fileId);
    body.set("draft_format", "LETTER"); body.set("reference_type", origin === "DAK_REPLY" ? "DAK_RECEIPT" : "OFFICE_FILE");
    if (origin === "DAK_REPLY") body.set("source_receipt_id", dakId);
    if (origin === "TASK_RELATED") body.set("work_task_id", taskId);
    if (origin === "NEW_CORRESPONDENCE" && referenceNumber.trim()) body.set("reference_number", referenceNumber.trim());
    if (priorityId) body.set("priority_id", priorityId);
    body.set("approval_required", String(approvalRequired)); body.set("enable_multi_sign", "false"); body.set("content", content);
    pertains.forEach(id => body.append("pertains_to_ids", id));
    try {
      const response = await fetch(`${API_BASE_URL}/api/drafts`, { method: "POST", headers: { Authorization: `Bearer ${token}` }, body });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || `Draft creation failed (${response.status})`);
      toast(`Draft ${result.draft_number} created.`, "success");
      setFormOpen(false); setTitle(""); setSubject(""); setContent(""); setPertains([]); setReferenceNumber("");
      await loadDrafts();
    } catch (error) { toast(error instanceof Error ? error.message : "Draft could not be created.", "error"); }
    finally { setLoading(false); }
  };

  const resetOrigin = (value: string) => { setOrigin(value); setDakId(""); setTaskId(""); setReferenceNumber(""); };

  return (
    <div className="page-shell" style={{ maxWidth: 1440, margin: "0 auto", padding: 24 }}>
      <header className="page-header" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16 }}>
        <div><h1>Drafts &amp; Notes</h1><p>Outgoing correspondence and approval workflow</p></div>
        <button className="button primary" onClick={() => void openForm()}>{formOpen ? "Form Open" : "+ New Draft"}</button>
      </header>

      {formOpen && <section className="panel" style={{ marginTop: 20, padding: 24 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h2>Create New Draft</h2><button className="button secondary" type="button" onClick={() => setFormOpen(false)}>Close Form</button>
        </div>
        <form onSubmit={submit} style={{ display: "grid", gap: 18 }}>
          <div className="form-section">
            <h3>Step 1 — Select Section *</h3>
            <select className="input" value={sectionId} required onChange={e => void chooseSection(e.target.value)}>
              <option value="">— Select Section —</option>{sections.map(s => <option key={s.id} value={s.id}>{s.name ?? s.unit_name}</option>)}
            </select>
          </div>

          <div className="form-section">
            <h3>Step 2 — Drafting Type *</h3>
            <select className="input" value={origin} onChange={e => resetOrigin(e.target.value)}>
              {ORIGINS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
            <label>Office File *</label>
            <select className="input" value={fileId} required disabled={!sectionId} onChange={e => void chooseFile(e.target.value)}>
              <option value="">— Select Office File —</option>{files.map(f => <option key={f.id} value={f.id}>{f.file_number} — {f.file_title}</option>)}
            </select>
            {origin === "DAK_REPLY" && <>
              <label>Registered DAK *</label>
              <select className="input" value={dakId} required onChange={e => setDakId(e.target.value)}>
                <option value="">— Select Registered DAK —</option>{daks.map(d => <option key={d.id} value={d.id}>{d.diary_number} — {d.subject}</option>)}
              </select>
            </>}
            {origin === "TASK_RELATED" && <>
              <label>Work Task *</label>
              <select className="input" value={taskId} required onChange={e => setTaskId(e.target.value)}>
                <option value="">— Select a task from this Office File —</option>{tasks.map(t => <option key={t.id} value={t.id}>#{t.task_number} — {t.title} ({t.status})</option>)}
              </select>
            </>}
            {origin === "NEW_CORRESPONDENCE" && <>
              <label>Reference No. (Optional)</label>
              <input className="input" value={referenceNumber} onChange={e => setReferenceNumber(e.target.value)} placeholder="Enter optional reference number" />
            </>}
          </div>

          <div className="form-section">
            <h3>Draft Nature *</h3>
            <select className="input" value={nature} required onChange={e => setNature(e.target.value)}>
              <option value="">— Select Draft Nature —</option>{natures.map(n => <option key={n.id} value={n.name}>{n.name}</option>)}
            </select>
          </div>

          <div className="form-section">
            <h3>Pertains To (Office / Internal / External)</h3>
            <p>Search and select multiple offices, posts and internal/external contacts. No keyboard shortcut is required.</p>
            <input className="input" placeholder="Search offices, posts and contacts…" value={contactSearch} onChange={e => setContactSearch(e.target.value)} />
            <div style={{ maxHeight: 220, overflowY: "auto", border: "1px solid var(--border, #ddd)", borderRadius: 8, padding: 10 }}>
              {contacts.filter(c => `${c.name} ${c.designation ?? ""} ${c.organization ?? ""} ${c.identity_type ?? ""}`.toLowerCase().includes(contactSearch.toLowerCase())).map(c =>
                <label key={c.id} style={{ display: "flex", gap: 10, padding: 6, alignItems: "center" }}>
                  <input type="checkbox" checked={pertains.includes(c.id)} onChange={e => setPertains(old => e.target.checked ? [...old, c.id] : old.filter(id => id !== c.id))} />
                  <span>{c.name} {c.designation ? `— ${c.designation}` : ""} <small>({c.identity_type ?? "CONTACT"} · {c.identity_scope ?? "EXTERNAL"}{c.organization ? ` · ${c.organization}` : ""})</small></span>
                </label>
              )}
              {contacts.length === 0 && <p>No offices, posts or contacts available.</p>}
            </div>
            <small>{pertains.length} Pertains To identity(s) selected.</small><div style={{display:"flex",flexWrap:"wrap",gap:6,marginTop:8}}>{contacts.filter(c=>pertains.includes(c.id)).map(c=><span key={`selected-${c.id}`} className="dak-chip">{c.name}{c.designation ? ` — ${c.designation}` : ""}</span>)}</div>
          </div>

          <div className="form-section">
            <h3>Draft Details</h3>
            <label>Draft Title *</label><input className="input" required maxLength={500} value={title} onChange={e => setTitle(e.target.value)} />
            <label>Subject</label><input className="input" value={subject} onChange={e => setSubject(e.target.value)} />
            <label>Priority</label><select className="input" value={priorityId} onChange={e => setPriorityId(e.target.value)}>
              <option value="">— Select Priority —</option>{priorities.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
            <label>Draft Content *</label><textarea className="input" required rows={14} value={content} onChange={e => setContent(e.target.value)} placeholder="Write or paste draft content here…" />
          </div>

          <label style={{ display: "flex", gap: 10, alignItems: "center" }}>
            <input type="checkbox" checked={approvalRequired} onChange={e => setApprovalRequired(e.target.checked)} /> Approval required
          </label>
          <div style={{ display: "flex", gap: 10 }}>
            <button className="button primary" disabled={loading}>{loading ? "Saving…" : "Create Draft"}</button>
            <button className="button secondary" type="button" onClick={() => setFormOpen(false)}>Cancel</button>
          </div>
        </form>
      </section>}

      {selectedDraft && <section className="panel" style={{ marginTop: 20, padding: 24 }}>
        <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",gap:12}}>
          <div><h2>{editingDraft ? "Edit Draft" : selectedDraft.draft_number}</h2><p>{selectedDraft.draft_status}</p></div>
          <button className="button secondary" onClick={() => {setSelectedDraft(null);setEditingDraft(false);}}>Close</button>
        </div>
        {editingDraft ? <>
          <label>Draft Title *</label><input className="input" value={editTitle} onChange={e=>setEditTitle(e.target.value)} />
          <label>Subject</label><input className="input" value={editSubject} onChange={e=>setEditSubject(e.target.value)} />
          <label>Priority</label><select className="input" value={editPriority} onChange={e=>setEditPriority(e.target.value)}><option value="">— Select Priority —</option>{priorities.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select>
          <label>Draft Content *</label><textarea className="input" rows={16} value={editContent} onChange={e=>setEditContent(e.target.value)} />
          <button className="button primary" disabled={loading} onClick={()=>void saveDraftEdit()}>Save New Version</button>
        </> : <>
          <h3>{selectedDraft.draft_title}</h3><p>{selectedDraft.subject || "—"}</p>
          <p><b>Draft Nature:</b> {selectedDraft.draft_nature || "—"} · <b>Priority:</b> {selectedDraft.priority_name || "—"}</p>
          <p><b>Source:</b> {selectedDraft.office_file_id ? <a href={`/?page=Office%20Files&file=${encodeURIComponent(selectedDraft.office_file_id)}`}>{selectedDraft.office_file_number || "Open Office File"}</a> : "—"} {selectedDraft.source_receipt_id && <a href={`/?page=Dak%20Register&receipt=${encodeURIComponent(selectedDraft.source_receipt_id)}`}>{selectedDraft.source_diary_number || "Open DAK"}</a>} {selectedDraft.work_task_id && <a href={`/?page=Work%20Tasks&task=${encodeURIComponent(selectedDraft.work_task_id)}`}>{selectedDraft.work_task_number ? `#${selectedDraft.work_task_number}` : `#TASK-${selectedDraft.work_task_id.slice(0, 8).toUpperCase()}`}</a>} {selectedDraft.reference_number || ""}</p>
          <p><b>Pertains To:</b> {(selectedDraft.pertains_to || []).map(p=>p.name_snapshot).join(", ") || "—"}</p>
          <pre style={{whiteSpace:"pre-wrap",fontFamily:"inherit"}}>{selectedDraft.content || "No content saved."}</pre>
          {(selectedDraft.draft_status==="DRAFT" || selectedDraft.draft_status==="WORKING" || selectedDraft.draft_status==="REJECTED") && <button className="button secondary" onClick={()=>setEditingDraft(true)}>Edit Draft</button>} {selectedDraft.draft_status==="DRAFT" && selectedDraft.approval_required && <button className="button primary" disabled={loading} onClick={()=>void submitForApproval(selectedDraft.id)}>Submit for Admin Approval</button>}
        </>}
      </section>}
      <section className="panel" style={{ marginTop: 22 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: 18 }}>
          <h2>All Drafts ({drafts.length})</h2><div style={{display:"flex",gap:8}}><input className="input" placeholder="Search drafts…" value={draftSearch} onChange={e => setDraftSearch(e.target.value)} /><select className="input" value={statusFilter} onChange={e => setStatusFilter(e.target.value)}><option value="">All statuses</option><option value="DRAFT">Draft</option><option value="PENDING_APPROVAL">Pending Approval</option><option value="APPROVED">Approved</option><option value="REJECTED">Rejected</option><option value="WORKING">Working</option></select><button className="button secondary" onClick={() => void loadDrafts()}>Refresh</button></div>
        </div>
        <div style={{ overflowX: "auto" }}>
          <table className="data-table" style={{ width: "100%" }}>
            <thead><tr><th>Draft Number</th><th>Draft Title</th><th>Subject</th><th>Draft Type</th><th>Reference</th><th>Section</th><th>Priority</th><th>Status</th><th>Created</th><th>Actions</th></tr></thead>
            <tbody>{drafts.map(d => <tr key={d.id}>
              <td>{d.draft_number}</td><td><strong>{d.draft_title}</strong></td><td>{d.subject || "—"}</td>
              <td>{d.draft_origin_type === "DAK_REPLY" ? "Reply to Registered Correspondence" : d.draft_origin_type === "NEW_CORRESPONDENCE" ? "New Correspondence on Office File" : d.draft_origin_type === "TASK_RELATED" ? "Draft Related to Work Task" : "—"}</td><td>{d.office_file_id ? <a href={`/?page=Office%20Files&file=${encodeURIComponent(d.office_file_id)}`}>{d.office_file_number ?? "Open Office File"}</a> : "—"}{d.source_receipt_id ? <> · <a href={`/?page=Dak%20Register&receipt=${encodeURIComponent(d.source_receipt_id)}`}>{d.source_diary_number ?? "Open DAK"}</a></> : ""}{d.work_task_id ? <> · <a href={`/?page=Work%20Tasks&task=${encodeURIComponent(d.work_task_id)}`}>{d.work_task_number ? `#${d.work_task_number}` : `#TASK-${d.work_task_id.slice(0, 8).toUpperCase()}`}</a></> : ""}{d.reference_number ? <> · Ref: {d.reference_number}</> : ""}</td>
              <td>{d.section_name ?? "—"}</td><td>{d.priority_name ?? "—"}</td><td>{d.draft_status}</td><td>{new Date(d.created_at).toLocaleDateString()}</td><td><button className="button secondary" onClick={() => void openDraft(d.id, false)}>View</button> {(d.draft_status === "DRAFT" || d.draft_status === "WORKING" || d.draft_status === "REJECTED") && <button className="button secondary" onClick={() => void openDraft(d.id, true)}>Edit</button>}</td>
            </tr>)}{!loading && drafts.length === 0 && <tr><td colSpan={10} style={{ textAlign: "center", padding: 36 }}>No drafts yet. Click “+ New Draft” to create one.</td></tr>}</tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
