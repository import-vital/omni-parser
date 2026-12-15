# OmniParser: a junior developer's project guide

This guide walks through the project as it exists today. It assumes you know
basic Python but are still learning how a multi-file library fits together.
The goal is not only to show what each file does, but also why the code is
organized this way and where to look when a result is surprising.

## 1. What the library does

OmniParser accepts a URL and can extract one of three kinds of data:

1. Main article text or full-page text from the returned HTML.
2. HTML tables, returned as pandas DataFrames. When a page has repeated
   product/article cards instead of tables, it can attempt to turn those cards
   into a DataFrame.
3. A YouTube transcript, returned as text without timestamps.

It does **not** crawl a website, click buttons, follow pagination, sign in, or
run the page's JavaScript. For ordinary websites, it works with the HTML
response received over HTTP. This distinction matters: if a site sends an
error page or fills its content only in a browser after JavaScript runs, the
parser cannot recover content that was never present in the response.

## 2. A mental model: the request pipeline

For a normal web page, picture this flow:

```text
URL
 |
 v
HTTPFetcher downloads HTML
 |
 +--> TextExtractor --> ParsedDocument
 |
 +--> TableExtractor --> list[DataFrame]
                         |
                         +--> clean_table
                         |
                         +--> RecordCardExtractor if no usable HTML tables
```

YouTube is different:

```text
YouTube URL --> extract video ID --> YouTube transcript API
                                 --> join transcript snippets
                                 --> ParsedDocument
```

`WebParser` is the front desk for these flows. It exposes a small public API
and passes the work to specialized classes. This keeps networking, HTML
interpretation, data cleanup, and public method calls from becoming one large
function.

The extractors share a small contract from `BaseExtractor`: each extractor
implements `extract(source)` and returns a particular kind of result.
`BaseExtractor[ResultT]` is a generic type hint, so `TextExtractor` can declare
that it returns a `ParsedDocument` while `TableExtractor` declares that it
returns a list of DataFrames. The abstract base class helps keep the shape of
the extractor API consistent; it does not fetch HTML or clean results itself.

## 3. The source tree

```text
omni-parser/
├── pyproject.toml
├── README.md
├── PROJECT_GUIDE.md
├── omni_parser/
│   ├── __init__.py
│   ├── exceptions.py
│   ├── facade.py
│   ├── fetcher.py
│   ├── models.py
│   ├── browser.py
│   ├── cleaners/
│   │   ├── __init__.py
│   │   ├── table_cleaner.py
│   │   └── text_cleaner.py
│   └── extractors/
│       ├── __init__.py
│       ├── base.py
│       ├── record_cards.py
│       ├── tables.py
│       ├── text.py
│       └── youtube.py
└── tests/
    ├── test_cleaners.py
    ├── test_extractors.py
    ├── test_facade.py
    └── test_fetcher.py
```

### What the important files own

| File | Responsibility |
|---|---|
| [`pyproject.toml`](./pyproject.toml) | Package name/version, Python requirement, dependencies, build configuration, and pytest defaults. |
| [`omni_parser/__init__.py`](./omni_parser/__init__.py) | Selects the small set of public imports users get from `import omni_parser`. |
| [`omni_parser/facade.py`](./omni_parser/facade.py) | Public `WebParser` methods; connects fetching to the appropriate extractor. |
| [`omni_parser/fetcher.py`](./omni_parser/fetcher.py) | Synchronous HTTP client, User-Agent selection, retry policy, and connection cleanup. |
| [`omni_parser/models.py`](./omni_parser/models.py) | Pydantic result model for extracted text and metadata. |
| [`omni_parser/exceptions.py`](./omni_parser/exceptions.py) | Shared, predictable error types for calling code. |
| [`omni_parser/extractors/base.py`](./omni_parser/extractors/base.py) | Generic abstract interface followed by the extractor classes. |
| [`omni_parser/extractors/text.py`](./omni_parser/extractors/text.py) | Reader-mode or full-visible-page text extraction. |
| [`omni_parser/extractors/tables.py`](./omni_parser/extractors/tables.py) | HTML table discovery, filtering, conversion, and card-extraction fallback. |
| [`omni_parser/extractors/record_cards.py`](./omni_parser/extractors/record_cards.py) | Heuristic conversion of repeated product-like cards into rows. |
| [`omni_parser/extractors/youtube.py`](./omni_parser/extractors/youtube.py) | YouTube video-ID validation and transcript retrieval. |
| [`omni_parser/cleaners/text_cleaner.py`](./omni_parser/cleaners/text_cleaner.py) | HTML-entity, whitespace, markup-fragment, and control-character cleanup. |
| [`omni_parser/cleaners/table_cleaner.py`](./omni_parser/cleaners/table_cleaner.py) | Header/cell cleanup, citation removal, and cautious type inference. |
| [`tests/`](./tests/) | Offline tests for behavior, including mocked HTTP and transcript responses. |

