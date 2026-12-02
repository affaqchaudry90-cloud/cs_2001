"""Multi-day banking simulation engine for LEDGER."""

from collections.abc import Iterator
import random

from ledger.accounts import LoanAccount
from ledger.agents import (
    CustomerAgent,
    FraudsterAgent,
    MerchantAgent,
    SalariedAgent,
    StudentAgent,
)
from ledger.bank import Bank, Customer
from ledger.exceptions import ConfigError
from ledger.files import CustomerSpec
from ledger.fraud import FraudMonitor, LargeAmountRule, RoundTripRule, VelocityRule
from ledger.money import Money
from ledger.reports import AuditReport
from ledger.scheduler import PaymentQueue, ScheduledPayment
from ledger.transactions import FeeCharge, InterestCredit, Transfer

_BRANCH_CITIES: dict[str, str] = {
    "KHI": "Karachi",
    "LHR": "Lahore",
    "ISB": "Islamabad",
}
_FRAUD_STRATEGIES: tuple[str, ...] = ("velocity", "large", "round_trip")
_LOAN_PRINCIPAL = Money.from_rupees(120_000)
_LOAN_INSTALMENT = Money.from_rupees(10_000)
_LATE_PENALTY = Money.from_rupees(500)
_MAX_PAYMENT_ATTEMPTS = 3


