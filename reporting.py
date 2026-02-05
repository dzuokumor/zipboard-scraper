import os

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from models import ArticleData, GapData, ReportError


# styling constants for the excel output, priority colors are red/orange/green
class Style:
    HEADER_FONT = Font(bold=True, size=12)
    HEADER_FILL = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
    HIGH_FILL = PatternFill(start_color='FF6B6B', end_color='FF6B6B', fill_type='solid')
    MEDIUM_FILL = PatternFill(start_color='FFB347', end_color='FFB347', fill_type='solid')
    LOW_FILL = PatternFill(start_color='77DD77', end_color='77DD77', fill_type='solid')
    WRAP = Alignment(wrap_text=True, vertical='top')

    @staticmethod
    def priority_fill(priority: str) -> PatternFill:
        fills = {'High': Style.HIGH_FILL, 'Medium': Style.MEDIUM_FILL, 'Low': Style.LOW_FILL}
        return fills.get(priority, Style.MEDIUM_FILL)


class Sheet:
    def __init__(self, ws):
        self.ws = ws

    def write_headers(self, headers: list[str]) -> None:
        for col, header in enumerate(headers, 1):
            cell = self.ws.cell(row=1, column=col, value=header)
            cell.font = Style.HEADER_FONT
            cell.fill = Style.HEADER_FILL
        self.ws.freeze_panes = 'A2'

    def write_row(self, row_num: int, values: list) -> None:
        for col, val in enumerate(values, 1):
            cell = self.ws.cell(row=row_num, column=col, value=val)
            cell.alignment = Style.WRAP

    # auto fits column widths but caps at 50 chars so nothing gets too wide
    def auto_fit(self) -> None:
        for col in range(1, self.ws.max_column + 1):
            max_len = 0
            for row in range(1, self.ws.max_row + 1):
                val = self.ws.cell(row=row, column=col).value
                if val: max_len = max(max_len, min(len(str(val)), 50))
            self.ws.column_dimensions[get_column_letter(col)].width = max_len + 4


class Reporter:
    def __init__(self, config: dict):
        self.config = config
        self.wb = Workbook()
        self.wb.remove(self.wb.active)

    def build_catalog(self, articles: list[ArticleData]) -> None:
        ws = self.wb.create_sheet('Article Catalog')
        sheet = Sheet(ws)
        sheet.write_headers([
            'Article ID', 'Title', 'Section', 'Category', 'URL',
            'Last Updated', 'Topics', 'Content Type', 'Word Count',
            'Has Screenshots', 'Gaps',
        ])
        for i, a in enumerate(articles, 2):
            sheet.write_row(i, [
                a.article_id, a.title, a.section, a.category, a.url,
                a.last_updated, a.topics, a.content_type, a.word_count,
                'Yes' if a.has_screenshots else 'No', a.gaps,
            ])
        sheet.auto_fit()

    def build_gap_report(self, gaps: list[GapData], outlines: list[str]) -> None:
        ws = self.wb.create_sheet('Gap Analysis')
        sheet = Sheet(ws)
        sheet.write_headers(['Gap ID', 'Category', 'Description', 'Priority', 'Suggested Title', 'Rationale'])
        for i, g in enumerate(gaps, 2):
            sheet.write_row(i, [g.gap_id, g.category, g.description, g.priority, g.suggested_title, g.rationale])
            ws.cell(row=i, column=4).fill = Style.priority_fill(g.priority)
        sheet.auto_fit()

        ws2 = self.wb.create_sheet('Suggested Outlines')
        osheet = Sheet(ws2)
        osheet.write_headers(['Gap Title', 'Outline'])
        priority_order = {'High': 0, 'Medium': 1, 'Low': 2}
        top = sorted(gaps, key=lambda g: priority_order.get(g.priority, 1))[:2]
        for i, (gap, outline) in enumerate(zip(top, outlines), 2):
            osheet.write_row(i, [gap.suggested_title, outline])
        osheet.auto_fit()

    def save(self) -> str:
        path = os.path.join(self.config['data_dir'], self.config['output_filename'])
        os.makedirs(self.config['data_dir'], exist_ok=True)
        try: self.wb.save(path)
        except Exception as e: raise ReportError(f'failed to save report: {e}')
        return path
