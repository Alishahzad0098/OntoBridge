export interface User {
  id: string;
  name: string;
  email: string;
}
export interface Workspace {
  id: string;
  name: string;
  record_limit: number;
  chunk_size: number;
}
export interface Source {
  id: string;
  name: string;
  kind: string;
  adapter: string;
  created: number;
  status: string;
}
export interface Job {
  id: string;
  source_id: string | null;
  name: string;
  action: string;
  status: string;
  error?: string;
  started: number;
  finished: number | null;
}
export interface Stats {
  databases: number;
  documents: number;
  snapshots: number;
  jobs: number;
  completed: number;
  failed: number;
  processing: number;
}
export interface Snapshot {
  source_name: string;
  schema_info: object;
  metadata: object;
  structured_records: {
    values: Record<string, unknown>;
    references: object[];
  }[];
  extracted_text: string;
  text_chunks: { text: string; references: object[] }[];
  processed_at: string;
}
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const form = body instanceof FormData;
  const response = await fetch("/api" + path, {
    method,
    credentials: "same-origin",
    headers: body && !form ? { "Content-Type": "application/json" } : undefined,
    body: body === undefined ? undefined : form ? body : JSON.stringify(body),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    if (response.status === 401 && !["/auth/login", "/users/me"].includes(path))
      window.dispatchEvent(new Event("session-ended"));
    throw new ApiError(response.status, data.detail || "Request failed.");
  }
  return response.status === 204 ? (undefined as T) : response.json();
}
export const formats = [
  "pdf",
  "docx",
  "txt",
  "csv",
  "xlsx",
  "json",
  "xml",
  "html",
  "md",
  "png",
  "jpg",
  "jpeg",
];
export const accept = formats.map((x) => "." + x).join(",");
export function jobLabel(status: string) {
  return (
    (
      {
        processing: "Processing",
        ready: "Ready",
        completed: "Completed",
        failed: "Failed",
        duplicate: "Duplicate",
      } as Record<string, string>
    )[status] || status
  );
}
export function date(seconds: number) {
  return new Date(seconds * 1000).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