`browser.py` is present in the package, but the current `WebParser` path does
not use it. Actual page fetching is done by `HTTPFetcher` with `httpx`; do not
assume the project currently renders pages in a browser.

### A useful reading order

If you are learning the code, read it in this order:

1. `README.md` for install and usage.
2. `facade.py` to see the three public operations.
3. `fetcher.py` for how ordinary web pages are requested.
4. The extractor you care about (`text.py`, `tables.py`, or `youtube.py`).
5. The corresponding cleaner or helper (`text_cleaner.py`,
   `table_cleaner.py`, or `record_cards.py`).
6. The matching test file to see examples of expected behavior.

## 4. Start with the public API

The public API is the `WebParser` class:

```python
from omni_parser import WebParser

with WebParser(timeout=20, retries=2) as parser:
    article = parser.parse_text("https://example.com/article")
    tables = parser.parse_tables("https://example.com/data")
    transcript = parser.parse_youtube(
        "https://www.youtube.com/watch?v=VIDEO_ID",
        languages=["uk", "en"],
    )
```

Each method is intentionally separate. The caller decides whether the URL is
being used for text, tables, or a video transcript. `parse_tables()` returns a
list because a page can contain multiple tables; it does not silently choose
the first one.

Use the context manager (`with`) for normal work. When execution leaves the
block—even if an exception occurs—`WebParser.__exit__()` calls `close()`, which
closes the underlying HTTP connection pool. If you do not use `with`, call
`parser.close()` yourself.

Text extraction returns a Pydantic `ParsedDocument`:

```python
page.url       # the input URL
page.title     # title if one could be found, otherwise None
page.text      # cleaned string
page.metadata  # extra extracted metadata
```

The model validates its fields and disallows unexpected top-level fields.
`page.model_dump()` gives a Python dictionary, and
`page.model_dump_json()` gives JSON text. A table result is not a
`ParsedDocument`; it is one or more pandas DataFrames.

## 5. How a request travels through the code

### Step 1: the facade chooses a workflow

In [`facade.py`](./omni_parser/facade.py), `parse_text()` and `parse_tables()`
first call `self._fetcher.fetch(url)`. They then hand the returned HTML string
to `TextExtractor` or `TableExtractor`. `parse_youtube()` does not download the
watch page with `HTTPFetcher`; it asks `YouTubeExtractor` to retrieve the
transcript through the YouTube transcript library.

This is the facade pattern: code using the package sees a straightforward
object, while the implementation details stay in focused components.

### Step 2: the fetcher gets HTML

[`fetcher.py`](./omni_parser/fetcher.py) uses a synchronous `httpx.Client`.
`HTTPFetcher`:

- Validates that timeout and retry counts are sensible.
- Follows redirects.
- Sets a User-Agent. It tries `fake-useragent` and has a small fallback list
  if that dependency cannot supply one.
- Retries transport errors and HTTP 429/5xx responses.
- Uses exponential backoff: each retry normally waits longer than the previous
  one, up to a cap. A numeric `Retry-After` header can influence that delay.
- Converts final network/status failures to `FetchError`.

The `retries` value means retries after the first request. For example,
`retries=2` allows up to three total attempts for retryable failures. Ordinary
4xx responses such as 404 are not treated as temporary; they become
`FetchError` without being retried.

**Important:** retrying cannot fix a server that consistently rejects the
request, a missing login session, a CAPTCHA, or content that only appears after
browser-side JavaScript runs. In those cases the server response—not the
extractor—is the first problem to investigate.

### Step 3A: text extraction

[`text.py`](./omni_parser/extractors/text.py) supports two modes:

