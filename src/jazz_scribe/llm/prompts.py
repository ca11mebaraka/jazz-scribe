"""Load Russian prompt templates from disk."""

from __future__ import annotations

from pathlib import Path

_PACKAGE_PROMPTS = Path(__file__).resolve().parents[1] / "prompts" / "ru"


def resolve_prompts_dir(configured: Path | None) -> Path:
    if configured and Path(configured).exists():
        return Path(configured)
    if _PACKAGE_PROMPTS.exists():
        return _PACKAGE_PROMPTS
    cwd = Path.cwd() / "prompts" / "ru"
    if cwd.exists():
        return cwd
    raise FileNotFoundError("prompts/ru not found; ship prompts with the package")


def load_template(prompts_dir: Path, name: str) -> str:
    path = prompts_dir / name
    return path.read_text(encoding="utf-8")


def render_template(template: str, **kwargs: str) -> str:
    out = template
    for key, value in kwargs.items():
        out = out.replace("{{" + key + "}}", value)
    return out
