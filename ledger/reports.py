"""Reporting interface, account Statement, and bank AuditReport for LEDGER."""

from abc import ABC, abstractmethod
from functools import reduce

from ledger.accounts import Account
from ledger.bank import Bank, Customer
from ledger.fraud import FraudMonitor
from ledger.money import Money
from ledger.transactions import Transaction, TransactionLog


def _sum_money(amounts: list[Money]) -> Money:
    """Sum a list of Money values using functools.reduce."""
    return reduce(lambda acc, val: acc + val, amounts, Money(0))


class Reportable(ABC):
    """Interface implemented by classes that render line-based reports."""

    @abstractmethod
    def report_lines(self) -> list[str]:
        """Return formatted text lines representing this report."""


class Statement(Reportable):
    """Printable transaction statement for a single account."""

    def __init__(self, account: Account, log: TransactionLog) -> None:
        """Collect all effective log entries involving account."""
        self._account = account
        iban = account.iban
        self._entries: list[Transaction] = [
            tx for tx in log.effective() if iban in tx.accounts()
        ]

    def closing_balance(self) -> Money:
        """Return the account's current closing balance."""
        return self._account.balance

    def report_lines(self) -> list[str]:
        """Render the account header, transaction history, and closing balance."""
        status = f"FROZEN ({self._account.frozen_reason})" if self._account.is_frozen else "ACTIVE"
        holders = ", ".join(self._account.holders)
        lines = [
            f"=== ACCOUNT STATEMENT: {self._account.iban} ===",
            f"Type    : {type(self._account).__name__}",
            f"Holders : {holders}",
            f"Status  : {status}",
            "-" * 52,
        ]
        if not self._entries:
            lines.append("(no effective transactions)")
        else:
            for tx in self._entries:
                direction = "IN " if tx.receiver() == self._account.iban else "OUT"
                lines.append(
                    f"Day {tx.day:>3} | #{tx.tx_id:<4} | "
                    f"{type(tx).__name__:<14} | {direction} | {tx.amount}"
                )
        lines.append("-" * 52)
        lines.append(f"Closing Balance: {self.closing_balance()}")
        return lines

    def __repr__(self) -> str:
        """Return a concise summary of this statement."""
        return f"Statement(iban={self._account.iban!r}, entries={len(self._entries)})"


class AuditReport(Reportable):
    """End-of-simulation audit covering conservation of money, rankings, and fraud."""

    def __init__(
        self,
        bank: Bank,
        monitor: FraudMonitor,
        fraudsters: set[str],
    ) -> None:
        """Store bank, fraud monitor, and ground-truth fraudster customer IDs."""
        self._bank = bank
        self._monitor = monitor
        self._fraudsters = set(fraudsters)

    def check_invariant(self) -> None:
        """Assert that balances + money_out == opening_deposits + money_in."""
        balances = _sum_money([acc.balance for acc in self._bank])
        incoming: list[Money] = []
        outgoing: list[Money] = []

        for tx in self._bank.log.effective():
            src = tx.sender()
            dst = tx.receiver()
            if src is None and dst is not None:
                incoming.append(tx.amount)
            elif src is not None and dst is None:
                outgoing.append(tx.amount)

        money_in = _sum_money(incoming)
        money_out = _sum_money(outgoing)
        lhs = balances + money_out
        rhs = self._bank.opening_deposits + money_in
        assert lhs == rhs, f"Ledger invariant broken: {lhs} != {rhs}"

    def top_customers(self, n: int) -> list[Customer]:
        """Return up to n customers ranked by descending net worth."""
        if n <= 0:
            return []
        ranked = sorted(
            self._bank.customers(),
            key=lambda cust: cust.net_worth(),
            reverse=True,
        )
        return ranked[:n]

    def frozen_accounts(self) -> list[str]:
        """Return sorted IBANs of all currently frozen accounts."""
        return sorted(acc.iban for acc in self._bank if acc.is_frozen)

    def precision_recall(self) -> tuple[float, float]:
        """Compute (precision, recall) by mapping flagged IBANs to customer IDs."""
        flagged_customers: set[str] = set()
        for iban in self._monitor.flagged():
            if iban in self._bank:
                flagged_customers.update(self._bank[iban].holders)

        if not flagged_customers and not self._fraudsters:
            return (1.0, 1.0)

        hits = len(flagged_customers & self._fraudsters)
        precision = hits / len(flagged_customers) if flagged_customers else 0.0
        recall = hits / len(self._fraudsters) if self._fraudsters else 1.0
        return (precision, recall)

    def report_lines(self) -> list[str]:
        """Render the full audit summary as printable lines."""
        tried, done, rollbacks = self._bank.transfer_counts()
        effective_count = sum(1 for _ in self._bank.log.effective())
        rejected_count = len(self._bank.log.rejected())
        total_balance = _sum_money([acc.balance for acc in self._bank])
        precision, recall = self.precision_recall()
        frozen = self.frozen_accounts()
        flagged_map = self._monitor.flagged()

        lines = [
            "=== LEDGER AUDIT REPORT ===",
            f"Accounts        : {len(self._bank)}",
            f"Customers       : {len(self._bank.customers())}",
            f"Opening Deposits: {self._bank.opening_deposits}",
            f"Total Balances  : {total_balance}",
            f"Effective Txs   : {effective_count}",
            f"Rejected Txs    : {rejected_count}",
            f"Transfers       : tried={tried}, done={done}, rollbacks={rollbacks}",
            f"Fraud Metrics   : precision={precision:.2f}, recall={recall:.2f}",
            f"Frozen Accounts : {len(frozen)}",
        ]
        for iban in frozen:
            reason = flagged_map.get(iban, self._bank[iban].frozen_reason)
            lines.append(f"  - {iban}: {reason}")

        lines.append("Top Customers   :")
        for idx, cust in enumerate(self.top_customers(5), start=1):
            lines.append(f"  {idx}. {cust.name} ({cust.customer_id}) - {cust.net_worth()}")
        return lines

    def __repr__(self) -> str:
        """Return a concise summary of this audit report."""
        return (
            f"AuditReport(accounts={len(self._bank)}, "
            f"frozen={len(self.frozen_accounts())})"
        )