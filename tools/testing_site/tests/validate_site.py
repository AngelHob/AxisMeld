#!/usr/bin/env python3
"""Check public release links and ensure visitor tracking is absent."""
import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
REPO = 'https://github.com/AngelHob/AxisMeld'


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = {}
        self.local = []
        self.intros = {}

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        assert tag not in {'input', 'textarea', 'select', 'iframe'}
        assert not any(name.startswith('on') for name in data)
        if tag == 'a' and 'id' in data:
            assert data['id'] not in self.links
            self.links[data['id']] = data['href']
        for attr in ('href', 'src', 'poster'):
            if attr not in data:
                continue
            url = data[attr]
            # The bilingual player is deployed independently on gh-pages.
            if url.startswith('./media/intro/'):
                match = re.fullmatch(r'\./media/intro/\?v=zh-(short|long)&edition=([1-9][0-9]*)', url)
                assert tag == 'a' and attr == 'href' and match, url
                length, edition = match.groups()
                assert length not in self.intros, url
                self.intros[length] = edition
            elif url.startswith('./'):
                path = (ROOT / url).resolve()
                assert path.is_relative_to(ROOT) and path.is_file(), url
                self.local.append(url)
            else:
                assert tag == 'a' and (url == REPO or url.startswith((REPO + '/', '#')) or
                                       url == 'https://www.bilibili.com/video/BV16yS8ztEuN/'), url


def check_source_link(url, tag, package_summary):
    if not re.fullmatch(re.escape(REPO) + r'/tree/[0-9a-f]{40}', url):
        raise ValueError(f'Invalid source link: {url}')
    if package_summary is None:
        return
    # Draft HTML may predate a corrected build. Compare with the shipped source,
    # not the later commit containing release notes and the page itself.
    package = json.loads(package_summary.read_bytes())
    if (package['action'] != 'package' or package['status'] != 'PASS' or
            package['rehearsal'] is not False or package['tag'] != tag):
        raise ValueError(f'Expected a successful release package for {tag}')
    if url != f"{REPO}/tree/{package['sourceCommit']}":
        raise ValueError(f"Source link does not match {tag} package commit {package['sourceCommit']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package-summary', type=Path, help='Final Windows delivery summary.json')
    args = parser.parse_args()
    config = json.loads((ROOT / 'config.json').read_bytes())
    tag = config['buildId']
    assert re.fullmatch(r'axismeld-\d+\.\d+\.\d+-preview', tag)
    assert config['repoUrl'] == REPO and config['releaseUrl'] == REPO + '/releases/tag/' + tag
    page = Page()
    html = (ROOT / 'index.html').read_text('utf-8')
    js = (ROOT / 'app.mjs').read_text('utf-8')
    page.feed(html)
    assert set(page.intros) == {'short', 'long'} and page.intros['short'] == page.intros['long']
    for marker in ('catalog.json', 'localStorage', 'sessionStorage', 'indexedDB', 'test-list', '验收清单',
                   '测试清单', '{{ACCESS_NOTE}}', 'innerHTML', 'fetch(', 'XMLHttpRequest', 'sendBeacon'):
        assert marker not in html + js, marker
    for kind in ('setup', 'zip'):
        assert page.links[kind + '-link'] == f"{REPO}/releases/download/{tag}/" + config['windowsDownloads'][kind]
    assert page.links['download-link'] == config['releaseUrl']
    assert page.links['feedback-new-link'] == REPO + '/issues/new?template=axismeld-test.yml'
    assert page.links['feedback-list-link'] == REPO + '/issues'
    assert page.links['demo-bilibili'] == 'https://www.bilibili.com/video/' + config['demoBvid'] + '/'
    check_source_link(page.links['source-link'], tag, args.package_summary)
    print(json.dumps(dict(result='passed', build=tag, links=len(page.links), assets=len(page.local), intros=page.intros)))


if __name__ == '__main__':
    main()
