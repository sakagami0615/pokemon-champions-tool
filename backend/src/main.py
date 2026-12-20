from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from presentation.middleware.upload_limit import UploadSizeLimitMiddleware
from presentation.routers import data, recognition, prediction, party, llm_config
from presentation.routers.recognition import IMAGE_TOO_LARGE_DETAIL, MAX_UPLOAD_REQUEST_BYTES

app = FastAPI(title="Pokemon Champions Tool")

app.add_middleware(
    UploadSizeLimitMiddleware,
    path="/api/recognize",
    max_bytes=MAX_UPLOAD_REQUEST_BYTES,
    detail=IMAGE_TOO_LARGE_DETAIL,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(data.router)
app.include_router(recognition.router)
app.include_router(prediction.router)
app.include_router(party.router)
app.include_router(llm_config.router)

sprites_dir = Path(__file__).parent.parent / "data" / "sprites"
sprites_dir.mkdir(parents=True, exist_ok=True)
app.mount("/sprites", StaticFiles(directory=str(sprites_dir)), name="sprites")


@app.get("/api/health")
def health():
    return {"status": "ok"}
