"""Open staged Pages artifact in a clean real Chrome, with no installed packages."""
from argparse import ArgumentParser
from contextlib import suppress
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import tempfile
from threading import Thread
import time
import urllib.error
import urllib.request

DRIVER = 'http://127.0.0.1:9515'
ELEMENT = 'element-6066-11e4-a52e-4f735466cecf'


def request(url, method='GET', data=None):
    body = None if data is None else json.dumps(data).encode()
    req = urllib.request.Request(url, body, method=method,
                                 headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            return json.load(response)['value']
    except urllib.error.HTTPError as exc:
        raise RuntimeError(exc.read().decode()) from exc


def wait(fn, label):
    for _ in range(60):
        try:
            if fn():
                return
        except OSError:
            pass
        time.sleep(.2)
    raise RuntimeError('Not ready: ' + label)


def check(origin, base):
    wait(lambda: request(DRIVER + '/status')['ready'], 'ChromeDriver')
    sid = request(DRIVER + '/session', 'POST', {'capabilities': {'alwaysMatch': {
        'browserName': 'chrome', 'goog:loggingPrefs': {'browser': 'ALL'},
        'goog:chromeOptions': {'args': [
        '--headless=new', '--disable-dev-shm-usage', '--window-size=1280,900']}}}})['sessionId']
    session = DRIVER + '/session/' + sid

    def post(path, data=None):
        return request(session + path, 'POST', data or {})

    def js(script, *args):
        return post('/execute/sync', {'script': script, 'args': args})

    def open_page(relative):
        post('/url', {'url': origin + base + relative})
        wait(lambda: js('return window.__VITEPRESS__ && !!document.querySelector(".VPNavBarTitle") && !!document.querySelector("#app").__vue_app__'), relative)
        assert js('return [...document.querySelectorAll("img[src]")].every(i => i.complete && i.naturalWidth > 0)'), 'broken image on ' + relative
        assert js('return getComputedStyle(document.querySelector(".VPNav")).position') != 'static', 'base stylesheet missing on ' + relative

    try:
        open_page('')
        assert js('return document.querySelector(".VPHero").innerText.includes("欢迎来到墨阳的空间")')
        href = base + 'markdown-examples.html'
        el = post('/element', {'using':'css selector','value':'.VPNavBarMenu a[href="' + href + '"]'})[ELEMENT]
        post('/element/' + el + '/click')
        wait(lambda: js('return location.pathname === arguments[0] && !!document.querySelector(".vp-doc")', href), 'client nav')
        assert js('return document.title.toLowerCase().includes("markdown")')
        # Direct deep URLs exercise parent-path resolution and case-sensitive chunks.
        for path in ('txt/tech/txt1.html', 'txt/match/CTF/txt1.html', 'txt/menu.html'):
            open_page(path)
        severe = [row['message'] for row in post('/log', {'type':'browser'}) if row['level']=='SEVERE']
        assert not severe, severe
        print('PASS live mount, homepage art/CSS, VitePress client navigation and direct nested articles; no severe Chrome logs')
    finally:
        with suppress(OSError, RuntimeError):
            request(session, 'DELETE')


def main():
    parser = ArgumentParser()
    parser.add_argument('--base', required=True)
    parser.add_argument('--site', required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        # HTTP server must match the GitHub Pages mount, not serve artifact at /
        target = Path(temp) / args.base.strip('/')
        shutil.copytree(args.site, target, dirs_exist_ok=True)
        with ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=temp)) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                check('http://127.0.0.1:' + str(server.server_port), args.base)
            finally:
                server.shutdown()


if __name__ == '__main__':
    main()
