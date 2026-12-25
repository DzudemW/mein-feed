/* Mein Feed – App-Logik
   Gliederung: Grundlagen · Android-Brücke · Zustand · Lernen · Daten und Rangfolge · Bausteine · Ansichten · Navigation · Start */
'use strict';
(() => {
/* ═════════════ Grundlagen ═════════════ */
const PAGES = 'https://dzudemw.github.io/mein-feed/';
const Cap = window.Capacitor;
const NATIVE = !!(Cap && Cap.isNativePlatform && Cap.isNativePlatform());
const BASE = NATIVE || location.protocol === 'file:' ? PAGES : './';
const BUILD = '__BUILD__';
const KEY = 'meinfeed-v3', CACHE = 'meinfeed-cache-v3';
const TOPICS = {
  politik: { n: 'Politik', h: 6, i: 'landmark' }, welt: { n: 'Welt', h: 268, i: 'globe' }, wirtschaft: { n: 'Wirtschaft', h: 208, i: 'chart' },
  tech: { n: 'Technik & KI', h: 176, i: 'cpu' }, wissen: { n: 'Wissen', h: 38, i: 'flask' }, sport: { n: 'Sport', h: 140, i: 'trophy' },
  kultur: { n: 'Kultur', h: 320, i: 'palette' }, panorama: { n: 'Panorama', h: 236, i: 'sparkle' },
  region: { n: 'Bergstraße & Hessen', h: 22, i: 'pin' }, amateur: { n: 'Amateurfußball', h: 150, i: 'ball' } };
const TOPIC_ORDER = Object.keys(TOPICS);
const topicOf = t => TOPICS[t] || { n: t || 'Sonstiges', h: 220, i: 'sparkle' };
const STOP = new Set(('aber alle allem allen aller alles also auch auf aus bei beim bin bis dabei damit dann darf darum dass dem den denen der des dessen die dies diese diesem diesen dieser dieses doch dort durch ein eine einem einen einer eines etwa euch für gegen gibt habe haben hatte hier hinter ihre jetzt kann kein keine können mehr muss nach nicht noch nun nur oder ohne schon sehr sein seine sich sind soll sollen über und uns unser unter vom von vor waren weil welche wenn werden wieder will wird zum zur zwei drei vier neue neuer neues neuen erste ersten jahr jahre jahren heute gestern morgen woche wochen sagt sagte laut wegen trotz sowie bereits immer einmal viele mehrere with from that this have will what about after over into than they their your were been more most').split(' '));
const toks = t => { const o = new Set(); for (const w of (t || '').toLowerCase().match(/[a-zäöüß0-9]+/g) || []) { if (w.length < 4 || STOP.has(w) || /^\d+$/.test(w)) continue; o.add(w.slice(0, 7)); } return o; };
const today = () => new Date().toLocaleDateString('sv-SE');
const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const hue = s => { let x = 0; for (const c of s || '') x = (x * 31 + c.charCodeAt(0)) >>> 0; return x % 360; };
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));

/* ═════════════ Android-Brücke (Capacitor) ═════════════ */
const PL = {};
function plug(name) { if (!NATIVE || !Cap.registerPlugin) return null; try { return PL[name] || (PL[name] = Cap.registerPlugin(name)); } catch (e) { return null; } }
async function nat(name, method, arg) { try { const p = plug(name); if (!p) return null; return await p[method](arg); } catch (e) { return null; } }
const haptic = (s = 'LIGHT') => { if (NATIVE) nat('Haptics', 'impact', { style: s }); else if (navigator.vibrate) navigator.vibrate(s === 'LIGHT' ? 8 : 14); };

/* ═════════════ Zustand (bleibt auf diesem Gerät) ═════════════ */
const fresh = () => ({ v: 3, onboarded: false, t: {}, s: {}, k: {}, src: {}, rated: {}, saved: [], read: {}, seen: {}, follow: [], track: [], teams: [], gloss: [], days: {},
  lastVisit: 0, lastDecay: '', league: '', pending: null, ui: { theme: 'auto', accent: 'indigo', bg: 'std', img: true, fs: 1, pause: 20, notify: false, notifyAt: '07:00' } });
function load() {
  try {
    const raw = localStorage.getItem(KEY);
    if (raw) { const o = JSON.parse(raw), n = fresh(); return Object.assign(n, o, { ui: Object.assign(n.ui, o.ui || {}) }); }
    const old = localStorage.getItem('meinfeed-v2');            // Übernahme aus der Vorversion
    if (old) { const o = JSON.parse(old), n = fresh();
      for (const k of ['t', 's', 'k', 'rated', 'saved', 'read', 'follow', 'teams', 'gloss', 'days', 'league']) if (o[k]) n[k] = o[k];
      n.hiddenNames = o.hiddenSrc || []; n.onboarded = true; n.ui.theme = (o.ui || {}).theme || 'auto'; return n; }
  } catch (e) {}
  return fresh();
}
let S = load(), saveT = 0;
const save = () => { clearTimeout(saveT); saveT = setTimeout(saveNow, 250); };
const saveNow = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} };

/* ═════════════ Lernen ═════════════
   Themen und Zeitungen sind Beta-Verteilungen (Thompson-Sampling). Dazu kommen Stichwort-Gewichte.
   Signale: Daumen, Merken, Lesezeit nach dem Öffnen, Begriffe nachschlagen und übersprungene Meldungen. */
const arm = (o, k) => o[k] || (o[k] = { a: 1, b: 1 });
const mean = x => x.a / (x.a + x.b);
const signals = x => Math.max(0, Math.round(x.a + x.b - 2));
function randn() { let u = 0, v = 0; while (!u) u = Math.random(); while (!v) v = Math.random(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v); }
function gamma(k) { if (k < 1) return gamma(k + 1) * Math.pow(Math.random(), 1 / k); const d = k - 1 / 3, c = 1 / Math.sqrt(9 * d);
  for (;;) { let x, v; do { x = randn(); v = 1 + c * x; } while (v <= 0); v = v * v * v; const u = Math.random();
    if (u < 1 - .0331 * x ** 4) return d * v; if (Math.log(u) < .5 * x * x + d * (1 - v + Math.log(v))) return d * v; } }
const betaS = (a, b) => { const x = gamma(a), y = gamma(b); return x / (x + y); };
let SAM = { t: {}, s: {} };
const sample = (kind, key) => { const m = SAM[kind]; if (!(key in m)) { const A = arm(S[kind], key); m[key] = betaS(A.a, A.b); } return m[key]; };
const FB = {
  up: { t: [1, 0], s: [.5, 0], k: 1.5 }, down: { t: [0, 1], s: [0, .6], k: -1.5 }, click: { t: [.15, 0], s: [.1, 0], k: .3 },
  bounce: { t: [0, .25], s: [0, .15], k: -.4 }, read: { t: [.35, 0], s: [.2, 0], k: .6 }, deep: { t: [.7, 0], s: [.35, 0], k: 1.1 },
  save: { t: [.5, 0], s: [.25, 0], k: 1 }, look: { t: [.2, 0], s: [0, 0], k: .4 }, skip: { t: [0, .04], s: [0, .02], k: -.06 } };
function feedback(it, kind, sign = 1) {
  const w = FB[kind]; if (!w || !it) return;
  const T = arm(S.t, it.topic), R = arm(S.s, it.source);
  T.a = Math.max(.2, T.a + sign * w.t[0]); T.b = Math.max(.2, T.b + sign * w.t[1]);
  R.a = Math.max(.2, R.a + sign * w.s[0]); R.b = Math.max(.2, R.b + sign * w.s[1]);
  for (const k of it._tok || toks(it.title)) { const v = (S.k[k] || 0) + sign * w.k; if (Math.abs(v) < .05) delete S.k[k]; else S.k[k] = clamp(v, -6, 6); }
  save();
}
function decay() {
  const d = today(); if (S.lastDecay === d) return;
  const days = S.lastDecay ? Math.min(30, Math.round((Date.parse(d) - Date.parse(S.lastDecay)) / 864e5)) : 0; S.lastDecay = d;
  if (days > 0) { const f = .98 ** days, g = .97 ** days;
    for (const o of [S.t, S.s]) for (const x of Object.values(o)) { x.a = 1 + (x.a - 1) * f; x.b = 1 + (x.b - 1) * f; }
    for (const k in S.k) { S.k[k] *= g; if (Math.abs(S.k[k]) < .05) delete S.k[k]; } }
  const ks = Object.keys(S.k); if (ks.length > 1500) { ks.sort((a, b) => Math.abs(S.k[a]) - Math.abs(S.k[b])); for (const k of ks.slice(0, ks.length - 1500)) delete S.k[k]; }
  const cut = Date.now() - 10 * 864e5; for (const o of [S.read, S.seen]) for (const id in o) if (o[id] < cut) delete o[id];
  const rk = Object.keys(S.rated); for (const id of rk.slice(0, Math.max(0, rk.length - 800))) delete S.rated[id];
  const dk = Object.keys(S.days).sort(); while (dk.length > 60) delete S.days[dk.shift()];
  save();
}
function stat(k, topic) { const d = S.days[today()] || (S.days[today()] = { open: 0, deep: 0, look: 0, sec: 0, topics: {} }); d[k] = (d[k] || 0) + 1; if (topic) d.topics[topic] = (d.topics[topic] || 0) + 1; save(); }

/* Lesezeit: Wer nach dem Öffnen schnell zurück ist, fand es eher nicht gut. Wer lange liest, schon. */
function openedAt(it) { trackSeen(it); S.pending = { id: it.id, at: Date.now() }; feedback(it, 'click'); if (!S.read[it.id]) { S.read[it.id] = Date.now(); stat('open', it.topic); } saveNow(); }
/* Geschichten verfolgen: neue Berichte zu einer verfolgten Geschichte erscheinen oben auf der Startseite */
const TRACK_DAYS = 14, TRACK_MAX = 20;
const trackOf = c => S.track.find(t => t.id === c.id || (c.items || []).some(i => t.seen.includes(i.id)));
function trackMatch(t, it) { const a = it._tok || toks(it.title); let n = 0; for (const w of t.toks) if (a.has(w)) n++; return n >= 3 || (n > 0 && n / (t.toks.length + a.size - n) >= .3); }
function pruneTrack() { const lim = Date.now() - TRACK_DAYS * 864e5; S.track = (S.track || []).filter(t => t.at > lim).slice(0, TRACK_MAX); }
function toggleTrack(c) {
  const t = trackOf(c); haptic();
  if (t) { S.track = S.track.filter(x => x !== t); toast('Du verfolgst diese Geschichte nicht mehr'); }
  else { const lead = c.lead || c.items[0], w = [...(lead._tok || toks(lead.title))].sort((a, b) => b.length - a.length).slice(0, 8);
    S.track.unshift({ id: c.id, title: lead.title, toks: w, at: Date.now(), seen: (c.items || [lead]).map(i => i.id) }); S.track = S.track.slice(0, TRACK_MAX); toast('Du verfolgst diese Geschichte', 'Rückgängig', () => toggleTrack(c)); }
  save(); render();
}
function trackNews(n = 3) {
  const out = [], used = new Set();
  for (const t of S.track || []) for (const it of ITEMS) { if (used.has(it.id) || t.seen.includes(it.id) || it.ts <= t.at || S.read[it.id] || S.rated[it.id] === 'down') continue; if (trackMatch(t, it)) { used.add(it.id); out.push({ t, it }); } }
  return out.sort((a, b) => b.it.ts - a.it.ts).slice(0, n);
}
function trackSeen(it) { for (const t of S.track || []) if (!t.seen.includes(it.id) && trackMatch(t, it)) t.seen.push(it.id); }
function returned() {
  const p = S.pending; if (!p) return; S.pending = null;
  const it = BYID.get(p.id) || null, sec = (Date.now() - p.at) / 1000;
  if (!it || sec > 3600) { save(); return; }
  const kind = sec < 12 ? 'bounce' : sec < 75 ? 'read' : 'deep';
  feedback(it, kind); const d = S.days[today()]; if (d) d.sec = (d.sec || 0) + Math.min(sec, 900);
  if (kind === 'deep' || (it.depth && kind === 'read')) stat('deep');
  save();
}
/* Übersprungen: Karten, die lange sichtbar waren, aber nicht geöffnet wurden, zählen leicht negativ. */
const SEEN_NOW = new Map(); let OBS = null;
function observe(el, it) {
  if (!('IntersectionObserver' in window)) return;
  if (!OBS) OBS = new IntersectionObserver(es => { for (const e of es) { const id = e.target.dataset.id; if (!id) continue;
    const r = SEEN_NOW.get(id) || { t: 0, since: 0 };
    if (e.isIntersecting && e.intersectionRatio >= .6) r.since = performance.now(); else if (r.since) { r.t += performance.now() - r.since; r.since = 0; }
    SEEN_NOW.set(id, r); } }, { threshold: [0, .6] });
  el.dataset.id = it.id; OBS.observe(el);
}
function flushSkips() {
  let n = 0;
  for (const [id, r] of SEEN_NOW) { const t = r.t + (r.since ? performance.now() - r.since : 0); const it = BYID.get(id);
    if (!it || t < 1200) continue; if (!S.read[id] && !S.rated[id] && n < 30) { feedback(it, 'skip'); n++; } S.seen[id] = S.seen[id] || Date.now(); }
  SEEN_NOW.clear(); save();
}

/* Folgen: eigene Stichwörter und Vereine */
const teamWords = name => name.toLowerCase().split(/[\s/]+/).map(w => w.replace(/[.\-]+$/, '').replace(/^-+/, '')).filter(w => w.length >= 4 && !['tvgg', 'alem', 'eintr', 'spvgg'].includes(w));
function followMatchers() { const out = [], b = '(?:^|[^a-zäöüß0-9])';
  for (const f of S.follow) { const w = f.toLowerCase().trim(); if (w) out.push({ label: f, rx: [new RegExp(b + esc(w))] }); }
  for (const t of S.teams) { const ws = teamWords(t); if (ws.length) out.push({ label: t, team: true, rx: ws.map(w => new RegExp(b + esc(w))) }); }
  return out; }

