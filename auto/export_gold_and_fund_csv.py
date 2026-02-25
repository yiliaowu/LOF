import csv
import re
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
from ibapi.client import EClient
from ibapi.contract import Contract
from ibapi.wrapper import EWrapper

from GetFundNetV import get_fund_nav_last_month


HOST = "127.0.0.1"
PORT = 7496
CLIENT_ID = 21
LOOKBACK_DAYS = 30
TARGET_SYMBOLS = ["GLD", "SGOL", "IAU", "ZGLD", "CSGLDC", "AUUSIUSD"]


def get_usd_cny_mid_from_chinamoney() -> Dict[str, object]:
    """
    从中国外汇交易中心接口获取 USD/CNY 中间价。
    """
    url = "https://www.chinamoney.com.cn/r/cms/www/chinamoney/data/fx/ccpr.json"
    session = requests.Session()
    session.trust_env = False
    response = session.get(url, timeout=15)
    response.raise_for_status()
    payload = response.json()

    records = payload.get("records", [])
    for item in records:
        if item.get("vrtEName") == "USD/CNY":
            return {
                "pair": "USD/CNY",
                "mid_price": float(item.get("price")),
                "bp": item.get("bp"),
                "publish_time": payload.get("data", {}).get("lastDate"),
            }
    raise ValueError("USD/CNY not found in chinamoney records")


def get_usd_cny_mid_last_month_from_chinamoney(lookback_days: int = 30) -> List[Dict[str, object]]:
    """
    从中国外汇交易中心历史接口获取最近 lookback_days 天 USD/CNY 中间价序列。
    """
    end_date = datetime.now().strftime("%Y-%m-%d")
    start_date = (datetime.now() - timedelta(days=lookback_days)).strftime("%Y-%m-%d")
    url = "https://www.chinamoney.com.cn/ags/ms/cm-u-bk-ccpr/CcprHisNew"
    params = {"pageNum": 1, "pageSize": 50, "startDate": start_date, "endDate": end_date, "currency": "USD/CNY"}
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Referer": "https://www.chinamoney.com.cn/chinese/bkccpr/",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
    }

    session = requests.Session()
    session.trust_env = False
    payload = None
    last_error = None
    for _ in range(3):
        try:
            # 先访问页面拿站点 cookie，降低 403 风险。
            session.get(
                "https://www.chinamoney.com.cn/chinese/bkccpr/",
                headers={"User-Agent": headers["User-Agent"]},
                timeout=20,
            )
            session.get(
                "https://www.chinamoney.com.cn/r/cms/chinese/chinamoney/html/fx/ccpr-his-cn.html",
                headers={
                    "User-Agent": headers["User-Agent"],
                    "Referer": "https://www.chinamoney.com.cn/chinese/bkccpr/",
                },
                timeout=20,
            )
            response = session.get(url, params=params, headers=headers, timeout=20)
            response.raise_for_status()
            payload = response.json()
            break
        except Exception as exc:
            last_error = exc
            time.sleep(1)

    if payload is None:
        raise last_error if last_error else RuntimeError("无法获取 USD/CNY 历史中间价数据")

    head = payload.get("data", {}).get("head", [])
    records = payload.get("records", [])
    if not records:
        return []

    # 对于 currency=USD/CNY，values 通常只有 1 列；保留索引兜底逻辑防止接口变更。
    usd_idx = 0
    if "USD/CNY" in head:
        usd_idx = head.index("USD/CNY")

    rows: List[Dict[str, object]] = []
    for rec in records:
        date_str = rec.get("date")
        values = rec.get("values", [])
        if not date_str or not values:
            continue

        if len(values) == 1:
            price_str = values[0]
        elif usd_idx < len(values):
            price_str = values[usd_idx]
        else:
            continue

        rows.append(
            {
                "date": date_str,
                "pair": "USD/CNY",
                "mid_price": float(price_str),
            }
        )

    rows.sort(key=lambda x: x["date"])
    return rows


