# LEDGER — Digital Bank & Fraud Simulation (CS 2001 Fall 2026)

**Authors:** Chaudry Affaq Ur Rehman (29020161) & Ahmed Mohammad Iqbal (28020022)

**LEDGER** is a pure-Python digital bank, multi-agent simulator, and rule-based fraud monitor built with exact integer-paisa `Money` arithmetic (`1 rupee = 100 paisa`). It includes three stretch goals: **(1) Joint accounts** (`add_holder()`, `is_joint()`, `Customer.joint_accounts()`, CSV `joint_with`), **(2) Recursive back-dated interest** (`InterestBearing._compound()`, `Bank.backdate_interest()`, CSV `opened_days_ago`), and **(3) Both custom ADTs** (`PaymentQueue` and `UndoStack` wired into `Bank.rollback_last()`).

---

## (a) Design Overview & OOP Relationships

The codebase is split into 11 modules under `ledger/` with an acyclic dependency order (`exceptions` → `money` → `accounts` → `transactions` → `scheduler` → `bank` → `agents` → `fraud` → `reports` → `files` → `simulation`), driven by `main.py`.

- **Composition (owns):** `Bank` creates and owns its `Account`s, `Branch`es, `TransactionLog`, and `UndoStack`. `Simulation` owns `Bank`, `FraudMonitor`, and `PaymentQueue`. `FraudMonitor` owns its `Rule` list. All internal collections are `_`-prefixed and return copies or iterators.
- **Aggregation (has):** `Customer` holds references to `Account` objects owned by `Bank` (many-to-many for joint accounts, so removing one holder leaves the account intact). `Bank` aggregates registered `Customer` objects.
- **Association (knows):** `Customer` links to its home `Branch`; each `CustomerAgent` acts for a `Customer`; `Statement` and `AuditReport` read `Account`, `Bank`, and `FraudMonitor`.
- **Inheritance & Polymorphism:** Five ABCs enforce shared contracts without `isinstance` chains in the simulation loop: `Account` (`CurrentAccount`, `SavingsAccount`, `YouthSavingsAccount`, `LoanAccount`), frozen `Transaction` (`Deposit`, `Withdrawal`, `Transfer`, `FeeCharge`, `InterestCredit`), `CustomerAgent` (`SalariedAgent`, `StudentAgent`, `MerchantAgent`, `FraudsterAgent`), `Rule` (`VelocityRule`, `LargeAmountRule`, `RoundTripRule`), and the `Reportable` interface (`Statement`, `AuditReport`).

---

## (b) Multiple Inheritance & MRO

`SavingsAccount` uses a stateless mixin via `class SavingsAccount(InterestBearing, Account)`, and `YouthSavingsAccount` subclasses `SavingsAccount`. Because `InterestBearing` has no `__init__`, `Account.__init__` runs cleanly while Python's C3 MRO resolves methods as:

```text
SavingsAccount.__mro__:
(SavingsAccount, InterestBearing, Account, ABC, object)

YouthSavingsAccount.__mro__:
(YouthSavingsAccount, SavingsAccount, InterestBearing, Account, ABC, object)
```

Placing `InterestBearing` **before** `Account` means `SavingsAccount` and `YouthSavingsAccount` pick up `InterestBearing.daily_interest()` and recursive `backdated_interest(days)` instead of `Account`'s default `Money(0)` methods. `CurrentAccount` and `LoanAccount` fall back to the zero defaults, so `_close_day()` credits interest polymorphically across all accounts.

---

## (c) Exception Strategy (LBYL vs. EAFP)

All 14 custom exceptions inherit from `LedgerError` (`AccountError` → `InsufficientFundsError`, `FrozenAccountError`, `UnknownAccountError`, `WithdrawalLimitError`; `TransactionError` → `NegativeAmountError`, `RollbackError`; `FraudError` → `SuspiciousActivityError`; plus `ConfigError`, `EmptyQueueError`, `EmptyStackError`). Five subclasses store structured fields behind read-only properties.

`Bank.transfer()` ensures atomicity with `try / except / else / finally`: it debits the source first, tries crediting the destination in `try`, refunds the source and increments `_rollbacks` in `except LedgerError`, increments `_transfers_done` in `else`, and asserts both balances stay non-negative in `finally`. Every file read and write in `ledger/files.py` uses a `with` context manager.

We use **LBYL** for cheap, expected checks (`if account.is_frozen: continue` in `_close_day()`, `if iban not in self._accounts:` in `Bank.__getitem__()`) and **EAFP** where failures require cleanup or logging (`Bank.transfer()` rolling back on `LedgerError`, `Bank.execute()` logging rejections, and `FraudMonitor.scan()` catching `SuspiciousActivityError`).

---

## (d) Custom ADTs & Operation Costs

Both ADTs hide their underlying Python lists behind narrow public APIs. `PaymentQueue` (FIFO) uses `_items` plus a moving `_front` index to avoid O(n) `list.pop(0)`; `UndoStack` (LIFO) stores applied transactions for `Bank.rollback_last()`.

| ADT | Operations | Cost | Empty Error |
|---|---|---|---|
| `PaymentQueue` (FIFO) | `enqueue`, `dequeue`, `peek`, `is_empty`, `__len__` | **O(1)** | `EmptyQueueError` |
| `UndoStack` (LIFO) | `push`, `pop`, `peek`, `is_empty`, `__len__` | **O(1)** | `EmptyStackError` |

The trade-off in `PaymentQueue` is memory: advancing `_front` keeps `dequeue()` O(1), while dequeued slots stay allocated in `_items` until the simulation ends.

---

## (e) Testing Strategy & Real Bugs Caught

The `unittest` suite has **51 passing tests across 8 files** (`test_money`, `test_accounts`, `test_transactions`, `test_queue`, `test_transfer_atomicity`, `test_fraud`, `test_files`, `test_simulation`). Tests verify exception types with `assertRaises`, atomic rollbacks, seeded determinism, and the daily conservation invariant (`balances + money_out == opening_deposits + money_in`) checked in `AuditReport.check_invariant()`.

Two real bugs caught during testing:
1. **Double-counted transfer stats on undo:** `Transfer.reverse()` initially called `Bank.transfer()` directly, inflating `_transfers_tried` and `_transfers_done` during rollbacks. Adding `count_stats: bool = True` and passing `count_stats=False` from `Transfer.reverse()` fixed the counts while keeping transfers atomic.
2. **Unbounded recursion on negative back-dating:** `InterestBearing._compound()` only stopped at `days == 0`, so negative `days` caused a `RecursionError`. Validating `days < 0` with `TransactionError` prevented the crash.

---

## (f) Limitations & Future Refactors

Three clean next steps: (1) compacting `PaymentQueue._items = _items[_front:]` once `_front` passes half the list length to bound memory on multi-year runs; (2) subtracting unpaid `LoanAccount.remaining()` debt inside `Customer.net_worth()` instead of summing repaid principal alongside deposits; and (3) adding an unfreeze workflow or interactive REPL to query accounts live.