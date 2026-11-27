import { apiFetch, withTeamScopeQuery } from "@/api/http";

async function parseError(res: Response): Promise<string> {
  try {
    const data = (await res.json()) as { detail?: string | { msg?: string }[] };
    if (typeof data.detail === "string") return data.detail;
    if (Array.isArray(data.detail)) {
      return data.detail.map((d) => d.msg ?? String(d)).join("; ");
    }
  } catch {
  }
  return `${res.status} ${res.statusText}`;
}

export interface CadenceMeta {
  story_count: number;
  slide_count: number;
  projects_included: string[];
  warnings: string[];
}

export interface CadenceTrackRef {
  project_id: number;
  project_key: string;
  project_name: string;
}

export interface CadenceGenerateResponse {
  report_start_date: string;
  report_end_date: string;
  project_ids: number[];
  tracks: CadenceTrackRef[];
  meta: CadenceMeta;
  filename: string;
  download_url: string;
  variant?: number;
  variant_label?: string;
  template_id?: string | null;
  template_name?: string | null;
  onedrive_web_url?: string | null;
  cloud_web_url?: string | null;
  cloud_provider?: string | null;
}

export interface CadenceGenerationCheckResponse {
  can_generate: boolean;
  reason: "new_period" | "different_template" | "same_template";
  variant: number;
  variant_label: string;
  template_id?: string | null;
  template_name?: string | null;
  message: string;
  existing_variants?: {
    variant: number;
    variant_label: string;
    template_id?: string | null;
    template_name?: string | null;
  }[];
}

export interface CadencePreviewSlide {
  slide_index: number;
  title: string;
  image_url: string;
}

export interface CadenceTemplateItem {
  id: string;
  filename: string;
  original_filename: string;
  updated_at: string;
  slide_count: number;
  file_size_bytes: number;
  is_draft?: boolean;
  thumbnail_url: string;
}

export interface CadenceTemplateListResponse {
  count: number;
  templates: CadenceTemplateItem[];
  draft: CadenceTemplateItem | null;
  default_template_id: string | null;
}

export interface CadenceTemplateStageResponse extends CadenceTemplateItem {
  preview_slides: CadencePreviewSlide[];
}

export const CADENCE_DRAFT_TEMPLATE_ID = "__draft__";

export interface CadenceGenerateRequest {
  start_date: string;
  end_date: string;
  project_ids: number[];
  template_filename?: string | null;
  force?: boolean;
}

export interface CadenceEligibleTrackListResponse {
  report_start_date: string;
  report_end_date: string;
  count: number;
  tracks: CadenceTrackRef[];
}

export async function fetchCadenceEligibleTracks(
  startDate: string,
  endDate: string,
): Promise<CadenceEligibleTrackListResponse> {
  const params = new URLSearchParams({
    start_date: startDate,
    end_date: endDate,
  });
  const res = await apiFetch(`/api/cadence/tracks?${params.toString()}`);
  if (!res.ok) throw new Error(await parseError(res));
  return res.json() as Promise<CadenceEligibleTrackListResponse>;
}

export async function fetchCadenceTemplates(): Promise<CadenceTemplateListResponse> {
  const res = await apiFetch("/api/cadence/templates");
  if (!res.ok) throw new Error(await parseError(res));
  return res.json() as Promise<CadenceTemplateListResponse>;
}

export async function fetchCadenceTemplatePreviewSlides(
  templateId?: string,
): Promise<CadencePreviewSlide[]> {
  const params = new URLSearchParams();
  if (templateId) params.set("template_id", templateId);
  const query = params.toString();
  const res = await apiFetch(`/api/cadence/template/preview/slides${query ? `?${query}` : ""}`);
  if (!res.ok) throw new Error(await parseError(res));
  return res.json() as Promise<CadencePreviewSlide[]>;
}

export async function stageCadenceTemplate(file: File): Promise<CadenceTemplateStageResponse> {
  const formData = new FormData();
  formData.append("file", file);
  const res = await apiFetch("/api/cadence/template/stage", { method: "POST", body: formData });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json() as Promise<CadenceTemplateStageResponse>;
}

export async function saveStagedCadenceTemplate(): Promise<CadenceTemplateItem> {
  const res = await apiFetch("/api/cadence/template/save", { method: "POST" });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json() as Promise<CadenceTemplateItem>;
}

export async function cancelStagedCadenceTemplate(): Promise<void> {
  const res = await apiFetch("/api/cadence/template/draft", { method: "DELETE" });
  if (!res.ok) throw new Error(await parseError(res));
}

export interface CadenceJobStartResponse {
  job_id: string;
  status: string;
  report_start_date: string;
  report_end_date: string;
  project_ids: number[];
  message: string;
}

