const API_BASE = import.meta.env.VITE_API_BASE ?? "http://127.0.0.1:8000";

async function jsonFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!r.ok) {
    const t = await r.text();
    throw new Error(t || `${r.status} ${r.statusText}`);
  }
  return r.json() as Promise<T>;
}

export interface District {
  id: string;
  state_code: string;
  district_code: string;
  district_name: string;
}

export interface DistrictLatestScanSummary {
  district_id: string;
  district_code: string;
  district_name: string;
  run_id: string | null;
  model_version: string | null;
  run_created_at: string | null;
  run_completed_at: string | null;
  changes_total: number;
  by_change_type: Record<string, number>;
  by_status: Record<string, number>;
}

export interface OverviewResponse {
  districts: DistrictLatestScanSummary[];
}

export interface DetectionRun {
  id: string;
  district_id: string;
  status: string;
  model_version: string | null;
  stats: Record<string, unknown> | null;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface DetectResponse {
  run_id: string;
  status: string;
  stats: Record<string, unknown>;
}

export interface ChangeListItem {
  log_id: string;
  district_id: string;
  district_code: string;
  district_name: string;
  property_id: string | null;
  detection_run_id: string | null;
  change_type: string;
  confidence_score: number | null;
  change_detection_status: string;
  image_source: string | null;
  model_version: string | null;
  record_update_date: string;
  change_note: string | null;
  constraint_violations: Record<string, unknown>[] | null;
}

export interface ChangeListResponse {
  items: ChangeListItem[];
  total: number;
}

/** GeoJSON geometries + map bbox from `GET /change-events/{log_id}/review-visuals`. */
export interface ChangeReviewVisuals {
  log_id: string;
  before_geometry: Record<string, unknown> | null;
  after_geometry: Record<string, unknown> | null;
  bbox: [number, number, number, number] | null;
}

export function getOverview() {
  return jsonFetch<OverviewResponse>("/overview/latest-scans");
}

export function listDistricts() {
  return jsonFetch<District[]>("/districts/");
}

export function listRunsHistory(params?: { district_id?: string; limit?: number }) {
  const q = new URLSearchParams();
  if (params?.district_id) q.set("district_id", params.district_id);
  if (params?.limit) q.set("limit", String(params.limit));
  const s = q.toString();
  return jsonFetch<DetectionRun[]>(`/runs/history${s ? `?${s}` : ""}`);
}

/** Runs vector snapshot diff for a district (`POST /runs/detect`). */
export function startDetectRun(params: { district_id: string; model_version?: string }) {
  return jsonFetch<DetectResponse>("/runs/detect", {
    method: "POST",
    body: JSON.stringify({
      district_id: params.district_id,
      model_version: params.model_version ?? "vector-symdiff-v1",
    }),
  });
}

export function listChanges(params: {
  district_id?: string;
  change_detection_status?: string;
  image_source?: string;
  min_confidence?: number;
  max_confidence?: number;
  offset?: number;
  limit?: number;
}) {
  const q = new URLSearchParams();
  if (params.district_id) q.set("district_id", params.district_id);
  if (params.change_detection_status) q.set("change_detection_status", params.change_detection_status);
  if (params.image_source) q.set("image_source", params.image_source);
  if (params.min_confidence != null) q.set("min_confidence", String(params.min_confidence));
  if (params.max_confidence != null) q.set("max_confidence", String(params.max_confidence));
  if (params.offset != null) q.set("offset", String(params.offset));
  if (params.limit != null) q.set("limit", String(params.limit));
  return jsonFetch<ChangeListResponse>(`/change-events/list?${q.toString()}`);
}

export function fetchChangeReviewVisuals(logId: string) {
  return jsonFetch<ChangeReviewVisuals>(
    `/change-events/${encodeURIComponent(logId)}/review-visuals`,
  );
}

export function patchChangeReview(
  logId: string,
  body: { change_detection_status: string; change_note?: string | null },
) {
  return jsonFetch<ChangeListItem>(`/change-events/${logId}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}
