from pathlib import Path
import re

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from analyzer_v3 import (
    build_fallback_caption,
    describe_video,
    extract_frames_smart,
    generate_styles,
)


class CaptionRequest(BaseModel):
    video_url: str = Field(min_length=1)
    styles: list[str] = Field(min_length=1)


class CaptionResponse(BaseModel):
    captions: dict[str, str]


def normalize_video_url(video_url: str) -> str:
    return re.sub(r"\s+", "", video_url)


app = FastAPI(title="Video Captioning AI")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/captions", response_model=CaptionResponse)
def create_captions(request: CaptionRequest) -> CaptionResponse:
    try:
        video_url = normalize_video_url(request.video_url)
        frames = extract_frames_smart(video_url)
        description = describe_video(frames)
        captions = generate_styles(description, request.styles)

        for style in request.styles:
            captions.setdefault(style, build_fallback_caption(description))

        return CaptionResponse(captions=captions)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


frontend_dist = Path(__file__).resolve().parent / "frontend" / "dist"

if frontend_dist.exists():
    app.mount(
        "/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend"
    )
else:

    @app.get("/")
    def root() -> JSONResponse:
        return JSONResponse(
            {
                "message": "FastAPI backend is running.",
                "hint": "Build the frontend with npm run build to serve it from FastAPI.",
            }
        )
