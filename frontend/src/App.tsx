import { useCallback, useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import type { DocumentRecord, PageKey, ToastFn, UserInfo } from './types';
import { login, getCurrentUser, getDocuments, getHealth, refreshAccessToken, API_BASE_URL } from './services/smartdmsApi';

import { Layout } from './components/Layout';
import { Dashboard } from './pages/Dashboard';
import { DakRegister } from './pages/DakRegister';
import { Documents } from './pages/Documents';
import { SearchOCR } from './pages/SearchOCR';
import { Drafts } from './pages/Drafts';
import { Dispatch } from './pages/Dispatch';
import { Approvals } from './pages/Approvals';
import { Reports } from './pages/Reports';
import { WorkTasks } from './pages/WorkTasks';
import { UsersSections, AuditTrail } from './pages/Admin';
import { Contacts } from './pages/Contacts';
import { OfficeFiles } from './pages/OfficeFiles';
import { MasterData } from './pages/MasterData';
import { MiscellaneousTables } from './pages/MiscellaneousTables';

import './styles/tokens.css';
import './styles/layout.css';
import './styles/components.css';
import './styles/pages.css';

type ToastState = { message: string; tone: 'success' | 'error' | 'info' } | null;

export default function App() {
  const [page, setPage] = useState<PageKey>('Overview');
  const [pendingSource, setPendingSource] = useState<{ kind: 'file' | 'dak' | 'task'; id: string } | null>(null);
  const openSource = useCallback((kind: 'file' | 'dak' | 'task', id: string) => {
    setPendingSource({ kind, id });
    setPage(kind === 'file' ? 'Office Files' : kind === 'dak' ? 'Dak Register' : 'Work Tasks');
  }, []);
  const clearPendingSource = useCallback(() => setPendingSource(null), []);
  const [token, setToken] = useState(() => localStorage.getItem('smartdms_access_token') ?? '');
  const [user, setUser] = useState<UserInfo>({});
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [apiOnline, setApiOnline] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [toastState, setToastState] = useState<ToastState>(null);
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('');
  const [loginBusy, setLoginBusy] = useState(false);
  const [loginError, setLoginError] = useState('');
  
  const toast: ToastFn = useCallback((message: string, tone: 'success' | 'error' | 'info' = 'info') => {
    setToastState({ message, tone });
    window.setTimeout(() => setToastState(current => current?.message === message ? null : current), 4200);
  }, []);

  const refreshDocuments = useCallback(async (authToken = token) => {
    if (!authToken) return;
    try { 
      const docs = await getDocuments(authToken); 
      setDocuments(docs); 
      setApiOnline(true); 
    } catch (error) { 
      toast(error instanceof Error ? error.message : 'Unable to load documents.', 'error'); 
    }
  }, [token, toast]);

  useEffect(() => { 
    let active = true; 
    getHealth().then(value => { if (active) setApiOnline(value); }); 
    return () => { active = false; }; 
  }, []);

  // Keep the 15-minute access token alive while the user is active.
  // If the app receives no user activity for 15 minutes, clear the session.
  const lastActivityAt = useRef(0);
  const lastTokenRefreshAt = useRef(0);

  useEffect(() => {
    if (!token) return undefined;

    // Initialise once per signed-in session without calling impure APIs during render.
    const sessionStartedAt = Date.now();
    if (lastActivityAt.current === 0) lastActivityAt.current = sessionStartedAt;
    if (lastTokenRefreshAt.current === 0) lastTokenRefreshAt.current = sessionStartedAt;

    const markActivity = () => {
      lastActivityAt.current = Date.now();
    };
    const activityEvents: Array<keyof WindowEventMap> = [
      'pointerdown', 'keydown', 'touchstart', 'scroll', 'wheel',
    ];
    activityEvents.forEach(eventName =>
      window.addEventListener(eventName, markActivity, { passive: true })
    );

    let refreshing = false;
    const timer = window.setInterval(async () => {
      const now = Date.now();
      const idleFor = now - lastActivityAt.current;

      if (idleFor >= 15 * 60 * 1000) {
        localStorage.removeItem('smartdms_access_token');
        lastActivityAt.current = 0;
        lastTokenRefreshAt.current = 0;
        setToken('');
        setUser({});
        setDocuments([]);
        setPage('Overview');
        toast('Your session expired after 15 minutes of inactivity. Please sign in again.', 'info');
        return;
      }

      if (refreshing || now - lastTokenRefreshAt.current < 60 * 1000) return;
      refreshing = true;
      try {
        const refreshed = await refreshAccessToken(token);
        localStorage.setItem('smartdms_access_token', refreshed.access_token);
        lastTokenRefreshAt.current = Date.now();
        setToken(refreshed.access_token);
      } catch {
        // An expired/revoked token cannot be refreshed; return to sign-in.
        localStorage.removeItem('smartdms_access_token');
        lastActivityAt.current = 0;
        lastTokenRefreshAt.current = 0;
        setToken('');
        setUser({});
        setDocuments([]);
        setPage('Overview');
      } finally {
        refreshing = false;
      }
    }, 10 * 1000);

    return () => {
      window.clearInterval(timer);
      activityEvents.forEach(eventName =>
        window.removeEventListener(eventName, markActivity)
      );
    };
  }, [token, toast]);

  useEffect(() => {
    let active = true;
    const savedToken = localStorage.getItem('smartdms_access_token') ?? '';
    if (!savedToken) return () => { active = false; };

    getCurrentUser(savedToken)
      .then(async me => {
        if (!active) return;
        setUser(me);
        setToken(savedToken);
        await refreshDocuments(savedToken);
      })
      .catch(() => {
        if (!active) return;
        localStorage.removeItem('smartdms_access_token');
        setToken('');
        setUser({});
        setDocuments([]);
      });

    return () => { active = false; };
  }, [refreshDocuments]);

  const handleLogin = async (event: FormEvent) => {
    event.preventDefault(); 
    setLoginError(''); 
    setLoginBusy(true);
    try {
      const result = await login(username.trim(), password);
      const authToken = result.access_token;
      const me = await getCurrentUser(authToken);
      localStorage.setItem('smartdms_access_token', authToken); 
      setToken(authToken); 
      setUser(me); 
      setPassword('');
      await refreshDocuments(authToken);
      toast('Signed in successfully.', 'success');
    } catch (error) {
      setLoginError(error instanceof Error ? error.message : 'Login failed. Check the API and credentials.');
    } finally { 
      setLoginBusy(false); 
    }
  };

  const logout = () => { 
    localStorage.removeItem('smartdms_access_token');
    lastActivityAt.current = 0;
    lastTokenRefreshAt.current = 0;
    setToken(''); 
    setUser({}); 
    setDocuments([]); 
    setPassword(''); 
    setPage('Overview'); 
    setLoginError(''); 
    toast('Signed out.', 'info'); 
  };

  if (!token) return (
    <div className="login-shell">
      <div className="login-decoration">
        <div className="login-orbit orbit-one"/>
        <div className="login-orbit orbit-two"/>
        <div className="login-brand">
          <span className="brand-mark large">SD</span>
          <div><b>SmartDMS</b><small>OFFICE DOCUMENT WORKSPACE</small></div>
        </div>
        <div className="login-pitch">
          <span className="eyebrow">PRIVATE LAN · DOCUMENT CONTROL</span>
          <h1>Every official record.<br/><em>Accounted for.</em></h1>
          <p>A secure workspace concept for incoming dak, document repository, noting, drafting, approval and dispatch workflows.</p>
          <div className="login-feature-list">
            <span>✓ Controlled document register</span>
            <span>✓ Traceable notes and versions</span>
            <span>✓ OCR and full-text search architecture</span>
          </div>
        </div>
        <div className="login-footnote">Local-first design · No external font or CDN dependency</div>
      </div>
      <div className="login-panel">
        <form className="login-card" onSubmit={handleLogin}>
          <div className="login-mobile-brand"><span className="brand-mark">SD</span><b>SmartDMS</b></div>
          <span className="eyebrow">WELCOME BACK</span>
          <h2>Sign in to your workspace</h2>
          <p>Use your existing SmartDMS account credentials.</p>
          <label>Username<input autoComplete="username" value={username} onChange={e => setUsername(e.target.value)} required placeholder="Enter username"/></label>
          <label>Password<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required placeholder="Enter password"/></label>
          {loginError && <div className="login-error" role="alert">{loginError}</div>}
          <button className="button primary login-submit" disabled={loginBusy}>{loginBusy ? 'Signing in…' : 'Sign in securely'} <span>→</span></button>
          <div className="login-api-status"><i className={apiOnline ? 'online-dot' : 'offline-dot'}/><span>{apiOnline ? 'API endpoint responding' : 'API endpoint not confirmed'}</span></div>
          <small className="login-api-url">API: {API_BASE_URL}</small>
          <p className="login-disclaimer">This interface does not itself provide security. Authentication, permissions, file validation, audit and LAN controls must be enforced by the backend.</p>
        </form>
      </div>
      {toastState && <div className={`toast ${toastState.tone}`}>{toastState.message}</div>}
    </div>
  );

  const pageContent = () => {
    switch (page) {
      case 'Overview': return <Dashboard documents={documents} go={setPage} apiOnline={apiOnline} token={token}/>;
      case 'Dak Register': return <DakRegister toast={toast} initialReceiptId={pendingSource?.kind === 'dak' ? pendingSource.id : undefined} onSourceOpened={clearPendingSource}/>;
      case 'Approvals': return <Approvals toast={toast} onOpenSource={openSource}/>;
      case 'Master Data': return <MasterData token={token} toast={toast}/>;
      case 'Documents': return <Documents toast={toast}/>;
      case 'Search & OCR': return <SearchOCR token={token} toast={toast}/>;
      case 'Drafts & Notes': return <Drafts toast={toast} onOpenSource={openSource}/>;
      case 'Office Files': return <OfficeFiles toast={toast} initialFileId={pendingSource?.kind === 'file' ? pendingSource.id : undefined} onSourceOpened={clearPendingSource}/>;
      case 'Work Tasks': return <WorkTasks token={token} user={user} toast={toast} initialTaskId={pendingSource?.kind === 'task' ? pendingSource.id : undefined} onSourceOpened={clearPendingSource}/>;
      case 'Dispatch': return <Dispatch toast={toast}/>;
      case 'Reports': return <Reports documents={documents} toast={toast} user={user}/>;
      case 'Miscellaneous Tables': return <MiscellaneousTables token={token} user={user} toast={toast}/>;
      case 'Users & Sections': return <UsersSections toast={toast} token={token}/>;
      case 'Audit Trail': return <AuditTrail toast={toast}/>;
      case 'Contacts': return <Contacts toast={toast}/>;
      default: return <Dashboard documents={documents} go={setPage} apiOnline={apiOnline} token={token}/>;
    }
  };

  return (
    <>
      <Layout 
        page={page} 
        setPage={setPage} 
        user={user} 
        onLogout={logout} 
        mobileOpen={mobileOpen} 
        setMobileOpen={setMobileOpen} 
        apiOnline={apiOnline}
        token={token}
      >
        {pageContent()}
      </Layout>
      {toastState && (
        <div className={`toast ${toastState.tone}`} role="status">
          <span>{toastState.tone === 'success' ? '✓' : toastState.tone === 'error' ? '!' : 'i'}</span>
          {toastState.message}
          <button onClick={() => setToastState(null)} aria-label="Dismiss">×</button>
        </div>
      )}
    </>
  );
}