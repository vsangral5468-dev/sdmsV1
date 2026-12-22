import { useCallback, useEffect, useState } from "react";
import { API_BASE_URL } from "../services/smartdmsApi";
import type { ToastFn } from "../types";
import { FileNotes } from "./FileNotes";

type Section = { id: string; name: string };
type OfficeFile = { id: string; file_number: string; file_title: string; file_status?: string };

function getAccessToken(): string {
  return localStorage.getItem("smartdms_access_token") ?? "";
}

export function OfficeNotesWorkspace({ toast }: { toast: ToastFn }) {
  const [sections, setSections] = useState<Section[]>([]);
  const [files, setFiles] = useState<OfficeFile[]>([]);
  const [sectionId, setSectionId] = useState("");
  const [fileId, setFileId] = useState("");
  const [query, setQuery] = useState("");
  const [loadingSections, setLoadingSections] = useState(false);
  const [loadingFiles, setLoadingFiles] = useState(false);
  const [error, setError] = useState("");

  const loadSections = useCallback(async () => {
    setLoadingSections(true);
    setError("");
    try {
      const response = await fetch(`${API_BASE_URL}/api/office-notes/references/sections`, {
        headers: { Authorization: `Bearer ${getAccessToken()}` },
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "Could not load Sections.");
      setSections(body.items ?? []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load Sections.");
    } finally {
      setLoadingSections(false);
    }
  }, []);

  const loadFiles = useCallback(async (sid: string, q: string) => {
    if (!sid) {
      setFiles([]);
      return;
    }
    setLoadingFiles(true);
    setError("");
    try {
      const params = new URLSearchParams({ section_id: sid, q });
      const response = await fetch(`${API_BASE_URL}/api/office-notes/references/office-files?${params}`, {
        headers: { Authorization: `Bearer ${getAccessToken()}` },
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "Could not load Office Files.");
      setFiles(body.items ?? []);
    } catch (e) {
      setFiles([]);
      setError(e instanceof Error ? e.message : "Could not load Office Files.");
    } finally {
      setLoadingFiles(false);
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(() => loadSections());
  }, [loadSections]);

  function changeSection(next: string) {
    setSectionId(next);
    setFileId("");
    setQuery("");
    setFiles([]);
    if (next) void loadFiles(next, "");
  }

  return <div className="space-y-4">
    <section className="bg-white rounded-lg border border-gray-200 p-5">
      <h2 className="text-lg font-semibold">Office Notes — Select Office File</h2>
      <p className="text-sm text-gray-500 mt-1">Choose a Section first, then select the Office File whose Yellow and Green Notes you want to view.</p>
      {error && <div className="mt-3 rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-4">
        <div>
          <label className="block text-sm font-medium mb-1" htmlFor="notes-section">Step 1 — Select Section *</label>
          <select id="notes-section" value={sectionId} onChange={e => changeSection(e.target.value)}
            className="w-full border border-gray-300 rounded px-3 py-2" disabled={loadingSections}>
            <option value="">— Select Section —</option>
            {sections.map(section => <option key={section.id} value={section.id}>{section.name}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-sm font-medium mb-1" htmlFor="notes-file">Step 2 — Select Office File *</label>
          <select id="notes-file" value={fileId} onChange={e => setFileId(e.target.value)}
            className="w-full border border-gray-300 rounded px-3 py-2" disabled={!sectionId || loadingFiles}>
            <option value="">— Select Office File —</option>
            {files.map(file => <option key={file.id} value={file.id}>{file.file_number} — {file.file_title}</option>)}
          </select>
        </div>
      </div>
      <div className="mt-3 flex gap-2">
        <input value={query} onChange={e => setQuery(e.target.value)} disabled={!sectionId}
          onKeyDown={e => { if (e.key === "Enter") void loadFiles(sectionId, query); }}
          placeholder="Search selected Section by file number or title"
          className="flex-1 border border-gray-300 rounded px-3 py-2 disabled:bg-gray-100" />
        <button type="button" disabled={!sectionId || loadingFiles}
          onClick={() => void loadFiles(sectionId, query)}
          className="px-4 py-2 rounded border border-gray-300 disabled:opacity-50">
          {loadingFiles ? "Searching…" : "Search"}
        </button>
      </div>
      {sectionId && !loadingFiles && <p className="text-xs text-gray-500 mt-2">{files.length} registered Office File(s) found in this Section.</p>}
    </section>

    {fileId ? <FileNotes fileId={fileId} toast={toast} /> :
      <section className="bg-white rounded-lg border border-dashed border-gray-300 p-8 text-center text-gray-500">
        Select a Section and Office File to open its Notesheet.
      </section>}
  </div>;
}
