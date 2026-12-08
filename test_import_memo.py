#!/usr/bin/env python3
"""Importer memo rule: Interest Inc / Other Inc from memo text, beating payee history; a source category still wins."""
import os, sys
from testempty import Empty, Checker

check = Checker()
E = Empty(8805); api = E.api; E.start()
try:
    imp = os.path.join(E.tmp, "imports")
    slug = "test-cash"
    os.makedirs(os.path.join(imp, slug))
    open(os.path.join(imp, slug, f"{slug}_2026-12.csv"), "w").write(
        "date,payee,amount,memo,category,txn_id,account,source\n"
        "2026-12-01,Acme Card,1.23,interest deposit | INTEREST,,plaid:test-interest,test-cash,plaid-direct\n"
        "2026-12-02,Acme Card,4.56,Cashback Redemption | CASHBACK,,plaid:test-cashback,test-cash,plaid-direct\n"
        "2026-12-03,Acme Card,0.10,Interest Payout,,plaid:test-payout,test-cash,plaid-direct\n"
        "2026-12-04,Acme Card,2.00,Cashback Rewards,,plaid:test-rewards,test-cash,plaid-direct\n"
        "2026-12-05,Acme Card,-0.25,Cashback Adjustment | CASHBACK,,plaid:test-adjust,test-cash,plaid-direct\n"
        "2026-12-06,Acme Card,3.00,CARD_PURCHASE,,plaid:test-history,test-cash,plaid-direct\n"
        "2026-12-07,New Stand,8.00,Cashback Redemption | CASHBACK,FOOD_AND_DRINK_GROCERIES,plaid:test-plaid,test-cash,plaid-direct\n"
    )
    s, r = api("POST", "/api/categories", dict(name="Interest Inc", kind="income")); check("create Interest Inc", s == 200, r)
    s, r = api("POST", "/api/categories", dict(name="Other Inc", kind="income")); check("create Other Inc", s == 200, r)
    s, r = api("POST", "/api/categories", dict(name="Groceries")); check("create Groceries", s == 200, r)
    s, r = api("POST", "/api/accounts", dict(name="Test Cash", type="Checking", opening_balance="100.00", opening_date="2026-10-01"))
    check("create account", s == 200, r); aid = r["account_id"]
    s, r = api("POST", f"/api/accounts/{aid}/transactions", dict(date="2026-11-30", payee="Acme Card", amount=10, category="Other Inc", memo="prior cashback"))
    check("seed payee history as Other Inc", s == 200, r)
    s, r = api("POST", "/api/import/mapping", dict(mappings=[dict(slug=slug, account_id=aid)]))
    check("mapping confirmed", s == 200, r)
    from sqlite3 import connect
    db = connect(E.db); n0 = db.execute("SELECT count(*) FROM transactions").fetchone()[0]; e0 = db.execute("SELECT coalesce(max(id),0) FROM edit_log").fetchone()[0]; db.close()
    p = {x["slug"]: x for x in api("GET", "/api/import/preview")[1]}[slug]
    by = {r["txn_id"]: r for r in p["rows"]}
    check("interest deposit is Interest Inc via memo-rule, not payee history",
          (by["plaid:test-interest"]["category"], by["plaid:test-interest"]["category_source"], by["plaid:test-interest"]["status"]) == ("Interest Inc", "memo-rule", "new"),
          by["plaid:test-interest"])
    check("Interest Payout is Interest Inc via memo-rule",
          (by["plaid:test-payout"]["category"], by["plaid:test-payout"]["category_source"]) == ("Interest Inc", "memo-rule"), by["plaid:test-payout"])
    check("Cashback Redemption is Other Inc via memo-rule",
          (by["plaid:test-cashback"]["category"], by["plaid:test-cashback"]["category_source"]) == ("Other Inc", "memo-rule"), by["plaid:test-cashback"])
    check("Cashback Rewards is Other Inc via memo-rule",
          (by["plaid:test-rewards"]["category"], by["plaid:test-rewards"]["category_source"]) == ("Other Inc", "memo-rule"), by["plaid:test-rewards"])
    check("Cashback Adjustment is Other Inc via memo-rule",
          (by["plaid:test-adjust"]["category"], by["plaid:test-adjust"]["category_source"]) == ("Other Inc", "memo-rule"), by["plaid:test-adjust"])
    check("unrelated memo still uses payee-history",
          (by["plaid:test-history"]["category"], by["plaid:test-history"]["category_source"]) == ("Other Inc", "payee-history"), by["plaid:test-history"])
    check("source/plaid category still wins over memo-rule",
          (by["plaid:test-plaid"]["category"], by["plaid:test-plaid"]["category_source"]) == ("Groceries", "plaid-map"), by["plaid:test-plaid"])
    db = connect(E.db)
    n1 = db.execute("SELECT count(*) FROM transactions").fetchone()[0]
    e1 = db.execute("SELECT coalesce(max(id),0) FROM edit_log").fetchone()[0]
    db.close()
    check("preview wrote nothing", p["counts"]["new"] == 7 and n1 == n0 and e1 == e0, (p["counts"], n0, n1, e0, e1))
finally:
    E.stop()
sys.exit(0 if check.ok else 1)
