# SPDX-License-Identifier: GPL-3.0-or-later
"""Etiqueta de material, cores e legenda dos ambientes, numeração por regra, materiais do modelo e cotas das curvas."""
import pytest
from PySide6.QtGui import QVector3D as V

from archbim import anotacao as AN, documentacao as DOC, elementos as E
from conftest import abrir_janela, fechar_janela
from core.history import History
from core.scene import Scene

PLANTA = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, -1.0]]
CAMADA = AN.PREFIXO + "Planta · Térreo"


@pytest.fixture
def cena(app):
    s = Scene()
    return s, History(s)


def _hoje(s, g):
    return E.dados(E.por_id(s, E.dados(g)["id"]))


def _sala(s, h, x, y, lado=3.0, **p):
    return E.criar(s, h, "ambiente", pontos=[[x, y], [x + lado, y], [x + lado, y + lado], [x, y + lado]], **p)


def test_etiqueta_de_material(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]], estrutura="composta", composicao="alvenaria rebocada 15")
    d = E.dados(AN.novo_grupo(s, "etiqueta_material", [(1, 0, 1), (2, 1, 1)], PLANTA, 50, CAMADA, alvo=E.dados(p)["id"]))
    linhas = d["texto_calculado"].split("|")
    assert len(linhas) == len(E.G.camadas("parede", E.dados(p))) and all(" cm " in x for x in linhas)
    c = E.criar(s, h, "pilar", ponto=[9, 9], mat_corpo="Concreto armado")
    assert AN.materiais_de(E.dados(c)) == ["Concreto armado"]


def test_cores_e_legenda(cena):
    s, h = cena
    with pytest.raises(ValueError):
        AN.colorir_ambientes(s, h, "nome")
    a, b, c = _sala(s, h, 0, 0, nome="Sala"), _sala(s, h, 5, 0, 5, nome="Quarto"), _sala(s, h, 12, 0, nome="Quarto")
    leg, = AN.inserir(s, h, [AN.novo_grupo(s, "legenda", [(0, -2, 1)], PLANTA, 50, CAMADA)])
    n = len(h.undo_stack)
    assert AN.colorir_ambientes(s, h, "nome") == 2 and len(h.undo_stack) == n + 1
    cores = [_hoje(s, g)["cor"] for g in (a, b, c)]
    assert cores[1] == cores[2] != cores[0]
    face = E.por_id(s, E.dados(a)["id"]).mesh.faces
    assert any(f.normal().z() > 0.9 and abs(min(v.z() for v in f.vertices) - 0.005) < 1e-6 for f in face)      # a planta a vê
    assert E.AC.hexa(next(iter(face)).attrs["color"]) == cores[0] and next(iter(face)).attrs["color"][3] == 0.35
    (_g, d), = AN.todas(s)
    assert [i[1] for i in d["itens"]] == ["Quarto", "Sala"] and E.AC.hexa(d["itens"][1][0]) == cores[0]
    assert AN.colorir_ambientes(s, h, "área") == 2 and AN.todas(s)[0][1]["itens"][0][1] in ("5 a 10 m²", "20 a 50 m²")
    h.undo()
    h.undo()
    assert _hoje(s, a)["cor"] == ""
    AN.colorir_ambientes(s, h, "nome")
    assert AN.colorir_ambientes(s, h, "") == 0 and _hoje(s, a)["cor"] == ""


