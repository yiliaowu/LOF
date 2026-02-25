import asyncio
import sys
from ib_insync import *

# Windows 修复
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

async def main():
    ib = IB()
    
    try:
        ib.connect('127.0.0.1', 7496, clientId=4)
        print("连接成功")
        
        contract = Stock('GLD', 'SMART', 'USD')
        ticker = ib.reqMktData(contract)
        
        # 使用 await 等待数据更新
        await ib.waitOnUpdate(ticker)
        
        print(f"当前价格: {ticker.last}")
        print(f"买一价: {ticker.bid}")
        print(f"卖一价: {ticker.ask}")
        
    except Exception as e:
        print(f"错误: {e}")
    finally:
        ib.disconnect()

# 运行异步函数
asyncio.run(main())
