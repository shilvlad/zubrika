"""Integration test against a dedicated, already migrated disposable PostgreSQL."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import create_engine, func, insert, select, update
from sqlalchemy.orm import Session

from app.db import database_url
from app.modules.content.knowledge import item_grades, items, manual, revisions
from app.modules.content.models import Curriculum, Subject, Topic
from import_curriculum_editorial import assert_disposable
from publish_curriculum_approved import DECISION, FEDERAL_URL, VERSION, YEAR, main
from validate_curriculum_editorial import DRAFT_STAGE


def engine():
    return create_engine(database_url().set(port=int(os.getenv("CURRICULUM_TEST_PORT", "5432"))))


def batch(name, *, grade=7, scope="basic", subject="mathematics", strand=None, section=None):
    if section is None:
        section = ("112.7" if scope == "advanced" else "111.7") + (".2" if grade == 10 else ".3") if grade >= 10 else "146.5.2"
    return dict(schema_version=1, stage=DRAFT_STAGE, grade=grade, subject=subject, level=scope, school_year=YEAR,
                strand=strand or name, topic_title=f"Synthetic topic: {strand or name}",
                source=dict(url=FEDERAL_URL + ("34" if grade >= 10 else "33"), sections=[section]),
                items=[dict(external_id=f"g{grade}-{subject}-test-{name}",
                            card=dict(title=f"Term {name}", definition="Synthetic database-only test."),
                            question=dict(prompt=f"Question {name}?", options=["A", "B", "C", "D"],
                                          correct_index=1, explanation="Synthetic test explanation."))])


class PublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = engine()
        with Session(cls.engine) as db:
            assert_disposable(db)
            assert not db.scalar(select(func.count()).select_from(items)), "test requires a fresh disposable catalog"
            for code, number in (("ru-ooo", "33"), ("ru-soo", "34")):
                db.add(Curriculum(id=uuid4(), code=code, version=VERSION, name=code,
                                  source_url=FEDERAL_URL + number, status="active"))
            db.add(Subject(id=uuid4(), code="mathematics", name="Synthetic math", sort_order=20, status="published"))
            db.commit()

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.approval = self.directory / "approval.json"
        self.packages = self.directory / "packages"
        self.packages.mkdir()

    def approve(self, **packages):
        approved = {}
        for slug, payload in packages.items():
            raw = json.dumps(payload).encode()
            filename = slug.replace("_", "-") + ".json"
            (self.packages / filename).write_bytes(raw)
            approved[filename] = sha256(raw).hexdigest()
        manifest = dict(schema_version=1, decision=DECISION, content_scope="federal-only",
                        review_reference="isolated integration test", files=approved)
        raw = json.dumps(manifest).encode()
        self.approval.write_bytes(raw)
        return sha256(raw).hexdigest()

    def call(self, confirm=None, *, factory=engine):
        args = ["--approval", str(self.approval), "--packages", str(self.packages)]
        if confirm is not None:
            args += ["--confirm", confirm]
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = main(args, engine_factory=factory)
        return status, json.loads(out.getvalue()) if out.getvalue() else None, err.getvalue()

    def state(self, payload):
        key = payload["items"][0]["external_id"]
        with Session(self.engine) as db:
            row = db.execute(select(items).where(items.c.external_id == key)).mappings().one_or_none()
            if row is None:
                return None
            iid = row["id"]
            many = [dict(r) for r in db.execute(select(revisions).where(revisions.c.knowledge_item_id == iid)).mappings()]
            mat = dict(db.execute(select(manual).where(manual.c.knowledge_item_id == iid)).mappings().one())
            links = [dict(r) for r in db.execute(select(item_grades).where(item_grades.c.knowledge_item_id == iid)).mappings()]
            return dict(row), many, mat, links

    def never_connect(self):
        self.fail("unsafe or malformed approval attempted to connect")

    def test_explicit_commit_dry_run_and_replay(self):
        initial = batch("initial")
        advanced = batch("advanced", grade=10, scope="advanced", strand="same-strand")
        basic = batch("basic", grade=10, strand="same-strand")
        digest = self.approve(initial=initial)
        status, preview, err = self.call()
        self.assertEqual(status, 0, err)
        self.assertEqual(preview, dict(inserted_items=1, unchanged_items=0, approval_sha256=digest, committed=False))
        self.assertIsNone(self.state(initial))
        with Session(self.engine) as db:
            self.assertIsNone(db.scalar(select(Topic.id).where(Topic.name == "Synthetic topic: initial")))

        status, output, err = self.call(digest)
        self.assertEqual(status, 0, err)
        self.assertTrue(output["committed"])
        captured = self.state(initial)
        self.assertEqual(captured[0]["status"], "published")
        self.assertEqual(captured[1][0]["snapshot"]["approval"]["manifest_sha256"], digest)
        status, output, err = self.call(digest)
        self.assertEqual(status, 0, err)
        self.assertEqual((output["inserted_items"], output["unchanged_items"]), (0, 1))
        self.assertEqual(self.state(initial), captured)

        next_digest = self.approve(advanced=advanced, basic=basic, initial=initial)
        status, output, err = self.call(next_digest)
        self.assertEqual(status, 0, err)
        self.assertEqual((output["inserted_items"], output["unchanged_items"]), (2, 1))
        self.assertEqual(self.state(initial), captured)
        self.assertEqual(self.state(advanced)[3][0]["scope_code"], "advanced")
        self.assertEqual(self.state(basic)[3][0]["scope_code"], "basic")
        later = batch("later-publication", grade=10, strand="same-strand")
        status, output, err = self.call(self.approve(later=later))
        self.assertEqual(status, 0, err)
        self.assertEqual(output["inserted_items"], 1)
        self.assertEqual(self.state(basic)[3][0]["scope_code"], "basic")
        with Session(self.engine) as db:
            state = db.execute(select(Curriculum.code, Curriculum.status).order_by(Curriculum.code)).all()
            self.assertEqual(state, [("ru-ooo", "active"), ("ru-soo", "active")])

    def test_item_and_scope_collisions_roll_back_earlier_writes(self):
        old = batch("old")
        digest = self.approve(old=old)
        self.assertEqual(self.call(digest)[0], 0)
        exact = self.state(old)
        new = batch("first")
        changed = deepcopy(old)
        changed["items"][0]["question"]["correct_index"] = 2
        digest = self.approve(first=new, old=changed)
        status, _, error = self.call(digest)
        self.assertEqual(status, 1)
        self.assertIn("authored material", error)
        self.assertEqual(self.state(old), exact)
        self.assertIsNone(self.state(new))

        with Session(self.engine) as db:
            db.execute(insert(item_grades).values(**{**exact[3][0], "scope_code": "advanced"}))
            db.commit()
        digest = self.approve(first=new, old=old)
        status, _, error = self.call(digest)
        self.assertEqual(status, 1)
        self.assertIn("item grade or scope", error)
        self.assertIsNone(self.state(new))

    def test_draft_collision_and_inactive_program_never_publish(self):
        draft = batch("draft")
        digest = self.approve(draft=draft)
        self.assertEqual(self.call(digest)[0], 0)
        with Session(self.engine) as db:
            db.execute(update(items).where(items.c.external_id == draft["items"][0]["external_id"]).values(status="draft"))
            db.commit()
        old = self.state(draft)
        self.assertEqual(self.call(digest)[0], 1)
        self.assertEqual(self.state(draft), old)

        senior = batch("inactive", grade=11)
        digest = self.approve(senior=senior)
        with Session(self.engine) as db:
            db.execute(update(Curriculum).where(Curriculum.code == "ru-soo").values(status="draft"))
            db.commit()
        try:
            status, _, error = self.call(digest)
            self.assertEqual(status, 1)
            self.assertIn("required active curriculum", error)
            self.assertIsNone(self.state(senior))
        finally:
            with Session(self.engine) as db:
                db.execute(update(Curriculum).where(Curriculum.code == "ru-soo").values(status="active"))
                db.commit()

    def test_tampering_inapplicable_scope_or_nonlocal_target_never_connect(self):
        payload = batch("secured")
        digest = self.approve(secured=payload)
        self.assertEqual(self.call("0" * 64, factory=self.never_connect)[0], 1)
        with patch.dict(os.environ, {"APP_ENV": "prod"}):
            self.assertEqual(self.call(digest, factory=self.never_connect)[0], 1)
        target = self.packages / "secured.json"
        target.write_bytes(target.read_bytes() + b"\n")
        self.assertIn("digest mismatch", self.call(digest, factory=self.never_connect)[2])
        regional = batch("regional", subject="history", section="150.5.3.1")
        digest = self.approve(regional=regional)
        self.assertIn("local history", self.call(digest, factory=self.never_connect)[2])
        upper_regional = batch("upper-regional", subject="history", grade=11, section="121.4.2.2")
        digest = self.approve(upperregional=upper_regional)
        self.assertIn("local history", self.call(digest, factory=self.never_connect)[2])
        wrong_grade = batch("wrong-grade", grade=7, section="146.5.3.1")
        digest = self.approve(wronggrade=wrong_grade)
        self.assertIn("exact federal scope", self.call(digest, factory=self.never_connect)[2])
        custom = batch("local-geography", subject="geography", section="152.5")
        custom["source"]["url"] = "https://example.com/local-regional-program"
        digest = self.approve(custom=custom)
        self.assertIn("confirmed federal source", self.call(digest, factory=self.never_connect)[2])
        upper = batch("bad-scope", subject="russian", grade=10, scope="advanced", section="19.3")
        digest = self.approve(upper=upper)
        self.assertIn("no federal program", self.call(digest, factory=self.never_connect)[2])


if __name__ == "__main__":
    unittest.main(verbosity=2)
