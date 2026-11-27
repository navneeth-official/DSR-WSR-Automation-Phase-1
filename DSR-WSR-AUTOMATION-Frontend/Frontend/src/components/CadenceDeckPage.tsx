import { useCallback, useEffect, useRef, useState } from "react";

import {

  Download,

  ExternalLink,

  ListOrdered,

  Loader2,

  Presentation,

  RefreshCw,

} from "lucide-react";

import type { TrackResponse } from "@/api/dsr";

import {

  CADENCE_DRAFT_TEMPLATE_ID,

  cadenceDownloadUrl,

  checkCadenceGeneration,

  fetchCadenceEligibleTracks,

  fetchCadenceTemplatePreviewSlides,

  startCadenceJob,

  waitForCadenceJob,

  type CadenceGenerateResponse,

  type CadencePreviewSlide,

  type CadenceTemplateItem,

} from "@/api/cadence";

import { FloatingNotice, useFloatingNotice } from "@/components/ui/FloatingNotice";

import { variantBadgeLabel } from "@/components/wsr/VariantRibbon";

import { CadenceReportPanel } from "@/components/CadenceReportPanel";

import { CadenceTemplateSidebar } from "@/components/CadenceTemplateSidebar";

import { CadenceTrackSelectorModal } from "@/components/CadenceTrackSelectorModal";

import { DateRangePicker } from "@/components/intake/DateRangePicker";

import { WSRPptViewer } from "@/components/WSRPptViewer";



function isoDate(d: Date): string {

  const y = d.getFullYear();

  const m = String(d.getMonth() + 1).padStart(2, "0");

  const day = String(d.getDate()).padStart(2, "0");

  return `${y}-${m}-${day}`;

}



function monthStart(d: Date): Date {

  return new Date(d.getFullYear(), d.getMonth(), 1);

}



function monthEnd(d: Date): Date {

  return new Date(d.getFullYear(), d.getMonth() + 1, 0);

}



