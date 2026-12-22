#!/usr/bin/env python3
"""Rauchtest der Web-App: öffnet jede Ansicht in Chrome (headless) mit Testdaten und meldet JavaScript-Fehler.
Aufruf: python3 tools/test_app.py [--shots ORDNER]   (Exit-Code 0 = keine Fehler)"""
import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SHOTS = sys.argv[sys.argv.index("--shots") + 1] if "--shots" in sys.argv else ""
CHROME = next((c for c in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser") if shutil.which(c)), None)


def testfeed():
    now = int(time.time() * 1000)
    conf = json.load(open(os.path.join(ROOT, "sources.json"), encoding="utf-8"))
    sources = [{k: v for k, v in s.items() if k not in ("feeds", "site", "domains", "per_feed", "fixed_topic")} for s in conf["sources"]]
    on = [s for s in sources if s.get("on") and s.get("kind") != "video"]
    vsrc = [s for s in sources if s.get("on") and s.get("kind") == "video"]
    topics = ["politik", "welt", "wirtschaft", "tech", "wissen", "sport", "kultur", "panorama", "region", "amateur"]
    items = []
    for n in range(60):
        s = on[n % len(on)]
        t = "amateur" if s["id"] in ("ba", "fupa") else topics[n % len(topics)]
        items.append({"id": "i%d" % n, "sid": s["id"], "source": s["name"], "sec": s.get("section", ""), "domain": "example.org", "topic": t,
                      "league": "kol" if t == "amateur" else "", "kind": "local" if t == "amateur" else "news",
                      "title": "Testmeldung %d über %s mit einer etwas längeren Überschrift" % (n, t), "summary": "Kurzer Teaser zur Meldung %d." % n,
                      "url": "https://example.org/%d" % n, "img": "" if n % 3 else "data:image/gif;base64,R0lGODlhAQABAAAAACw=", "ts": now - n * 1800000,
                      "depth": n % 7 == 0, "cluster": "c%d" % (n // 2 if n < 10 else n)})
    for n in range(18):  # Kurzvideos der Video-Quellen (Kanäle), je Kanal ein festes Thema
        s = vsrc[n % len(vsrc)]
        items.append({"id": "v%d" % n, "sid": s["id"], "source": s["name"], "sec": "", "domain": "youtube.com", "topic": s.get("topic", "politik"), "league": "", "kind": "video",
                      "title": "Testvideo %d von %s" % (n, s["name"]), "summary": "Kurzer Videotext %d." % n, "vid": "TESTVID%04d" % n, "short": n % 3 == 0,
                      "url": "https://www.youtube.com/watch?v=TESTVID%04d" % n, "img": "", "ts": now - n * 3600000, "depth": False, "cluster": "v%d" % n})
    football = [{"id": "kol", "name": "Kreisoberliga Bergstraße", "short": "Kreisoberliga", "ok": True, "md_results": 17, "md_next": 18, "url": "https://example.org",
                 "results": [{"d": "29.11.2026 14:30", "h": "VfL Birkenau", "g": "SSG Einhausen", "s": "3:4"}],
                 "next": [{"d": "28.02.2027 14:30", "h": "FSV Rimbach", "g": "FC Bensheim", "s": ""}],
                 "catchup": [{"d": "12.12.2026 14:00", "h": "TSV Aschbach", "g": "SG Reichenbach", "s": "", "md": 11}],
                 "table": [{"p": i + 1, "t": t, "sp": 16, "s": 0, "u": 0, "n": 0, "tore": "", "diff": 10 - i, "pkt": 30 - i} for i, t in enumerate(["VfL Birkenau", "SG Reichenbach", "SSG Einhausen", "FSV Rimbach", "FC Bensheim", "TSV Aschbach", "Unter-Abtst."])]},
                {"id": "kla", "name": "Kreisliga A Bergstraße", "short": "Kreisliga A", "ok": None, "results": [], "next": [], "table": []}]
    knowledge = [{"type": "tfa", "kicker": "Artikel des Tages", "title": "Kloster Lorsch", "text": "Ehemalige Abtei an der Bergstraße.", "url": "https://example.org", "img": ""},
                 {"type": "wusstest", "kicker": "Schon gewusst?", "title": "Melibokus", "text": "Höchster Berg der hessischen Bergstraße.", "url": "https://example.org", "img": ""},
                 {"type": "heute", "kicker": "Heute vor 50 Jahren", "title": "Ereignis", "text": "1976: Ein Ereignis.", "url": "https://example.org", "img": ""},
                 {"type": "gefragt", "kicker": "Gerade viel nachgeschlagen", "title": "Was Deutschland liest", "list": [{"title": "A", "desc": "B", "url": "https://example.org"}], "url": "https://example.org"}]
    return {"v": 2, "updated": now, "items": items, "football": football, "knowledge": knowledge,
            "leagues": [{"id": l["id"], "name": l["name"], "short": l["short"]} for l in conf["leagues"]],
            "categories": conf["categories"], "sources": sources, "status": [{"id": "tagesschau", "name": "tagesschau", "ok": True, "n": 20}]}


DRIVER = """
<script>
window.__err=[];addEventListener('error',e=>__err.push(e.message+' @'+e.lineno));
addEventListener('unhandledrejection',e=>__err.push('promise: '+(e.reason&&e.reason.message||e.reason)));
localStorage.clear();localStorage.setItem('meinfeed-v3',JSON.stringify(%s));
</script>"""
LEARN = """<script>
// Lernt der Feed? Daumen hoch für Technik, runter für Sport, dann Rangfolge, Begründung, Ausblenden und Vergessen prüfen.
setTimeout(()=>{const F=[];try{
  const m=__mf, pos=t=>{const r=m.rank().byScore, i=r.map((c,k)=>c.lead.topic===t?k:-1).filter(k=>k>=0);return i.reduce((a,b)=>a+b,0)/i.length;};
  const tech=m.ITEMS.filter(i=>i.topic==='tech'), sport=m.ITEMS.filter(i=>i.topic==='sport');
  if(!tech.length||!sport.length)F.push('keine Testdaten');
  const b={tech:pos('tech'),sport:pos('sport')};
  for(let r=0;r<4;r++){for(const it of tech)m.feedback(it,'up');for(const it of sport)m.feedback(it,'down');}
  m.reset();const a={tech:pos('tech'),sport:pos('sport')};
  if(!(a.tech<b.tech))F.push('Technik nicht nach oben ('+b.tech.toFixed(1)+' → '+a.tech.toFixed(1)+')');
  if(!(a.sport>b.sport))F.push('Sport nicht nach unten ('+b.sport.toFixed(1)+' → '+a.sport.toFixed(1)+')');
  const A=m.S.t.tech, B=m.S.t.sport;
  if(!(A.a/(A.a+A.b)>.8))F.push('Technik-Gewicht zu klein');
  if(!(B.a/(B.a+B.b)<.3))F.push('Sport-Gewicht zu groß');
  const c=m.rank().byScore.find(c=>c.lead.topic==='tech'), why=m.reasons(c);
  if(!why.some(w=>w.startsWith('Du liest oft')))F.push('Begründung fehlt: '+why.join(' / '));
  const first=m.rank().byScore[0];m.S.rated[first.lead.id]='down';m.reset();
  if(m.rank().byScore.some(x=>x.id===first.id))F.push('Daumen runter blendet nicht aus');
  const t0=A.a;m.S.lastDecay=new Date(Date.now()-10*864e5).toISOString().slice(0,10);m.decay();
  if(!(m.S.t.tech.a<t0&&m.S.t.tech.a>1))F.push('Vergessen wirkt nicht ('+t0.toFixed(2)+' → '+m.S.t.tech.a.toFixed(2)+')');
  // Kurz zusammengefasst: neue Sätze aus verschiedenen Redaktionen, Wiederholungen fallen weg
  const mk=(src,sum)=>({source:src,sid:'x',title:'Bundestag beschließt den Haushalt für das kommende Jahr',summary:sum});
  const L=mk('A','Der Bundestag hat den Haushalt für das kommende Jahr mit knapper Mehrheit beschlossen. Die Opposition stimmte geschlossen dagegen.');
  const cl={lead:L,items:[L,mk('B','Der Bundestag hat den Haushalt für das kommende Jahr mit knapper Mehrheit beschlossen.'),
    mk('C','Ökonomen warnen vor steigenden Zinslasten, weil die Neuverschuldung deutlich wächst. Der Finanzminister verteidigt die Pläne.'),mk('D','Kurz.')]};
  const dg=m.digest(cl);
  if(dg.length!==2||dg[0].it.source!=='A'||dg[1].it.source!=='C')F.push('Zusammenfassung: '+JSON.stringify(dg.map(d=>d.it.source+': '+d.x)));
  // Sanftes Ende: nach viel Nachladen kein Einladen zum Weiterscrollen mehr
  m.go('foryou');for(let i=0;i<3;i++){const b=[...document.querySelectorAll('.done .btn')].find(x=>/Weitere|Trotzdem/.test(x.textContent));if(b)b.click();}
  if(!/Für heute fertig/.test(document.querySelector('.done h3').textContent))F.push('kein „Für heute fertig“');
  var info='Technik Platz '+b.tech.toFixed(1)+' → '+a.tech.toFixed(1)+', Sport '+b.sport.toFixed(1)+' → '+a.sport.toFixed(1);
}catch(e){F.push('Treiber: '+e.message);}
document.title=(__err.length||F.length)?'FEHLER '+__err.concat(F).join(' | '):'OK Lernen: '+info;},1200);
</script>"""
FARBEN = """<script>
setTimeout(()=>{const F=[];try{
  const r=document.documentElement, v=n=>getComputedStyle(r).getPropertyValue(n).trim();
  if(v('--brand')!=='#5cbcf2')F.push('Akzent dunkel/ozean: '+v('--brand'));
  if(v('--bg')!=='#000')F.push('Hintergrund schwarz: '+v('--bg'));
  if(document.querySelector('meta[name="theme-color"]').content!=='#000')F.push('theme-color: '+document.querySelector('meta[name="theme-color"]').content);
  __mf.go('profile');
  if(document.querySelectorAll('.swatch[role="radio"]').length!==6)F.push('Farbknöpfe fehlen');
  const sw=[...document.querySelectorAll('.swatch')].find(b=>b.getAttribute('aria-label')==='Bernstein');sw.click();
  if(r.getAttribute('data-accent')!=='bernstein'||v('--brand')!=='#f5b14c')F.push('Klick Bernstein: '+v('--brand'));
  [...document.querySelectorAll('.swatch')].find(b=>b.getAttribute('aria-label')==='Indigo').click();
  if(r.hasAttribute('data-accent')||v('--brand')!=='#9ea3ff')F.push('Zurück zu Indigo: '+v('--brand'));
}catch(e){F.push('Treiber: '+e.message);}
document.title=(__err.length||F.length)?'FEHLER '+__err.concat(F).join(' | '):'OK Farben';},1200);
</script>"""
VIDEOS = """<script>
setTimeout(()=>{const F=[];try{
  const m=__mf, q=s=>document.querySelectorAll(s);
  m.go('foryou');
  if(q('.vcard').length<3)F.push('Startseite: zu wenige Videokarten ('+q('.vcard').length+')');
  if(q('.vcard').length>8)F.push('Startseite: mehr als 8 Videokarten');
  if(m.ITEMS.some(i=>i.kind==='video'))F.push('Videos im Nachrichtenstrom');
  if([...q('.story .hl')].some(e=>/Testvideo/.test(e.textContent)))F.push('Video im Briefing/Nachrichtenstrom');
  if([...q('.sec h2')].some(e=>/Klüger in 2 Minuten/.test(e.textContent)))F.push('„Klüger in 2 Minuten“ noch da');
  if(q('iframe').length)F.push('Player läuft schon vor dem Antippen');
  const gr=new Set([...q('.vcard .vthumb')].map(e=>e.offsetWidth+'x'+e.offsetHeight));if(gr.size!==1)F.push('Videokarten verschieden groß: '+[...gr].join(', '));
  const first=q('.vcard')[0];first.click();
  const fr=q('#layer iframe');
  if(fr.length!==1||!/youtube-nocookie\\.com\\/embed\\/TESTVID/.test(fr[0].src)||!/autoplay=1/.test(fr[0].src))F.push('Sheet ohne Player: '+fr.length);
  if(![...q('#layer .btn')].some(b=>/Bei YouTube öffnen/.test(b.textContent)))F.push('Knopf „Bei YouTube öffnen“ fehlt');
  const id=first&&m.VIDS.find(v=>fr[0].src.includes(v.vid)).id;
  if(!m.S.read[id])F.push('Video zählt nicht als gelesen');
  q('#layer .vacts .ab')[0].click();
  if(m.S.rated[id]!=='up')F.push('Daumen hoch wirkt nicht');
  history.back();
  setTimeout(()=>{try{
    if(q('iframe').length)F.push('iframe nach Schließen noch da');
    m.go('learn');
    const rows=q('.vrow').length, chips=[...q('.chips .chip')].filter(c=>/Alle|Politik|Sport|Wissen|Region/.test(c.textContent)).length;
    const g2=new Set([...q('.vrow .vthumb')].map(e=>e.offsetWidth+'x'+e.offsetHeight));if(g2.size!==1)F.push('Videoliste verschieden groß: '+[...g2].join(', '));
    if(rows<5)F.push('Wissen: zu wenige Videos ('+rows+')');
    if(chips<3)F.push('Wissen: Filter fehlen');
    const sp=[...q('.chips .chip')].find(c=>c.textContent==='Sport');if(sp){sp.click();if(![...q('.vrow')].every(r=>/Sportschau/.test(r.textContent))||!q('.vrow').length)F.push('Themenfilter Sport');}
    if(!/Videos/.test(q('.sec h2')[0].textContent))F.push('„Videos“ nicht ganz oben im Wissen-Tab');
  }catch(e){F.push('Treiber2: '+e.message);}
  document.title=(__err.length||F.length)?'FEHLER '+__err.concat(F).join(' | '):'OK Videos';},400);
}catch(e){F.push('Treiber: '+e.message);document.title='FEHLER '+__err.concat(F).join(' | ');}},1200);
</script>"""
TRACK = """<script>
setTimeout(()=>{const F=[];try{
  const m=__mf,q=s=>document.querySelectorAll(s);
  const c=m.rank().byScore.find(c=>c.lead.topic==='tech'), lead=c.lead;
  m.toggleTrack(c);
  if(m.S.track.length!==1)F.push('Verfolgen speichert nicht');
  const tr=m.S.track[0]; if(tr.toks.length>8||!tr.seen.includes(lead.id))F.push('Verfolgen-Eintrag falsch');
  m.go('foryou');
  if(q('.trk').length)F.push('Abschnitt ohne neue Meldung sichtbar');
  const toks=[...tr.toks].slice(0,4).join(' ');
  const it={id:'neu1',sid:lead.sid,source:lead.source,sec:'',domain:'example.org',topic:'tech',league:'',kind:'news',title:'Neu: '+toks+' mit Folgen',summary:'x',url:'https://example.org/neu1',img:'',ts:Date.now()+60000,depth:false,cluster:'neu1'};
  const d=JSON.parse(JSON.stringify({v:2,updated:Date.now(),items:m.ITEMS.map(i=>({id:i.id,sid:i.sid,source:i.source,sec:i.sec||'',domain:i.domain,topic:i.topic,league:i.league||'',kind:i.kind,title:i.title,summary:i.summary||'',url:i.url,img:'',ts:i.ts,depth:!!i.depth,cluster:i.cluster})).concat([it]),football:[],knowledge:[],leagues:[],categories:[],sources:[]}));
  m.prepare(d); m.render();
  var dbg='tn='+m.trackNews().length+' tr='+JSON.stringify(m.S.track[0].toks)+' hit='+m.ITEMS.some(i=>i.id==='neu1');
  if(!q('.trk').length)F.push('Abschnitt fehlt '+dbg);
  else if(!/Neu: /.test(q('.trk .hl')[0].textContent))F.push('falsche Meldung im Abschnitt');
  m.S.read['neu1']=Date.now(); if(m.trackNews().length)F.push('Gelesene Meldung bleibt im Abschnitt');
  m.toggleTrack(c); if(m.S.track.length)F.push('Nicht mehr verfolgen wirkt nicht');
}catch(e){F.push('Treiber: '+e.message);}
document.title=(__err.length||F.length)?'FEHLER '+__err.concat(F).join(' | '):'OK Verfolgen';},1200);
</script>"""
SEED = "<script>let __s=42;Math.random=()=>(__s=(__s*1103515245+12345)%2147483648)/2147483648;</script>"

STEPS = """<script>
const views=['foryou','head','region','learn','saved','search','profile','sources','topics','follow','learned','status'];
let k=0;const done=[];
function step(){
  try{
    if(k<views.length){__mf.go(views[k]);done.push(views[k]+':'+document.querySelectorAll('#main *').length);k++;setTimeout(step,250);return;}
    __mf.go('foryou');
    const more=document.querySelector('.story [aria-label="Weitere Optionen"]');if(more)more.click();
    history.back();
    const up=document.querySelector('.story [aria-label="Mehr davon"]');if(up)up.click();
  }catch(e){__err.push('Treiber: '+e.message);}
  setTimeout(()=>{document.title=(__err.length?'FEHLER '+__err.join(' | '):'OK '+done.join(' '));},300);
}
setTimeout(step,900);
</script>"""


def main():
    if not CHROME:
        print("Kein Chrome gefunden, Test übersprungen")
        return 0
    tmp = tempfile.mkdtemp(prefix="mf-app-")
    shutil.copytree(os.path.join(ROOT, "docs"), tmp, dirs_exist_ok=True)
    json.dump(testfeed(), open(os.path.join(tmp, "feed.json"), "w", encoding="utf-8"), ensure_ascii=False)
    json.dump({"versionCode": 0, "build": "bbbbbbbb"}, open(os.path.join(tmp, "app.json"), "w"))
    js = open(os.path.join(tmp, "app.js"), encoding="utf-8").read()
    open(os.path.join(tmp, "app_alt.js"), "w", encoding="utf-8").write(js.replace("__BUILD__", "aaaaaaaa"))
    page = open(os.path.join(tmp, "index.html"), encoding="utf-8").read()
    cases = {"einfuehrung": {"v": 3}, "app": {"v": 3, "onboarded": True}, "dunkel": {"v": 3, "onboarded": True, "ui": {"theme": "dark", "img": True, "fs": 1.1, "pause": 20}},
             "kurzbefehl": {"v": 3, "onboarded": True, "_query": "?v=region"},
             "farben": {"v": 3, "onboarded": True, "_farben": True, "ui": {"theme": "dark", "accent": "ozean", "bg": "schwarz", "img": True, "fs": 1, "pause": 20}},
             "videos": {"v": 3, "onboarded": True, "_videos": True, "ui": {"theme": "light", "img": False, "fs": 1, "pause": 0}},
             "version": {"v": 3, "onboarded": True, "_version": True},
             "verfolgen": {"v": 3, "onboarded": True, "_track": True},
             "lernen": {"v": 3, "onboarded": True, "_learn": True}}
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=tmp))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port, failed = srv.server_address[1], 0
    for name, state in cases.items():
        html = page.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + DRIVER % json.dumps(state), 1)
        if state.get("_learn"):  # Zufall fest, damit das Thompson-Sampling wiederholbar ist
            html = html.replace("</title>", "</title>" + SEED, 1).replace("</body>", LEARN + "</body>")
        elif state.get("_version"):  # alte Oberfläche im Speicher: lädt genau einmal neu, keine Schleife
            html = html.replace("app.js?v=__BUILD__", "app_alt.js").replace("</body>", """<script>
const n=+(sessionStorage.n||0)+1;sessionStorage.n=n;
setTimeout(()=>{document.title=!__err.length&&n===2?'OK Neue Version einmal geladen':'FEHLER Ladevorgänge: '+n+' '+__err.join(' | ');},3000)</script></body>""")
        elif state.get("_track"):  # Geschichte verfolgen: neue passende Meldung erscheint oben
            html = html.replace("</body>", TRACK + "</body>")
        elif state.get("_videos"):  # Videoreihe, Player erst nach Tippen, iframe weg nach Schließen
            html = html.replace("</body>", VIDEOS + "</body>")
        elif state.get("_farben"):  # Akzentfarbe und Hintergrund gesetzt, ohne Aufblitzen und nach applyTheme
            html = html.replace("</body>", FARBEN + "</body>")
        elif state.get("_query"):  # Start über einen Kurzbefehl des Startbildschirms
            html = html.replace("</body>", "<script>setTimeout(()=>{const v=__mf.VIEW;document.title=__err.length?'FEHLER '+__err.join(' | '):(v==='region'&&history.state.view==='region'?'OK Kurzbefehl öffnet '+v:'FEHLER Ansicht '+v);},1500)</script></body>")
        else:
            html = html.replace("</body>", (STEPS if state.get("onboarded") else "<script>setTimeout(()=>{document.title=__err.length?'FEHLER '+__err.join(' | '):'OK Einführung';},1500)</script>") + "</body>")
        open(os.path.join(tmp, "t_%s.html" % name), "w", encoding="utf-8").write(html)
        url = "http://127.0.0.1:%d/t_%s.html%s" % (port, name, state.get("_query", ""))
        args = [CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--window-size=412,915", "--virtual-time-budget=15000"]
        out = subprocess.run(args + ["--dump-dom", url], capture_output=True, text=True, timeout=120).stdout
        title = out.split("<title>", 1)[-1].split("</title>", 1)[0] if "<title>" in out else "keine Ausgabe"
        ok = title.startswith("OK")
        failed += not ok
        print(("ok   " if ok else "FEHL ") + name + ": " + title[:400])
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            subprocess.run(args + ["--screenshot=%s/%s.png" % (SHOTS, name), url], capture_output=True, timeout=120)
    srv.shutdown()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
