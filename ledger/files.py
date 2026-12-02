"""CSV scenario loader and account statement writer for LEDGER."""

import csv
from dataclasses import dataclass
from pathlib import Path

from ledger.exceptions import ConfigError, LedgerError
from ledger.money import Money
from ledger.reports import Statement

_REQUIRED_COLUMNS = ("name", "branch", "agent", "account_kind", "opening_rupees")


@dataclass(frozen=True)
class CustomerSpec:
    """Immutable specification for one customer loaded from a scenario CSV."""

    name: str
    branch: str
    agent: str
    account_kind: str
    opening: Money
    joint_with: str = ""
    opened_days_ago: int = 0

    def __post_init__(self) -> None:
        """Validate required text fields and non-negative back-dating offset."""
        for label, value in (
            ("name", self.name),
            ("branch", self.branch),
            ("agent", self.agent),
            ("account_kind", self.account_kind),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ConfigError(f"{label} must be a non-empty string")
        if self.opened_days_ago < 0:
            raise ConfigError("opened_days_ago cannot be negative")


def _parse_row(row: dict[str, str | None], row_num: int) -> CustomerSpec:
    """Convert one CSV row into a validated CustomerSpec."""
    name = (row.get("name") or "").strip()
    branch = (row.get("branch") or "").strip()
    agent = (row.get("agent") or "").strip().lower()
    account_kind = (row.get("account_kind") or "").strip().lower()
    raw_opening = (row.get("opening_rupees") or "").strip()
    joint_with = (row.get("joint_with") or "").strip()
    raw_days = (row.get("opened_days_ago") or "").strip()

    try:
        opening = Money.from_rupees(float(raw_opening))
    except (ValueError, LedgerError) as exc:
        raise ConfigError(f"row {row_num}: invalid opening amount {raw_opening!r}") from exc

    if raw_days == "":
        opened_days_ago = 0
    else:
        try:
            opened_days_ago = int(raw_days)
        except ValueError as exc:
            raise ConfigError(f"row {row_num}: invalid opened_days_ago {raw_days!r}") from exc

    try:
        return CustomerSpec(
            name=name,
            branch=branch,
            agent=agent,
            account_kind=account_kind,
            opening=opening,
            joint_with=joint_with,
            opened_days_ago=opened_days_ago,
        )
    except ConfigError as exc:
        raise ConfigError(f"row {row_num}: {exc}") from exc


def load_customers(path: str) -> list[CustomerSpec]:
    """Read customer scenario specifications from a CSV file."""
    file_path = Path(path)
    if not file_path.is_file():
        raise ConfigError(f"scenario file not found: {path}")

    specs: list[CustomerSpec] = []
    try:
        with file_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            headers = set(reader.fieldnames or [])
            missing = [col for col in _REQUIRED_COLUMNS if col not in headers]
            if missing:
                raise ConfigError(f"missing CSV columns: {', '.join(missing)}")

            for row_num, row in enumerate(reader, start=2):
                if not any((val or "").strip() for val in row.values()):
                    continue
                specs.append(_parse_row(row, row_num))
    except OSError as exc:
        raise ConfigError(f"could not read scenario file {path}: {exc}") from exc

    if not specs:
        raise ConfigError(f"scenario file contains no customers: {path}")
    return specs


def write_statement(path: str, statement: Statement) -> None:
    """Write a formatted account Statement to a UTF-8 text file."""
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        content = "\n".join(statement.report_lines()) + "\n"
        with open(target, "w", encoding="utf-8") as handle:
            handle.write(content)
    except OSError as exc:
        raise ConfigError(f"could not write statement to {path}: {exc}") from exc