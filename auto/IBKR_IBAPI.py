from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from ibapi.order import Order
from ibapi.ticktype import TickTypeEnum
import threading
import time

# -------------------------- 核心类：整合EWrapper（回调）和EClient（通信） --------------------------
class IBApi(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)
        self.order_id = None  # 存储订单ID
        self.order_status = None  # 存储订单状态
        self.market_data = {}  # 存储市场数据
        self.market_data_received = False  # 标记是否已收到市场数据

    # 回调：获取下一个有效订单ID（必须获取，否则无法下单）
    def nextValidId(self, orderId: int):
        super().nextValidId(orderId)
        self.order_id = orderId
        print(f"✅ 获取到有效订单ID：{orderId}")

    # 回调：订单状态更新（监控下单结果）
    def orderStatus(self, orderId, status, filled, remaining, avgFillPrice,
                    permId, parentId, lastFillPrice, clientId, whyHeld, mktCapPrice):
        super().orderStatus(orderId, status, filled, remaining, avgFillPrice,
                            permId, parentId, lastFillPrice, clientId, whyHeld, mktCapPrice)
        self.order_status = status
        print(f"\n📝 订单状态更新 - ID:{orderId} | 状态:{status} | 已成交:{filled}股 | 剩余:{remaining}股")

    # 回调：下单确认（接收订单提交结果）
    def openOrder(self, orderId, contract, order, orderState):
        super().openOrder(orderId, contract, order, orderState)
        print(f"🔔 订单提交确认 - 标的:{contract.symbol} | 方向:{order.action} | 价格:{order.lmtPrice}")

    # 回调：错误信息（排查下单失败原因）
    def error(self, reqId, errorTime, errorCode, errorMsg, advancedOrderRejectJson):
        super().error(reqId, errorTime, errorCode, errorMsg, advancedOrderRejectJson)
        print(f"❌ 错误 - 代码:{errorCode} | 信息:{errorMsg}")

    # 回调：价格数据
    def tickPrice(self, reqId, tickType, price, attrib):
        tick_name = TickTypeEnum.toStr(tickType)
        self.market_data[tick_name] = price

    # 回调：数量数据
    def tickSize(self, reqId, tickType, size):
        tick_name = TickTypeEnum.toStr(tickType)
        self.market_data[tick_name] = size

# -------------------------- 定义GLD合约（适配IB官方合约规范） --------------------------
def create_gld_contract():
    """创建GLD合约对象（美股ETF，支持夜盘）"""
    contract = Contract()
    contract.symbol = "ZGLD"          # 标的代码
    contract.secType = "STK"         # 证券类型：STK=股票/ETF
    contract.exchange = "SMART"      # 交易所：SMART（必须，仅SMART支持夜盘）
    contract.currency = "USD"        # 币种：美元
    contract.primaryExchange = "ARCA" # GLD主交易所（可选，但建议指定，提升匹配效率）
    return contract

# -------------------------- 定义夜盘卖出订单（适配IB官方夜盘规则） --------------------------
def create_night_trade_order():
    """创建夜盘卖出订单：限价500美元，2股，DAY时效（含夜盘）"""
    order = Order()
    order.action = "SELL"            # 交易方向：卖出
    order.totalQuantity = 2          # 交易数量：2股
    order.orderType = "LMT"          # 订单类型：LMT=限价单（夜盘禁用MKT市价单）
    order.lmtPrice = 500.0           # 限价价格：500美元
    order.tif = "DAY"                # 时效：DAY（当日有效，包含日间+夜盘，20:00 ET自动取消）
    order.includeOvernight = True    # 核心：包含夜盘交易（IB官方必设）
    order.outsideRth = True           # 核心：允许常规交易时间之外交易
    order.transmit = True            # 立即提交订单（默认True，显式声明）
    
    return order

# -------------------------- 主函数：连接+下单+监控 --------------------------
def main():
    # 1. 初始化IB API客户端
    ib_api = IBApi()
    
    # 2. 连接TWS/IB Gateway（模拟盘端口7497，实盘7496；IB Gateway模拟4002，实盘4001）
    # 注意：连接前必须开启TWS/IB Gateway的API权限
    try:
        ib_api.connect(
            host="127.0.0.1",  # 本地连接
            port=7496,         # 模拟盘端口（实盘改7496）
            clientId=1         # 自定义Client ID，不重复即可
        )
        print("✅ 成功连接到IB TWS/IB Gateway")
    except Exception as e:
        print(f"❌ 连接失败：{e}")
        return

    # 3. 启动通信线程（ibapi必须用线程处理回调）
    api_thread = threading.Thread(target=ib_api.run, daemon=True)
    api_thread.start()
    time.sleep(1)  # 等待回调初始化

    # 4. 检查是否获取到订单ID
    if not ib_api.order_id:
        print("❌ 未获取到有效订单ID，无法下单")
        ib_api.disconnect()
        return

    # 5. 创建合约和订单
    gld_contract = create_gld_contract()
    sell_order = create_night_trade_order()

    # 6. 查询市场数据（市价、买一价、卖一价）
    print("\n📊 正在获取 GLD 市场数据...")
    market_data_req_id = ib_api.order_id  # 使用当前订单ID作为市场数据请求ID
    ib_api.reqMktData(market_data_req_id, gld_contract, "", False, False, [])

    # 等待获取到市场数据（最多等待10秒）
    max_wait = 10
    waited = 0
    while waited < max_wait:
        time.sleep(0.5)
        waited += 0.5
        # 检查是否获取到关键价格数据
        if (ib_api.market_data.get('BID') is not None or
            ib_api.market_data.get('ASK') is not None or
            ib_api.market_data.get('LAST') is not None):
            ib_api.market_data_received = True
            break

    # 打印市场数据
    print("\n📈 GLD 市场数据：")
    print(f"   市价（最新成交价）: {ib_api.market_data.get('LAST', '暂无数据')}")
    print(f"   买一价（BID）: {ib_api.market_data.get('BID', '暂无数据')}")
    print(f"   卖一价（ASK）: {ib_api.market_data.get('ASK', '暂无数据')}")
    print(f"   买一量: {ib_api.market_data.get('BID_SIZE', '暂无数据')}")
    print(f"   卖一量: {ib_api.market_data.get('ASK_SIZE', '暂无数据')}")

    if not ib_api.market_data_received:
        print("⚠️  未获取到市场数据，但仍继续下单")

    # 取消市场数据订阅
    try:
        ib_api.cancelMktData(market_data_req_id)
    except Exception as e:
        print(f"⚠️  取消市场数据订阅时出错（可忽略）: {e}")
    time.sleep(0.5)

    # 7. 提交订单
    try:
        print(f"\n📤 提交夜盘卖出订单 - GLD | 价格:500美元 | 数量:2股")
        ib_api.placeOrder(ib_api.order_id, gld_contract, sell_order)
        time.sleep(2)  # 等待订单状态回调
    except Exception as e:
        print(f"❌ 下单失败：{e}")
        ib_api.disconnect()
        return

    # 8. 监控订单状态（持续5秒，可按需延长）
    print("\n🔍 监控订单状态（5秒后断开连接）...")
    for _ in range(5):
        time.sleep(1)
        if ib_api.order_status:
            print(f"当前订单状态：{ib_api.order_status}", end="\r")

    # 9. 断开连接
    ib_api.disconnect()
    print("\n🔌 已断开与IB的连接")

if __name__ == "__main__":
    main()