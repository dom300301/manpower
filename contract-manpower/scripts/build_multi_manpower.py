#!/usr/bin/env python3
"""
約用人員（113.1.30 前稱臨時人員）與勞務承攬人數統計　建檔程式

來源：人事總處全球資訊網「委外及多元人力運用專區 > 貳、多元人力 > 四、多元人力統計資料」
  (一) 約用人員(113年1月30日前為臨時人員)歷年統計資料  https://www.dgpa.gov.tw/mp/info?mid=152&uid=575&pid=10625
  (二) 運用勞務承攬人數統計                            https://www.dgpa.gov.tw/mp/info?mid=152&uid=575&pid=10624
原檔（xls / xlsx / ods）放在 raw/multi/約用人員/、raw/multi/勞務承攬/，下載網址記錄於 raw/multi/manifest.json。
另以 data/headcount.csv 中人事總處公教人力統計年報附表6（行政院所屬約用人員，分三類機構）
補上 113 年第1季以後（專區尚未公布的期別），並與專區檔重疊期別互相核對。

產出：data/multi_manpower.csv、data/multi_manpower_sources.json
執行：python3 -I contract-manpower/scripts/build_multi_manpower.py
"""
import csv, json, os, re, sys, zipfile, hashlib, datetime, warnings
import xml.etree.ElementTree as ET
warnings.filterwarnings('ignore')

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
RAW = os.path.join(BASE, 'raw', 'multi')
DATA = os.path.join(BASE, 'data')
PAGE = {'約用人員': 'https://www.dgpa.gov.tw/mp/info?mid=152&uid=575&pid=10625',
        '勞務承攬': 'https://www.dgpa.gov.tw/mp/info?mid=152&uid=575&pid=10624'}
# 組織改造前後名稱對照（只收承接關係明確者；其餘保留原名）。agency_now 供跨年度篩選，原名保留在 agency_raw。
AGENCY_NOW = {
    '行政院人事總處': '行政院人事行政總處', '行政院衛生署': '衛生福利部', '行政院環境保護署': '環境部',
    '行政院農業委員會': '農業部', '行政院勞工委員會': '勞動部', '原行政院勞工委員會': '勞動部',
    '行政院國家科學委員會': '國家科學及技術委員會', '科技部': '國家科學及技術委員會',
    '行政院原子能委員會': '核能安全委員會', '行政院金融監督管理委員會': '金融監督管理委員會',
    '行政院文化建設委員會': '文化部', '行政院原住民族委員會': '原住民族委員會', '行政院大陸委員會': '大陸委員會',
    '行政院國軍退除役官兵輔導委員會': '國軍退除役官兵輔導委員會', '行政院海岸巡防署': '海洋委員會',
    '行政院經濟建設委員會': '國家發展委員會', '原行政院經濟建設委員會': '國家發展委員會',
    '行政院研究發展考核委員會': '國家發展委員會', '原行政院研究發展考核委員會': '國家發展委員會',
    '行政院飛航安全委員會': '國家運輸安全調查委員會', '飛航安全委員會': '國家運輸安全調查委員會',
    '飛航安全調查委員會': '國家運輸安全調查委員會',
}
FIELDS = ['kind', 'year', 'year_ad', 'quarter', 'period', 'scope', 'agency', 'agency_now', 'agency_raw', 'org_type',
          'value', 'row_type', 'source_name', 'source_url', 'note']
TYPE_LABELS = {'行政機關': '行政機關', '公立學校': '公立學校', '公立醫療機構': '公立醫療機構',
               '公立衛生醫療機構': '公立醫療機構'}
NS = {'table': 'urn:oasis:names:tc:opendocument:xmlns:table:1.0',
      'office': 'urn:oasis:names:tc:opendocument:xmlns:office:1.0'}


# ---------------------------------------------------------------- 讀檔
def read_ods(path):
    z = zipfile.ZipFile(path)
    root = ET.fromstring(z.read('content.xml'))
    t = next(root.iter('{%s}table' % NS['table']))
    rows = []
    for r in t.iter('{%s}table-row' % NS['table']):
        rrep = int(r.get('{%s}number-rows-repeated' % NS['table'], '1'))
        row = []
        for c in r:
            if not (c.tag.endswith('table-cell') or c.tag.endswith('covered-table-cell')):
                continue
            rep = int(c.get('{%s}number-columns-repeated' % NS['table'], '1'))
            v = c.get('{%s}value' % NS['office'])
            v = float(v) if v is not None else '\n'.join(''.join(p.itertext()) for p in c) or None
            row.extend([v] * min(rep, 50))
        while row and row[-1] in ('', None):
            row.pop()
        rows.extend([row] * min(rrep, 5))
    return rows


