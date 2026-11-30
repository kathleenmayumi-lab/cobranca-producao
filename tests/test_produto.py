"""Reconhecimento de produto: empréstimo, IR e Over 90."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.parcelamentos import (  # noqa: E402
    PRODUTO_EMPRESTIMO,
    PRODUTO_IR,
    PRODUTO_OVER_90,
    enrich_parcela,
    normalizar_produto,
    produto_por_agente,
)


def test_normalizar_reconhece_emprestimo() -> None:
    amostras = [
        "EP",
        "ep",
        "E.P.",
        "Empréstimo",
        "emprestimo",
        "EMPRÉSTIMO",
        "Empréstimo Pessoal",
        "emprestimo_pessoal",
        "emprestimo pessoal",
    ]
    for bruto in amostras:
        assert normalizar_produto(bruto) == PRODUTO_EMPRESTIMO, bruto


def test_normalizar_ir_e_over() -> None:
    assert normalizar_produto("IR") == PRODUTO_IR
    assert normalizar_produto("IRPF") == PRODUTO_IR
    assert normalizar_produto("Over 90") == PRODUTO_OVER_90
    assert normalizar_produto("over90") == PRODUTO_OVER_90
    assert normalizar_produto("") == ""


def test_sugestao_por_agente() -> None:
    assert produto_por_agente("Douglas Alves") == PRODUTO_EMPRESTIMO
    assert produto_por_agente("Marina Dubieux") == PRODUTO_EMPRESTIMO
    assert produto_por_agente("Ricardo Henrique Xavier Martins") == PRODUTO_IR
    assert produto_por_agente("Anderson Lopes") == PRODUTO_IR


def test_leitura_mostra_emprestimo() -> None:
    row = enrich_parcela(
        {
            "produto": "EP",
            "vencimento": "01/12/2026",
            "valor": "100,00",
            "status": "pendente",
            "tipo": "parcela",
            "numero": "1",
        }
    )
    assert row["produto"] == PRODUTO_EMPRESTIMO


if __name__ == "__main__":
    test_normalizar_reconhece_emprestimo()
    test_normalizar_ir_e_over()
    test_sugestao_por_agente()
    test_leitura_mostra_emprestimo()
    print("ok")
