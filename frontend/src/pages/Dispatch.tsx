import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { ToastFn } from "../types";
import {
  createDispatch, getDispatchLookups, listDispatches, updateDispatchRegister, deleteDispatchRegisterEntry,
     type ApprovedDraft, type DispatchLookups, type DispatchRow, type DispatchRegisterUpdate,
} from "../services/dispatchApi";
import "./dak/DakRegister.css";

type Props = { toast: ToastFn };

type RecipientForm = {
  recipient_name_snapshot: string;
  recipient_address_snapshot: string;
  delivery_mode: string;
  tracking_number: string;
};

const emptyRecipient = (): RecipientForm => ({
  recipient_name_snapshot: "",
  recipient_address_snapshot: "",
  delivery_mode: "",
  tracking_number: "",
});

function displayDate(value?: string | null): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

export function Dispatch({ toast }: Props) {
  const [lookups, setLookups] = useState<DispatchLookups>({ approved_drafts: [], dispatch_modes: [], assets: [], users: [] });
  const [rows, setRows] = useState<DispatchRow[]>([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [formOpen, setFormOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<DispatchRow | null>(null);
  const [editForm, setEditForm] = useState<DispatchRegisterUpdate>({});
  const [savingEdit, setSavingEdit] = useState(false);

  const [selectedDraftId, setSelectedDraftId] = useState("");
  const [selectedAssetId, setSelectedAssetId] = useState("");
  const [selectedMode, setSelectedMode] = useState("");
  const [deliveryReference, setDeliveryReference] = useState("");
  const [recipients, setRecipients] = useState<RecipientForm[]>([emptyRecipient()]);

  const loadLookups = useCallback(async () => {
    try {
      const result = await getDispatchLookups();
      setLookups(result);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not load dispatch lookups.", "error");
    }
  }, [toast]);

  const loadRows = useCallback(async (q = query) => {
    setLoading(true); setError("");
    try {
      const result = await listDispatches(q);
      setRows(result.items ?? []);
    } catch (e) {
      const message = e instanceof Error ? e.message : "Could not load dispatches.";
      setError(message); setRows([]); toast(message, "error");
    } finally { setLoading(false); }
  }, [query, toast]);

  useEffect(() => { void Promise.resolve().then(() => loadLookups()); }, [loadLookups]);
  useEffect(() => { void Promise.resolve().then(() => loadRows(query)); }, [loadRows, query]);

  const selectedDraft: ApprovedDraft | undefined = lookups.approved_drafts.find(d => d.id === selectedDraftId);

  function updateRecipient(index: number, patch: Partial<RecipientForm>) {
    setRecipients(current => current.map((r, i) => i === index ? { ...r, ...patch } : r));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedDraftId) { setError("Select an approved draft to dispatch."); return; }
    if (!selectedDraft?.current_version_id) { setError("The selected draft has no approved version."); return; }
    if (!selectedAssetId) { setError("Select the signed/scanned issued asset (upload it in Documents first)."); return; }
    if (!selectedMode) { setError("Select a dispatch mode."); return; }

    const validRecipients = recipients
      .filter(r => r.recipient_name_snapshot.trim() && r.delivery_mode.trim())
      .map(r => ({
        recipient_name_snapshot: r.recipient_name_snapshot.trim(),
        recipient_address_snapshot: r.recipient_address_snapshot.trim() || null,
        delivery_mode: r.delivery_mode.trim(),
        tracking_number: r.tracking_number.trim() || null,
      }));

    setBusy(true); setError("");
    try {
      const created = await createDispatch({
        draft_id: selectedDraftId,
        draft_version_id: selectedDraft.current_version_id,
        issued_asset_id: selectedAssetId,
        dispatch_mode: selectedMode,
        delivery_reference: deliveryReference.trim() || null,
        recipients: validRecipients,
      });
      toast(`Dispatched: ${created.dispatch_number}`, "success");
      setFormOpen(false);
      setSelectedDraftId(""); setSelectedAssetId(""); setSelectedMode("");
      setDeliveryReference(""); setRecipients([emptyRecipient()]);
      await loadRows(query);
    } catch (e) {
      const message = e instanceof Error ? e.message : "Dispatch failed.";
      setError(message); toast(message, "error");
    } finally { setBusy(false); }
  }


  function beginEdit(row: DispatchRow) {
    setEditing(row);
    setEditForm({
      communication_number: row.communication_number ?? "",
      communication_date: row.communication_date_is_manual ? (row.communication_date?.slice(0, 10) ?? "") : "",
      received_mode: row.received_mode ?? "",
      received_date: row.received_date?.slice(0, 10) ?? "",
      assigned_to_user_id: row.assigned_to_user_id ?? "",
      disposed_by_user_id: row.disposed_by_user_id ?? "",
      disposed_date: row.disposed_date?.slice(0, 10) ?? "",
      reference_no: row.delivery_reference ?? "",
      previous_reference_no: row.previous_reference_no ?? "",
      remarks: row.remarks ?? "",
    });
  }

  async function saveRegisterEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editing) return;
    setSavingEdit(true);
    try {
      await updateDispatchRegister(editing.id, editForm);
      toast("Dispatch register updated.", "success");
      setEditing(null);
      await loadRows(query);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not update register entry.", "error");
    } finally { setSavingEdit(false); }
  }

  async function removeRegisterEntry(row: DispatchRow) {
    if (!window.confirm(`Delete register entry ${row.dispatch_number}? This will hide it from the register while retaining its audit history.`)) return;
    try {
      await deleteDispatchRegisterEntry(row.id);
      toast("Register entry deleted.", "success");
      await loadRows(query);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not delete register entry.", "error");
    }
  }

  const ready = lookups.approved_drafts.length > 0 && lookups.dispatch_modes.length > 0 && lookups.assets.length > 0;

  return <div className="dak-page">
    <div className="dak-toolbar">
      <div>
        <strong>Dispatch</strong>
        <div className="dak-muted">Issue approved drafts with their signed document</div>
      </div>
      <div className="dak-search">
        <input aria-label="Search dispatches" value={query} placeholder="Search dispatch or draft number"
          onChange={e => setQuery(e.target.value)}
          onKeyDown={e => { if (e.key === "Enter") void loadRows(query); }} />
        <button className="dak-btn" onClick={() => void loadRows(query)} disabled={loading}>Search</button>
      </div>
      <button className="dak-btn dak-btn-primary" onClick={() => { setFormOpen(v => !v); setError(""); }} disabled={!ready}>
        {formOpen ? "Close form" : "+ New Dispatch"}
      </button>
    </div>

    {error && <div className="dak-notice dak-error" role="alert">{error}</div>}
    {!ready && <div className="dak-notice">
      Dispatch needs: {lookups.approved_drafts.length === 0 && "an APPROVED draft; "}
      {lookups.dispatch_modes.length === 0 && "dispatch modes (Master Data); "}
      {lookups.assets.length === 0 && "an uploaded asset (Documents)."}
    </div>}

    {formOpen && <section className="dak-panel">
      <div className="dak-panel-head">
        <div><h2>Create a dispatch</h2><p>Only APPROVED drafts can be dispatched. The signed/scanned final document must be selected as the issued asset.</p></div>
      </div>
      <form className="dak-form" onSubmit={submit}>
        <div className="dak-field dak-field-wide">
          <label htmlFor="dispDraft">Approved draft *</label>
          <select id="dispDraft" required value={selectedDraftId} onChange={e => setSelectedDraftId(e.target.value)}>
            <option value="">— Select approved draft —</option>
            {lookups.approved_drafts.map(d => <option key={d.id} value={d.id}>{d.draft_number} — {d.draft_title}</option>)}
          </select>
        </div>
        <div className="dak-field dak-field-wide">
          <label htmlFor="dispAsset">Issued asset (signed/scanned document) *</label>
          <select id="dispAsset" required value={selectedAssetId} onChange={e => setSelectedAssetId(e.target.value)}>
            <option value="">— Select the final signed document —</option>
            {lookups.assets.map(a => <option key={a.id} value={a.id}>{a.title}</option>)}
          </select>
          <small>Upload the signed scan in Documents first, then select it here.</small>
        </div>
        <div className="dak-field">
          <label htmlFor="dispMode">Dispatch mode *</label>
          <select id="dispMode" required value={selectedMode} onChange={e => setSelectedMode(e.target.value)}>
            <option value="">— Select mode —</option>
            {lookups.dispatch_modes.map(m => <option key={m.id} value={m.mode_name}>{m.mode_name}</option>)}
          </select>
        </div>
        <div className="dak-field">
          <label htmlFor="dispRef">Delivery reference</label>
          <input id="dispRef" maxLength={150} value={deliveryReference} onChange={e => setDeliveryReference(e.target.value)} placeholder="e.g. courier consignment / posting reference" />
        </div>

        <div className="dak-field dak-field-full">
          <label>Recipients</label>
          {recipients.map((r, i) => (
            <div key={i} style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr 1fr auto", gap: "0.5rem", marginBottom: "0.5rem" }}>
              <input placeholder="Recipient name *" value={r.recipient_name_snapshot} onChange={e => updateRecipient(i, { recipient_name_snapshot: e.target.value })} />
              <input placeholder="Address" value={r.recipient_address_snapshot} onChange={e => updateRecipient(i, { recipient_address_snapshot: e.target.value })} />
              <input placeholder="Delivery mode *" value={r.delivery_mode} onChange={e => updateRecipient(i, { delivery_mode: e.target.value })} />
              <input placeholder="Tracking no." value={r.tracking_number} onChange={e => updateRecipient(i, { tracking_number: e.target.value })} />
              <button type="button" className="dak-btn" onClick={() => setRecipients(c => c.filter((_, x) => x !== i))} disabled={recipients.length === 1}>×</button>
            </div>
          ))}
          <button type="button" className="dak-btn" onClick={() => setRecipients(c => [...c, emptyRecipient()])}>+ Add recipient</button>
        </div>

        <div className="dak-form-footer">
          <button type="button" className="dak-btn" onClick={() => setFormOpen(false)}>Cancel</button>
          <button type="submit" className="dak-btn dak-btn-primary" disabled={busy}>
            {busy ? "Dispatching…" : "Dispatch"}
          </button>
        </div>
      </form>
    </section>}

    <section className="dak-panel">
      <div className="dak-panel-head">
        <div><h2>Dispatch register</h2><p>{loading ? "Loading…" : `${rows.length} dispatches`}</p></div>
        <button className="dak-btn" onClick={() => void loadRows(query)} disabled={loading}>Refresh</button>
      </div>
      {editing && <section className="dak-panel">
        <div className="dak-panel-head"><div><h2>Edit register entry</h2><p>{editing.dispatch_number} · {editing.draft_title ?? ""}</p></div>
          <button className="dak-btn" type="button" onClick={() => setEditing(null)}>Close</button></div>
        <form className="dak-form" onSubmit={saveRegisterEdit}>
          <div className="dak-field"><label>Letter / Communication No.</label><input value={editForm.communication_number ?? ""} onChange={e => setEditForm(v => ({...v, communication_number:e.target.value}))} /></div>
          <div className="dak-field"><label>Communication Date *</label><input type="date" value={editForm.communication_date ?? ""} onChange={e => setEditForm(v => ({...v, communication_date:e.target.value}))} /><small className="dak-muted">Enter the official date manually. Required before physical dispatch.</small></div>
          <div className="dak-field"><label>Received Mode</label><input value={editForm.received_mode ?? ""} onChange={e => setEditForm(v => ({...v, received_mode:e.target.value}))} /></div>
          <div className="dak-field"><label>Received Date</label><input type="date" value={editForm.received_date ?? ""} onChange={e => setEditForm(v => ({...v, received_date:e.target.value}))} /></div>
          <div className="dak-field"><label>Assigned To</label><select value={editForm.assigned_to_user_id ?? ""} onChange={e => setEditForm(v => ({...v, assigned_to_user_id:e.target.value || null}))}><option value="">— Not assigned —</option>{lookups.users.map(u => <option key={u.id} value={u.id}>{u.display_name}</option>)}</select></div>
          <div className="dak-field"><label>Disposed By</label><select value={editForm.disposed_by_user_id ?? ""} onChange={e => setEditForm(v => ({...v, disposed_by_user_id:e.target.value || null}))}><option value="">— Select user —</option>{lookups.users.map(u => <option key={u.id} value={u.id}>{u.display_name}</option>)}</select></div>
          <div className="dak-field"><label>Disposed Date</label><input type="date" value={editForm.disposed_date ?? ""} onChange={e => setEditForm(v => ({...v, disposed_date:e.target.value}))} /></div>
          <div className="dak-field"><label>Reference No.</label><input value={editForm.reference_no ?? ""} onChange={e => setEditForm(v => ({...v, reference_no:e.target.value}))} /></div>
          <div className="dak-field"><label>Previous Reference No.</label><input value={editForm.previous_reference_no ?? ""} onChange={e => setEditForm(v => ({...v, previous_reference_no:e.target.value}))} /></div>
          <div className="dak-field dak-field-full"><label>Remarks</label><textarea rows={3} value={editForm.remarks ?? ""} onChange={e => setEditForm(v => ({...v, remarks:e.target.value}))} placeholder="Add or update remarks for this correspondence" /></div>
          <div className="dak-form-footer"><button className="dak-btn" type="button" onClick={() => setEditing(null)}>Cancel</button>
            <button className="dak-btn dak-btn-primary" type="submit" disabled={savingEdit}>{savingEdit ? "Saving…" : "Save Changes"}</button></div>
        </form>
      </section>}
      {loading ? <div className="dak-empty">Loading dispatch register…</div> :
        rows.length === 0 ? <div className="dak-empty">No correspondence has been dispatched yet.</div> :
        <div className="dak-table-wrap"><table className="dak-table">
          <thead><tr><th>S.No.</th><th>Letter / Communication No.</th><th>Communication Date</th><th>Received Mode</th><th>Received Date</th><th>Subject</th><th>Assigned To</th><th>Disposed By</th><th>File Name</th><th>Disposed Date</th><th>Remarks</th><th>Reference No.</th><th>Previous Reference No.</th><th>Actions</th></tr></thead>
          <tbody>{rows.map((r, index) => <tr key={r.id}>
            <td>{index + 1}</td>
            <td><strong>{r.communication_type_name ? `${r.communication_type_name} No. ` : ""}{r.communication_number || r.dispatch_number}</strong></td>
            <td>{r.communication_date && r.communication_date_is_manual ? displayDate(r.communication_date) : <span className="text-amber-700 text-xs">Enter manually</span>}</td>
            <td>{r.received_mode || ""}</td>
            <td>{r.received_date ? displayDate(r.received_date) : (r.diary_received_date ? displayDate(r.diary_received_date) : "")}</td>
            <td>{r.subject || r.draft_title || ""}</td>
            <td>{r.assigned_to_name || ""}</td>
            <td>{r.disposed_by_name || ""}</td>
            <td>{r.file_number ? `${r.file_number} — ${r.file_title || ""}` : (r.file_name_snapshot || "")}</td>
            <td>{r.disposed_date ? displayDate(r.disposed_date) : ""}</td>
            <td>{r.remarks || ""}</td>
            <td>{r.delivery_reference || ""}</td>
            <td>{r.previous_reference_no || ""}</td>
            <td><div style={{display:"flex",gap:"0.4rem"}}>
              <button className="dak-btn" type="button" onClick={() => beginEdit(r)}>Edit</button>
              <button className="dak-btn" type="button" onClick={() => beginEdit(r)}>Add / Edit Remarks</button>
              <button className="dak-btn" type="button" disabled={Boolean(r.dispatch_id)} title={r.dispatch_id ? "Already dispatched; retained for audit." : "Delete register entry"} onClick={() => void removeRegisterEntry(r)}>Delete</button>
            </div></td>
          </tr>)}</tbody>
        </table></div>}
    </section>
  </div>;
}