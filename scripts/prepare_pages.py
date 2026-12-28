"""Prepare the existing VitePress release for its actual Pages mount; no npm build."""
from argparse import ArgumentParser
from html.parser import HTMLParser
from pathlib import Path
import json
import re
import shutil
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parent.parent
ORIGINAL_BASE = '/blog/'
DEAD = {'/test/sectionA-2', '/test/sectionA-3', '/test/setctionB-1',
        '/test/setctionB-2', '/test/setctionB-3', '/item3/3', '/item3/4'}
RELATIVE_LINKS = {
    '../../txt/tech/txt1.md': '/txt/tech/txt1',
    '../../txt/essay/txt1.md': '/txt/essay/txt1',
    '../../txt/match/CTF/txt1.md': '/txt/match/CTF/txt1',
    '../../txt/match/practice/txt1.md': '/txt/match/practice/txt1',
}
SITE_DATA = re.compile(r'window\.__VP_SITE_DATA__=JSON\.parse\(("(?:[^"\\]|\\.)*")\)')
BLOCK = re.compile(
    r'<!--\[--><div class="VPMenuLink"[^>]*><a\b[^>]*href="(/blog/[^"]+\.html)"[^>]*>.*?</a></div><!--\]-->'
)
EMPTY_GROUP = re.compile(
    r'<!--\[--><div class="VPMenuGroup"[^>]*><p class="title"[^>]*>item-3-B</p><!--\[--><!--\]--></div><!--\]-->'
)


def navigation(items):
    rows = []
    for item in items:
        if item.get('link') in DEAD:
            continue
        if 'link' in item:
            item['link'] = RELATIVE_LINKS.get(item['link'], item['link'])
        if 'items' in item:
            item['items'] = navigation(item['items'])
            if not item['items']:
                continue
        rows.append(item)
    return rows


def rewrite_html(text, base):
    matches = list(SITE_DATA.finditer(text))
    if len(matches) != 1:
        raise ValueError('Expected exactly one VitePress site config')
    data = json.loads(json.loads(matches[0][1]))
    if data.get('base') != ORIGINAL_BASE:
        raise ValueError('Unexpected original base')
    data['base'] = base
    data['themeConfig']['logo'] = '/assets/logo5.png'
    data['themeConfig']['nav'] = navigation(data['themeConfig']['nav'])
    compact = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    # Escaping "<" prevents accidental HTML script markup in embedded JSON.
    embedded = json.dumps(compact, ensure_ascii=False).replace('<', r'\u003c')
    part = text[:matches[0].start()] + 'window.__VP_SITE_DATA__=JSON.parse(' + embedded + ')' + text[matches[0].end():]
    # Match only generated nav wrappers, leave authored page content untouched.
    part = BLOCK.sub(lambda m: '' if '/' + m[1][len(ORIGINAL_BASE):-5] in DEAD else m[0], part)
    part = EMPTY_GROUP.sub('', part)
    part = part.replace('href="/blog/', 'href="' + base).replace('src="/blog/', 'src="' + base)
    for src, target in RELATIVE_LINKS.items():
        old = '../' + src.removeprefix('../../').removesuffix('.md') + '.html'
        part = part.replace('href="' + old + '"', 'href="' + base + target.lstrip('/') + '.html"')
    part = part.replace('href="../assets/logo2.jpg"', 'href="' + base + 'assets/logo2.jpg"')
    part = part.replace('src="../assets/logo5.png"', 'src="' + base + 'assets/logo5.png"')
    return part


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.refs = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in {'href', 'src', 'poster'} and value:
                self.refs.append(value)


def verify(site, base):
    all_pages = sorted(site.rglob('*.html'))
    expected_pages = {p.relative_to(ROOT) for p in ROOT.glob('*.html')}
    expected_pages |= {p.relative_to(ROOT) for p in (ROOT / 'txt').rglob('*.html')}
    assert {p.relative_to(site) for p in all_pages} == expected_pages
    assert {'index.html', '404.html', 'txt/menu.html'}.issubset({str(p) for p in expected_pages})
    errors, count = [], 0

    def check(ref, page):
        nonlocal count
        parsed = urlsplit(ref)
        if parsed.scheme or parsed.netloc or not parsed.path:
            return
        url = urlsplit(urljoin(base + page, ref)).path
        if not url.startswith(base):
            errors.append((page, ref, 'outside Pages base'))
            return
        target = site / unquote(url[len(base):])
        if target.is_dir():
            target /= 'index.html'
        count += 1
        if not target.is_file():
            errors.append((page, ref, 'missing'))

    for p in all_pages:
        relative = p.relative_to(site).as_posix()
        for ref in Page(p.read_text(encoding='utf-8')).refs:
            check(ref, relative)
        info = json.loads(json.loads(SITE_DATA.search(p.read_text(encoding='utf-8'))[1]))
        assert info['base'] == base
    for p in site.rglob('*.css'):
        for match in re.finditer(r'url\(\s*["\']?(/[^)"\']+)["\']?\s*\)', p.read_text(encoding='utf-8')):
            check(match[1], p.relative_to(site).as_posix())
    # VitePress dynamically imports these hashed chunks when users navigate.
    hashes = json.loads((site / 'hashmap.json').read_text())
    assets = site / 'assets'
    names = {x.name.lower() for x in assets.glob('*.js')}
    for name, digest in hashes.items():
        for suffix in ('.js', '.lean.js'):
            assert (name + '.' + digest + suffix).lower() in names, (name, digest, suffix)
    if errors:
        raise ValueError('\n'.join(map(str, errors)))
    print(f'PASS {len(all_pages)} preserved pages, {count} local references, {len(hashes)} dynamic route pairs')


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r'/(?:[A-Za-z0-9._-]+/)*', args.base) or '..' in args.base.split('/'):
        raise ValueError('Invalid site base')
    out = args.output.resolve()
    if out.exists():
        raise ValueError('Output must be a new directory')
    out.mkdir(parents=True)
    for f in ROOT.glob('*.html'):
        shutil.copy2(f, out / f.name)
    for f in ('vp-icons.css', 'hashmap.json', 'LICENSE'):
        shutil.copy2(ROOT / f, out / f)
    for d in ('assets', 'txt'):
        shutil.copytree(ROOT / d, out / d)
    (out / '.nojekyll').touch()
    for p in out.rglob('*.html'):
        p.write_text(rewrite_html(p.read_text(encoding='utf-8'), args.base), encoding='utf-8')
    # VitePress router and lazy chunk preloader embed the build-time base.
    framework = list((out / 'assets/chunks').glob('framework.*.js'))
    if len(framework) != 1:
        raise ValueError('Expected exactly one generated framework chunk')
    js = framework[0].read_text(encoding='utf-8')
    if js.count('"/blog/"') != 2:
        raise ValueError('Unexpected VitePress router base; audit new release before publishing')
    framework[0].write_text(js.replace('"/blog/"', '"' + args.base + '"'), encoding='utf-8')
    for p in out.rglob('*.css'):
        p.write_text(p.read_text(encoding='utf-8').replace('/blog/assets/', args.base + 'assets/'), encoding='utf-8')
    verify(out, args.base)


if __name__ == '__main__':
    main()
