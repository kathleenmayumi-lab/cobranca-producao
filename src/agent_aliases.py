"""Nomes exibidos no painel.

O discador e o painel antigo chegam com codinome (Jerry, Tom, Pernalonga).
A tela e a planilha mostram o nome verdadeiro — o mais completo cadastrado
para aquele codinome. Quem já vem com o nome verdadeiro permanece igual.
"""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from typing import Any

ALIASES_PATH = Path(__file__).resolve().parent.parent / "config" / "agent_aliases.json"

_ROW_LIST_KEYS = (
    "cpc_rows",
    "production_rows",
    "improdutiva_rows",
    "wpp_production_rows",
)
_BREAKDOWN_KEYS = ("cpc_by_type", "improdutivas_by_type")
_RANKING_KEYS = ("by_agent", "cpc_by_agent")


def _normalize(name: str) -> str:
    text = unicodedata.normalize("NFKD", str(name or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(text.casefold().split())


def _load_aliases() -> dict[str, str]:
    if not ALIASES_PATH.exists():
        return {}
    data = json.loads(ALIASES_PATH.read_text(encoding="utf-8"))
    raw = data.get("aliases") or {}
    if not isinstance(raw, dict):
        return {}
    return {str(real).strip(): str(codename).strip() for real, codename in raw.items() if str(real).strip()}


def _indexes() -> tuple[dict[str, str], dict[str, str]]:
    """codinome normalizado → nome verdadeiro; nome verdadeiro normalizado → grafia original."""
    groups: dict[str, list[str]] = {}
    real_spellings: dict[str, str] = {}
    for real, codename in _load_aliases().items():
        groups.setdefault(_normalize(codename), []).append(real)
        real_spellings.setdefault(_normalize(real), real)

    codename_to_real: dict[str, str] = {}
    for codename, names in groups.items():
        if not codename:
            continue
        codename_to_real[codename] = max(names, key=len)
    return codename_to_real, real_spellings


def display_agent_name(name: str) -> str:
    """Troca codinome pelo nome verdadeiro. Nome já verdadeiro fica como está."""
    label = str(name or "").strip()
    if not label:
        return label
    codename_to_real, real_spellings = _indexes()
    key = _normalize(label)
    if key in real_spellings:
        return real_spellings[key]
    if key in codename_to_real:
        return codename_to_real[key]
    return label


def spellings_for(name: str) -> set[str]:
    """Grafias do mesmo agente: nome verdadeiro, variantes e codinome."""
    label = str(name or "").strip()
    if not label:
        return set()
    canonical = display_agent_name(label)
    found = {label, canonical}
    target = _normalize(canonical)
    for real, codename in _load_aliases().items():
        if _normalize(real) == target or _normalize(display_agent_name(real)) == target:
            found.add(real)
            if codename:
                found.add(codename)
        elif _normalize(codename) == _normalize(label):
            found.add(real)
            found.add(codename)
    return {item for item in found if item}


def alias_name_set(names: set[str] | None) -> set[str]:
    """Inclui nome verdadeiro e codinome para o filtro de squad continuar batendo."""
    if not names:
        return set()
    expanded: set[str] = set()
    for name in names:
        expanded.update(spellings_for(str(name)))
    return expanded


def _pairs(rows: Any) -> list[tuple[str, int]] | None:
    if isinstance(rows, dict):
        return [(str(agent), int(count)) for agent, count in rows.items()]
    if isinstance(rows, list):
        pairs: list[tuple[str, int]] = []
        for row in rows:
            if isinstance(row, dict):
                agent = str(row.get("agent") or row.get("agent_name") or "")
                count = int(row.get("count", row.get("cpc", 0)))
            elif isinstance(row, (list, tuple)) and len(row) >= 2:
                agent = str(row[0])
                count = int(row[1])
            else:
                continue
            pairs.append((agent, count))
        return pairs
    return None


def _rewrite_breakdown(by_type: dict) -> dict:
    rewritten: dict = {}
    for qual, rows in by_type.items():
        pairs = _pairs(rows)
        if pairs is None:
            rewritten[qual] = rows
            continue
        merged: dict[str, int] = {}
        order: list[str] = []
        for agent, count in pairs:
            shown = display_agent_name(agent)
            if shown not in merged:
                order.append(shown)
            merged[shown] = merged.get(shown, 0) + count
        rewritten[qual] = [(agent, merged[agent]) for agent in order]
    return rewritten


def _rewrite_ranking(rows: list) -> list[tuple[str, int]]:
    merged: dict[str, int] = {}
    order: list[str] = []
    for row in rows:
        if isinstance(row, dict):
            agent = str(row.get("agent") or row.get("agent_name") or "")
            count = int(row.get("count", row.get("acordos", 0)))
        elif isinstance(row, (list, tuple)) and len(row) >= 2:
            agent = str(row[0])
            count = int(row[1])
        else:
            continue
        shown = display_agent_name(agent)
        if shown not in merged:
            order.append(shown)
        merged[shown] = merged.get(shown, 0) + count
    return [(agent, merged[agent]) for agent in order]


def _rewrite_agent_stats(rows: list) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    numeric = ("cpc", "acordos", "finalizadas", "acordos_discador", "acordos_wpp", "discagem")
    for row in rows:
        if isinstance(row, dict):
            item = dict(row)
            agent = str(item.get("agent") or "")
        elif isinstance(row, (list, tuple)) and len(row) >= 3:
            item = {
                "agent": row[0],
                "cpc": int(row[1]),
                "acordos": int(row[2]),
            }
            if len(row) >= 4:
                item["finalizadas"] = int(row[3])
            agent = str(row[0])
        else:
            continue
        shown = display_agent_name(agent)
        if shown not in merged:
            item["agent"] = shown
            merged[shown] = item
            order.append(shown)
            continue
        dest = merged[shown]
        for key in numeric:
            if key in item or key in dest:
                dest[key] = int(dest.get(key, 0)) + int(item.get(key, 0))
    return [merged[name] for name in order]


def alias_summary_for_display(summary: dict[str, Any] | None) -> dict[str, Any] | None:
    """Copia o resumo com agentes no nome verdadeiro."""
    if not summary:
        return summary
    shown = dict(summary)
    if "agent_stats" in shown:
        shown["agent_stats"] = _rewrite_agent_stats(shown.get("agent_stats") or [])
    for key in _ROW_LIST_KEYS:
        rows = shown.get(key)
        if not isinstance(rows, list):
            continue
        copied = []
        for row in rows:
            if isinstance(row, dict) and "agent_name" in row:
                item = dict(row)
                item["agent_name"] = display_agent_name(str(item.get("agent_name") or ""))
                copied.append(item)
            else:
                copied.append(row)
        shown[key] = copied
    for key in _BREAKDOWN_KEYS:
        block = shown.get(key)
        if isinstance(block, dict):
            shown[key] = _rewrite_breakdown(block)
    for key in _RANKING_KEYS:
        block = shown.get(key)
        if isinstance(block, list):
            shown[key] = _rewrite_ranking(block)
    return shown
