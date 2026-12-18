"""Gera a peca de dezembro (1 a 90, 01 a 17/12) a partir da medicao.

Nao mexe em docs/QUADRO_IDEAL_1A999.html. Cadeira, caixa e o desconto de 56%
sao os da peca de setembro. A taxa do giro so entra na discagem que falta;
giro com menos de 15 acordos no periodo nao usa taxa maior que a do giro anterior.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "config" / "proj_5a_1a90_dez_2026.json"
HTML = ROOT / "docs" / "QUADRO_1A90_DEZ_2026.html"

CADEIRA = 8319.90
MARGINAL = 0.56
DU_MES = 22
CAIXA = {"1 a 30": 1492.0, "31 a 90": 1502.0}
HOJE = 10
PESSOAS_5 = 19
DECAY_DISC = 0.67
MIN_ACORDOS = 15


def br(v: float, casas: int = 0) -> str:
    return f"{v:,.{casas}f}".replace(",", "@").replace(".", ",").replace("@", ".")


def brl(v: float) -> str:
    n = int(round(v))
    return ("−R$ " if n < 0 else "R$ ") + br(abs(n))


def pct(v: float, casas: int = 1) -> str:
    return br(v, casas) + "%"


def taxa_estavel(spins: list[dict]) -> list[float]:
    """Taxa para a discagem que ainda nao existe. Amostra fina nao sobe a taxa."""
    out: list[float] = []
    previa = spins[0]["taxa"]
    for s in spins:
        taxa = s["taxa"]
        amostra = s.get("acordos", s.get("ac", 0))
        if amostra < MIN_ACORDOS and s["spin"] > 1:
            taxa = min(taxa, previa)
        out.append(taxa)
        if amostra >= MIN_ACORDOS:
            previa = taxa
    return out


def geom(a: float, b: float, passos: int) -> float:
    if a <= 0 or b <= 0 or passos <= 0:
        return 1.0
    return (b / a) ** (1 / passos)


def main() -> None:
    data = json.loads(SRC.read_text(encoding="utf-8"))
    du = data["dias_uteis"]
    ritmo = data["discagens_por_agente_dia"]
    listas = data["listas"]

    def bloco(nomes: list[str]) -> dict:
        spins = []
        for k in range(1, 9):
            disc = fin = ac = 0
            for nome in nomes:
                s = listas[nome]["spins"][k - 1] if k <= 5 else None
                if s is None:
                    # 6a a 8a so existem no agregado da faixa
                    continue
                disc += s["discagens_dia"] * du
                fin += s["atendidas_dia"] * du
                ac += s["acordos_dia"] * du
            if k <= 5:
                spins.append({"spin": k, "disc": disc, "fin": fin, "ac": ac})
        # 6a-8a vem da faixa, que bate com a soma das listas na 1a-5a
        faixa = "1 a 30" if nomes == ["1 a 30"] else "31 a 90"
        for s in data["faixas"][faixa]["spins"]:
            if 6 <= s["spin"] <= 8:
                spins.append(
                    {
                        "spin": s["spin"],
                        "disc": s["discagens"],
                        "fin": s["atendidas"],
                        "ac": s["acordos"],
                    }
                )
        for s in spins:
            s["taxa"] = s["ac"] / s["disc"] if s["disc"] else 0.0
            s["hit"] = s["fin"] / s["disc"] if s["disc"] else 0.0
        taxas = taxa_estavel([s for s in spins if s["spin"] <= 5])
        taxas_lista = {}
        for nome in nomes:
            bruto = []
            for s in listas[nome]["spins"]:
                bruto.append(
                    {
                        "spin": s["spin"],
                        "taxa": s["taxa_acordo_discagem"],
                        "ac": s["acordos_dia"] * du,
                    }
                )
            taxas_lista[nome] = taxa_estavel(bruto)
        gap = [0.0]
        for k in range(2, 6):
            gap.append(sum(listas[n]["gap_por_spin_dia"][str(k)] for n in nomes) * du)
        fones = sum(listas[n]["telefones"] if "telefones" in listas[n] else 0 for n in nomes)
        # telefones estao por dia na lista
        fones = sum(listas[n]["telefones_dia"] for n in nomes) * du
        return {
            "spins": spins,
            "taxas": taxas,
            "taxas_lista": taxas_lista,
            "nomes": nomes,
            "gap": gap,
            "fones": fones,
            "faixa": faixa,
        }

    # A 6a-8a da faixa precisa entrar. bloco() ja puxa da faixa para spin>=6,
    # mas o loop 1-5 das listas nao inclui 6-8 e depois o append duplicaria se
    # eu tambem iterasse a faixa inteira. Conferir unicidade.
    blocos = {
        "1 a 30": bloco(["1 a 30"]),
        "31 a 90": bloco(["31 a 60", "61 a 90"]),
    }
    for b in blocos.values():
        vistos = [s["spin"] for s in b["spins"]]
        if len(vistos) != len(set(vistos)):
            raise SystemExit(f"spin duplicado em {b['faixa']}: {vistos}")

    metade_hoje = HOJE * CADEIRA / 2
    metade_19 = PESSOAS_5 * CADEIRA / 2
    folhas_6 = None  # definida depois que a discagem da 6a-12a existir

    def ratear(total: float, pesos: list[float]) -> list[int]:
        if not pesos or sum(pesos) <= 0:
            return [0 for _ in pesos]
        bruto = [int(round(total * p / sum(pesos))) for p in pesos]
        bruto[-1] += int(round(total)) - sum(bruto)
        return bruto

    linhas_html: dict[str, list[str]] = {}
    dinheiro_html: dict[str, list[str]] = {}
    resumo = {}

    for fz, b in blocos.items():
        caixa_u = CAIXA[fz]
        obs = [s for s in b["spins"] if 1 <= s["spin"] <= 8]
        disc_obs = [s["disc"] / du for s in obs]
        custos_hoje = ratear(metade_hoje, disc_obs)
        corpo: list[str] = []
        din: list[str] = []

        def row(cls: str, cells: list[str]) -> str:
            tds = []
            for i, val in enumerate(cells):
                klass = "" if i == 0 else ' class="r"'
                tds.append(f"          <td{klass}>{val}</td>")
            abertura = f'        <tr class="{cls}">' if cls else "        <tr>"
            return abertura + "\n" + "\n".join(tds) + "\n        </tr>"

        def din_row(cls: str, custo: float, saldo: float, disc_dia: float, atend_dia: float) -> str:
            sinal = "neg" if saldo < 0 else "pos"
            por_d = "R$ " + br(custo / (disc_dia * DU_MES), 3) if disc_dia else "—"
            por_a = "R$ " + br(custo / (atend_dia * DU_MES), 2) if atend_dia else "—"
            abertura = f'        <tr class="{cls}">' if cls else "        <tr>"
            return (
                abertura
                + "\n"
                + f'          <td class="r">{brl(custo)}</td>\n'
                + f'          <td class="r {sinal}">{brl(saldo)}</td>\n'
                + f'          <td class="r">{por_d}</td>\n'
                + f'          <td class="r">{por_a}</td>\n'
                + "        </tr>"
            )

        ac_total_hoje = sum(s["ac"] for s in obs) / du
        corpo.append(
            '        <tr class="group">\n'
            '          <td colspan="10">10 no fone — o que a operacao ja disca</td>\n'
            "        </tr>"
        )
        din.append(
            '        <tr class="group">\n          <td colspan="4">10 no fone</td>\n        </tr>'
        )
        ac_1a5 = 0.0
        for s, custo in zip(obs, custos_hoje):
            disc_dia = s["disc"] / du
            fin_dia = s["fin"] / du
            ac_dia = s["ac"] / du
            if s["spin"] <= 5:
                ac_1a5 += ac_dia
            caixa = ac_dia * caixa_u
            pct_cart = 100 * disc_dia / (b["fones"] / du) if b["fones"] else 0
            corpo.append(
                row(
                    "",
                    [
                        f"{s['spin']}ª · hoje",
                        pct(pct_cart, 1),
                        br(disc_dia),
                        br(fin_dia),
                        pct(100 * s["hit"], 2),
                        br(ac_dia, 1),
                        pct(100 * ac_dia / fin_dia, 1) if fin_dia else "—",
                        pct(100 * ac_dia / ac_total_hoje, 1) if ac_total_hoje else "—",
                        "10",
                        brl(caixa),
                    ],
                )
            )
            din.append(din_row("", custo, caixa - custo, disc_dia, fin_dia))
        disc_hoje = sum(s["disc"] / du for s in obs)
        fin_hoje = sum(s["fin"] / du for s in obs)
        corpo.append(
            row(
                "total",
                [
                    "Total · hoje",
                    "—",
                    br(disc_hoje),
                    br(fin_hoje),
                    pct(100 * fin_hoje / disc_hoje, 2) if disc_hoje else "—",
                    br(ac_total_hoje, 1),
                    pct(100 * ac_total_hoje / fin_hoje, 1) if fin_hoje else "—",
                    "100%",
                    "10",
                    brl(ac_total_hoje * caixa_u),
                ],
            )
        )
        din.append(din_row("total", metade_hoje, ac_total_hoje * caixa_u - metade_hoje, disc_hoje, fin_hoje))

        # Cenario das 5 ligacoes
        proj = []
        for i, s in enumerate(obs):
            if s["spin"] > 5:
                continue
            g = 0.0 if s["spin"] == 1 else b["gap"][s["spin"] - 1] / du
            disc_dia = s["disc"] / du + g
            fin_dia = s["fin"] / du + g * s["hit"]
            extra_ac_dia = 0.0
            if s["spin"] > 1:
                for nome in b["nomes"]:
                    g_nome = listas[nome]["gap_por_spin_dia"][str(s["spin"])]
                    extra_ac_dia += g_nome * b["taxas_lista"][nome][s["spin"] - 1] * MARGINAL
            ac_dia = s["ac"] / du + extra_ac_dia
            proj.append({"spin": s["spin"], "disc": disc_dia, "fin": fin_dia, "ac": ac_dia, "gap": g})
        custos_19 = ratear(metade_19, [p["disc"] for p in proj])
        ac_proj = sum(p["ac"] for p in proj)
        corpo.append(
            '        <tr class="group">\n'
            '          <td colspan="10">19 – 9 novas, para 5 ligações em quem já é discado</td>\n'
            "        </tr>"
        )
        din.append(
            '        <tr class="group">\n          <td colspan="4">19 – 9 novas</td>\n        </tr>'
        )
        for p, custo in zip(proj, custos_19):
            caixa = p["ac"] * caixa_u
            pct_cart = 100 * p["disc"] / (b["fones"] / du)
            corpo.append(
                row(
                    "proj",
                    [
                        f"{p['spin']}ª · 5 ligações",
                        pct(pct_cart, 1),
                        br(p["disc"]),
                        br(p["fin"]),
                        pct(100 * p["fin"] / p["disc"], 2) if p["disc"] else "—",
                        br(p["ac"], 1),
                        pct(100 * p["ac"] / p["fin"], 1) if p["fin"] else "—",
                        pct(100 * p["ac"] / ac_proj, 1) if ac_proj else "—",
                        "19 – 9 novas",
                        brl(caixa),
                    ],
                )
            )
            din.append(din_row("proj", custo, caixa - custo, p["disc"], p["fin"]))
        corpo.append(
            row(
                "total",
                [
                    "Total · 5 ligações",
                    "—",
                    br(sum(p["disc"] for p in proj)),
                    br(sum(p["fin"] for p in proj)),
                    pct(100 * sum(p["fin"] for p in proj) / sum(p["disc"] for p in proj), 2),
                    br(ac_proj, 1),
                    pct(100 * ac_proj / sum(p["fin"] for p in proj), 1),
                    "100%",
                    "19 – 9 novas",
                    brl(ac_proj * caixa_u),
                ],
            )
        )
        din.append(
            din_row(
                "total",
                metade_19,
                ac_proj * caixa_u - metade_19,
                sum(p["disc"] for p in proj),
                sum(p["fin"] for p in proj),
            )
        )

        # 6a a 12a: discagem x0,67 a partir da 5a completa; taxa cai no passo
        # medido da 1a ate a 5a; volume novo entra a 56%.
        taxa5 = b["taxas"][4]
        taxa1 = b["taxas"][0]
        passo = geom(taxa1, taxa5, 4)
        hit5 = next(s["hit"] for s in obs if s["spin"] == 5)
        disc = b["fones"] / du
        taxa = taxa5
        extra6 = []
        for k in range(6, 13):
            disc *= DECAY_DISC
            taxa *= passo
            extra6.append(
                {
                    "spin": k,
                    "disc": disc,
                    "fin": disc * hit5,
                    "ac": disc * taxa * MARGINAL,
                }
            )
        resumo[fz] = {
            "fones_dia": round(b["fones"] / du, 1),
            "acordos_hoje_dia": round(ac_total_hoje, 2),
            "acordos_1a5_dia": round(ac_1a5, 2),
            "acordos_5_dia": round(ac_proj, 2),
            "extra_acordos_dia": round(ac_proj - ac_1a5, 2),
            "caixa_hoje": round(ac_total_hoje * caixa_u),
            "caixa_1a5": round(ac_1a5 * caixa_u),
            "caixa_5": round(ac_proj * caixa_u),
            "custo_hoje": round(metade_hoje),
            "custo_5": round(metade_19),
            "passo_taxa": round(passo, 3),
            "extra_6a12_disc_dia": round(sum(x["disc"] for x in extra6)),
            "extra_6a12_ac_dia": round(sum(x["ac"] for x in extra6), 2),
            "extra_6a12_caixa": round(sum(x["ac"] for x in extra6) * caixa_u),
            "spins_hoje": [
                {
                    "spin": s["spin"],
                    "disc_dia": round(s["disc"] / du, 1),
                    "ac_dia": round(s["ac"] / du, 2),
                    "taxa": round(s["taxa"], 6),
                    "taxa_extra": round(b["taxas"][s["spin"] - 1], 6) if s["spin"] <= 5 else None,
                }
                for s in obs
            ],
        }
        linhas_html[fz] = (corpo, extra6)
        dinheiro_html[fz] = din

    disc6 = sum(resumo[fz]["extra_6a12_disc_dia"] for fz in blocos)
    pessoas_6 = int(round(disc6 / ritmo))
    metade_6 = pessoas_6 * CADEIRA / 2
    for fz in blocos:
        corpo, extra6 = linhas_html[fz]
        din = dinheiro_html[fz]
        caixa_u = CAIXA[fz]
        custos = ratear(metade_6, [x["disc"] for x in extra6])
        ac6 = sum(x["ac"] for x in extra6)
        corpo.append(
            "        <tr class=\"group\">\n"
            f"          <td colspan=\"10\">6ª à 12ª — mais {pessoas_6} pessoas além das 19. Não é o pedido.</td>\n"
            "        </tr>"
        )
        din.append(
            '        <tr class="group">\n'
            f"          <td colspan=\"4\">6ª à 12ª — {pessoas_6} cadeiras a mais</td>\n"
            "        </tr>"
        )
        for x, custo in zip(extra6, custos):
            caixa = x["ac"] * caixa_u
            corpo.append(
                row(
                    "proj",
                    [
                        f"{x['spin']}ª",
                        "—",
                        br(x["disc"]),
                        br(x["fin"]),
                        pct(100 * x["fin"] / x["disc"], 2) if x["disc"] else "—",
                        br(x["ac"], 1),
                        pct(100 * x["ac"] / x["fin"], 1) if x["fin"] else "—",
                        pct(100 * x["ac"] / ac6, 1) if ac6 else "—",
                        f"{PESSOAS_5 + pessoas_6} – {pessoas_6} além das 19",
                        brl(caixa),
                    ],
                )
            )
            din.append(din_row("proj", custo, caixa - custo, x["disc"], x["fin"]))
        corpo.append(
            row(
                "total",
                [
                    "Total 6ª a 12ª",
                    "—",
                    br(sum(x["disc"] for x in extra6)),
                    br(sum(x["fin"] for x in extra6)),
                    pct(
                        100 * sum(x["fin"] for x in extra6) / sum(x["disc"] for x in extra6),
                        2,
                    ),
                    br(ac6, 1),
                    pct(100 * ac6 / sum(x["fin"] for x in extra6), 1) if sum(x["fin"] for x in extra6) else "—",
                    "100%",
                    f"{PESSOAS_5 + pessoas_6} – {pessoas_6} além das 19",
                    brl(ac6 * caixa_u),
                ],
            )
        )
        din.append(
            din_row(
                "total",
                metade_6,
                ac6 * caixa_u - metade_6,
                sum(x["disc"] for x in extra6),
                sum(x["fin"] for x in extra6),
            )
        )
        linhas_html[fz] = "\n".join(corpo)
        dinheiro_html[fz] = "\n".join(din)
        resumo[fz]["custo_6a12"] = round(metade_6)
        resumo[fz]["pessoas_alem_das_19"] = pessoas_6

    # listas — onde falta a 5a
    onde = []
    for nome in ("1 a 30", "31 a 60", "61 a 90"):
        item = listas[nome]
        spins = []
        for k, s in enumerate(item["spins"], start=1):
            spins.append(
                {
                    "spin": k,
                    "disc": s["discagens_dia"] * du,
                    "ac": s["acordos_dia"] * du,
                    "taxa": s["taxa_acordo_discagem"],
                    "acordos": s["acordos_dia"] * du,
                }
            )
        taxas = taxa_estavel(spins)
        extra = 0.0
        for k in range(2, 6):
            g = item["gap_por_spin_dia"][str(k)]
            extra += g * taxas[k - 1] * MARGINAL
        onde.append(
            {
                "lista": nome,
                "fones": item["telefones_dia"],
                "pct_5": item["pct_na_5a"],
                "gap": item["gap_discagens_dia"],
                "extra": extra,
                "ac_hoje": item["acordos_dia"],
            }
        )

    ac_hoje = sum(resumo[fz]["acordos_hoje_dia"] for fz in blocos)
    ac_5 = sum(resumo[fz]["acordos_5_dia"] for fz in blocos)
    ac_1a5 = sum(resumo[fz]["acordos_1a5_dia"] for fz in blocos)
    extra_ac = ac_5 - ac_1a5
    ac_cheio = ac_hoje + extra_ac
    caixa_hoje = sum(resumo[fz]["caixa_hoje"] for fz in blocos)
    caixa_5 = sum(resumo[fz]["caixa_5"] for fz in blocos)
    # caixa do cenario 5 troca a producao 1a-5 pela projetada e mantem a 6a-8a observada
    caixa_6obs = caixa_hoje - sum(resumo[fz]["acordos_1a5_dia"] * CAIXA[fz] for fz in blocos)
    caixa_cenario = caixa_5 + caixa_6obs
    custo_hoje = HOJE * CADEIRA
    custo_5 = PESSOAS_5 * CADEIRA
    sobra_hoje = caixa_hoje - custo_hoje
    sobra_5 = caixa_cenario - custo_5
    caixa_6 = sum(resumo[fz]["extra_6a12_caixa"] for fz in blocos)
    custo_6 = pessoas_6 * CADEIRA
    dias_ac = sorted(d["acordos"] for d in data["dias"] if d.get("discagens", 0) >= 20000)
    mediana = dias_ac[len(dias_ac) // 2]

    cenario = {
        "pessoas_hoje": HOJE,
        "pessoas_5": PESSOAS_5,
        "pessoas_conta": round((blocos["1 a 30"]["fones"] + blocos["31 a 90"]["fones"]) / du * 5 / ritmo, 2),
        "ritmo_discagens_pessoa": ritmo,
        "acordos_hoje_dia": round(ac_hoje, 1),
        "acordos_1a5_dia": round(ac_1a5, 1),
        "acordos_5_dia": round(ac_5, 1),
        "extra_acordos_dia": round(extra_ac, 1),
        "mediana_acordos_dia": mediana,
        "caixa_hoje": round(caixa_hoje),
        "caixa_cenario_5": round(caixa_cenario),
        "custo_hoje": round(custo_hoje),
        "custo_5": round(custo_5),
        "delta_custo": round(custo_5 - custo_hoje),
        "sobra_hoje": round(sobra_hoje),
        "sobra_5": round(sobra_5),
        "delta_sobra": round(sobra_5 - sobra_hoje),
        "pessoas_6a12": pessoas_6,
        "caixa_6a12": round(caixa_6),
        "custo_6a12": round(custo_6),
        "delta_sobra_6a12": round(caixa_6 - custo_6),
        "faixas": resumo,
        "listas": [
            {
                "lista": o["lista"],
                "telefones_dia": round(o["fones"], 1),
                "pct_na_5a": o["pct_5"],
                "gap_discagens_dia": round(o["gap"], 1),
                "extra_acordos_dia": round(o["extra"], 2),
            }
            for o in onde
        ],
    }
    data["cenario"] = cenario
    SRC.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def onde_rows() -> str:
        linhas = []
        for o in onde:
            linhas.append(
                "<tr>"
                f"<td>{o['lista']}</td>"
                f"<td class=\"r\">{br(o['fones'])}</td>"
                f"<td class=\"r\">{pct(o['pct_5'], 1)}</td>"
                f"<td class=\"r\">{br(o['gap'])}</td>"
                f"<td class=\"r\">+{br(o['extra'], 1)}</td>"
                "</tr>"
            )
        linhas.append(
            "<tr class=\"total\">"
            "<td>Total</td>"
            f"<td class=\"r\">{br(sum(o['fones'] for o in onde))}</td>"
            f"<td class=\"r\">{pct(100 * sum(listas[n]['na_5a_dia'] for n in listas) / sum(o['fones'] for o in onde), 1)}</td>"
            f"<td class=\"r\">{br(sum(o['gap'] for o in onde))}</td>"
            f"<td class=\"r\">+{br(sum(o['extra'] for o in onde), 1)}</td>"
            "</tr>"
        )
        return "\n".join(linhas)

    fones_dia = (blocos["1 a 30"]["fones"] + blocos["31 a 90"]["fones"]) / du
    spin_medio = data["discagens_dia"] / fones_dia
    cart = data["carteira_media"]
    ia_casos = 10000
    share_ia = ia_casos / fones_dia
    fones_com_ia = fones_dia - ia_casos
    pessoas_ia_exato = fones_com_ia * 5 / ritmo
    pessoas_ia = int(round(pessoas_ia_exato))
    cadeiras_ia = ia_casos * 5 / ritmo
    custo_ia = pessoas_ia * CADEIRA
    ac_sai = ac_cheio * share_ia
    caixa_sai = caixa_cenario * share_ia
    fatias_ia = []
    for o in onde:
        n = ia_casos * o["fones"] / fones_dia
        ac_lista = (listas[o["lista"]]["acordos_dia"] + o["extra"]) * n / o["fones"]
        caixa_u = CAIXA["1 a 30"] if o["lista"] == "1 a 30" else CAIXA["31 a 90"]
        fatias_ia.append((o["lista"], n, ac_lista, ac_lista * caixa_u))
    ac_sai = sum(x[2] for x in fatias_ia)
    caixa_sai = sum(x[3] for x in fatias_ia)
    sobra_ia = caixa_cenario - caixa_sai - custo_ia
    o3160 = next(o for o in onde if o["lista"] == "31 a 60")
    frac_3160 = ia_casos / o3160["fones"]
    ac_3160 = (listas["31 a 60"]["acordos_dia"] + o3160["extra"]) * frac_3160
    caixa_3160 = ac_3160 * CAIXA["31 a 90"]
    sobra_3160 = caixa_cenario - caixa_3160 - custo_ia

    def linhas_ia() -> str:
        linhas = []
        for nome, n, ac, caixa in fatias_ia:
            linhas.append(
                "<tr>"
                f"<td>{nome}</td>"
                f"<td class=\"r\">{br(n)}</td>"
                f"<td class=\"r\">{br(ac, 1)}</td>"
                f"<td class=\"r\">{brl(caixa)}</td>"
                "</tr>"
            )
        linhas.append(
            "<tr class=\"total\">"
            "<td>Total</td>"
            f"<td class=\"r\">{br(ia_casos)}</td>"
            f"<td class=\"r\">{br(sum(x[2] for x in fatias_ia), 1)}</td>"
            f"<td class=\"r\">{brl(sum(x[3] for x in fatias_ia))}</td>"
            "</tr>"
        )
        return "\n".join(linhas)
    picos = [
        d for d in data["dias"]
        if d.get("acordos", 0) >= 490 and d.get("discagens", 0) >= 20000
    ]
    pico_txt = ""
    if picos:
        quando = " e ".join(f"{int(d['data'][8:10])}/12 ({d['acordos']})" for d in picos)
        pico_txt = f" {quando} passaram de 490 acordos e puxam a média."
    fora = data.get("dias_excluidos") or []
    fora_txt = (
        "Nenhum dia útil ficou de fora."
        if not fora
        else "Fora: " + ", ".join(d["data"] for d in fora) + "."
    )

    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Quadro 1 a 90 — dezembro | Velotax</title>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Sora:wght@600;700;800&display=swap" rel="stylesheet" />
  <style>
    :root {{ --blue: #1634FF; --navy: #000033; --muted: #3D4F7C; --border: #D8E2F0; }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ font-family: Inter, "Segoe UI", Arial, sans-serif; background: #E8EEF8; color: var(--navy); line-height: 1.55; print-color-adjust: exact; -webkit-print-color-adjust: exact; }}
    .page {{ max-width: 1280px; margin: 16px auto; background: #fff; border-radius: 12px; overflow: hidden; box-shadow: 0 8px 32px rgba(0,0,51,.1); }}
    .header {{ background: var(--navy); color: #fff; padding: 20px 24px 18px; }}
    .kicker {{ font-size: 11px; letter-spacing: .08em; text-transform: uppercase; opacity: .75; }}
    .header h1 {{ font-family: Sora, Inter, sans-serif; font-size: 22px; font-weight: 800; margin-top: 6px; line-height: 1.25; }}
    .header p {{ font-size: 14px; opacity: .9; margin-top: 6px; }}
    .content {{ padding: 20px 18px 32px; }}
    h2 {{ font-family: Sora, Inter, sans-serif; font-size: 13px; color: var(--blue); letter-spacing: .04em; text-transform: uppercase; margin: 22px 0 8px; }}
    h2:first-child {{ margin-top: 0; }}
    h3 {{ font-size: 15px; font-weight: 700; margin: 14px 0 6px; }}
    p, li {{ font-size: 14px; margin-bottom: 8px; }}
    .lead {{ background: #EEF3FF; border-left: 4px solid var(--blue); padding: 14px 16px; font-size: 14px; line-height: 1.55; margin-bottom: 14px; }}
    .box {{ background: #F3F7FC; padding: 12px 14px; margin: 8px 0 12px; border-radius: 8px; }}
    .box p:last-child {{ margin-bottom: 0; }}
    table {{ width: 100%; border-collapse: collapse; margin: 8px 0 12px; font-size: 13px; }}
    th, td {{ border: 1px solid var(--border); padding: 6px 8px; text-align: left; vertical-align: middle; }}
    th {{ background: var(--navy); color: #fff; font-weight: 600; border-color: #1a1a4d; }}
    .r {{ text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }}
    .table-wrap {{ width: 100%; overflow-x: auto; margin: 8px 0 12px; }}
    .pair {{ display: flex; flex-wrap: nowrap; align-items: stretch; gap: 0; overflow-x: auto; margin: 8px 0 12px; }}
    .pair .table-wrap {{ margin: 0; overflow: visible; width: auto; }}
    .pair .table-wrap:first-child {{ flex: 1 1 auto; min-width: 820px; }}
    .pair .extra-fin {{ flex: 0 0 408px; }}
    .pair .table-wrap table {{ min-width: 820px; width: 100%; }}
    .pair .extra-fin table {{ min-width: 0; width: 100%; margin-left: -1px; }}
    .pair caption {{ height: 2.6em; overflow: hidden; line-height: 1.3; }}
    .pair .extra-fin caption {{ visibility: hidden; }}
    caption {{ caption-side: top; text-align: left; font-weight: 700; font-size: 13px; padding: 0 0 6px; }}
    table.compact {{ font-size: 12px; }}
    table.compact th, table.compact td {{ padding: 5px 4px; }}
    table.compact th {{ font-size: 10px; line-height: 1.25; }}
    table.compact td:first-child {{ white-space: nowrap; }}
    .neg {{ color: #8B3A4A; }}
    .pos {{ color: #2E8B4A; }}
    table.compact tr.proj td {{ background: #F4F7FB; }}
    table.compact tr.group td {{ background: #D9E2F5; font-weight: 700; font-size: 12px; color: var(--navy); }}
    table.compact tr.total td {{ background: #EEF2FF; font-weight: 600; }}
    table.compact td.pos, table.compact tr.total td.pos {{ color: #2E8B4A; }}
    .num {{ font-family: Sora, Inter, sans-serif; font-size: 26px; font-weight: 800; }}
    .nums {{ display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; margin: 8px 0 12px; }}
    .nums div {{ border: 1px solid var(--border); padding: 10px; text-align: center; }}
    .nums span {{ display: block; font-size: 11px; color: var(--muted); margin-top: 3px; }}
    .nums .fin {{ font-family: Sora, sans-serif; font-size: 13px; font-weight: 700; color: var(--navy); margin-top: 6px; }}
    .note {{ font-size: 12px; color: var(--muted); margin: 0 0 10px; line-height: 1.5; }}
    .foot {{ font-size: 11px; color: var(--muted); margin-top: 18px; padding-top: 12px; border-top: 1px solid var(--border); }}
    @page {{ margin: 12mm; }}
    @media print {{
      body {{ background: #fff; }}
      .page {{ box-shadow: none; margin: 0; border-radius: 0; max-width: none; }}
    }}
  </style>
</head>
<body>
  <article class="page">
    <header class="header">
      <div class="kicker">Uso interno · Diretoria · 18 de dezembro de 2026</div>
      <h1>Quadro de pessoal — atraso 1 a 90, dezembro</h1>
      <p>Velotax · Dois agentes de IA ficam com 10.000 casos. A vaga humana é o que sobra depois dessa conta.</p>
    </header>
    <div class="content">
      <div class="lead">
        A IA não entra como 2 pessoas. Entram <strong>10.000 casos</strong>. Na 5ª ligação cada caso são 5 discagens:
        <strong>10.000 × 5 = 50.000</strong> discagens/dia.
        Dividido pelo ritmo de dezembro, <strong>50.000 ÷ {br(ritmo, 0)} = {br(cadeiras_ia, 2)} pessoas</strong>.
        A IA tira essas pessoas do fone. O que fica é {br(fones_com_ia, 0)} × 5 ÷ {br(ritmo, 0)} = <strong>{br(pessoas_ia_exato, 2)} → {pessoas_ia}</strong>.
        Hoje são 10, então a vaga é <strong>{pessoas_ia} − 10 = {pessoas_ia - HOJE}</strong>.
        Sem tirar os 10 mil, a mesma conta daria {br(cenario['pessoas_conta'], 2)} → {PESSOAS_5}, e seriam {PESSOAS_5 - HOJE} vagas.
        O +{pessoas_6} que aparece na 6ª à 12ª não é vaga: é a carteira inteira, antes da IA, e o pedido para na 5ª.
      </div>

      <div class="nums">
        <div>
          <div class="num">{br(cadeiras_ia, 2)}</div>
          <span>Pessoas que os 10 mil casos tiram</span>
          <span class="fin">10.000 × 5 ÷ {br(ritmo, 0)}</span>
        </div>
        <div>
          <div class="num">{pessoas_ia}</div>
          <span>Pessoas humanas na 5ª ligação</span>
          <span class="fin">{brl(custo_ia)}/mês</span>
        </div>
        <div>
          <div class="num">+{pessoas_ia - HOJE}</div>
          <span>Vagas, além das 10 de hoje</span>
          <span class="fin">{brl(custo_ia - custo_hoje)}/mês</span>
        </div>
      </div>
      <p class="note">Custo da cadeira = R$ 8.000 + licença 3C R$ 319,90/mês, ilimitada. A mesma cadeira da peça de setembro. Mês de caixa = 22 dias úteis.</p>

      <h2>1. O que mudou desde setembro</h2>
      <p>
        A peça de 3 de setembro pedia <strong>11 → 15</strong> para a 5ª ligação, com sobra de R$ 30 mil/mês.
        De 3 a 20/08 a 5ª já alcançava 53% do 1 a 30. Nesta janela ela alcança <strong>{pct(listas['1 a 30']['pct_na_5a'], 1)}</strong>.
        No 31 a 60, <strong>{pct(listas['31 a 60']['pct_na_5a'], 1)}</strong>. A base que sobe no discador também cresceu: média de
        <strong>{br(cart['1 a 90'])}</strong> contratos no 1 a 90, contra 27.695 em 18/08.
      </p>
      <table>
        <tr>
          <th></th>
          <th class="r">No fone</th>
          <th>Cobertura</th>
          <th class="r">Acordos / dia</th>
          <th class="r">Custo / mês</th>
          <th class="r">Caixa / mês</th>
          <th class="r">Caixa − custo</th>
        </tr>
        <tr>
          <td>Hoje</td>
          <td class="r">10</td>
          <td>1 a 90 · {br(spin_medio, 1)} ligações em quem já disca</td>
          <td class="r">{br(ac_hoje, 1)}</td>
          <td class="r">{brl(custo_hoje)}</td>
          <td class="r">{brl(caixa_hoje)}</td>
          <td class="r pos">{brl(sobra_hoje)}</td>
        </tr>
        <tr>
          <td>5 ligações</td>
          <td class="r">19 – 9 novas</td>
          <td>Quem já é discado toma 5</td>
          <td class="r">{br(ac_cheio, 1)}</td>
          <td class="r">{brl(custo_5)}</td>
          <td class="r">{brl(caixa_cenario)}</td>
          <td class="r pos">{brl(sobra_5)}</td>
        </tr>
        <tr class="total">
          <td>Incremento</td>
          <td class="r">+9</td>
          <td>2ª à 5ª de quem já é discado</td>
          <td class="r">+{br(extra_ac, 1)}</td>
          <td class="r">{brl(custo_5 - custo_hoje)}</td>
          <td class="r">{brl(caixa_cenario - caixa_hoje)}</td>
          <td class="r pos">{brl(sobra_5 - sobra_hoje)}</td>
        </tr>
      </table>
      <p class="note">
        Caixa = acordos × % que paga × ticket × 22 dias úteis, os números de agosto que a peça de setembro fechou:
        1 a 30 paga 30,3% com ticket R$ 224 (R$ 1.492 por acordo/dia);
        31 a 90 paga 19% com ticket R$ 359 (R$ 1.502 por acordo/dia).
        A média dos {du} dias é {br(ac_hoje, 1)} acordos; a mediana é {mediana}.{pico_txt}
        Janela: 1/12 a 17/12, {du} dias úteis. {fora_txt}
      </p>

      <h2>2. Onde a 5ª não chega</h2>
      <p>
        A 1ª ligação já cobre a lista que sobe. O discador toca <strong>{br(fones_dia, 0)} telefones/dia</strong>
        numa carteira média de <strong>{br(cart['1 a 90'])}</strong>.
        O spin médio em quem é discado é <strong>{br(spin_medio, 1)}</strong>.
        Falta reciclar. A discagem que não existe entra a <strong>56%</strong> da taxa daquele giro — a mesma regra de setembro.
        Giro com menos de 15 acordos no período não usa taxa acima da do giro anterior. Giro que fechou zero acordo continua zero.
      </p>
      <table>
        <tr>
          <th>Lista</th>
          <th class="r">Telefones / dia</th>
          <th class="r">Já na 5ª</th>
          <th class="r">Discagens que faltam / dia</th>
          <th class="r">Acordos a mais / dia</th>
        </tr>
        {onde_rows()}
      </table>
      <p class="note">1 a 30 inclui a lista reciclada. 31 a 90 é 31 a 60 + 61 a 90. Acima de 90 e IR ficam de fora. Acordo a mais = discagem que falta × taxa daquele giro × 56%.</p>

      <h2>3. Cada ligação, com custo</h2>
      <div class="box">
        <p><strong>Como ler.</strong> O time é um só. O custo parte ao meio: cada tabela leva metade da folha, e dentro dela o giro que mais disca leva mais custo. A soma das duas tabelas é a folha. Branco = 10 hoje. Cinza = 19 para completar a 5ª. A 6ª à 12ª é o que aconteceria se a discagem caísse 33% a cada giro depois da 5ª completa, com a taxa caindo no mesmo passo que ela caiu da 1ª até a 5ª.</p>
        <div class="nums">
          <div>
            <div class="num">10</div>
            <span>Hoje · {br(spin_medio, 1)} ligações em quem já disca</span>
            <span class="fin">Caixa {brl(caixa_hoje)}</span>
            <span class="fin">− folha {brl(custo_hoje)}</span>
            <span class="fin">= sobra {brl(sobra_hoje)}</span>
          </div>
          <div>
            <div class="num">19</div>
            <span>5 ligações em quem já é discado</span>
            <span class="fin">Caixa {brl(caixa_cenario)}</span>
            <span class="fin">− folha {brl(custo_5)}</span>
            <span class="fin">= sobra {brl(sobra_5)}</span>
          </div>
          <div>
            <div class="num">+{pessoas_6}</div>
            <span>Não é vaga. 6ª à 12ª, carteira inteira, fora do pedido</span>
            <span class="fin">Caixa {brl(caixa_6)}</span>
            <span class="fin">− folha {brl(custo_6)}</span>
            <span class="fin">= {brl(caixa_6 - custo_6)}</span>
          </div>
        </div>
        <p>10 → 19: +{brl(custo_5 - custo_hoje)} de folha e <strong>{brl(sobra_5 - sobra_hoje)}</strong> de sobra. A 6ª à 12ª, com mais {pessoas_6} pessoas, fica em <strong>{brl(caixa_6 - custo_6)}</strong>. O pedido para na 5ª.</p>
      </div>
      <p class="note">
        Custo por discada e por atendida = custo do giro ÷ (volume do giro × 22). No bloco de hoje a metade da folha de 10 é {brl(metade_hoje)} em cada faixa. No bloco das 5 ligações, a metade da folha de 19 é {brl(metade_19)}. Na 6ª à 12ª o custo é só das {pessoas_6} cadeiras a mais ({brl(metade_6)} por faixa), não as 19 que já estão no bloco de cima.
      </p>

      <div class="pair">
        <div class="table-wrap">
          <table class="compact">
            <caption>Atraso 1 a 30 — 10 hoje · 19 para 5 ligações · 6ª à 12ª fora do pedido</caption>
            <tr>
              <th>Spin</th>
              <th class="r">% dos<br />telefones</th>
              <th class="r">Discagens<br />/ dia</th>
              <th class="r">Atendidas<br />/ dia</th>
              <th class="r">% que<br />atendeu</th>
              <th class="r">Acordos<br />/ dia</th>
              <th class="r">% que<br />fechou</th>
              <th class="r">% dos<br />acordos</th>
              <th class="r">No<br />fone</th>
              <th class="r">Caixa<br />/ mês</th>
            </tr>
            {linhas_html["1 a 30"]}
          </table>
        </div>
        <div class="table-wrap extra-fin">
          <table class="compact extra">
            <caption>&nbsp;</caption>
            <tr>
              <th class="r">Custo<br />/ mês</th>
              <th class="r">Caixa −<br />custo</th>
              <th class="r">Custo por<br />discada</th>
              <th class="r">Custo por<br />atendida</th>
            </tr>
            {dinheiro_html["1 a 30"]}
          </table>
        </div>
      </div>

      <div class="pair">
        <div class="table-wrap">
          <table class="compact">
            <caption>Atraso 31 a 90 — 10 hoje · 19 para 5 ligações · 6ª à 12ª fora do pedido</caption>
            <tr>
              <th>Spin</th>
              <th class="r">% dos<br />telefones</th>
              <th class="r">Discagens<br />/ dia</th>
              <th class="r">Atendidas<br />/ dia</th>
              <th class="r">% que<br />atendeu</th>
              <th class="r">Acordos<br />/ dia</th>
              <th class="r">% que<br />fechou</th>
              <th class="r">% dos<br />acordos</th>
              <th class="r">No<br />fone</th>
              <th class="r">Caixa<br />/ mês</th>
            </tr>
            {linhas_html["31 a 90"]}
          </table>
        </div>
        <div class="table-wrap extra-fin">
          <table class="compact extra">
            <caption>&nbsp;</caption>
            <tr>
              <th class="r">Custo<br />/ mês</th>
              <th class="r">Caixa −<br />custo</th>
              <th class="r">Custo por<br />discada</th>
              <th class="r">Custo por<br />atendida</th>
            </tr>
            {dinheiro_html["31 a 90"]}
          </table>
        </div>
      </div>

      <h2>4. Segunda etapa — dois agentes de IA</h2>
      <p>
        Cada agente fica com 5.000 casos. Dois agentes são 10.000 casos, um telefone cada.
        A vaga não é 9 menos 2. Também não é o +{pessoas_6} da 6ª à 12ª.
        É o que os 10 mil casos valem em gente, no mesmo ritmo da 5ª ligação.
      </p>
      <table>
        <tr>
          <th>Conta</th>
          <th>Como chega</th>
          <th class="r">Pessoas</th>
        </tr>
        <tr>
          <td>5 ligações, carteira inteira</td>
          <td>{br(fones_dia, 0)} × 5 ÷ {br(ritmo, 0)}</td>
          <td class="r">{br(cenario['pessoas_conta'], 2)} → {PESSOAS_5}</td>
        </tr>
        <tr>
          <td>Os 10 mil casos da IA</td>
          <td>10.000 × 5 ÷ {br(ritmo, 0)}</td>
          <td class="r">{br(cadeiras_ia, 2)}</td>
        </tr>
        <tr>
          <td>O que fica na mão</td>
          <td>{br(fones_com_ia, 0)} × 5 ÷ {br(ritmo, 0)}</td>
          <td class="r">{br(pessoas_ia_exato, 2)} → {pessoas_ia}</td>
        </tr>
        <tr>
          <td>Já estão no fone</td>
          <td></td>
          <td class="r">10</td>
        </tr>
        <tr class="total">
          <td>Total — vagas</td>
          <td>{pessoas_ia} − 10</td>
          <td class="r">+{pessoas_ia - HOJE}</td>
        </tr>
      </table>
      <p>
        Conferência: {br(cenario['pessoas_conta'], 2)} − {br(cadeiras_ia, 2)} = {br(pessoas_ia_exato, 2)}. A mesma {pessoas_ia}.
        A folha humana cai de {brl(custo_5)} para <strong>{brl(custo_ia)}</strong>.
      </p>
      <table>
        <tr>
          <th>Plano</th>
          <th class="r">Casos no fone</th>
          <th class="r">Pessoas</th>
          <th class="r">Além das 10</th>
          <th class="r">Folha humana / mês</th>
        </tr>
        <tr>
          <td>5 ligações, só gente</td>
          <td class="r">{br(fones_dia, 0)}</td>
          <td class="r">{PESSOAS_5}</td>
          <td class="r">+{PESSOAS_5 - HOJE}</td>
          <td class="r">{brl(custo_5)}</td>
        </tr>
        <tr>
          <td>5 ligações, com as 2 IAs</td>
          <td class="r">{br(fones_com_ia, 0)}</td>
          <td class="r">{pessoas_ia}</td>
          <td class="r">+{pessoas_ia - HOJE}</td>
          <td class="r">{brl(custo_ia)}</td>
        </tr>
        <tr class="total">
          <td>Total</td>
          <td class="r">{br(fones_com_ia, 0)}</td>
          <td class="r">{pessoas_ia}</td>
          <td class="r">+{pessoas_ia - HOJE}</td>
          <td class="r">{brl(custo_ia)}</td>
        </tr>
      </table>
      <p>
        No mesmo mix do 1 a 90, esses 10 mil fariam <strong>{br(ac_sai, 1)} acordos/dia</strong> se ficassem na mão e tomassem as 5 ligações.
        São <strong>{brl(caixa_sai)} por mês</strong> de caixa que saem da operação humana. A sobra humana vai de {brl(sobra_5)} para {brl(sobra_ia)}.
      </p>
      <table>
        <tr>
          <th>Lista que sai para a IA</th>
          <th class="r">Casos</th>
          <th class="r">Acordos / dia na 5ª</th>
          <th class="r">Caixa / mês</th>
        </tr>
        {linhas_ia()}
      </table>
      <p class="note">
        O mix é o dos telefones que a operação já disca. A 5ª ligação da IA não está medida: a coluna é o que a mão faria nesses casos.
        Se os 10 mil saírem do 31 a 60 (a lista tem {br(o3160['fones'], 0)} e {pct(o3160['pct_5'], 1)} chega na 5ª), a gente no fone continua {pessoas_ia}, e o caixa que sai da mão é {brl(caixa_3160)} por mês. A sobra humana fica em {brl(sobra_3160)}.
        O preço dos 2 agentes não entrou. A cadeira humana continua R$ 8.319,90.
      </p>

      <h2>5. O que a conta não faz</h2>
      <p>
        Não pede gente para a 6ª ligação. Esse bloco usa a taxa da 5ª, reduzida no mesmo passo em que a taxa caiu da 1ª até a 5ª, e ainda aplica os 56%. Mesmo assim a sobra das {pessoas_6} cadeiras a mais é {brl(caixa_6 - custo_6)}. O 31 a 90 não cobre a metade dele.
      </p>
      <p>
        Não compara com o acima de 90. Marina e Douglas seguem nessa célula; esta peça é só o 1 a 90.
        A carteira é a lista que subiu no discador, já sem acordo, parcelamento e, a partir de 4/12, sem a base da Monest.
      </p>
      <p class="foot">
        Fonte: ligações do 3C, 1/12 a 17/12/2026, {du} dias. Tentativa = mesmo telefone, mesmo dia, pelo horário. Atendida = ligação finalizada. Acordo = acordo formalizado no discador.
        Ritmo: {br(ritmo, 0)} discagens por pessoa que atendeu. No período a média de quem atendeu foi {br(data['agentes_que_atenderam_media'], 1)}; a folha desta peça é a de hoje, 10.
        A peça de setembro permanece em docs/QUADRO_IDEAL_1A999.html. O corte de novembro e dezembro permanece em docs/QUADRO_1A90_NOV_DEZ_2026.html. Números: config/proj_5a_1a90_dez_2026.json.
      </p>
    </div>
  </article>
</body>
</html>
"""
    HTML.write_text(html, encoding="utf-8")
    print(json.dumps({k: cenario[k] for k in cenario if k not in ("faixas", "listas")}, ensure_ascii=False, indent=2))
    print("listas", json.dumps(cenario["listas"], ensure_ascii=False))
    print("faixas extra", {fz: resumo[fz]["extra_acordos_dia"] for fz in resumo})
    print("6a12", {fz: (resumo[fz]["extra_6a12_ac_dia"], resumo[fz]["extra_6a12_caixa"], resumo[fz]["passo_taxa"]) for fz in resumo})
    print("html", HTML)


if __name__ == "__main__":
    main()
