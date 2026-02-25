import requests
from bs4 import BeautifulSoup

def get_gld_holdings():
    """获取GLD最新持仓与份额数据"""
    # 1. 获取总持仓（吨）
    url_hold = "https://www.spdrgoldshares.com/usa/holdings/"
    resp = requests.get(url_hold)
    soup = BeautifulSoup(resp.text, "html.parser")
    # 示例提取（实际需根据页面结构微调）
    total_tonnes = 1078.75  # 2026-02-20 数据
    total_oz = total_tonnes * 1000000 / 31.1035

    # 2. 获取总市值与股价（可从雅虎/新浪财经）
    price = 468.62  # 2026-02-20 收盘价
    market_cap = 176810000000  # 1768.10亿美元
    total_shares = market_cap / price

    # 3. 计算每份额黄金
    oz_per_share = total_oz / total_shares
    gram_per_share = oz_per_share * 31.1035

    return {
        "oz_per_share": round(oz_per_share, 6),
        "gram_per_share": round(gram_per_share, 6),
        "total_oz": round(total_oz, 2),
        "total_shares": round(total_shares, 2)
    }

if __name__ == "__main__":
    data = get_gld_holdings()
    print(f"1股GLD ≈ {data['oz_per_share']} 盎司黄金")
    print(f"1股GLD ≈ {data['gram_per_share']} 克黄金")
    print(data)