# SPDX-License-Identifier: GPL-3.0-or-later
"""Listas, cotas automáticas, modelos de vista, revisões, publicação, ambiente (zona)."""
import pytest

from archbim import documentacao as D
from archbim import elementos as E
from core.history import History
from core.scene import Scene


@pytest.fixture
def obra():
    s = Scene()
    h = History(s)
    E.criar(s, h, "parede", pontos=[[0, 0], [6, 0], [6, 4], [0, 4]], fechada=True)
    E.criar(s, h, "pilar", ponto=[3, 2])
    E.criar(s, h, "laje", pontos=[[0, 0], [6, 0], [6, 4], [0, 4]])
    return s, h


def test_ambiente_pelo_contorno_das_paredes(obra):
    s, h = obra
    g = E.criar_ambiente_em(s, h, (3.0, 2.0), nome="Sala")
    d = E.dados(g if not isinstance(g, list) else g[0])
    assert d["nome"] == "Sala" and d["numero"] == "01"
    assert 18 < d["area_m2"] < 24 and 17 < d["perimetro_m"] < 21
    assert E.criar_ambiente_em(s, h, (3.0, 2.0))  # segundo recebe o número 02
    assert sorted(x[1]["numero"] for x in E.todos(s) if x[1]["tipo"] == "ambiente") == ["01", "02"]
    with pytest.raises(ValueError):
        E.criar_ambiente_em(s, h, (50, 50))


def test_listas(obra):
    s, h = obra
    E.criar_ambiente_em(s, h, (3.0, 2.0), nome="Sala")
    cab, lin = D.listar(s, "Lajes")
    assert cab[0] == "N°" and len(lin) == 1 and abs(lin[0][cab.index("Área (m²)")] - 24) < 1e-6
    cab, lin = D.listar(s, "Ambientes")
    assert lin[0][1] == "Sala"
    cab, lin = D.listar(s, "Resumo por tipo")
    assert {r[0] for r in lin} >= {"Parede", "Pilar", "Laje"} and all(r[2] > 0 for r in lin)
    assert D.listar(s, "Portas")[1] == []
    with pytest.raises(ValueError):
        D.listar(s, "Nada")


def test_csv_em_portugues(obra, tmp_path):
    s, _h = obra
    arq = D.para_csv(*D.listar(s, "Lajes"), tmp_path / "l.csv")
    texto = arq.read_bytes()
    assert texto.startswith(b"\xef\xbb\xbf") and b";" in texto and b"24,0" in texto


def test_cotar_paredes_desfaz(obra):
    s, h = obra
    n = D.cotar_paredes(s, h)
    assert n == 6 and len(s.dimensions) == 6          # 4 trechos + 2 totais
    h.undo()
    assert not s.dimensions
    with pytest.raises(ValueError):
        D.cotar_paredes(Scene(), History(Scene()))


def test_modelos_de_vista(obra):
    s, h = obra
    D.salvar_modelo(s, h, "Estrutura", ["parede"])
    assert D.modelos_de_vista(s) == {"Estrutura": {"ocultar": ["parede"]}}
    ocultas, _ = D.aplicar_modelo(s, h, "Estrutura")
    assert ocultas == 1 and [g.hidden for g, d in E.todos(s) if d["tipo"] == "parede"] == [True]
    D.ocultar_tipos(s, h, [])
    assert not any(g.hidden for g, _d in E.todos(s))
    for ruim in (lambda: D.salvar_modelo(s, h, "", []), lambda: D.salvar_modelo(s, h, "x", ["xyz"]),
                 lambda: D.aplicar_modelo(s, h, "nao"), lambda: D.excluir_modelo(s, h, "nao")):
        with pytest.raises(ValueError):
            ruim()
    D.excluir_modelo(s, h, "Estrutura")
    assert D.modelos_de_vista(s) == {}


def test_revisoes_com_letras(obra):
    s, h = obra
    a = D.nova_revisao(s, h, "Emissão inicial", "Ana", "2026-12-09")
    b = D.nova_revisao(s, h, "Ajuste da laje")
    assert (a["rev"], b["rev"]) == ("A", "B") and [r["rev"] for r in D.revisoes(s)] == ["A", "B"]
    assert D.AM.ler(s)["info"]["revisao"] == "B"
    D.excluir_ultima_revisao(s, h)
    assert D.AM.ler(s)["info"]["revisao"] == "A"
    assert [D._letra(n) for n in (0, 25, 26, 27)] == ["A", "Z", "AA", "AB"]
    with pytest.raises(ValueError):
        D.nova_revisao(s, h, "  ")


def test_publicar(obra, tmp_path):
    s, h = obra
    D.nova_revisao(s, h, "Emissão", "Ana")
    nomes = {p.name for p in D.publicar(s, tmp_path / "pub")}
    assert any(n.endswith("lista - Lajes.csv") for n in nomes) and any(n.endswith("revisoes.csv") for n in nomes)
    assert any(n.endswith(".ifc") for n in nomes) and any(n.endswith("planta.dxf") for n in nomes)
    assert any(n.endswith("resumo.txt") for n in nomes)
