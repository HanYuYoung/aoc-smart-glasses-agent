from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values


PROJECT_ROOT = Path(__file__).resolve().parents[2]
AVAILABLE_DEEPSEEK_MODELS = ("deepseek-flash", "deepseek-v4-pro")


@dataclass(frozen=True)
class AppConfig:
    api_key: str
    llm_provider: str = "deepseek"
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-flash"
    minimax_api_key: str = ""
    minimax_base_url: str = "https://api.minimax.io/anthropic"
    minimax_model: str = "MiniMax-M2.7"
    database_path: Path = PROJECT_ROOT / "backend" / "data" / "kefu.sqlite3"
    asset_dir: Path = PROJECT_ROOT / "客服文档素材"


def _read_env_file(root: Path) -> dict[str, str]:
    env_file = root / ".env"
    if not env_file.exists():
        return {}
    raw = dotenv_values(env_file)
    return {key: (value or "").strip() for key, value in raw.items() if key}


def load_api_key(project_root: Path | None = None) -> str:
    root = project_root or PROJECT_ROOT
    for env_name in ("DEEPSEEK_API_KEY", "OPENAI_API_KEY"):
        value = os.getenv(env_name, "").strip()
        if value:
            return value

    env_map = _read_env_file(root)
    for env_name in ("DEEPSEEK_API_KEY", "OPENAI_API_KEY"):
        value = env_map.get(env_name, "").strip()
        if value:
            return value

    material_file = root / "api_key和接口代码.txt"
    if not material_file.exists():
        return ""

    content = material_file.read_text(encoding="utf-8", errors="ignore")
    match = re.search(r"sk-[A-Za-z0-9_-]{16,}", content)
    return match.group(0) if match else ""


def load_default_model(project_root: Path | None = None) -> str:
    root = project_root or PROJECT_ROOT
    env_val = os.getenv("DEEPSEEK_MODEL", "").strip()
    if env_val in AVAILABLE_DEEPSEEK_MODELS:
        return env_val
    file_val = _read_env_file(root).get("DEEPSEEK_MODEL", "").strip()
    if file_val in AVAILABLE_DEEPSEEK_MODELS:
        return file_val
    return "deepseek-flash"


def load_minimax_api_key(project_root: Path | None = None) -> str:
    root = project_root or PROJECT_ROOT
    for env_name in ("MINIMAX_API_KEY", "ANTHROPIC_API_KEY"):
        value = os.getenv(env_name, "").strip()
        if value:
            return value
    env_map = _read_env_file(root)
    for env_name in ("MINIMAX_API_KEY", "ANTHROPIC_API_KEY"):
        value = env_map.get(env_name, "").strip()
        if value:
            return value
    return ""


def load_minimax_model() -> str:
    return os.getenv("MINIMAX_MODEL", "MiniMax-M2.7").strip() or "MiniMax-M2.7"
