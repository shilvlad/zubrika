"""Generate/check the Docker-local allowlist for reviewed open-practice sources."""
import argparse
import json
from pathlib import Path
import sys

from validate_fop_scope import related

ROOT = Path(__file__).resolve().parents[2]
PRIMARY = ROOT / "docs/content/federal-curriculum/full/numbered-sections.json"
RUNTIME = ROOT / "backend/app/modules/content/approved_practice_sections.json"
CURRICULUM_VERSION = "2026-08-19"
SCHOOL_YEAR = "2026/27"


def render(primary):
    if primary["schema_version"] != 1 or primary["school_year"] != SCHOOL_YEAR:
        raise ValueError("unexpected primary index version or school year")
    seen, rows = set(), []
    for track in sorted(primary["tracks"], key=lambda r: (r["grade"], r["subject"], r["level"])):
        key = (track["subject"], track["grade"], track["level"])
        if key in seen or track["level"] not in {"basic", "advanced"} or track["source"] not in {"33", "34"}:
            raise ValueError(f"invalid or duplicate primary track: {key}")
        seen.add(key)
        local = track["regional"]
        allowed = sorted(section for section in track["content"].keys() | track["results"].keys()
                         if not any(related(section, regional) or related(regional, section) for regional in local))
        rows.append(dict(subject=track["subject"], grade=track["grade"], level=track["level"],
                         source=track["source"], allowed=allowed))
    header = dict(schema_version=1, school_year=SCHOOL_YEAR, curriculum_version=CURRICULUM_VERSION)
    lines = [json.dumps(row, ensure_ascii=False, separators=(",", ":")) for row in rows]
    return (json.dumps(header, ensure_ascii=False, separators=(",", ":"))[:-1] + ',"tracks":[\n  '
            + ",\n  ".join(lines) + "\n]}\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare only; do not write")
    parser.add_argument("--index", type=Path, default=PRIMARY)
    args = parser.parse_args(argv)
    try:
        index = json.loads(args.index.read_text(encoding="utf-8"))
        rendered = render(index)
        if args.check:
            if RUNTIME.read_text(encoding="utf-8") != rendered:
                raise ValueError("runtime practice allowlist differs from the primary numbered-sections index")
        else:
            RUNTIME.write_text(rendered, encoding="utf-8")
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Open-practice allowlist: {len(index['tracks'])} synchronized tracks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
