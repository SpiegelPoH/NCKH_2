import { useAnalysisStore } from "../../store/useanalysisstore";

function parsePositiveIntEnv(raw: string | undefined, fallback: number): number {
  if (!raw) return fallback;
  const parsed = Number.parseInt(raw, 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

const SOURCE_LIMIT = parsePositiveIntEnv(
  import.meta.env.VITE_MAX_SOURCE_CHARS as string | undefined,
  5000
);
const REFERENCE_LIMIT = parsePositiveIntEnv(
  import.meta.env.VITE_MAX_REFERENCE_CHARS as string | undefined,
  5000
);

export function DocumentInputsSection() {
  const sourceText = useAnalysisStore((s) => s.sourceText);
  const referenceText = useAnalysisStore((s) => s.referenceText);
  const sourceTruncated = useAnalysisStore((s) => s.sourceTruncated);
  const referenceTruncated = useAnalysisStore((s) => s.referenceTruncated);
  const setSourceText = useAnalysisStore((s) => s.setSourceText);
  const setReferenceText = useAnalysisStore((s) => s.setReferenceText);

  return (
    <section className="grid grid-cols-1 gap-4 md:grid-cols-2">
      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between text-sm">
          <label htmlFor="source-text" className="font-medium">
            Văn bản nguồn
          </label>
          <span className="font-mono tabular-nums text-xs opacity-75">
            {sourceText.length} / {SOURCE_LIMIT}
          </span>
        </div>
        <textarea
          id="source-text"
          rows={8}
          value={sourceText}
          onChange={(e) => setSourceText(e.target.value, SOURCE_LIMIT)}
          className="rounded border p-3 font-sans text-sm"
        />
        {sourceTruncated && (
          <p className="text-xs text-amber-600">
            Đã tự động cắt lùi về ranh giới câu gần nhất do vượt giới hạn.
          </p>
        )}
      </div>

      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between text-sm">
          <label htmlFor="reference-text" className="font-medium">
            Văn bản đối chiếu
          </label>
          <span className="font-mono tabular-nums text-xs opacity-75">
            {referenceText.length} / {REFERENCE_LIMIT}
          </span>
        </div>
        <textarea
          id="reference-text"
          rows={8}
          value={referenceText}
          onChange={(e) => setReferenceText(e.target.value, REFERENCE_LIMIT)}
          className="rounded border p-3 font-sans text-sm"
        />
        {referenceTruncated && (
          <p className="text-xs text-amber-600">
            Đã tự động cắt lùi về ranh giới câu gần nhất do vượt giới hạn.
          </p>
        )}
      </div>
    </section>
  );
}
