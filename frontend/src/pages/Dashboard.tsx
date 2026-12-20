import { useEffect, useState } from 'react';
import type { DocumentRecord, PageKey } from '../types';
import { StatCard } from '../components/StatCard';
import { Badge } from '../components/Badge';
import { API_BASE_URL } from '../services/smartdmsApi';

type TaskSummary = {
  total: number; pending: number; in_progress: number; completed: number;
  awaiting_review: number; overdue: number; due_today: number; upcoming: number;
  completion_percent: number; scope: 'all' | 'assigned_to_me';
};
type ResponseMetrics = {
  questions: number; responded: number; unanswered: number;
  responded_on_time: number; responded_late: number;
  average_response_hours: number | null;
  awaiting_admin_response: number; awaiting_user_response: number;
  response_target_hours: number;
  response_target_basis: string;
  by_task: Array<{
    task_id: string; task_number?: string | number; title: string;
    assigned_to_user_id: string; assignee_name?: string | null;
    questions: number; unanswered: number; on_time: number; late: number;
    average_response_hours: number | null;
  }>;
};

export function Dashboard({ documents, go, apiOnline, token }: {
  documents: DocumentRecord[]; go: (p: PageKey) => void; apiOnline: boolean; token: string;
}) {
  const [summary, setSummary] = useState<TaskSummary | null>(null);
  const [summaryError, setSummaryError] = useState('');
  const [summaryLoading, setSummaryLoading] = useState(true);
  const [responseMetrics, setResponseMetrics] = useState<ResponseMetrics | null>(null);

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE_URL}/api/tasks/summary`, {
      headers: { Authorization: `Bearer ${token}` },
    }).then(async response => {
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(
        body && typeof body === 'object' && 'detail' in body
          ? String((body as { detail: unknown }).detail)
          : `Task summary request failed (${response.status})`
      );
      return body as TaskSummary;
    }).then(value => {
      if (active) { setSummary(value); setSummaryError(''); }
    }).catch(error => {
      if (active) {
        setSummary(null);
        setSummaryError(error instanceof Error ? error.message : 'Task summary is unavailable.');
      }
    }).finally(() => { if (active) setSummaryLoading(false); });
    return () => { active = false; };
  }, [token]);

  useEffect(() => {
    if (summary?.scope !== 'all') return;
    let active = true;
    fetch(`${API_BASE_URL}/api/tasks/response-metrics`, {
      headers: { Authorization: `Bearer ${token}` },
    }).then(async response => {
      if (!response.ok) throw new Error('Response metrics unavailable');
      return response.json() as Promise<ResponseMetrics>;
    }).then(value => { if (active) setResponseMetrics(value); })
      .catch(() => { if (active) setResponseMetrics(null); });
    return () => { active = false; };
  }, [summary?.scope, token]);

  const recent = [...documents].sort((a, b) => (b.updated_at ?? b.created_at ?? '').localeCompare(a.updated_at ?? a.created_at ?? '')).slice(0, 5);
  const fmtDate = (s?: string) => s ? new Date(s).toLocaleDateString() : '—';
  const taskValue = (key: keyof TaskSummary) => summaryLoading ? '…' : summary ? String(summary[key] ?? 0) : '—';

  return <>
    <div className="page-heading">
      <div><span className="eyebrow">SMARTDMS / OVERVIEW</span><h1>Office workspace</h1><p>Live task workload and document activity from SmartDMS.</p></div>
      <button className="button primary" onClick={() => go('Dak Register')}>＋ Register incoming dak</button>
    </div>
    <div className="stat-grid">
      <StatCard label="Repository documents" value={documents.length} sub={apiOnline ? 'Live API result' : 'Last loaded session'} icon="▧" />
      <StatCard label="Total tasks" value={taskValue('total')} sub={summary?.scope === 'all' ? 'Organisation-wide authorised view' : 'Tasks assigned to you'} icon="▤" tone="blue" />
      <StatCard label="Pending / in progress" value={summaryLoading ? '…' : summary ? summary.pending + summary.in_progress : '—'} sub={summaryError || 'Live task records'} icon="◷" tone="amber" />
      <StatCard label="Overdue tasks" value={taskValue('overdue')} sub="Incomplete tasks past due time" icon="!" tone="green" />
    </div>
    {summaryError && <div className="notice info" role="status"><b>Task metrics unavailable</b><span>{summaryError}</span></div>}
    <div className="stat-grid">
      <StatCard label="Due today" value={taskValue('due_today')} sub="Incomplete tasks due today" icon="◷" tone="amber" />
      <StatCard label="Awaiting review" value={taskValue('awaiting_review')} sub="Submitted for admin review" icon="✓" tone="blue" />
      <StatCard label="Upcoming (7 days)" value={taskValue('upcoming')} sub="Upcoming task deadlines" icon="▦" />
      <StatCard label="Completion" value={summaryLoading ? '…' : summary ? `${summary.completion_percent}%` : '—'} sub="Approved or closed / total" icon="↗" tone="green" />
    </div>
    {summary?.scope === 'all' && responseMetrics && <section className="panel response-metrics-panel">
      <div className="panel-heading"><div><h2>Response-time monitoring</h2><p>Based on task QUESTION and RESPONSE timestamps · target {responseMetrics.response_target_hours} elapsed hours</p></div><Badge tone={responseMetrics.responded_late > 0 ? 'amber' : 'green'}>{responseMetrics.responded_on_time} on time</Badge></div>
      <div className="stat-grid">
        <StatCard label="Awaiting admin response" value={responseMetrics.awaiting_admin_response} sub="Employee questions without an admin reply" icon="?" tone="amber" />
        <StatCard label="Awaiting user response" value={responseMetrics.awaiting_user_response} sub="Admin questions without an employee reply" icon="◷" tone="blue" />
        <StatCard label="Late responses" value={responseMetrics.responded_late} sub="Replies beyond the configured target" icon="!" tone="amber" />
        <StatCard label="Average response time" value={responseMetrics.average_response_hours == null ? '—' : `${responseMetrics.average_response_hours} h`} sub={`${responseMetrics.responded} questions received a reply`} icon="↗" />
      </div>
      <p className="field-help">SLA clock uses elapsed hours in IST display; weekends and holidays are not excluded. Target is configurable with SMARTDMS_RESPONSE_SLA_HOURS (default 24).</p>
      {responseMetrics.by_task.length > 0 && <div className="table-scroll"><table><thead><tr><th>TASK / ASSIGNEE</th><th>QUESTIONS</th><th>UNANSWERED</th><th>ON TIME</th><th>LATE</th><th>AVG HOURS</th></tr></thead><tbody>
        {responseMetrics.by_task.map(item => <tr key={item.task_id}>
          <td><b>{item.task_number ? `TASK-${item.task_number}` : item.title}</b><small>{item.assignee_name || item.assigned_to_user_id}</small></td>
          <td>{item.questions}</td><td>{item.unanswered}</td><td>{item.on_time}</td><td>{item.late}</td><td>{item.average_response_hours ?? '—'}</td>
        </tr>)}
      </tbody></table></div>}
    </section>}
    <div className="dashboard-grid">
      <section className="panel">
        <div className="panel-heading"><div><h2>Recently updated documents</h2><p>Records returned by the document API</p></div><button className="text-button" onClick={() => go('Documents')}>Open repository →</button></div>
        {recent.length ? <div className="table-scroll"><table><thead><tr><th>DOCUMENT</th><th>REGISTRY</th><th>CLASSIFICATION</th><th>UPDATED</th><th>STATUS</th></tr></thead><tbody>{recent.map(doc => <tr key={doc.id}><td><b>{doc.title}</b><small>{doc.description || doc.original_filename || 'Document record'}</small></td><td>{doc.registry_number}</td><td>{doc.classification ?? '—'}</td><td>{fmtDate(doc.updated_at ?? doc.created_at)}</td><td><Badge tone={doc.status === 'draft' ? 'amber' : 'green'}>{doc.status ?? 'Stored'}</Badge></td></tr>)}</tbody></table></div> : <div className="empty-state"><span>▧</span><b>No documents returned</b><p>Upload a document or check whether the API has records available.</p><button className="button secondary" onClick={() => go('Documents')}>Open documents</button></div>}
      </section>
      <section className="panel quick-panel">
        <div className="panel-heading"><div><h2>Quick actions</h2><p>Start a common office task</p></div></div>
        {[{title:'Register incoming dak',sub:'Capture sender, subject and receipt details',page:'Dak Register' as PageKey,icon:'▤',tone:'blue'},{title:'Review work tasks',sub:'Open your assigned queue or admin review queue',page:'Work Tasks' as PageKey,icon:'✓',tone:'violet'},{title:'Upload document',sub:'Add an original PDF or office file',page:'Documents' as PageKey,icon:'↑',tone:'amber'},{title:'Search documents',sub:'Search indexed content and metadata',page:'Search & OCR' as PageKey,icon:'⌕',tone:'green'}].map(item => <button className="quick-action" key={item.title} onClick={() => go(item.page)}><span className={`quick-icon ${item.tone}`}>{item.icon}</span><span><b>{item.title}</b><small>{item.sub}</small></span><i>→</i></button>)}
      </section>
    </div>
    <div className="notice info"><b>Metric definitions</b><span>Pending = ASSIGNED or ACKNOWLEDGED; in progress = IN_PROGRESS, BLOCKED or RETURNED; completed = APPROVED or CLOSED. Overdue is calculated separately from workflow status using the database clock.</span></div>
  </>;
}
