"""src/*.txt（独自の書式）と src/*.html（以前の解説）を site/data/*.json に変換し、一覧 index.json を作る。
書式: note: / # 大問 | 補足 / ## 小見出し / ? 問番号 | 答え / - 箇条書き / > 囲み / **太字** ==要点== ~~誤り~~"""
import re, json, html, pathlib, sys
R = pathlib.Path(__file__).parent; S = R/'src'; D = R/'data'; D.mkdir(parents=True, exist_ok=True)

def inl(s):
    s = html.escape(s, quote=False)
    s = re.sub(r'==(.+?)==', r'<b class="pt">\1</b>', s)
    s = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', s)
    return re.sub(r'~~(.+?)~~', r'<span class="x">\1</span>', s)

def from_txt(t):
    note, secs, cur, buf, ul = '', [], None, None, False
    def add(h):
        nonlocal cur
        if buf is not None: buf['h'] += h
        else:
            it = secs[-1]['items']
            if it and it[-1]['k'] == 'html': it[-1]['h'] += h
            else: it.append({'k':'html','h':h})
    def close():
        nonlocal ul
        if ul: add('</ul>'); ul = False
    for ln in t.splitlines():
        ln = ln.strip()
        if not ln: continue
        if ln.startswith('note:'): note = inl(ln[5:].strip()); continue
        if not ln.startswith('- '): close()
        if ln.startswith('## '): buf = None; secs[-1]['items'].append({'k':'h','t':ln[3:]})
        elif ln.startswith('# '):
            a = [x.strip() for x in ln[2:].split('|')]; buf = None
            secs.append({'t':a[0],'meta':a[1] if len(a)>1 else '','items':[]})
        elif ln.startswith('? '):
            a = ln[2:].split('|',1); buf = {'k':'q','n':a[0].strip(),'a':a[1].strip(),'h':''}; secs[-1]['items'].append(buf)
        elif ln.startswith('- '):
            if not ul: add('<ul>'); ul = True
            add('<li>'+inl(ln[2:])+'</li>')
        elif ln.startswith('> '): add('<div class="box">'+inl(ln[2:])+'</div>')
        elif ln.startswith('|'):
            c = [inl(x.strip()) for x in ln.strip('|').split('|')]
            add('<table><tr>'+''.join(f'<td>{x}</td>' for x in c)+'</tr></table>')
        else: add('<p>'+inl(ln)+'</p>')
    close()
    for s in secs:
        for i in s['items']:
            if 'h' in i: i['h'] = i['h'].replace('</table><table>','')
    return note, secs

def div(t, i):
    """t[i] で始まる <div> の終わりを返す"""
    d = 0
    for m in re.finditer(r'<div\b|</div>', t[i:]):
        d += 1 if m.group()[1] == 'd' else -1
        if d == 0: return i + m.end()
    raise ValueError('div')

def clean(h):
    h = re.sub(r'<!--.*?-->', '', h, flags=re.S)
    h = re.sub(r' style="[^"]*"', '', h)
    h = re.sub(r'<span class="pt">(.*?)</span>', r'<b class="pt">\1</b>', h)
    return re.sub(r'>\s+<', '><', h).strip()

