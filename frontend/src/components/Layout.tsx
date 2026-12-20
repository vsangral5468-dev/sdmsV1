import type { ReactNode } from 'react';
import type { PageKey, UserInfo } from '../types';
import { Icon } from './Icons';
import { NotificationBell } from './NotificationBell';

const groups: { label: string; items: PageKey[] }[] = [
  { label: 'WORKSPACE', items: ['Overview', 'Dak Register', 'Documents', 'Search & OCR'] },
  { label: 'NOTING & WORKFLOW', items: ['Office Files', 'Drafts & Notes', 'Work Tasks', 'Approvals', 'Dispatch', 'Reports', 'Miscellaneous Tables'] },
  { label: 'ADMINISTRATION', items: ['Contacts', 'Users & Sections', 'Audit Trail', 'Master Data'] },
];

export function Layout({ page, setPage, user, onLogout, children, mobileOpen, setMobileOpen, apiOnline, token }: { 
  page: PageKey; 
  setPage: (p: PageKey) => void; 
  user: UserInfo; 
  onLogout: () => void; 
  children: ReactNode; 
  mobileOpen: boolean; 
  setMobileOpen: (v: boolean) => void; 
  apiOnline: boolean;
  token: string;
}) {
  const role = (user.role ?? '').trim().toLowerCase();
  const isAdmin = ['admin', 'system_admin', 'super_admin'].includes(role);
  const visibleGroups = isAdmin
    ? groups
    : [
        { label: 'MY WORK', items: ['Overview', 'Work Tasks', 'Miscellaneous Tables'] as PageKey[] },
      ];

  return (
    <div className="app-shell">
      {mobileOpen && <button className="mobile-scrim" aria-label="Close navigation" onClick={() => setMobileOpen(false)} />}
      <aside className={`sidebar ${mobileOpen ? 'mobile-open' : ''}`}>
        <div className="brand">
          <span className="brand-mark">SD</span>
          <span><b>SmartDMS</b><small>OFFICE WORKSPACE</small></span>
          <button className="sidebar-close" onClick={() => setMobileOpen(false)}>×</button>
        </div>
        <div className="office-card">
          <span className="office-mark">GO</span>
          <span><b>Government Office</b><small>Private LAN workspace</small></span>
          <i className="online-dot" />
        </div>
        <nav className="side-nav">
          {visibleGroups.map(group => (
            <section key={group.label}>
              <label>{group.label}</label>
              {group.items.map(item => (
                <button 
                  key={item} 
                  className={`nav-item ${page === item ? 'active' : ''} ${item === 'Miscellaneous Tables' ? 'nav-featured' : ''}`} 
                  onClick={() => { setPage(item); setMobileOpen(false); }}
                >
                  <Icon name={item} />
                  <span>{item}</span>
                  {item === 'Miscellaneous Tables' && <span className="nav-new">NEW</span>}
                  {item === 'Approvals' && <span className="nav-count">3</span>}
                </button>
              ))}
            </section>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="secure-line">
            <Icon name="Shield" />
            <span><b>Private network</b><small>{apiOnline ? 'API connected' : 'API status unknown'}</small></span>
            <i className={apiOnline ? 'online-dot' : 'offline-dot'} />
          </div>
          <div className="user-chip">
            <span className="avatar">{(user.display_name ?? user.username ?? 'U').slice(0, 2).toUpperCase()}</span>
            <span className="user-copy">
              <b>{user.display_name ?? user.username ?? 'User'}</b>
              <small>{user.role ?? 'Authenticated user'}</small>
            </span>
            <button className="logout-mini" title="Sign out" onClick={onLogout}>↪</button>
          </div>
        </div>
      </aside>
      <main className="main-area">
        <header className="topbar">
          <button className="hamburger" onClick={() => setMobileOpen(true)}>☰</button>
          <div className="breadcrumb">SmartDMS <span>/</span> <b>{page}</b></div>
          <div className="topbar-actions">
            <NotificationBell token={token} setPage={setPage} />
            <span className={`connection-pill ${apiOnline ? 'connected' : ''}`}>
              <i />{apiOnline ? 'API connected' : 'API not confirmed'}
            </span>
            <span className="avatar small-avatar">{(user.display_name ?? user.username ?? 'U').slice(0, 2).toUpperCase()}</span>
          </div>
        </header>
        <div className="page-content">{children}</div>
        <footer className="app-footer">
          <span>SmartDMS · Government Office Document Workspace</span>
          <span>Local-first · Access-controlled · Audit-aware</span>
        </footer>
      </main>
    </div>
  );
}