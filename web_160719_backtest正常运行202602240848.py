import math
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

import mysql.connector
import requests
from flask import Flask, abort, render_template_string, request
from ibapi.client import EClient
from ibapi.contract import Contract
from ibapi.ticktype import TickTypeEnum
from ibapi.wrapper import EWrapper

from GetDatafromDFCF import EastMoneyStockApi
from GetFundNetV import get_fund_nav_last_month
from export_gold_and_fund_csv import get_usd_cny_mid_last_month_from_chinamoney


DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "P@ssw0rd",
    "database": "LOF",
    "charset": "utf8mb4",
}

IB_HOST = "127.0.0.1"
IB_PORT = 7496
IB_CLIENT_ID = 79
IB_TIMEOUT_SEC = 7

LOOKBACK_DAYS = 30
BACKTEST_PAGE_SIZE = 10
BACKTEST_LINK_TEMPLATE = os.getenv("BACKTEST_LINK_TEMPLATE", "/backtest/{fund_code}")

TZ_BJ = timezone(timedelta(hours=8))

SPECIAL_WEB_SYMBOL_URLS = {
    "^GLD-EU": "https://www.palmmicro.com/woody/res/stockhistorycn.php?symbol=^GLD-EU&num=200",
    "^GLD-JP": "https://www.palmmicro.com/woody/res/stockhistorycn.php?symbol=^GLD-JP&num=200",
    "^USO-EU": "https://www.palmmicro.com/woody/res/stockhistorycn.php?symbol=^USO-EU&num=200",
    "^USO-JP": "https://www.palmmicro.com/woody/res/stockhistorycn.php?symbol=^USO-JP&num=200",
    "^USO-HK": "https://www.palmmicro.com/woody/res/stockhistorycn.php?symbol=^USO-HK&num=200",
}

LATEST_PRICE_ALIAS = {
    "^GLD-EU": "GLD",
    "^GLD-JP": "GLD",
    "^USO-EU": "USO",
    "^USO-JP": "USO",
    "^USO-HK": "USO",
}


app = Flask(__name__)
SYNC_LOCK = threading.Lock()
LAST_SYNC_AT = None
SYNC_INTERVAL_SEC = 900


def bj_now():
    return datetime.now(timezone.utc).astimezone(TZ_BJ)


def to_bj_text(dt):
    if dt is None:
        return "-"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(TZ_BJ).strftime("%Y-%m-%d %H:%M:%S")


def to_user_time_text(dt):
    if dt is None:
        return "-"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    bj = dt.astimezone(TZ_BJ)
    return "{0}/{1}/{2} {3}:{4:02d}:{5:02d}".format(
        bj.year, bj.month, bj.day, bj.hour, bj.minute, bj.second
    )


def normalize_user_time_text(text):
    if not text or text == "-":
        return "-"
    s = str(text).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S"):
        try:
            dt = datetime.strptime(s, fmt).replace(tzinfo=TZ_BJ)
            return "{0}/{1}/{2} {3}:{4:02d}:{5:02d}".format(
                dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second
            )
        except Exception:
            continue
    return s


def safe_float(v):
    try:
        return float(v)
    except Exception:
        return None


def is_valid_price(v):
    return v is not None and (not math.isnan(v)) and float(v) > 0


def fmt_num(value, places):
    if value is None:
        return "-"
    q = Decimal("1").scaleb(-places)
    d = Decimal(str(float(value))).quantize(q, rounding=ROUND_HALF_UP)
    return ("{0:." + str(places) + "f}").format(d)


def fmt_pct(value, places):
    if value is None:
        return "-"
    q = Decimal("1").scaleb(-places)
    d = Decimal(str(float(value))).quantize(q, rounding=ROUND_HALF_UP)
    return ("{0:+." + str(places) + "f}%").format(d)


def parse_em_time_to_bj_text(raw):
    if raw is None:
        return "-"
    s = str(raw).strip()
    if not s or s in ("-", "--", "None", "null", "nan", "NaN", "无数据", "暂无数据"):
        return "-"

    if s.isdigit() and len(s) >= 14:
        try:
            dt = datetime.strptime(s[:14], "%Y%m%d%H%M%S").replace(tzinfo=TZ_BJ)
            return "{0}/{1}/{2} {3}:{4:02d}:{5:02d}".format(
                dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second
            )
        except Exception:
            pass

    if s.isdigit() and len(s) in (10, 13):
        try:
            ts = int(s)
            if len(s) == 13:
                ts = ts / 1000.0
            dt = datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(TZ_BJ)
            return "{0}/{1}/{2} {3}:{4:02d}:{5:02d}".format(
                dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second
            )
        except Exception:
            pass

    if s.isdigit() and len(s) == 6:
        try:
            today = bj_now().strftime("%Y-%m-%d")
            dt = datetime.strptime(today + " " + s, "%Y-%m-%d %H%M%S").replace(tzinfo=TZ_BJ)
            return "{0}/{1}/{2} {3}:{4:02d}:{5:02d}".format(
                dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second
            )
        except Exception:
            pass

    return normalize_user_time_text(s)


def extract_em_quote(stock_data):
    if not isinstance(stock_data, dict) or not stock_data:
        return {"name": "-", "price": None, "time_text": "-"}
    values = list(stock_data.values())

    def pick(candidates):
        for c in candidates:
            if c in stock_data:
                return stock_data.get(c)
        return None

    name = pick(["name", "security_name", "stock_name", "f58", "f57"])
    price = pick(["price", "last_price", "latest_price", "f43", "f2", "trade"])
    qtime = pick(["quote_time", "time", "timestamp", "f124"])
    if name in (None, "", "-", "--", "None", "null", "无数据", "暂无数据") and len(values) >= 6:
        name = values[5]
    if price in (None, "", "-", "--", "None", "null", "无数据", "暂无数据") and len(values) >= 1:
        price = values[0]
    if qtime in (None, "", "-", "--", "None", "null", "无数据", "暂无数据"):
        qtime = "-"

    p = safe_float(price)
    if p is not None and p > 100:
        p = p / 1000.0
    return {"name": str(name) if name not in (None, "") else "-", "price": p, "time_text": parse_em_time_to_bj_text(qtime)}


def market_prefix_for_fund(fund_code):
    if fund_code.startswith(("5", "6", "9")):
        return "sh"
    return "sz"


def get_fund_close_last_month(fund_code, lookback_days=30):
    url = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
    market_code = market_prefix_for_fund(fund_code) + fund_code
    params = {"param": "{0},day,,,60,qfq".format(market_code)}
    session = requests.Session()
    session.trust_env = False
    r = session.get(url, params=params, timeout=15)
    r.raise_for_status()
    payload = r.json()
    rows = payload.get("data", {}).get(market_code, {}).get("day", [])
    start_dt = datetime.now() - timedelta(days=lookback_days)
    out = {}
    for row in rows:
        if len(row) < 3:
            continue
        d = row[0]
        try:
            dt = datetime.strptime(d, "%Y-%m-%d")
        except Exception:
            continue
        if dt >= start_dt:
            out[d] = safe_float(row[2])
    return out


