"""Unit tests for atomic Bank.transfer rollback, undo, and ledger invariant."""

import unittest

from ledger.bank import Bank, Customer
from ledger.exceptions import FrozenAccountError, RollbackError, TransactionError
from ledger.fraud import FraudMonitor
from ledger.money import Money
from ledger.reports import AuditReport
from ledger.transactions import Transfer


class TestTransferAtomicity(unittest.TestCase):
    """Verify failed transfers never leak money and rollbacks keep invariants intact."""

    def setUp(self) -> None:
        """Create a small bank with two customers, two accounts, and one loan."""
        self.bank = Bank("LEDGER")
        branch = self.bank.open_branch("LHR", "Lahore")
        self.c1 = Customer("C001", "Ali", branch)
        self.c2 = Customer("C002", "Sara", branch)
        self.a1 = self.bank.open_account([self.c1], "current", Money.from_rupees(20_000))
        self.a2 = self.bank.open_account([self.c2], "savings", Money.from_rupees(10_000))
        self.loan = self.bank.open_loan(
            self.c1,
            Money.from_rupees(5_000),
            Money.from_rupees(1_000),
        )

    def _assert_invariant(self) -> None:
        """Assert global money conservation on self.bank."""
        report = AuditReport(self.bank, FraudMonitor([]), set())
        report.check_invariant()

    def test_transfer_to_frozen_destination_rolls_back_source(self) -> None:
        """If destination is frozen, source balance is restored and rollback counted."""
        self.a2.freeze("VelocityRule")
        with self.assertRaises(FrozenAccountError):
            self.bank.transfer(self.a1.iban, self.a2.iban, Money.from_rupees(3_000))

        self.assertEqual(self.a1.balance, Money.from_rupees(20_000))
        self.assertEqual(self.a2.balance, Money.from_rupees(10_000))
        self.assertEqual(self.bank.transfer_counts(), (1, 0, 1))
        self._assert_invariant()

    def test_loan_overpayment_rolls_back_source(self) -> None:
        """Overpaying a loan fails atomically without debiting the sender."""
        with self.assertRaises(TransactionError):
            self.bank.transfer(self.a1.iban, self.loan.iban, Money.from_rupees(6_000))

        self.assertEqual(self.a1.balance, Money.from_rupees(20_000))
        self.assertEqual(self.loan.remaining(), Money.from_rupees(5_000))
        self.assertEqual(self.bank.transfer_counts(), (1, 0, 1))
        self._assert_invariant()

    def test_same_account_transfer_rejected(self) -> None:
        """Transferring to the exact same IBAN raises TransactionError."""
        with self.assertRaises(TransactionError):
            self.bank.transfer(self.a1.iban, self.a1.iban, Money.from_rupees(1_000))

        self.assertEqual(self.a1.balance, Money.from_rupees(20_000))
        self.assertEqual(self.bank.transfer_counts(), (1, 0, 0))
        self._assert_invariant()

    def test_execute_and_rollback_last_transfer(self) -> None:
        """Rolling back an executed transfer restores balances without recounting stats."""
        tx = Transfer(
            self.bank.next_tx_id(),
            1,
            Money.from_rupees(4_000),
            self.a1.iban,
            self.a2.iban,
        )
        self.assertTrue(self.bank.execute(tx))
        self.assertEqual(self.a1.balance, Money.from_rupees(16_000))
        self.assertEqual(self.a2.balance, Money.from_rupees(14_000))
        self.assertEqual(self.bank.transfer_counts(), (1, 1, 0))

        undone = self.bank.rollback_last()
        self.assertEqual(undone, tx)
        self.assertEqual(self.a1.balance, Money.from_rupees(20_000))
        self.assertEqual(self.a2.balance, Money.from_rupees(10_000))
        self.assertEqual(self.bank.transfer_counts(), (1, 1, 0))
        self._assert_invariant()

    def test_rollback_empty_or_irreversible_raises(self) -> None:
        """Empty undo stack or irreversible loan payment raises RollbackError."""
        with self.assertRaises(RollbackError):
            self.bank.rollback_last()

        tx = Transfer(
            self.bank.next_tx_id(),
            1,
            Money.from_rupees(1_000),
            self.a1.iban,
            self.loan.iban,
        )
        self.assertTrue(self.bank.execute(tx))
        with self.assertRaises(RollbackError):
            self.bank.rollback_last()
        self.assertEqual(self.loan.remaining(), Money.from_rupees(4_000))


if __name__ == "__main__":
    unittest.main()