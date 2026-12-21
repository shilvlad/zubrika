"""Authenticated open-practice HTTP test against a fresh disposable PostgreSQL."""
from contextlib import closing
from datetime import UTC, datetime, timedelta
from http.client import HTTPConnection
from pathlib import Path
import json as jsonlib
import os
import socket
from threading import Thread
from time import monotonic, sleep
import unittest
from urllib.parse import urlencode, urlsplit
from uuid import uuid4

import uvicorn
from sqlalchemy import create_engine, func, insert, select, update
from sqlalchemy.orm import Session

from app.db import database_url
from app.main import app
from app.modules.content.models import Curriculum, Subject
from app.modules.content.open_practice import practice
from app.modules.identity.api import COOKIE, database
from app.modules.identity.models import Account, Session as IdentitySession
from app.modules.identity.roles import audit, definitions, roles
from app.modules.identity.security import new_token, token_hash
from app.modules.learning.models import progress
from import_curriculum_editorial import assert_disposable

ORIGIN = "http://127.0.0.1:18080"
CATALOG = "/api/v1/catalog/open-practice"
ADMIN = "/api/v1/admin/open-practice"



class Response:
    def __init__(self, response):
        self.status_code = response.status
        self.headers = {key.lower(): value for key, value in response.getheaders()}
        self.content = response.read()
        self.text = self.content.decode("utf-8", errors="replace")

    def json(self):
        return jsonlib.loads(self.text)

def approval(slug, *, grade=7, scope="basic", subject="mathematics", **overrides):
    section = "147.5.2.1" if scope == "advanced" else "146.5.2.1"
    return dict(external_id=f"g{grade}-{subject}-{slug}", expected_version=0,
                subject=subject, grade=grade, scope=scope, curriculum_version="2026-08-19",
                kind="proof", verification="rubric", prompt="Условное открытое задание для теста.",
                rubric=["Пояснить ключевой шаг."], source_url="https://fgosreestr.edsoo.ru/educational-program/33",
                source_section=section, review_ref="synthetic review reference",
                confirmation="APPROVE-OPEN-PRACTICE") | overrides


class OpenPracticeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(database_url().set(port=int(os.getenv("OPEN_PRACTICE_TEST_PORT", "5432"))))
        def test_db():
            with Session(cls.engine) as db:
                yield db
        cls.prev_override = app.dependency_overrides.get(database)
        cls.addClassCleanup(cls.restore_dependencies)
        app.dependency_overrides[database] = test_db

        with Session(cls.engine) as db:
            assert_disposable(db)
            assert not db.scalar(select(func.count()).select_from(practice)), "reuse of populated DB denied"
            db.add(Curriculum(id=uuid4(), code="ru-ooo", version="2026-08-19", name="Synthetic active program",
                              source_url="https://fgosreestr.edsoo.ru/educational-program/33", status="active"))
            db.add(Curriculum(id=uuid4(), code="ru-soo", version="2026-08-19", name="Synthetic senior program",
                              source_url="https://fgosreestr.edsoo.ru/educational-program/34", status="active"))
            db.add(Subject(id=uuid4(), code="mathematics", name="Synthetic math", sort_order=20, status="published"))
            db.add(Subject(id=uuid4(), code="physics", name="Synthetic physics", sort_order=30, status="published"))
            db.add(Subject(id=uuid4(), code="geography", name="Synthetic geography", sort_order=40, status="published"))
            db.execute(insert(definitions).values(code="import-only-test", name="Import only",
                                                   permissions=["content.import"], system=False))
            cls.tokens = {}
            cls.account_ids = {}
            now = datetime.now(UTC)
            for name in ("student", "importer", "publisher", "revoked"):
                account = Account(id=uuid4(), email=f"{name}@example.com", status="active", email_verified_at=now)
                db.add(account)
                db.flush()
                if name in {"publisher", "importer"}:
                    role = "admin" if name == "publisher" else "import-only-test"
                    db.execute(insert(roles).values(account_id=account.id, role=role))
                token = new_token()
                cls.tokens[name] = token
                cls.account_ids[name] = account.id
                db.add(IdentitySession(token_hash=token_hash(token), account_id=account.id, expires_at=now + timedelta(hours=1),
                                       revoked_at=now if name == "revoked" else None))
            db.execute(insert(progress).values(user_id=cls.account_ids["student"], knowledge_item_id=uuid4(),
                version=3, semantic_revision=2, scheduler_state={"fixture": True}, scheduler_version="fixture",
                next_review_at=now + timedelta(days=1), updated_at=now))
            db.commit()

        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        cls.port = listener.getsockname()[1]
        cls.server = uvicorn.Server(uvicorn.Config(app, lifespan="on", access_log=False, log_level="error"))
        cls.worker = Thread(target=cls.server.run, kwargs={"sockets": [listener]}, daemon=True)
        cls.addClassCleanup(listener.close)
        cls.addClassCleanup(cls.stop_server)
        cls.worker.start()
        deadline = monotonic() + 5
        while not cls.server.started and cls.worker.is_alive() and monotonic() < deadline:
            sleep(0.01)
        if not cls.server.started:
            raise RuntimeError("local practice test server failed to start")

    @classmethod
    def stop_server(cls):
        cls.server.should_exit = True
        cls.worker.join(timeout=5)

    @classmethod
    def restore_dependencies(cls):
        if cls.prev_override is None:
            app.dependency_overrides.pop(database)
        else:
            app.dependency_overrides[database] = cls.prev_override
        cls.engine.dispose()

    def setUp(self):
        self.env = os.environ.get("AUTH_LOCAL_ORIGIN")
        os.environ["AUTH_LOCAL_ORIGIN"] = ORIGIN
        self.addCleanup(self.restore_env)

    def restore_env(self):
        if self.env is None:
            os.environ.pop("AUTH_LOCAL_ORIGIN", None)
        else:
            os.environ["AUTH_LOCAL_ORIGIN"] = self.env

    def request(self, method, path, *, who=None, origin=ORIGIN, params=None, json=None):
        headers = {"Host": urlsplit(ORIGIN).netloc}
        if origin is not None:
            headers["Origin"] = origin
        if who is not None:
            headers["Cookie"] = f"{COOKIE}={self.tokens[who]}"
        body = None
        if json is not None:
            headers["Content-Type"] = "application/json"
            body = jsonlib.dumps(json).encode("utf-8")
        if params:
            path += "?" + urlencode(params)
        with closing(HTTPConnection("127.0.0.1", self.port, timeout=5)) as connection:
            connection.request(method, path, body=body, headers=headers)
            return Response(connection.getresponse())

    def catalog(self, *, who="student", subject="mathematics", grade=7, scope="basic"):
        return self.request("GET", CATALOG, who=who, params=dict(subject=subject, grade=grade, scope=scope))

    def publish(self, payload, *, who="publisher", **kwargs):
        return self.request("POST", ADMIN + "/approve", who=who, json=payload, **kwargs)

    def test_01_default_empty_and_real_session_permission_gates(self):
        response = self.catalog()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), [])
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(self.catalog(who=None).status_code, 401)
        self.assertEqual(self.catalog(who="revoked").status_code, 401)
        payload = approval("auth")
        self.assertEqual(self.publish(payload, who=None).status_code, 401)
        self.assertEqual(self.publish(payload, who="student").status_code, 403)
        self.assertEqual(self.publish(payload, who="importer").status_code, 403)
        self.assertEqual(self.publish(payload, origin="https://unrelated.example").status_code, 403)
        self.assertEqual(self.publish(payload, origin=None).status_code, 403)
        self.assertEqual(self.catalog().json(), [])

    def test_02_approval_version_scope_withdrawal_and_progress(self):
        def progress_snapshot():
            with Session(self.engine) as db:
                return db.execute(select(progress)).mappings().one()
        snapshot = progress_snapshot()
        payload = approval("written")
        response = self.publish(payload)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["version"], 1)
        self.assertEqual(self.publish(payload).status_code, 409)
        self.assertEqual(self.publish(payload | {"expected_version": 1, "scope": "advanced",
                                                 "source_section": "147.5.2.1"}).status_code, 409)
        advanced = approval("profile", scope="advanced")
        response = self.publish(advanced)
        self.assertEqual(response.status_code, 200, response.text)
        basic_rows = self.catalog().json()
        self.assertEqual([x["id"] for x in basic_rows], [payload["external_id"]])
        self.assertEqual([x["id"] for x in self.catalog(scope="advanced").json()], [advanced["external_id"]])
        self.assertEqual(self.catalog(grade=8).json(), [])
        self.assertEqual(self.catalog(subject="history").json(), [])
        self.assertEqual(self.catalog(grade=10).json(), [])
        self.assertFalse(basic_rows[0]["automatic_check"])
        self.assertNotIn("review_ref", basic_rows[0])
        self.assertTrue({"decision_by", "student", "score", "completed"}.isdisjoint(basic_rows[0]))

        response = self.publish(payload | {"expected_version": 1, "prompt": "Исправленная версия задания."})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.catalog().json()[0]["version"], 2)
        task = f"{ADMIN}/{payload['external_id']}/withdraw"
        withdrawal = dict(expected_version=2, confirmation="WITHDRAW-OPEN-PRACTICE", review_ref="synthetic withdrawal")
        self.assertEqual(self.request("POST", task, who="student", json=withdrawal).status_code, 403)
        response = self.request("POST", task, who="publisher", json=withdrawal)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.catalog().json(), [])
        self.assertEqual(self.request("POST", task, who="publisher", json=withdrawal).status_code, 409)
        self.assertEqual(progress_snapshot(), snapshot)
        with Session(self.engine) as db:
            ledger = db.execute(select(practice.c.version, practice.c.state)
                .where(practice.c.external_id == payload["external_id"]).order_by(practice.c.version)).all()
            self.assertEqual(ledger, [(1, "approved"), (2, "approved"), (3, "withdrawn")])
            self.assertEqual(db.scalar(select(func.count()).select_from(audit)
                                       .where(audit.c.target == payload["external_id"])), 3)

    def test_03_no_implicit_promotion_or_automated_grading(self):
        lab = approval("measure", subject="physics", kind="lab",
                       prompt="Измерь длину листа обычной линейкой.", source_section="153.3")
        response = self.publish(lab)
        self.assertEqual(response.status_code, 422, response.text)
        for payload in (
            approval("confirm", confirmation="no"),
            approval("source", source_url="https://example.com/draft"),
            approval("region", subject="history", source_section="150.5.3.1"),
            approval("wrong-program", curriculum_version="old",),
            approval("draft") | {"stage": "editorial-draft-not-an-import-package"},
        ):
            response = self.publish(payload)
            self.assertIn(response.status_code, {409, 422}, response.text)

        response = self.publish(lab | {"verification": "teacher-observation"})
        self.assertEqual(response.status_code, 200, response.text)
        published = self.catalog(subject="physics").json()[0]
        self.assertEqual(published["verification"], "teacher-observation")
        self.assertFalse(published["automatic_check"])
        self.assertEqual(self.request("POST", CATALOG, who="student", json={"answer": "test"}).status_code, 405)
        with Session(self.engine) as db:
            db.execute(update(Curriculum).where(Curriculum.code == "ru-ooo").values(status="archived"))
            db.commit()
        try:
            self.assertEqual(self.catalog(subject="physics").json(), [])
        finally:
            with Session(self.engine) as db:
                db.execute(update(Curriculum).where(Curriculum.code == "ru-ooo").values(status="active"))
                db.commit()


    def test_04_exact_section_and_regional_exclusion(self):
        target = approval("wrong-grade", source_section="146.5.3.1")
        response = self.publish(target)
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(self.publish(approval("wrong-profile", scope="advanced",
                                               source_section="146.5.2.1")).status_code, 422)
        for slug, section in (("local", "121.3.3"), ("mixed-parent", "121.3.4"),
                              ("local-advanced", "122.6.2.2.6")):
            scope = "advanced" if slug == "local-advanced" else "basic"
            payload = approval(slug, subject="history", grade=10, scope=scope,
                               source_url="https://fgosreestr.edsoo.ru/educational-program/34", source_section=section)
            response = self.publish(payload)
            self.assertEqual(response.status_code, 422, response.text)

        valid = approval("federal-neighbor", subject="history", grade=10,
                         source_url="https://fgosreestr.edsoo.ru/educational-program/34", source_section="121.3.4.2")
        response = self.publish(valid)
        self.assertEqual(response.status_code, 200, response.text)
        rows = self.catalog(subject="history", grade=10).json()
        self.assertEqual([x["id"] for x in rows], [valid["external_id"]])


    def test_05_opt_in_open_practice_only_scope(self):
        def scopes(include=None):
            params = {"subject": "mathematics", "grade": 9}
            if include is not None:
                params["include_open_practice"] = str(include).lower()
            response = self.request("GET", "/api/v1/catalog/scopes", who="student", params=params)
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()

        self.assertEqual([x["code"] for x in scopes(True)], ["basic"])
        payload = approval("open-only-profile", grade=9, scope="advanced", source_section="147.5.4.1")
        response = self.publish(payload)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual([x["code"] for x in scopes()], ["basic"])
        self.assertEqual([x["code"] for x in scopes(False)], ["basic"])
        self.assertEqual(scopes(True)[1], {"code": "advanced", "name": "Углублённая программа",
                                          "open_practice_only": True})
        path = f"{ADMIN}/{payload['external_id']}/withdraw"
        response = self.request("POST", path, who="publisher", json={
            "expected_version": 1, "confirmation": "WITHDRAW-OPEN-PRACTICE", "review_ref": "test withdrawal"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual([x["code"] for x in scopes(True)], ["basic"])


    def test_06_only_approved_prompt_version_can_download_packaged_assets(self):
        rows = jsonlib.loads((Path(__file__).resolve().parents[2] /
            "docs/content/federal-curriculum/full/practice-drafts.json").read_text())["items"]
        by_id = {row["id"]: row for row in rows}
        name = "worksheet-1914-1923.pdf"
        path = f"{CATALOG}/assets/"
        row = by_id["g10-history-practice-post-imperial-continental-map"]
        payload = approval("history-worksheet", subject="history", grade=10, kind=row["kind"],
                           external_id=row["id"], prompt=row["prompt"], rubric=row["rubric"],
                           source_url="https://fgosreestr.edsoo.ru/api/files/foop/34",
                           source_section=row["section"])
        self.assertEqual(self.request("GET", path + name).status_code, 401)
        self.assertEqual(self.request("GET", path + name, who="revoked").status_code, 401)
        self.assertEqual(self.request("GET", path + name, who="student").status_code, 404)
        for missing in ("sources-and-key.md", "worksheet-1914-1923.svg", "%2e%2e%2fworksheet-1914-1923.pdf"):
            self.assertIn(self.request("GET", path + missing, who="student").status_code, {400, 404})
        notice = self.request("GET", path + "worksheet-1914-1923-attribution.txt")
        self.assertEqual(notice.status_code, 200, notice.text)
        self.assertIn("CC BY-SA 3.0", notice.text)
        self.assertNotIn("Ключ", notice.text)

        # Approval of a different exact prompt with the same stable identity is insufficient.
        response = self.publish(payload | {"prompt": "Прежняя редакция без ученического листа."})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.request("GET", path + name, who="student").status_code, 404)
        response = self.publish(payload | {"expected_version": 1})
        self.assertEqual(response.status_code, 200, response.text)
        listed = self.catalog(subject="history", grade=10).json()
        exact = next(item for item in listed if item["id"] == payload["external_id"])
        self.assertEqual(exact["attachments"], [path + name])
        self.assertTrue(all(not item["attachments"] for item in listed if item is not exact))

        asset = self.request("GET", path + name, who="student", origin=None)
        self.assertEqual(asset.status_code, 200, asset.text[:100])
        self.assertEqual(asset.headers["content-type"], "application/pdf")
        self.assertIn("attachment", asset.headers["content-disposition"])
        self.assertEqual(asset.headers["cache-control"], "no-store")
        self.assertEqual(asset.headers["x-content-type-options"], "nosniff")
        self.assertIn("sandbox", asset.headers["content-security-policy"])
        self.assertTrue(asset.content.startswith(b"%PDF-"))
        self.assertEqual(self.request("GET", path + name, who=None).status_code, 401)

        # Protect the download independently of the link payload, even if a stored row is faulty.
        def change_scope_section(**values):
            with Session(self.engine) as db:
                db.execute(update(practice).where(practice.c.external_id == row["id"],
                                                 practice.c.version == 2).values(**values))
                db.commit()

        try:
            change_scope_section(source_section="121.3.4.2")
            self.assertEqual(self.request("GET", path + name, who="student").status_code, 404)
            change_scope_section(source_section=row["section"], scope_code="advanced")
            self.assertEqual(self.request("GET", path + name, who="student").status_code, 404)
        finally:
            change_scope_section(source_section=row["section"], scope_code="basic")

        response = self.request("POST", f"{ADMIN}/{row['id']}/withdraw", who="publisher", json={
            "expected_version": 2, "confirmation": "WITHDRAW-OPEN-PRACTICE", "review_ref": "test withdrawal"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.request("GET", path + name, who="student").status_code, 404)
        self.assertNotIn(row["id"], [item["id"] for item in self.catalog(subject="history", grade=10).json()])

    def test_07_approved_scaled_svg_is_download_not_inline(self):
        rows = jsonlib.loads((Path(__file__).resolve().parents[2] /
            "docs/content/federal-curriculum/full/practice-drafts.json").read_text())["items"]
        row = next(item for item in rows if item["id"] == "g7-physics-advanced-practice-content-pixel-grain-repeats")
        payload = approval("scaled-spots", subject="physics", kind=row["kind"], scope=row["level"],
                           external_id=row["id"], prompt=row["prompt"], rubric=row["rubric"],
                           source_section=row["section"])
        response = self.publish(payload)
        self.assertEqual(response.status_code, 200, response.text)
        path = CATALOG + "/assets/scaled-paper-spots.svg"
        catalog = self.catalog(subject="physics", scope="advanced").json()
        self.assertEqual(next(item for item in catalog if item["id"] == row["id"])["attachments"], [path])
        svg = self.request("GET", path, who="student")
        self.assertEqual(svg.status_code, 200, svg.text)
        self.assertEqual(svg.headers["content-type"], "image/svg+xml")
        self.assertIn("attachment", svg.headers["content-disposition"])
        self.assertTrue(svg.content.startswith(b"<svg"))
        self.assertEqual(self.request("GET", CATALOG + "/assets/physics-grade8-iv-curves.svg",
                                      who="student").status_code, 404)


    def test_08_approved_gis_data_is_exact_download(self):
        rows = jsonlib.loads((Path(__file__).resolve().parents[2] /
            "docs/content/federal-curriculum/full/practice-drafts.json").read_text())["items"]
        row = next(item for item in rows if item["id"] == "g10-geography-advanced-practice-overlay-area-and-category")
        path = CATALOG + "/assets/europe-cities-ne.geojson"
        self.assertEqual(self.request("GET", path, who="student").status_code, 404)
        payload = approval("city-data", grade=row["grade"], subject=row["subject"], kind=row["kind"],
                           scope=row["level"], external_id=row["id"], prompt=row["prompt"],
                           rubric=row["rubric"], source_section=row["section"],
                           source_url="https://fgosreestr.edsoo.ru/educational-program/34")
        response = self.publish(payload)
        self.assertEqual(response.status_code, 200, response.text)
        listed = self.catalog(subject="geography", grade=10, scope="advanced").json()
        self.assertEqual(next(item for item in listed if item["id"] == row["id"])["attachments"], [path])
        self.assertNotIn(row["id"], [item["id"] for item in self.catalog(subject="geography", grade=10).json()])
        self.assertEqual(self.request("GET", path, who=None).status_code, 401)
        asset = self.request("GET", path, who="student")
        self.assertEqual(asset.status_code, 200, asset.text)
        self.assertEqual(asset.headers["content-type"], "application/geo+json")
        self.assertEqual(asset.headers["x-content-type-options"], "nosniff")
        self.assertIn("attachment", asset.headers["content-disposition"])
        feature_collection = asset.json()
        self.assertEqual(feature_collection["type"], "FeatureCollection")
        self.assertEqual(len(feature_collection["features"]), 6)
        self.assertEqual({f["geometry"]["type"] for f in feature_collection["features"]}, {"Point"})
        self.assertEqual(len({f["properties"]["city"] for f in feature_collection["features"]}), 6)


    def test_09_approved_ethnicity_map_is_an_empty_contour_download(self):
        rows = jsonlib.loads((Path(__file__).resolve().parents[2] /
            "docs/content/federal-curriculum/full/practice-drafts.json").read_text())["items"]
        row = next(item for item in rows if item["id"] == "g8-geography-practice-titular-ethnos-classed-grid")
        path = CATALOG + "/assets/ethnicity-contours.svg"
        self.assertEqual(self.request("GET", path, who="student").status_code, 404)
        payload = approval("ethnicity-contour", grade=row["grade"], subject=row["subject"], kind=row["kind"],
                           scope=row["level"], external_id=row["id"], prompt=row["prompt"],
                           rubric=row["rubric"], source_section=row["section"])
        response = self.publish(payload)
        self.assertEqual(response.status_code, 200, response.text)
        listed = self.catalog(subject="geography", grade=8).json()
        self.assertEqual(next(item for item in listed if item["id"] == row["id"])["attachments"], [path])
        self.assertEqual(self.request("GET", path, who=None).status_code, 401)
        asset = self.request("GET", path, who="student")
        self.assertEqual(asset.status_code, 200, asset.text[:100])
        self.assertEqual(asset.headers["content-type"], "image/svg+xml")
        self.assertIn("attachment", asset.headers["content-disposition"])
        self.assertIn("sandbox", asset.headers["content-security-policy"])
        self.assertIn("Ненецкий", asset.text)
        self.assertNotIn("16,2%", asset.text)
        self.assertNotIn("<script", asset.text.lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
