#!/usr/bin/env python3
"""Build Stingray Watch RSS feeds from feed.json.

Writes to the output directory (default: _site):
  rss.xml                   every item in the 90-day window
  rss-industry-news.xml     ticker panel only
  rss-marketplace.xml       marketplace panel only
  rss-high-risk-items.xml   highrisk panel, plus auction-abuse and counterfeit
                            items from the other panels
  rss-collectibles.xml      same items as rss-high-risk-items.xml (kept so the
                            briefly published URL keeps working; not listed)
  index.html                small landing page listing the feeds
  go/<feed>/<id>.html       per-item redirect pages that item links point at
  CNAME                     custom domain for GitHub Pages
  icon.svg, icon-*.png      site icon, copied from assets/ (RSS <image>, favicon)

Item links point at a tiny redirect page on feed.stingrayfraud.com that sends
the reader on to the item's deep link on watch.stingrayfraud.com, using the
same entry-id rule as the Watch page (fsEntryId), so the page scrolls to and
highlights the item. The redirect page has no title or preview tags, so Slack
doesn't unfurl Watch's large share image under every posted item. Standard
library only, no dependencies.
"""
import json
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape

WATCH_URL = "https://watch.stingrayfraud.com/"
FEED_HOST = "feed.stingrayfraud.com"
FEED_BASE = "https://" + FEED_HOST + "/"
UTM = "utm_source=rss&utm_medium=rss&utm_campaign=watch_feed"
GA_ID = "G-NXWMK36PSF"  # same GA4 stream as watch.stingrayfraud.com
WINDOW_DAYS = 90

# Same panel order the Watch page renders in; entry-id de-duplication depends on it.
PANELS = [
    ("ticker", "industry news", "rss-industry-news.xml"),
    ("marketplace", "marketplace", "rss-marketplace.xml"),
    ("highrisk", "high-risk items", "rss-high-risk-items.xml"),
]

# The high-risk feed also carries auction-abuse and counterfeit items from the
# other panels (e.g. shill bidding, marketplace fakes), so resale and
# live-shopping trust & safety teams get both from one feed. Items still render
# in their own panel on Watch; only the feed widens.
HIGHRISK_EXTRA_VECTORS = ("AUCTION_ABUSE", "COUNTERFEIT")


def in_feed(item, key):
    if item["_panel"] == key:
        return True
    return key == "highrisk" and item.get("vector") in HIGHRISK_EXTRA_VECTORS


# Aliases: (filename, panel key) built like that panel's feed but not listed on
# the landing page. rss-collectibles.xml was a separate feed for about an hour
# on 2026-10-12 before being folded into the high-risk feed.
ALIASES = [("rss-collectibles.xml", "highrisk")]