def fetch_special_symbol_last_month(symbol, lookback_days=30):
    url = SPECIAL_WEB_SYMBOL_URLS[symbol]
    session = requests.Session()
    session.trust_env = False
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36"
        )
    }
    r = session.get(url, headers=headers, timeout=20)
    r.raise_for_status()
    html = r.text
    pattern = re.compile(
        r"<tr><td class=c1>(\d{4}-\d{2}-\d{2})</td><td class=c1>(?:<font[^>]*>)?([0-9]+(?:\.[0-9]+)?)(?:</font>)?</td>",
        re.IGNORECASE,
    )
    start_dt = datetime.now() - timedelta(days=lookback_days)
    out = []
    for d, px in pattern.findall(html):
        dt = datetime.strptime(d, "%Y-%m-%d")
        if dt >= start_dt:
            out.append(
                {
                    "date": d,
                    "symbol": symbol,
                    "resolved_symbol": symbol,
                    "sec_type": "WEB",
                    "exchange": "PALMMICRO",
                    "currency": "USD",
                    "close": safe_float(px),
                }
            )
    out.sort(key=lambda x: x["date"])
    return out


class IBHistClient(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)
        self.connected_event = threading.Event()
        self._next_req_id = 1000
        self._contract_details = {}
        self._contract_events = {}
        self._hist_data = {}
        self._hist_events = {}

    def nextValidId(self, orderId):
        self.connected_event.set()

    def error(self, reqId, *args):
        code = None
        msg = ""
        if len(args) >= 4:
            code = args[1]
            msg = args[2]
        elif len(args) >= 2:
            code = args[0]
            msg = args[1]
        if code not in (2104, 2106, 2107, 2108, 2158, 2176):
            print("[IB ERROR] reqId={0} code={1} msg={2}".format(reqId, code, msg))
        if reqId in self._contract_events:
            self._contract_events[reqId].set()
        if reqId in self._hist_events:
            self._hist_events[reqId].set()

    def contractDetails(self, reqId, contractDetails):
        self._contract_details.setdefault(reqId, []).append(contractDetails.contract)

    def contractDetailsEnd(self, reqId):
        if reqId in self._contract_events:
            self._contract_events[reqId].set()

    def historicalData(self, reqId, bar):
        self._hist_data.setdefault(reqId, []).append({"date": bar.date, "close": safe_float(bar.close)})

    def historicalDataEnd(self, reqId, start, end):
        if reqId in self._hist_events:
            self._hist_events[reqId].set()

    def next_req_id(self):
        rid = self._next_req_id
        self._next_req_id += 1
        return rid

    def request_contract_details(self, contract, timeout_sec=8):
        rid = self.next_req_id()
        ev = threading.Event()
        self._contract_events[rid] = ev
        self._contract_details[rid] = []
        self.reqContractDetails(rid, contract)
        ev.wait(timeout=timeout_sec)
        return self._contract_details.pop(rid, [])

    def request_historical_daily_close(self, contract, what_to_show="TRADES", use_rth=1, timeout_sec=20):
        rid = self.next_req_id()
        ev = threading.Event()
        self._hist_events[rid] = ev
        self._hist_data[rid] = []
        self.reqHistoricalData(rid, contract, "", "60 D", "1 day", what_to_show, use_rth, 1, False, [])
        ev.wait(timeout=timeout_sec)
        bars = self._hist_data.pop(rid, [])
        self.cancelHistoricalData(rid)
        return bars


def make_stock(symbol, exchange="SMART", currency="USD", primary_exchange=None):
    c = Contract()
    c.symbol = symbol
    c.secType = "STK"
    c.exchange = exchange
    c.currency = currency
    if primary_exchange:
        c.primaryExchange = primary_exchange
    return c


def make_stock_by_conid(conid, symbol, exchange="SMART", currency="USD", primary_exchange=None):
    c = make_stock(symbol, exchange=exchange, currency=currency, primary_exchange=primary_exchange)
    c.conId = conid
    return c


def make_cfd(symbol, currency="USD"):
    c = Contract()
    c.symbol = symbol
    c.secType = "CFD"
    c.exchange = "SMART"
    c.currency = currency
    return c


def make_cash(symbol, currency, exchange="IDEALPRO"):
    c = Contract()
    c.symbol = symbol
    c.secType = "CASH"
    c.exchange = exchange
    c.currency = currency
    return c


def build_contract_candidates(symbol):
    if symbol in {"GLD", "SGOL", "IAU"}:
        return [
            make_stock(symbol, "SMART", "USD", primary_exchange="ARCA"),
            make_stock(symbol, "ARCA", "USD", primary_exchange="ARCA"),
        ]
    if symbol == "ZGLD":
        return [
            make_stock(symbol, "SMART", "USD"),
            make_stock(symbol, "SMART", "CHF", primary_exchange="EBS"),
            make_stock(symbol, "EBS", "CHF", primary_exchange="EBS"),
            make_stock(symbol, "EBS", "USD", primary_exchange="EBS"),
            make_stock(symbol, "SWX", "CHF"),
            make_stock(symbol, "SWB", "CHF"),
        ]
    if symbol == "CSGLDC":
        return [
            make_stock_by_conid(73127143, "CSGLDC", "SMART", "CHF", primary_exchange="EBS"),
            make_stock("CSGLDC", "SMART", "CHF", primary_exchange="EBS"),
            make_stock("CSGLDC", "EBS", "CHF", primary_exchange="EBS"),
            make_stock("CSGLDC", "SMART", "USD"),
        ]
    if symbol == "AUUSIUSD":
        return [
            make_stock_by_conid(149885995, "AUUSIUSD", "SMART", "USD", primary_exchange="EBS"),
            make_stock("AUUSIUSD", "SMART", "USD", primary_exchange="EBS"),
            make_stock("AUUSIUSD", "EBS", "USD", primary_exchange="EBS"),
            make_cfd("XAUUSD", "USD"),
            make_cash("XAU", "USD"),
        ]
    return [make_stock(symbol, "SMART", "USD")]


def resolve_contract(app_ib, symbol):
    for c in build_contract_candidates(symbol):
        matches = app_ib.request_contract_details(c)
        if matches:
            return matches[0]
    return None


def parse_bar_date(raw):
    s = str(raw)
    if len(s) >= 8 and s[:8].isdigit():
        return datetime.strptime(s[:8], "%Y%m%d")
    return datetime.strptime(s[:10], "%Y-%m-%d")


def fetch_ib_symbol_last_month_rows(app_ib, symbol, lookback_days=30):
    contract = resolve_contract(app_ib, symbol)
    if not contract:
        print("[SYNC WARN] contract not found for {0}".format(symbol))
        return []
    what_to_show = "TRADES" if contract.secType == "STK" else "MIDPOINT"
    use_rth = 1 if contract.secType == "STK" else 0
    bars = app_ib.request_historical_daily_close(contract, what_to_show=what_to_show, use_rth=use_rth)
    if not bars:
        return []
    start_dt = datetime.now() - timedelta(days=lookback_days)
    out = []
    for bar in bars:
        dt = parse_bar_date(bar["date"])
        if dt >= start_dt:
            out.append(
                {
                    "date": dt.strftime("%Y-%m-%d"),
                    "symbol": symbol,
                    "resolved_symbol": contract.symbol,
                    "sec_type": contract.secType,
                    "exchange": contract.exchange,
                    "currency": contract.currency,
                    "close": bar["close"],
                }
            )
    out.sort(key=lambda x: x["date"])
    return out


def upsert_fund_nav_rows(cur, rows):
    if not rows:
        return 0
    sql = """
        INSERT INTO lof.fundnavclosev (date, fund_code, unit_nav, close_price, daily_return_pct)
        VALUES (%s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            unit_nav = VALUES(unit_nav),
            close_price = VALUES(close_price),
            daily_return_pct = VALUES(daily_return_pct)
    """
    payload = []
    for r in rows:
        payload.append((r["date"], r["fund_code"], r["unit_nav"], r["close_price"], r["daily_return_pct"]))
    cur.executemany(sql, payload)
    return len(payload)


