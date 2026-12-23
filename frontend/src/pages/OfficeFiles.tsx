import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import type { ToastFn } from "../types";
import {
  createFile, getFile, listFileContacts, listFileMaster, listFileOrganizations, listInternalOffices, getPertainsToSummary, listFiles,
  type CreateOfficeFile, type FileContact, type MasterItem, type OfficeFile, type FileDocument,
} from "../services/officeFilesApi";
import { downloadOfficeDocument, isDesktopOfficeFile, openInDesktopOffice } from "../services/officeOpenApi";
import "./dak/DakRegister.css";

type Props = { toast: ToastFn; initialFileId?: string; onSourceOpened?: () => void };
const BASE_PATTERN = /^[A-Za-z0-9_.\-/]+$/;
const META_ENDPOINT: Record<string, string> = {
  security_classification_id: "security-classifications",
  language_id: "languages",
  retention_category_id: "retention-categories",
};
const META_KEYS = Object.keys(META_ENDPOINT);

const code3 = (v: string) => v.replace(/[^A-Za-z0-9]/g, "").slice(0, 3).toUpperCase();

const emptyForm = (): CreateOfficeFile => ({
  file_type: "SFS",
  file_nature: "Physical",
  pertains_to_contact_id: "",
  pertains_to_type: "NONE", pertains_to_unit_id: "",
  section_id: "",
  subject_category_id: "",
  subcategory_id: "",
  file_number: "",
  file_year: new Date().getFullYear(),
  file_title: "",
  opened_on: new Date().toLocaleDateString("en-CA"),
});

