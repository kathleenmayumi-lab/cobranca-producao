"""Mede o quadro 1 a 90 em dezembro, de 01 a 17/12/2026.

Mesmo criterio da peca de setembro: tentativa = mesmo telefone, mesmo dia,
ordenado pelo horario. Atendida = status Finalizada. Acordo = is_production.
1 a 30 = lista 1 a 30 (inclusive reciclada). 31 a 90 = 31 a 60 + 61 a 90.
91+, IR e STARS solta ficam de fora. Nao regrava o HTML de setembro.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SLIM = ROOT / "data" / "history" / "calls_slim"
LISTS = ROOT / "data" / "dialer_lists"
OUT = ROOT / "config" / "proj_5a_1a90_dez_2026.json"

INI = date(2026, 12, 1)
FIM = date(2026, 12, 17)
SPINS = 12
CADEIRA = 8319.90
PESSOAS_HOJE = 10
MARGINAL = 0.56
DU_MES = 22
CAIXA_ACORDO = {"1 a 30": 1492.0, "31 a 90": 1502.0}


def _fold(s: str) -> str:
    t = unicodedata.normalize("NFKD", str(s or ""))
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).casefold().split())


def faixa_de(list_name: str) -> str | None:
    n = _fold(list_name)
    if "stars" in n and "1 a 30" not in n:
        return None
    if any(x in n for x in ("91 a", "121 a", "181", "> 180", "over90", "over 90")):
        return None
    if "31 a 60" in n or "61 a 90" in n or "farfield" in n or "fairfield" in n:
        return "31 a 90"
    if "1 a 30" in n or "1 a n" in n or "fresh" in n:
        return "1 a 30"
    m = re.search(r"1 a (\d+)", n)
    return "1 a 30" if m and int(m.group(1)) <= 30 else None


def sublista_de(list_name: str) -> str | None:
    n = _fold(list_name)
    if "61 a 90" in n:
        return "61 a 90"
    if "31 a 60" in n or "farfield" in n or "fairfield" in n:
        return "31 a 60"
    if "1 a 30" in n or "1 a n" in n or "fresh" in n:
        return "1 a 30"
    return None


def carteira_do_dia(day: date) -> dict[str, int] | None:
    path = LISTS / day.isoformat() / "resumo.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    sheets = (data.get("early") or {}).get("sheets") or {}
    try:
        a = int(sheets.get("1 a 30") or 0)
        b = int(sheets.get("31 a 60") or 0)
        c = int(sheets.get("61 a 90") or 0)
    except (TypeError, ValueError):
        return None
    if a + b + c <= 0:
        return None
    return {"1 a 30": a, "31 a 60": b, "61 a 90": c, "31 a 90": b + c, "1 a 90": a + b + c}


def main() -> None:
    disc = defaultdict(lambda: defaultdict(int))
    fin = defaultdict(lambda: defaultdict(int))
    ac = defaultdict(lambda: defaultdict(int))
    gap = defaultdict(lambda: defaultdict(int))
    phones = defaultdict(int)
    sub_disc = defaultdict(lambda: defaultdict(int))
    sub_fin = defaultdict(lambda: defaultdict(int))
    sub_ac = defaultdict(lambda: defaultdict(int))
    sub_gap = defaultdict(lambda: defaultdict(int))
    sub_phones = defaultdict(int)
    dias: list[dict] = []

    day = INI
    while day <= FIM:
        if day.weekday() >= 5:
            day += timedelta(days=1)
            continue
        path = SLIM / f"{day.isoformat()}.json"
        if not path.exists():
            dias.append({"data": day.isoformat(), "ausente": True})
            day += timedelta(days=1)
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        by_phone: dict[tuple[str, str], list[tuple[str, bool, bool, str]]] = defaultdict(list)
        for row in payload.get("calls") or []:
            nome = str(row.get("list_name") or row.get("list_original_name") or "")
            fz = faixa_de(nome)
            phone = str(row.get("number") or "").strip()
            if not fz or not phone:
                continue
            sub = sublista_de(nome) or fz
            by_phone[(fz, phone)].append(
                (
                    str(row.get("call_date") or ""),
                    str(row.get("readable_status_text") or "") == "Finalizada",
                    bool(row.get("is_production")),
                    sub,
                    str(row.get("agent_name") or "").strip(),
                )
            )
        agentes: set[str] = set()
        disc_dia = 0
        ac_dia = 0
        por_faixa = defaultdict(int)
        loc_phones: dict[str, int] = defaultdict(int)
        loc_disc: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
        loc_fin: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
        loc_ac: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
        loc_gap: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
        loc_sub_phones: dict[str, int] = defaultdict(int)
        loc_sub_disc: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
        loc_sub_fin: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
        loc_sub_ac: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
        loc_sub_gap: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
        for (fz, _phone), calls in by_phone.items():
            calls.sort(key=lambda item: item[0])
            n = len(calls)
            loc_phones[fz] += 1
            votos: dict[str, int] = defaultdict(int)
            for i, (_quando, ok, prod, sub, agente) in enumerate(calls, start=1):
                if i <= SPINS:
                    loc_disc[fz][i] += 1
                    loc_fin[fz][i] += int(ok)
                    loc_ac[fz][i] += int(prod)
                disc_dia += 1
                ac_dia += int(prod)
                por_faixa[fz] += 1
                votos[sub] += 1
                if ok and agente:
                    agentes.add(agente)
            sub = max(votos, key=votos.get)
            loc_sub_phones[sub] += 1
            for i, (_quando, ok, prod, _sub, _agente) in enumerate(calls, start=1):
                if i <= SPINS:
                    loc_sub_disc[sub][i] += 1
                    loc_sub_fin[sub][i] += int(ok)
                    loc_sub_ac[sub][i] += int(prod)
            if n < 5:
                for k in range(n + 1, 6):
                    loc_gap[fz][k] += 1
                    loc_sub_gap[sub][k] += 1
        if disc_dia >= 20000:
            for fz, n in loc_phones.items():
                phones[fz] += n
            for fz, ks in loc_disc.items():
                for i, n in ks.items():
                    disc[fz][i] += n
                    fin[fz][i] += loc_fin[fz][i]
                    ac[fz][i] += loc_ac[fz][i]
            for fz, ks in loc_gap.items():
                for i, n in ks.items():
                    gap[fz][i] += n
            for sub, n in loc_sub_phones.items():
                sub_phones[sub] += n
            for sub, ks in loc_sub_disc.items():
                for i, n in ks.items():
                    sub_disc[sub][i] += n
                    sub_fin[sub][i] += loc_sub_fin[sub][i]
                    sub_ac[sub][i] += loc_sub_ac[sub][i]
            for sub, ks in loc_sub_gap.items():
                for i, n in ks.items():
                    sub_gap[sub][i] += n
        cart = carteira_do_dia(day)
        dias.append(
            {
                "data": day.isoformat(),
                "discagens": disc_dia,
                "acordos": ac_dia,
                "telefones": sum(1 for _ in by_phone),
                "agentes_que_atenderam": len(agentes),
                "disc_1a30": por_faixa["1 a 30"],
                "disc_31a90": por_faixa["31 a 90"],
                "carteira": cart,
            }
        )
        print(
            f"{day.isoformat()}  disc={disc_dia:6d}  ac={ac_dia:4d}  "
            f"fones={len(by_phone):5d}  agentes={len(agentes):2d}  "
            f"carteira={(cart or {}).get('1 a 90')}",
            flush=True,
        )
        day += timedelta(days=1)

    # Abaixo de 20 mil a discagem nao fechou expediente (1 toque e parou):
    # 02/11 feriado, 19/11, 27/11 e 30/11. 20/11 nao tem arquivo.
    uteis = [d for d in dias if d.get("discagens", 0) >= 20000]
    du = len(uteis)
    if du == 0:
        raise SystemExit("nenhum dia util com discagem")

    def por_dia(total: int) -> float:
        return total / du

    faixas = {}
    for fz in ("1 a 30", "31 a 90"):
        spins = []
        for k in range(1, SPINS + 1):
            d = disc[fz][k]
            f = fin[fz][k]
            a = ac[fz][k]
            spins.append(
                {
                    "spin": k,
                    "discagens": d,
                    "discagens_dia": round(por_dia(d), 1),
                    "atendidas": f,
                    "atendidas_dia": round(por_dia(f), 1),
                    "acordos": a,
                    "acordos_dia": round(por_dia(a), 2),
                    "pct_atendeu": round(100 * f / d, 2) if d else 0,
                    "pct_fechou": round(100 * a / f, 1) if f else 0,
                    "taxa_acordo_discagem": round(a / d, 6) if d else 0,
                }
            )
        faixas[fz] = {
            "telefones": phones[fz],
            "telefones_dia": round(por_dia(phones[fz]), 1),
            "spins": spins,
            "gap_ate_5a": {str(k): gap[fz][k] for k in range(1, 6)},
            "gap_ate_5a_dia": {str(k): round(por_dia(gap[fz][k]), 1) for k in range(1, 6)},
        }

    subs = {}
    for sub in ("1 a 30", "31 a 60", "61 a 90"):
        d5 = sub_disc[sub][5]
        spins_sub = []
        for k in range(1, 6):
            d = sub_disc[sub][k]
            f = sub_fin[sub][k]
            a = sub_ac[sub][k]
            spins_sub.append(
                {
                    "spin": k,
                    "discagens_dia": round(por_dia(d), 1),
                    "atendidas_dia": round(por_dia(f), 1),
                    "acordos_dia": round(por_dia(a), 2),
                    "taxa_acordo_discagem": round(a / d, 6) if d else 0,
                }
            )
        subs[sub] = {
            "telefones_dia": round(por_dia(sub_phones[sub]), 1),
            "discagens_dia": round(por_dia(sum(sub_disc[sub].values())), 1),
            "acordos_dia": round(por_dia(sum(sub_ac[sub].values())), 2),
            "na_5a_dia": round(por_dia(d5), 1),
            "pct_na_5a": round(100 * d5 / sub_phones[sub], 1) if sub_phones[sub] else 0,
            "gap_discagens_dia": round(por_dia(sum(sub_gap[sub].values())), 1),
            "gap_por_spin_dia": {str(k): round(por_dia(sub_gap[sub][k]), 1) for k in range(2, 6)},
            "taxa_acordo_discagem": round(
                sum(sub_ac[sub].values()) / sum(sub_disc[sub].values()), 6
            )
            if sum(sub_disc[sub].values())
            else 0,
            "spins": spins_sub,
        }

    carts = [d["carteira"] for d in uteis if d.get("carteira")]
    carteira_media = {}
    if carts:
        for key in ("1 a 30", "31 a 60", "61 a 90", "31 a 90", "1 a 90"):
            carteira_media[key] = round(sum(c[key] for c in carts) / len(carts))

    disc_util = sum(d["discagens"] for d in uteis)
    agentes = [d["agentes_que_atenderam"] for d in uteis]
    out = {
        "id": "proj_5a_1a90_dez_2026",
        "periodo": f"{INI.isoformat()}/{FIM.isoformat()}",
        "dias_uteis": du,
        "dias_excluidos": [
            {"data": d["data"], "motivo": "arquivo ausente" if d.get("ausente") else "discagem abaixo de 20.000, expediente nao fechou"}
            for d in dias
            if d.get("ausente") or d.get("discagens", 0) < 5000
        ],
        "metodo": "Tentativa = mesmo telefone, mesmo dia, por horario. Atendida = Finalizada. Acordo = is_production. Faixa pela lista. Carteira = media de early.sheets no resumo do dia (lista que subiu, depois de acordo, parcelamento e Monest).",
        "pessoas_hoje": PESSOAS_HOJE,
        "cadeira_mes": CADEIRA,
        "marginal": MARGINAL,
        "caixa_por_acordo_dia_mes": CAIXA_ACORDO,
        "du_mes": DU_MES,
        "discagens_dia": round(disc_util / du, 1),
        "acordos_dia": round(sum(d["acordos"] for d in uteis) / du, 2),
        "agentes_que_atenderam_mediana": sorted(agentes)[len(agentes) // 2],
        "agentes_que_atenderam_media": round(sum(agentes) / du, 2),
        "discagens_por_agente_dia": round(disc_util / sum(agentes), 1) if sum(agentes) else None,
        "carteira_media_dias": len(carts),
        "carteira_media": carteira_media,
        "faixas": faixas,
        "listas": subs,
        "dias": dias,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nDU={du}  gravado {OUT}")


if __name__ == "__main__":
    main()
