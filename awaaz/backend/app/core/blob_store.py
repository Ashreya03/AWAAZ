"""Read image bytes from Postgres when AWAAZ_UPLOAD_BACKEND=db."""
from app.core.database import SessionLocal
from app.models.entities import StoredImage


def read_stored_image(key: str) -> tuple[bytes, str]:
    """Return (content, content_type). Raises LookupError when key is absent."""
    with SessionLocal() as db:
        image = db.get(StoredImage, key)
        if image is None:
            raise LookupError("Stored image not found.")
        return bytes(image.content), image.content_type
