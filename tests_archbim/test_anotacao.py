# SPDX-License-Identifier: GPL-3.0-or-later
"""Anotações: todas as espécies, texto automático, escala, vistas e edição."""
import math

import pytest
from shapely.ops import unary_union

from archbim import anotacao as AN
from archbim import anotacao_desenho as AD
from archbim import elementos as E
from conftest import abrir_janela, fechar_janela

PLANTA = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, -1.0]]
FACHADA = [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, 1.0, 0.0]]
CAMADA = AN.PREFIXO + "Planta · Térreo"


@pytest.fixture(autouse=True)
def _qt(app):
    """As letras saem das fontes do Qt."""


def _cena():
    from core.history import History
    from core.scene import Scene
    cena = Scene()
    return cena, History(cena)


def _ancoras(especie, base):
    pl = {"angular": [(0, 0), (1, 0), (0, 1), (.5, .5)], "arco": [(0, 0), (1, 0), (0, 1)],
          "quebra_canto": [(0, 0), (2, 0), (2, 1)],
          "regiao": [(0, 0), (2, 0), (2, 1), (0, 1)], "mascara": [(0, 0), (2, 0), (2, 1)]}.get(especie, [(0, 0), (2, 1)])
    return [tuple(d * u + c * v for d, c in zip(*base[:2])) for u, v in pl]


@pytest.mark.parametrize("base", (PLANTA, FACHADA))
@pytest.mark.parametrize("especie", AD.ESPECIES)
def test_especies(especie, base):
    cena, h = _cena()
    g = AN.novo_grupo(cena, especie, _ancoras(especie, base), base, 50, CAMADA, texto="",
                      simbolos=[[[0, 0], [1, 0]]], piso_da_vista=0.0)
    AN.inserir(cena, h, [g])
    assert g.mesh.faces and all(a.soft for a in g.mesh.edges) and not E.todos(cena) and len(AN.todas(cena)) == 1
    # plana, no plano da vista, e de frente para quem olha
    f = base[2]
    prof = [sum(a * b for a, b in zip(v.position.toTuple(), f)) for v in g.mesh.vertices]
    assert max(prof) - min(prof) < 0.003
    assert all(sum(a * b for a, b in zip(fc.normal().toTuple(), f)) < 0 for fc in list(g.mesh.faces)[:20])
    h.undo()
    assert not AN.todas(cena)


def test_tamanho_do_texto_e_escala():
    cena, h = _cena()
    g, = AN.inserir(cena, h, [AN.novo_grupo(cena, "texto", [(0, 0, 0)], PLANTA, 50, CAMADA, texto="H", altura_texto=3.0)])
    y = [v.position.y() for v in g.mesh.vertices]
    assert max(y) - min(y) == pytest.approx(0.15, abs=0.002)           # 3 mm em 1:50
    from core.history import CompoundCommand
    h.execute(CompoundCommand(AN.comandos_de_atualizar(cena, CAMADA, 100)))
    y = [v.position.y() for v in AN.todas(cena)[0][0].mesh.vertices]
    assert max(y) - min(y) == pytest.approx(0.30, abs=0.004)
    assert AN.comandos_de_atualizar(cena, AN.PREFIXO + "outra", 20) == []


def test_textos_automaticos():
    cena, h = _cena()
    E.criar(cena, h, "parede", pontos=[[0, 0], [6, 0]], altura=2.8)
    parede = E.todos(cena)[0][0]
    from PySide6.QtGui import QVector3D as V
    p1 = E.inserir_vao(cena, h, "porta", parede, V(1, 0, 0), largura=0.8, altura=2.1)
    E.inserir_vao(cena, h, "porta", parede, V(3, 0, 0), largura=0.9, altura=2.1)
    achado = AN.elemento_sob(cena, V(1, 0, 1.19), PLANTA[2])
    assert achado[1]["id"] == E.dados(p1)["id"]                          # a porta, não a parede
    g, = AN.inserir(cena, h, [AN.novo_grupo(cena, "etiqueta", [(1, 0, 1), (1.5, 1, 1)], PLANTA, 50, CAMADA, alvo=E.dados(p1)["id"])])
    assert E.dados(g)["texto_calculado"] == "P1|80 x 210"
    E.editar(cena, h, p1, largura=0.7)
    assert AN.atualizar(cena, h) == 1 and AN.todas(cena)[0][1]["texto_calculado"].endswith("70 x 210")
    assert AN.atualizar(cena, h) == 0
    novas = AN.etiquetar_todos(cena, h, ("porta",), -1.19, PLANTA, 50, CAMADA)
    assert len(novas) == 1                                               # a outra já tinha
    with pytest.raises(ValueError):
        AN.etiquetar_todos(cena, h, ("porta",), -1.19, PLANTA, 50, CAMADA)
    nivel = AN.novo_grupo(cena, "nivel", [(0, 0, 2.8)], FACHADA, 50, CAMADA)
    assert E.dados(nivel)["texto_calculado"] == "+2,80"
    caimento = AN.novo_grupo(cena, "inclinacao", [(0, 0, 1), (2, 0, 0.5)], FACHADA, 50, CAMADA)
    assert E.dados(caimento)["texto_calculado"] == "i = 25,00 %"
    a = AN.novo_grupo(cena, "eixo", [(0, 0, 1), (2, 0, 1)], PLANTA, 50, CAMADA)
    AN.inserir(cena, h, [a])
    b = AN.novo_grupo(cena, "eixo", [(0, 0, 1), (2, 0, 1)], PLANTA, 50, CAMADA)
    assert (E.dados(a)["texto"], E.dados(b)["texto"]) == ("1", "2")


