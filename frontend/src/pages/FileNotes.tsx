import { useCallback, useEffect, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import type { ToastFn } from "../types";
import {
  addNoteVersion,
  confirmNote,
  createNote,
  downloadNoteAttachment,
  listNoteVersions,
  listNotesForFile,
  sendNote,
  uploadNoteAttachment,
  type Note,
  type NoteVersion,
} from "../services/officeNotesApi";

type Props = { fileId: string; toast: ToastFn };

const STATUS_LABEL: Record<string, string> = {
  WORKING: "Yellow · working",
  SENT: "Awaiting confirmation",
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

function formatSize(value?: number | null): string {
  if (!value || value <= 0) return "";
  if (value < 1024 * 1024) return `${Math.ceil(value / 1024)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

export function FileNotes({ fileId, toast }: Props) {
  const [notes, setNotes] = useState<Note[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [addOpen, setAddOpen] = useState(false);
  const [addForm, setAddForm] = useState({ note_title: "", content: "" });
  const [busy, setBusy] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editContent, setEditContent] = useState("");
  const [actionBusy, setActionBusy] = useState("");
  const [historyOpenId, setHistoryOpenId] = useState<string | null>(null);
  const [historyByNote, setHistoryByNote] = useState<Record<string, NoteVersion[]>>({});

  const loadNotes = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const result = await listNotesForFile(fileId);
      setNotes(result.items ?? []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load notes.");
    } finally {
      setLoading(false);
    }
  }, [fileId]);

  useEffect(() => {
    void Promise.resolve().then(() => loadNotes());
  }, [loadNotes]);

  async function submitAdd(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!addForm.content.trim()) {
      setError("Write the note content.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await createNote({
        office_file_id: fileId,
        note_type: "YELLOW",
        note_title: addForm.note_title || null,
        content: addForm.content,
      });
      toast("Yellow Note created and saved as version 1.", "success");
      setAddForm({ note_title: "", content: "" });
      setAddOpen(false);
      await loadNotes();
    } catch (e) {
      const message = e instanceof Error ? e.message : "Note could not be created.";
      setError(message);
      toast(message, "error");
    } finally {
      setBusy(false);
    }
  }

  async function saveEdit(noteId: string) {
    if (!editContent.trim()) {
      toast("Note content cannot be empty.", "error");
      return;
    }
    setActionBusy(noteId);
    try {
      await addNoteVersion(noteId, { content: editContent, change_summary: "Edited Yellow Note" });
      toast("New note version saved.", "success");
      setEditingId(null);
      setEditContent("");
      await loadNotes();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not save the edit.", "error");
    } finally {
      setActionBusy("");
    }
  }

  async function doSend(noteId: string) {
    setActionBusy(noteId);
    try {
      await sendNote(noteId);
      toast("Yellow Note submitted for confirmation.", "success");
      await loadNotes();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not submit the note.", "error");
    } finally {
      setActionBusy("");
    }
  }

  async function doConfirm(noteId: string) {
    setActionBusy(noteId);
    try {
      await confirmNote(noteId);
      toast("Note confirmed. Green Note is now read-only.", "success");
      await loadNotes();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not confirm the note.", "error");
    } finally {
      setActionBusy("");
    }
  }

  async function onUploadAttachment(noteId: string, event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setActionBusy(noteId);
    try {
      await uploadNoteAttachment(noteId, file);
      toast("Attachment uploaded and linked to this note.", "success");
      await loadNotes();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Attachment upload failed.", "error");
    } finally {
      setActionBusy("");
    }
  }

  async function onDownloadAttachment(assetId: string, filename: string) {
    try {
      await downloadNoteAttachment(assetId, filename);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Attachment download failed.", "error");
    }
  }

  async function toggleHistory(noteId: string) {
    if (historyOpenId === noteId) {
      setHistoryOpenId(null);
      return;
    }
    setHistoryOpenId(noteId);
    if (historyByNote[noteId]) return;
    try {
      const result = await listNoteVersions(noteId);
      setHistoryByNote(current => ({ ...current, [noteId]: result.items ?? [] }));
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not load note history.", "error");
    }
  }

  return <section className="dak-panel">
    <div className="dak-panel-head">
      <div>
        <h2>Office Notes ({notes.length})</h2>
        <p>Yellow Notes are editable working notes. Confirmation creates an immutable Green Note.</p>
      </div>
      <button className="dak-btn dak-btn-primary" onClick={() => setAddOpen(v => !v)}>
        {addOpen ? "Close" : "+ New Yellow Note"}
      </button>
    </div>

    {error && <div className="dak-notice dak-error" role="alert">{error}</div>}

    {addOpen && <form className="dak-form" onSubmit={submitAdd}>
      <div className="dak-field">
        <label>Note Type</label>
        <input value="Yellow Note" readOnly />
      </div>
      <div className="dak-field">
        <label htmlFor="noteTitle">Note Title (optional)</label>
        <input id="noteTitle" maxLength={500} value={addForm.note_title}
          onChange={e => setAddForm(v => ({ ...v, note_title: e.target.value }))}
          placeholder="Short title for this noting" />
      </div>
      <div className="dak-field dak-field-full">
        <label htmlFor="noteContent">Note Content *</label>
        <textarea id="noteContent" rows={12} value={addForm.content}
          onChange={e => setAddForm(v => ({ ...v, content: e.target.value }))}
          placeholder="Write the internal office noting here…" required />
      </div>
      <div className="dak-form-footer">
        <button type="button" className="dak-btn" onClick={() => setAddOpen(false)}>Cancel</button>
        <button type="submit" className="dak-btn dak-btn-primary" disabled={busy}>
          {busy ? "Saving…" : "Create Yellow Note"}
        </button>
      </div>
    </form>}

    {loading ? <div className="dak-empty">Loading notes…</div> :
      notes.length === 0 ? <div className="dak-empty">No Office Notes on this file yet. Create the first Yellow Note.</div> :
      <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
        {notes.map(note => (
          <article key={note.id} style={{
            border: "1px solid #e2e8f0", borderRadius: "8px", padding: "0.9rem 1rem",
            borderLeft: `4px solid ${STATUS_COLOR[note.note_status] ?? "#94a3b8"}`, background: "#fff",
          }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
              <strong>
                Note {note.note_number}{note.note_title ? ` — ${note.note_title}` : ""}
                <span className="dak-muted"> · {note.note_type?.toUpperCase() === "YELLOW" ? "Yellow Note" : "Green Note"}</span>
              </strong>
              <span className="dak-status">{STATUS_LABEL[note.note_status] ?? note.note_status}</span>
            </div>

            {editingId === note.id ? <>
              <textarea rows={12} value={editContent} onChange={e => setEditContent(e.target.value)}
                style={{ width: "100%", marginTop: "0.5rem" }} />
              <div className="dak-form-footer" style={{ marginTop: "0.5rem" }}>
                <button className="dak-btn" type="button" onClick={() => { setEditingId(null); setEditContent(""); }}>Cancel</button>
                <button className="dak-btn dak-btn-primary" type="button" disabled={actionBusy === note.id}
                  onClick={() => void saveEdit(note.id)}>
                  {actionBusy === note.id ? "Saving…" : "Save as New Version"}
                </button>
              </div>
            </> : <>
              <div style={{ whiteSpace: "pre-wrap", margin: "0.75rem 0", minHeight: "2rem" }}>
                {note.content_plain_text ?? "(no content)"}
              </div>
              <div className="dak-muted" style={{ fontSize: "0.8rem" }}>
                Created {displayDate(note.created_at)}{note.created_by_name ? ` by ${note.created_by_name}` : ""}
                {note.sent_at ? ` · Submitted ${displayDate(note.sent_at)}` : ""}
                {note.confirmed_at ? ` · Confirmed ${displayDate(note.confirmed_at)}` : ""}
                {note.version_number ? ` · Current v${note.version_number}` : ""}
              </div>

              {note.attachments && note.attachments.length > 0 && <div style={{ marginTop: "0.75rem" }}>
                <strong style={{ fontSize: "0.85rem" }}>Attachments ({note.attachments.length})</strong>
                <ul style={{ marginTop: "0.35rem", display: "grid", gap: "0.3rem" }}>
                  {note.attachments.map(attachment => (
                    <li key={attachment.id} style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}>
                      <span>📎 {attachment.original_filename}</span>
                      {attachment.size_bytes ? <span className="dak-muted">{formatSize(attachment.size_bytes)}</span> : null}
                      {attachment.version_number ? <span className="dak-muted">v{attachment.version_number}</span> : null}
                      <button type="button" className="dak-btn"
                        onClick={() => void onDownloadAttachment(attachment.document_asset_id, attachment.original_filename)}>
                        Download
                      </button>
                    </li>
                  ))}
                </ul>
              </div>}

              <div className="dak-form-footer" style={{ marginTop: "0.75rem" }}>
                <button type="button" className="dak-btn" onClick={() => void toggleHistory(note.id)}>
                  {historyOpenId === note.id ? "Hide Versions" : "Version History"}
                </button>
                {note.note_status === "WORKING" && <>
                  <button type="button" className="dak-btn"
                    onClick={() => { setEditingId(note.id); setEditContent(note.content_plain_text ?? ""); }}>
                    Edit
                  </button>
                  <label className="dak-btn" style={{ cursor: actionBusy === note.id ? "wait" : "pointer" }}>
                    {actionBusy === note.id ? "Uploading…" : "Attach File"}
                    <input type="file" hidden disabled={actionBusy === note.id}
                      accept=".pdf,.doc,.docx,.odt,.xls,.xlsx,.ppt,.pptx,.txt"
                      onChange={event => void onUploadAttachment(note.id, event)} />
                  </label>
                  <button type="button" className="dak-btn dak-btn-primary" disabled={actionBusy === note.id}
                    onClick={() => void doSend(note.id)}>
                    {actionBusy === note.id ? "Working…" : "Submit for Confirmation"}
                  </button>
                </>}
                {note.note_status === "SENT" && (
                  <button type="button" className="dak-btn dak-btn-primary" disabled={actionBusy === note.id}
                    onClick={() => void doConfirm(note.id)}>
                    {actionBusy === note.id ? "Working…" : "Confirm → Green Note"}
                  </button>
                )}
                {note.note_status === "CONFIRMED" && <span className="dak-muted">Green Note is finalized and read-only.</span>}
              </div>
              {historyOpenId === note.id && <div style={{ marginTop: "0.75rem", padding: "0.75rem", background: "#f8fafc", borderRadius: "6px" }}>
                <strong>Version History</strong>
                {(historyByNote[note.id] ?? []).map(version => (
                  <div key={version.id} style={{ padding: "0.5rem 0", borderBottom: "1px solid #e2e8f0" }}>
                    <b>Version {version.version_number}</b>
                    <span className="dak-muted"> · {displayDate(version.created_at)} · {version.is_finalized ? `Finalized${version.finalized_by_name ? ` by ${version.finalized_by_name}` : ""}` : `Working${version.created_by_name ? ` by ${version.created_by_name}` : ""}`}</span>
                    {version.change_summary && <div className="dak-muted">{version.change_summary}</div>}
                  </div>
                ))}
                {!historyByNote[note.id] && <span className="dak-muted">Loading version history…</span>}
              </div>}
            </>}
          </article>
        ))}
      </div>}
  </section>;
}
