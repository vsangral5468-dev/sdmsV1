import { API_BASE_URL } from "./smartdmsApi";

export type OfficeAssetKind = "document_asset" | "central_document";

type OpenTicket = {
  ticket: string;
  filename: string;
  mime_type: string;
  expires_in: number;
  launch_uri: string;
};

function authToken(token?: string): string {
  const value = (token ?? "").trim() || localStorage.getItem("smartdms_access_token") || "";
  if (!value) throw new Error("Your login session is missing. Sign in again.");
  return value;
}

async function createTicket(kind: OfficeAssetKind, assetId: string, token?: string): Promise<OpenTicket> {
  const response = await fetch(
    `${API_BASE_URL}/api/office-open/ticket/${kind}/${encodeURIComponent(assetId)}`,
    { method: "POST", headers: { Authorization: `Bearer ${authToken(token)}` } },
  );
  if (!response.ok) {
    let detail = `Desktop open request failed (${response.status}).`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      // Keep the status-based message when the API does not return JSON.
    }
    throw new Error(detail);
  }
  return response.json() as Promise<OpenTicket>;
}

export async function openInDesktopOffice(
  kind: OfficeAssetKind,
  assetId: string,
  token?: string,
): Promise<string> {
  const ticket = await createTicket(kind, assetId, token);
  window.location.assign(ticket.launch_uri);
  return ticket.filename;
}

export async function downloadOfficeDocument(
  kind: OfficeAssetKind,
  assetId: string,
  token?: string,
): Promise<string> {
  const ticket = await createTicket(kind, assetId, token);
  const response = await fetch(
    `${API_BASE_URL}/api/office-open/content/${encodeURIComponent(ticket.ticket)}`,
  );
  if (!response.ok) throw new Error(`Document download failed (${response.status}).`);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = ticket.filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
  return ticket.filename;
}

export function isDesktopOfficeFile(filename: string): boolean {
  return /\.(doc|docx|xls|xlsx|ppt|pptx)$/i.test(filename);
}
