"""Input schema for companies/<T>/assumptions.yaml and quality.yaml.

Every numeric input carries provenance (source, date, type). The schema enforces the framework's
non-negotiables: SBC counted exactly once, acquisitions deducted when they drive growth, each
risk modelled through exactly one channel, probabilities summing to 1, a multibagger scenario for
speculative / private names, and no capitalised peak margin without justification.
"""
from __future__ import annotations

import datetime as dt
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

InputType = Literal["reported", "adjusted", "consensus", "assumption", "calc", "judgement"]
Channel = Literal["growth", "margin", "multiple", "discount_rate", "probability"]
Variant = Literal[
    "standard",
    "embedded_lending",
    "serial_acquirer",
    "heico_type",
    "retail_rollout",
    "broker_lender",
    "holdco_nav",
    "private_preipo",
]
ExitMetric = Literal["ebit", "ebita", "ebitda", "nopat", "owner_fcf", "harvest_fcf", "revenue"]
Sleeve = Literal["core", "satellite", "speculative", "watchlist"]

ANCHOR_YEARS = (1, 5, 10, 15)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Provenance(Strict):
    source: str
    date: dt.date | str
    type: InputType
    note: Optional[str] = None


class Input(Provenance):
    """A single sourced scalar."""

    value: float


class Anchors(Provenance):
    """Values for Year 1, 5, 10 and 15 (exact-year values, not averages). Linear interpolation
    between anchors; Year 0 is not part of the forecast."""

    y1: float
    y5: float
    y10: float
    y15: float
    y20: Optional[float] = None                # optional long-run anchors (engine horizon 30 years since 2026-12-08)
    y30: Optional[float] = None

    def as_list(self) -> list[float]:
        return [self.y1, self.y5, self.y10, self.y15]


class AnchorOverride(Strict):
    """Partial override used inside scenarios (missing years inherit from base)."""

    y1: Optional[float] = None
    y5: Optional[float] = None
    y10: Optional[float] = None
    y15: Optional[float] = None
    y20: Optional[float] = None
    y30: Optional[float] = None
    note: Optional[str] = None


class Market(Strict):
    price: Input                               # in trading currency
    trading_currency: str
    fx_trading_to_reporting: Input             # 1 unit trading ccy = x reporting ccy
    shares_diluted: Input                      # millions
    net_debt: Input                            # millions, reporting ccy; negative = net cash
    lease_liabilities: Optional[Input] = None  # millions; added to net debt when material
    include_leases_in_net_debt: bool = False
    other_claims: Optional[Input] = None       # minorities, prefs, earn-outs (millions)
    current_multiple_override: Optional[Input] = None  # optional normalised current multiple


class BaseYear(Strict):
    label: str                                 # e.g. "FY2025" or "LTM Q3-2026"
    revenue: Input                             # millions, reporting ccy
    ebit_margin: Optional[Input] = None        # reported, for context
    peak_ebit_margin: Input                    # historical peak (for terminal guard)


class History(Strict):
    multiple_range: Optional[list[float]] = None  # [low, high] for the exit metric
    multiple_range_source: Optional[str] = None
    median_multiple: Optional[float] = None       # own historical median (trailing) for the exit metric
    clean_years: Optional[int] = None             # number of reliable year-end observations
    reliable: Optional[bool] = None               # False: distorted denominators / bad data -> no blend

    @field_validator("multiple_range")
    @classmethod
    def _two(cls, v):
        if v is not None and (len(v) != 2 or v[0] > v[1]):
            raise ValueError("multiple_range must be [low, high]")
        return v


class WaccAdder(Strict):
    name: str
    value: float
    risk: Optional[str] = None                 # must reference a risk with channel discount_rate
    rationale: str


class Wacc(Strict):
    base: Input                                # e.g. 0.09 (pre-adders)
    adders: list[WaccAdder] = Field(default_factory=list)

    def total(self) -> float:
        return self.base.value + sum(a.value for a in self.adders)


