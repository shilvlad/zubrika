"""Assemble grade 7 editorial CSV packages without touching the database."""
import argparse
import csv
import json
from pathlib import Path
from collections import Counter

HEADERS = {
    "curriculum.csv": "code,version,name,source_url,status",
    "topics.csv": "code,parent_code,name,description,sort_order,status",
    "topic_grades.csv": "topic_code,curriculum_code,curriculum_version,grade",
    "sources.csv": "external_id,title,author,publisher,url,publication_year,source_type,license",
    "events.csv": "external_id,title,year,description,difficulty,status",
    "terms.csv": "external_id,title,definition,difficulty,status",
    "items.csv": "external_id,type,title,description,difficulty,status",
    "item_grades.csv": "external_id,curriculum_code,curriculum_version,grade",
    "item_topics.csv": "external_id,topic_code",
    "item_sources.csv": "external_id,source_external_id,locator",
}
KEYS = {"curriculum.csv": 2, "topic_grades.csv": 4, "item_grades.csv": 4,
        "item_topics.csv": 2, "item_sources.csv": 2}
# item_grades has three key columns; slicing four safely includes all three.
ITEM_FILES = ("events.csv", "terms.csv", "items.csv")

def require(condition, message):
    if not condition:
        raise ValueError(message)

def assemble(root, output=None, acceptance=False):
    data = {name: {} for name in HEADERS}
    seen_items = set()
    archived_items = set()
    titles = {}
    for area in ("russia", "world"):
        for chapter in range(1, 4):
            path = root / area / f"chapter{chapter}"
            manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
            require(manifest["schema_version"] == 1 and manifest["subject"] == "history", str(path))
            for name, header in HEADERS.items():
                fields = header.split(",")
                with (path / name).open(encoding="utf-8", newline="") as stream:
                    reader = csv.DictReader(stream, strict=True)
                    require(reader.fieldnames == fields, f"{path}/{name}: header")
                    local = set()
                    for row in reader:
                        require(None not in row and None not in row.values(), f"{path}/{name}: columns")
                        key = tuple(row[f] for f in fields[:KEYS.get(name, 1)])
                        require(key not in local, f"{path}/{name}: duplicate {key}")
                        local.add(key)
                        if name in ITEM_FILES:
                            require(key[0] not in seen_items, f"duplicate material {key}")
                            seen_items.add(key[0])
                            require(row["status"] in {"draft", "archived"} and row["title"].strip(), f"invalid editorial status/title {key}")
                            titles[key[0]] = " ".join(row["title"].casefold().replace("ё", "е").split())
                            if row["status"] == "archived":
                                archived_items.add(key[0])
                            require(1 <= int(row["difficulty"]) <= 5, f"difficulty {key}")
                            require(row.get("definition", row.get("description", "")).strip(), f"description {key}")
                            if name == "events.csv" and row["year"]:
                                require(-9999 <= int(row["year"]) <= 9999 and int(row["year"]) != 0, f"year {key}")
                        if key in data[name]:
                            require(data[name][key] == row, f"conflicting shared row: {name} {key}")
                        data[name][key] = row
    topics = {k[0] for k in data["topics.csv"]}
    sources = {k[0] for k in data["sources.csv"]}
    curricula = set(data["curriculum.csv"])
    for row in data["topics.csv"].values():
        parent = row["parent_code"]
        visited = {row["code"]}
        while parent:
            require(parent in topics and parent not in visited, f"invalid topic hierarchy {row['code']}")
            visited.add(parent)
            parent = data["topics.csv"][(parent,)]["parent_code"]
    for name, field, allowed in (("item_topics.csv", "topic_code", topics),
                                 ("item_sources.csv", "source_external_id", sources)):
        covered = set()
        for row in data[name].values():
            require(row["external_id"] in seen_items and row[field] in allowed, f"orphan in {name}: {row}")
            covered.add(row["external_id"])
            if name == "item_sources.csv":
                require(row["locator"].strip(), f"empty locator: {row}")
        require(covered == seen_items, f"missing links in {name}")
    for name, field, allowed in (("item_grades.csv", "external_id", seen_items),
                                 ("topic_grades.csv", "topic_code", topics)):
        covered = set()
        for row in data[name].values():
            require(row[field] in allowed and row["grade"] == "7" and
                    (row["curriculum_code"], row["curriculum_version"]) in curricula, f"invalid grade link {row}")
            covered.add(row[field])
        require(covered == allowed, f"missing grade links: {name}")
    leaves = {k[0] for k, row in data["topics.csv"].items() if row["name"].startswith("§")}
    # Retire only explicit duplicates. Keep their stable IDs and original links.
    retirement_path = root / "retired_duplicates.json"
    retirement = json.loads(retirement_path.read_text(encoding="utf-8")) if retirement_path.exists() else {"schema_version": 1, "retired": {}}
    require(retirement["schema_version"] == 1, "invalid retirement schema")
    retired = retirement["retired"]
    require(set(retired) == archived_items, "archived records must match explicit retirement inventory")
    active_items = seen_items - archived_items
    links = {}
    for row in data["item_topics.csv"].values():
        links.setdefault(row["external_id"], set()).add(row["topic_code"])
    for duplicate, mapping in retired.items():
        canonical = mapping["canonical_id"]
        require(canonical in active_items and mapping["reason"].strip(), f"invalid retirement mapping: {duplicate}")
        require(titles[duplicate] == titles[canonical], f"retirement title mismatch: {duplicate}")
        require(links[duplicate] <= links[canonical], f"missing canonical topic coverage: {duplicate}")
    normalized = {}
    for iid in sorted(active_items):
        normalized.setdefault(titles[iid], []).append(iid)
    duplicates = {title: ids for title, ids in normalized.items() if len(ids) > 1}
    require(not duplicates, f"duplicate active normalized titles: {duplicates}")
    counts = Counter(row["topic_code"] for row in data["item_topics.csv"].values()
                     if row["external_id"] in active_items)
    require(len(leaves) == 50 and all(counts[t] > 0 for t in leaves), "insufficient topic coverage")
    if output is not None:
        output.mkdir(parents=True, exist_ok=False)
        (output / "manifest.json").write_text(json.dumps(dict(schema_version=1, subject="history", language="ru",
            change_reason="Изолированная приёмка" if acceptance else "Редакторский пакет"), ensure_ascii=False), encoding="utf-8")
        for name, rows in data.items():
            with (output / name).open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=HEADERS[name].split(","))
                writer.writeheader()
                for row in rows.values():
                    row = row.copy()
                    if acceptance and name in (*ITEM_FILES, "topics.csv") and row["status"] == "draft":
                        row["status"] = "published"
                    if acceptance and name == "curriculum.csv":
                        row["status"] = "active"
                    writer.writerow(row)
    # A citation is not proof of completed editorial review.
    provisional = {}
    markers = ("провер", "сверк", "предварительн", "уточн")
    for row in data["item_sources.csv"].values():
        if row["external_id"] in active_items and any(marker in row["locator"].casefold() for marker in markers):
            provisional.setdefault(row["external_id"], []).append(row["locator"])
    by_chapter = {}
    for key, row in data["topics.csv"].items():
        if row["parent_code"] not in ("h7-russia", "h7-world"):
            continue
        chapter = row["code"]
        children = {t["code"] for t in data["topics.csv"].values()
                    if t["parent_code"] == chapter}
        ids = {link["external_id"] for link in data["item_topics.csv"].values()
               if link["topic_code"] in children | {chapter} and link["external_id"] in active_items}
        by_chapter[chapter] = {
            "name": row["name"], "topic_nodes": len(children),
            "materials": len(ids), "provisional_sources": len(ids & provisional.keys()),
        }
    return {"materials": len(seen_items), "active_materials": len(active_items),
            "archived_materials": len(archived_items), "retired_duplicates": retired, "topics": len(leaves),
            "per_topic": dict(sorted(counts.items())),
            "chapters": by_chapter,
            "editorial_review": {
                "materials_with_provisional_locators": len(provisional),
                "provisional_locators": provisional,
                "duplicate_title_candidates": duplicates,
                "note": "Heuristic flags only; absence of flags does not establish historical accuracy."
            }}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/history/grade7"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--acceptance", action="store_true", help="Only for disposable isolated databases")
    args = parser.parse_args()
    if args.acceptance and args.output is None:
        parser.error("--acceptance requires --output")
    print(json.dumps(assemble(args.root, args.output, args.acceptance), ensure_ascii=False, indent=2))
