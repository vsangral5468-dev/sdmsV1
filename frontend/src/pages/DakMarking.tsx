import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { ToastFn } from "../types";
import {
  getMarkingLookups, listMovements, markReceipt,
  type MarkingLookups, type Movement,
} from "../services/markingApi";
import { listActiveUsers, type UserOption } from "../services/smartdmsApi";
import "./dak/DakRegister.css";

type Props = { receiptId: string; toast: ToastFn };

type FormState = {
  to_post_id: string;
  assigned_to_user_id: string;
  action_id: string;
  priority_id: string;
  instructions: string;
  due_at: string;
};

const emptyForm = (): FormState => ({
  to_post_id: "",
  assigned_to_user_id: "",
  action_id: "",
  priority_id: "",
  instructions: "",
  due_at: "",
});

function displayDate(value?: string | null): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

export function DakMarking({ receiptId, toast }: Props) {
  const [lookups, setLookups] = useState<MarkingLookups>({ posts: [], actions: [], priorities: [] });
  const [users, setUsers] = useState<UserOption[]>([]);
  const [movements, setMovements] = useState<Movement[]>([]);
  const [form, setForm] = useState<FormState>(emptyForm());
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const loadAll = useCallback(async () => {
    if (!receiptId) return;
    setLoading(true);
    setError("");
    try {
      const [lk, mv, userList] = await Promise.all([
        getMarkingLookups(), 
        listMovements(receiptId),
        listActiveUsers()
      ]);
      setLookups(lk);
      setMovements(mv.items ?? []);
      setUsers(userList.items ?? []);
    } catch (e) {
      const message = e instanceof Error ? e.message : "Could not load marking data.";
      setError(message);
      toast(message, "error");
    } finally {
      setLoading(false);
    }
  }, [receiptId, toast]);

  useEffect(() => { void Promise.resolve().then(() => loadAll()); }, [loadAll]);

  const ready = lookups.posts.length > 0 && users.length > 0 && lookups.actions.length > 0 && lookups.priorities.length > 0;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form.to_post_id || !form.assigned_to_user_id || !form.action_id || !form.priority_id) {
      setError("Select a post, a user, a marking action, and a priority.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await markReceipt(receiptId, [{
        to_post_id: form.to_post_id,
        assigned_to_user_id: form.assigned_to_user_id,
        action_id: form.action_id,
        priority_id: form.priority_id,
        instructions: form.instructions.trim() || null,
        due_at: form.due_at ? new Date(form.due_at).toISOString() : null,
      }]);
      toast("Work assigned successfully.", "success");
      setForm(emptyForm());
      const mv = await listMovements(receiptId);
      setMovements(mv.items ?? []);
    } catch (e) {
      const message = e instanceof Error ? e.message : "Assignment failed.";
      setError(message);
      toast(message, "error");
    } finally {
      setBusy(false);
    }
  }

  return <section className="dak-panel">
    <div className="dak-panel-head">
      <div>
        <h2>Mark / assign work</h2>
        <p>Assign this dak to a post and a specific user with instructions.</p>
      </div>
      <button className="dak-btn" onClick={() => void loadAll()} disabled={loading}>Refresh</button>
    </div>

    {error && <div className="dak-notice dak-error" role="alert">{error}</div>}

    {!loading && !ready && <div className="dak-notice">
      Marking is unavailable until configuration exists:
      {lookups.posts.length === 0 && " create a post (Organization module);"}
      {users.length === 0 && " no active users found;"}
      {lookups.actions.length === 0 && " add Workflow Actions (Master Data);"}
      {lookups.priorities.length === 0 && " add Priority Levels (Master Data)."}
    </div>}

    <form className="dak-form" onSubmit={submit}>
      <div className="dak-field">
        <label htmlFor="markPost">Assign to Post (Seat) *</label>
        <select id="markPost" required value={form.to_post_id}
          onChange={e => setForm(f => ({ ...f, to_post_id: e.target.value }))}>
          <option value="">— Select post —</option>
          {lookups.posts.map(p => <option key={p.id} value={p.id}>{p.post_name} ({p.post_code})</option>)}
        </select>
      </div>

      <div className="dak-field">
        <label htmlFor="markUser">Assign to User (Officer) *</label>
        <select id="markUser" required value={form.assigned_to_user_id}
          onChange={e => setForm(f => ({ ...f, assigned_to_user_id: e.target.value }))}>
          <option value="">— Select user —</option>
          {users.map(u => <option key={u.id} value={u.id}>{u.username}</option>)}
        </select>
      </div>

      <div className="dak-field">
        <label htmlFor="markAction">Marking action *</label>
        <select id="markAction" required value={form.action_id}
          onChange={e => setForm(f => ({ ...f, action_id: e.target.value }))}>
          <option value="">— Select action —</option>
          {lookups.actions.map(a => <option key={a.id} value={a.id}>{a.action_name}</option>)}
        </select>
      </div>

      <div className="dak-field">
        <label htmlFor="markPriority">Priority *</label>
        <select id="markPriority" required value={form.priority_id}
          onChange={e => setForm(f => ({ ...f, priority_id: e.target.value }))}>
          <option value="">— Select priority —</option>
          {lookups.priorities.map(p => <option key={p.id} value={p.id}>{p.priority_name}</option>)}
        </select>
      </div>

      <div className="dak-field">
        <label htmlFor="markDue">Due date / time</label>
        <input id="markDue" type="datetime-local" value={form.due_at}
          onChange={e => setForm(f => ({ ...f, due_at: e.target.value }))} />
      </div>

      <div className="dak-field dak-field-full">
        <label htmlFor="markInstructions">Instructions / note to the officer *</label>
        <textarea id="markInstructions" rows={3} required maxLength={4000}
          value={form.instructions}
          onChange={e => setForm(f => ({ ...f, instructions: e.target.value }))}
          placeholder="e.g. Please verify the enclosure and prepare a reply for approval." />
      </div>

      <div className="dak-form-footer">
        <button type="submit" className="dak-btn dak-btn-primary"
          disabled={busy || loading || !ready || !form.instructions.trim()}>
          {busy ? "Assigning…" : "Assign work"}
        </button>
      </div>
    </form>

    <div className="dak-panel-head">
      <div><h3>Marking history ({movements.length})</h3><p>Every assignment is recorded against this dak.</p></div>
    </div>

    {movements.length === 0 ? <div className="dak-empty">No assignments yet.</div> : (
      <div className="dak-table-wrap">
        <table className="dak-table">
          <thead>
            <tr><th>POST</th><th>ACTION</th><th>PRIORITY</th><th>INSTRUCTIONS</th><th>DUE</th><th>STATUS</th></tr>
          </thead>
          <tbody>
            {movements.map(m => <tr key={m.id}>
              <td><strong>{m.to_post_name || "—"}</strong></td>
              <td>{m.action_name || "—"}</td>
              <td>{m.priority_name || "—"}</td>
              <td style={{ whiteSpace: "pre-wrap" }}>{m.instructions || "—"}</td>
              <td>{displayDate(m.due_at)}</td>
              <td><span className="dak-status">{m.movement_status || "Unknown"}</span></td>
            </tr>)}
          </tbody>
        </table>
      </div>
    )}
  </section>;
}