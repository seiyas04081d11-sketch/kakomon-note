/**
 * 過去問ノートの中継役（Google Apps Script）
 *  - 合言葉が合った人にだけ、自分のGoogleドライブに置いた問題PDFを渡す
 *  - 質問を Gemini API の無料枠に送り、返事を返す
 * APIキーと合言葉は「スクリプト プロパティ」に入れる。このファイルには書かない。
 */
const SITE = 'https://seiyas04081d11-sketch.github.io/kakomon-note/';
const FOLDER = '過去問ノート_問題PDF';
// 上から順に試す。上限に達したり混んでいたりしたら、次のモデルに替える
const MODELS = ['gemini-helium', 'gemini-4-hydrogen', 'gemini-3.8-flash', 'gemini-3.5-flash-lite'];
const THINK = 'medium';             // 考える深さ: low / medium / high
const PART = 3 * 1024 * 1024;       // PDFを分けて送るときの1回分の大きさ

/** 最初に1回だけ実行する。合言葉とフォルダを作り、取れる問題PDFを集める */
function setup() {
  const p = PropertiesService.getScriptProperties();
  if (!p.getProperty('PASS')) p.setProperty('PASS', Utilities.getUuid().replace(/-/g, '').slice(0, 12).replace(/(.{4})(?=.)/g, '$1-'));
  const f = folder_();
  const lack = [];
  let have = 0;
  list_(true).forEach(function (e) {
    const u = official_(e);
    if (!u) return;
    if (pdf_(u, e.name)) have++; else lack.push(e.name + '（または ' + u.split('/').pop() + '）');
  });
  console.log('合言葉: ' + p.getProperty('PASS'));
  console.log('GEMINI_KEY: ' + (p.getProperty('GEMINI_KEY') ? '入っています' : 'まだ入っていません（スクリプト プロパティに追加してください）'));
  console.log('フォルダ: ' + f.getUrl());
  console.log('問題PDF: ' + have + '本あり' + (lack.length ? '。フォルダに入れてほしいもの（' + lack.length + '本）:\n' + lack.join('\n') : ''));
}

function doGet() { return ContentService.createTextOutput('過去問ノートの中継役は動いています。'); }

function doPost(e) {
  let r;
  try {
    const q = JSON.parse(e.postData.contents);
    if (!pass_(q.pass)) r = { ok: false, code: 'pass' };
    else if (q.action === 'ping') r = { ok: true };
    else if (q.action === 'pdf') r = sendPdf_(String(q.id), Number(q.part) || 0);
    else if (q.action === 'ask') r = ask_(q);
    else r = { ok: false, code: 'action' };
  } catch (err) {
    console.error(err);
    r = { ok: false, code: 'server' };
  }
  return ContentService.createTextOutput(JSON.stringify(r)).setMimeType(ContentService.MimeType.JSON);
}

function pass_(s) {
  const only = function (x) { return String(x || '').toLowerCase().replace(/[^0-9a-z]/g, ''); };
  const ok = only(PropertiesService.getScriptProperties().getProperty('PASS'));
  return ok.length >= 8 && only(s) === ok;
}

/* ---------- 問題PDF ---------- */
function folder_() {
  const p = PropertiesService.getScriptProperties(), id = p.getProperty('FOLDER_ID');
  if (id) { try { const f = DriveApp.getFolderById(id); if (!f.isTrashed()) return f; } catch (err) { console.warn(err); } }
  const f = DriveApp.createFolder(FOLDER);
  p.setProperty('FOLDER_ID', f.getId());
  return f;
}

/** サイトの一覧。どの試験の問題PDFがどこで公開されているかが入っている */
function list_(fresh) {
  const c = CacheService.getScriptCache(), hit = fresh ? null : c.get('list');
  if (hit) return JSON.parse(hit);
  const a = JSON.parse(UrlFetchApp.fetch(SITE + 'data/index.json').getContentText())
    .map(function (e) { return { id: e.id, links: e.links.slice(0, 1), name: [e.un.replace('大学', ''), e.fn, e.y, e.sn].join('_') + '.pdf' }; });
  c.put('list', JSON.stringify(a), 3600);
  return a;
}

function official_(e) {
  const l = e && e.links[0];
  return l && l[0] === '問題PDF' && /^https:.*\.pdf$/.test(l[1]) ? l[1] : '';
}

/** フォルダからPDFを探す（「早稲田_文学部_2026_英語.pdf」の形か、公開元と同じ名前）。なければ公開元から取って保存する */
function pdf_(url, alias) {
  const f = folder_(), name = url.split('/').pop();
  for (const n of [alias, name]) { const it = f.getFilesByName(n); if (it.hasNext()) return it.next().getBlob(); }
  if (/waseda\.jp/.test(url)) return null;   // 自動での取得を断っているサイトなので、手で入れてもらう
  const r = UrlFetchApp.fetch(url, { muteHttpExceptions: true });
  if (r.getResponseCode() !== 200) return null;
  const b = r.getBlob(), h = b.getBytes().slice(0, 4);
  if (String.fromCharCode.apply(null, h) !== '%PDF') return null;
  f.createFile(b.setName(name));
  return b;
}

function sendPdf_(id, part) {
  const e = list_().filter(function (x) { return x.id === id; })[0], url = official_(e);
  const b = url && pdf_(url, e.name);
  if (!b) return { ok: false, code: 'nopdf' };
  const a = b.getBytes();
  return { ok: true, parts: Math.ceil(a.length / PART), data: Utilities.base64Encode(a.slice(part * PART, (part + 1) * PART)) };
}

/* ---------- Gemini ---------- */
function ask_(q) {
  const key = PropertiesService.getScriptProperties().getProperty('GEMINI_KEY');
  if (!key) return { ok: false, code: 'nokey' };
  const input = [{ type: 'text', text: String(q.text) }].concat((q.images || []).slice(0, 16).map(function (d) {
    return { type: 'image', data: d, mime_type: 'image/jpeg' };
  }));
  let code = 'server';
  for (let i = 0; i < MODELS.length; i++) {
    let r;
    try { r = UrlFetchApp.fetch('https://generativelanguage.googleapis.com/v1beta/interactions', {
      method: 'post', contentType: 'application/json', muteHttpExceptions: true,
      headers: { 'x-goog-api-key': key, 'Api-Revision': '2026-05-20' },
      payload: JSON.stringify({
        model: MODELS[i], store: false, system_instruction: String(q.system), input: input,
        generation_config: { thinking_level: THINK, max_output_tokens: 8192 }
      })
    }); } catch (err) { console.warn(MODELS[i] + ' ' + err); continue; }   // 時間切れなど
    const s = r.getResponseCode();
    if (s === 200) {
      const j = JSON.parse(r.getContentText());
      const text = (j.steps || []).filter(function (x) { return x.type === 'model_output'; })
        .map(function (x) { return (x.content || []).filter(function (c) { return c.type === 'text'; }).map(function (c) { return c.text; }).join(''); }).join('');
      if (text) return { ok: true, text: text, truncated: j.status === 'incomplete', model: MODELS[i] };
      code = 'empty';
      continue;
    }
    console.warn(MODELS[i] + ' ' + s + ' ' + r.getContentText().slice(0, 300));
    if (s === 401 || s === 403 || /API[_ ]key/i.test(r.getContentText())) return { ok: false, code: 'badkey' };
    if (s === 429) code = 'quota'; else if (code !== 'quota') code = 'server';
  }
  return { ok: false, code: code };
}
