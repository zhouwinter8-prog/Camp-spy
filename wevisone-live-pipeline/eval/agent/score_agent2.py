"""Summarize preserved acceptance judgments without silently re-scoring records."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from eval.agent.acceptance import summary

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True, help='existing result file')
    parser.add_argument('--summary', type=Path)
    arguments = parser.parse_args()
    scores = summary(json.loads(arguments.out.read_text()))
    if arguments.summary:
        arguments.summary.write_text(json.dumps(scores, indent=2))
    print(json.dumps(scores))
