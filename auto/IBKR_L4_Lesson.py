from ibapi.client import *
from ibapi.wrapper import *
import time
import threading
from ibapi.ticktype import TickTypeEnum


class TestApp(EClient, EWrapper):
    def __init__(self):
        EClient.__init__(self, self)
        self.connected = False

    def nextValidId(self, orderId):
        self.orderId = orderId
        print(f"连接已建立，起始订单ID: {orderId}")
        self.connected = True

    def nextId(self):
        self.orderId += 1
        return self.orderId
    
    def currentTime(self, time):
        print(f"当前时间: {time}")

    def error(self, reqId, errorTime, errorCode, errorString, advancedOrderRejectJson):
        print(f"reqId [ID:{reqId}, 时间:{errorTime}, 错误代码:{errorCode}]: {errorString}, orderReject: {advancedOrderRejectJson}")

    def contractDetails(self, reqId, contractDetails):
        attrs=vars(contractDetails)
        #print("\n".join(f"{name}: {value}" for name, value in attrs.items()))
        print(contractDetails.contract)
            
    def contractDetailsEnd(self, reqId):
        print(f"合约详情查询结束，reqId: {reqId}")
        self.disconnect()  # 查询结束后断开连接
    
    def tickPrice(self, reqId, tickType, price, attrib):
        print(f"tickPrice - reqId: {reqId}, tickType: {TickTypeEnum.to_str(tickType)}, price: {price}")

    def tickSize(self, reqId, tickType, size):
        print(f"tickSize - reqId: {reqId}, tickType: {TickTypeEnum.to_str(tickType)}, size: {size}")    
    
app=TestApp()
app.connect("127.0.0.1", 7496, 0)
threading.Thread(target=app.run).start()

# 等待连接建立（通过 nextValidId 回调设置 connected=True）
while not app.connected:
    time.sleep(0.1)

mycontract = Contract()
# stock
mycontract.symbol = "GLD"
mycontract.secType = "STK"
mycontract.exchange = "SMART"  
mycontract.currency = "USD"
mycontract.primaryExchange = "NASDAQ"  # 可选，指定主交易所
app.reqContractDetails(app.nextId(), mycontract)
app.reqMktData(app.nextId(), mycontract, "232", False, False, [])

# future
# mycontract.symbol = "ES"
# mycontract.secType = "FUT"
# mycontract.currency = "USD"
# mycontract.exchange = "CME"  
# mycontract.lastTradeDateOrContractMonth = "202603"  # 期货需指定到期月
# app.reqContractDetails(app.nextId(), mycontract)

# Option
# mycontract.symbol = "SPX"
# mycontract.secType = "OPT"
# mycontract.currency = "USD"
# mycontract.exchange = "SMART"  
# mycontract.lastTradeDateOrContractMonth = "202603"  # 期货需指定到期月
# mycontract.right="P"  # 权利类型，C=看涨，P=看跌
# mycontract.tradingClass = "SPXW"  # 交易类别，可选但有助于精确匹配

# app.reqContractDetails(app.nextId(), mycontract)

