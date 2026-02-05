import json, os, shutil

from models import ArticleData


class Store:
    def __init__(self, config: dict):
        self.data_dir = config['data_dir']
        self.articles_path = os.path.join(self.data_dir, config['articles_filename'])
        self.previous_path = os.path.join(self.data_dir, config['previous_articles_filename'])
        os.makedirs(self.data_dir, exist_ok=True)

    def load(self) -> list[ArticleData]:
        if not os.path.exists(self.articles_path): return []
        with open(self.articles_path, 'r', encoding='utf-8') as f:
            return [ArticleData.from_dict(d) for d in json.load(f)]

    def save(self, articles: list[ArticleData]) -> None:
        with open(self.articles_path, 'w', encoding='utf-8') as f:
            json.dump([a.to_dict() for a in articles], f, indent=2, ensure_ascii=False)

    # copies current to previous so we have a snapshot to compare against
    def rotate(self) -> None:
        if os.path.exists(self.articles_path):
            shutil.copy2(self.articles_path, self.previous_path)

    def load_previous(self) -> list[ArticleData]:
        if not os.path.exists(self.previous_path): return []
        with open(self.previous_path, 'r', encoding='utf-8') as f:
            return [ArticleData.from_dict(d) for d in json.load(f)]


# compares old vs new articles using their content hashes to figure out what changed
class Diff:
    def __init__(self, old: list[ArticleData], new: list[ArticleData]):
        self.old_map = {a.url: a for a in old}
        self.new_map = {a.url: a for a in new}

    def added(self) -> list[ArticleData]:
        return [a for url, a in self.new_map.items() if url not in self.old_map]

    def removed(self) -> list[ArticleData]:
        return [a for url, a in self.old_map.items() if url not in self.new_map]

    def modified(self) -> list[ArticleData]:
        return [a for url, a in self.new_map.items()
                if url in self.old_map and self.old_map[url].content_hash != a.content_hash]

    def unchanged(self) -> list[ArticleData]:
        return [a for url, a in self.new_map.items()
                if url in self.old_map and self.old_map[url].content_hash == a.content_hash]

    def has_changes(self) -> bool:
        return bool(self.added() or self.removed() or self.modified())