def from_html(t):
    t = t[t.index('<body>')+6:t.index('</body>')]
    i = t.index('<div class="note">'); e = div(t, i); t = t[e:]
    secs = []
    parts = re.split(r'(<h2[^>]*>.*?</h2>)', t, flags=re.S)
    chunks = [('全体の構成','解答一覧つき',parts[0])]
    for h, b in zip(parts[1::2], parts[2::2]):
        m = re.match(r'<h2[^>]*>(.*?)(?:<span class="meta">(.*?)</span>)?</h2>', h, re.S)
        chunks.append((m[1].strip(), (m[2] or '').strip(), b))
    for ti, me, b in chunks:
        items, p = [], 0
        def raw(x):
            x = re.sub(r'</?section[^>]*>', '', clean(x))
            if x.count('<div') != x.count('</div>'):  # 問題を囲んでいた枠の片割れを落とす
                x = re.sub(r'^(?:</div>)+|(?:<div>)+$|^<div>(?=<h3>)', '', x)
            for y in re.split(r'(<h3>.*?</h3>)', x):
                if not y: continue
                m = re.fullmatch(r'<h3>(.*?)</h3>', y)
                items.append({'k':'h','t':re.sub('<[^>]+>','',m[1])} if m else {'k':'html','h':y})
        while (j := b.find('<div class="q">', p)) >= 0:
            raw(b[p:j]); e = div(b, j); q = b[j+15:e-6]
            m = re.match(r'\s*<span class="head">(.*?)</span>\s*<span class="ans">(.*?)</span>(.*)', q, re.S)
            items.append({'k':'q','n':re.sub('<[^>]+>','',m[1]),'a':re.sub('<[^>]+>','',m[2]),'h':clean(m[3])}); p = e
        raw(b[p:]); secs.append({'t':ti,'meta':me,'items':items})
    return secs

NOTE = '正解は公式に公表された解答と一致させ、1問ずつ解き直して確かめています。問題文は載せていないので、問題PDFと並べて使ってください。'
NOTES = {'rikkyo-bun-2026-jh': NOTE + '大問ⅠのB問1（写真の問題）だけは図版を確認できなかったため、公式の解答に従っています。'}
AK = 'https://akahon.net/public/uploads/Document/QuestionAnswer/meiji/meiji_2026_'
W = 'https://www.waseda.jp/inst/admission/'; WF = 'https://www.waseda.jp/flas/'
FAC = [('waseda','早稲田大学','bunka','文化構想学部','一般選抜'),('waseda','早稲田大学','bun','文学部','一般選抜'),
       ('meiji','明治大学','bun','文学部','学部別入試'),('meiji','明治大学','joko','情報コミュニケーション学部','学部別入試'),
       ('rikkyo','立教大学','bun','文学部','一般入試 2月11日実施'),('gakushuin','学習院大学','bun','文学部','コア試験')]
SUB = [('eng','英語'),('jh','日本史'),('ko','国語')]
WQ = {('bunka',2026):('other/2026/02/27/20024/','2026/08','2026/05','2026/03'),('bun',2026):('other/2026/02/16/19946/','2026/07','2026/05','2026/06'),
      ('bunka',2025):('other/2025/02/25/17554/','2025/08','2025/06','2025/05'),('bun',2025):('other/2025/02/25/17907/','2026/01','2025/07','2025/06'),
      ('bunka',2024):('other/2024/02/27/15835/','2025/01','2024/08','2024/04'),('bun',2024):('other/2024/02/27/15833/','2024/12','2024/07','2024/06')}
# 問題PDFの全ページ数と、大問ごとのページ（1ページ目が表紙。最初の「全体の構成」は除く）
PAGES = {'meiji-bun-2026-eng':(23,'2-2 3-3 4-12 13-21 22-23'),'meiji-bun-2026-jh':(18,'2-5 6-7 8-11 12-13 14-18'),'meiji-bun-2026-ko':(16,'2-9 10-14 15-16'),
         'meiji-joko-2026-eng':(15,'2-6 8-12 14-15'),'meiji-joko-2026-jh':(25,'2-7 8-13 14-19 20-25'),'meiji-joko-2026-ko':(35,'2-14 15-25 26-35'),
         'waseda-bun-2026-eng':(13,'2-3 4-8 9-10 11-11 12-12'),
         'waseda-bun-2026-jh':(11,'3-3 4-4 5-6 6-7 7-9 9-10'),'waseda-bun-2026-ko':(13,'2-5 6-8 9-10 11-12'),
         'waseda-bunka-2026-eng':(14,'2-3 4-8 9-10 11-11 12-13'),'waseda-bunka-2026-jh':(12,'2-3 4-6 6-8 9-11'),'waseda-bunka-2026-ko':(15,'2-7 8-10 11-14'),
         'waseda-bun-2025-eng':(13,'2-3 4-8 9-10 11-11 12-12'),'waseda-bun-2025-jh':(11,'2-2 3-3 4-5 5-7 7-8 9-10'),'waseda-bun-2025-ko':(13,'2-5 6-8 9-10 11-12'),
         'waseda-bunka-2025-eng':(12,'2-3 4-7 8-9 10-10 11-11'),'waseda-bunka-2025-jh':(12,'3-4 5-6 7-9 9-11'),'waseda-bunka-2025-ko':(16,'3-7 8-10 11-15'),
         'waseda-bun-2024-eng':(13,'3-4 5-8 9-10 11-11 12-12'),'waseda-bun-2024-jh':(10,'2-3 3-4 4-5 5-6 6-8 8-9'),'waseda-bun-2024-ko':(14,'3-6 7-9 10-11 12-13'),
         'waseda-bunka-2024-eng':(12,'2-3 4-7 8-9 10-10 11-11'),'waseda-bunka-2024-jh':(13,'3-5 5-7 7-9 9-12'),'waseda-bunka-2024-ko':(15,'2-5 6-8 9-14')}
