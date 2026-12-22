import { useState } from "react";
import type { ToastFn } from "../types";
import { Drafts } from "./Drafts";
import { OfficeNotesWorkspace } from "./OfficeNotesWorkspace";

type WorkspaceTab = "drafts" | "notes";

export function DraftsAndNotes({ toast }: { toast: ToastFn }) {
  const [tab, setTab] = useState<WorkspaceTab>("drafts");
  return <div className="p-6 max-w-7xl mx-auto">
    <div className="mb-5">
      <h1 className="text-2xl font-bold">Drafts & Notes</h1>
      <p className="text-sm text-gray-500 mt-1">Outgoing correspondence, internal Yellow Notes and finalized Green Notes.</p>
    </div>
    <div className="flex flex-wrap gap-2 border-b border-gray-200 mb-5">
      <button type="button" onClick={() => setTab("drafts")}
        className={`px-4 py-2 text-sm font-medium border-b-2 ${tab === "drafts" ? "border-blue-600 text-blue-700" : "border-transparent text-gray-500"}`}>
        Outgoing Drafts
      </button>
      <button type="button" onClick={() => setTab("notes")}
        className={`px-4 py-2 text-sm font-medium border-b-2 ${tab === "notes" ? "border-blue-600 text-blue-700" : "border-transparent text-gray-500"}`}>
        Office Notes
      </button>
    </div>
    <div className={tab === "drafts" ? "" : "hidden"}><Drafts toast={toast} /></div>
    <div className={tab === "notes" ? "" : "hidden"}><OfficeNotesWorkspace toast={toast} /></div>
  </div>;
}