def test_angulo_arco_e_erros():
    d = {**AD.TIPO[3], "especie": "angular", "escala": 50, "direita": PLANTA[0], "cima": PLANTA[1], "frente": PLANTA[2],
         "ancoras": [(0, 0, 0), (1, 0, 0), (0, 1, 0), (.5, .5, 0)]}
    dentro = unary_union(AD.tracar(d).polis).bounds
    fora = unary_union(AD.tracar({**d, "ancoras": [*d["ancoras"][:3], (-.5, -.5, 0)]}).polis).bounds
    assert dentro[0] > -2 and fora[0] < -13                              # 90° de um lado, 270° do outro
    cena, _h = _cena()
    for especie, ancoras in (("linha", [(0, 0, 0)]), ("nuvem", [(0, 0, 0), (1, 0, 0)]), ("raio", [(0, 0, 0), (0, 0, 0)]),
                             ("regiao", [(0, 0, 0), (1, 0, 0), (2, 0, 0)]), ("nada", [(0, 0, 0)])):
        with pytest.raises(ValueError):
            AN.novo_grupo(cena, especie, ancoras, PLANTA, 50, CAMADA)


@pytest.fixture
def janela(app):
    w, c = abrir_janela()
    yield w, c
    fechar_janela(w)


def test_na_janela(janela):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QVector3D as V
    from archbim import aba_anotar as AA
    from archbim import navegador_pranchas as NP
    from tools.base import ToolContext
    w, c = janela
    vp, cena = w.viewport, c.cena
    assert not c.faltando and "Documentação" in [c.faixa.tabText(i) for i in range(c.faixa.count())]
    E.criar(cena, c.historia, "parede", pontos=[[0, 0], [6, 0], [6, 5], [0, 5]], fechada=True, altura=2.8)

    def clicar(*p):
        ctx = ToolContext(vp, V(*p), QPointF(0, 0), Qt.NoModifier, None)
        vp.active_tool.on_hover(ctx)
        vp.active_tool.on_click(ctx)
    AA.anotar(c, "linha")                                                # no 3D não anota
    clicar(0, 0, 0)
    assert not vp.active_tool.pontos
    c.planta()
    AA.anotar(c, "nuvem")
    clicar(1, 1, 0)
    clicar(3, 2, 2.8)                                                    # clique no topo da parede cai no plano da vista
    g, d = AN.todas(cena)[0]
    assert g.layer == CAMADA and d["cor"] == "#c62828" and {round(p[2], 3) for p in d["ancoras"]} == {1.19}
    # o painel mostra só o que vale para a espécie, e editar refaz
    cena.selection.clear()
    cena.selection.add(g)
    w._activate_tool("select")
    c.atualizar()
    assert c.selecionado is g and "hachura" not in c.campos
    c.selecionados = [g]
    c._editar_selecionados({"texto": "A"})
    assert AN.todas(cena)[0][1]["texto"] == "A"
    antes = AN.todas(cena)[0][1]["escala"]
    c.definir_escala("1:100")
    assert (antes, AN.todas(cena)[0][1]["escala"]) == (50.0, 100.0)
    c.historia.undo()
    assert AN.todas(cena)[0][1]["escala"] == 50.0
    # a camada é da vista: some no 3D e na elevação, e a cena da prancha leva só a dela
    camada = next(x for x in cena.layers if x.name == CAMADA)
    c.tres_d()
    assert not camada.visible
    nome = NP.cena_salva(cena, c.historia, ("planta", 0))
    vista = next(v for v in cena.saved_views if v.name == nome)
    assert CAMADA not in vista.hidden_layers
    nome = NP.cena_salva(cena, c.historia, ("forro", 0))
    assert CAMADA in next(v for v in cena.saved_views if v.name == nome).hidden_layers
    assert AN.substituir(cena, c.historia, "A", "B") == 1
    assert math.isclose(AN.todas(cena)[0][1]["altura_texto"], 2.5)


def test_na_prancha_e_no_corte(janela):
    from archbim import anotacao_vista as AV
    w, c = janela
    cena, vp = c.cena, w.viewport
    E.criar(cena, c.historia, "ambiente", pontos=[[0, 0], [6, 0], [6, 5], [0, 5]], nome="Sala")
    c.planta()
    sp = cena.active_section()
    assert vp._section_cut_segments(sp) is None or not len(vp._section_cut_segments(sp))   # volume de medida não se corta
    E.criar(cena, c.historia, "parede", pontos=[[0, 0], [6, 0]], altura=2.8)
    assert len(vp._section_cut_segments(sp))
    AN.inserir(cena, c.historia, [AN.novo_grupo(cena, "nuvem", [(1, 1, 1.19), (3, 2, 1.19)], PLANTA, 50, CAMADA)])
    faces = len(AN.todas(cena)[0][0].mesh.faces)
    assert len(AV.aneis(cena)) == faces
    comp = w._ensure_composer()
    if not cena.compositions:
        c.mapas.novo_layout("A-01")
    comp._reload_comp_combo()
    comp.show_sheet(0)
    aba = comp.archbim_navegador
    quadro = comp.place_scene_at(aba.preparar(("planta", 0)), 150.0, 100.0)
    marcas = comp.compute_annotations(quadro)
    assert len([m for m in marcas if m[0] == "area"]) == faces
    quadro = comp.place_scene_at(aba.preparar(("forro", 0)), 60.0, 60.0)
    assert not [m for m in comp.compute_annotations(quadro) if m[0] == "area"]