def read_table(path):
    if path.lower().endswith('.ods'):
        return read_ods(path)
    if path.lower().endswith('.xls'):
        import xlrd
        sh = xlrd.open_workbook(path).sheet_by_index(0)
        return [[sh.cell_value(r, c) for c in range(sh.ncols)] for r in range(sh.nrows)]
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    return [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]


def txt(v):
    return '' if v is None else re.sub(r'[\s　]+', '', str(v))


def num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return None if v != v else v
    s = txt(v).replace(',', '')
    if s in ('-', '－', '—'):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return None


def fmt(v):
    v = round(float(v or 0), 2)
    return int(v) if v == int(v) else v


def norm_agency(raw):
    s = txt(raw)
    s = re.sub(r'[（(][^）)]*[）)]', '', s)   # 去括號附註，如「外交部（含北美事務協調委員會）」
    return s


# ---------------------------------------------------------------- 解析單一檔
def period_of(fname):
    m = re.match(r'(\d{3})年', fname)
    y = int(m.group(1))
    q = re.search(r'第([1-4１-４])季', fname)
    if not q:
        return y, 0, f'{y}年'
    qn = int(q.group(1).translate(str.maketrans('１２３４', '1234')))
    return y, qn, f'{y}年第{qn}季'


def parse_file(path, kind):
    fname = os.path.basename(path)
    y, q, per = period_of(fname)
    scope = '行政院以外中央機關' if '以外' in fname else '行政院所屬'
    rows = read_table(path)
    # 表頭列：含「機關名稱」或「主管部會」者
    h = None
    for i, r in enumerate(rows[:10]):
        for j, c in enumerate(r):
            t = txt(c)
            if '機關名稱' in t or '主管部會' in t:
                h, ncol = i, j
                break
        if h is not None:
            break
    if h is None:
        raise ValueError(f'{fname} 找不到表頭')
    head = rows[h]
    sub = rows[h + 1] if h + 1 < len(rows) else []
    width = max(len(head), len(sub))
    lab = {}
    for c in range(ncol + 1, width):
        a = txt(head[c]) if c < len(head) else ''
        b = txt(sub[c]) if c < len(sub) else ''
        lab[c] = (a, b)
    type_cols = {c: TYPE_LABELS[l] for c, (a, b) in lab.items() for l in (a, b) if l in TYPE_LABELS}
    if type_cols:
        cols = type_cols
    else:
        vc = next((c for c, (a, b) in lab.items() if '人數' in a + b or '合計' in a), None)
        if vc is None:
            vc = ncol + 1
        cols = {vc: '合計'}
    out, reported, notes = [], {}, []
    started = False
    for r in rows[h + 1:]:
        name = txt(r[ncol]) if ncol < len(r) else ''
        first = txt(r[0]) if r else ''
        if first.startswith(('註', '備註', '說明', '1、', '2、', '3、', '2.', '3.')) or name.startswith(('註', '備註')):
            notes.append(str(r[0] if first else r[ncol]).strip())
            started = True if out else started
            continue
        if notes:   # 註解之後的列都視為註解
            if first:
                notes.append(str(r[0]).strip())
            continue
        vals = {t: num(r[c]) if c < len(r) else None for c, t in cols.items()}
        if not name:
            if out and any(v not in (None, 0) for v in vals.values()):   # 無標籤之合計列（如 102 年第1季）
                reported.update({t: v for t, v in vals.items() if v is not None})
            continue
        if name in ('合計', '總計'):
            reported.update({t: v for t, v in vals.items() if v is not None})
            continue
        if all(v is None for v in vals.values()):
            continue   # 次表頭（如「進用臨時人員人數」「行政機關」）
        for t, v in vals.items():
            out.append({'agency': norm_agency(r[ncol]), 'agency_raw': txt(r[ncol]), 'org_type': t,
                        'value': fmt(v)})
    note = ' '.join(re.sub(r'\s+', ' ', n) for n in notes).strip()
    m = re.search(r'不含部分工時之(?:臨時|約用)人員([\d,]+)人', note)
    part_time = int(m.group(1).replace(',', '')) if m else None
    return {'file': fname, 'year': y, 'quarter': q, 'period': per, 'scope': scope, 'rows': out,
            'reported': {k: fmt(v) for k, v in reported.items()}, 'note': note, 'part_time': part_time}


