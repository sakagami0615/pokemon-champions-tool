import importlib.metadata
from io import BytesIO
from unittest.mock import MagicMock, patch
import pytest
from fastapi import HTTPException, UploadFile
from httpx import ASGITransport, AsyncClient
from main import app
from presentation.middleware.upload_limit import UploadSizeLimitMiddleware
from presentation.routers.recognition import (
    IMAGE_TOO_LARGE_DETAIL,
    MAX_IMAGE_BYTES,
    MAX_UPLOAD_REQUEST_BYTES,
    _read_upload_file_limited,
)


def test_python_multipart_version_fixes_high_cves():
    version_str = importlib.metadata.version("python-multipart")
    version_tuple = tuple(int(part) for part in version_str.split(".")[:3])
    assert version_tuple >= (0, 0, 30), f"Vulnerable python-multipart version installed: {version_str}"


@pytest.mark.asyncio
async def test_recognize_accepts_file_at_exact_size_limit():
    my_result = MagicMock(names=["リザードン"] + [""] * 5, confidences=[0.9] + [0.0] * 5)
    opp_result = MagicMock(names=["ガブリアス"] + [""] * 5, confidences=[0.85] + [0.0] * 5)
    selection_result = MagicMock(my_party=my_result, opponent_party=opp_result)

    payload = b"a" * MAX_IMAGE_BYTES
    with patch("presentation.routers.recognition.recognizer") as mock_rec:
        mock_rec.recognize_selection.return_value = selection_result
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                "/api/recognize",
                files={"file": ("exact.png", payload, "image/png")},
            )

    assert resp.status_code == 200
    mock_rec.recognize_selection.assert_called_once_with(payload)


@pytest.mark.asyncio
async def test_recognize_returns_413_when_file_exceeds_max_image_bytes():
    payload = b"a" * (MAX_IMAGE_BYTES + 1)
    with patch("presentation.routers.recognition.recognizer") as mock_rec:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                "/api/recognize",
                files={"file": ("too_large.png", payload, "image/png")},
            )

    assert resp.status_code == 413
    assert resp.json()["detail"] == IMAGE_TOO_LARGE_DETAIL
    mock_rec.recognize_selection.assert_not_called()


@pytest.mark.asyncio
async def test_recognize_returns_413_when_content_length_exceeds_request_limit():
    with patch("presentation.routers.recognition.recognizer") as mock_rec:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                "/api/recognize",
                content=b"small",
                headers={
                    "Origin": "http://localhost:5173",
                    "Content-Type": "multipart/form-data; boundary=testboundary",
                    "Content-Length": str(MAX_UPLOAD_REQUEST_BYTES + 1),
                },
            )

    assert resp.status_code == 413
    assert resp.json()["detail"] == IMAGE_TOO_LARGE_DETAIL
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
    mock_rec.recognize_selection.assert_not_called()


@pytest.mark.asyncio
async def test_recognize_returns_413_when_streamed_body_exceeds_request_limit_without_content_length():
    chunk = b"x" * (1024 * 1024)
    chunks_sent = 0
    total_planned_chunks = (MAX_UPLOAD_REQUEST_BYTES // len(chunk)) + 5

    async def body_stream():
        nonlocal chunks_sent
        yield b"--testboundary\r\n"
        yield b'Content-Disposition: form-data; name="file"; filename="stream.png"\r\n'
        yield b"Content-Type: image/png\r\n\r\n"
        for _ in range(total_planned_chunks):
            chunks_sent += 1
            yield chunk
        yield b"\r\n--testboundary--\r\n"

    with patch("presentation.routers.recognition.recognizer") as mock_rec:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                "/api/recognize",
                content=body_stream(),
                headers={"Content-Type": "multipart/form-data; boundary=testboundary"},
            )

    assert resp.status_code == 413
    assert resp.json()["detail"] == IMAGE_TOO_LARGE_DETAIL
    assert chunks_sent < total_planned_chunks
    mock_rec.recognize_selection.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_length", ["not-a-number", "-1"])
async def test_recognize_returns_400_on_invalid_content_length_header(bad_length):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/api/recognize",
            content=b"data",
            headers={
                "Content-Type": "multipart/form-data; boundary=testboundary",
                "Content-Length": bad_length,
            },
        )

    assert resp.status_code == 400
    assert "Content-Length" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_middleware_rejects_conflicting_content_length_headers():
    async def dummy_app(scope, receive, send):
        raise AssertionError("Downstream app should not be called")

    middleware = UploadSizeLimitMiddleware(
        app=dummy_app,
        path="/api/recognize",
        max_bytes=1024,
        detail=IMAGE_TOO_LARGE_DETAIL,
    )
    sent_messages = []

    async def fake_receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def fake_send(message):
        sent_messages.append(message)

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/recognize",
        "headers": [
            (b"content-length", b"10"),
            (b"content-length", b"20"),
        ],
    }
    await middleware(scope, fake_receive, fake_send)

    assert sent_messages[0]["type"] == "http.response.start"
    assert sent_messages[0]["status"] == 400


@pytest.mark.asyncio
async def test_recognize_read_limit_enforced_when_upload_file_size_is_none():
    upload = UploadFile(file=BytesIO(b"0123456789a"), filename="test.png")
    with pytest.raises(HTTPException) as exc_info:
        await _read_upload_file_limited(upload, max_bytes=10)

    assert exc_info.value.status_code == 413
    assert upload.file.closed
