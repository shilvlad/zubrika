"""Conservative CI routing: only explicitly allowed editorial changes use the fast path."""
import os
import re
import subprocess

CONTENT = re.compile(r"data/history/grade7/(?:world|russia)/chapter[1-3]/(?:curriculum|topics|topic_grades|sources|events|terms|items|item_grades|item_topics|item_sources)\.csv")
REVIEW = re.compile(r"data/history/grade7/(?:world/chapter[1-3]/|russia/chapter[1-3]/)?(?:atomic_review|coverage_review|federal_review_inventory|retired_duplicates)\.json")

def classify(paths):
    if paths and all(CONTENT.fullmatch(p) or REVIEW.fullmatch(p) for p in paths):
        return "content"
    return "full"

def main():
    event = os.environ.get("EVENT_NAME")
    base = os.environ.get("BASE_SHA", "")
    head = os.environ.get("HEAD_SHA", "")
    route = "full"
    verify_fast_path = True
    if event in {"push", "pull_request"} and all(re.fullmatch(r"[0-9a-f]{40}", x) and int(x, 16) for x in (base, head)):
        try:
            # Disable rename detection so both old and new paths are classified.
            diff = subprocess.check_output(["git", "diff", "--no-renames", "--name-only", "-z", base, head])
            paths = [p.decode("utf-8") for p in diff.split(b"\0") if p]
            route = classify(paths)
            verify_fast_path = any(p.startswith((".github/workflows/", "deploy/scripts/")) for p in paths)
        except (subprocess.CalledProcessError, UnicodeError):
            pass
    print("CI route:", route)
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("route=" + route, file=out)
        print("verify_fast_path=" + str(verify_fast_path).lower(), file=out)

if __name__ == "__main__":
    main()