def get_gld_eu_last_month_from_palmmicro(lookback_days: int = 30) -> List[Dict[str, object]]:
    """
    从 palmmicro 网页抓取 ^GLD-EU 最近 lookback_days 天收盘价。
    """
    url = "https://www.palmmicro.com/woody/res/stockhistorycn.php?symbol=^GLD-EU&num=200"
    session = requests.Session()
    session.trust_env = False
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        )
    }
    response = session.get(url, headers=headers, timeout=20)
    response.raise_for_status()
    html = response.text

    pattern = re.compile(
        r"<tr><td class=c1>(\d{4}-\d{2}-\d{2})</td><td class=c1>(?:<font[^>]*>)?([0-9]+(?:\.[0-9]+)?)(?:</font>)?</td>",
        re.IGNORECASE,
    )
    matches = pattern.findall(html)
    if not matches:
        return []

    start_dt = datetime.now() - timedelta(days=lookback_days)
    rows: List[Dict[str, object]] = []
    for date_str, close_str in matches:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        if dt >= start_dt:
            rows.append(
                {
                    "date": date_str,
                    "symbol": "^GLD-EU",
                    "resolved_symbol": "^GLD-EU",
                    "sec_type": "WEB",
                    "exchange": "PALMMICRO",
                    "currency": "USD",
                    "close": float(close_str),
                }
            )

    rows.sort(key=lambda x: x["date"])
    return rows


def get_fund_160719_close_last_month(lookback_days: int = 30) -> Dict[str, float]:
    """
    获取 160719 最近 lookback_days 天场内收盘价（腾讯日线）。
    返回: {date: close}
    """
    url = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
    params = {"param": "sz160719,day,,,60,qfq"}
    session = requests.Session()
    session.trust_env = False
    response = session.get(url, params=params, timeout=15)
    response.raise_for_status()
    payload = response.json()
    rows = payload.get("data", {}).get("sz160719", {}).get("day", [])

    start_dt = datetime.now() - timedelta(days=lookback_days)
    close_map: Dict[str, float] = {}
    for row in rows:
        # row: [date, open, close, high, low, volume]
        if len(row) < 3:
            continue
        dt = datetime.strptime(row[0], "%Y-%m-%d")
        if dt >= start_dt:
            close_map[row[0]] = float(row[2])
    return close_map


class IBHistApp(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)
        self._next_req_id = 1
        self.connected_event = threading.Event()

        self._contract_details: Dict[int, List[Contract]] = {}
        self._contract_events: Dict[int, threading.Event] = {}

        self._hist_data: Dict[int, List[dict]] = {}
        self._hist_events: Dict[int, threading.Event] = {}

    def nextValidId(self, orderId: int):
        self.connected_event.set()

    def error(self, reqId, *args):
        """
        兼容 ibapi 新老版本 error 回调：
        - 旧版: error(reqId, errorCode, errorString)
        - 新版: error(reqId, errorTime, errorCode, errorString, advancedOrderRejectJson)
        """
        error_code = None
        error_msg = ""
        if len(args) >= 4:
            # New protobuf-style signature with errorTime.
            error_code = args[1]
            error_msg = args[2]
        elif len(args) >= 2:
            # Legacy signature.
            error_code = args[0]
            error_msg = args[1]

        # 2104/2106/2158/2176 are common info/warn messages from TWS/Gateway.
        non_fatal_codes = {2104, 2106, 2107, 2108, 2158, 2176}
        if error_code not in non_fatal_codes:
            print(f"[IB ERROR] reqId={reqId} code={error_code} msg={error_msg}")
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
        self._hist_data.setdefault(reqId, []).append(
            {
                "date": bar.date,
                "close": float(bar.close),
            }
        )

    def historicalDataEnd(self, reqId, start, end):
        if reqId in self._hist_events:
            self._hist_events[reqId].set()

    def next_req_id(self) -> int:
        rid = self._next_req_id
        self._next_req_id += 1
        return rid

    def request_contract_details(self, contract: Contract, timeout_sec: int = 10) -> List[Contract]:
        req_id = self.next_req_id()
        event = threading.Event()
        self._contract_events[req_id] = event
        self._contract_details[req_id] = []
        self.reqContractDetails(req_id, contract)
        event.wait(timeout=timeout_sec)
        return self._contract_details.pop(req_id, [])

    def request_historical_daily_close(
        self, contract: Contract, what_to_show: str, use_rth: int, timeout_sec: int = 20
    ) -> List[dict]:
        req_id = self.next_req_id()
        event = threading.Event()
        self._hist_events[req_id] = event
        self._hist_data[req_id] = []
        self.reqHistoricalData(
            reqId=req_id,
            contract=contract,
            endDateTime="",
            durationStr="2 M",
            barSizeSetting="1 day",
            whatToShow=what_to_show,
            useRTH=use_rth,
            formatDate=1,
            keepUpToDate=False,
            chartOptions=[],
        )
        event.wait(timeout=timeout_sec)
        return self._hist_data.pop(req_id, [])


