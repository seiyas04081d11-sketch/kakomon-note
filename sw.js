const CACHE = 'kakomon-v1';
const FILES = ['./', './index.html', './app.js', './manifest.json', './icon-180.png', './icon-192.png', './config.json', './data/index.json'];

self.addEventListener('install', e => {
  // 解説があるものは最初にまとめて保存し、電波がなくても読めるようにする
  e.waitUntil((async () => {
    const c = await caches.open(CACHE);
    await c.addAll(FILES.map(f => new Request(f, { cache: 'reload' })));
    const list = await (await c.match('./data/index.json')).json();
    await Promise.allSettled(list.filter(x => x.n).map(x => c.add(new Request(`./data/${x.id}.json`, { cache: 'reload' }))));
  })());
  self.skipWaiting();
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('kakomon-') && k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});

// ネットワーク優先、つながらないときは保存したものを使う。自分のファイルは毎回サーバーに更新を確認する
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET') return;
  const own = new URL(e.request.url).origin === location.origin;
  const req = own ? new Request(e.request.url, { cache: 'no-cache' }) : e.request;
  e.respondWith(
    fetch(req).then(res => {
      if (res.ok || res.type === 'opaque') { const copy = res.clone(); e.waitUntil(caches.open(CACHE).then(c => c.put(e.request, copy))); }
      return res;
    }).catch(async err => { const hit = await caches.match(e.request, { ignoreSearch: own }); if (hit) return hit; throw err; })
  );
});
