import { useCallback, useEffect, useMemo, useState } from 'react';
import type { FormEvent } from 'react';
import type { ToastFn, UserInfo } from '../types';
import { API_BASE_URL } from '../services/smartdmsApi';
import { Badge } from '../components/Badge';
import { uploadAndIndexFile } from '../services/uploadApi';

type StaffUser = {
  id: string;
  username: string;
  display_name?: string | null;
  email?: string | null;
  is_active?: boolean;
  roles?: string[];
};
type WorkTask = {
  id: string;
  task_number?: number | string;
  title: string;
  instructions?: string | null;
  priority?: string;
  status?: string;
  assigned_to_user_id?: string;
  assigned_by_user_id?: string;
  created_by_user_id?: string;
  office_file_id?: string | null;
  office_file_number?: string | null;
  office_file_title?: string | null;
  file_pertains_to_name?: string | null;
  task_issued_by_contact_id?: string | null;
  task_issued_by_name?: string | null;
  task_issued_by_identity_scope?: string | null;
  receipt_id?: string | null;
  due_at?: string | null;
  submitted_at?: string | null;
  reviewed_at?: string | null;
  closed_at?: string | null;
  created_at?: string;
  updated_at?: string;
  row_version?: number;
  review_parked?: boolean;
  requires_evidence?: boolean;
};
type TaskNote = {
  id: string;
  author_user_id: string;
  author_username?: string;
  note_text: string;
  note_type: 'PROGRESS' | 'QUESTION' | 'BLOCKER' | 'RESPONSE' | 'REVIEW' | string;
  created_at?: string;
};
type TaskEvent = {
  id: string;
  actor_user_id: string;
  actor_username?: string;
  event_type: string;
  from_status?: string | null;
  to_status?: string | null;
  event_details?: unknown;
  created_at?: string;
};
type TaskAttachment = {
  id: string;
  document_asset_id: string;
  original_filename?: string;
  mime_type?: string;
  file_size_bytes?: number;
  created_at?: string;
  retention_type?: string;
  attachment_category?: 'ADMIN_TASK' | 'EMPLOYEE_WORK' | 'FINAL_SUBMISSION' | 'LEGACY' | string;
  uploaded_by_username?: string;
  open_path?: string;
};
type AdminPrivateNote = {
  id: string;
  actor_user_id: string;
  actor_username?: string;
  note_text: string;
  created_at?: string;
};
type TaskSubmission = {
  id: string;
  submission_number: number;
  submitted_by_username?: string;
  completion_remarks: string;
  created_at?: string;
  review_action?: string | null;
  review_reason?: string | null;
  reviewed_at?: string | null;
  attachments?: Array<{ document_asset_id: string; original_filename?: string; mime_type?: string; open_path?: string }>;
};
type TaskDetail = WorkTask & {
  notes?: TaskNote[];
  events?: TaskEvent[];
  private_notes?: AdminPrivateNote[];
  submissions?: TaskSubmission[];
};
type ReceiptAttachment = {
  id: string;
  original_filename: string;
  mime_type?: string | null;
  file_size_bytes?: number | null;
  attachment_role?: string | null;
  uploaded_at?: string | null;
  retention_type?: string | null;
  document_asset_id?: string | null;
  open_path?: string | null;
};
type OfficeFileOption = {
  id: string;
  file_number: string;
  file_title: string;
  pertains_to_type?: string | null;
  pertains_to_contact_id?: string | null;
  pertains_to_unit_id?: string | null;
  pertains_to_name?: string | null;
  pertains_to_rank?: string | null;
  pertains_to_organization?: string | null;
};
type IssuerContactOption = {
  id: string;
  contact_name: string;
  identity_scope: 'INTERNAL' | 'EXTERNAL' | string;
  designation?: string | null;
  organization?: string | null;
};
type ReceiptOption = {
  id: string;
  diary_number: string;
  document_title?: string | null;
  subject?: string | null;
  office_file_id: string;
};
type LinkedReceipt = {
  receipt: {
    id: string;
    diary_number?: string;
    document_title?: string;
    subject?: string;
    sender_name_snapshot?: string;
    receipt_status?: string;
    office_file_id?: string;
  };
  attachments: ReceiptAttachment[];
};

async function apiRequest<T>(path: string, token: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set('Authorization', `Bearer ${token}`);
  if (options.body && !headers.has('Content-Type') && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json');
  }
  const response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });
  const text = await response.text();
  let body: unknown = null;
  if (text) {
    try { body = JSON.parse(text); } catch { body = text; }
  }
  if (!response.ok) {
    const detail = typeof body === 'object' && body !== null && 'detail' in body
      ? String((body as { detail: unknown }).detail)
      : typeof body === 'string' ? body : JSON.stringify(body);
    throw new Error(`API ${response.status}${detail ? `: ${detail}` : ''}`);
  }
  return body as T;
}

function unwrapList<T>(result: unknown): T[] {
  if (Array.isArray(result)) return result as T[];
  if (result && typeof result === 'object') {
    const value = result as { items?: unknown; results?: unknown; tasks?: unknown };
    if (Array.isArray(value.items)) return value.items as T[];
    if (Array.isArray(value.results)) return value.results as T[];
    if (Array.isArray(value.tasks)) return value.tasks as T[];
  }
  return [];
}

function formatDate(value?: string | null) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : `${date.toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })} IST`;
}
function statusTone(value?: string) {
  const status = (value ?? '').toUpperCase();
  if (['APPROVED', 'CLOSED'].includes(status)) return 'green';
  if (status === 'REJECTED') return 'red';
  if (['BLOCKED', 'RETURNED'].includes(status)) return 'red';
  if (['SUBMITTED', 'IN_PROGRESS', 'ACKNOWLEDGED'].includes(status)) return 'blue';
  if (status === 'ASSIGNED') return 'violet';
  return 'gray';
}
function priorityTone(value?: string) {
  const priority = (value ?? '').toUpperCase();
  if (priority === 'URGENT') return 'red';
  if (priority === 'HIGH') return 'amber';
  if (priority === 'LOW') return 'gray';
  return 'blue';
}

