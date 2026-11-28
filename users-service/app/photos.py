from fastapi import UploadFile, HTTPException, status
from PIL import Image, UnidentifiedImageError
from pathlib import Path
import uuid
import io
import os


MAX_UPLOAD_BYTES = 5 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 25_000_000

MEDIA_DIR = Path("media")
# относительный путь работает с любого адреса (localhost, ngrok, cloudflare); при желании переопределяется через env
MEDIA_BASE_URL=os.getenv('MEDIA_BASE_URL','/gateway/users/media')

# формат -> (расширение, заголовок)
ALLOWED = {
    "JPEG": ("jpg", "image/jpeg"),
    "PNG": ("png", "image/png"),
    "WEBP": ("webp", "image/webp"),
}

class InvalidImageError(Exception):
    pass

async def check_size_photo(file: UploadFile) -> bytes:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail="Файл слишком большой")
    
    return data


async def make_key(folder: str = "avatars", ext: str = "webp") -> str:
    return f"{folder}/{uuid.uuid4().hex}.{ext}"

def check_format_image(data: bytes) -> tuple[str, str]:
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format
            img.verify()          
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError):
        raise InvalidImageError("Файл не является корректным изображением")

    if fmt not in ALLOWED:
        raise InvalidImageError("Допустимы только jpeg, png, webp")
    return ALLOWED[fmt]

def save_photo_to_file(key: str, data: bytes) -> None:
    path = MEDIA_DIR / key                          
    path.parent.mkdir(parents=True, exist_ok=True)   
    path.write_bytes(data)       

def delete_file(key: str) -> None:
    (MEDIA_DIR / key).unlink(missing_ok=True)                  

def build_url(key: str | None) -> str | None:
    if not key:
        return None
    return f"{MEDIA_BASE_URL.rstrip('/')}/{key.lstrip('/')}"