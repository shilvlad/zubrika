"""Immutable local illustrations for a closed assessment; never resolve a client path."""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re
from uuid import UUID
from xml.etree import ElementTree as ET

from fastapi import Response

from app.modules.content.scope import BASIC_SCOPE
from app.modules.content.service import catalog_items

DIR = Path(__file__).with_name("closed_figures")
ASSET_HEADERS = {
    "Cache-Control": "private, no-store",
    "Content-Security-Policy": "sandbox; default-src 'none'; script-src 'none'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
    "Content-Disposition": "inline",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}
NS = "{http://www.w3.org/2000/svg}"
TAGS = frozenset({"svg", "title", "desc", "g", "path", "circle", "ellipse", "rect", "text"})
NUM = frozenset({"x", "y", "cx", "cy", "rx", "ry", "r", "width", "height", "stroke-width", "font-size", "viewBox", "stroke-dasharray"})
LITERAL = {
    "fill": r"(?:none|white|#[0-9A-Fa-f]{6})",
    "stroke": r"(?:none|#[0-9A-Fa-f]{6})",
    "stroke-linejoin": r"round",
    "font-family": r"sans-serif",
    "role": r"img",
    "aria-labelledby": r"t d",
    "id": r"[td]",
    "d": r"[MmLlHhVvCcSsQqTtAaZz0-9., +\-\s]+",
}


def inert_svg(blob):
    # No entities, declarations, processing instructions, CSS, foreign/link namespaces
    # or external references; then explicitly whitelist the passive SVG subset used here.
    if len(blob) > 40_000 or b"<!" in blob or b"<?" in blob or b"&" in blob:
        return False
    try:
        root = ET.fromstring(blob.decode("utf-8"))
    except (ValueError, ET.ParseError):
        return False
    if root.tag != NS + "svg":
        return False
    for node in root.iter():
        if not node.tag.startswith(NS) or node.tag[len(NS):] not in TAGS:
            return False
        for key, value in node.attrib.items():
            rule = r"[0-9., +\-\s]+" if key in NUM else LITERAL.get(key)
            if not rule or not re.fullmatch(rule, value):
                return False
    return True


def digest_question(question):
    return sha256(json.dumps(question, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


@lru_cache(maxsize=1)
def approved():
    """Only deployment-packaged bytes. An invalid pin never becomes a usable fallback."""
    manifest = json.loads((DIR / "manifest.json").read_text(encoding="utf-8"))
    result = {}
    seen = set()
    for pin in manifest:
        name, ext = pin["file"], pin["external_id"]
        key = (pin["subject"], pin["grade"], pin["level"], ext)
        if key in seen or not re.fullmatch(r"[a-z0-9-]+\.svg", name):
            raise RuntimeError("Invalid closed figure allowlist")
        seen.add(key)
        try:
            blob = (DIR / name).read_bytes()
        except OSError:
            continue
        if sha256(blob).hexdigest() == pin["asset_sha256"] and inert_svg(blob):
            result[key] = (pin, blob)
    return result


def catalog_binding(db, q, subject, grade, scope, external_id):
    bundle = approved().get((subject, grade, scope, external_id))
    if not bundle or q.get("direction") != "manual":
        return None
    pin, _ = bundle
    if not isinstance(q.get("prompt"), str) or sha256(q["prompt"].encode()).hexdigest() != pin["prompt_sha256"]:
        return None
    try:
        item_id = UUID(q["knowledge_item_id"])
    except (KeyError, ValueError, TypeError, AttributeError):
        return None
    # Reuse the published, nonquarantined, visible-topic, sourced active-curriculum
    # catalog query, restricted to this internal item and this exact grade/scope.
    rows = catalog_items(db, subject, grade, None, 1, 0, internal=True,
                         scope=scope, require_scope=True, item_id=item_id)
    if not rows:
        return None
    row = rows[0]
    manual = row.get("manual_question")
    if (row["external_id"] != external_id or row["semantic_revision"] != q["semantic_revision"]
        or not isinstance(manual, dict) or digest_question(manual) != pin["manual_sha256"]):
        return None
    return bundle


def bind_figures(db, questions, targets, subject, grade, scope):
    if (subject, scope) != ("mathematics", BASIC_SCOPE) or grade not in {5, 6, 7, 8}:
        return
    by_id = {str(r["id"]): r["external_id"] for r in targets if "external_id" in r}
    for q in questions:
        ext = by_id.get(q["knowledge_item_id"])
        bundle = catalog_binding(db, q, subject, grade, scope, ext)
        if bundle:
            pin, _ = bundle
            q["closed_figure"] = {"external_id": ext, "asset_sha256": pin["asset_sha256"]}


def snapshot_binding(row, q):
    binding = q.get("closed_figure")
    if not isinstance(binding, dict):
        return None
    ext = binding.get("external_id")
    scope = q.get("curriculum_scope")
    bundle = approved().get((row["subject"], row["grade"], scope, ext))
    if not bundle or bundle[0]["asset_sha256"] != binding.get("asset_sha256"):
        return None
    return bundle


def figure_view(row, q):
    bundle = snapshot_binding(row, q)
    if bundle:
        pin, _ = bundle
        return {"figure": {"src": f"/api/v1/assessment/sessions/{row['id']}/questions/{q['id']}/figure",
                           "alt": pin["alt"]}}
    return {}


def eligible_question(row, qid):
    qs, answers = row["questions"], row["answers"]
    if row["status"] == "active":
        if row["mode"] == "training":
            return qs[-1] if qs and qs[-1]["id"] == qid else None
        if row["mode"] == "exam":
            current = next((q for q in qs if q["id"] not in answers), None)
            return current if current and current["id"] == qid else None
    if row["status"] == "completed" and row["mode"] == "exam" and qid in answers:
        return next((q for q in qs if q["id"] == qid), None)
    return None


def figure_response(db, row, qid):
    q = eligible_question(row, qid)
    if q is None or not snapshot_binding(row, q):
        return Response(status_code=404, headers=ASSET_HEADERS)
    ext = q["closed_figure"]["external_id"]
    bound = catalog_binding(db, q, row["subject"], row["grade"], q["curriculum_scope"], ext)
    if not bound:
        return Response(status_code=404, headers=ASSET_HEADERS)
    return Response(content=bound[1], media_type="image/svg+xml", headers=ASSET_HEADERS)