export interface CadenceStatusResponse {
  status: string;
  job_id?: string | null;
  report_start_date?: string | null;
  report_end_date?: string | null;
  project_ids?: number[] | null;
  error?: string | null;
  result?: CadenceGenerateResponse | null;
}

function cadenceParams(
  startDate: string,
  endDate: string,
  projectIds: number[],
  variant?: number,
): URLSearchParams {
  const params = new URLSearchParams({
    start_date: startDate,
    end_date: endDate,
    project_ids: [...projectIds].sort((a, b) => a - b).join(","),
  });
  if (variant != null && variant > 0) {
    params.set("variant", String(variant));
  }
  return params;
}

export async function checkCadenceGeneration(
  startDate: string,
  endDate: string,
  projectIds: number[],
  templateId: string,
): Promise<CadenceGenerationCheckResponse> {
  const params = cadenceParams(startDate, endDate, projectIds);
  params.set("template_id", templateId);
  const res = await apiFetch(`/api/cadence/generate/check?${params.toString()}`);
  if (!res.ok) throw new Error(await parseError(res));
  return res.json() as Promise<CadenceGenerationCheckResponse>;
}

export async function fetchCadenceDeck(
  startDate: string,
  endDate: string,
  projectIds: number[],
): Promise<CadenceGenerateResponse | null> {
  const res = await apiFetch(`/api/cadence/deck?${cadenceParams(startDate, endDate, projectIds).toString()}`);
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(await parseError(res));
  return res.json() as Promise<CadenceGenerateResponse>;
}

export async function startCadenceJob(
  payload: CadenceGenerateRequest,
): Promise<CadenceJobStartResponse> {
  const res = await apiFetch("/api/cadence/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ force: false, ...payload }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json() as Promise<CadenceJobStartResponse>;
}

export async function fetchCadenceStatus(
  startDate: string,
  endDate: string,
  projectIds: number[],
): Promise<CadenceStatusResponse> {
  const res = await apiFetch(`/api/cadence/status?${cadenceParams(startDate, endDate, projectIds).toString()}`);
  if (!res.ok) throw new Error(await parseError(res));
  return res.json() as Promise<CadenceStatusResponse>;
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => {
    window.setTimeout(resolve, ms);
  });
}

export async function waitForCadenceJob(
  startDate: string,
  endDate: string,
  projectIds: number[],
  options?: { pollMs?: number; signal?: AbortSignal },
): Promise<CadenceGenerateResponse> {
  const pollMs = options?.pollMs ?? 2000;

  while (true) {
    if (options?.signal?.aborted) {
      throw new Error("Cadence deck generation cancelled");
    }
    const status = await fetchCadenceStatus(startDate, endDate, projectIds);
    if (status.status === "completed" && status.result) {
      return status.result;
    }
    if (status.status === "failed") {
      throw new Error(status.error ?? "Cadence deck generation failed");
    }
    await sleep(pollMs);
  }
}

export function cadenceDownloadUrl(
  startDate: string,
  endDate: string,
  projectIds: number[],
  variant?: number,
): string {
  return withTeamScopeQuery(
    `/api/cadence/download?${cadenceParams(startDate, endDate, projectIds, variant).toString()}`,
  );
}

/** Slide 1 preview for a generated deck (list cards, detail panel, post-generate screen). */
export function cadenceDeckThumbnailUrl(
  startDate: string,
  endDate: string,
  projectIds: number[],
  variant: number = 1,
  existingUrl?: string | null,
): string {
  if (existingUrl) return existingUrl;
  const params = cadenceParams(startDate, endDate, projectIds, variant);
  params.set("slide_index", "1");
  return withTeamScopeQuery(`/api/cadence/preview/image?${params.toString()}`);
}

export interface CadenceDeckSummary {
  report_start_date: string;
  report_end_date: string;
  project_ids: number[];
  track_keys: string[];
  track_label: string;
  variant?: number;
  variant_label?: string;
  template_id?: string | null;
  template_name?: string | null;
  filename: string;
  generated_at: string;
  story_count: number;
  slide_count: number;
  thumbnail_url: string | null;
  download_url: string;
  cloud_web_url?: string | null;
  cloud_provider?: string | null;
}

export interface CadenceDeckListResponse {
  count: number;
  decks: CadenceDeckSummary[];
}

export async function fetchCadenceDecks(): Promise<CadenceDeckListResponse> {
  const res = await apiFetch("/api/cadence/decks");
  if (!res.ok) throw new Error(await parseError(res));
  return res.json() as Promise<CadenceDeckListResponse>;
}