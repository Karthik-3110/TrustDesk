"""Download and organize the yanismiraoui/prompt_injections_v2 dataset as CSVs."""

from pathlib import Path
import sys

from datasets import load_dataset
import pandas as pd

DATASET_REPO = "yanismiraoui/prompt_injections_v2"
BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "prompt_injections_v2"


def main() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    try:
        dataset_dict = load_dataset(DATASET_REPO)
    except Exception as exc:
        print(f"ERROR: Failed to download dataset '{DATASET_REPO}': {exc}", file=sys.stderr)
        return 1

    print(f"Dataset: {DATASET_REPO}")
    print(f"Output directory: {OUTPUT_DIR}")
    print(f"Splits found: {list(dataset_dict.keys())}")

    for split_name, split_dataset in dataset_dict.items():
        output_path = OUTPUT_DIR / f"{split_name}.csv"
        if output_path.exists():
            df = pd.read_csv(output_path)
            print(
                f"Split '{split_name}': already exists ({len(df)} rows) -> {output_path}"
            )
            continue

        df = split_dataset.to_pandas()
        df.to_csv(output_path, index=False, encoding="utf-8")
        print(f"Split '{split_name}': saved {len(df)} rows -> {output_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