# ---------------------------------------------------------------- 主程式
def main():
    man = json.load(open(os.path.join(RAW, 'manifest.json'), encoding='utf-8'))
    url_of = {(m['kind'], m['name']): m['url'] for m in man}
    out, sources, problems, decimals = [], [], [], []
    for kind in ('約用人員', '勞務承攬'):
        folder = os.path.join(RAW, kind)
        for fname in sorted(os.listdir(folder)):
            path = os.path.join(folder, fname)
            p = parse_file(path, kind)
            url = url_of.get((kind, fname), '')
            sname = f'人事總處 委外及多元人力運用專區 {kind}統計 {p["period"]}（{p["scope"]}）'
            # 驗證：各機關加總＝檔內合計
            for t in sorted({r['org_type'] for r in p['rows']}):
                s = round(sum(r['value'] for r in p['rows'] if r['org_type'] == t), 2)
                rep = p['reported'].get(t)
                if rep is None:
                    problems.append(f'{kind} {fname} {t}：檔內無合計列（加總 {s}）')
                elif abs(rep - s) > 0.011:
                    problems.append(f'{kind} {fname} {t}：各機關加總 {s} ≠ 檔內合計 {rep}')
            base = {'kind': kind, 'year': p['year'], 'year_ad': p['year'] + 1911, 'quarter': p['quarter'],
                    'period': p['period'], 'scope': p['scope'], 'source_name': sname, 'source_url': url}
            for r in p['rows']:
                out.append({**base, **r, 'agency_now': AGENCY_NOW.get(r['agency'], r['agency']),
                            'row_type': '機關', 'note': ''})
            if p['part_time'] is not None:
                out.append({**base, 'agency': '合計', 'agency_now': '合計', 'agency_raw': '合計', 'org_type': '部分工時',
                            'value': p['part_time'], 'row_type': '部分工時(另計)',
                            'note': '檔內備註所載未計入本表之部分工時人數'})
            for t, v in p['reported'].items():
                out.append({**base, 'agency': '合計', 'agency_now': '合計', 'agency_raw': '合計', 'org_type': t,
                            'value': v, 'row_type': '檔內合計', 'note': ''})
            if any(isinstance(r['value'], float) for r in p['rows']):
                decimals.append(fname)
            sources.append({'kind': kind, 'file': fname, 'period': p['period'], 'year': p['year'],
                            'quarter': p['quarter'], 'scope': p['scope'], 'download_url': url,
                            'page_url': PAGE[kind], 'sha256': hashlib.sha256(open(path, 'rb').read()).hexdigest(),
                            'agencies': len({r['agency'] for r in p['rows']}),
                            'reported_total': p['reported'], 'part_time_excluded': p['part_time'],
                            'note': p['note']})
    # 年報附表6：補 113 年以後（專區未公布期別），並核對重疊期
    yb = {}
    with open(os.path.join(DATA, 'headcount.csv'), encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if r['category'] == '臨時人員(約用)' and '附表6' in r['source_name']:
                qm = re.match(r'第(\d)季', r['note'])
                t = r['agency_group'].replace('行政院所屬-', '').replace('行政院所屬', '')
                t = {'公立衛生醫療機構': '公立醫療機構', '合計': '合計'}.get(t, t)
                yb[(int(r['year']), int(qm.group(1)), t)] = (int(r['value']), r)
    have = {(r['year'], r['quarter'], r['org_type']): r['value'] for r in out
            if r['kind'] == '約用人員' and r['scope'] == '行政院所屬' and r['row_type'] == '檔內合計'}
    checks = []
    for (y, q, t), (v, r) in sorted(yb.items()):
        if t == '合計':
            continue
        if (y, q, t) in have:
            checks.append({'period': f'{y}年第{q}季', 'org_type': t, '專區': have[(y, q, t)], '年報附表6': v,
                           'match': have[(y, q, t)] == v})
        else:
            out.append({'kind': '約用人員', 'year': y, 'year_ad': y + 1911, 'quarter': q, 'period': f'{y}年第{q}季',
                        'scope': '行政院所屬', 'agency': '合計', 'agency_now': '合計', 'agency_raw': '合計', 'org_type': t, 'value': v,
                        'row_type': '年報合計', 'source_name': r['source_name'], 'source_url': r['source_url'],
                        'note': '專區尚未公布本期分機關資料，取自公教人力統計年報附表6（僅分三類機構）'})
    out.sort(key=lambda r: (r['kind'], r['year'], r['quarter'], r['scope'], r['row_type'] != '檔內合計',
                            r['agency'], r['org_type']))
    with open(os.path.join(DATA, 'multi_manpower.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(out)
    json.dump({'built': datetime.date.today().isoformat(), 'pages': PAGE, 'files': sources,
               'yearbook_crosscheck': checks, 'problems': problems, 'files_with_decimals': decimals},
              open(os.path.join(DATA, 'multi_manpower_sources.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(f'寫出 {len(out)} 列；來源檔 {len(sources)} 個；問題 {len(problems)} 項；含小數之原檔 {len(decimals)} 個')
    for p in problems:
        print('  [問題]', p)
    bad = [c for c in checks if not c['match']]
    print(f'年報附表6 重疊期核對 {len(checks)} 筆，不一致 {len(bad)} 筆')
    for c in bad:
        print('  [不一致]', c)


if __name__ == '__main__':
    main()
