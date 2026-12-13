"""Read-only curriculum coverage. Missing reference inventories are unknown, not zero."""
import json
from pathlib import Path
from sqlalchemy import select
from app.modules.content.models import Subject, Grade
from app.modules.content.service import catalog_topics, catalog_items

BASELINE = json.loads(Path(__file__).with_name("coverage_history7.json").read_text(encoding="utf-8"))


def fraction(numerator, denominator):
    return {"covered": numerator, "total": denominator,
            "percent": round(100 * numerator / denominator, 1) if denominator else None}


def section_report(baseline, topic_codes, populated_codes):
    sections = []
    for section in baseline["sections"]:
        expected = set(section["topics"])
        regional = section.get("regional", False)
        present = expected & topic_codes
        populated = expected & populated_codes
        sections.append({
            "id": section["id"], "name": section["name"],
            "regional": regional,
            "state": "not_assessed" if regional or not expected else
                     "missing" if not present else
                     "partial" if populated != expected else "mapped_nodes_populated",
            "mapped_topics": fraction(len(present), len(expected)),
            "populated_topics": fraction(len(populated), len(expected)),
            "missing_codes": sorted(expected - present),
            "empty_codes": sorted(present - populated),
        })
    return sections


def coverage_report(db, subject_code, grade):
    catalog = catalog_topics(db, subject_code, grade)
    visible = catalog["topics"] if catalog else []
    # Count exactly what a learner can access, not archived/quarantined drafts.
    materials = catalog_items(db, subject_code, grade, None, None, 0, ids_only=True,
                              catalog=catalog) if catalog else []
    baseline = BASELINE if (subject_code, grade) == ("history", 7) else None
    result = {
        "subject": subject_code, "grade": grade,
        "catalog_topics": len(visible), "published_materials": len(set(materials or [])),
        "reference_version": baseline["version"] if baseline else None,
        "source_url": baseline["source_url"] if baseline else None,
        "reference_scope": baseline["scope"] if baseline else None,
        # No complete atomic reference or verified editorial inventory yet.
        "structure": fraction(None, None), "knowledge": fraction(None, None),
        "functionality": fraction(None, None), "editorial": fraction(None, None),
        "sections": [],
    }
    if baseline:
        codes = {t["code"] for t in visible}
        expected = {code for section in baseline["sections"] for code in section["topics"]}
        populated = set()
        for code in expected & codes:
            ids = catalog_items(db, subject_code, grade, code, 1, 0,
                                ids_only=True, catalog=catalog)
            if ids:
                populated.add(code)
        result["sections"] = section_report(baseline, codes, populated)
        result["mapped_topic_population"] = fraction(len(populated), len(expected))
    return result


def coverage_matrix(db):
    subjects = list(db.scalars(select(Subject.code).where(Subject.status == "published").order_by(Subject.code)))
    grades = list(db.scalars(select(Grade.id).where(Grade.is_active.is_(True)).order_by(Grade.id)))
    return [coverage_report(db, subject, grade) for grade in grades for subject in subjects]
