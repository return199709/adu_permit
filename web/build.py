#!/usr/bin/env python3
"""Build the two ADU permit sites from src/ into plain static folders.

  python3 build.py            # writes california/ and austin/
  python3 build.py --serve    # also serves them on http://localhost:8000/<site>/

Each site is src/<site>/site.json (brand, nav, contact, dates) plus pages in src/<site>/pages/*.html.
A page file starts with a small header block (key: value lines) ending in a line of '---',
followed by the page body. Shared CSS, JS and images live in src/shared and are copied into
each site's assets/ folder, so every output folder deploys on its own.

For every page the build also writes what machines read:
  <slug>.md        a Markdown twin of the page (front matter + body), linked from <head>
  JSON-LD          Organization/WebSite on every page; TechArticle on the guide (with citations),
                   FAQPage on the home page, HowTo on the process page, ContactPage on start
  rules.json       the city's rules as data, one source URL per rule (copied from src/<site>/)
  llms.txt         an index for language models; llms-full.txt carries every page's Markdown
  robots.txt       allows ordinary and AI crawlers and points at llms.txt and the sitemap
  sitemap.xml
The Markdown twins need the `markdownify` package (pip install markdownify); without it the
build still runs and says what it skipped.
"""
import json, os, re, shutil, sys, html as htmlmod, http.server, socketserver, functools

try:
    from markdownify import markdownify as to_md
except ImportError:  # pragma: no cover
    to_md = None

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, 'src')
SITES = ['california', 'austin']

LAYOUT = """<!DOCTYPE html>
<html lang="en" data-jurisdiction="{jurisdiction}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{description}">
<meta name="robots" content="index,follow,max-snippet:-1,max-image-preview:large">
<link rel="canonical" href="{url}">
<link rel="alternate" type="text/markdown" href="{slug}.md" title="This page as Markdown">
<link rel="alternate" type="application/json" href="rules.json" title="{jurisdiction} ADU rules as JSON">
<link rel="alternate" type="text/plain" href="llms.txt" title="llms.txt">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{description}">
<meta property="og:type" content="{og_type}">
<meta property="og:url" content="{url}">
<meta property="og:site_name" content="{brand}">
<meta property="og:image" content="{base_url}assets/img/sheet-a2.png">
<meta name="twitter:card" content="summary_large_image">
{article_meta}<link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{fonts_url}">
<link rel="stylesheet" href="assets/site.css">
<link rel="stylesheet" href="assets/theme.css">
<script type="application/ld+json">
{jsonld}
</script>
</head>
<body class="page-{slug}">
<header class="site-head">
  <div class="wrap">
    <a class="wordmark" href="index.html"><svg class="glyph" viewBox="0 0 24 24" aria-hidden="true"><defs><linearGradient id="pt-{slug}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fbfbfa"/><stop offset=".3" stop-color="#c9ccd0"/><stop offset=".55" stop-color="#8f949a"/><stop offset=".75" stop-color="#d4d7da"/><stop offset="1" stop-color="#9a9fa5"/></linearGradient></defs><g fill="none" stroke="url(#pt-{slug})" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="M3 11l9-7 9 7v9H3z"/><path d="M14 20v-6h-4v6"/></g></svg><span class="name">{brand}</span></a>
    <button class="menu-toggle" aria-expanded="false" aria-controls="nav">Menu</button>
    <nav class="site-nav" id="nav" aria-label="Site">
{nav}
      <a class="btn" href="start.html">{cta}</a>
    </nav>
  </div>
</header>
<main id="content">
{body}
</main>
<footer class="site-foot">
  <div class="wrap">
    <div>
      <a class="wordmark" href="index.html"><svg class="glyph" viewBox="0 0 24 24" aria-hidden="true"><defs><linearGradient id="pt-{slug}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fbfbfa"/><stop offset=".3" stop-color="#c9ccd0"/><stop offset=".55" stop-color="#8f949a"/><stop offset=".75" stop-color="#d4d7da"/><stop offset="1" stop-color="#9a9fa5"/></linearGradient></defs><g fill="none" stroke="url(#pt-{slug})" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="M3 11l9-7 9 7v9H3z"/><path d="M14 20v-6h-4v6"/></g></svg><span class="name">{brand}</span></a>
      <p class="tagline">{tagline}</p>
    </div>
    <div>
      <h4>Site</h4>
      <ul>
{footnav}
      </ul>
    </div>
    <div>
      <h4>For machines</h4>
      <ul>
        <li><a href="{slug}.md">This page as Markdown</a></li>
        <li><a href="rules.json">Rules as JSON</a></li>
        <li><a href="llms.txt">llms.txt</a></li>
      </ul>
    </div>
    <div>
      <h4>Contact</h4>
      <ul>
        <li><a href="mailto:{email}">{email}</a></li>
        <li><a href="tel:{phone_raw}">{phone}</a></li>
        <li>{city_line}</li>
      </ul>
    </div>
    <div class="legal">
      <span>&copy; 2026 {legal_name}. {legal_note}</span>
      <span>Not a survey, a stamped drawing, or legal advice. Confirm every rule with the city. Rules checked <time datetime="{modified}">{modified_h}</time>.</span>
    </div>
  </div>
</footer>
<script src="assets/site.js"></script>
{scripts}
</body>
</html>
"""