class Drivers(Strict):
    organic_growth: Anchors
    acquired_growth: Optional[Anchors] = None
    ebit_margin: Anchors
    da_pct_rev: Anchors
    maint_capex_pct_rev: Anchors
    growth_capex_pct_rev: Anchors
    nwc_pct_delta_rev: Anchors                 # ΔNWC = x × ΔRevenue
    sbc_pct_rev: Anchors
    cash_tax_rate: Anchors
    other_net_dilution: Optional[Anchors] = None  # non-SBC share change per year (+ issuance / − buyback NOT funded by FCF)
    sbc_dilution_rate: Optional[Anchors] = None   # only for sbc_treatment = dilution
    acquisitions_ev_sales: Optional[Input] = None # purchase EV / acquired revenue
    amortisation_pct_rev: Optional[Anchors] = None  # acquired-intangible amortisation (EBITA)


DRIVER_FIELDS = [
    "organic_growth", "acquired_growth", "ebit_margin", "da_pct_rev", "maint_capex_pct_rev",
    "growth_capex_pct_rev", "nwc_pct_delta_rev", "sbc_pct_rev", "cash_tax_rate",
    "other_net_dilution", "sbc_dilution_rate", "amortisation_pct_rev",
]


class Terminal(Strict):
    growth: Input
    ronic: Input
    growth_justification: Optional[str] = None   # required if g > 3%
    margin_justification: Optional[str] = None   # required if terminal margin > peak

    @model_validator(mode="after")
    def _check(self):
        if self.growth.value > 0.03 and not self.growth_justification:
            raise ValueError("terminal growth > 3% requires growth_justification")
        if self.ronic.value <= self.growth.value:
            raise ValueError("terminal RONIC must exceed terminal growth")
        return self


class PremiumItem(Strict):
    name: str
    value: float                               # fraction, e.g. 0.10 = +10% on the justified multiple
    evidence: Optional[str] = None
    risk: Optional[str] = None                 # discounts may reference a 'multiple' channel risk


class Exit(Strict):
    metric: ExitMetric = "ebit"
    premiums: list[PremiumItem] = Field(default_factory=list)
    discounts: list[PremiumItem] = Field(default_factory=list)
    premium_retention_y10: float = 0.6
    retention_justification: Optional[str] = None
    outside_range_explanation: Optional[str] = None
    # Central exit = w_dcf × justified + (1 − w_dcf) × own historical median (forward-adjusted), then premiums.
    # None -> engine default from conventions (history reliability + economics); 1.0 -> pure DCF.
    history_weight: Optional[float] = None
    history_weight_reason: Optional[str] = None
    economics_deteriorating: bool = False           # evidence of falling incremental returns / weaker moat

    @field_validator("premiums", "discounts")
    @classmethod
    def _nonneg(cls, v):
        for p in v:
            if p.value < 0:
                raise ValueError(f"premium/discount '{p.name}' must be entered as a positive magnitude")
        return v

    @model_validator(mode="after")
    def _ret(self):
        if not 0 <= self.premium_retention_y10 <= 1:
            raise ValueError("premium_retention_y10 must be in [0, 1]")
        if self.history_weight is not None and not 0 <= self.history_weight <= 1:
            raise ValueError("history_weight must be in [0, 1]")
        if self.premium_retention_y10 > 0.8 and not self.retention_justification:
            raise ValueError("premium_retention_y10 > 0.8 requires retention_justification (elite, secularly advantaged only)")
        return self

    def net_premium(self) -> float:
        return sum(p.value for p in self.premiums) - sum(d.value for d in self.discounts)


class RiskApplied(Strict):
    risk: str
    channel: Channel


class TailEvent(Strict):
    """Discrete loss event (e.g. Taiwan blockade): from `year` onward a fraction `value_loss` of the business is lost."""
    year: int
    value_loss: float
    rationale: str

    @model_validator(mode="after")
    def _chk(self):
        if not 1 <= self.year <= 15 or not 0 < self.value_loss <= 1:
            raise ValueError("tail_event: year in 1..15, value_loss in (0, 1]")
        return self


