import argparse
import json
from .pipeline import run_pipeline

def main():
    parser = argparse.ArgumentParser(description="Geopolitical Knowledge Engine Phase 1")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Run the ingestion pipeline")
    run.add_argument("--config", default="config")
    run.add_argument("--seed", type=int, default=None)
    args = parser.parse_args()
    if args.command == "run":
        print(json.dumps(run_pipeline(args.config, args.seed), indent=2))

if __name__ == "__main__":
    main()
