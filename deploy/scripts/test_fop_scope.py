import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from validate_fop_scope import InvalidScope, SCOPE, gap_report, report, validate_atomic, validate_numbered, validate_practice, review_digest, validate_review_artifacts, validate_regional_sources, validate_regional_text_slots

from validate_fop_scope import validate_reviewed_practice_assets, validate_reviewed_assessment_assets

class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.scope = json.loads((SCOPE / "programs.json").read_text(encoding="utf-8"))

    def example(self, **kwargs):
        return dict(subject="history", grade=7, level="basic", area="content", section="150.5.2",
                    kind="knowledge", verification="independent-check", artifact="history-g7:one", revision=1,
                    **kwargs)

    def test_reviewed_assessment_figure_tracks_exact_question_and_bytes(self):
        item = "g6-mathematics-fixture"
        question = {"prompt": "Прочитай рисунок", "options": ["А", "Б", "В", "Г"],
                    "correct_index": 0, "explanation": "Пример."}
        raw = b'<svg xmlns="http://www.w3.org/2000/svg"/>'
        digest = hashlib.sha256(raw).hexdigest()
        pin = dict(file="fixture.svg", external_id=item, subject="mathematics",
                   grade=6, level="basic", alt="Описание рисунка",
                   prompt_sha256=hashlib.sha256(question["prompt"].encode()).hexdigest(),
                   manual_sha256=review_digest(question), asset_sha256=digest)
        review = dict(kind="knowledge", artifact=item, subject="mathematics",
                      grade=6, level="basic", assessment_asset_sha256={"fixture.svg": digest})
        with tempfile.TemporaryDirectory() as temporary:
            runtime = Path(temporary)
            (runtime / "manifest.json").write_text(json.dumps([pin]), encoding="utf-8")
            (runtime / "fixture.svg").write_bytes(raw)
            validate_reviewed_assessment_assets([review], {item: question}, runtime)
            with self.assertRaisesRegex(InvalidScope, "review missing or not allowlisted"):
                validate_reviewed_assessment_assets(
                    [{**review, "assessment_asset_sha256": {}}], {item: question}, runtime)
            with self.assertRaisesRegex(InvalidScope, "does not match"):
                validate_reviewed_assessment_assets(
                    [review], {item: {**question, "explanation": "Другой текст."}}, runtime)
            (runtime / "fixture.svg").write_bytes(raw + b" ")
            with self.assertRaisesRegex(InvalidScope, "revision changed"):
                validate_reviewed_assessment_assets([review], {item: question}, runtime)

    def test_denominator_is_not_coverage(self):
        result = report(self.scope, [])
        self.assertEqual((result["basic_tracks"], result["advanced_tracks"]), (33, 14))
        self.assertEqual(result["reviewed_links"], 0)

    def atomic_example(self):
        numbered = json.loads((SCOPE / "numbered-sections.json").read_text(encoding="utf-8"))
        inventory = json.loads((SCOPE / "atomic-requirements.json").read_text(encoding="utf-8"))
        return numbered, inventory

    def test_atomic_inventory_does_not_assert_completion(self):
        numbered, inventory = self.atomic_example()
        row = dict(self.example(), subject="mathematics", grade=9, section="146.6.4")
        report(self.scope, [row])
        result = validate_atomic(numbered, inventory, [row])
        self.assertEqual(result["indexed_requirements"], sum(len(r["requirements"]) for r in inventory["sections"]))
        self.assertGreaterEqual(result["indexed_requirements"], 33)
        self.assertEqual(result["requirements_with_reviewed_links"], 0)

    def test_review_only_counts_for_exact_requirement_and_skill_type(self):
        numbered, inventory = self.atomic_example()
        row = dict(self.example(), subject="mathematics", grade=9, section="146.6.4",
                   requirement="g9-math-geometry-trig-extended")
        report(self.scope, [row])
        self.assertEqual(validate_atomic(numbered, inventory, [row])["requirements_with_reviewed_links"], 1)
        for override in ({"section": "146.6.5.3"}, {"level": "advanced"}, {"kind": "written"}):
            with self.assertRaisesRegex(InvalidScope, "mismatched reviewed requirement"):
                validate_atomic(numbered, inventory, [dict(row, **override)])

    def test_national_local_examples_do_not_require_regional_program(self):
        numbered, inventory = self.atomic_example()
        atom = next(atom for block in inventory["sections"]
                    if block["subject"] == "geography" and block["area"] == "content"
                    for atom in block["requirements"] if atom["id"] == "g8-geo-content-local-resource-capital-profile")
        self.assertEqual(atom["kind"], "written")
        atom["kind"] = "local-study"
        with self.assertRaisesRegex(InvalidScope, "invalid requirement"):
            validate_atomic(numbered, inventory, [])

    def test_duplicate_atomic_ids_are_invalid(self):
        numbered, inventory = self.atomic_example()
        inventory["sections"][0]["requirements"].append(inventory["sections"][0]["requirements"][0])
        with self.assertRaisesRegex(InvalidScope, "duplicate or invalid requirement ID"):
            validate_atomic(numbered, inventory, [])

    def test_embedded_requirement_locator_and_method_match(self):
        numbered, inventory = self.atomic_example()
        atom = next(a for block in inventory["sections"] for a in block["requirements"]
                    if a.get("locator") and a["kind"] == "lab")
        original = atom["locator"]["reference"]
        atom["locator"]["reference"] = "153.6.4.1"
        with self.assertRaisesRegex(InvalidScope, "invalid requirement locator"):
            validate_atomic(numbered, inventory, [])
        atom["locator"]["reference"] = original
        atom["verification_method"] = "rubric"
        with self.assertRaisesRegex(InvalidScope, "invalid proposed requirement verification"):
            validate_atomic(numbered, inventory, [])

    def test_practice_candidate_must_match_its_scope_and_skill(self):
        numbered, inventory = self.atomic_example()
        practice = json.loads((SCOPE / "practice-drafts.json").read_text(encoding="utf-8"))
        references = json.loads((SCOPE / "regional-sources.json").read_text(encoding="utf-8"))
        regional = validate_regional_sources(numbered, references)
        self.assertGreater(validate_practice(self.scope, numbered, practice, inventory, regional), 7)
        row = next(item for item in practice["items"] if item.get("candidate_requirements"))
        row["candidate_requirements"] = ["g9-math-geometry-trig-extended"]
        with self.assertRaisesRegex(InvalidScope, "invalid practice candidate"):
            validate_practice(self.scope, numbered, practice, inventory, regional)

    def test_local_practice_cannot_use_another_grade_or_unchecked_reference(self):
        numbered, inventory = self.atomic_example()
        sources = json.loads((SCOPE / "regional-sources.json").read_text(encoding="utf-8"))
        practice = json.loads((SCOPE / "practice-drafts.json").read_text(encoding="utf-8"))
        regional = validate_regional_sources(numbered, sources)
        item = next(row for row in practice["items"] if row.get("regional_reference"))
        regional[item["regional_reference"]]["status"] = "listed-only"
        with self.assertRaisesRegex(InvalidScope, "invalid regional practice reference"):
            validate_practice(self.scope, numbered, practice, inventory, regional)
        regional[item["regional_reference"]]["status"] = "editorial-reference"
        regional[item["regional_reference"]]["grade"] = 10
        with self.assertRaisesRegex(InvalidScope, "invalid regional practice reference"):
            validate_practice(self.scope, numbered, practice, inventory, regional)

    def test_review_must_match_exact_practice_and_revision(self):
        practice = json.loads((SCOPE / "practice-drafts.json").read_text(encoding="utf-8"))
        item = next(i for i in practice["items"] if i["id"] == "g10-mathematics-practice-plane-common-line")
        row = dict(subject=item["subject"], grade=item["grade"], level=item["level"],
                   area="results", section=item["section"], verification=item["verification"],
                   kind=item["kind"], revision=1, artifact=item["id"],
                   requirement=item["candidate_requirements"][0], artifact_sha256=review_digest(item),
                   review_notes="Check the decisive non-collinear-point argument.")
        validate_review_artifacts([row], {}, practice, SCOPE / "audit")
        for override, regex in (
            ({"artifact": "missing"}, "not found"),
            ({"grade": 9}, "does not match"),
            ({"verification": "independent-check"}, "does not match"),
            ({"requirement": "other"}, "valid artifact-to-requirement"),
            ({"review_notes": ""}, "review rationale"),
        ):
            with self.assertRaisesRegex(InvalidScope, regex):
                validate_review_artifacts([dict(row, **override)], {}, practice, SCOPE / "audit")
        item["rubric"][0] += " changed"
        with self.assertRaisesRegex(InvalidScope, "revision changed"):
            validate_review_artifacts([row], {}, practice, SCOPE / "audit")

    def test_teacher_script_required_and_immutable_for_review(self):
        item = dict(id="g5-russian-practice-listening-mock", subject="russian", grade=5,
                    level="basic", section="19.11.4.2", kind="oral", verification="teacher-observation",
                    candidate_requirements=["listening-one"], teacher_script="listening.md")
        row = dict(subject="russian", grade=5, level="basic", section=item["section"],
                   kind="oral", verification=item["verification"], artifact=item["id"],
                   requirement="listening-one", artifact_sha256=review_digest(item),
                   review_notes="Listen for the detail in the exact teacher script.")
        bundle = {"items": [item]}
        with tempfile.TemporaryDirectory() as dirname:
            root = Path(dirname)
            helper = root / "listening.md"
            helper.write_text(f"## {item['id']}\n\nRead this privately.\n", encoding="utf-8")
            with self.assertRaisesRegex(InvalidScope, "revision missing"):
                validate_review_artifacts([row], {}, bundle, root)
            row["teacher_script_sha256"] = hashlib.sha256(helper.read_bytes()).hexdigest()
            validate_review_artifacts([row], {}, bundle, root)
            helper.write_text(f"## {item['id']}\n\nDifferent wording.\n", encoding="utf-8")
            with self.assertRaisesRegex(InvalidScope, "changed"):
                validate_review_artifacts([row], {}, bundle, root)
            item["teacher_script"] = "../listening.md"
            with self.assertRaisesRegex(InvalidScope, "invalid teacher script reference"):
                validate_review_artifacts([row], {}, bundle, root)

    def test_packaged_practice_asset_matches_reviewed_bytes_and_task(self):
        id_ = "g10-history-practice-post-imperial-continental-map"
        name = "worksheet-1914-1923.pdf"
        item = dict(id=id_, subject="history", grade=10, level="basic", section="121.3.1.2.1",
                    prompt="Используй проверенный лист.")
        asset_bytes = b"%PDF-1.7 reviewed test fixture"
        row = dict(artifact=id_, asset_sha256={name: hashlib.sha256(asset_bytes).hexdigest()})
        pin = dict(item)
        pin["prompt_sha256"] = hashlib.sha256(pin.pop("prompt").encode("utf-8")).hexdigest()
        pin["editorial_asset_review_required"] = True
        with tempfile.TemporaryDirectory() as dirname:
            root = Path(dirname)
            manifest = root / "practice_attachments.json"
            assets = root / "practice_assets"
            assets.mkdir()
            asset = assets / name
            manifest.write_text(json.dumps({name: pin}))
            asset.write_bytes(asset_bytes)

            def validate(reviews=None, bundle=None):
                validate_reviewed_practice_assets([row] if reviews is None else reviews,
                                                  {"items": [item]} if bundle is None else bundle, root)

            validate()
            with self.assertRaisesRegex(InvalidScope, "missing or not allowlisted"):
                validate([{"artifact": id_}])
            with self.assertRaisesRegex(InvalidScope, "missing or not allowlisted"):
                validate([dict(row, asset_sha256={"teacher-key.pdf": row["asset_sha256"][name]})])
            with self.assertRaisesRegex(InvalidScope, "no longer matches reviewed task"):
                validate(bundle={"items": [dict(item, prompt="Новая редакция.")]})
            with self.assertRaisesRegex(InvalidScope, "no longer matches reviewed task"):
                validate(bundle={"items": [dict(item, section="121.3.4.2")]})

            asset.write_bytes(asset_bytes + b" altered")
            with self.assertRaisesRegex(InvalidScope, "asset revision changed"):
                validate()
            asset.unlink()
            with self.assertRaisesRegex(InvalidScope, "asset missing"):
                validate()
            external = root / "same-bytes.pdf"
            external.write_bytes(asset_bytes)
            asset.symlink_to(external)
            with self.assertRaisesRegex(InvalidScope, "outside packaged allowlist"):
                validate()
            asset.unlink()
            asset.write_bytes(asset_bytes)
            for unsafe in ("../worksheet-1914-1923.pdf", "/absolute.pdf", "https://example.test/x.pdf", "x.pdf?rev=1"):
                manifest.write_text(json.dumps({unsafe: pin}))
                with self.assertRaisesRegex(InvalidScope, "attachment filename"):
                    validate()

            # An independently reviewed binding cannot simply lose the requirement flag.
            manifest.write_text(json.dumps({name: dict(pin, editorial_asset_review_required=False)}))
            with self.assertRaisesRegex(InvalidScope, "missing or not allowlisted"):
                validate()
            # Independently reviewed text may still rely only on its inline fallback.
            validate([{"artifact": id_}])

    def test_shared_practice_asset_requires_a_separate_exact_pin_for_each_task(self):
        name = "world-map-worksheet.svg"
        data = b"<svg/>"
        with tempfile.TemporaryDirectory() as dirname:
            root = Path(dirname)
            assets = root / "practice_assets"
            assets.mkdir()
            (assets / name).write_bytes(data)
            items = [dict(id=f"task-{grade}", subject="geography", grade=grade, level="basic",
                          section=section, prompt=prompt)
                     for grade, section, prompt in [(5, "152.8.3", "Locate"), (6, "152.8.4", "Compare")]]
            pins = []
            evidence = []
            for item in items:
                pin = dict(item)
                pin["prompt_sha256"] = hashlib.sha256(pin.pop("prompt").encode()).hexdigest()
                pin["editorial_asset_review_required"] = True
                pins.append(pin)
                evidence.append(dict(artifact=item["id"], asset_sha256={name: hashlib.sha256(data).hexdigest()}))
            manifest = root / "practice_attachments.json"
            manifest.write_text(json.dumps({name: pins}))
            validate_reviewed_practice_assets(evidence, {"items": items}, root)

            with self.assertRaisesRegex(InvalidScope, "no longer matches"):
                changed = [items[0], dict(items[1], prompt=items[0]["prompt"])]
                validate_reviewed_practice_assets(evidence, {"items": changed}, root)

            manifest.write_text(json.dumps({name: [pins[0], pins[0]]}))
            with self.assertRaisesRegex(InvalidScope, "duplicate practice attachment pin"):
                validate_reviewed_practice_assets(evidence, {"items": items}, root)

    def test_real_reviewed_assets_pass_and_spots_do_not_claim_svg_review(self):
        reviews = json.loads((SCOPE / "reviewed-evidence.json").read_text(encoding="utf-8"))
        practice = json.loads((SCOPE / "practice-drafts.json").read_text(encoding="utf-8"))
        attached = {name for row in reviews for name in row.get("asset_sha256", {})}
        self.assertTrue({"worksheet-1914-1923.pdf", "africa-m49-scaffold.svg",
                         "physics-grade8-iv-curves.svg"}.issubset(attached))
        self.assertNotIn("scaled-paper-spots.svg", attached)
        validate_reviewed_practice_assets(reviews, practice)

    def test_knowledge_artifact_review_can_reference_a_narrower_locator(self):
        item = {"external_id": "original-one", "card": {"title": "test"}}
        row = dict(self.example(), artifact="original-one", section="150.5.2.1",
                   requirement="g7-test-knowledge", artifact_sha256=review_digest(item),
                   review_notes="Verified date and all distractors against a source.")
        idx = {"original-one": (("history", 7, "basic"), "knowledge", "independent-check",
                                {"150.5.2"}, set(), review_digest(item))}
        validate_review_artifacts([row], idx, None)
        with self.assertRaisesRegex(InvalidScope, "does not match"):
            validate_review_artifacts([dict(row, section="150.6.1")], idx, None)

    def test_gap_report_keeps_drafts_and_reviews_distinct(self):
        numbered, inventory = self.atomic_example()
        practice = json.loads((SCOPE / "practice-drafts.json").read_text(encoding="utf-8"))
        gap = gap_report(numbered, inventory, [], practice)
        self.assertEqual(len(gap["tracks"]), 47)
        track = next(t for t in gap["tracks"] if (t["subject"], t["grade"], t["level"])
                     == ("mathematics", 9, "basic"))
        geometry = [r for r in track["unverified_requirements"] if r["id"].startswith("g9-math-geometry-")]
        self.assertEqual(len(geometry), 33)
        self.assertEqual(track["requirements_with_reviewed_links"], 0)
        self.assertTrue(any(x["candidate_practice_ids"] for x in geometry))
        self.assertTrue(track["references_not_atomized"]["content"])
        self.assertNotIn("146.6.4", {e["section"] for e in track["references_not_atomized"]["content"]})

    def test_advanced_history_regional_slots_retain_parent_scope(self):
        numbered, inventory = self.atomic_example()
        slots = json.loads((SCOPE / "regional-text-slots.json").read_text(encoding="utf-8"))
        local = validate_regional_text_slots(numbered, slots)
        self.assertEqual(len(local[("history", 11, "advanced")]), 6)
        gap = gap_report(numbered, inventory, [], None, local)
        tracks = {(r["subject"], r["grade"], r["level"]): r for r in gap["tracks"]}
        ten, eleven = (tracks[("history", grade, "advanced")] for grade in (10, 11))
        self.assertEqual(len(ten["references_not_atomized"]["regional"]), 3)
        self.assertEqual(len(eleven["unnumbered_regional_slots"]), 6)
        parent = "122.7.2.2.1"
        self.assertIn(parent, {r["parent_section"] for r in eleven["unnumbered_regional_slots"]})
        national = [r for r in eleven["unverified_requirements"]
                    if r["area"] == "content" and r["section"] == parent]
        self.assertTrue(national)
        self.assertTrue(all(r["kind"] != "local-study" and
                            r["locator"]["paragraph_index"] < 9 for r in national))
        slots["entries"][0]["parent_section"] = "122.6.2.2.6"
        with self.assertRaisesRegex(InvalidScope, "invalid regional text slot"):
            validate_regional_text_slots(numbered, slots)

    def test_missing_advanced_track_is_not_complete_inventory(self):
        self.scope["tracks"].pop()
        with self.assertRaisesRegex(InvalidScope, "all 47"):
            report(self.scope, [])

    def test_all_numbered_roots_must_be_present(self):
        numbered = json.loads((SCOPE / "numbered-sections.json").read_text(encoding="utf-8"))
        self.assertGreater(validate_numbered(self.scope, numbered), 300)
        numbered["tracks"][0]["content"].pop(self.scope["tracks"][0]["content"][0]["section"])
        with self.assertRaisesRegex(InvalidScope, "missing official root"):
            validate_numbered(self.scope, numbered)

    def test_local_scope_requires_edition_and_observation(self):
        row = dict(self.example(), area="regional", section="150.5.3",
                   kind="local-study", verification="teacher-observation")
        with self.assertRaisesRegex(InvalidScope, "official local edition"):
            report(self.scope, [row])
        row["regional_edition"] = "https://example.org/program"
        self.assertEqual(report(self.scope, [row])["reviewed_links"], 1)

    def test_lab_cannot_be_marked_verified_by_a_question(self):
        row = dict(self.example(), subject="physics", section="153.3",
                   kind="lab", verification="rubric")
        with self.assertRaisesRegex(InvalidScope, "practical observation"):
            report(self.scope, [row])

    def test_one_artifact_can_give_evidence_for_two_named_requirements(self):
        row = self.example(requirement="first-atom")
        other = dict(row, requirement="second-atom")
        self.assertEqual(report(self.scope, [row, other])["reviewed_links"], 2)
        with self.assertRaisesRegex(InvalidScope, "duplicate evidence"):
            report(self.scope, [row, other, dict(other)])

    def test_wrong_grade_and_duplicates_rejected(self):
        row = self.example()
        with self.assertRaisesRegex(InvalidScope, "outside track"):
            report(self.scope, [dict(row, grade=8)])
        with self.assertRaisesRegex(InvalidScope, "duplicate evidence"):
            report(self.scope, [row, copy.deepcopy(row)])


if __name__ == "__main__":
    unittest.main()
