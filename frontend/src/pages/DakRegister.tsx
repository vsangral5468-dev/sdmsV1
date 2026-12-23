import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { ToastFn } from "../types";
import { DakMarking } from "./DakMarking";
import "./dak/DakRegister.css";
import {
  createReceipt, getReceipt, listContactsForDropdown, listOfficeFiles, listInternalOfficesForDak,
  listReceiptMaster, listReceipts,
  type ContactOption, type CreateReceipt, type MasterItem,
  type OfficeFileOption, type Receipt, type InternalOfficeOption,
} from "../services/dak/receiptsApi";
import {
  listSubcategories,
  type SubcategoryItem as SubcategoryOption,
} from "../services/adminMasterDataApi";
import { uploadAndIndexFile } from "../services/uploadApi";

type Props = { toast: ToastFn; initialReceiptId?: string; onSourceOpened?: () => void };
type MasterConfig = { key: string; label: string; endpoint: string; nameField: string; required?: boolean };

const MASTER_CONFIG: MasterConfig[] = [
  { key: "communication_type_id", label: "Communication type", endpoint: "communication-types", nameField: "type_name" },
  { key: "delivery_mode_id", label: "Delivery mode", endpoint: "delivery-modes", nameField: "mode_name" },
  { key: "sender_type_id", label: "Sender type", endpoint: "sender-types", nameField: "type_name" },
  { key: "security_classification_id", label: "Security classification", endpoint: "security-classifications", nameField: "classification_name", required: true },
  { key: "language_id", label: "Language", endpoint: "languages", nameField: "language_name" },
  { key: "section_id", label: "Section / unit", endpoint: "organization-units", nameField: "unit_name" },
];

const emptyForm = (): CreateReceipt => ({
  nature_of_receipt: "Physical",
  document_title: "",
  subject: "",
  diary_received_date: new Date().toLocaleDateString("en-CA"),
  security_classification_id: "",
});

function displayDate(value?: string | null): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleDateString();
}

function masterLabel(item: MasterItem, field: string): string {
  const value = item[field] ?? item.name;
  return typeof value === "string" && value.trim() ? value : String(item.id);
}

