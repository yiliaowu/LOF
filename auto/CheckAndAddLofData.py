import re
import threading
import time
from datetime import datetime, timedelta

import mysql.connector
import requests
from ibapi.client import EClient
from ibapi.contract import Contract
from ibapi.wrapper import EWrapper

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

SPECIAL_WEB_SYMBOL_URLS = {
    "^GLD-EU": "https://www.palmmicro.com/woody/res/stockhistorycn.php?symbol=^GLD-EU&num=200",
    "^GLD-JP": "https://www.palmmicro.com/woody/res/stockhistorycn.php?symbol=^GLD-JP&num=200",
    "^USO-EU": "https://www.palmmicro.com/woody/res/stockhistorycn.php?symbol=^USO-EU&num=200",
    "^USO-JP": "https://www.palmmicro.com/woody/res/stockhistorycn.php?symbol=^USO-JP&num=200",
    "^USO-HK": "https://www.palmmicro.com/woody/res/stockhistorycn.php?symbol=^USO-HK&num=200",
}

SYNC_LOCK = threading.Lock()
LAST_SYNC_AT = None
SYNC_INTERVAL_SEC = 900


def safe_float(v):
    try:
        return float(v)
    except Exception:
        return None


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
        self._hist_req_meta = {}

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
        hist_meta = self._hist_req_meta.get(reqId, {})
        source_symbol = hist_meta.get("source_symbol", "-")
        contract_symbol = hist_meta.get("contract_symbol", "-")
        sec_type = hist_meta.get("sec_type", "-")
        meta_text = " source_symbol={0} contract_symbol={1} sec_type={2}".format(
            source_symbol, contract_symbol, sec_type
        )

        # 2104/2106/2107/2108/2158/2176: IB 常见连接状态信息；
        # 162/366: 历史数据无可用结果，按非致命告警处理。
        non_fatal_codes = {162, 366, 2104, 2106, 2107, 2108, 2158, 2176}
        if code in (162, 366):
            print("[IB WARN] reqId={0} code={1} msg={2}{3}".format(reqId, code, msg, meta_text))
        if code not in non_fatal_codes:
            print("[IB ERROR] reqId={0} code={1} msg={2}{3}".format(reqId, code, msg, meta_text))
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

    def request_historical_daily_close(
        self, contract, what_to_show="TRADES", use_rth=1, timeout_sec=20, source_symbol=None
    ):
        rid = self.next_req_id()
        ev = threading.Event()
        self._hist_events[rid] = ev
        self._hist_data[rid] = []
        self._hist_req_meta[rid] = {
            "source_symbol": source_symbol or contract.symbol,
            "contract_symbol": contract.symbol,
            "sec_type": contract.secType,
        }
        self.reqHistoricalData(rid, contract, "", "2 M", "1 day", what_to_show, use_rth, 1, False, [])
        ev.wait(timeout=timeout_sec)
        bars = self._hist_data.pop(rid, [])
        self._hist_req_meta.pop(rid, None)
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
    if contract.secType == "STK":
        query_modes = [("TRADES", 1), ("MIDPOINT", 0)]
    else:
        query_modes = [("MIDPOINT", 0)]

    bars = []
    for what_to_show, use_rth in query_modes:
        bars = app_ib.request_historical_daily_close(
            contract, what_to_show=what_to_show, use_rth=use_rth, source_symbol=symbol
        )
        if bars:
            break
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
    log_db_writes(
        "lof.fundnavclosev",
        ("date", "fund_code", "unit_nav", "close_price", "daily_return_pct"),
        payload,
    )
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
    log_db_writes(
        "lof.stockcloseprice",
        ("date", "symbol", "resolved_symbol", "sec_type", "exchange_name", "currency", "close_price"),
        payload,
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
    log_db_writes("lof.usdcny", ("date", "pair_name", "mid_price"), payload)
    cur.executemany(sql, payload)
    return len(payload)


def log_db_writes(table_name, columns, payload):
    print("[DB WRITE] table={0}, rows={1}".format(table_name, len(payload)))
    for row in payload:
        fields = []
        for idx, col in enumerate(columns):
            fields.append("{0}={1}".format(col, repr(row[idx])))
        print("[DB WRITE] {0}".format(", ".join(fields)))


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


def main():
    # 独立脚本入口：执行最近数据完整性检查与缺失补取
    ensure_recent_data_complete(force=True)


if __name__ == "__main__":
    main()
