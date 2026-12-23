import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { ToastFn } from "../types";
import {
  decideApproval, getDraftReviewDetail, listPending, reviseDraftContent,
  type PendingApproval,
} from "../services/approvalsApi";
import "./dak/DakRegister.css";

type EditingDraft = { id: string; draft_title: string; subject: string; draft_content: string; office_file_id?: string | null; source_receipt_id?: string | null; work_task_id?: string | null; office_file_number?: string | null; source_diary_number?: string | null; work_task_number?: string | null; reference_number?: string | null; draft_origin_type?: string | null; recipients?: { id: string; recipient_name_snapshot: string; designation_snapshot?: string | null; identity_scope?: string | null }[] };

function displayDate(value?: string | null): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

export function Approvals({ toast, onOpenSource }: { toast: ToastFn; onOpenSource?: (kind: "file" | "dak" | "task", id: string) => void }) {
  const [pending, setPending] = useState<PendingApproval[]>([]);
  const [loading, setLoading] = useState(false);
  const [decision, setDecision] = useState<{ id: string; value: "APPROVED" | "REJECTED" } | null>(null);
  const [remarks, setRemarks] = useState("");
  const [savingDecision, setSavingDecision] = useState(false);
  const [editing, setEditing] = useState<EditingDraft | null>(null);
  const [savingRevision, setSavingRevision] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const result = await listPending();
      setPending(result.items || []);
    } catch (error) {
      toast(error instanceof Error ? error.message : "Could not load Admin approval queue.", "error");
    } finally { setLoading(false); }
  }, [toast]);

  useEffect(() => { void Promise.resolve().then(refresh); }, [refresh]);

  async function openDraft(draftId: string) {
    try {
      const draft = await getDraftReviewDetail(draftId);
      setEditing({
        id: draft.id,
        draft_title: draft.draft_title,
        subject: draft.subject || "",
        draft_content: draft.versions?.[0]?.content_text || "",
        office_file_id: draft.office_file_id,
        source_receipt_id: draft.source_receipt_id,
        work_task_id: draft.work_task_id,
        office_file_number: draft.office_file_number,
        source_diary_number: draft.source_diary_number,
        work_task_number: draft.work_task_number,
        reference_number: draft.reference_number,
        draft_origin_type: draft.draft_origin_type,
        recipients: draft.recipients || [],
      });
    } catch (error) {
      toast(error instanceof Error ? error.message : "Could not open draft.", "error");
    }
  }

  async function saveRevision(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editing) return;
    setSavingRevision(true);
    try {
      const result = await reviseDraftContent(editing.id, editing);
      toast(`Revision ${result.version_number} saved. Approve it separately after review.`, "success");
      setEditing(null);
      await refresh();
    } catch (error) {
      toast(error instanceof Error ? error.message : "Draft revision could not be saved.", "error");
    } finally { setSavingRevision(false); }
  }

  async function confirmDecision() {
    if (!decision) return;
    if (decision.value === "REJECTED" && !remarks.trim()) {
      toast("A rejection reason is required.", "error");
      return;
    }
    setSavingDecision(true);
    try {
      const result = await decideApproval(decision.id, decision.value, remarks.trim() || null);
      toast(`Draft ${result.draft_status.toLowerCase().replaceAll("_", " ")}.`, "success");
      setDecision(null); setRemarks("");
      await refresh();
    } catch (error) {
      toast(error instanceof Error ? error.message : "Approval decision could not be saved.", "error");
    } finally { setSavingDecision(false); }
  }

  return <div className="dak-page">
    <div className="dak-toolbar">
      <div><strong>Admin Draft Approval</strong><div className="dak-muted">Review, revise, approve or reject outgoing drafts.</div></div>
      <button className="dak-btn" onClick={() => void refresh()} disabled={loading}>Refresh</button>
    </div>
    <section className="dak-panel">
      <div className="dak-panel-head"><div><h2>Pending Admin Approval</h2><p>{loading ? "Loading…" : `${pending.length} draft(s) awaiting decision`}</p></div></div>
      {loading ? <div className="dak-empty">Loading approval queue…</div> :
        pending.length === 0 ? <div className="dak-empty">No outgoing drafts are waiting for Admin approval.</div> :
        <div className="dak-table-wrap"><table className="dak-table">
          <thead><tr><th>DRAFT NUMBER</th><th>TITLE</th><th>DRAFT NATURE</th><th>SOURCE</th><th>SUBMITTED</th><th>ACTION</th></tr></thead>
          <tbody>
            {pending.map(item => <tr key={item.id}>
              <td><strong>{item.draft_number}</strong></td>
              <td>{item.draft_title}</td>
              <td>{item.draft_nature || "—"}</td>
              <td className="whitespace-nowrap">
                {item.source_receipt_id && <button className="dak-link mr-2" onClick={() => onOpenSource?.("dak", item.source_receipt_id!)}>{item.source_diary_number || "Open DAK"}</button>}
                {item.work_task_id && <button className="dak-link mr-2" onClick={() => onOpenSource?.("task", item.work_task_id!)}>{item.work_task_number || "Open Task"}</button>}
                {item.office_file_id && <button className="dak-link" onClick={() => onOpenSource?.("file", item.office_file_id!)}>{item.office_file_number || "Open File"}</button>}
              </td>
              <td>{displayDate(item.assigned_at)}</td>
              <td className="whitespace-nowrap">
                <button className="dak-link" onClick={() => void openDraft(item.draft_id)}>Review / Edit</button>
                {" · "}
                <button className="dak-link" onClick={() => { setDecision({ id: item.id, value: "APPROVED" }); setRemarks(""); }}>Approve</button>
                {" · "}
                <button className="dak-link" onClick={() => { setDecision({ id: item.id, value: "REJECTED" }); setRemarks(""); }}>Reject</button>
              </td>
            </tr>)}
          </tbody>
        </table></div>}
    </section>

    {decision && <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-lg p-6 space-y-4">
        <h2 className="text-lg font-semibold">Confirm {decision.value === "APPROVED" ? "Approval" : "Rejection"}</h2>
        <p className="text-sm text-gray-600">{decision.value === "APPROVED" ? "Approve the current draft version?" : "A rejection reason is mandatory."}</p>
        <label className="block text-sm font-medium" htmlFor="approvalRemarks">Remarks {decision.value === "REJECTED" ? "*" : "(optional)"}</label>
        <textarea id="approvalRemarks" rows={4} className="w-full border rounded px-3 py-2" value={remarks} onChange={event => setRemarks(event.target.value)} placeholder="Enter remarks…" />
        <div className="flex justify-end gap-2">
          <button className="dak-btn" onClick={() => { setDecision(null); setRemarks(""); }}>Cancel</button>
          <button className="dak-btn dak-btn-primary" disabled={savingDecision || (decision.value === "REJECTED" && !remarks.trim())} onClick={() => void confirmDecision()}>{savingDecision ? "Saving…" : `Confirm ${decision.value === "APPROVED" ? "Approve" : "Reject"}`}</button>
        </div>
      </div>
    </div>}

    {editing && <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
      <form onSubmit={saveRevision} className="bg-white rounded-lg shadow-xl w-full max-w-4xl max-h-[90vh] overflow-y-auto p-6 space-y-4">
        <div className="flex items-center justify-between"><h2 className="text-xl font-semibold">Review / Edit Outgoing Draft</h2><button type="button" className="text-2xl" onClick={() => setEditing(null)}>×</button></div>
        <p className="text-sm text-gray-600">Edits are saved as a new version. The revised version must be explicitly approved.</p>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2 rounded border bg-gray-50 p-3 text-sm">
          <p><strong>Draft Type:</strong> {editing.draft_origin_type || "—"}</p><p><strong>Office File:</strong> {editing.office_file_id ? <button type="button" className="text-blue-600 underline" onClick={() => onOpenSource?.("file", editing.office_file_id!)}>{editing.office_file_number || "Open Office File"}</button> : "—"}</p>
          <p><strong>Registered DAK:</strong> {editing.source_receipt_id ? <button type="button" className="text-blue-600 underline" onClick={() => onOpenSource?.("dak", editing.source_receipt_id!)}>{editing.source_diary_number || "Open DAK"}</button> : "—"}</p><p><strong>Work Task:</strong> {editing.work_task_id ? <button type="button" className="text-blue-600 underline" onClick={() => onOpenSource?.("task", editing.work_task_id!)}>{editing.work_task_number || "Open Task"}</button> : "—"}</p>
          <p><strong>Reference No.:</strong> {editing.reference_number || "—"}</p>
          <div className="md:col-span-2"><strong>Pertains To:</strong> {editing.recipients?.length ? editing.recipients.map(person => person.recipient_name_snapshot + (person.designation_snapshot ? ` — ${person.designation_snapshot}` : "")).join("; ") : "—"}</div>
        </div>
        <div><label className="block text-sm font-medium mb-1" htmlFor="reviewTitle">Draft Title *</label><input id="reviewTitle" required maxLength={500} className="w-full border rounded px-3 py-2" value={editing.draft_title} onChange={event => setEditing(current => current ? { ...current, draft_title: event.target.value } : current)} /></div>
        <div><label className="block text-sm font-medium mb-1" htmlFor="reviewSubject">Subject</label><input id="reviewSubject" maxLength={500} className="w-full border rounded px-3 py-2" value={editing.subject} onChange={event => setEditing(current => current ? { ...current, subject: event.target.value } : current)} /></div>
        <div><label className="block text-sm font-medium mb-1" htmlFor="reviewContent">Draft Content *</label><textarea id="reviewContent" required rows={18} className="w-full border rounded px-3 py-3 font-serif leading-7" value={editing.draft_content} onChange={event => setEditing(current => current ? { ...current, draft_content: event.target.value } : current)} /></div>
        <div className="flex justify-end gap-2"><button type="button" className="dak-btn" onClick={() => setEditing(null)}>Cancel</button><button type="submit" className="dak-btn dak-btn-primary" disabled={savingRevision || !editing.draft_content.trim()}>{savingRevision ? "Saving…" : "Save Revised Version"}</button></div>
      </form>
    </div>}
  </div>;
}
