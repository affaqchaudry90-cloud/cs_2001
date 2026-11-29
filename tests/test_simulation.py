"""Unit tests for the full Simulation loop, determinism, and joint accounts."""

import os
import unittest

from ledger.files import load_customers
from ledger.simulation import Simulation


class TestSimulation(unittest.TestCase):
    """End-to-end simulation tests."""

    def test_thirty_day_run_keeps_invariant(self) -> None:
        """Running scenarios/normal.csv for 30 days passes the ledger invariant."""
        specs = load_customers(os.path.join("scenarios", "normal.csv"))
        sim = Simulation(specs, days=30, seed=3)
        report = sim.run()
        report.check_invariant()
        self.assertEqual(len(sim.bank.customers()), 25)

    def test_same_seed_produces_identical_report_lines(self) -> None:
        """Two simulations with the same scenario, days, and seed match line for line."""
        specs = load_customers(os.path.join("scenarios", "normal.csv"))
        report_one = Simulation(specs, days=30, seed=3).run()
        report_two = Simulation(specs, days=30, seed=3).run()
        self.assertEqual(report_one.report_lines(), report_two.report_lines())

    def test_joint_account_appears_under_both_customers(self) -> None:
        """A CSV row with joint_with links the same Account to both Customer objects."""
        specs = load_customers(os.path.join("scenarios", "normal.csv"))
        sim = Simulation(specs, days=5, seed=3)
        by_name = {cust.name: cust for cust in sim.bank.customers()}
        ayesha = by_name["Ayesha Siddiqui"]
        hamza = by_name["Hamza Raza"]

        self.assertEqual(len(ayesha.joint_accounts()), 1)
        self.assertEqual(len(hamza.joint_accounts()), 1)
        self.assertEqual(ayesha.joint_accounts()[0], hamza.joint_accounts()[0])


if __name__ == "__main__":
    unittest.main()
