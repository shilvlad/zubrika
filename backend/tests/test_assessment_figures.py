"""Code-only tests; no database, test dependencies or web server required."""
import json
import unittest
from copy import deepcopy
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import HTTPException

from app.modules.assessment import api, figures


class FiguresTest(unittest.TestCase):
    def setUp(self):
        uid, sid, qid = [uuid4() for _ in range(3)]
        self.uid, self.sid, self.qid = uid,sid,qid
        self.request = SimpleNamespace(headers={})
        self.pin, self.blob = next(iter(figures.approved().values()))
        self.manual = {"prompt":"описание", "options":["а","б","в","г"], "correct_index":1, "explanation":"пояснение"}
        pin = dict(self.pin, prompt_sha256=sha256(self.manual["prompt"].encode()).hexdigest(),
                   manual_sha256=figures.digest_question(self.manual))
        self.pin = pin
        self.q = dict(id=str(qid),knowledge_item_id=str(uuid4()),semantic_revision=2,direction="manual",
                      prompt=self.manual["prompt"],options=self.manual["options"],correct_index=1,
                      explanation="пояснение",curriculum_scope=pin["level"],
                      closed_figure=dict(external_id=pin["external_id"],asset_sha256=pin["asset_sha256"]))
        self.future = dict(self.q,id=str(uuid4()))
        self.row = dict(id=sid,mode="exam",status="active",subject=pin["subject"],grade=pin["grade"],
                        topic=None,questions=[self.q,self.future],answers={},score=None,version=0)
        self.catalog_row = dict(external_id=pin["external_id"],semantic_revision=2,manual_question=self.manual)
        for obj, name, response in [
            (figures,"approved",{(pin["subject"],pin["grade"],pin["level"],pin["external_id"]):(pin,self.blob)}),
            (figures,"catalog_items",[self.catalog_row]),
            (api,"require_account",SimpleNamespace(id=uid)),
            (api,"owner_row",self.row),
        ]:
            handle=patch.object(obj,name,return_value=response); self.addCleanup(handle.stop); handle.start()

    def route(self, qid=None):
        return api.assessment_figure(self.sid,qid or self.qid,self.request,Mock())

    def test_bind_grade_five_only_for_exact_basic_math_pin(self):
        item_id = uuid4()
        external_id = "g5-math-figure-fixture"
        pin = {**self.pin, "external_id": external_id, "grade": 5}
        figures.approved.return_value = {("mathematics", 5, "basic", external_id): (pin, self.blob)}
        figures.catalog_items.return_value = [{**self.catalog_row, "external_id": external_id}]
        q = {k: v for k, v in self.q.items() if k != "closed_figure"}
        q["knowledge_item_id"] = str(item_id)
        targets = [{"id": item_id, "external_id": external_id}]
        for subject, grade, scope in (("geography", 5, "basic"), ("mathematics", 5, "advanced"),
                                      ("mathematics", 4, "basic"), ("mathematics", 9, "basic"),
                                      ("mathematics", 6, "basic")):
            with self.subTest(subject=subject, grade=grade, scope=scope):
                figures.bind_figures(Mock(), [q], targets, subject, grade, scope)
                self.assertNotIn("closed_figure", q)
        figures.catalog_items.assert_not_called()
        figures.bind_figures(Mock(), [q], targets, "mathematics", 5, "basic")
        self.assertEqual(q["closed_figure"], {"external_id": external_id, "asset_sha256": pin["asset_sha256"]})
        figures.catalog_items.assert_called_once_with(unittest.mock.ANY,"mathematics",5,None,1,0,
                                                      internal=True,scope="basic",require_scope=True,item_id=item_id)
        current = {**self.row, "grade": 5, "questions": [q]}
        self.assertEqual(figures.figure_response(Mock(), current, str(q["id"])).body, self.blob)
        figures.catalog_items.return_value = []
        self.assertEqual(figures.figure_response(Mock(), current, str(q["id"])).status_code, 404)

    def test_owner_current_only_no_keys_or_internal_metadata(self):
        data = api.view(self.row)
        self.assertIn("figure",data["question"])
        self.assertNotIn("correct_index",data["question"])
        self.assertNotIn("closed_figure",data["question"])
        self.assertNotIn(str(self.future["id"]),str(data))
        hit=self.route()
        self.assertEqual(hit.status_code,200)
        self.assertEqual(hit.body,self.blob)
        self.assertEqual(hit.headers["cross-origin-resource-policy"],"same-origin")
        self.assertIn("no-store",hit.headers["cache-control"])
        self.assertIn("sandbox",hit.headers["content-security-policy"])
        self.assertEqual(self.route(api.UUID(self.future["id"])).status_code,404)
        api.owner_row.assert_called_with(unittest.mock.ANY,self.uid,self.sid)
        figures.catalog_items.assert_called_with(unittest.mock.ANY,self.row["subject"],self.row["grade"],None,1,0,
                                                  internal=True,scope=self.pin["level"],require_scope=True,
                                                  item_id=api.UUID(self.q["knowledge_item_id"]))

    def test_owner_finished_exam_only(self):
        self.row["answers"][self.q["id"]]=1
        self.assertEqual(self.route().status_code,404)
        self.assertEqual(self.route(api.UUID(self.future["id"])).status_code,200)
        self.row["answers"][self.future["id"]]=1
        self.row["status"]="completed"
        self.assertEqual(self.route().status_code,200)
        self.assertIn("figure",api.view(self.row)["result"][0])
        self.row["status"]="abandoned"
        self.assertEqual(self.route().status_code,404)
        self.assertIsNone(api.view(self.row)["result"])

    def test_training_same_question_feedback_no_historical_reopen(self):
        self.row["mode"]="training"
        self.row["questions"]=[self.q]
        self.row["answers"][self.q["id"]]=1
        self.assertEqual(self.route().status_code,200)
        self.assertIn("figure",api.view(self.row)["feedback"])
        self.row["questions"]=[self.future]
        self.assertEqual(self.route().status_code,404)
        self.row["status"]="completed"
        self.assertEqual(self.route(api.UUID(self.future["id"])).status_code,404)

    def test_denial_cross_account_anonymous_and_cross_origin(self):
        api.owner_row.side_effect=HTTPException(404)
        self.assertEqual(self.route().status_code,404)
        api.require_account.side_effect=HTTPException(401)
        self.assertEqual(self.route().status_code,404)
        self.request.headers["Sec-Fetch-Site"]="same-site"
        api.require_account.reset_mock()
        self.assertEqual(self.route().status_code,404)
        api.require_account.assert_not_called()

    def test_failed_pin_or_current_catalog_revokes(self):
        figures.catalog_items.return_value=[]
        self.assertEqual(self.route().status_code,404)
        figures.catalog_items.return_value=[{**self.catalog_row,"semantic_revision":3}]
        self.assertEqual(self.route().status_code,404)
        figures.catalog_items.return_value=[{**self.catalog_row,"manual_question":{**self.manual,"prompt":"другой"}}]
        self.assertEqual(self.route().status_code,404)
        self.q["closed_figure"]["asset_sha256"]="0"*64
        self.assertEqual(self.route().status_code,404)

    def test_public_view_without_asset_retains_shape(self):
        old=deepcopy(self.q)
        del old["closed_figure"]
        self.row["questions"]=[old]
        self.assertEqual(api.view(self.row)["question"],api.public_question(old))
        self.assertEqual(self.route().status_code,404)


class SVGTest(unittest.TestCase):
    def test_exact_packaged_files_are_passive(self):
        declared = json.loads((figures.DIR / "manifest.json").read_text(encoding="utf-8"))
        expected = {(p["subject"],p["grade"],p["level"],p["external_id"]) for p in declared}
        self.assertTrue(expected)
        self.assertEqual(len(declared),len(expected))
        self.assertEqual(set(figures.approved()),expected)
        for pin,blob in figures.approved().values():
            self.assertTrue(figures.inert_svg(blob))
            self.assertEqual(sha256(blob).hexdigest(),pin["asset_sha256"])

    def test_reject_active_or_external_xml(self):
        for element in (
            '<script>text</script>',
            '<use href="remote"/>',
            '<path d="M1 1" onclick="text"/>',
            '<path d="M1 1" fill="url(remote)"/>',
            '<foreignObject/>',
            '<style>text</style>',
            '<?xml-stylesheet href="remote"?>',
            '<text>&amp;</text>',
        ):
            with self.subTest(element=element):
                self.assertFalse(figures.inert_svg(('<svg xmlns="http://www.w3.org/2000/svg">'+element+'</svg>').encode()))


if __name__ == "__main__":
    unittest.main()
