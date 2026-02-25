import csv
from datetime import datetime
from pathlib import Path

import mysql.connector


DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "P@ssw0rd",
    "database": "LOF",
    "charset": "utf8mb4",
}


def parse_date_flex(s: str) -> str:
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y/%m/%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError(f"Unsupported date format: {s}")


def read_csv_rows(path: Path):
    encodings = ["utf-8-sig", "gb18030", "gbk"]
    last_exc = None
    for enc in encodings:
        try:
            with path.open("r", encoding=enc, newline="") as f:
                return list(csv.DictReader(f))
        except UnicodeDecodeError as exc:
            last_exc = exc
    raise last_exc


def read_raw_csv_rows(path: Path):
    encodings = ["utf-8-sig", "gb18030", "gbk"]
    last_exc = None
    for enc in encodings:
        try:
            with path.open("r", encoding=enc, newline="") as f:
                return list(csv.reader(f))
        except UnicodeDecodeError as exc:
            last_exc = exc
    raise last_exc


def create_tables(cur):
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS FundPosition (
            date DATE NOT NULL,
            fund_code VARCHAR(16) NOT NULL,
            nav DECIMAL(20,8) NULL,
            nav_change_pct DECIMAL(10,4) NULL,
            uscny DECIMAL(20,8) NULL,
            uscny_change_pct DECIMAL(10,4) NULL,
            position_ratio DECIMAL(10,6) NULL,
            PRIMARY KEY (date, fund_code)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS FundHoldingRatio (
            date DATE NOT NULL,
            fund_code VARCHAR(16) NOT NULL,
            stock VARCHAR(64) NOT NULL,
            ratio_pct DECIMAL(10,4) NOT NULL,
            PRIMARY KEY (date, fund_code, stock)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS StockClosePrice (
            date DATE NOT NULL,
            symbol VARCHAR(64) NOT NULL,
            resolved_symbol VARCHAR(64) NULL,
            sec_type VARCHAR(32) NULL,
            exchange_name VARCHAR(64) NULL,
            currency VARCHAR(16) NULL,
            close_price DECIMAL(20,8) NOT NULL,
            PRIMARY KEY (date, symbol)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS USDCNY (
            date DATE NOT NULL,
            pair_name VARCHAR(32) NOT NULL,
            mid_price DECIMAL(20,8) NOT NULL,
            PRIMARY KEY (date, pair_name)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS FundNavCloseV (
            date DATE NOT NULL,
            fund_code VARCHAR(16) NOT NULL,
            unit_nav DECIMAL(20,8) NULL,
            close_price DECIMAL(20,8) NULL,
            daily_return_pct DECIMAL(10,4) NULL,
            PRIMARY KEY (date, fund_code)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )


def load_fund_position(cur, csv_path: Path):
    # 该文件有重复列名“涨幅”，用原始索引读取：
    # 日期,净值,涨幅,USCNY,涨幅,仓位
    rows = read_raw_csv_rows(csv_path)
    data_rows = rows[1:]

    sql = """
        INSERT INTO FundPosition
        (date, fund_code, nav, nav_change_pct, uscny, uscny_change_pct, position_ratio)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            nav=VALUES(nav),
            nav_change_pct=VALUES(nav_change_pct),
            uscny=VALUES(uscny),
            uscny_change_pct=VALUES(uscny_change_pct),
            position_ratio=VALUES(position_ratio)
    """

    payload = []
    for r in data_rows:
        if len(r) < 6:
            continue
        date_v = parse_date_flex(r[0])
        nav = float(r[1]) if r[1] else None
        nav_chg = float(r[2].replace("%", "")) if r[2] else None
        uscny = float(r[3]) if r[3] else None
        uscny_chg = float(r[4].replace("%", "")) if r[4] else None
        pos = float(r[5]) if r[5] else None
        payload.append((date_v, "160719", nav, nav_chg, uscny, uscny_chg, pos))

    cur.executemany(sql, payload)
    return len(payload)


def load_fund_holding_ratio(cur):
    sql = """
        INSERT INTO FundHoldingRatio (date, fund_code, stock, ratio_pct)
        VALUES (%s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE ratio_pct=VALUES(ratio_pct)
    """
    payload = [
        (parse_date_flex("2026/02/12"), "160719", "GLD", 56.72),
        (parse_date_flex("2026/02/12"), "160719", "^GLD-EU", 43.28),
    ]
    cur.executemany(sql, payload)
    return len(payload)


def load_stock_close_price(cur, csv_path: Path):
    rows = read_csv_rows(csv_path)
    sql = """
        INSERT INTO StockClosePrice
        (date, symbol, resolved_symbol, sec_type, exchange_name, currency, close_price)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            resolved_symbol=VALUES(resolved_symbol),
            sec_type=VALUES(sec_type),
            exchange_name=VALUES(exchange_name),
            currency=VALUES(currency),
            close_price=VALUES(close_price)
    """
    payload = []
    for r in rows:
        payload.append(
            (
                parse_date_flex(r["date"]),
                r["symbol"],
                r.get("resolved_symbol"),
                r.get("sec_type"),
                r.get("exchange"),
                r.get("currency"),
                float(r["close"]) if r.get("close") else None,
            )
        )
    cur.executemany(sql, payload)
    return len(payload)


def load_usdcny(cur, csv_path: Path):
    rows = read_csv_rows(csv_path)
    sql = """
        INSERT INTO USDCNY (date, pair_name, mid_price)
        VALUES (%s, %s, %s)
        ON DUPLICATE KEY UPDATE mid_price=VALUES(mid_price)
    """
    payload = []
    for r in rows:
        payload.append((parse_date_flex(r["date"]), r["pair"], float(r["mid_price"])))
    cur.executemany(sql, payload)
    return len(payload)


def load_fund_nav_close_v(cur, csv_path: Path):
    rows = read_csv_rows(csv_path)
    sql = """
        INSERT INTO FundNavCloseV (date, fund_code, unit_nav, close_price, daily_return_pct)
        VALUES (%s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            unit_nav=VALUES(unit_nav),
            close_price=VALUES(close_price),
            daily_return_pct=VALUES(daily_return_pct)
    """
    payload = []
    for r in rows:
        payload.append(
            (
                parse_date_flex(r["date"]),
                r["fund_code"],
                float(r["unit_nav"]) if r.get("unit_nav") else None,
                float(r["close"]) if r.get("close") else None,
                float(r["daily_return_pct"]) if r.get("daily_return_pct") else None,
            )
        )
    cur.executemany(sql, payload)
    return len(payload)


def main():
    conn = mysql.connector.connect(**DB_CONFIG)
    try:
        cur = conn.cursor()
        create_tables(cur)

        c1 = load_fund_position(cur, Path("160719仓位估算.csv"))
        c2 = load_fund_holding_ratio(cur)
        c3 = load_stock_close_price(cur, Path("gold_close_last_month.csv"))
        c4 = load_usdcny(cur, Path("usd_cny_mid_last_month.csv"))
        c5 = load_fund_nav_close_v(cur, Path("fund_160719_nav_last_month.csv"))

        conn.commit()
        print(f"FundPosition loaded: {c1}")
        print(f"FundHoldingRatio upserted: {c2}")
        print(f"StockClosePrice loaded: {c3}")
        print(f"USDCNY loaded: {c4}")
        print(f"FundNavCloseV loaded: {c5}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
