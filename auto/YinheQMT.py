
# -*- coding: utf-8 -*-
global count
count = 1

def init(ContextInfo):
    # 初始化资金账号和交易标的
    ContextInfo.accID = "10100201130"  # 请修改为实际账号
    ContextInfo.code = "164701.SZ"     # 股票代码
    ContextInfo.nums = 100             # 委托数量（股）

def handlebar(ContextInfo):
    global count
    # 过滤历史K线，仅在最新的K线上产生信号
    if not ContextInfo.is_last_bar():
        return
    
    if count % 10 == 0:  # 示例条件：每执行10次下单
        # 使用passorder下单
        # 参数说明：23(证券代码), 1101(买卖类型-买入), 账户, 股票代码, 5(价格类型-最新价), 
        # 0(报价), 数量, 'A'(备用), 1(快速交易标识), 'A'(备用), ContextInfo
        passorder(23, 1101, ContextInfo.accID, ContextInfo.code, 5, 0, ContextInfo.nums, 'A', 1, 'A', ContextInfo)
    
    count += 1


'''
from xtquant.xttrader import XtQuantTrader
from xtquant.xttype import StockAccount
from xtquant import xtconstant

# 1. 定义路径和会话ID
import os
path = r'D:\银河证券QMT实盘 - 交易终端-北京\userdata_mini'  # 替换为你的MiniQMT的userdata_mini目录路径
session_id = 12345  # 任意整数，不同策略需不同

# 调试：检查路径
print(f"检查路径: {path}")
print(f"路径是否存在: {os.path.exists(path)}")

# 2. 创建交易对象并启动连接
xt_trader = XtQuantTrader(path, session_id)
print(f"创建交易对象成功, session_id: {session_id}")
acc = StockAccount('10100201130')  # 替换为实际账号
print(f"账号: {acc.account_id}")
xt_trader.start()  # 启动交易线程
print("交易线程已启动")

# 尝试连接（某些版本可能不需要）
connect_result = xt_trader.connect()
print(f"连接结果: {connect_result}")

# 尝试查询账户资产（测试是否实际可用）
print("\n尝试查询账户资产...")
try:
    asset = xt_trader.query_stock_asset(acc)
    print(f"账户资产查询结果: {asset}")
except Exception as e:
    print(f"查询资产失败: {e}")

# 尝试查询持仓
print("\n尝试查询持仓...")
try:
    positions = xt_trader.query_stock_positions(acc)
    print(f"持仓查询结果: {positions}")
except Exception as e:
    print(f"查询持仓失败: {e}")

# 如果资产和持仓都无法查询，则退出
try:
    asset = xt_trader.query_stock_asset(acc)
    if not asset:
        print("\n无法获取账户数据，请检查:")
        print("1. QMT 客户端是否已启动")
        print("2. 路径是否正确:", path)
        print("3. 账号是否已登录:", acc.account_id)
        print("4. QMT 是否启用了外部接口/API功能")
        print("5. session_id 是否与其他程序冲突:", session_id)
        exit()
except:
    print("\n无法连接到QMT，请检查:")
    print("1. QMT 客户端是否已启动")
    print("2. 路径是否正确:", path)
    print("3. 账号是否已登录:", acc.account_id)
    print("4. QMT 是否启用了外部接口/API功能")
    exit()

# 3. 下单操作
stock_code = '501018.SH'
order_id = xt_trader.order_stock(
    account=acc,
    stock_code=stock_code,
    order_type=xtconstant.STOCK_SELL,   # 证券卖出
    order_volume=165,                  # 数量（股）
    price_type=xtconstant.FIX_PRICE,   # 限价委托
    price=1.5,                       # 委托价格
    strategy_name='my_strategy',       # 策略名
    remark='my_remark'                 # 备注
)
print("委托编号：", order_id)
'''