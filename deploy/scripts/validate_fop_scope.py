"""Verify the program scope and the reviewed-content ledger; never infer coverage from file counts."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
SCOPE = ROOT / "docs/content/federal-curriculum/full"
SUBJECTS = ("geography", "history", "mathematics", "physics", "russian")
SECTION = re.compile(r"[0-9]{2,3}(?:\.[0-9]{1,3}){1,6}")
ARTIFACT = re.compile(r"[a-z0-9][a-z0-9._:/-]{1,159}")
KINDS = {"knowledge", "written", "oral", "proof", "map", "lab", "field", "local-study"}
VERIFICATIONS = {"independent-check", "rubric", "teacher-observation"}
PRACTICAL = {"oral", "lab", "field", "local-study"}


class InvalidScope(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise InvalidScope(reason)


def expected_tracks():
    base = {(s, g, "basic") for g in range(5, 12) for s in SUBJECTS if s != "physics" or g >= 7}
    advanced = {(s, g, "advanced") for g in range(7, 12) for s in ("mathematics", "physics")}
    advanced |= {(s, g, "advanced") for g in (10, 11) for s in ("geography", "history")}
    return base | advanced


def source_locator(entry):
    require(set(entry) == {"page", "section"} and isinstance(entry["section"], str)
            and SECTION.fullmatch(entry["section"]) and type(entry["page"]) is int and entry["page"] > 0,
            f"invalid official locator {entry}")
    return entry["section"]


def related(leaf, root):
    return leaf == root or leaf.startswith(root + ".")


def report(index, reviews):
    require(index["schema_version"] == 1 and index["school_year"] == "2026/27", "unexpected scope version")
    require(index["verification"] == "official-numbered-section-index", "unexpected source inventory")
    for number, order in (("33", 370), ("34", 371)):
        source = index["sources"][number]
        require(source["url"] == f"https://fgosreestr.edsoo.ru/api/files/foop/{number}"
                and source["revision"] == "2026-08-19" and source["order"] == order
                and re.fullmatch(r"[a-f0-9]{64}", source["sha256"]), f"unexpected source {number}")

    by_track = {}
    stats = Counter()
    for track in index["tracks"]:
        key = (track["subject"], track["grade"], track["level"])
        require(key not in by_track and key in expected_tracks(), f"duplicate or unknown track: {key}")
        require(track["source"] == ("33" if track["grade"] < 10 else "34"), f"incorrect source: {key}")
        require(track["content"] and track["results"], f"content and results required: {key}")
        by_track[key] = {area: [source_locator(ref) for ref in track[area]]
                         for area in ("content", "results", "regional")}
        for section in by_track[key]["regional"]:
            require(key[0] == "history" and key[2] == "basic"
                    and any(related(section, root) for root in by_track[key]["content"]),
                    f"incorrect regional scope: {key}/{section}")
        require(all(len(v) == len(set(v)) for v in by_track[key].values()), f"duplicate locator: {key}")
        stats[f'{key[2]}_tracks'] += 1
        stats["source_references"] += sum(map(len, by_track[key].values()))
    require(set(by_track) == expected_tracks(), "the index must contain all 47 applicable tracks")

    coverage = set()
    for record in reviews:
        key = (record["subject"], record["grade"], record["level"])
        require(key in by_track, f"unknown track: {key}")
        area, section = record["area"], record["section"]
        require(area in by_track[key] and isinstance(section, str) and SECTION.fullmatch(section)
                and any(related(section, root) for root in by_track[key][area]), f"locator outside track: {key}/{section}")
        kind = record["kind"]
        require(kind in KINDS, f"unknown assessment kind: {kind}")
        require(record["verification"] in VERIFICATIONS, f"missing review: {key}/{section}")
        if kind != "knowledge":
            require(record["verification"] in {"rubric", "teacher-observation"}, f"missing rubric: {key}/{section}")
        if kind in PRACTICAL:
            require(record["verification"] == "teacher-observation", f"practical observation missing: {key}/{section}")
        if area == "regional":
            require(kind == "local-study" and isinstance(record.get("regional_edition"), str)
                    and record["regional_edition"].startswith("https://"),
                    f"regional entry requires an official local edition: {key}/{section}")
        else:
            require(record.get("regional_edition") is None, f"local evidence cannot satisfy federal track: {key}")
        require(isinstance(record["artifact"], str) and ARTIFACT.fullmatch(record["artifact"])
                and type(record["revision"]) is int and record["revision"] >= 1,
                f"evidence needs a stable reviewed revision: {key}/{section}")
        uid = (*key, area, section, record["artifact"], record["revision"])
        require(uid not in coverage, f"duplicate evidence: {uid}")
        coverage.add(uid)
    stats["reviewed_links"] = len(coverage)
    stats["tracks_with_reviewed_links"] = len({c[:3] for c in coverage})
    return dict(stats)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--scope", type=Path, default=SCOPE)
    args = cli.parse_args(argv)
    try:
        index = json.loads((args.scope / "programs.json").read_text(encoding="utf-8"))
        reviews = json.loads((args.scope / "reviewed-evidence.json").read_text(encoding="utf-8"))
        require(isinstance(reviews, list), "reviewed evidence must be a list")
        print(json.dumps(report(index, reviews), sort_keys=True))
    except (OSError, InvalidScope, KeyError, TypeError, json.JSONDecodeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
