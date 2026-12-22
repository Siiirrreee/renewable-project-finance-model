"""Write a live, formula-driven Excel version of the model (Assumptions -> CashFlow -> Summary),
plus value sheets for the tornado, scenarios and Monte Carlo results."""
from __future__ import annotations

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as col

from .model import BASE, MACRS_5

BLUE = Font(color="0000CC")              # inputs
BOLD = Font(bold=True)
HEAD = PatternFill("solid", fgColor="1F3864")
HFONT = Font(bold=True, color="FFFFFF")
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
THIN = Border(bottom=Side(style="thin", color="999999"))

INPUTS = [
    ("Project", None, None),
    ("capacity_mwac", "Capacity (MWac)", "0.0"),
    ("dc_ac_ratio", "DC/AC ratio", "0.00"),
    ("capex_per_wdc", "All-in capex ($/Wdc)", "$0.00"),
    ("life_years", "Operating life (years)", "0"),
    ("Energy", None, None),
    ("net_cf_ac", "Net AC capacity factor, year 1 (P50)", "0.0%"),
    ("degradation", "Annual degradation", "0.00%"),
    ("availability", "Availability", "0.0%"),
    ("Revenue", None, None),
    ("ppa_price", "PPA price, year 1 ($/MWh)", "$0.00"),
    ("ppa_escalator", "PPA escalator", "0.0%"),
    ("ppa_tenor", "PPA tenor (years)", "0"),
    ("merchant_price", "Merchant capture price, yr-1 basis ($/MWh)", "$0.00"),
    ("merchant_escalator", "Merchant price escalator", "0.0%"),
    ("Costs", None, None),
    ("fixed_opex_per_kwac", "Fixed opex ($/kWac-yr)", "$0.00"),
    ("opex_escalator", "Opex escalator", "0.0%"),
    ("property_tax_pct_capex", "Property tax (% of capex)", "0.00%"),
    ("decom_per_wdc", "Decommissioning net of salvage ($/Wdc)", "$0.00"),
    ("Tax", None, None),
    ("tax_rate", "Federal tax rate", "0.0%"),
    ("itc_rate", "ITC rate (0% = no credit)", "0.0%"),
    ("itc_transfer_price", "ITC transfer price ($ per $1 credit)", "$0.00"),
    ("Debt", None, None),
    ("debt_rate", "Senior debt all-in rate", "0.00%"),
    ("debt_tenor", "Debt tenor (years)", "0"),
    ("target_dscr", "Sculpting DSCR (x)", "0.00x"),
    ("upfront_fee", "Upfront fee (% of debt)", "0.00%"),
    ("Valuation", None, None),
    ("unlevered_discount", "Unlevered discount rate", "0.0%"),
    ("equity_hurdle", "Equity hurdle IRR", "0.0%"),
]


def _assumptions(ws) -> dict:
    ws["A1"] = "Assumptions (blue = input; change any value and every sheet recalculates)"
    ws["A1"].font = Font(bold=True, size=13)
    ref, r = {}, 3
    for key, label, fmt in INPUTS:
        if label is None:
            ws.cell(r, 1, key).font = BOLD
            ws.cell(r, 1).border = THIN
        else:
            ws.cell(r, 1, label)
            c = ws.cell(r, 2, BASE[key])
            c.font, c.fill, c.number_format = BLUE, INPUT_FILL, fmt
            ref[key] = f"Assumptions!$B${r}"
        r += 1
    r += 1
    ws.cell(r, 1, "Derived").font = BOLD
    ws.cell(r + 1, 1, "Total capex ($)")
    ws.cell(r + 1, 2, f"={ref['capacity_mwac']}*{ref['dc_ac_ratio']}*1000000*{ref['capex_per_wdc']}").number_format = "$#,##0"
    ref["capex"] = f"Assumptions!$B${r + 1}"
    ws.cell(r + 2, 1, "Depreciable basis ($) = capex x (1 - ITC/2)")
    ws.cell(r + 2, 2, f"={ref['capex']}*(1-0.5*{ref['itc_rate']})").number_format = "$#,##0"
    ref["basis"] = f"Assumptions!$B${r + 2}"
    ws.cell(r + 4, 1, "5-yr MACRS (half-year)").font = BOLD
    for i, m in enumerate(MACRS_5):
        ws.cell(r + 5 + i, 1, f"Year {i + 1}")
        ws.cell(r + 5 + i, 2, m).number_format = "0.00%"
    ref["macrs"] = [f"Assumptions!$B${r + 5 + i}" for i in range(len(MACRS_5))]
    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["B"].width = 16
    return ref