- `reader_mode=True` (the default) asks Trafilatura to identify the main
  article. This usually removes navigation, sidebars, and other page furniture,
  but may return little or no text on unusual pages.
- `reader_mode=False` parses the HTML with lxml, removes `script`, `style`, and
  `noscript` elements, then joins the remaining text nodes. It deliberately
  keeps more of the page, including menus and footers.

The full-page path adds line breaks around block elements. Within HTML tables,
it separates cells with ` | ` and rows with newlines. It is not a browser's
visual rendering: hidden text nodes can still be included, and JavaScript is
not executed. Without explicit separators, table values often run together
and become difficult to read.

Title and metadata are collected separately. Trafilatura supplies metadata
where possible; the title can fall back to the HTML `<title>` or Open Graph
`og:title`. Finally, `clean_text()` normalizes the extracted text. If there is
no usable text, the extractor raises `ParseError`.

### Step 3B: HTML tables and card records

[`tables.py`](./omni_parser/extractors/tables.py) uses lxml to inspect the page
and pandas to convert candidate `<table>` elements to DataFrames.

The sequence is roughly:

1. Parse the HTML.
2. Remove scripts, styles, and non-content table candidates, including common
   navigation/sidebar tables and embedded advertising/script fragments.
3. Pass each remaining table to `pandas.read_html()`.
4. If pandas inferred numeric column names but the first row clearly looks like
   bold headers, promote that row into the header.
5. Run each DataFrame through `clean_table()`.
6. If there were no usable HTML tables, try `RecordCardExtractor`.

Pandas' HTML parser expands common `rowspan` and `colspan` structures into a
rectangular grid. This is why the extractor uses it instead of splitting HTML
cells manually.

#### Why there is a card extractor

Some product catalogs and feeds look like a list of cards in HTML rather than
an actual `<table>`. `RecordCardExtractor` looks for repeated elements that
share the same CSS class pattern. It tries to find a record's name, link,
image, and price, then compares candidate groups.

A group is considered only when it has at least three records, at least three
distinct names, and evidence of item data such as prices or images. Within a
candidate group, a heading is preferred for the name; if there is no heading,
the first usable link may supply it. An image is used when it has alt text.
Price detection first checks class/id/itemprop names that suggest a price, then
looks for a currency amount in the card text.

The best group is selected by comparing the tuple
`(record_count, populated_fields, average_dom_depth)`. Python compares tuples
from left to right, so a group with more records wins first; populated fields
and depth break ties. This is a general structure-based heuristic, not a
Bigom-specific selector.

The resulting DataFrame uses columns such as `Name`, `URL`, `Price`, and
`Image URL`. It is still a heuristic: a website with unusual markup may not
expose a detectable repeated group. Also, the current fallback runs only when
there are no usable HTML tables; if a page has both real tables and product
cards, the table results take precedence.

### Step 4: clean the table without guessing too much

[`table_cleaner.py`](./omni_parser/cleaners/table_cleaner.py) works column by
column:

1. Flatten multi-level headers into readable labels such as
   `Income / Highest`.
2. Remove common bracketed citation markers such as `[1]`, `[a]`, or `[281]`
   from headers and cell text.
3. Normalize non-breaking spaces and repeated whitespace.
4. Drop fully empty rows and columns.
5. Try date conversion when values look date-like. Conversion is accepted only
   when all non-empty values parse successfully.
6. Try numeric conversion. It handles common currency symbols/codes,
   percentages, grouping/decimal separators, parenthesized negatives, and
   common missing-value markers.

For example, `$1,200` can become `1200`, `€1.234,50` can become `1234.5`, and
`25%` can become `25`. A qualified value such as `20% (resident)` is not a
plain number, so its column remains text rather than silently discarding
`(resident)`.

The cleaner is conservative at the **column** level. If one cell contains
explanatory text or a qualified rate that cannot be interpreted as a number,
the column stays textual instead of converting only some rows and corrupting
the meaning. This is useful for cells such as `20% (resident)` or
`15%–25%`.

There are trade-offs:

- A value like `25%` becomes numeric `25`; the percent sign is not stored in
  the numeric value. Keep the column name/source context in mind.
- Common citation markers are removed, but the explanatory footnote text from
  elsewhere on the page is not attached to the DataFrame.
