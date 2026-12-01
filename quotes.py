"""Public quotes for currently held securities. Ticker-only Yahoo chart requests; writes prices (source=quote), never transactions.
  python3 app.py --update-prices    # or POST /api/prices/update
Held = same share totals as /api/securities (all investment accounts, abs < 1e-8 is zero).
Maps: ^BTCUSD -> BTC-USD, ^XAUUSD -> GC=F (COMEX gold futures; XAUUSD=X is 404). SPAXX/VMFXX stay $1.00. SPCX is skipped (private)."""
import datetime, json, time, urllib.parse, urllib.request
import catalog, core, edits
from edits import Batch, ApiError

SOURCE = "quote"
PAR = {"SPAXX", "VMFXX"}          # money-market, always $1
SKIP = {"SPCX": "private, no public quote", "UST": "ledger ticker is TerraUSD crypto; Yahoo UST is a treasury ETF"}
MAP = {"^BTCUSD": "BTC-USD", "^XAUUSD": "GC=F"}
UA = "Mozilla/5.0 Ledger/1.0"


def held_securities():
    """Currently held securities from catalog.sec_list (same as GET /api/securities?held=1)."""
    out = []
    for r in catalog.sec_list(None, {"held": "1"})["securities"]:
        out.append(dict(security_id=r["id"], name=r["name"], symbol=r["symbol"] or "", shares=r["shares"]))
    return out


def yahoo_symbol(sym):
    return MAP.get(sym, sym)


def parse_chart(data):
    """Yahoo chart JSON -> (YYYY-MM-DD in the exchange timezone, last close) or None."""
    res = ((data or {}).get("chart") or {}).get("result") or []
    if not res:
        return None
    r0, meta = res[0], res[0].get("meta") or {}
    ts, closes = r0.get("timestamp") or [], ((r0.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    pairs = [(t, c) for t, c in zip(ts, closes) if c is not None]
    if not pairs:
        return None
    t, c = pairs[-1]
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(meta.get("exchangeTimezoneName") or "America/New_York")
    day = datetime.datetime.fromtimestamp(t, datetime.timezone.utc).astimezone(tz).date().isoformat()
    px = round(float(c), 6)
    if not (px > 0):
        return None
    return day, px


def fetch_close(ticker):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/" + urllib.parse.quote(ticker, safe="=^.-") + "?range=10d&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        return parse_chart(json.load(r))


def update_prices(backup=True, sleep=0.05):
    """Fetch quotes for held tickers only; insert/update prices for that quote date (source=quote). No transaction writes."""
    db = core.connect()
    try:
        held = held_securities()
        before = db.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    finally:
        db.close()
    updated, skipped, unchanged = [], [], []
    todo = []
    today = datetime.date.today().isoformat()
    for s in held:
        sym = s["symbol"]
        if not sym:
            skipped.append(dict(symbol="", name=s["name"], reason="no ticker")); continue
        if sym in SKIP:
            skipped.append(dict(symbol=sym, name=s["name"], reason=SKIP[sym])); continue
        if sym in PAR:
            todo.append(dict(s, date=today, price=1.0, via=sym, kind="par")); continue
        todo.append(dict(s, via=yahoo_symbol(sym), kind="quote"))
    quotes = []
    for i, t in enumerate(todo):
        if t["kind"] == "par":
            quotes.append(t); continue
        try:
            got = fetch_close(t["via"])
        except Exception as e:
            skipped.append(dict(symbol=t["symbol"], name=t["name"], reason=str(e))); continue
        if not got:
            skipped.append(dict(symbol=t["symbol"], name=t["name"], reason=f"no quote for {t['via']}")); continue
        day, px = got
        quotes.append(dict(t, date=day, price=px))
        if sleep and i + 1 < len(todo):
            time.sleep(sleep)
    held_syms = {s["symbol"] for s in held if s["symbol"]}
    to_write, bak = [], None
    db = core.connect()
    try:
        for q in quotes:
            if q["symbol"] not in held_syms:
                raise ApiError(500, f"refusing to write price for unheld {q['symbol']}")
            old = db.execute("SELECT price_id, price, source FROM prices WHERE symbol=? AND date=? ORDER BY price_id DESC", (q["symbol"], q["date"])).fetchone()
            rec = dict(symbol=q["symbol"], name=q["name"], date=q["date"], price=q["price"], via=q["via"])
            if old and abs(float(old["price"]) - q["price"]) < 1e-9 and old["source"] == SOURCE:
                unchanged.append(rec)
            else:
                rec["replaced"] = bool(old)
                rec["price_id"] = old["price_id"] if old else None
                to_write.append((q, rec, old))
        ntxn = db.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        if ntxn != before:
            raise ApiError(500, "refusing to commit: transaction count changed")
    finally:
        db.close()
    if not to_write:
        return dict(held=len(held), updated=updated, unchanged=unchanged, skipped=skipped, batch=None, backup=None,
                    holdings=[dict(symbol=s["symbol"], name=s["name"], shares=s["shares"]) for s in held])
    if backup:
        bak = core.backup("pre-quote-prices")
    b = Batch(edits.batch_id("quote-prices"), "public quote prices for current holdings")
    try:
        for q, rec, old in to_write:
            if old:
                b.update("prices", old["price_id"], dict(price=q["price"], source=SOURCE, security_id=q["security_id"]))
            else:
                b.insert("prices", dict(security_id=q["security_id"], symbol=q["symbol"], date=q["date"], price=q["price"], source=SOURCE))
            rec.pop("price_id", None)
            updated.append(rec)
        ntxn = b.db.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        if ntxn != before:
            raise ApiError(500, "refusing to commit: transaction count changed")
        b.commit()
    except Exception:
        b.rollback(); raise
    return dict(held=len(held), updated=updated, unchanged=unchanged, skipped=skipped, batch=b.name, backup=bak,
                holdings=[dict(symbol=s["symbol"], name=s["name"], shares=s["shares"]) for s in held])


def main():
    print(json.dumps(update_prices(), indent=2, default=str))


def prices_update(m, d):
    return update_prices()


ROUTES = [("POST", r"/api/prices/update", prices_update)]
