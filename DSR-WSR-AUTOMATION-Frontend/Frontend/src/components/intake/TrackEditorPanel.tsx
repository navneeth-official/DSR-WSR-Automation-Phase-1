import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Layers } from "lucide-react";
import {
  createTrack,
  fetchTracks,
  updateTrack,
  type KeyActivitiesStatusSource,
  type TrackResponse,
} from "@/api/dsr";

const inputClass =
  "w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-brand-red/20 focus:border-brand-red/50";
const selectClass =
  "text-sm border border-gray-200 rounded-lg px-2 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-brand-red/20 focus:border-brand-red/50";

const PROJECT_KEY_MAX_LEN = 32;
const PROJECT_KEY_PATTERN = /^[A-Za-z0-9][A-Za-z0-9_-]*$/;

function deriveProjectKey(name: string): string {
  const trimmed = name.trim();
  if (!trimmed) return "";
  const parts = trimmed
    .split(/\s+/)
    .map((w) => w.replace(/[^a-zA-Z0-9]/g, ""))
    .filter(Boolean);
  if (parts.length === 0) return "";
  if (parts.length === 1) {
    return parts[0].toUpperCase().slice(0, PROJECT_KEY_MAX_LEN);
  }
  const acronym = parts
    .map((w) => w.charAt(0))
    .join("")
    .toUpperCase();
  if (acronym.length >= 2) {
    return acronym.slice(0, PROJECT_KEY_MAX_LEN);
  }
  return parts.join("").toUpperCase().slice(0, PROJECT_KEY_MAX_LEN);
}

/** Prefer acronym; fall back to compact name or suffix if the key is taken. */
function deriveUniqueProjectKey(name: string, tracks: TrackResponse[]): string {
  const base = deriveProjectKey(name);
  if (base && !trackKeyExists(tracks, base)) return base;

  const compact = name
    .trim()
    .split(/\s+/)
    .map((w) => w.replace(/[^a-zA-Z0-9]/g, ""))
    .filter(Boolean)
    .join("")
    .toUpperCase()
    .slice(0, PROJECT_KEY_MAX_LEN);
  if (compact && compact !== base && !trackKeyExists(tracks, compact)) {
    return compact;
  }

  let n = 2;
  const seed = base || compact || "TRACK";
  let candidate = `${seed}${n}`.slice(0, PROJECT_KEY_MAX_LEN);
  while (trackKeyExists(tracks, candidate)) {
    n += 1;
    candidate = `${seed}${n}`.slice(0, PROJECT_KEY_MAX_LEN);
  }
  return candidate;
}

function trackNameExists(tracks: TrackResponse[], name: string): boolean {
  const normalized = name.trim().toLowerCase();
  if (!normalized) return false;
  return tracks.some(
    (track) => track.project_name.trim().toLowerCase() === normalized,
  );
}

function trackKeyExists(tracks: TrackResponse[], key: string): boolean {
  const normalized = key.trim().toLowerCase();
  if (!normalized) return false;
  return tracks.some(
    (track) => track.project_key.trim().toLowerCase() === normalized,
  );
}

function normalizeKeyInput(value: string): string {
  return value.trim().toUpperCase().slice(0, PROJECT_KEY_MAX_LEN);
}

