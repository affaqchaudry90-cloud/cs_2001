"""Unit tests for the Account hierarchy and InterestBearing mixin."""

from abc import ABC
import unittest

from ledger.accounts import (
    Account,
    CurrentAccount,
    InterestBearing,
    LoanAccount,
    SavingsAccount,
    YouthSavingsAccount,
)
from ledger.exceptions import (
    ConfigError,
    FrozenAccountError,
    InsufficientFundsError,
    TransactionError,
    WithdrawalLimitError,
)
from ledger.money import Money


class TestAccounts(unittest.TestCase):
    """Tests for account rules, encapsulation, MRO, and recursive interest."""

    def test_balance_is_read_only(self) -> None:
        """Assigning directly to account.balance raises AttributeError."""
        acc = CurrentAccount("PK000001", "C001")
        with self.assertRaises(AttributeError):
            acc.balance = Money.from_rupees(500)

    def test_deposit_to_frozen_raises_frozen_account_error(self) -> None:
        """Depositing into or withdrawing from a frozen account raises FrozenAccountError."""
        acc = CurrentAccount("PK000001", "C001")
        acc.deposit(Money.from_rupees(1000))
        acc.freeze("VelocityRule")
        with self.assertRaises(FrozenAccountError):
            acc.deposit(Money.from_rupees(100))
        with self.assertRaises(FrozenAccountError):
            acc.withdraw(Money.from_rupees(100))

    def test_overdraw_raises_insufficient_funds_error(self) -> None:
        """Withdrawing more than the available balance raises InsufficientFundsError."""
        acc = CurrentAccount("PK000001", "C001")
        acc.deposit(Money.from_rupees(500))
        with self.assertRaises(InsufficientFundsError):
            acc.withdraw(Money.from_rupees(600))

    def test_savings_keeps_rs_500_minimum_balance(self) -> None:
        """SavingsAccount refuses any withdrawal that drops balance below Rs 500."""
        sav = SavingsAccount("PK000002", "C001")
        sav.deposit(Money.from_rupees(1000))
        sav.withdraw(Money.from_rupees(500))
        self.assertEqual(sav.balance, Money.from_rupees(500))
        with self.assertRaises(InsufficientFundsError):
            sav.withdraw(Money.from_rupees(1))

    def test_youth_over_5000_raises_withdrawal_limit_error(self) -> None:
        """YouthSavingsAccount refuses single withdrawals over Rs 5,000."""
        youth = YouthSavingsAccount("PK000003", "C002")
        youth.deposit(Money.from_rupees(20_000))
        with self.assertRaises(WithdrawalLimitError):
            youth.withdraw(Money.from_rupees(5_001))
        youth.withdraw(Money.from_rupees(5_000))
        self.assertEqual(youth.balance, Money.from_rupees(15_000))

    def test_loan_cannot_withdraw_and_refuses_overpayment(self) -> None:
        """LoanAccount forbids withdrawals and rejects deposits above remaining()."""
        loan = LoanAccount("PK000004", "C001", Money.from_rupees(10_000), Money.from_rupees(2_000))
        self.assertFalse(loan.can_withdraw(Money.from_rupees(1)))
        with self.assertRaises(InsufficientFundsError):
            loan.withdraw(Money.from_rupees(1))

        loan.deposit(Money.from_rupees(6_000))
        self.assertEqual(loan.remaining(), Money.from_rupees(4_000))
        self.assertFalse(loan.is_paid_off())

        with self.assertRaises(TransactionError):
            loan.deposit(Money.from_rupees(5_000))

        loan.deposit(Money.from_rupees(4_000))
        self.assertTrue(loan.is_paid_off())

    def test_savings_account_mro_order(self) -> None:
        """SavingsAccount puts InterestBearing before Account in its MRO."""
        expected = (SavingsAccount, InterestBearing, Account, ABC, object)
        self.assertEqual(SavingsAccount.__mro__, expected)

    def test_equal_by_iban_and_sorted_by_balance(self) -> None:
        """Accounts compare equal by IBAN and sort ascending by balance."""
        first = CurrentAccount("PK000001", "C001")
        same_iban = CurrentAccount("PK000001", "C002")
        second = CurrentAccount("PK000002", "C002")
        first.deposit(Money.from_rupees(2000))
        second.deposit(Money.from_rupees(500))

        self.assertEqual(first, same_iban)
        self.assertEqual(hash(first), hash(same_iban))
        self.assertEqual(sorted([first, second]), [second, first])

    def test_current_account_daily_interest_is_zero(self) -> None:
        """Non-interest-bearing CurrentAccount returns Money(0) for daily_interest()."""
        acc = CurrentAccount("PK000001", "C001")
        acc.deposit(Money.from_rupees(100_000))
        self.assertEqual(acc.daily_interest(), Money(0))
        self.assertEqual(acc.backdated_interest(30), Money(0))

    def test_backdated_interest_zero_and_thirty_days_compound(self) -> None:
        """backdated_interest(0) is zero and backdated_interest(30) compounds daily."""
        sav = SavingsAccount("PK000002", "C001")
        sav.deposit(Money.from_rupees(100_000))
        self.assertEqual(sav.backdated_interest(0), Money(0))

        # Compute the expected 30-day compounded paisa iteratively to compare.
        expected_paisa = sav.balance.paisa
        for _ in range(30):
            expected_paisa += round(expected_paisa * sav.annual_rate / 365)
        expected_interest = Money(expected_paisa - sav.balance.paisa)
        self.assertEqual(sav.backdated_interest(30), expected_interest)
        self.assertGreater(sav.backdated_interest(30), Money(0))

    def test_negative_backdated_interest_raises_transaction_error(self) -> None:
        """Calling backdated_interest with negative days raises TransactionError."""
        sav = SavingsAccount("PK000002", "C001")
        sav.deposit(Money.from_rupees(10_000))
        with self.assertRaises(TransactionError):
            sav.backdated_interest(-5)

    def test_invalid_loan_constructor_raises_config_error(self) -> None:
        """LoanAccount rejects zero principal, zero instalment, or instalment > principal."""
        with self.assertRaises(ConfigError):
            LoanAccount("PK000004", "C001", Money(0), Money.from_rupees(1_000))
        with self.assertRaises(ConfigError):
            LoanAccount("PK000004", "C001", Money.from_rupees(10_000), Money(0))
        with self.assertRaises(ConfigError):
            LoanAccount(
                "PK000004",
                "C001",
                Money.from_rupees(5_000),
                Money.from_rupees(6_000),
            )


if __name__ == "__main__":
    unittest.main()
