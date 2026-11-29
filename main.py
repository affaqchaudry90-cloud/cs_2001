"""Command-line entry point for the LEDGER banking simulation."""

import argparse
import sys

from ledger.exceptions import LedgerError
from ledger.files import load_customers, write_statement
from ledger.reports import Statement
from ledger.simulation import Simulation


def _build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Run the LEDGER multi-day banking and fraud simulation."
    )
    parser.add_argument(
        "--scenario",
        default="scenarios/normal.csv",
        help="Path to the customer scenario CSV (default: scenarios/normal.csv).",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=90,
        help="Number of banking days to simulate (default: 90).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for reproducible runs (default: 42).",
    )
    parser.add_argument(
        "--statement-iban",
        default="",
        help="Optional IBAN whose final statement should be written to disk.",
    )
    parser.add_argument(
        "--statement-out",
        default="",
        help="Output file path when --statement-iban is supplied.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments, run the simulation, and print the AuditReport."""
    args = _build_parser().parse_args(argv)
    try:
        specs = load_customers(args.scenario)
        sim = Simulation(specs, days=args.days, seed=args.seed)
        report = sim.run()
        print("\n".join(report.report_lines()))

        if args.statement_iban:
            out_path = args.statement_out or f"statement_{args.statement_iban}.txt"
            stmt = Statement(sim.bank[args.statement_iban], sim.bank.log)
            write_statement(out_path, stmt)
            print(f"\nStatement written to {out_path}")
    except LedgerError as exc:
        print(f"LEDGER error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
