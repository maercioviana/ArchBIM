# SPDX-License-Identifier: GPL-3.0-or-later
"""Escala da vista na modelagem e linhas finas."""
import pytest

from conftest import abrir_janela, fechar_janela


@pytest.fixture
def janela(app):
    w, c = abrir_janela()
    yield w, c
    fechar_janela(w)


def test_numero_da_escala():
    from archbim import vista as VT
    assert VT.numero("1:75") == 75 and VT.numero("125") == 125 and VT.numero("1/12,5") == 12.5
    for ruim in ("", "abc", "1:0", "1:-5", "1:inf"):
        with pytest.raises(ValueError):
            VT.numero(ruim)


def test_escala_por_vista_desfaz_e_vai_para_a_prancha(janela):
    from archbim import navegador_pranchas as NP
    w, c = janela
    c.planta()
    assert c.combo_escala.currentText() == "1:50"
    c.definir_escala("1:100")
    c.tres_d()
    c.definir_escala("1:200")
    c.planta()
    assert c.escala_da_vista() == 100 and c.combo_escala.currentText() == "1:100"
    c.definir_escala("besteira")                             # não muda nada
    assert c.escala_da_vista() == 100
    aba = NP.AbaNavegador(c, type("C", (), {"_rebuild_canvas": lambda s: None})())
    nome = aba.preparar(("planta", 0))
    quadro = type("Q", (), {})()
    assert aba.colocar(lambda *a: quadro, nome).scale_n == 100
    c.historia.undo()                                        # a cena da prancha
    c.historia.undo()                                        # 1:200 do 3D
    c.historia.undo()
    assert c.escala_da_vista() in (50, 100)


def test_ver_na_escala(janela):
    import math
    w, c = janela
    c.planta()
    c.ver_na_escala()
    cam, vp = w.viewport.camera, w.viewport
    altura = 2 * cam.distance * math.tan(math.radians(cam.fov_deg) / 2)
    ppp = vp.physicalDpiY() if 40 <= vp.physicalDpiY() <= 400 else 96
    assert altura == pytest.approx(vp.height() / ppp * 0.0254 * 50, rel=1e-3)


def test_linhas_finas_so_na_tela(janela):
    from archbim import vista as VT
    w, c = janela
    estilo = w.viewport._effective_style()
    assert estilo.section_cut_width == 2.5 and VT.estilo_fino(estilo).section_cut_width == 1.0
    c.acao_linhas_finas.setChecked(True)
    assert w.viewport.archbim_linhas_finas and VT.linhas_finas()
    assert w.viewport._effective_style().section_cut_width == 2.5        # o documento não mudou
    c.acao_linhas_finas.setChecked(False)
    assert not VT.linhas_finas()