/* ═════════════ Daten und Rangfolge ═════════════ */
let D = null, ALL = [], ITEMS = [], VIDS = [], BYID = new Map(), CAT = new Map(), RANK = null, loadErr = false, loadedAt = 0, bootAt = Date.now();
let INSTALL = null;   // Chrome/Edge: Installationsangebot für die Web-App
const STANDALONE = matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
const IOS = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
let VIEW = 'foryou', HEAD_TOPIC = 'all', VTOPIC = 'all', LEAGUE = '', MORE = 0, QUERY = '', SHOW_TABLE = false, PREV_VISIT = S.lastVisit || 0, NEWCOUNT = 0;
const JUSTDOWN = new Set();
const srcOn = sid => { if (sid in S.src) return !!S.src[sid]; const c = CAT.get(sid); return c ? c.on !== false : true; };
const label = it => it.source + (it.sec ? ' · ' + it.sec : '');
function prepare(data) {
  D = data; CAT = new Map((data.sources || []).map(s => [s.id, s]));
  if (S.hiddenNames && S.hiddenNames.length) { for (const s of data.sources || []) if (S.hiddenNames.includes(s.name)) S.src[s.id] = false; delete S.hiddenNames; save(); }
  ALL = (data.items || []).filter(i => i && i.id && i.title && i.url);
  for (const it of ALL) { it._tok = toks(it.title); it._text = (' ' + it.title + ' ' + (it.summary || '')).toLowerCase(); it.ts = it.ts || Date.now(); if (!it.sid) it.sid = it.source; }
  BYID = new Map(ALL.map(i => [i.id, i])); pruneTrack(); filterItems();
  const lg = (D.leagues || []).map(l => l.id); if (!lg.includes(LEAGUE)) LEAGUE = lg.includes(S.league) ? S.league : (lg[0] || '');
}
function filterItems() { ITEMS = ALL.filter(i => i.kind !== 'video' && srcOn(i.sid)); VIDS = ALL.filter(i => i.kind === 'video' && i.vid && srcOn(i.sid)); RANK = null; SAM = { t: {}, s: {} }; MORE = 0; JUSTDOWN.clear();
  NEWCOUNT = PREV_VISIT ? ITEMS.filter(i => i.ts > PREV_VISIT && i.kind !== 'local' && !S.read[i.id]).length : 0; }
function scoreItem(it, now) {
  const t = sample('t', it.topic), s = sample('s', it.source);
  let k = 0, best = null; for (const tok of it._tok) { const v = S.k[tok]; if (v) { k += v; if (v > 1 && (!best || v > S.k[best])) best = tok; } }
  const ageH = Math.max(0, (now - it.ts) / 36e5);
  const rec = Math.exp(-ageH / (it.depth ? 96 : (it.kind === 'local' || it.topic === 'amateur') ? 60 : 16));
  const aff = Math.tanh(k / 5);
  let sc = .40 * t + .15 * s + .25 * aff + .35 * rec + (it.depth ? .05 : 0) + (it.img ? .03 : 0);
  if (it._follow) sc += .5;
  if (S.read[it.id]) sc *= .45; else if (S.seen[it.id]) sc *= .82;
  it._why = { t, s, aff, rec, best, mt: mean(arm(S.t, it.topic)), ms: mean(arm(S.s, it.source)), nt: signals(arm(S.t, it.topic)) };
  return sc;
}
function rank() {
  if (RANK) return RANK; const now = Date.now(), fm = followMatchers();
  for (const it of ITEMS) { const f = fm.find(m => m.rx.every(r => r.test(it._text))); it._follow = f ? f.label : ''; it._score = scoreItem(it, now); }
  const groups = new Map(); for (const it of ITEMS) { const c = it.cluster || it.id; if (!groups.has(c)) groups.set(c, []); groups.get(c).push(it); }
  const cl = [];
  for (const [id, arr] of groups) {
    const down = arr.some(i => S.rated[i.id] === 'down'); if (down && !JUSTDOWN.has(id)) continue;
    arr.sort((a, b) => b._score - a._score);
    const top = arr[0]._score;
    const lead = arr.find(i => i.img && i.summary && i._score >= top - .12) || arr.find(i => i.img && i._score >= top - .12) || arr[0];
    const n = new Set(arr.map(i => i.source)).size, ts = Math.max(...arr.map(i => i.ts)), ageH = (now - ts) / 36e5;
    cl.push({ id, items: arr, lead, n, ts, down, depth: arr.find(i => i.depth), score: top + .1 * Math.log2(1 + n),
      imp: (1 + Math.log2(n)) * Math.exp(-ageH / 10) + (lead.img ? .05 : 0) });
  }
  RANK = { byScore: [...cl].sort((a, b) => b.score - a.score), byImp: [...cl].sort((a, b) => b.imp - a.imp) }; return RANK;
}
function take(list, n, used, o = {}) { const out = [], tc = {}, sc = {};
  for (const c of list) { if (out.length >= n) break; if (used.has(c.id)) continue; const t = c.lead.topic, s = c.lead.source;
    if (o.maxTopic && (tc[t] || 0) >= o.maxTopic) continue; if (o.maxSrc && (sc[s] || 0) >= o.maxSrc) continue;
    tc[t] = (tc[t] || 0) + 1; sc[s] = (sc[s] || 0) + 1; used.add(c.id); out.push(c); }
  return out; }
function reasons(c) {
  const it = c.lead, w = it._why || {}, out = [];
  if (it._follow) out.push(`Du folgst „${it._follow}“.`);
  if (w.nt >= 3 && w.mt > .6) out.push(`Du liest oft „${topicOf(it.topic).n}“.`);
  if (w.ms > .6 && signals(arm(S.s, it.source)) >= 2) out.push(`${it.source} gefällt dir meistens.`);
  if (w.best) out.push(`Passt zu Stichwörtern, die dich interessieren (z. B. „${w.best}…“).`);
  if (c.n >= 3) out.push(`${c.n} Zeitungen berichten darüber, das Thema ist wichtig.`);
  if (w.rec > .8) out.push('Gerade erst erschienen.');
  if (it.depth) out.push('Hintergrundstück, das erklärt statt nur meldet.');
  if (it.kind === 'local' && !it._follow) out.push(it.league ? 'Fußball aus deiner Region.' : 'Neues aus deiner Region.');
  if (w.nt < 3 || (w.t - w.mt) > .2) out.push('Der Feed probiert aus, ob dich das auch interessiert.');
  if (!out.length) out.push('Allgemein relevante Meldung aus deinen Quellen.');
  return out;
}

/* ═════════════ Bausteine ═════════════ */
function h(tag, props, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) { if (v == null || v === false) continue;
    if (k === 'class') e.className = v; else if (k === 'style') e.style.cssText = v; else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'html') e.innerHTML = v; else e.setAttribute(k, v === true ? '' : v); }
  for (const c of kids.flat(Infinity)) if (c != null && c !== false) e.append(c.nodeType ? c : document.createTextNode(String(c)));
  return e;
}
const I = {
  up: '<path d="M7 10v11M15 5.9 14 10h5.8a2 2 0 0 1 2 2.4l-1.4 7A2 2 0 0 1 18.5 21H7V10l4-8a3 3 0 0 1 4 3.9Z"/>',
  down: '<path d="M17 14V3M9 18.1 10 14H4.2a2 2 0 0 1-2-2.4l1.4-7A2 2 0 0 1 5.5 3H17v11l-4 8a3 3 0 0 1-4-3.9Z"/>',
  save: '<path d="M19 21l-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/>',
  share: '<path d="M4 12v7a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7M16 6l-4-4-4 4M12 2v13"/>',
  play: '<path d="M8 5.5v13l11-6.5z"/>',
  more: '<circle cx="12" cy="5" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="12" cy="19" r="1.4"/>',
  book: '<path d="M2 4h6a4 4 0 0 1 4 4v13a3 3 0 0 0-3-3H2zM22 4h-6a4 4 0 0 0-4 4v13a3 3 0 0 1 3-3h7z"/>',
  home: '<path d="m3 10 9-7 9 7v10a2 2 0 0 1-2 2h-4v-7H9v7H5a2 2 0 0 1-2-2z"/>',
  paper: '<path d="M4 4h13v15a2 2 0 0 0 2 2H6a2 2 0 0 1-2-2zM17 8h3v11a2 2 0 0 1-2 2M8 8h5M8 12h5M8 16h3"/>',
  pin: '<path d="M12 22s7-6.2 7-12a7 7 0 0 0-14 0c0 5.8 7 12 7 12z"/><circle cx="12" cy="10" r="2.6"/>',
  bulb: '<path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7c.6.5 1 1.3 1 2.1V17h6v-.2c0-.8.4-1.6 1-2.1A7 7 0 0 0 12 2z"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/>', user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  refresh: '<path d="M21 12a9 9 0 1 1-2.6-6.4M21 3v6h-6"/>', check: '<path d="m5 12 5 5 9-10"/>', plus: '<path d="M12 5v14M5 12h14"/>', minus: '<path d="M5 12h14"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>', eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  ban: '<circle cx="12" cy="12" r="9"/><path d="m5.6 5.6 12.8 12.8"/>', ext: '<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  back: '<path d="M15 5l-7 7 7 7"/>', chev: '<path d="m9 5 7 7-7 7"/>', layers: '<path d="m12 2 10 5-10 5L2 7z"/><path d="m2 17 10 5 10-5M2 12l10 5 10-5"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>', bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.9 1.9 0 0 0 3.4 0"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>', sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  type: '<path d="M4 7V4h16v3M9 20h6M12 4v16"/>', img: '<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="9" cy="9" r="2"/><path d="m21 15-5-5L5 21"/>',
  download: '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>', upload: '<path d="M12 21V9M7 14l5-5 5 5M5 3h14"/>', trash: '<path d="M3 6h18M8 6V4h8v2M6 6l1 15h10l1-15"/>',
  heart: '<path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8l1 1.1L12 21l7.8-7.5 1-1.1a5.5 5.5 0 0 0 0-7.8z"/>',
  spark: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/>', tag: '<path d="M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8z"/><circle cx="7.5" cy="7.5" r="1.5"/>',
  landmark: '<path d="M3 22h18M6 18v-7M10 18v-7M14 18v-7M18 18v-7M12 2l9 5H3z"/>', globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
  chart: '<path d="M3 3v18h18M7 15l4-4 3 3 5-6"/>', cpu: '<rect x="5" y="5" width="14" height="14" rx="2"/><path d="M9 9h6v6H9zM9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/>',
  flask: '<path d="M9 3h6M10 3v6L4.5 18.5A2 2 0 0 0 6.2 21h11.6a2 2 0 0 0 1.7-2.5L14 9V3"/><path d="M7 15h10"/>',
  trophy: '<path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0zM17 5h3v2a3 3 0 0 1-3 3M7 5H4v2a3 3 0 0 0 3 3"/>',
  palette: '<circle cx="13.5" cy="6.5" r="1"/><circle cx="17.5" cy="10.5" r="1"/><circle cx="8.5" cy="7.5" r="1"/><circle cx="6.5" cy="12.5" r="1"/><path d="M12 2a10 10 0 0 0 0 20c1 0 1.8-.8 1.8-1.8 0-.5-.2-.9-.5-1.2a1.8 1.8 0 0 1 1.3-3H17a5 5 0 0 0 5-5c0-4.9-4.5-9-10-9z"/>',
  sparkle: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6"/>',
  ball: '<circle cx="12" cy="12" r="9"/><path d="m12 7 4 3-1.5 4.5h-5L8 10zM12 7V3M16 10l4-1M14.5 14.5 17 18M9.5 14.5 7 18M8 10 4 9"/>',
  logo: '<path d="M5 6h14M5 12h9M5 18h6"/><circle cx="18" cy="16" r="3"/>' };
