# SPDX-License-Identifier: GPL-3.0-or-later
"""Painel Propriedades: seleção simples e mista, tipo, ferramenta ativa, vista e arrumação antiga."""
import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication, QDockWidget

from conftest import abrir_janela, fechar_janela


@pytest.fixture
def janela(app):
    QSettings().clear()
    w, c = abrir_janela()
    yield w, c
    fechar_janela(w)
    QSettings().clear()


def _parede(c, **mais):
    from archbim import elementos as E
    return E.criar(c.cena, c.historia, "parede", **{"pontos": [[0, 0], [5, 0]], **mais})


def test_todo_parametro_tem_assunto_e_rotulo(app):
    from archbim import elementos as E
    from archbim import painel_propriedades as PP
    from archbim.formulario import ROTULOS, DialogoParametros, campos_de
    for tipo in E.TIPOS:
        for chave in campos_de(tipo):
            assert PP.grupo_de(chave) in PP.GRUPOS and chave in ROTULOS, (tipo, chave)
        DialogoParametros(None, tipo, E.TIPOS[tipo][3], "")         # a treliça derrubava esta janela


def test_edita_a_selecao_mista_um_tipo_por_vez(janela):
    from archbim import elementos as E
    w, c = janela
    p = _parede(c)
    E.criar(c.cena, c.historia, "pilar", ponto=[8, 0])
    c.cena.selection.update(g for g, _d in E.todos(c.cena))
    c.atualizar()
    painel = c.propriedades
    assert painel.isVisible() and painel.combo_filtro.count() == 2
    i = painel.combo_filtro.findData("parede")
    painel._filtrar(i)
    assert painel.tipo == "parede"
    painel.widgets["espessura"].setValue(0.20)
    painel.widgets["comprimento"].setValue(6.0)
    painel.aplicar()
    nova = E.por_id(c.cena, E.dados(p)["id"])
    assert E.dados(nova)["espessura"] == 0.20 and E.dados(nova)["pontos"][1][0] == pytest.approx(6)
    assert len(c.cena.selection) == 2                       # o pilar continua selecionado
    painel.widgets["cota_topo"].setValue(2.5)
    painel.aplicar()
    assert E.dados(E.por_id(c.cena, E.dados(p)["id"]))["altura"] == pytest.approx(2.5)


def test_trocar_o_tipo_pela_lista(janela):
    from archbim import elementos as E
    w, c = janela
    p = _parede(c)
    c.cena.selection.add(p)
    c.atualizar()
    painel = c.propriedades
    assert painel.combo_tipo.currentText() == "Alvenaria 15 cm"
    painel.combo_tipo.setCurrentText("Drywall 10 cm")
    painel._trocar_tipo(0)
    assert E.dados(E.por_id(c.cena, E.dados(p)["id"]))["espessura"] == 0.10
    assert painel.combo_tipo.currentText() == "Drywall 10 cm"


def test_ferramenta_e_vista(janela):
    w, c = janela
    painel = c.propriedades
    c.ferramenta("porta")
    painel.widgets["largura"].setValue(0.9)
    assert c.parametros["porta"]["largura"] == 0.9
    w._activate_tool("select")
    c.planta()
    c.atualizar()
    assert painel.combo_filtro.currentText().startswith("Vista: Planta")
    painel.widgets["corte_planta"].setValue(1.5)
    QApplication.processEvents()
    assert c.cena.active_section().point.z() == pytest.approx(1.5)
    c.definir_escala("1:100")
    c.atualizar()
    assert painel.widgets["escala"].currentText() == "1:100"


def test_arrumacao_de_versao_anterior_ganha_o_painel(janela):
    w, c = janela
    prop = w.findChild(QDockWidget, "ab_propriedades")
    prop.setObjectName("outro_nome")                        # o estado guardado não conhece o painel
    c.salvar_layout()
    prop.setObjectName("ab_propriedades")
    prop.hide()
    assert c.restaurar_layout()
    QApplication.processEvents()
    assert not prop.isHidden() and w.dockWidgetArea(prop) == Qt.RightDockWidgetArea
    assert c.propriedades.isVisible()
