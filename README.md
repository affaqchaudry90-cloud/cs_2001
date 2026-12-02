# LEDGER — Digital Bank & Fraud Simulation

CS 2001 course project (Fall 2026). A small digital bank: customers open accounts,
make deposits, withdrawals, and transfers every day, and a rule-based fraud monitor
freezes suspicious accounts.

**Team:** Chaudry Affaq Ur Rehman (29020161), Ahmed Mohammad Iqbal (28020022)

## Requirements

Python 3.10 or newer. Nothing to install: only the Python standard library is used.

## How to run

Open a terminal in the project folder (the one with `main.py` in it).
On Windows use `python` (or `py`), on Mac/Linux use `python3`.

| What | Windows | Mac / Linux |
|---|---|---|
| Default 90-day run | `python main.py` | `python3 main.py` |
| 60-day seeded run | `python main.py --days 60 --seed 3` | `python3 main.py --days 60 --seed 3` |
| Fraud-heavy scenario | `python main.py --scenario scenarios/fraud_heavy.csv` | `python3 main.py --scenario scenarios/fraud_heavy.csv` |
| Save one account's statement | `python main.py --days 60 --seed 3 --statement-iban PK000001 --statement-out stmt.txt` | `python3 main.py --days 60 --seed 3 --statement-iban PK000001 --statement-out stmt.txt` |
| Run all 51 unit tests | `python -m unittest discover -s tests -v` | `python3 -m unittest discover -s tests -v` |

## Command-line options

| Option | Default | Meaning |
|---|---|---|
| `--scenario` | `scenarios/normal.csv` | Customer scenario CSV file to load |
| `--days` | `90` | Number of banking days to simulate |
| `--seed` | `42` | Random seed (same seed gives the same run) |
| `--statement-iban` | none | Write this account's final statement to a file |
| `--statement-out` | `statement_<IBAN>.txt` | Output file path when `--statement-iban` is set |

## Scenario file format

Scenario files in `scenarios/` are UTF-8 CSVs with the following columns:

```text
name,branch,agent,account_kind,opening_rupees,joint_with,opened_days_ago