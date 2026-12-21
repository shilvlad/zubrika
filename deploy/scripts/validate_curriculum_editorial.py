"""Check editorial draft structure only; never imports or publishes content."""
import argparse
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

DRAFT_STAGE = "editorial-draft-not-an-import-package"
DEFAULT_DIR = Path(__file__).resolve().parents[2] / "docs/content/federal-curriculum/editorial"
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
SECTION = r"[1-9][0-9]*(?:\([1-9][0-9]*\))?(?:\.[0-9]+(?:\([1-9][0-9]*\))?)*"


class ValidationError(ValueError):
    pass


def require(condition, where, message):
    if not condition:
        raise ValidationError(f"{where}: {message}")


def obj(value, required, where, optional=()):
    require(isinstance(value, dict), where, "expected object")
    missing, extra = set(required) - value.keys(), value.keys() - set(required) - set(optional)
    require(not missing and not extra, where, f"missing {sorted(missing)}; unexpected {sorted(extra)}")


def string(value, where, limit=2000):
    require(isinstance(value, str) and value.strip() and len(value) <= limit
            and not any(unicodedata.category(c) in {"Cc", "Cs"} and c not in "\t\r\n" for c in value),
            where, f"expected nonblank text, at most {limit} characters, without binary controls")
    return value


def matching(value, pattern, where, limit=128):
    require(re.fullmatch(pattern, string(value, where, limit)), where, f"does not match {pattern}")
    return value


def https_url(value, where):
    value = string(value, where)
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError as exc:
        raise ValidationError(f"{where}: invalid URL") from exc
    require(parts.scheme == "https" and parts.hostname and parts.username is None
            and parts.password is None and port != 0 and not any(c.isspace() or c == "\\" for c in value),
            where, "expected HTTPS source URL without credentials or whitespace")


def normalize_option(value):
    return " ".join(unicodedata.normalize("NFKC", value).replace("−", "-").casefold().split())


def validate_batch(batch, where, seen):
    obj(batch, ("schema_version", "stage", "grade", "subject", "strand", "level", "school_year", "source", "items"), where, ("topic_title",))
    require(type(batch["schema_version"]) is int and batch["schema_version"] == 1, where, "schema_version must be integer 1")
    require(batch["stage"] == DRAFT_STAGE, where, "expected editorial draft stage")
    grade = batch["grade"]
    require(type(grade) is int and 5 <= grade <= 11, where, "grade must be integer 5–11")
    subject = matching(batch["subject"], SLUG, f"{where}.subject", 64)
    matching(batch["strand"], SLUG, f"{where}.strand", 64)
    if "topic_title" in batch:
        string(batch["topic_title"], f"{where}.topic_title", 200)
    require(batch["level"] in ("basic", "advanced"), where, "level must be basic or advanced")
    year = matching(batch["school_year"], r"20[0-9]{2}/[0-9]{2}", f"{where}.school_year", 7)
    require((int(year[:4]) + 1) % 100 == int(year[5:]), where, "expected consecutive school_year")
    source = batch["source"]
    obj(source, ("url", "sections"), f"{where}.source", ("supporting_pages",))
    for key in ("url", "supporting_pages"):
        if key in source:
            https_url(source[key], f"{where}.source.{key}")
    sections = source["sections"]
    require(isinstance(sections, list) and sections, where, "expected source sections")
    for section in sections:
        matching(section, SECTION, f"{where}.source.sections", 64)
    require(len(set(sections)) == len(sections), where, "duplicate source section")
    items = batch["items"]
    require(isinstance(items, list) and items, where, "expected nonempty items")
    for i, item in enumerate(items):
        loc = f"{where}.items[{i}]"
        obj(item, ("external_id", "card", "question"), loc)
        identifier = matching(item["external_id"], SLUG, f"{loc}.external_id")
        require(identifier.startswith(f"g{grade}-{subject}-"), loc, "wrong grade/subject ID namespace")
        require(identifier not in seen, loc, f"duplicate external_id {identifier}; first at {seen.get(identifier)}")
        seen[identifier] = loc
        card, q = item["card"], item["question"]
        obj(card, ("title", "definition"), f"{loc}.card")
        string(card["title"], f"{loc}.card.title", 200)
        string(card["definition"], f"{loc}.card.definition")
        obj(q, ("prompt", "options", "correct_index", "explanation"), f"{loc}.question")
        for key in ("prompt", "explanation"):
            string(q[key], f"{loc}.question.{key}")
        options = q["options"]
        require(isinstance(options, list) and len(options) == 4, loc, "expected four options")
        normalized = [normalize_option(string(o, f"{loc}.question.options[{j}]")) for j, o in enumerate(options)]
        require(len(set(normalized)) == 4, loc, "expected four distinct normalized options")
        answer = q["correct_index"]
        require(type(answer) is int and 0 <= answer <= 3, loc, "correct_index must be zero-based integer in 0–3")
    return len(items)


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "JSON", f"duplicate key {key!r}")
        result[key] = value
    return result


def read_batch(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    except (OSError, ValueError) as exc:
        raise ValidationError(f"{path}: {exc}") from exc


def validate_directory(directory):
    require(directory.is_dir(), directory, "expected editorial directory")
    paths = sorted(directory.glob("*.json"))
    require(paths, directory, "expected at least one .json batch")
    seen = {}
    return len(paths), sum(validate_batch(read_batch(p), str(p), seen) for p in paths)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=DEFAULT_DIR)
    try:
        files, items = validate_directory(parser.parse_args(argv).directory)
    except ValidationError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Editorial draft structure OK: {files} batch(es), {items} item(s); no import attempted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