export function WorkTasks({ token, user, toast, initialTaskId, onSourceOpened }: { token: string; user: UserInfo; toast: ToastFn; initialTaskId?: string; onSourceOpened?: () => void }) {
  const [users, setUsers] = useState<StaffUser[]>([]);
  const [tasks, setTasks] = useState<WorkTask[]>([]);
  const [loadingUsers, setLoadingUsers] = useState(true);
  const [loadingTasks, setLoadingTasks] = useState(true);
  const [saving, setSaving] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [usersError, setUsersError] = useState('');
  const [tasksError, setTasksError] = useState('');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [priorityFilter, setPriorityFilter] = useState('ALL');
  const [selectedTask, setSelectedTask] = useState<WorkTask | null>(null);
  const [taskDetail, setTaskDetail] = useState<TaskDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [noteText, setNoteText] = useState('');
  const [noteType, setNoteType] = useState<TaskNote['note_type']>('PROGRESS');
  const [noteBusy, setNoteBusy] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [returnReason, setReturnReason] = useState('');
  const [completionRemarks, setCompletionRemarks] = useState('');
  const [submissionAttachmentIds, setSubmissionAttachmentIds] = useState<string[]>([]);
  const [reassignUserId, setReassignUserId] = useState('');
  const [reassignReason, setReassignReason] = useState('');
  const [reassignBusy, setReassignBusy] = useState(false);
  const [requiresEvidence, setRequiresEvidence] = useState(false);
  const [taskFiles, setTaskFiles] = useState<File[]>([]);
  const [retentionType, setRetentionType] = useState<'TEMP' | 'PERM'>('TEMP');
  const [privateNoteText, setPrivateNoteText] = useState('');
  const [privateNoteBusy, setPrivateNoteBusy] = useState(false);
  const [adminMessageText, setAdminMessageText] = useState('');
  const [adminMessageType, setAdminMessageType] = useState<'QUESTION' | 'RESPONSE'>('RESPONSE');
  const [adminMessageBusy, setAdminMessageBusy] = useState(false);
  const [taskAttachments, setTaskAttachments] = useState<TaskAttachment[]>([]);
  const [attachmentsLoading, setAttachmentsLoading] = useState(false);
  const [linkedReceipt, setLinkedReceipt] = useState<LinkedReceipt | null>(null);
  const [receiptLoading, setReceiptLoading] = useState(false);
  const [title, setTitle] = useState('');
  const [instructions, setInstructions] = useState('');
  const [assignee, setAssignee] = useState('');
  const [receiptId, setReceiptId] = useState('');
  const [officeFileId, setOfficeFileId] = useState('');
  const [taskIssuerContactId, setTaskIssuerContactId] = useState('');
  const [officeFiles, setOfficeFiles] = useState<OfficeFileOption[]>([]);
  const [issuerContacts, setIssuerContacts] = useState<IssuerContactOption[]>([]);
  const [availableReceipts, setAvailableReceipts] = useState<ReceiptOption[]>([]);
  const [fileSearch, setFileSearch] = useState('');
  const [creationOptionsLoading, setCreationOptionsLoading] = useState(false);
  const [creationOptionsError, setCreationOptionsError] = useState('');
  const [priority, setPriority] = useState('NORMAL');
  const [dueAt, setDueAt] = useState('');
  const [initialTaskFiles, setInitialTaskFiles] = useState<Array<{ file: File; retentionType: 'TEMP' | 'PERM'; indexInSearch: boolean }>>([]);

  // Resolve the signed-in Admin from the active-user list used by the assignment form.
  const currentUserId = users.find(item => item.username === user.username)?.id;
  const isAdmin = Boolean(
    ['admin', 'system_admin', 'super_admin'].includes(
      ((user as UserInfo & { role?: string; roles?: string[] }).role ?? '').toLowerCase()
    ) ||
    (user as UserInfo & { roles?: string[] }).roles?.some(role =>
      ['SYSTEM_ADMIN', 'ADMIN', 'SUPER_ADMIN'].includes(role.toUpperCase())
    )
  );

  const loadCreationOptions = useCallback(async (selectedFileId = '') => {
    setCreationOptionsLoading(true);
    setCreationOptionsError('');
    try {
      const query = selectedFileId ? `?office_file_id=${encodeURIComponent(selectedFileId)}` : '';
      const result = await apiRequest<{
        files?: OfficeFileOption[];
        contacts?: IssuerContactOption[];
        receipts?: ReceiptOption[];
      }>(`/api/tasks/creation-options${query}`, token);
      setOfficeFiles(result.files ?? []);
      setIssuerContacts(result.contacts ?? []);
      setAvailableReceipts(result.receipts ?? []);
    } catch (error) {
      setCreationOptionsError(error instanceof Error ? error.message : 'Unable to load task creation options.');
      setOfficeFiles([]);
      setIssuerContacts([]);
      setAvailableReceipts([]);
    } finally {
      setCreationOptionsLoading(false);
    }
  }, [token]);

  const loadUsers = useCallback(async () => {
    setLoadingUsers(true);
    setUsersError('');
    try {
      const result = await apiRequest<unknown>('/api/admin/users/active-users', token);
      const activeUsers = unwrapList<StaffUser>(result).filter(item => item.is_active !== false);
      setUsers(activeUsers);
      setAssignee(current => activeUsers.some(item => item.id === current) ? current : '');
    } catch (error) {
      setUsersError(error instanceof Error ? error.message : 'Unable to load users.');
    } finally {
      setLoadingUsers(false);
    }
  }, [token]);

  const loadTasks = useCallback(async (quiet = false) => {
    if (quiet) setRefreshing(true);
    else setLoadingTasks(true);
    setTasksError('');
    try {
      const result = await apiRequest<unknown>('/api/tasks', token);
      setTasks(unwrapList<WorkTask>(result));
    } catch (error) {
      setTasksError(error instanceof Error ? error.message : 'Unable to load tasks.');
      setTasks([]);
    } finally {
      setLoadingTasks(false);
      setRefreshing(false);
    }
  }, [token]);

  useEffect(() => { void Promise.resolve().then(async () => {
    await loadUsers();
    await loadTasks();
    if (isAdmin) await loadCreationOptions();
  }); }, [loadUsers, loadTasks, loadCreationOptions, isAdmin]);

  const filteredTasks = useMemo(() => {
    const query = search.trim().toLowerCase();
    return tasks.filter(task => {
      const matchesSearch = !query || [
        task.title, task.instructions, task.task_number, task.id, task.receipt_id,
        task.status, task.priority, task.assigned_to_user_id,
      ].some(value => String(value ?? '').toLowerCase().includes(query));
      const matchesStatus = statusFilter === 'ALL' || (task.status ?? '').toUpperCase() === statusFilter;
      const matchesPriority = priorityFilter === 'ALL' || (task.priority ?? '').toUpperCase() === priorityFilter;
      return matchesSearch && matchesStatus && matchesPriority;
    });
  }, [tasks, search, statusFilter, priorityFilter]);

  const activeCount = tasks.filter(task => !['CLOSED', 'APPROVED', 'REJECTED'].includes((task.status ?? '').toUpperCase())).length;
  const urgentCount = tasks.filter(task => (task.priority ?? '').toUpperCase() === 'URGENT' && !['CLOSED', 'APPROVED'].includes((task.status ?? '').toUpperCase())).length;
  const awaitingReview = tasks.filter(task => (task.status ?? '').toUpperCase() === 'SUBMITTED').length;

  async function openProtectedFile(path?: string | null) {
    if (!path) {
      toast('No file link is available for this attachment.', 'error');
      return;
    }
    try {
      const response = await fetch(`${API_BASE_URL}${path}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) throw new Error(`Unable to open file (${response.status}).`);
      const blob = await response.blob();
      const objectUrl = URL.createObjectURL(blob);
      window.open(objectUrl, '_blank', 'noopener,noreferrer');
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60_000);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Unable to open attachment.', 'error');
    }
  }

  async function openTask(task: WorkTask) {
    setSelectedTask(task);
    setTaskDetail(null);
    setNoteText('');
    setReturnReason('');
    setCompletionRemarks('');
    setSubmissionAttachmentIds([]);
    setDetailLoading(true);
    try {
      const detail = await apiRequest<TaskDetail>(`/api/tasks/${task.id}`, token);
      setTaskDetail(detail);
      setLinkedReceipt(null);
      if (detail.receipt_id) {
        setReceiptLoading(true);
        try {
          const receipt = await apiRequest<LinkedReceipt>(`/api/receipts/${encodeURIComponent(detail.receipt_id)}`, token);
          setLinkedReceipt(receipt);
        } catch (error) {
          toast(error instanceof Error ? error.message : 'Unable to load linked DAK.', 'error');
        } finally {
          setReceiptLoading(false);
        }
      }
      setAttachmentsLoading(true);
      try {
        const attachmentResult = await apiRequest<unknown>(`/api/tasks/${task.id}/attachments`, token);
        setTaskAttachments(unwrapList<TaskAttachment>(attachmentResult));
      } catch {
        setTaskAttachments([]);
      } finally {
        setAttachmentsLoading(false);
      }
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Unable to load task details.', 'error');
    } finally {
      setDetailLoading(false);
    }
  }

  // The detail opener is a local event handler; the source ID and completion callback control this one-shot effect.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!initialTaskId || loadingTasks) return;
    const match = tasks.find(task => task.id === initialTaskId);
    if (match) void openTask(match).finally(() => onSourceOpened?.());
    else {
      toast("The linked Work Task is not available in your current task list.", "error");
      onSourceOpened?.();
    }
  }, [initialTaskId, loadingTasks, tasks, onSourceOpened]);

  async function refreshSelectedTask(taskId: string) {
    const detail = await apiRequest<TaskDetail>(`/api/tasks/${taskId}`, token);
    setTaskDetail(detail);
    setSelectedTask(detail);
    setLinkedReceipt(null);
    if (detail.receipt_id) {
      setReceiptLoading(true);
      try {
        setLinkedReceipt(await apiRequest<LinkedReceipt>(`/api/receipts/${encodeURIComponent(detail.receipt_id)}`, token));
      } catch {
        setLinkedReceipt(null);
      } finally {
        setReceiptLoading(false);
      }
    }
    try {
      const attachmentResult = await apiRequest<unknown>(`/api/tasks/${taskId}/attachments`, token);
      setTaskAttachments(unwrapList<TaskAttachment>(attachmentResult));
    } catch {
      setTaskAttachments([]);
    }
    await loadTasks(true);
  }

  async function addNote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedTask || !noteText.trim()) return;
    setNoteBusy(true);
    try {
      // Create the note first; ingestion expects TASK_NOTE context ID to be this note UUID.
      const createdNote = await apiRequest<TaskNote>(`/api/tasks/${selectedTask.id}/notes`, token, {
        method: 'POST',
        body: JSON.stringify({ note_text: noteText.trim(), note_type: isAdmin ? 'PROGRESS' : noteType }),
      });

      if (taskFiles.length > 0) {
        for (const file of taskFiles) {
          await uploadAndIndexFile(file, token, 'TASK_NOTE', createdNote.id, retentionType);
        }
      }

      setNoteText(''); setTaskFiles([]);
      toast('Task note and attachments added.', 'success');
      await refreshSelectedTask(selectedTask.id);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Unable to add task note.', 'error');
    } finally {
      setNoteBusy(false);
    }
  }

  async function uploadTaskFiles(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedTask || taskFiles.length === 0) return;
    setNoteBusy(true);
    try {
      for (const file of taskFiles) {
        await uploadAndIndexFile(file, token, 'TASK', selectedTask.id, retentionType);
      }
      setTaskFiles([]);
      toast('Task attachments uploaded.', 'success');
      await refreshSelectedTask(selectedTask.id);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Unable to upload task attachments.', 'error');
    } finally {
      setNoteBusy(false);
    }
  }

  async function sendAdminMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedTask || !adminMessageText.trim()) return;
    setAdminMessageBusy(true);
    try {
      await apiRequest(`/api/tasks/${selectedTask.id}/admin-messages`, token, {
        method: 'POST',
        body: JSON.stringify({ note_text: adminMessageText.trim(), note_type: adminMessageType }),
      });
      setAdminMessageText('');
      toast('Message sent to the assigned employee.', 'success');
      await refreshSelectedTask(selectedTask.id);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Unable to send task message.', 'error');
    } finally {
      setAdminMessageBusy(false);
    }
  }

  async function addAdminPrivateNote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedTask || !privateNoteText.trim()) return;
    setPrivateNoteBusy(true);
    try {
      await apiRequest(`/api/tasks/${selectedTask.id}/admin-notes`, token, {
        method: 'POST',
        body: JSON.stringify({ note_text: privateNoteText.trim() }),
      });
      setPrivateNoteText('');
      toast('Private admin note saved.', 'success');
      await refreshSelectedTask(selectedTask.id);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Unable to save private note.', 'error');
    } finally {
      setPrivateNoteBusy(false);
    }
  }

  async function changeStatus(action: string) {
    if (!selectedTask) return;
    if (['return', 'reject'].includes(action) && !returnReason.trim()) {
      toast('Enter a reason before returning or rejecting the task.', 'error');
      return;
    }
    if (action === 'submit' && !completionRemarks.trim()) {
      toast('Enter completion remarks before submitting the task.', 'error');
      return;
    }
    if (action === 'submit' && selectedTask.requires_evidence && submissionAttachmentIds.length === 0) {
      toast('This task requires at least one supporting attachment.', 'error');
      return;
    }
    setActionBusy(true);
    try {
      await apiRequest<WorkTask>(`/api/tasks/${selectedTask.id}/status`, token, {
        method: 'POST',
        body: JSON.stringify({
          action,
          ...(['return', 'reject'].includes(action) ? { reason: returnReason.trim() } : {}),
          ...(action === 'submit' ? {
            completion_remarks: completionRemarks.trim(),
            submission_attachment_ids: submissionAttachmentIds,
          } : {}),
        }),
      });
      toast(`Task action "${action}" completed.`, 'success');
      setReturnReason('');
      setCompletionRemarks('');
      setSubmissionAttachmentIds([]);
      await refreshSelectedTask(selectedTask.id);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Task status update failed.', 'error');
    } finally {
      setActionBusy(false);
    }
  }

  function availableActions(task: WorkTask): { action: string; label: string; tone?: string }[] {
    switch ((task.status ?? '').toUpperCase()) {
      case 'ASSIGNED': return [{ action: 'acknowledge', label: 'Acknowledge' }];
      case 'ACKNOWLEDGED': return [{ action: 'start', label: 'Start work' }];
      case 'IN_PROGRESS': return [{ action: 'block', label: 'Mark blocked' }, { action: 'submit', label: 'Submit for review', tone: 'primary' }];
      case 'SUBMITTED': return isAdmin ? [
        { action: 'return', label: 'Return for changes', tone: 'secondary' },
        { action: 'reject', label: 'Reject task', tone: 'secondary' },
        { action: 'park', label: 'Park for later' },
        { action: 'approve', label: 'Approve', tone: 'primary' },
      ] : [];
      case 'BLOCKED': return isAdmin
        ? (task.review_parked ? [{ action: 'resume_review', label: 'Resume review' }] : [])
        : [{ action: 'resume', label: 'Resume work' }];
      case 'RETURNED': return [{ action: 'resubmit', label: 'Resume / resubmit' }];
      case 'APPROVED': return [{ action: 'close', label: 'Close task' }];
      default: return [];
    }
  }

  async function createTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!title.trim()) { toast('Enter a task title.', 'error'); return; }
    if (!instructions.trim()) { toast('Enter the instructions for this task.', 'error'); return; }
    if (!officeFileId) { toast('Select the Office File related to this task.', 'error'); return; }
    if (!taskIssuerContactId) { toast('Select who issued or originated this task.', 'error'); return; }
    if (!assignee) { toast('Select an active employee to assign this task.', 'error'); return; }
    const payload: Record<string, unknown> = {
      title: title.trim(),
      instructions: instructions.trim(),
      assigned_to_user_id: assignee,
      office_file_id: officeFileId,
      task_issued_by_contact_id: taskIssuerContactId,
      priority,
    };
    if (receiptId.trim()) payload.receipt_id = receiptId.trim();
    if (dueAt) payload.due_at = `${dueAt}:00+05:30`;
    payload.requires_evidence = requiresEvidence;
    setSaving(true);
    try {
      const createdTask = await apiRequest<WorkTask>('/api/tasks', token, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      const uploadFailures: string[] = [];
      for (const item of initialTaskFiles) {
        try {
          await uploadAndIndexFile(item.file, token, 'TASK', createdTask.id, item.retentionType, item.indexInSearch);
        } catch (uploadError) {
          uploadFailures.push(`${item.file.name}: ${uploadError instanceof Error ? uploadError.message : 'upload failed'}`);
        }
      }
      if (uploadFailures.length) toast(`Task created, but ${uploadFailures.length} attachment(s) failed. Open the task and upload them again.`, 'error');
      else toast(initialTaskFiles.length ? 'Task assigned with all attachments.' : 'Task assigned successfully.', 'success');
      setInitialTaskFiles([]);
      setTitle(''); setInstructions(''); setReceiptId(''); setOfficeFileId(''); setTaskIssuerContactId('');
      setFileSearch(''); setPriority('NORMAL'); setDueAt(''); setRequiresEvidence(false); setAvailableReceipts([]);
      await loadTasks(true);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Task assignment failed.', 'error');
    } finally {
      setSaving(false);
    }
  }

  const userLabel = (id?: string) => {
    if (!id) return '—';
    const found = users.find(item => item.id === id);
    return found ? `${found.display_name || found.username} (@${found.username})` : id;
  };

  return (
    <>
      <div className="page-heading">
        <div>
          <span className="eyebrow">WORK MANAGEMENT / ASSIGNMENT</span>
          <h1>Work tasks</h1>
          <p>Assign work, track status and review task records stored in SmartDMS.</p>
        </div>
        <div className="heading-actions">
          <span className="environment-chip">{user.display_name || user.username || 'Signed-in user'}</span>
          <button className="button secondary" type="button" onClick={() => { void loadUsers(); void loadTasks(true); }} disabled={refreshing || loadingTasks}>
            {refreshing ? 'Refreshing…' : '↻ Refresh'}
          </button>
        </div>
      </div>
      <div className="stat-grid task-stat-grid">
        <div className="stat-card"><div className="stat-top">Total tasks <span className="stat-icon">▤</span></div><strong>{tasks.length}</strong><small>Records returned by the task API</small></div>
        <div className="stat-card"><div className="stat-top">Open work <span className="stat-icon blue">◷</span></div><strong>{activeCount}</strong><small>Not approved or closed</small></div>
        <div className="stat-card"><div className="stat-top">Urgent open <span className="stat-icon amber">!</span></div><strong>{urgentCount}</strong><small>Requires priority attention</small></div>
        <div className="stat-card"><div className="stat-top">Awaiting review <span className="stat-icon green">✓</span></div><strong>{awaitingReview}</strong><small>Submitted tasks</small></div>
      </div>
      {isAdmin && <section className="panel task-create-panel">
        <div className="panel-heading">
          <div><h2>Task approval queue</h2><p>Submitted work awaiting an admin decision. Open a task to review its response, history and attachments.</p></div>
          <Badge tone={awaitingReview > 0 ? 'amber' : 'green'}>{awaitingReview} awaiting review</Badge>
        </div>
        {tasksError ? <div className="task-error"><span>{tasksError}</span></div> :
          tasks.filter(task => (task.status ?? '').toUpperCase() === 'SUBMITTED').length === 0 ?
            <div className="empty-state task-empty"><b>No submitted tasks awaiting review</b><p>When an employee submits assigned work, it will appear here.</p></div> :
            <div className="table-scroll"><table><thead><tr><th>TASK</th><th>ASSIGNED USER</th><th>DAK</th><th>SUBMITTED</th><th>DUE</th><th>PRIORITY</th><th>ACTION</th></tr></thead><tbody>
              {tasks.filter(task => (task.status ?? '').toUpperCase() === 'SUBMITTED').map(task => <tr key={task.id}>
                <td><b>{task.task_number ? `#${task.task_number}` : task.title}</b><small>{task.title}</small></td>
                <td>{userLabel(task.assigned_to_user_id)}</td>
                <td>{task.receipt_id || '—'}</td>
                <td>{formatDate(task.submitted_at)}</td>
                <td>{formatDate(task.due_at)}</td>
                <td><Badge tone={priorityTone(task.priority)}>{task.priority || 'NORMAL'}</Badge></td>
                <td><button className="button secondary tiny" type="button" onClick={() => void openTask(task)}>Review task</button></td>
              </tr>)}
            </tbody></table></div>}
      </section>}
      {isAdmin && <section className="panel task-create-panel">
        <div className="panel-heading">
          <div><h2>Assign a task</h2><p>Creates a record through POST /api/tasks.</p></div>
          <Badge tone="violet">New assignment</Badge>
        </div>
        <form className="task-form form-grid" onSubmit={createTask}>
          <label>Task title <span className="required-mark">*</span>
            <input value={title} onChange={event => setTitle(event.target.value)} maxLength={300} required placeholder="e.g. Review incoming correspondence" />
          </label>
          <label>Priority
            <select value={priority} onChange={event => setPriority(event.target.value)}>
              <option value="LOW">Low</option><option value="NORMAL">Normal</option><option value="HIGH">High</option><option value="URGENT">Urgent</option>
            </select>
          </label>
          <label className="form-full">Instructions <span className="required-mark">*</span>
            <textarea value={instructions} onChange={event => setInstructions(event.target.value)} rows={3} maxLength={10000} required placeholder="Describe the required work, context and expected outcome." />
          </label>
          <div className="form-full task-initial-attachments">
            <label>Initial task attachments <span className="optional-label">Optional · multiple files</span>
              <input type="file" multiple onChange={event => {
                const selected = Array.from(event.target.files ?? []);
                setInitialTaskFiles(current => [...current, ...selected.map(file => ({ file, retentionType: 'TEMP' as const, indexInSearch: true }))]);
                event.currentTarget.value = '';
              }} />
            </label>
            {initialTaskFiles.map((item, index) => <div className="task-initial-file" key={`${item.file.name}-${item.file.size}-${index}`}>
              <b>{item.file.name}</b><small>{(item.file.size / 1024 / 1024).toFixed(2)} MB</small>
              <label>Retention <select value={item.retentionType} onChange={event => setInitialTaskFiles(current => current.map((entry, i) => i === index ? { ...entry, retentionType: event.target.value as 'TEMP' | 'PERM' } : entry))}><option value="TEMP">Temporary</option><option value="PERM">Permanent</option></select></label>
              <label>Search index <select value={item.indexInSearch ? 'YES' : 'NO'} onChange={event => setInitialTaskFiles(current => current.map((entry, i) => i === index ? { ...entry, indexInSearch: event.target.value === 'YES' } : entry))}><option value="YES">Index in Search</option><option value="NO">Do not index</option></select></label>
              <button className="button secondary tiny" type="button" onClick={() => setInitialTaskFiles(current => current.filter((_, i) => i !== index))}>Remove</button>
            </div>)}
            <small className="field-help">Each file gets its own retention and search-index choice. Files are attached after the task record is created.</small>
          </div>
          <label className="form-full">Search Office Files
            <input value={fileSearch} onChange={event => setFileSearch(event.target.value)} placeholder="Search file number or subject" />
          </label>
          <label className="form-full">Related Office File <span className="required-mark">*</span>
            <select value={officeFileId} required disabled={creationOptionsLoading || !!creationOptionsError}
              onChange={event => {
                const nextId = event.target.value;
                setOfficeFileId(nextId);
                setReceiptId('');
                setAvailableReceipts([]);
                if (nextId) void loadCreationOptions(nextId);
              }}>
              <option value="">{creationOptionsLoading ? 'Loading Office Files…' : 'Select an active Office File'}</option>
              {officeFiles.filter(file => `${file.file_number} ${file.file_title}`.toLowerCase().includes(fileSearch.trim().toLowerCase())).map(file =>
                <option key={file.id} value={file.id}>{file.file_number} — {file.file_title}</option>
              )}
            </select>
            <small className="field-help">Every task must relate to an existing active Office File.</small>
          </label>
          <label className="form-full">File pertains to <span className="optional-label">Automatically from Office File</span>
            <input readOnly value={officeFiles.find(file => file.id === officeFileId)?.pertains_to_name || 'Not recorded on this Office File'} />
            <small className="field-help">This is read-only. It comes from the Pertains To information saved when the Office File was created.</small>
          </label>
          <label className="form-full">Registered DAK reference <span className="optional-label">Optional</span>
            <select value={receiptId} disabled={!officeFileId || creationOptionsLoading}
              onChange={event => setReceiptId(event.target.value)}>
              <option value="">No Reference</option>
              {availableReceipts.map(receipt => <option key={receipt.id} value={receipt.id}>
                {receipt.diary_number} — {receipt.subject || receipt.document_title || 'Registered DAK'}
              </option>)}
            </select>
            <small className="field-help">Only DAK records linked to the selected Office File are listed. No Reference keeps the Office File link.</small>
          </label>
          <label className="form-full">Task issued by <span className="required-mark">*</span>
            <select value={taskIssuerContactId} onChange={event => setTaskIssuerContactId(event.target.value)} required disabled={creationOptionsLoading || !!creationOptionsError}>
              <option value="">Select the person or organization that issued this task</option>
              <optgroup label="Internal contacts">
                {issuerContacts.filter(contact => contact.identity_scope === 'INTERNAL').map(contact =>
                  <option key={contact.id} value={contact.id}>{contact.contact_name}{contact.designation ? ` — ${contact.designation}` : ''}</option>
                )}
              </optgroup>
              <optgroup label="External contacts">
                {issuerContacts.filter(contact => contact.identity_scope !== 'INTERNAL').map(contact =>
                  <option key={contact.id} value={contact.id}>{contact.contact_name}{contact.organization ? ` — ${contact.organization}` : ''}</option>
                )}
              </optgroup>
            </select>
            <small className="field-help">Independent from the Office File's automatically populated Pertains To contact.</small>
          </label>
          <label>Assign to <span className="required-mark">*</span>
            <select value={assignee} onChange={event => setAssignee(event.target.value)} required disabled={loadingUsers || !!usersError}>
              <option value="">{loadingUsers ? 'Loading active users…' : 'Select an Admin or user'}</option>
              {users.map(item => <option key={item.id} value={item.id}>{item.display_name || item.username} — {item.username}{item.roles?.length ? ` (${item.roles.join(', ')})` : ''}{item.id === currentUserId ? ' (You)' : ''}</option>)}
            </select>
          </label>
          <label>Due date and time
            <input type="datetime-local" value={dueAt} onChange={event => setDueAt(event.target.value)} />
          </label>
          <label className="form-full" style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <input type="checkbox" checked={requiresEvidence} onChange={event => setRequiresEvidence(event.target.checked)} />
            Require supporting evidence before final submission
          </label>
          {creationOptionsError && <div className="task-error form-full"><b>Could not load Office Files or contacts</b><span>{creationOptionsError}</span><button className="button secondary tiny" type="button" onClick={() => void loadCreationOptions(officeFileId)}>Retry</button></div>}
          {usersError && <div className="task-error form-full"><b>Could not load employees</b><span>{usersError}</span><button className="button secondary tiny" type="button" onClick={() => void loadUsers()}>Retry</button></div>}
          <div className="form-actions form-full">
            <button className="button secondary" type="button" onClick={() => {
              setTitle(''); setInstructions(''); setAssignee(''); setReceiptId(''); setOfficeFileId('');
              setTaskIssuerContactId(''); setFileSearch(''); setPriority('NORMAL'); setDueAt(''); setRequiresEvidence(false); setAvailableReceipts([]); setInitialTaskFiles([]);
            }}>Clear form</button>
            <button className="button primary" type="submit" disabled={saving || loadingUsers || !!usersError || creationOptionsLoading || !!creationOptionsError || users.length === 0 || officeFiles.length === 0}>
              {saving ? 'Assigning…' : '＋ Assign task'}
            </button>
          </div>
        </form>
      </section>}
      <section className="panel task-list-panel">
        <div className="panel-heading">
          <div><h2>Task register</h2><p>Live records returned by GET /api/tasks.</p></div>
          <Badge tone={tasksError ? 'amber' : 'green'}>{tasksError ? 'API needs attention' : 'Live API'}</Badge>
        </div>
        <div className="task-filters">
          <div className="search-field"><span>⌕</span><input value={search} onChange={event => setSearch(event.target.value)} placeholder="Search title, task number, assignee or ID" /></div>
          <select value={statusFilter} onChange={event => setStatusFilter(event.target.value)} aria-label="Filter by status">
            <option value="ALL">All statuses</option>
            {['ASSIGNED','ACKNOWLEDGED','IN_PROGRESS','BLOCKED','SUBMITTED','RETURNED','APPROVED','REJECTED','CLOSED'].map(value => <option key={value} value={value}>{value.replaceAll('_', ' ')}</option>)}
          </select>
          <select value={priorityFilter} onChange={event => setPriorityFilter(event.target.value)} aria-label="Filter by priority">
            <option value="ALL">All priorities</option>{['LOW','NORMAL','HIGH','URGENT'].map(value => <option key={value} value={value}>{value}</option>)}
          </select>
          <span className="result-count">{filteredTasks.length} of {tasks.length}</span>
        </div>
        {tasksError ? (
          <div className="empty-state task-empty"><span>!</span><b>Task list API could not be loaded</b><p>{tasksError}</p><button className="button secondary" onClick={() => void loadTasks()} type="button">Retry task list</button></div>
        ) : loadingTasks ? (
          <div className="empty-state task-empty"><span>◷</span><b>Loading task register…</b></div>
        ) : filteredTasks.length === 0 ? (
          <div className="empty-state task-empty"><span>▤</span><b>{tasks.length ? 'No tasks match these filters' : 'No tasks returned yet'}</b></div>
        ) : (
          <div className="table-scroll">
            <table className="task-table">
              <thead><tr><th>TASK</th><th>ASSIGNED TO</th><th>PRIORITY</th><th>STATUS</th><th>DUE</th><th>CREATED</th><th>DETAILS</th></tr></thead>
              <tbody>{filteredTasks.map(task => (
                <tr key={task.id}>
                  <td><b>{task.task_number ? `#${task.task_number}` : task.id.slice(0, 8).toUpperCase()}</b><small>{task.title}</small></td>
                  <td>{userLabel(task.assigned_to_user_id)}</td>
                  <td><Badge tone={priorityTone(task.priority)}>{task.priority || 'NORMAL'}</Badge></td>
                  <td><Badge tone={statusTone(task.status)}>{(task.status || 'UNKNOWN').replaceAll('_', ' ')}</Badge></td>
                  <td>{formatDate(task.due_at)}</td>
                  <td>{formatDate(task.created_at)}</td>
                  <td><button className="button tiny secondary" type="button" onClick={() => void openTask(task)}>View</button></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </section>
      {selectedTask && <div className="modal-backdrop" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget) { setSelectedTask(null); setTaskDetail(null); } }}>
        <section className="modal wide task-detail-modal" role="dialog" aria-modal="true" aria-labelledby="task-detail-title">
          <div className="modal-head"><div><small>TASK RECORD</small><h2 id="task-detail-title">{selectedTask.task_number ? `#${selectedTask.task_number}` : selectedTask.id}</h2></div><button className="icon-button" type="button" onClick={() => { setSelectedTask(null); setTaskDetail(null); }} aria-label="Close task details">×</button></div>
          <div className="modal-body">
            {detailLoading ? <div className="empty-state"><b>Loading task details…</b></div> : <>
              <div className="task-detail-title"><h3>{(taskDetail ?? selectedTask).title}</h3><Badge tone={statusTone((taskDetail ?? selectedTask).status)}>{((taskDetail ?? selectedTask).status || 'UNKNOWN').replaceAll('_', ' ')}</Badge></div>
              <p className="task-instructions">{(taskDetail ?? selectedTask).instructions || 'No instructions were supplied.'}</p>
              <div className="task-detail-grid">
                <div><small>Priority</small><b><Badge tone={priorityTone((taskDetail ?? selectedTask).priority)}>{(taskDetail ?? selectedTask).priority || 'NORMAL'}</Badge></b></div>
                <div><small>Assigned to</small><b>{userLabel((taskDetail ?? selectedTask).assigned_to_user_id)}</b></div>
                <div><small>Assigned by</small><b>{userLabel((taskDetail ?? selectedTask).assigned_by_user_id)}</b></div>
                <div><small>Related Office File</small><b>{(taskDetail ?? selectedTask).office_file_number || (taskDetail ?? selectedTask).office_file_id || 'Not linked'}</b></div>
                <div><small>File pertains to</small><b>{(taskDetail ?? selectedTask).file_pertains_to_name || 'Not recorded on Office File'}</b></div>
                <div><small>Task issued by</small><b>{(taskDetail ?? selectedTask).task_issued_by_name || 'Not recorded'}</b></div>
                <div><small>DAK reference</small><b>{(taskDetail ?? selectedTask).receipt_id || 'No Reference'}</b></div>
                <div><small>Due at</small><b>{formatDate((taskDetail ?? selectedTask).due_at)}</b></div>
                <div><small>Evidence required</small><b>{(taskDetail ?? selectedTask).requires_evidence ? 'Yes' : 'No'}</b></div>
                <div><small>Created at</small><b>{formatDate((taskDetail ?? selectedTask).created_at)}</b></div>
              </div>
              <section className="panel task-detail-section">
                <div className="panel-heading"><div><h3>Workflow actions</h3></div></div>
                {availableActions(taskDetail ?? selectedTask).some(item => ['return', 'reject'].includes(item.action)) && <label>Reason for return / rejection <textarea value={returnReason} onChange={event => setReturnReason(event.target.value)} rows={2} maxLength={4000} placeholder="Explain what needs to be corrected before resubmission." /></label>}
                {availableActions(taskDetail ?? selectedTask).some(item => item.action === 'submit') && <label>Completion remarks <span className="required-mark">*</span><textarea value={completionRemarks} onChange={event => setCompletionRemarks(event.target.value)} rows={3} maxLength={10000} placeholder="Describe the work completed and the outcome for the reviewer." /></label>}
                {availableActions(taskDetail ?? selectedTask).some(item => item.action === 'submit') && <div className="task-submission-picker">
                  <b>Supporting attachments for this submission</b>
                  <small>Select the task files that should be frozen into this submission record. {((taskDetail ?? selectedTask).requires_evidence) ? 'At least one is required.' : 'Optional unless evidence is required.'}</small>
                  {taskAttachments.length === 0 ? <p className="field-help">Upload working documents below first, then select them here.</p> : taskAttachments.filter(file => file.uploaded_by_username === user.username).map(file => <label key={file.id} style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <input type="checkbox" checked={submissionAttachmentIds.includes(file.id)} onChange={event => setSubmissionAttachmentIds(current => event.target.checked ? [...current, file.id] : current.filter(id => id !== file.id))} />
                    {file.original_filename || file.document_asset_id} · {(file.attachment_category || 'TASK_ATTACHMENT').replaceAll('_', ' ')}
                  </label>)}
                </div>}
                <div className="form-actions">
                  {availableActions(taskDetail ?? selectedTask).map(item => <button key={item.action} className={`button ${item.tone === 'primary' ? 'primary' : 'secondary'}`} type="button" disabled={actionBusy} onClick={() => void changeStatus(item.action)}>{actionBusy ? 'Updating…' : item.label}</button>)}
                  {!availableActions(taskDetail ?? selectedTask).length && <span className="field-help">No further workflow action is available for this status.</span>}
                </div>
              </section>
              <section className="panel task-detail-section">
                <div className="panel-heading"><div><h3>Notes and progress</h3></div><Badge>{taskDetail?.notes?.length ?? 0} notes</Badge></div>
                {(!isAdmin || (taskDetail ?? selectedTask).assigned_to_user_id === currentUserId) && <form className="task-note-form" onSubmit={addNote}>
                  <label>Note type<select value={noteType} onChange={event => setNoteType(event.target.value as TaskNote['note_type'])}><option value="PROGRESS">Progress</option><option value="QUESTION">Question to admin</option><option value="BLOCKER">Blocker</option><option value="RESPONSE">Response</option></select></label>
                  <label>Note <textarea value={noteText} onChange={event => setNoteText(event.target.value)} rows={2} maxLength={10000} required placeholder="Record progress, a question or a blocker." /></label>
                  <label style={{ marginTop: '10px', display: 'block' }}>
                    Attachment filing
                    <select value={retentionType} onChange={event => setRetentionType(event.target.value as 'TEMP' | 'PERM')}>
                      <option value="TEMP">Temporary</option>
                      <option value="PERM">Permanent</option>
                    </select>
                  </label>
                  <label style={{ marginTop: '10px', display: 'block' }}>
                    Attach Documents
                    <input type="file" multiple onChange={event => setTaskFiles(Array.from(event.target.files || []))} style={{ display: 'block', marginTop: '5px', fontSize: '0.9rem' }} />
                    {taskFiles.length > 0 && (<ul style={{ fontSize: '0.8rem', color: '#0056b3', marginTop: '5px' }}>{taskFiles.map((f, i) => <li key={i}>📎 {f.name}</li>)}</ul>)}
                  </label>
                  <button className="button primary" type="submit" disabled={noteBusy || !noteText.trim() || ['APPROVED', 'CLOSED', 'REJECTED'].includes((taskDetail?.status ?? selectedTask.status ?? '').toUpperCase())}>{noteBusy ? 'Saving…' : 'Add note'}</button>
                </form>}
                {isAdmin && <form className="task-note-form" onSubmit={addAdminPrivateNote}>
                  <label>Personal admin note (private)
                    <textarea value={privateNoteText} onChange={event => setPrivateNoteText(event.target.value)} rows={2} maxLength={10000} placeholder="Private progress notes, reminders or working knowledge. Employees cannot see these." />
                  </label>
                  <button className="button primary" type="submit" disabled={privateNoteBusy || !privateNoteText.trim() || ['APPROVED', 'CLOSED', 'REJECTED'].includes((taskDetail?.status ?? selectedTask.status ?? '').toUpperCase())}>{privateNoteBusy ? 'Saving…' : 'Save private note'}</button>
                </form>}
                {(taskDetail?.notes?.length ?? 0) === 0 ? <div className="empty-state compact"><p>No notes recorded for this task yet.</p></div> : <div className="task-note-list">{taskDetail?.notes?.map(note => <article className="task-note-item" key={note.id}><div><b>{note.author_username || note.author_user_id}</b><Badge>{note.note_type}</Badge><small>{formatDate(note.created_at)}</small></div><p>{note.note_text}</p></article>)}</div>}
              </section>
              <section className="panel task-detail-section">
                <div className="panel-heading"><div><h3>Attach files to this task</h3></div></div>
                <form className="task-note-form" onSubmit={uploadTaskFiles}>
                  <label>Filing
                    <select value={retentionType} onChange={event => setRetentionType(event.target.value as 'TEMP' | 'PERM')}>
                      <option value="TEMP">Temporary</option>
                      <option value="PERM">Permanent</option>
                    </select>
                  </label>
                  <label>Choose files
                    <input type="file" multiple onChange={event => setTaskFiles(Array.from(event.target.files || []))} />
                  </label>
                  {taskFiles.length > 0 && <ul>{taskFiles.map((file, index) => <li key={`${file.name}-${index}`}>{file.name}</li>)}</ul>}
                  <button className="button primary" type="submit" disabled={noteBusy || taskFiles.length === 0}>{noteBusy ? 'Uploading…' : 'Upload attachments'}</button>
                </form>
              </section>
              {isAdmin && <section className="panel task-detail-section">
                <div className="panel-heading"><div><h3>Message assigned employee</h3><p>Visible to the employee and included in response-time tracking.</p></div></div>
                <form className="task-note-form" onSubmit={sendAdminMessage}>
                  <label>Message type
                    <select value={adminMessageType} onChange={event => setAdminMessageType(event.target.value as 'QUESTION' | 'RESPONSE')}>
                      <option value="RESPONSE">Response / update</option>
                      <option value="QUESTION">Request information</option>
                    </select>
                  </label>
                  <label>Message
                    <textarea value={adminMessageText} onChange={event => setAdminMessageText(event.target.value)} rows={3} maxLength={10000} required placeholder="Write a message visible to the assigned employee." />
                  </label>
                  <button className="button primary" type="submit" disabled={adminMessageBusy || !adminMessageText.trim() || ['APPROVED', 'CLOSED', 'REJECTED'].includes((taskDetail?.status ?? selectedTask.status ?? '').toUpperCase())}>{adminMessageBusy ? 'Sending…' : 'Send message'}</button>
                </form>
              </section>}
              {isAdmin && <section className="panel task-detail-section">
                <div className="panel-heading"><div><h3>Private admin notes</h3></div><Badge>{taskDetail?.private_notes?.length ?? 0}</Badge></div>
                {(taskDetail?.private_notes?.length ?? 0) === 0
                  ? <div className="empty-state compact"><p>No private notes recorded.</p></div>
                  : <div className="task-note-list">{taskDetail?.private_notes?.map(note => <article className="task-note-item" key={note.id}><div><b>{note.actor_username || note.actor_user_id}</b><Badge>PRIVATE</Badge><small>{formatDate(note.created_at)}</small></div><p>{note.note_text}</p></article>)}</div>}
              </section>}
              <section className="panel task-detail-section">
                <div className="panel-heading"><div><h3>Registered DAK / Original attachments</h3></div></div>
                {receiptLoading ? <div className="empty-state compact"><p>Loading registered DAK…</p></div>
                  : !linkedReceipt ? <div className="empty-state compact"><p>{(taskDetail ?? selectedTask).receipt_id ? 'Registered DAK details could not be loaded.' : 'This task is not linked to a registered DAK.'}</p></div>
                  : <>
                    <div className="task-detail-grid">
                      <div><small>Diary number</small><b>{linkedReceipt.receipt.diary_number || '—'}</b></div>
                      <div><small>Title</small><b>{linkedReceipt.receipt.document_title || '—'}</b></div>
                      <div><small>Subject</small><b>{linkedReceipt.receipt.subject || '—'}</b></div>
                      <div><small>Sender</small><b>{linkedReceipt.receipt.sender_name_snapshot || '—'}</b></div>
                      <div><small>Receipt status</small><b>{linkedReceipt.receipt.receipt_status || '—'}</b></div>
                      <div><small>Office File ID</small><b>{linkedReceipt.receipt.office_file_id || '—'}</b></div>
                    </div>
                    {linkedReceipt.attachments.length === 0
                      ? <div className="empty-state compact"><p>No registered DAK attachments found.</p></div>
                      : <div className="task-note-list">{linkedReceipt.attachments.map(file => <article className="task-note-item" key={file.id}>
                          <div><b>{file.original_filename}</b><small>{file.attachment_role || 'Attachment'} · {file.retention_type || 'Retention not set'} · {formatDate(file.uploaded_at)}</small></div>
                          <button type="button" className="button secondary" disabled={!file.open_path} onClick={() => openProtectedFile(file.open_path)}>Open original</button>
                        </article>)}</div>}
                  </>}
              </section>
              {isAdmin && !['APPROVED', 'CLOSED', 'REJECTED'].includes((taskDetail ?? selectedTask).status || '') && <section className="panel task-detail-section">
                <div className="panel-heading"><div><h3>Reassign task</h3><p>Reassignment is recorded in the audit history and notifies both users.</p></div></div>
                <form className="task-note-form" onSubmit={async event => {
                  event.preventDefault();
                  if (!reassignUserId || !reassignReason.trim()) return;
                  setReassignBusy(true);
                  try {
                    await apiRequest(`/api/tasks/${selectedTask.id}/reassign`, token, {
                      method: 'POST',
                      body: JSON.stringify({ assigned_to_user_id: reassignUserId, reason: reassignReason.trim() }),
                    });
                    setReassignReason('');
                    toast('Task reassigned and notifications queued.', 'success');
                    await refreshSelectedTask(selectedTask.id);
                  } catch (error) {
                    toast(error instanceof Error ? error.message : 'Unable to reassign task.', 'error');
                  } finally {
                    setReassignBusy(false);
                  }
                }}>
                  <label>New assignee
                    <select value={reassignUserId} onChange={event => setReassignUserId(event.target.value)} required>
                      <option value="">Select active user</option>
                      {users.map(item => <option key={item.id} value={item.id}>{item.display_name || item.username} (@{item.username})</option>)}
                    </select>
                  </label>
                  <label>Reason for reassignment
                    <textarea value={reassignReason} onChange={event => setReassignReason(event.target.value)} rows={2} maxLength={4000} required />
                  </label>
                  <button className="button primary" type="submit" disabled={reassignBusy || !reassignUserId || !reassignReason.trim()}>{reassignBusy ? 'Reassigning…' : 'Reassign task'}</button>
                </form>
              </section>}
              <section className="panel task-detail-section">
                <div className="panel-heading"><div><h3>Submission history</h3></div><Badge>{taskDetail?.submissions?.length ?? 0} submissions</Badge></div>
                {(taskDetail?.submissions?.length ?? 0) === 0 ? <div className="empty-state compact"><p>No completion submission has been recorded yet.</p></div> : <div className="task-note-list">{taskDetail?.submissions?.map(submission => <article className="task-note-item" key={submission.id}>
                  <div><b>Submission #{submission.submission_number}</b><Badge>{submission.review_action || 'AWAITING REVIEW'}</Badge><small>{submission.submitted_by_username || 'Employee'} · {formatDate(submission.created_at)}</small></div>
                  <p>{submission.completion_remarks}</p>
                  {submission.review_reason && <p><b>Review reason:</b> {submission.review_reason}</p>}
                  {(submission.attachments || []).map(file => <div key={file.document_asset_id}><small>📎 {file.original_filename || file.document_asset_id}</small> <button type="button" className="button tiny secondary" disabled={!file.open_path} onClick={() => openProtectedFile(file.open_path)}>Open evidence</button></div>)}
                </article>)}</div>}
              </section>
              <section className="panel task-detail-section">
                <div className="panel-heading"><div><h3>Task attachments</h3></div><Badge>{taskAttachments.length}</Badge></div>
                {attachmentsLoading ? <div className="empty-state compact"><p>Loading attachments…</p></div>
                  : taskAttachments.length === 0 ? <div className="empty-state compact"><p>No task attachments listed.</p></div>
                  : <div className="task-note-list">{taskAttachments.map(file => <article className="task-note-item" key={file.id}><div><b>{file.original_filename || file.document_asset_id}</b><small>{(file.attachment_category || 'TASK_ATTACHMENT').replaceAll('_', ' ')} · {formatDate(file.created_at)} · {file.retention_type || 'Retention not set'}</small></div><button type="button" className="button secondary" onClick={() => openProtectedFile(file.open_path || `/api/ingestion/files/${file.document_asset_id}`)}>Open file</button></article>)}</div>}
              </section>
              <section className="panel task-detail-section">
                <div className="panel-heading"><div><h3>Event history</h3></div><Badge>{taskDetail?.events?.length ?? 0} events</Badge></div>
                {(taskDetail?.events?.length ?? 0) === 0 ? <div className="empty-state compact"><p>No events were returned for this task.</p></div> : <div className="task-event-list">{taskDetail?.events?.map(item => <article className="task-event-item" key={item.id}><span className="event-marker"/><div><b>{item.event_type.replaceAll('_', ' ')}</b><small>{item.actor_username || item.actor_user_id} · {formatDate(item.created_at)}</small>{(item.from_status || item.to_status) && <p>{item.from_status || '—'} → {item.to_status || '—'}</p>}</div></article>)}</div>}
              </section>
            </>}
          </div>
        </section>
      </div>}
    </>
  );
}