const ic = (n, cls = 'i') => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', cls); s.setAttribute('aria-hidden', 'true'); s.innerHTML = I[n] || ''; return s; };
function img(src, cls, fallback) { if (!src || !S.ui.img) return null;
  const e = h('img', { class: cls, src, alt: '', loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer' });
  e.addEventListener('error', () => { if (fallback) { e.replaceWith(fallback()); return; } const row = e.closest('.row'); e.remove(); if (row) row.style.gridTemplateColumns = '1fr'; }); return e; }
function sbadge(name) { const w = (name || '?').replace(/^(die|der|das|the)\s+/i, '').split(/[\s\-.]+/).filter(Boolean);
  const t = (w.length > 1 ? w[0][0] + w[1][0] : (w[0] || '?').slice(0, 2)).toUpperCase(); return h('span', { class: 'sb', style: `--bh:${hue(name)}`, 'aria-hidden': 'true' }, t); }
/* Platzhalter für Lokalfußball ohne Bild: Spielfeld mit Liga-Namen */
function pitch(it) { const d = h('div', { class: 'thumb pitch', 'aria-hidden': 'true' }); d.innerHTML = '<svg viewBox="0 0 96 96"><g fill="none" stroke="currentColor" stroke-opacity=".55" stroke-width="2"><rect x="12" y="18" width="72" height="60" rx="2"/><path d="M48 18v60"/><circle cx="48" cy="48" r="11"/><rect x="12" y="35" width="11" height="26"/><rect x="73" y="35" width="11" height="26"/></g><circle cx="48" cy="48" r="2.5" fill="currentColor"/></svg>';
  const lg = it && it.league && D && (D.leagues || []).find(l => l.id === it.league); if (lg) { d.classList.add('lab'); d.append(h('span', { class: 'pl' }, lg.short || lg.name)); } return d; }
function ago(ts) { const m = (Date.now() - ts) / 6e4; if (m < 1) return 'gerade eben'; if (m < 60) return `vor ${Math.round(m)} Min.`; const hh = m / 60; if (hh < 24) return `vor ${Math.round(hh)} Std.`;
  const d = new Date(ts), y = new Date(); y.setDate(y.getDate() - 1); if (d.toDateString() === y.toDateString()) return 'gestern';
  return d.toLocaleDateString('de-DE', { day: 'numeric', month: 'short' }); }
let toastT = 0;
function toast(msg, act, fn) { const L = document.getElementById('layer'); L.querySelectorAll('.toast').forEach(x => x.remove());
  const t = h('div', { class: 'toast', role: 'status' }, h('span', {}, msg), act ? h('button', { onclick: () => { t.remove(); fn(); } }, act) : null);
  L.append(t); clearTimeout(toastT); toastT = setTimeout(() => t.remove(), act ? 5000 : 2400); }
function sw(on, labelTxt, fn) { return h('button', { class: 'sw', role: 'switch', 'aria-checked': on ? 'true' : 'false', 'aria-label': labelTxt, onclick: e => { e.stopPropagation(); fn(!on); } }); }

/* Artikel öffnen: in der App als eingebettetes Chrome-Fenster, im Browser als neuer Tab */
async function openArticle(it) {
  openedAt(it);
  if (NATIVE && plug('Browser')) { const ok = await nat('Browser', 'open', { url: it.url, toolbarColor: document.documentElement.hasAttribute('data-dark') ? '#15171d' : '#ffffff' }); if (ok !== null) return; }
  window.open(it.url, '_blank', 'noopener');
}
function openUrl(url) { if (NATIVE && plug('Browser')) { nat('Browser', 'open', { url }); return; } window.open(url, '_blank', 'noopener'); }
const artLink = (it, cls, kids) => h('a', { class: cls, href: it.url, target: '_blank', rel: 'noopener', onclick: e => { e.preventDefault(); openArticle(it); } }, kids);

/* Aktionen an einer Meldung */
function rate(it, r, cid) { const prev = S.rated[it.id]; if (prev) feedback(it, prev, -1);
  if (prev === r) { delete S.rated[it.id]; JUSTDOWN.delete(cid); } else { S.rated[it.id] = r; feedback(it, r); if (r === 'down') JUSTDOWN.add(cid); else JUSTDOWN.delete(cid); }
  haptic(); RANK = null; save(); render(); }
function toggleSave(it) { const i = S.saved.findIndex(x => x.id === it.id); haptic();
  if (i >= 0) { S.saved.splice(i, 1); feedback(it, 'save', -1); toast('Aus „Gemerkt“ entfernt'); }
  else { S.saved.unshift({ id: it.id, title: it.title, url: it.url, source: it.source, sec: it.sec || '', img: it.img || '', ts: it.ts, topic: it.topic, summary: it.summary || '', at: Date.now() }); S.saved = S.saved.slice(0, 300); feedback(it, 'save'); toast('Gemerkt'); }
  save(); render(); }
async function share(it) { if (NATIVE && plug('Share')) { await nat('Share', 'share', { title: it.title, url: it.url, dialogTitle: 'Meldung teilen' }); return; }
  try { if (navigator.share) { await navigator.share({ title: it.title, url: it.url }); return; } await navigator.clipboard.writeText(it.url); toast('Link kopiert'); } catch (e) {} }
function topicNudge(t, dir) { const A = arm(S.t, t); if (dir > 0) A.a += 2; else A.b += 2; SAM.t = {}; RANK = null; save(); haptic(); toast(dir > 0 ? `Mehr zu „${topicOf(t).n}“` : `Weniger zu „${topicOf(t).n}“`); render(); }
function setSource(sid, on) { S.src[sid] = on; filterItems(); save(); render(); }

/* Geschichte (Karte) */
function story(c, variant = 'list') {
  const it = c.lead || c, others = (c.items || []).filter(x => x !== it), cid = c.id || it.cluster || it.id;
  if (S.rated[it.id] === 'down' || (c.down && JUSTDOWN.has(cid)))
    return h('div', { class: 'gone' }, 'Weniger Meldungen wie diese.', h('button', { class: 'lnk', onclick: () => { const d = (c.items || [it]).find(x => S.rated[x.id] === 'down') || it; rate(d, 'down', cid); } }, 'Rückgängig'));
  const T = topicOf(it.topic), r = S.rated[it.id], saved = S.saved.some(x => x.id === it.id), isNew = PREV_VISIT && it.ts > PREV_VISIT && !S.read[it.id];
  const src = h('div', { class: 'src' }, sbadge(it.source), h('span', { class: 'nm' }, label(it)), h('span', { class: 'dotsep' }), h('time', {}, ago(it.ts)), isNew ? h('span', { class: 'new' }, 'Neu') : null);
  const tags = h('div', { class: 'tags' },
    it._follow ? h('span', { class: 'tag fol' }, it._follow) : it.depth ? h('span', { class: 'tag deep' }, 'Hintergrund') : h('span', { class: 'tag tp', style: `--h:${T.h}` }, T.n),
    it.lang === 'en' ? h('span', { class: 'tag' }, 'EN') : null);
  const ab = (n, on, lab, fn) => { const b = h('button', { class: 'ab' + (on ? ' on' : ''), 'aria-label': lab, title: lab, 'aria-pressed': on ? 'true' : 'false', onclick: fn }); b.append(ic(n)); return b; };
  const foot = h('div', { class: 'foot' }, tags,
    ab('up', r === 'up', 'Mehr davon', () => rate(it, 'up', cid)), ab('down', r === 'down', 'Weniger davon', () => rate(it, 'down', cid)),
    ab('book', false, 'Hintergrund nachschlagen', () => contextSheet(c)), ab('save', saved, saved ? 'Gemerkt' : 'Merken', () => toggleSave(it)),
    ab('more', false, 'Weitere Optionen', () => moreSheet(c)));
  const title = artLink(it, 'hl', it.title), sum = it.summary && variant !== 'compact' ? h('p', { class: 'sum' }, it.summary) : null;
  let body;
  if (variant === 'hero') { const im = img(it.img, 'himg'); body = [im ? artLink(it, '', im) : null, h('div', { class: 'body' }, src, title, sum, foot)]; }
  else { const fb = it.topic === 'amateur' ? () => pitch(it) : null, im = img(it.img, 'thumb', fb) || (fb && S.ui.img ? fb() : null);
    body = [h('div', { class: 'body' }, h('div', { class: 'row', style: im ? '' : 'grid-template-columns:1fr' }, h('div', {}, src, title), im ? artLink(it, '', im) : null), sum, foot)]; }
  const cov = others.length ? h('button', { class: 'cov', onclick: () => coverageSheet(c) },
    h('span', { class: 'stack' }, [...new Set(others.map(o => o.source))].slice(0, 4).map(sbadge)),
    `${others.length === 1 ? 'Ein weiterer Bericht' : others.length + ' weitere Berichte'}`, ic('chev')) : null;
  const el = h('article', { class: 'story' + (variant === 'hero' ? ' hero' : '') + (S.read[it.id] ? ' read' : '') }, body, cov);
  observe(el, it); return el;
}
const sec = (title, sub, more) => h('div', { class: 'sec' }, h('h2', {}, title, sub ? h('small', {}, sub) : null), more || null);

/* Kurzvideos: offizielle, seriöse YouTube-Kanäle. Nichts wird geladen, bevor man ein Video antippt. */
function videoPick(n, perSrc, topic) {
  const now = Date.now(), cnt = {}, pool = VIDS.filter(v => S.rated[v.id] !== 'down' && (!topic || topic === 'all' || v.topic === topic));
  for (const v of pool) v._vs = scoreItem(v, now) + (now - v.ts < 48 * 36e5 ? .12 : 0) + (v.short ? .04 : 0) - (S.read[v.id] ? 1 : 0);
  const out = []; for (const v of pool.sort((a, b) => b._vs - a._vs)) { if (out.length >= n) break; if (perSrc && (cnt[v.sid] || 0) >= perSrc) continue; cnt[v.sid] = (cnt[v.sid] || 0) + 1; out.push(v); }
  return out;
}
function videoCard(it) {
  const im = img(it.img, 'vimg');
  return h('button', { class: 'vcard' + (S.read[it.id] ? ' read' : ''), 'aria-label': 'Video ansehen: ' + it.title, onclick: () => videoSheet(it) },
    h('span', { class: 'vthumb' }, im, h('span', { class: 'play' }, ic('play'))),
    h('span', { class: 'vmeta' }, h('span', { class: 'vsrc' }, it.source, h('span', { class: 'dotsep' }), ago(it.ts), it.short ? h('span', { class: 'tag' }, 'Kurz') : null), h('b', {}, it.title)));
}
function videoRow(it) {
  const im = img(it.img, 'vimg');
  return h('button', { class: 'vrow' + (S.read[it.id] ? ' read' : ''), 'aria-label': 'Video ansehen: ' + it.title, onclick: () => videoSheet(it) },
    h('span', { class: 'vthumb' }, im, h('span', { class: 'play' }, ic('play'))),
    h('span', { class: 'vmeta' }, h('span', { class: 'vsrc' }, it.source, h('span', { class: 'dotsep' }), ago(it.ts), it.short ? h('span', { class: 'tag' }, 'Kurz') : null), h('b', {}, it.title)));
}
function watched(it) { feedback(it, 'click'); if (!S.read[it.id]) { S.read[it.id] = Date.now(); stat('open', it.topic); } saveNow(); }
function videoSheet(it) {
  watched(it);
  const frame = h('iframe', { class: 'vframe' + (it.short ? ' short' : ''), title: it.title, referrerpolicy: 'strict-origin-when-cross-origin', allowfullscreen: true,
    allow: 'autoplay; encrypted-media; picture-in-picture; fullscreen', src: 'https://www.youtube-nocookie.com/embed/' + encodeURIComponent(it.vid) + '?autoplay=1&playsinline=1&rel=0' });
  const bar = h('div', { class: 'vacts' });
  const draw = () => { const r = S.rated[it.id], saved = S.saved.some(x => x.id === it.id);
    const ab = (n, on, lab, fn) => { const b = h('button', { class: 'ab' + (on ? ' on' : ''), 'aria-label': lab, title: lab, 'aria-pressed': on ? 'true' : 'false', onclick: fn }); b.append(ic(n)); return b; };
    bar.replaceChildren(ab('up', r === 'up', 'Mehr davon', () => { rate(it, 'up', it.id); draw(); }), ab('down', r === 'down', 'Weniger davon', () => { rate(it, 'down', it.id); draw(); }),
      ab('save', saved, saved ? 'Gemerkt' : 'Merken', () => { toggleSave(it); draw(); }), h('span', { style: 'flex:1' }),
      h('button', { class: 'btn', onclick: () => openUrl(it.url) }, ic('ext'), 'Bei YouTube öffnen')); };
  draw();
  sheet(it.title, label(it) + ' · ' + ago(it.ts), h('div', { class: 'vwrap' }, frame), it.summary ? h('p', { class: 'sum', style: 'margin:0 0 12px' }, it.summary) : null, bar);
}

/* Wissenskarte */
function knowCard(k, big) {
  if (!k) return null;
  const look = () => stat('look');
  const kick = h('div', { class: 'kick' }, ic(k.type === 'heute' ? 'clock' : k.type === 'bild' ? 'img' : k.type === 'wusstest' ? 'spark' : 'bulb'), k.kicker);
  if (k.type === 'gefragt') return h('section', { class: 'know' + (big ? ' big' : '') }, h('div', { class: 'kb' }, kick, h('h3', {}, k.title),
    h('ol', {}, (k.list || []).slice(0, 5).map(x => h('li', {}, h('a', { href: x.url, onclick: e => { e.preventDefault(); look(); openUrl(x.url); } }, x.title), x.desc ? h('span', {}, x.desc) : null)))));
  const im = k.img && S.ui.img ? h('img', { class: 'kimg', src: k.img, alt: '', loading: 'lazy', referrerpolicy: 'no-referrer' }) : null;
  if (im) im.addEventListener('error', () => im.remove());
  const text = k.text || k.extract || '';
  return h('section', { class: 'know' + (big ? ' big' : '') }, im, h('div', { class: 'kb' }, kick, h('h3', {}, k.title), text ? h('p', {}, text) : null,
    h('div', { class: 'kacts' }, k.url ? h('a', { class: 'lnk', href: k.url, onclick: e => { e.preventDefault(); look(); openUrl(k.url); } }, 'Weiterlesen') : null,
      k.type !== 'bild' ? h('button', { class: 'lnk', onclick: e => { addGloss({ title: k.title, text: k.extract || k.text, url: k.url }); e.currentTarget.textContent = 'Gemerkt ✓'; } }, 'Merken') : null)));
}

/* Fußball */
const isMine = team => S.teams.includes(team);
function football(full) {
  const F = (D && D.football) || [], L = (D && D.leagues) || []; if (!L.length) return null;
  const lg = F.find(f => f.id === LEAGUE) || { id: LEAGUE, name: (L.find(l => l.id === LEAGUE) || {}).name || '' };
  const seg = h('div', { class: 'seg', role: 'tablist' }, L.map(l => h('button', { class: l.id === LEAGUE ? 'on' : '', role: 'tab', 'aria-selected': l.id === LEAGUE ? 'true' : 'false', onclick: () => { LEAGUE = l.id; S.league = l.id; save(); haptic(); render(); } }, l.short || l.name)));
  const row = f => h('div', { class: 'match' }, h('span', { class: 'h' + (isMine(f.h) ? ' me' : '') }, f.h), h('span', { class: 'sc' + (f.s ? '' : ' open') }, f.s || (f.d || '').replace(/\.\d{4}/, '.').replace(' ', ' · ') || '–:–'), h('span', { class: 'g' + (isMine(f.g) ? ' me' : '') }, f.g));
  const parts = [];
  if (lg.results && lg.results.length) { parts.push(h('div', { class: 'fsub' }, h('span', {}, `${lg.md_results}. Spieltag`), h('span', {}, 'Ergebnisse'))); parts.push((full ? lg.results : lg.results.slice(0, 4)).map(row)); }
  if (full && lg.catchup && lg.catchup.length) { parts.push(h('div', { class: 'fsub' }, h('span', {}, 'Nachholspiele'))); parts.push(lg.catchup.map(row)); }
  if (full && lg.next && lg.next.length) { parts.push(h('div', { class: 'fsub' }, h('span', {}, `${lg.md_next}. Spieltag`), h('span', {}, 'Als Nächstes'))); parts.push(lg.next.map(row)); }
  if (lg.table && lg.table.length) {
    const rows = full && SHOW_TABLE ? lg.table : lg.table.filter((r, i) => i < (full ? 6 : 3) || isMine(r.t));
    parts.push(h('div', { class: 'fsub' }, h('span', {}, 'Tabelle'), full ? h('span', {}, 'Verein antippen = folgen') : null));
    parts.push(h('table', { class: 'tbl' }, h('thead', {}, h('tr', {}, h('th', {}, '#'), h('th', {}, 'Verein'), h('th', {}, 'Sp'), h('th', {}, 'Diff'), h('th', {}, 'Pkt'))),
      h('tbody', {}, rows.map(r => h('tr', { class: isMine(r.t) ? 'me' : '' }, h('td', {}, r.p), h('td', {}, full ? h('button', { onclick: () => followTeam(r.t) }, r.t) : r.t), h('td', {}, r.sp), h('td', {}, (r.diff > 0 ? '+' : '') + r.diff), h('td', {}, r.pkt))))));
  }
  if (!parts.length) parts.push(h('p', { class: 'note', style: 'padding:12px 16px 4px;margin:0' }, lg.ok === null ? 'Für diese Liga gibt es keine frei abrufbare Tabelle. Spielberichte stehen darunter.' : 'Tabelle gerade nicht erreichbar.'),
    lg.link_label && lg.url ? h('div', { style: 'padding:8px 16px 4px' }, h('button', { class: 'btn', onclick: () => openUrl(lg.url) }, ic('ball'), lg.link_label)) : null);
  const foot = h('div', { class: 'ffoot' }, h('span', {}, lg.link_label ? 'Tabelle: fussball.de' : lg.stale ? 'Stand vom letzten Abruf' : 'Daten: hessenschau.de'),
    full ? (lg.table && lg.table.length > 6 ? h('button', { class: 'lnk', onclick: () => { SHOW_TABLE = !SHOW_TABLE; render(); } }, SHOW_TABLE ? 'Kurze Tabelle' : 'Ganze Tabelle') : (lg.url ? h('button', { class: 'lnk', onclick: () => openUrl(lg.url) }, 'Quelle') : null))
      : h('button', { class: 'lnk', onclick: () => go('region') }, 'Alles zur Liga'));
  return h('section', { class: 'fb' }, h('div', { class: 'fh' }, seg), parts, foot);
}
function followTeam(t) { const i = S.teams.indexOf(t); if (i >= 0) { S.teams.splice(i, 1); toast(`Du folgst ${t} nicht mehr`); } else { S.teams.push(t); toast(`Du folgst jetzt ${t}`); } haptic(); RANK = null; save(); render(); }

/* ═════════════ Wissensspeicher (Erinnern in wachsenden Abständen) ═════════════ */
function addGloss(g) { if (!g || !g.title) return; if (S.gloss.some(x => x.title === g.title)) { toast('Schon im Wissensspeicher'); return; }
  S.gloss.unshift({ title: g.title, text: (g.text || '').slice(0, 700), url: g.url || '', at: Date.now(), box: 0, due: Date.now() + 2 * 864e5 }); S.gloss = S.gloss.slice(0, 300);
  stat('look'); save(); haptic(); toast('Im Wissensspeicher. Ich erinnere dich in zwei Tagen daran.'); }
const dueGloss = () => S.gloss.filter(g => g.due <= Date.now()).sort((a, b) => a.due - b.due)[0] || null;
const STEPS = [1, 2, 4, 8, 16, 32, 64];
function reviewCard(g) {
  const txt = h('p', { style: 'display:none' }, g.text || 'Keine Zusammenfassung gespeichert.');
  const res = h('div', { class: 'kacts', style: 'display:none' }, h('button', { class: 'btn pri', onclick: () => grade(g, true) }, 'Wusste ich'), h('button', { class: 'btn', onclick: () => grade(g, false) }, 'Nochmal zeigen'));
  const show = h('button', { class: 'btn', onclick: () => { txt.style.display = ''; res.style.display = ''; show.remove(); } }, ic('eye'), 'Aufdecken');
  return h('section', { class: 'know big' }, h('div', { class: 'kb' }, h('div', { class: 'kick' }, ic('spark'), 'Auffrischen'), h('h3', {}, `Weißt du noch, was „${g.title}“ ist?`), txt, h('div', { class: 'kacts' }, show), res));
}
function grade(g, ok) { g.box = ok ? Math.min(STEPS.length - 1, (g.box || 0) + 1) : 0; g.due = Date.now() + STEPS[g.box] * 864e5; save(); haptic(); toast(ok ? `Nächste Erinnerung in ${STEPS[g.box]} Tagen` : 'Kommt morgen wieder'); render(); }

/* ═════════════ Ansichten ═════════════ */
function greet() { const hr = new Date().getHours(); return hr < 5 ? 'Gute Nacht' : hr < 11 ? 'Guten Morgen' : hr < 17 ? 'Guten Tag' : hr < 22 ? 'Guten Abend' : 'Gute Nacht'; }
const dateLine = () => new Date().toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long' });
function knowPool() { const K = (D && D.knowledge) || [], day = new Date().getDate(), order = day % 2 ? ['wusstest', 'heute', 'tfa', 'gefragt', 'bild'] : ['tfa', 'wusstest', 'heute', 'bild', 'gefragt']; const out = []; for (const t of order) for (const k of K) if (k.type === t) out.push(k); return out; }
function skeleton() { return [h('div', { class: 'hero-head' }, h('h1', {}, greet()), h('p', {}, dateLine())), [0, 1, 2].map(() => h('div', { class: 'sk' }, h('i', { style: 'width:40%' }), h('i', { style: 'width:95%;height:16px' }), h('i', { style: 'width:80%;height:16px' }), h('i', { style: 'width:60%' })))]; }
function emptyView() { return h('div', { class: 'empty' }, ic(loadErr ? 'refresh' : 'layers'), loadErr ? 'Der Feed konnte nicht geladen werden. Zieh nach unten oder tippe oben auf Aktualisieren.' : 'Für deine Auswahl gibt es gerade keine Meldungen. Schalte unter „Quellen“ weitere Zeitungen an.'); }

function vForYou() {
  const R = rank(), used = new Set(), out = [];
  const st = S.days[today()] || {};
  const pool = R.byScore.filter(c => c.lead.topic !== 'amateur');
  const brief = take(pool, 5, used, { maxTopic: 2, maxSrc: 2 });
  const hi = brief.slice(0, 3).findIndex(c => c.items.some(i => i.img)); if (hi > 0) brief.unshift(brief.splice(hi, 1)[0]);
  if (brief[0] && !brief[0].lead.img) { const w = brief[0].items.find(i => i.img); if (w) brief[0] = Object.assign({}, brief[0], { lead: w }); }
  const readBrief = brief.filter(c => c.items.some(i => S.read[i.id])).length;
  out.push(h('div', { class: 'hero-head' }, h('h1', {}, greet()), h('p', {}, dateLine() + (D ? ` · Stand ${new Date(D.updated).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' })} Uhr` : ''))));
  if (UPDATE) out.push(h('div', { class: 'banner' }, ic('download'), h('div', {}, h('b', {}, 'App-Update verfügbar'), h('div', { style: 'font-size:.85rem;color:var(--text-3)' }, 'Version ' + UPDATE.versionName)), h('span', { class: 'sp' }), h('button', { class: 'btn pri', onclick: () => openUrl(UPDATE.url) }, 'Laden')));
  if (!brief.length) return [...out, emptyView()];
  out.push(h('div', { class: 'brief' }, h('div', { class: 'ring', style: `--p:${Math.round(readBrief / brief.length * 100)}`, 'data-v': `${readBrief}/${brief.length}` }),
    h('div', {}, h('b', {}, readBrief >= brief.length ? 'Briefing gelesen' : 'Dein Briefing'), h('span', {}, `${brief.length} Geschichten · ca. ${brief.length * 2} Minuten` + (NEWCOUNT ? ` · ${NEWCOUNT} neu seit deinem letzten Besuch` : '')))));
  out.push(story(brief[0], 'hero'), brief.slice(1).map(c => story(c)));
  const tn = trackNews(); if (tn.length) out.push(h('div', { class: 'trk' }, sec('Neu zu deinen verfolgten Themen', `${S.track.length} ${S.track.length === 1 ? 'Geschichte' : 'Geschichten'} im Blick`), tn.map(({ t, it }) => [h('p', { class: 'note', style: 'margin:0 4px 4px' }, 'Zu: ' + t.title), story({ lead: it, items: [it], id: it.id, n: 1 }, 'compact')])));
  const vids = videoPick(8, 2), due = dueGloss();
  if (vids.length || due) out.push(sec('Kurz erklärt', 'Videos zu deinen Themen', h('button', { class: 'more', onclick: () => go('learn') }, 'Alle')), h('div', { class: 'rail' }, due ? reviewCard(due) : null, vids.map(videoCard)));
  const fb = football(false);
  if (fb) { const am = R.byScore.filter(c => c.lead.topic === 'amateur'), mine = am.filter(c => c.lead.league === LEAGUE);
    out.push(sec('Amateurfußball', null, h('button', { class: 'more', onclick: () => go('region') }, 'Mehr')), fb, take(mine.length ? mine : am, 2, used).map(c => story(c, 'compact'))); }
  const deep = pool.filter(c => c.depth && !used.has(c.id));
  if (deep.length) out.push(sec('Verstehen statt nur lesen', 'Hintergründe, Erklärstücke, Faktenchecks'), take(deep, 3, used, { maxTopic: 1 }).map(c => story(Object.assign({}, c, { lead: c.depth }))));
  const reads = {}; for (const d of Object.values(S.days)) for (const [t, n] of Object.entries(d.topics || {})) reads[t] = (reads[t] || 0) + n;
  const cand = TOPIC_ORDER.filter(t => !['amateur', 'region'].includes(t) && R.byImp.some(c => c.lead.topic === t && !used.has(c.id))).sort((a, b) => (reads[a] || 0) - (reads[b] || 0) || mean(arm(S.t, a)) - mean(arm(S.t, b)));
  if (cand.length) { const t = cand[0], c = take(R.byImp.filter(x => x.lead.topic === t), 1, used)[0]; if (c) out.push(sec('Blick über den Tellerrand', `Aus „${topicOf(t).n}“, das du selten liest`), story(c)); }
  const rest = take(pool, 10 + MORE, used, { maxTopic: 4 });
  if (rest.length) out.push(sec('Mehr für dich'), rest.map(c => story(c)));
  const left = pool.filter(c => !used.has(c.id)).length, mins = Math.round((st.sec || 0) / 60);
  const enough = MORE >= 20 || mins >= Math.max(15, S.ui.pause || 0);   // ab hier wird nicht mehr zum Weiterscrollen eingeladen
  const since = new Date(); since.setHours(0, 0, 0, 0);
  const todayRead = Object.entries(S.read).filter(([, t]) => t >= since.getTime()).sort((a, b) => b[1] - a[1]).map(([id]) => BYID.get(id)).filter(Boolean).slice(0, 3);
  out.push(h('div', { class: 'done' }, h('div', { class: 'ck' }, ic('check')), h('h3', {}, enough ? 'Für heute fertig' : 'Du bist auf dem Laufenden'),
    h('p', {}, `Heute: ${st.open || 0} gelesen · ${st.deep || 0} vertieft · ${st.look || 0} nachgeschlagen` + (mins ? ` · ${mins} Min.` : '')),
    todayRead.length ? h('div', { class: 'recap' }, h('b', {}, 'Das hast du heute mitgenommen'), h('ul', {}, todayRead.map(i => h('li', {}, i.title)))) : null,
    enough ? h('p', { class: 'note', style: 'margin:10px 0 0' }, 'Mehr Meldungen machen selten klüger. Das nächste Briefing ist morgen früh fertig.') : null,
    h('div', { class: 'btns' }, h('button', { class: 'btn pri', onclick: () => go('learn') }, ic('bulb'), 'Etwas lernen'),
      left ? h('button', { class: enough ? 'btn ghost' : 'btn', onclick: () => { MORE += 10; render(); } }, enough ? 'Trotzdem weiterlesen' : `Weitere ${Math.min(10, left)} Meldungen`) : null)));
  return out;
}
function vHead() {
  const R = rank(), present = TOPIC_ORDER.filter(t => t !== 'amateur' && R.byImp.some(c => c.lead.topic === t));
  const list = R.byImp.filter(c => HEAD_TOPIC === 'all' ? c.lead.topic !== 'amateur' : c.lead.topic === HEAD_TOPIC), shown = list.slice(0, 30 + MORE);
  const first = shown[0] ? (shown[0].lead.img ? shown[0] : Object.assign({}, shown[0], { lead: shown[0].items.find(i => i.img) || shown[0].lead })) : null;
  return [h('div', { class: 'hero-head' }, h('h1', {}, 'Schlagzeilen'), h('p', {}, 'Was gerade wichtig ist: je mehr Zeitungen berichten, desto weiter oben')),
    h('div', { class: 'chips', style: 'margin-top:12px' }, h('button', { class: 'chip' + (HEAD_TOPIC === 'all' ? ' on' : ''), onclick: () => { HEAD_TOPIC = 'all'; render(); } }, 'Alle'),
      present.map(t => h('button', { class: 'chip' + (HEAD_TOPIC === t ? ' on' : ''), onclick: () => { HEAD_TOPIC = t; haptic(); render(); window.scrollTo(0, 0); } }, topicOf(t).n))),
    first ? [story(first, 'hero'), shown.slice(1).map(c => story(c))] : h('div', { class: 'empty' }, ic('paper'), 'Gerade nichts in diesem Bereich.'),
    list.length > shown.length ? h('div', { class: 'btns', style: 'margin:16px 0' }, h('button', { class: 'btn', onclick: () => { MORE += 20; render(); } }, 'Mehr anzeigen')) : null];
}
function vRegion() {
  const R = rank(), used = new Set(), out = [h('div', { class: 'hero-head' }, h('h1', {}, 'Bergstraße'), h('p', {}, 'Amateurfußball und Nachrichten aus der Region'))];
  out.push(sec('Amateurfußball'), football(true) || h('p', { class: 'note' }, 'Noch keine Ligadaten.'));
  const am = R.byScore.filter(c => c.lead.topic === 'amateur').sort((a, b) => b.lead.ts - a.lead.ts);
  const lgn = ((D.leagues || []).find(l => l.id === LEAGUE) || {}).short || '';
  const mine = take(am.filter(c => c.lead.league === LEAGUE), 20, used);
  out.push(sec('Berichte ' + lgn), mine.length ? mine.map(c => story(c)) : h('p', { class: 'note' }, 'Gerade keine Berichte zu dieser Liga.'));
  const other = take(am, 20, used); if (other.length) out.push(sec('Weiterer Amateurfußball'), other.map(c => story(c, 'compact')));
  const reg = take(R.byScore.filter(c => c.lead.topic === 'region'), 30, used);
  out.push(sec('Aus der Region'), reg.length ? reg.map(c => story(c)) : h('p', { class: 'note' }, 'Gerade keine Regionalmeldungen.'));
  return out;
}
function vLearn() {
  const K = (D && D.knowledge) || [], R = rank(), out = [h('div', { class: 'hero-head' }, h('h1', {}, 'Wissen'), h('p', {}, 'Jeden Tag ein bisschen klüger'))];
  const vt = TOPIC_ORDER.filter(t => VIDS.some(v => v.topic === t));
  if (VTOPIC !== 'all' && !vt.includes(VTOPIC)) VTOPIC = 'all';
  const vl = videoPick(20, 0, VTOPIC);
  if (VIDS.length) out.push(sec('Videos', 'Kurz und von seriösen Kanälen'),
    h('div', { class: 'chips' }, h('button', { class: 'chip' + (VTOPIC === 'all' ? ' on' : ''), onclick: () => { VTOPIC = 'all'; render(); } }, 'Alle'),
      vt.map(t => h('button', { class: 'chip' + (VTOPIC === t ? ' on' : ''), onclick: () => { VTOPIC = t; haptic(); render(); } }, topicOf(t).n))),
    h('div', { class: 'vlist' }, vl.map(videoRow)));
  const due = dueGloss(); if (due) out.push(h('div', { style: 'margin-top:14px' }, reviewCard(due)));
  const tfa = K.find(k => k.type === 'tfa'); if (tfa) out.push(sec('Artikel des Tages'), knowCard(tfa, true));
  const wus = K.filter(k => k.type === 'wusstest'); if (wus.length) out.push(sec('Schon gewusst?'), h('div', { class: 'rail' }, wus.map(k => knowCard(k))));
  const heute = K.filter(k => k.type === 'heute'); if (heute.length) out.push(sec('Heute vor …'), h('div', { class: 'rail' }, heute.map(k => knowCard(k))));
  const used = new Set(), deep = take(R.byScore.filter(c => c.depth || c.lead.topic === 'wissen'), 12, used, { maxTopic: 4 });
  if (deep.length) out.push(sec('Hintergründe aus deinen Quellen'), deep.map(c => story(c.depth ? Object.assign({}, c, { lead: c.depth }) : c)));
  const gef = K.find(k => k.type === 'gefragt'); if (gef) out.push(sec('Gerade viel nachgeschlagen'), knowCard(gef, true));
  const bild = K.find(k => k.type === 'bild'); if (bild) out.push(sec('Bild des Tages'), knowCard(bild, true));
  out.push(sec('Dein Wissensspeicher', S.gloss.length ? `${S.gloss.length} Begriffe` : null), glossList());
  return out;
}
function glossList() {
  if (!S.gloss.length) return h('p', { class: 'note' }, 'Begriffe, die du über das Buch-Symbol an einer Meldung nachschlägst und merkst, landen hier. Nach 1, 2, 4, 8 … Tagen fragt dich der Feed, ob du sie noch weißt.');
  return h('div', { class: 'group' }, S.gloss.slice(0, 50).map(g => h('div', { class: 'li' }, h('div', { class: 'tx' }, h('b', {}, g.title), h('span', {}, (g.text || '').slice(0, 140) + ((g.text || '').length > 140 ? ' …' : ''))),
    h('button', { class: 'ab', 'aria-label': 'Entfernen: ' + g.title, onclick: () => { S.gloss = S.gloss.filter(x => x !== g); save(); render(); } }, ic('x')))));
}
function vSaved() {
  const out = [h('div', { class: 'hero-head' }, h('h1', {}, 'Gemerkt'), h('p', {}, S.saved.length ? `${S.saved.length} Meldungen` : 'Für später'))];
  if (!S.saved.length) return [...out, h('div', { class: 'empty' }, ic('save'), 'Tippe bei einer Meldung auf das Lesezeichen. Sie bleibt hier, auch wenn sie aus dem Feed verschwindet.')];
  return [...out, h('div', { style: 'height:12px' }), S.saved.map(s => { const it = BYID.get(s.id) || Object.assign({ _tok: toks(s.title), kind: 'news' }, s); return story({ lead: it, items: [it], id: s.id, n: 1 }); })];
}
function vSearch() {
  const inp = h('input', { type: 'search', placeholder: 'Meldungen durchsuchen', value: QUERY, 'aria-label': 'Suche', enterkeyhint: 'search',
    oninput: e => { QUERY = e.target.value; clearTimeout(vSearch.t); vSearch.t = setTimeout(() => { const pos = e.target.selectionStart; render(); const n = document.querySelector('.search input'); if (n) { n.focus(); n.setSelectionRange(pos, pos); } }, 200); } });
  const q = QUERY.trim().toLowerCase(), words = q.split(/\s+/).filter(Boolean);
  const res = words.length ? ITEMS.filter(i => words.every(w => (i._text + ' ' + i.source.toLowerCase()).includes(w))).sort((a, b) => b.ts - a.ts).slice(0, 40) : [];
  setTimeout(() => { if (!QUERY) inp.focus(); }, 60);
  return [h('div', { class: 'hero-head' }, h('h1', {}, 'Suche')), h('div', { class: 'search' }, inp),
    q ? h('button', { class: 'btn', style: 'margin:0 0 14px', onclick: () => lookup(QUERY.trim(), null) }, ic('book'), `„${QUERY.trim()}“ bei Wikipedia nachschlagen`) : null,
    q ? (res.length ? res.map(i => story({ lead: i, items: [i], id: i.cluster || i.id, n: 1 }, 'compact')) : h('div', { class: 'empty' }, ic('search'), 'Keine Meldung gefunden. Versuch es mit einem kürzeren oder anderen Wort.')) : h('p', { class: 'note' }, 'Suche in allen Meldungen der letzten Tage, etwa nach einem Verein, einer Person oder einem Thema.')];
}

/* Profil und Einstellungen */
function vProfile() {
  const days = Object.entries(S.days).filter(([d]) => Date.parse(d) > Date.now() - 7 * 864e5).map(([, v]) => v);
  const sum = k => days.reduce((a, d) => a + (d[k] || 0), 0), tops = new Set(days.flatMap(d => Object.keys(d.topics || {})));
  const mins = Math.round(sum('sec') / 60), on = (D && D.sources || []).filter(s => srcOn(s.id)).length;
  const li = (icn, title, sub, right, fn) => h(fn ? 'button' : 'div', { class: 'li', onclick: fn || null }, h('span', { class: 'ic' }, ic(icn)), h('div', { class: 'tx' }, h('b', {}, title), sub ? h('span', {}, sub) : null), right === undefined ? (fn ? ic('chev') : null) : right);
  const out = [h('div', { class: 'hero-head' }, h('h1', {}, 'Dein Feed'), h('p', {}, 'Alles hier bleibt auf diesem Gerät')),
    sec('Deine Woche'),
    h('div', { class: 'stats' }, h('div', { class: 'stat' }, h('b', {}, sum('open')), h('span', {}, 'gelesen')), h('div', { class: 'stat' }, h('b', {}, sum('deep')), h('span', {}, 'vertieft')), h('div', { class: 'stat' }, h('b', {}, sum('look')), h('span', {}, 'nachgeschlagen'))),
    h('p', { class: 'note' }, (mins ? `Etwa ${mins} Minuten Lesezeit. ` : '') + (tops.size ? `Du hast in ${tops.size} von ${TOPIC_ORDER.length} Themen gelesen.` + (tops.size < 4 ? ' „Blick über den Tellerrand“ hilft, die Mischung zu verbreitern.' : '') : 'Sobald du liest, siehst du hier deine Mischung.')),
    sec('Inhalte'),
    h('div', { class: 'group' },
      li('layers', 'Quellen', `${on} von ${(D && D.sources || []).length} aktiv, alle renommiert`, undefined, () => go('sources')),
      li('tag', 'Themen', 'Gewichtung sehen und nachsteuern', undefined, () => go('topics')),
      li('heart', 'Ich folge', S.follow.length + S.teams.length ? [...S.follow, ...S.teams].slice(0, 4).join(', ') : 'Stichwörter und Vereine', undefined, () => go('follow')),
      li('spark', 'Was der Feed gelernt hat', 'Warum du siehst, was du siehst', undefined, () => go('learned'))),
    sec('Gewohnheiten'),
    h('div', { class: 'group' },
      NATIVE ? li('bell', 'Tägliches Briefing', S.ui.notify ? `Erinnerung um ${S.ui.notifyAt} Uhr` : 'Einmal am Tag statt ständig nachsehen', sw(S.ui.notify, 'Tägliches Briefing', v => setNotify(v))) : null,
      NATIVE && S.ui.notify ? li('clock', 'Uhrzeit', null, h('select', { class: 'val', style: 'border:0;background:none', onchange: e => { S.ui.notifyAt = e.target.value; save(); setNotify(true); } }, ['06:30', '07:00', '07:30', '08:00', '12:00', '18:00', '20:00'].map(t => h('option', { value: t, selected: t === S.ui.notifyAt }, t + ' Uhr')))) : null,
      li('clock', 'Lese-Pause vorschlagen', S.ui.pause ? `Nach ${S.ui.pause} Minuten am Stück` : 'Aus', h('select', { class: 'val', style: 'border:0;background:none', onchange: e => { S.ui.pause = +e.target.value; save(); render(); } }, [[0, 'Aus'], [10, '10 Min.'], [20, '20 Min.'], [30, '30 Min.'], [45, '45 Min.']].map(([v, l]) => h('option', { value: v, selected: v === S.ui.pause }, l))))),
    sec('Darstellung'),
    h('div', { class: 'group' },
      h('div', { class: 'li' }, h('span', { class: 'ic' }, ic('sun')), h('div', { class: 'tx' }, h('b', {}, 'Farbmodus'), h('div', { class: 'seg', style: 'margin-top:8px' }, [['auto', 'System'], ['light', 'Hell'], ['dark', 'Dunkel']].map(([k, l]) => h('button', { class: S.ui.theme === k ? 'on' : '', 'aria-pressed': S.ui.theme === k ? 'true' : 'false', onclick: () => { S.ui.theme = k; applyTheme(); save(); render(); } }, l))))),
      h('div', { class: 'li' }, h('span', { class: 'ic' }, ic('palette')), h('div', { class: 'tx' }, h('b', {}, 'Akzentfarbe'),
        h('div', { class: 'swatches', role: 'radiogroup', 'aria-label': 'Akzentfarbe' }, ACCENTS.map(([k, l, c1, c2]) => h('button', { class: 'swatch', role: 'radio', 'aria-checked': (S.ui.accent || 'indigo') === k ? 'true' : 'false', 'aria-label': l, title: l,
          style: '--c:' + (document.documentElement.hasAttribute('data-dark') ? c2 : c1), onclick: () => { S.ui.accent = k; save(); applyTheme(); render(); haptic(); } }))))),
      h('div', { class: 'li' }, h('span', { class: 'ic' }, ic('layers')), h('div', { class: 'tx' }, h('b', {}, 'Hintergrund'), h('div', { class: 'seg', style: 'margin-top:8px' }, [['std', 'Standard'], ['papier', 'Papier'], ['schwarz', 'Schwarz']].map(([k, l]) => h('button', { class: (S.ui.bg || 'std') === k ? 'on' : '', 'aria-pressed': (S.ui.bg || 'std') === k ? 'true' : 'false', onclick: () => { S.ui.bg = k; save(); applyTheme(); render(); haptic(); } }, l))),
        h('span', { style: 'margin-top:8px' }, 'Papier wirkt im hellen, Schwarz im dunklen Modus'))),
      h('div', { class: 'li' }, h('span', { class: 'ic' }, ic('type')), h('div', { class: 'tx' }, h('b', {}, 'Schriftgröße'), h('div', { class: 'seg', style: 'margin-top:8px' }, [[.93, 'Klein'], [1, 'Normal'], [1.1, 'Groß']].map(([k, l]) => h('button', { class: S.ui.fs === k ? 'on' : '', 'aria-pressed': S.ui.fs === k ? 'true' : 'false', onclick: () => { S.ui.fs = k; applyTheme(); save(); render(); } }, l))))),
      li('img', 'Bilder laden', 'Aus spart Datenvolumen', sw(S.ui.img, 'Bilder laden', v => { S.ui.img = v; save(); render(); }))),
    sec('Daten und App'),
    h('div', { class: 'group' },
      !NATIVE && !STANDALONE && INSTALL ? li('download', 'Als App installieren', 'Startet wie eine App, auch offline', undefined, () => { INSTALL.prompt(); INSTALL.userChoice.finally(() => { INSTALL = null; render(); }); }) : null,
      !NATIVE && !STANDALONE && !INSTALL && IOS ? li('info', 'Auf den Home-Bildschirm legen', 'In Safari unten auf „Teilen“ tippen, dann „Zum Home-Bildschirm“', null) : null,
      li('download', 'Sichern', 'Bewertungen, Quellen und Wissensspeicher exportieren', undefined, exportData),
      li('upload', 'Wiederherstellen', 'Aus einer Sicherung', undefined, importData),
      li('info', 'Abruf-Status', D ? `Letzter Abruf ${new Date(D.updated).toLocaleString('de-DE', { weekday: 'short', hour: '2-digit', minute: '2-digit' })} Uhr` : '', undefined, () => go('status')),
      li('download', 'App', (NATIVE ? 'Android-App' : 'Web-App') + (APPINFO ? ` · Version ${APPINFO.version}` : '') + ` · Stand ${BUILD}`, UPDATE ? h('button', { class: 'btn pri', onclick: () => openUrl(UPDATE.url) }, 'Update') : (NATIVE ? undefined : null), NATIVE ? checkUpdate : (() => openUrl('https://github.com/DzudemW/mein-feed/releases/latest/download/mein-feed.apk')))),
    h('div', { class: 'btns', style: 'margin:20px 0' }, h('button', { class: 'btn', onclick: e => { const b = e.currentTarget; if (b.dataset.sure) { const keep = { saved: S.saved, gloss: S.gloss, ui: S.ui, src: S.src, follow: S.follow, teams: S.teams }; S = Object.assign(fresh(), keep, { onboarded: true }); RANK = null; SAM = { t: {}, s: {} }; save(); render(); toast('Gelerntes zurückgesetzt'); } else { b.dataset.sure = '1'; b.textContent = 'Wirklich alles Gelernte löschen?'; } } }, 'Gelerntes zurücksetzen')),
    h('p', { class: 'note', style: 'text-align:center' }, 'Überschriften und Teaser stammen von den Zeitungen, Wissenskarten von Wikipedia. Ganze Artikel liest du beim Anbieter.')];
  if (!NATIVE) out.splice(out.length - 2, 0, h('div', { class: 'banner', style: 'margin-top:4px' }, ic('download'), h('div', {}, h('b', {}, 'Android-App'), h('div', { style: 'font-size:.85rem;color:var(--text-3)' }, 'Mit Briefing-Erinnerung und Artikeln im App-Fenster')), h('span', { class: 'sp' }), h('button', { class: 'btn pri', onclick: () => openUrl('https://github.com/DzudemW/mein-feed/releases/latest/download/mein-feed.apk') }, 'Laden')));
  return out;
}
const PAY = { frei: 'frei', teilweise: 'teils Abo', 'meist Abo': 'meist Abo' };
function vSources() {
  const cats = (D && D.categories) || [], all = (D && D.sources) || [];
  const counts = {}; for (const it of ALL) counts[it.sid] = (counts[it.sid] || 0) + 1;
  const status = {}; for (const s of (D && D.status) || []) if (s.id) status[s.id] = s;
  const out = [h('div', { class: 'hero-head' }, h('h1', {}, 'Quellen'), h('p', {}, 'Nur renommierte Redaktionen, öffentlich-rechtliche Sender, Wissenschaft und amtliche Stellen. Du entscheidest, was davon in deinen Feed kommt.')),
    h('div', { class: 'btns', style: 'justify-content:flex-start;margin:14px 0 0' }, h('button', { class: 'btn on-bg', onclick: () => { S.src = {}; filterItems(); save(); render(); toast('Empfohlene Auswahl wiederhergestellt'); } }, 'Empfohlene Auswahl'))];
  for (const c of cats) {
    const list = all.filter(s => s.cat === c.id); if (!list.length) continue;
    const n = list.filter(s => srcOn(s.id)).length;
    out.push(sec(c.name, `${n} von ${list.length} aktiv`), h('div', { class: 'group' }, list.map(s => {
      const st = status[s.id], A = arm(S.s, s.name), sig = signals(A);
      return h('div', { class: 'li' }, sbadge(s.name), h('div', { class: 'tx' }, h('b', {}, s.name + (s.section ? ' · ' + s.section : '')), h('span', {}, s.about),
        h('span', { class: 'facts' }, [s.type, s.country === 'INT' ? 'International' : s.country === 'DE' ? null : s.country, s.lang === 'en' ? 'Englisch' : null,
          counts[s.id] ? (counts[s.id] === 1 ? '1\u00a0Meldung' : `${counts[s.id]}\u00a0Meldungen`) : null, sig >= 2 ? `gefällt dir ${Math.round(mean(A) * 100)} %` : null].filter(Boolean).join(' · '),
          s.pay !== 'frei' ? h('span', { class: 'mini pay' }, PAY[s.pay] || s.pay) : null, st && st.still ? h('span', { class: 'mini off' }, st.still.replace(/\s*\(.*$/, '')) : st && !st.ok ? h('span', { class: 'mini off' }, 'gerade gestört') : null)),
        sw(srcOn(s.id), s.name, v => setSource(s.id, v)));
    })));
  }
  return out;
}
function vTopics() {
  const rows = TOPIC_ORDER.map(t => [t, arm(S.t, t)]).sort((a, b) => mean(b[1]) - mean(a[1]));
  return [h('div', { class: 'hero-head' }, h('h1', {}, 'Themen'), h('p', {}, 'Der Balken zeigt, wie stark ein Thema gerade zählt. Mit + und − steuerst du direkt nach.')), h('div', { style: 'height:14px' }),
    h('div', { class: 'group' }, rows.map(([t, A]) => { const T = topicOf(t), n = signals(A);
      return h('div', { class: 'li' }, h('span', { class: 'ic', style: `background:hsl(${T.h} 60% 94%);color:hsl(${T.h} 50% 38%)` }, ic(T.i)),
        h('div', { class: 'tx' }, h('b', {}, T.n), h('span', {}, n ? `${Math.round(mean(A) * 100)} % · aus ${n} Signalen` : 'noch keine Signale'), h('div', { class: 'bar' }, h('i', { style: `width:${Math.round(mean(A) * 100)}%` }))),
        h('button', { class: 'sq', 'aria-label': 'Weniger ' + T.n, onclick: () => topicNudge(t, -1) }, '−'), h('button', { class: 'sq', 'aria-label': 'Mehr ' + T.n, onclick: () => topicNudge(t, 1) }, '+')); }))];
}
function vFollow() {
  const inp = h('input', { placeholder: 'z. B. SG Reichenbach, KI, Klimapolitik', enterkeyhint: 'done', onkeydown: e => { if (e.key === 'Enter') add(); } });
  const add = () => { const v = inp.value.trim(); if (v && !S.follow.includes(v)) { S.follow.push(v); RANK = null; save(); haptic(); render(); toast(`Du folgst jetzt „${v}“`); } };
  return [h('div', { class: 'hero-head' }, h('h1', {}, 'Ich folge'), h('p', {}, 'Meldungen mit diesen Stichwörtern oder Vereinen stehen ganz oben.')), h('div', { style: 'height:14px' }),
    h('div', { class: 'group' }, h('div', { class: 'inp' }, inp, h('button', { class: 'btn pri', onclick: add }, 'Folgen')),
      h('div', { class: 'taglist' }, S.follow.map(f => h('span', {}, f, h('button', { 'aria-label': 'Entfernen: ' + f, onclick: () => { S.follow = S.follow.filter(x => x !== f); RANK = null; save(); render(); } }, ic('x')))),
        S.teams.map(f => h('span', { class: 'team' }, f, h('button', { 'aria-label': 'Entfernen: ' + f, onclick: () => followTeam(f) }, ic('x')))))),
    h('p', { class: 'note' }, 'Vereine kannst du auch direkt in der Tabelle unter „Bergstraße“ antippen.')];
}
function vLearned() {
  const kw = Object.entries(S.k).sort((a, b) => b[1] - a[1]), pos = kw.filter(([, v]) => v > .8).slice(0, 24), neg = kw.filter(([, v]) => v < -.8).slice(-12).reverse();
  const srcs = Object.entries(S.s).filter(([, A]) => signals(A) >= 2).sort((a, b) => mean(b[1]) - mean(a[1]));
  const chip = ([k]) => h('span', {}, k + '…', h('button', { 'aria-label': 'Vergessen: ' + k, onclick: () => { delete S.k[k]; RANK = null; save(); render(); } }, ic('x')));
  return [h('div', { class: 'hero-head' }, h('h1', {}, 'Gelernt'), h('p', {}, 'Das hat der Feed aus deinem Verhalten gelernt. Alles lässt sich löschen.')),
    sec('So lernt der Feed'),
    h('div', { class: 'group' }, h('div', { class: 'li' }, h('div', { class: 'tx' }, h('span', { style: 'font-size:.9rem;color:var(--text-2)' }, 'Daumen, Merken und wie lange du einen Artikel liest heben Thema, Zeitung und Stichwörter an. Schnelles Zurückkommen, Daumen runter und Meldungen, an denen du lange vorbeiscrollst, senken sie leicht. Damit du nicht in einer Blase landest, würfelt der Feed bei jedem Öffnen ein wenig (Thompson-Sampling), und alte Signale verblassen langsam.')))),
    sec('Stichwörter, die dich interessieren'), pos.length ? h('div', { class: 'group' }, h('div', { class: 'taglist', style: 'padding-top:14px' }, pos.map(chip))) : h('p', { class: 'note' }, 'Noch nichts gelernt.'),
    neg.length ? [sec('Eher nicht dein Ding'), h('div', { class: 'group' }, h('div', { class: 'taglist', style: 'padding-top:14px' }, neg.map(chip)))] : null,
    srcs.length ? [sec('Zeitungen nach deinem Geschmack'), h('div', { class: 'group' }, srcs.slice(0, 12).map(([n, A]) => h('div', { class: 'li' }, sbadge(n), h('div', { class: 'tx' }, h('b', {}, n), h('div', { class: 'bar' }, h('i', { style: `width:${Math.round(mean(A) * 100)}%` }))), h('span', { class: 'val' }, Math.round(mean(A) * 100) + ' %'))))] : null];
}
function vStatus() {
  const st = (D && D.status) || [];
  return [h('div', { class: 'hero-head' }, h('h1', {}, 'Abruf-Status'), h('p', {}, D ? `Letzter Abruf ${new Date(D.updated).toLocaleString('de-DE')} Uhr. Stündlich von 6 bis 24 Uhr.` : '')), h('div', { style: 'height:14px' }),
    h('div', { class: 'group' }, st.map(s => h('div', { class: 'li' }, h('div', { class: 'tx' }, h('b', {}, s.name), s.err ? h('span', {}, s.err) : s.still ? h('span', {}, s.still) : null), h('span', { class: 'val', style: `color:${s.ok ? 'var(--pos)' : 'var(--neg)'};font-weight:700` }, s.ok ? `${s.n} ✓` : (s.kept ? `Ausfall, ${s.kept} behalten` : 'Ausfall')))))];
}

/* Einführung beim ersten Start */
let ONB = 0, ONB_T = new Set();
function vOnboarding() {
  const steps = h('div', { class: 'steps' }, [0, 1, 2, 3].map(i => h('i', { class: i <= ONB ? 'on' : '' })));
  if (ONB === 0) return h('div', { class: 'onb' }, h('div', { class: 'logo-big' }, ic('logo')), h('h1', {}, 'Mein Feed'), h('p', { class: 'lead' }, 'Nachrichten aus renommierten Quellen, die mitlernen, was dich interessiert, und dich jeden Tag ein Stück klüger machen.'),
    [['layers', 'Nur seriöse Quellen', 'Öffentlich-rechtliche Sender, Qualitätszeitungen, Wissenschaft'], ['spark', 'Lernt mit', 'Daumen, Lesezeit und Merken formen deinen Feed'], ['check', 'Mit Ende', 'Ein Briefing statt Endlos-Scrollen, dazu Wissen und Hintergründe']].map(([i, b, s]) => h('div', { class: 'feat' }, h('span', { class: 'ic' }, ic(i)), h('div', {}, h('b', {}, b), h('span', {}, s)))),
    h('div', { class: 'grow' }), h('button', { class: 'btn pri block', onclick: () => { ONB = 1; render(); } }, 'Los geht’s'));
  if (ONB === 1) return h('div', { class: 'onb' }, steps, h('h1', {}, 'Was interessiert dich?'), h('p', { class: 'lead' }, 'Wähle mindestens drei Themen. Den Rest lernt der Feed mit der Zeit.'),
    h('div', { class: 'tgrid' }, TOPIC_ORDER.map(t => { const T = topicOf(t), on = ONB_T.has(t); return h('button', { class: 'tsel', style: `--h:${T.h}`, 'aria-pressed': on ? 'true' : 'false', onclick: () => { on ? ONB_T.delete(t) : ONB_T.add(t); haptic(); render(); } }, h('span', { class: 'ic' }, ic(T.i)), T.n); })),
    h('div', { class: 'grow', style: 'min-height:20px' }), h('button', { class: 'btn pri block', disabled: ONB_T.size < 3 ? true : null, style: ONB_T.size < 3 ? 'opacity:.45' : '', onclick: () => { if (ONB_T.size < 3) return; for (const t of TOPIC_ORDER) { const A = arm(S.t, t); if (ONB_T.has(t)) { A.a = 3; A.b = 1; } else { A.a = 1; A.b = 1.6; } } ONB = 2; save(); render(); } }, ONB_T.size < 3 ? `Noch ${3 - ONB_T.size} auswählen` : 'Weiter'));
  if (ONB === 2) { const cats = (D && D.categories) || [], all = (D && D.sources) || [];
    return h('div', { class: 'onb' }, steps, h('h1', {}, 'Deine Quellen'), h('p', { class: 'lead' }, 'Eine ausgewogene Auswahl ist vorbereitet. Du kannst sie jetzt oder später unter „Quellen“ ändern.'),
      all.length ? cats.map(c => { const list = all.filter(s => s.cat === c.id); if (!list.length) return null; return [h('div', { class: 'kl' }, c.name), h('div', { class: 'group' }, list.map(s => h('div', { class: 'li' }, sbadge(s.name), h('div', { class: 'tx' }, h('b', {}, s.name + (s.section ? ' · ' + s.section : '')), h('span', {}, s.about)), sw(srcOn(s.id), s.name, v => { S.src[s.id] = v; save(); render(); }))))]; }) : h('p', { class: 'note' }, 'Quellen werden geladen …'),
      h('div', { style: 'height:16px' }), h('button', { class: 'btn pri block', onclick: () => { ONB = 3; render(); window.scrollTo(0, 0); } }, 'Weiter'));
  }
  const L = (D && D.leagues) || [];
  return h('div', { class: 'onb' }, steps, h('h1', {}, 'Fast fertig'), h('p', { class: 'lead' }, 'Amateurfußball von der Bergstraße ist schon dabei. Welche Liga zeigst du zuerst?'),
    L.length ? h('div', { class: 'seg' }, L.map(l => h('button', { class: (S.league || L[0].id) === l.id ? 'on' : '', onclick: () => { S.league = l.id; LEAGUE = l.id; save(); render(); } }, l.short))) : null,
    NATIVE ? h('div', { class: 'group', style: 'margin-top:22px' }, h('div', { class: 'li' }, h('span', { class: 'ic' }, ic('bell')), h('div', { class: 'tx' }, h('b', {}, 'Tägliches Briefing'), h('span', {}, 'Einmal am Tag um 7 Uhr erinnern, statt ständig nachzusehen')), sw(S.ui.notify, 'Tägliches Briefing', v => setNotify(v)))) : null,
    h('div', { class: 'grow' }), h('button', { class: 'btn pri block', onclick: () => { S.onboarded = true; filterItems(); save(); go('foryou'); } }, 'Feed öffnen'));
}

/* ═════════════ Sheets: Optionen, Berichterstattung, Hintergrund ═════════════ */
let SHEET = null;
function sheet(title, lead, ...content) {
  closeSheet(true);
  const ov = h('div', { class: 'ov', onclick: e => { if (e.target === ov) history.back(); } });
  ov.append(h('div', { class: 'sh', role: 'dialog', 'aria-modal': 'true', 'aria-label': title }, h('div', { class: 'grab' }), h('h3', {}, title), lead ? h('p', { class: 'lead' }, lead) : null, content));
  document.getElementById('layer').append(ov); SHEET = ov; history.pushState({ sheet: 1, view: VIEW }, ''); return ov;
}
function closeSheet(silent) { if (SHEET) { SHEET.querySelectorAll('iframe').forEach(f => { f.src = 'about:blank'; f.remove(); }); SHEET.remove(); SHEET = null; } }
function moreSheet(c) {
  const it = c.lead, T = topicOf(it.topic);
  const mi = (icn, text, fn) => h('button', { class: 'mi', onclick: () => { history.back(); setTimeout(fn, 30); } }, ic(icn), text);
  sheet(it.title, label(it), h('div', { class: 'why' }, h('b', {}, 'Warum du das siehst'), h('ul', {}, reasons(c).map(r => h('li', {}, r)))),
    mi('up', 'Mehr Meldungen wie diese', () => rate(it, 'up', c.id)), mi('down', 'Weniger Meldungen wie diese', () => rate(it, 'down', c.id)),
    mi('plus', `Mehr zu „${T.n}“`, () => topicNudge(it.topic, 1)), mi('minus', `Weniger zu „${T.n}“`, () => topicNudge(it.topic, -1)),
    mi('ban', `${label(it)} ausblenden`, () => { setSource(it.sid, false); toast(`${label(it)} ausgeblendet`, 'Rückgängig', () => setSource(it.sid, true)); }),
    mi('bell', trackOf(c) ? 'Nicht mehr verfolgen' : 'Geschichte verfolgen', () => toggleTrack(c)),
    mi('share', 'Teilen', () => share(it)), mi('ext', 'Artikel öffnen', () => openArticle(it)));
}
/* Kurz zusammengefasst: aus den Teasern mehrerer Redaktionen die Sätze, die jeweils Neues beitragen (mit Quelle) */
function digest(c, max = 3) {
  const seenSrc = new Set(), known = new Set(), out = [];
  const sents = c.items.filter(i => i.summary && (CAT.get(i.sid) || {}).lang !== 'en').flatMap(i => i.summary.replace(/\s*(…|\.\.\.)$/, '').replace(/([.!?])\s+(?=[A-ZÄÖÜ„"])/g, '$1\u0001').split('\u0001')
    .filter(x => x.length >= 40 && x.length <= 260 && /[.!?]$/.test(x)).map(x => ({ it: i, x, t: toks(x) })));
  for (const w of c.lead._tok || toks(c.lead.title)) known.add(w);
  const core = sents.find(s => s.it === c.lead);   // Kern der Meldung: erster Satz der Hauptmeldung
  if (core) { out.push(core); seenSrc.add(core.it.source); for (const w of core.t) known.add(w); }
  while (out.length < max) { let best = null, bs = 0;
    for (const s of sents) { if (seenSrc.has(s.it.source)) continue; let n = 0; for (const w of s.t) if (!known.has(w)) n++;
      if (n > bs) { bs = n; best = s; } }
    if (!best || bs < 3) break; out.push(best); seenSrc.add(best.it.source); for (const w of best.t) known.add(w); }
  return out;
}
function coverageSheet(c) {
  const by = {}; for (const i of c.items) (by[i.source] = by[i.source] || []).push(i);
  const dg = digest(c);
  const countries = new Set(c.items.map(i => (CAT.get(i.sid) || {}).country).filter(Boolean));
  sheet('Vollständige Berichterstattung', `${c.items.length} Berichte aus ${Object.keys(by).length} Redaktionen` + (countries.size > 1 ? ` · ${[...countries].join(', ')}` : ''),
    h('button', { class: 'btn' + (trackOf(c) ? '' : ' pri'), style: 'margin:0 0 12px', onclick: () => { history.back(); setTimeout(() => toggleTrack(c), 30); } }, ic('bell'), trackOf(c) ? 'Nicht mehr verfolgen' : 'Verfolgen'),
    dg.length >= 2 ? h('div', { class: 'digest' }, h('b', {}, 'Kurz zusammengefasst'), h('ul', {}, dg.map(d => h('li', {}, d.x + ' ', h('span', { class: 'by' }, d.it.source))))) : null,
    c.items.slice().sort((a, b) => b.ts - a.ts).map(i => h('a', { class: 'cv', href: i.url, onclick: e => { e.preventDefault(); openArticle(i); } }, sbadge(i.source), h('div', { class: 'tx' }, h('b', {}, `${label(i)} · ${ago(i.ts)}${i.depth ? ' · Hintergrund' : ''}`), h('span', {}, i.title)))),
    h('p', { class: 'note', style: 'margin-top:12px' }, 'Tipp: Lies dieselbe Geschichte bei einer zweiten Redaktion. Unterschiede in Auswahl und Gewichtung schärfen den Blick.'));
}
function terms(it) { const words = it.title.replace(/[„“"‚‘’«»:;,!?()|]/g, ' ').split(/\s+/).filter(Boolean), out = [];
  const cap = w => /^[A-ZÄÖÜ]/.test(w), ok = w => w.length >= 4 && !STOP.has(w.toLowerCase()) && !/^\d/.test(w);
  for (let i = 0; i < words.length - 1; i++) if (cap(words[i]) && cap(words[i + 1]) && ok(words[i]) && ok(words[i + 1])) out.push(words[i] + ' ' + words[i + 1]);
  for (const w of words) { const c2 = w.replace(/^[-–]+|[-–.]+$/g, ''); if (ok(c2) && (cap(c2) || c2.length >= 9)) out.push(c2); }
  return [...new Set(out)].slice(0, 9); }
async function wiki(q, limit = 3) {
  const u = 'https://de.wikipedia.org/w/api.php?' + new URLSearchParams({ action: 'query', format: 'json', origin: '*', generator: 'search', gsrsearch: q, gsrlimit: String(limit),
    prop: 'extracts|pageimages|info', exintro: '1', explaintext: '1', exsentences: '3', exlimit: String(limit), piprop: 'thumbnail', pithumbsize: '160', inprop: 'url', redirects: '1' });
  const r = await fetch(u); if (!r.ok) throw new Error('http'); const j = await r.json();
  return Object.values((j.query && j.query.pages) || {}).sort((a, b) => (a.index || 0) - (b.index || 0)).map(p => ({ title: p.title, text: p.extract || '', img: (p.thumbnail || {}).source || '', url: p.fullurl || 'https://de.wikipedia.org/wiki/' + encodeURIComponent(p.title.replace(/ /g, '_')) }));
}
function wikiList(box, q, it, limit) {
  box.replaceChildren(h('p', { class: 'note' }, 'Suche bei Wikipedia …'));
  wiki(q, limit).then(res => {
    if (!res.length) { box.replaceChildren(h('p', { class: 'note' }, 'Dazu habe ich bei Wikipedia nichts gefunden.')); return; }
    box.replaceChildren(...res.map(p => { const im = p.img && S.ui.img ? h('img', { src: p.img, alt: '', loading: 'lazy', referrerpolicy: 'no-referrer' }) : null;
      return h('div', { class: 'wk', style: im ? '' : 'grid-template-columns:1fr' }, h('div', {}, h('b', {}, p.title), h('p', {}, p.text),
        h('div', { class: 'kacts' }, h('button', { class: 'lnk', onclick: () => openUrl(p.url) }, 'Ganzer Artikel'), h('button', { class: 'lnk', onclick: e => { addGloss({ title: p.title, text: p.text, url: p.url }); e.currentTarget.textContent = 'Gemerkt ✓'; e.currentTarget.disabled = true; } }, 'Merken'))), im); }));
    stat('look'); if (it) feedback(it, 'look');
  }).catch(() => box.replaceChildren(h('p', { class: 'note' }, 'Wikipedia ist gerade nicht erreichbar.')));
}
function lookup(q, it) { const box = h('div', {}); sheet(`„${q}“`, 'Aus Wikipedia', box); wikiList(box, q, it, 3); }
function contextSheet(c) {
  const it = c.lead, ts = terms(it), box = h('div', {}), q = ts.slice(0, 4).map(t => t.includes(' ') ? `"${t}"` : t).join(' OR ') || it.title;
  sheet('Hintergrund', it.title, ts.length ? [h('div', { class: 'kl' }, 'Begriff antippen'), h('div', { class: 'terms' }, ts.map(t => h('button', { onclick: () => wikiList(box, t, it, 2) }, t)))] : null,
    h('div', { class: 'kl' }, 'Passende Wikipedia-Artikel'), box,
    c.items && c.items.length > 1 ? h('button', { class: 'btn block', style: 'margin-top:14px', onclick: () => { history.back(); setTimeout(() => coverageSheet(c), 40); } }, ic('layers'), `Alle ${c.items.length} Berichte vergleichen`) : null);
  wikiList(box, q, it, 3);
}

/* ═════════════ Native Extras: Briefing-Erinnerung, Update, Farbleiste ═════════════ */
let APPINFO = null, UPDATE = null;
async function setNotify(on) {
  if (!NATIVE) return;
  if (on) { const p = await nat('LocalNotifications', 'requestPermissions'); if (p && p.display && p.display !== 'granted') { toast('Benachrichtigungen sind in den Android-Einstellungen aus'); S.ui.notify = false; save(); render(); return; }
    const [hh, mm] = S.ui.notifyAt.split(':').map(Number);
    await nat('LocalNotifications', 'cancel', { notifications: [{ id: 7001 }] });
    const r = await nat('LocalNotifications', 'schedule', { notifications: [{ id: 7001, title: 'Dein Briefing ist da', body: 'Die wichtigsten Geschichten für dich, ein Hintergrund und etwas Wissen. In fünf Minuten auf dem Laufenden.', schedule: { on: { hour: hh, minute: mm } } }] });
    S.ui.notify = r !== null; if (r !== null) toast(`Briefing täglich um ${S.ui.notifyAt} Uhr`);
  } else { await nat('LocalNotifications', 'cancel', { notifications: [{ id: 7001 }] }); S.ui.notify = false; }
  save(); render();
}
async function checkUpdate(manual) {
  try { if (NATIVE && !APPINFO) APPINFO = await nat('App', 'getInfo');
    const r = await fetch(BASE + 'app.json?t=' + Date.now(), { cache: 'no-store' }); const j = await r.json();
    const mine = APPINFO ? parseInt(APPINFO.build, 10) || 0 : 0;
    UPDATE = NATIVE && j.versionCode && mine && j.versionCode > mine ? j : null;
    if (manual === true || (manual && manual.type)) toast(UPDATE ? `Version ${j.versionName} ist verfügbar` : 'Die App ist aktuell');
    render();
  } catch (e) { if (manual) toast('Update-Prüfung gerade nicht möglich'); }
}
const ACCENTS = [['indigo', 'Indigo', '#4f46e5', '#9ea3ff'], ['ozean', 'Ozean', '#0369a1', '#5cbcf2'], ['smaragd', 'Smaragd', '#047857', '#4fd1a1'],
  ['bordeaux', 'Bordeaux', '#be123c', '#ff8aa0'], ['bernstein', 'Bernstein', '#a34a06', '#f5b14c'], ['graphit', 'Graphit', '#374151', '#c3cad6']];
function applyTheme() {
  const dark = S.ui.theme === 'dark' || (S.ui.theme === 'auto' && matchMedia('(prefers-color-scheme: dark)').matches);
  const root = document.documentElement;
  root.toggleAttribute('data-dark', dark); root.style.setProperty('--fs', S.ui.fs || 1);
  if (S.ui.accent && S.ui.accent !== 'indigo') root.setAttribute('data-accent', S.ui.accent); else root.removeAttribute('data-accent');
  if (S.ui.bg && S.ui.bg !== 'std') root.setAttribute('data-bg', S.ui.bg); else root.removeAttribute('data-bg');
  const bg = getComputedStyle(root).getPropertyValue('--bg').trim() || (dark ? '#1a1d2e' : '#f3f4f7');
  document.querySelectorAll('meta[name="theme-color"]').forEach(m => m.setAttribute('content', bg));
  if (NATIVE) { nat('StatusBar', 'setStyle', { style: dark ? 'DARK' : 'LIGHT' }); nat('StatusBar', 'setBackgroundColor', { color: bg }); }
}
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { if (S.ui.theme === 'auto') applyTheme(); });

/* Sichern und Wiederherstellen */
async function exportData() {
  const json = JSON.stringify(Object.assign({}, S, { pending: null }));
  if (NATIVE && plug('Share')) { await nat('Share', 'share', { title: 'Mein Feed Sicherung', text: json, dialogTitle: 'Sicherung speichern' }); return; }
  const a = h('a', { href: URL.createObjectURL(new Blob([json], { type: 'application/json' })), download: `mein-feed-sicherung-${today()}.json` }); document.body.append(a); a.click(); a.remove();
}
function importData() {
  const f = h('input', { type: 'file', accept: 'application/json,.json,text/plain', style: 'display:none', onchange: async e => {
    try { const o = JSON.parse(await e.target.files[0].text()); if (!o || o.v !== 3) throw 0; S = Object.assign(fresh(), o, { ui: Object.assign(fresh().ui, o.ui || {}) }); saveNow(); applyTheme(); if (D) prepare(D); render(); toast('Sicherung wiederhergestellt'); }
    catch (err) { toast('Diese Datei ist keine Mein-Feed-Sicherung'); } } });
  document.body.append(f); f.click(); setTimeout(() => f.remove(), 60000);
}

/* Lese-Pause: nach X Minuten am Stück ein freundlicher Hinweis */
let sessionStart = Date.now(), pauseShown = false;
setInterval(() => {
  if (!S.ui.pause || pauseShown || document.visibilityState !== 'visible' || !S.onboarded) return;
  if (Date.now() - sessionStart > S.ui.pause * 6e4) { pauseShown = true;
    sheet(`Du liest seit ${S.ui.pause} Minuten`, 'Eine gute Gelegenheit für eine Pause. Morgen gibt es ein neues Briefing.',
      h('div', { class: 'btns', style: 'margin-top:6px' }, h('button', { class: 'btn pri', onclick: () => { history.back(); go('foryou'); if (NATIVE) nat('App', 'minimizeApp'); } }, 'Für heute reicht’s'), h('button', { class: 'btn', onclick: () => history.back() }, 'Noch etwas lesen'))); }
}, 30000);

/* ═════════════ Navigation ═════════════ */
const NAV = [['foryou', 'Für dich', 'home'], ['head', 'Schlagzeilen', 'paper'], ['region', 'Bergstraße', 'pin'], ['learn', 'Wissen', 'bulb'], ['saved', 'Gemerkt', 'save']];
const SUB = { sources: 'profile', topics: 'profile', follow: 'profile', learned: 'profile', status: 'profile', search: null, profile: null };
function go(v, replace) { if (v === VIEW && !replace) { window.scrollTo({ top: 0, behavior: 'smooth' }); return; } VIEW = v; MORE = 0; haptic('LIGHT');
  if (replace) history.replaceState({ view: v }, ''); else history.pushState({ view: v }, ''); render(); window.scrollTo(0, 0); }
addEventListener('popstate', e => { if (SHEET) { closeSheet(); return; } const v = (e.state && e.state.view) || 'foryou'; if (v !== VIEW) { VIEW = v; MORE = 0; render(); window.scrollTo(0, 0); } });
function topbar() {
  const sub = VIEW in SUB;
  return [sub ? h('button', { class: 'ib', 'aria-label': 'Zurück', onclick: () => history.length > 1 ? history.back() : go('foryou') }, ic('back')) : null,
    h('div', { class: 'mark' + (sub ? ' sub' : '') }, sub ? null : h('span', { class: 'logo' }, ic('logo')), h('span', {}, sub ? ({ search: 'Suche', profile: 'Dein Feed', sources: 'Quellen', topics: 'Themen', follow: 'Ich folge', learned: 'Gelernt', status: 'Abruf-Status' })[VIEW] : 'Mein Feed')),
    h('button', { class: 'ib', 'aria-label': 'Suchen', onclick: () => go('search') }, ic('search')),
    h('button', { class: 'ib', 'aria-label': 'Aktualisieren', onclick: () => refresh(true) }, ic('refresh')),
    h('button', { class: 'ib', 'aria-label': 'Dein Feed und Einstellungen', onclick: () => go('profile') }, h('span', { class: 'avatar' }, ic('user')), UPDATE ? h('span', { class: 'dot' }) : null)];
}
function render() {
  const y = window.scrollY, onb = !S.onboarded;
  document.getElementById('top').style.display = onb ? 'none' : ''; document.getElementById('navbar').style.display = onb ? 'none' : '';
  if (!onb) {
    document.getElementById('topbar').replaceChildren(...topbar().filter(Boolean));
    document.getElementById('nav').replaceChildren(...NAV.map(([k, l, icn]) => h('button', { class: 'nb' + (VIEW === k ? ' on' : ''), 'aria-current': VIEW === k ? 'page' : null, onclick: () => go(k) },
      h('span', { class: 'pill' }, ic(icn)), l, k === 'learn' && dueGloss() ? h('span', { class: 'badge-n' }, '1') : k === 'saved' && S.saved.length ? null : null)));
  }
  if (OBS) OBS.disconnect();
  let v;
  if (onb) v = vOnboarding();
  else if (!D) v = loadErr ? emptyView() : skeleton();
  else v = ({ foryou: vForYou, head: vHead, region: vRegion, learn: vLearn, saved: vSaved, search: vSearch, profile: vProfile, sources: vSources, topics: vTopics, follow: vFollow, learned: vLearned, status: vStatus }[VIEW] || vForYou)();
  document.getElementById('main').replaceChildren(...[].concat(v).flat(Infinity).filter(Boolean));
  window.scrollTo(0, y);
}
addEventListener('scroll', () => document.getElementById('top').classList.toggle('scrolled', window.scrollY > 8), { passive: true });

/* ═════════════ Laden und Aktualisieren ═════════════ */
let pending = null;
async function refresh(manual) {
  const ptr = document.querySelector('.ptr'); if (ptr) ptr.classList.add('spin');
  try {
    const r = await fetch(BASE + 'feed.json?t=' + Date.now(), { cache: 'no-store' }); if (!r.ok) throw new Error('http ' + r.status);
    const j = await r.json(); if (!j.items || !j.items.length) throw new Error('leer'); loadedAt = Date.now();
    try { localStorage.setItem(CACHE, JSON.stringify(j)); } catch (e) {}
    const changed = !D || j.updated !== D.updated;
    if (!changed) { if (manual) toast('Du bist auf dem neuesten Stand'); return; }
    if (manual || !D || !S.onboarded || (window.scrollY < 80 && Date.now() - bootAt < 5000)) { prepare(j); loadErr = false; render(); if (manual) { window.scrollTo(0, 0); toast('Aktualisiert'); } }
    else { pending = j; newPill(); }
  } catch (e) { if (!D) { loadErr = true; render(); } else if (manual) toast('Keine Verbindung. Du siehst den letzten Stand.'); }
  finally { if (ptr) ptr.remove(); }
}
/* Neue Oberfläche übernehmen: Die App bleibt auf dem Handy oft tagelang im Speicher und würde sonst die alte behalten */
async function checkShell() {
  if (!/^[0-9a-f]{8}$/.test(BUILD)) return;
  try {
    const j = await (await fetch(BASE + 'app.json?t=' + Date.now(), { cache: 'no-store' })).json(), b = j.build;
    if (!b || b === BUILD || sessionStorage.getItem('mf-shell') === b) return;   // je Version höchstens ein Versuch
    const go = () => { sessionStorage.setItem('mf-shell', b); flushSkips(); saveNow(); location.replace(location.pathname + '?b=' + b); };
    if (!SHEET && S.onboarded && window.scrollY < 300) go(); else toast('Neue Version der App ist da', 'Laden', go);
  } catch (e) {}
}
function newPill() { document.querySelectorAll('.newpill').forEach(x => x.remove());
  const p = h('button', { class: 'newpill', onclick: () => { p.remove(); if (pending) { flushSkips(); prepare(pending); pending = null; render(); window.scrollTo({ top: 0, behavior: 'smooth' }); } } }, ic('refresh'), 'Neue Meldungen');
  document.getElementById('layer').append(p); }
/* Zum Aktualisieren nach unten ziehen */
(() => { let y0 = null, dy = 0, el = null;
  addEventListener('touchstart', e => { y0 = window.scrollY <= 0 && !SHEET && S.onboarded ? e.touches[0].clientY : null; dy = 0; }, { passive: true });
  addEventListener('touchmove', e => { if (y0 == null) return; dy = e.touches[0].clientY - y0;
    if (dy > 10) { if (!el) { el = h('div', { class: 'ptr' }, ic('refresh')); document.getElementById('layer').append(el); } el.style.transform = `translate(-50%,${Math.min(70, dy / 2) - 70}px) rotate(${dy * 2}deg)`; } }, { passive: true });
  addEventListener('touchend', () => { if (el) { if (dy > 120) { el.style.transform = 'translate(-50%,0)'; refresh(true); } else el.remove(); el = null; } y0 = null; }); })();

document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'hidden') { flushSkips(); if (!S.pending) S.lastVisit = Date.now(); saveNow(); }
  else { returned(); decay(); if (Date.now() - sessionStart > 30 * 6e4) { sessionStart = Date.now(); pauseShown = false; }
    if (Date.now() - loadedAt > 10 * 6e4) refresh(false); else render();
    checkShell(); }
});

/* ═════════════ Start ═════════════ */
{ // Kurzbefehle vom Startbildschirm (manifest.json → shortcuts): ./?v=region usw.
  const v = new URLSearchParams(location.search).get('v');
  history.replaceState({ view: 'foryou' }, '', location.pathname);
  if (v && v !== 'foryou' && /^(head|region|learn|saved|search|profile|sources|topics|follow|learned|status)$/.test(v)) { VIEW = v; history.pushState({ view: v }, '', location.pathname); }
}
addEventListener('beforeinstallprompt', e => { e.preventDefault(); INSTALL = e; if (VIEW === 'profile') render(); });
addEventListener('appinstalled', () => { INSTALL = null; toast('Installiert – Mein Feed liegt jetzt auf dem Startbildschirm'); });
applyTheme(); decay();
if (S.pending && Date.now() - S.pending.at > 3600e3) S.pending = null;
try { const c = localStorage.getItem(CACHE); if (c) prepare(JSON.parse(c)); } catch (e) {}
render();
refresh(false); checkShell();
if (NATIVE) {
  nat('SplashScreen', 'hide');
  const B = plug('Browser'); if (B) try { B.addListener('browserFinished', () => { returned(); render(); }); } catch (e) {}
  const A = plug('App'); if (A) try { A.addListener('backButton', () => { if (SHEET || VIEW !== 'foryou') history.back(); else nat('App', 'minimizeApp'); }); A.addListener('resume', () => { returned(); }); } catch (e) {}
  setTimeout(() => checkUpdate(false), 2500);
  if ('serviceWorker' in navigator) navigator.serviceWorker.getRegistrations().then(rs => rs.forEach(r => r.unregister())).catch(() => {});
} else if ('serviceWorker' in navigator && location.protocol === 'https:') navigator.serviceWorker.register('sw.js').catch(() => {});
window.__mf = { get S() { return S; }, get VIEW() { return VIEW; }, reasons, decay, digest, reset() { RANK = null; SAM = { t: {}, s: {} }; }, go, render, rank, feedback, prepare, get ITEMS() { return ITEMS; }, get VIDS() { return VIDS; }, get BYID() { return BYID; }, toggleTrack, trackNews };   // für Tests
})();
