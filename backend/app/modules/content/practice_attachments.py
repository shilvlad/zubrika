"""Packaged, prompt-pinned attachments for selected approved practice rows."""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from fastapi.responses import FileResponse

ASSET_PATH = "/api/v1/catalog/open-practice/assets/"
ATTRIBUTION = "worksheet-1914-1923-attribution.txt"
MEDIA_TYPES = {
    "worksheet-1914-1923.pdf": "application/pdf",
    "africa-m49-scaffold.svg": "image/svg+xml",
    "scaled-paper-spots.svg": "image/svg+xml",
    "physics-grade8-iv-curves.svg": "image/svg+xml",
    "europe-cities-ne.geojson": "application/geo+json",
    "ethnicity-contours.svg": "image/svg+xml",
}
ASSET_DIR = Path(__file__).with_name("practice_assets")


@lru_cache(maxsize=1)
def attachment_pins():
    pins = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
    if set(pins) != set(MEDIA_TYPES):
        raise RuntimeError("Invalid bundled practice attachment allowlist")
    return pins


def matches_attachment(row, pin, subject, grade):
    return (
        row["external_id"] == pin["id"]
        and subject == pin["subject"]
        and grade == pin["grade"]
        and row["scope_code"] == pin["level"]
        and row["source_section"] == pin["section"]
        and sha256(row["prompt"].encode("utf-8")).hexdigest() == pin["prompt_sha256"]
    )


def attachment_paths(row, subject, grade):
    return [
        ASSET_PATH + name for name, pin in attachment_pins().items()
        if matches_attachment(row, pin, subject, grade) and (ASSET_DIR / name).is_file()
    ]


def asset_response(name):
    media_type = "text/plain; charset=utf-8" if name == ATTRIBUTION else MEDIA_TYPES[name]
    return FileResponse(
        ASSET_DIR / name,
        media_type=media_type,
        filename=name,
        content_disposition_type="inline" if name == ATTRIBUTION else "attachment",
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "sandbox; default-src 'none'; frame-ancestors 'none'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
        },
    )