idx = []
for u, un, f, fn, ex in FAC:
    for y in range(2026, 2021, -1):
        for s, sn in SUB:
            i = f'{u}-{f}-{y}-{s}'; L = []
            if u == 'waseda' and (f, y) in WQ:
                pg, e, k, n = WQ[f, y]; c = {'bunka':23,'bun':24}[f]
                d, w = {'eng':(e,'eigo'),'ko':(k,'kokugo'),'jh':(n,'nihonshi')}[s]
                L = [['問題PDF', f'{W}assets/uploads/{d}/{c}_{y}_ippan_{w}.pdf']]
                if y == 2026: L.append(['解答例・出題の意図', WF+{'bunka':'cms','bun':'hss'}[f]+f'/assets/uploads/2026/02/2026_{ {"bunka":"cms","bun":"hss"}[f]}_admission.pdf'])
                L.append(['大学の公開ページ', W+pg])
            elif u == 'meiji' and y == 2026:
                d = {'bun':'0213','joko':'0208'}[f]
                c = {'eng':'eng','jh':'jh','ko':'jp'}[s]
                L = [['問題PDF',f'{AK}{d}_{c}_q.pdf'],['公式解答',f'{AK}{d}_{c}_a.pdf'],['解答用紙',f'{AK}{d}_{c}_s.pdf'],['出題の意図',f'{AK}{d}_{c}_shutsudaiito.pdf']]
            else: L = [['東進の過去問データベース（無料会員）', f'https://www.toshin.com/daigaku/{u}/kakomon']]
            r = {'id':i,'u':u,'un':un,'f':f,'fn':fn,'y':y,'s':s,'sn':sn,'ex':ex,'links':L}
            src = next((p for p in (S/f'{i}.txt', S/f'{i}.html') if p.exists()), None)
            if src:
                t = src.read_text(encoding='utf-8')
                note, secs = from_txt(t) if src.suffix == '.txt' else (NOTES.get(i, NOTE), from_html(t))
                qs = [q for c in secs for q in c['items'] if q['k'] == 'q']
                for n, q in enumerate(qs): q['id'] = f'q{n+1}'
                r['n'] = len(qs); out = {'id':i,'note':note,'secs':secs}
                if i in PAGES:
                    out['pp'], ps = PAGES[i]; ps = ps.split(); assert len(ps) == len(secs) - 1, i
                    for c, p in zip(secs[1:], ps): c['p'] = [int(x) for x in p.split('-')]
                (D/f'{i}.json').write_text(json.dumps(out, ensure_ascii=False, separators=(',',':')), encoding='utf-8')
            idx.append(r)
(D/'index.json').write_text('[\n'+',\n'.join(json.dumps(r, ensure_ascii=False, separators=(',',':')) for r in idx)+'\n]', encoding='utf-8')
print(len(idx), [(r['id'], r['n']) for r in idx if 'n' in r])
