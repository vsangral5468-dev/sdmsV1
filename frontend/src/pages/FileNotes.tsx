import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { ToastFn } from "../types";
import {
  addNoteVersion, confirmNote, createNote, listNoteMaster, listNotesForFile, sendNote,
  type MasterItem, type Note,
} from "../services/officeNotesApi";

type Props = { fileId: string; toast: ToastFn };

const STATUS_LABEL: Record<string, string> = {
  WORKING: "Yellow · working",
  SENT: "Sent · awaiting approval",
  CONFIRMED: "Green · confirmed",
};

const STATUS_COLOR: Record<string, string> = {
  WORKING: "#d97706",
  SENT: "#2563eb",
  CONFIRMED: "#16a34a",
};

function displayDate(value?: string | null): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

export function FileNotes({ fileId, toast }: Props) {
  const [notes, setNotes] = useState<Note[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [noteTypes, setNoteTypes] = useState<MasterItem[]>([]);
  const [typesError, setTypesError] = useState("");
  const [addOpen, setAddOpen] = useState(false);
  const [addForm, setAddForm] = useState({ note_type: "", note_title: "", content: "" });
  const [busy, setBusy] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editContent, setEditContent] = useState("");
  const [actionBusy, setActionBusy] = useState("");

  const loadNotes = useCallback(async () => {
    setLoading(true); setError("");
    try {
      const result = await listNotesForFile(fileId);
      setNotes(result.items ?? []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load notes.");
    } finally { setLoading(false); }
  }, [fileId]);

  const loadTypes = useCallback(async () => {
    try {
      const result = await listNoteMaster("note-types");
      setNoteTypes(result.items ?? []);
      setTypesError("");
    } catch (e) {
      setTypesError(e instanceof Error ? e.message : "Could not load note types");
      setNoteTypes([]);
    }
  }, []);

  useEffect(() => { void Promise.resolve().then(() => loadNotes()); }, [loadNotes]);
  useEffect(() => { void Promise.resolve().then(() => loadTypes()); }, [loadTypes]);

  async function submitAdd(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!addForm.note_type) { setError("Select a note type."); return; }
    if (!addForm.content.trim()) { setError("Write the note content."); return; }
    setBusy(true); setError("");
    try {
      await createNote({
        office_file_id: fileId,
        note_type: addForm.note_type,
        note_title: addForm.note_title || null,
        content: addForm.content,
      });
      toast("Note added to the file.", "success");
      setAddForm({ note_type: "", note_title: "", content: "" });
      setAddOpen(false);
      await loadNotes();
    } catch (e) {
      const message = e instanceof Error ? e.message : "Note could not be added.";
      setError(message); toast(message, "error");
    } finally { setBusy(false); }
  }

  async function saveEdit(noteId: string) {
    if (!editContent.trim()) { toast("Note content cannot be empty.", "error"); return; }
    setActionBusy(noteId);
    try {
      await addNoteVersion(noteId, { content: editContent });
      toast("Note updated — new version saved.", "success");
      setEditingId(null); setEditContent("");
      await loadNotes();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not save the edit.", "error");
    } finally { setActionBusy(""); }
  }

  async function doSend(noteId: string) {
    setActionBusy(noteId);
    try {
      await sendNote(noteId);
      toast("Note sent for approval.", "success");
      await loadNotes();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not send the note.", "error");
    } finally { setActionBusy(""); }
  }

  async function doConfirm(noteId: string) {
    setActionBusy(noteId);
    try {
      await confirmNote(noteId);
      toast("Note confirmed and turned green.", "success");
      await loadNotes();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not confirm the note.", "error");
    } finally { setActionBusy(""); }
  }

  return <section className="dak-panel">
    <div className="dak-panel-head">
      <div><h2>Notes on this file ({notes.length})</h2><p>Stacked noting — yellow (working) → sent → green (confirmed)</p></div>
      <button className="dak-btn dak-btn-primary" onClick={() => setAddOpen(v => !v)} disabled={noteTypes.length === 0}>
        {addOpen ? "Close" : "+ Add note"}
      </button>
    </div>

    {error && <div className="dak-notice dak-error" role="alert">{error}</div>}
    {typesError && <div className="dak-notice dak-error">Note types failed to load: {typesError}</div>}
    {noteTypes.length === 0 && !typesError &&
      <div className="dak-notice">No note types configured. Add them under Master Data → Note Types, then refresh.</div>}

    {addOpen && <form className="dak-form" onSubmit={submitAdd}>
      <div className="dak-field"><label htmlFor="noteType">Note type *</label>
        <select id="noteType" required value={addForm.note_type}
          onChange={e => setAddForm(f => ({ ...f, note_type: e.target.value }))}>
          <option value="">— Select note type —</option>
          {noteTypes.map(t => <option key={t.id} value={t.name}>{t.name}</option>)}
        </select>
      </div>
      <div className="dak-field"><label htmlFor="noteTitle">Note title (optional)</label>
        <input id="noteTitle" maxLength={500} value={addForm.note_title}
          onChange={e => setAddForm(f => ({ ...f, note_title: e.target.value }))} placeholder="Optional short title"/>
      </div>
      <div className="dak-field dak-field-full"><label htmlFor="noteContent">Note content *</label>
        <textarea id="noteContent" rows={5} value={addForm.content}
          onChange={e => setAddForm(f => ({ ...f, content: e.target.value }))} placeholder="Write the note…"/>
      </div>
      <div className="dak-form-footer">
        <button type="button" className="dak-btn" onClick={() => setAddOpen(false)}>Cancel</button>
        <button type="submit" className="dak-btn dak-btn-primary" disabled={busy}>{busy ? "Adding…" : "Add note"}</button>
      </div>
    </form>}

    {loading ? <div className="dak-empty">Loading notes…</div> :
      notes.length === 0 ? <div className="dak-empty">No notes on this file yet. Add the first note.</div> :
      <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
        {notes.map(note => (
          <div key={note.id}
            style={{
              border: "1px solid #e2e8f0", borderRadius: "8px", padding: "0.9rem 1rem",
              borderLeft: `4px solid ${STATUS_COLOR[note.note_status] ?? "#94a3b8"}`, background: "#fff",
            }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
              <strong>Note {note.note_number}{note.note_title ? ` — ${note.note_title}` : ""}
                <span className="dak-muted"> · {note.note_type}</span>
              </strong>
              <span className="dak-status">{STATUS_LABEL[note.note_status] ?? note.note_status}</span>
            </div>

            {editingId === note.id ? <>
              <textarea rows={5} value={editContent} onChange={e => setEditContent(e.target.value)}
                style={{ width: "100%", marginTop: "0.5rem" }} />
              <div className="dak-form-footer" style={{ marginTop: "0.5rem" }}>
                <button className="dak-btn" onClick={() => { setEditingId(null); setEditContent(""); }}>Cancel</button>
                <button className="dak-btn dak-btn-primary" disabled={actionBusy === note.id} onClick={() => void saveEdit(note.id)}>
                  {actionBusy === note.id ? "Saving…" : "Save as new version"}
                </button>
              </div>
            </> : <>
              <p style={{ whiteSpace: "pre-wrap", margin: "0.5rem 0" }}>{note.content_plain_text ?? "(no content)"}</p>
              <div className="dak-muted" style={{ fontSize: "0.8rem" }}>
                Created {displayDate(note.created_at)}
                {note.sent_at ? ` · Sent ${displayDate(note.sent_at)}` : ""}
                {note.confirmed_at ? ` · Confirmed ${displayDate(note.confirmed_at)}` : ""}
                {note.version_number ? ` · v${note.version_number}` : ""}
              </div>
              <div className="dak-form-footer" style={{ marginTop: "0.5rem" }}>
                {note.note_status === "WORKING" && <>
                  <button className="dak-btn" onClick={() => { setEditingId(note.id); setEditContent(note.content_plain_text ?? ""); }}>Edit</button>
                  <button className="dak-btn dak-btn-primary" disabled={actionBusy === note.id} onClick={() => void doSend(note.id)}>
                    {actionBusy === note.id ? "Working…" : "Send for approval"}
                  </button>
                </>}
                {note.note_status === "SENT" && (
                  <button className="dak-btn dak-btn-primary" disabled={actionBusy === note.id} onClick={() => void doConfirm(note.id)}>
                    {actionBusy === note.id ? "Working…" : "Approve → Green"}
                  </button>
                )}
                {note.note_status === "CONFIRMED" && <span className="dak-muted">Confirmed — read-only.</span>}
              </div>
            </>}
          </div>
        ))}
      </div>}
  </section>;
}