export function CadenceDeckPage() {

  const today = new Date();

  const [tracks, setTracks] = useState<TrackResponse[]>([]);

  const [tracksLoading, setTracksLoading] = useState(true);

  const [selectedTrackIds, setSelectedTrackIds] = useState<number[]>([]);
  const [trackSelectorOpen, setTrackSelectorOpen] = useState(false);

  const [selectedTemplateId, setSelectedTemplateId] = useState<string | null>(null);

  const [selectedTemplate, setSelectedTemplate] = useState<CadenceTemplateItem | null>(null);

  const [hasTemplateDraft, setHasTemplateDraft] = useState(false);

  const [previewSlides, setPreviewSlides] = useState<CadencePreviewSlide[]>([]);

  const [previewLoading, setPreviewLoading] = useState(false);

  const previewCacheRef = useRef<Map<string, CadencePreviewSlide[]>>(new Map());



  const [rangeStart, setRangeStart] = useState<Date | null>(() => monthStart(today));

  const [rangeEnd, setRangeEnd] = useState<Date | null>(() => monthEnd(today));



  const [loading, setLoading] = useState(false);

  const [loadingMessage, setLoadingMessage] = useState("");

  const [error, setError] = useState("");

  const [result, setResult] = useState<CadenceGenerateResponse | null>(null);

  const [phase, setPhase] = useState<"compose" | "result">("compose");

  const [duplicateAlert, setDuplicateAlert] = useState("");

  const {
    message: variantNotice,
    exiting: variantNoticeExiting,
    show: showVariantNotice,
    dismiss: dismissVariantNotice,
  } = useFloatingNotice();



  useEffect(() => {

    if (!rangeStart || !rangeEnd || rangeStart > rangeEnd) {

      setTracks([]);

      return;

    }

    let cancelled = false;

    setTracksLoading(true);

    const start = isoDate(rangeStart);

    const end = isoDate(rangeEnd);

    void fetchCadenceEligibleTracks(start, end)

      .then((res) => {

        if (cancelled) return;

        setTracks(res.tracks as TrackResponse[]);

        setSelectedTrackIds((prev) => {

          const allowed = new Set(res.tracks.map((t) => t.project_id));

          return prev.filter((id) => allowed.has(id));

        });

      })

      .catch((err) => {

        if (!cancelled) {

          setTracks([]);

          setError(err instanceof Error ? err.message : "Could not load tracks for this period");

        }

      })

      .finally(() => {

        if (!cancelled) setTracksLoading(false);

      });

    return () => {

      cancelled = true;

    };

  }, [rangeStart, rangeEnd]);



  const orderedTrackIds = selectedTrackIds;



  const templateReady =

    selectedTemplateId != null &&

    selectedTemplateId !== CADENCE_DRAFT_TEMPLATE_ID &&

    !hasTemplateDraft;



  const canGenerate =

    orderedTrackIds.length > 0 &&

    rangeStart !== null &&

    rangeEnd !== null &&

    rangeStart <= rangeEnd &&

    templateReady;



  const startIso = rangeStart ? isoDate(rangeStart) : "";

  const endIso = rangeEnd ? isoDate(rangeEnd) : "";



  const handleConfirmTracks = useCallback((ids: number[]) => {

    setSelectedTrackIds(ids);

    setResult(null);

    setError("");

  }, []);



  const handleRangeChange = useCallback((start: Date | null, end: Date | null) => {

    setRangeStart(start);

    setRangeEnd(end);

    setResult(null);

    setError("");

  }, []);



  const handleTemplateSelect = (id: string | null, item: CadenceTemplateItem | null) => {

    setSelectedTemplateId(id);

    setSelectedTemplate(item);

    setResult(null);

    setError("");

  };



  useEffect(() => {

    if (!selectedTemplate) {

      setPreviewSlides([]);

      return;

    }



    const cached = previewCacheRef.current.get(selectedTemplate.id);

    if (cached?.length) {

      setPreviewSlides(cached);

      setPreviewLoading(false);

      return;

    }



    setPreviewSlides([]);

    let cancelled = false;

    setPreviewLoading(true);

    void (async () => {

      try {

        const slides = await fetchCadenceTemplatePreviewSlides(selectedTemplate.id);

        if (cancelled) return;

        previewCacheRef.current.set(selectedTemplate.id, slides);

        setPreviewSlides(slides);

      } catch {

        if (!cancelled) {

          const fallback = previewCacheRef.current.get(selectedTemplate.id) ?? [];

          setPreviewSlides(fallback);

        }

      } finally {

        if (!cancelled) setPreviewLoading(false);

      }

    })();



    return () => {

      cancelled = true;

    };

  }, [selectedTemplate?.id]);



  const runGenerate = useCallback(

    async (force = false) => {

      if (!canGenerate || !selectedTemplateId) return;

      setLoading(true);

      setLoadingMessage("Checking existing Cadence decks…");

      setError("");

      setResult(null);

      setDuplicateAlert("");

      dismissVariantNotice();

      try {

        const check = await checkCadenceGeneration(

          startIso,

          endIso,

          orderedTrackIds,

          selectedTemplateId,

        );

        if (!check.can_generate && !force) {

          setDuplicateAlert(

            `${check.message} Open Cadence Deck → View Cadence to review the existing deck.`,

          );

          return;

        }

        if (check.reason === "different_template") {

          showVariantNotice(check.message);

        }

        setLoadingMessage("Generating Cadence deck in the background…");

        await startCadenceJob({

          start_date: startIso,

          end_date: endIso,

          project_ids: orderedTrackIds,

          template_filename: selectedTemplateId,

          force,

        });

        const response = await waitForCadenceJob(startIso, endIso, orderedTrackIds);

        if (check.reason === "different_template" || (response.variant ?? 1) > 1) {

          showVariantNotice(

            check.message ||

              `This deck was saved as ${response.variant_label ?? variantBadgeLabel(response.variant ?? 1)}.`,

          );

        }

        setResult(response);

        setPhase("result");

      } catch (err) {

        setResult(null);

        setError(err instanceof Error ? err.message : "Cadence deck generation failed");

      } finally {

        setLoading(false);

      }

    },

    [

      canGenerate,

      startIso,

      endIso,

      orderedTrackIds,

      selectedTemplateId,

      dismissVariantNotice,

      showVariantNotice,

    ],

  );



  const cloudUrl = result?.cloud_web_url ?? result?.onedrive_web_url ?? null;

  const cloudOpenLabel =

    result?.cloud_provider === "sharepoint"

      ? "Open in SharePoint"

      : result?.cloud_provider === "google_drive"

        ? "Open in Google Drive"

        : result?.cloud_provider === "onedrive"

          ? "Open in OneDrive"

          : "Open in SharePoint";

  const downloadUrl =

    result?.download_url ??

    cadenceDownloadUrl(startIso, endIso, orderedTrackIds, result?.variant);



  const showResultBanner = Boolean(result && !loading && !error && phase === "compose");



  if (phase === "result") {

    return (

      <div className="flex flex-col h-full min-h-0">

        <CadenceReportPanel

          startIso={startIso}

          endIso={endIso}

          selectedTemplate={selectedTemplate}

          result={result}

          loading={loading}

          loadingMessage={loadingMessage}

          error={error}

          downloadUrl={downloadUrl}

          onRegenerate={() => void runGenerate(true)}

          variantNotice={variantNotice}

          variantNoticeExiting={variantNoticeExiting}

          onDismissVariantNotice={dismissVariantNotice}

          onChangeTemplate={() => {

            setPhase("compose");

            setResult(null);

            setError("");

          }}

        />

      </div>

    );

  }



  return (

    <div className="relative flex flex-col h-full min-h-0 bg-brand-cream">

      {variantNotice ? (

        <FloatingNotice

          message={variantNotice}

          exiting={variantNoticeExiting}

          onDismiss={dismissVariantNotice}

          tone="info"

          className="absolute top-4 left-1/2 z-20 w-[min(calc(100%-3rem),32rem)] -translate-x-1/2 text-xs"

        />

      ) : null}

      <div className="flex items-center gap-4 px-6 py-3 bg-white border-b border-gray-200 flex-shrink-0">

        <h2 className="text-sm font-semibold text-gray-800 whitespace-nowrap">Generate Cadence</h2>

        <span className="text-sm font-semibold text-gray-700 whitespace-nowrap">Report period:</span>

        <DateRangePicker start={rangeStart} end={rangeEnd} onChange={handleRangeChange} />

        <span className="text-xs text-gray-400 whitespace-nowrap">

          {rangeStart && rangeEnd ? `${startIso} – ${endIso}` : "Select a date range"}

        </span>

        {tracksLoading ? (

          <span className="text-xs text-gray-400">Loading tracks…</span>

        ) : tracks.length > 0 ? (

          <span className="text-xs text-gray-500">

            {tracks.length} track{tracks.length === 1 ? "" : "s"} with data for this period

          </span>

        ) : rangeStart && rangeEnd ? (

          <span className="text-xs text-amber-600">No tracks with data for this period</span>

        ) : null}

      </div>



      <div className="flex flex-1 min-h-0 bg-gray-50 relative overflow-hidden">

        {loading ? (

          <div className="flex flex-1 min-h-0 flex-col bg-white">

            <div className="flex flex-col items-center justify-center flex-1 min-h-0 text-center px-6">

              <Loader2 className="w-10 h-10 text-brand-red animate-spin mb-4" />

              <p className="text-sm font-semibold text-gray-700">{loadingMessage}</p>

              <p className="text-xs text-gray-400 mt-1 max-w-md">

                {startIso} → {endIso}. Building slides from sprint data and accomplishments; this

                may take a minute for large periods.

              </p>

            </div>

          </div>

        ) : (

          <>

            <CadenceTemplateSidebar

              selectedId={selectedTemplateId}

              onSelect={handleTemplateSelect}

              onDraftStateChange={setHasTemplateDraft}

            />



            <div className="flex-1 flex flex-col min-h-0 min-w-0 bg-white overflow-hidden">

              {!loading && duplicateAlert ? (

                <div className="flex-1 min-h-0 overflow-auto">

                  <div className="max-w-2xl mx-auto bg-amber-50 border border-amber-200 rounded-xl p-5 m-6">

                    <p className="text-sm font-semibold text-amber-800">Cadence already generated</p>

                    <p className="text-xs text-amber-700 mt-2 whitespace-pre-wrap">{duplicateAlert}</p>

                  </div>

                </div>

              ) : null}



              {error ? (

                <div className="flex-1 min-h-0 overflow-auto">

                  <div className="max-w-2xl mx-auto bg-red-50 border border-red-200 rounded-xl p-5 m-6">

                    <p className="text-sm font-semibold text-red-700">Generation failed</p>

                    <p className="text-xs text-red-600 mt-2 whitespace-pre-wrap">{error}</p>

                    <button

                      type="button"

                      onClick={() => void runGenerate(true)}

                      className="mt-4 text-xs font-semibold text-red-700 underline"

                    >

                      Try again

                    </button>

                  </div>

                </div>

              ) : (

                <CadenceSetupAndPreview

                  orderedTrackIds={orderedTrackIds}

                  selectedTemplate={selectedTemplate}

                  selectedTemplateId={selectedTemplateId}

                  previewLoading={previewLoading}

                  previewSlides={previewSlides}

                  result={result}

                  showResultBanner={showResultBanner}

                  downloadUrl={downloadUrl}

                  cloudUrl={cloudUrl}

                  cloudOpenLabel={cloudOpenLabel}

                  onRegenerate={() => void runGenerate(true)}

                />

              )}



              {!loading && (

                <CadenceGenerateFooter

                  canGenerate={canGenerate && !loading}

                  loading={loading}

                  onGenerate={() => void runGenerate(false)}

                  onSelectTracks={() => setTrackSelectorOpen(true)}

                  trackCount={orderedTrackIds.length}

                  tracksAvailable={tracks.length > 0}

                  hint={

                    error

                      ? undefined

                      : hasTemplateDraft

                        ? "Save the uploaded template before generating."

                        : orderedTrackIds.length === 0

                          ? tracks.length === 0

                            ? "No tracks have data for this period—change the dates or check sprint imports."

                            : "Use Select tracks to choose tracks and set deck order."

                          : undefined

                  }

                />

              )}

            </div>



            <CadenceTrackSelectorModal

              open={trackSelectorOpen}

              onOpenChange={setTrackSelectorOpen}

              tracks={tracks}

              loading={tracksLoading}

              value={selectedTrackIds}

              onConfirm={handleConfirmTracks}

            />

          </>

        )}

      </div>

    </div>

  );

}



