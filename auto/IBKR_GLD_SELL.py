import asyncio
asyncio.set_event_loop(asyncio.new_event_loop())

from ib_insync import *

# 创建连接对象
ib = IB()

try:
    # 连接到TWS（本地IP:端口，客户端ID任意）
    ib.connect('127.0.0.1', 7496, clientId=2)
    print("连接成功")
    
    # 等待连接就绪（可选）
    ib.reqCurrentTime()
    
    # 定义合约（以AAPL股票为例）
    contract = Stock('GLD', 'SMART', 'USD')
    
    # 获取实时行情
    ticker = ib.reqMktData(contract)
    ib.sleep(3)  # 等待数据返回（增加等待时间）

    print(f"当前价格: {ticker.last}")
    print(f"买一价bid: {ticker.bid}")      # 买一价
    print(f"卖一价ask: {ticker.ask}")      # 卖一价
    print(f"前收盘价close: {ticker.close}")  # 前收盘价
    print(f"估算价格marketPrice(): {ticker.marketPrice()}")  # 估算价格

    # 验证bid价格是否有效
    bid_price = ticker.bid
    if bid_price is None or bid_price <= 0:
        print("警告：买一价无效，使用市价单")
        order = MarketOrder('SELL', 2)  # 使用市价单
    else:
        # 以买一价卖出，稍微降低0.01美元确保成交
        sell_price = round(bid_price, 2)
        print(f"使用限价单，价格: {sell_price}")
        order = LimitOrder('SELL', 2, sell_price)

    order.tif = 'GTC'          # 全时段有效
    order.outsideRth = True    # 允许常规交易时间段以外交易
    trade = ib.placeOrder(contract, order)
    print(f"订单已提交，ID: {trade.order.orderId}")
    print(f"订单类型: {order.orderType}, 数量: 2股, 方向: 卖出")

    # 等待订单状态更新
    ib.sleep(2)
    print(f"订单状态: {trade.orderStatus.status}")
    if trade.orderStatus.status == 'Filled':
        print("订单已成交！")
    elif trade.orderStatus.status == 'Submitted':
        print("订单已提交，等待成交...")
    
except Exception as e:
    print(f"连接失败: {e}")
finally:
    ib.disconnect()  # 断开连接

'''
三、核心功能模块详解
1. 合约定义
IBKR所有交易标的都需通过Contract对象定义：
# 股票
stock = Stock('AAPL', 'SMART', 'USD')

# 期货（需指定到期月）
future = Future('ES', '202612', 'GLOBEX', 'USD')

# 期权（需指定到期日、行权价、权利类型）
option = Option('SPY', '20261219', 500, 'C', 'SMART')

# 外汇
forex = Forex('EURUSD')  # 或Forex('EUR', 'USD', 'IDEALPRO')
2. 行情获取
支持实时、历史、深度行情：
# 实时行情（持续订阅）
ticker = ib.reqMktData(contract)
ib.sleep(1)
print(ticker.last, ticker.bid, ticker.ask)

# 历史数据（K线）
bars = ib.reqHistoricalData(
    contract, endDateTime='', durationStr='1 D',
    barSizeSetting='1 min', whatToShow='TRADES'
)
for bar in bars:
    print(bar.date, bar.open, bar.high, bar.low, bar.close)

# 取消订阅
ib.cancelMktData(ticker)
属性	说明
ticker.last	最新成交价
ticker.bid	最高买价（买一价）
ticker.ask	最低卖价（卖一价）
ticker.close	前收盘价
ticker.open	当日开盘价
ticker.high	当日最高价
ticker.low	当日最低价
ticker.midpoint	买卖价中间值

3. 下单交易
支持多种订单类型：
# 市价单
market_order = MarketOrder('BUY', 100)

# 限价单
limit_order = LimitOrder('BUY', 100, 150.0)

# 止损单
stop_order = StopOrder('SELL', 100, 145.0)

# 条件单（附加单）
parent_order = LimitOrder('BUY', 100, 150.0)
child_order = StopOrder('SELL', 100, 145.0)
parent_order.ocaGroup = 'OCA_GROUP_1'  # 设置OCA组

# 提交订单
trade = ib.placeOrder(contract, order)
print(f"订单状态: {trade.orderStatus.status}")
4. 账户与持仓管理
# 获取账户信息
account = ib.accountSummary()
print(account.NetLiquidation)  # 净资产

# 获取持仓
positions = ib.positions()
for pos in positions:
    print(pos.contract.symbol, pos.position, pos.avgCost)

# 获取订单状态
open_orders = ib.openOrders()
for order in open_orders:
    print(order.orderId, order.status)
四、实战注意事项
1. 连接稳定性
建议使用IB Gateway而非TWS（更稳定）
设置自动重连机制（ib_insync内置）
生产环境建议使用4001端口（实盘Gateway）
2. 订单管理
每次下单前获取nextValidId（订单ID）
使用reqIds(-1)获取可用ID
订单状态通过回调函数监听（如orderStatus）
3. 错误处理
捕获ConnectionError并重连
订单失败时检查errorCode和errorMsg
使用ib.errorEvent监听系统错误
4. 性能优化
避免频繁请求（IBKR有API调用限制）
批量处理数据（如使用reqContractDetails批量查询）
使用异步模式（ib_insync支持asyncio）
'''