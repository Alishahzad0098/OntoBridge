export const families = [
  "terms",
  "mappings",
  "relations",
  "constraints",
  "evidence",
] as const;
export type Family = (typeof families)[number];
export type RecordData = {
  id: string;
  name: string;
  description: string;
  domain: string;
  review_status: string;
  verification_status: string;
  confidence: string;
  evidence_ids: string[];
  definition?: string;
  aliases?: string[];
  semantic_type?: string;
  mapping_type?: string;
  excerpt?: string;
  source_locator?: object;
  [key: string]: unknown;
};
export type Project = {
  id: string;
  name: string;
  description: string;
  active: string | null;
};
export type Build = {
  source_ids: string[];
  workload: string[];
  domain: string;
  provider: string;
  share_passages: boolean;
  live_probe: boolean;
  chunk_limit: number;
  sample_limit: number;
};
export type Version = {
  id: string;
  number: number | null;
  status: string;
  parent_id: string | null;
  revision: number;
  digest: string | null;
  published_by: string | null;
  error: string | null;
  progress: { stage: string; detail: string; at: string }[];
  config: Build & {
    effective_workload?: { origin: string; questions: string[] };
  };
};
export type Manifest = {
  counts: Record<Family, number>;
  version: string;
  schema_version: string;
};
export type Summary = Pick<
  RecordData,
  "id" | "name" | "review_status" | "verification_status"
> & { summary: string; type: string };
export type Resolution = {
  records: Record<Family, RecordData[]>;
  truncated: boolean;
};
export type Report = {
  sample_checks: object[];
  valid: boolean;
  errors: { id: string; message: string }[];
  warnings: { id: string; message: string }[];
};
export function versionName(v: Version) {
  return v.number === null
    ? v.status[0].toUpperCase() + v.status.slice(1) + " · " + v.id.slice(0, 6)
    : "ontology_v" + v.number;
}
export function editable(v: Version) {
  return ["candidate", "draft"].includes(v.status);
}
