# Workflow Documentation

## Overview

This workflow is made to automates the process of auditing zipBoard's help center documentation. It scrapes all help articles, analyzes them using a local LLM (via Ollama), detects documentation gaps, and then outputs a formatted Excel report. On every next run, it only re-analyzes articles that have changed.

## Workflow Stages

![Workflow Diagram](zipboard-scraper-architecture-diagram.png)

### Stage 1: The Trigger

The workflow basically has two triggers:
- **Manual**: Run `python main.py` for a single execution
- **Scheduled**: Run `python main.py --schedule` the schedule flag allows for the workflow to repeat every 24 hours through APScheduler

### Stage 2: Fetching Articles

The scraper crawls the site https://help.zipboard.co in three passes:

1. **Category Fetching** This happens from the homepage by finding all `/category/` links that are grouped under `/collection/` sections
2. **Article Link Collection** This happens from each of the category pages, pagination is automatically handled.
3. **Parse each article** page to extract: title, body text, word count, screenshot presence, last updated date, and an MD5 content hash

Each HTTP request retries up to 3 times with exponential backoff. There is also a 1.5-second delay between requests so the server does not get too overwhelmed.

### Stage 3: Detecting Change

Before analysis starts, the system compares the freshly scraped articles against the articles from the previous run:

- **Added articles**: These are new URLs not seen before
- **Modified articles**: These are articles with the same URL but different content (detected through difference in their MD5 hash)
- **Unchanged articles**: These are articles with the same URL, and the same hash. These skip LLM analysis and reuse our cached results

The caching is done by maintaining two JSON files: `articles.json` (current) and `previous_articles.json` (previous run). Before each run, the current file is copied to the previous file.

### Stage 4: LLM Analysis

After added and modified articles are sent to the LLM, three analysis steps run sequentially:

**Step 4a: Analysis Per-Article**
Each article's title, category, and first 2000 characters of content are sent to the LLM. It returns:
- 3-7 topic keywords
- A content type classification (one of: How-to Guide, FAQ, Troubleshooting, Overview, Reference, Tutorial, Release Notes)
- A one-sentence gap observation or "None" if none is observed.

**Step 4b: Detecting Gaps**
The full article inventory (ID, title, category for all articles) is sent in a single prompt. The LLM then finds 5+ documentation gaps in topics, workflows, or user needs that are not well covered or not covered at all. Each gap has a category, description, priority level, suggested article title, and rationale. If less than 5 gaps are returned, the system retries up to 3 times.

**Step 4c: Generating Outlines**
For the top 2 highest-priority gaps, the LLM generates structured article outlines with introduction, prerequisites, step-by-step sections, expected outcomes, and related articles.

### Stage 5: Update Spreadsheet

The results are written to a formatted Excel file (`data/output.xlsx`) with three sheets:
- **Article Catalog**: all the articles with their metadata and LLM-extracted fields
- **Gap Analysis**: all identified gaps that are color-coded per priority (red = High, orange = Medium, green = Low)
- **Suggested Outlines**: full article outlines for the top 2 gaps

### Error Handling

- HTTP failures: retry with exponential backoff, skip the article after 3 failures, then logs to stderr
- LLM failures: fall back to default values (empty topics, "Overview" type), then logs to stderr
- Report save failures: this raises a custom ReportError exception
- All errors are logged with `[scrape]` or `[llm]` prefixes for ease of filtering
- The pipeline is designed to never silently fail. every skipped item is reported

## LLM Prompt Templates

### Prompt 1: Analyzing the Articles

```
Given this help article from zipBoard:

title: <article title>
category: <category name>
content (first 2000 chars):
<article body text, truncated to 2000 characters for better context management>

Extract the following:
TOPICS: 3-7 comma-separated keywords from the actual content. do not use filler words.
TYPE: exactly one of: How-to Guide, FAQ, Troubleshooting, Overview, Reference, Tutorial, Release Notes
GAPS: one sentence on what is missing or what could be improved; write "None" if you do not see any of these.

Format your response exactly like this, nothing else:
TOPICS: <comma-separated topics>
TYPE: <one type from the list>
GAPS: <one sentence or "None">

do not use emojis. use plain text only.
```

### Prompt 2: Detecting Gaps

```
Provided here's the full article inventory for zipBoard's help center (design review & collaboration tool):

- [KB-001] <title> (<category>)
- [KB-002] <title> (<category>)
- [KB-003] <title> (<category>)
(one line per article, all 267 at the time of this run)

Find at least 5 documentation gaps. a gap is a topic, workflow, or user need that is NOT covered by the existing articles.

Consider:
- common user workflows without docs
- integration topics with missing guides
- error scenarios without troubleshooting
- advanced features with no how-to
- onboarding paths for different roles (admin, manager, collaborator, client)

For each gap, give your response in this exact format:
GAP: <number>
CATEGORY: <category name>
DESCRIPTION: <what's missing>
PRIORITY: High, Medium, or Low
TITLE: <suggested article title>
RATIONALE: <why it matters>
---

at least 5 gaps. priority must be based on its impact on the user, not guesswork or randomized.

do not use emojis. use plain text only.
```

### Prompt 3: Generating Article Outline

```
Write an article outline for zipBoard's help center.

title: <suggested title from the gap>
category: <gap category>
gap: <gap description>
product: zipBoard (design review & collaboration tool)

structure:
1. introduction (in 2-3 sentences about what this article covers)
2. prerequisites (if there are any)
3. step-by-step sections with subheadings
4. expected outcomes
5. related articles or next steps

format this as numbered sections with bullet points. no filler, no insertion or "imagination" of points that are not based on the article.

do not use emojis. use plain text only.
```

## Configuration

All settings are stored in `config.json`:

| Setting | Value | Purpose |
|---|---|---|
| `ollama_model` | `qwen3-coder:480b-cloud` | LLM model used for analysis |
| `scrape_delay_seconds` | 1.5 | Polite delay between HTTP requests |
| `request_timeout_seconds` | 30 | Max wait per HTTP request |
| `max_retries` | 3 | Retry count on failed requests |
| `llm_delay_seconds` | 2 | Pause between LLM calls |
| `schedule_interval_hours` | 24 | Auto re-run interval |

## Tools & Libraries

| Tool | Purpose |
|---|---|
| Python 3.12 | Runtime |
| requests + BeautifulSoup | Web scraping |
| Ollama | Local LLM inference |
| openpyxl | Excel report generation |
| APScheduler | Scheduled re-runs |