def upsert_stock_rows(cur, rows):
    if not rows:
        return 0
    sql = """
        INSERT INTO lof.stockcloseprice
        (date, symbol, resolved_symbol, sec_type, exchange_name, currency, close_price)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            resolved_symbol = VALUES(resolved_symbol),
            sec_type = VALUES(sec_type),
            exchange_name = VALUES(exchange_name),
            currency = VALUES(currency),
            close_price = VALUES(close_price)
    """
    payload = []
    for r in rows:
        payload.append(
            (
                r["date"],
                r["symbol"],
                r.get("resolved_symbol"),
                r.get("sec_type"),
                r.get("exchange"),
                r.get("currency"),
                r.get("close"),
            )
        )
    cur.executemany(sql, payload)
    return len(payload)


def upsert_usdcny_rows(cur, rows):
    if not rows:
        return 0
    sql = """
        INSERT INTO lof.usdcny (date, pair_name, mid_price)
        VALUES (%s, %s, %s)
        ON DUPLICATE KEY UPDATE
            mid_price = VALUES(mid_price)
    """
    payload = []
    for r in rows:
        payload.append((r["date"], "USD/CNY", r["mid_price"]))
    cur.executemany(sql, payload)
    return len(payload)


def get_fund_codes_and_stocks(cur):
    cur.execute("SELECT DISTINCT fund_code FROM lof.fundholdingratio ORDER BY fund_code")
    fund_codes = [r["fund_code"] for r in cur.fetchall()]
    cur.execute("SELECT DISTINCT stock FROM lof.fundholdingratio ORDER BY stock")
    stocks = [r["stock"] for r in cur.fetchall()]
    return fund_codes, stocks


def sync_fundnavclosev(cur, fund_codes):
    total = 0
    for code in fund_codes:
        try:
            nav_rows = get_fund_nav_last_month(code, lookback_days=LOOKBACK_DAYS)
            close_map = get_fund_close_last_month(code, lookback_days=LOOKBACK_DAYS)
            merged = []
            for r in nav_rows:
                merged.append(
                    {
                        "date": r["date"],
                        "fund_code": code,
                        "unit_nav": r.get("unit_nav"),
                        "close_price": close_map.get(r["date"]),
                        "daily_return_pct": r.get("daily_return_pct"),
                    }
                )
            total += upsert_fund_nav_rows(cur, merged)
        except Exception as exc:
            print("[SYNC WARN] fundnavclosev {0}: {1}".format(code, exc))
    return total


def sync_stockcloseprice(cur, stocks):
    total = 0
    normal = []
    for s in stocks:
        if s in SPECIAL_WEB_SYMBOL_URLS:
            try:
                rows = fetch_special_symbol_last_month(s, lookback_days=LOOKBACK_DAYS)
                total += upsert_stock_rows(cur, rows)
            except Exception as exc:
                print("[SYNC WARN] special stock {0}: {1}".format(s, exc))
        else:
            normal.append(s)

    if normal:
        app_ib = IBHistClient()
        try:
            app_ib.connect(IB_HOST, IB_PORT, IB_CLIENT_ID + 1)
            t = threading.Thread(target=app_ib.run, daemon=True)
            t.start()
            if not app_ib.connected_event.wait(timeout=10):
                raise RuntimeError("IBKR not connected for historical sync")
            for s in normal:
                try:
                    rows = fetch_ib_symbol_last_month_rows(app_ib, s, lookback_days=LOOKBACK_DAYS)
                    total += upsert_stock_rows(cur, rows)
                    time.sleep(0.2)
                except Exception as exc:
                    print("[SYNC WARN] stock {0}: {1}".format(s, exc))
        except Exception as exc:
            print("[SYNC WARN] IB historical sync failed: {0}".format(exc))
        finally:
            try:
                app_ib.disconnect()
            except Exception:
                pass
    return total


def sync_usdcny(cur):
    try:
        rows = get_usd_cny_mid_last_month_from_chinamoney(lookback_days=LOOKBACK_DAYS)
        return upsert_usdcny_rows(cur, rows)
    except Exception as exc:
        print("[SYNC WARN] usdcny: {0}".format(exc))
        return 0


def ensure_recent_data_complete(force=False):
    global LAST_SYNC_AT
    with SYNC_LOCK:
        now = time.time()
        if (not force) and LAST_SYNC_AT and (now - LAST_SYNC_AT) < SYNC_INTERVAL_SEC:
            return
        conn = mysql.connector.connect(**DB_CONFIG)
        try:
            cur = conn.cursor(dictionary=True)
            fund_codes, stocks = get_fund_codes_and_stocks(cur)
            if not fund_codes:
                LAST_SYNC_AT = now
                return
            c1 = sync_fundnavclosev(cur, fund_codes)
            c2 = sync_stockcloseprice(cur, stocks)
            c3 = sync_usdcny(cur)
            conn.commit()
            LAST_SYNC_AT = now
            print("[SYNC OK] fundnav={0}, stock={1}, usdcny={2}".format(c1, c2, c3))
        finally:
            conn.close()


class SnapshotIBQuoteApp(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)
        self.connected_event = threading.Event()
        self.quote_events = {}
        self.quotes = {}
        self.req_symbol = {}
        self._next_req_id = 5000

    def nextValidId(self, orderId):
        self.connected_event.set()

    def error(self, reqId, *args):
        code = None
        msg = ""
        if len(args) >= 4:
            code = args[1]
            msg = args[2]
        elif len(args) >= 2:
            code = args[0]
            msg = args[1]
        if code not in (2104, 2106, 2107, 2108, 2158, 2176):
            print("[IB ERROR] reqId={0} code={1} msg={2}".format(reqId, code, msg))
        ev = self.quote_events.get(reqId)
        if ev:
            ev.set()

    def tickPrice(self, reqId, tickType, price, attrib):
        if not is_valid_price(price):
            return
        tick_name = TickTypeEnum.toStr(tickType)
        sym = self.req_symbol.get(reqId, "")
        row = self.quotes.setdefault(sym, {"LAST": None, "BID": None, "ASK": None, "CLOSE": None, "time_bj": "-"})
        row[tick_name] = float(price)
        row["time_bj"] = to_bj_text(datetime.now(timezone.utc))
        ev = self.quote_events.get(reqId)
        if ev and (row.get("LAST") or row.get("BID") or row.get("ASK") or row.get("CLOSE")):
            ev.set()

    def next_req_id(self):
        rid = self._next_req_id
        self._next_req_id += 1
        return rid


def make_quote_contract(symbol):
    c = Contract()
    c.secType = "STK"
    c.symbol = symbol
    c.exchange = "SMART"
    c.currency = "USD"
    if symbol in ("GLD", "SGOL", "IAU", "USO"):
        c.primaryExchange = "ARCA"
    return c


def normalize_quote_symbol(stock):
    return LATEST_PRICE_ALIAS.get(stock, stock)


