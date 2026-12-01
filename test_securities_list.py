#!/usr/bin/env python3
"""Securities list: currently held by default, show-all returns every security. Fresh empty ledger."""
import os, shutil, subprocess, sys
from testempty import Empty, Checker

check = Checker()
E = Empty(8803); api = E.api; E.start()
try:
    br = api("POST", "/api/accounts", dict(name="Broker", type="Brokerage"))[1]["account_id"]
    hid = api("POST", "/api/accounts", dict(name="Hidden IRA", type="Traditional IRA"))[1]["account_id"]
    api("POST", "/api/securities", dict(name="Acme Corp", symbol="ACME", type="Stock"))
    api("POST", "/api/securities", dict(name="Gone Inc", symbol="GONE"))
    api("POST", "/api/securities", dict(name="Idle Fund", symbol="IDLE"))
    api("POST", "/api/securities", dict(name="Hid Co", symbol="HID"))
    api("POST", f"/api/accounts/{br}/transactions", dict(date="2026-01-05", action="Buy", security="Acme Corp", qty="10", price="5"))
    api("POST", f"/api/accounts/{br}/transactions", dict(date="2026-02-01", action="Buy", security="Gone Inc", qty="5", price="8"))
    api("POST", f"/api/accounts/{br}/transactions", dict(date="2026-03-01", action="Sell", security="Gone Inc", qty="5", price="9"))
    api("POST", f"/api/accounts/{hid}/transactions", dict(date="2026-01-10", action="Buy", security="Hid Co", qty="3", price="2"))
    api("POST", f"/api/accounts/{hid}/hidden", dict(hidden=True))
    # a buy dated after today must not count as held
    api("POST", f"/api/accounts/{br}/transactions", dict(date="2099-01-01", action="Buy", security="Idle Fund", qty="100", price="1"))
    api("POST", f"/api/accounts/{br}/transactions", dict(date="2026-04-01", action="Buy", security="Idle Fund", qty="0.000001", price="1"))

    all_rows = api("GET", "/api/securities")[1]["securities"]
    by = {x["symbol"]: x for x in all_rows}
    check("default list still includes every security", set(by) == {"ACME", "GONE", "IDLE", "HID"}, list(by))
    check("open position is held with the bought quantity", by["ACME"]["held"] is True and by["ACME"]["shares"] == 10, by["ACME"])
    check("sold-to-zero is not held", by["GONE"]["held"] is False and by["GONE"]["shares"] == 0, by["GONE"])
    check("dust (1e-6) and future-dated buy are not held", by["IDLE"]["held"] is False and by["IDLE"]["shares"] == 0, by["IDLE"])
    check("holding in a hidden account still counts as held", by["HID"]["held"] is True and by["HID"]["shares"] == 3, by["HID"])

    held = api("GET", "/api/securities?held=1")[1]["securities"]
    check("?held=1 returns only ACME and HID, in name order", [x["symbol"] for x in held] == ["ACME", "HID"], [x["symbol"] for x in held])

    port = api("GET", "/api/portfolio?hidden=1")[1]["rows"]
    port_names = {r["symbol"] for r in port if abs(r["shares"]) >= 1e-8}
    held_names = {x["symbol"] for x in held}
    check("held list matches /api/portfolio?hidden=1 symbols", held_names == port_names, (held_names, port_names))
    for r in port:
        s = by[r["symbol"]]
        check(f"shares for {r['symbol']} match portfolio", abs(s["shares"] - r["shares"]) < 1e-8, (s["shares"], r["shares"]))

    if shutil.which("chromium"):
        dom = subprocess.run(["chromium", "--headless=new", "--no-sandbox", "--disable-gpu", "--virtual-time-budget=6000", "--dump-dom", f"http://127.0.0.1:{E.port}/#/securities"], capture_output=True, text=True, timeout=90).stdout
        check("page defaults to held-only (Idle and Gone hidden)", "Acme Corp" in dom and "Hid Co" in dom and "Idle Fund" not in dom and "Gone Inc" not in dom, dom[dom.find("Securities"):dom.find("Securities")+800] if "Securities" in dom else dom[-400:])
        check("show all checkbox is present", "show all" in dom and "currently held of 4" in dom)
    else:
        print("SKIP no chromium for UI check")
finally:
    E.stop()
sys.exit(0 if check.ok else 1)
