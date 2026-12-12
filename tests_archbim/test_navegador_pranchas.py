# SPDX-License-Identifier: GPL-3.0-or-later
"""Aba Navegador do compositor: arrastar planta, forro, elevação, corte ou vista 3D cria o quadro na prancha."""
import pytest

from archbim import cortes
from archbim import elementos as E
from archbim import navegador_pranchas as NP


@pytest.fixture
def janela(app):
    from conftest import abrir_janela, fechar_janela
    w, c = abrir_janela()
    E.criar(c.cena, c.historia, "laje", pontos=[[0, 0], [6, 0], [6, 4], [0, 4]], espessura=0.12)
    yield w, c
    fechar_janela(w)


def test_aba_ao_lado_de_layout_itens_e_propriedades(janela):
    w, c = janela
    comp = w._ensure_composer()
    titulos = [comp._tabs.tabText(i) for i in range(comp._tabs.count())]
    assert NP.TITULO in titulos and len(titulos) >= 4
    assert w._ensure_composer() is comp and titulos.count(NP.TITULO) == 1
    ramos = [r for r, _l in NP.itens(c.cena)]
    assert ramos == ["Plantas", "Plantas de forro", "Elevações", "Cortes", "Vistas 3D", "Vistas salvas", "Documentos"]


def test_cada_planta_tem_o_proprio_plano_e_nao_mexe_na_tela(janela):
    w, c = janela
    cena = c.cena
    antes = cena.active_section()
    nome = NP.cena_salva(cena, c.historia, ("planta", 0))
    vista = next(v for v in cena.saved_views if v.name == nome)
    plano = next(s for s in cena.section_planes if s.uid == vista.section["active"])
    assert nome.startswith("Planta · ") and vista.folder == NP.PASTA and not vista.perspective
    assert plano.hidden and plano.point.z() == pytest.approx(1.2) and cena.active_section() is antes
    forro = NP.cena_salva(cena, c.historia, ("forro", 0))
    pf = next(s for s in cena.section_planes if s.uid == next(v for v in cena.saved_views
                                                                  if v.name == forro).section["active"])
    assert pf is not plano and pf.normal.z() < 0
    # de novo: a mesma cena e o mesmo plano, nada duplicado
    n = len(cena.saved_views), len(cena.section_planes)
    assert NP.cena_salva(cena, c.historia, ("planta", 0)) == nome
    assert (len(cena.saved_views), len(cena.section_planes)) == n
    assert all(not NP.interno(s.name) for s in cortes.cortes(cena))


def test_soltar_cria_o_quadro_na_escala_escolhida(janela):
    w, c = janela
    comp = w._ensure_composer()
    if not c.cena.compositions:
        c.mapas.novo_layout("A-01")
    comp._reload_comp_combo()
    comp.show_sheet(0)
    aba = comp.archbim_navegador
    aba.escala.setCurrentText("1:75")
    nome = aba.preparar(("3d", "Perspectiva"))
    quadro = comp.place_scene_at(nome, 150.0, 100.0)
    assert quadro is not None and quadro.view_key == f"scene:{nome}" and quadro.scale_n == 75.0 and quadro.perspective
    assert quadro.x_mm + quadro.w_mm / 2 == pytest.approx(150.0)
    aba.escala.setCurrentText("automática")
    nome2 = aba.preparar(("planta", 0))
    assert comp.place_scene_at(nome2, 60.0, 60.0).scale_n > 0


def test_mime_do_arrasto(janela):
    w, c = janela
    from views.composer import SCENE_MIME
    aba = w._ensure_composer().archbim_navegador
    aba.encher()
    elev = aba.arvore.topLevelItem(2).child(0)
    dados = aba.arvore.mimeData([elev])
    assert bytes(dados.data(SCENE_MIME)).decode() == elev.text(0)


def test_escala():
    assert NP.escala("1:50") == 50 and NP.escala("automática") is None and NP.escala("1:12,5") == 12.5