ROWS = ["Year", "Operating flag", "Contracted flag", "Generation (MWh)", "Price ($/MWh)",
        "Revenue", "Fixed opex", "Property tax", "Decommissioning", "EBITDA = CFADS",
        "Debt flag", "Sculpted debt service", "Debt at close", "Opening balance", "Interest",
        "Principal", "Closing balance", "DSCR", "Depreciation (MACRS)", "ITC transfer cash",
        "Upfront fee", "Tax - unlevered (+ = benefit)", "Tax - levered (+ = benefit)", "Capex",
        "Unlevered after-tax cash flow", "Equity contribution", "Levered (equity) cash flow"]


def _cashflow(ws, ref: dict) -> dict:
    n = BASE["life_years"]
    R = {name: i + 3 for i, name in enumerate(ROWS)}   # row numbers
    ws["A1"] = "Annual cash flow waterfall ($, formulas)"
    ws["A1"].font = Font(bold=True, size=13)
    for name, r in R.items():
        ws.cell(r, 1, name)
        if name in ("EBITDA = CFADS", "Unlevered after-tax cash flow", "Levered (equity) cash flow", "Year"):
            ws.cell(r, 1).font = BOLD
    first, last = col(2), col(2 + n)
    for j in range(n + 1):
        c = col(2 + j)
        p = col(1 + j)                 # previous column
        y = f"{c}${R['Year']}"
        g = lambda key: ref[key]
        f = {
            "Year": j,
            "Operating flag": f"=IF({y}>=1,1,0)",
            "Contracted flag": f"=IF(AND({y}>=1,{y}<={g('ppa_tenor')}),1,0)",
            "Generation (MWh)": f"={g('capacity_mwac')}*8760*{g('net_cf_ac')}*{g('availability')}*(1-{g('degradation')})^MAX({y}-1,0)*{c}{R['Operating flag']}",
            "Price ($/MWh)": f"=IF({c}{R['Contracted flag']}=1,{g('ppa_price')}*(1+{g('ppa_escalator')})^MAX({y}-1,0),IF({c}{R['Operating flag']}=1,{g('merchant_price')}*(1+{g('merchant_escalator')})^MAX({y}-1,0),0))",
            "Revenue": f"={c}{R['Generation (MWh)']}*{c}{R['Price ($/MWh)']}",
            "Fixed opex": f"={g('fixed_opex_per_kwac')}*{g('capacity_mwac')}*1000*(1+{g('opex_escalator')})^MAX({y}-1,0)*{c}{R['Operating flag']}",
            "Property tax": f"={g('property_tax_pct_capex')}*{ref['capex']}*{c}{R['Operating flag']}",
            "Decommissioning": f"=IF({y}={g('life_years')},{g('decom_per_wdc')}*{g('capacity_mwac')}*{g('dc_ac_ratio')}*1000000,0)",
            "EBITDA = CFADS": f"={c}{R['Revenue']}-{c}{R['Fixed opex']}-{c}{R['Property tax']}-{c}{R['Decommissioning']}",
            "Debt flag": f"=IF(AND({y}>=1,{y}<={g('debt_tenor')}),1,0)",
            "Sculpted debt service": f"=MAX({c}{R['EBITDA = CFADS']},0)/{g('target_dscr')}*{c}{R['Debt flag']}",
            "Debt at close": (f"=NPV({g('debt_rate')},{col(3)}{R['Sculpted debt service']}:{last}{R['Sculpted debt service']})" if j == 0 else None),
            "Opening balance": (None if j == 0 else (f"=$B${R['Debt at close']}" if j == 1 else f"={p}{R['Closing balance']}")),
            "Interest": (0 if j == 0 else f"={c}{R['Opening balance']}*{g('debt_rate')}*{c}{R['Debt flag']}"),
            "Principal": (0 if j == 0 else f"={c}{R['Sculpted debt service']}-{c}{R['Interest']}"),
            "Closing balance": (f"=$B${R['Debt at close']}" if j == 0 else f"={c}{R['Opening balance']}-{c}{R['Principal']}"),
            "DSCR": f'=IF({c}{R["Sculpted debt service"]}>0,{c}{R["EBITDA = CFADS"]}/{c}{R["Sculpted debt service"]},"")',
            "Depreciation (MACRS)": (f"={ref['basis']}*{ref['macrs'][j - 1]}" if 1 <= j <= len(MACRS_5) else 0),
            "ITC transfer cash": f"=IF({y}=1,{g('itc_rate')}*{ref['capex']}*{g('itc_transfer_price')},0)",
            "Upfront fee": f"=IF({y}=1,{g('upfront_fee')}*$B${R['Debt at close']},0)",
            "Tax - unlevered (+ = benefit)": f"=-({c}{R['EBITDA = CFADS']}-{c}{R['Depreciation (MACRS)']})*{g('tax_rate')}",
            "Tax - levered (+ = benefit)": f"=-({c}{R['EBITDA = CFADS']}-{c}{R['Depreciation (MACRS)']}-{c}{R['Interest']}-{c}{R['Upfront fee']})*{g('tax_rate')}",
            "Capex": f"=IF({y}=0,-{ref['capex']},0)",
            "Unlevered after-tax cash flow": f"={c}{R['EBITDA = CFADS']}+{c}{R['Tax - unlevered (+ = benefit)']}+{c}{R['ITC transfer cash']}+{c}{R['Capex']}",
            "Equity contribution": (f"=-({ref['capex']}+{g('upfront_fee')}*$B${R['Debt at close']}-$B${R['Debt at close']})" if j == 0 else 0),
            "Levered (equity) cash flow": f"={c}{R['EBITDA = CFADS']}-{c}{R['Sculpted debt service']}+{c}{R['Tax - levered (+ = benefit)']}+{c}{R['ITC transfer cash']}+{c}{R['Equity contribution']}",
        }
        for name, v in f.items():
            if v is None:
                continue
            cell = ws.cell(R[name], 2 + j, v)
            if name == "Year":
                cell.font, cell.fill, cell.alignment = HFONT, HEAD, Alignment(horizontal="center")
            elif name in ("Operating flag", "Contracted flag", "Debt flag"):
                cell.number_format = "0"
            elif name == "Price ($/MWh)":
                cell.number_format = "$0.00"
            elif name == "DSCR":
                cell.number_format = "0.00x"
            elif name == "Generation (MWh)":
                cell.number_format = "#,##0"
            else:
                cell.number_format = '#,##0;(#,##0);"-"'
    ws.cell(R["Year"], 1).fill = HEAD
    ws.cell(R["Year"], 1).font = HFONT
    ws.column_dimensions["A"].width = 32
    for j in range(n + 1):
        ws.column_dimensions[col(2 + j)].width = 13
    ws.freeze_panes = "B4"
    R["first"], R["last"] = first, last
    return R