def fetch_ib_latest_prices(symbols):
    out = {}
    if not symbols:
        return out
    src_symbols = [s for s in symbols if s]
    if not src_symbols:
        return out

    real_to_sources = {}
    for src in src_symbols:
        real = normalize_quote_symbol(src)
        real_to_sources.setdefault(real, []).append(src)

    app_ib = SnapshotIBQuoteApp()
    try:
        app_ib.connect(IB_HOST, IB_PORT, IB_CLIENT_ID)
        t = threading.Thread(target=app_ib.run, daemon=True)
        t.start()
        if not app_ib.connected_event.wait(timeout=8):
            raise RuntimeError("IBKR not connected")

        reqs = []
        for real in sorted(real_to_sources.keys()):
            rid = app_ib.next_req_id()
            app_ib.req_symbol[rid] = real
            ev = threading.Event()
            app_ib.quote_events[rid] = ev
            app_ib.reqMktData(rid, make_quote_contract(real), "", False, False, [])
            reqs.append((rid, real, ev))
            time.sleep(0.1)

        real_quote_map = {}
        for rid, real, ev in reqs:
            ev.wait(timeout=IB_TIMEOUT_SEC)
            q = app_ib.quotes.get(real, {})
            selected = None
            source = "-"
            for k in ("LAST", "BID", "ASK", "CLOSE"):
                if is_valid_price(q.get(k)):
                    selected = q.get(k)
                    source = k
                    break
            real_quote_map[real] = {
                "price": selected,
                "time_bj": q.get("time_bj", "-"),
                "source": source,
                "used_symbol": real,
            }
            try:
                app_ib.cancelMktData(rid)
            except Exception:
                pass

        for real, sources in real_to_sources.items():
            quote = real_quote_map.get(real, {"price": None, "time_bj": "-", "source": "-", "used_symbol": real})
            for src in sources:
                out[src] = dict(quote)
    except Exception as exc:
        print("[IB WARN] latest price: {0}".format(exc))
        for s in src_symbols:
            out[s] = {"price": None, "time_bj": "-", "source": "-", "used_symbol": normalize_quote_symbol(s)}
    finally:
        try:
            app_ib.disconnect()
        except Exception:
            pass
    return out


