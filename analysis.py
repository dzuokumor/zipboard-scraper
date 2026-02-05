import re, sys, time

import requests

from models import ArticleData, GapData, LLMError


# all three llm prompt templates live here, one for each analysis step
class Prompt:
    @staticmethod
    def article_analysis(title: str, category: str, text: str) -> str:
        return (
            f"given this help article from zipBoard:\n\n"
            f"title: {title}\ncategory: {category}\n"
            f"content (first 2000 chars):\n{text[:2000]}\n\n"
            f"extract the following:\n"
            f"TOPICS: 3\u20137 comma-separated keywords from the actual content. no filler words.\n"
            f"TYPE: exactly one of: How-to Guide, FAQ, Troubleshooting, Overview, Reference, Tutorial, Release Notes\n"
            f'GAPS: one sentence on what\'s missing or could be improved; write "None" if nothing is missing.\n\n'
            f"format your response exactly like this, nothing else:\n"
            f"TOPICS: <comma-separated topics>\n"
            f"TYPE: <one type from the list>\n"
            f'GAPS: <one sentence or "None">\n\n'
            f'no emojis. plain text only.'
        )

    @staticmethod
    def gap_detection(articles: list[ArticleData]) -> str:
        inventory = "\n".join(
            f"- [{a.article_id}] {a.title} ({a.category})"
            for a in articles
        )
        return (
            f"here's the full article inventory for zipBoard's help center (design review & collaboration tool):\n\n"
            f"{inventory}\n\n"
            f"identify \u22655 documentation gaps. a gap = a topic, workflow, or user need NOT covered by existing articles.\n\n"
            f"consider:\n"
            f"- common user workflows without docs\n- integration topics with missing guides\n"
            f"- error scenarios without troubleshooting\n- advanced features with no how-to\n"
            f"- onboarding paths for different roles (admin, manager, collaborator, client)\n\n"
            f"for each gap, respond in this exact format:\n"
            f"GAP: <number>\nCATEGORY: <category name>\nDESCRIPTION: <what's missing>\n"
            f"PRIORITY: High, Medium, or Low\nTITLE: <suggested article title>\nRATIONALE: <why it matters>\n---\n\n"
            f"at least 5 gaps. priority must be based on user impact, not guesswork.\n\n"
            f"no emojis. plain text only."
        )

    @staticmethod
    def article_outline(gap: GapData) -> str:
        return (
            f"write an article outline for zipBoard's help center.\n\n"
            f"title: {gap.suggested_title}\ncategory: {gap.category}\n"
            f"gap: {gap.description}\nproduct: zipBoard (design review & collaboration tool)\n\n"
            f"structure:\n1. introduction (2\u20133 sentences, what this article covers)\n"
            f"2. prerequisites (if any)\n3. step-by-step sections with subheadings\n"
            f"4. expected outcomes\n5. related articles / next steps\n\n"
            f"format as numbered sections with bullet points. no filler, no fluff.\n\n"
            f"no emojis. plain text only."
        )


class LLM:
    def __init__(self, config: dict):
        self.base_url = config['ollama_base_url']
        self.model = config['ollama_model']

    def query(self, prompt: str) -> str:
        try:
            resp = requests.post(
                f'{self.base_url}/api/generate',
                json={'model': self.model, 'prompt': prompt, 'stream': False},
                timeout=120)
            resp.raise_for_status()
            return resp.json().get('response', '')
        except requests.RequestException as e:
            raise LLMError(f'ollama query failed: {e}')


VALID_TYPES = {'How-to Guide', 'FAQ', 'Troubleshooting', 'Overview', 'Reference', 'Tutorial', 'Release Notes'}

class Analyzer:
    def __init__(self, config: dict):
        self.llm = LLM(config)
        self.delay = config['llm_delay_seconds']

    # parses the structured llm output into topics, type, and gaps
    def _parse_article_response(self, response: str) -> tuple[str, str, str]:
        topics, content_type, gaps = '', 'Overview', ''
        for line in response.strip().splitlines():
            line = line.strip()
            if line.upper().startswith('TOPICS:'):
                topics = line.split(':', 1)[1].strip()
            elif line.upper().startswith('TYPE:'):
                t = line.split(':', 1)[1].strip()
                if t in VALID_TYPES: content_type = t
            elif line.upper().startswith('GAPS:'):
                gaps = line.split(':', 1)[1].strip()
        return topics, content_type, gaps

    def analyze_article(self, article: ArticleData) -> ArticleData:
        prompt = Prompt.article_analysis(article.title, article.category, article.raw_text)
        try:
            response = self.llm.query(prompt)
            article.topics, article.content_type, article.gaps = self._parse_article_response(response)
        except LLMError as e:
            sys.stderr.write(f'[llm] article analysis failed for {article.article_id}: {e}\n')
            article.topics, article.content_type, article.gaps = '', 'Overview', ''
        return article

    def analyze_all(self, articles: list[ArticleData]) -> list[ArticleData]:
        for i, article in enumerate(articles, 1):
            sys.stderr.write(f'[llm] analyzing {i}/{len(articles)}: {article.article_id}\n')
            self.analyze_article(article)
            time.sleep(self.delay)
        return articles

    def _parse_gaps_response(self, response: str) -> list[GapData]:
        gaps = []
        for block in re.split(r'---+', response):
            block = block.strip()
            if not block: continue
            fields = {}
            for line in block.splitlines():
                line = line.strip()
                for key in ('GAP', 'CATEGORY', 'DESCRIPTION', 'PRIORITY', 'TITLE', 'RATIONALE'):
                    if line.upper().startswith(key + ':'):
                        fields[key.lower()] = line.split(':', 1)[1].strip()
                        break
            if 'description' in fields and 'title' in fields:
                p = fields.get('priority', 'Medium')
                if p not in ('High', 'Medium', 'Low'): p = 'Medium'
                gaps.append(GapData(
                    gap_id=len(gaps) + 1, category=fields.get('category', 'General'),
                    description=fields['description'], priority=p,
                    suggested_title=fields['title'], rationale=fields.get('rationale', ''),
                ))
        return gaps

    # retries up to 3 times if the llm gives us less than 5 gaps
    def detect_gaps(self, articles: list[ArticleData]) -> list[GapData]:
        sys.stderr.write(f'[llm] detecting gaps across {len(articles)} articles\n')
        for attempt in range(3):
            try:
                gaps = self._parse_gaps_response(self.llm.query(Prompt.gap_detection(articles)))
                if len(gaps) >= 5: return gaps
                sys.stderr.write(f'[llm] got {len(gaps)} gaps, retrying ({attempt + 1}/3)\n')
                time.sleep(self.delay)
            except LLMError as e:
                sys.stderr.write(f'[llm] gap detection failed: {e}\n')
                return []
        return gaps

    # picks the top 2 highest priority gaps and generates article outlines for them
    def generate_outlines(self, gaps: list[GapData]) -> list[str]:
        priority_order = {'High': 0, 'Medium': 1, 'Low': 2}
        top = sorted(gaps, key=lambda g: priority_order.get(g.priority, 1))[:2]
        sys.stderr.write(f'[llm] generating outlines for top {len(top)} gaps\n')
        outlines = []
        for gap in top:
            try: outlines.append(self.llm.query(Prompt.article_outline(gap)))
            except LLMError as e:
                sys.stderr.write(f'[llm] outline generation failed for gap {gap.gap_id}: {e}\n')
                outlines.append('')
            time.sleep(self.delay)
        return outlines
