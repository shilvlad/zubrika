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
    "world-map-worksheet.svg": "image/svg+xml",
    "physical-hemispheres.png": "image/png",
    "south-america-srtm-nasa-pia03388.jpg": "image/jpeg",
    "math-grade6-reading-line-chart.svg": "image/svg+xml",
    "grade9-broken-line-domain-range.svg": "image/svg+xml",
    "grade8-minitest-score-scatter.svg": "image/svg+xml",
    "amur-cluster-grade9.svg": "image/svg+xml",
    "senior-physics-equilibrium-support.svg": "image/svg+xml",
    "senior-physics-acoustics-graphs.svg": "image/svg+xml",
    "senior-physics-thin-film-paths.svg": "image/svg+xml",
    "senior-physics-grating-readout.svg": "image/svg+xml",
    "senior-physics-polarisation-readings.svg": "image/svg+xml",
    "senior-physics-wien-normalised.svg": "image/svg+xml",
    "vermeer-milkmaid-sk-a-2344.jpg": "image/jpeg",
    "siberia-rivers-lakes-relief.jpg": "image/jpeg",
    "g5-read-number-line-k.svg": "image/svg+xml",
    "math-g5-stacked-cube-model.svg": "image/svg+xml",
    "g8-river-drainage-maps.jpg": "image/jpeg",
    "g6-north-atlantic-water-maps.jpg": "image/jpeg",
    "history-g8-erie-canal-williams-1826-loc.jpg": "image/jpeg",
    "g7-canada-climate-worksheet.jpg": "image/jpeg",
    "g7-pacific-seismic-volcano-worksheet.jpg": "image/jpeg",
    "history-g8-hogarth-looms-met.jpg": "image/jpeg",
    "history-g8-rowlandson-tea-met.jpg": "image/jpeg",
    "history-g8-export-teacup-met.jpg": "image/jpeg",
    "columbus-gama-first-voyages.svg": "image/svg+xml",
    "lugh-school-locality-plan.svg": "image/svg+xml",
    "physics2599-orbit.svg": "image/svg+xml",
    "physics2599-oscillograms.svg": "image/svg+xml",
    "egypt-scarab-met.jpg": "image/jpeg",
    "chicago-basin-smithsonian-401356.jpg": "image/jpeg",
    "math2550-cumulative-books.svg": "image/svg+xml",
    "kneeling-donor-met.jpg": "image/jpeg",
    "abbot-seal-met.jpg": "image/jpeg",
    "dedication-leaf-met.jpg": "image/jpeg",
    "australia-oceania-physical-worksheet.jpg": "image/jpeg",
    "south-america-relief.jpg": "image/jpeg",
    "south-atlantic-10s-profile.jpg": "image/jpeg",
    "chelsa-russia-climate-five-panels.jpg": "image/jpeg",
}
ASSET_DIR = Path(__file__).with_name("practice_assets")


@lru_cache(maxsize=1)
def attachment_pins():
    pins = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
    if set(pins) != set(MEDIA_TYPES):
        raise RuntimeError("Invalid bundled practice attachment allowlist")
    return {name: (value,) if isinstance(value, dict) else tuple(value)
            for name, value in pins.items()}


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
        if any(matches_attachment(row, entry, subject, grade) for entry in pin)
        and (ASSET_DIR / name).is_file()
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
