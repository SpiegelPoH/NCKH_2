from fastapi import APIRouter
from schemas.analysis import AnalyzeRequest, AnalysisResult
from services.analysis_stub import build_stub_analysis

router = APIRouter(prefix="/api/v1", tags=["analysis"])


@router.post("/analyze", response_model=AnalysisResult)
def analyze_documents(payload: AnalyzeRequest) -> AnalysisResult:
    return build_stub_analysis(payload)