function CadenceSetupAndPreview({

  orderedTrackIds,

  selectedTemplate,

  selectedTemplateId,

  previewLoading,

  previewSlides,

  result,

  showResultBanner,

  downloadUrl,

  cloudUrl,

  cloudOpenLabel,

  onRegenerate,

}: {

  orderedTrackIds: number[];

  selectedTemplate: CadenceTemplateItem | null;

  selectedTemplateId: string | null;

  previewLoading: boolean;

  previewSlides: CadencePreviewSlide[];

  result: CadenceGenerateResponse | null;

  showResultBanner: boolean;

  downloadUrl: string;

  cloudUrl: string | null;

  cloudOpenLabel: string;

  onRegenerate: () => void;

}) {

  return (

    <div className="flex flex-1 min-h-0 flex-col overflow-hidden">

      {orderedTrackIds.length > 0 || selectedTemplate ? (

        <div className="px-6 py-2 bg-white border-b border-gray-200 flex-shrink-0">

          <p className="text-[11px] text-gray-400">

            {orderedTrackIds.length > 0

              ? `${orderedTrackIds.length} track${orderedTrackIds.length === 1 ? "" : "s"} selected`

              : "Select tracks to set deck order"}

            {selectedTemplate

              ? ` · ${selectedTemplate.original_filename || selectedTemplate.filename}`

              : selectedTemplateId

                ? ""

                : " · select a template"}

          </p>

        </div>

      ) : null}



      {showResultBanner && result ? (

        <CadenceResultToolbar

          result={result}

          downloadUrl={downloadUrl}

          cloudUrl={cloudUrl}

          cloudOpenLabel={cloudOpenLabel}

          onRegenerate={onRegenerate}

        />

      ) : null}



      <div className="flex-1 min-h-0 overflow-hidden">

        {previewLoading && previewSlides.length === 0 ? (

          <div className="flex flex-col items-center justify-center h-full text-gray-500">

            <Loader2 className="w-6 h-6 animate-spin mb-2" />

            <p className="text-sm">Loading template preview…</p>

          </div>

        ) : previewSlides.length > 0 && selectedTemplate ? (

          <WSRPptViewer

            previewSlides={previewSlides}

            filename={selectedTemplate.original_filename || selectedTemplate.filename}

            showSlideThumbnails={false}

          />

        ) : (

          <div className="flex flex-col items-center justify-center h-full text-center px-6 text-gray-400">

            <Presentation className="w-12 h-12 mb-3 opacity-40" />

            <p className="text-sm font-medium text-gray-500">

              {selectedTemplateId === CADENCE_DRAFT_TEMPLATE_ID

                ? "Save the uploaded template to SharePoint before generating."

                : "Select a template on the left or upload a new .pptx to preview it here."}

            </p>

          </div>

        )}

      </div>

    </div>

  );

}



