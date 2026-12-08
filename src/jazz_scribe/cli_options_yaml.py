"""Minimal YAML subset loader/dumper for cli-options catalog (no PyYAML).

Supports: mappings, sequences, scalars, comments, literal `|` and folded `>`
block scalars, single/double quoted strings. Enough for docs/cli-options.yaml.
"""

from __future__ import annotations

from typing import Any


class YamlError(ValueError):
    """Invalid YAML subset."""


def load(text: str) -> Any:
    lines = text.splitlines()
    # Strip full-line comments and trailing spaces; keep empty lines for blocks.
    cleaned: list[str] = []
    for line in lines:
        if not line.strip():
            cleaned.append("")
            continue
        if line.lstrip().startswith("#"):
            continue
        cleaned.append(line.rstrip())
    # Drop leading/trailing empties
    while cleaned and cleaned[0] == "":
        cleaned.pop(0)
    while cleaned and cleaned[-1] == "":
        cleaned.pop()
    if not cleaned:
        return None
    value, next_i = _parse_block(cleaned, 0, 0)
    # Skip trailing empties
    while next_i < len(cleaned) and cleaned[next_i] == "":
        next_i += 1
    if next_i != len(cleaned):
        raise YamlError(f"trailing content at line {next_i + 1}: {cleaned[next_i]!r}")
    return value


def load_path(path: str | bytes) -> Any:
    from pathlib import Path

    return load(Path(path).read_text(encoding="utf-8"))


def dump(data: Any) -> str:
    """Serialize to the same YAML subset (for generator / sync)."""
    return _dump(data, indent=0).rstrip() + "\n"


def _indent_level(line: str) -> int:
    if not line:
        return -1
    return len(line) - len(line.lstrip(" "))


def _parse_block(lines: list[str], i: int, indent: int) -> tuple[Any, int]:
    while i < len(lines) and lines[i] == "":
        i += 1
    if i >= len(lines):
        return None, i
    line = lines[i]
    level = _indent_level(line)
    if level < indent:
        return None, i
    stripped = line.strip()
    if stripped.startswith("- "):
        return _parse_seq(lines, i, level)
    if ":" in stripped and not stripped.startswith('"') and not stripped.startswith("'"):
        # mapping or key: value
        return _parse_map(lines, i, level)
    return _parse_scalar_line(stripped), i + 1


def _parse_map(lines: list[str], i: int, indent: int) -> tuple[dict[str, Any], int]:
    out: dict[str, Any] = {}
    while i < len(lines):
        line = lines[i]
        if line == "":
            i += 1
            continue
        level = _indent_level(line)
        if level < indent:
            break
        if level > indent:
            raise YamlError(f"unexpected indent at line {i + 1}: {line!r}")
        stripped = line.strip()
        if stripped.startswith("- "):
            break
        if ":" not in stripped:
            raise YamlError(f"expected key: at line {i + 1}: {line!r}")
        key, _, rest = stripped.partition(":")
        key = key.strip()
        rest = rest.strip()
        if rest == "|" or rest == ">":
            style = rest
            block, i = _parse_block_scalar(lines, i + 1, indent + 2, folded=(style == ">"))
            out[key] = block
            continue
        if rest == "":
            # nested map/seq
            nested, i = _parse_block(lines, i + 1, indent + 2)
            out[key] = nested
            continue
        out[key] = _parse_scalar_line(rest)
        i += 1
    return out, i


def _parse_seq(lines: list[str], i: int, indent: int) -> tuple[list[Any], int]:
    out: list[Any] = []
    while i < len(lines):
        line = lines[i]
        if line == "":
            i += 1
            continue
        level = _indent_level(line)
        if level < indent:
            break
        if level > indent:
            raise YamlError(f"unexpected indent in sequence at line {i + 1}")
        stripped = line.strip()
        if not stripped.startswith("- "):
            break
        rest = stripped[2:].strip()
        if rest == "|" or rest == ">":
            style = rest
            block, i = _parse_block_scalar(lines, i + 1, indent + 2, folded=(style == ">"))
            out.append(block)
            continue
        if rest == "":
            nested, i = _parse_block(lines, i + 1, indent + 2)
            out.append(nested)
            continue
        # inline map on same line: `- flag: --asr`
        if ":" in rest and not rest.startswith(("'", '"')):
            # Could be `key: value` starting an inline mapping item
            key, _, val = rest.partition(":")
            key = key.strip()
            val = val.strip()
            item: dict[str, Any] = {}
            if val == "|" or val == ">":
                style = val
                block, i = _parse_block_scalar(lines, i + 1, indent + 2, folded=(style == ">"))
                item[key] = block
            elif val == "":
                nested, i = _parse_block(lines, i + 1, indent + 2)
                item[key] = nested
            else:
                item[key] = _parse_scalar_line(val)
                i += 1
                # continuation keys at indent+2
                while i < len(lines):
                    cont = lines[i]
                    if cont == "":
                        i += 1
                        continue
                    cl = _indent_level(cont)
                    if cl < indent + 2:
                        break
                    if cl > indent + 2:
                        raise YamlError(f"bad continuation indent line {i + 1}")
                    cs = cont.strip()
                    if cs.startswith("- "):
                        break
                    if ":" not in cs:
                        raise YamlError(f"expected key in list item line {i + 1}")
                    ck, _, cv = cs.partition(":")
                    ck = ck.strip()
                    cv = cv.strip()
                    if cv == "|" or cv == ">":
                        block, i = _parse_block_scalar(
                            lines, i + 1, indent + 4, folded=(cv == ">")
                        )
                        item[ck] = block
                    elif cv == "":
                        nested, i = _parse_block(lines, i + 1, indent + 4)
                        item[ck] = nested
                    else:
                        item[ck] = _parse_scalar_line(cv)
                        i += 1
            out.append(item)
            continue
        out.append(_parse_scalar_line(rest))
        i += 1
    return out, i


