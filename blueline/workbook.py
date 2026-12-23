"""Write the takeoff, clash list and schedule checks to an Excel bid workbook with live formulas."""

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

INK, PAPER, INPUT = "12355B", "E8F0F8", "FFF6C2"
F = "Arial"


def _sheet(wb, title, headers, widths):
    ws = wb.create_sheet(title)
    for c, (h, w) in enumerate(zip(headers, widths), 1):
        cell = ws.cell(1, c, h)
        cell.font = Font(name=F, size=10, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=INK)
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(c)].width = w
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = "A2"
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:1"
    return ws


def write(path, bid, clashes, checks, late):
    wb = Workbook()
    front = wb.active
    front.title = "Bid summary"

    bs = _sheet(wb, "Bid items", ["Division", "Item", "Measured quantity", "Unit", "Waste %", "Order quantity",
                                  "Unit price ($)", "Amount ($)", "Counted without the duplicate check"],
                [18, 34, 13, 8, 9, 13, 13, 15, 18])
    for r, g in enumerate(bid, 2):
        waste = 0
        row = [g["division"], g["item"], round(g["quantity"], 2), g["unit"], waste, f"=C{r}*(1+E{r})", None,
               f"=F{r}*G{r}", round(g["naive"], 2)]
        for c, v in enumerate(row, 1):
            cell = bs.cell(r, c, v)
            cell.font = Font(name=F, size=10, color="0000FF" if c in (5, 7) else "000000")
        fmt = "#,##0" if g["unit"] in ("ea", "kg") else "#,##0.00"
        for c in (3, 6, 9):
            bs.cell(r, c).number_format = fmt
        bs.cell(r, 5).number_format, bs.cell(r, 7).number_format = "0%", "#,##0.00"
        bs.cell(r, 8).number_format = '#,##0.00;-#,##0.00;"-"'
        for c in (5, 7):
            bs.cell(r, c).fill = PatternFill("solid", fgColor=INPUT)
        if round(g["naive"], 2) != round(g["quantity"], 2):
            bs.cell(r, 9).font = Font(name=F, size=10, bold=True, color="C0392B")
    last = len(bid) + 1
    limit = DataValidation(type="decimal", operator="between", formula1="0", formula2="1", showErrorMessage=True,
                           error="Enter waste as a percentage between 0% and 100%")
    limit.add(f"E2:E{last}")
    bs.add_data_validation(limit)
    bs.auto_filter.ref = f"A1:I{last}"

    ty = _sheet(wb, "By type", ["Division", "Item", "Type", "Quantity", "Unit"], [18, 34, 62, 12, 8])
    r = 2
    for g in bid:
        for name, q in g["types"].items():
            for c, v in enumerate([g["division"], g["item"], name, round(q, 2), g["unit"]], 1):
                ty.cell(r, c, v).font = Font(name=F, size=10)
            r += 1
    ty.auto_filter.ref = f"A1:E{r - 1}"

    cl = _sheet(wb, "Clashes", ["Kind", "Level", "Trade", "Part", "Size", "Runs into", "Overlap (mm)", "Status", "Note"],
                [24, 12, 13, 44, 12, 46, 12, 12, 40])
    listed = [c for c in clashes if c["kind"] != "Routed in framing"]
    for r, c in enumerate(listed, 2):
        for k, v in enumerate([c["kind"], c["level"], c["a_model"], c["a_type"], c["size"], c["b_type"],
                               round(c["overlap"] * 1000), "Open", None], 1):
            cl.cell(r, k, v).font = Font(name=F, size=10)
        for k in (8, 9):
            cl.cell(r, k).fill = PatternFill("solid", fgColor=INPUT)
    pick = DataValidation(type="list", formula1='"Open,In review,Resolved,Accepted"', showErrorMessage=True)
    pick.add(f"H2:H{max(2, len(listed) + 1)}")
    cl.add_data_validation(pick)
    cl.auto_filter.ref = f"A1:I{len(listed) + 1}"

    sc = _sheet(wb, "Schedule checks", ["Check", "Found", "Out of", "Share", "Limit", "Result", "Why it matters"],
                [36, 9, 9, 10, 9, 10, 80])
    for r, h in enumerate(checks, 2):
        row = [h["check"], h["count"], h["of"], f"=IF(C{r}=0,0,B{r}/C{r})", h["limit"],
               f'=IF(D{r}<=E{r},"Pass","Fail")', h["why"]]
        for c, v in enumerate(row, 1):
            sc.cell(r, c, v).font = Font(name=F, size=10)
        sc.cell(r, 4).number_format = sc.cell(r, 5).number_format = "0.0%"

    lt = _sheet(wb, "Site progress", ["Task", "Task (English)", "Planned start", "Planned finish", "Parts", "Late parts", "Late share"],
                [46, 46, 13, 13, 9, 10, 11])
    for r, t in enumerate(late, 2):
        for c, v in enumerate([t["name"], t["english"], t["start"], t["finish"], t["parts"], t["late"],
                               f"=IF(E{r}=0,0,F{r}/E{r})"], 1):
            cell = lt.cell(r, c, v)
            cell.font = Font(name=F, size=10)
            if c in (3, 4):
                cell.number_format = "yyyy-mm-dd"
        lt.cell(r, 7).number_format = "0.0%"

    n_cl, n_sc, n_lt = (max(2, len(x) + 1) for x in (listed, checks, late))
    front["A1"] = "Bid workbook"
    front["A1"].font = Font(name=F, size=16, bold=True, color=INK)
    front["A2"] = "Quantities: Duplex Apartment model. Schedule and site progress: Schependomlaan, Nijmegen. Two different real buildings."
    front["A2"].font = Font(name=F, size=9, italic=True, color="666666")
    front["A3"] = "Yellow cells are yours to fill in: waste, unit prices, clash status. No prices are supplied, because real ones are local and dated."
    front["A3"].font = Font(name=F, size=9, italic=True, color="666666")
    lines = [
        ("Bid items", f"=COUNTA('Bid items'!B2:B{last})", "0"),
        ("Items priced so far", f"=COUNT('Bid items'!G2:G{last})", "0"),
        ("Direct cost of priced items ($)", f"=SUM('Bid items'!H2:H{last})", '#,##0.00;-#,##0.00;"-"'),
        ("Overhead and profit %", 0, "0.0%"),
        ("Bid total ($)", "=B7*(1+B8)", '#,##0.00;-#,##0.00;"-"'),
        ("Open clashes", f"=COUNTIF(Clashes!H2:H{n_cl},\"Open\")", "0"),
        ("Schedule checks failed", f"=COUNTIF('Schedule checks'!F2:F{n_sc},\"Fail\")", "0"),
        ("Building parts tracked on site", f"=SUM('Site progress'!E2:E{n_lt})", "#,##0"),
        ("Of those, late", f"=SUM('Site progress'!F2:F{n_lt})", "#,##0"),
    ]
    for r, (label, value, fmt) in enumerate(lines, 5):
        front.cell(r, 1, label).font = Font(name=F, size=11)
        v = front.cell(r, 2, value)
        v.font = Font(name=F, size=11, bold=True, color="0000FF" if r == 8 else "000000")
        v.number_format = fmt
        if r == 8:
            v.fill = PatternFill("solid", fgColor=INPUT)
    assert front["A7"].value.startswith("Direct cost") and front["A8"].value.startswith("Overhead")
    front.column_dimensions["A"].width, front.column_dimensions["B"].width = 38, 18
    front.sheet_view.showGridLines = False
    wb.calculation.fullCalcOnLoad = True
    wb.save(path)
