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
        self.next_req_id = 1  # 单独的请求ID计数器（用于市场数据等）
        self.order_status = None  # 存储订单状态
        self.market_data = {}  # 存储市场数据，按 reqId 分组
        self.market_data_received = False  # 标记是否已收到市场数据

    def get_next_req_id(self):
        """返回下一个唯一的请求ID（用于市场数据、历史数据等）。"""
        rid = self.next_req_id
        self.next_req_id += 1
        return rid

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
        print(f"❌ 错误 - reqId:{reqId} | 代码:{errorCode} | 信息:{errorMsg}")

    # 回调：价格数据
    def tickPrice(self, reqId, tickType, price, attrib):
        tick_name = TickTypeEnum.toStr(tickType)
        # 按 reqId 存储，避免不同订阅覆盖
        self.market_data.setdefault(reqId, {})[tick_name] = price

    # 回调：数量数据
    def tickSize(self, reqId, tickType, size):
        tick_name = TickTypeEnum.toStr(tickType)
        # 按 reqId 存储，避免不同订阅覆盖
        self.market_data.setdefault(reqId, {})[tick_name] = size

# -------------------------- 定义MGC合约（微型黄金期货） --------------------------
def create_mgc_contract():
    """创建MGC微型黄金期货合约对象"""
    contract = Contract()
    contract.symbol = "MGC"                      # 标的代码
    contract.secType = "FUT"                     # 证券类型：FUT=期货
    contract.exchange = "COMEX"                  # 交易所：COMEX（可改为NYMEX/SMART视你的数据权限）
    contract.currency = "USD"                    # 币种：美元
    contract.lastTradeDateOrContractMonth = "202604"  # 合约到期月份（YYYYMM格式）
    contract.multiplier = "10"                   # 合约乘数：每份合约10盎司
    return contract

# -------------------------- 定义MGC买入/卖出订单（限价单） --------------------------
def create_buy_order(limit_price):
    """创建MGC买入订单：限价单，1手"""
    order = Order()
    order.action = "BUY"             # 交易方向：买入
    order.totalQuantity = 1          # 交易数量：1手
    order.orderType = "LMT"          # 订单类型：LMT=限价单
    order.lmtPrice = limit_price     # 限价价格
    order.tif = "DAY"                # 时效：DAY（当日有效）
    order.outsideRth = True          # 允许常规交易时间之外交易
    order.transmit = True
    return order

def create_sell_order(limit_price):
    """创建MGC卖出订单：限价单，1手"""
    order = Order()
    order.action = "SELL"            # 交易方向：卖出
    order.totalQuantity = 1          # 交易数量：1手
    order.orderType = "LMT"          # 订单类型：LMT=限价单
    order.lmtPrice = limit_price     # 限价价格
    order.tif = "DAY"                # 时效：DAY（当日有效）
    order.outsideRth = True          # 允许常规交易时间之外交易
    order.transmit = True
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

    # 3. 启动通信线程（ibapi必须用线程处理回调）并等待 nextValidId 回调
    api_thread = threading.Thread(target=ib_api.run, daemon=True)
    api_thread.start()

    # 等待最多10秒钟以获取 nextValidId（order_id）
    wait_seconds = 10
    waited = 0
    while ib_api.order_id is None and waited < wait_seconds:
        time.sleep(0.5)
        waited += 0.5

    # 4. 检查是否获取到订单ID
    if not ib_api.order_id:
        print("❌ 未获取到有效订单ID，无法下单")
        ib_api.disconnect()
        return

    # 5. 创建合约和订单
    mgc_contract = create_mgc_contract()

    # 6. 查询市场数据（市价、买一价、卖一价）
    print("\n📊 正在获取 MGC 市场数据...")
    # 使用独立的请求ID，不要与 order_id 混淆
    market_data_req_id = ib_api.get_next_req_id()
    print(f"📌 market data reqId: {market_data_req_id}")
    ib_api.reqMktData(market_data_req_id, mgc_contract, "", False, False, [])

    # 等待获取到市场数据（最多等待10秒）
    max_wait = 10
    waited = 0
    while waited < max_wait:
        time.sleep(0.5)
        waited += 0.5
        md = ib_api.market_data.get(market_data_req_id, {})
        # 检查是否获取到关键价格数据
        if (md.get('BID') is not None or
            md.get('ASK') is not None or
            md.get('LAST') is not None):
            ib_api.market_data_received = True
            break

    # 打印市场数据
    print("\n📈 MGC 微型黄金期货市场数据：")
    md = ib_api.market_data.get(market_data_req_id, {})
    print(f"   市价（最新成交价）: {md.get('LAST', '暂无数据')}")
    print(f"   买一价（BID）: {md.get('BID', '暂无数据')}")
    print(f"   卖一价（ASK）: {md.get('ASK', '暂无数据')}")
    print(f"   买一量: {md.get('BID_SIZE', '暂无数据')}")
    print(f"   卖一量: {md.get('ASK_SIZE', '暂无数据')}")

    if not ib_api.market_data_received:
        print("⚠️  未获取到市场数据，但仍继续下单")

    # 取消市场数据订阅
    try:
        ib_api.cancelMktData(market_data_req_id)
    except Exception as e:
        print(f"⚠️  取消市场数据订阅时出错（可忽略）: {e}")
    time.sleep(0.5)

    # 7. 提交订单（保持在注释状态）
    try:
        # 以买一价买入1手MGC
        md = ib_api.market_data.get(market_data_req_id, {})
        # 买入使用卖一价（ASK）
        ask_price = md.get('ASK', 0)
        buy_order = create_buy_order(ask_price)
        print(f"\n📤 卖一价买入1手MGC - 价格:{ask_price} | 数量:1手")
        # ib_api.placeOrder(ib_api.order_id, mgc_contract, buy_order)
        # time.sleep(2)  # 等待订单状态回调

        # 卖出使用买一价（BID）
        bid_price = md.get('BID', 0)
        sell_order = create_sell_order(bid_price)
        print(f"📤 以买一价卖出1手MGC - 价格:{bid_price} | 数量:1手")
        # ib_api.placeOrder(ib_api.order_id + 1, mgc_contract, sell_order)
        # time.sleep(2)  # 等待订单状态回调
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