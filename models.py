import hashlib

# custom exceptions for each stage of the pipeline so errors are specific and traceable
class ScrapeError(Exception):
    pass

class LLMError(Exception):
    pass

class ReportError(Exception):
    pass


class CategoryData:
    def __init__(self, name: str, url: str, section: str):
        self.name = name
        self.url = url
        self.section = section

    def to_dict(self) -> dict:
        return {'name': self.name, 'url': self.url, 'section': self.section}

    @classmethod
    def from_dict(cls, data: dict) -> 'CategoryData':
        return cls(name=data['name'], url=data['url'], section=data['section'])


class ArticleData:
    def __init__(self, article_id: str, title: str, category: str, url: str,
                 last_updated: str, topics: str, content_type: str, word_count: int,
                 has_screenshots: bool, gaps: str, content_hash: str, section: str, raw_text: str):
        self.article_id = article_id
        self.title = title
        self.category = category
        self.url = url
        self.last_updated = last_updated
        self.topics = topics
        self.content_type = content_type
        self.word_count = word_count
        self.has_screenshots = has_screenshots
        self.gaps = gaps
        self.content_hash = content_hash
        self.section = section
        self.raw_text = raw_text

    def to_dict(self) -> dict:
        return {
            'article_id': self.article_id, 'title': self.title,
            'category': self.category, 'url': self.url,
            'last_updated': self.last_updated, 'topics': self.topics,
            'content_type': self.content_type, 'word_count': self.word_count,
            'has_screenshots': self.has_screenshots, 'gaps': self.gaps,
            'content_hash': self.content_hash, 'section': self.section,
            'raw_text': self.raw_text,
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'ArticleData':
        return cls(
            article_id=data['article_id'], title=data['title'],
            category=data['category'], url=data['url'],
            last_updated=data.get('last_updated', ''),
            topics=data.get('topics', ''),
            content_type=data.get('content_type', ''),
            word_count=data.get('word_count', 0),
            has_screenshots=data.get('has_screenshots', False),
            gaps=data.get('gaps', ''),
            content_hash=data.get('content_hash', ''),
            section=data.get('section', ''),
            raw_text=data.get('raw_text', ''),
        )

    # md5 hash of the article body text, used to detect if content changed between runs
    @staticmethod
    def compute_hash(text: str) -> str:
        return hashlib.md5(text.encode('utf-8')).hexdigest()


class GapData:
    def __init__(self, gap_id: int, category: str, description: str,
                 priority: str, suggested_title: str, rationale: str):
        self.gap_id = gap_id
        self.category = category
        self.description = description
        self.priority = priority
        self.suggested_title = suggested_title
        self.rationale = rationale

    def to_dict(self) -> dict:
        return {
            'gap_id': self.gap_id, 'category': self.category,
            'description': self.description, 'priority': self.priority,
            'suggested_title': self.suggested_title, 'rationale': self.rationale,
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'GapData':
        return cls(
            gap_id=data['gap_id'], category=data['category'],
            description=data['description'], priority=data['priority'],
            suggested_title=data['suggested_title'], rationale=data['rationale'],
        )
