# ADU permit sites

Design v3 (Nov 2026): light beige-white, Nordic glass. No boxes: structural surfaces (hero bar, lot-check
form and result, mockups, floating stats) are square translucent slabs with a lit edge and a long shadow;
everything else sits on hairlines. Actions are text with an underline bar, not buttons. Type is Schibsted
Grotesk (a Scandinavian grotesk) in grey ink, the logo mark is brushed silver, and tinted light blooms
behind the page give the glass something to refract. Accent per city. The hero has a one-field lot-size bar
and a CSS-built isometric lot (house, garage, unit, tree) that tilts with the pointer and resizes live
from the lot check; the unit turns clay-red when it is over a limit. Other interactions: count-up stats,
feature mockups with hover hotspots, live-updating lot check with meters, FAQ accordion, a stepper on
the process page, and on the guide a reading-progress bar, sticky scroll-spy table of contents and
anchor links on headings. Motion respects `prefers-reduced-motion`.

Two static marketing sites for the `drawkit` permit engine, one brand per city:

| Folder | Brand (placeholder) | Audience |
|---|---|---|
| `california/` | Casita Permit | Homeowners anywhere in California; state ADU law (Gov. Code 66310–66342) plus the city's own ordinance. First reviewed city: Claremont. |
| `austin/` | Second Unit Austin | Homeowners inside Austin's city limits; the HOME two- and three-unit rules. |

Each site has four pages: `index.html` (landing with a quick lot-check widget), `guide.html` (the long
rules guide with sources), `process.html` (how a permit set is made) and `start.html` (intake form).

## Machine-readable layer

Every page is built twice: once for people, once for crawlers and agents.

| What | Where | Notes |
|---|---|---|
| JSON-LD | `<head>` of every page | `Organization` + `WebSite` everywhere; `TechArticle` with `citation[]` (every official link) and `articleSection[]` on the guide; `FAQPage`, `Service` and `SoftwareApplication` on the home page; `HowTo` on the process page; `ContactPage` on start. |
| Markdown twin | `<slug>.md`, linked by `<link rel="alternate" type="text/markdown">` | Front matter (title, url, jurisdiction, published, checked, rules_json) then the page body. SVG diagrams become their captions and lettered callouts. Needs `pip install markdownify`. |
| Rules as data | `rules.json`, from `src/<site>/rules.json` | One object per rule: `id`, `topic`, plain-language `rule`, numeric `params`, `applies_to`, `source{title,url}`. Marked `status: summary` so nobody mistakes it for the engine's reviewed rule file. |
| Lot check as a function | `assets/check.js` → `window.aduLotCheck(input)` | Pure function returning JSON (`findings[]`, `flags[]`, `basis`, `disclaimer`); the form on the page is just a renderer, and the last result is embedded in the page as `<script type="application/json" class="lot-check-result">`. Inputs are documented at the top of the file. |
| llms.txt | `llms.txt`, `llms-full.txt` | Index for language models with a one-paragraph summary of the brand and the key numbers; the full file carries every page's Markdown. |
| robots.txt | `robots.txt` | Allows ordinary and AI crawlers by name (GPTBot, ClaudeBot, PerplexityBot, Google-Extended, CCBot and others) and points at `llms.txt` and the sitemap. |
| Dates | `<time datetime>` in the guide byline and footer; `published`/`modified` in `site.json`; `lastmod` in `sitemap.xml` | Bump `modified` in `site.json` whenever the rules are re-checked and rebuild. |
| Semantics | `<html data-jurisdiction>`, `<main id="content">`, `<section id>` per topic, `<article>`, `<nav aria-label>` | Section ids are stable anchors (`guide.html#setbacks`, `#parking`, ...). |

## Editing

Source lives in `src/`; the `california/` and `austin/` folders are build output.

```
src/shared/site.css      shared layout and components
src/shared/site.js       mobile menu
src/shared/img/          sample sheets from docs/
src/<site>/site.json     brand name, nav, contact, base URL, Google Fonts URL
src/<site>/theme.css     colours, typefaces, background texture
src/<site>/check.js      the quick lot-check logic for that city
src/<site>/pages/*.html  page bodies; the header block (title, description, script) ends at '---'
build.py                 wraps each page in the shared layout and copies assets
```

Rebuild after any change:

```
python3 build.py            # writes california/ and austin/
python3 build.py --serve    # and serves them at http://localhost:8000/california/ and /austin/
```

No dependencies beyond Python 3. Fonts load from Google Fonts; everything else is self-contained.

## Before launch

- Replace the placeholder brand names, emails, phone numbers and `base_url` in each `site.json`
  (check the domain and trademark first), then rebuild.
- The intake form on `start.html` posts to Web3Forms and is emailed to you. Get a free access key at
  web3forms.com by entering the inbox address (hello@…), paste it into `form_key` in `web/src/<site>/site.json`,
  rebuild. No server. The optional self-hosted backend in `web/api/` is documented in its README.
- Both guides say "Published November 2026, checked November 2026". Update the dates when the rules
  are re-checked; the Austin HOME rules are under amendment.
- The Austin rule file in `drawkit/permit/` has not been built or reviewed yet; the site describes the
  process honestly but the first Austin set will need that step.

## Deploying

Each output folder is a complete site. Options, cheapest first:

- **GitHub Pages**: one repo per domain, or one repo with two branches; set the Pages source to the
  folder. Add a `CNAME` file with the domain.
- **Netlify** (recommended, because the form works with no backend): new site from the repo,
  base directory `web`, publish directory `web/california` (second site: `web/austin`),
  build command `python3 build.py`.
- **Cloudflare Pages / Vercel**: same settings; the build only needs Python 3.

A `robots.txt` and `sitemap.xml` are generated per site from `base_url`.
