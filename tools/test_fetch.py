#!/usr/bin/env python3
"""Tests für fetch.py. Startet einen lokalen Testserver mit nachgebauten Feeds und Seiten.
Aufruf: python3 tools/test_fetch.py   (Exit-Code 0 = alles grün)"""
import http.server
import json
import os
import re
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
for k in ("http_proxy", "HTTP_PROXY", "https_proxy", "HTTPS_PROXY"):
    os.environ.pop(k, None)
os.environ["no_proxy"] = os.environ["NO_PROXY"] = "127.0.0.1,localhost"
import fetch  # noqa: E402

NOW = datetime.now(timezone.utc)
rfc = lambda h: (NOW - timedelta(hours=h)).strftime("%a, %d %b %Y %H:%M:%S +0000")  # noqa: E731
iso = lambda h: (NOW - timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
DIR = tempfile.mkdtemp(prefix="mf-test-")
PORT = 0
B = ""


def write(name, text):
    path = os.path.join(DIR, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def hs_page(md, played):
    fx = [("02.08.2026 15:00", "VfL Birkenau", "SSG Einhausen", "6:1"), ("", "U. -Flockenbach II", "Alem. Groß-Rohr.", "0:3"),
          ("02.08.2026 15:30", "Eintr. Bürstadt", "TSV Aschbach", "1:1"), ("", "FSV Rimbach", "FC Bensheim", "2:2")]
    rows = "".join("<tr>%s<td><span>%s</span>:<span>%s</span></td><td><a>%s</a></td></tr>" % (
        "<td rowspan=2>%s</td>" % d if d else "", h, g, s if played else "-:-") for d, h, g, s in fx)
    tab = "".join("<tr><td>%d</td><td><a>%s</a></td><td>3</td><td>%d</td><td>0</td><td>%d</td><td>%d:%d</td><td>%d</td><td>%d</td></tr>"
                  % (i, t, w, 3 - w, 9 - i, i, 9 - 2 * i, w * 3) for i, (t, w) in
                  enumerate([("VfL Birkenau", 3), ("SG Reichenbach", 2), ("SSG Einhausen", 2), ("FSV Rimbach", 1), ("FC Bensheim", 1), ("Lindenf/Winter.", 1), ("TSV Aschbach", 0), ("Unter-Abtst.", 0)], 1))
    return ("<html><head><script>var x='<td>1</td>';</script></head><body><h1>Kreisoberliga Bergstraße 2026/2027</h1>"
            "<h2>Spielplan Kreisoberliga Bergstraße: %d. Spieltag</h2><table><tr><th>Datum</th><th>Heim/Gast</th><th>Erg</th></tr>%s</table>"
            "<table><tr><th>Platz</th><th>Verein</th></tr>%s</table></body></html>" % (md, rows, tab))


def fixtures():
    write("rss2.xml", f'''<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:media="http://search.yahoo.com/mrss/"><channel>
<item><title>Bundestag beschließt Haushalt 2027</title><link>{B}/inland/haushalt.html?utm_source=rss</link><description>Nach langer Debatte hat der Bundestag den Etat verabschiedet.</description><pubDate>{rfc(2)}</pubDate><content:encoded><![CDATA[<p><img src="{B}/img/a.jpg"/>Text</p>]]></content:encoded></item>
<item><title>Neue KI-Chips von Nvidia</title><link>{B}/netzwelt/nvidia.html</link><description>Nvidia stellt neue Chips vor.</description><pubDate>{rfc(3)}</pubDate><media:content url="{B}/img/small.jpg" medium="image" width="200"/><media:content url="{B}/img/big.jpg" medium="image" width="1200"/></item>
<item><title>Waffenruhe in Nahost: Was bedeutet das?</title><link>{B}/ausland/nahost.html</link><description>Fragen und Antworten.</description><pubDate>{rfc(5)}</pubDate></item>
<item><title>Uralte Meldung</title><link>{B}/alt.html</link><pubDate>{rfc(500)}</pubDate></item></channel></rss>''')
    write("rss2b.xml", f'''<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>Haushalt 2027: Bundestag beschließt Etat nach langer Debatte</title><link>{B}/politik/etat.html</link><description>Der Bundestag hat den Haushalt beschlossen.</description><pubDate>{rfc(1)}</pubDate><enclosure url="{B}/img/b.jpg" type="image/jpeg" length="1"/></item></channel></rss>''')
    write("youtube.xml", """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/" xmlns="http://www.w3.org/2005/Atom">
 <title>Testkanal</title>
 <entry><id>yt:video:AAAAAAAAAAA</id><yt:videoId>AAAAAAAAAAA</yt:videoId><yt:channelId>UCxxxxxxxxxxxxxxxxxxxxxx</yt:channelId>
  <title>Wie funktioniert der Haushalt?</title><link rel="alternate" href="https://www.youtube.com/watch?v=AAAAAAAAAAA"/>
  <published>%s</published><updated>%s</updated>
  <media:group><media:title>Wie funktioniert der Haushalt?</media:title>
   <media:content url="https://www.youtube.com/v/AAAAAAAAAAA?version=3" type="application/x-shockwave-flash" width="640" height="390"/>
   <media:thumbnail url="https://i1.ytimg.com/vi/AAAAAAAAAAA/hqdefault.jpg" width="480" height="360"/>
   <media:description>Der Bundestag beschließt den Haushalt. Hier die wichtigsten Punkte kurz erklärt.
Mehr Infos: https://example.org/haushalt
Abonniere unseren Kanal!
#haushalt #bundestag</media:description></media:group></entry>
 <entry><id>yt:video:BBBBBBBBBBB</id><yt:videoId>BBBBBBBBBBB</yt:videoId>
  <title>Kurz erklärt: Zinsen #shorts</title><link rel="alternate" href="https://www.youtube.com/shorts/BBBBBBBBBBB"/>
  <published>%s</published>
  <media:group><media:thumbnail url="https://i2.ytimg.com/vi/BBBBBBBBBBB/hqdefault.jpg" width="480" height="360"/>
   <media:description>Zinsen einfach erklärt www.example.org #shorts</media:description></media:group></entry>
 <entry><id>yt:video:CCCCCCCCCCC</id><yt:videoId>CCCCCCCCCCC</yt:videoId>
  <title>Altes Video</title><link rel="alternate" href="https://www.youtube.com/watch?v=CCCCCCCCCCC"/>
  <published>%s</published>
  <media:group><media:description>Zu alt.</media:description></media:group></entry>
</feed>""" % (iso(3), iso(3), iso(30), iso(400)))
    write("atom.xml", f'''<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom"><title>h</title>
<entry><title type="html">Linux 7.3: Was ist neu?</title><link rel="alternate" href="{B}/news/linux.html"/><summary type="html">&lt;p&gt;Der neue Kernel bringt &lt;b&gt;viele&lt;/b&gt; Neuerungen.&lt;/p&gt;</summary><updated>{iso(4)}</updated></entry></feed>''')
    write("rdf.xml", f'''<?xml version="1.0"?><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><title>x</title></channel>
<item><title>Forscher entdecken neue Art in der Tiefsee</title><link>{B}/wissen/tiefsee.html</link><description>Eine Studie zeigt …</description><dc:date>{iso(6)}</dc:date></item></rdf:RDF>''')
    write("broken.xml", f'''<rss><channel><item><title>Börse & Zinsen: Dax schließt im Plus</title><link>{B}/finanzen/dax.html</link><description>Der Dax & Co legen zu</description><pubDate>{rfc(2)}</pubDate><media:content url="{B}/img/c.jpg" medium="image"/></item></channel></rss>''')
    write("entity.xml", '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><rss><channel><item><title>&a;</title></item></channel></rss>')
    write("gn.xml", f'''<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>
<item><title>SSG Einhausen feiert Zittersieg gegen den VfL Birkenau - Bergsträßer Anzeiger</title><link>{B}/sport/lokalsport_artikel1.html</link><pubDate>{rfc(30)}</pubDate><source url="https://www.bergstraesser-anzeiger.de">Bergsträßer Anzeiger</source></item>
<item><title>Reichenbach siegt im Derby - Irgendwas Blog</title><link>{B}/blog</link><pubDate>{rfc(10)}</pubDate><source url="https://www.random-blog.de">Irgendwas Blog</source></item>
<item><title>Weihnachtsmarkt in Lorsch eröffnet - Bergsträßer Anzeiger</title><link>{B}/orte/lorsch_artikel.html</link><pubDate>{rfc(20)}</pubDate><source url="https://www.bergstraesser-anzeiger.de">Bergsträßer Anzeiger</source></item>
</channel></rss>''')
    write("bing.xml", f'''<?xml version="1.0" encoding="utf-8" ?><rss version="2.0" xmlns:News="https://www.bing.com/news"><channel><title>x</title>
<item><title>Tischtennis: SSG Bensheim gewinnt Derby 6:4</title><link>http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;url=https%3a%2f%2fwww.bergstraesser-anzeiger.de%2fsport%2flokalsport_tt.html&amp;c=1</link><description>Ein spannendes Derby.</description><pubDate>{rfc(8)}</pubDate><News:Source>Bergsträßer Anzeiger</News:Source><News:Image>https://www.bing.com/th?id=OVFT.abc&amp;pid=News</News:Image></item></channel></rss>''')
    write("site/index.html", '<html><head><link rel="alternate" type="application/rss+xml" href="/rdf.xml"></head></html>')
    write("news/linux.html", f'<html><head><meta property="og:image" content="{B}/img/linux.jpg"></head></html>')
    write("hs.html", hs_page(18, False))
    write("hs~_matchday-17.html", hs_page(17, True))
    write("hs~_matchday-16.html", hs_page(16, True))


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=DIR, **k)

    def do_GET(self):
        if self.path.startswith("/cookie"):  # Umleitung, die nur mit Cookie endet (wie bei der FAZ)
            if "seen=1" in (self.headers.get("Cookie") or ""):
                self.path = "/rss2b.xml"
                return super().do_GET()
            self.send_response(302)
            self.send_header("Set-Cookie", "seen=1; Path=/")
            self.send_header("Location", "/cookie")
            self.end_headers()
            return None
        return super().do_GET()

    def log_message(self, *a):
        pass


class FetchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global PORT, B
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        PORT = cls.srv.server_address[1]
        B = "http://127.0.0.1:%d" % PORT
        fixtures()
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def rows(self, name):
        return fetch.parse_feed(fetch.get(B + "/" + name)[0])

    def test_formate(self):
        self.assertEqual(len(self.rows("rss2.xml")), 4)
        self.assertEqual(self.rows("atom.xml")[0]["link"], B + "/news/linux.html")
        self.assertIn("Tiefsee", self.rows("rdf.xml")[0]["title"])
        r = self.rows("broken.xml")  # kaputtes XML → nachsichtiges Lesen
        self.assertEqual(r[0]["img"], B + "/img/c.jpg")
        with self.assertRaises(ValueError):
            fetch.parse_feed(fetch.get(B + "/entity.xml")[0])

    def test_bilder(self):
        r = self.rows("rss2.xml")
        self.assertEqual(r[0]["img"], B + "/img/a.jpg")          # aus content:encoded
        self.assertEqual(r[1]["img"], B + "/img/big.jpg")        # größtes media:content
        self.assertEqual(fetch.norm_img("//x.de/a.jpg"), "https://x.de/a.jpg")
        self.assertEqual(fetch.norm_img("https://x.de/img/logo.png"), "")
        self.assertEqual(fetch.norm_img("https://x.de/1x1.gif"), "")

    def test_meldungen_bauen(self):
        src = {"id": "t", "name": "Test", "topic": "politik"}
        items = fetch.build_items(src, self.rows("rss2.xml"), "news", 72)
        self.assertEqual(len(items), 3)                                    # alte Meldung fällt raus
        self.assertNotIn("utm_source", items[0]["url"])                    # Tracking entfernt
        topics = {i["title"][:10]: i["topic"] for i in items}
        self.assertEqual(topics["Neue KI-Ch"], "tech")
        self.assertEqual(topics["Waffenruhe"], "welt")
        self.assertTrue(next(i for i in items if i["title"].startswith("Waffenruhe"))["depth"])

    def test_neueste_zuerst(self):
        rows = self.rows("rss2.xml")
        old = [dict(rows[0], title="Alt %d" % k, link="https://x.de/a%d" % k,
                    date=(fetch.NOW - fetch.timedelta(hours=100 + k)).strftime("%a, %d %b %Y %H:%M:%S +0000")) for k in range(5)]
        items = fetch.build_items({"id": "t", "name": "T", "per_feed": 3}, old + rows, "news", 72)
        self.assertEqual(len(items), 3)                                    # unsortierter Feed: die neuen zählen

    def test_cookie_umleitung(self):
        data, _, final = fetch.get(B + "/cookie")
        self.assertIn(b"Haushalt", data)

    def test_feedsuche_auf_startseite(self):
        rows, used = fetch.fetch_source({"name": "x", "feeds": [B + "/fehlt.xml"], "site": B + "/site/index.html"})
        self.assertTrue(used.endswith("/rdf.xml"))
        self.assertEqual(len(rows), 1)

    def test_suche_google_und_bing(self):
        allowed = ["bergstraesser-anzeiger.de"]
        cat = {"bergstraesser-anzeiger.de": {"id": "ba", "name": "Bergsträßer Anzeiger"}}
        q = {"q": "Kreisoberliga Bergstraße", "topic": "amateur", "league": "kol"}
        gn = fetch.build_items({"name": "Google"}, self.rows("gn.xml"), "local", 336, gn=q, allowed=allowed, by_domain=cat)
        self.assertEqual(len(gn), 2)                                          # Blog fällt raus
        self.assertEqual(gn[0]["title"], "SSG Einhausen feiert Zittersieg gegen den VfL Birkenau")
        self.assertEqual(gn[0]["sid"], "ba")
        bing = fetch.build_items({"name": "Bing"}, self.rows("bing.xml"), "local", 336, gn=q, allowed=allowed, by_domain=cat)
        self.assertEqual(bing[0]["url"], "https://www.bergstraesser-anzeiger.de/sport/lokalsport_tt.html")
        self.assertTrue(bing[0]["img"].startswith("https://www.bing.com/th"))

    def test_lokal_einordnen(self):
        kw = {"kol": re.compile(r"\b(kreisoberliga|kol)\b"), "gl": re.compile(r"\b(gruppenliga)\b")}
        words = fetch.team_words([{"id": "kol", "table": [{"t": t} for t in ["SSG Einhausen", "VfL Birkenau", "FC Bensheim", "FSV Rimbach"]]},
                                  {"id": "gl", "table": [{"t": "TSV Auerbach"}, {"t": "Tvgg. Lorsch"}]}])
        ba = "https://www.bergstraesser-anzeiger.de"
        cases = [("SSG Einhausen feiert Zittersieg gegen den VfL Birkenau", ba + "/sport/lokalsport_x.html", ("amateur", "kol")),
                 ("Tischtennis: SSG Bensheim gewinnt Derby 6:4", ba + "/sport/lokalsport_x.html", ("region", "")),
                 ("Weihnachtsmarkt in Lorsch eröffnet", ba + "/orte/lorsch_x.html", ("region", "")),
                 ("HSG Bensheim/Auerbach siegt 34:33", "https://news.google.com/rss/articles/x", ("region", "")),
                 ("Vereister Platz: Derby in Lorsch fällt aus, TSV Auerbach überwintert", "https://www.echo-online.de/sport/fussball/x.html", ("amateur", "gl")),
                 ("Fußball-Kreisoberliga: Breitenbrunn holt spätes Remis", "https://www.echo-online.de/sport/fussball/fussball-odenwald/x.html", ("amateur", "")),
                 ("Fußball-Kreisoberliga: FC Bensheim siegt", "https://www.echo-online.de/sport/fussball/fussball-bergstrasse/x.html", ("amateur", "kol"))]
        for title, url, exp in cases:
            it = {"title": title, "summary": "", "url": url, "topic": "amateur", "league": "", "q_topic": "amateur", "q_league": "", "q_precise": False}
            self.assertEqual(fetch.local_topic(it, kw, words), exp, title)

    def test_tabellenseiten_und_bing_bilder(self):
        for u in ("https://www.hessenschau.de/sport/ergebnisse-tabellen/fussball-112.html", "https://www.fupa.net/league/x/tabelle"):
            self.assertTrue(fetch.TABLE_PAGE_RE.search(u), u)
        self.assertFalse(fetch.TABLE_PAGE_RE.search("https://www.echo-online.de/sport/fussball/fussball-bergstrasse/tabellenfuehrer-auerbach.html"))
        rss = (b'<?xml version="1.0"?><rss xmlns:News="https://www.bing.com/news/search?format=RSS"><channel><item><title>T</title>'
               b'<link>http://www.bing.com/news/apiclick.aspx?url=https%3a%2f%2fx.de%2fa</link><News:Image>http://www.bing.com/th?id=ONUT.a&amp;pid=News</News:Image>'
               b'<News:ImageMaxWidth>676</News:ImageMaxWidth><News:ImageMaxHeight>660</News:ImageMaxHeight></item></channel></rss>')
        r = fetch.parse_feed(rss)[0]
        self.assertEqual(r["img"], "http://www.bing.com/th?id=ONUT.a&pid=News&w=640&h=360&c=14")
        self.assertNotIn("_bw", r)

    def test_buendeln_mit_teasern(self):
        mk = lambda src, t, s: {"id": src + t[:5], "source": src, "title": t, "summary": s, "ts": 0}
        a = mk("A", "Leverkusen lässt Werder keine Chance", "Bayer Leverkusen gewinnt souverän mit 3:0 bei Werder Bremen und springt in der Tabelle auf Platz zwei.")
        b = mk("B", "Leverkusen nach Bremen-Sieg erster Verfolger", "Mit einem 3:0 bei Werder Bremen springt Bayer Leverkusen auf Platz zwei der Tabelle.")
        c = mk("C", "Leverkusen plant neues Stadiondach", "Die Stadt Leverkusen und der Verein beraten über eine Sanierung der Arena im kommenden Sommer.")
        fetch.cluster([a, b, c])
        self.assertEqual(a["cluster"], b["cluster"])                        # anders formuliert, gleiche Geschichte
        self.assertNotEqual(a["cluster"], c["cluster"])                     # nur der Ortsname gemeinsam
        fetch.cluster([a, b, c], "titel")
        self.assertNotEqual(a["cluster"], b["cluster"])

    def test_buendeln_seltene_woerter(self):
        """Nachname oder Ort verbindet, Allerweltswörter nicht; ein Bündel zieht keine fremde Meldung nach"""
        def m(n, src, title, summary=""):
            return {"id": str(n), "source": src, "ts": 1000, "title": title, "summary": summary}
        fuell = [m(100 + k, "Q%d" % k, "Bundesregierung Bericht Thema%s Ausschuss" % chr(97 + k) * 1, "Bericht Lage Deutschland Wort%s Sache%s" % (chr(97 + k), chr(97 + k))) for k in range(20)]
        a = m(1, "A", "Eisenkot kündigt regelmäßige Treffen mit Netanjahu an", "Oppositionspolitiker Eisenkot spricht künftig wöchentlich")
        b = m(2, "B", "Gadi Eisenkot trifft Netanjahu", "Regelmäßige Gespräche angekündigt")
        c = m(3, "C", "Bundesregierung legt Bericht zum Ausschuss vor", "Lage in Deutschland")
        items = [a, b, c] + fuell
        fetch.cluster(items)
        self.assertEqual(a["cluster"], b["cluster"])
        self.assertNotEqual(a["cluster"], c["cluster"])

    def test_geschichten_buendeln(self):
        src = {"id": "t", "name": "A", "topic": "politik"}
        a = fetch.build_items(src, self.rows("rss2.xml"), "news", 72)
        b = fetch.build_items({"id": "u", "name": "B", "topic": "politik"}, self.rows("rss2b.xml"), "news", 72)
        items = a + b
        fetch.cluster(items)
        haushalt = [i["cluster"] for i in items if "Haushalt" in i["title"]]
        self.assertEqual(len(set(haushalt)), 1)
        self.assertEqual(len({i["cluster"] for i in items}), 3)

    def test_fussball_tabelle_und_spieltage(self):
        lg = fetch.fetch_league({"id": "kol", "name": "KOL", "hessenschau": B + "/hs.html"})
        self.assertEqual(lg["md_results"], 17)
        self.assertEqual(lg["md_next"], 18)
        self.assertEqual(len(lg["table"]), 8)
        self.assertEqual(lg["table"][0], {"p": 1, "t": "VfL Birkenau", "sp": 3, "s": 3, "u": 0, "n": 0, "tore": "8:1", "diff": 7, "pkt": 9})
        self.assertEqual(lg["results"][1]["d"], "02.08.2026 15:00")    # Datum per rowspan übernommen
        self.assertEqual(lg["results"][0]["s"], "6:1")

    def test_schon_gewusst(self):
        raw = ("{{x}}<onlyinclude><div>[[Datei:J.jpg|alt=J]]</div>\n* [[Jadwiga Dzido]] überlebte im KZ&nbsp;Ravens&shy;brück.\n"
               "* Bei Gründung des [[Deutscher Juristinnenverein|Deut&shy;schen Juris&shy;tinnen&shy;vereins]] im Jahr&nbsp;1914 durften Frauen nicht Richterin werden.</onlyinclude>")
        old = fetch.get
        fetch.get = lambda u, **k: (raw.encode(), "", u)
        try:
            out = fetch.did_you_know()
        finally:
            fetch.get = old
        self.assertEqual([o["title"] for o in out], ["Jadwiga Dzido", "Deutscher Juristinnenverein"])
        self.assertNotIn("\xad", out[0]["text"])

    def test_google_antworten_nach_kennung(self):
        resp = ")]}'\n\n" + json.dumps([["wrb.fr", "Fbv4je", json.dumps(["garturlres", "https://b.de/2", 1]), None, None, None, "2"],
                                        ["wrb.fr", "Fbv4je", json.dumps(["garturlres", "https://a.de/1", 1]), None, None, None, "1"]]) + "\n\n25\n[]"

        class R:
            def read(self):
                return resp.encode()

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        old = fetch.urllib.request.urlopen
        fetch.urllib.request.urlopen = lambda req, timeout=0: R()
        try:
            self.assertEqual(fetch.gn_batch([("A", "1", "s"), ("B", "2", "t")]), ["https://a.de/1", "https://b.de/2"])
        finally:
            fetch.urllib.request.urlopen = old

    def test_youtube_videos(self):
        rows = self.rows("youtube.xml")
        self.assertEqual([r["vid"] for r in rows], ["AAAAAAAAAAA", "BBBBBBBBBBB", "CCCCCCCCCCC"])
        src = {"id": "yt-t", "name": "Testkanal", "topic": "politik", "fixed_topic": True, "kind": "video", "per_feed": 6}
        items = fetch.build_items(src, rows, "video", 120)
        self.assertEqual(len(items), 2)                                    # das Video von vor 400 Stunden fällt raus
        a, b = items
        self.assertEqual((a["kind"], a["vid"], a["short"]), ("video", "AAAAAAAAAAA", False))
        self.assertEqual((b["vid"], b["short"]), ("BBBBBBBBBBB", True))
        self.assertEqual(a["img"], "https://i.ytimg.com/vi/AAAAAAAAAAA/hqdefault.jpg")
        self.assertEqual(b["img"], "https://i.ytimg.com/vi/BBBBBBBBBBB/hqdefault.jpg")
        self.assertIn("wichtigsten Punkte", a["summary"])
        for bad in ("http", "#", "Abonnier", "Mehr Infos", "www."):
            self.assertNotIn(bad, a["summary"] + " " + b["summary"])
        self.assertEqual(b["summary"], "Zinsen einfach erklärt")
        self.assertEqual(a["topic"], "politik")
        self.assertTrue(a["enriched"] and not a["depth"])
        self.assertLessEqual(len(fetch.video_teaser("x " * 300)), 202)       # höchstens 200 Zeichen plus Auslassung

    def test_stille_quellen_fallen_auf(self):
        """Deutschlandfunk „Hintergrund“ (25.12.): Adresse antwortet weiter, liefert aber seit vier Wochen nichts Neues."""
        ms = lambda tage: int((fetch.NOW.timestamp() - tage * 86400) * 1000)  # noqa: E731
        self.assertEqual(fetch.newest([{"date": rfc(50)}, {"date": rfc(5)}, {"date": rfc(-48)}, {"date": ""}]) // 60000,
                         int((NOW - timedelta(hours=5)).timestamp()) // 60)      # Zukunft und leere Daten zählen nicht
        self.assertIsNone(fetch.newest([{"date": ""}]))
        kat = [{"id": "a", "on": True, "deep": True, "feeds": ["https://a.de/rss"]}, {"id": "b", "on": True, "feeds": ["https://b.de/rss"]},
               {"id": "c", "on": False, "feeds": ["https://c.de/rss"]}, {"id": "d", "on": True, "deep": True, "still_tage": 120, "feeds": ["https://d.de/rss"]},
               {"id": "e", "on": True, "feeds": ["https://e.de/rss"]}]
        st = [{"id": "a", "name": "Alt", "ok": True, "neu": ms(30)}, {"id": "b", "name": "Frisch", "ok": True, "neu": ms(2)},
              {"id": "c", "name": "Aus", "ok": True, "neu": ms(30)}, {"id": "d", "name": "Selten", "ok": True, "neu": ms(40)},
              {"id": "e", "name": "Kaputt", "ok": False, "err": "HTTP Error 404", "seit": ms(4)}, {"name": "Google: x", "ok": False}]
        text = fetch.wacht(kat, st)
        self.assertIn("**Alt**: nichts Neues seit", text)
        self.assertIn("**Kaputt**: nicht erreichbar seit", text)
        for n in ("Frisch", "Aus", "Selten"):
            self.assertNotIn(n, text)
        self.assertTrue(st[2]["still"])                                    # in der App trotzdem sichtbar
        self.assertEqual(fetch.wacht(kat[1:2], st[1:2]), "")
        self.assertEqual(fetch.still(kat[4], {"ok": False, "seit": ms(1)}), "")   # kurzer Ausfall meldet nichts

    def test_katalog_gueltig(self):
        conf = json.load(open(os.path.join(ROOT, "sources.json"), encoding="utf-8"))
        ids = [s["id"] for s in conf["sources"]]
        self.assertEqual(len(ids), len(set(ids)), "doppelte Quellen-IDs")
        cats = {c["id"] for c in conf["categories"]}
        for s in conf["sources"]:
            self.assertIn(s["cat"], cats, s["id"])
            self.assertIn(s["pay"], ("frei", "teilweise", "meist Abo"), s["id"])
            self.assertTrue(s.get("feeds") or s.get("kind") == "local", s["id"])
            for f in s.get("feeds") or []:
                self.assertTrue(f.startswith("https://"), f)


if __name__ == "__main__":
    unittest.main(verbosity=2)
