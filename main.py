import argparse
import time
import pandas as pd
from src.config import STOCKS_A_SHARE, STOCKS_US_HK
from src.processor import prepare_symbol_context


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", type=str, help="Reference/backtest date YYYY-MM-DD", default=None)
    parser.add_argument("--fulltext", action="store_true", help="Fetch full news content (HTML paragraphs)")
    args = parser.parse_args()

    target_date = args.date
    fetch_full = args.fulltext

    results = []

    for symbol in STOCKS_A_SHARE:
        bundle = prepare_symbol_context(symbol, "A", target_date=target_date, fetch_full_content=fetch_full)
        results.append(bundle)

    for symbol in STOCKS_US_HK:
        bundle = prepare_symbol_context(symbol, "US/HK", target_date=target_date, fetch_full_content=fetch_full)
        results.append(bundle)

    if results:
        df = pd.DataFrame(results)
        output_file = f"stock_data_{target_date or 'latest'}_{int(time.time())}.csv"
        df.to_csv(output_file, index=False, encoding="utf-8-sig")
        print(f"Saved data bundles to {output_file}")
    else:
        print("No data generated.")


if __name__ == "__main__":
    main()
