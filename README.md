# Greenfield Solar Project Finance Model

An investment evaluation of a hypothetical **200 MWac (260 MWdc) West Texas (ERCOT) solar project**, built the way a developer's investment team screens a greenfield opportunity: a formula-driven Excel model, a matching Python engine, sculpted senior debt, a 30% investment tax credit sold by transfer, MACRS depreciation, sensitivities, scenarios, breakevens and a Monte Carlo of generation and merchant-price risk.

> **Question:** At a $52/MWh, 15-year PPA, does this project clear a 9% equity hurdle? If not, what has to be true for it to?

![Cash flow](visuals/cash_flow.png)

## Recommendation (base case)

**Do not proceed at $52/MWh. Re-price or re-scope.**

| Metric | Base case |
|---|---|
| Capex | $286.0M ($1.10/Wdc) |
| Sculpted senior debt (1.30x DSCR, 15 yrs, 6.5%) | $117.4M (41% gearing) |
| ITC transfer proceeds (30% credit at $0.92) | $78.9M |
| Year-1 generation / revenue / EBITDA | 451 GWh / $23.5M / $17.6M |
| Unlevered after-tax IRR | 6.1% |
| **Equity IRR** | **6.6% (below the 9% hurdle)** |
| Unlevered NPV @ 7.5% | -$24.3M |
| LCOE before tax credit | $71.39/MWh |

- **Breakevens.** The project clears 9% at a **PPA of $58.22/MWh** (+12%) or **all-in capex of $0.97/Wdc** (-11%). Without the ITC the PPA would need to be about **$106/MWh**, so tax credit eligibility (begin-construction / placed-in-service rules) is the single most important diligence item.
- **Leverage barely helps.** Debt at 6.5% costs more than the 6.1% unlevered return, so the equity IRR sits only 0.5 pts above the project IRR.
- **Biggest value drivers** (tornado): capacity factor, capex, merchant capture price and PPA price each swing equity IRR by about 3.2-3.5 points.
- **Risk.** Across 5,000 Monte Carlo paths, P50 equity IRR is 6.5%, P90 is 4.5%, and 96.6% of paths miss the hurdle. With debt sculpted on P50 cash flow, **6.1% of paths have a year with DSCR below 1.00x**, which supports sizing debt on P90/P99 generation instead.

| Scenario | Equity IRR | Unlevered IRR | Unlevered NPV |
|---|---|---|---|
| Base case (ITC 30%, PPA $52) | 6.6% | 6.1% | -$24.3M |
| No tax credit | 2.7% | 3.4% | -$90.3M |
| Capex +15% (tariffs / supply chain) | 4.6% | 4.8% | -$52.0M |
| Merchant tail -30% (cannibalization) | 4.0% | 4.6% | -$41.7M |
| Shorter PPA (10 yr) + merchant | 5.9% | 5.7% | -$30.2M |
| Upside: PPA $58, capex $1.00/Wdc | 11.8% | 8.2% | +$10.8M |

| Tornado | Monte Carlo |
|---|---|
| ![Tornado](visuals/tornado.png) | ![Monte Carlo](visuals/monte_carlo.png) |

![Breakeven PPA](visuals/breakeven_ppa.png)

## What's in the model

| Piece | Detail |
|---|---|
| Excel (`output/solar_project_finance_model.xlsx`) | **Assumptions** (blue inputs) → **CashFlow** (35-year waterfall, every cell a formula) → **Summary** (IRR, NPV, DSCR, LCOE, hurdle check). Change an input and everything recalculates. Plus Sensitivity, Scenarios and Risk sheets |
| Revenue | Fixed-price PPA for 15 years, then a merchant tail at a solar capture price escalating 2%/yr |
| Generation | P50 net capacity factor, availability and 0.5%/yr degradation |
| Debt | Sculpted so DSCR = 1.30x in every year of the tenor; debt = PV of the sculpted debt service; upfront fee |
| Tax | 30% ITC sold under IRC §6418 transfer at $0.92; depreciable basis reduced by half the ITC; 5-year MACRS; 21% federal rate with sponsor tax capacity |
| Monte Carlo | Long-term resource error (4%) + inter-annual variability (5%) on generation; AR(1) lognormal shocks (30% vol) on merchant prices; debt held at its P50 sizing |
| Checks | Excel recalculated in LibreOffice ties to the Python engine to the dollar; pytest checks sculpting, full repayment, sources = uses, breakeven solve and IRR |

## Run it

```bash
pip install -r requirements.txt
python main.py     # results.json, charts, Excel model (5,000 Monte Carlo paths, a few seconds)
pytest -q
```

## Limitations

- Illustrative inputs, not a real project. Capex, PPA and capture prices are reasonable 2026 ERCOT solar values, not quotes.
- Tax credit eligibility is assumed. Current law ties wind and solar credits to begin-construction and placed-in-service deadlines; the no-credit scenario shows the downside.
- No tax equity partnership flip, no construction period or bridge loan, no storage, no basis or shape risk beyond the capture-price assumption, no state margin tax.
- Debt is sized on P50 with one DSCR; lenders usually size on the lower of P50 and P99 1-year cases.

## What I'd add next

- A tax equity partnership flip (pre/post-flip allocations, target flip IRR) next to the transfer structure
- A 4-hour battery with ERCOT ancillary and arbitrage revenue
- Hourly shape and basis risk from ERCOT nodal prices
- P99 debt sizing and a debt service reserve account

_Educational project. Not investment advice._