export function TrackEditorPanel({
  onChanged,
}: {
  onChanged?: (message?: string) => void;
}) {
  const [trackName, setTrackName] = useState("");
  const [projectKey, setProjectKey] = useState("");
  const [keyManuallyEdited, setKeyManuallyEdited] = useState(false);
  const [isActive, setIsActive] = useState(true);
  const [kaStatusSource, setKaStatusSource] =
    useState<KeyActivitiesStatusSource>("in_progress");
  const [selectedTrackId, setSelectedTrackId] = useState<number | null>(null);
  const [savedProjectKey, setSavedProjectKey] = useState("");
  const [savedIsActive, setSavedIsActive] = useState(true);
  const [savedKaStatusSource, setSavedKaStatusSource] =
    useState<KeyActivitiesStatusSource>("in_progress");
  const [existingTracks, setExistingTracks] = useState<TrackResponse[]>([]);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [loadingTracks, setLoadingTracks] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const skipKeySuggestRef = useRef(false);

  const isExisting = selectedTrackId !== null;

  const suggestedProjectKey = useMemo(() => {
    const trimmed = trackName.trim();
    if (!trimmed) return "";
    return deriveUniqueProjectKey(trimmed, existingTracks);
  }, [trackName, existingTracks]);

  useEffect(() => {
    if (isExisting || skipKeySuggestRef.current) return;
    if (keyManuallyEdited) return;
    if (!trackName.trim()) {
      setProjectKey("");
      return;
    }
    setProjectKey(suggestedProjectKey);
  }, [isExisting, keyManuallyEdited, suggestedProjectKey, trackName]);

  const hasUnsavedChanges = useMemo(() => {
    if (isExisting) {
      return (
        isActive !== savedIsActive || kaStatusSource !== savedKaStatusSource
      );
    }
    return (
      trackName.trim() !== "" ||
      projectKey.trim() !== "" ||
      !isActive ||
      kaStatusSource !== "in_progress"
    );
  }, [
    isExisting,
    isActive,
    savedIsActive,
    kaStatusSource,
    savedKaStatusSource,
    trackName,
    projectKey,
  ]);

  const refreshTrackList = useCallback(() => {
    setLoadingTracks(true);
    void fetchTracks()
      .then((response) => {
        setExistingTracks(
          [...response.tracks].sort((a, b) =>
            a.project_name.localeCompare(b.project_name),
          ),
        );
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load tracks");
      })
      .finally(() => setLoadingTracks(false));
  }, []);

  useEffect(() => {
    refreshTrackList();
  }, [refreshTrackList]);

  const resetForm = () => {
    skipKeySuggestRef.current = true;
    setTrackName("");
    setProjectKey("");
    setKeyManuallyEdited(false);
    setIsActive(true);
    setKaStatusSource("in_progress");
    setSelectedTrackId(null);
    setSavedProjectKey("");
    setSavedIsActive(true);
    setSavedKaStatusSource("in_progress");
    setPickerOpen(false);
    setError("");
    queueMicrotask(() => {
      skipKeySuggestRef.current = false;
    });
  };

  const applyExistingTrack = (track: TrackResponse) => {
    skipKeySuggestRef.current = true;
    setSelectedTrackId(track.project_id);
    setTrackName(track.project_name);
    setProjectKey(track.project_key);
    setSavedProjectKey(track.project_key);
    setIsActive(track.is_active);
    setSavedIsActive(track.is_active);
    const ka =
      track.key_activities_status_source === "to_do" ? "to_do" : "in_progress";
    setKaStatusSource(ka);
    setSavedKaStatusSource(ka);
    setKeyManuallyEdited(true);
    setPickerOpen(false);
    setError("");
    queueMicrotask(() => {
      skipKeySuggestRef.current = false;
    });
  };

  const handleSelectExisting = (trackId: number) => {
    const track = existingTracks.find((t) => t.project_id === trackId);
    if (track) applyExistingTrack(track);
  };

  const handleSaveNew = async () => {
    const trimmed = trackName.trim();
    const key = normalizeKeyInput(projectKey);
    if (!trimmed) {
      setError("Track name is required.");
      return;
    }
    if (!key) {
      setError("Jira project key is required.");
      return;
    }
    if (!PROJECT_KEY_PATTERN.test(key)) {
      setError(
        "Use letters, numbers, hyphens, or underscores (e.g. TJDATA, COST).",
      );
      return;
    }

    if (trackNameExists(existingTracks, trimmed)) {
      setError(`Track "${trimmed}" already exists (case-insensitive match).`);
      return;
    }
    if (trackKeyExists(existingTracks, key)) {
      setError(`Track key "${key}" already exists (case-insensitive match).`);
      return;
    }

    setSaving(true);
    setError("");
    try {
      await createTrack({
        project_key: key,
        project_name: trimmed,
        is_active: isActive,
        key_activities_status_source: kaStatusSource,
      });
      onChanged?.("Track created successfully.");
      resetForm();
      refreshTrackList();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to add track");
    } finally {
      setSaving(false);
    }
  };

  const handleSaveExisting = async () => {
    if (selectedTrackId === null) return;

    setSaving(true);
    setError("");
    try {
      const payload: {
        is_active?: boolean;
        key_activities_status_source?: KeyActivitiesStatusSource;
      } = {};
      if (isActive !== savedIsActive) payload.is_active = isActive;
      if (kaStatusSource !== savedKaStatusSource) {
        payload.key_activities_status_source = kaStatusSource;
      }
      if (Object.keys(payload).length > 0) {
        const updated = await updateTrack(selectedTrackId, payload);
        applyExistingTrack(updated);
        const msgs: string[] = [];
        if (payload.is_active !== undefined) {
          msgs.push(
            isActive
              ? "Track activated."
              : "Track set to inactive (assignees deactivated).",
          );
        }
        if (payload.key_activities_status_source !== undefined) {
          msgs.push(
            kaStatusSource === "to_do"
              ? "Key Activities now use To Do stories (priority order)."
              : "Key Activities now use In Progress stories (priority order).",
          );
        }
        onChanged?.(msgs.join(" "));
      }
      refreshTrackList();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to save track");
    } finally {
      setSaving(false);
    }
  };

  const handleCancelExisting = () => {
    setIsActive(savedIsActive);
    setKaStatusSource(savedKaStatusSource);
    setError("");
  };

  return (
    <div className="space-y-4">
      <div>
        <p className="text-sm font-semibold text-gray-800">
          {isExisting ? "Edit track" : "Add track"}
        </p>
        <p className="text-[11px] text-gray-500 mt-0.5">
          {isExisting
            ? "Update active status for an existing track, then save."
            : "Enter the display name and the same Jira project key Rovo will return in JSON."}
        </p>
      </div>

      <div className="space-y-1">
        <label className="text-[11px] font-medium text-gray-500">Track name</label>
        <div className="flex gap-1.5">
          <input
            type="text"
            value={trackName}
            onChange={(e) => {
              if (!isExisting) setTrackName(e.target.value);
            }}
            readOnly={isExisting}
            placeholder="e.g. TJ Analytics Platform"
            className={`${inputClass} flex-1 min-w-0 ${isExisting ? "bg-gray-50 text-gray-700" : ""}`}
          />
          <div className="relative flex-shrink-0">
            <button
              type="button"
              onClick={() => setPickerOpen((o) => !o)}
              disabled={loadingTracks}
              className="h-full px-2.5 border border-gray-200 rounded-lg text-brand-red hover:bg-brand-red/10 disabled:opacity-50"
              title="Select existing track"
            >
              <Layers className="w-4 h-4" />
            </button>
            {pickerOpen && (
              <div className="absolute right-0 top-full mt-1 z-10 w-56 max-h-48 overflow-y-auto bg-white border border-gray-200 rounded-lg shadow-lg py-1">
                <button
                  type="button"
                  onClick={resetForm}
                  className="w-full text-left px-3 py-2 text-xs text-brand-red hover:bg-brand-red/10 border-b border-gray-100"
                >
                  + New track
                </button>
                {existingTracks.length === 0 ? (
                  <p className="px-3 py-2 text-xs text-gray-400">No tracks yet</p>
                ) : (
                  existingTracks.map((track) => (
                    <button
                      key={track.project_id}
                      type="button"
                      onClick={() => handleSelectExisting(track.project_id)}
                      className={`w-full text-left px-3 py-2 text-xs hover:bg-gray-50 ${
                        selectedTrackId === track.project_id
                          ? "bg-brand-red/10 text-brand-red font-medium"
                          : "text-gray-700"
                      }`}
                    >
                      <span className="block truncate">{track.project_name}</span>
                      <span className="block text-[10px] text-gray-400 truncate">
                        {track.project_key} · {track.is_active ? "Active" : "Inactive"}
                      </span>
                    </button>
                  ))
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {(trackName.trim() || isExisting) && (
        <div className="space-y-1">
          <label className="text-[11px] font-medium text-gray-500">
            Jira / Rovo project key
          </label>
          <input
            type="text"
            value={isExisting ? savedProjectKey : projectKey}
            onChange={(e) => {
              if (isExisting) return;
              setKeyManuallyEdited(true);
              setProjectKey(normalizeKeyInput(e.target.value));
            }}
            readOnly={isExisting}
            placeholder="e.g. TJDATA"
            className={`${inputClass} font-mono uppercase ${isExisting ? "bg-gray-50 text-gray-700" : ""}`}
            aria-describedby="track-key-hint"
          />
          {!isExisting && suggestedProjectKey ? (
            <div className="flex flex-wrap items-center gap-2 mt-1">
              <p id="track-key-hint" className="text-[10px] text-gray-400 flex-1 min-w-[12rem]">
                Must match <code className="text-gray-600">project_key</code> in Rovo JSON
                (e.g. <span className="font-mono">{suggestedProjectKey}</span> is only a
                suggestion).
              </p>
              {keyManuallyEdited && projectKey !== suggestedProjectKey ? (
                <button
                  type="button"
                  className="text-[10px] text-brand-red hover:underline"
                  onClick={() => {
                    setKeyManuallyEdited(false);
                    setProjectKey(suggestedProjectKey);
                  }}
                >
                  Use suggested key
                </button>
              ) : null}
            </div>
          ) : isExisting ? (
            <p id="track-key-hint" className="text-[10px] text-gray-400 mt-1">
              Keys are fixed after creation so imported stories stay aligned.
            </p>
          ) : null}
        </div>
      )}

      {(trackName.trim() || isExisting) && (
        <div className="space-y-1">
          <label className="text-[11px] font-medium text-gray-500">Status</label>
          <select
            value={isActive ? "active" : "inactive"}
            onChange={(e) => setIsActive(e.target.value === "active")}
            className={`${selectClass} w-full`}
          >
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
          </select>
        </div>
      )}

      {(trackName.trim() || isExisting) && (
        <div className="space-y-1">
          <label className="text-[11px] font-medium text-gray-500">
            Key Activities source (WSR)
          </label>
          <select
            value={kaStatusSource}
            onChange={(e) =>
              setKaStatusSource(
                e.target.value === "to_do" ? "to_do" : "in_progress",
              )
            }
            className={`${selectClass} w-full`}
          >
            <option value="in_progress">In Progress — priority order</option>
            <option value="to_do">To Do — priority order</option>
          </select>
          <p className="text-[10px] text-gray-400 mt-0.5">
            Controls which story status fills Key Activities bullets on WSR slides
            for this track.
          </p>
        </div>
      )}

      {loadingTracks && existingTracks.length === 0 ? (
        <p className="text-xs text-gray-400">Loading tracks…</p>
      ) : null}

      {error && <p className="text-xs text-red-500">{error}</p>}

      <div className="flex justify-end gap-2 pt-1">
        {isExisting ? (
          <>
            <button
              type="button"
              onClick={handleCancelExisting}
              disabled={!hasUnsavedChanges || saving || loadingTracks}
              className="px-3 py-1.5 text-xs font-medium text-gray-600 hover:bg-gray-50 rounded-lg disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={!hasUnsavedChanges || saving || loadingTracks}
              onClick={() => void handleSaveExisting()}
              className="px-3 py-1.5 text-xs font-medium text-white bg-brand-orange hover:bg-brand-orange-hover rounded-lg disabled:opacity-50"
            >
              {saving ? "Saving…" : "Save"}
            </button>
          </>
        ) : (
          <>
            <button
              type="button"
              onClick={resetForm}
              disabled={!hasUnsavedChanges || saving || loadingTracks}
              className="px-3 py-1.5 text-xs font-medium text-gray-600 hover:bg-gray-50 rounded-lg disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={!hasUnsavedChanges || saving || loadingTracks}
              onClick={() => void handleSaveNew()}
              className="px-3 py-1.5 text-xs font-medium text-white bg-brand-orange hover:bg-brand-orange-hover rounded-lg disabled:opacity-50"
            >
              {saving ? "Saving…" : "Add track"}
            </button>
          </>
        )}
      </div>
    </div>
  );
}