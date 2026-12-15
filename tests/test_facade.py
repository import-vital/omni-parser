import pytest

from omni_parser.exceptions import FetchError
from omni_parser.facade import WebParser
from omni_parser.models import ParsedDocument


def test_web_parser_propagates_fetch_errors(monkeypatch) -> None:
    parser = WebParser(retries=0)
    monkeypatch.setattr(
        parser._fetcher,
        "fetch",
        lambda _url: (_ for _ in ()).throw(FetchError("network unavailable")),
    )

    with pytest.raises(FetchError, match="network unavailable"):
        parser.parse_text("https://example.com")

    parser.close()


def test_web_parser_context_manager_closes_fetcher(monkeypatch) -> None:
    parser = WebParser(retries=0)
    closed: list[bool] = []
    monkeypatch.setattr(parser._fetcher, "close", lambda: closed.append(True))

    with parser:
        assert not closed

    assert closed == [True]


def test_show_text_prints_and_returns_parsed_document(monkeypatch, capsys) -> None:
    document = ParsedDocument(
        url="https://example.com",
        title="Example",
        text="Complete extracted page text",
    )
    parser = WebParser(retries=0)
    monkeypatch.setattr(
        parser,
        "parse_text",
        lambda _url, reader_mode=True: document,
    )

    try:
        result = parser.parse_and_show_text("https://example.com", reader_mode=False)
    finally:
        parser.close()

    assert result is document
    assert capsys.readouterr().out == "Complete extracted page text\n"


def test_show_tables_uses_full_tsv_defaults_and_returns_dataframes(
    monkeypatch,
    capsys,
) -> None:
    html = """
    <table>
      <tr><th>Country</th><th>Value</th></tr>
      <tr><td>Country 1</td><td>1</td></tr>
      <tr><td>Country 2</td><td>2</td></tr>
      <tr><td>Country 3</td><td></td></tr>
      <tr><td>Country 4</td><td>4</td></tr>
      <tr><td>Country 5</td><td>5</td></tr>
      <tr><td>Country 6</td><td>6</td></tr>
    </table>
    """
    with WebParser(retries=0) as parser:
        monkeypatch.setattr(parser._fetcher, "fetch", lambda _url: html)

        [table] = parser.show_tables("https://example.com/data")

    output = capsys.readouterr().out
    assert "Table 1 (6 rows):" in output
    assert "Country\tValue\n" in output
    assert "Country 1\t1\n" in output
    assert "Country 3\tN/A\n" in output
    assert "Country 6\t6\n" in output
    assert not output.split("Country\tValue\n", maxsplit=1)[1].startswith("0\t")
    assert len(table) == 6


def test_show_tables_reports_no_structured_data(monkeypatch, capsys) -> None:
    with WebParser(retries=0) as parser:
        monkeypatch.setattr(
            parser._fetcher,
            "fetch",
            lambda _url: "<html><body><p>Plain text</p></body></html>",
        )

        tables = parser.show_tables("https://example.com/plain")

    assert tables == []
    assert capsys.readouterr().out.strip() == "No structured data found."
