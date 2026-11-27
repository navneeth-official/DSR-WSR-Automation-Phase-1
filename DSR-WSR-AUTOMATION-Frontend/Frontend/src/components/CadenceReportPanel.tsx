import { Download, ExternalLink, Loader2, RefreshCw } from "lucide-react";
import {
  cadenceDeckThumbnailUrl,
  type CadenceGenerateResponse,
  type CadenceTemplateItem,
} from "@/api/cadence";
import { CadenceDeckDetailBody } from "@/components/CadenceDeckDetailBody";
import { FloatingNotice } from "@/components/ui/FloatingNotice";
import { VariantRibbon, variantBadgeLabel } from "@/components/wsr/VariantRibbon";

interface CadenceReportPanelProps {
  startIso: string;
  endIso: string;
  selectedTemplate: CadenceTemplateItem | null;
  result: CadenceGenerateResponse | null;
  loading: boolean;
  loadingMessage: string;
  error: string;
  downloadUrl: string;
  onRegenerate: () => void;
  onChangeTemplate: () => void;
  variantNotice?: string;
  variantNoticeExiting?: boolean;
  onDismissVariantNotice?: () => void;
}

export function CadenceReportPanel({
  startIso,
  endIso,
  selectedTemplate,
  result,
  loading,
  loadingMessage,
  error,
  downloadUrl,
  onRegenerate,
  onChangeTemplate,
  variantNotice = "",
  variantNoticeExiting = false,
  onDismissVariantNotice,
}: CadenceReportPanelProps) {
  const activeVariant = result?.variant ?? 1;
  const cloudUrl = result?.cloud_web_url ?? result?.onedrive_web_url ?? null;
  const cloudOpenLabel =
    result?.cloud_provider === "sharepoint"
      ? "Open in SharePoint"
      : result?.cloud_provider === "google_drive"
        ? "Open in Google Drive"
        : result?.cloud_provider === "onedrive"
          ? "Open in OneDrive"
          : "Open in SharePoint";

  return (
    <div className="relative flex flex-col h-full min-h-0 bg-brand-cream">
      {variantNotice ? (
        <FloatingNotice
          message={variantNotice}
          exiting={variantNoticeExiting}
          onDismiss={onDismissVariantNotice ?? (() => {})}
          tone="info"
          className="absolute top-4 left-1/2 z-20 w-[min(calc(100%-3rem),32rem)] -translate-x-1/2 text-xs"
        />
      ) : null}
      <div className="flex items-center justify-between gap-3 px-6 py-3 bg-white border-b border-gray-200 flex-shrink-0 overflow-hidden">
        {activeVariant > 1 ? (
          <VariantRibbon label={variantBadgeLabel(activeVariant)} />
        ) : null}
        <div className="min-w-0">
          <h3 className="text-sm font-semibold text-gray-800">Cadence Deck</h3>
          <p className="text-xs text-gray-400 mt-0.5 truncate">
            {startIso} → {endIso}
            {result
              ? ` · ${result.meta.story_count} stories · ${result.meta.slide_count} slides`
              : ""}
            {selectedTemplate
              ? ` · ${selectedTemplate.original_filename || selectedTemplate.filename}`
              : ""}
          </p>
        </div>
        <div className="flex items-center gap-2 flex-shrink-0">
          <button
            type="button"
            onClick={onChangeTemplate}
            disabled={loading}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-brand-red border border-brand-red/30 rounded-lg hover:bg-brand-red/10 disabled:opacity-50"
          >
            Change template
          </button>
          <button
            type="button"
            onClick={onRegenerate}
            disabled={loading}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold border border-gray-300 rounded-lg hover:bg-gray-50 disabled:opacity-50"
          >
            {loading ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <RefreshCw className="w-3.5 h-3.5" />
            )}
            Regenerate
          </button>
          <a
            href={downloadUrl}
            download={result?.filename ?? `Cadence_${startIso}_${endIso}.pptx`}
            className={`flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-white rounded-lg transition-colors ${
              loading || error || !result
                ? "pointer-events-none opacity-50 bg-brand-orange/40"
                : "bg-brand-orange hover:bg-brand-orange-hover"
            }`}
          >
            <Download className="w-3.5 h-3.5" />
            Download PPT
          </a>
          {cloudUrl ? (
            <a
              href={cloudUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold border border-brand-red/30 text-brand-red rounded-lg hover:bg-brand-red/10"
            >
              <ExternalLink className="w-3.5 h-3.5" />
              {cloudOpenLabel}
            </a>
          ) : null}
        </div>
      </div>

      <div className="flex-1 min-h-0 overflow-hidden">
        {loading && (
          <div className="flex flex-col items-center justify-center h-full text-center px-6">
            <Loader2 className="w-10 h-10 text-brand-red animate-spin mb-4" />
            <p className="text-sm font-semibold text-gray-700">{loadingMessage}</p>
            <p className="text-xs text-gray-400 mt-1 max-w-md">
              {startIso} → {endIso}. Building slides from sprint data; this may take a minute.
            </p>
          </div>
        )}

        {!loading && error && (
          <div className="max-w-2xl mx-auto bg-red-50 border border-red-200 rounded-xl p-5 m-6">
            <p className="text-sm font-semibold text-red-700">Generation failed</p>
            <p className="text-xs text-red-600 mt-2 whitespace-pre-wrap">{error}</p>
            <button
              type="button"
              onClick={onRegenerate}
              className="mt-4 text-xs font-semibold text-red-700 underline"
            >
              Try again
            </button>
          </div>
        )}

        {!loading && !error && result && (
          <CadenceDeckDetailBody
            title="Cadence deck ready"
            subtitle={`${startIso} – ${endIso}`}
            thumbnailUrl={cadenceDeckThumbnailUrl(
              startIso,
              endIso,
              result.project_ids,
              result.variant ?? 1,
            )}
            cloudWebUrl={cloudUrl}
            downloadUrl={downloadUrl}
            downloadFilename={result.filename}
            cloudOpenLabel={cloudOpenLabel}
          />
        )}
      </div>
    </div>
  );
}