def _summary(ws, ref: dict, R: dict) -> None:
    f, l, n2 = R["first"], R["last"], col(3)
    cf = "CashFlow!"
    ws["A1"] = "Investment summary (live formulas)"
    ws["A1"].font = Font(bold=True, size=13)
    rows = [
        ("Total capex", f"={ref['capex']}", "$#,##0"),
        ("Senior debt at close", f"={cf}$B${R['Debt at close']}", "$#,##0"),
        ("Gearing (debt / capex)", f"=B4/B3", "0.0%"),
        ("Sponsor equity (incl. fee)", f"=-{cf}$B${R['Equity contribution']}", "$#,##0"),
        ("ITC transfer proceeds", f"=SUM({cf}{f}{R['ITC transfer cash']}:{l}{R['ITC transfer cash']})", "$#,##0"),
        ("Year-1 generation (MWh)", f"={cf}{n2}{R['Generation (MWh)']}", "#,##0"),
        ("Year-1 revenue", f"={cf}{n2}{R['Revenue']}", "$#,##0"),
        ("Year-1 EBITDA", f"={cf}{n2}{R['EBITDA = CFADS']}", "$#,##0"),
        ("Unlevered after-tax IRR", f"=IRR({cf}{f}{R['Unlevered after-tax cash flow']}:{l}{R['Unlevered after-tax cash flow']})", "0.00%"),
        ("Equity IRR", f"=IRR({cf}{f}{R['Levered (equity) cash flow']}:{l}{R['Levered (equity) cash flow']})", "0.00%"),
        ("Unlevered NPV @ discount rate", f"={cf}{f}{R['Unlevered after-tax cash flow']}+NPV({ref['unlevered_discount']},{cf}{n2}{R['Unlevered after-tax cash flow']}:{l}{R['Unlevered after-tax cash flow']})", "$#,##0;($#,##0)"),
        ("Minimum DSCR", f"=MIN({cf}{n2}{R['DSCR']}:{l}{R['DSCR']})", "0.00x"),
        ("LCOE before tax credit ($/MWh)", f"=({ref['capex']}+NPV({ref['unlevered_discount']},{cf}{n2}{R['Fixed opex']}:{l}{R['Fixed opex']})+NPV({ref['unlevered_discount']},{cf}{n2}{R['Property tax']}:{l}{R['Property tax']})+NPV({ref['unlevered_discount']},{cf}{n2}{R['Decommissioning']}:{l}{R['Decommissioning']}))/NPV({ref['unlevered_discount']},{cf}{n2}{R['Generation (MWh)']}:{l}{R['Generation (MWh)']})", "$0.00"),
        ("Equity IRR vs. hurdle", f'=IF(B12>={ref["equity_hurdle"]},"Clears hurdle","Below hurdle")', None),
    ]
    for i, (label, formula, fmt) in enumerate(rows):
        ws.cell(3 + i, 1, label)
        c = ws.cell(3 + i, 2, formula)
        if fmt:
            c.number_format = fmt
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 18


