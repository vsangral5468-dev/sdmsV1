import React, { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { ToastFn } from "../types";
import {
  createRoute, decideApproval, getRouteSteps, listPending, listPosts,
  listRoutes, listSubmittableDrafts, submitDraft, getDraftReviewDetail, reviseDraftContent,
  type ApprovalRoute, type PendingApproval, type PostOption, type RouteStep, type SubmittableDraft,
} from "../services/approvalsApi";
import "./dak/DakRegister.css";

type Props = { toast: ToastFn };
type Tab = "queue" | "submit" | "routes";

function displayDate(value?: string | null): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

export function Approvals({ toast }: Props) {
  const [tab, setTab] = useState<Tab>("queue");
  const [error, setError] = useState("");

  const [pending, setPending] = useState<PendingApproval[]>([]);
  const [pendingNote, setPendingNote] = useState("");
  const [loadingPending, setLoadingPending] = useState(false);
  const [deciding, setDeciding] = useState<{ id: string; decision: string } | null>(null);
  const [remarks, setRemarks] = useState("");
  const [busyDecision, setBusyDecision] = useState(false);
  const [editingDraft, setEditingDraft] = useState<{ id: string; draft_title: string; subject: string; draft_content: string } | null>(null);
  const [savingRevision, setSavingRevision] = useState(false);

  const [drafts, setDrafts] = useState<SubmittableDraft[]>([]);
  const [loadingDrafts, setLoadingDrafts] = useState(false);
  const [selectedDraft, setSelectedDraft] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const [routes, setRoutes] = useState<ApprovalRoute[]>([]);
  const [loadingRoutes, setLoadingRoutes] = useState(false);
  const [posts, setPosts] = useState<PostOption[]>([]);
  const [routeName, setRouteName] = useState("");
  const [routeNature, setRouteNature] = useState("");
  const [routeSteps, setRouteSteps] = useState<{ approver_post_id: string; required_action: string; is_mandatory: boolean }[]>(
    [{ approver_post_id: "", required_action: "APPROVE", is_mandatory: true }]
  );
  const [savingRoute, setSavingRoute] = useState(false);
  const [expandedRoute, setExpandedRoute] = useState<string | null>(null);
  const [expandedSteps, setExpandedSteps] = useState<RouteStep[]>([]);

  const loadPending = useCallback(async () => {
    setLoadingPending(true);
    try {
      const result = await listPending();
      setPending(result.items ?? []);
      setPendingNote(result.note ?? "");
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not load pending approvals.", "error");
    } finally { setLoadingPending(false); }
  }, [toast]);

  const loadDrafts = useCallback(async () => {
    setLoadingDrafts(true);
    try {
      const result = await listSubmittableDrafts();
      setDrafts(result.items ?? []);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not load drafts.", "error");
    } finally { setLoadingDrafts(false); }
  }, [toast]);

  const loadRoutes = useCallback(async () => {
    setLoadingRoutes(true);
    try {
      const result = await listRoutes();
      setRoutes(result.items ?? []);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not load routes.", "error");
    } finally { setLoadingRoutes(false); }
  }, [toast]);

  const loadPosts = useCallback(async () => {
    try {
      const result = await listPosts();
      setPosts(result.items ?? []);
    } catch { setPosts([]); }
  }, []);

  useEffect(() => { void Promise.resolve().then(() => loadPending()); }, [loadPending]);
  useEffect(() => { void Promise.resolve().then(() => loadDrafts()); }, [loadDrafts]);
  useEffect(() => { void Promise.resolve().then(() => loadRoutes()); }, [loadRoutes]);
  useEffect(() => { void Promise.resolve().then(() => loadPosts()); }, [loadPosts]);

  const submittable = drafts.filter(d => d.draft_status === "DRAFT" || d.draft_status === "WORKING" || d.draft_status === "REJECTED");

  async function openDraftEditor(draftId: string) {
    try {
      const detail = await getDraftReviewDetail(draftId);
      setEditingDraft({
        id: detail.id,
        draft_title: detail.draft_title,
        subject: detail.subject || "",
        draft_content: detail.versions?.[0]?.content_text || "",
      });
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not open draft for editing.", "error");
    }
  }

  async function saveDraftRevision(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editingDraft) return;
    setSavingRevision(true);
    try {
      const result = await reviseDraftContent(editingDraft.id, editingDraft);
      toast(`Revision ${result.version_number} saved. Review the revised text and approve it explicitly.`, "success");
      setEditingDraft(null);
      await loadPending();
      await loadDrafts();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Draft revision could not be saved.", "error");
    } finally { setSavingRevision(false); }
  }

  async function confirmDecision() {
    if (!deciding) return;
    setBusyDecision(true);
    try {
      const result = await decideApproval(deciding.id, deciding.decision, remarks.trim() || null);
      toast(`Decision recorded. Draft is now ${result.draft_status}.`, "success");
      setDeciding(null); setRemarks("");
      await loadPending();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Decision could not be recorded.", "error");
    } finally { setBusyDecision(false); }
  }

  async function doSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedDraft) { setError("Select a draft to submit."); return; }
    setSubmitting(true); setError("");
    try {
      const result = await submitDraft(selectedDraft);
      toast(`Draft submitted via route "${result.route}" (${result.steps} step${result.steps === 1 ? "" : "s"}).`, "success");
      setSelectedDraft("");
      await loadDrafts();
      await loadPending();
    } catch (e) {
      const message = e instanceof Error ? e.message : "Draft could not be submitted.";
      setError(message); toast(message, "error");
    } finally { setSubmitting(false); }
  }

  async function doCreateRoute(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!routeName.trim()) { setError("Enter a route name."); return; }
    const validSteps = routeSteps.filter(s => s.approver_post_id);
    if (validSteps.length === 0) { setError("Add at least one step with an approver post."); return; }
    setSavingRoute(true); setError("");
    try {
      await createRoute({ route_name: routeName.trim(), draft_nature: routeNature.trim() || null, steps: validSteps });
      toast(`Route "${routeName.trim()}" created with ${validSteps.length} step${validSteps.length === 1 ? "" : "s"}.`, "success");
      setRouteName(""); setRouteNature("");
      setRouteSteps([{ approver_post_id: "", required_action: "APPROVE", is_mandatory: true }]);
      await loadRoutes();
    } catch (e) {
      const message = e instanceof Error ? e.message : "Route could not be created.";
      setError(message); toast(message, "error");
    } finally { setSavingRoute(false); }
  }

  async function toggleRoute(name: string) {
    if (expandedRoute === name) { setExpandedRoute(null); setExpandedSteps([]); return; }
    try {
      const result = await getRouteSteps(name);
      setExpandedRoute(name);
      setExpandedSteps(result.items ?? []);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not load route steps.", "error");
    }
  }

  function updateStep(index: number, patch: Partial<{ approver_post_id: string; required_action: string; is_mandatory: boolean }>) {
    setRouteSteps(current => current.map((s, i) => i === index ? { ...s, ...patch } : s));
  }

  return <div className="dak-page">
    <div className="dak-toolbar">
      <div>
        <strong>Draft Approvals</strong>
        <div className="dak-muted">Submit drafts, decide approval steps, manage routes</div>
      </div>
      <div className="dak-search">
        <button className={`dak-btn ${tab === "queue" ? "dak-btn-primary" : ""}`} onClick={() => { setTab("queue"); setError(""); }}>My queue</button>
        <button className={`dak-btn ${tab === "submit" ? "dak-btn-primary" : ""}`} onClick={() => { setTab("submit"); setError(""); }}>Submit a draft</button>
        <button className={`dak-btn ${tab === "routes" ? "dak-btn-primary" : ""}`} onClick={() => { setTab("routes"); setError(""); }}>Routes</button>
      </div>
    </div>

    {error && <div className="dak-notice dak-error" role="alert">{error}</div>}

    {tab === "queue" && <section className="dak-panel">
      <div className="dak-panel-head">
        <div><h2>Pending my approval</h2><p>{loadingPending ? "Loading…" : `${pending.length} awaiting decision`}</p></div>
        <button className="dak-btn" onClick={() => void loadPending()} disabled={loadingPending}>Refresh</button>
      </div>
      {pendingNote && <div className="dak-notice">{pendingNote}</div>}
      {loadingPending ? <div className="dak-empty">Loading…</div> :
        pending.length === 0 ? <div className="dak-empty">Nothing is waiting for your decision. Assign your user to a post, then submit a draft.</div> :
        <div className="dak-table-wrap"><table className="dak-table">
          <thead><tr><th>DRAFT</th><th>TITLE</th><th>STEP</th><th>POST</th><th>ASSIGNED</th><th>DECISION</th></tr></thead>
          <tbody>
            {pending.map(p => <tr key={p.id}>
              <td><strong>{p.draft_number}</strong><div className="dak-muted">{p.draft_nature}</div></td>
              <td>{p.draft_title}</td>
              <td>{p.approval_sequence}</td>
              <td>{p.approver_post_name || "—"}</td>
              <td>{displayDate(p.assigned_at)}</td>
              <td>
                {deciding?.id === p.id ? <span className="dak-muted">Choose below…</span> : <>
                  <button className="dak-link" onClick={() => { setDeciding({ id: p.id, decision: "APPROVED" }); setRemarks(""); }}>Approve</button>
                  {" · "}
                  <button className="dak-link" onClick={() => { setDeciding({ id: p.id, decision: "REJECTED" }); setRemarks(""); }}>Reject</button>
                  {" · "}
                  <button className="dak-link" onClick={() => void openDraftEditor(p.draft_id)}>Edit draft</button>
                </>}
              </td>
            </tr>)}
            {deciding && <tr>
              <td colSpan={6}>
                <div className="dak-form">
                  <div className="dak-field dak-field-full">
                    <label htmlFor="decisionRemarks">Remarks for {deciding.decision.toLowerCase()} {deciding.decision === "REJECTED" ? "*" : "(optional)"}</label>
                    <textarea id="decisionRemarks" rows={2} value={remarks} onChange={e => setRemarks(e.target.value)}
                      placeholder={deciding.decision === "REJECTED" ? "Explain what must change…" : "Optional approval note…"} />
                  </div>
                  <div className="dak-form-footer">
                    <button type="button" className="dak-btn" onClick={() => { setDeciding(null); setRemarks(""); }}>Cancel</button>
                    <button type="button" className="dak-btn dak-btn-primary" disabled={busyDecision || (deciding.decision === "REJECTED" && !remarks.trim())} onClick={() => void confirmDecision()}>
                      {busyDecision ? "Recording…" : `Confirm ${deciding.decision.toLowerCase()}`}
                    </button>
                  </div>
                </div>
              </td>
            </tr>}
          </tbody>
        </table></div>}
    </section>}

    {tab === "submit" && <section className="dak-panel">
      <div className="dak-panel-head">
        <div><h2>Submit a draft for approval</h2><p>DRAFT, WORKING or REJECTED drafts can be submitted. The matching route is applied automatically.</p></div>
        <button className="dak-btn" onClick={() => void loadDrafts()} disabled={loadingDrafts}>Refresh</button>
      </div>
      {loadingDrafts ? <div className="dak-empty">Loading drafts…</div> :
        submittable.length === 0 ? <div className="dak-empty">No drafts are in a submittable state (DRAFT, WORKING or REJECTED).</div> :
        <form className="dak-form" onSubmit={doSubmit}>
          <div className="dak-field dak-field-wide">
            <label htmlFor="draftToSubmit">Draft to submit *</label>
            <select id="draftToSubmit" required value={selectedDraft} onChange={e => setSelectedDraft(e.target.value)}>
              <option value="">— Select a draft —</option>
              {submittable.map(d => <option key={d.id} value={d.id}>{d.draft_number} — {d.draft_title} ({d.draft_status})</option>)}
            </select>
          </div>
          <div className="dak-form-footer">
            <button type="submit" className="dak-btn dak-btn-primary" disabled={submitting || !selectedDraft}>
              {submitting ? "Submitting…" : "Submit for approval"}
            </button>
          </div>
        </form>}
    </section>}

    {tab === "routes" && <>
      <section className="dak-panel">
        <div className="dak-panel-head">
          <div><h2>Create an approval route</h2><p>A route is an ordered list of posts that must approve a draft. It matches drafts by nature.</p></div>
          <button className="dak-btn" onClick={() => void loadRoutes()} disabled={loadingRoutes}>Refresh</button>
        </div>
        {posts.length === 0 && <div className="dak-notice">No posts exist yet. Create posts first (Organization) — a route needs approver posts.</div>}
        <form className="dak-form" onSubmit={doCreateRoute}>
          <div className="dak-field">
            <label htmlFor="routeName">Route name *</label>
            <input id="routeName" required maxLength={200} value={routeName} onChange={e => setRouteName(e.target.value)} placeholder="e.g. Standard Letter Approval" />
          </div>
          <div className="dak-field">
            <label htmlFor="routeNature">Matches draft nature</label>
            <input id="routeNature" maxLength={100} value={routeNature} onChange={e => setRouteNature(e.target.value)} placeholder="e.g. Letter (blank = any)" />
          </div>
          {routeSteps.map((step, i) => (
            <div className="dak-field dak-field-wide" key={i}>
              <label htmlFor={`stepPost${i}`}>Step {i + 1} — approver post *</label>
              <select id={`stepPost${i}`} value={step.approver_post_id} onChange={e => updateStep(i, { approver_post_id: e.target.value })}>
                <option value="">— Select post —</option>
                {posts.map(p => <option key={p.id} value={p.id}>{p.post_name} ({p.post_code})</option>)}
              </select>
              <small>
                <button type="button" className="dak-link" onClick={() => setRouteSteps(current => current.filter((_, x) => x !== i))} disabled={routeSteps.length === 1}>remove step</button>
              </small>
            </div>
          ))}
          <div className="dak-form-footer">
            <button type="button" className="dak-btn" onClick={() => setRouteSteps(current => [...current, { approver_post_id: "", required_action: "APPROVE", is_mandatory: true }])}>+ Add step</button>
            <button type="submit" className="dak-btn dak-btn-primary" disabled={savingRoute || posts.length === 0}>
              {savingRoute ? "Creating…" : "Create route"}
            </button>
          </div>
        </form>
      </section>

      <section className="dak-panel">
        <div className="dak-panel-head">
          <div><h2>Existing routes ({routes.length})</h2><p>Click a route to see its steps.</p></div>
        </div>
        {loadingRoutes ? <div className="dak-empty">Loading…</div> :
          routes.length === 0 ? <div className="dak-empty">No approval routes configured. Create one above.</div> :
          <div className="dak-table-wrap"><table className="dak-table">
            <thead><tr><th>ROUTE</th><th>MATCHES NATURE</th><th>STEPS</th><th>DETAIL</th></tr></thead>
            <tbody>
              {routes.map(r => (
                <React.Fragment key={r.route_name}>
                  <tr>
                    <td><strong>{r.route_name}</strong></td>
                    <td>{r.draft_nature || "Any"}</td>
                    <td>{r.step_count}</td>
                    <td><button className="dak-link" onClick={() => void toggleRoute(r.route_name)}>{expandedRoute === r.route_name ? "Hide steps" : "Show steps"}</button></td>
                  </tr>
                  {expandedRoute === r.route_name && (
                    <tr>
                      <td colSpan={4}>
                        {expandedSteps.length === 0 ? <span className="dak-muted">No steps.</span> : (
                          <ol style={{ margin: 0, paddingLeft: "1.2rem" }}>
                            {expandedSteps.map(s => (
                              <li key={s.step_number}>
                                {s.approver_post_name || s.approver_post_id} — {s.required_action}{s.is_mandatory ? " (mandatory)" : " (optional)"}
                              </li>
                            ))}
                          </ol>
                        )}
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              ))}
            </tbody>
          </table></div>}
      </section>
    </>}
    {editingDraft && <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
      <form onSubmit={saveDraftRevision} className="bg-white rounded-lg shadow-xl w-full max-w-4xl max-h-[90vh] overflow-y-auto p-6 space-y-4">
        <div className="flex items-center justify-between"><h2 className="text-xl font-semibold">Revise outgoing draft</h2><button type="button" className="text-2xl" onClick={() => setEditingDraft(null)}>×</button></div>
        <p className="text-sm text-gray-600">Saving creates a new version. The revised version must still be explicitly approved.</p>
        <div><label className="block text-sm font-medium mb-1" htmlFor="reviewDraftTitle">Draft Title *</label><input id="reviewDraftTitle" required maxLength={500} className="w-full border rounded px-3 py-2" value={editingDraft.draft_title} onChange={e => setEditingDraft(current => current ? { ...current, draft_title: e.target.value } : current)} /></div>
        <div><label className="block text-sm font-medium mb-1" htmlFor="reviewDraftSubject">Subject</label><input id="reviewDraftSubject" maxLength={500} className="w-full border rounded px-3 py-2" value={editingDraft.subject} onChange={e => setEditingDraft(current => current ? { ...current, subject: e.target.value } : current)} /></div>
        <div><label className="block text-sm font-medium mb-1" htmlFor="reviewDraftContent">Draft Content *</label><textarea id="reviewDraftContent" required rows={16} className="w-full border rounded px-3 py-3 font-serif leading-7" value={editingDraft.draft_content} onChange={e => setEditingDraft(current => current ? { ...current, draft_content: e.target.value } : current)} /></div>
        <div className="flex justify-end gap-2"><button type="button" className="dak-btn" onClick={() => setEditingDraft(null)}>Cancel</button><button type="submit" className="dak-btn dak-btn-primary" disabled={savingRevision || !editingDraft.draft_content.trim()}>{savingRevision ? "Saving…" : "Save new version"}</button></div>
      </form>
    </div>}
  </div>;
}