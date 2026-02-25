import requests
import re
from datetime import datetime
import logging

def get_fund_nav_tencent(fund_code):
    """
    通过腾讯接口获取基金净值
    :param fund_code: 基金代码 (如 160719)
    :return: 包含净值信息的字典
    """
    # 嘉实黄金是深交所上市的 LOF，在腾讯接口中通常需要加 sz 前缀
    # 净值接口地址: jj + 代码
    url = f"http://qt.gtimg.cn/q=jj{fund_code}"
    
    try:
        response = requests.get(url)
        # 腾讯返回的数据编码通常是 gbk
        content = response.content.decode('gbk')
        
        # 返回格式示例: v_jj160719="1~嘉实黄金~160719~1.0340~1.0310~2024-05-23~...";
        # 我们用引号分割获取中间的数据部分
        data_str = content.split('"')[1]
        data_list = data_str.split('~')
        print(data_list)
        if len(data_list) < 5:
            return "获取数据失败，请检查基金代码。"

        fund_info = {
            "基金代码": data_list[0],
            "基金名称": data_list[1],
            "基金场内交易价格（二级市场）": data_list[2],
            "场内价格涨跌幅（%）": data_list[3],
            "单位净值": data_list[5],  # 当前最新净值
            "累计净值": data_list[6],  # 累计净值
            "净值日涨跌幅（%）": data_list[7],  # 累计净值
            "净值日期": data_list[8]   # 净值更新日期
        }
        return fund_info

    except Exception as e:
        return f"发生错误: {e}"


import requests
import json
from datetime import datetime

def get_usd_cny_mid_rate():
    """
    获取美元/人民币汇率最新中间价（数据源：中国外汇交易中心）
    
    Returns:
        dict: 包含汇率、更新时间等信息的字典，失败返回None
    """
    # 中国外汇交易中心汇率中间价接口
    url = "https://www.safe.gov.cn/AppStructured/hlw/RMBParity.do"
    
    # 请求参数：获取最新的汇率数据
    params = {
        'startDate': '',
        'endDate': '',
        'queryYN': 'true'
    }
    
    # 请求头，模拟浏览器访问
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
        'Referer': 'https://www.safe.gov.cn/',
        'Accept': 'application/json, text/javascript, */*; q=0.01',
        'X-Requested-With': 'XMLHttpRequest'
    }
    
    try:
        # 发送POST请求获取汇率数据
        response = requests.post(
            url=url,
            params=params,
            headers=headers,
            timeout=15
        )
        response.raise_for_status()  # 触发HTTP错误
        
        # 解析JSON数据
        data = response.json()
        
        # 提取美元/人民币汇率（美元的code是132）
        if 'records' in data and len(data['records']) > 0:
            # 遍历找到美元对应的汇率记录
            for record in data['records']:
                if record.get('code') == '132' and record.get('currName') == '美元':
                    result = {
                        '货币对': '美元/人民币',
                        '最新中间价': float(record.get('parityPrice', 0)),
                        '更新日期': record.get('publishDate', '未知'),
                        '查询时间': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    }
                    return result
            
            print("未找到美元/人民币汇率数据")
            return None
        else:
            print("未获取到汇率数据")
            return None
            
    except requests.exceptions.RequestException as e:
        print(f"网络请求错误: {e}")
        # 备用方案：使用新浪财经的汇率接口
        return get_usd_cny_backup()
    except json.JSONDecodeError as e:
        print(f"数据解析错误: {e}")
        return None
    except Exception as e:
        print(f"未知错误: {e}")
        return None

def get_usd_cny_backup():
    """
    备用接口：新浪财经美元/人民币汇率（防止主接口失效）
    """
    try:
        url = "https://finance.sina.com.cn/forex/api/openapi.php/forex_CNYX/gettick"
        params = {'symbol': 'USDCNY'}
        
        response = requests.get(url, params=params, timeout=10)
        data = response.json()
        
        if data.get('result') and data['result'].get('data'):
            usd_data = data['result']['data'].get('USDCNY', {})
            result = {
                '货币对': '美元/人民币',
                '最新中间价': float(usd_data.get('mid', 0)),
                '更新日期': datetime.now().strftime('%Y-%m-%d'),
                '查询时间': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                '备注': '数据来自新浪财经（备用接口）'
            }
            return result
        return None
    except:
        return None

# 测试获取 160719 (嘉实黄金)
if __name__ == "__main__":
    code = "160719"
    result = get_fund_nav_tencent(code)
    
    if isinstance(result, dict):
        print(f"--- 基金信息 ({result['净值日期']}) ---")
        for key, value in result.items():
            print(f"{key}: {value}")
    else:
        print(result)
    # 获取美元/人民币汇率中间价
    rate_info = get_usd_cny_mid_rate()
    
    if rate_info:
        print("=" * 50)
        print("美元/人民币汇率最新中间价")
        print("=" * 50)
        for key, value in rate_info.items():
            print(f"{key:<8}: {value}")
    else:
        print("获取汇率失败，请检查网络或稍后重试")