def read_page(path):
    head, body, in_head = {}, [], True
    with open(path, encoding='utf-8') as f:
        for line in f:
            if in_head:
                if line.strip() == '---':
                    in_head = False
                elif ':' in line:
                    k, v = line.split(':', 1)
                    head[k.strip()] = v.strip()
            else:
                body.append(line)
    return head, ''.join(body)


def strip_tags(s):
    return htmlmod.unescape(re.sub(r'<[^>]+>', '', s)).strip()


def human_date(iso):
    y, m, d = iso.split('-')
    months = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
    return '%d %s %s' % (int(d), months[int(m) - 1], y)


def abs_url(cfg, slug):
    return cfg['base_url'] + ('' if slug == 'index' else slug + '.html')


# ---------- structured data ----------

def org_graph(cfg):
    org = {
        '@type': 'Organization', '@id': cfg['base_url'] + '#org', 'name': cfg['brand'], 'url': cfg['base_url'],
        'description': cfg['tagline'], 'email': cfg['email'], 'telephone': cfg['phone'],
        'areaServed': cfg['area_served'], 'logo': cfg['base_url'] + 'assets/favicon.svg',
    }
    site = {'@type': 'WebSite', '@id': cfg['base_url'] + '#site', 'url': cfg['base_url'], 'name': cfg['brand'], 'publisher': {'@id': cfg['base_url'] + '#org'}, 'inLanguage': 'en'}
    return org, site


