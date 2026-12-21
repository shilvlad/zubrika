"""Verify the program scope and the reviewed-content ledger; never infer coverage from file counts."""
import argparse
import csv
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

from validate_curriculum_editorial import ValidationError, https_url, read_batch, validate_batch

ROOT = Path(__file__).resolve().parents[2]
SCOPE = ROOT / "docs/content/federal-curriculum/full"
PRACTICE_RUNTIME = ROOT / "backend/app/modules/content"
ASSESSMENT_FIGURES = ROOT / "backend/app/modules/assessment/closed_figures"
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
            require(key[0] == "history" and (key[2] == "basic" or key[1] >= 10)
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
        uid = (*key, area, section, record["artifact"], record["revision"], record.get("requirement"))
        require(uid not in coverage, f"duplicate evidence: {uid}")
        coverage.add(uid)
    stats["reviewed_links"] = len(coverage)
    stats["tracks_with_reviewed_links"] = len({c[:3] for c in coverage})
    return dict(stats)



def validate_numbered(index, numbered):
    require(numbered["schema_version"] == 1 and numbered["school_year"] == index["school_year"],
            "numbered section index edition mismatch")
    keys = ("subject", "grade", "level", "source")
    index_tracks = {tuple(t[k] for k in keys): t for t in index["tracks"]}
    seen = set()
    count = 0
    for track in numbered["tracks"]:
        key = tuple(track[k] for k in keys)
        require(key in index_tracks and key not in seen, f"invalid numbered-section track: {key}")
        seen.add(key)
        for area in ("content", "results", "regional"):
            roots = {r["section"]: r["page"] for r in index_tracks[key][area]}
            for section, page in track[area].items():
                require(SECTION.fullmatch(section) and type(page) is int and page > 0
                        and any(related(section, root) for root in roots),
                        f"section outside source scope: {key}/{area}/{section}")
                count += 1
            require(all(track[area].get(section) == page for section, page in roots.items()),
                    f"missing official root: {key}/{area}")
    require(seen == set(index_tracks), "numbered sections must account for every program track")
    return count


def validate_drafts(index, numbered, directory, baseline=(), review_artifacts=None, draft_questions=None):
    seen = {key: "existing content" for key in baseline}
    scopes = {(t["subject"], t["grade"], t["level"]): t for t in index["tracks"]}
    exact = {(t["subject"], t["grade"], t["level"]): set(t["content"]) | set(t["results"])
             for t in numbered["tracks"]}
    counts = Counter()
    for path in sorted(directory.glob("*.json")):
        batch = read_batch(path)
        counts["draft_items"] += validate_batch(batch, str(path), seen)
        counts["draft_batches"] += 1
        key = (batch["subject"], batch["grade"], batch["level"])
        require(key in scopes, f"{path}: invalid subject/grade/level")
        track = scopes[key]
        source = track["source"]
        urls = {index["sources"][source]["url"], f"https://fgosreestr.edsoo.ru/educational-program/{source}"}
        require(batch["source"]["url"] in urls and batch["school_year"] == index["school_year"],
                f"{path}: wrong federal source or academic year")
        for section in batch["source"]["sections"]:
            require(section in exact[key],
                    f"{path}: section outside subject/grade/level: {section}")
        if draft_questions is not None:
            draft_questions.update((item["external_id"], item["question"]) for item in batch["items"])
        if review_artifacts is not None:
            for item in batch["items"]:
                review_artifacts[item["external_id"]] = (key, "knowledge", "independent-check",
                    set(batch["source"]["sections"]), set(), review_digest(item))
    return dict(counts)


def validate_atomic(numbered, inventory, reviews):
    """Count only named, independently reviewed requirements; a section link is not completion."""
    require(inventory["schema_version"] == 1 and inventory["school_year"] == numbered["school_year"]
            and inventory["stage"] == "partial-atomic-inventory", "incorrect atomic inventory edition")
    tracks = {(r["subject"], r["grade"], r["level"]): r for r in numbered["tracks"]}
    atoms = {}
    sections = set()
    for block in inventory["sections"]:
        track = (block["subject"], block["grade"], block["level"])
        area, section = block["area"], block["section"]
        key = (*track, area, section)
        require(track in tracks and area in {"content", "results", "regional"}
                and section in tracks[track][area] and key not in sections,
                f"duplicate or unknown atomic section: {key}")
        sections.add(key)
        require(block["requirements"], f"empty atomic section: {key}")
        for atom in block["requirements"]:
            uid, kind, objective = atom["id"], atom["kind"], atom["objective"]
            require(isinstance(uid, str) and ARTIFACT.fullmatch(uid) and uid not in atoms,
                    f"duplicate or invalid requirement ID: {uid}")
            require(kind in KINDS and ((area == "regional") == (kind == "local-study"))
                    and isinstance(objective, str) and objective.strip(),
                    f"invalid requirement: {uid}")
            if "locator" in atom:
                loc = atom["locator"]
                require(set(loc) == {"reference", "paragraph_index", "pdf_pages"}
                        and loc["reference"] == section and type(loc["paragraph_index"]) is int
                        and loc["paragraph_index"] > 0 and isinstance(loc["pdf_pages"], list)
                        and len(loc["pdf_pages"]) == 2 and all(type(page) is int for page in loc["pdf_pages"])
                        and tracks[track][area][section] <= loc["pdf_pages"][0] <= loc["pdf_pages"][1],
                        f"invalid requirement locator: {uid}")
            if "verification_method" in atom:
                method = atom["verification_method"]
                require(method in VERIFICATIONS
                        and (kind not in PRACTICAL or method == "teacher-observation")
                        and (kind == "knowledge" or method != "independent-check"),
                        f"invalid proposed requirement verification: {uid}")
            if "scope_limitation" in atom:
                require(isinstance(atom["scope_limitation"], str) and atom["scope_limitation"].strip(),
                        f"invalid requirement limitation: {uid}")
            atoms[uid] = (*key, kind)
    reviewed = set()
    for row in reviews:
        uid = row.get("requirement")
        if uid is None:
            continue
        key = tuple(row[k] for k in ("subject", "grade", "level", "area", "section", "kind"))
        require(atoms.get(uid) == key, f"unknown or mismatched reviewed requirement: {uid}")
        reviewed.add(uid)
    return {"atomized_sections": len(sections), "indexed_requirements": len(atoms),
            "requirements_with_reviewed_links": len(reviewed)}


def validate_regional_text_slots(numbered, slots):
    """Unnumbered local inserts do not turn their parent into a wholly local section."""
    require(slots["schema_version"] == 1 and slots["school_year"] == numbered["school_year"]
            and slots["stage"] == "unnumbered-regional-slots", "incorrect regional text slot edition")
    tracks = {(r["subject"], r["grade"], r["level"]): r for r in numbered["tracks"]}
    by_track = {}
    seen = set()
    locations = set()
    for row in slots["entries"]:
        key = (row["subject"], row["grade"], row["level"])
        uid, section, page = (row[k] for k in ("id", "parent_section", "page"))
        track = tracks.get(key, {})
        start = track.get("content", {}).get(section)
        require(key == ("history", 11, "advanced") and row["source"] == track.get("source")
                and isinstance(uid, str) and ARTIFACT.fullmatch(uid) and uid not in seen
                and start is not None and section not in track["regional"]
                and type(page) is int and start <= page <= start + 3
                and (key, section) not in locations and isinstance(row["period"], str) and row["period"].strip(),
                f"invalid regional text slot: {uid}")
        seen.add(uid)
        locations.add((key, section))
        by_track.setdefault(key, []).append(row)
    return by_track


def validate_regional_sources(numbered, inventory):
    require(inventory["schema_version"] == 1 and inventory["school_year"] == numbered["school_year"]
            and inventory["stage"] == "regional-reference-inventory-not-publication",
            "incorrect regional reference inventory edition")
    tracks = {r["grade"]: r["regional"] for r in numbered["tracks"]
              if r["subject"] == "history" and r["level"] == "basic"}
    entries = {}
    locations = set()
    for row in inventory["entries"]:
        uid, scope, grade, section = (row[k] for k in ("id", "scope", "grade", "section"))
        require(isinstance(uid, str) and ARTIFACT.fullmatch(uid) and uid not in entries
                and isinstance(scope, str) and len(scope) <= 64
                and re.fullmatch(r"region-[a-z0-9]+(?:-[a-z0-9]+)*", scope)
                and type(grade) is int and section in tracks.get(grade, {}),
                f"invalid official regional scope: {uid}")
        require(type(row["edition_year"]) is int and 1900 <= row["edition_year"] <= 2026
                and row["source_type"] in {"local-teacher-guide", "official-local-program", "approved-textbook"}
                and row["status"] in {"listed-only", "editorial-reference"}
                and all(isinstance(row[k], str) and row[k].strip() for k in ("name", "authority")),
                f"incomplete regional provenance: {uid}")
        https_url(row["index_url"], uid)
        https_url(row["edition_url"], uid)
        location = (scope, grade, section, row["edition_url"])
        require(location not in locations, f"duplicate regional reference: {uid}")
        locations.add(location)
        entries[uid] = row
    return entries


def validate_practice(index, numbered, bundle, inventory=None, regional_sources=None):
    require(bundle["schema_version"] == 1 and bundle["school_year"] == index["school_year"]
            and bundle["stage"] == "draft-practice-not-a-completion-record", "incorrect practice stage")
    tracks = {(r["subject"], r["grade"], r["level"]): r for r in numbered["tracks"]}
    atoms = {atom["id"]: (block["subject"], block["grade"], block["level"], block["section"], atom["kind"])
             for block in (inventory or {}).get("sections", []) for atom in block["requirements"]}
    ids = set()
    for row in bundle["items"]:
        subject, grade, level = row["subject"], row["grade"], row["level"]
        track = tracks.get((subject, grade, level))
        uid = row["id"]
        level_suffix = "-advanced" if level == "advanced" else ""
        require(track and re.fullmatch(rf"g{grade}-{subject}{level_suffix}-practice-[a-z0-9-]+", uid)
                and uid not in ids, f"invalid practice ID or track: {uid}")
        ids.add(uid)
        kind, section = row["kind"], row["section"]
        require(kind in KINDS - {"knowledge"} and section in set(track["content"]) | set(track["results"]),
                f"invalid practice category or source: {uid}")
        candidates = row.get("candidate_requirements", [])
        require(isinstance(candidates, list) and all(isinstance(item, str) for item in candidates)
                and len(set(candidates)) == len(candidates)
                and all(atoms.get(item) == (subject, grade, level, section, kind) for item in candidates),
                f"invalid practice candidate requirement: {uid}")
        require(row["verification"] == ("teacher-observation" if kind in PRACTICAL else "rubric"),
                f"incorrect practice verification: {uid}")
        require(row["requires_regional_edition"] is (kind == "local-study")
                and (kind != "local-study" or section in track["regional"]), f"incorrect regional practice: {uid}")
        if "regional_reference" in row:
            reference = (regional_sources or {}).get(row["regional_reference"])
            require(kind == "local-study" and reference is not None
                    and reference["status"] == "editorial-reference"
                    and (reference["grade"], reference["section"]) == (grade, section),
                    f"invalid regional practice reference: {uid}")
        require(isinstance(row["prompt"], str) and row["prompt"].strip()
                and isinstance(row["rubric"], list) and len(row["rubric"]) >= 2
                and all(isinstance(item, str) and item.strip() for item in row["rubric"])
                and len(set(row["rubric"])) == len(row["rubric"]), f"incomplete practice rubric: {uid}")
    return len(ids)


def gap_report(numbered, inventory, reviews, practice, regional_slots=None):
    """Distinguish undecomposed official references from known but unverified skills."""
    tracked = {(b["subject"], b["grade"], b["level"], b["area"], b["section"]): b
               for b in inventory["sections"]}
    reviewed = {row["requirement"] for row in reviews if row.get("requirement")}
    practice_by_atom = {}
    for draft in (practice or {}).get("items", []):
        for uid in draft.get("candidate_requirements", []):
            practice_by_atom.setdefault(uid, []).append(draft["id"])

    tracks = []
    for track in numbered["tracks"]:
        key = (track["subject"], track["grade"], track["level"])
        missing = {}
        open_requirements = []
        verified_count = 0
        for area in ("content", "results", "regional"):
            # Some numbered references are umbrella headings. Not atomized != confirmed missing content.
            missing[area] = [dict(section=section, page=page) for section, page in track[area].items()
                             if (*key, area, section) not in tracked]
            for section in track[area]:
                block = tracked.get((*key, area, section))
                for atom in block["requirements"] if block else ():
                    uid = atom["id"]
                    if uid in reviewed:
                        verified_count += 1
                    else:
                        open_requirements.append({**atom, "area": area, "section": section,
                                                  "candidate_practice_ids": practice_by_atom.get(uid, [])})
        tracks.append(dict(subject=key[0], grade=key[1], level=key[2],
                           references_not_atomized=missing, unverified_requirements=open_requirements,
                           unnumbered_regional_slots=(regional_slots or {}).get(key, []),
                           requirements_with_reviewed_links=verified_count))
    return dict(school_year=numbered["school_year"], inventory_stage=inventory["stage"], tracks=tracks)


def baseline_ids():
    ids = set()
    for path in (ROOT / "data").rglob("*.csv"):
        if path.name not in {"items.csv", "terms.csv", "events.csv"}:
            continue
        with path.open(encoding="utf-8-sig", newline="") as stream:
            ids.update(row["external_id"] for row in csv.DictReader(stream) if row.get("external_id"))
    for path in (SCOPE.parent / "editorial").glob("*.json"):
        ids.update(i["external_id"] for i in read_batch(path)["items"])
    return ids


def review_digest(item):
    """Fingerprint the exact artifact text and metadata; cosmetic JSON formatting is immaterial."""
    encoded = json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def baseline_history_review_artifacts(reviews, artifacts):
    from history7_baseline_review import CANDIDATES, ORIGIN, snapshots
    rows = [r for r in reviews if r.get("provenance") == ORIGIN or r["artifact"] in CANDIDATES]
    if not rows:
        return
    try:
        candidates = snapshots(ids=[r["artifact"] for r in rows])
    except ValueError as error:
        raise InvalidScope(str(error)) from error
    for row in rows:
        iid = row["artifact"]
        candidate = candidates.get(iid)
        require(candidate is not None and row.get("provenance") == ORIGIN
                and row.get("requirement") == candidate["requirement"]
                and row["section"] == candidate["section"] and row["area"] == "content"
                and iid not in artifacts,
                f"invalid exact history baseline review: {iid}")
        artifacts[iid] = (("history", 7, "basic"), "knowledge", "independent-check",
                          {candidate["section"]}, {candidate["requirement"]}, review_digest(candidate))


def validate_review_artifacts(reviews, artifacts, practice, audit_directory=None):
    """Require a repo artifact and the exact independently reviewed snapshot before counting a link."""
    available = dict(artifacts)
    baseline_history_review_artifacts(reviews, available)
    supporting = {}
    file_cache = {}
    for item in (practice or {}).get("items", []):
        key = (item["subject"], item["grade"], item["level"])
        require(item["id"] not in available, f"ambiguous artifact ID: {item['id']}")
        available[item["id"]] = (key, item["kind"], item["verification"],
            {item["section"]}, set(item.get("candidate_requirements", [])), review_digest(item))
        if "teacher_script" in item:
            name = item["teacher_script"]
            require(isinstance(name, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]+[.]md", name)
                    and audit_directory is not None, f"invalid teacher script reference: {item['id']}")
            if name not in file_cache:
                root = audit_directory.resolve()
                path = (root / name).resolve()
                require(path.parent == root and path.is_file(), f"teacher script is missing: {name}")
                raw = path.read_bytes()
                file_cache[name] = (hashlib.sha256(raw).hexdigest(),
                    set(re.findall(r"^## .{0,30}?(g[0-9]+-[a-z0-9-]+)", raw.decode("utf-8"), flags=re.M)))
            digest, ids = file_cache[name]
            require(item["id"] in ids, f"teacher script does not identify task: {item['id']}")
            supporting[item["id"]] = digest
    for row in reviews:
        artifact = row["artifact"]
        found = available.get(artifact)
        require(bool(found), f"reviewed artifact not found: {artifact}")
        scope, kind, verification, sections, candidates, digest = found
        require(scope == (row["subject"], row["grade"], row["level"])
                and kind == row["kind"] and verification == row["verification"]
                and any(related(row["section"], anchor) for anchor in sections),
                f"reviewed artifact does not match scope, source or assessment: {artifact}")
        require(bool(row.get("requirement"))
                and (kind == "knowledge" or row["requirement"] in candidates),
                f"review does not identify a valid artifact-to-requirement link: {artifact}")
        require(row.get("artifact_sha256") == digest, f"reviewed artifact revision changed: {artifact}")
        require(row.get("teacher_script_sha256") == supporting.get(artifact),
                f"teacher script review revision missing or changed: {artifact}")
        require(isinstance(row.get("review_notes"), str) and row["review_notes"].strip(),
                f"missing review rationale: {artifact}")


def validate_reviewed_practice_assets(reviews, practice, runtime_directory=PRACTICE_RUNTIME):
    """Bind independently reviewed assets to the exact runtime attachment and practice revision."""
    index_path = runtime_directory / "practice_attachments.json"
    delivery = json.loads(index_path.read_text(encoding="utf-8"))
    require(isinstance(delivery, dict), "invalid practice attachment manifest")
    by_id = {}
    for name, value in delivery.items():
        require(re.fullmatch(r"[a-z0-9][a-z0-9-]*[.](?:pdf|svg|geojson|png|jpg)", name),
                f"invalid practice attachment filename: {name}")
        pins = [value] if isinstance(value, dict) else value
        require(isinstance(pins, list) and pins, f"invalid practice attachment pin list: {name}")
        ids = set()
        for pin in pins:
            require(isinstance(pin, dict) and isinstance(pin.get("id"), str)
                    and type(pin.get("editorial_asset_review_required", False)) is bool,
                    f"invalid practice attachment metadata: {name}")
            artifact = pin["id"]
            require(artifact not in ids, f"duplicate practice attachment pin: {name}: {artifact}")
            ids.add(artifact)
            if pin.get("editorial_asset_review_required"):
                by_id.setdefault(artifact, {})[name] = pin
    items = {item["id"]: item for item in (practice or {}).get("items", [])}
    asset_root = runtime_directory / "practice_assets"
    hashes = {}
    for row in reviews:
        artifact = row["artifact"]
        required = by_id.get(artifact, {})
        reviewed = row.get("asset_sha256", {})
        require(isinstance(reviewed, dict) and set(reviewed) == set(required),
                f"practice asset review missing or not allowlisted: {artifact}")
        for name, pin in required.items():
            item = items.get(artifact)
            require(item is not None
                    and all(item[field] == pin.get(field) for field in ("subject", "grade", "level", "section"))
                    and hashlib.sha256(item["prompt"].strip().encode("utf-8")).hexdigest() == pin.get("prompt_sha256"),
                    f"practice attachment no longer matches reviewed task: {artifact}: {name}")
            expected = reviewed[name]
            require(isinstance(expected, str) and re.fullmatch(r"[a-f0-9]{64}", expected),
                    f"invalid practice asset review digest: {artifact}: {name}")
            asset = asset_root / name
            if name not in hashes:
                require(not asset_root.is_symlink() and not asset.is_symlink()
                        and asset.resolve().parent == asset_root.resolve() and asset.is_file(),
                        f"reviewed practice asset missing or outside packaged allowlist: {name}")
                hashes[name] = hashlib.sha256(asset.read_bytes()).hexdigest()
            require(hashes[name] == expected, f"reviewed practice asset revision changed: {artifact}: {name}")


def validate_reviewed_assessment_assets(reviews, draft_questions, runtime=ASSESSMENT_FIGURES):
    """Emit coverage only while the exact independently checked MCQ and bundled figure match."""
    manifest = json.loads((runtime / "manifest.json").read_text(encoding="utf-8"))
    require(isinstance(manifest, list), "invalid assessment figure manifest")
    by_id, names = {}, set()
    for pin in manifest:
        name, artifact = pin["file"], pin["external_id"]
        require(isinstance(artifact, str) and artifact not in by_id and name not in names
                and re.fullmatch(r"[a-z0-9][a-z0-9-]*\.svg", name),
                f"duplicate or invalid assessment figure: {artifact}")
        by_id[artifact] = pin
        names.add(name)
    for row in reviews:
        artifact = row["artifact"]
        pin = by_id.get(artifact)
        expected = row.get("assessment_asset_sha256", {})
        require(isinstance(expected, dict) and set(expected) == ({pin["file"]} if pin else set()),
                f"assessment figure review missing or not allowlisted: {artifact}")
        if pin is None:
            continue
        name = pin["file"]
        question = draft_questions.get(artifact)
        require(row["kind"] == "knowledge" and question is not None
                and all(row[field] == pin.get(field) for field in ("subject", "grade", "level"))
                and review_digest(question) == pin.get("manual_sha256")
                and hashlib.sha256(question["prompt"].encode()).hexdigest() == pin.get("prompt_sha256")
                and isinstance(pin.get("alt"), str) and pin["alt"].strip(),
                f"assessment figure pin does not match the reviewed question: {artifact}")
        asset = runtime / name
        require(not runtime.is_symlink() and not asset.is_symlink() and asset.is_file()
                and asset.resolve().parent == runtime.resolve(),
                f"reviewed assessment figure is absent or not bundled: {artifact}")
        require(pin.get("asset_sha256") == expected[name] == hashlib.sha256(asset.read_bytes()).hexdigest(),
                f"reviewed assessment figure revision changed: {artifact}")


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--scope", type=Path, default=SCOPE)
    cli.add_argument("--gaps", action="store_true", help="print per-track JSON for references and unverified skills")
    args = cli.parse_args(argv)
    try:
        index = json.loads((args.scope / "programs.json").read_text(encoding="utf-8"))
        reviews = json.loads((args.scope / "reviewed-evidence.json").read_text(encoding="utf-8"))
        require(isinstance(reviews, list), "reviewed evidence must be a list")
        numbered = json.loads((args.scope / "numbered-sections.json").read_text(encoding="utf-8"))
        stats = report(index, reviews)
        stats["numbered_sections"] = validate_numbered(index, numbered)
        inventory = json.loads((args.scope / "atomic-requirements.json").read_text(encoding="utf-8"))
        stats.update(validate_atomic(numbered, inventory, reviews))
        artifacts, draft_questions = {}, {}
        stats.update(validate_drafts(index, numbered, args.scope / "drafts", baseline_ids(), artifacts, draft_questions))
        regional = json.loads((args.scope / "regional-sources.json").read_text(encoding="utf-8"))
        regional_sources = validate_regional_sources(numbered, regional)
        stats["regional_source_references"] = len(regional_sources)
        regional_slots = validate_regional_text_slots(
            numbered, json.loads((args.scope / "regional-text-slots.json").read_text(encoding="utf-8")))
        stats["unnumbered_regional_slots"] = sum(map(len, regional_slots.values()))
        practice = None
        practice_path = args.scope / "practice-drafts.json"
        if practice_path.is_file():
            practice = json.loads(practice_path.read_text(encoding="utf-8"))
            stats["draft_practice"] = validate_practice(index, numbered, practice, inventory, regional_sources)
        validate_review_artifacts(reviews, artifacts, practice, args.scope / "audit")
        validate_reviewed_practice_assets(reviews, practice)
        validate_reviewed_assessment_assets(reviews, draft_questions)
        output = gap_report(numbered, inventory, reviews, practice, regional_slots) if args.gaps else stats
        print(json.dumps(output, sort_keys=True, ensure_ascii=False))
    except (OSError, InvalidScope, ValidationError, KeyError, TypeError, json.JSONDecodeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
