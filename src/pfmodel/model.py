"""Annual project finance model for a greenfield utility-scale solar project.

One function, run_model(), turns an assumptions dict into a full cash flow
waterfall: generation -> revenue (contracted PPA, then merchant tail) -> opex
-> CFADS -> sculpted senior debt -> taxes (MACRS + ITC transfer) -> unlevered
and levered cash flows, IRRs, NPV, DSCR and LCOE.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass

import numpy as np
import numpy_financial as npf

# 5-year MACRS half-year convention (IRS Pub. 946, Table A-1)
MACRS_5 = [0.20, 0.32, 0.192, 0.1152, 0.1152, 0.0576]

BASE = {
    # Project
    "capacity_mwac": 200.0,
    "dc_ac_ratio": 1.30,
    "capex_per_wdc": 1.10,            # all-in EPC + interconnection + development, $/Wdc
    "life_years": 35,
    # Energy
    "net_cf_ac": 0.26,                # year-1 net AC capacity factor (P50)
    "degradation": 0.005,             # per year
    "availability": 0.99,
    # Revenue
    "ppa_price": 52.0,                # $/MWh, year 1
    "ppa_escalator": 0.0,
    "ppa_tenor": 15,                  # years contracted, then merchant
    "merchant_price": 34.0,           # $/MWh realized solar capture price in first merchant year (real 2026 basis escalated below)
    "merchant_escalator": 0.02,
    # Costs
    "fixed_opex_per_kwac": 22.0,      # O&M, asset mgmt, insurance, land; $/kWac-yr in year 1
    "opex_escalator": 0.025,
    "property_tax_pct_capex": 0.005,  # of capex per year
    "decom_per_wdc": 0.03,            # end-of-life cost net of salvage, $/Wdc
    # Tax
    "tax_rate": 0.21,
    "itc_rate": 0.30,                 # 0.0 = no credit case
    "itc_transfer_price": 0.92,       # $ received per $1 of credit sold (IRC 6418 transfer)
    # Debt
    "debt_rate": 0.065,
    "debt_tenor": 15,
    "target_dscr": 1.30,
    "upfront_fee": 0.0125,            # % of debt
    # Valuation
    "unlevered_discount": 0.075,
    "equity_hurdle": 0.09,
}


@dataclass
class Result:
    years: np.ndarray
    table: dict           # name -> np.ndarray (length life+1, index 0 = construction/COD)
    metrics: dict


def capex_total(a: dict) -> float:
    return a["capacity_mwac"] * a["dc_ac_ratio"] * 1e6 * a["capex_per_wdc"]


def run_model(a: dict | None = None, gen_mult: np.ndarray | None = None,
              merch_mult: np.ndarray | None = None,
              sized_ds: np.ndarray | None = None) -> Result:
    """Run the model. gen_mult / merch_mult are optional per-year multipliers
    (length life_years) used by the Monte Carlo; 1.0 everywhere = P50 case.
    sized_ds: debt service schedule fixed at financial close (from the P50 run),
    so a Monte Carlo path tests that debt instead of re-sizing it."""
    a = copy.deepcopy(BASE if a is None else {**BASE, **a})
    n = int(a["life_years"])
    yrs = np.arange(0, n + 1)            # 0 = financial close / COD; 1..n operating years
    op = yrs >= 1
    t = np.where(op, yrs, 0)

    gen_mult = np.ones(n) if gen_mult is None else np.asarray(gen_mult, float)
    merch_mult = np.ones(n) if merch_mult is None else np.asarray(merch_mult, float)
    gm = np.concatenate([[0.0], gen_mult])
    mm = np.concatenate([[0.0], merch_mult])

    capex = capex_total(a)

    # Generation (MWh)
    gen = (a["capacity_mwac"] * 8760 * a["net_cf_ac"] * a["availability"]
           * (1 - a["degradation"]) ** np.maximum(t - 1, 0)) * op * gm

    # Revenue
    contracted = op & (yrs <= a["ppa_tenor"])
    merchant = op & (yrs > a["ppa_tenor"])
    ppa_px = a["ppa_price"] * (1 + a["ppa_escalator"]) ** np.maximum(t - 1, 0)
    merch_px = a["merchant_price"] * (1 + a["merchant_escalator"]) ** np.maximum(t - 1, 0) * mm
    price = np.where(contracted, ppa_px, np.where(merchant, merch_px, 0.0))
    revenue = gen * price

    # Operating costs
    opex = (a["fixed_opex_per_kwac"] * a["capacity_mwac"] * 1000
            * (1 + a["opex_escalator"]) ** np.maximum(t - 1, 0)) * op
    prop_tax = a["property_tax_pct_capex"] * capex * op
    decom = np.zeros(n + 1)
    decom[n] = a["decom_per_wdc"] * a["capacity_mwac"] * a["dc_ac_ratio"] * 1e6
    ebitda = revenue - opex - prop_tax - decom
    cfads = ebitda.copy()

    # Senior debt: sculpted so DSCR = target in every year of the tenor (P50 CFADS)
    tenor = int(a["debt_tenor"])
    ds_target = np.zeros(n + 1)
    if sized_ds is not None:
        ds_target[:] = sized_ds
    else:
        ds_target[1: tenor + 1] = np.maximum(cfads[1: tenor + 1], 0) / a["target_dscr"]
    disc = (1 + a["debt_rate"]) ** -yrs
    debt = float(np.sum(ds_target[1: tenor + 1] * disc[1: tenor + 1]))
    bal = np.zeros(n + 1)
    interest = np.zeros(n + 1)
    principal = np.zeros(n + 1)
    bal[0] = debt
    for y in range(1, tenor + 1):
        interest[y] = bal[y - 1] * a["debt_rate"]
        principal[y] = ds_target[y] - interest[y]
        bal[y] = bal[y - 1] - principal[y]
    debt_service = interest + principal
    fee = a["upfront_fee"] * debt

    # Tax: ITC sold via transfer; depreciable basis reduced by half the ITC
    itc = a["itc_rate"] * capex
    itc_cash = np.zeros(n + 1)
    itc_cash[1] = itc * a["itc_transfer_price"]      # received after placed-in-service year
    basis = capex * (1 - 0.5 * a["itc_rate"])
    dep = np.zeros(n + 1)
    for i, r in enumerate(MACRS_5):
        dep[1 + i] = basis * r
    # Discount on credit sale is deductible-loss-neutral here (kept simple, conservative)
    taxable_unlev = ebitda - dep
    tax_unlev = -taxable_unlev * a["tax_rate"]        # negative taxable income = benefit (sponsor has tax capacity)
    taxable_lev = ebitda - dep - interest - np.where(yrs == 1, fee, 0)
    tax_lev = -taxable_lev * a["tax_rate"]

    unlev = ebitda + tax_unlev + itc_cash
    unlev[0] -= capex
    equity_in = capex + fee - debt
    lev = ebitda - debt_service + tax_lev + itc_cash
    lev[0] -= equity_in

    dscr = np.where(debt_service > 0, cfads / np.where(debt_service > 0, debt_service, 1), np.nan)

    # LCOE (pre-tax-credit view: PV of costs / PV of MWh at unlevered rate)
    d = (1 + a["unlevered_discount"]) ** -yrs
    lcoe = (capex + np.sum((opex + prop_tax + decom) * d)) / np.sum(gen * d)

    metrics = {
        "capex_$m": capex / 1e6,
        "debt_$m": debt / 1e6,
        "gearing_%": 100 * debt / capex,
        "equity_$m": equity_in / 1e6,
        "itc_cash_$m": itc_cash.sum() / 1e6,
        "year1_gen_gwh": gen[1] / 1e3,
        "year1_revenue_$m": revenue[1] / 1e6,
        "year1_ebitda_$m": ebitda[1] / 1e6,
        "unlevered_irr_%": 100 * npf.irr(unlev),
        "equity_irr_%": 100 * npf.irr(lev),
        "npv_unlevered_$m": float(np.sum(unlev * d)) / 1e6,
        "min_dscr": float(np.nanmin(dscr[1: tenor + 1])),
        "avg_dscr": float(np.nanmean(dscr[1: tenor + 1])),
        "lcoe_$mwh": lcoe,
    }
    table = {
        "generation_mwh": gen, "price_$mwh": price, "revenue": revenue, "opex": opex,
        "property_tax": prop_tax, "decommissioning": decom, "ebitda_cfads": ebitda,
        "interest": interest, "principal": principal, "debt_service": debt_service,
        "debt_balance": bal, "dscr": dscr, "depreciation": dep, "itc_transfer_cash": itc_cash,
        "tax_unlevered": tax_unlev, "tax_levered": tax_lev,
        "unlevered_cf": unlev, "levered_cf": lev,
    }
    res = Result(yrs, table, metrics)
    res.assumptions = a
    res.sized_ds = ds_target
    return res
