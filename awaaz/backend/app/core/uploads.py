import hashlib
import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile

from app.core.config import settings


IMAGE_SIGNATURES = {
    ".jpg": ("image/jpeg", lambda data: data.startswith(b"\xff\xd8\xff")),
    ".jpeg": ("image/jpeg", lambda data: data.startswith(b"\xff\xd8\xff")),
    ".png": ("image/png", lambda data: data.startswith(b"\x89PNG\r\n\x1a\n")),
    ".webp": ("image/webp", lambda data: data.startswith(b"RIFF") and data[8:12] == b"WEBP"),
}


async def store_image(file: UploadFile) -> tuple[str, str, int, str]:
    extension = Path(file.filename or "").suffix.lower()
    expected = IMAGE_SIGNATURES.get(extension)
    if not expected:
        raise HTTPException(400, "Only JPEG, PNG, and WebP images are accepted.")
    if file.content_type != expected[0]:
        raise HTTPException(400, "The image content type does not match the selected file.")

    db_mode = settings.upload_backend == "db"
    limit = settings.db_upload_max_bytes if db_mode else settings.max_upload_bytes
    size_message = "Each image must be smaller than 2 MB." if db_mode else "Each image must be smaller than 12 MB."

    content = await file.read(limit + 1)
    if not content or len(content) > limit:
        raise HTTPException(413, size_message)
    if not expected[1](content):
        raise HTTPException(400, "The image file signature does not match its format.")

    key = uuid.uuid4().hex
    digest = hashlib.sha256(content).hexdigest()

    if db_mode:
        from app.core.database import SessionLocal
        from app.models.entities import StoredImage

        with SessionLocal() as db:
            db.add(
                StoredImage(
                    key=key,
                    content=content,
                    content_type=expected[0],
                    size_bytes=len(content),
                    sha256=digest,
                )
            )
            db.commit()
        return key, expected[0], len(content), digest

    root = Path(settings.upload_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    target = (root / key).resolve()
    if target.parent != root or not re.fullmatch(r"[a-f0-9]{32}", key):
        raise HTTPException(400, "The upload path is invalid.")
    target.write_bytes(content)
    target.chmod(0o600)
    return key, expected[0], len(content), digest
