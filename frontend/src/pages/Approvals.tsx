import { useCallback, useEffect, useState } from "react";
import type { ToastFn } from "../types";
import { decideApproval, listPending, type PendingApproval } from "../services/approvalsApi";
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
  const [error, setError] = useState("");
  const [deciding, setDeciding] = useState<{ id: string; decision: "APPROVED" | "RETURNED" | "REJECTED" } | null>(null);
  const [remarks, setRemarks] = useState("");
  const [busy, setBusy] = useState(false);

  const loadPending = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const result = await listPending();
      setPending(result.items ?? []);
    } catch (e) {
      const message = e instanceof Error ? e.message : "Could not load Admin approval queue.";
      setError(message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(() => loadPending());
  }, [loadPending]);

  async function confirmDecision() {
    if (!deciding) return;
    if (deciding.decision !== "APPROVED" && !remarks.trim()) {
      setError("A reason is required when returning or rejecting a draft.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await decideApproval(deciding.id, deciding.decision, remarks.trim() || null);
      toast(`Decision recorded. Draft is now ${result.draft_status}.`, "success");
      setDeciding(null);
      setRemarks("");
      await loadPending();
    } catch (e) {
      const message = e instanceof Error ? e.message : "Decision could not be recorded.";
      setError(message);
      toast(message, "error");
    } finally {
      setBusy(false);
    }
  }

  function startDecision(id: string, decision: "APPROVED" | "RETURNED" | "REJECTED") {
    setDeciding({ id, decision });
    setRemarks("");
    setError("");
  }

  return <div className="dak-page">
    <div className="dak-toolbar">
      <div>
        <strong>Admin Draft Approval</strong>
        <div className="dak-muted">Single-stage Admin review — approve, return for revision or reject.</div>
      </div>
      <button className="dak-btn" type="button" onClick={() => void loadPending()} disabled={loading}>
        {loading ? "Refreshing…" : "Refresh"}
      </button>
    </div>

    {error && <div className="dak-notice dak-error" role="alert">{error}</div>}

    <section className="dak-panel">
      <div className="dak-panel-head">
        <div>
          <h2>Pending Admin Approval</h2>
          <p>{loading ? "Loading…" : `${pending.length} draft(s) awaiting decision`}</p>
        </div>
      </div>
      {loading ? <div className="dak-empty">Loading Admin approval queue…</div> :
        pending.length === 0 ? <div className="dak-empty">Nothing is awaiting Admin approval right now.</div> :
        <div className="dak-table-wrap">
          <table className="dak-table">
            <thead><tr><th>Draft Number</th><th>Title</th><th>Draft Nature</th><th>Submitted</th><th>Decision</th></tr></thead>
            <tbody>
              {pending.map(item => <tr key={item.id}>
                <td><strong>{item.draft_number}</strong></td>
                <td>{item.draft_title}</td>
                <td>{item.draft_nature}</td>
                <td>{displayDate(item.assigned_at)}</td>
                <td>
                  {deciding?.id === item.id ? <span className="dak-muted">Decision pending below</span> : <div className="flex flex-wrap gap-2">
                    <button type="button" className="dak-link" onClick={() => startDecision(item.id, "APPROVED")}>Approve</button>
                    <button type="button" className="dak-link" onClick={() => startDecision(item.id, "RETURNED")}>Return for Revision</button>
                    <button type="button" className="dak-link" onClick={() => startDecision(item.id, "REJECTED")}>Reject</button>
                  </div>}
                </td>
              </tr>)}
              {deciding && <tr>
                <td colSpan={5}>
                  <div className="dak-form">
                    <div className="dak-field dak-field-full">
                      <label htmlFor="adminDecisionRemarks">
                        {deciding.decision === "APPROVED" ? "Approval remarks (optional)" :
                          deciding.decision === "RETURNED" ? "Revision instructions (required)" : "Rejection reason (required)"}
                      </label>
                      <textarea id="adminDecisionRemarks" rows={3} value={remarks}
                        onChange={e => setRemarks(e.target.value)}
                        placeholder={deciding.decision === "RETURNED" ? "Explain what must be corrected…" :
                          deciding.decision === "REJECTED" ? "Explain why this draft is rejected…" : "Optional approval remarks…"} />
                    </div>
                    <div className="dak-form-footer">
                      <button type="button" className="dak-btn" disabled={busy}
                        onClick={() => { setDeciding(null); setRemarks(""); }}>Cancel</button>
                      <button type="button" className="dak-btn dak-btn-primary"
                        disabled={busy || (deciding.decision !== "APPROVED" && !remarks.trim())}
                        onClick={() => void confirmDecision()}>
                        {busy ? "Recording…" : `Confirm ${deciding.decision.toLowerCase()}`}
                      </button>
                    </div>
                  </div>
                </td>
              </tr>}
            </tbody>
          </table>
        </div>}
    </section>
  </div>;
}