def make_stock(symbol: str, exchange: str, currency: str, primary_exchange: str = "") -> Contract:
    c = Contract()
    c.symbol = symbol
    c.secType = "STK"
    c.exchange = exchange
    c.currency = currency
    if primary_exchange:
        c.primaryExchange = primary_exchange
    return c


def make_stock_by_conid(con_id: int, symbol: str, exchange: str, currency: str, primary_exchange: str = "") -> Contract:
    c = Contract()
    c.conId = con_id
    c.symbol = symbol
    c.secType = "STK"
    c.exchange = exchange
    c.currency = currency
    if primary_exchange:
        c.primaryExchange = primary_exchange
    return c


def make_cfd(symbol: str, currency: str = "USD") -> Contract:
    c = Contract()
    c.symbol = symbol
    c.secType = "CFD"
    c.exchange = "SMART"
    c.currency = currency
    return c


def make_cash(symbol: str, currency: str, exchange: str = "IDEALPRO") -> Contract:
    c = Contract()
    c.symbol = symbol
    c.secType = "CASH"
    c.exchange = exchange
    c.currency = currency
    return c


def build_contract_candidates(symbol: str) -> List[Contract]:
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
            # User-provided exact IBKR contract definition.
            make_stock_by_conid(73127143, "CSGLDC", "SMART", "CHF", primary_exchange="EBS"),
            make_stock("CSGLDC", "SMART", "CHF", primary_exchange="EBS"),
            make_stock("CSGLDC", "EBS", "CHF", primary_exchange="EBS"),
            make_stock("CSGLDC", "SMART", "USD"),
        ]
    if symbol == "AUUSIUSD":
        # User-provided exact IBKR contract definition.
        return [
            make_stock_by_conid(149885995, "AUUSIUSD", "SMART", "USD", primary_exchange="EBS"),
            make_stock("AUUSIUSD", "SMART", "USD", primary_exchange="EBS"),
            make_stock("AUUSIUSD", "EBS", "USD", primary_exchange="EBS"),
            make_cfd("XAUUSD", "USD"),
            make_cash("XAU", "USD"),
        ]
    return [make_stock(symbol, "SMART", "USD")]


def resolve_contract(app: IBHistApp, symbol: str) -> Optional[Tuple[Contract, str]]:
    for candidate in build_contract_candidates(symbol):
        matches = app.request_contract_details(candidate)
        if matches:
            return matches[0], symbol
    return None


def parse_bar_date(bar_date: str) -> datetime:
    # IB daily bars are usually YYYYMMDD.
    if len(bar_date) >= 8 and bar_date[:8].isdigit():
        return datetime.strptime(bar_date[:8], "%Y%m%d")
    return datetime.strptime(bar_date[:10], "%Y-%m-%d")


