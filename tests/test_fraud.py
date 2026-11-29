"""Unit tests for VelocityRule, LargeAmountRule, RoundTripRule, and FraudMonitor."""

import unittest

from ledger.bank import Bank, Customer
from ledger.exceptions import ConfigError
from ledger.fraud import FraudMonitor, LargeAmountRule, RoundTripRule, VelocityRule
from ledger.money import Money
from ledger.transactions import Deposit, Transfer, Withdrawal


class TestFraudDetection(unittest.TestCase):
    """Tests for individual fraud rules and FraudMonitor scanning."""

    def setUp(self) -> None:
        """Set up a fresh bank with three accounts for fraud rule scenarios."""
        self.bank = Bank("LEDGER")
        branch = self.bank.open_branch("KHI", "Karachi")
        c1 = Customer("C001", "Suspect", branch)
        c2 = Customer("C002", "MuleOne", branch)
        c3 = Customer("C003", "MuleTwo", branch)
        self.a1 = self.bank.open_account([c1], "current", Money.from_rupees(500_000))
        self.a2 = self.bank.open_account([c2], "current", Money.from_rupees(50_000))
        self.a3 = self.bank.open_account([c3], "current", Money.from_rupees(50_000))

    def test_invalid_rule_thresholds_raise_config_error(self) -> None:
        """VelocityRule and RoundTripRule reject non-positive limits."""
        with self.assertRaises(ConfigError):
            VelocityRule(max_per_day=0)
        with self.assertRaises(ConfigError):
            RoundTripRule(max_depth=0)

    def test_velocity_rule_flags_at_limit_only(self) -> None:
        """VelocityRule stays quiet below max_per_day and triggers once reached."""
        rule = VelocityRule(max_per_day=3)
        t1 = Withdrawal(self.bank.next_tx_id(), 1, Money.from_rupees(1_000), self.a1.iban)
        t2 = Withdrawal(self.bank.next_tx_id(), 1, Money.from_rupees(1_000), self.a1.iban)
        t3 = Withdrawal(self.bank.next_tx_id(), 1, Money.from_rupees(1_000), self.a1.iban)

        self.bank.execute(t1)
        self.bank.execute(t2)
        self.assertFalse(rule.check(t2, self.bank.log))

        self.bank.execute(t3)
        self.assertTrue(rule.check(t3, self.bank.log))

    def test_large_amount_rule_ignores_deposits_and_flags_outgoing(self) -> None:
        """LargeAmountRule ignores incoming deposits but flags large outgoing transfers."""
        rule = LargeAmountRule(threshold=Money.from_rupees(250_000))
        big_deposit = Deposit(
            self.bank.next_tx_id(),
            1,
            Money.from_rupees(300_000),
            self.a1.iban,
        )
        small_transfer = Transfer(
            self.bank.next_tx_id(),
            1,
            Money.from_rupees(50_000),
            self.a1.iban,
            self.a2.iban,
        )
        big_transfer = Transfer(
            self.bank.next_tx_id(),
            1,
            Money.from_rupees(250_000),
            self.a1.iban,
            self.a2.iban,
        )

        self.assertFalse(rule.check(big_deposit, self.bank.log))
        self.assertFalse(rule.check(small_transfer, self.bank.log))
        self.assertTrue(rule.check(big_transfer, self.bank.log))

    def test_round_trip_rule_detects_same_day_cycle_only(self) -> None:
        """RoundTripRule catches same-day A->B->C->A cycles but not open chains."""
        rule = RoundTripRule(max_depth=4)
        amt = Money.from_rupees(10_000)

        t1 = Transfer(self.bank.next_tx_id(), 2, amt, self.a1.iban, self.a2.iban)
        t2 = Transfer(self.bank.next_tx_id(), 2, amt, self.a2.iban, self.a3.iban)
        self.bank.execute(t1)
        self.bank.execute(t2)
        self.assertFalse(rule.check(t2, self.bank.log))

        # Closing on a different day should not trigger same-day cycle detection.
        cross_day = Transfer(self.bank.next_tx_id(), 3, amt, self.a3.iban, self.a1.iban)
        self.bank.execute(cross_day)
        self.assertFalse(rule.check(cross_day, self.bank.log))

        # Closing on the same day triggers the cycle.
        closing = Transfer(self.bank.next_tx_id(), 2, amt, self.a3.iban, self.a1.iban)
        self.bank.execute(closing)
        self.assertTrue(rule.check(closing, self.bank.log))

    def test_monitor_freezes_flagged_account_once(self) -> None:
        """FraudMonitor freezes offending accounts and does not double-report them."""
        monitor = FraudMonitor([LargeAmountRule(Money.from_rupees(200_000))])
        tx = Transfer(
            self.bank.next_tx_id(),
            5,
            Money.from_rupees(250_000),
            self.a1.iban,
            self.a2.iban,
        )
        self.bank.execute(tx)

        first_scan = monitor.scan(5, self.bank)
        second_scan = monitor.scan(5, self.bank)

        self.assertEqual(first_scan, [self.a1.iban])
        self.assertEqual(second_scan, [])
        self.assertTrue(self.a1.is_frozen)
        self.assertIn(self.a1.iban, monitor.flagged())
        self.assertIn("LargeAmountRule", monitor.flagged()[self.a1.iban])


if __name__ == "__main__":
    unittest.main()