# stingray-watch-data

Data feed for the [Stingray Watch](https://watch.stingrayfraud.com/) site: the industry-signal ticker, the marketplace-watch panel, and the high-risk-items panel.

`feed.json` is fetched client-side by the Carrd embed at page load — updating this file updates the live site with no need to touch or republish Carrd.

`archive.json` powers a second, separate on-page section (the permanent archive, below the live ticker) — see [Archive](#archivejson-permanent-history) below.

## Schema

```json
{
  "vectorTaxonomy": {
    "REFUND_ABUSE": "refund abuse",
    "CHARGEBACK_DISPUTE": "chargebacks & disputes",
    "ACCOUNT_TAKEOVER": "account takeover",
    "TRIANGULATION": "triangulation fraud",
    "CARD_TESTING": "card testing",
    "COUNTERFEIT": "counterfeit / authenticity",
    "LISTING_FRAUD": "fake listings",
    "AUCTION_ABUSE": "auction / bidding abuse",
    "SOCIAL_ENGINEERING": "social engineering",
    "AGENTIC_AI": "agentic AI fraud",
    "STOLEN_PAYMENT": "stolen payment methods",
    "PROMO_ABUSE": "promo abuse",
    "INDUSTRY_NEWS": "industry news"
  },
  "featured": "https://...",     // optional: the `link` of this week's lead item (see "Featured story" below)
  "ticker": [
    {
      "tag": "SIGNIFYD",           // shown as [TAG]
      "vector": "AGENTIC_AI",      // one key from vectorTaxonomy above — powers the site's filter chips
      "headline": "...",           // short sentence-case title, ~6-12 words; the bold link on Watch and the RSS title
      "text": "...",               // row description; normal capitals (sentence starts, proper nouns)
      "link": "https://...",       // source URL
      "linkLabel": "signifyd.com", // shown as the link text
      "published": "2026-08-31T20:08:00Z" // ISO 8601 UTC; rendered client-side as "22m ago" etc.
    }
  ],
  "marketplace": [ /* same shape, rendered in the marketplace_watch.sh panel */ ],
  "highrisk": [ /* same shape, rendered in the high_risk_items.sh panel */ ]
}
```

### Featured story

`featured` is an optional top-level string holding the exact `link` of one item currently in `ticker`, `marketplace` or `highrisk`. The site's `this_week.sh` summary strip shows that item as "biggest story". If `featured` is missing, or matches no live item (for example, because the item was pruned), the strip falls back to the newest `highrisk` item, then the newest item overall. Every refresh that adds items sets it (AGENT_INSTRUCTIONS.md step 5). On the Sunday run it matches the item featured in the LinkedIn link; the Wednesday run, which builds no LinkedIn link, still updates it so the strip leads with that run's best story.

### Fraud vectors

Every item must carry a `vector` field set to one of the keys in `vectorTaxonomy`. This is what lets a visitor filter the live feed down to a specific fraud pattern (e.g. only "counterfeit / authenticity" items). The site's filter-chip bar is built dynamically from this object at page load — adding a new key here is enough to give it a chip, no Carrd changes needed. Still, keep the list deliberate: adding a code without also tagging items to it just gives visitors a dead-end chip that always shows "no items tagged this vector."

### Which panel does an item belong in?

This is the part that actually matters for keeping the site coherent — the three arrays are scoped by **different axes** (channel vs. item category), and it's easy to miscategorize an item if you're not paying attention to which axis it's on:

- **`ticker`** — general industry signal. Fraud-prevention industry news, research reports, vendor announcements, broad trend data. Not tied to a specific platform or product category.
- **`marketplace`** — **two-sided marketplace mechanics only.** Stories about how a specific two-sided marketplace (Etsy, eBay, Amazon, Whatnot, Vinted, etc.) runs its dispute/refund/bidding/review systems, and fraud patterns that exploit those *mechanics* (card testing against a platform's signup flow, shill bidding in a live auction, a platform's refund-policy change). If the story is about a *platform's operational choices or platform-level fraud technique*, it goes here — regardless of what product category happens to be involved.
- **`highrisk`** — **specific high-fraud-risk item categories**, regardless of which platform the story happens to involve. Current scope: sneakers, streetwear, TCG/Pokémon and sports cards, bullion (gold/silver/precious metals), electronics (phones, laptops, GPUs, gaming consoles), designer bags, luxury watches, gift cards, event tickets, and designer toys/collectibles (Labubu/Pop Mart, LEGO). If the story is fundamentally about counterfeiting, authentication failure, or fraud risk *specific to one of these product categories* — even if it happened on a marketplace also covered above — it goes here, not in `marketplace`. (Example: a StockX counterfeit-sneaker lawsuit is a `highrisk` item, not a `marketplace` item, even though StockX is a marketplace — the story is about sneaker authentication, not about how StockX's marketplace mechanics work.)

When a story is genuinely both (e.g., a marketplace changes its policy specifically *because* of counterfeit sneakers flowing through it), pick whichever angle the story is actually about — usually the mechanics/policy change goes in `marketplace`, the underlying counterfeit-item stat goes in `highrisk`, and they can be two separate entries if both angles are independently newsworthy.

## Raw URL (for the Carrd embed's fetch)

```
https://raw.githubusercontent.com/<owner>/stingray-watch-data/main/feed.json
```

## Updating

Edit `feed.json` and push to `main`. Keep entries sourced and verified — no fabricated links, no personal-anecdote scam stories, prefer named companies/publications/subreddits over generic claims.

### Retention: feed.json is a rolling 90-day window

`ticker`, `marketplace`, and `highrisk` are **not** fixed-size — each is a rolling 90-day window. Each weekly run should:

1. **Append** 2-4 new verified items to the appropriate array (don't overwrite existing ones).
2. **Prune** any item whose `published` timestamp is more than 90 days before the current date, from either array.
3. **Re-sort** each array by `published` descending (newest first) before writing — the site does not re-sort client-side beyond a defensive sort, so keep the file itself in order.
4. Skip a candidate if it's a near-duplicate of an item already in the file (same link, or same story already covered in the last ~14 days).

Array length will drift with real publishing volume — that's expected. A quiet week for a given fraud vector just means its filter chip shows fewer (or temporarily zero) results, which the site already handles gracefully.

## archive.json: permanent history

Carrd can't host a separate `/archive` page (it's a single-page builder), so instead of individually-indexable permalinks per item, the archive lives as a second growing section on the same page — everything ever published, never pruned. This is the only piece of the site whose SEO value compounds over time instead of resetting each week the ticker rotates.

Schema is a flat array under `items`, each entry the same shape as a `feed.json` row plus a `panel` field (`"ticker"` or `"marketplace"`) saying which panel it originally appeared in:

```json
{
  "items": [
    {
      "panel": "ticker",
      "tag": "SIGNIFYD",
      "vector": "AGENTIC_AI",
      "text": "...",
      "link": "https://...",
      "linkLabel": "signifyd.com",
      "published": "2026-08-31T20:08:00Z"
    }
  ]
}
```

**Updating `archive.json`:** whenever new items are added to `feed.json`, also **prepend** those same items (with `panel` added) to `archive.json`'s `items` array. Never remove or edit existing entries — this file should only ever grow. There's currently no scheduled job doing this automatically; it's a manual step alongside the weekly `feed.json` update until one exists.

## glossary.json: the fraud glossary pages

`glossary.json` powers the standalone fraud glossary at <https://feed.stingrayfraud.com/glossary/>, one page per term. `scripts/build_glossary.py` builds it in the same GitHub Pages workflow as the RSS feeds, so a merge to `main` republishes it.

- `categories`: sidebar groups (`slug`, `name`, `intro`).
- `terms`: `name`, `category` (a category slug), `definition`, and optionally `vector` (a `vectorTaxonomy` key; adds the monthly chart and "recent on Watch" list from `archive.json`), `related` (term names) and `explainer` (`context`, `steps` [{`title`, `body`}], `hard`, `lookFor`, `diagram` = a file in `diagrams/`). `context` and `hard` take a string or a list of strings; each list item renders as its own paragraph, so split anything longer than ~3 sentences.
- `seo` (optional): `{"title": ..., "description": ...}` for the Google snippet, when the term's search wording differs from its name. `title` leads with the words people search (about 60 characters max; " | Stingray" is added only if it still fits), `description` is about 150 characters in the Stingray voice, no em-dashes. Both feed `<title>`, the meta description, og:title/og:description and the page's JSON-LD `WebPage`. Without it the page uses "What is <name>?" and the first ~155 characters of the definition. Body copy is unaffected.
- `updated`: the "last updated" date shown on every page and in `sitemap.xml`. Bump it when you edit copy.
- `guide` (optional): a one-line pointer from the term page to a guide, `{"slug": "fraud-case-tracker", "line": "... a [free fraud case tracker template]."}`. The text in [brackets] becomes the link; vary it between terms so the anchors aren't identical. Clicks send `glossary_cta` with target `guide_<slug>`.

Definitions keep their em-dashes on purpose (they came word for word from the original Watch glossary). Explainer copy is written in the Stingray voice and has no em-dashes.

## Guides (feed.stingrayfraud.com/guides/)

`scripts/build_guides.py` builds practical guides next to the glossary: `/guides/` (the list) and one page per guide, starting with `/guides/fraud-case-tracker/`. `build_glossary.py` calls it from `main()`, so the Pages workflow needs no extra step and the guide URLs land in the same `sitemap.xml`. Pages reuse the glossary shell (top bar, GA4, LinkedIn Insight Tag); guide-only styles live in `scripts/guides.css` (classes prefixed `tk-`), and diagrams in `diagrams/`.

- Guide copy lives in `build_guides.py` (the `TRACKER` dict and the page function). Bump its `updated` when the copy changes.
- The tracker file itself is **not** in this repo, on purpose: it sits behind the form on steal.stingrayfraud.com (`#tracker`). Every "get the template" button links there with UTM tags.
- `TRACKER["sha256"]` is published on the page so people can check the file. Whenever the hosted .xlsx is replaced, update the hash to match the uploaded file.
- Events: `guide_cta` {guide, target} on every `data-cta` link, `guide_helpful` {guide, answer}.

### The glossary overlay on Watch (Carrd embed 07)

`glossary.json` is also the only copy of the definitions on Watch. `scripts/build_watch_glossary.py` turns it, plus `archive.json`, into the paste-ready embed 07: a compact version of the glossary index (the 12-vector board with Watch counts and sparklines, then the A-Z with category chips), styled by `scripts/watch_glossary.css` and wired by `scripts/watch_glossary.js`. It reuses the slug, icons, counting and sparkline from `build_glossary.py`, so both places agree.

```
python3 scripts/build_watch_glossary.py      # writes build/watch-embed07-glossary.html (gitignored)
```

- The embed carries full static markup, so crawlers and `#glossary-<slug>` deep links work before any fetch.
- When a visitor opens the overlay, it fetches `archive.json` and `glossary.json` from raw.githubusercontent and refreshes counts, sparklines and definition wording in place. So a definition edit (with `updated` bumped, which is how the overlay notices) or a new Watch item shows up on Watch after the merge, with no Carrd change.
- A new or renamed term does need a regenerate and a paste into embed 07 (follow `watch-deploy.md`: backup first, preview at 1280 and 390, then publish). Keep the element ids, `fsOpenGlossary`/`fsCloseGlossary`, `.fs-gloss-more`/`.fs-gloss-all` and the `glossary_open`/`glossary_page_click`/`glossary_term_view` events intact.
- `glossary_term_view` {term_slug, view_trigger} fires at most once per term per tab session: `deep_link` (opened on `#glossary-<slug>`), `dwell` (one term at a time: the one under the reading line 45% down the overlay stays there for 3s, after the visitor has scrolled, clicked or typed in it) or `search` (the search narrows to one term and settles). The search text is never sent.
- It isn't part of the Pages workflow and isn't published to feed.stingrayfraud.com.
- The feed glossary sends the same `glossary_term_view` {term_slug, view_trigger: `page`} once per term page per tab session, so feed and Watch reads land in one "Glossary Term" report. Its `glossary_helpful` and `glossary_cta` events carry `term_slug` too (`index` on the glossary index).
