"""Unit tests for Money and the custom exception hierarchy."""

from dataclasses import FrozenInstanceError
import unittest

from ledger.exceptions import (
    AccountError,
    ConfigError,
    EmptyQueueError,
    EmptyStackError,
    FraudError,
    FrozenAccountError,
    InsufficientFundsError,
    LedgerError,
    NegativeAmountError,
    RollbackError,
    SuspiciousActivityError,
    TransactionError,
    UnknownAccountError,
    WithdrawalLimitError,
)
from ledger.money import Money


class TestMoney(unittest.TestCase):
    """Tests for the immutable integer-paisa Money value object."""

    def test_paisa_avoids_float_rounding_error(self) -> None:
        """Adding Rs 0.10 and Rs 0.20 equals Rs 0.30 exactly."""
        first = Money.from_rupees(0.10)
        second = Money.from_rupees(0.20)
        expected = Money.from_rupees(0.30)
        self.assertEqual(first + second, expected)
        self.assertEqual((first + second).paisa, 30)

    def test_addition_returns_new_object(self) -> None:
        """Adding two Money objects does not modify either operand."""
        first = Money(500)
        second = Money(250)
        total = first + second
        self.assertEqual(total, Money(750))
        self.assertIsNot(total, first)
        self.assertIsNot(total, second)
        self.assertEqual(first.paisa, 500)
        self.assertEqual(second.paisa, 250)

    def test_subtracting_too_much_raises_negative_amount_error(self) -> None:
        """Subtracting a larger Money from a smaller one raises NegativeAmountError."""
        small = Money(100)
        large = Money(500)
        with self.assertRaises(NegativeAmountError):
            _ = small - large

    def test_negative_paisa_raises_negative_amount_error(self) -> None:
        """Constructing Money with negative paisa or rupees raises NegativeAmountError."""
        with self.assertRaises(NegativeAmountError):
            Money(-1)
        with self.assertRaises(NegativeAmountError):
            Money.from_rupees(-5.0)

    def test_non_int_paisa_raises_type_error(self) -> None:
        """Passing a float or bool as paisa or bad rupees raises TypeError."""
        with self.assertRaises(TypeError):
            Money(10.5)
        with self.assertRaises(TypeError):
            Money(True)
        with self.assertRaises(TypeError):
            Money.from_rupees(True)
        with self.assertRaises(TypeError):
            Money.from_rupees("50")

    def test_money_is_frozen(self) -> None:
        """Assigning to paisa on a frozen Money raises FrozenInstanceError."""
        amount = Money(1000)
        with self.assertRaises(FrozenInstanceError):
            amount.paisa = 2000

    def test_comparisons_work(self) -> None:
        """Ordering operators <, <=, >, and >= compare paisa values."""
        small = Money(100)
        same = Money(100)
        large = Money(250)
        self.assertTrue(small < large)
        self.assertTrue(small <= same)
        self.assertTrue(small <= large)
        self.assertTrue(large > small)
        self.assertTrue(large >= small)
        self.assertFalse(large < small)

    def test_money_plus_int_raises_type_error(self) -> None:
        """Adding a non-Money value like 5 raises TypeError via NotImplemented."""
        with self.assertRaises(TypeError):
            _ = Money(100) + 5

    def test_multiplication_and_formatting(self) -> None:
        """Scaling Money rounds to paisa, rejects negatives, and formats as Rs."""
        self.assertEqual(Money.from_rupees(100) * 0.15, Money.from_rupees(15))
        self.assertEqual(str(Money(125_000)), "Rs 1,250.00")
        self.assertEqual(str(Money(5)), "Rs 0.05")
        with self.assertRaises(NegativeAmountError):
            _ = Money(100) * -1
        with self.assertRaises(TypeError):
            _ = Money(100) * "2"


class TestExceptions(unittest.TestCase):
    """Tests for the LEDGER exception hierarchy and stored data properties."""

    def test_exception_inheritance_tree(self) -> None:
        """Verify every exception inherits from the expected parent class."""
        self.assertTrue(issubclass(AccountError, LedgerError))
        self.assertTrue(issubclass(InsufficientFundsError, AccountError))
        self.assertTrue(issubclass(FrozenAccountError, AccountError))
        self.assertTrue(issubclass(UnknownAccountError, AccountError))
        self.assertTrue(issubclass(WithdrawalLimitError, AccountError))
        self.assertTrue(issubclass(TransactionError, LedgerError))
        self.assertTrue(issubclass(NegativeAmountError, TransactionError))
        self.assertTrue(issubclass(RollbackError, TransactionError))
        self.assertTrue(issubclass(FraudError, LedgerError))
        self.assertTrue(issubclass(SuspiciousActivityError, FraudError))
        self.assertTrue(issubclass(ConfigError, LedgerError))
        self.assertTrue(issubclass(EmptyQueueError, LedgerError))
        self.assertTrue(issubclass(EmptyStackError, LedgerError))

    def test_exception_data_properties_are_read_only(self) -> None:
        """Data-carrying exceptions expose their stored fields as read-only properties."""
        nsf = InsufficientFundsError(Money(100), Money(500))
        self.assertEqual(nsf.balance, Money(100))
        self.assertEqual(nsf.amount, Money(500))

        frozen = FrozenAccountError("PK000001", "VelocityRule")
        self.assertEqual(frozen.iban, "PK000001")
        self.assertEqual(frozen.reason, "VelocityRule")

        missing = UnknownAccountError("PK999999")
        self.assertEqual(missing.iban, "PK999999")

        limit = WithdrawalLimitError(Money(600_000), Money(500_000))
        self.assertEqual(limit.amount, Money(600_000))
        self.assertEqual(limit.limit, Money(500_000))

        fraud = SuspiciousActivityError("PK000002", "RoundTripRule", 42)
        self.assertEqual(fraud.iban, "PK000002")
        self.assertEqual(fraud.rule_name, "RoundTripRule")
        self.assertEqual(fraud.tx_id, 42)

        with self.assertRaises(AttributeError):
            frozen.iban = "PK000009"


if __name__ == "__main__":
    unittest.main()