class Scenario(Strict):
    probability: float
    narrative: str
    overrides: dict[str, AnchorOverride] = Field(default_factory=dict)
    premium_shift: float = 0.0                 # additive to net exit premium
    terminal_growth: Optional[float] = None
    acquisitions_ev_sales: Optional[float] = None   # scenario-specific purchase EV/Sales (e.g. pricier deals in bear)
    tail_event: Optional[TailEvent] = None
    risks_applied: list[RiskApplied] = Field(default_factory=list)

    @field_validator("overrides")
    @classmethod
    def _known(cls, v):
        bad = [k for k in v if k not in DRIVER_FIELDS and k not in VARIANT_ANCHOR_FIELDS]
        if bad:
            raise ValueError(f"unknown override driver(s): {bad}")
        return v


class Risk(Strict):
    name: str
    channel: Channel
    description: str


class MonteCarlo(Strict):
    n: int = 5000
    seed: int = 7
    growth_sd: float = 0.02                    # additive sd on organic growth anchors (correlated)
    margin_sd: float = 0.015                   # additive sd on margin anchors
    multiple_sd: float = 0.15                  # lognormal sd on central exit multiple


class Confidence(Strict):
    rating: Literal["high", "medium", "low"]
    rationale: str


class FX(Strict):
    """Returns are computed in the reporting currency (price converted at spot), then translated to EUR.
    drift_reporting_vs_eur = expected annual appreciation of the REPORTING currency vs EUR.
    drift_trading_vs_eur is the legacy name (kept for old files; same meaning)."""
    drift_reporting_vs_eur: Optional[float] = None
    drift_trading_vs_eur: float = 0.0
    rationale: Optional[str] = None

    def drift(self) -> float:
        return self.drift_reporting_vs_eur if self.drift_reporting_vs_eur is not None else self.drift_trading_vs_eur


# ---- variant parameters -------------------------------------------------------------------

class EmbeddedLending(Strict):
    credit_book_0: Input                       # millions
    credit_book_growth: Anchors
    equity_ratio: Input                        # equity required per unit of book
    terminal_book_growth: Optional[float] = None  # default = terminal growth


class RetailRollout(Strict):
    lease_capital_per_rev: Input               # capitalised lease investment per unit of incremental revenue


class BrokerLender(Strict):
    capital_retention_pct_nopat: Anchors       # share of NOPAT retained as required capital


class Stake(Strict):
    name: str
    value: Input                               # millions, reporting ccy (market or appraised)
    listed: bool = True
    haircut: float = 0.0


class HoldcoNav(Strict):
    stakes: list[Stake]
    holdco_cost_pct_nav: Anchors               # annual central cost as % NAV
    stake_total_return: Anchors                # incl. investee dividends (counted once, here)
    payout_pct_nav: Anchors                    # holdco dividend as % NAV
    strict_exit_discount: Input                # wide discount (floor)
    central_exit_discount: Input               # normalised (e.g. historical average)


class PrivatePreIPO(Strict):
    last_round_valuation: Input                # post-money equity, millions
    last_round_date: dt.date | str
    vehicle_nav_per_unit: Optional[Input] = None  # look-through value per unit held
    audited_financials: bool = False


VARIANT_ANCHOR_FIELDS = [
    "credit_book_growth", "capital_retention_pct_nopat", "stake_total_return", "payout_pct_nav",
    "holdco_cost_pct_nav",
]


