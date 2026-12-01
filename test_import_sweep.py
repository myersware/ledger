#!/usr/bin/env python3
"""Fidelity $1 core/sweep legs are skipped; same-day dividend+reinvest still collapses to Div. Fresh empty ledger."""
import os, sys
from testempty import Empty, Checker

check = Checker()
E = Empty(8804); api = E.api; E.start()
try:
    imp = os.path.join(E.tmp, "imports")
    slug = "fidelity-brokerage"
    os.makedirs(os.path.join(imp, slug))
    open(os.path.join(imp, slug, f"{slug}_2026-11.csv"), "w").write(
        "date,payee,amount,memo,category,txn_id,account,source,type,security,quantity,price\n"
        "2026-11-11,YOU BOUGHT ACME CORP (ACME) (Cash),-1000.0000,,,plaid:test-buy-acme,fidelity-brokerage,plaid-direct,buy,ACME,10.0000000000,100.00000000\n"
        "2026-11-12,FIDELITY GOVERNMENT MONEY MARKET - REDEMPTION FROM CORE ACCOUNT FIDELITY GOVERNMENT MONEY MARKET (SPAXX) MORNING TRADE (Cash),1000.0000,,,plaid:test-core-redemption,fidelity-brokerage,plaid-direct,sell,SPAXX,-1000.0000000000,1.00000000\n"
        "2026-10-30,FIDELITY GOVERNMENT MONEY MARKET - DIVIDEND RECEIVED FIDELITY GOVERNMENT MONEY MARKET (SPAXX) (Cash),10.0000,,,plaid:test-spaxx-div,fidelity-brokerage,plaid-direct,cash,SPAXX,0.0000000000,0.00000000\n"
        "2026-10-30,FIDELITY GOVERNMENT MONEY MARKET - REINVESTMENT FIDELITY GOVERNMENT MONEY MARKET (SPAXX) (Cash),-10.0000,,,plaid:test-spaxx-reinvest,fidelity-brokerage,plaid-direct,buy,SPAXX,10.0000000000,1.00000000\n"
    )
    br = api("POST", "/api/accounts", dict(name="Fidelity Test", type="Brokerage", opening_balance="10000.00", opening_date="2026-10-01"))[1]["account_id"]
    api("POST", "/api/securities", dict(name="ACME CORP", symbol="ACME", type="Stock"))
    api("POST", "/api/securities", dict(name="FIDELITY GOVERNMENT MONEY MARKET", symbol="SPAXX", type="Mutual Fund"))
    api("POST", "/api/import/mapping", dict(mappings=[dict(slug=slug, account_id=br)]))
    P = lambda: {x["slug"]: x for x in api("GET", "/api/import/preview")[1]}
    p = P()[slug]
    by_id = {r["txn_id"]: r for r in p["rows"]}
    red = by_id["plaid:test-core-redemption"]
    buy = by_id["plaid:test-buy-acme"]
    div = next(r for r in p["rows"] if r["type"] == "Div")
    check("core redemption is skipped with a reason", red["status"] == "skipped" and "core/sweep" in (red.get("reason") or ""), red)
    check("ACME buy is new", buy["status"] == "new" and buy["type"] == "Buy" and buy["quantity"] == 10, buy)
    check("same-day dividend+reinvest still collapses to Div", div["status"] == "new" and div["security"] in ("SPAXX", "FIDELITY GOVERNMENT MONEY MARKET") and abs(div["amount"] - 10) < 0.001, div)
    check("counts: 1 skipped, no new Sell", p["counts"]["skipped"] == 1 and p["counts"]["new"] == 2 and all(r["type"] != "Sell" or r["status"] == "skipped" for r in p["rows"]), p["counts"])
    s, r = api("POST", "/api/import/run", dict(slugs=[slug]))
    check("import runs and does not insert the sweep sell", s == 200 and r.get("accounts"), r)
    tx = api("GET", f"/api/accounts/{br}/register?limit=50")[1]
    acts = [(x.get("action"), x.get("security") or x.get("security_name"), x.get("amount")) for x in tx.get("transactions") or tx.get("rows") or []]
    # register shape may vary; also query via a holdings/preview re-run
    from sqlite3 import connect
    db = connect(E.db)
    rows = list(db.execute("SELECT action, security_name, amount, ext_id FROM transactions WHERE account_id=? AND source='import' ORDER BY date, txn_id", (br,)))
    db.close()
    check("imported actions are Buy and Div only", [r[0] for r in rows] == ["Div", "Buy"], rows)
    check("redemption ext_id was not inserted", all("test-core-redemption" not in (r[3] or "") for r in rows), rows)
    p2 = P()[slug]
    red2 = {r["txn_id"]: r for r in p2["rows"]}["plaid:test-core-redemption"]
    check("re-preview still skips the redemption; it is not new or a sell to import", red2["status"] == "skipped" and p2["counts"]["new"] == 0, (red2, p2["counts"]))
    check("ACME buy is now a duplicate", {r["txn_id"]: r["status"] for r in p2["rows"]}["plaid:test-buy-acme"] == "duplicate")
finally:
    E.stop()
sys.exit(0 if check.ok else 1)
