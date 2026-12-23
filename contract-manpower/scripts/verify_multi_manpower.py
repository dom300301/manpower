#!/usr/bin/env python3
"""
驗證 data/multi_manpower.csv（約用人員／勞務承攬）。
與建檔程式分開、改用 pandas 重新讀原檔，逐格比對：
  1. csv 每一列「機關」數值＝原檔該機關、該欄數值（全部期別逐格，不抽樣）
  2. 每期各機關加總＝原檔合計列
  3. 年報附表6 與專區重疊期一致（讀 multi_manpower_sources.json 的核對結果）
  4. 必要欄位齊全、期別無重複
ods 檔需 odfpy；未安裝時改用 LibreOffice 轉檔（soffice），兩者皆無則略過並列為警告。
執行：python3 -I contract-manpower/scripts/verify_multi_manpower.py
"""
import csv, json, os, re, shutil, subprocess, tempfile, collections, warnings
import pandas as pd
warnings.filterwarnings('ignore')

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
RAW = os.path.join(BASE, 'raw', 'multi')
DATA = os.path.join(BASE, 'data')
errors, warns = [], []


def clean(s):
    return re.sub(r'[\s　]+', '', str(s)) if s is not None and str(s) != 'nan' else ''


def load(path):
    if path.endswith('.ods'):
        try:
            import odf  # noqa: F401
            return pd.read_excel(path, header=None, engine='odf')
        except ImportError:
            if not shutil.which('soffice'):
                return None
            tmp = tempfile.mkdtemp()
            subprocess.run(['soffice', '--headless', '--convert-to', 'xlsx', '--outdir', tmp, path],
                           capture_output=True, timeout=180)
            out = os.path.join(tmp, os.path.basename(path)[:-4] + '.xlsx')
            return pd.read_excel(out, header=None) if os.path.exists(out) else None
    return pd.read_excel(path, header=None, engine='xlrd' if path.endswith('.xls') else None)


rows = list(csv.DictReader(open(os.path.join(DATA, 'multi_manpower.csv'), encoding='utf-8-sig')))
meta = json.load(open(os.path.join(DATA, 'multi_manpower_sources.json'), encoding='utf-8'))
for i, r in enumerate(rows, start=2):
    for f in ('kind', 'year', 'period', 'scope', 'agency', 'org_type', 'value', 'row_type', 'source_url'):
        if r.get(f, '') == '':
            errors.append(f'第{i}列缺 {f}')
dup = collections.Counter((r['kind'], r['period'], r['scope'], r['agency_raw'], r['org_type'], r['row_type'])
                          for r in rows if r['row_type'] == '機關')
for k, n in dup.items():
    if n > 1:
        errors.append(f'重複列 {k} ×{n}')

by_file = collections.defaultdict(list)
url2file = {f['download_url']: (f['kind'], f['file']) for f in meta['files']}
for r in rows:
    if r['row_type'] == '機關':
        by_file[url2file[r['source_url']]].append(r)

checked = 0
for (kind, fname), rs in sorted(by_file.items()):
    df = load(os.path.join(RAW, kind, fname))
    if df is None:
        warns.append(f'{kind} {fname}：無法讀 ods（未安裝 odfpy 或 soffice），略過逐格比對')
        continue
    cells = df.map(clean).values.tolist()
    # 找名稱欄與各欄標題
    hdr = next((i, j) for i, row in enumerate(cells[:10]) for j, c in enumerate(row) if '機關名稱' in c or '主管部會' in c)
    hi, nc = hdr
    labels = {}
    for j in range(nc + 1, len(cells[hi])):
        lab = cells[hi][j] + '|' + (cells[hi + 1][j] if hi + 1 < len(cells) else '')
        for t in ('行政機關', '公立學校', '公立醫療機構'):
            if t in lab:
                labels[t] = j
    if not labels:
        labels['合計'] = next((j for j in range(nc + 1, len(cells[hi])) if '人數' in cells[hi][j] + cells[hi + 1][j] or '合計' in cells[hi][j]), nc + 1)
    name_row = {}
    for i in range(hi + 1, len(cells)):
        name_row.setdefault(cells[i][nc], i)
    for r in rs:
        i = name_row.get(r['agency_raw'])
        if i is None:
            errors.append(f'{kind} {fname}：原檔找不到機關「{r["agency_raw"]}」')
            continue
        raw = df.iat[i, labels[r['org_type']]]
        rv = 0.0 if clean(raw) in ('-', '－', '—') else float(raw)
        if abs(rv - float(r['value'])) > 0.005:
            errors.append(f'{kind} {fname} {r["agency_raw"]} {r["org_type"]}：csv {r["value"]} ≠ 原檔 {raw}')
        checked += 1
    # 合計列
    tot = collections.defaultdict(float)
    for r in rs:
        tot[r['org_type']] += float(r['value'])
    rep = {(r['org_type']): float(r['value']) for r in rows
           if r['row_type'] == '檔內合計' and url2file.get(r['source_url']) == (kind, fname)}
    for t, v in tot.items():
        if t not in rep:
            errors.append(f'{kind} {fname} {t}：無檔內合計')
        elif abs(rep[t] - v) > 0.011:
            errors.append(f'{kind} {fname} {t}：加總 {v} ≠ 檔內合計 {rep[t]}')

bad = [c for c in meta.get('yearbook_crosscheck', []) if not c['match']]
for c in bad:
    errors.append(f'年報附表6 與專區不一致：{c}')
if meta.get('problems'):
    errors.extend('建檔時問題：' + p for p in meta['problems'])

kinds = collections.Counter(r['kind'] for r in rows)
periods = {k: sorted({(int(r['year']), int(r['quarter'])) for r in rows if r['kind'] == k}) for k in kinds}
print(f'總列數 {len(rows)}；{dict(kinds)}')
for k, ps in periods.items():
    print(f'  {k}：{ps[0][0]}年{"第%d季" % ps[0][1] if ps[0][1] else ""} ～ {ps[-1][0]}年第{ps[-1][1]}季，共 {len(ps)} 期')
print(f'逐格比對 {checked} 格；年報附表6 重疊期核對 {len(meta.get("yearbook_crosscheck", []))} 筆')
print(f'錯誤 {len(errors)} 筆；警告 {len(warns)} 筆')
for e in errors[:50]:
    print('  [錯誤]', e)
for w in warns:
    print('  [警告]', w)
raise SystemExit(1 if errors else 0)
