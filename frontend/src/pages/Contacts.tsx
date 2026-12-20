import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { ToastFn } from "../types";
import {
  createContact, deactivateContact, listContactTypes, listContacts,
  listOrganizations, listRanks,
  type Contact, type ContactType, type CreateContact,
} from "../services/contactsApi";
import "./dak/DakRegister.css";
import { listReceiptMaster } from "../services/dak/receiptsApi";

type Props = { toast: ToastFn };
type ContactWithDirectory = Contact & { rank_name?: string | null; organization_name?: string | null };
type OrgOption = { id: string; name: string; code?: string };
type RankOption = { id: string; name: string; code?: string };
type UnitOption = { id: string; name: string; code?: string };

const emptyForm = (): CreateContact => ({
  contact_name: "",
  contact_rank: "",
  contact_type: "",
  organization: "",
  designation: "",
  organization_id: "",
  rank_id: "",
  address: "",
  phone: "",
  email: "",
  identity_scope: "EXTERNAL",
  organization_unit_id: "",
});

export function Contacts({ toast }: Props) {
  const [rows, setRows] = useState<Contact[]>([]);
  const [contactTypes, setContactTypes] = useState<ContactType[]>([]);
  const [organizations, setOrganizations] = useState<OrgOption[]>([]);
  const [ranks, setRanks] = useState<RankOption[]>([]);
  const [units, setUnits] = useState<UnitOption[]>([]);
  const [scopeFilter, setScopeFilter] = useState<"ALL" | "INTERNAL" | "EXTERNAL">("ALL");
  const [query, setQuery] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<CreateContact>(emptyForm);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Contact | null>(null);

    const loadLookups = useCallback(async () => {
    try {
      // Use the proper API functions that include the correct Base URL and Token
      const [types, orgs, rks, unitResult] = await Promise.all([
        listContactTypes(),
        listOrganizations(),
        listRanks(),
        listReceiptMaster("organization-units"),
      ]);
      setContactTypes(types.items ?? []);
      setOrganizations(orgs.items ?? []);
      setRanks(rks.items ?? []);
      setUnits((unitResult.items ?? []) as UnitOption[]);
    } catch (e) {
      console.error("Failed to load contact lookups:", e);
      toast(e instanceof Error ? e.message : "Failed to load dropdown data. Check browser console (F12).", "error");
    }
  }, [toast]);
  const loadRows = useCallback(async (q = query, type = typeFilter, scope = scopeFilter) => {
    setLoading(true); setError("");
    try {
      const result = await listContacts({ q, contact_type: type || undefined, identity_scope: scope === "ALL" ? undefined : scope });
      setRows(result.items ?? []);
    } catch (e) {
      const message = e instanceof Error ? e.message : "Could not load contacts.";
      setError(message); setRows([]); toast(message, "error");
    } finally { setLoading(false); }
  }, [query, typeFilter, scopeFilter, toast]);

  useEffect(() => { void Promise.resolve().then(() => loadLookups()); }, [loadLookups]);
  useEffect(() => { void Promise.resolve().then(() => loadRows(query, typeFilter, scopeFilter)); }, [loadRows, query, typeFilter, scopeFilter]);

  const update = <K extends keyof CreateContact>(key: K, value: CreateContact[K]) =>
    setForm(current => ({ ...current, [key]: value }));

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form.contact_name.trim()) { setError("Enter a contact name."); return; }
    if (!form.contact_type) { setError("Select a contact type."); return; }
    setBusy(true); setError("");
    try {
      const payload: CreateContact = { ...form };
      for (const key of Object.keys(payload) as (keyof CreateContact)[]) {
        if ((payload[key] as string | null) === "") (payload as Record<string, unknown>)[key] = null;
      }
      const created = await createContact(payload);
      toast(`Contact added: ${created.contact_name}`, "success");
      setForm(emptyForm()); setFormOpen(false);
      await loadRows(query, typeFilter);
    } catch (e) {
      const message = e instanceof Error ? e.message : "Contact could not be saved.";
      setError(message); toast(message, "error");
    } finally { setBusy(false); }
  }

  async function doDeactivate(id: string) {
    if (!confirm("Deactivate this contact?")) return;
    try {
      await deactivateContact(id);
      toast("Contact deactivated.", "success");
      setSelected(null);
      await loadRows(query, typeFilter);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not deactivate.", "error");
    }
  }

  return <div className="dak-page">
    <div className="dak-toolbar">
      <div>
        <strong>Contacts</strong>
        <div className="dak-muted">Unified contact list for senders, recipients, and pertains-to</div>
      </div>
      <div className="dak-search">
        <input aria-label="Search contacts" value={query} placeholder="Search name, organization"
          onChange={e => setQuery(e.target.value)}
          onKeyDown={e => { if (e.key === "Enter") void loadRows(query, typeFilter); }} />
        <select value={scopeFilter} onChange={e => setScopeFilter(e.target.value as "ALL" | "INTERNAL" | "EXTERNAL")} aria-label="Filter internal or external">
          <option value="ALL">Internal + External</option><option value="INTERNAL">Internal</option><option value="EXTERNAL">External</option>
        </select>
        <select value={typeFilter} onChange={e => setTypeFilter(e.target.value)} aria-label="Filter by type">
          <option value="">All types</option>
          {contactTypes.map(t => <option key={t.id} value={t.name}>{t.name}</option>)}
        </select>
        <button className="dak-btn" onClick={() => void loadRows(query, typeFilter)} disabled={loading}>Search</button>
      </div>
      <button className="dak-btn dak-btn-primary" onClick={() => { setFormOpen(v => !v); setError(""); }}>
        {formOpen ? "Close form" : "+ New Contact"}
      </button>
    </div>

    {error && <div className="dak-notice dak-error" role="alert">{error}</div>}

    {formOpen && <section className="dak-panel">
      <div className="dak-panel-head"><div><h2>New Contact / Identity</h2><p>Use the same identity for Sender and Pertains To. Outside organizations remain unchanged.</p></div></div>
      <form className="dak-form" onSubmit={submit}>
        <div className="dak-field dak-field-wide"><label htmlFor="name">Contact name *</label>
          <input id="name" required maxLength={250} value={form.contact_name} onChange={e => update("contact_name", e.target.value)} placeholder="e.g. Rajesh Kumar" />
        </div>
        <div className="dak-field"><label htmlFor="scope">Identity scope *</label>
          <select id="scope" value={form.identity_scope ?? "EXTERNAL"} onChange={e => { update("identity_scope", e.target.value as "INTERNAL" | "EXTERNAL"); update("organization_id", null); update("organization_unit_id", null); update("organization", null); }}>
            <option value="EXTERNAL">External organization / contact</option><option value="INTERNAL">Internal officer / staff</option>
          </select>
        </div>
        <div className="dak-field"><label htmlFor="type">Contact type *</label>
          <select id="type" required value={form.contact_type} onChange={e => update("contact_type", e.target.value)}>
            <option value="">— Select type —</option>
            {contactTypes.map(t => <option key={t.id} value={t.name}>{t.name}</option>)}
          </select>
        </div>

        {form.identity_scope === "INTERNAL" ? <div className="dak-field"><label htmlFor="internalUnit">Internal department / office *</label>
          <select id="internalUnit" required value={form.organization_unit_id ?? ""} onChange={e => { const unit = units.find(u => u.id === e.target.value); update("organization_unit_id", e.target.value || null); update("organization", unit?.name || null); }}>
            <option value="">— Select department / office —</option>{units.map(u => <option key={u.id} value={u.id}>{u.code ? `${u.code} — ` : ""}{u.name}</option>)}
          </select><small>Internal officers are linked to the existing Organization Units master.</small>
        </div> : <div className="dak-field"><label htmlFor="org">Organization *</label>
          <select id="org" required value={form.organization_id ?? ""}
            onChange={e => {
              update("organization_id", e.target.value || null);
              const org = organizations.find(o => o.id === e.target.value);
              update("organization", org?.name || null);
            }}>
            <option value="">— Select organization —</option>
            {organizations.map(o => <option key={o.id} value={o.id}>{o.code ? `${o.code} — ${o.name}` : o.name}</option>)}
          </select>
          <small>Add new ones under Master Data → Organizations.</small>
        </div>}

        <div className="dak-field"><label htmlFor="rank">Rank / Designation *</label>
          <select id="rank" required value={form.rank_id ?? ""}
            onChange={e => {
              update("rank_id", e.target.value || null);
              const rank = ranks.find(r => r.id === e.target.value);
              update("contact_rank", rank?.name || null);
              update("designation", rank?.name || null);
            }}>
            <option value="">— Select rank —</option>
            {ranks.map(r => <option key={r.id} value={r.id}>{r.code ? `${r.code} — ${r.name}` : r.name}</option>)}
          </select>
          <small>Add new ones under Master Data → Ranks.</small>
        </div>

        <div className="dak-field"><label htmlFor="phone">Phone</label>
          <input id="phone" maxLength={50} value={form.phone ?? ""} onChange={e => update("phone", e.target.value || null)} />
        </div>
        <div className="dak-field"><label htmlFor="email">Email</label>
          <input id="email" type="email" maxLength={200} value={form.email ?? ""} onChange={e => update("email", e.target.value || null)} />
        </div>
        <div className="dak-field dak-field-full"><label htmlFor="addr">Address</label>
          <textarea id="addr" rows={2} value={form.address ?? ""} onChange={e => update("address", e.target.value || null)} />
        </div>
        <div className="dak-form-footer">
          <button type="button" className="dak-btn" onClick={() => { setForm(emptyForm()); setFormOpen(false); }}>Cancel</button>
          <button type="submit" className="dak-btn dak-btn-primary" disabled={busy}>
            {busy ? "Saving…" : "Save contact"}
          </button>
        </div>
      </form>
    </section>}

    <section className="dak-panel">
      <div className="dak-panel-head">
        <div><h2>Contact list</h2><p>{loading ? "Loading…" : `${rows.length} contacts`}</p></div>
        <button className="dak-btn" onClick={() => void loadRows(query, typeFilter)} disabled={loading}>Refresh</button>
      </div>
      {loading ? <div className="dak-empty">Loading…</div> :
        rows.length === 0 ? <div className="dak-empty">No contacts found. Add one above.</div> :
        <div className="dak-table-wrap"><table className="dak-table">
          <thead><tr><th>NAME</th><th>IDENTITY</th><th>RANK</th><th>TYPE</th><th>ORGANIZATION / OFFICE</th><th>CONTACT</th><th>DETAILS</th></tr></thead>
          <tbody>{rows.map(r => <tr key={r.id}>
            <td><strong>{r.contact_name}</strong></td>
            <td><span className="dak-status">{r.identity_scope ?? "EXTERNAL"}</span></td>
            <td>{(r as ContactWithDirectory).rank_name || r.designation || "—"}</td>
            <td><span className="dak-status">{r.contact_type}</span></td>
            <td>{(r as ContactWithDirectory).organization_name || r.organization || "—"}</td>
            <td><small>{r.phone || ""}{r.phone && r.email ? " · " : ""}{r.email || ""}</small></td>
            <td><button className="dak-link" onClick={() => setSelected(r)}>View</button></td>
          </tr>)}</tbody>
        </table></div>}
    </section>

    {selected && <section className="dak-panel">
      <div className="dak-panel-head">
        <div><h2>Contact details</h2><p>{selected.contact_name}</p></div>
        <button className="dak-btn" onClick={() => setSelected(null)}>Close</button>
      </div>
      <div className="dak-detail">
        {([
          ["Name", selected.contact_name],
          ["Rank", (selected as ContactWithDirectory).rank_name || selected.designation],
          ["Type", selected.contact_type],
          ["Organization", (selected as ContactWithDirectory).organization_name || selected.organization],
          ["Phone", selected.phone],
          ["Email", selected.email],
          ["Address", selected.address],
          ["Status", selected.is_active ? "Active" : "Deactivated"],
        ] as Array<[string, unknown]>).map(([label, value]) => <div className="dak-detail-item" key={label}>
          <small>{label}</small><strong>{value == null || value === "" ? "—" : String(value)}</strong>
        </div>)}
      </div>
      {selected.is_active && <div className="dak-form-footer">
        <button className="dak-btn" onClick={() => void doDeactivate(selected.id)}>Deactivate contact</button>
      </div>}
    </section>}
  </div>;
}