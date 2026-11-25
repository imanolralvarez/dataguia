"""Rules that no recommendation can break, whatever the model says. Pure functions."""

from collections.abc import Sequence

from dataguia.agent.models import ASK_USER, LEAVE, NO, YES, Evidence
from dataguia.validation import FindingCode, FixId

# These change what the data says about people or stock, and no number in the file tells
# which one is right.
ONLY_THE_USER_KNOWS = frozenset(
    {
        (FindingCode.TEXT_SIMILAR, FixId.UNIFY),
        (FindingCode.NEGATIVE_STOCK, FixId.MAKE_POSITIVE),
    }
)

# Both readings fit the values, so measuring can't tell them apart.
AMBIGUOUS = frozenset({FindingCode.DATE_AMBIGUOUS, FindingCode.NUMBER_MIXED_FORMAT})


def _find(evidence: Sequence[Evidence], code: str, **params: object) -> Evidence | None:
    for item in evidence:
        if item.code == code and all(item.params.get(k) == v for k, v in params.items()):
            return item
    return None


def check_connection(choice: str, evidence: Sequence[Evidence], sure_match: float) -> str | None:
    """Say why a connection can't be recommended, or ``None`` if it can."""
    if choice != YES:
        return None
    measured = _find(evidence, "connection")
    if measured is None:
        return "not_measured"
    if float(measured.params["percent"]) < sure_match * 100:
        return "weak_connection"
    return None


def check_finding(choice: str, code: FindingCode, evidence: Sequence[Evidence]) -> str | None:
    """Say why a correction can't be recommended, or ``None`` if it can."""
    if choice in (ASK_USER, LEAVE, NO):
        return None
    if code in AMBIGUOUS or (code, choice) in ONLY_THE_USER_KNOWS:
        return "only_you_know"
    measured = _find(evidence, "measured", option=choice)
    if measured is None:
        return "not_measured"
    if int(measured.params["emptied"]) > 0:
        return "empties_cells"
    if int(measured.params["deleted"]) > 0:
        return "deletes_rows"
    if int(measured.params["changed"]) == 0:
        return "changes_nothing"
    returns = _find(evidence, "return")
    if choice == FixId.MAKE_POSITIVE:
        # Without knowing whether it is a return, removing the sign could invent a sale.
        if returns is None:
            return "not_measured"
        if int(returns.params["both"]) > 0:
            return "looks_like_return"
    return None
