import math, re, sys, time

import requests
from bs4 import BeautifulSoup

from models import ArticleData, CategoryData, ScrapeError


class Page:
    def __init__(self, url: str, html: str):
        self.url = url
        self.html = html

    def soup(self) -> BeautifulSoup:
        return BeautifulSoup(self.html, 'html.parser')


class Scraper:
    def __init__(self, config: dict):
        self.config = config
        self.base_url = config['base_url']
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': config['user_agent']})

    # handles all the different href formats (absolute, protocol-relative, relative)
    def _full_url(self, href: str) -> str:
        if href.startswith('http'): return href
        if href.startswith('//'): return 'https:' + href
        if href.startswith('/'): return self.base_url.rstrip('/') + href
        return self.base_url + '/' + href

    # fetches a page with retries and exponential backoff so we don't get blocked
    def fetch(self, url: str) -> Page:
        delay = self.config['scrape_delay_seconds']
        timeout = self.config['request_timeout_seconds']
        retries = self.config['max_retries']
        for attempt in range(retries):
            try:
                time.sleep(delay)
                resp = self.session.get(url, timeout=timeout)
                resp.raise_for_status()
                return Page(url, resp.text)
            except requests.RequestException as e:
                if attempt == retries - 1:
                    raise ScrapeError(f'failed to fetch {url}: {e}')
                time.sleep(2 ** (attempt + 1))

    def get_categories(self) -> list[CategoryData]:
        page = self.fetch(self.base_url)
        soup = page.soup()
        categories = []
        current_section = ''

        for link in soup.find_all('a', href=True):
            href = link['href']
            if '/collection/' in href:
                current_section = link.get_text(strip=True)
                continue
            if '/category/' in href:
                name = link.get_text(strip=True)
                # strips the "(9 articles)" suffix from the category name
                name = re.sub(r'\s*\(\d+\s*articles?\)\s*', '', name).strip()
                if not name: continue
                full_url = self._full_url(href)
                categories.append(CategoryData(name=name, url=full_url, section=current_section))

        return categories

    def get_article_links(self, category: CategoryData) -> list[tuple[str, CategoryData]]:
        links = []
        page_num = 1
        while True:
            url = category.url if page_num == 1 else f'{category.url}/{page_num}?sort=name'
            try: page = self.fetch(url)
            except ScrapeError as e:
                sys.stderr.write(f'[scrape] pagination failed for {category.name}: {e}\n')
                break

            soup = page.soup()
            found = []
            for a in soup.find_all('a', href=True):
                href = a['href']
                if '/article/' in href:
                    full_url = self._full_url(href)
                    if full_url not in [l[0] for l in links] and full_url not in [f[0] for f in found]:
                        found.append((full_url, category))

            if not found: break
            links.extend(found)

            pagination = soup.find_all('a', href=re.compile(rf'{re.escape(category.url)}/\d+'))
            max_page = page_num
            for pg in pagination:
                match = re.search(r'/(\d+)\?', pg['href'])
                if match: max_page = max(max_page, int(match.group(1)))

            if page_num >= max_page: break
            page_num += 1

        # sample_percent lets us test with a smaller subset instead of all articles
        sample = self.config.get('sample_percent', 100)
        if sample < 100:
            count = max(1, math.ceil(len(links) * sample / 100))
            links = links[:count]
        return links

    def parse_article(self, url: str, category: CategoryData, article_id: str) -> ArticleData:
        page = self.fetch(url)
        soup = page.soup()

        h1 = soup.find('h1')
        title = h1.get_text(strip=True) if h1 else 'Untitled'

        content_div = soup.find(id='fullArticle')
        raw_text = content_div.get_text(separator=' ', strip=True) if content_div else ''
        word_count = len(raw_text.split())
        has_screenshots = bool(content_div and content_div.find_all('img'))

        last_updated = ''
        match = re.search(r'Last updated on\s+(.+?)(?:\n|$)', soup.get_text())
        if match: last_updated = match.group(1).strip()

        return ArticleData(
            article_id=article_id, title=title, category=category.name, url=url,
            last_updated=last_updated, topics='', content_type='',
            word_count=word_count, has_screenshots=has_screenshots, gaps='',
            content_hash=ArticleData.compute_hash(raw_text),
            section=category.section, raw_text=raw_text,
        )

    def scrape_all(self) -> list[ArticleData]:
        categories = self.get_categories()
        sys.stderr.write(f'[scrape] found {len(categories)} categories\n')
        all_links = []
        for i, cat in enumerate(categories, 1):
            sys.stderr.write(f'[scrape] category {i}/{len(categories)}: {cat.name}\n')
            try: all_links.extend(self.get_article_links(cat))
            except ScrapeError as e:
                sys.stderr.write(f'[scrape] skipping category {cat.name}: {e}\n')
                continue

        # deduplicate because the same article can show up in multiple categories
        seen = set()
        unique = []
        for url, cat in all_links:
            if url not in seen:
                seen.add(url)
                unique.append((url, cat))

        sys.stderr.write(f'[scrape] fetching {len(unique)} articles\n')
        articles = []
        for i, (url, cat) in enumerate(unique, 1):
            sys.stderr.write(f'[scrape] article {i}/{len(unique)}\n')
            try: articles.append(self.parse_article(url, cat, f'KB-{i:03d}'))
            except ScrapeError as e:
                sys.stderr.write(f'[scrape] skipping article {url}: {e}\n')
                continue
        return articles
