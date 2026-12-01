"""Vanguard 'spreadsheet-compatible' transaction csv -> Ledger import csv (imports/<slug>/<slug>_<YYYY-MM>.csv).
Usage: python3 tools/vanguard_csv.py VANGUARD.csv SLUG [OUTDIR]   (default OUTDIR imports/SLUG). Reads only; writes one csv.
- holdings section before the transactions is skipped
- Dividend + Reinvestment of the same fund/date/amount -> one 'reinvest' row (ReinvDiv); money-market reinvests use price 1, shares = dollars
- Funds Received / Withdrawal -> cash rows (XIn/XOut); Sweep in/out of the settlement fund -> 'mmbuy'/'mmsell' (Buy/Sell at 1.00, never collapsed)
- Buy / Sell -> buy / sell; anything else -> its own type, which the importer defers
txn_id = 'vg:' + hash(account last 4, date, type, symbol, amount, n-th identical), stable across re-downloads; account numbers are not written."""
import csv, hashlib, io, os, sys
from decimal import Decimal

OUTCOLS = ["date", "payee", "amount", "memo", "category", "txn_id", "account", "source", "type", "security", "quantity", "price"]


def read(path):
    txt = open(path, encoding="utf-8-sig").read().splitlines()
    i = next(i for i, l in enumerate(txt) if l.startswith("Account Number,Trade Date"))
    return [r for r in csv.DictReader(io.StringIO("\n".join(txt[i:]))) if (r.get("Trade Date") or "").strip()]


def convert(rows, slug):
    out, seen, used = [], {}, set()
    D = lambda v: Decimal((v or "0").strip() or "0")
    for i, r in enumerate(rows):
        if i in used: continue
        t, sym, amt = r["Transaction Type"].strip(), (r["Symbol"] or "").strip(), D(r["Net Amount"])
        q, px, typ, date = D(r["Shares"]), D(r["Share Price"]), None, r["Trade Date"].strip()
        if t in ("Dividend", "Reinvestment"):
            other = "Reinvestment" if t == "Dividend" else "Dividend"
            j = next((j for j, x in enumerate(rows) if j not in used and j != i and x["Transaction Type"].strip() == other and x["Trade Date"].strip() == date
                      and (x["Symbol"] or "").strip() == sym and D(x["Net Amount"]) == -amt), None)
            if j is not None:
                used.add(j); rv = r if t == "Reinvestment" else rows[j]
                q, px = D(rv["Shares"]), D(rv["Share Price"])
                if q == 0: q, px = abs(amt), Decimal(1)
                typ, amt = "reinvest", -abs(amt)
            elif t == "Dividend": typ = "cash"
            else: typ = "reinvest"
        elif t == "Funds Received" or t == "Withdrawal": typ, sym = "cash", ""
        elif t == "Sweep in": typ, q, px = "mmbuy", abs(amt), Decimal(1)
        elif t == "Sweep out": typ, q, px = "mmsell", abs(amt), Decimal(1)
        elif t == "Buy": typ = "buy"
        elif t == "Sell": typ = "sell"
        else: typ = t.lower().replace(" ", "-")
        used.add(i)
        k = (r["Account Number"][-4:], date, typ, sym, str(amt)); seen[k] = seen.get(k, 0) + 1
        tid = "vg:" + hashlib.sha1("|".join(k + (str(seen[k]),)).encode()).hexdigest()[:16]
        out.append(dict(date=date, payee=f"{r['Transaction Description'].strip()} {sym}".strip(), amount=str(amt), memo="", category="", txn_id=tid,
                        account=slug, source="vanguard-csv", type=typ, security=sym, quantity=str(abs(q)), price=str(px)))
    return sorted(out, key=lambda x: x["date"])


def main(src, slug, outdir=None):
    rows = convert(read(src), slug); outdir = outdir or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "imports", slug)
    os.makedirs(outdir, exist_ok=True); fn = os.path.join(outdir, f"{slug}_{rows[-1]['date'][:7]}.csv")
    with open(fn, "w", newline="") as f:
        w = csv.DictWriter(f, OUTCOLS); w.writeheader(); w.writerows(rows)
    print(f"{len(rows)} rows -> {fn}"); return fn


if __name__ == "__main__":
    main(*sys.argv[1:4])
