from __future__ import annotations

import hashlib
import io
import re
from pathlib import Path

import httpx
from PIL import Image

from .config import ScraperConfig
from .models import ScrapedMenuImage

MAX_IMAGE_BYTES = 20 * 1024 * 1024  # 20 MB quarantine limit per spec §7
ALLOWED_MIME_EXT = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
}


def slugify(text: str, max_len: int = 60) -> str:
    s = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "-", (text or "unknown").strip().lower()).strip("-")
    return (s or "unknown")[:max_len]


def download_menu_image(
    url: str,
    channel: str,
    branch_id: str,
    branch_name: str,
    image_category: str = "MENU",
    caption: str | None = None,
    sort_order: int = 0,
    cfg: ScraperConfig | None = None,
    client: httpx.Client | None = None,
) -> ScrapedMenuImage | None:
    """Download and validate a menu image to data/raw/{channel}/{branch_slug}/ (spec §7)."""
    cfg = cfg or ScraperConfig()
    if not url or not url.startswith(("http://", "https://")):
        return None

    # Upgrade Google Maps thumbnail URLs to high-resolution (=s1600) when possible
    fetch_url = url
    if "googleusercontent.com" in fetch_url:
        fetch_url = re.sub(r"=w\d+-h\d+[^&]*", "=s1600", fetch_url)
        fetch_url = re.sub(r"=s\d+(-[a-z0-9-]+)?$", "=s1600", fetch_url)

    own_client = client is None
    if own_client:
        client = httpx.Client(
            timeout=25.0,
            follow_redirects=True,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                ),
                "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
            },
        )
    try:
        resp = client.get(fetch_url)
        if resp.status_code != 200:
            # Fallback to original URL if upgraded URL failed
            if fetch_url != url:
                resp = client.get(url)
            if resp.status_code != 200:
                return None

        data = resp.content
        if not data or len(data) > MAX_IMAGE_BYTES or len(data) < 1024:
            return None

        # Quarantine validation via Pillow
        try:
            with Image.open(io.BytesIO(data)) as im:
                im.verify()
            with Image.open(io.BytesIO(data)) as im2:
                width, height = im2.size
                fmt = (im2.format or "").upper()
        except Exception:
            return None

        fmt_to_mime = {
            "JPEG": ("image/jpeg", "jpg"),
            "PNG": ("image/png", "png"),
            "WEBP": ("image/webp", "webp"),
            "GIF": ("image/gif", "gif"),
        }
        mime_type, ext = fmt_to_mime.get(fmt, ("image/jpeg", "jpg"))
        sha256 = hashlib.sha256(data).hexdigest()

        channel_slug = channel.lower()
        branch_slug = f"{slugify(branch_name)}_{branch_id[:8]}"
        rel_path = Path(channel_slug) / branch_slug / f"{image_category.lower()}_{sha256[:16]}.{ext}"
        abs_path = cfg.raw_data_root / rel_path
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        if not abs_path.exists():
            tmp_path = abs_path.with_suffix(abs_path.suffix + ".tmp")
            tmp_path.write_bytes(data)
            tmp_path.replace(abs_path)

        object_key = f"raw/{channel_slug}/{branch_id}/{image_category.lower()}_{sha256}.{ext}"
        return ScrapedMenuImage(
            source_url=fetch_url,
            image_category=image_category,
            caption=caption,
            local_rel_path=rel_path.as_posix(),
            object_key=object_key,
            content_sha256=sha256,
            mime_type=mime_type,
            file_size_bytes=len(data),
            width_px=width,
            height_px=height,
            sort_order=sort_order,
        )
    except Exception:
        return None
    finally:
        if own_client and client is not None:
            client.close()