def _table(ws, title: str, header: list[str], rows: list[list], fmts: list[str | None]) -> None:
    ws["A1"] = title
    ws["A1"].font = Font(bold=True, size=13)
    for j, h in enumerate(header):
        c = ws.cell(3, 1 + j, h)
        c.font, c.fill = HFONT, HEAD
    for i, row in enumerate(rows):
        for j, v in enumerate(row):
            c = ws.cell(4 + i, 1 + j, v)
            if fmts[j]:
                c.number_format = fmts[j]
    ws.column_dimensions["A"].width = 40
    for j in range(1, len(header)):
        ws.column_dimensions[col(1 + j)].width = 18


def build_workbook(path: str, tornado_rows: list, scenario_rows: list, mc: dict, be: dict) -> None:
    wb = Workbook()
    wa = wb.active
    wa.title = "Assumptions"
    ref = _assumptions(wa)
    R = _cashflow(wb.create_sheet("CashFlow"), ref)
    _summary(wb.create_sheet("Summary"), ref, R)
    _table(wb.create_sheet("Sensitivity"), "Equity IRR sensitivity (Python engine, one driver at a time)",
           ["Driver (downside / upside)", "Downside IRR %", "Base IRR %", "Upside IRR %", "Swing (pts)"],
           [[r["driver"], r["downside"], r["base"], r["upside"], r["swing"]] for r in tornado_rows],
           [None, "0.00", "0.00", "0.00", "0.00"])
    _table(wb.create_sheet("Scenarios"), "Scenario analysis",
           ["Scenario", "Equity IRR %", "Unlevered IRR %", "Unlevered NPV $m", "Debt $m", "Min DSCR"],
           [[s["scenario"], s["equity_irr_%"], s["unlevered_irr_%"], s["npv_unlevered_$m"], s["debt_$m"], s["min_dscr"]]
            for s in scenario_rows],
           [None, "0.00", "0.00", "0.0", "0.0", "0.00"])
    _table(wb.create_sheet("Risk"), f"Monte Carlo ({mc['paths']:,} paths) and breakevens",
           ["Metric", "Value"],
           [["Equity IRR P50 (%)", mc["equity_irr_p50_%"]],
            ["Equity IRR P90 (%) - exceeded in 90% of paths", mc["equity_irr_p90_%"]],
            ["Equity IRR P10 (%)", mc["equity_irr_p10_%"]],
            ["Probability equity IRR < hurdle (%)", mc["prob_irr_below_hurdle_%"]],
            ["Minimum DSCR, P90 path", mc["min_dscr_p90"]],
            ["Probability min DSCR < 1.00x (%)", mc["prob_dscr_below_1_%"]],
            ["Unlevered NPV P90 ($m)", mc["npv_p90_$m"]],
            ["PPA price for 9% equity IRR ($/MWh)", be["ppa_for_hurdle"]],
            ["Capex for 9% equity IRR at $52 PPA ($/Wdc)", be["capex_for_hurdle"]],
            ["PPA price for 9% equity IRR with no ITC ($/MWh)", be["ppa_for_hurdle_no_itc"]]],
           [None, "0.00"])
    wb.move_sheet("Summary", offset=-2)
    wb.save(path)
