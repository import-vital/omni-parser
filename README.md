# OmniParser

OmniParser is a Python library for extracting article text, HTML tables,
repeated product-like records, and YouTube transcripts from URLs. It fetches
individual pages; it does not crawl a whole site or follow pagination.

If you are new to the codebase, start with the
[junior developer's project guide](./PROJECT_GUIDE.md). It explains the
architecture, data flow, extraction heuristics, design trade-offs, and tests.

## Install

From a local copy of this project:

```bash
cd omni-parser
python -m pip install -e .
```

The `-e` flag installs the checkout in editable mode, so Python imports your
working copy while you develop.

For development and tests:

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

The package requires Python 3.10 or newer. `pyproject.toml` is the source of
truth for the package metadata and dependencies.

## Quick start

Create a parser with a `with` block. It closes the underlying HTTP connection
pool automatically when the block ends.

### Extract text

```python
from omni_parser import WebParser

url = "https://example.com/article"

with WebParser(timeout=20, retries=2) as parser:
    page = parser.parse_and_show_text(url)
    print(page.title)
```

`parse_and_show_text()` prints the extracted text and returns the same
`ParsedDocument`. If you want to format or process the text yourself, use
`parse_text()` instead; it returns the document without printing.

`parse_text()` uses reader mode by default: it tries to keep the main article
and discard common page furniture such as navigation. Use `reader_mode=False`
when you want the text from the full HTML response, including menus and other
page sections:

```python
with WebParser() as parser:
    page = parser.parse_text("https://example.com", reader_mode=False)
```

### Extract every table

```python
from omni_parser import WebParser

url = "https://en.wikipedia.org/wiki/List_of_countries_by_tax_rates"

with WebParser() as parser:
    tables = parser.show_tables(url)
```

`show_tables()` prints every table and every row in tab-separated form, without
the DataFrame index. Missing cells display as `N/A`, and rows are newline
separated. It also returns the same `list[pandas.DataFrame]` for analysis. Use
`parse_tables()` instead when you want the data without console output. A page
may have zero, one, or many tables. Common citation footnotes such as `[1]` or
`[281]` are removed, and consistently interpretable numeric/date columns are
converted to sortable types. Values containing complex qualifications remain
text.

### Extract a YouTube transcript

```python
from omni_parser import WebParser

with WebParser() as parser:
    transcript = parser.parse_youtube(
        "https://www.youtube.com/watch?v=VIDEO_ID",
        languages=["uk", "en"],
    )

print(transcript.text)
```

Language preferences are tried in order. The returned `ParsedDocument` has no
timestamps in its text.

## Handle errors

Catch `OmniParserError` when you want to handle any expected OmniParser failure:

```python
from omni_parser import OmniParserError, WebParser

try:
    with WebParser(timeout=20, retries=2) as parser:
        page = parser.parse_text("https://example.com/article")
except OmniParserError as error:
    print(f"Could not retrieve this source: {error}")
```

The specific exceptions are:

- `FetchError`: the HTTP request failed, for example because of a status code,
  timeout, or connection problem.
- `ParseError`: the fetched page could not be interpreted or had no usable
  content.
- `SubtitlesNotFoundError`: the requested YouTube video has no usable
  transcript. It is also a `ParseError`.

All of these inherit from `OmniParserError`.

## YouTube proxy

YouTube may block transcript requests from cloud or rate-limited IP addresses.
Retries and User-Agent changes cannot resolve an IP-level block. If you have an
authorized proxy that works with `youtube-transcript-api`, pass it to the
parser:

```python
with WebParser(
    youtube_proxy="http://username:password@proxy.example:8080",
) as parser:
    transcript = parser.parse_youtube(
        "https://www.youtube.com/watch?v=VIDEO_ID",
        languages=["uk", "en"],
    )
```

You can instead set `OMNI_PARSER_YOUTUBE_PROXY_URL`. Keep credentials out of
source control. SOCKS proxy support is optional:

```bash
python -m pip install "omni-parser[youtube-proxy]"
```

## Important limitations

- The HTTP client downloads the response served to it. It does not execute
  JavaScript, sign in, solve CAPTCHAs, or use a browser session. A site may
  return an error or incomplete content to automated requests.
- `parse_text(reader_mode=False)` intentionally includes navigation and other
  text nodes found in the returned HTML. It is not a browser's visual view of
  the page. Use reader mode when the main article is what you want.
- Table and product-card detection uses general HTML structure and heuristics.
  It cannot guarantee that every website's layout will be interpreted
  perfectly.
- The parser does not crawl linked pages or subsequent pagination.
- Empty source cells are represented by pandas missing values. They are not
  automatically converted to zero.

## More detail

Read [PROJECT_GUIDE.md](./PROJECT_GUIDE.md) for a junior-friendly walkthrough
of the source tree, request flow, table cleaning, card extraction, testing, and
ways to extend the project safely.