class Assumptions(Strict):
    ticker: str
    name: str
    as_of: dt.date
    reporting_currency: str
    sleeve: Sleeve
    variant: Variant = "standard"
    sbc_treatment: Literal["cash", "dilution"] = "cash"
    market: Market
    base_year: BaseYear
    history: History = Field(default_factory=History)
    wacc: Wacc
    drivers: Optional[Drivers] = None          # not used by holdco_nav
    terminal: Optional[Terminal] = None        # not used by holdco_nav
    exit: Exit = Field(default_factory=Exit)
    scenarios: dict[Literal["bear", "base", "bull", "multibagger", "tail"], Scenario]
    risks: list[Risk] = Field(default_factory=list)
    monte_carlo: MonteCarlo = Field(default_factory=MonteCarlo)
    confidence: Confidence
    fx: FX = Field(default_factory=FX)
    embedded_lending: Optional[EmbeddedLending] = None
    retail_rollout: Optional[RetailRollout] = None
    broker_lender: Optional[BrokerLender] = None
    holdco_nav: Optional[HoldcoNav] = None
    private_preipo: Optional[PrivatePreIPO] = None
    ruling_log: list[str] = Field(default_factory=list)   # appended by `expanse apply`
    growth_hint: Optional[dict] = None                    # written by `expanse draft`; informational only

    @model_validator(mode="after")
    def _framework_checks(self):
        errs: list[str] = []
        # scenarios
        if "base" not in self.scenarios:
            errs.append("a 'base' scenario is required")
        p = sum(s.probability for s in self.scenarios.values())
        if abs(p - 1) > 1e-6:
            errs.append(f"scenario probabilities sum to {p:.4f}, must be 1")
        if self.base_overrides_present():
            errs.append("the base scenario must not override drivers (put base values in drivers:)")
        if "tail" in self.scenarios and self.scenarios["tail"].tail_event is None:
            errs.append("scenario 'tail' requires tail_event {year, value_loss, rationale}")
        for nm, sc in self.scenarios.items():
            if sc.tail_event is not None and not any(ra.channel == "probability" for ra in sc.risks_applied):
                errs.append(f"scenario '{nm}' has a tail_event: apply its risk with channel 'probability' in risks_applied")
        if (self.sleeve == "speculative" or self.variant == "private_preipo") and "multibagger" not in self.scenarios:
            errs.append("speculative / private names require an explicit 'multibagger' scenario")

        # variant blocks
        need = {
            "embedded_lending": "embedded_lending", "retail_rollout": "retail_rollout",
            "broker_lender": "broker_lender", "holdco_nav": "holdco_nav",
            "private_preipo": "private_preipo",
        }
        if self.variant in need and getattr(self, need[self.variant]) is None:
            errs.append(f"variant '{self.variant}' requires a '{need[self.variant]}:' block")
        if self.variant != "holdco_nav":
            if self.drivers is None or self.terminal is None:
                errs.append("drivers: and terminal: are required (except holdco_nav)")
            else:
                d = self.drivers
                # SBC exactly once
                if self.sbc_treatment == "dilution" and d.sbc_dilution_rate is None:
                    errs.append("sbc_treatment=dilution requires drivers.sbc_dilution_rate")
                if self.sbc_treatment == "cash" and d.sbc_dilution_rate is not None:
                    errs.append("sbc_treatment=cash: remove sbc_dilution_rate (SBC would be counted twice)")
                # acquisitions deducted when part of growth algorithm
                if d.acquired_growth is not None and max(d.acquired_growth.as_list()) > 0 and d.acquisitions_ev_sales is None:
                    errs.append("acquired_growth > 0 requires drivers.acquisitions_ev_sales (acquisitions must be deducted)")
                if self.variant in ("serial_acquirer", "heico_type") and d.acquired_growth is None:
                    errs.append(f"variant {self.variant} requires drivers.acquired_growth")
                if self.variant == "heico_type" and d.amortisation_pct_rev is None:
                    errs.append("heico_type requires drivers.amortisation_pct_rev (EBITA)")
                if self.exit.metric == "ebita" and d.amortisation_pct_rev is None:
                    errs.append("exit metric ebita requires drivers.amortisation_pct_rev")
                # peak margin guard (base + every scenario)
                peak = self.base_year.peak_ebit_margin.value
                for name, sc in self.scenarios.items():
                    m15 = sc.overrides.get("ebit_margin")
                    m15 = m15.y15 if (m15 and m15.y15 is not None) else d.ebit_margin.y15
                    if m15 > peak + 1e-9 and not self.terminal.margin_justification:
                        errs.append(
                            f"scenario '{name}': terminal (Y15) EBIT margin {m15:.1%} > historical peak "
                            f"{peak:.1%}; add terminal.margin_justification or lower it (peak margins are not capitalised)"
                        )
        if self.variant == "private_preipo" and self.confidence.rating != "low" and not (
            self.private_preipo and self.private_preipo.audited_financials
        ):
            errs.append("private_preipo without audited financials: confidence must be 'low'")

        # one risk, one channel
        declared = {r.name: r.channel for r in self.risks}
        if len(declared) != len(self.risks):
            errs.append("duplicate risk names")
        used: dict[str, set[str]] = {}
        for a in self.wacc.adders:
            if a.risk:
                used.setdefault(a.risk, set()).add("discount_rate")
        for dsc in self.exit.discounts:
            if dsc.risk:
                used.setdefault(dsc.risk, set()).add("multiple")
        for sc in self.scenarios.values():
            for ra in sc.risks_applied:
                used.setdefault(ra.risk, set()).add(ra.channel)
        for risk, chans in used.items():
            if risk not in declared:
                errs.append(f"risk '{risk}' is applied but not declared in risks:")
                continue
            if len(chans) > 1:
                errs.append(f"DOUBLE-COUNT: risk '{risk}' is applied through {sorted(chans)}; pick one channel")
            elif declared[risk] not in chans:
                errs.append(f"risk '{risk}' declared as '{declared[risk]}' but applied via {sorted(chans)}")
        if errs:
            raise ValueError("; ".join(errs))
        return self

    def base_overrides_present(self) -> bool:
        b = self.scenarios.get("base")
        return bool(b and (b.overrides or b.acquisitions_ev_sales is not None or b.tail_event is not None))


