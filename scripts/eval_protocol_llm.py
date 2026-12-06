#!/usr/bin/env python3
"""Evaluate protocol golden suite via LLM or hybrid (morning Ollama check).

Examples:
  python scripts/eval_protocol_llm.py --provider none
  python scripts/eval_protocol_llm.py --provider ollama --model qwen2.5:1.5b-instruct-q4_K_M
  python scripts/eval_protocol_llm.py --provider openai_compatible --base-url http://127.0.0.1:11434/v1
  python scripts/eval_protocol_llm.py --provider hybrid --model qwen2.5:1.5b-instruct-q4_K_M

Prints the same published/honest metrics table as suite_metrics.
Does not log transcript text.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from jazz_scribe.llm import ProtocolBuilder  # noqa: E402
from jazz_scribe.llm.config import LlmConfig  # noqa: E402
from jazz_scribe.llm.golden_score import (  # noqa: E402
    list_golden_cases,
    load_participants,
    load_transcript,
    score_golden_suite,
)
from jazz_scribe.llm.suite_metrics import (  # noqa: E402
    build_summary_table,
    check_floors,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--provider",
        default="none",
        choices=[
            "none",
            "ollama",
            "openai_compatible",
            "hybrid",
            "hybrid_v2",
            "mock",
        ],
    )
    parser.add_argument("--model", default="qwen2.5:1.5b-instruct-q4_K_M")
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    parser.add_argument("--allow-cloud", action="store_true")
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--retries", type=int, default=2)
    parser.add_argument(
        "--split",
        default="all",
        help="all|dev|validation|test|probe — filter cases by split",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional JSON path for full summary",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s %(message)s",
    )
    # Never attach transcript handlers; http_util already omits bodies.
    cfg = LlmConfig(
        provider=args.provider,
        model=args.model,
        base_url=args.base_url,
        allow_cloud=args.allow_cloud,
        timeout_seconds=args.timeout,
        retries=args.retries,
    )
    cfg.validate()
    builder = ProtocolBuilder(cfg)
    golden = ROOT / "testdata" / "protocol" / "golden"
    protocols = {}
    for case_dir in list_golden_cases(golden):
        expected = json.loads(
            (case_dir / "expected.protocol.json").read_text(encoding="utf-8")
        )
        split = str(expected.get("split") or "dev")
        if args.split != "all" and split != args.split:
            continue
        protocols[case_dir.name] = builder.build(
            transcript_lines=load_transcript(case_dir),
            participants=load_participants(case_dir),
        )
        logging.info(
            "case_done id=%s provider=%s mode=%s",
            case_dir.name,
            cfg.provider,
            (protocols[case_dir.name].meta or {}).get("mode"),
        )

    suite = score_golden_suite(protocols, golden_dir=golden)
    summary = build_summary_table(suite)
    summary["eval"] = {
        "provider": args.provider,
        "model": args.model,
        "base_url": args.base_url,
        "allow_cloud": args.allow_cloud,
        "split_filter": args.split,
        "case_count_scored": len(protocols),
    }
    floors = [
        {"split": r.split, "ok": r.ok, "failures": r.failures}
        for r in check_floors(summary)
    ]
    summary["floors"] = floors

    print(json.dumps(
        {
            "published": summary.get("published"),
            "honest": summary.get("honest"),
            "floors": floors,
            "eval": summary["eval"],
        },
        ensure_ascii=False,
        indent=2,
    ))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    return 0 if all(f["ok"] for f in floors) else 2


if __name__ == "__main__":
    raise SystemExit(main())