def _parse_block_scalar(
    lines: list[str], i: int, indent: int, *, folded: bool
) -> tuple[str, int]:
    chunks: list[str] = []
    while i < len(lines):
        line = lines[i]
        if line == "":
            chunks.append("")
            i += 1
            # peek: if next non-empty is dedented, stop after keeping blank
            j = i
            while j < len(lines) and lines[j] == "":
                j += 1
            if j >= len(lines) or _indent_level(lines[j]) < indent:
                # trailing blanks belong outside; drop the ones we over-consumed
                break
            continue
        level = _indent_level(line)
        if level < indent:
            break
        chunks.append(line[indent:] if level >= indent else line.lstrip())
        i += 1
    # trim trailing empty chunks
    while chunks and chunks[-1] == "":
        chunks.pop()
    if folded:
        # fold single newlines to spaces; keep blank lines as paragraph breaks
        parts: list[str] = []
        buf: list[str] = []
        for ch in chunks:
            if ch == "":
                if buf:
                    parts.append(" ".join(buf))
                    buf = []
                parts.append("")
            else:
                buf.append(ch)
        if buf:
            parts.append(" ".join(buf))
        text = "\n".join(parts)
    else:
        text = "\n".join(chunks)
    if text and not text.endswith("\n"):
        text += "\n"
    return text.rstrip("\n"), i


def _parse_scalar_line(s: str) -> Any:
    if s == "" or s == "~" or s == "null":
        return None
    if s == "true" or s == "True":
        return True
    if s == "false" or s == "False":
        return False
    if s == "[]":
        return []
    if s == "{}":
        return {}
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return _unquote(s)
    # number?
    try:
        if "." in s or "e" in s.lower():
            return float(s)
        return int(s)
    except ValueError:
        pass
    return s


def _unquote(s: str) -> str:
    q = s[0]
    body = s[1:-1]
    if q == "'":
        return body.replace("''", "'")
    out: list[str] = []
    esc = False
    for ch in body:
        if esc:
            mapping = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"'}
            out.append(mapping.get(ch, ch))
            esc = False
        elif ch == "\\":
            esc = True
        else:
            out.append(ch)
    return "".join(out)


def _dump(data: Any, indent: int) -> str:
    sp = " " * indent
    if isinstance(data, dict):
        if not data:
            return sp + "{}\n"
        parts: list[str] = []
        for k, v in data.items():
            if isinstance(v, list) and not v:
                parts.append(f"{sp}{k}: []\n")
            elif isinstance(v, dict) and not v:
                parts.append(f"{sp}{k}: {{}}\n")
            elif isinstance(v, (dict, list)):
                parts.append(f"{sp}{k}:\n{_dump(v, indent + 2)}")
            elif isinstance(v, str) and ("\n" in v or len(v) > 80):
                parts.append(f"{sp}{k}: |\n")
                for line in v.splitlines() or [""]:
                    parts.append(f"{sp}  {line}\n")
            else:
                parts.append(f"{sp}{k}: {_dump_scalar(v)}\n")
        return "".join(parts)
    if isinstance(data, list):
        if not data:
            return sp + "[]\n"
        parts = []
        for item in data:
            if isinstance(item, dict):
                keys = list(item.items())
                if not keys:
                    parts.append(f"{sp}- {{}}\n")
                    continue
                first_k, first_v = keys[0]
                if isinstance(first_v, (dict, list)):
                    parts.append(f"{sp}- {first_k}:\n{_dump(first_v, indent + 4)}")
                elif isinstance(first_v, str) and ("\n" in first_v or len(first_v) > 80):
                    parts.append(f"{sp}- {first_k}: |\n")
                    for line in first_v.splitlines() or [""]:
                        parts.append(f"{sp}    {line}\n")
                else:
                    parts.append(f"{sp}- {first_k}: {_dump_scalar(first_v)}\n")
                for k, v in keys[1:]:
                    if isinstance(v, (dict, list)):
                        parts.append(f"{sp}  {k}:\n{_dump(v, indent + 4)}")
                    elif isinstance(v, str) and ("\n" in v or len(v) > 80):
                        parts.append(f"{sp}  {k}: |\n")
                        for line in v.splitlines() or [""]:
                            parts.append(f"{sp}    {line}\n")
                    else:
                        parts.append(f"{sp}  {k}: {_dump_scalar(v)}\n")
            elif isinstance(item, list):
                parts.append(f"{sp}-\n{_dump(item, indent + 2)}")
            else:
                parts.append(f"{sp}- {_dump_scalar(item)}\n")
        return "".join(parts)
    return sp + _dump_scalar(data) + "\n"


def _dump_scalar(v: Any) -> str:
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return str(v)
    s = str(v)
    if s == "" or any(ch in s for ch in ":#{}[]&*!|>'\"%@`") or s.strip() != s:
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    if s.lower() in {"true", "false", "null", "~"}:
        return '"' + s + '"'
    return s
