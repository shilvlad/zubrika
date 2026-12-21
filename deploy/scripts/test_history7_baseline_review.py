import copy
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from history7_baseline_review import ORIGIN, ROOT, snapshots
from validate_fop_scope import InvalidScope, review_digest, validate_review_artifacts


class BaselineReviewTests(unittest.TestCase):
    def test_exact_snapshot_and_mutations(self):
        actual = snapshots()
        self.assertEqual(actual, snapshots())
        iid = "h7-w3-abbas-reform"
        snapshot = actual[iid]
        row = dict(artifact=iid, requirement=snapshot["requirement"], section=snapshot["section"],
                   subject="history", grade=7, level="basic", kind="knowledge", area="content",
                   verification="independent-check", provenance=ORIGIN, review_notes="Synthetic fixture only.",
                   artifact_sha256=review_digest(snapshot))
        validate_review_artifacts([row], {}, None)
        for override in (dict(provenance=None), dict(requirement="elsewhere"), dict(section="150.5.1"),
                         dict(level="advanced"), dict(artifact="unknown")):
            with self.assertRaises(InvalidScope):
                validate_review_artifacts([dict(row, **override)], {}, None)
        with tempfile.TemporaryDirectory() as work:
            source = Path(work) / "grade7"
            shutil.copytree(ROOT / "data/history/grade7", source)
            path = source / "world/chapter3/items.csv"
            data = path.read_text()
            path.write_text(data.replace("Шах усилил центральную власть", "Шах укрепил центральную власть", 1))
            changed = snapshots(source)
            self.assertNotEqual(review_digest(snapshot), review_digest(changed[iid]))
            with patch("history7_baseline_review.snapshots", return_value=changed):
                with self.assertRaisesRegex(InvalidScope, "revision changed"):
                    validate_review_artifacts([row], {}, None)
        changed = copy.deepcopy(actual)
        changed[iid]["sources"][0]["locator"] += " (изменён)"
        with patch("history7_baseline_review.snapshots", return_value=changed):
            with self.assertRaisesRegex(InvalidScope, "revision changed"):
                validate_review_artifacts([row], {}, None)

    def test_retired_unrequested_candidate_does_not_invalidate_active_review(self):
        from history7_baseline_review import assemble
        abbas, nerchinsk = "h7-w3-abbas-reform", "h7-r3-nerchinsk-effect"
        snapshot = snapshots(ids=[abbas])[abbas]
        row = dict(artifact=abbas, requirement=snapshot["requirement"], section=snapshot["section"],
                   subject="history", grade=7, level="basic", kind="knowledge", area="content",
                   verification="independent-check", provenance=ORIGIN, review_notes="Synthetic fixture only.",
                   artifact_sha256=review_digest(snapshot))

        def assembled_with_retired_candidate(root, package, acceptance=False):
            assemble(root, package, acceptance)
            # Simulate the output of a valid retirement, not a bypass of assembler safeguards.
            path = package / "items.csv"
            lines = path.read_text().splitlines(keepends=True)
            count = sum(line.startswith(nerchinsk + ",") for line in lines)
            self.assertEqual(count, 1)
            path.write_text("".join(line.replace(",published", ",archived") if line.startswith(nerchinsk + ",")
                                    else line for line in lines))

        with patch("history7_baseline_review.assemble", side_effect=assembled_with_retired_candidate):
            self.assertEqual(snapshots(ids=[abbas]), {abbas: snapshot})
            validate_review_artifacts([row], {}, None)
            with self.assertRaisesRegex(ValueError, "ineligible.*nerchinsk"):
                snapshots(ids=[nerchinsk])
            with self.assertRaisesRegex(ValueError, "ineligible.*nerchinsk"):
                snapshots()