export function DakRegister({ toast, initialReceiptId, onSourceOpened }: Props) {
  const [rows, setRows] = useState<Receipt[]>([]);
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [count, setCount] = useState(0);
  const [limit] = useState(50);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<CreateReceipt>(emptyForm);
  const [masters, setMasters] = useState<Record<string, MasterItem[]>>({});
  const [masterErrors, setMasterErrors] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Receipt | null>(null);
     useEffect(() => {
    if (selected) {
      console.log("🟢 [RENDER] Selected is set. Forcing panel visibility and scrolling...");
      setTimeout(() => {
        // Find all dak-panel sections on the page
        const panels = document.querySelectorAll('section.dak-panel');
        console.log(`🔍 [DOM CHECK] Found ${panels.length} dak-panel elements in the actual HTML DOM.`);
        
        if (panels.length > 0) {
          // Grab the last one (which is the Details panel)
          const detailsPanel = panels[panels.length - 1] as HTMLElement;
          
          // 1. Force CSS Visibility (Overrides any hidden styles)
          detailsPanel.style.display = 'block';
          detailsPanel.style.opacity = '1';
          detailsPanel.style.visibility = 'visible';
          detailsPanel.style.zIndex = '9999';
          detailsPanel.style.position = 'relative';
          detailsPanel.style.backgroundColor = '#ffffff'; // Ensure it's not transparent
          detailsPanel.style.border = '3px solid red'; // TEMPORARY: Bright red border so you can't miss it
          
          // 2. Auto-scroll the page directly to the panel
          detailsPanel.scrollIntoView({ behavior: 'smooth', block: 'center' });
        } else {
          console.error("🔴 [DOM CHECK] The panel is NOT in the DOM! Something unmounted the whole page.");
        }
      }, 200); // Wait 200ms for React to finish rendering
    }
  }, [selected]);
  const [detailBusy, setDetailBusy] = useState(false);
  const [details, setDetails] = useState<{ attachments: unknown[]; movements: unknown[] } | null>(null);
  const [officeFiles, setOfficeFiles] = useState<OfficeFileOption[]>([]);
  const [contacts, setContacts] = useState<ContactOption[]>([]);
  const [internalOffices, setInternalOffices] = useState<InternalOfficeOption[]>([]);
  const [categories, setCategories] = useState<MasterItem[]>([]);
  const [subcategories, setSubcategories] = useState<SubcategoryOption[]>([]);
  const [loadingSubcats, setLoadingSubcats] = useState(false);
  const [dakFiles, setDakFiles] = useState<File[]>([]);

  useEffect(() => {
    let active = true;
    const sectionId = form.section_id || undefined;
    listOfficeFiles(sectionId)
      .then(result => { if (active) setOfficeFiles(result.items ?? []); })
      .catch(() => { if (active) setOfficeFiles([]); })
    return () => { active = false; };
  }, [form.section_id]);

  useEffect(() => {
    let active = true;
    listInternalOfficesForDak().then(result => { if (active) setInternalOffices(result.items ?? []); }).catch(() => { if (active) setInternalOffices([]); });
    listContactsForDropdown()
      .then((result: { items?: ContactOption[] }) => { if (active) setContacts(result.items ?? []); })
      .catch(() => { if (active) setContacts([]); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!form.section_id) {
      queueMicrotask(() => setCategories([]));
      return;
    }
    let active = true;
    listReceiptMaster("subject-categories", { section_id: form.section_id })
      .then(r => { if (active) setCategories(r.items ?? []); })
      .catch(() => { if (active) setCategories([]); });
    return () => { active = false; };
  }, [form.section_id]);

  useEffect(() => {
    if (form.category_id) {
      queueMicrotask(() => setLoadingSubcats(true));
      listSubcategories(form.category_id)
        .then((result: { items?: SubcategoryOption[] }) => setSubcategories(result.items ?? []))
        .catch(() => setSubcategories([]))
        .finally(() => setLoadingSubcats(false));
    } else {
      queueMicrotask(() => setSubcategories([]));
    }
  }, [form.category_id]);

  const loadMasters = useCallback(async () => {
    const results = await Promise.all(MASTER_CONFIG.map(async (config) => {
      try {
        const result = await listReceiptMaster(config.endpoint);
        return { key: config.key, items: result.items ?? [], error: "" };
      } catch (e) {
        return { key: config.key, items: [], error: `${config.label}: ${e instanceof Error ? e.message : "request failed"}` };
      }
    }));
    const next: Record<string, MasterItem[]> = {};
    const errors: string[] = [];
    for (const result of results) {
      next[result.key] = result.items;
      if (result.error) errors.push(result.error);
    }
    setMasters(next);
    setMasterErrors(errors);
  }, []);

  const loadRows = useCallback(async (q = query, start = offset) => {
    setLoading(true); setError("");
    try {
      const result = await listReceipts({ q, limit, offset: start });
      setRows(result.items ?? []);
      setCount(typeof result.count === "number" ? result.count : (result.items ?? []).length);
    } catch (e) {
      const message = e instanceof Error ? e.message : "Could not load incoming receipts.";
      setError(message); setRows([]); toast(message, "error");
    } finally { setLoading(false); }
  }, [limit, offset, query, toast]);

  useEffect(() => { void Promise.resolve().then(() => loadMasters()); }, [loadMasters]);
  useEffect(() => { void Promise.resolve().then(() => loadRows(query, offset)); }, [loadRows, query, offset]);

  const update = <K extends keyof CreateReceipt>(key: K, value: CreateReceipt[K]) =>
    setForm(current => ({ ...current, [key]: value }));

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form.security_classification_id) {
      setError("Select a security classification from configured master data.");
      return;
    }
    setBusy(true); setError("");
    try {
      const payload: CreateReceipt = { ...form };
      const payloadFields = payload as unknown as Record<string, unknown>;
      for (const key of Object.keys(payloadFields)) {
        if (payloadFields[key] === "") payloadFields[key] = null;
      }
      const created = await createReceipt(payload);
      toast(`Receipt registered: ${created.diary_number}`, "success");

      // BULLETPROOF UPLOAD PIPELINE
      if (created.id && dakFiles.length > 0) {
        const token = localStorage.getItem('smartdms_access_token') || '';
        for (const file of dakFiles) {
          try {
            await uploadAndIndexFile(file, token, 'DAK', created.id);
          } catch {
            toast(`Failed to upload ${file.name}`, "error");
          }
        }
        setDakFiles([]);
      }

      setForm(emptyForm());
      setFormOpen(false);
      setOffset(0);
      await loadRows(query, 0);
      if (created.id) await openDetails(created.id);
    } catch (e) {
      const message = e instanceof Error ? e.message : "Receipt registration failed.";
      setError(message);
      toast(message, "error");
    } finally {
      setBusy(false);
    }
  }

       async function openDetails(id: string) {
    console.log("🔵 [OPEN] 1. Starting openDetails for ID:", id);
    setDetailBusy(true);
    setDetails(null);

    try {
      const result = await getReceipt(id);
      console.log("🟢 [OPEN] 2. Raw backend response:", result);

      // Type-safe: use declared shape, fall back to root object at runtime
      const receiptObj = result.receipt ?? (result as unknown as Receipt);
      console.log("🟢 [OPEN] 3. Extracted receipt object:", receiptObj);

      if (!receiptObj || !receiptObj.id) {
        console.error("🔴 [OPEN] WARNING: receipt object missing id - panel will close!");
      }

      setSelected(receiptObj);
      setDetails({
        attachments: result.attachments ?? [],
        movements: result.movements ?? [],
      });
      console.log("🟢 [OPEN] 4. State updated. Panel should stay open.");
    } catch (e) {
      console.error("🔴 [OPEN] 5. Exception caught:", e);
      const message = e instanceof Error ? e.message : "Unable to load receipt details.";
      setError(message);
      toast(message, "error");
    } finally {
      setDetailBusy(false);
      console.log("🔵 [OPEN] 6. detailBusy set to false.");
    }
  }

  // The detail opener is a local event handler; the source ID and completion callback control this one-shot effect.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!initialReceiptId) return;
    void openDetails(initialReceiptId).finally(() => onSourceOpened?.());
  }, [initialReceiptId, onSourceOpened]);

  function renderMaster(config: MasterConfig) {
    const items = masters[config.key] ?? [];
    return <div className="dak-field" key={config.key}>
      <label htmlFor={config.key}>{config.label}{config.required ? " *" : ""}</label>
      <select id={config.key} value={String(form[config.key as keyof CreateReceipt] ?? "")}
        required={Boolean(config.required)}
        onChange={e => update(config.key as keyof CreateReceipt, e.target.value || null as never)}>
        <option value="">— Select {config.label.toLowerCase()} —</option>
        {items.map(item => <option key={item.id} value={item.id}>{masterLabel(item, config.nameField)}</option>)}
      </select>
      {items.length === 0 && <small>No values configured. Add them under Master Data.</small>}
    </div>;
  }

  return <div className="dak-page">
    <div className="dak-toolbar">
      <div>
        <strong>Incoming correspondence</strong>
        <div className="dak-muted">Full schema receipt registration</div>
      </div>
      <div className="dak-search">
        <input aria-label="Search receipts" value={query} placeholder="Search diary number, subject, sender..."
          onChange={e => { setOffset(0); setQuery(e.target.value); }} onKeyDown={e => { if (e.key === "Enter") void loadRows(query, 0); }} />
        <button className="dak-btn" onClick={() => void loadRows(query, 0)} disabled={loading}>Search</button>
      </div>
      <button className="dak-btn dak-btn-primary" onClick={() => { setFormOpen(v => !v); setError(""); }} disabled={masterErrors.length > 0}>
        {formOpen ? "Close form" : "+ Register incoming Dak"}
      </button>
    </div>
    {error && <div className="dak-notice dak-error" role="alert">{error}</div>}
    {masterErrors.length > 0 && <div className="dak-notice dak-error">Master-data endpoints failed: {masterErrors.join(" · ")}</div>}
    {formOpen && <section className="dak-panel">
      <div className="dak-panel-head"><div><h2>Register incoming correspondence</h2><p>All fields map directly to the smartdms_rebuild.document_receipts table.</p></div></div>
      <form className="dak-form" onSubmit={submit}>
        <div className="dak-field dak-field-full">
          <label>Attach Documents (PDF, Images, etc.)</label>
          <input type="file" multiple accept=".pdf,.docx,.xlsx,.xls,.csv,.pptx,.txt,.md,.png,.jpg,.jpeg,.tif,.tiff,.bmp" onChange={e => setDakFiles(Array.from(e.target.files || []))} />
          {dakFiles.length > 0 && (
            <ul style={{ marginTop: '5px', fontSize: '0.85rem', color: '#555' }}>
              {dakFiles.map((f, i) => <li key={i}>📎 {f.name}</li>)}
            </ul>
          )}
        </div>
        <h3 className="dak-section-title">1. Core Document Details</h3>
        <div className="dak-field"><label htmlFor="nature">Nature of receipt *</label>
          <select id="nature" required value={form.nature_of_receipt} onChange={e => update("nature_of_receipt", e.target.value)}>
            <option value="Physical">Physical</option><option value="Electronic">Electronic</option>
          </select>
        </div>
        <div className="dak-field"><label htmlFor="receivedDate">Diary received date *</label>
          <input id="receivedDate" type="date" required value={form.diary_received_date} onChange={e => update("diary_received_date", e.target.value)}/>
        </div>
        <div className="dak-field"><label htmlFor="receivedAt">Received at (Timestamp)</label>
          <input id="receivedAt" type="datetime-local" value={form.received_at?.slice(0,16) ?? ""} onChange={e => update("received_at", e.target.value ? new Date(e.target.value).toISOString() : null)}/>
        </div>
        <div className="dak-field dak-field-wide"><label htmlFor="title">Document title *</label>
          <input id="title" required maxLength={500} value={form.document_title} onChange={e => update("document_title", e.target.value)} placeholder="Short title of the received document"/>
        </div>
        <div className="dak-field"><label htmlFor="reference">Letter reference number</label>
          <input id="reference" maxLength={250} value={form.letter_reference_number ?? ""} onChange={e => update("letter_reference_number", e.target.value || null)} />
        </div>
        <div className="dak-field"><label htmlFor="letterDate">Letter date</label>
          <input id="letterDate" type="date" value={form.letter_date ?? ""} onChange={e => update("letter_date", e.target.value || null)} />
        </div>
        <div className="dak-field"><label htmlFor="dueDate">Due date</label>
          <input id="dueDate" type="date" value={form.due_date ?? ""} onChange={e => update("due_date", e.target.value || null)} />
        </div>
        <div className="dak-field dak-field-wide"><label htmlFor="subject">Subject *</label>
          <input id="subject" required maxLength={500} value={form.subject} onChange={e => update("subject", e.target.value)} />
        </div>
        <div className="dak-field dak-field-full"><label htmlFor="description">Subject description</label>
          <textarea id="description" value={form.subject_description ?? ""} onChange={e => update("subject_description", e.target.value || null)} />
        </div>
        <h3 className="dak-section-title">2. Sender Information</h3>
        <div className="dak-field"><label htmlFor="senderIdentityType">Sender identity type</label>
          <select id="senderIdentityType" value={form.sender_identity_type ?? "CONTACT"} onChange={e => {
            const kind = e.target.value as "CONTACT" | "INTERNAL_OFFICE";
            update("sender_identity_type", kind);
            update("sender_contact_id", null); update("sender_unit_id", null);
            update("sender_name_snapshot", null); update("sender_designation_snapshot", null); update("sender_organization_snapshot", null);
          }}>
            <option value="CONTACT">Person / Contact</option><option value="INTERNAL_OFFICE">Internal office / department</option>
          </select>
        </div>
        {(form.sender_identity_type ?? "CONTACT") === "CONTACT" && <>
        {renderMaster(MASTER_CONFIG.find(m => m.key === "sender_type_id")!)}
        <div className="dak-field"><label htmlFor="senderContact">Sender contact</label>
          <select id="senderContact" value={String(form.sender_contact_id ?? "")}
            onChange={e => {
              const id = e.target.value || null;
              const contact = contacts.find(c => c.id === id);
              update("sender_identity_type", "CONTACT");
              update("sender_unit_id", null);
              update("sender_contact_id", id);
              if (contact) {
                update("sender_name_snapshot", contact.contact_name);
                update("sender_designation_snapshot", contact.designation ?? contact.contact_rank ?? null);
                update("sender_organization_snapshot", contact.organization ?? null);
              } else {
                update("sender_name_snapshot", null);
                update("sender_designation_snapshot", null);
                update("sender_organization_snapshot", null);
              }
            }}
            disabled={!form.sender_type_id}>
            <option value="">{form.sender_type_id ? "— Select contact —" : "— Select sender type first —"}</option>
            {contacts
              .filter(c => {
                if (!form.sender_type_id) return false;
                const selectedType = (masters.sender_type_id ?? []).find(m => m.id === form.sender_type_id);
                if (!selectedType) return false;
                const selectedName = String(selectedType.name ?? "").trim().toLowerCase();
                const contactType = String(c.contact_type ?? "").trim().toLowerCase();
                return contactType === selectedName;
              })
              .map(c => (
                <option key={c.id} value={c.id}>
                  {c.identity_scope === "INTERNAL" ? "[INTERNAL] " : ""}{c.contact_name}{c.organization ? ` — ${c.organization}` : ""} ({c.designation || c.contact_rank || c.contact_type})
                </option>
              ))
            }
          </select>
          <small>{form.sender_type_id ? "Showing contacts matching the selected sender type, including internal officers." : "Select sender type above to filter contacts."}</small>
        </div>
        </>}
        {(form.sender_identity_type ?? "CONTACT") === "INTERNAL_OFFICE" && <div className="dak-field dak-field-wide"><label htmlFor="senderOffice">Internal sender office</label>
          <select id="senderOffice" required value={String(form.sender_unit_id ?? "")} onChange={e => {
            const unit = internalOffices.find(item => item.id === e.target.value);
            update("sender_identity_type", "INTERNAL_OFFICE"); update("sender_unit_id", e.target.value || null); update("sender_contact_id", null);
            update("sender_name_snapshot", unit?.name ?? null); update("sender_designation_snapshot", unit?.unit_type ?? null); update("sender_organization_snapshot", unit?.name ?? null);
          }}>
            <option value="">— Select internal office —</option>{internalOffices.map(unit => <option key={unit.id} value={unit.id}>{unit.code ? unit.code + " — " : ""}{unit.name}</option>)}
          </select><small>Sender remains separate from the selected Office File's Pertains To identity.</small>
        </div>}
        <div className="dak-field"><label htmlFor="sender">Sender name snapshot</label>
          <input id="sender" maxLength={200} value={form.sender_name_snapshot ?? ""} onChange={e => update("sender_name_snapshot", e.target.value || null)} />
        </div>
        <div className="dak-field"><label htmlFor="designation">Sender designation snapshot</label>
          <input id="designation" maxLength={200} value={form.sender_designation_snapshot ?? ""} onChange={e => update("sender_designation_snapshot", e.target.value || null)} />
        </div>
        <div className="dak-field dak-field-wide"><label htmlFor="organization">Sender organization snapshot</label>
          <input id="organization" maxLength={250} value={form.sender_organization_snapshot ?? ""} onChange={e => update("sender_organization_snapshot", e.target.value || null)} />
        </div>
        <h3 className="dak-section-title">3. Classification & Routing</h3>
        {renderMaster(MASTER_CONFIG.find(m => m.key === "security_classification_id")!)}
        {renderMaster(MASTER_CONFIG.find(m => m.key === "language_id")!)}
        
        <div className="dak-field">
          <label htmlFor="section_id">Section / unit</label>
          <select id="section_id" value={String(form.section_id ?? "")}
            onChange={e => {
              update("section_id", e.target.value || null);
              update("office_file_id", "");
              update("category_id", "");
              update("subcategory_id", "");
            }}>
            <option value="">— Select section / unit —</option>
            {(masters.section_id ?? []).map(item => (
              <option key={item.id} value={item.id}>{masterLabel(item, "unit_name")}</option>
            ))}
          </select>
          {(masters.section_id ?? []).length === 0 && <small>No values configured. Add them under Master Data.</small>}
        </div>

        <div className="dak-field">
          <label htmlFor="category_id">Subject category</label>
          <select id="category_id" value={String(form.category_id ?? "")}
            disabled={!form.section_id}
            onChange={e => {
              update("category_id", e.target.value || null);
              update("subcategory_id", "");
            }}>
            <option value="">{form.section_id ? "— Select subject category —" : "— Select section first —"}</option>
            {categories.map(item => (
              <option key={item.id} value={item.id}>{masterLabel(item, "category_name")}</option>
            ))}
          </select>
          {form.section_id && categories.length === 0 && <small>No categories under this section yet.</small>}
        </div>

        <div className="dak-field"><label htmlFor="subcategory">Sub category</label>
          <select id="subcategory" value={String(form.subcategory_id ?? "")}
            onChange={e => update("subcategory_id", e.target.value || null)}
            disabled={!form.category_id || loadingSubcats}>
            <option value="">{loadingSubcats ? "Loading sub categories…" : (form.category_id ? "— Select sub category —" : "— Select subject category first —")}</option>
            {subcategories.map(s => <option key={s.id} value={s.id}>{(s as SubcategoryOption & { name?: string }).name ?? s.subcategory_name}</option>)}
          </select>
          <small>{form.category_id ? "Showing sub categories for the selected category." : "Select subject category above to load sub categories."}</small>
        </div>
        <div className="dak-field"><label htmlFor="officeFile">Office file (attach to file)</label>
          <select id="officeFile" value={String(form.office_file_id ?? "")}
            onChange={e => {
              const selectedFile = officeFiles.find(file => file.id === e.target.value);
              update("office_file_id", e.target.value || null);
              if (selectedFile) {
                update("section_id", selectedFile.section_id || form.section_id || null);
                update("category_id", selectedFile.category_id || null);
                update("subcategory_id", selectedFile.subcategory_id || null);
              }
            }}
            disabled={!form.section_id}>
            <option value="">
              {!form.section_id ? "— Select a section first —" : "— Not linked to a file —"}
            </option>
            {officeFiles.map(f => (
              <option key={f.id} value={f.id}>
                {f.section_name ? `[${f.section_name}] ` : ""}{f.file_number} — {f.file_title}
              </option>
            ))}
          </select>
          {officeFiles.length === 0 && form.section_id && <small>No files exist for this section yet.</small>}
          {(() => {
            const linked = officeFiles.find(item => item.id === String(form.office_file_id ?? ""));
            if (!linked) return null;
            return <small className="dak-notice">Pertains To: <strong>{linked.pertains_to_name || "Not specified"}</strong>{linked.pertains_to_rank_snapshot ? ` — ${linked.pertains_to_rank_snapshot}` : ""}{linked.pertains_to_org_snapshot ? ` — ${linked.pertains_to_org_snapshot}` : ""}. This is the linked file identity; sender details above remain separate.</small>;
          })()}
        </div>
        <h3 className="dak-section-title">3.5. Purpose & Action</h3>
        <div className="dak-field">
          <label htmlFor="purpose">Purpose *</label>
          <select id="purpose" required value={form.purpose ?? "FOR_INFORMATION"}
            onChange={e => update("purpose", e.target.value as CreateReceipt['purpose'])}>
            <option value="FOR_INFORMATION">For Information (File only)</option>
            <option value="ACTIONABLE">Actionable (Create work task)</option>
          </select>
          <small>FOR_INFORMATION: Letter goes to file only. ACTIONABLE: Creates a work task for processing.</small>
        </div>
        {renderMaster(MASTER_CONFIG.find(m => m.key === "communication_type_id")!)}
        {renderMaster(MASTER_CONFIG.find(m => m.key === "delivery_mode_id")!)}
        <div className="dak-field dak-field-full"><label htmlFor="enclosures">Enclosure details</label>
          <textarea id="enclosures" value={form.enclosure_details ?? ""} onChange={e => update("enclosure_details", e.target.value || null)} />
        </div>
        <div className="dak-field dak-field-full"><label htmlFor="remarks">Remarks</label>
          <textarea id="remarks" value={form.remarks ?? ""} onChange={e => update("remarks", e.target.value || null)} />
        </div>
        <div className="dak-form-footer">
          <button type="button" className="dak-btn" onClick={() => { setForm(emptyForm()); setFormOpen(false); setDakFiles([]); }}>Cancel</button>
          <button type="submit" className="dak-btn dak-btn-primary" disabled={busy || (masters.security_classification_id ?? []).length === 0}>
            {busy ? "Registering…" : "Register receipt"}
          </button>
        </div>
      </form>
    </section>}
    <section className="dak-panel">
      <div className="dak-panel-head">
        <div><h2>Receipt register</h2><p>{loading ? "Loading..." : `${rows.length} rows on this page · Total: ${count}`}</p></div>
        <button className="dak-btn" onClick={() => void loadRows(query, offset)} disabled={loading}>Refresh</button>
      </div>
      {loading ? <div className="dak-empty">Loading receipt records…</div> :
        rows.length === 0 ? <div className="dak-empty">No receipts found.</div> :
        <div className="dak-table-wrap"><table className="dak-table">
          <thead><tr><th>DIARY NUMBER</th><th>SUBJECT / TITLE</th><th>SENDER</th><th>RECEIVED DATE</th><th>STATUS</th><th>DETAILS</th></tr></thead>
          <tbody>{rows.map(row => <tr key={row.id}>
            <td><strong>{row.diary_number || "—"}</strong><div className="dak-muted">{row.nature_of_receipt}</div></td>
            <td><strong>{row.subject || "—"}</strong><div className="dak-muted">{row.document_title || "—"}</div></td>
            <td>{row.sender_name_snapshot || "—"}<div className="dak-muted">{row.sender_organization_snapshot || ""}</div></td>
            <td>{displayDate(row.diary_received_date || row.received_at)}</td>
            <td><span className="dak-status">{row.receipt_status || "Unknown"}</span></td>
            <td><button className="dak-link" onClick={() => void openDetails(row.id)}>Open record</button></td>
          </tr>)}</tbody>
        </table></div>}
      <div className="dak-pagination">
        <span className="dak-muted">Page size {limit}.</span>
        <div className="dak-actions">
          <button className="dak-btn" disabled={loading || offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}>Previous</button>
          <button className="dak-btn" disabled={loading || rows.length < limit} onClick={() => setOffset(offset + limit)}>Next</button>
        </div>
      </div>
    </section>
    {(selected || detailBusy) && <section className="dak-panel">
      <div className="dak-panel-head"><div><h2>Receipt details</h2><p>{detailBusy ? "Loading full record…" : selected?.diary_number}</p></div>
        <button className="dak-btn" onClick={() => { setSelected(null); setDetails(null); }}>Close details</button>
      </div>
      {detailBusy ? <div className="dak-empty">Loading…</div> : selected && <>
        <div className="dak-detail">
          {([
            ["Diary number", selected.diary_number], ["Receipt ID", selected.id],
            ["Nature", selected.nature_of_receipt], ["Document title", selected.document_title],
            ["Subject", selected.subject], ["Reference number", selected.letter_reference_number],
            ["Letter date", displayDate(selected.letter_date)], ["Received", displayDate(selected.received_at)],
            ["Diary date", displayDate(selected.diary_received_date)], ["Due date", displayDate(selected.due_date)],
            ["Sender", selected.sender_name_snapshot], ["Designation", selected.sender_designation_snapshot],
            ["Organization", selected.sender_organization_snapshot], ["Status", selected.receipt_status],
            ["Description", selected.subject_description], ["Enclosures", selected.enclosure_details],
            ["Remarks", selected.remarks], ["Created at", displayDate(selected.created_at)],
          ] as Array<[string, unknown]>).map(([label, value]) => <div className="dak-detail-item" key={label}>
            <small>{label}</small><strong>{value == null || value === "" ? "—" : String(value)}</strong>
          </div>)}
        </div>
        <div className="dak-notice">Attachments: {details?.attachments.length ?? 0}</div>
        {selected && <DakMarking receiptId={selected.id} toast={toast} />}
      </>}
    </section>}
  </div>;
}