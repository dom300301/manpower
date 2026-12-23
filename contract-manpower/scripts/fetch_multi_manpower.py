#!/usr/bin/env python3
"""
下載人事總處「委外及多元人力運用專區 > 四、多元人力統計資料」兩頁的原始統計檔：
  (一) 約用人員(113年1月30日前為臨時人員)歷年統計資料  pid=10625
  (二) 運用勞務承攬人數統計                            pid=10624
只抓原始格式（xls／xlsx／ods，不抓網站轉出的 pdf／ods 副本），存到 raw/multi/約用人員、raw/multi/勞務承攬，
並寫 raw/multi/manifest.json（檔名、下載網址、大小）。已下載且大小正常者不重抓。
需可連 www.dgpa.gov.tw（不含 www 的 dgpa.gov.tw 可能被重設連線）。
執行：python3 -I contract-manpower/scripts/fetch_multi_manpower.py
之後執行 build_multi_manpower.py → verify_multi_manpower.py → build.py
"""
import html, json, os, re, time, urllib.parse, urllib.request

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
RAW = os.path.join(BASE, 'raw', 'multi')
PAGES = {'約用人員': 'https://www.dgpa.gov.tw/mp/info?mid=152&uid=575&pid=10625',
         '勞務承攬': 'https://www.dgpa.gov.tw/mp/info?mid=152&uid=575&pid=10624'}
UA = {'User-Agent': 'Mozilla/5.0 (compatible; manpower-stat-fetch)'}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read()


def main():
    man = []
    for kind, page in PAGES.items():
        os.makedirs(os.path.join(RAW, kind), exist_ok=True)
        t = get(page).decode('utf-8', 'replace')
        links = []
        for m in re.finditer(r'href="(/FileConversion\?[^"]*)"', t):
            u = html.unescape(m.group(1))
            q = urllib.parse.parse_qs(urllib.parse.urlparse(u).query)
            if q.get('nfix', [''])[0] != '':
                continue   # 網站轉出的 pdf／ods 副本
            links.append(('https://www.dgpa.gov.tw' + u, q['name'][0]))
        print(f'{kind}：頁面列出 {len(links)} 個原始檔')
        for url, name in links:
            name = name.replace('.xlsx.xlsx', '.xlsx').replace('/', '_')
            path = os.path.join(RAW, kind, name)
            if not (os.path.exists(path) and os.path.getsize(path) > 1000):
                data = get(url)
                with open(path, 'wb') as f:
                    f.write(data)
                print('  下載', name, len(data))
                time.sleep(0.3)
            man.append({'kind': kind, 'name': name, 'url': url, 'size': os.path.getsize(path)})
    with open(os.path.join(RAW, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    print(f'manifest：{len(man)} 個檔')


if __name__ == '__main__':
    main()
