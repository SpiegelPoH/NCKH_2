import { create } from "zustand";
import {
  AnalysisResultSchema,
  type AnalysisResult,
  type FindingStatus,
} from "../schemas/analysis.schema";

type FilterableStatus = Exclude<FindingStatus, "MATCH">;

interface AnalysisState {
  sourceText: string;
  referenceText: string;
  analysisResult: AnalysisResult | null;
  isLoading: boolean;
  error: string | null;
  selectedFindingId: string | null;
  selectedNodeId: string | null;
  visibleStatuses: Record<FilterableStatus, boolean>;

  setSourceText: (text: string) => void;
  setReferenceText: (text: string) => void;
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
  analysisResult: null,
  isLoading: false,
  error: null,
  selectedFindingId: null,
  selectedNodeId: null,
  visibleStatuses: {
    MISMATCH: true,
    DEVIATION: true,
    GRAY_ZONE: true,
  },

  setSourceText: (sourceText) => set({ sourceText: sourceText.slice(0, 5000) }),
  setReferenceText: (referenceText) =>
    set({ referenceText: referenceText.slice(0, 5000) }),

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
