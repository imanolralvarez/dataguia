"""Cards that say the same about several columns become one line."""

from collections.abc import Iterable
from dataclasses import dataclass, field

from dataguia.modeling.decisions import Card, Diagnosis
from dataguia.validation import FixId, FixOption
from dataguia.validation.models import FindingCode
from texts import plain, t, table_name

# These describe whole rows, so naming their columns would only confuse.
_WHOLE_ROWS = frozenset({FixId.DROP_TOTALS, FixId.DROP_DUPLICATES})


@dataclass
class Group:
    """Cards of a table with the same kind of correction."""

    table: Diagnosis
    fix: FixId | None
    code: FindingCode
    cards: list[Card] = field(default_factory=list)

    def text(self) -> str:
        """One line for people: the table, what is done and where."""
        name = table_name(self.table.table_name)
        what = t(f"groups.{self.fix}") if self.fix else t("review.own_sql")
        return t("review.group_line", table=name, what=what, where=self._where())

    def _where(self) -> str:
        if self.fix in _WHOLE_ROWS:
            return t("review.rows", count=sum(card.finding.affected_rows for card in self.cards))
        names = {c.technical: c.original or c.technical for c in self.table.column_names}
        parts = []
        for card in self.cards:
            columns = ", ".join(names.get(c, c) for c in card.finding.columns)
            option = _option(card, self.fix)
            if self.fix is FixId.CONVERT and option and "type" in option.params:
                detail = t(f"types.{option.params['type']}").lower()
            else:
                detail = t("review.rows", count=card.finding.affected_rows)
            parts.append(f"{plain(columns)} ({detail})")
        return ", ".join(parts)


def _option(card: Card, fix: FixId | None) -> FixOption | None:
    return next((option for option in card.finding.options if option.id is fix), None)


def group_cards(cards: Iterable[tuple[Diagnosis, Card, FixId | None]]) -> list[Group]:
    """Group the cards, keeping the order in which they appear."""
    groups: dict[tuple[str, object], Group] = {}
    for table, card, fix in cards:
        # Every change of type goes together; the rest, only if the problem is the same.
        kind: object = fix if fix is FixId.CONVERT else (fix, card.finding.code)
        key = (table.table_id, kind if fix else card.finding.id)
        group = groups.setdefault(key, Group(table, fix, card.finding.code))
        group.cards.append(card)
    return list(groups.values())
