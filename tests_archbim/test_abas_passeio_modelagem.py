# SPDX-License-Identifier: GPL-3.0-or-later
"""Abas «Passeio» e «Modelagem 3D»: comandos da base 0.6.6 que entram sem mexer nos elementos BIM."""
import pytest
from PySide6.QtWidgets import QMenu

from conftest import abrir_janela, fechar_janela


@pytest.fixture
def janela(app):
    w, c = abrir_janela()
    yield w, c
    fechar_janela(w)


def _caixa(c, x, y, z, dx, dy, dz, nome):
    from PySide6.QtGui import QVector3D as V
    from core.group import Group
    from core.history import InsertGroupCommand
    from core.mesh import Mesh
    p = [V(x + i * dx, y + j * dy, z + k * dz) for k in (0, 1) for j in (0, 1) for i in (0, 1)]
    m = Mesh()
    for f in ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)):
        m.add_face([p[i] for i in f])
    g = Group(m, name=nome)
    c.historia.execute(InsertGroupCommand(g))
    return g


def test_abas_no_fim_e_as_de_sempre_no_lugar(janela):
    w, c = janela
    assert not c.faltando
    abas = [c.faixa.tabText(i) for i in range(c.faixa.count())]
    assert abas == ["Projeto", "Elementos", "Vistas", "Telhados", "Massa e terreno", "Documentação", "Integração",
                    "Modelagem 3D", "Passeio"]
    for nome in abas[-2:]:
        rotulos = [a.text() for a in c.menus_proprios[nome].actions() if a.text() and not a.isSeparator()]
        assert len(rotulos) == len(set(rotulos)) >= 9


def test_passeio_sai_da_planta_e_acaba_ao_trocar_de_vista(janela):
    from archbim import aba_passeio as AP
    w, c = janela
    cam = w.viewport.camera
    c.planta()
    percorrer, sentar, sair = (c.menus[AP.NAVEGACAO + n] for n in ("Percorrer o modelo", "Sentar / levantar", "Sair do passeio"))
    assert not sair.isEnabled() and not sentar.isEnabled()
    AP._ligar(c, percorrer)
    assert c.vista_aberta()[0] == "3d" and cam.perspective and sair.isEnabled() and not percorrer.isEnabled()
    c.planta()                                       # trocar de vista encerra o passeio e a planta fica plana
    assert not sair.isEnabled() and percorrer.isEnabled()
    assert c.vista_aberta()[0] == "pavimento" and not cam.perspective
    AP._ligar(c, c.menus[AP.NAVEGACAO + "Primeira Pessoa"])
    assert w.viewport.active_tool is w._tools["first_person"] and c.vista_aberta()[0] == "3d"
    c.planta()
    assert w.viewport.active_tool is w._tools["select"] and not cam.perspective


def test_booleana_viva_so_em_peca_livre(janela):
    from archbim import elementos as E
    from core import live_cut, solids
    w, c = janela
    parede = E.criar(c.cena, c.historia, "parede", pontos=[[0, 0], [5, 0]], altura=2.8)
    a, b = _caixa(c, 10, 0, 0, 2, 2, 2, "A"), _caixa(c, 11, 1, -1, 2, 2, 4, "B")
    for cortador, alvo in ((b, parede), (parede, a)):
        with pytest.raises(solids.SolidError, match="Furo na laje"):
            live_cut.LiveCutCommand(cortador, alvo).prepare()
    comando = live_cut.LiveCutCommand(b, a)
    comando.prepare()
    c.historia.execute(comando)
    assert b.hidden and solids.solid_volume(a) == pytest.approx(6.0)
    w._on_scene_version_changed(0)                   # sem tela não há o redesenho que avisa a janela
    aplicar = c.menus["Ferramentas/Ferramentas de Sólidos/Aplicar booleana viva"]
    assert aplicar.isEnabled()
    c.historia.undo()
    assert not b.hidden


def test_dobradica_nao_aparece_em_elemento_bim(janela):
    from archbim import elementos as E
    w, c = janela
    parede = E.criar(c.cena, c.historia, "parede", pontos=[[0, 0], [5, 0]], altura=2.8)
    livre = _caixa(c, 10, 0, 0, 1, 1, 1, "A")
    for g, esperado in ((livre, True), (parede, False)):
        c.cena.selection = {g}
        menu = QMenu()
        menu.addMenu("Dobradiça")
        c.menu_do_botao_direito(menu)
        assert any(a.text() == "Dobradiça" for a in menu.actions()) is esperado


def test_cortar_abertura_segue_a_selecao(janela):
    w, c = janela
    g = _caixa(c, 0, 0, 0, 1, 1, 1, "A")
    g.component = True
    barra = w.components_toolbar
    c.cena.selection = {g}
    barra.refresh()
    opcoes = next(a for a in c.menus_proprios["Modelagem 3D"].actions() if a.text() == "Opções do corte")
    assert opcoes.isEnabled() == barra.cut.isEnabled()
    c.cena.selection = set()
    barra.refresh()
    assert not barra.cut.isEnabled() and not opcoes.isEnabled()
