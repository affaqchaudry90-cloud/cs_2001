"""Unit tests for CSV loading and statement writing in ledger/files.py."""

import os
import tempfile
import unittest

from ledger.bank import Bank, Customer
from ledger.exceptions import ConfigError
from ledger.files import load_customers, write_statement
from ledger.money import Money
from ledger.reports import Statement
from ledger.transactions import Deposit


class TestFiles(unittest.TestCase):
    """Tests for load_customers and write_statement."""

    def test_normal_csv_loads_25_specs(self) -> None:
        """scenarios/normal.csv loads 25 valid CustomerSpec objects."""
        path = os.path.join("scenarios", "normal.csv")
        specs = load_customers(path)
        self.assertEqual(len(specs), 25)
        self.assertEqual(specs[0].branch, "KHI")

    def test_bad_row_raises_config_error(self) -> None:
        """A CSV row with an invalid branch or negative opening balance raises ConfigError."""
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_path = os.path.join(tmpdir, "bad.csv")
            with open(bad_path, "w", encoding="utf-8") as bad_file:
                bad_file.write(
                    "name,branch,agent,account_kind,opening_rupees,joint_with,opened_days_ago\n"
                )
                bad_file.write("Bad User,KHI,salaried,current,-500,,0\n")
            with self.assertRaises(ConfigError):
                load_customers(bad_path)

    def test_missing_file_raises_config_error(self) -> None:
        """Loading a nonexistent CSV file raises ConfigError."""
        with self.assertRaises(ConfigError):
            load_customers("scenarios/does_not_exist.csv")

    def test_write_statement_writes_iban(self) -> None:
        """write_statement creates the file and includes the account IBAN."""
        bank = Bank("File Test Bank")
        branch = bank.open_branch("KHI", "Karachi")
        alice = Customer("C001", "Alice", branch)
        bank.add_customer(alice)
        acc = bank.open_account([alice], "current", Money.from_rupees(5_000))
        bank.execute(Deposit(bank.next_tx_id(), 1, Money.from_rupees(1_000), acc.iban))

        statement = Statement(acc, bank.log)
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = os.path.join(tmpdir, "out", f"C001_{acc.iban}.txt")
            write_statement(out_path, statement)
            with open(out_path, "r", encoding="utf-8") as handle:
                content = handle.read()
        self.assertIn(acc.iban, content)
        self.assertIn("Rs 6,000.00", content)


if __name__ == "__main__":
    unittest.main()
