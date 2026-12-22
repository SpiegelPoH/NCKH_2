import {
  truncateAtSentenceBoundary,
  useAnalysisStore,
} from "../store/useanalysisstore";

const DEFAULT_MAX_SOURCE_CHARS = 5000;
const DEFAULT_MAX_REFERENCE_CHARS = 5000;
const DEFAULT_TIMEOUT_MS = 20000;

function parsePositiveIntEnv(
  raw: string | undefined,
  fallback: number
): number {
  if (!raw) return fallback;
  const parsed = Number.parseInt(raw, 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

export interface AnalyzeRequestPayload {
  sourceText: string;
  referenceText: string;
  maxSourceChars?: number;
  maxReferenceChars?: number;
  timeoutMs?: number;
}

export interface AnalyzeServiceResult {
  ok: boolean;
  error?: string;
  sourceTruncated: boolean;
  referenceTruncated: boolean;
}

function getApiBaseUrl(): string {
  const raw = import.meta.env.VITE_API_BASE_URL as string | undefined;
  return (raw ?? "http://localhost:8000").replace(/\/+$/, "");
}

export async function analyzeDocuments(
  payload: AnalyzeRequestPayload
): Promise<AnalyzeServiceResult> {
  const sourceLimit =
    payload.maxSourceChars ??
    parsePositiveIntEnv(
      import.meta.env.VITE_MAX_SOURCE_CHARS as string | undefined,
      DEFAULT_MAX_SOURCE_CHARS
    );
  const referenceLimit =
    payload.maxReferenceChars ??
    parsePositiveIntEnv(
      import.meta.env.VITE_MAX_REFERENCE_CHARS as string | undefined,
      DEFAULT_MAX_REFERENCE_CHARS
    );
  const timeoutMs =
    payload.timeoutMs ??
    parsePositiveIntEnv(
      import.meta.env.VITE_REQUEST_TIMEOUT_MS as string | undefined,
      DEFAULT_TIMEOUT_MS
    );

  const sourceCut = truncateAtSentenceBoundary(payload.sourceText, sourceLimit);
  const referenceCut = truncateAtSentenceBoundary(
    payload.referenceText,
    referenceLimit
  );

  const sourceText = sourceCut.text.trim();
  const referenceText = referenceCut.text.trim();

  if (!sourceText || !referenceText) {
    return {
      ok: false,
      error: "Vui lòng nhập đủ cả văn bản nguồn và văn bản đối chiếu.",
      sourceTruncated: sourceCut.truncated,
      referenceTruncated: referenceCut.truncated,
    };
  }

  const store = useAnalysisStore.getState();
  store.setLoading(true);
  store.clearAnalysis();

  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(`${getApiBaseUrl()}/api/v1/analyze`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({
        source_text: sourceText,
        reference_text: referenceText,
      }),
      signal: controller.signal,
    });

    if (!response.ok) {
      const errorDetail = (await response.text().catch(() => "")).trim();
      const message = errorDetail
        ? `Máy chủ phân tích trả về mã lỗi ${response.status}: ${errorDetail.slice(0, 200)}`
        : `Máy chủ phân tích trả về mã lỗi ${response.status}.`;
      useAnalysisStore.setState({ isLoading: false, error: message });
      return {
        ok: false,
        error: message,
        sourceTruncated: sourceCut.truncated,
        referenceTruncated: referenceCut.truncated,
      };
    }

    const rawData: unknown = await response.json();
    const isValid = useAnalysisStore.getState().setAnalysisResultFromRaw(rawData);

    if (!isValid) {
      return {
        ok: false,
        error: "Dữ liệu phân tích không khớp schema Zod.",
        sourceTruncated: sourceCut.truncated,
        referenceTruncated: referenceCut.truncated,
      };
    }

    return {
      ok: true,
      sourceTruncated: sourceCut.truncated,
      referenceTruncated: referenceCut.truncated,
    };
  } catch (err) {
    const isAbort = err instanceof DOMException && err.name === "AbortError";
    const message = isAbort
      ? "Yêu cầu phân tích quá thời gian chờ (timeout)."
      : "Không thể kết nối tới máy chủ phân tích.";

    useAnalysisStore.setState({ isLoading: false, error: message });
    return {
      ok: false,
      error: message,
      sourceTruncated: sourceCut.truncated,
      referenceTruncated: referenceCut.truncated,
    };
  } finally {
    window.clearTimeout(timeoutId);
  }
}