function CadenceResultToolbar({

  result,

  downloadUrl,

  cloudUrl,

  cloudOpenLabel,

  onRegenerate,

}: {

  result: CadenceGenerateResponse;

  downloadUrl: string;

  cloudUrl: string | null;

  cloudOpenLabel: string;

  onRegenerate: () => void;

}) {

  return (

    <div className="flex items-center justify-between gap-3 px-6 py-2.5 bg-brand-cream border-b border-gray-200 flex-shrink-0">

      <div className="min-w-0">

        <p className="text-xs font-semibold text-gray-800">Generated deck ready</p>

        <p className="text-[11px] text-gray-500 truncate">

          {result.meta.story_count} stories · {result.meta.slide_count} slides

        </p>

      </div>

      <div className="flex items-center gap-2 flex-shrink-0">

        <button

          type="button"

          onClick={onRegenerate}

          className="flex items-center gap-1.5 px-2.5 py-1 text-[11px] font-semibold border border-gray-300 rounded-lg hover:bg-gray-50"

        >

          <RefreshCw className="w-3 h-3" />

          Regenerate

        </button>

        <a

          href={downloadUrl}

          download={result.filename}

          className="flex items-center gap-1.5 px-2.5 py-1 text-[11px] font-semibold text-white bg-brand-orange hover:bg-brand-orange-hover rounded-lg"

        >

          <Download className="w-3 h-3" />

          Download

        </a>

        {cloudUrl ? (

          <a

            href={cloudUrl}

            target="_blank"

            rel="noopener noreferrer"

            className="flex items-center gap-1.5 px-2.5 py-1 text-[11px] font-semibold border border-brand-red/30 text-brand-red rounded-lg hover:bg-brand-red/10"

          >

            <ExternalLink className="w-3 h-3" />

            {cloudOpenLabel}

          </a>

        ) : null}

      </div>

    </div>

  );

}



