import { Download, ExternalLink, FileText } from "lucide-react";

interface CadenceDeckDetailBodyProps {
  title: string;
  subtitle: string;
  thumbnailUrl: string | null;
  cloudWebUrl?: string | null;
  downloadUrl: string;
  downloadFilename: string;
  cloudOpenLabel?: string;
}

export function CadenceDeckDetailBody({
  title,
  subtitle,
  thumbnailUrl,
  cloudWebUrl,
  downloadUrl,
  downloadFilename,
  cloudOpenLabel = "Open in SharePoint",
}: CadenceDeckDetailBodyProps) {
  return (
    <div className="flex-1 min-h-0 overflow-auto p-6">
      <div className="max-w-md mx-auto text-center">
        <div className="aspect-video bg-gray-100 rounded-xl overflow-hidden border border-gray-200 shadow-sm">
          {thumbnailUrl ? (
            <img src={thumbnailUrl} alt="" className="w-full h-full object-cover" loading="lazy" />
          ) : (
            <div className="w-full h-full flex flex-col items-center justify-center text-gray-400 gap-2">
              <FileText className="w-8 h-8" />
            </div>
          )}
        </div>
        <p className="text-base font-semibold text-gray-800 mt-4">{title}</p>
        <p className="text-xs text-gray-500 mt-1">{subtitle}</p>
        <div className="flex flex-wrap items-center justify-center gap-2 mt-5">
          {cloudWebUrl ? (
            <a
              href={cloudWebUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-2 px-4 py-2 text-sm font-semibold text-white bg-blue-600 rounded-lg hover:bg-blue-700 shadow"
            >
              <ExternalLink className="w-4 h-4" />
              {cloudOpenLabel}
            </a>
          ) : null}
          <a
            href={downloadUrl}
            download={downloadFilename}
            className="flex items-center gap-2 px-4 py-2 text-sm font-semibold text-white bg-brand-orange rounded-lg hover:bg-brand-orange-hover shadow"
          >
            <Download className="w-4 h-4" />
            Download PPT
          </a>
        </div>
        {!cloudWebUrl ? (
          <p className="mt-3 text-[11px] text-gray-400">No SharePoint link yet — use Download PPT.</p>
        ) : null}
      </div>
    </div>
  );
}