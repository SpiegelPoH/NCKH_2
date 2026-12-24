from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.v1.analyze import router as analyze_router

app = FastAPI(title="NCKH_2 Document Comparison API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

app.include_router(analyze_router)

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}