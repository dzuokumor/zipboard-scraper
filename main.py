import json, sys

from analysis import Analyzer
from reporting import Reporter
from scraping import Scraper
from scheduling import Scheduler
from storage import Diff, Store


def load_config() -> dict:
    with open('config.json', 'r', encoding='utf-8') as f:
        return json.load(f)

# this is the main pipeline, runs all 5 stages in order
def run_once(config: dict) -> None:
    store = Store(config)
    # backup current articles before we overwrite them so we can diff later
    store.rotate()

    scraper = Scraper(config)
    articles = scraper.scrape_all()

    old_articles = store.load_previous()
    diff = Diff(old_articles, articles)

    # only re-analyze articles that are new or changed, reuse cached llm results for the rest
    old_map = {a.url: a for a in old_articles}
    needs_analysis = diff.added() + diff.modified()
    unchanged = diff.unchanged()
    for article in unchanged:
        cached = old_map.get(article.url)
        if cached:
            article.topics = cached.topics
            article.content_type = cached.content_type
            article.gaps = cached.gaps

    analyzer = Analyzer(config)
    if needs_analysis:
        analyzer.analyze_all(needs_analysis)

    all_articles = sorted(needs_analysis + unchanged, key=lambda a: a.article_id)

    gaps = analyzer.detect_gaps(all_articles)
    outlines = analyzer.generate_outlines(gaps) if gaps else []

    reporter = Reporter(config)
    reporter.build_catalog(all_articles)
    reporter.build_gap_report(gaps, outlines)
    path = reporter.save()
    store.save(all_articles)

    print(f'done. {len(all_articles)} articles, {len(gaps)} gaps. report: {path}')


if __name__ == '__main__':
    cfg = load_config()
    if '--schedule' in sys.argv:
        Scheduler(cfg, run_once).start()
    else:
        run_once(cfg)
