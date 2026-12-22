import { useMemo, useState } from "react";
import { analyzeDocuments } from "../../services/analysisservice";
import type { FindingStatus } from "../../schemas/analysis.schema";
import { useAnalysisStore } from "../../store/useanalysisstore";


type FilterableStatus = Exclude<FindingStatus, "MATCH">;

const FILTERABLE_STATUSES: FilterableStatus[] = [
  "MISMATCH",
  "DEVIATION",
  "AMBIGUOUS",
];

const STATUS_META: Record<
  FilterableStatus,
  { label: string; badgeClass: string }
> = {
  MISMATCH: {
    label: "Không khớp",
    badgeClass: "border-red-500/40 bg-red-500/10 text-red-700",
  },
  DEVIATION: {
    label: "Sai lệch",
    badgeClass: "border-amber-500/40 bg-amber-500/10 text-amber-800",
  },
  AMBIGUOUS: {
    label: "Mơ hồ",
    badgeClass: "border-slate-500/40 bg-slate-500/10 text-slate-700",
  },
};

export function AnalysisWorkspace() {
  const sourceText = useAnalysisStore((s) => s.sourceText);
  const referenceText = useAnalysisStore((s) => s.referenceText);
  const analysisResult = useAnalysisStore((s) => s.analysisResult);
  const isLoading = useAnalysisStore((s) => s.isLoading);
  const error = useAnalysisStore((s) => s.error);
  const selectedFindingId = useAnalysisStore((s) => s.selectedFindingId);
  const visibleStatuses = useAnalysisStore((s) => s.visibleStatuses);
  const selectFinding = useAnalysisStore((s) => s.selectFinding);
  const toggleStatusFilter = useAnalysisStore((s) => s.toggleStatusFilter);

  const [submitNotice, setSubmitNotice] = useState<string | null>(null);

  const filteredFindings = useMemo(() => {
    const findings = analysisResult?.findings ?? [];
    return findings.filter((item) => {
      if (item.status === "MATCH") return false;
      return visibleStatuses[item.status];
    });
  }, [analysisResult, visibleStatuses]);

  const handleAnalyze = async () => {
    setSubmitNotice(null);
    const result = await analyzeDocuments({
      sourceText,
      referenceText,
    });

    if (result.sourceTruncated || result.referenceTruncated) {
      setSubmitNotice(
        "Một hoặc cả hai văn bản đã được cắt lùi về ranh giới câu trước khi gửi."
      );
    }
  };

  return (
    <section className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b pb-3">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleAnalyze}
            disabled={isLoading}
            className="rounded bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isLoading ? "Đang phân tích..." : "Phân tích đối chiếu"}
          </button>

          {submitNotice && (
            <span className="text-xs text-amber-700">{submitNotice}</span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {FILTERABLE_STATUSES.map((status) => {
            const active = visibleStatuses[status];
            const meta = STATUS_META[status];
            return (
              <button
                key={status}
                type="button"
                aria-pressed={active}
                onClick={() => toggleStatusFilter(status)}
                className={`rounded border px-2.5 py-1 text-xs font-medium transition ${
                  active
                    ? meta.badgeClass
                    : "border-slate-200 bg-transparent text-slate-400"
                }`}
              >
                {meta.label}
              </button>
            );
          })}
        </div>
      </div>

      {isLoading ? (
        <div className="rounded border p-6 text-sm text-slate-600">
          Đang đối chiếu mệnh đề, cây cấu trúc và đồ thị...
        </div>
      ) : error ? (
        <div
          role="alert"
          className="rounded border border-red-300 bg-red-50 p-4 text-sm text-red-800"
        >
          {error}
        </div>
      ) : !analysisResult ? (
        <div className="rounded border border-dashed p-6 text-sm text-slate-500">
          Chưa có kết quả phân tích. Nhập hai văn bản và bấm{" "}
          <strong>Phân tích đối chiếu</strong>.
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <div className="flex items-center justify-between text-xs text-slate-600">
            <span>
              Hiển thị{" "}
              <strong className="tabular-nums">{filteredFindings.length}</strong>{" "}
              /{" "}
              <strong className="tabular-nums">
                {analysisResult.findings.length}
              </strong>{" "}
              điểm phát hiện
            </span>
            <span className="tabular-nums">
              Điểm liên quan:{" "}
              {(analysisResult.relatedness_score * 100).toFixed(1)}%
            </span>
          </div>

          {filteredFindings.length === 0 ? (
            <div className="rounded border p-4 text-sm text-slate-500">
              Không có điểm phát hiện nào khớp với bộ lọc hiện tại.
            </div>
          ) : (
            <ul className="flex flex-col gap-2">
              {filteredFindings.map((finding) => {
                const isSelected = finding.id === selectedFindingId;
                const meta =
                  finding.status === "MATCH"
                    ? null
                    : STATUS_META[finding.status];

                return (
                  <li key={finding.id}>
                    <button
                      type="button"
                      onClick={() => selectFinding(finding.id)}
                      className={`w-full rounded border p-3 text-left transition ${
                        isSelected
                          ? "border-slate-900 bg-slate-50"
                          : "border-slate-200 hover:border-slate-400"
                      }`}
                    >
                      <div className="mb-1 flex items-center justify-between gap-2">
                        <span
                          className={`rounded border px-2 py-0.5 text-xs font-medium ${
                            meta?.badgeClass ?? ""
                          }`}
                        >
                          {meta?.label ?? finding.status}
                        </span>
                        {finding.node_id && (
                          <span className="font-mono text-xs text-slate-500">
                            node: {finding.node_id}
                          </span>
                        )}
                      </div>
                      <p className="text-sm text-slate-800">
                        {finding.summary || "(Không có mô tả chi tiết)"}
                      </p>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
