"""Run OmniParser against representative live pages."""

from omni_parser import OmniParserError, WebParser

CASES = [
    (
        "tables",
        "Simple Wikipedia GDP per capita",
        "https://simple.wikipedia.org/wiki/List_of_countries_by_GDP_(nominal)_per_capita",
    ),
    (
        "text+tables",
        "StatisticsTimes projected GDP per capita",
        "https://statisticstimes.com/economy/projected-world-gdp-capita-ranking.php",
    ),
    (
        "tables",
        "IndexMundi GDP per capita",
        "https://www.indexmundi.com/g/r.aspx?v=67",
    ),
    (
        "tables",
        "Wikipedia tax rates",
        "https://en.wikipedia.org/wiki/List_of_countries_by_tax_rates",
    ),
    (
        "tables",
        "TaxAtlas income tax",
        "https://taxatlas.io/tax-rates/income-tax",
    ),
    (
        "tables",
        "PwC personal income tax rates",
        "https://taxsummaries.pwc.com/quick-charts/personal-income-tax-pit-rates",
    ),
    (
        "text",
        "Facebook Medium about",
        "https://www.facebook.com/medium/about/",
    ),
    (
        "tables",
        "Bigom latest products",
        "https://www.bigom.lviv.ua/latest-products",
    ),
]


def main() -> None:
    with WebParser(timeout=20, retries=3) as parser:
        for mode, name, url in CASES:
            print(f"\n=== {name} ===")
            try:
                if mode in {"text", "text+tables"}:
                    page = parser.parse_text(url, reader_mode=mode == "text")
                    print(page.text)
                if mode in {"tables", "text+tables"}:
                    tables = parser.parse_tables(url)
                    if not tables:
                        print("No structured data found.")
                    for index, table in enumerate(tables, start=1):
                        print(f"\nTable {index} ({len(table)} rows):")
                        print(
                            table.to_csv(
                                index=False,
                                sep="\t",
                                na_rep="N/A",
                                lineterminator="\n",
                            ),
                            end="",
                        )
            except OmniParserError as error:
                print(f"Could not retrieve this source: {error}")


if __name__ == "__main__":
    main()