def jsonld_for(cfg, slug, head, body):
    org, site = org_graph(cfg)
    url = abs_url(cfg, slug)
    page = {'@type': 'WebPage', '@id': url, 'url': url, 'name': head.get('title', cfg['brand']), 'description': head.get('description', ''),
            'isPartOf': {'@id': cfg['base_url'] + '#site'}, 'dateModified': cfg['modified'], 'inLanguage': 'en'}
    graph = [org, site, page]
    if slug == 'guide':
        cites = []
        for m in re.finditer(r'<(?:p class="sources"|ul class="official")>(.*?)</(?:p|ul)>', body, re.S):
            for href, text in re.findall(r'<a href="([^"]+)">(.*?)</a>', m.group(1), re.S):
                if href.startswith('http') and href not in [c['url'] for c in cites]:
                    cites.append({'@type': 'CreativeWork', 'name': strip_tags(text), 'url': href})
        sections = [strip_tags(h) for h in re.findall(r'<section id="[^"]+">\s*<h2>(.*?)</h2>', body, re.S)]
        page['@type'] = ['WebPage', 'ItemPage']
        graph.append({
            '@type': 'TechArticle', '@id': url + '#article', 'headline': strip_tags(re.search(r'<h1>(.*?)</h1>', body, re.S).group(1)),
            'description': head.get('description', ''), 'url': url, 'mainEntityOfPage': {'@id': url},
            'author': {'@id': cfg['base_url'] + '#org'}, 'publisher': {'@id': cfg['base_url'] + '#org'},
            'datePublished': cfg['published'], 'dateModified': cfg['modified'], 'inLanguage': 'en',
            'about': [{'@type': 'Thing', 'name': 'Accessory dwelling unit'}, {'@type': 'Place', 'name': cfg['area_served']}],
            'spatialCoverage': {'@type': 'Place', 'name': cfg['area_served']},
            'articleSection': sections, 'citation': cites,
            'encoding': [{'@type': 'MediaObject', 'encodingFormat': 'text/markdown', 'contentUrl': cfg['base_url'] + 'guide.md'},
                         {'@type': 'DataDownload', 'encodingFormat': 'application/json', 'contentUrl': cfg['base_url'] + 'rules.json', 'name': 'Rules as JSON'}],
        })
    elif slug == 'index':
        faqs = [{'@type': 'Question', 'name': strip_tags(q), 'acceptedAnswer': {'@type': 'Answer', 'text': strip_tags(a)}}
                for q, a in re.findall(r'<details><summary>(.*?)<span class="plus"></span></summary><div class="body"><p>(.*?)</p></div></details>', body, re.S)]
        graph.append({'@type': 'FAQPage', '@id': url + '#faq', 'mainEntity': faqs})
        graph.append({
            '@type': 'Service', '@id': url + '#service', 'name': cfg['service_name'], 'serviceType': 'Permit drawing set for an accessory dwelling unit',
            'provider': {'@id': cfg['base_url'] + '#org'}, 'areaServed': cfg['area_served'], 'description': cfg['tagline'],
            'offers': {'@type': 'Offer', 'name': 'Lot check', 'price': '0', 'priceCurrency': 'USD', 'description': 'Zoning, the rules that apply and a fixed price for the drawing set, within two working days.'},
            'hasOfferCatalog': {'@type': 'OfferCatalog', 'name': 'Deliverables', 'itemListElement': [
                {'@type': 'Offer', 'itemOffered': {'@type': 'Product', 'name': 'Cover sheet with code check'}},
                {'@type': 'Offer', 'itemOffered': {'@type': 'Product', 'name': 'Site and roof plan'}},
                {'@type': 'Offer', 'itemOffered': {'@type': 'Product', 'name': 'Floor plan of the new unit'}}]},
        })
        graph.append({'@type': 'SoftwareApplication', '@id': url + '#lotcheck', 'name': cfg['brand'] + ' quick lot check', 'applicationCategory': 'Calculator',
                      'operatingSystem': 'Web browser', 'url': url + '#check', 'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'USD'},
                      'description': 'In-browser check of a lot against the %s ADU rules. Exposed as window.aduLotCheck(input) in assets/check.js; the result is JSON.' % cfg['area_served']})
    elif slug == 'process':
        steps = [{'@type': 'HowToStep', 'position': i + 1, 'name': strip_tags(h), 'text': strip_tags(p)}
                 for i, (h, p) in enumerate(re.findall(r'<div class="pane"[^>]*><h3>(.*?)</h3><p>(.*?)</p></div>', body, re.S))]
        graph.append({'@type': 'HowTo', '@id': url + '#howto', 'name': 'How a permit drawing set is made', 'description': head.get('description', ''), 'step': steps,
                      'supply': [{'@type': 'HowToSupply', 'name': 'Lot and building measurements'}, {'@type': 'HowToSupply', 'name': 'Deed, plat and recorded easements'}, {'@type': 'HowToSupply', 'name': 'Photographs of meters, cleanout and trees'}],
                      'tool': [{'@type': 'HowToTool', 'name': 'drawkit permit engine'}]})
    elif slug == 'start':
        page['@type'] = 'ContactPage'
    return json.dumps({'@context': 'https://schema.org', '@graph': graph}, indent=1, ensure_ascii=False)


# ---------- markdown twin ----------