def export_csv(path: Path, rows: List[Dict[str, object]], fieldnames: List[str]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def export_csv_safe(path: Path, rows: List[Dict[str, object]], fieldnames: List[str]) -> Path:
    try:
        export_csv(path, rows, fieldnames)
        return path
    except PermissionError:
        alt = Path(f"{path.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}{path.suffix}")
        export_csv(alt, rows, fieldnames)
        return alt


def read_csv_rows(path: Path) -> List[Dict[str, str]]:
    encodings = ["utf-8-sig", "gb18030", "gbk"]
    last_error = None
    for enc in encodings:
        try:
            with path.open("r", encoding=enc, newline="") as f:
                return list(csv.DictReader(f))
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
    raise last_error if last_error else UnicodeDecodeError("utf-8", b"", 0, 1, "decode failed")


def build_symbol_close_map(rows: List[Dict[str, str]], symbol: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for r in rows:
        if r.get("symbol") == symbol and r.get("date") and r.get("close"):
            result[r["date"]] = float(r["close"])
    return result


def normalize_cn_date(s: str) -> str:
    # 2026/2/12 -> 2026-02-12
    dt = datetime.strptime(s.strip(), "%Y/%m/%d")
    return dt.strftime("%Y-%m-%d")


def get_position_map_from_csv(path: Path) -> Dict[str, float]:
    rows = read_csv_rows(path)
    pos_map: Dict[str, float] = {}
    for r in rows:
        d = r.get("日期")
        p = r.get("仓位")
        if not d or not p:
            continue
        try:
            pos_map[normalize_cn_date(d)] = float(p)
        except Exception:
            continue
    return pos_map


def get_position_for_date(date_str: str, sorted_dates: List[str], pos_map: Dict[str, float]) -> Optional[float]:
    # 使用不晚于当日的最近一条仓位记录（阶梯持仓）
    for d in reversed(sorted_dates):
        if d <= date_str and d in pos_map:
            return pos_map[d]
    return None


def run_160719_valuation_backtest(
    fund_csv: Path,
    gold_csv: Path,
    fx_csv: Path,
    pos_csv: Path,
    out_csv: Path,
) -> int:
    gld_weight = 0.5672
    gld_eu_weight = 0.4328

    fund_rows = read_csv_rows(fund_csv)
    gold_rows = read_csv_rows(gold_csv)
    fx_rows = read_csv_rows(fx_csv)
    pos_map = get_position_map_from_csv(pos_csv)
    pos_dates_sorted = sorted(pos_map.keys())

    gld_close = build_symbol_close_map(gold_rows, "GLD")
    gld_eu_close = build_symbol_close_map(gold_rows, "^GLD-EU")
    fx_map = {r["date"]: float(r["mid_price"]) for r in fx_rows if r.get("date") and r.get("mid_price")}

    fund_rows_sorted = sorted(fund_rows, key=lambda x: x["date"])
    output_rows: List[Dict[str, object]] = []

    for i in range(1, len(fund_rows_sorted)):
        cur = fund_rows_sorted[i]
        prev = fund_rows_sorted[i - 1]
        cur_date = cur["date"]
        prev_date = prev["date"]

        # 输入数据
        prev_official_nav = float(prev["unit_nav"])
        official_nav = float(cur["unit_nav"])
        close_price = float(cur["close"])

        # 仓位（当天）
        position = get_position_for_date(cur_date, pos_dates_sorted, pos_map)
        if position is None:
            continue

        # 价格与汇率（当日/前一日）
        if (
            cur_date not in gld_close
            or prev_date not in gld_close
            or cur_date not in gld_eu_close
            or prev_date not in gld_eu_close
            or cur_date not in fx_map
            or prev_date not in fx_map
        ):
            continue

        basket_ratio = (
            gld_weight * (gld_close[cur_date] / gld_close[prev_date])
            + gld_eu_weight * (gld_eu_close[cur_date] / gld_eu_close[prev_date])
        )
        fx_ratio = fx_map[cur_date] / fx_map[prev_date]

        # 实时估值
        realtime_nav = prev_official_nav * (position * (basket_ratio * fx_ratio - 1.0) + 1.0)

        premium_rate = (close_price / realtime_nav - 1.0) * 100.0
        valuation_error = (realtime_nav / official_nav - 1.0) * 100.0

        output_rows.append(
            {
                "日期": cur_date,
                "溢价率": round(premium_rate, 4),
                "收盘价": round(close_price, 6),
                "官方净值": round(official_nav, 6),
                "实时估值": round(realtime_nav, 6),
                "估值误差": round(valuation_error, 4),
            }
        )

    export_csv_safe(out_csv, output_rows, ["日期", "溢价率", "收盘价", "官方净值", "实时估值", "估值误差"])
    return len(output_rows)


def fetch_symbol_rows(app: IBHistApp, symbol: str) -> List[Dict[str, object]]:
    resolved = resolve_contract(app, symbol)
    if not resolved:
        print(f"[WARN] {symbol}: contract not found.")
        return []

    contract, source_symbol = resolved
    if contract.secType == "STK":
        what_to_show = "TRADES"
        use_rth = 1
    else:
        what_to_show = "MIDPOINT"
        use_rth = 0

    bars = app.request_historical_daily_close(contract, what_to_show=what_to_show, use_rth=use_rth)
    if not bars:
        print(f"[WARN] {symbol}: no historical bars.")
        return []

    start_dt = datetime.now() - timedelta(days=LOOKBACK_DAYS)
    rows = []
    for bar in bars:
        dt = parse_bar_date(str(bar["date"]))
        if dt >= start_dt:
            rows.append(
                {
                    "date": dt.strftime("%Y-%m-%d"),
                    "symbol": source_symbol,
                    "resolved_symbol": contract.symbol,
                    "sec_type": contract.secType,
                    "exchange": contract.exchange,
                    "currency": contract.currency,
                    "close": bar["close"],
                }
            )
    if rows:
        print(f"[OK] {symbol}: {len(rows)} rows")
    else:
        print(f"[WARN] {symbol}: no rows in last {LOOKBACK_DAYS} days.")
    return rows


def main():
    try:
        fx = get_usd_cny_mid_from_chinamoney()
        print(
            f"USD/CNY 中间价: {fx['mid_price']} "
            f"(bp={fx['bp']}, publish_time={fx['publish_time']})"
        )
    except Exception as exc:
        print(f"[WARN] 获取 USD/CNY 中间价失败: {exc}")

    app = IBHistApp()
    app.connect(HOST, PORT, CLIENT_ID)
    t = threading.Thread(target=app.run, daemon=True)
    t.start()

    if not app.connected_event.wait(timeout=10):
        raise RuntimeError(f"Cannot connect to IBKR at {HOST}:{PORT}.")

    close_rows: List[Dict[str, object]] = []
    try:
        for symbol in TARGET_SYMBOLS:
            close_rows.extend(fetch_symbol_rows(app, symbol))
            time.sleep(0.2)
    finally:
        app.disconnect()

    try:
        gld_eu_rows = get_gld_eu_last_month_from_palmmicro(lookback_days=LOOKBACK_DAYS)
        close_rows.extend(gld_eu_rows)
        print(f"[OK] ^GLD-EU: {len(gld_eu_rows)} rows")
    except Exception as exc:
        print(f"[WARN] ^GLD-EU 获取失败: {exc}")

    close_csv = Path("gold_close_last_month.csv")
    close_csv_real = export_csv_safe(
        close_csv,
        close_rows,
        ["date", "symbol", "resolved_symbol", "sec_type", "exchange", "currency", "close"],
    )
    print(f"Exported {close_csv_real} with {len(close_rows)} rows.")

    nav_rows_src = get_fund_nav_last_month("160719", lookback_days=LOOKBACK_DAYS)
    close_map = get_fund_160719_close_last_month(lookback_days=LOOKBACK_DAYS)
    nav_rows = []
    for r in nav_rows_src:
        nav_rows.append(
            {
                "date": r["date"],
                "fund_code": "160719",
                "unit_nav": r["unit_nav"],
                "close": close_map.get(r["date"]),
                "daily_return_pct": r["daily_return_pct"],
            }
        )
    nav_csv = Path("fund_160719_nav_last_month.csv")
    nav_csv_real = export_csv_safe(nav_csv, nav_rows, ["date", "fund_code", "unit_nav", "close", "daily_return_pct"])
    print(f"Exported {nav_csv_real} with {len(nav_rows)} rows.")

    try:
        usd_cny_rows = get_usd_cny_mid_last_month_from_chinamoney(lookback_days=LOOKBACK_DAYS)
        fx_csv = Path("usd_cny_mid_last_month.csv")
        fx_csv_real = export_csv_safe(fx_csv, usd_cny_rows, ["date", "pair", "mid_price"])
        print(f"Exported {fx_csv_real} with {len(usd_cny_rows)} rows.")
    except Exception as exc:
        print(f"[WARN] 导出 USD/CNY 最近1个月中间价失败: {exc}")

    try:
        backtest_csv = Path("fund_160719_valuation_backtest_last_month.csv")
        backtest_rows = run_160719_valuation_backtest(
            fund_csv=Path("fund_160719_nav_last_month.csv"),
            gold_csv=Path("gold_close_last_month.csv"),
            fx_csv=Path("usd_cny_mid_last_month.csv"),
            pos_csv=Path("160719仓位估算.csv"),
            out_csv=backtest_csv,
        )
        print(f"Exported {backtest_csv} with {backtest_rows} rows.")
    except Exception as exc:
        print(f"[WARN] 160719 估值回测导出失败: {exc}")


if __name__ == "__main__":
    main()
