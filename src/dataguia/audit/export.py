"""Export the audit log as a ``.sql`` script."""

import json
from collections.abc import Iterable

from dataguia.audit.log import AuditRecord

# Only these entries are runnable. The rest are explained as comments: for example, the
# original load reads the uploaded file, which a SQL script can't see.
RUNNABLE_ACTIONS = frozenset({"silver_started", "silver_step", "gold_step"})


def _comment(text: str) -> str:
    """Write a comment. Line breaks are escaped so no text can become a statement."""
    single_line = " ".join(text.splitlines())
    return f"-- {single_line}"


def export_sql(entries: Iterable[AuditRecord]) -> str:
    """Build a script with every entry; running it rebuilds the silver layer."""
    lines: list[str] = []
    for entry in entries:
        # JSON escapes line breaks and control characters of any text typed by users.
        detail = json.dumps(entry.detail, ensure_ascii=True)
        when = entry.created_at.isoformat(timespec="seconds")
        lines.append(_comment(f"[{when}] {json.dumps(entry.user)} {entry.action} {detail}"))
        if entry.sql:
            if entry.action in RUNNABLE_ACTIONS:
                lines.append(f"{entry.sql};")
            else:
                lines.append(_comment(entry.sql))
        lines.append("")
    return "\n".join(lines)
