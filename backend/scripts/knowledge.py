import argparse
import time

from app.services.ai import index, models


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "operation", choices=["download", "backfill", "worker", "drain"]
    )
    parser.add_argument("--batch", type=int, default=100)
    args = parser.parse_args()
    if args.operation == "download":
        for rank in (False, True):
            models.load(rank, True)
    elif args.operation == "backfill":
        index.backfill(max(1, args.batch))
    else:
        while True:
            if not index.work():
                if args.operation == "drain":
                    return
                time.sleep(2)


if __name__ == "__main__":
    main()