# ---- quality ------------------------------------------------------------------------------

FACTORS = [
    "growth_runway", "durability", "moat", "margins_fcf", "economic_spread",
    "dependencies", "capital_allocation", "governance", "balance_sheet",
]


class Evidence(Strict):
    text: str
    type: Literal["reported", "company_claim", "third_party", "calc", "judgement"]
    source: str


class FactorScore(Strict):
    score: float
    evidence: list[Evidence]
    why_not_higher: str
    why_not_lower: str
    weight: float = 1.0
    rescore_note: Optional[str] = None

    @field_validator("score")
    @classmethod
    def _range(cls, v):
        if not 1 <= v <= 5 or (v * 2) != int(v * 2):
            raise ValueError("score must be in [1, 5] in 0.5 steps")
        return v

    @field_validator("evidence")
    @classmethod
    def _ev(cls, v):
        if not v:
            raise ValueError("every factor needs at least one evidence item")
        return v


class SpeculativeInputs(Strict):
    evidence_strength: float                   # 0–1: how proven is the path to the multibagger
    thesis_health: float                       # 0–1: status vs pre-written signals
    rationale: str


class Quality(Strict):
    ticker: str
    as_of: dt.date
    moat_sentence: str
    moat_trend: Literal["widening", "stable", "narrowing"]
    factors: dict[str, FactorScore]
    speculative: Optional[SpeculativeInputs] = None

    @model_validator(mode="after")
    def _all(self):
        missing = [f for f in FACTORS if f not in self.factors]
        extra = [f for f in self.factors if f not in FACTORS]
        if missing or extra:
            raise ValueError(f"factors missing={missing} unknown={extra}")
        if len(self.moat_sentence.split(".")) > 2 and len(self.moat_sentence) > 250:
            raise ValueError("moat_sentence must be one sentence")
        return self
