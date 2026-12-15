from types import SimpleNamespace

import pytest

from omni_parser.exceptions import ParseError
from omni_parser.extractors.tables import TableExtractor
from omni_parser.extractors.text import TextExtractor
from omni_parser.extractors.youtube import YouTubeExtractor, extract_video_id


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.youtube.com/watch?v=abcdefghijk", "abcdefghijk"),
        ("https://youtu.be/abcdefghijk?t=20", "abcdefghijk"),
        ("https://youtube.com/shorts/abcdefghijk", "abcdefghijk"),
        ("https://www.youtube.com/embed/abcdefghijk", "abcdefghijk"),
        ("https://youtube.com/live/abcdefghijk", "abcdefghijk"),
        ("https://www.youtube-nocookie.com/embed/abcdefghijk", "abcdefghijk"),
    ],
)
def test_extract_video_id_supports_common_url_forms(url: str, expected: str) -> None:
    assert extract_video_id(url) == expected


def test_extract_video_id_rejects_non_youtube_and_invalid_ids() -> None:
    with pytest.raises(ParseError):
        extract_video_id("https://example.com/watch?v=abcdefghijk")


def test_table_extractor_expands_rowspan_and_colspan() -> None:
    html = """
    <table>
      <tr><th>Region</th><th colspan="2">Population</th></tr>
      <tr><td rowspan="2">North</td><td>10</td><td>20</td></tr>
      <tr><td>30</td><td>40</td></tr>
    </table>
    """

    [table] = TableExtractor().extract(html)

    assert table.iloc[0, 0] == "North"
    assert table.iloc[1, 0] == "North"
    assert table.iloc[0, 1:].tolist() == [10, 20]
    assert table.iloc[1, 1:].tolist() == [30, 40]


def test_table_extractor_cleans_each_data_table_and_excludes_navigation() -> None:
    html = """
    <table class="wikitable">
      <tr><th>Country</th><th>Tax rate</th></tr>
      <tr><td>Example</td><td>20%</td></tr>
    </table>
    <table class="sortable">
      <tr><td><b>Cost[1]</b></td><td><b>Item</b></td></tr>
      <tr><td>$1,200</td><td>First</td></tr>
      <tr><td>$5</td><td>Second</td></tr>
      <tr><td></td><td></td></tr>
    </table>
    <table class="sidebar">
      <tr><td>Sidebar links</td></tr>
    </table>
    <table class="navbox-inner">
      <tr><td>Navigation links</td></tr>
    </table>
    """

    tables = TableExtractor().extract(html)

    assert len(tables) == 2
    assert tables[0].columns.tolist() == ["Country", "Tax rate"]
    assert tables[0].iloc[0].tolist() == ["Example", 20]
    assert tables[1].columns.tolist() == ["Cost", "Item"]
    assert tables[1]["Cost"].tolist() == [1200, 5]


def test_table_extractor_drops_layout_tables_and_empty_columns() -> None:
    html = """
    <table class="reference">
      <tr><td>Source</td><td>Example publisher</td></tr>
      <tr><td>Date</td><td>2025</td></tr>
    </table>
    <table>
      <tr><td>Unrelated page notice</td><td><a href="/notice">Read more</a></td></tr>
      <tr><td></td><td><a href="/icon"><img src="/icon.png" alt=""></a></td></tr>
    </table>
    <table>
      <tr><th>Rank</th><th>Country</th><th>GDP</th><th></th></tr>
      <tr><td>1</td><td>Example</td><td>12,500</td><td></td></tr>
      <tr><td>2</td><td>Sample</td><td>10,000</td><td></td></tr>
    </table>
    """

    [table] = TableExtractor().extract(html)

    assert table.columns.tolist() == ["Rank", "Country", "GDP"]
    assert table["GDP"].tolist() == [12500, 10000]


def test_table_extractor_preserves_nested_data_tables_in_layout_wrappers() -> None:
    html = """
    <table>
      <tr>
        <td>Page layout
          <table>
            <tr><th>Country</th><th>Value</th></tr>
            <tr><td>Example</td><td>42</td></tr>
          </table>
        </td>
      </tr>
    </table>
    """

    [table] = TableExtractor().extract(html)

    assert table.columns.tolist() == ["Country", "Value"]
    assert table.iloc[0].to_dict() == {"Country": "Example", "Value": 42}


def test_table_extractor_keeps_headerless_multirow_data() -> None:
    html = """
    <table>
      <tr><td>First</td><td>10</td></tr>
      <tr><td>Second</td><td>20</td></tr>
    </table>
    """

    [table] = TableExtractor().extract(html)

    assert table.shape == (2, 2)
    assert table.iloc[:, 0].tolist() == ["First", "Second"]


