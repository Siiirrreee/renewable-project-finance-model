"""Sensitivities, breakeven pricing, scenarios and Monte Carlo risk on top of run_model()."""
from __future__ import annotations

import numpy as np
import numpy_financial as npf

from .model import BASE, run_model


def solve(param: str, target_metric: str, target: float, lo: float, hi: float,
          base: dict | None = None, tol: float = 1e-4) -> float:
    """Bisection: value of `param` at which `target_metric` hits `target` (metric increasing in param)."""
    base = base or {}
    f = lambda x: run_model({**base, param: x}).metrics[target_metric] - target
    flo, fhi = f(lo), f(hi)
    if flo * fhi > 0:
        return float("nan")
    for _ in range(80):
        mid = (lo + hi) / 2
        fm = f(mid)
        if abs(fm) < tol:
            return mid
        if (fm > 0) == (fhi > 0):
            hi, fhi = mid, fm
        else:
            lo, flo = mid, fm
    return (lo + hi) / 2


# (label, param, low value, high value)
SENSITIVITIES = [
    ("Capex $/Wdc (0.99 / 1.21)", "capex_per_wdc", 1.21, 0.99),
    ("Capacity factor (24% / 28%)", "net_cf_ac", 0.24, 0.28),
    ("PPA price $/MWh (47 / 57)", "ppa_price", 47.0, 57.0),
    ("Merchant price $/MWh (25 / 43)", "merchant_price", 25.5, 42.5),
    ("Debt rate (7.5% / 5.5%)", "debt_rate", 0.075, 0.055),
    ("Fixed opex $/kWac-yr (26 / 18)", "fixed_opex_per_kwac", 26.0, 18.0),
    ("ITC transfer price (0.88 / 0.95)", "itc_transfer_price", 0.88, 0.95),
    ("Degradation (0.7% / 0.3%)", "degradation", 0.007, 0.003),
]


def tornado(metric: str = "equity_irr_%") -> list[dict]:
    base = run_model().metrics[metric]
    rows = []
    for label, p, lo, hi in SENSITIVITIES:
        down = run_model({p: lo}).metrics[metric]
        up = run_model({p: hi}).metrics[metric]
        rows.append({"driver": label, "downside": down, "upside": up, "base": base,
                     "swing": abs(up - down)})
    return sorted(rows, key=lambda r: -r["swing"])


SCENARIOS = {
    "Base case (ITC 30%, PPA $52)": {},
    "No tax credit": {"itc_rate": 0.0},
    "Capex +15% (tariffs / supply chain)": {"capex_per_wdc": 1.265},
    "Merchant tail -30% (cannibalization)": {"merchant_price": 23.8},
    "Shorter PPA (10 yr) + merchant": {"ppa_tenor": 10, "debt_tenor": 10},
    "Upside: PPA $58, capex $1.00": {"ppa_price": 58.0, "capex_per_wdc": 1.00},
}


def scenarios() -> list[dict]:
    out = []
    for name, ov in SCENARIOS.items():
        m = run_model(ov).metrics
        out.append({"scenario": name, **{k: m[k] for k in
                    ["equity_irr_%", "unlevered_irr_%", "npv_unlevered_$m", "debt_$m", "min_dscr"]}})
    return out


def monte_carlo(n_paths: int = 5000, seed: int = 7, gen_iav: float = 0.05,
                resource_unc: float = 0.04, merch_vol: float = 0.30, merch_rho: float = 0.8) -> dict:
    """Generation risk: long-term resource error (one draw per path) + independent
    inter-annual variability. Merchant risk: lognormal AR(1) shocks on the capture price.
    Debt stays sized on P50 CFADS, so each path tests the same loan."""
    rng = np.random.default_rng(seed)
    base = run_model()
    n = BASE["life_years"]
    irr, min_dscr, npv, p_breach = [], [], [], []
    for _ in range(n_paths):
        lt = rng.normal(0, resource_unc)
        gen_mult = np.clip(1 + lt + rng.normal(0, gen_iav, n), 0.6, 1.4)
        z = np.zeros(n)
        e = rng.normal(0, 1, n)
        for i in range(n):
            z[i] = (merch_rho * z[i - 1] if i else 0) + np.sqrt(1 - merch_rho ** 2) * e[i]
        merch_mult = np.exp(merch_vol * z - 0.5 * merch_vol ** 2)
        r = run_model(gen_mult=gen_mult, merch_mult=merch_mult, sized_ds=base.sized_ds)
        irr.append(r.metrics["equity_irr_%"])
        min_dscr.append(r.metrics["min_dscr"])
        npv.append(r.metrics["npv_unlevered_$m"])
        p_breach.append(r.metrics["min_dscr"] < 1.0)
    irr, min_dscr, npv = map(np.array, (irr, min_dscr, npv))
    return {
        "paths": n_paths,
        "irr": irr, "min_dscr": min_dscr, "npv": npv,
        "irr_undefined_paths": int(np.isnan(irr).sum()),
        "equity_irr_p50_%": float(np.nanpercentile(irr, 50)),
        "equity_irr_p90_%": float(np.nanpercentile(irr, 10)),   # P90 = exceeded in 90% of paths
        "equity_irr_p10_%": float(np.nanpercentile(irr, 90)),
        "prob_irr_below_hurdle_%": float(100 * np.mean(~(irr >= BASE["equity_hurdle"] * 100))),
        "min_dscr_p90": float(np.percentile(min_dscr, 10)),
        "prob_dscr_below_1_%": float(100 * np.mean(p_breach)),
        "npv_p90_$m": float(np.percentile(npv, 10)),
    }


def breakevens() -> dict:
    h = BASE["equity_hurdle"] * 100
    return {
        "ppa_for_hurdle": solve("ppa_price", "equity_irr_%", h, 45, 90),
        "capex_for_hurdle": _capex_breakeven(h),
        "ppa_for_hurdle_no_itc": solve("ppa_price", "equity_irr_%", h, 45, 120, base={"itc_rate": 0.0}),
    }


def _capex_breakeven(h: float) -> float:
    lo, hi = 0.5, 2.0   # IRR falls as capex rises
    f = lambda x: run_model({"capex_per_wdc": x}).metrics["equity_irr_%"] - h
    for _ in range(80):
        mid = (lo + hi) / 2
        if f(mid) > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2