function CadenceGenerateFooter({

  canGenerate,

  loading,

  onGenerate,

  onSelectTracks,

  trackCount,

  tracksAvailable,

  hint,

}: {

  canGenerate: boolean;

  loading: boolean;

  onGenerate: () => void;

  onSelectTracks: () => void;

  trackCount: number;

  tracksAvailable: boolean;

  hint?: string;

}) {

  return (

    <div className="flex-shrink-0 px-6 py-3 border-t border-gray-200 bg-gray-50 flex flex-wrap items-center justify-between gap-3">

      {hint ? <p className="text-[11px] text-gray-500">{hint}</p> : <span />}

      <div className="flex items-center gap-2 flex-wrap justify-end">

        <button

          type="button"

          onClick={onSelectTracks}

          disabled={!tracksAvailable || loading}

          className={[

            "inline-flex items-center gap-2 px-4 py-2.5 rounded-lg border text-sm font-medium transition-all",

            tracksAvailable && !loading

              ? "border-brand-red/30 bg-white text-brand-red hover:border-brand-red/40 hover:bg-brand-red/10"

              : "border-gray-200 text-gray-400 bg-gray-50 cursor-not-allowed opacity-60",

          ].join(" ")}

        >

          <ListOrdered
            className={`w-4 h-4 flex-shrink-0 ${tracksAvailable && !loading ? "text-brand-red" : "text-gray-400"}`}
          />

          Select tracks

          {trackCount > 0 ? (

            <span className="text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-brand-red/15 text-brand-red">

              {trackCount}

            </span>

          ) : null}

        </button>

        <button

          type="button"

          onClick={onGenerate}

          disabled={!canGenerate || loading}

          className={[

            "flex items-center gap-2 px-5 py-2.5 text-sm font-semibold rounded-lg transition-colors",

            canGenerate && !loading

              ? "text-white bg-brand-red hover:bg-brand-red-hover shadow-sm"

              : "text-gray-400 bg-gray-100 cursor-not-allowed",

          ].join(" ")}

        >

          {loading ? (

            <Loader2 className="w-4 h-4 animate-spin" />

          ) : (

            <Presentation className="w-4 h-4" />

          )}

          Generate Cadence deck

        </button>

      </div>

    </div>

  );

}


