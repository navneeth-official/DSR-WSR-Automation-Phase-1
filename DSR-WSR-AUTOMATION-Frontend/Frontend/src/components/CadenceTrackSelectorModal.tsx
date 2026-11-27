import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import {
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  GripVertical,
  Loader2,
  Search,
  X,
} from "lucide-react";
import type { TrackResponse } from "@/api/dsr";

function trackById(tracks: TrackResponse[], id: number): TrackResponse | undefined {
  return tracks.find((t) => t.project_id === id);
}

interface CadenceTrackSelectorModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  tracks: TrackResponse[];
  loading: boolean;
  /** Confirmed selection order (deck generation order). */
  value: number[];
  onConfirm: (orderedIds: number[]) => void;
}

export function CadenceTrackSelectorModal({
  open,
  onOpenChange,
  tracks,
  loading,
  value,
  onConfirm,
}: CadenceTrackSelectorModalProps) {
  const [chosenIds, setChosenIds] = useState<number[]>([]);
  const [pickedAvailable, setPickedAvailable] = useState<Set<number>>(() => new Set());
  const [pickedChosen, setPickedChosen] = useState<Set<number>>(() => new Set());
  const [availableFilter, setAvailableFilter] = useState("");
  const [chosenFilter, setChosenFilter] = useState("");
  const [dragChosenId, setDragChosenId] = useState<number | null>(null);

  useEffect(() => {
    if (!open) return;
    setChosenIds([...value]);
    setPickedAvailable(new Set());
    setPickedChosen(new Set());
    setAvailableFilter("");
    setChosenFilter("");
  }, [open, value]);

  const chosenSet = useMemo(() => new Set(chosenIds), [chosenIds]);

  const availableTracks = useMemo(
    () => tracks.filter((t) => !chosenSet.has(t.project_id)),
    [tracks, chosenSet],
  );

  const chosenTracks = useMemo(
    () =>
      chosenIds
        .map((id) => trackById(tracks, id))
        .filter((t): t is TrackResponse => t != null),
    [chosenIds, tracks],
  );

  const filterTrack = (t: TrackResponse, q: string) => {
    if (!q.trim()) return true;
    const needle = q.trim().toLowerCase();
    return (
      t.project_key.toLowerCase().includes(needle) ||
      t.project_name.toLowerCase().includes(needle)
    );
  };

  const filteredAvailable = availableTracks.filter((t) => filterTrack(t, availableFilter));
  const filteredChosen = chosenTracks.filter((t) => filterTrack(t, chosenFilter));

  const toggleAvailablePick = (id: number) => {
    setPickedAvailable((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleChosenPick = (id: number) => {
    setPickedChosen((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const addToChosen = (ids: number[]) => {
    if (ids.length === 0) return;
    setChosenIds((prev) => [...prev, ...ids.filter((id) => !prev.includes(id))]);
    setPickedAvailable(new Set());
  };

  const removeFromChosen = (ids: number[]) => {
    if (ids.length === 0) return;
    const remove = new Set(ids);
    setChosenIds((prev) => prev.filter((id) => !remove.has(id)));
    setPickedChosen(new Set());
  };

  const movePickedToChosen = () => addToChosen([...pickedAvailable]);
  const moveAllToChosen = () => addToChosen(availableTracks.map((t) => t.project_id));
  const movePickedToAvailable = () => removeFromChosen([...pickedChosen]);
  const moveAllToAvailable = () => setChosenIds([]);

  const reorderChosen = useCallback((fromId: number, toId: number) => {
    if (fromId === toId) return;
    setChosenIds((prev) => {
      const fromIdx = prev.indexOf(fromId);
      const toIdx = prev.indexOf(toId);
      if (fromIdx < 0 || toIdx < 0) return prev;
      const next = [...prev];
      next.splice(fromIdx, 1);
      const insertAt = fromIdx < toIdx ? toIdx - 1 : toIdx;
      next.splice(insertAt, 0, fromId);
      return next;
    });
  }, []);

  const handleConfirm = () => {
    onConfirm(chosenIds);
    onOpenChange(false);
  };

  const handleCancel = () => {
    onOpenChange(false);
  };

  const handleClear = () => {
    setChosenIds([]);
    setPickedAvailable(new Set());
    setPickedChosen(new Set());
  };

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="cadence-track-selector-title"
    >
      <button
        type="button"
        className="absolute inset-0 bg-black/40"
        aria-label="Close track selector"
        onClick={handleCancel}
      />
      <div className="relative z-10 flex flex-col w-full max-w-4xl max-h-[min(90vh,720px)] bg-white rounded-xl border border-gray-200 shadow-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-gray-200 flex items-start justify-between gap-4 flex-shrink-0">
          <div>
            <h2
              id="cadence-track-selector-title"
              className="text-base font-semibold text-gray-800"
            >
              Select tracks for cadence deck
            </h2>
            <p className="text-xs text-gray-500 mt-1 max-w-xl">
              Choose tracks on the left, then arrange the generation order on the right. Slide
              content and delivery order follow the list on the right.
            </p>
          </div>
          <button
            type="button"
            onClick={handleCancel}
            className="p-1.5 rounded-lg text-gray-500 hover:bg-gray-100"
            aria-label="Close"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="flex-1 min-h-0 flex gap-3 p-4 overflow-hidden">
          {/* Available */}
          <DualListPanel
            title="Available tracks"
            hint="Select tracks to include in this cadence deck."
            filter={availableFilter}
            onFilterChange={setAvailableFilter}
            countLabel={`${pickedAvailable.size} of ${filteredAvailable.length} selected · ${availableTracks.length} available`}
            loading={loading}
            emptyMessage="No tracks with sprint/story data for this period."
            isEmpty={!loading && filteredAvailable.length === 0}
          >
            {filteredAvailable.map((track) => (
              <DualListRow
                key={track.project_id}
                track={track}
                active={pickedAvailable.has(track.project_id)}
                onClick={() => toggleAvailablePick(track.project_id)}
                onDoubleClick={() => addToChosen([track.project_id])}
              />
            ))}
          </DualListPanel>

          <TransferControls
            canMoveRight={pickedAvailable.size > 0}
            canMoveAllRight={availableTracks.length > 0}
            canMoveLeft={pickedChosen.size > 0}
            canMoveAllLeft={chosenIds.length > 0}
            onMoveRight={movePickedToChosen}
            onMoveAllRight={moveAllToChosen}
            onMoveLeft={movePickedToAvailable}
            onMoveAllLeft={moveAllToAvailable}
          />

          {/* Chosen */}
          <DualListPanel
            title="Selected order"
            hint="Drag rows to reorder. Top of the list is generated first."
            filter={chosenFilter}
            onFilterChange={setChosenFilter}
            countLabel={`${pickedChosen.size} of ${filteredChosen.length} selected · ${chosenIds.length} in deck order`}
            loading={loading}
            emptyMessage="No tracks selected yet — move tracks from the left."
            isEmpty={!loading && filteredChosen.length === 0}
          >
            {filteredChosen.map((track) => (
              <DualListRow
                key={track.project_id}
                track={track}
                orderNumber={chosenIds.indexOf(track.project_id) + 1}
                active={pickedChosen.has(track.project_id)}
                draggable
                dragHandle
                onDragStart={() => setDragChosenId(track.project_id)}
                onDragEnd={() => setDragChosenId(null)}
                onDragOver={(e) => {
                  e.preventDefault();
                  if (dragChosenId != null && dragChosenId !== track.project_id) {
                    e.dataTransfer.dropEffect = "move";
                  }
                }}
                onDrop={(e) => {
                  e.preventDefault();
                  if (dragChosenId != null) {
                    reorderChosen(dragChosenId, track.project_id);
                    setDragChosenId(null);
                  }
                }}
                onClick={() => toggleChosenPick(track.project_id)}
                onDoubleClick={() => removeFromChosen([track.project_id])}
              />
            ))}
          </DualListPanel>
        </div>

        <div className="flex-shrink-0 px-5 py-3 border-t border-gray-200 bg-gray-50 flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={handleClear}
            className="text-xs font-semibold text-gray-600 hover:text-brand-red"
            disabled={chosenIds.length === 0}
          >
            Clear selection
          </button>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleCancel}
              className="px-4 py-2 text-xs font-semibold text-gray-700 border border-gray-300 rounded-lg hover:bg-white"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={handleConfirm}
              className="px-4 py-2 text-xs font-semibold text-white bg-brand-red rounded-lg hover:bg-brand-red-hover shadow-sm"
            >
              Confirm selection
              {chosenIds.length > 0 ? ` (${chosenIds.length})` : ""}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function DualListPanel({
  title,
  hint,
  filter,
  onFilterChange,
  countLabel,
  loading,
  emptyMessage,
  children,
  isEmpty,
}: {
  title: string;
  hint: string;
  filter: string;
  onFilterChange: (v: string) => void;
  countLabel: string;
  loading: boolean;
  emptyMessage: string;
  children: ReactNode;
  isEmpty: boolean;
}) {
  return (
    <div className="flex-1 min-w-0 flex flex-col border border-gray-200 rounded-lg bg-white overflow-hidden">
      <div className="px-3 py-2 border-b border-gray-100 flex-shrink-0 space-y-1.5">
        <p className="text-xs font-semibold text-gray-800">{title}</p>
        <p className="text-[10px] text-gray-500 leading-snug">{hint}</p>
        <FilterInput value={filter} onChange={onFilterChange} />
        <p className="text-[10px] text-gray-400">{countLabel}</p>
      </div>
      <div className="flex-1 min-h-0 overflow-y-auto p-2">
        {loading ? (
          <div className="flex justify-center py-10">
            <Loader2 className="w-6 h-6 text-brand-red animate-spin" />
          </div>
        ) : isEmpty ? (
          <p className="text-xs text-gray-400 text-center py-8 px-2">{emptyMessage}</p>
        ) : (
          <ul className="flex flex-col gap-1">{children}</ul>
        )}
      </div>
    </div>
  );
}

function FilterInput({
  value,
  onChange,
}: {
  value: string;
  onChange: (v: string) => void;
}) {
  return (
    <div className="relative">
      <Search className="absolute left-2 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-gray-400" />
      <input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="Filter tracks…"
        className="w-full pl-8 pr-2 py-1.5 text-xs border border-gray-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-red/25 focus:border-brand-red/40"
      />
    </div>
  );
}

function TransferControls({
  canMoveRight,
  canMoveAllRight,
  canMoveLeft,
  canMoveAllLeft,
  onMoveRight,
  onMoveAllRight,
  onMoveLeft,
  onMoveAllLeft,
}: {
  canMoveRight: boolean;
  canMoveAllRight: boolean;
  canMoveLeft: boolean;
  canMoveAllLeft: boolean;
  onMoveRight: () => void;
  onMoveAllRight: () => void;
  onMoveLeft: () => void;
  onMoveAllLeft: () => void;
}) {
  const btn =
    "flex items-center justify-center w-9 h-9 rounded-md border transition-colors disabled:opacity-35 disabled:cursor-not-allowed";
  const enabled = "border-gray-300 bg-white text-gray-700 hover:bg-brand-cream hover:border-brand-red/30";
  const primary = "border-brand-red/40 bg-brand-red/5 text-brand-red hover:bg-brand-red/10";

  return (
    <div className="flex flex-col justify-center gap-2 flex-shrink-0 px-1">
      <button
        type="button"
        title="Add selected"
        disabled={!canMoveRight}
        onClick={onMoveRight}
        className={`${btn} ${canMoveRight ? primary : "border-gray-200 bg-gray-50"}`}
      >
        <ChevronRight className="w-5 h-5" />
      </button>
      <button
        type="button"
        title="Add all"
        disabled={!canMoveAllRight}
        onClick={onMoveAllRight}
        className={`${btn} ${canMoveAllRight ? enabled : "border-gray-200 bg-gray-50"}`}
      >
        <ChevronsRight className="w-5 h-5" />
      </button>
      <button
        type="button"
        title="Remove selected"
        disabled={!canMoveLeft}
        onClick={onMoveLeft}
        className={`${btn} ${canMoveLeft ? enabled : "border-gray-200 bg-gray-50"}`}
      >
        <ChevronLeft className="w-5 h-5" />
      </button>
      <button
        type="button"
        title="Remove all"
        disabled={!canMoveAllLeft}
        onClick={onMoveAllLeft}
        className={`${btn} ${canMoveAllLeft ? enabled : "border-gray-200 bg-gray-50"}`}
      >
        <ChevronsLeft className="w-5 h-5" />
      </button>
    </div>
  );
}

function DualListRow({
  track,
  orderNumber,
  active,
  draggable,
  dragHandle,
  onClick,
  onDoubleClick,
  onDragStart,
  onDragEnd,
  onDragOver,
  onDrop,
}: {
  track: TrackResponse;
  orderNumber?: number;
  active: boolean;
  draggable?: boolean;
  dragHandle?: boolean;
  onClick: () => void;
  onDoubleClick?: () => void;
  onDragStart?: () => void;
  onDragEnd?: () => void;
  onDragOver?: (e: React.DragEvent) => void;
  onDrop?: (e: React.DragEvent) => void;
}) {
  return (
    <li>
      <div
        role="button"
        tabIndex={0}
        draggable={draggable}
        onClick={onClick}
        onDoubleClick={onDoubleClick}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            onClick();
          }
        }}
        onDragStart={(e) => {
          if (draggable) {
            e.dataTransfer.effectAllowed = "move";
            onDragStart?.();
          }
        }}
        onDragEnd={() => onDragEnd?.()}
        onDragOver={onDragOver}
        onDrop={onDrop}
        className={[
          "flex items-center gap-2 w-full text-left px-2 py-2 rounded-md border text-xs transition-colors cursor-pointer select-none",
          active
            ? "border-brand-red bg-brand-red/10 text-gray-900"
            : "border-transparent bg-gray-50 hover:bg-white hover:border-gray-200 text-gray-800",
        ].join(" ")}
      >
        {orderNumber != null ? (
          <span
            className="flex-shrink-0 w-6 h-6 rounded-full bg-brand-red text-white text-[10px] font-bold flex items-center justify-center tabular-nums"
            aria-label={`Position ${orderNumber}`}
          >
            {orderNumber}
          </span>
        ) : null}
        {dragHandle ? (
          <GripVertical className="w-3.5 h-3.5 text-gray-400 flex-shrink-0 cursor-grab" />
        ) : (
          <span className="w-3.5 flex-shrink-0" />
        )}
        <span className="flex flex-col min-w-0 flex-1">
          <span className="text-[10px] font-bold text-gray-500">{track.project_key}</span>
          <span className="font-medium truncate">{track.project_name}</span>
        </span>
      </div>
    </li>
  );
}