import akshare as ak
import pandas as pd

def query_bid_ask(stock_code):
    """
    查询股票/基金的买一和卖一价格及数量

    Args:
        stock_code: 股票代码，格式如 '164701' 或 '164701.SZ'

    Returns:
        包含买一卖一信息的字典
    """
    # 提取纯数字代码
    code = stock_code.replace('.SZ', '').replace('.SH', '')

    # 获取沪深京实时行情数据
    stock_zh_a_spot_em = ak.stock_zh_a_spot_em()

    # 筛选目标股票
    target = stock_zh_a_spot_em[stock_zh_a_spot_em['代码'] == code]

    if target.empty:
        print(f"未找到代码为 {stock_code} 的股票/基金")
        return None

    row = target.iloc[0]

    # 提取买一卖一信息
    result = {
        '代码': row['代码'],
        '名称': row['名称'],
        '当前价格': row['最新价'],
        '买一价': row['买一价'],
        '买一量': row['买一量'],
        '卖一价': row['卖一价'],
        '卖一量': row['卖一量'],
        '涨跌幅': row['涨跌幅'],
        '成交量': row['成交量'],
        '成交额': row['成交额']
    }

    return result


def display_bid_ask(data):
    """格式化显示买一卖一信息"""
    if not data:
        return

    print("=" * 60)
    print(f"股票代码: {data['代码']}")
    print(f"股票名称: {data['名称']}")
    print(f"当前价格: {data['当前价格']}")
    print("-" * 60)
    print(f"{'卖一':>8} | 价格: {data['卖一价']:<10} | 数量: {data['卖一量']:<12}")
    print("-" * 60)
    print(f"{'买一':>8} | 价格: {data['买一价']:<10} | 数量: {data['买一量']:<12}")
    print("=" * 60)
    print(f"涨跌幅: {data['涨跌幅']}%")
    print(f"成交量: {data['成交量']} 手")
    print(f"成交额: {data['成交额']} 元")


if __name__ == "__main__":
    # 查询 164701.SZ（嘉实中证500ETF）
    result = query_bid_ask("164701.SZ")
    display_bid_ask(result)

    # 也可以同时查询多个
    print("\n\n")

    # 查询五档买卖盘口
    print("完整五档买卖盘口:")
    stock_zh_a_spot_em = ak.stock_zh_a_spot_em()
    target = stock_zh_a_spot_em[stock_zh_a_spot_em['代码'] == '164701']

    if not target.empty:
        row = target.iloc[0]
        print("\n卖盘:")
        for i in range(5, 0, -1):
            price = row.get(f'卖{i}价', '-')
            qty = row.get(f'卖{i}量', '-')
            print(f"  卖{i}: {price} | {qty}")

        print(f"\n买盘:")
        for i in range(1, 6):
            price = row.get(f'买{i}价', '-')
            qty = row.get(f'买{i}量', '-')
            print(f"  买{i}: {price} | {qty}")
