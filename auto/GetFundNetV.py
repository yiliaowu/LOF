import json
import re
import time
from datetime import datetime, timedelta

import requests


def get_fund_nav_last_month(fund_code: str, lookback_days: int = 30):
    """
    获取基金最近 lookback_days 天的单位净值（不是场内收盘价）。
    数据源：东方财富 pingzhongdata 的 Data_netWorthTrend。
    """
    url = f"https://fund.eastmoney.com/pingzhongdata/{fund_code}.js?v={int(time.time() * 1000)}"

    session = requests.Session()
    session.trust_env = False
    response = session.get(url, timeout=15)
    response.raise_for_status()
    response.encoding = "utf-8"

    match = re.search(r"Data_netWorthTrend\s*=\s*(\[[\s\S]*?\]);", response.text)
    if not match:
        raise ValueError("未找到基金净值历史字段 Data_netWorthTrend")

    trend = json.loads(match.group(1))
    start_dt = datetime.now() - timedelta(days=lookback_days)

    nav_list = []
    for item in trend:
        ts_ms = item.get("x")  # 毫秒时间戳
        unit_nav = item.get("y")  # 单位净值
        if ts_ms is None or unit_nav is None:
            continue

        dt = datetime.fromtimestamp(ts_ms / 1000)
        if dt >= start_dt:
            nav_list.append(
                {
                    "date": dt.strftime("%Y-%m-%d"),
                    "unit_nav": float(unit_nav),
                    "daily_return_pct": item.get("equityReturn"),
                }
            )

    return nav_list


if __name__ == "__main__":
    code = "160719"
    try:
        result = get_fund_nav_last_month(code, lookback_days=30)
    except Exception as exc:
        print(f"获取失败: {exc}")
    else:
        if not result:
            print(f"未获取到 {code} 最近1个月单位净值数据")
        else:
            print(f"{code} 最近1个月单位净值（共 {len(result)} 条）:")
            print("date        unit_nav  daily_return_pct")
            for row in result:
                ret = "" if row["daily_return_pct"] is None else row["daily_return_pct"]
                print(f"{row['date']}  {row['unit_nav']:<8} {ret}")