def test_table_extractor_turns_repeated_semantic_cards_into_a_table() -> None:
    html = """
    <main>
      <article class="card record">
        <h2><a href="/first">First item</a></h2>
        <img src="/first.png" alt="First item">
        <p class="price">100,00 грн</p>
      </article>
      <article class="card record">
        <h2><a href="/second">Second item</a></h2>
        <img src="/second.png" alt="Second item">
        <p class="price">250,50 грн</p>
      </article>
      <article class="card record">
        <h2><a href="/third">Third item</a></h2>
        <img src="/third.png" alt="Third item">
        <p class="price">80,00 грн</p>
      </article>
    </main>
    """

    [table] = TableExtractor(base_url="https://example.com/catalog").extract(html)

    assert table["Name"].tolist() == ["First item", "Second item", "Third item"]
    assert table["URL"].tolist() == [
        "https://example.com/first",
        "https://example.com/second",
        "https://example.com/third",
    ]
    assert table["Price"].tolist() == [100, 250.5, 80]
    assert table["Price"].sort_values().tolist() == [80, 100, 250.5]


def test_full_page_text_keeps_table_rows_and_columns_separated() -> None:
    source = """
    <html><body>
      <h1>Example data</h1>
      <table>
        <tr><th>Country</th><th>Value</th></tr>
        <tr><td>Example</td><td>42</td></tr>
      </table>
    </body></html>
    """

    document = TextExtractor(
        "https://example.com/data",
        reader_mode=False,
    ).extract(source)

    assert "Country | Value" in document.text
    assert "Example | 42" in document.text


def test_youtube_extractor_joins_transcript_without_timestamps(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class MockTranscriptApi:
        def __init__(self, proxy_config=None):
            captured["proxy_config"] = proxy_config

        def fetch(self, video_id: str, languages: list[str]):
            captured["video_id"] = video_id
            captured["languages"] = languages
            return [SimpleNamespace(text="Hello"), SimpleNamespace(text="world.")]

    monkeypatch.setattr(
        "omni_parser.extractors.youtube.YouTubeTranscriptApi",
        MockTranscriptApi,
    )

    result = YouTubeExtractor(
        "https://youtu.be/abcdefghijk",
        languages=["uk", "en"],
    ).extract("https://youtu.be/abcdefghijk")

    assert result.text == "Hello world."
    assert result.metadata["video_id"] == "abcdefghijk"
    assert captured["video_id"] == "abcdefghijk"
    assert captured["languages"] == ["uk", "en"]
    assert captured["proxy_config"] is None


def test_youtube_extractor_configures_optional_proxy(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class MockTranscriptApi:
        def __init__(self, proxy_config=None):
            captured["proxy_config"] = proxy_config

        def fetch(self, video_id: str, languages: list[str]):
            return [SimpleNamespace(text="Transcript")]

    monkeypatch.setattr(
        "omni_parser.extractors.youtube.YouTubeTranscriptApi",
        MockTranscriptApi,
    )

    result = YouTubeExtractor(
        "https://youtu.be/abcdefghijk",
        proxy_url="http://proxy.example:8080",
    ).extract("https://youtu.be/abcdefghijk")

    proxy_config = captured["proxy_config"]
    assert proxy_config.http_url == "http://proxy.example:8080"
    assert proxy_config.https_url == "http://proxy.example:8080"
    assert result.text == "Transcript"


def test_youtube_extractor_reads_proxy_from_environment(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class MockTranscriptApi:
        def __init__(self, proxy_config=None):
            captured["proxy_config"] = proxy_config

        def fetch(self, video_id: str, languages: list[str]):
            return [SimpleNamespace(text="Transcript")]

    monkeypatch.setenv(
        "OMNI_PARSER_YOUTUBE_PROXY_URL",
        "http://proxy.example:8080",
    )
    monkeypatch.setattr(
        "omni_parser.extractors.youtube.YouTubeTranscriptApi",
        MockTranscriptApi,
    )

    YouTubeExtractor("https://youtu.be/abcdefghijk").extract(
        "https://youtu.be/abcdefghijk"
    )

    proxy_config = captured["proxy_config"]
    assert proxy_config.http_url == "http://proxy.example:8080"
    assert proxy_config.https_url == "http://proxy.example:8080"


def test_youtube_extractor_explains_ip_block_and_proxy_option(monkeypatch) -> None:
    from youtube_transcript_api._errors import IpBlocked

    class MockTranscriptApi:
        def __init__(self, proxy_config=None):
            pass

        def fetch(self, video_id: str, languages: list[str]):
            raise IpBlocked(video_id)

    monkeypatch.setattr(
        "omni_parser.extractors.youtube.YouTubeTranscriptApi",
        MockTranscriptApi,
    )

    with pytest.raises(ParseError, match="OMNI_PARSER_YOUTUBE_PROXY_URL"):
        YouTubeExtractor(
            "https://youtu.be/abcdefghijk",
        ).extract("https://youtu.be/abcdefghijk")

