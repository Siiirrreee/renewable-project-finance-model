"""Run the full analysis: base case, sensitivities, scenarios, breakevens, Monte Carlo,
charts, the formula-driven Excel model and a results JSON."""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).parent / "src"))
from pfmodel.analysis import breakevens, monte_carlo, scenarios, tornado  # noqa: E402
from pfmodel.excel import build_workbook  # noqa: E402
from pfmodel.model import BASE, run_model  # noqa: E402

OUT, VIS = Path("output"), Path("visuals")
OUT.mkdir(exist_ok=True)
VIS.mkdir(exist_ok=True)
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
NAVY, ORANGE, GREY = "#1F3864", "#E07B39", "#9AA5B1"


def main(paths: int = 5000) -> dict:
    base = run_model()
    tor = tornado()
    scen = scenarios()
    be = breakevens()
    mc = monte_carlo(paths)

    # 1. Cash flow waterfall
    t = base.table
    y = base.years
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.bar(y, t["ebitda_cfads"] / 1e6, color=NAVY, label="CFADS")
    ax.bar(y, -t["debt_service"] / 1e6, color=ORANGE, label="Debt service")
    ax.plot(y, t["levered_cf"] / 1e6 * (y > 0), color="black", lw=1.4, label="Equity cash flow")
    ax.axvline(BASE["ppa_tenor"] + 0.5, color=GREY, ls="--")
    ax.text(BASE["ppa_tenor"] + 0.8, ax.get_ylim()[1] * 0.7, "PPA ends -> merchant", color="#555")
    ax.set(xlabel="Operating year", ylabel="$ millions", title="Contracted cash flow carries the debt; merchant tail goes to equity")
    ax.legend(frameon=False, ncol=3, loc="upper right")
    fig.tight_layout()
    fig.savefig(VIS / "cash_flow.png", dpi=160)
    plt.close(fig)

    # 2. Tornado
    fig, ax = plt.subplots(figsize=(8, 4.2))
    b = tor[0]["base"]
    for i, r in enumerate(reversed(tor)):
        ax.barh(i, r["downside"] - b, left=b, color=ORANGE)
        ax.barh(i, r["upside"] - b, left=b, color=NAVY)
    ax.set_yticks(range(len(tor)), [r["driver"] for r in reversed(tor)])
    ax.axvline(b, color="black", lw=1)
    ax.axvline(BASE["equity_hurdle"] * 100, color="green", ls="--", label=f"{BASE['equity_hurdle']:.0%} hurdle")
    ax.set(xlabel="Equity IRR (%)", title=f"What moves equity returns (base {b:.1f}%)")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(VIS / "tornado.png", dpi=160)
    plt.close(fig)

    # 3. Monte Carlo distribution
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.hist(mc["irr"][~np.isnan(mc["irr"])], bins=60, color=NAVY, alpha=0.85)
    for v, lab, c in [(mc["equity_irr_p90_%"], "P90", ORANGE), (mc["equity_irr_p50_%"], "P50", "black"),
                      (BASE["equity_hurdle"] * 100, "Hurdle", "green")]:
        ax.axvline(v, color=c, ls="--")
        ax.text(v, ax.get_ylim()[1] * 0.92, f" {lab} {v:.1f}%", color=c)
    ax.set(xlabel="Equity IRR (%)", ylabel="Paths",
           title=f"{mc['paths']:,} paths: generation and merchant-price uncertainty")
    fig.tight_layout()
    fig.savefig(VIS / "monte_carlo.png", dpi=160)
    plt.close(fig)

    # 4. Breakeven PPA curve
    prices = np.arange(44, 66, 1.0)
    irrs = [run_model({"ppa_price": p}).metrics["equity_irr_%"] for p in prices]
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.plot(prices, irrs, color=NAVY, lw=2)
    ax.axhline(BASE["equity_hurdle"] * 100, color="green", ls="--")
    ax.axvline(be["ppa_for_hurdle"], color=ORANGE, ls="--")
    ax.text(be["ppa_for_hurdle"] + 0.3, min(irrs) + 0.5, f"${be['ppa_for_hurdle']:.2f}/MWh")
    ax.set(xlabel="PPA price ($/MWh)", ylabel="Equity IRR (%)", title="PPA price needed to clear the hurdle")
    fig.tight_layout()
    fig.savefig(VIS / "breakeven_ppa.png", dpi=160)
    plt.close(fig)

    build_workbook(str(OUT / "solar_project_finance_model.xlsx"), tor, scen, mc, be)

    results = {
        "base": base.metrics,
        "breakevens": be,
        "monte_carlo": {k: v for k, v in mc.items() if not isinstance(v, np.ndarray)},
        "scenarios": scen,
        "tornado": tor,
    }
    (OUT / "results.json").write_text(json.dumps(results, indent=2))
    return results


if __name__ == "__main__":
    res = main()
    for k, v in res["base"].items():
        print(f"{k:22s} {v:,.2f}")
    print(json.dumps(res["breakevens"], indent=1))
    print(json.dumps(res["monte_carlo"], indent=1))