- Blank source cells remain missing values (`NaN`/`pd.NA`), not zero. Check
  missing values with `table.isna()` or `table.isna().sum()`.
- Locale-specific number formats can be ambiguous. Inspect the original page
  when the stakes are high.

`clean_text()` is separate from table cleaning. It unescapes HTML entities,
removes residual tag fragments and control characters, and normalizes
whitespace/newlines.

### Separate path: YouTube transcripts

[`youtube.py`](./omni_parser/extractors/youtube.py) validates a YouTube URL and
extracts an 11-character video ID from supported forms such as:

- `youtube.com/watch?v=...`
- `youtu.be/...`
- `youtube.com/shorts/...`
- `youtube.com/embed/...`
- `youtube.com/live/...`

It then asks `youtube-transcript-api` for a transcript in the requested
language order, joins snippet text with spaces, and runs the result through
`clean_text()`. It does not include timestamps.

No transcript, disabled subtitles, or an unavailable video produces
`SubtitlesNotFoundError`. A blocked network produces a `ParseError` with
guidance about the proxy setting. The optional proxy is read from the parser
argument or `OMNI_PARSER_YOUTUBE_PROXY_URL`.

## 6. Errors: what to catch and how to reason about them

The exception hierarchy is defined in
[`exceptions.py`](./omni_parser/exceptions.py):

```text
OmniParserError
├── FetchError
└── ParseError
    └── SubtitlesNotFoundError
```

Use the base class when your application can show one common message. Catch a
specific exception when you want different behavior—for example, retrying a
temporary fetch failure versus telling a user that a video has no captions.
Do not treat an empty result as success if the method raised an error.

## 7. Packaging and dependencies

[`pyproject.toml`](./pyproject.toml) uses setuptools. It declares Python 3.10+
and the runtime libraries:

- `httpx` for HTTP requests.
- `fake-useragent` for User-Agent rotation, with an in-code fallback.
- `trafilatura` for article extraction and metadata.
- `lxml` and `html5lib` for parsing HTML.
- `pandas` for DataFrame table results and type conversion.
- `youtube-transcript-api` for YouTube captions.
- `pydantic` for validated document results.

The optional `dev` extra contains pytest and respx. `respx` lets tests mock
httpx requests, so the unit suite does not need to contact real websites. The
`youtube-proxy` extra installs SOCKS support for the transcript API.

The setuptools package finder includes `omni_parser*`; tests and documentation
are development files and are not the public Python package.

## 8. How to run and understand the tests

From the project directory:

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

Tests are grouped by responsibility:

- `test_fetcher.py`: retries and conversion of HTTP failures to `FetchError`.
- `test_facade.py`: public method behavior, exception propagation, and
  context-manager cleanup.
- `test_extractors.py`: table structure, record-card fallback, text boundaries,
  YouTube URL parsing, and mocked transcript responses.
- `test_cleaners.py`: whitespace cleanup, footnotes, number/date conversion,
  and sorting behavior.

Most tests use small HTML strings or mocked network/API responses. That makes
them fast and repeatable. A live website check is useful as a separate
diagnostic, but should not replace unit tests: remote sites change markup,
rate-limit clients, and may be unavailable.

## 9. A safe way to change the project

When adding or changing behavior:

1. Find the owner of the behavior first. Networking belongs in `fetcher.py`;
   HTML interpretation belongs in an extractor; normalization belongs in a
   cleaner; public arguments belong in `facade.py`.
2. Reproduce the behavior with a small HTML fixture or a mocked response.
3. Add a focused test that fails before the fix.
4. Avoid selectors or branches for one named website unless the user
   explicitly asks for a site-specific adapter. Prefer structural signals
   that apply across sites.
5. Keep source meaning. Do not invent zeroes for blanks or choose one rate from
   a cell containing multiple qualified rates.
6. Run the smallest relevant test file, then the full suite if shared behavior
   changed.

If output looks wrong, inspect the pipeline in order:

1. Did the server return the expected page, or an error/login/consent page?
2. Is the text mode (`reader_mode`) appropriate?
3. Did table discovery find HTML tables, or did the card fallback run?
4. Did the cleaner remove footnotes or convert a column?
5. Is a displayed `NaN` actually an empty source cell?

That order helps distinguish a fetching problem from an extraction problem and
a display/cleaning problem.
