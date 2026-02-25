import requests, re
s = requests.Session()
s.trust_env = False
url = 'https://www.chinamoney.com.cn/chinese/bkccpr/'
try:
    r = s.get(url, headers={"User-Agent":"Mozilla/5.0"}, timeout=10, verify=False)
    r.encoding = r.apparent_encoding
    t = r.text
    print('--- first 2000 chars ---')
    print(t[:2000])
    print('\n--- occurrences of "美元" with surrounding 200 chars ---')
    for m in re.finditer(r'(?:美元|USD|美元兑人民币|美元/人民币)', t, re.IGNORECASE):
        pos = m.start()
        print('--- pos', pos, '---')
        print(t[max(0,pos-200):pos+200])
    print('\n--- all 4-decimal numbers on page ---')
    for m in re.finditer(r'([0-9]{1,3}\.\d{4})', t):
        print(m.group(1))
    print('\n--- all floats between 5 and 9 on page ---')
    for m in re.finditer(r'([0-9]+(?:\.[0-9]+)?)', t):
        try:
            v = float(m.group(1))
            if 5.0 <= v <= 9.0:
                print(v)
        except:
            pass
except Exception as e:
    print('error', e)
