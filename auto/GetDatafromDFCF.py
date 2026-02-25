"""
通过东方财富接口获取基金/股票行情示例。
"""

import json
from typing import Dict, Optional

import requests


class EastMoneyStockApi:
    def __init__(self):
        self.api_url = "https://push2.eastmoney.com/api/qt/stock/get"
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0 Safari/537.36"
            ),
            "Accept": "*/*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": "https://quote.eastmoney.com/",
            "Connection": "keep-alive",
        }

    def _build_secid(self, stock_code: str) -> Optional[str]:
        # 上证: 5/6/9 开头（如 501018, 600000）
        if stock_code.startswith(("5", "6", "9")):
            return f"1.{stock_code}"
        # 深证: 0/1/2/3 开头（如 160719, 000001）
        if stock_code.startswith(("0", "1", "2", "3")):
            return f"0.{stock_code}"
        return None

    def get_stock_data(self, stock_code: str) -> Optional[Dict[str, object]]:
        secid = self._build_secid(stock_code)
        if not secid:
            print(f"暂不支持的证券代码格式：{stock_code}")
            return None

        params = {
            "secid": secid,
            "ut": "fa5fd1943c7b386f172d6893dbfba1089",
            "fields": "f43,f44,f45,f46,f57,f58,f60,f61,f107,f169,f170,f116,f31,f32,f33,f34,f86",
            "invt": 2,
            "fltt": 2,
        }

        try:
            response = requests.get(
                url=self.api_url,
                params=params,
                headers=self.headers,
                timeout=10,
            )
            response.raise_for_status()
            data = response.json()
            if data.get("rc") == 0 and data.get("data"):
                field_map = {
                    "f43": "最新价",
                    "f44": "最高价",
                    "f45": "最低价",
                    "f46": "开盘价",
                    "f57": "证券代码",
                    "f58": "证券名称",
                    "f60": "昨收价",
                    "f61": "涨跌额",
                    "f107": "成交量",
                    "f169": "涨跌幅(%)",
                    "f170": "换手率(%)",
                    "f116": "成交额",
                    "f31": "买一价",
                    "f32": "卖一价",
                    "f33": "买一量",
                    "f34": "卖一量",
                    "f86": "数据时间",
                }
                result: Dict[str, object] = {}
                for field_code, field_name in field_map.items():
                    result[field_name] = data["data"].get(field_code, "无数据")
                return result

            print(f"接口返回异常：{data}")
            return None
        except requests.exceptions.RequestException as e:
            print(f"请求失败：{str(e)}")
            return None
        except json.JSONDecodeError:
            print("返回数据不是合法的 JSON 格式")
            return None


if __name__ == "__main__":
    api = EastMoneyStockApi()
    stock_data = api.get_stock_data("160719")
    if stock_data:
        print("=" * 50)
        print(f"行情：{stock_data['证券名称']}({stock_data['证券代码']})")
        print("=" * 50)
        for key, value in stock_data.items():
            print(f"{key}: {value}")
    else:
        print("获取行情数据失败")
