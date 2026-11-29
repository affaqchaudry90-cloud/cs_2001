"""Unit tests for Transaction subclasses and TransactionLog."""

import unittest

from ledger.bank import Bank, Customer
from ledger.money import Money
from ledger.transactions import (
    Deposit,
    FeeCharge,
    InterestCredit,
    Transfer,
    Withdrawal,
)


class TestTransactionsAndLog(unittest.TestCase):
    """Tests for all five Transaction types and TransactionLog queries."""

    def setUp(self) -> None:
        """Create a bank with two active accounts."""
        self.bank = Bank("LEDGER")
        branch = self.bank.open_branch("ISB", "Islamabad")
        c1 = Customer("C001", "Hina", branch)
        c2 = Customer("C002", "Omar", branch)
        self.a1 = self.bank.open_account([c1], "current", Money.from_rupees(10_000))
        self.a2 = self.bank.open_account([c2], "savings", Money.from_rupees(5_000))

    def test_deposit_and_withdrawal_endpoints_and_apply(self) -> None:
        """Deposit credits receiver; Withdrawal debits sender and updates balances."""
        dep = Deposit(self.bank.next_tx_id(), 1, Money.from_rupees(2_500), self.a1.iban)
        wdr = Withdrawal(self.bank.next_tx_id(), 1, Money.from_rupees(1_500), self.a1.iban)

        self.assertIsNone(dep.sender())
        self.assertEqual(dep.receiver(), self.a1.iban)
        self.assertEqual(wdr.sender(), self.a1.iban)
        self.assertIsNone(wdr.receiver())

        self.assertTrue(self.bank.execute(dep))
        self.assertTrue(self.bank.execute(wdr))
        self.assertEqual(self.a1.balance, Money.from_rupees(11_000))

    def test_transfer_fee_and_interest_transactions(self) -> None:
        """Transfer, FeeCharge, and InterestCredit expose endpoints and mutate balances."""
        trf = Transfer(
            self.bank.next_tx_id(),
            2,
            Money.from_rupees(2_000),
            self.a1.iban,
            self.a2.iban,
        )
        fee = FeeCharge(
            tx_id=self.bank.next_tx_id(),
            day=2,
            amount=Money.from_rupees(250),
            iban=self.a1.iban,
            reason="monthly fee",
        )
        interest = InterestCredit(
            tx_id=self.bank.next_tx_id(),
            day=3,
            amount=Money.from_rupees(100),
            iban=self.a2.iban,
            backdated_from=-10,
        )

        self.assertEqual(trf.sender(), self.a1.iban)
        self.assertEqual(trf.receiver(), self.a2.iban)
        self.assertEqual(set(trf.accounts()), {self.a1.iban, self.a2.iban})
        self.assertEqual(fee.sender(), self.a1.iban)
        self.assertIsNone(fee.receiver())
        self.assertIsNone(interest.sender())
        self.assertEqual(interest.receiver(), self.a2.iban)

        self.assertTrue(self.bank.execute(trf))
        self.assertTrue(self.bank.execute(fee))
        self.assertTrue(self.bank.execute(interest))
        self.assertEqual(self.a1.balance, Money.from_rupees(7_750))
        self.assertEqual(self.a2.balance, Money.from_rupees(7_100))

    def test_log_between_rejected_and_effective_after_rollback(self) -> None:
        """TransactionLog filters by day range, tracks rejections, and skips reversed."""
        t1 = Deposit(self.bank.next_tx_id(), 1, Money.from_rupees(1_000), self.a1.iban)
        t2 = Deposit(self.bank.next_tx_id(), 5, Money.from_rupees(2_000), self.a1.iban)
        bad = Withdrawal(self.bank.next_tx_id(), 5, Money.from_rupees(99_000), self.a1.iban)

        self.assertTrue(self.bank.execute(t1))
        self.assertTrue(self.bank.execute(t2))
        self.assertFalse(self.bank.execute(bad))

        self.assertEqual(list(self.bank.log.between(1, 1)), [t1])
        self.assertEqual(list(self.bank.log.between(2, 6)), [t2])
        self.assertEqual(len(self.bank.log.rejected()), 1)

        self.bank.rollback_last()
        effective = list(self.bank.log.effective())
        self.assertIn(t1, effective)
        self.assertNotIn(t2, effective)
        self.assertEqual(self.a1.balance, Money.from_rupees(11_000))


if __name__ == "__main__":
    unittest.main()