def load_monitor_rows(skip_data_sync=False):
    if not skip_data_sync:
        ensure_recent_data_complete(force=False)
    em = EastMoneyStockApi()
    conn = mysql.connector.connect(**DB_CONFIG)
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            SELECT n.fund_code, n.date AS nav_date, n.unit_nav
            FROM lof.fundnavclosev n
            INNER JOIN (
                SELECT fund_code, MAX(date) AS max_date
                FROM lof.fundnavclosev
                GROUP BY fund_code
            ) m ON n.fund_code = m.fund_code AND n.date = m.max_date
            ORDER BY n.fund_code
            """
        )
        nav_rows = cur.fetchall()
        if not nav_rows:
            return {"rows": [], "data_date": "-", "refresh_time": to_bj_text(bj_now())}

        fund_codes = [r["fund_code"] for r in nav_rows]

        cur.execute(
            """
            SELECT date, mid_price
            FROM lof.usdcny
            WHERE pair_name='USD/CNY'
            ORDER BY date DESC
            LIMIT 1
            """
        )
        fx_latest_row = cur.fetchone()
        fx_latest = safe_float(fx_latest_row["mid_price"]) if fx_latest_row else None
        fx_latest_date = str(fx_latest_row["date"]) if fx_latest_row else "-"

        cur.execute(
            """
            SELECT p.fund_code, p.date, p.position_ratio
            FROM lof.fundposition p
            INNER JOIN (
                SELECT fund_code, MAX(date) AS max_date
                FROM lof.fundposition
                GROUP BY fund_code
            ) m ON p.fund_code = m.fund_code AND p.date = m.max_date
            WHERE p.fund_code IN ({0})
            """.format(",".join(["%s"] * len(fund_codes))),
            tuple(fund_codes),
        )
        pos_map = {}
        for r in cur.fetchall():
            pos_map[r["fund_code"]] = {"date": str(r["date"]), "ratio": safe_float(r["position_ratio"])}

        cur.execute(
            """
            SELECT h.fund_code, h.date, h.stock, h.ratio_pct
            FROM lof.fundholdingratio h
            INNER JOIN (
                SELECT fund_code, MAX(date) AS max_date
                FROM lof.fundholdingratio
                GROUP BY fund_code
            ) m ON h.fund_code = m.fund_code AND h.date = m.max_date
            WHERE h.fund_code IN ({0})
            ORDER BY h.fund_code, h.stock
            """.format(",".join(["%s"] * len(fund_codes))),
            tuple(fund_codes),
        )
        holding_map = {}
        all_symbols = set()
        for r in cur.fetchall():
            fc = r["fund_code"]
            holding_map.setdefault(fc, {"date": str(r["date"]), "items": []})
            ratio_pct = safe_float(r["ratio_pct"])
            if ratio_pct is None:
                continue
            stock = r["stock"]
            all_symbols.add(stock)
            holding_map[fc]["items"].append({"stock": stock, "ratio_pct": ratio_pct, "weight": ratio_pct / 100.0})

        ib_latest = fetch_ib_latest_prices(sorted(list(all_symbols)))
        em_map = {}
        for code in fund_codes:
            try:
                em_map[code] = extract_em_quote(em.get_stock_data(code))
            except Exception:
                em_map[code] = {"name": "-", "price": None, "time_text": "-"}

        result_rows = []
        max_nav_date = None
        for nav in nav_rows:
            fund_code = nav["fund_code"]
            nav_date = str(nav["nav_date"])
            if max_nav_date is None or nav_date > max_nav_date:
                max_nav_date = nav_date

            official_nav = safe_float(nav["unit_nav"])
            cur.execute(
                """
                SELECT mid_price
                FROM lof.usdcny
                WHERE pair_name='USD/CNY' AND date=%s
                LIMIT 1
                """,
                (nav_date,),
            )
            row_fx_nav = cur.fetchone()
            fx_nav = safe_float(row_fx_nav["mid_price"]) if row_fx_nav else None

            pos_info = pos_map.get(fund_code, {"date": "-", "ratio": None})
            hold_info = holding_map.get(fund_code, {"date": "-", "items": []})
            quote = em_map.get(fund_code, {"name": "-", "price": None, "time_text": "-"})

            basket_sum = 0.0
            missing = False
            stock_items = []
            for h in hold_info["items"]:
                stock = h["stock"]
                cur.execute(
                    """
                    SELECT close_price
                    FROM lof.stockcloseprice
                    WHERE date=%s AND symbol=%s
                    LIMIT 1
                    """,
                    (nav_date, stock),
                )
                row_base = cur.fetchone()
                base_px = safe_float(row_base["close_price"]) if row_base else None
                latest = ib_latest.get(stock, {"price": None, "time_bj": "-", "source": "-", "used_symbol": stock})
                latest_px = latest["price"]
                contrib = None
                if is_valid_price(base_px) and is_valid_price(latest_px):
                    contrib = h["weight"] * (latest_px / base_px)
                    basket_sum += contrib
                else:
                    missing = True

                stock_items.append(
                    {
                        "stock": stock,
                        "ratio_pct": fmt_num(h["ratio_pct"], 2) + "%",
                        "latest_price": fmt_num(latest_px, 4),
                        "latest_time": latest["time_bj"],
                        "latest_source": latest["source"],
                        "base_price": fmt_num(base_px, 4),
                        "base_date": nav_date,
                        "contrib": fmt_num(contrib, 6) if contrib is not None else "-",
                        "used_symbol": latest["used_symbol"],
                    }
                )

            realtime_nav = None
            premium_rate = None
            if (
                not missing
                and is_valid_price(official_nav)
                and is_valid_price(pos_info["ratio"])
                and is_valid_price(fx_latest)
                and is_valid_price(fx_nav)
            ):
                realtime_nav = official_nav * (pos_info["ratio"] * (basket_sum * fx_latest / fx_nav - 1.0) + 1.0)
                if is_valid_price(quote["price"]) and is_valid_price(realtime_nav):
                    premium_rate = (quote["price"] / realtime_nav - 1.0) * 100.0

            premium_class = ""
            if premium_rate is not None:
                if premium_rate <= -0.8:
                    premium_class = "p-green"
                elif premium_rate > 0.5:
                    premium_class = "p-red"

            result_rows.append(
                {
                    "fund_code": fund_code,
                    "security_name": quote["name"],
                    "realtime_premium": fmt_pct(premium_rate, 2),
                    "premium_class": premium_class,
                    "realtime_price": fmt_num(quote["price"], 3),
                    "realtime_price_time": quote["time_text"] if quote["time_text"] != "-" else to_user_time_text(bj_now()),
                    "official_nav": fmt_num(official_nav, 4),
                    "official_nav_date": nav_date,
                    "realtime_nav": fmt_num(realtime_nav, 4),
                    "op_link": BACKTEST_LINK_TEMPLATE.format(fund_code=fund_code),
                    "check_data": {
                        "fund_code": fund_code,
                        "formula": "实时估值 = 官方净值 * (最新仓位 * ((持仓比例 * 持仓最新价/官方净值日收盘价 之和) * 最新USD/CNY/官方净值日USD/CNY - 1) + 1)",
                        "official_nav": fmt_num(official_nav, 4),
                        "official_nav_date": nav_date,
                        "position_ratio": fmt_num(pos_info["ratio"], 6),
                        "position_date": pos_info["date"],
                        "holding_date": hold_info["date"],
                        "basket_term": fmt_num(basket_sum, 6),
                        "fx_latest": fmt_num(fx_latest, 6),
                        "fx_latest_date": fx_latest_date,
                        "fx_nav": fmt_num(fx_nav, 6),
                        "fx_nav_date": nav_date,
                        "realtime_nav": fmt_num(realtime_nav, 4),
                        "realtime_price": fmt_num(quote["price"], 3),
                        "realtime_price_time": quote["time_text"] if quote["time_text"] != "-" else to_user_time_text(bj_now()),
                        "premium_rate": fmt_pct(premium_rate, 2),
                        "stocks": stock_items,
                    },
                }
            )

        return {"rows": result_rows, "data_date": max_nav_date if max_nav_date else "-", "refresh_time": to_bj_text(bj_now())}
    finally:
        conn.close()


def trend_class(cur_val, prev_val):
    if cur_val is None or prev_val is None:
        return ""
    if cur_val > prev_val:
        return "up-red"
    if cur_val < prev_val:
        return "down-green"
    return ""


def fetch_backtest_data(fund_code, page):
    ensure_recent_data_complete(force=False)
    conn = mysql.connector.connect(**DB_CONFIG)
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            SELECT date, close_price, unit_nav
            FROM lof.fundnavclosev
            WHERE fund_code = %s
            ORDER BY date ASC
            """,
            (fund_code,),
        )
        nav_rows = cur.fetchall()
        if len(nav_rows) < 2:
            return None

        fund_name = fund_code
        try:
            q = extract_em_quote(EastMoneyStockApi().get_stock_data(fund_code))
            if q.get("name") and q["name"] != "-":
                fund_name = q["name"]
        except Exception:
            pass

        cur.execute(
            """
            SELECT date, position_ratio
            FROM lof.fundposition
            WHERE fund_code = %s
            ORDER BY date DESC
            LIMIT 1
            """,
            (fund_code,),
        )
        row_pos = cur.fetchone()
        position_date = str(row_pos["date"]) if row_pos else "-"
        position_ratio_latest = safe_float(row_pos["position_ratio"]) if row_pos else None

        cur.execute(
            """
            SELECT MAX(date) AS max_date
            FROM lof.fundholdingratio
            WHERE fund_code = %s
            """,
            (fund_code,),
        )
        row_hold_max = cur.fetchone()
        hold_date = row_hold_max["max_date"] if row_hold_max else None
        holdings = []
        if hold_date is not None:
            cur.execute(
                """
                SELECT stock, ratio_pct
                FROM lof.fundholdingratio
                WHERE fund_code = %s AND date = %s
                ORDER BY stock
                """,
                (fund_code, hold_date),
            )
            for r in cur.fetchall():
                ratio_pct = safe_float(r["ratio_pct"])
                if ratio_pct is None:
                    continue
                holdings.append({"stock": r["stock"], "ratio_pct": ratio_pct, "weight": ratio_pct / 100.0})

        holding_text = "; ".join(["{0}: {1}%".format(h["stock"], fmt_num(h["ratio_pct"], 2)) for h in holdings]) if holdings else "-"

        cur.execute(
            """
            SELECT date, position_ratio
            FROM lof.fundposition
            WHERE fund_code = %s
            """,
            (fund_code,),
        )
        pos_map = {str(r["date"]): safe_float(r["position_ratio"]) for r in cur.fetchall()}

        cur.execute(
            """
            SELECT date, mid_price
            FROM lof.usdcny
            WHERE pair_name='USD/CNY'
            """
        )
        fx_map = {str(r["date"]): safe_float(r["mid_price"]) for r in cur.fetchall()}

        price_map = {}
        if holdings:
            symbols = [h["stock"] for h in holdings]
            placeholders = ",".join(["%s"] * len(symbols))
            cur.execute(
                """
                SELECT date, symbol, close_price
                FROM lof.stockcloseprice
                WHERE symbol IN ({0})
                """.format(placeholders),
                tuple(symbols),
            )
            for r in cur.fetchall():
                d = str(r["date"])
                price_map.setdefault(d, {})[r["symbol"]] = safe_float(r["close_price"])

        calc_rows = []
        for i in range(1, len(nav_rows)):
            prev_row = nav_rows[i - 1]
            cur_row = nav_rows[i]
            d = str(cur_row["date"])
            d_prev = str(prev_row["date"])

            close_price = safe_float(cur_row["close_price"])
            official_nav = safe_float(cur_row["unit_nav"])
            prev_official_nav = safe_float(prev_row["unit_nav"])
            position = pos_map.get(d)
            fx_cur = fx_map.get(d)
            fx_prev = fx_map.get(d_prev)
            if (
                not is_valid_price(close_price)
                or not is_valid_price(official_nav)
                or not is_valid_price(prev_official_nav)
                or not is_valid_price(position)
                or not is_valid_price(fx_cur)
                or not is_valid_price(fx_prev)
            ):
                continue

            basket_ratio = 0.0
            stocks = []
            missing = False
            for h in holdings:
                s = h["stock"]
                cur_px = price_map.get(d, {}).get(s)
                prev_px = price_map.get(d_prev, {}).get(s)
                if not is_valid_price(cur_px) or not is_valid_price(prev_px):
                    missing = True
                    break
                ratio = cur_px / prev_px
                contrib = h["weight"] * ratio
                basket_ratio += contrib
                stocks.append(
                    {
                        "stock": s,
                        "ratio_pct": fmt_num(h["ratio_pct"], 2) + "%",
                        "cur_price": fmt_num(cur_px, 4),
                        "prev_price": fmt_num(prev_px, 4),
                        "ratio": fmt_num(ratio, 6),
                        "contrib": fmt_num(contrib, 6),
                    }
                )
            if missing:
                continue

            realtime_nav = prev_official_nav * (position * (basket_ratio * fx_cur / fx_prev - 1.0) + 1.0)
            premium_rate = (close_price / realtime_nav - 1.0) * 100.0
            valuation_error = (realtime_nav / official_nav - 1.0) * 100.0

            calc_rows.append(
                {
                    "date": d,
                    "close_price_raw": close_price,
                    "official_nav_raw": official_nav,
                    "realtime_nav_raw": realtime_nav,
                    "premium_rate_raw": premium_rate,
                    "valuation_error_raw": valuation_error,
                    "check_data": {
                        "date": d,
                        "prev_date": d_prev,
                        "formula": "实时估值 = 前一日官方净值 * (当天仓位 * ((持仓比例 * 当天收盘/前一天收盘 之和) * 当天USD/CNY/前一天USD/CNY - 1) + 1)",
                        "prev_official_nav": fmt_num(prev_official_nav, 4),
                        "position_ratio": fmt_num(position, 6),
                        "basket_ratio": fmt_num(basket_ratio, 6),
                        "fx_cur": fmt_num(fx_cur, 6),
                        "fx_prev": fmt_num(fx_prev, 6),
                        "realtime_nav": fmt_num(realtime_nav, 4),
                        "premium_rate": fmt_pct(premium_rate, 2),
                        "valuation_error": fmt_pct(valuation_error, 2),
                        "stocks": stocks,
                    },
                }
            )

        for i, row in enumerate(calc_rows):
            prev = calc_rows[i - 1] if i > 0 else None
            row["premium_rate"] = fmt_pct(row["premium_rate_raw"], 2)
            row["close_price"] = fmt_num(row["close_price_raw"], 3)
            row["official_nav"] = fmt_num(row["official_nav_raw"], 3)
            row["realtime_nav"] = fmt_num(row["realtime_nav_raw"], 4)
            row["valuation_error"] = fmt_pct(row["valuation_error_raw"], 2)
            row["premium_class"] = "neg-red" if row["premium_rate_raw"] < 0 else ""
            row["close_class"] = trend_class(row["close_price_raw"], prev["close_price_raw"] if prev else None)
            row["official_class"] = trend_class(row["official_nav_raw"], prev["official_nav_raw"] if prev else None)
            row["realtime_class"] = trend_class(row["realtime_nav_raw"], prev["realtime_nav_raw"] if prev else None)
            row["error_class"] = "neg-red" if abs(row["valuation_error_raw"]) > 0.15 else ""

        calc_rows.sort(key=lambda x: x["date"], reverse=True)
        total = len(calc_rows)
        total_pages = max(1, (total + BACKTEST_PAGE_SIZE - 1) // BACKTEST_PAGE_SIZE)
        page = max(1, min(page, total_pages))
        start = (page - 1) * BACKTEST_PAGE_SIZE
        end = start + BACKTEST_PAGE_SIZE
        page_rows = calc_rows[start:end]

        return {
            "fund_code": fund_code,
            "fund_name": fund_name,
            "position_date": position_date,
            "position_ratio_text": fmt_num(position_ratio_latest * 100.0, 0) + "%" if position_ratio_latest is not None else "-",
            "holding_text": holding_text,
            "rows": page_rows,
            "page": page,
            "total_pages": total_pages,
            "total": total,
            "has_more": page < total_pages,
        }
    finally:
        conn.close()


INDEX_HTML = """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta http-equiv="refresh" content="60">
  <title>LOF 套利监控中心</title>
  <style>
    :root {
      --bg: #f0f3f7;
      --card: #ffffff;
      --head: #bfd4e6;
      --head-text: #0c61b3;
      --text: #1f2937;
      --muted: #94a3b8;
      --red: #d14343;
      --green: #1f9d55;
      --line: #dbe3ee;
      --brand: #12395f;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "Microsoft YaHei", "PingFang SC", sans-serif;
      color: var(--text);
      background: radial-gradient(circle at 20% 0%, #f7fafc, #eef3f8 55%, #e8eef5 100%);
    }
    .wrap { width: min(1400px, 96vw); margin: 18px auto; }
    .topbar { display: flex; gap: 16px; align-items: center; margin-bottom: 16px; }
    .toolbar { margin-left: auto; display: flex; align-items: center; }
    .refresh-btn {
      border: 1px solid #0f4c81;
      background: #0f4c81;
      color: #ffffff;
      border-radius: 8px;
      padding: 10px 18px;
      font-size: 20px;
      font-weight: 700;
      cursor: pointer;
    }
    .refresh-btn:hover { background: #0c3e69; }
    .title {
      font-size: 46px;
      font-weight: 900;
      letter-spacing: 1px;
      color: var(--brand);
      display: flex; align-items: center; gap: 10px;
    }
    .date-chip {
      background: #e5e7eb;
      border-radius: 8px;
      color: #334155;
      padding: 8px 14px;
      font-size: 32px;
      font-weight: 700;
    }
    .sub { color: #64748b; font-size: 18px; margin-bottom: 10px; }
    .panel {
      background: var(--card);
      border-radius: 12px;
      overflow: hidden;
      box-shadow: 0 12px 35px rgba(15, 23, 42, 0.08);
      border: 1px solid #d9e2ec;
    }
    table { width: 100%; border-collapse: collapse; }
    thead th {
      background: var(--head);
      color: var(--head-text);
      font-size: 15px;
      line-height: 1.2;
      padding: 18px 8px;
      text-align: center;
      border-bottom: 2px solid #8cb9dc;
    }
    tbody td {
      font-size: 15px;
      text-align: center;
      padding: 20px 8px 14px;
      border-bottom: 1px solid var(--line);
      vertical-align: middle;
      font-weight: 700;
      color: #14253a;
    }
    tbody tr:last-child td { border-bottom: 0; }
    .muted {
      display: block;
      margin-top: 6px;
      font-size: 12px;
      color: var(--muted);
      font-weight: 500;
    }
    .p-red { color: var(--red); }
    .p-green { color: var(--green); }
    .op {
      display: inline-block;
      text-decoration: none;
      color: #0f172a;
      border: 1px solid #c8d2df;
      background: #f8fafc;
      border-radius: 8px;
      padding: 6px 18px;
      font-size: 14px;
      font-weight: 700;
    }
    .check-link {
      color: #d26a00;
      text-decoration: underline;
      cursor: pointer;
    }
    .modal-mask {
      position: fixed;
      inset: 0;
      background: rgba(15, 23, 42, 0.45);
      display: none;
      align-items: center;
      justify-content: center;
      z-index: 1000;
      padding: 14px;
    }
    .modal {
      width: min(1220px, 98vw);
      max-height: 92vh;
      background: #fff;
      border-radius: 12px;
      border: 1px solid #d7e0eb;
      overflow: auto;
    }
    .mhd {
      position: sticky; top: 0;
      display: flex; align-items: center; justify-content: space-between;
      padding: 12px 16px;
      background: #f1f5f9;
      border-bottom: 1px solid #d7e0eb;
    }
    .mtt { font-size: 28px; color: #0c61b3; font-weight: 800; }
    .mbd { padding: 14px 16px 20px; }
    .formula {
      border: 1px solid #dbe3ee;
      border-radius: 8px;
      background: #f8fafc;
      padding: 10px;
      font-size: 20px;
      color: #334155;
      margin-bottom: 12px;
    }
    .kv {
      display: grid;
      grid-template-columns: repeat(3, minmax(180px, 1fr));
      gap: 8px;
      margin-bottom: 12px;
    }
    .kv div {
      border: 1px solid #e2e8f0;
      border-radius: 8px;
      background: #ffffff;
      padding: 8px;
      font-size: 18px;
      color: #334155;
    }
    .kv b { color: #0f4c81; }
    .small-table th, .small-table td {
      font-size: 18px;
      padding: 8px;
      text-align: center;
      border-bottom: 1px solid #e2e8f0;
    }
    .small-table th { color: #0c61b3; background: #eaf2f9; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="topbar">
      <div class="title">🚀 LOF 套利监控中心</div>
      <div class="date-chip">数据日期：{{ data_date }}</div>
      <div class="toolbar">
        <button class="refresh-btn" onclick="fastRefresh()">刷新</button>
      </div>
    </div>
    <div class="sub">最近刷新时间（北京时间）：{{ refresh_time }}，页面每 60 秒自动刷新一次</div>
    <div class="panel">
      <table>
        <thead>
          <tr>
            <th style="width: 12%;">代码</th>
            <th style="width: 18%;">证券名称</th>
            <th style="width: 15%;">实时溢价率</th>
            <th style="width: 15%;">实时价格</th>
            <th style="width: 15%;">官方净值</th>
            <th style="width: 15%;">实时估值</th>
            <th style="width: 10%;">操作</th>
          </tr>
        </thead>
        <tbody>
          {% for r in rows %}
          <tr>
            <td>{{ r.fund_code }}</td>
            <td>{{ r.security_name }}</td>
            <td class="{{ r.premium_class }}">{{ r.realtime_premium }}</td>
            <td>
              {{ r.realtime_price }}
              <span class="muted">{{ r.realtime_price_time }}</span>
            </td>
            <td>
              {{ r.official_nav }}
              <span class="muted">{{ r.official_nav_date }}</span>
            </td>
            <td>
              <span class="check-link" onclick='openCheck({{ r.check_data|tojson }})'>{{ r.realtime_nav }}</span>
            </td>
            <td><a class="op" href="{{ r.op_link }}">详情 ></a></td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
  </div>

  <div id="mask" class="modal-mask" onclick="closeMask(event)">
    <div class="modal">
      <div class="mhd">
        <div id="mTitle" class="mtt">实时估值验算</div>
        <button onclick="forceClose()">关闭</button>
      </div>
      <div class="mbd">
        <div id="mFormula" class="formula"></div>
        <div class="kv">
          <div><b>官方净值</b><br><span id="officialNav"></span><br><span class="muted" id="officialDate"></span></div>
          <div><b>最新仓位</b><br><span id="positionRatio"></span><br><span class="muted" id="positionDate"></span></div>
          <div><b>持仓比例日期</b><br><span id="holdingDate"></span></div>
          <div><b>组合项求和</b><br><span id="basketTerm"></span></div>
          <div><b>USD/CNY 最新</b><br><span id="fxLatest"></span><br><span class="muted" id="fxLatestDate"></span></div>
          <div><b>USD/CNY 净值日</b><br><span id="fxNav"></span><br><span class="muted" id="fxNavDate"></span></div>
          <div><b>实时价格</b><br><span id="rtPrice"></span><br><span class="muted" id="rtPriceTime"></span></div>
          <div><b>实时估值</b><br><span id="rtNav"></span></div>
          <div><b>实时溢价率</b><br><span id="premium"></span></div>
        </div>
        <table class="small-table" style="width:100%; border-collapse:collapse;">
          <thead>
            <tr>
              <th>stock</th>
              <th>比例</th>
              <th>最新价</th>
              <th>最新价时间(北京时间)</th>
              <th>最新价来源</th>
              <th>净值日收盘</th>
              <th>净值日</th>
              <th>贡献项</th>
              <th>取价标的</th>
            </tr>
          </thead>
          <tbody id="stockBody"></tbody>
        </table>
      </div>
    </div>
  </div>

  <script>
    function openCheck(d) {
      document.getElementById("mask").style.display = "flex";
      document.getElementById("mTitle").textContent = "实时估值验算 - " + d.fund_code;
      document.getElementById("mFormula").textContent = d.formula;
      document.getElementById("officialNav").textContent = d.official_nav;
      document.getElementById("officialDate").textContent = d.official_nav_date;
      document.getElementById("positionRatio").textContent = d.position_ratio;
      document.getElementById("positionDate").textContent = d.position_date;
      document.getElementById("holdingDate").textContent = d.holding_date;
      document.getElementById("basketTerm").textContent = d.basket_term;
      document.getElementById("fxLatest").textContent = d.fx_latest;
      document.getElementById("fxLatestDate").textContent = d.fx_latest_date;
      document.getElementById("fxNav").textContent = d.fx_nav;
      document.getElementById("fxNavDate").textContent = d.fx_nav_date;
      document.getElementById("rtPrice").textContent = d.realtime_price;
      document.getElementById("rtPriceTime").textContent = d.realtime_price_time;
      document.getElementById("rtNav").textContent = d.realtime_nav;
      document.getElementById("premium").textContent = d.premium_rate;

      var html = "";
      for (var i = 0; i < d.stocks.length; i++) {
        var s = d.stocks[i];
        html += "<tr>"
          + "<td>" + s.stock + "</td>"
          + "<td>" + s.ratio_pct + "</td>"
          + "<td>" + s.latest_price + "</td>"
          + "<td>" + s.latest_time + "</td>"
          + "<td>" + s.latest_source + "</td>"
          + "<td>" + s.base_price + "</td>"
          + "<td>" + s.base_date + "</td>"
          + "<td>" + s.contrib + "</td>"
          + "<td>" + s.used_symbol + "</td>"
          + "</tr>";
      }
      document.getElementById("stockBody").innerHTML = html;
    }
    function closeMask(evt) {
      if (evt.target && evt.target.id === "mask") {
        forceClose();
      }
    }
    function forceClose() {
      document.getElementById("mask").style.display = "none";
    }
    function fastRefresh() {
      window.location.href = "/?refresh=1";
    }
  </script>
</body>
</html>
"""


BACKTEST_HTML = """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{{ fund_name }}({{ fund_code }}) 估值回测</title>
  <style>
    body { font-family: "Microsoft YaHei", "PingFang SC", sans-serif; margin: 18px; color: #1f2937; background: #f6f7fb; }
    .header { background: #f5ecef; border: 1px solid #e5d7dd; border-radius: 10px; padding: 16px; margin-bottom: 12px; }
    .title { font-size: 42px; font-weight: 800; margin-bottom: 10px; color: #143962; }
    .meta { margin: 4px 0; font-size: 22px; }
    .panel { background: #fff; border: 1px solid #e5e7eb; border-radius: 10px; overflow: hidden; }
    table { border-collapse: collapse; width: 100%; }
    th, td { border-bottom: 1px solid #e5e7eb; padding: 10px 12px; text-align: center; }
    th { background: #d5e5f3; color: #0b4ea6; font-size: 24px; }
    td { font-size: 24px; }
    .up-red { color: #cf1322; font-weight: 700; }
    .down-green { color: #1f9d55; font-weight: 700; }
    .neg-red { color: #cf1322; font-weight: 700; }
    .check-link { color: #0b4ea6; text-decoration: underline; cursor: pointer; }
    .pager { display: flex; align-items: center; justify-content: center; gap: 12px; padding: 14px; }
    .pager .btn { border: 1px solid #2563eb; border-radius: 8px; padding: 6px 14px; text-decoration: none; color: #2563eb; background: #f8fbff; }
    .pager .txt { color: #4b5563; font-size: 18px; }
    .back { margin-top: 12px; font-size: 18px; }
    .back a { color: #2563eb; text-decoration: none; }

    .modal-mask { position: fixed; inset: 0; background: rgba(15, 23, 42, 0.45); display: none; align-items: center; justify-content: center; z-index: 1000; }
    .modal { width: min(1100px, 96vw); max-height: 90vh; overflow: auto; background: #fff; border-radius: 10px; border: 1px solid #e5e7eb; }
    .modal-hd { display: flex; justify-content: space-between; align-items: center; padding: 12px 16px; border-bottom: 1px solid #e5e7eb; }
    .modal-title { font-size: 24px; font-weight: 700; color: #1d4ed8; }
    .close-btn { border: 1px solid #d1d5db; background: #fff; border-radius: 6px; padding: 4px 10px; cursor: pointer; }
    .modal-bd { padding: 14px 16px; }
    .formula { background: #f8fafc; border: 1px solid #e5e7eb; border-radius: 8px; padding: 10px; margin-bottom: 12px; font-size: 16px; }
    .kv { display: grid; grid-template-columns: repeat(3, minmax(160px, 1fr)); gap: 8px; margin-bottom: 14px; }
    .kv div { background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 6px; padding: 8px; }
    .kv b { color: #0b4ea6; }
    .stock-table th, .stock-table td { font-size: 16px; padding: 8px; }
  </style>
</head>
<body>
  <div class="header">
    <div class="title">{{ fund_name }}（{{ fund_code }}）</div>
    <div class="meta">基金仓位（{{ position_date }}）：<b>{{ position_ratio_text }}</b></div>
    <div class="meta">持仓比例：{{ holding_text }}</div>
  </div>

  <div class="panel">
    <table>
      <thead>
        <tr>
          <th>日期</th>
          <th>溢价率</th>
          <th>收盘价</th>
          <th>官方净值</th>
          <th>实时估值</th>
          <th>估值误差</th>
          <th>验算</th>
        </tr>
      </thead>
      <tbody>
        {% for row in rows %}
        <tr>
          <td>{{ row.date }}</td>
          <td class="{{ row.premium_class }}">{{ row.premium_rate }}</td>
          <td class="{{ row.close_class }}">{{ row.close_price }}</td>
          <td class="{{ row.official_class }}">{{ row.official_nav }}</td>
          <td class="{{ row.realtime_class }}">{{ row.realtime_nav }}</td>
          <td class="{{ row.error_class }}">{{ row.valuation_error }}</td>
          <td><span class="check-link" onclick='openCheck({{ row.check_data|tojson }})'>验算</span></td>
        </tr>
        {% endfor %}
      </tbody>
    </table>

    <div class="pager">
      {% if page > 1 %}
      <a class="btn" href="/backtest/{{ fund_code }}?page={{ page - 1 }}">上一页</a>
      {% endif %}
      {% if has_more %}
      <a class="btn" href="/backtest/{{ fund_code }}?page={{ page + 1 }}">更多</a>
      {% endif %}
      <span class="txt">第 {{ page }} / {{ total_pages }} 页（共 {{ total }} 条）</span>
    </div>
  </div>

  <div class="back"><a href="/">返回监控中心</a></div>

  <div id="checkMask" class="modal-mask" onclick="closeCheck(event)">
    <div class="modal">
      <div class="modal-hd">
        <div id="checkTitle" class="modal-title">验算明细</div>
        <button class="close-btn" onclick="forceCloseCheck()">关闭</button>
      </div>
      <div class="modal-bd">
        <div id="checkFormula" class="formula"></div>
        <div class="kv">
          <div><b>前一日官方净值</b><br><span id="prevOfficial"></span></div>
          <div><b>当天仓位</b><br><span id="positionRatio"></span></div>
          <div><b>组合涨跌因子</b><br><span id="basketRatio"></span></div>
          <div><b>USD/CNY(T)</b><br><span id="fxCur"></span></div>
          <div><b>USD/CNY(T-1)</b><br><span id="fxPrev"></span></div>
          <div><b>实时估值</b><br><span id="rtNav"></span></div>
          <div><b>溢价率</b><br><span id="premium"></span></div>
          <div><b>估值误差</b><br><span id="vError"></span></div>
        </div>
        <table class="stock-table" style="width:100%; border-collapse:collapse;">
          <thead>
            <tr>
              <th>stock</th>
              <th>比例</th>
              <th>T日收盘</th>
              <th>T-1收盘</th>
              <th>T/T-1</th>
              <th>贡献项</th>
            </tr>
          </thead>
          <tbody id="stockBody"></tbody>
        </table>
      </div>
    </div>
  </div>

  <script>
    function openCheck(d) {
      document.getElementById("checkMask").style.display = "flex";
      document.getElementById("checkTitle").textContent = "验算明细（" + d.date + "，基准日 " + d.prev_date + "）";
      document.getElementById("checkFormula").textContent = d.formula;
      document.getElementById("prevOfficial").textContent = d.prev_official_nav;
      document.getElementById("positionRatio").textContent = d.position_ratio;
      document.getElementById("basketRatio").textContent = d.basket_ratio;
      document.getElementById("fxCur").textContent = d.fx_cur;
      document.getElementById("fxPrev").textContent = d.fx_prev;
      document.getElementById("rtNav").textContent = d.realtime_nav;
      document.getElementById("premium").textContent = d.premium_rate;
      document.getElementById("vError").textContent = d.valuation_error;
      var html = "";
      for (var i = 0; i < d.stocks.length; i++) {
        var s = d.stocks[i];
        html += "<tr>"
          + "<td>" + s.stock + "</td>"
          + "<td>" + s.ratio_pct + "</td>"
          + "<td>" + s.cur_price + "</td>"
          + "<td>" + s.prev_price + "</td>"
          + "<td>" + s.ratio + "</td>"
          + "<td>" + s.contrib + "</td>"
          + "</tr>";
      }
      document.getElementById("stockBody").innerHTML = html;
    }
    function closeCheck(evt) {
      if (evt.target && evt.target.id === "checkMask") {
        forceCloseCheck();
      }
    }
    function forceCloseCheck() {
      document.getElementById("checkMask").style.display = "none";
    }
  </script>
</body>
</html>
"""


@app.get("/")
def index():
    refresh_mode = request.args.get("refresh", "").strip().lower() in ("1", "true", "yes", "on")
    data = load_monitor_rows(skip_data_sync=refresh_mode)
    return render_template_string(INDEX_HTML, rows=data["rows"], data_date=data["data_date"], refresh_time=data["refresh_time"])


@app.get("/backtest/<fund_code>")
def backtest_page(fund_code):
    raw_page = request.args.get("page", "1")
    try:
        page = max(1, int(raw_page))
    except ValueError:
        page = 1
    data = fetch_backtest_data(fund_code, page)
    if not data:
        abort(404)
    return render_template_string(
        BACKTEST_HTML,
        fund_code=data["fund_code"],
        fund_name=data["fund_name"],
        position_date=data["position_date"],
        position_ratio_text=data["position_ratio_text"],
        holding_text=data["holding_text"],
        rows=data["rows"],
        page=data["page"],
        total_pages=data["total_pages"],
        total=data["total"],
        has_more=data["has_more"],
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)


