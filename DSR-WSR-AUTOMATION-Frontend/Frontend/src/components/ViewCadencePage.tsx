import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  Download,
  ExternalLink,
  FileText,
  FolderOpen,
  Loader2,
  Presentation,
} from "lucide-react";
import { cadenceDeckThumbnailUrl, fetchCadenceDecks, type CadenceDeckSummary } from "@/api/cadence";
import { CadenceDeckDetailBody } from "@/components/CadenceDeckDetailBody";
import { VariantRibbon, variantBadgeLabel } from "@/components/wsr/VariantRibbon";

type ViewMode = "list" | "decks" | "detail";

const VIEW_PANEL_COUNT = 3;
const VIEW_TRANSITION_MS = 300;

interface DeckSetGroup {
  key: string;
  report_start_date: string;
  report_end_date: string;
  project_ids: number[];
  track_label: string;
  variants: CadenceDeckSummary[];
}

function formatPeriodRange(start: string, end: string): string {
  const fmt = (iso: string) => {
    const d = new Date(`${iso}T00:00:00`);
    return d.toLocaleDateString("en-GB", {
      day: "2-digit",
      month: "short",
      year: "numeric",
    });
  };
  return `${fmt(start)} – ${fmt(end)}`;
}

function formatGeneratedAt(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso || "—";
  return d.toLocaleString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function deckSetKey(deck: CadenceDeckSummary): string {
  return `${deck.report_start_date}_${deck.report_end_date}_${deck.project_ids.join("_")}`;
}

function groupDeckSets(decks: CadenceDeckSummary[]): DeckSetGroup[] {
  const map = new Map<string, DeckSetGroup>();

  for (const deck of decks) {
    const key = deckSetKey(deck);
    const existing = map.get(key);
    if (existing) {
      existing.variants.push(deck);
    } else {
      map.set(key, {
        key,
        report_start_date: deck.report_start_date,
        report_end_date: deck.report_end_date,
        project_ids: deck.project_ids,
        track_label: deck.track_label,
        variants: [deck],
      });
    }
  }

  return Array.from(map.values())
    .map((group) => ({
      ...group,
      variants: [...group.variants].sort(
        (a, b) => (a.variant ?? 1) - (b.variant ?? 1),
      ),
    }))
    .sort((a, b) => b.report_start_date.localeCompare(a.report_start_date));
}

function deckCardKey(deck: CadenceDeckSummary): string {
  return `${deck.report_start_date}-${deck.report_end_date}-${deck.project_ids.join("_")}-v${deck.variant ?? 1}`;
}

function getLatestVariant(group: DeckSetGroup): CadenceDeckSummary {
  return [...group.variants].sort(
    (a, b) =>
      new Date(b.generated_at || 0).getTime() - new Date(a.generated_at || 0).getTime(),
  )[0];
}

function DeckMeta({ deck }: { deck: CadenceDeckSummary }) {
  return (
    <>
      <p className="text-xs text-gray-400 mt-1">
        Generated {formatGeneratedAt(String(deck.generated_at))}
      </p>
      {deck.template_name ? (
        <p className="text-[10px] text-gray-500 mt-2 truncate" title={deck.template_name}>
          Template: {deck.template_name}
        </p>
      ) : null}
      <p className="text-[10px] text-gray-500 mt-1 truncate" title={deck.track_label}>
        Tracks: {deck.track_label}
      </p>
      <div className="flex flex-wrap gap-2 mt-3">
        {deck.slide_count > 0 ? (
          <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-brand-red/10 text-brand-red">
            {deck.slide_count} {deck.slide_count === 1 ? "slide" : "slides"}
          </span>
        ) : null}
        {deck.story_count > 0 ? (
          <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-gray-100 text-gray-600">
            {deck.story_count} stories
          </span>
        ) : null}
      </div>
      <p className="text-[10px] text-gray-400 mt-3 truncate" title={deck.filename}>
        {deck.filename}
      </p>
    </>
  );
}

function DeckThumbnail({
  thumbnailUrl,
  variant,
  hasCloud,
}: {
  thumbnailUrl?: string | null;
  variant?: number;
  hasCloud: boolean;
}) {
  return (
    <div className="aspect-video bg-gray-100 relative overflow-hidden">
      {thumbnailUrl ? (
        <img
          src={thumbnailUrl}
          alt=""
          className="w-full h-full object-cover group-hover:scale-[1.02] transition-transform"
          loading="lazy"
        />
      ) : (
        <div className="w-full h-full flex flex-col items-center justify-center text-gray-400 gap-2">
          <FileText className="w-8 h-8" />
          <span className="text-[10px] font-medium">Cadence Deck</span>
        </div>
      )}
      {variant != null && variant > 0 ? (
        <VariantRibbon label={variantBadgeLabel(variant)} />
      ) : null}
      {hasCloud ? (
        <span className="absolute top-2 right-2 px-2 py-0.5 text-[10px] font-bold text-white rounded bg-blue-600 flex items-center gap-1">
          <ExternalLink className="w-3 h-3" />
          SharePoint
        </span>
      ) : null}
    </div>
  );
}

export function ViewCadencePage() {
  const [decks, setDecks] = useState<CadenceDeckSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [view, setView] = useState<ViewMode>("list");
  const [selectedGroup, setSelectedGroup] = useState<DeckSetGroup | null>(null);
  const [disableTransition, setDisableTransition] = useState(false);
  const prevViewIndexRef = useRef(0);

  const [selectedDeck, setSelectedDeck] = useState<CadenceDeckSummary | null>(null);
  const [displayedDeck, setDisplayedDeck] = useState<CadenceDeckSummary | null>(null);

  const deckSetGroups = useMemo(() => groupDeckSets(decks), [decks]);
  const viewIndex = view === "list" ? 0 : view === "decks" ? 1 : 2;

  useEffect(() => {
    if (selectedDeck) {
      setDisplayedDeck(selectedDeck);
      return;
    }
    const timer = window.setTimeout(() => setDisplayedDeck(null), VIEW_TRANSITION_MS);
    return () => window.clearTimeout(timer);
  }, [selectedDeck]);

  useEffect(() => {
    const jump = Math.abs(viewIndex - prevViewIndexRef.current);
    if (jump > 1) {
      setDisableTransition(true);
      const t = window.setTimeout(() => setDisableTransition(false), 50);
      return () => window.clearTimeout(t);
    }
    prevViewIndexRef.current = viewIndex;
    return undefined;
  }, [viewIndex]);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await fetchCadenceDecks();
      setDecks(data.decks);
    } catch (err) {
      setDecks([]);
      setError(err instanceof Error ? err.message : "Failed to load Cadence decks");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const openGroup = (group: DeckSetGroup) => {
    setSelectedGroup(group);
    if (group.variants.length === 1) {
      setSelectedDeck(group.variants[0]);
      setView("detail");
    } else {
      setView("decks");
    }
  };

  const openDeck = (deck: CadenceDeckSummary) => {
    setSelectedDeck(deck);
    setView("detail");
  };

  const goBack = () => {
    if (view === "detail") {
      if (selectedGroup && selectedGroup.variants.length > 1) {
        setSelectedDeck(null);
        setView("decks");
      } else {
        setSelectedDeck(null);
        setSelectedGroup(null);
        setView("list");
      }
    } else if (view === "decks") {
      setSelectedGroup(null);
      setView("list");
    }
  };

  const translateX = `-${viewIndex * (100 / VIEW_PANEL_COUNT)}%`;

  return (
    <div className="flex flex-col h-full min-h-0 bg-brand-cream">
      <div className="px-6 py-4 bg-white border-b border-gray-200 flex-shrink-0">
        <h2 className="text-base font-semibold text-gray-800">View Cadence</h2>
        <p className="text-xs text-gray-400 mt-0.5">
          Browse generated cadence decks from SharePoint. Multiple templates for the same period
          and tracks appear as versions (V2, V3, …).
        </p>
      </div>

      {error ? (
        <div className="mx-6 mt-4 bg-red-50 border border-red-200 rounded-lg px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      ) : null}

      <div className="flex-1 min-h-0 overflow-hidden relative">
        {loading ? (
          <div className="flex flex-col items-center justify-center h-full text-gray-500">
            <Loader2 className="w-8 h-8 animate-spin mb-3" />
            <p className="text-sm">Loading cadence decks…</p>
          </div>
        ) : (
          <div
            className="flex h-full"
            style={{
              width: `${VIEW_PANEL_COUNT * 100}%`,
              transform: `translateX(${translateX})`,
              transition: disableTransition ? "none" : `transform ${VIEW_TRANSITION_MS}ms ease`,
            }}
          >
            {/* Panel 1: period list */}
            <div className="w-1/3 h-full min-h-0 flex flex-col shrink-0 border-r border-gray-200">
              <div className="flex-1 min-h-0 overflow-auto p-6">
                {deckSetGroups.length === 0 ? (
                  <div className="flex flex-col items-center justify-center py-20 text-center text-gray-400">
                    <Presentation className="w-10 h-10 mb-3" />
                    <p className="text-sm">No cadence decks yet</p>
                    <p className="text-xs mt-1">Generate a deck under Cadence Deck → Generate.</p>
                  </div>
                ) : (
                  <div className="flex flex-row flex-wrap gap-4 max-w-6xl content-start">
                    {deckSetGroups.map((group) => {
                      const latest = getLatestVariant(group);
                      const multi = group.variants.length > 1;
                      return (
                        <button
                          key={group.key}
                          type="button"
                          onClick={() => openGroup(group)}
                          className="text-left bg-white border border-gray-200 rounded-xl overflow-hidden shadow-sm hover:shadow-md hover:border-brand-red/30 transition-all group w-full sm:w-[calc(50%-0.5rem)] xl:w-[calc(33.333%-0.67rem)] max-w-sm"
                        >
                          <DeckThumbnail
                            thumbnailUrl={latest.thumbnail_url}
                            variant={latest.variant}
                            hasCloud={Boolean(latest.cloud_web_url)}
                          />
                          <div className="p-4">
                            <p className="text-sm font-semibold text-gray-800 group-hover:text-brand-red transition-colors">
                              {formatPeriodRange(
                                group.report_start_date,
                                group.report_end_date,
                              )}
                            </p>
                            <p className="text-[10px] text-gray-500 mt-0.5 truncate">
                              {group.track_label}
                            </p>
                            {multi ? (
                              <p className="text-[10px] text-gray-500 mt-1 flex items-center gap-1">
                                <FolderOpen className="w-3 h-3" />
                                {group.variants.length} versions
                              </p>
                            ) : (
                              <DeckMeta deck={latest} />
                            )}
                          </div>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>

            {/* Panel 2: decks in period */}
            <div className="w-1/3 h-full min-h-0 flex flex-col shrink-0 border-r border-gray-200">
              <div className="px-6 py-4 bg-white border-b border-gray-200 flex-shrink-0">
                <div className="flex items-center gap-3">
                  <button
                    type="button"
                    onClick={goBack}
                    className="flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-semibold text-gray-600 border border-gray-300 rounded-lg hover:bg-gray-50 flex-shrink-0"
                  >
                    <ArrowLeft className="w-3.5 h-3.5" />
                    Back
                  </button>
                  <div className="min-w-0">
                    <h2 className="text-base font-semibold text-gray-800 truncate">
                      {selectedGroup
                        ? formatPeriodRange(
                            selectedGroup.report_start_date,
                            selectedGroup.report_end_date,
                          )
                        : "Deck versions"}
                    </h2>
                    <p className="text-xs text-gray-400 mt-0.5">
                      {selectedGroup?.track_label ?? "Select a deck set"}
                    </p>
                  </div>
                </div>
              </div>
              <div className="flex-1 min-h-0 overflow-auto p-6">
                {selectedGroup ? (
                  <div className="flex flex-row flex-wrap gap-4 max-w-6xl content-start">
                    {selectedGroup.variants.map((deck) => (
                      <button
                        key={deckCardKey(deck)}
                        type="button"
                        onClick={() => openDeck(deck)}
                        className="text-left bg-white border border-gray-200 rounded-xl overflow-hidden shadow-sm hover:shadow-md hover:border-brand-red/30 transition-all group w-full sm:w-[calc(50%-0.5rem)] xl:w-[calc(33.333%-0.67rem)] max-w-sm"
                      >
                        <DeckThumbnail
                          thumbnailUrl={deck.thumbnail_url}
                          variant={deck.variant}
                          hasCloud={Boolean(deck.cloud_web_url)}
                        />
                        <div className="p-4">
                          <p className="text-sm font-semibold text-gray-800 group-hover:text-brand-red transition-colors truncate">
                            {deck.variant_label ?? `V${deck.variant ?? 1} Cadence`}
                          </p>
                          <DeckMeta deck={deck} />
                        </div>
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="flex flex-col items-center justify-center py-20 text-center text-gray-400">
                    <FolderOpen className="w-10 h-10 mb-3" />
                    <p className="text-sm">Select a reporting period</p>
                  </div>
                )}
              </div>
            </div>

            {/* Panel 3: deck detail */}
            <div className="w-1/3 h-full min-h-0 flex flex-col shrink-0">
              {displayedDeck ? (
                <>
                  <div className="px-6 py-4 bg-white border-b border-gray-200 flex-shrink-0">
                    <div className="flex items-center justify-between gap-3">
                      <div className="flex items-center gap-3 min-w-0">
                        <button
                          type="button"
                          onClick={goBack}
                          className="flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-semibold text-gray-600 border border-gray-300 rounded-lg hover:bg-gray-50 flex-shrink-0"
                        >
                          <ArrowLeft className="w-3.5 h-3.5" />
                          Back
                        </button>
                        <div className="min-w-0">
                          <h2 className="text-base font-semibold text-gray-800 truncate">
                            {formatPeriodRange(
                              displayedDeck.report_start_date,
                              displayedDeck.report_end_date,
                            )}
                          </h2>
                          <p
                            className="text-xs text-gray-400 mt-0.5 truncate"
                            title={displayedDeck.filename}
                          >
                            {displayedDeck.track_label}
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center gap-2 flex-shrink-0">
                        {displayedDeck.cloud_web_url ? (
                          <a
                            href={displayedDeck.cloud_web_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold border border-blue-200 text-blue-700 rounded-lg hover:bg-blue-50"
                          >
                            <ExternalLink className="w-3.5 h-3.5" />
                            SharePoint
                          </a>
                        ) : null}
                        <a
                          href={displayedDeck.download_url}
                          download={displayedDeck.filename}
                          className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-white bg-brand-orange rounded-lg hover:bg-brand-orange-hover"
                        >
                          <Download className="w-3.5 h-3.5" />
                          Download
                        </a>
                      </div>
                    </div>
                  </div>
                  <CadenceDeckDetailBody
                    title="Cadence deck"
                    subtitle={formatPeriodRange(
                      displayedDeck.report_start_date,
                      displayedDeck.report_end_date,
                    )}
                    thumbnailUrl={cadenceDeckThumbnailUrl(
                      displayedDeck.report_start_date,
                      displayedDeck.report_end_date,
                      displayedDeck.project_ids,
                      displayedDeck.variant ?? 1,
                      displayedDeck.thumbnail_url,
                    )}
                    cloudWebUrl={displayedDeck.cloud_web_url}
                    downloadUrl={displayedDeck.download_url}
                    downloadFilename={displayedDeck.filename}
                  />
                </>
              ) : (
                <div className="flex flex-col items-center justify-center h-full text-center text-gray-400">
                  <Presentation className="w-10 h-10 mb-3" />
                  <p className="text-sm">Select a deck to view details</p>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}