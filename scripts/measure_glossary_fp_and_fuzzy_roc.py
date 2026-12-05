#!/usr/bin/env python3
"""Per-pack false-positive scan + fuzzy ROC thresholds (offline, no ASR)."""

from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from jazz_scribe.asr.glossary_packs import (  # noqa: E402
    FUZZY_RECOMMENDED_MAX_DISTANCE,
    FUZZY_RECOMMENDED_MIN_TOKEN_LEN,
    FUZZY_RECOMMENDED_USE_TRANSLIT,
    apply_glossary_fuzzy,
    load_glossary_path,
    load_pack_file,
    pack_to_exact_map,
)

_WORD_RE = re.compile(r"[0-9A-Za-zА-Яа-яЁё_]+(?:-[0-9A-Za-zА-Яа-яЁё_]+)*", re.UNICODE)


def _tok_char(ch: str) -> bool:
    return ch.isalnum() or ch in {"_", "-", "."}


def exact_hits(text: str, exact: dict[str, str], pack: str) -> list[dict]:
    low = text.casefold()
    out: list[dict] = []
    for variant, canon in exact.items():
        needle = variant.casefold()
        if not needle or needle == canon.casefold():
            continue
        start = 0
        while True:
            idx = low.find(needle, start)
            if idx < 0:
                break
            left = idx == 0 or not _tok_char(text[idx - 1])
            right = idx + len(variant) >= len(text) or not _tok_char(text[idx + len(variant)])
            if (" " in variant) or (left and right):
                if text[idx : idx + len(variant)].casefold() != canon.casefold():
                    out.append(
                        {
                            "pack": pack,
                            "mode": "exact",
                            "variant": variant,
                            "canon": canon,
                            "context": text[max(0, idx - 28) : idx + len(variant) + 28]
                            .replace("\n", " ")
                            .strip(),
                        }
                    )
            start = idx + max(1, len(variant))
    return out


def fuzzy_hits(text: str, pack_obj, pack: str, **kw) -> list[dict]:
    out: list[dict] = []
    for m in _WORD_RE.finditer(text):
        tok = m.group(0)
        nxt = apply_glossary_fuzzy(tok, pack_obj, **kw)
        if nxt != tok:
            out.append(
                {
                    "pack": pack,
                    "mode": "fuzzy",
                    "variant": tok,
                    "canon": nxt,
                    "context": text[max(0, m.start() - 28) : m.end() + 28]
                    .replace("\n", " ")
                    .strip(),
                }
            )
    return out


def load_neutral() -> tuple[str, dict[str, str]]:
    path = ROOT / "config/glossaries/eval/neutral-ru.txt"
    raw = path.read_text(encoding="utf-8")
    sections: dict[str, str] = {}
    name = "all"
    buf: list[str] = []
    for line in raw.splitlines():
        if line.startswith("# "):
            if buf:
                sections[name] = "\n".join(buf)
            name = line[2:].strip()
            buf = []
        else:
            buf.append(line)
    if buf:
        sections[name] = "\n".join(buf)
    # Strict neutral: conversational / literary only.
    strict_keys = [k for k in sections if k.startswith("sova") or k.startswith("pushkin")
                   or k.startswith("fixture_smoke") or k.startswith("fixture_noise")]
    strict = "\n".join(sections[k] for k in strict_keys if k in sections)
    return strict, sections


def mutate_token(tok: str, rng: random.Random) -> str:
    """Synthetic GigaAM/Whisper-ish single-character error."""
    if len(tok) < 5:
        return tok
    chars = list(tok)
    i = rng.randrange(len(chars))
    op = rng.choice(["sub", "del", "ins", "swap"])
    alphabet = "абвгдежзийклмнопрстуфхцчшщыэюяabcdefghijklmnopqrstuvwxyz"
    if op == "sub":
        chars[i] = rng.choice(alphabet)
    elif op == "del" and len(chars) > 5:
        del chars[i]
    elif op == "ins":
        chars.insert(i, rng.choice(alphabet))
    elif op == "swap" and i + 1 < len(chars):
        chars[i], chars[i + 1] = chars[i + 1], chars[i]
    return "".join(chars)


def build_synthetic_errors(pack_obj, n: int = 200, seed: int = 20261206) -> list[tuple[str, str]]:
    """(noisy, canon) pairs from fuzzy-enabled variants."""
    rng = random.Random(seed)
    pairs: list[tuple[str, str]] = []
    pool: list[tuple[str, str]] = []
    for e in pack_obj.entries:
        if not e.fuzzy:
            continue
        for v in e.variants:
            if " " in v or len(v) < 5:
                continue
            pool.append((v, e.canon))
    if not pool:
        # Fall back to long variants even without fuzzy flag
        for e in pack_obj.entries:
            for v in e.variants:
                if " " not in v and len(v) >= 6:
                    pool.append((v, e.canon))
    if not pool:
        return []
    while len(pairs) < n:
        src, canon = rng.choice(pool)
        noisy = mutate_token(src, rng)
        if noisy.casefold() == src.casefold():
            continue
        pairs.append((noisy, canon))
    return pairs


