export type PageKey = 'Overview' | 'Dak Register' | 'Documents' | 'Search & OCR' | 'Drafts & Notes' | 'Office Files' | 'Approvals' | 'Dispatch' | 'Reports' | 'Users & Sections' | 'Audit Trail' | 'Work Tasks' | 'Master Data' | 'Contacts' | 'Miscellaneous Tables';

export type DocumentRecord = {
  integrity_status?: string | null;
  id: string;
  registry_number: string;
  title: string;
  description?: string | null;
  classification?: string;
  status?: string;
  created_at?: string;
  updated_at?: string;
  current_version_id?: string | null;
  original_filename?: string;
  size_bytes?: number;
};

export type ToastFn = (message: string, tone?: 'success' | 'error' | 'info') => void;

export type UserInfo = { username?: string; display_name?: string; role?: string; email?: string };

export type UploadMetadata = { registry_number: string; title: string; description?: string; classification?: string };