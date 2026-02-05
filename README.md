# zipBoard Help Center Auditor

This is a Python workflow that scrapes all the help articles from [zipBoard's help center](https://help.zipboard.co), analyzes them using a local LLM through Ollama, and generates a formatted Excel report with a full article catalog, gap analysis, and suggested outlines for missing documentation.

The whole point is to automate the process of auditing their help center. Find what's there, figure out what's missing, and put it all in a spreadsheet that's easy to read.

## How It Works

The workflow basically runs in 5 stages:

1. **Scraping.** Crawls the help center in three passes (categories, article links, article content). Handles pagination, retries failed requests up to 3 times with exponential backoff, and waits 1.5 seconds between requests so the server doesn't get overwhelmed.

2. **Change Detection.** Compares the freshly scraped articles against the previous run using MD5 hashes. Articles that haven't changed skip LLM analysis entirely and reuse cached results. This saves a lot of time on repeat runs.

3. **LLM Analysis.** Sends each new/modified article to the LLM to extract topics, classify the content type, and flag any gaps. Then it sends the full article inventory to detect 5+ documentation gaps across the entire help center. Finally, it generates article outlines for the top 2 highest-priority gaps.

4. **Report Generation.** Writes everything to a formatted Excel file with three sheets: Article Catalog, Gap Analysis (color-coded by priority), and Suggested Outlines.

5. **Caching.** Saves the enriched article data to JSON so the next run can skip unchanged articles.

You can run it once or set it to repeat every 24 hours using the `--schedule` flag.

## Project Structure

```
zipboard/
├── main.py              # entry point, runs the pipeline
├── models.py            # data classes and custom exceptions
├── scraping.py          # web scraper (categories, articles, pagination)
├── analysis.py          # LLM prompts, Ollama client, analyzer
├── storage.py           # JSON persistence and change detection
├── reporting.py         # Excel report builder
├── scheduling.py        # APScheduler wrapper for auto re-runs
├── config.json          # all configurable settings
├── requirements.txt     # python dependencies
├── data/                # generated at runtime
│   ├── articles.json
│   ├── previous_articles.json
│   └── output.xlsx
└── docs/
    ├── workflow_documentation.md
    ├── gap_analysis_report.docx
    └── zipboard-scraper-architecture-diagram.png
```

## Setup

### Prerequisites

- Python 3.12+
- [Ollama](https://ollama.com) installed and running locally

### 1. Clone the repo

```bash
git clone https://github.com/dzuokumor/zipboard-scraper.git
cd zipboard-scraper
```

### 2. Create a virtual environment

```bash
python -m venv zipboard-env
```

Activate it:

- **Windows**: `zipboard-env\Scripts\activate`
- **macOS/Linux**: `source zipboard-env/bin/activate`

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Set up Ollama

Make sure Ollama is running. You can check with:

```bash
curl http://localhost:11434/api/tags
```

Pull the model you want to use (the default in config.json is `qwen3-coder:480b-cloud`):

```bash
ollama pull qwen3-coder:480b-cloud
```

You can swap the model by changing `ollama_model` in `config.json` to whatever model you have available.

## Usage

### Single run

```bash
python main.py
```

This scrapes all articles, runs the LLM analysis, and generates the report in `data/output.xlsx`.

### Scheduled run

```bash
python main.py --schedule
```

This runs the full pipeline immediately, then repeats it every 24 hours (configurable). The process needs to stay running for the schedule to work. If you cancel it, the schedule stops.

### Subsequent runs

On every next run, the system only re-analyzes articles that have actually changed. Unchanged articles reuse cached LLM results, so repeat runs are significantly faster than the first one.

## Configuration

Everything is configurable through `config.json`:

| Setting | Default | What it does |
|---|---|---|
| `base_url` | `https://help.zipboard.co` | The help center URL to scrape |
| `scrape_delay_seconds` | `1.5` | Delay between HTTP requests |
| `request_timeout_seconds` | `30` | Max wait per request |
| `max_retries` | `3` | Retry count for failed requests |
| `ollama_base_url` | `http://localhost:11434` | Ollama API endpoint |
| `ollama_model` | `qwen3-coder:480b-cloud` | LLM model for analysis |
| `llm_delay_seconds` | `2` | Pause between LLM calls |
| `schedule_interval_hours` | `24` | Auto re-run interval |
| `sample_percent` | `100` | Percentage of articles to scrape (useful for testing) |

## Output

The report is saved to `data/output.xlsx` with three sheets:

- **Article Catalog.** Every article with its URL, category, word count, screenshot presence, last updated date, LLM-extracted topics, content type, and gap observations.
- **Gap Analysis.** 5+ identified documentation gaps, color-coded by priority (red = High, orange = Medium, green = Low).
- **Suggested Outlines.** Full article outlines for the top 2 highest-priority gaps.

## Error Handling

- HTTP failures retry with exponential backoff, skip the article after 3 failures, and log to stderr with a `[scrape]` prefix
- LLM failures fall back to default values (empty topics, "Overview" type) and log to stderr with an `[llm]` prefix
- Report save failures raise a `ReportError` exception
- The pipeline never silently fails. Every skipped item gets reported.

## Tools & Libraries

| Library | Purpose |
|---|---|
| requests + BeautifulSoup | Web scraping |
| Ollama | Local LLM inference |
| openpyxl | Excel report generation |
| APScheduler | Scheduled re-runs |
