from pathlib import Path
from fastapi import APIRouter, File, HTTPException, UploadFile
from application.use_cases.recognition_use_case import RecognitionUseCase
from domain.repositories.image_recognizer import InvalidImageError
from infrastructure.external.image_recognition import ImageRecognizer

MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MiB
MAX_UPLOAD_REQUEST_BYTES = MAX_IMAGE_BYTES + 1024 * 1024  # 11 MiB (multipart overhead)
IMAGE_TOO_LARGE_DETAIL = (
    f"画像ファイルサイズが上限（{MAX_IMAGE_BYTES // (1024 * 1024)}MB）を超えています。"
)
_READ_CHUNK_SIZE = 1024 * 1024  # 1 MiB

router = APIRouter(prefix="/api", tags=["recognition"])
_sprites_dir = Path(__file__).parent.parent.parent.parent / "data" / "sprites"
recognizer = RecognitionUseCase(recognizer=ImageRecognizer(sprites_dir=_sprites_dir))


async def _read_upload_file_limited(file: UploadFile, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total_bytes = 0
    try:
        if file.size is not None and file.size > max_bytes:
            raise HTTPException(status_code=413, detail=IMAGE_TOO_LARGE_DETAIL)
        while True:
            remaining = max_bytes - total_bytes + 1
            chunk = await file.read(min(_READ_CHUNK_SIZE, remaining))
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > max_bytes:
                raise HTTPException(status_code=413, detail=IMAGE_TOO_LARGE_DETAIL)
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        await file.close()


@router.post("/recognize")
async def recognize(file: UploadFile = File(...)):
    image_bytes = await _read_upload_file_limited(file, MAX_IMAGE_BYTES)
    try:
        result = recognizer.recognize_selection(image_bytes)
    except InvalidImageError:
        raise HTTPException(
            status_code=400,
            detail="無効な画像ファイルです。PNG または JPEG 形式の画像をアップロードしてください。",
        )
    return {
        "my_party": {"names": result.my_party.names, "confidences": result.my_party.confidences},
        "opponent_party": {"names": result.opponent_party.names, "confidences": result.opponent_party.confidences},
    }
