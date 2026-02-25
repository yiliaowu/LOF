import requests,re
s = requests.Session()
s.trust_env=False
url='https://www.chinamoney.com.cn/chinese/bkusd/'
try:
    r=s.get(url,headers={"User-Agent":"Mozilla/5.0"},timeout=10,verify=False)
    r.encoding=r.apparent_encoding
    t=r.text
    print('len',len(t))
    print('--- first 2000 chars ---')
    print(t[:2000])
    print('\n--- all 4-decimal numbers on page ---')
    for m in re.finditer(r'([0-9]{1,3}\.\d{4})',t):
        print(m.group(1))
    print('\n--- search for JSON/XHR endpoints ---')
    for m in re.finditer(r'(https?://[\w\-./?=_%&]+|/r/cms[\w/\-._?=&%]+)',t):
        s=m.group(1)
        if 'json' in s.lower() or 'data' in s.lower() or 'ajax' in s.lower() or 'list' in s.lower():
            print(s)
except Exception as e:
    print('error',e)
