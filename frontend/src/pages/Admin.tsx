import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import type { ToastFn } from '../types';
import { API_BASE_URL } from '../services/smartdmsApi';
import { Badge } from '../components/Badge';

type AdminUser = {
  id: string;
  username: string;
  email?: string | null;
  display_name?: string | null;
  is_active: boolean;
  roles: string[];
};

const ROLE_OPTIONS = [
  'DAK_RECEIPT_CLERK',
  'DEALING_ASSISTANT',
  'RECORDS_OFFICER',
  'SECTION_OFFICER',
  'SYSTEM_ADMIN',
];

async function adminRequest<T>(path: string, token: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set('Authorization', `Bearer ${token}`);
  if (options.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
  const response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });
  const raw = await response.text();
  let body: unknown = null;
  if (raw) {
    try { body = JSON.parse(raw); } catch { body = raw; }
  }
  if (!response.ok) {
    const detail = typeof body === 'object' && body !== null && 'detail' in body
      ? String((body as { detail: unknown }).detail)
      : typeof body === 'string' ? body : JSON.stringify(body);
    throw new Error(`API ${response.status}${detail ? `: ${detail}` : ''}`);
  }
  return body as T;
}

export function UsersSections({ toast, token }: { toast: ToastFn; token: string }) {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [showCreate, setShowCreate] = useState(false);
  const [includeInactive, setIncludeInactive] = useState(false);
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [password, setPassword] = useState('');
  const [roleCode, setRoleCode] = useState('DEALING_ASSISTANT');

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const query = includeInactive ? '?include_inactive=true' : '';
      const result = await adminRequest<{ items?: AdminUser[] }>(`/api/admin/users${query}`, token);
      setUsers(Array.isArray(result.items) ? result.items : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load user accounts.');
      setUsers([]);
    } finally {
      setLoading(false);
    }
  }, [token, includeInactive]);

  useEffect(() => { void Promise.resolve().then(() => loadUsers()); }, [loadUsers]);

  async function createUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      await adminRequest<AdminUser>('/api/admin/users', token, {
        method: 'POST',
        body: JSON.stringify({
          username: username.trim(),
          email: email.trim(),
          display_name: displayName.trim(),
          password,
          role_code: roleCode,
        }),
      });
      setUsername(''); setEmail(''); setDisplayName(''); setPassword(''); setRoleCode('DEALING_ASSISTANT');
      setShowCreate(false);
      toast('User account created.', 'success');
      await loadUsers();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Unable to create user.', 'error');
    } finally {
      setBusy(false);
    }
  }

  return <>
    <div className="page-heading">
      <div><span className="eyebrow">ADMINISTRATION / ACCESS</span><h1>Users & sections</h1><p>Live user accounts and role assignments from SmartDMS.</p></div>
      <div className="heading-actions"><button className="button secondary" type="button" onClick={() => void loadUsers()} disabled={loading}>↻ Refresh</button><button className="button primary" type="button" onClick={() => setShowCreate(value => !value)}>＋ Add user</button></div>
    </div>

    {showCreate && <section className="panel admin-create-panel">
      <div className="panel-heading"><div><h2>Create user account</h2><p>Saved through POST /api/admin/users. The server enforces permissions and password hashing.</p></div><Badge tone="violet">New account</Badge></div>
      <form className="form-grid admin-user-form" onSubmit={createUser}>
        <label>Username <span className="required-mark">*</span><input value={username} onChange={event => setUsername(event.target.value)} minLength={3} maxLength={100} pattern="[A-Za-z0-9._-]+" required autoComplete="off" /></label>
        <label>Display name <span className="required-mark">*</span><input value={displayName} onChange={event => setDisplayName(event.target.value)} maxLength={200} required /></label>
        <label>Email <span className="required-mark">*</span><input type="email" value={email} onChange={event => setEmail(event.target.value)} maxLength={254} required /></label>
        <label>Role <span className="required-mark">*</span><select value={roleCode} onChange={event => setRoleCode(event.target.value)}>{ROLE_OPTIONS.map(role => <option key={role} value={role}>{role.replaceAll('_', ' ')}</option>)}</select></label>
        <label className="form-full">Temporary password <span className="required-mark">*</span><input type="password" value={password} onChange={event => setPassword(event.target.value)} minLength={12} maxLength={256} autoComplete="new-password" required /><small className="field-help">Use a unique strong password and share it with the employee through an approved secure channel.</small></label>
        <div className="form-actions form-full"><button className="button secondary" type="button" onClick={() => setShowCreate(false)}>Cancel</button><button className="button primary" type="submit" disabled={busy}>{busy ? 'Creating…' : 'Create account'}</button></div>
      </form>
    </section>}

    <section className="panel">
      <div className="panel-heading"><div><h2>User accounts</h2><p>Records returned by the authenticated user administration API.</p></div><Badge tone={error ? 'red' : 'green'}>{error ? 'API error' : 'Live data'}</Badge></div>
      <div className="task-filters"><label className="checkbox-inline"><input type="checkbox" checked={includeInactive} onChange={event => setIncludeInactive(event.target.checked)} /> Include inactive accounts</label><span className="result-count">{users.length} users</span></div>
      {error ? <div className="empty-state"><b>Unable to load users</b><p>{error}</p><button className="button secondary" type="button" onClick={() => void loadUsers()}>Retry</button></div> : loading ? <div className="empty-state"><b>Loading user accounts…</b></div> : users.length === 0 ? <div className="empty-state"><b>No users returned</b><p>Create a user or adjust the inactive-account filter.</p></div> : <div className="table-scroll"><table><thead><tr><th>USER</th><th>USERNAME</th><th>EMAIL</th><th>ROLES</th><th>STATUS</th></tr></thead><tbody>{users.map(user => <tr key={user.id}><td><b>{user.display_name || user.username}</b><small>{user.id}</small></td><td>{user.username}</td><td>{user.email || '—'}</td><td><div className="role-badges">{(user.roles ?? []).length ? user.roles.map(role => <Badge key={role}>{role.replaceAll('_', ' ')}</Badge>) : <Badge tone="amber">No active role</Badge>}</div></td><td><Badge tone={user.is_active ? 'green' : 'red'}>{user.is_active ? 'Active' : 'Inactive'}</Badge></td></tr>)}</tbody></table></div>}
    </section>

    <div className="two-panel-grid">
      <section className="panel"><div className="panel-heading"><div><h2>Organization directory</h2><p>Directory data must come from the approved master-data API.</p></div><Badge tone="amber">Integration pending</Badge></div><div className="empty-state compact"><p>No illustrative departments or sections are shown. We will connect this panel after confirming the live master-data endpoint contracts.</p></div></section>
      <section className="panel"><div className="panel-heading"><div><h2>Security controls</h2><p>Controls enforced or still requiring verification.</p></div></div>{['Role and permission checks are enforced by backend dependencies','User creation is permission-protected and password-hashed','Account disable and password-reset workflows need verified endpoints','Section-level data access must be verified for each workflow','Audit logging and backup/restore must be tested before LAN production'].map((item, index) => <div className="check-row" key={item}><span>{index < 2 ? '✓' : '○'}</span>{item}</div>)}</section>
    </div>
  </>;
}

export function AuditTrail({ toast }: { toast: ToastFn }) {
  return <>
    <div className="page-heading"><div><span className="eyebrow">GOVERNANCE / TRACEABILITY</span><h1>Audit trail</h1><p>Review immutable events, actor identity, timestamps and outcomes.</p></div><button className="button secondary" type="button" onClick={() => toast('A live audit-list endpoint is not present in the backend source reviewed so far.', 'info')}>↻ Check integration</button></div>
    <div className="notice warning"><b>Live audit API required</b><span>This screen intentionally does not display fabricated events. The current backend source reviewed so far contains an audit-recording helper but no confirmed read endpoint for listing audit events. We must expose a permission-protected read endpoint before showing live records.</span></div>
    <section className="panel"><div className="panel-heading"><div><h2>Recent events</h2><p>Live records will appear here after the audit read endpoint is connected.</p></div><Badge tone="amber">Not connected</Badge></div><div className="empty-state"><span>↗</span><b>No live audit records loaded</b><p>No sample events are shown. The next backend step is to expose a read-only, permission-protected audit query with paging and filtering.</p></div></section>
  </>;
}
