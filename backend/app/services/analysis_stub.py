from uuid import uuid4

from schemas.analysis import (
    AnalyzeRequest,
    AnalysisMeta,
    AnalysisResult,
    Finding,
    FindingStatus,
    GraphEdge,
    GraphNode,
    TextSpan,
)


def _safe_span(text: str, quote: str) -> TextSpan:
    if not text:
        return TextSpan(start=0, end=1, quote="")

    if quote:
        idx = text.find(quote)
        if idx != -1:
            return TextSpan(start=idx, end=idx + len(quote), quote=quote)

    end = min(len(text), max(1, len(quote)))
    return TextSpan(start=0, end=end, quote=text[:end])


def build_stub_analysis(payload: AnalyzeRequest) -> AnalysisResult:
    source = payload.source_text
    reference = payload.reference_text

    source_lines = [line.strip() for line in source.splitlines() if line.strip()]
    reference_lines = [line.strip() for line in reference.splitlines() if line.strip()]

    src_quote = source_lines[0][:80] if source_lines else source[:80]
    ref_quote = reference_lines[0][:80] if reference_lines else reference[:80]

    finding_id = "f-1"
    node_conflict = "n-conflict-1"

    return AnalysisResult(
        job_id=f"job-{uuid4().hex[:8]}",
        summary="Phản hồi stub khớp contract; sẵn sàng thay thế bằng pipeline đối chiếu thật.",
        findings=[
            Finding(
                id=finding_id,
                status=FindingStatus.DEVIATION,
                title="Chênh lệch diễn đạt điều khoản mở đầu",
                explanation="Dữ liệu mẫu kiểm tra end-to-end; chưa chạy bộ so khớp ngữ nghĩa.",
                source_span=_safe_span(source, src_quote),
                reference_span=_safe_span(reference, ref_quote),
                node_id=node_conflict,
            )
        ],
        nodes=[
            GraphNode(id="n-src-1", label="Nguồn", role="source"),
            GraphNode(id="n-ref-1", label="Đối chiếu", role="reference"),
            GraphNode(id="n-conflict-1", label="Sai lệch #1", role="conflict"),
        ],
        edges=[
            GraphEdge(source="n-src-1", target=node_conflict, relation="contradicts"),
            GraphEdge(source="n-ref-1", target=node_conflict, relation="contradicts"),
        ],
        meta=AnalysisMeta(
            mode=payload.mode,
            source_length=len(source),
            reference_length=len(reference),
            engine="stub-v1",
        ),
    )