function displayDate(value?: string | null): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleDateString();
}
function displaySize(bytes?: number | null): string {
  if (!bytes) return "—";
  return bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export function OfficeFiles({ toast, initialFileId, onSourceOpened }: Props) {
  const [rows, setRows] = useState<OfficeFile[]>([]);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [offset, setOffset] = useState(0);
  const [count, setCount] = useState(0);
  const [limit] = useState(50);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<CreateOfficeFile>(emptyForm);
  const [masters, setMasters] = useState<Record<string, MasterItem[]>>({});
  const [categories, setCategories] = useState<MasterItem[]>([]);
  const [subcategories, setSubcategories] = useState<MasterItem[]>([]);
  const [organizations, setOrganizations] = useState<MasterItem[]>([]);
  const [contacts, setContacts] = useState<FileContact[]>([]);
  const [internalContacts, setInternalContacts] = useState<FileContact[]>([]);
  const [internalOffices, setInternalOffices] = useState<MasterItem[]>([]);
  const [internalIdentityKind, setInternalIdentityKind] = useState<"PERSON" | "OFFICE">("PERSON");
  const [pertainsSummary, setPertainsSummary] = useState<Array<{ pertains_to_type: string; identity_id: string; name: string; rank?: string | null; organization?: string | null; file_count: number; files: Array<{ id: string; file_number: string; file_title: string; file_status: string }> }>>([]);
  const [pertainsOrg, setPertainsOrg] = useState("");
  const [masterErrors, setMasterErrors] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<OfficeFile | null>(null);
  const [detailBusy, setDetailBusy] = useState(false);
  const [openingDocumentId, setOpeningDocumentId] = useState("");

  const loadMasters = useCallback(async () => {
    const results = await Promise.all(META_KEYS.map(async key => {
      try {
        const result = await listFileMaster(META_ENDPOINT[key]);
        return { key, items: result.items ?? [], error: "" };
      } catch (e) {
        return { key, items: [], error: `${META_ENDPOINT[key]}: ${e instanceof Error ? e.message : "failed"}` };
      }
    }));
    try {
      const sec = await listFileMaster("sections");
      results.push({ key: "section_id", items: sec.items ?? [], error: "" });
    } catch (e) {
      results.push({ key: "section_id", items: [], error: `sections: ${e instanceof Error ? e.message : "failed"}` });
    }
    const next: Record<string, MasterItem[]> = {};
    const errors: string[] = [];
    for (const r of results) { next[r.key] = r.items; if (r.error) errors.push(r.error); }
    setMasters(next);
    setMasterErrors(errors);
    try { const o = await listFileOrganizations(); setOrganizations(o.items ?? []); }
    catch { setOrganizations([]); }
    try { const offices = await listInternalOffices(); setInternalOffices(offices.items ?? []); }
    catch { setInternalOffices([]); }
    try { const people = await listFileContacts(undefined, "INTERNAL"); setInternalContacts(people.items ?? []); }
    catch { setInternalContacts([]); }
    try { const summary = await getPertainsToSummary(); setPertainsSummary(summary.items ?? []); }
    catch { setPertainsSummary([]); }
  }, []);

  const loadRows = useCallback(async (q = query, start = offset, status = statusFilter) => {
    setLoading(true); setError("");
    try {
      const result = await listFiles({ q, status, limit, offset: start });
      setRows(result.items ?? []);
      setCount(typeof result.count === "number" ? result.count : (result.items ?? []).length);
    } catch (e) {
      const message = e instanceof Error ? e.message : "Could not load office files.";
      setError(message); setRows([]); toast(message, "error");
    } finally { setLoading(false); }
  }, [limit, offset, query, statusFilter, toast]);

  useEffect(() => { void Promise.resolve().then(() => loadMasters()); }, [loadMasters]);
  useEffect(() => { void Promise.resolve().then(() => loadRows(query, offset, statusFilter)); }, [loadRows, query, offset, statusFilter]);

  // Category list follows the selected Section
  useEffect(() => {
    if (!form.section_id) { queueMicrotask(() => setCategories([])); return; }
    let active = true;
    listFileMaster("subject-categories", { section_id: form.section_id })
      .then(r => { if (active) setCategories(r.items ?? []); })
      .catch(() => { if (active) setCategories([]); });
    return () => { active = false; };
  }, [form.section_id]);

  // Subcategory list follows the selected Category
  useEffect(() => {
    if (!form.subject_category_id) { queueMicrotask(() => setSubcategories([])); return; }
    let active = true;
    listFileMaster("subject-subcategories", { category_id: form.subject_category_id })
      .then(r => { if (active) setSubcategories(r.items ?? []); })
      .catch(() => { if (active) setSubcategories([]); });
    return () => { active = false; };
  }, [form.subject_category_id]);

  // Contacts follow the selected Pertains-To organization
  useEffect(() => {
    let active = true;
    listFileContacts(pertainsOrg || undefined, "EXTERNAL")
      .then(r => { if (active) setContacts(r.items ?? []); })
      .catch(() => { if (active) setContacts([]); });
    return () => { active = false; };
  }, [pertainsOrg]);

  const update = <K extends keyof CreateOfficeFile>(key: K, value: CreateOfficeFile[K]) =>
    setForm(current => ({ ...current, [key]: value }));

  const prefix = useMemo(() => {
    const s = (masters.section_id ?? []).find(x => x.id === form.section_id)?.name ?? "";
    const c = categories.find(x => x.id === form.subject_category_id)?.name ?? "";
    const u = subcategories.find(x => x.id === form.subcategory_id)?.name ?? "";
    if (!s || !c || !u) return "";
    return `${code3(s)}-${code3(c)}-${code3(u)}`;
  }, [masters, categories, subcategories, form.section_id, form.subject_category_id, form.subcategory_id]);

  const previewNumber = useMemo(() => {
    if (!prefix) return "Select Section, Main Category and Sub Category to build the code";
    if (form.file_type === "SFS") return `${prefix}-${form.file_number?.trim() || "<your number>"}`;
    return `${prefix}-${form.file_year ?? new Date().getFullYear()}-#####  (auto sequence on save)`;
  }, [prefix, form.file_type, form.file_number, form.file_year]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form.section_id) { setError("Select the Section / Unit."); return; }
    if (!form.subject_category_id) { setError("Select the Main Subject Category."); return; }
    if (!form.subcategory_id) { setError("Select the Sub Category."); return; }
    if (!form.file_title.trim()) { setError("Enter the file title / subject description."); return; }
    if (form.file_type === "SFS") {
      const base = form.file_number?.trim() ?? "";
      if (!base) { setError("Enter your base file number for SFS."); return; }
      if (!BASE_PATTERN.test(base)) { setError("Base number may only contain letters, digits and _ - / . (no spaces)."); return; }
    } else if (!form.file_year) { setError("Enter the file year for Non-SFS."); return; }

    setBusy(true); setError("");
    try {
      const payload: CreateOfficeFile = { ...form };
      const fields = payload as unknown as Record<string, unknown>;
      for (const key of Object.keys(fields)) { if (fields[key] === "") fields[key] = null; }
      if (form.file_type === "Non-SFS") payload.file_number = null;
      const created = await createFile(payload);
      toast(`File opened: ${created.file_number}`, "success");
      setForm(emptyForm()); setPertainsOrg(""); setFormOpen(false); setOffset(0);
      await loadRows(query, 0, statusFilter);
      if (created.id) await openDetails(created.id);
    } catch (e) {
      const message = e instanceof Error ? e.message : "File could not be opened.";
      setError(message); toast(message, "error");
    } finally { setBusy(false); }
  }

  async function openOfficeAttachment(document: FileDocument) {
    setOpeningDocumentId(document.id);
    try {
      const filename = await openInDesktopOffice("central_document", document.id);
      toast(`Handing ${filename} to the desktop office bridge.`, "info");
    } catch (e) {
      toast(e instanceof Error ? e.message : "Unable to open this document in desktop Office.", "error");
    } finally {
      setOpeningDocumentId("");
    }
  }

  async function downloadOfficeAttachment(document: FileDocument) {
    setOpeningDocumentId(document.id);
    try {
      const filename = await downloadOfficeDocument("central_document", document.id);
      toast(`Downloaded ${filename}.`, "success");
    } catch (e) {
      toast(e instanceof Error ? e.message : "Unable to download this document.", "error");
    } finally {
      setOpeningDocumentId("");
    }
  }

  async function openDetails(id: string) {
    setDetailBusy(true);
    try {
      const result = await getFile(id);
      setSelected(result.file);
    } catch (e) {
      const message = e instanceof Error ? e.message : "Unable to load file details.";
      setError(message); toast(message, "error");
    } finally { setDetailBusy(false); }
  }

  // The detail opener is a local event handler; the source ID and completion callback control this one-shot effect.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!initialFileId) return;
    void openDetails(initialFileId).finally(() => onSourceOpened?.());
  }, [initialFileId, onSourceOpened]);

  function renderMeta(key: string, label: string) {
    const items = masters[key] ?? [];
    return <div className="dak-field" key={key}>
      <label htmlFor={key}>{label}</label>
      <select id={key} value={String(form[key as keyof CreateOfficeFile] ?? "")}
        onChange={e => update(key as keyof CreateOfficeFile, (e.target.value || null) as never)}>
        <option value="">— Select {label.toLowerCase()} —</option>
        {items.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>
      {items.length === 0 && <small>Nothing configured. Add it under Master Data.</small>}
    </div>;
  }

  return <div className="dak-page">
    <div className="dak-toolbar">
      <div>
        <strong>Office File Register</strong>
        <div className="dak-muted">One creation system · SFS (your number) and Non-SFS (fully auto)</div>
      </div>
      <div className="dak-search">
        <input aria-label="Search files" value={query} placeholder="Search file number or title"
          onChange={e => { setOffset(0); setQuery(e.target.value); }}
          onKeyDown={e => { if (e.key === "Enter") void loadRows(query, 0, statusFilter); }} />
        <select value={statusFilter} onChange={e => { setOffset(0); setStatusFilter(e.target.value); }} aria-label="Filter by status">
          <option value="">All statuses</option><option value="ACTIVE">Active</option><option value="CLOSED">Closed</option>
        </select>
        <button className="dak-btn" onClick={() => void loadRows(query, 0, statusFilter)} disabled={loading}>Search</button>
      </div>
      <button className="dak-btn dak-btn-primary" onClick={() => { setFormOpen(v => !v); setError(""); }}>
        {formOpen ? "Close form" : "+ Open New File"}
      </button>
    </div>

    {error && <div className="dak-notice dak-error" role="alert">{error}</div>}
    {masterErrors.length > 0 && <div className="dak-notice dak-error">Master-data endpoints failed: {masterErrors.join(" · ")}</div>}

    {formOpen && <section className="dak-panel">
      <div className="dak-panel-head"><div><h2>File Cover Page</h2><p>Section + Category + Sub Category build the 3-letter code behind every file number.</p></div></div>
      <form className="dak-form" onSubmit={submit}>
        <h3 className="dak-section-title">1. File Setup</h3>
        <div className="dak-field"><label htmlFor="fileNature">Nature of file</label>
          <select id="fileNature" value={form.file_nature} onChange={e => update("file_nature", e.target.value)}>
            <option value="Physical">Physical</option><option value="Digital">Digital</option>
          </select>
        </div>
        <div className="dak-field"><label htmlFor="fileType">Type of file *</label>
          <select id="fileType" value={form.file_type} onChange={e => update("file_type", e.target.value as 'SFS' | 'Non-SFS')}>
            <option value="SFS">SFS — I type the number, system adds the code</option>
            <option value="Non-SFS">Non-SFS — system generates the full number</option>
          </select>
        </div>

        <h3 className="dak-section-title">2. Pertains To (identity only — no login)</h3>
        <div className="dak-field"><label htmlFor="pertainsType">Identity type</label>
          <select id="pertainsType" value={String(form.pertains_to_type ?? "NONE")}
            onChange={e => { update("pertains_to_type", e.target.value as CreateOfficeFile["pertains_to_type"]); update("pertains_to_contact_id", null); update("pertains_to_unit_id", null); setPertainsOrg(""); setInternalIdentityKind("PERSON"); }}>
            <option value="NONE">Not specified</option><option value="EXTERNAL">Outside contact</option><option value="INTERNAL">Internal office</option>
          </select>
        </div>
        {form.pertains_to_type === "EXTERNAL" && <>
          <div className="dak-field"><label htmlFor="pertainsOrg">Outside organization</label>
            <select id="pertainsOrg" value={pertainsOrg} onChange={e => { setPertainsOrg(e.target.value); update("pertains_to_contact_id", null); }}>
              <option value="">— All organizations —</option>
              {organizations.map(org => <option key={org.id} value={org.id}>{org.code ? `${org.code} — ${org.name}` : org.name}</option>)}
            </select>
          </div>
          <div className="dak-field dak-field-wide"><label htmlFor="pertainsContact">Contact name</label>
            <select id="pertainsContact" value={String(form.pertains_to_contact_id ?? "")} onChange={e => update("pertains_to_contact_id", e.target.value || null)}>
              <option value="">— Select contact —</option>
              {contacts.map(c => <option key={c.id} value={c.id}>{c.contact_name}{c.organization ? ` — ${c.organization}` : ""}{c.rank_label ? ` (${c.rank_label})` : ""}</option>)}
            </select><small>Rank and organization are frozen onto the file.</small>
          </div>
        </>}
        {form.pertains_to_type === "INTERNAL" && <>
          <div className="dak-field dak-field-wide">
            <label>Internal identity source</label>
            <div className="dak-actions" role="group" aria-label="Choose internal identity source">
              <button type="button" className={internalIdentityKind === "PERSON" ? "dak-btn dak-btn-primary" : "dak-btn"}
                aria-pressed={internalIdentityKind === "PERSON"}
                onClick={() => { setInternalIdentityKind("PERSON"); update("pertains_to_unit_id", null); }}>
                Internal officer / staff
              </button>
              <button type="button" className={internalIdentityKind === "OFFICE" ? "dak-btn dak-btn-primary" : "dak-btn"}
                aria-pressed={internalIdentityKind === "OFFICE"}
                onClick={() => { setInternalIdentityKind("OFFICE"); update("pertains_to_contact_id", null); }}>
                Internal office / department
              </button>
            </div>
            <small>Select one source only. Switching source clears the previous selection.</small>
          </div>
          {internalIdentityKind === "PERSON" ? <div className="dak-field dak-field-wide">
            <label htmlFor="pertainsInternalContact">Internal officer / staff *</label>
            <select id="pertainsInternalContact" required value={String(form.pertains_to_contact_id ?? "")}
              onChange={e => { update("pertains_to_contact_id", e.target.value || null); update("pertains_to_unit_id", null); }}
              disabled={internalContacts.length === 0}>
              <option value="">— Select internal person —</option>
              {internalContacts.map(person => <option key={person.id} value={person.id}>
                {person.contact_name}{person.organization ? ` — ${person.organization}` : ""}{person.rank_label ? ` (${person.rank_label})` : ""}
              </option>)}
            </select>
            {internalContacts.length === 0 && <small>No active internal officers/staff found. Add one in Contacts with Identity Scope set to Internal Officer / Staff.</small>}
          </div> : <div className="dak-field dak-field-wide">
            <label htmlFor="pertainsOffice">Internal office / department *</label>
            <select id="pertainsOffice" required value={String(form.pertains_to_unit_id ?? "")}
              onChange={e => { update("pertains_to_unit_id", e.target.value || null); update("pertains_to_contact_id", null); }}
              disabled={internalOffices.length === 0}>
              <option value="">— Select internal office —</option>
              {internalOffices.map(unit => <option key={unit.id} value={unit.id}>{unit.code ? unit.code + " — " + unit.name : unit.name}</option>)}
            </select>
            {internalOffices.length === 0 && <small>No active internal offices/departments found. Add or activate one in Master Data → Organization Units.</small>}
          </div>}
        </>}

        <h3 className="dak-section-title">3. Classification (builds the code)</h3>
        <div className="dak-field"><label htmlFor="section">Section / unit *</label>
          <select id="section" required value={form.section_id}
            onChange={e => { update("section_id", e.target.value); update("subject_category_id", ""); update("subcategory_id", ""); }}>
            <option value="">— Select section —</option>
            {(masters.section_id ?? []).map(item => <option key={item.id} value={item.id}>{item.code ? `${item.code} — ${item.name}` : item.name}</option>)}
          </select>
          {(masters.section_id ?? []).length === 0 && <small>No SECTION units. Add under Master Data → Organization Units.</small>}
        </div>
        <div className="dak-field"><label htmlFor="category">Main subject category *</label>
          <select id="category" required value={form.subject_category_id} disabled={!form.section_id}
            onChange={e => { update("subject_category_id", e.target.value); update("subcategory_id", ""); }}>
            <option value="">{form.section_id ? "— Select category —" : "— Select section first —"}</option>
            {categories.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
          {form.section_id && categories.length === 0 && <small>No categories under this section yet.</small>}
        </div>
        <div className="dak-field"><label htmlFor="subcategory">Sub category *</label>
          <select id="subcategory" required value={form.subcategory_id} disabled={!form.subject_category_id}
            onChange={e => update("subcategory_id", e.target.value)}>
            <option value="">{form.subject_category_id ? "— Select sub category —" : "— Select category first —"}</option>
            {subcategories.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
          {form.subject_category_id && subcategories.length === 0 && <small>No sub categories under this category yet. Add them under Master Data → Subject Subcategories.</small>}
        </div>

        <h3 className="dak-section-title">4. File Number</h3>
        {form.file_type === "SFS" ? <div className="dak-field dak-field-wide">
          <label htmlFor="baseNumber">Your file number *</label>
          <input id="baseNumber" required maxLength={60} value={form.file_number ?? ""}
            onChange={e => update("file_number", e.target.value)} placeholder="e.g. 005 or 2026/12" />
          <small>The system prefixes it automatically. Letters, digits and _ - / . only.</small>
        </div> : <div className="dak-field">
          <label htmlFor="fileYear">File year *</label>
          <input id="fileYear" type="number" required min={1900} max={2100}
            value={form.file_year ?? new Date().getFullYear()}
            onChange={e => update("file_year", parseInt(e.target.value) || null)} />
          <small>Sequence is allocated by the server under a lock.</small>
        </div>}
        <div className="dak-notice dak-field-full">
          <b>File number preview:</b> <code>{previewNumber}</code>
          {prefix && <> · stored codes → Section <b>{prefix.split("-")[0]}</b>, Category <b>{prefix.split("-")[1]}</b>, Sub <b>{prefix.split("-")[2]}</b></>}
        </div>

        <h3 className="dak-section-title">5. Subject</h3>
        <div className="dak-field dak-field-full"><label htmlFor="fileTitle">File title / subject description *</label>
          <textarea id="fileTitle" required rows={2} maxLength={500} value={form.file_title}
            onChange={e => update("file_title", e.target.value)} placeholder="Explain the purpose and topic of this file" />
        </div>

        <h3 className="dak-section-title">6. Security & Reference Metadata</h3>
        {renderMeta("security_classification_id", "Security classification")}
        {renderMeta("language_id", "Language")}
        {renderMeta("retention_category_id", "Retention category")}
        <div className="dak-field"><label htmlFor="openedOn">Opened on *</label>
          <input id="openedOn" type="date" required value={form.opened_on} onChange={e => update("opened_on", e.target.value)} />
        </div>
        <div className="dak-field"><label htmlFor="computerNumber">Computer number</label>
          <input id="computerNumber" maxLength={100} value={form.computer_number ?? ""}
            onChange={e => update("computer_number", e.target.value || null)} placeholder="Optional legacy reference" />
        </div>
        <div className="dak-field"><label htmlFor="previousRef">Previous reference</label>
          <input id="previousRef" maxLength={100} value={form.previous_reference ?? ""}
            onChange={e => update("previous_reference", e.target.value || null)} />
        </div>
        <div className="dak-field"><label htmlFor="laterRef">Later reference</label>
          <input id="laterRef" maxLength={100} value={form.later_reference ?? ""}
            onChange={e => update("later_reference", e.target.value || null)} />
        </div>
        <div className="dak-field dak-field-full"><label htmlFor="remarks">Remarks</label>
          <textarea id="remarks" rows={2} value={form.file_remarks ?? ""}
            onChange={e => update("file_remarks", e.target.value || null)} />
        </div>
        <div className="dak-form-footer">
          <button type="button" className="dak-btn" onClick={() => { setForm(emptyForm()); setPertainsOrg(""); setFormOpen(false); }}>Cancel</button>
          <button type="submit" className="dak-btn dak-btn-primary" disabled={busy}>{busy ? "Opening…" : "Continue Working"}</button>
        </div>
      </form>
    </section>}

    <section className="dak-panel">
      <div className="dak-panel-head">
        <div><h2>File register</h2><p>{loading ? "Loading…" : `${rows.length} rows on this page · Total ${count}`}</p></div>
        <button className="dak-btn" onClick={() => void loadRows(query, offset, statusFilter)} disabled={loading}>Refresh</button>
      </div>
      {loading ? <div className="dak-empty">Loading files…</div> :
        rows.length === 0 ? <div className="dak-empty">No office files found. Open a new file to begin.</div> :
        <div className="dak-table-wrap"><table className="dak-table">
          <thead><tr><th>FILE NUMBER</th><th>TYPE</th><th>TITLE</th><th>PERTAINS TO</th><th>SECTION</th><th>OPENED</th><th>STATUS</th><th>DETAILS</th></tr></thead>
          <tbody>{rows.map(row => <tr key={row.id}>
            <td><strong>{row.file_number}</strong><div className="dak-muted">{row.computer_number ?? ""}</div></td>
            <td>{row.file_type}<div className="dak-muted">{row.file_nature ?? ""}</div></td>
            <td><strong>{row.file_title}</strong><div className="dak-muted">{row.subject_category ?? ""}{row.subcategory ? ` › ${row.subcategory}` : ""}</div></td>
            <td><span className="dak-status">{row.pertains_to_type ?? "—"}</span><div>{row.pertains_to_name ?? row.pertains_to_name_snapshot ?? "—"}</div></td>
            <td>{row.section_name ?? "—"}</td>
            <td>{displayDate(row.opened_on)}</td>
            <td><span className="dak-status">{row.file_status}</span></td>
            <td><button className="dak-link" onClick={() => void openDetails(row.id)}>Open</button></td>
          </tr>)}</tbody>
        </table></div>}
      {pertainsSummary.length > 0 && <div className="dak-panel" style={{ marginTop: "1rem" }}>
        <div className="dak-panel-head"><div><h3>Pertains To — files by identity</h3><p>Each count expands to the Office Files linked to that contact or internal office.</p></div></div>
        <div className="dak-table-wrap"><table className="dak-table"><thead><tr><th>TYPE</th><th>IDENTITY</th><th>RANK / OFFICE TYPE</th><th>ORGANIZATION</th><th>FILE COUNT</th><th>FILES</th></tr></thead><tbody>
          {pertainsSummary.map(item => <tr key={item.pertains_to_type + item.identity_id}><td>{item.pertains_to_type}</td><td><strong>{item.name}</strong></td><td>{item.rank || "—"}</td><td>{item.organization || "—"}</td><td>{item.file_count}</td><td>{item.files.map(file => <div key={file.id}><button className="dak-link" onClick={() => void openDetails(file.id)}>{file.file_number} — {file.file_title}</button></div>)}</td></tr>)}
        </tbody></table></div>
      </div>}
      <div className="dak-pagination">
        <span className="dak-muted">Page size {limit}.</span>
        <div className="dak-actions">
          <button className="dak-btn" disabled={loading || offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}>Previous</button>
          <button className="dak-btn" disabled={loading || rows.length < limit} onClick={() => setOffset(offset + limit)}>Next</button>
        </div>
      </div>
    </section>

    {(selected || detailBusy) && <section className="dak-panel">
      <div className="dak-panel-head"><div><h2>File details</h2><p>{detailBusy ? "Loading…" : selected?.file_number}</p></div>
        <button className="dak-btn" onClick={() => setSelected(null)}>Close details</button>
      </div>
      {detailBusy ? <div className="dak-empty">Loading…</div> : selected && <>
        <div className="dak-detail">
          {([
            ["File number", selected.file_number], ["Type", selected.file_type], ["Nature", selected.file_nature],
            ["Stored codes", `${selected.section_code3 ?? "—"} / ${selected.category_code3 ?? "—"} / ${selected.subcategory_code3 ?? "—"}`],
            ["Pertains To type", selected.pertains_to_type], ["Pertains to", selected.pertains_to_name_snapshot], ["Rank", selected.pertains_to_rank_snapshot],
            ["Organization", selected.pertains_to_org_snapshot], ["Title", selected.file_title],
            ["Status", selected.file_status], ["Section", selected.section_name],
            ["Main category", selected.subject_category], ["Sub category", selected.subcategory],
            ["Year", selected.file_year], ["Security", selected.security_classification],
            ["Language", selected.language], ["Retention", selected.retention_category],
            ["Computer number", selected.computer_number], ["Previous reference", selected.previous_reference],
            ["Later reference", selected.later_reference], ["Opened on", displayDate(selected.opened_on)],
            ["Closed on", displayDate(selected.closed_on)], ["Remarks", selected.file_remarks],
          ] as Array<[string, unknown]>).map(([label, value]) => <div className="dak-detail-item" key={label}>
            <small>{label}</small><strong>{value == null || value === "" ? "—" : String(value)}</strong>
          </div>)}
        </div>

        <div className="dak-panel-head"><div><h3>Documents in this file ({selected.documents?.length ?? 0})</h3></div></div>
        {(selected.documents?.length ?? 0) === 0 ? <div className="dak-empty">No documents attached to this file yet.</div> :
          <div className="dak-table-wrap"><table className="dak-table">
            <thead><tr><th>FILE</th><th>SOURCE</th><th>ROLE</th><th>RETENTION</th><th>SIZE</th><th>INDEXED</th><th>ACTION</th></tr></thead>
            <tbody>{selected.documents?.map(d => <tr key={d.id}>
              <td><strong>{d.original_filename}</strong></td>
              <td>{d.context_type ?? "—"}</td>
              <td>{d.attachment_role ?? "—"}</td>
              <td><span className="dak-status">{d.retention_type ?? "PERM"}</span></td>
              <td>{displaySize(d.file_size_bytes)}</td>
              <td>{d.es_index_status ?? "—"}</td>
              <td><div className="dak-actions">{isDesktopOfficeFile(d.original_filename) && <button className="dak-btn" disabled={openingDocumentId === d.id} onClick={() => void openOfficeAttachment(d)}>{openingDocumentId === d.id ? "Opening…" : "Open in Office"}</button>}<button className="dak-btn" disabled={openingDocumentId === d.id} onClick={() => void downloadOfficeAttachment(d)}>Download</button></div></td>
            </tr>)}</tbody>
          </table></div>}

        <div className="dak-panel-head"><div><h3>Linked Dak ({selected.linked_daks?.length ?? 0})</h3></div></div>
        {(selected.linked_daks?.length ?? 0) === 0 ? <div className="dak-empty">No dak registered to this file yet.</div> :
          <div className="dak-table-wrap"><table className="dak-table">
            <thead><tr><th>DIARY NO.</th><th>SUBJECT</th><th>SENDER</th><th>STATUS</th></tr></thead>
            <tbody>{selected.linked_daks?.map(d => <tr key={d.id}>
              <td><strong>{d.diary_number ?? "—"}</strong></td><td>{d.subject ?? "—"}</td>
              <td>{d.sender_name_snapshot ?? "—"}</td><td><span className="dak-status">{d.receipt_status ?? "—"}</span></td>
            </tr>)}</tbody>
          </table></div>}

        <div className="dak-panel-head"><div><h3>Linked Notes ({selected.linked_notes?.length ?? 0})</h3></div></div>
        {(selected.linked_notes?.length ?? 0) === 0 ? <div className="dak-empty">No notes on this file yet.</div> :
          <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem", padding: "0 1rem 1rem" }}>
            {selected.linked_notes?.map(n => <div key={n.id} style={{ border: "1px solid #e2e8f0", borderRadius: 6, padding: "0.7rem", background: n.note_status === "CONFIRMED" ? "#f0fdf4" : "#fffbeb" }}>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <strong>Note {n.note_number}{n.note_title ? ` — ${n.note_title}` : ""}</strong>
                <span className="dak-status">{n.note_status}</span>
              </div>
              <p style={{ margin: "0.3rem 0", fontSize: "0.9rem", whiteSpace: "pre-wrap" }}>{n.content_plain_text ?? "(no content)"}</p>
              <small className="dak-muted">v{n.version_number ?? 1} · {displayDate(n.created_at)}</small>
            </div>)}
          </div>}

        <div className="dak-panel-head"><div><h3>Linked Drafts ({selected.linked_drafts?.length ?? 0})</h3></div></div>
        {(selected.linked_drafts?.length ?? 0) === 0 ? <div className="dak-empty">No drafts created for this file yet.</div> :
          <div className="dak-table-wrap"><table className="dak-table">
            <thead><tr><th>DRAFT NO.</th><th>TITLE</th><th>STATUS</th><th>CREATED</th></tr></thead>
            <tbody>{selected.linked_drafts?.map(d => <tr key={d.id}>
              <td><strong>{d.draft_number ?? "—"}</strong></td><td>{d.draft_title ?? "—"}</td>
              <td><span className="dak-status">{d.draft_status ?? "—"}</span></td><td>{displayDate(d.created_at)}</td>
            </tr>)}</tbody>
          </table></div>}
      </>}
    </section>}
  </div>;
}