from enum import Enum
from typing import Literal
from pydantic import BaseModel, Field, model_validator

class FindingStatus(str, Enum):
    MISMATCH = "MISMATCH"
    DEVIATION = "DEVIATION"
    AMBIGUOUS = "AMBIGUOUS"

class TextSpan(BaseModel):
    start: int = Field(..., ge=0)
    end: int = Field(..., gt=0)
    quote: str = Field(default="")

    @model_validator(mode="after")
    def validate_range(self) -> "TextSpan":
        if self.end <= self.start:
            raise ValueError("end must be greater than start")
        return self

class AnalyzeRequest(BaseModel):
    source_text: str = Field(..., min_length=1, max_length=20000)
    reference_text: str = Field(..., min_length=1, max_length=20000)
    mode: Literal["guest"] = "guest"

class Finding(BaseModel):
    id: str
    status: FindingStatus
    title: str
    explanation: str
    source_span: TextSpan
    reference_span: TextSpan
    node_id: str | None = None

class GraphNode(BaseModel):
    id: str
    label: str
    role: Literal["source", "reference", "conflict"]

class GraphEdge(BaseModel):
    source: str
    target: str
    relation: Literal["aligns", "contradicts", "refines"]

class AnalysisMeta(BaseModel):
    mode: Literal["guest"] = "guest"
    source_length: int = Field(..., ge=0)
    reference_length: int = Field(..., ge=0)
    engine: str = "stub-v1"

class AnalysisResult(BaseModel):
    job_id: str
    summary: str
    findings: list[Finding]
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    meta: AnalysisMeta