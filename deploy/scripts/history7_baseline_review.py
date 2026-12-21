"""Editorial snapshots of two grandfathered history items, not release receipts."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from assemble_grade7 import ITEM_FILES, assemble

ROOT = Path(__file__).resolve().parents[2]
ORIGIN = "baseline_history7_csv_v1"
CANDIDATES = {
    "h7-w3-abbas-reform": ("g7-hist-content-safavid-iran", "150.5.1.4"),
    "h7-r3-nerchinsk-effect": ("g7-hist-content-nerchinsk", "150.5.2.3"),
}


def snapshots(source=None, *, ids=None):
    requested = tuple(CANDIDATES) if ids is None else tuple(dict.fromkeys(ids))
    if not set(requested) <= CANDIDATES.keys():
        raise ValueError("unknown history baseline candidate")
    if not requested:
        return {}
    def canonical(rows):
        return sorted(rows, key=lambda row: json.dumps(row, sort_keys=True, ensure_ascii=False))
    result = {}
    with TemporaryDirectory() as work:
        package = Path(work) / "baseline"
        assemble(source or ROOT / "data/history/grade7", package, acceptance=True)
        def read(name):
            with (package / name).open(encoding="utf-8", newline="") as stream:
                return list(csv.DictReader(stream))
        materials = {row["external_id"]: (name, row) for name in ITEM_FILES for row in read(name)}
        grades = read("item_grades.csv")
        topics = read("item_topics.csv")
        topic_rows = read("topics.csv")
        links = read("item_sources.csv")
        sources = read("sources.csv")
        for iid in requested:
            requirement, section = CANDIDATES[iid]
            name, item = materials.get(iid, (None, {}))
            grade_rows = [r for r in grades if r["external_id"] == iid]
            if item.get("status") != "published" or grade_rows != [
                {"external_id": iid, "curriculum_code": "ru-ooo", "curriculum_version": "2026-08-19", "grade": "7"}
            ]:
                raise ValueError(f"ineligible history baseline item: {iid}")
            item_topics = [r for r in topics if r["external_id"] == iid]
            item_sources = [r for r in links if r["external_id"] == iid]
            result[iid] = dict(provenance=ORIGIN, requirement=requirement, section=section,
                table=name, item=item, grades=canonical(grade_rows), topics=canonical(item_topics),
                topic_records=canonical(r for r in topic_rows if r["code"] in {l["topic_code"] for l in item_topics}),
                sources=canonical(item_sources), source_records=canonical(
                    r for r in sources if r["external_id"] in {l["source_external_id"] for l in item_sources}))
    return result


if __name__ == "__main__":
    from validate_fop_scope import review_digest
    print(json.dumps({"stage": "candidates-not-reviewed-or-release-certified", "candidates": [
        {"artifact": iid, "artifact_sha256": review_digest(snapshot), "snapshot": snapshot}
        for iid, snapshot in snapshots().items()
    ]}, indent=2, ensure_ascii=False))