def body_to_markdown(cfg, slug, head, body):
    if to_md is None:
        return None
    b = body
    b = re.sub(r'<svg.*?</svg>', '', b, flags=re.S)
    b = re.sub(r'<div class="stage".*?</section>', '</section>', b, flags=re.S)
    b = re.sub(r'<form class="bar".*?</form>', '', b, flags=re.S)
    b = re.sub(r'<p class="proof">.*?</p>', '', b, flags=re.S)
    b = re.sub(r'<div class="stat">.*?<span class="n" data-count="([^"]+)">(?:<small>(.*?)</small>)?</span><span class="l">(.*?)</span><p>(.*?)</p></div>', lambda m: '<li><b>%s %s, %s.</b> %s</li>' % (m.group(1), m.group(2) or '', m.group(3), m.group(4)), b, flags=re.S)
    b = re.sub(r'<div class="stats[^"]*">(.*?)</div>\s*<p class="center"', r'<ul>\1</ul><p class="center"', b, flags=re.S)
    b = re.sub(r'<div class="slide"[^>]*><div class="art">.*?</div><div class="copy"><span class="n" data-count="([^"]+)"><small>(.*?)</small></span><span class="l">(.*?)</span><p>(.*?)</p></div></div>', lambda m: '<li><b>%s %s, %s.</b> %s</li>' % (m.group(1), m.group(2), m.group(3), m.group(4)), b, flags=re.S)
    b = re.sub(r'<div class="slides"[^>]*>\s*<div class="track">(.*?)</div>\s*<div class="nav">.*?</div>\s*</div>', r'<ul>\1</ul>', b, flags=re.S)
    b = re.sub(r'<div class="tabs" role="tablist"[^>]*>.*?</div>', '', b, flags=re.S)
    b = re.sub(r'<div class="panes">(.*?</div>)\s*</div>\s*</div>', lambda m: '<ol>' + re.sub(r'<div class="pane"[^>]*><h3>(.*?)</h3><p>(.*?)</p></div>', r'<li><b>\1.</b> \2</li>', m.group(1), flags=re.S) + '</ol>', b, flags=re.S)
    b = re.sub(r'<div class="sheet-card"><span class="no">(.*?)</span><h3>(.*?)</h3><p>(.*?)</p></div>', r'<h3>\1 \2</h3><p>\3</p>', b, flags=re.S)
    b = re.sub(r'<span class="chip[^"]*">(.*?)</span>', r'\1', b, flags=re.S)
    b = re.sub(r'<span class="kicker">(.*?)</span>', '', b, flags=re.S)
    b = re.sub(r'<form.*?</form>', '<p><em>The form is interactive on the HTML page at %s#check. Machines can call <code>window.aduLotCheck(input)</code> from %sassets/check.js, or read the rules at %srules.json.</em></p>' % (abs_url(cfg, 'index'), cfg['base_url'], cfg['base_url']) if slug == 'index' else '', b, flags=re.S)
    b = re.sub(r'<div class="result".*?</div>', '', b, flags=re.S)
    b = re.sub(r'<div class="sheet-stack">.*?</div>\s*</div>\s*</div>', '', b, flags=re.S)
    b = re.sub(r'<p class="kicker">.*?</p>', '', b, flags=re.S)
    b = re.sub(r'<a class="btn[^"]*" href="[^"]*">(.*?)</a>', '', b, flags=re.S)
    b = re.sub(r'<button[^>]*>.*?</button>', '', b, flags=re.S)
    b = re.sub(r'<div class="plate">(.*?)</div>', r'\1', b, flags=re.S)
    # definition lists -> lines
    b = re.sub(r'<dl class="callouts">(.*?)</dl>', lambda m: '<p>' + re.sub(r'<dt>(.*?)</dt>\s*<dd>(.*?)</dd>', r'<b>\1.</b> \2<br>', m.group(1), flags=re.S) + '</p>', b, flags=re.S)
    b = re.sub(r'<div class="rule-card"[^>]*>(.*?)</dl>\s*</div>', lambda m: '<p>' + re.sub(r'<dt>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>', r'<b>\1:</b> \2<br>', re.sub(r'<span class="id">(.*?)</span>\s*<h4>(.*?)</h4>\s*<dl>', r'<b>\2</b> (<code>\1</code>)<br>', m.group(1), flags=re.S), flags=re.S) + '</p>', b, flags=re.S)
    b = re.sub(r'<details><summary>(.*?)<span class="plus"></span></summary><div class="body">(.*?)</div></details>', r'<h3>\1</h3>\2', b, flags=re.S)
    b = re.sub(r'<ul class="official">(.*?)</ul>', lambda m: '<ul>' + re.sub(r'<span>(.*?)</span>', r' — \1', m.group(1), flags=re.S) + '</ul>', b, flags=re.S)
    b = re.sub(r'<div class="card"><span class="n">(.*?)</span><h3>(.*?)</h3><p>(.*?)</p></div>', r'<h3>\1: \2</h3><p>\3</p>', b, flags=re.S)
    b = re.sub(r'<li><div><h3>(.*?)</h3><p>(.*?)</p></div></li>', r'<li><b>\1.</b> \2</li>', b, flags=re.S)
    md = to_md(b, heading_style='ATX', bullets='-', strip=['img'])
    md = re.sub(r'\n{3,}', '\n\n', md).strip()
    # relative links -> absolute
    md = re.sub(r'\]\((?!https?://|mailto:|tel:|#)([^)]+)\)', lambda m: '](' + cfg['base_url'] + m.group(1) + ')', md)
    front = [
        '---',
        'title: "%s"' % head.get('title', cfg['brand']).replace('"', "'"),
        'description: "%s"' % head.get('description', '').replace('"', "'"),
        'url: %s' % abs_url(cfg, slug),
        'site: %s' % cfg['brand'],
        'jurisdiction: %s' % cfg['area_served'],
        'published: %s' % cfg['published'],
        'checked: %s' % cfg['modified'],
        'rules_json: %srules.json' % cfg['base_url'],
        'contact: %s' % cfg['email'],
        'note: Plain-language guidance with a source link per rule. Not a survey, a stamped drawing, or legal advice.',
        '---', '',
    ]
    return '\n'.join(front) + md + '\n'


