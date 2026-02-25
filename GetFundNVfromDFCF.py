'''
self.api_url = "https://push2.eastmoney.com/api/qt/stock/get"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
            "Accept": "*/*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": "https://quote.eastmoney.com/",
            "Connection": "keep-alive",
        }
'''

# https://81.futsseapi.eastmoney.com/sse/113_ag2604_qt

import requests
import json

class EastMoneyStockApi:
    def __init__(self):
        # 核心API地址
        self.api_url = "https://push2.eastmoney.com/api/qt/stock/get"
        # 请求头（包含Cookie占位符，需替换为你自己的Cookie）
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
            "Accept": "*/*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": "https://quote.eastmoney.com/",
            "Connection": "keep-alive",
            # 替换成你从浏览器Network中复制的Cookie
            "Cookie": "qgqp_b_id=566f537df45768202f8ee3fab413ab18; st_nvi=BDnT9b6FzB82sssWa8FL-0fcc; nid18=05dbba35d2bafeadc98c725173bf7950; nid18_create_time=1769432175360; gviem=tr3rXNKKCJXg8ed5a8YeSa0b5; gviem_create_time=1769432175360; emshistory=%5B%22%E9%A1%BA%E5%8D%9A%E5%90%88%E9%87%91%22%5D; EMFUND1=null; EMFUND2=null; EMFUND3=null; EMFUND4=null; EMFUND5=null; EMFUND6=null; EMFUND7=null; EMFUND8=null; EMFUND0=null; EMFUND9=02-03 14:18:52@#$%u6613%u65B9%u8FBE%u5168%u7403%u6210%u957F%u7CBE%u9009%u6DF7%u5408%28QDII%29%u4EBA%u6C11%u5E01A@%23%24012920; st_si=60154766511671; fullscreengg=1; fullscreengg2=1; st_asi=delete; st_pvi=99319086967627; st_sp=2026-01-26%2020%3A56%3A15; st_inirUrl=https%3A%2F%2Fwww.eastmoney.com%2F; st_sn=146; st_psi=20260220142355647-113200301327-5434379132"
        }

    def get_stock_data(self, stock_code):
        """
        获取指定股票的行情数据
        :param stock_code: 股票代码（如：600000 浦发银行，000001 平安银行）
        :return: 解析后的股票行情字典，失败返回None
        """
        # 构造请求参数（根据东方财富API规则，不同市场需要加前缀）
        if stock_code.startswith(("6", "9")):  # 沪市A股/科创板
            secid = f"1.{stock_code}"
        elif stock_code.startswith(("0", "1", "3")):  # 深市A股/LOF基金/创业板
            secid = f"0.{stock_code}"
        else:
            print(f"暂不支持的股票代码格式：{stock_code}")
            return None

        # API请求参数（fields是需要获取的行情字段，可按需增减）
        params = {
            "secid": secid,
            "ut": "fa5fd1943c7b386f172d6893dbfba1089",
            "fields": "f43,f44,f45,f46,f57,f58,f60,f61,f107,f169,f170,f116,f31,f32,f33,f34",
            "invt": 2,
            "fltt": 2,
            "fields2": "f59,f163,f164,f165,f166,f167,f168,f169,f170,f171,f172,f173,f174,f175,f176,f177,f178,f179,f180,f181,f182,f183,f184,f185,f186,f187,f188,f189,f190,f191,f192,f193,f194,f195,f196,f197,f198,f199,f200,f201,f202,f203,f204,f205,f206,f207,f208,f209,f210,f211,f212,f213,f214,f215,f216,f217,f218,f219,f220,f221,f222,f223,f224,f225,f226,f227,f228,f229,f230,f231,f232,f233,f234,f235,f236,f237,f238,f239,f240,f241,f242,f243,f244,f245,f246,f247,f248,f249,f250,f251,f252,f253,f254,f255,f256,f257,f258,f259,f260,f261,f262,f263,f264,f265,f266,f267,f268,f269,f270,f271,f272,f273,f274,f275,f276,f277,f278,f279,f280,f281,f282,f283,f284,f285,f286,f287,f288,f289,f290"
        }

        try:
            # 发送GET请求（带上Cookie和请求头）
            response = requests.get(
                url=self.api_url,
                params=params,
                headers=self.headers,
                timeout=10  # 超时时间10秒
            )
            response.raise_for_status()  # 抛出HTTP错误（如403/500）

            # 解析JSON数据
            data = response.json()
            if data.get("rc") == 0 and data.get("data"):
                # 字段映射（把数字字段码转成易理解的名称）
                field_map = {
                    "f43": "最新价",
                    "f44": "最高价",
                    "f45": "最低价",
                    "f46": "开盘价",
                    "f57": "股票代码",
                    "f58": "股票名称",
                    "f60": "昨收价",
                    "f61": "涨跌额",
                    "f107": "成交量",
                    "f169": "涨跌幅(%)",
                    "f170": "换手率(%)",
                    "f116": "成交额",
                    "f31": "买一价",
                    "f32": "卖一价",
                    "f33": "买一量",
                    "f34": "卖一量"
                }
                # 格式化返回结果
                result = {}
                for field_code, field_name in field_map.items():
                    result[field_name] = data["data"].get(field_code, "无数据")
                return result
            else:
                print(f"接口返回异常：{data}")
                return None

        except requests.exceptions.RequestException as e:
            print(f"请求失败：{str(e)}")
            return None
        except json.JSONDecodeError:
            print("返回数据不是合法的JSON格式")
            return None

# 测试使用
if __name__ == "__main__":
    # 初始化API对象
    east_money_api = EastMoneyStockApi()
    
    # 替换成你要查询的股票代码（示例：164701 黄金LOF）
    stock_data = east_money_api.get_stock_data("165513")
    
    if stock_data:
        print("="*50)
        print(f"股票行情：{stock_data['股票名称']}({stock_data['股票代码']})")
        print("="*50)
        for key, value in stock_data.items():
            print(f"{key}: {value}")
    else:
        print("获取股票数据失败")