def parse_date(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def slug(s):
    s = re.sub(r"[^a-z0-9]+", "-", str(s or "").lower()).strip("-")
    return s[:80]


def title_for(item, limit=90):
    headline = " ".join(str(item.get("headline", "")).split())
    if headline:
        return "[%s] %s" % (item.get("tag", ""), headline)
    text = " ".join(str(item.get("text", "")).split())
    if len(text) > limit:
        cut = text[:limit].rsplit(" ", 1)[0]
        text = cut.rstrip(",;:") + "..."
    return "[%s] %s" % (item.get("tag", ""), text)


def collect(feed, now):
    """Return items in Watch render order, each annotated with panel and entry id."""
    used = set()
    out = []
    cutoff = now - timedelta(days=WINDOW_DAYS)
    for key, label, _ in PANELS:
        items = [i for i in feed.get(key, []) if parse_date(i["published"]) >= cutoff]
        items.sort(key=lambda i: parse_date(i["published"]), reverse=True)
        for item in items:
            base = slug("%s %s" % (item.get("tag", ""), item.get("text", ""))) or "entry"
            entry_id, n = base, 2
            while entry_id in used:
                entry_id = "%s-%d" % (base, n)
                n += 1
            used.add(entry_id)
            out.append(dict(item, _panel=key, _panel_label=label, _id=entry_id))
    return out


def pub_date(item, now):
    # Never publish a date later than build time. Slack's RSS app (and some
    # readers) only post items newer than the newest date they've seen, so one
    # future-dated item would make them skip later refreshes' items.
    return min(parse_date(item["published"]), now)


def watch_link(item, feed_slug):
    # utm_content says which feed the click came from (rss, rss-marketplace, ...)
    return "%s?%s&utm_content=%s#%s" % (WATCH_URL, UTM, feed_slug, item["_id"])


def go_path(item, feed_slug):
    return "go/%s/%s.html" % (feed_slug, item["_id"])


# Deliberately no <title>, description or og/twitter tags: with nothing to
# preview, Slack's RSS app posts the item without a big link unfurl.
GO_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="robots" content="noindex">
<meta http-equiv="refresh" content="0;url={url}">
<script>location.replace({js});</script>
</head><body><a href="{url}">Continue to Stingray Watch</a></body></html>
"""


def item_xml(item, taxonomy, feed_slug, now):
    link = FEED_BASE + go_path(item, feed_slug)
    vector = taxonomy.get(item.get("vector"), "")
    # One paragraph: Slack drops paragraph breaks, which glued the summary's
    # last word onto "source:".
    body = '<p>%s &middot; source: <a href="%s">%s</a> &middot; %s</p>' % (
        escape(item.get("text", "")),
        escape(item.get("link", ""), {'"': "&quot;"}),
        escape(item.get("linkLabel", "") or "source"),
        escape(item["_panel_label"]),
    )
    cats = [item["_panel_label"]] + ([vector] if vector else [])
    return "\n".join([
        "    <item>",
        "      <title>%s</title>" % escape(title_for(item)),
        "      <link>%s</link>" % escape(link),
        '      <guid isPermaLink="false">stingray-watch:%s</guid>' % escape(item["_id"]),
        "      <pubDate>%s</pubDate>" % format_datetime(pub_date(item, now)),
        "".join("      <category>%s</category>\n" % escape(c) for c in cats).rstrip("\n"),
        "      <description><![CDATA[%s]]></description>" % body.replace("]]>", "]]&gt;"),
        "    </item>",
    ])


def channel_xml(title, description, filename, items, taxonomy, now):
    head = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "  <channel>",
        "    <title>%s</title>" % escape(title),
        "    <link>%s</link>" % WATCH_URL,
        "    <description>%s</description>" % escape(description),
        "    <language>en-us</language>",
        "    <lastBuildDate>%s</lastBuildDate>" % format_datetime(now),
        "    <ttl>720</ttl>",
        '    <atom:link href="%s%s" rel="self" type="application/rss+xml"/>' % (FEED_BASE, filename),
        "    <image>",
        "      <url>%sicon-144.png</url>" % FEED_BASE,
        "      <title>%s</title>" % escape(title),
        "      <link>%s</link>" % WATCH_URL,
        "      <width>144</width>",
        "      <height>144</height>",
        "    </image>",
    ]
    feed_slug = filename.rsplit(".", 1)[0]
    body = [item_xml(i, taxonomy, feed_slug, now) for i in items]
    return "\n".join(head + body + ["  </channel>", "</rss>", ""])


INDEX_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Stingray Watch RSS feeds</title>
<link rel="icon" href="icon.svg" type="image/svg+xml">
<link rel="icon" href="icon-32.png" type="image/png" sizes="32x32">
<link rel="apple-touch-icon" href="apple-touch-icon.png">
<link rel="alternate" type="application/rss+xml" title="Stingray Watch" href="rss.xml">
<meta property="og:image" content="https://{host}/og-card.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Stingray Fraud Intelligence">
<script async src="https://www.googletagmanager.com/gtag/js?id={ga}"></script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}gtag('js',new Date());gtag('config','{ga}');</script>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Montserrat:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap">
<style>
:root{{--bg:#F4F7F6;--surface:#FFFFFF;--fg:#1D2B2A;--ink:#172423;--muted:#5D716D;--line:#D8E1E0;--teal:#3E716E;--tip-bg:#E3EFED;--tip-line:#598F8D;
  --bar:#172423;--bar-fg:#F4F7F6;--band:#334C4B;--band-fg:#F4F7F6;--band-muted:#DCE6E5;--band-link:#A9D0CC;--coral:#F36E4E;--focus:#E15E3B;
  --sans:Montserrat,"Helvetica Neue",Arial,sans-serif;--mono:"JetBrains Mono",ui-monospace,Menlo,monospace;color-scheme:light}}
@media (prefers-color-scheme:dark){{:root{{--bg:#131D1C;--surface:#1B2827;--fg:#DCE6E5;--ink:#F4F7F6;--muted:#94AAA6;--line:#2C3E3C;--teal:#8DC0BC;--tip-bg:#1F312F;
  --bar:#0D1615;--focus:#F36E4E;color-scheme:dark}}}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 var(--sans)}}
a{{color:var(--teal)}}
a:focus-visible,button:focus-visible{{outline:2px solid var(--focus);outline-offset:2px}}
.wrap{{max-width:760px;margin:0 auto;padding:0 16px}}
.bar{{background:var(--bar)}}
.bar .wrap{{display:flex;align-items:center;padding-block:14px}}
.brand{{display:inline-flex;align-items:center;gap:12px;text-decoration:none;font-weight:600;font-size:17px;color:#8DC2BE}}
.brand img{{display:block;height:32px;width:auto}}
.brand span{{padding-left:12px;border-left:1px solid #334C4B}}
.band{{background:var(--band);color:var(--band-fg)}}
.band .wrap{{padding-block:32px 34px}}
h1{{margin:0 0 10px;font-size:30px;line-height:1.2;font-weight:800;color:var(--band-fg)}}
.band p{{margin:0;color:var(--band-muted);font-size:16px;max-width:640px}}
.band a{{color:var(--band-link)}}
main.wrap{{padding-block:28px 48px}}
ul{{list-style:none;margin:0 0 24px;padding:0;background:var(--surface);border:1px solid var(--line);border-radius:12px}}
li{{display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px;padding:14px 18px;border-top:1px solid var(--line)}}
li:first-child{{border-top:0}}
li a{{font-family:var(--mono);font-size:14px;font-weight:500;color:var(--ink);text-decoration-color:var(--tip-line);text-underline-offset:3px}}
li span{{color:var(--muted);font-size:13px;flex:1 1 180px}}
button{{font:700 13px var(--sans);color:#172423;background:var(--coral);border:0;border-radius:8px;padding:8px 14px;min-height:36px;cursor:pointer}}
button:hover{{background:#F58A70}}
.tip{{background:var(--tip-bg);border-left:4px solid var(--tip-line);border-radius:0 10px 10px 0;padding:14px 18px;margin:0 0 20px;font-size:14px}}
code{{font-family:var(--mono);font-size:13px;overflow-wrap:anywhere}}
main p{{margin:0 0 12px}}
@media (max-width:600px){{li{{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 12px;padding:14px}}li a{{grid-column:1;grid-row:1;overflow-wrap:anywhere}}li span{{grid-column:1;grid-row:2}}li button{{grid-column:2;grid-row:1/3;align-self:center}}}}
@media (max-width:480px){{h1{{font-size:26px}}.brand img{{height:28px}}}}
</style>
</head><body>
<header class="bar"><div class="wrap"><a class="brand" href="./"><img src="logo-white-horizontal.svg" width="187" height="32" alt="Stingray Fraud Intelligence"><span>RSS</span></a></div></header>
<section class="band"><div class="wrap">
<h1>Stingray Watch RSS</h1>
<p>Chargeback trends, fraud patterns, and industry news from <a href="{watch}?utm_source=rss_landing&amp;utm_medium=referral" data-ga="rss_landing_to_watch">Stingray Watch</a>, updated twice a week. Paste a feed URL into your reader, or into Slack's RSS app to post new items to a channel.</p>
</div></section>
<main class="wrap">
<ul>
{links}
</ul>
<p class="tip">Slack: <code>/feed subscribe https://{host}/rss.xml</code> in any channel with the RSS app installed.</p>
<p>Also here: the <a href="glossary/">fraud glossary</a>, 52 terms with how each scheme plays out and what analysts look for.</p>
</main>
<script>
(function(){{
  function ev(name,params){{if(typeof gtag==='function')gtag('event',name,params||{{}});}}
  document.querySelectorAll('a[data-feed]').forEach(function(a){{
    a.addEventListener('click',function(){{ev('rss_feed_open',{{feed:a.getAttribute('data-feed')}});}});
  }});
  document.querySelectorAll('button[data-copy]').forEach(function(b){{
    b.addEventListener('click',function(){{
      var url=b.getAttribute('data-copy'),feed=b.getAttribute('data-feed');
      function done(){{b.textContent='Copied';setTimeout(function(){{b.textContent='Copy URL';}},1500);ev('rss_feed_copy',{{feed:feed}});}}
      if(navigator.clipboard&&navigator.clipboard.writeText){{navigator.clipboard.writeText(url).then(done,done);}}else{{done();}}
    }});
  }});
  var w=document.querySelector('a[data-ga="rss_landing_to_watch"]');
  if(w)w.addEventListener('click',function(){{ev('rss_landing_to_watch');}});
}})();
</script>
</body></html>
"""


def main():
    repo = Path(__file__).resolve().parent.parent
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else repo / "_site"
    out_dir.mkdir(parents=True, exist_ok=True)
    feed = json.loads((repo / "feed.json").read_text(encoding="utf-8"))
    taxonomy = feed.get("vectorTaxonomy", {})
    now = datetime.now(timezone.utc).replace(microsecond=0)
    items = collect(feed, now)
    newest_first = sorted(items, key=lambda i: parse_date(i["published"]), reverse=True)

    feeds = [("rss.xml", "Stingray Watch", "all panels", newest_first, True)]
    for key, label, filename in PANELS:
        feeds.append((filename, "Stingray Watch: " + label, label,
                      [i for i in newest_first if in_feed(i, key)], True))
    labels = {key: label for key, label, _ in PANELS}
    for filename, key in ALIASES:
        feeds.append((filename, "Stingray Watch: " + labels[key], labels[key],
                      [i for i in newest_first if in_feed(i, key)], False))

    links = []
    for filename, title, label, its, listed in feeds:
        desc = "Chargeback trends, fraud patterns, and e-commerce fraud signals (%s), sourced and updated twice a week." % label
        (out_dir / filename).write_text(channel_xml(title, desc, filename, its, taxonomy, now), encoding="utf-8")
        slug = filename.rsplit(".", 1)[0]
        if listed:
            links.append('<li><a href="%s" data-feed="%s">%s</a> <span>(%s, %d items)</span> '
                         '<button type="button" data-feed="%s" data-copy="%s%s">Copy URL</button></li>'
                         % (filename, slug, filename, label[:1].upper() + label[1:], len(its), slug, FEED_BASE, filename))
        print("%s: %d items" % (filename, len(its)))
        for i in its:
            url = watch_link(i, slug)
            page = out_dir / go_path(i, slug)
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text(GO_HTML.format(url=escape(url, {'"': "&quot;"}), js=json.dumps(url)), encoding="utf-8")

    (out_dir / "index.html").write_text(INDEX_HTML.format(watch=WATCH_URL, ga=GA_ID, host=FEED_HOST, links="\n".join(links)), encoding="utf-8")
    (out_dir / "CNAME").write_text(FEED_HOST + "\n", encoding="utf-8")
    for f in (repo / "assets").glob("*"):
        shutil.copy(f, out_dir / f.name)


if __name__ == "__main__":
    main()