def test_numerar_por_regra(cena):
    s, h = cena
    E.novo_pavimento(s, h, "1º", 3.0, 3.0)
    E.ativar_pavimento(s, h, 1)
    alto = _sala(s, h, 0, 0)
    E.ativar_pavimento(s, h, 0)
    a, b, c = _sala(s, h, 5, 0), _sala(s, h, 0, 0.2), _sala(s, h, 0, 8)
    def numeros():
        return [_hoje(s, g)["numero"] for g in (c, b, a, alto)]
    n = len(h.undo_stack)
    assert DOC.numerar(s, h, "ambientes") == 4 and numeros() == ["01", "02", "03", "04"] and len(h.undo_stack) == n + 1
    DOC.numerar(s, h, "ambientes", contagem=DOC.CONTAGENS[2], prefixo="A-")
    assert numeros() == ["A-101", "A-102", "A-103", "A-201"]
    DOC.numerar(s, h, "ambientes", contagem=DOC.CONTAGENS[0], ordem=DOC.ORDENS[1])
    assert numeros() == ["01", "02", "03", "01"]
    p = E.criar(s, h, "parede", pontos=[[0, 20], [6, 20]])
    portas = [E.inserir_vao(s, h, "porta", E.por_id(s, E.dados(p)["id"]), V(x, 20, 1)) for x in (5, 1)]
    AN.inserir(s, h, [AN.novo_grupo(s, "etiqueta", [(5, 20, 1), (5, 21, 1)], PLANTA, 50, CAMADA, alvo=E.dados(portas[0])["id"])])
    DOC.numerar(s, h, "portas", prefixo="P", algarismos=1)
    assert [_hoje(s, g)["nome"] for g in portas] == ["P2", "P1"]
    assert AN.todas(s)[0][1]["texto_calculado"].startswith("P2|")
    with pytest.raises(ValueError):
        DOC.numerar(s, h, "vigas")


def test_materiais_do_modelo(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]], altura=3.0, estrutura="composta", composicao="alvenaria rebocada 15")
    E.criar(s, h, "pilar", ponto=[9, 9], altura=3.0, largura=0.2, profundidade=0.3, mat_corpo="Concreto armado")
    cab, linhas = DOC.listar(s, "Materiais")
    achado = {x[0]: x for x in linhas}
    camadas = E.G.camadas("parede", E.dados(p))
    assert sum(x[3] for x in linhas if x[1] == "Parede") == pytest.approx(12 * sum(c[1] for c in camadas), abs=0.01)
    assert achado["Concreto armado"][3] == pytest.approx(0.18) and achado["Concreto armado"][4] > 400
    E.inserir_vao(s, h, "porta", p, V(2, 0, 1), largura=1.0, altura=2.0)
    depois = {x[0]: x for x in DOC.listar(s, "Materiais")[1]}
    bloco = max(camadas, key=lambda c: c[1])[0]
    assert depois[bloco][2] == pytest.approx(10.0, abs=0.02)


def test_cotas_das_curvas(cena):
    s, h = cena
    E.criar(s, h, "malha", pontos=[[0, 0], [10, 0], [10, 10], [0, 10]], cotas=[0, 5, 5, 0], curvas=1.0)
    g = AN.novo_grupo(s, "cota_curva", [(1, 5, 9), (9, 5, 9)], PLANTA, 100, CAMADA)
    cruz = sorted(E.dados(g)["cruzamentos"])
    assert [c[3] for c in cruz] == ["1,00", "2,00", "3,00", "4,00"] and [c[0] for c in cruz] == pytest.approx([1, 3, 5, 7], abs=1e-3)
    baixo = AN.novo_grupo(s, "cota_curva", [(1, 5, 1.2), (9, 5, 1.2)], PLANTA, 100, CAMADA)
    assert [c[3] for c in E.dados(baixo)["cruzamentos"]] == ["1,00"]               # o corte esconde as outras
    AN.inserir(s, h, [g])
    malha = E.todos(s)[0][0]
    E.editar(s, h, malha, curvas=2.0)
    assert AN.atualizar(s, h) == 1 and len(AN.todas(s)[0][1]["cruzamentos"]) == 2


def test_na_janela(app, monkeypatch):
    from archbim import aba_anotar as AA
    w, c = abrir_janela()
    try:
        _sala(c.cena, c.historia, 0, 0, nome="Sala")
        c.cena.selection.clear()
        monkeypatch.setattr(c, "_perguntar", lambda titulo, campos: {k: (v[0] if isinstance(v, list) else v) for k, _r, v in campos})
        AA.numerar(c)
        AA.cores_dos_ambientes(c)
        d = E.todos(c.cena)[0][1]
        assert d["numero"] == "01" and d["cor"]
        for especie in ("etiqueta_material", "legenda", "cota_curva"):
            AA.anotar(c, especie)
            assert w.viewport.active_tool.especie == especie
    finally:
        fechar_janela(w)
