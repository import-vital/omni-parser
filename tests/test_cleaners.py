import warnings

import pandas as pd

from omni_parser.cleaners.table_cleaner import clean_table
from omni_parser.cleaners.text_cleaner import clean_text


def test_clean_text_normalizes_entities_whitespace_and_controls() -> None:
    assert clean_text("  A&nbsp;&amp; B\x00 \r\n\r\n\r\n C  ") == "A & B\n\nC"


def test_clean_text_separates_inline_markup_without_spacing_before_punctuation() -> None:
    assert clean_text("Hello <b>world</b> !") == "Hello world!"


def test_clean_table_removes_footnotes_and_coerces_sortable_columns() -> None:
    source = pd.DataFrame(
        {
            "Price [1]": ["$20", "$100", "$5"],
            "Date[a]": ["2024-02-01", "2023-12-10", "2024-01-01"],
            "Name": [" first [1] ", "second[a]", "third"],
        }
    )

    cleaned = clean_table(source)

    assert list(cleaned.columns) == ["Price", "Date", "Name"]
    assert cleaned["Price"].dtype.kind in "iu"
    assert cleaned["Price"].sort_values().tolist() == [5, 20, 100]
    assert pd.api.types.is_datetime64_any_dtype(cleaned["Date"])
    assert cleaned["Name"].tolist() == ["first", "second", "third"]


def test_clean_table_handles_european_decimal_and_negative_currency() -> None:
    source = pd.DataFrame({"Amount": ["€1.234,50", "(£25.00)", "—"]})

    cleaned = clean_table(source)

    assert cleaned["Amount"].tolist()[:2] == [1234.5, -25.0]
    assert pd.isna(cleaned["Amount"].iloc[2])


def test_clean_table_parses_local_currency_codes_for_sorting() -> None:
    cleaned = clean_table(
        pd.DataFrame({"Price": ["250,50 грн", "80,00 грн", "100,00 грн"]})
    )

    assert cleaned["Price"].tolist() == [250.5, 80, 100]
    assert cleaned["Price"].sort_values().tolist() == [80, 100, 250.5]


def test_clean_table_normalizes_footnoted_years_and_dashed_missing_values() -> None:
    cleaned = clean_table(
        pd.DataFrame(
            {
                "Estimate[3][4]": ["1,200", "—N/a"],
                "Year": ["[n 1]2022", "2023"],
            }
        )
    )

    assert cleaned.columns.tolist() == ["Estimate", "Year"]
    assert cleaned["Estimate"].iloc[0] == 1200
    assert pd.isna(cleaned["Estimate"].iloc[1])
    assert cleaned["Year"].tolist() == [2022, 2023]


def test_clean_table_coerces_percentage_values_for_sorting() -> None:
    cleaned = clean_table(pd.DataFrame({"Rate": ["60.5%", "25%", "56.5%"]}))

    assert cleaned["Rate"].tolist() == [60.5, 25, 56.5]
    assert cleaned["Rate"].sort_values().tolist() == [25, 56.5, 60.5]


def test_clean_table_flattens_and_deduplicates_multirow_headers() -> None:
    columns = pd.MultiIndex.from_tuples(
        [
            ("Tax jurisdiction", "Tax jurisdiction"),
            ("Rates", "Corporate"),
            ("Rates", "Corporate"),
            ("Unnamed: 3_level_0", "Other"),
        ]
    )
    source = pd.DataFrame(
        [["Example", "20%", "18%", "value"]],
        columns=columns,
    )

    cleaned = clean_table(source)

    assert cleaned.columns.tolist() == [
        "Tax jurisdiction",
        "Rates / Corporate",
        "Rates / Corporate (2)",
        "Other",
    ]


def test_clean_table_drops_fully_empty_rows_and_preserves_partial_rows() -> None:
    source = pd.DataFrame(
        {
            "Country": ["Slovakia", "", "Example"],
            "Rate": ["25%", None, ""],
        }
    )

    cleaned = clean_table(source)

    assert cleaned["Country"].tolist() == ["Slovakia", "Example"]
    assert cleaned["Rate"].iloc[0] == 25
    assert pd.isna(cleaned["Rate"].iloc[1])


def test_clean_table_coerces_values_positionally_for_nondefault_indexes() -> None:
    source = pd.DataFrame(
        {"Amount": ["20", "5"]},
        index=[1, 2],
    )

    cleaned = clean_table(source)

    assert cleaned["Amount"].tolist() == [20, 5]


def test_clean_table_parses_mixed_date_formats_without_warnings() -> None:
    source = pd.DataFrame(
        {"Date": ["2024-01-02", "January 3, 2024"]}
    )

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        cleaned = clean_table(source)

    assert pd.api.types.is_datetime64_any_dtype(cleaned["Date"])
    assert cleaned["Date"].dt.strftime("%Y-%m-%d").tolist() == [
        "2024-01-02",
        "2024-01-03",
    ]
    assert not caught

