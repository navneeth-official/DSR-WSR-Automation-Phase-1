import { useCallback, useEffect, useRef, useState } from "react";

import { Check, Loader2, Presentation, Upload, X } from "lucide-react";

import {

  CADENCE_DRAFT_TEMPLATE_ID,

  cancelStagedCadenceTemplate,

  fetchCadenceTemplates,

  saveStagedCadenceTemplate,

  stageCadenceTemplate,

  type CadenceTemplateItem,

} from "@/api/cadence";



function formatUpdatedAt(iso: string): string {

  const d = new Date(iso);

  if (Number.isNaN(d.getTime())) return iso;

  return d.toLocaleString("en-GB", {

    day: "2-digit",

    month: "short",

    year: "numeric",

    hour: "2-digit",

    minute: "2-digit",

  });

}



export function CadenceTemplateSidebar({

  selectedId,

  onSelect,

  onDraftStateChange,

}: {

  selectedId: string | null;

  onSelect: (id: string | null, item: CadenceTemplateItem | null) => void;

  onDraftStateChange?: (hasDraft: boolean) => void;

}) {

  const fileInputRef = useRef<HTMLInputElement>(null);

  const [templates, setTemplates] = useState<CadenceTemplateItem[]>([]);

  const [draft, setDraft] = useState<CadenceTemplateItem | null>(null);

  const [loading, setLoading] = useState(true);

  const [uploading, setUploading] = useState(false);

  const [saving, setSaving] = useState(false);

  const [error, setError] = useState("");

  const selectedIdRef = useRef(selectedId);

  const onSelectRef = useRef(onSelect);



  selectedIdRef.current = selectedId;

  onSelectRef.current = onSelect;



  const allItems = draft ? [draft, ...templates] : templates;

  const hasPendingDraft = draft != null;



  useEffect(() => {

    onDraftStateChange?.(hasPendingDraft);

  }, [hasPendingDraft, onDraftStateChange]);



  const loadTemplates = useCallback(async (options?: { pickDefault?: boolean }) => {

    setLoading(true);

    setError("");

    try {

      const res = await fetchCadenceTemplates();

      setTemplates(res.templates);

      setDraft(res.draft);



      const items = res.draft ? [res.draft, ...res.templates] : res.templates;

      const currentId = selectedIdRef.current;



      if (options?.pickDefault) {

        const pick =

          res.templates.find((t) => t.id === res.default_template_id) ??

          res.templates[0] ??

          res.draft ??

          null;

        onSelectRef.current(pick?.id ?? null, pick);

      } else if (currentId && !items.some((item) => item.id === currentId)) {

        const fallback = res.templates[0] ?? res.draft ?? null;

        onSelectRef.current(fallback?.id ?? null, fallback);

      }

    } catch (err) {

      setTemplates([]);

      setDraft(null);

      setError(err instanceof Error ? err.message : "Failed to load templates");

    } finally {

      setLoading(false);

    }

  }, []);



  useEffect(() => {

    void loadTemplates({ pickDefault: true });

  }, [loadTemplates]);



  const handleFileSelected = async (file: File | undefined) => {

    if (!file) return;

    if (!file.name.toLowerCase().endsWith(".pptx")) {

      setError("Please upload a .pptx file.");

      return;

    }



    setUploading(true);

    setError("");

    try {

      const staged = await stageCadenceTemplate(file);

      const draftItem: CadenceTemplateItem = {

        id: staged.id,

        filename: staged.filename,

        original_filename: staged.original_filename,

        updated_at: staged.updated_at,

        slide_count: staged.slide_count,

        file_size_bytes: staged.file_size_bytes,

        is_draft: true,

        thumbnail_url: staged.thumbnail_url,

      };

      setDraft(draftItem);

      onSelect(staged.id, draftItem);

    } catch (err) {

      setError(err instanceof Error ? err.message : "Upload failed");

    } finally {

      setUploading(false);

      if (fileInputRef.current) fileInputRef.current.value = "";

    }

  };



  const handleSaveDraft = async () => {

    setSaving(true);

    setError("");

    try {

      const saved = await saveStagedCadenceTemplate();

      setDraft(null);

      await loadTemplates();

      onSelect(saved.id, saved);

    } catch (err) {

      setError(err instanceof Error ? err.message : "Failed to save template");

    } finally {

      setSaving(false);

    }

  };



  const handleCancelDraft = async () => {

    setSaving(true);

    setError("");

    try {

      await cancelStagedCadenceTemplate();

      setDraft(null);

      const fallback = templates[0] ?? null;

      onSelect(fallback?.id ?? null, fallback);

      await loadTemplates();

    } catch (err) {

      setError(err instanceof Error ? err.message : "Failed to discard draft");

    } finally {

      setSaving(false);

    }

  };



  const isDraftSelected = selectedId === CADENCE_DRAFT_TEMPLATE_ID;



  return (

    <aside className="w-[220px] flex-shrink-0 border-r border-gray-200 bg-white flex flex-col min-h-0">

      <div className="px-3 py-2.5 border-b border-gray-200">

        <p className="text-[10px] font-bold text-gray-500 uppercase tracking-wider">

          Cadence template

        </p>

        <p className="text-[10px] text-gray-400 mt-0.5">

          Newest first — upload saves to SharePoint

        </p>

      </div>



      <div className="flex-1 overflow-y-auto p-2 space-y-2 min-h-0">

        {loading && (

          <div className="flex items-center justify-center py-8 text-gray-400">

            <Loader2 className="w-5 h-5 animate-spin" />

          </div>

        )}



        {!loading && error ? (

          <p className="px-2 py-2 text-xs text-red-600 text-center">{error}</p>

        ) : null}



        {!loading && allItems.length === 0 && (

          <div className="px-2 py-6 text-center">

            <Presentation className="w-8 h-8 text-gray-300 mx-auto mb-2" />

            <p className="text-xs text-gray-500">No saved templates yet</p>

          </div>

        )}



        {!loading &&

          allItems.map((item) => {

            const selected = item.id === selectedId;

            return (

              <button

                key={item.id}

                type="button"

                onClick={() => onSelect(item.id, item)}

                className={`w-full rounded-lg border text-left overflow-hidden transition-all ${

                  selected

                    ? "border-brand-red ring-2 ring-brand-red/30 shadow-sm"

                    : "border-gray-200 hover:border-gray-300 hover:shadow-sm"

                }`}

              >

                <div className="aspect-[16/10] bg-gray-100 relative">

                  {item.thumbnail_url ? (

                    <img src={item.thumbnail_url} alt="" className="w-full h-full object-cover" />

                  ) : (

                    <div className="w-full h-full flex items-center justify-center">

                      <Presentation className="w-10 h-10 text-gray-300" />

                    </div>

                  )}

                  {selected ? (

                    <span className="absolute top-1.5 right-1.5 inline-flex items-center justify-center w-5 h-5 rounded-full bg-brand-red text-white">

                      <Check className="w-3 h-3" />

                    </span>

                  ) : null}

                  {item.is_draft ? (

                    <span className="absolute top-1.5 left-1.5 px-1.5 py-0.5 rounded bg-amber-500 text-[9px] font-semibold text-white uppercase">

                      New

                    </span>

                  ) : null}

                </div>

                <div className="px-2 py-1.5 bg-white">

                  <p

                    className="text-[11px] font-medium text-gray-800 line-clamp-2"

                    title={item.original_filename || item.filename}

                  >

                    {item.original_filename || item.filename}

                  </p>

                  <p className="text-[10px] text-gray-400 mt-0.5">{formatUpdatedAt(item.updated_at)}</p>

                </div>

              </button>

            );

          })}

      </div>



      {isDraftSelected && (

        <div className="px-2 py-2 border-t border-gray-200 space-y-2">

          <button

            type="button"

            disabled={saving}

            onClick={() => void handleSaveDraft()}

            className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-brand-orange text-xs font-medium text-white hover:bg-brand-orange-hover disabled:opacity-60"

          >

            {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Check className="w-3.5 h-3.5" />}

            Save to SharePoint

          </button>

          <button

            type="button"

            disabled={saving}

            onClick={() => void handleCancelDraft()}

            className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-60"

          >

            <X className="w-3.5 h-3.5" />

            Cancel

          </button>

        </div>

      )}



      <div className="p-2 border-t border-gray-200">

        <input

          ref={fileInputRef}

          type="file"

          accept=".pptx,application/vnd.openxmlformats-officedocument.presentationml.presentation"

          className="hidden"

          onChange={(e) => void handleFileSelected(e.target.files?.[0])}

        />

        <button

          type="button"

          disabled={uploading || saving || hasPendingDraft}

          onClick={() => fileInputRef.current?.click()}

          className="w-full inline-flex items-center justify-center gap-2 px-3 py-2 rounded-lg border border-brand-red/30 text-brand-red text-xs font-medium hover:bg-brand-red/10 disabled:opacity-60 disabled:cursor-not-allowed"

          title={

            hasPendingDraft

              ? "Save or cancel the uploaded template before uploading another."

              : undefined

          }

        >

          {uploading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Upload className="w-3.5 h-3.5" />}

          {uploading ? "Uploading…" : "Upload template"}

        </button>

      </div>

    </aside>

  );

}