def roc_grid(pack_obj, pairs: list[tuple[str, str]], neutral: str) -> list[dict]:
    rows = []
    for max_d in (1, 2):
        for min_len in (5, 6, 7, 8):
            for use_tr in (True, False):
                fixed = 0
                for noisy, canon in pairs:
                    out = apply_glossary_fuzzy(
                        noisy,
                        pack_obj,
                        max_distance=max_d,
                        min_token_len=min_len,
                        use_translit=use_tr,
                    )
                    if out.casefold() == canon.casefold():
                        fixed += 1
                fp = len(
                    fuzzy_hits(
                        neutral,
                        pack_obj,
                        pack_obj.name,
                        max_distance=max_d,
                        min_token_len=min_len,
                        use_translit=use_tr,
                    )
                )
                tp_rate = fixed / len(pairs) if pairs else 0.0
                rows.append(
                    {
                        "max_distance": max_d,
                        "min_token_len": min_len,
                        "use_translit": use_tr,
                        "tp_fixed": fixed,
                        "tp_rate": round(tp_rate, 4),
                        "fp_neutral": fp,
                        "score": round(tp_rate - 0.15 * fp, 4),
                    }
                )
    rows.sort(key=lambda r: (-r["score"], r["fp_neutral"], -r["tp_rate"]))
    return rows


def main() -> int:
    out_dir = ROOT / "docs/verification/jargon-fp-2026-12-06"
    out_dir.mkdir(parents=True, exist_ok=True)
    strict, sections = load_neutral()
    builtin = ROOT / "config/glossaries/builtin"

    pack_rows = []
    all_hits: list[dict] = []
    for path in sorted(builtin.glob("*.toml")):
        pack = load_pack_file(path)
        exact = pack_to_exact_map(pack)
        he = exact_hits(strict, exact, path.name)
        hf = fuzzy_hits(
            strict,
            pack,
            path.name,
            max_distance=FUZZY_RECOMMENDED_MAX_DISTANCE,
            min_token_len=FUZZY_RECOMMENDED_MIN_TOKEN_LEN,
            use_translit=FUZZY_RECOMMENDED_USE_TRANSLIT,
        )
        # Also scan golden (explainable jargon) separately
        golden = "\n".join(v for k, v in sections.items() if k.startswith("golden_"))
        he_g = exact_hits(golden, exact, path.name)
        pack_rows.append(
            {
                "pack": path.name,
                "entries": len(pack.entries),
                "strict_exact_hits": len(he),
                "strict_fuzzy_hits": len(hf),
                "golden_exact_hits": len(he_g),
                "strict_hits": he + hf,
            }
        )
        all_hits.extend(he + hf)

    merged = load_glossary_path(ROOT / "config/glossaries/manifest.toml")
    pairs = build_synthetic_errors(merged, n=240)
    roc = roc_grid(merged, pairs, strict)
    best = roc[0] if roc else {}

    summary = {
        "schema": 1,
        "neutral_strict_chars": len(strict),
        "neutral_sources_strict": [
            k
            for k in sections
            if k.startswith(("sova", "pushkin", "fixture_smoke", "fixture_noise"))
        ],
        "recommended_fuzzy": {
            "max_distance": FUZZY_RECOMMENDED_MAX_DISTANCE,
            "min_token_len": FUZZY_RECOMMENDED_MIN_TOKEN_LEN,
            "use_translit": FUZZY_RECOMMENDED_USE_TRANSLIT,
            "roc_best": best,
            "note": "Chosen for FP≈0 on strict neutral while keeping TP on synthetic typos",
        },
        "packs": [
            {k: v for k, v in row.items() if k != "strict_hits"} for row in pack_rows
        ],
        "strict_hits": all_hits,
        "strict_hit_count": len(all_hits),
        "roc": roc[:12],
        "synthetic_pairs": len(pairs),
    }
    (out_dir / "fp-per-pack.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    md = [
        "# Glossary FP + fuzzy ROC (2026-12-06)",
        "",
        f"Strict neutral chars: **{len(strict)}** "
        "(SOVA CC BY 4.0 refs + Pushkin PD + smoke/noise).",
        f"Strict hits (all packs): **{len(all_hits)}** "
        "(expect 0, or explainable product terms in smoke).",
        "",
        "## Recommended fuzzy",
        "",
        f"- max_distance = **{FUZZY_RECOMMENDED_MAX_DISTANCE}**",
        f"- min_token_len = **{FUZZY_RECOMMENDED_MIN_TOKEN_LEN}**",
        f"- use_translit = **{FUZZY_RECOMMENDED_USE_TRANSLIT}**",
        f"- ROC best row: `{json.dumps(best, ensure_ascii=False)}`",
        "",
        "## Per pack (strict)",
        "",
        "| Pack | entries | exact FP | fuzzy FP | golden exact (jargon OK) |",
        "|------|--------:|---------:|---------:|-------------------------:|",
    ]
    for row in pack_rows:
        md.append(
            f"| `{row['pack']}` | {row['entries']} | {row['strict_exact_hits']} | "
            f"{row['strict_fuzzy_hits']} | {row['golden_exact_hits']} |"
        )
    if all_hits:
        md += ["", "## Strict hit list", ""]
        for h in all_hits[:50]:
            md.append(
                f"- `{h['pack']}`/{h['mode']}: `{h['variant']}` → `{h['canon']}` — {h['context']}"
            )
    else:
        md += ["", "Strict hit list: **empty**.", ""]
    (out_dir / "README.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(
        {"strict_hits": len(all_hits), "best": best, "pairs": len(pairs)},
        ensure_ascii=False,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
