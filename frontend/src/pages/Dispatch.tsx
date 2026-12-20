import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { ToastFn } from "../types";
import {
  createDispatch, getDispatchLookups, listDispatches,
     type ApprovedDraft, type DispatchLookups, type DispatchRow,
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
  const [lookups, setLookups] = useState<DispatchLookups>({ approved_drafts: [], dispatch_modes: [], assets: [] });
  const [rows, setRows] = useState<DispatchRow[]>([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [formOpen, setFormOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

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
            {lookups.assets.map(a => <option key={a.id} value={a.id}>{a.registry_number} — {a.title}</option>)}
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
      {loading ? <div className="dak-empty">Loading dispatches…</div> :
        rows.length === 0 ? <div className="dak-empty">No dispatches yet. Approve a draft, upload the signed document, then dispatch it.</div> :
        <div className="dak-table-wrap"><table className="dak-table">
          <thead><tr><th>DISPATCH NO.</th><th>DRAFT</th><th>MODE</th><th>DISPATCHED</th><th>RECIPIENTS</th><th>STATUS</th></tr></thead>
          <tbody>{rows.map(r => <tr key={r.id}>
            <td><strong>{r.dispatch_number}</strong><div className="dak-muted">{r.delivery_reference ?? ""}</div></td>
            <td><strong>{r.draft_number || "—"}</strong><div className="dak-muted">{r.draft_title ?? ""}</div></td>
            <td>{r.dispatch_mode}</td>
            <td>{displayDate(r.dispatched_at)}</td>
            <td>{r.recipient_count}</td>
            <td><span className="dak-status">{r.dispatch_status}</span></td>
          </tr>)}</tbody>
        </table></div>}
    </section>
  </div>;
}