import pyautogui
import time
import subprocess
import os

def open_galaxy_trading_app():
    """
    打开中国银河证券海王星独立交易程序
    """
    try:
        # 尝试通过程序名称或安装路径打开
        # 常见的安装路径：C:\Program Files\Galaxy\Neptune 或类似的路径
        possible_paths = [
            r"C:\中国银河证券海王星独立交易\Tc.exe"
        ]
        
        app_opened = False
        for path in possible_paths:
            if os.path.exists(path):
                print(f"找到程序路径: {path}")
                subprocess.Popen(path)
                app_opened = True
                break
        
        if not app_opened:
            print("未找到海王星交易程序，请检查安装路径")
            print("可以通过修改 possible_paths 列表来指定正确的安装路径")
            return False
        
        # 等待程序启动
        print("等待程序启动...")
        time.sleep(5)
        return True
        
    except Exception as e:
        print(f"打开程序出错: {e}")
        return False

def buy_stock(stock_code, quantity):
    """
    以卖一价买入指定股票
    
    参数:
    stock_code (str): 股票代码，如"164701"
    quantity (int): 买入数量，如1000
    """
    try:
        # 等待程序完全加载
        time.sleep(2)
        
        print(f"开始执行买入操作...")
        print(f"股票代码: {stock_code}")
        print(f"买入数量: {quantity}")
        
        # 1. 查找并点击"买入"按钮或菜单
        # 这里需要根据实际界面调整坐标和操作
        # 可以使用 pyautogui.locateOnScreen() 定位按钮
        
        # 2. 输入股票代码
        pyautogui.typewrite(stock_code, interval=0.05)
        time.sleep(0.5)
        
        # 3. 按Tab或点击价格输入框
        pyautogui.press('tab')
        time.sleep(0.5)
        
        # 4. 这里应该获取当前卖一价，但需要从界面读取
        # 暂时注释，实际使用时需要通过OCR或其他方式获取卖一价
        # sell_one_price = get_sell_one_price()  # 自定义函数获取卖一价
        
        # 示例：假设卖一价已显示，按Tab跳过价格输入
        pyautogui.press('tab')
        time.sleep(0.5)
        
        # 5. 输入买入数量
        pyautogui.typewrite(str(quantity), interval=0.05)
        time.sleep(0.5)
        
        # 6. 点击"确认买入"或按Enter
        pyautogui.press('enter')
        time.sleep(1)
        
        print("买入操作已执行，请在交易程序中确认")
        return True
        
    except Exception as e:
        print(f"执行买入操作出错: {e}")
        return False

def buy_stock_manual():
    """
    手动输入买入参数
    """
    print("\n========== 海王星交易自动化脚本 ==========")
    print("该脚本将帮助您自动打开交易程序并执行买入操作")
    print()
    
    # 打开程序
    if open_galaxy_trading_app():
        print("\n程序已启动，准备执行交易...")
        time.sleep(3)
        
        # 执行买入操作：164701，1000股
        stock_code = "164701"  # 以卖一价买入
        quantity = 1000
        
        buy_stock(stock_code, quantity)
        
        print("\n提示：")
        print("1. 请确保海王星程序已正确安装")
        print("2. 请在程序启动后手动登录账户")
        print("3. 本脚本使用 pyautogui 模拟键盘鼠标操作")
        print("4. 实际操作可能需要根据界面布局调整坐标和步骤")
        print("5. 建议先测试小数量交易，确认流程正确后再大额操作")
    else:
        print("程序启动失败")

def main():
    """主函数"""
    buy_stock_manual()

if __name__ == "__main__":
    main()