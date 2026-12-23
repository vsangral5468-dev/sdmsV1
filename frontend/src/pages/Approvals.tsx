import { useCallback, useEffect, useState } from "react";
import type { ToastFn } from "../types";
import {
  decideApproval, getDraftReview, listPending, saveAdminDraftRevision,
  type DraftReview, type PendingApproval,
} from "../services/approvalsApi";
import "./dak/DakRegister.css";

type Props = { toast: ToastFn };

function displayDate(value?: string | null): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

export function Approvals({ toast }: Props) {
  const [pending, setPending] = useState<PendingApproval[]>([]);
  const [loading, setLoading] = useState(false);
  const [deciding, setDeciding] = useState<{ id: string; decision: "APPROVED" | "REJECTED" } | null>(null);
  const [remarks, setRemarks] = useState("");
  const [busyDecision, setBusyDecision] = useState(false);
  const [reviewDraft, setReviewDraft] = useState<DraftReview | null>(null);
  const [reviewContent, setReviewContent] = useState("");
  const [reviewTitle, setReviewTitle] = useState("");
  const [reviewSubject, setReviewSubject] = useState("");
  const [savingRevision, setSavingRevision] = useState(false);

  const loadPending = useCallback(async () => {
    setLoading(true);
    try {
      const result = await listPending();
      setPending(result.items ?? []);
    } catch (error) {
      toast(error instanceof Error ? error.message : "Could not load Admin approval queue.", "error");
    } finally { setLoading(false); }
  }, [toast]);

  useEffect(() => { void Promise.resolve().then(loadPending); }, [loadPending]);

  async function openDraftReview(draftId: string) {
    try {
      const detail = await getDraftReview(draftId);
      setReviewDraft(detail);
      setReviewContent(detail.content ?? "");
      setReviewTitle(detail.draft_title ?? "");
      setReviewSubject(detail.subject ?? "");
    } catch (error) {
      toast(error instanceof Error ? error.message : "Draft details could not be loaded.", "error");
    }
  }

  async function saveRevision() {
    if (!reviewDraft || !reviewContent.trim()) {
      toast("Draft Content cannot be empty.", "error");
      return;
    }
    setSavingRevision(true);
    try {
      await saveAdminDraftRevision(reviewDraft.id, { content: reviewContent, draft_title: reviewTitle, subject: reviewSubject, priority_id: reviewDraft.priority_id });
      await openDraftReview(reviewDraft.id);
      await loadPending();
      toast("Revised version saved. Approval remains pending for this version.", "success");
    } catch (error) {
      toast(error instanceof Error ? error.message : "Revision could not be saved.", "error");
    } finally { setSavingRevision(false); }
  }

  async function confirmDecision() {
    if (!deciding) return;
    if (deciding.decision === "REJECTED" && !remarks.trim()) {
      toast("Enter a reason before rejecting the draft.", "error");
      return;
    }
    setBusyDecision(true);
    try {
      const result = await decideApproval(deciding.id, deciding.decision, remarks.trim() || null);
      toast(`Decision recorded. Draft status: ${result.draft_status}.`, "success");
      setDeciding(null); setRemarks(""); setReviewDraft(null);
      await loadPending();
    } catch (error) {
      toast(error instanceof Error ? error.message : "Decision could not be recorded.", "error");
    } finally { setBusyDecision(false); }
  }

  return <div className="dak-page">
    <div className="dak-toolbar">
      <div><strong>Admin Draft Approval</strong><div className="dak-muted">One Admin decision for each submitted draft</div></div>
      <button className="dak-btn" onClick={() => void loadPending()} disabled={loading}>Refresh</button>
    </div>
    <section className="dak-panel">
      <div className="dak-panel-head"><div><h2>Pending Admin Approval</h2><p>{loading ? "Loading…" : `${pending.length} draft(s) awaiting decision`}</p></div></div>
      {loading ? <div className="dak-empty">Loading…</div> : pending.length === 0 ? <div className="dak-empty">No drafts are waiting for Admin approval.</div> :
        <div className="dak-table-wrap"><table className="dak-table">
          <thead><tr><th>DRAFT NUMBER</th><th>TITLE / NATURE</th><th>SUBMITTED</th><th>ACTION</th></tr></thead>
          <tbody>{pending.map(item => <tr key={item.id}>
            <td><strong>{item.draft_number}</strong></td>
            <td>{item.draft_title}<div className="dak-muted">{item.draft_nature}</div><button className="dak-link" onClick={() => void openDraftReview(item.draft_id)}>View / Edit Draft</button></td>
            <td>{displayDate(item.assigned_at)}</td>
            <td><button className="dak-link" onClick={() => void openDraftReview(item.draft_id)}>Review draft</button></td>
          </tr>)}</tbody>
        </table></div>}
      {deciding && <div className="dak-form" style={{padding:16}}>
        <div className="dak-field dak-field-full"><label htmlFor="adminDecisionRemarks">{deciding.decision === "REJECTED" ? "Rejection reason *" : "Approval remarks (optional)"}</label><textarea id="adminDecisionRemarks" rows={3} value={remarks} onChange={e=>setRemarks(e.target.value)} /></div>
        <div className="dak-form-footer"><button className="dak-btn" onClick={()=>setDeciding(null)}>Cancel</button><button className="dak-btn dak-btn-primary" disabled={busyDecision} onClick={()=>void confirmDecision()}>{busyDecision ? "Saving…" : `Confirm ${deciding.decision}`}</button></div>
      </div>}
    </section>
    {reviewDraft && <section className="dak-panel">
      <div className="dak-panel-head"><div><h2>Review {reviewDraft.draft_number}</h2><p>{reviewDraft.draft_title} · {reviewDraft.draft_status}</p></div><button className="dak-btn" onClick={()=>setReviewDraft(null)}>Close</button></div>
      <div className="dak-form">
        <div className="dak-field dak-field-wide"><label htmlFor="adminDraftTitle">Draft Title *</label><input id="adminDraftTitle" value={reviewTitle} onChange={e=>setReviewTitle(e.target.value)} /></div>
        <div className="dak-field dak-field-wide"><label htmlFor="adminDraftSubject">Subject</label><input id="adminDraftSubject" value={reviewSubject} onChange={e=>setReviewSubject(e.target.value)} /></div>
        <div className="dak-field"><strong>Draft Nature</strong><span>{reviewDraft.draft_nature || "—"}</span></div>
        <div className="dak-field"><strong>Section / Priority</strong><span>{reviewDraft.section_name || "—"} / {reviewDraft.priority_name || "—"}</span></div>
        <div className="dak-field dak-field-wide"><strong>Source references</strong><div>
          {reviewDraft.office_file_id ? <a href={`/?page=Office%20Files&file=${encodeURIComponent(reviewDraft.office_file_id)}`}>{reviewDraft.office_file_number || "Open Office File"}</a> : "—"}
          {reviewDraft.source_receipt_id && <> · <a href={`/?page=Dak%20Register&receipt=${encodeURIComponent(reviewDraft.source_receipt_id)}`}>{reviewDraft.source_diary_number || "Open Registered DAK"}</a></>}
          {reviewDraft.work_task_id && <> · <a href={`/?page=Work%20Tasks&task=${encodeURIComponent(reviewDraft.work_task_id)}`}>{reviewDraft.work_task_number ? `#${reviewDraft.work_task_number}` : `#TASK-${reviewDraft.work_task_id?.slice(0, 8).toUpperCase()}`}</a></>}
          {reviewDraft.reference_number && <> · Reference: {reviewDraft.reference_number}</>}
        </div></div>
        <div className="dak-field dak-field-wide"><strong>Pertains To</strong><div>{(reviewDraft.pertains_to || []).map(item=><span key={item.id} className="dak-chip">{item.name_snapshot}{item.designation_snapshot ? ` — ${item.designation_snapshot}` : ""}{item.organization_snapshot ? ` · ${item.organization_snapshot}` : ""}</span>)}</div></div>
        <div className="dak-field dak-field-full"><label htmlFor="adminDraftContent">Draft Content — edit and save a new version before approval</label><textarea id="adminDraftContent" rows={16} value={reviewContent} onChange={e=>setReviewContent(e.target.value)} /></div>
        <div className="dak-form-footer"><button className="dak-btn dak-btn-primary" disabled={savingRevision} onClick={()=>void saveRevision()}>{savingRevision ? "Saving…" : "Save Revised Version"}</button></div>
        {pending.filter(item=>item.draft_id===reviewDraft.id).map(item=><div className="dak-form-footer" key={item.id}>
          <button className="dak-btn" onClick={()=>{setDeciding({id:item.id,decision:"REJECTED"});setRemarks("");}}>Reject Draft</button>
          <button className="dak-btn dak-btn-primary" onClick={()=>{setDeciding({id:item.id,decision:"APPROVED"});setRemarks("");}}>Approve Revised / Current Version</button>
        </div>)}
      </div>
    </section>}
  </div>;
}
