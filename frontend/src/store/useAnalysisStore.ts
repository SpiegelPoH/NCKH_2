import { create } from "zustand";
import {
  AnalysisResultSchema,
  type AnalysisResult,
  type FindingStatus,
} from "../schemas/analysis.schema";

type FilterableStatus = Exclude<FindingStatus, "MATCH">;

const DEFAULT_MAX_SOURCE_CHARS = 5000;
const DEFAULT_MAX_REFERENCE_CHARS = 5000;

function parsePositiveIntEnv(raw: string | undefined, fallback: number): number {
  if (!raw) return fallback;
  const parsed = Number.parseInt(raw, 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

function isHighSurrogate(code: number): boolean {
  return code >= 0xd800 && code <= 0xdbff;
}

function isSentenceBoundary(text: string, index: number): boolean {
  const ch = text[index];
  if (ch === "!" || ch === "?" || ch === ";" || ch === "…") {
    return true;
  }
  if (ch !== ".") return false;

  const next = text[index + 1];
  if (next === undefined) return true;
  if (/\d/.test(next)) return false;
  if (!/\s/.test(next)) return false;

  const prefix = text.slice(Math.max(0, index - 8), index + 1).toLowerCase();
  if (/(?:khoản|điều|mục|tp|qđ|nđ|tt)\.$/.test(prefix)) {
    return false;
  }
  return true;
}

export function truncateAtSentenceBoundary(
  input: string,
  maxChars: number,
  minRatio = 0.5
): { text: string; truncated: boolean } {
  const limit = Math.max(0, Math.floor(maxChars));
  if (input.length <= limit) {
    return { text: input, truncated: false };
  }

  let end = limit;
  if (end > 0 && isHighSurrogate(input.charCodeAt(end - 1))) {
    end -= 1;
  }

  const minSearchIndex = Math.floor(end * minRatio);

  for (let i = end - 1; i >= minSearchIndex; i--) {
    if (isSentenceBoundary(input, i)) {
      return {
        text: input.slice(0, i + 1).trimEnd(),
        truncated: true,
      };
    }
  }

  for (let i = end - 1; i >= minSearchIndex; i--) {
    if (/\s/.test(input[i])) {
      return {
        text: input.slice(0, i).trimEnd(),
        truncated: true,
      };
    }
  }

  return {
    text: input.slice(0, end).trimEnd(),
    truncated: true,
  };
}

interface AnalysisState {
  sourceText: string;
  referenceText: string;
  sourceTruncated: boolean;
  referenceTruncated: boolean;
  analysisResult: AnalysisResult | null;
  isLoading: boolean;
  error: string | null;
  selectedFindingId: string | null;
  selectedNodeId: string | null;
  visibleStatuses: Record<FilterableStatus, boolean>;

  setSourceText: (text: string, maxChars?: number) => void;
  setReferenceText: (text: string, maxChars?: number) => void;
  setAnalysisResultFromRaw: (raw: unknown) => boolean;
  clearAnalysis: () => void;
  setLoading: (loading: boolean) => void;
  selectFinding: (findingId: string | null) => void;
  selectNode: (nodeId: string | null) => void;
  toggleStatusFilter: (status: FilterableStatus) => void;
}

export const useAnalysisStore = create<AnalysisState>((set) => ({
  sourceText: "",
  referenceText: "",
  sourceTruncated: false,
  referenceTruncated: false,
  analysisResult: null,
  isLoading: false,
  error: null,
  selectedFindingId: null,
  selectedNodeId: null,
  visibleStatuses: {
    MISMATCH: true,
    DEVIATION: true,
    AMBIGUOUS: true,
  },

  setSourceText: (sourceText, maxChars) => {
    const limit =
      maxChars ??
      parsePositiveIntEnv(
        import.meta.env.VITE_MAX_SOURCE_CHARS as string | undefined,
        DEFAULT_MAX_SOURCE_CHARS
      );
    const result = truncateAtSentenceBoundary(sourceText, limit);
    set({
      sourceText: result.text,
      sourceTruncated: result.truncated,
    });
  },

  setReferenceText: (referenceText, maxChars) => {
    const limit =
      maxChars ??
      parsePositiveIntEnv(
        import.meta.env.VITE_MAX_REFERENCE_CHARS as string | undefined,
        DEFAULT_MAX_REFERENCE_CHARS
      );
    const result = truncateAtSentenceBoundary(referenceText, limit);
    set({
      referenceText: result.text,
      referenceTruncated: result.truncated,
    });
  },

  setAnalysisResultFromRaw: (raw) => {
    const parsed = AnalysisResultSchema.safeParse(raw);
    if (!parsed.success) {
      set({
        isLoading: false,
        analysisResult: null,
        error: "Dữ liệu phân tích không khớp schema Zod.",
      });
      return false;
    }

    const firstFinding = parsed.data.findings[0] ?? null;
    set({
      isLoading: false,
      error: null,
      analysisResult: parsed.data,
      selectedFindingId: firstFinding?.id ?? null,
      selectedNodeId: firstFinding?.node_id ?? null,
    });
    return true;
  },

  clearAnalysis: () =>
    set({
      analysisResult: null,
      error: null,
      selectedFindingId: null,
      selectedNodeId: null,
    }),

  setLoading: (isLoading) => set({ isLoading }),

  selectFinding: (findingId) =>
    set((state) => {
      const found = state.analysisResult?.findings.find(
        (f) => f.id === findingId
      );
      return {
        selectedFindingId: findingId,
        selectedNodeId: found?.node_id ?? state.selectedNodeId,
      };
    }),

  selectNode: (nodeId) =>
    set((state) => {
      const found = state.analysisResult?.findings.find(
        (f) => f.node_id === nodeId
      );
      return {
        selectedNodeId: nodeId,
        selectedFindingId: found?.id ?? state.selectedFindingId,
      };
    }),

  toggleStatusFilter: (status) =>
    set((state) => ({
      visibleStatuses: {
        ...state.visibleStatuses,
        [status]: !state.visibleStatuses[status],
      },
    })),
}));
