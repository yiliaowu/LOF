import asyncio
import pandas as pd
from datetime import datetime
from ib_insync import *

asyncio.set_event_loop(asyncio.new_event_loop())

ib = IB()

try:
    # 连接到TWS
    ib.connect('127.0.0.1', 7496, clientId=2)
    print("连接成功")

    # 定义GLD合约
    contract = Stock('GLD', 'SMART', 'USD')

    # 设置时间范围
    end_date = '20260208 23:59:59'  # 格式: YYYYMMDD HH:MM:SS
    duration = '1 M'                # 1个月的数据

    # ========== 1. 获取每日收盘价数据（美股正常交易时间 9:30 AM - 4:00 PM ET）==========
    print("正在获取每日数据...")
    daily_bars = ib.reqHistoricalData(
        contract,
        endDateTime=end_date,
        durationStr=duration,
        barSizeSetting='1 day',
        whatToShow='TRADES',
        useRTH=True,  # 只获取正常交易时间的数据
        formatDate=1
    )

    # 转换为DataFrame
    daily_data = []
    for bar in daily_bars:
        daily_data.append({
            '日期': bar.date,
            '开盘': bar.open,
            '最高': bar.high,
            '最低': bar.low,
            '收盘': bar.close,
            '成交量': bar.volume
        })

    daily_df = pd.DataFrame(daily_data)
    print(f"获取到 {len(daily_df)} 条每日数据")

    # ========== 2. 获取美东时间11:30:00的市价数据 ==========
    print("\n正在获取11:30:00 AM ET的市价数据...")
    # 使用1分钟间隔获取数据，然后精确筛选11:30:00 AM的时间点
    bars_1min = ib.reqHistoricalData(
        contract,
        endDateTime=end_date,
        durationStr=duration,
        barSizeSetting='1 min',
        whatToShow='TRADES',
        useRTH=False,
        formatDate=1
    )

    print(f"1分钟数据总数: {len(bars_1min)}")

    # 调试：分析时间分布
    time_counts = {}
    for bar in bars_1min:
        bar_time = bar.date
        time_key = f"{bar_time.hour:02d}:{bar_time.minute:02d}"
        time_counts[time_key] = time_counts.get(time_key, 0) + 1

    print("\n时间点分布（按小时:分钟）:")
    sorted_times = sorted(time_counts.items())
    for time_key, count in sorted_times:
        print(f"  {time_key} - 出现 {count} 次")

    # 打印前10条和最后10条数据
    if len(bars_1min) > 0:
        print("\n前10条1分钟数据时间:")
        for i, bar in enumerate(bars_1min[:10]):
            print(f"  {i+1}. {bar.date}")

        if len(bars_1min) > 10:
            print("\n最后10条1分钟数据时间:")
            for i, bar in enumerate(bars_1min[-10:]):
                print(f"  {len(bars_1min)-10+i+1}. {bar.date}")

    # 筛选11:30:00 AM的时间点
    bar_1130_data = []
    for bar in bars_1min:
        bar_time = bar.date
        # 直接美东时间 11:30 AM
        if bar_time.hour == 11 and bar_time.minute == 30:
            bar_1130_data.append({
                '日期时间': bar_time,
                '开盘': bar.open,
                '最高': bar.high,
                '最低': bar.low,
                '收盘': bar.close,
                '成交量': bar.volume
            })

    bar_1130_df = pd.DataFrame(bar_1130_data)
    print(f"\n获取到 {len(bar_1130_df)} 条11:30:00 AM数据")

    # ========== 3. 获取日本股市收盘时间黄金期货GC价格数据 ==========
    print("\n正在获取日本股市收盘时间（JST 15:00，对应美东时间凌晨1:00 AM）的黄金期货GC价格数据...")
    # 日本股市收盘时间：JST 15:00 (UTC+9)
    # 对应UTC时间：15:00 - 9 = 6:00 UTC
    # 对应美东时间EST (UTC-5)：6:00 - (-5) = 1:00 AM（当天）
    # 或EDT (UTC-4)：6:00 - (-4) = 2:00 AM（当天）
    # 由于GLD是美股ETF，在凌晨1:00 AM美东时间时还没开盘，使用黄金期货GC获取价格
    contract_gc = Future('GC', '202602', 'NYMEX')
    bars_japan_close = ib.reqHistoricalData(
        contract_gc,
        endDateTime=end_date,
        durationStr=duration,
        barSizeSetting='1 min',
        whatToShow='TRADES',
        useRTH=False,
        formatDate=1
    )

    print(f"GC期货1分钟数据总数: {len(bars_japan_close)}")

    # 筛选日本股市收盘时间对应的价格数据
    # 日本JST 15:00 = UTC 6:00 = 美东EST 1:00 AM（当天）或 EDT 2:00 AM（当天）
    bar_japan_data = []
    for bar in bars_japan_close:
        bar_time = bar.date
        # 美东时间 1:00 AM（当天）或 2:00 AM（当天）
        if (bar_time.hour == 1 and bar_time.minute == 0) or \
           (bar_time.hour == 2 and bar_time.minute == 0):
            bar_japan_data.append({
                '日期时间': bar_time,
                '开盘': bar.open,
                '最高': bar.high,
                '最低': bar.low,
                '收盘': bar.close,
                '成交量': bar.volume
            })

    bar_japan_df = pd.DataFrame(bar_japan_data)
    print(f"获取到 {len(bar_japan_df)} 条日本股市收盘时间数据（使用GC期货）")

    # ========== 4. 导出到CSV ==========
    # 导出每日收盘价
    daily_df.to_csv('GLD_daily_20260101_20260208.csv', index=False, encoding='utf-8-sig')
    print(f"\n每日收盘价已导出到: GLD_daily_20260101_20260208.csv")

    # 导出11:30 AM数据
    bar_1130_df.to_csv('GLD_11_30_AM_20260101_20260208.csv', index=False, encoding='utf-8-sig')
    print(f"11:30 AM数据已导出到: GLD_11_30_AM_20260101_20260208.csv")

    # 导出日本股市收盘时间数据（GC期货）
    bar_japan_df.to_csv('GC_Japan_Close_20260101_20260208.csv', index=False, encoding='utf-8-sig')
    print(f"日本股市收盘时间数据（GC期货）已导出到: GC_Japan_Close_20260101_20260208.csv")

    # 显示前几行数据
    print("\n每日收盘价示例:")
    print(daily_df.head())

    print("\n11:30 AM数据示例:")
    print(bar_1130_df.head())

    print("\n日本股市收盘时间数据示例（GC期货）:")
    print(bar_japan_df.head())

except Exception as e:
    print(f"发生错误: {e}")
    import traceback
    traceback.print_exc()
finally:
    ib.disconnect()
    print("\n已断开连接")

