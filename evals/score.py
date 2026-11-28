#!/usr/bin/env python3
"""Thin entry point: `python evals/score.py lawqa --pred preds.jsonl` (see idg/scoring.py for the full docs)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from idg import scoring
if __name__ == "__main__":
    if "--gold" not in sys.argv and len(sys.argv) > 1 and sys.argv[1] == "lawqa":
        sys.argv += ["--gold", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "law_qa.jsonl")]
    scoring.main()