class Simulation:
    """Drives a seeded multi-day simulation of customers, payments, and fraud."""

    def __init__(self, specs: list[CustomerSpec], days: int, seed: int) -> None:
        """Initialize the bank, agents, fraud monitor, and payment queue."""
        if not specs:
            raise ConfigError("simulation requires at least one customer spec")
        if days < 1:
            raise ConfigError(f"simulation days must be >= 1, got {days}")

        self._bank = Bank("LEDGER")
        self._agents: list[CustomerAgent] = []
        self._monitor = FraudMonitor(
            [VelocityRule(), LargeAmountRule(), RoundTripRule()]
        )
        self._payments = PaymentQueue()
        self._standing: list[ScheduledPayment] = []
        self._fraudsters: set[str] = set()
        self._days = days
        self._rng = random.Random(seed)
        self._setup(specs)

    @property
    def bank(self) -> Bank:
        """Return the underlying Bank instance."""
        return self._bank

    def _open_spec_account(
        self,
        spec: CustomerSpec,
        customer: Customer,
        holders: list[Customer],
    ) -> str:
        """Open the account(s) described by spec and return the primary IBAN."""
        if spec.account_kind == "loan":
            primary = self._bank.open_account(holders, "current", spec.opening)
            loan = self._bank.open_loan(customer, _LOAN_PRINCIPAL, _LOAN_INSTALMENT)
            self._standing.append(
                ScheduledPayment(
                    from_iban=primary.iban,
                    to_iban=loan.iban,
                    amount=loan.instalment,
                    due_day=15,
                )
            )
            return primary.iban

        account = self._bank.open_account(holders, spec.account_kind, spec.opening)
        if spec.opened_days_ago > 0:
            self._bank.backdate_interest(
                account.iban,
                from_day=1 - spec.opened_days_ago,
                today=1,
            )
        return account.iban

    def _setup(self, specs: list[CustomerSpec]) -> None:
        """Create branches, customers, accounts, mule accounts, and agents."""
        by_name: dict[str, Customer] = {}
        ordered_customers: list[tuple[CustomerSpec, Customer]] = []

        for idx, spec in enumerate(specs, start=1):
            city = _BRANCH_CITIES.get(spec.branch.upper(), spec.branch)
            branch = self._bank.open_branch(spec.branch, city)
            customer = Customer(f"C{idx:03d}", spec.name, branch)
            self._bank.add_customer(customer)
            by_name[spec.name] = customer
            ordered_customers.append((spec, customer))

        primary_ibans: dict[str, str] = {}
        shops: list[str] = []

        for spec, customer in ordered_customers:
            holders = [customer]
            if spec.joint_with:
                partner = by_name.get(spec.joint_with)
                if partner is None:
                    raise ConfigError(
                        f"unknown joint_with customer: {spec.joint_with}"
                    )
                holders.append(partner)

            iban = self._open_spec_account(spec, customer, holders)
            primary_ibans[customer.customer_id] = iban
            if spec.agent == "merchant":
                shops.append(iban)

        fraud_idx = 0
        for spec, customer in ordered_customers:
            iban = primary_ibans[customer.customer_id]
            if spec.agent == "salaried":
                agent: CustomerAgent = SalariedAgent(
                    customer, iban, shops, self._rng
                )
            elif spec.agent == "student":
                agent = StudentAgent(customer, iban, shops, self._rng)
            elif spec.agent == "merchant":
                agent = MerchantAgent(customer, iban, shops, self._rng)
            elif spec.agent == "fraudster":
                m1 = self._bank.open_account([customer], "current", Money(0))
                m2 = self._bank.open_account([customer], "current", Money(0))
                strategy = _FRAUD_STRATEGIES[fraud_idx % len(_FRAUD_STRATEGIES)]
                if self._days >= 20:
                    attack_day = 5 + (fraud_idx * 3) % (self._days - 5)
                else:
                    attack_day = min(self._days, 2 + fraud_idx)
                fraud_idx += 1
                self._fraudsters.add(customer.customer_id)
                agent = FraudsterAgent(
                    customer=customer,
                    iban=iban,
                    shops=shops,
                    rng=self._rng,
                    mules=[m1.iban, m2.iban],
                    strategy=strategy,
                    attack_day=attack_day,
                )
            else:
                raise ConfigError(f"unknown agent type: {spec.agent}")
            self._agents.append(agent)

    def _process_payments(self, day: int) -> None:
        """Enqueue due standing orders and drain today's PaymentQueue."""
        for order in self._standing:
            if day % 30 == order.due_day % 30:
                target = self._bank[order.to_iban]
                if isinstance(target, LoanAccount) and target.is_paid_off():
                    continue
                self._payments.enqueue(
                    ScheduledPayment(
                        from_iban=order.from_iban,
                        to_iban=order.to_iban,
                        amount=order.amount,
                        due_day=day,
                    )
                )

        pending = len(self._payments)
        for _ in range(pending):
            payment = self._payments.dequeue()
            if payment.due_day > day:
                self._payments.enqueue(payment)
                continue

            tx = Transfer(
                tx_id=self._bank.next_tx_id(),
                day=day,
                amount=payment.amount,
                from_iban=payment.from_iban,
                to_iban=payment.to_iban,
            )
            if not self._bank.execute(tx) and payment.attempts < _MAX_PAYMENT_ATTEMPTS:
                self._payments.enqueue(payment.with_penalty(_LATE_PENALTY))

    def _close_day(self, day: int) -> None:
        """Scan for fraud, credit daily interest, and apply monthly fees."""
        self._monitor.scan(day, self._bank)

        for account in self._bank:
            if account.is_frozen:
                continue
            earned = account.daily_interest()
            if earned > Money(0):
                self._bank.execute(
                    InterestCredit(
                        tx_id=self._bank.next_tx_id(),
                        day=day,
                        amount=earned,
                        iban=account.iban,
                    )
                )

        if day % 30 == 0:
            for account in self._bank:
                if account.is_frozen:
                    continue
                fee = account.monthly_fee()
                if fee > Money(0):
                    self._bank.execute(
                        FeeCharge(
                            tx_id=self._bank.next_tx_id(),
                            day=day,
                            amount=fee,
                            iban=account.iban,
                            reason="monthly maintenance fee",
                        )
                    )
        AuditReport(self._bank, self._monitor, self._fraudsters).check_invariant()

    def days(self) -> Iterator[int]:
        """Yield banking day numbers from 1 through self._days."""
        for day in range(1, self._days + 1):
            yield day

    def run_day(self, day: int) -> None:
        """Execute scheduled payments, agent actions, and end-of-day closing."""
        self._process_payments(day)
        for agent in self._agents:
            for tx in agent.act(day, self._bank):
                self._bank.execute(tx)
        self._close_day(day)

    def run(self) -> AuditReport:
        """Execute the full simulation and return a verified AuditReport."""
        for day in self.days():
            self.run_day(day)
        report = AuditReport(self._bank, self._monitor, self._fraudsters)
        report.check_invariant()
        return report

    def __repr__(self) -> str:
        """Return a concise summary of this simulation."""
        return (
            f"Simulation(agents={len(self._agents)}, "
            f"days={self._days}, accounts={len(self._bank)})"
        )