# ---------- site build ----------

def build_site(site):
    sdir = os.path.join(SRC, site)
    out = os.path.join(ROOT, site)
    cfg = json.load(open(os.path.join(sdir, 'site.json'), encoding='utf-8'))
    os.makedirs(os.path.join(out, 'assets', 'img'), exist_ok=True)
    for name in os.listdir(os.path.join(SRC, 'shared')):
        p = os.path.join(SRC, 'shared', name)
        if os.path.isdir(p):
            shutil.copytree(p, os.path.join(out, 'assets', name), dirs_exist_ok=True)
        else:
            shutil.copy(p, os.path.join(out, 'assets', name))
    for name in ('theme.css', 'favicon.svg'):
        p = os.path.join(sdir, name)
        if os.path.exists(p):
            shutil.copy(p, os.path.join(out, 'assets', name))
    # rules.json: validate, stamp, copy
    rules = json.load(open(os.path.join(sdir, 'rules.json'), encoding='utf-8'))
    rules['checked'] = cfg['modified']
    rules['canonical'] = cfg['base_url'] + 'rules.json'
    rules['html_guide'] = cfg['base_url'] + 'guide.html'
    rules['markdown_guide'] = cfg['base_url'] + 'guide.md'
    json.dump(rules, open(os.path.join(out, 'rules.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)

    pages_dir = os.path.join(sdir, 'pages')
    pages = sorted(f for f in os.listdir(pages_dir) if f.endswith('.html'))
    md_index, md_full = [], []
    byline = ('By %s. Published <time datetime="%s">%s</time>. Checked on <time datetime="%s">%s</time> against the official pages linked in each section.'
              % (cfg['brand'], cfg['published'], human_date(cfg['published']), cfg['modified'], human_date(cfg['modified'])))
    for fn in pages:
        head, body = read_page(os.path.join(pages_dir, fn))
        body = body.replace('{{byline}}', byline).replace('{{form_endpoint}}', cfg.get('form_endpoint', '')).replace('{{form_key}}', cfg.get('form_key', ''))\
                    .replace('{{email}}', cfg['email']).replace('{{phone}}', cfg['phone']).replace('{{phone_tel}}', re.sub(r'\D', '', cfg['phone']))
        slug = fn[:-5]
        if slug == 'guide':
            toc = re.search(r'<nav class="toc"[^>]*>.*?<ol>(.*?)</ol>', body, re.S)
            side = '<aside class="side" aria-label="On this page"><h2>On this page</h2><ol>%s</ol></aside>' % toc.group(1) if toc else ''
            body = body.replace('<article class="article">\n  <div class="measure">', '<div class="guide-layout">\n<article class="article">', 1)
            body = re.sub(r'\n  </div>\n</article>', '\n</article>\n' + side + '\n</div>', body, count=1)
        nav = '\n'.join('      <a href="%s.html"%s>%s</a>' % (s, ' aria-current="page"' if s == slug else '', label) for s, label in cfg['nav'])
        footnav = '\n'.join('        <li><a href="%s.html">%s</a></li>' % (s, label) for s, label in cfg['nav'])
        scripts = ''
        if head.get('script'):
            scripts = '<script src="assets/%s"></script>' % head['script']
            shutil.copy(os.path.join(sdir, head['script']), os.path.join(out, 'assets', head['script']))
        title = head.get('title', cfg['brand']) + ' · ' + cfg['brand']
        article_meta = ''
        if slug == 'guide':
            article_meta = '<meta property="article:published_time" content="%s">\n<meta property="article:modified_time" content="%s">\n' % (cfg['published'], cfg['modified'])
        html = LAYOUT.format(
            title=title, description=head.get('description', cfg['tagline']), url=abs_url(cfg, slug), base_url=cfg['base_url'],
            og_type='article' if slug == 'guide' else 'website', article_meta=article_meta, jurisdiction=cfg['area_served'],
            fonts_url=cfg['fonts_url'], slug=slug, brand=cfg['brand'], where=cfg['where'], jsonld=jsonld_for(cfg, slug, head, body),
            nav=nav, footnav=footnav, cta=cfg['cta'], body=body, tagline=cfg['tagline'],
            email=cfg['email'], phone=cfg['phone'], phone_raw=cfg['phone'].replace('-', '').replace(' ', ''), city_line=cfg['city_line'],
            legal_name=cfg['legal_name'], legal_note=cfg.get('legal_note', 'All rights reserved.'), scripts=scripts,
            modified=cfg['modified'], modified_h=human_date(cfg['modified']))
        with open(os.path.join(out, fn), 'w', encoding='utf-8') as f:
            f.write(html)
        md = body_to_markdown(cfg, slug, head, body)
        if md:
            with open(os.path.join(out, slug + '.md'), 'w', encoding='utf-8') as f:
                f.write(md)
            md_full.append(md)
        md_index.append((slug, head.get('title', cfg['brand']), head.get('description', '')))

    # llms.txt
    lines = ['# %s' % cfg['brand'], '', '> %s' % cfg['tagline'], '',
             cfg['llms_summary'], '',
             'Every rule on this site links to the official page it comes from; rules were last checked on %s. ' % cfg['modified'] +
             'The site is not a survey, a stamped drawing, or legal advice. Prices: the lot check is free; the drawing set is quoted per lot.', '',
             '## Pages (Markdown)', '']
    for slug, t, d in md_index:
        lines.append('- [%s](%s%s.md): %s' % (t, cfg['base_url'], slug, d))
    lines += ['', '## Data', '',
              '- [rules.json](%srules.json): %s ADU rules as JSON, one object per rule with id, topic, plain-language rule, numeric params and a source URL.' % (cfg['base_url'], cfg['area_served']),
              '- [check.js](%sassets/check.js): the quick lot check as a pure function, `window.aduLotCheck(input) -> result` (JSON). Inputs and outputs are documented at the top of the file.' % cfg['base_url'],
              '- [sitemap.xml](%ssitemap.xml)' % cfg['base_url'],
              '', '## Contact', '', '- Email: %s' % cfg['email'], '- Phone: %s' % cfg['phone'], '- %s' % cfg['city_line'],
              '', '## Optional', '', '- [llms-full.txt](%sllms-full.txt): every page above in one file.' % cfg['base_url'], '']
    open(os.path.join(out, 'llms.txt'), 'w', encoding='utf-8').write('\n'.join(lines))
    if md_full:
        open(os.path.join(out, 'llms-full.txt'), 'w', encoding='utf-8').write('\n\n\n'.join(md_full))

    # robots + sitemap
    with open(os.path.join(out, 'robots.txt'), 'w') as f:
        f.write('# %s. Human and machine readers are both welcome.\n# Machine-readable versions: /llms.txt, /<page>.md, /rules.json\n\n' % cfg['brand'])
        f.write('User-agent: *\nAllow: /\n\n')
        for bot in ('GPTBot', 'ChatGPT-User', 'OAI-SearchBot', 'ClaudeBot', 'Claude-User', 'Claude-SearchBot', 'anthropic-ai', 'PerplexityBot', 'Perplexity-User', 'Google-Extended', 'Applebot-Extended', 'CCBot', 'Bytespider', 'Amazonbot', 'meta-externalagent', 'DuckAssistBot', 'cohere-ai', 'YouBot'):
            f.write('User-agent: %s\nAllow: /\n\n' % bot)
        f.write('Sitemap: %ssitemap.xml\n' % cfg['base_url'])
    with open(os.path.join(out, 'sitemap.xml'), 'w') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        for fn in pages:
            f.write('  <url><loc>%s</loc><lastmod>%s</lastmod></url>\n' % (abs_url(cfg, fn[:-5]), cfg['modified']))
        f.write('</urlset>\n')
    print('built', site, '->', out, '(%d pages%s)' % (len(pages), '' if to_md else '; markdown twins skipped: pip install markdownify'))


if __name__ == '__main__':
    for s in SITES:
        build_site(s)
    if '--serve' in sys.argv:
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
        with socketserver.TCPServer(('', 8000), handler) as httpd:
            print('serving on http://localhost:8000/california/ and /austin/')
            httpd.serve_forever()
