"""Stable audience codes for curriculum-to-grade associations."""
import re

BASIC_SCOPE = "basic"
ADVANCED_SCOPE = "advanced"
SHARED_SCOPE = "shared"
SCOPE_LENGTH = 64
REGIONAL_PATTERN = r"^region-[a-z0-9]+(-[a-z0-9]+)*$"
SCOPE_CHECK_SQL = (
    "scope_code IN ('basic', 'advanced', 'shared') "
    f"OR scope_code ~ '{REGIONAL_PATTERN}'"
)


def valid_scope_code(value: str) -> bool:
    return len(value) <= SCOPE_LENGTH and (
        value in {BASIC_SCOPE, ADVANCED_SCOPE, SHARED_SCOPE}
        or re.fullmatch(REGIONAL_PATTERN, value) is not None
    )


def audience_codes(subject: str, grade: int, scope: str) -> tuple[str, ...]:
    """A selected program sees its own links plus deliberately shared federal links."""
    if scope == BASIC_SCOPE:
        return BASIC_SCOPE, SHARED_SCOPE
    if scope == ADVANCED_SCOPE and (
        (subject in {"mathematics", "physics"} and 7 <= grade <= 11)
        or (subject in {"history", "geography"} and 10 <= grade <= 11)
    ):
        return ADVANCED_SCOPE, SHARED_SCOPE
    if (
        scope.startswith("region-") and valid_scope_code(scope)
        and subject == "history" and grade in {5, 6, 7, 10, 11}
    ):
        # Regional courses are selected separately; no other region is inherited.
        return (scope,)
    raise ValueError("Invalid curriculum scope for subject and grade")
