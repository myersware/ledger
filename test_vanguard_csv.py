"""tools/vanguard_csv.py conversion + importer grouping of its row types."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
import vanguard_csv, importer

SAMPLE = """Account Number,Investment Name,Symbol,Shares,Share Price,Total Value,
12345678,VANGUARD FEDERAL MONEY MARKET INVESTOR CL,VMFXX,100.00,1,100.00,



Account Number,Trade Date,Settlement Date,Transaction Type,Transaction Description,Investment Name,Symbol,Shares,Share Price,Principal Amount,Commissions and Fees,Net Amount,Accrued Interest,Account Type,
12345678,2025-06-20,2025-06-20,Dividend,Dividend Received,FUND A,VTCLX,0.00000,1.0,148.11,0.0,148.11,0.0,CASH,
12345678,2025-06-20,2025-06-20,Reinvestment,Dividend Reinvestment,FUND A,VTCLX,0.48300,306.65,-148.11,0.0,-148.11,0.0,CASH,
12345678,2025-05-30,2025-05-30,Reinvestment,Dividend Reinvestment,MM,VMFXX,0.00000,0.0,-109.11,0.0,-109.11,0.0,CASH,
12345678,2025-05-30,2025-05-30,Dividend,Dividend Received,MM,VMFXX,0.00000,0.0,109.11,0.0,109.11,0.0,CASH,
12345678,2026-10-30,2026-10-30,Withdrawal,Withdrawal via Electronic Bank Transfer,CASH,,0.00000,0.0,-5000.00,0.0,-5000.00,0.0,CASH,
12345678,2026-10-30,2026-10-30,Sweep out,Sweep Out Of Settlement Fund,MM,VMFXX,0.00000,1.0,5000.00,0.0,5000.00,0.0,CASH,
12345678,2026-10-31,2026-10-31,Exchange,Exchange,MM,VMFXX,1.0,1.0,1.00,0.0,1.00,0.0,CASH,
"""

with tempfile.TemporaryDirectory() as d:
    src = os.path.join(d, "v.csv"); open(src, "w").write(SAMPLE)
    rows = vanguard_csv.convert(vanguard_csv.read(src), "vg")
    assert len(rows) == 5, rows
    assert all("12345678" not in str(r) for r in rows)
    by = {(r["date"], r["type"]): r for r in rows}
    assert by[("2025-06-20", "reinvest")]["quantity"] == "0.48300" and by[("2025-06-20", "reinvest")]["price"] == "306.65"
    mm = by[("2025-05-30", "reinvest")]; assert mm["quantity"] == "109.11" and mm["price"] == "1"
    assert by[("2026-10-30", "mmsell")]["quantity"] == "5000.00"
    assert vanguard_csv.convert(vanguard_csv.read(src), "vg")[0]["txn_id"] == rows[0]["txn_id"]  # stable ids
    for i, r in enumerate(rows): r["_c"] = importer.cents(r["amount"]); r["_line"] = i
    g = {(x["date"], x["action"]) for x in importer.inv_groups(rows)}
    assert g == {("2025-05-30", "ReinvDiv"), ("2025-06-20", "ReinvDiv"), ("2026-10-30", "XOut"), ("2026-10-30", "Sell"), ("2026-10-31", "?")}, g
print("ok")
