# SPDX-License-Identifier: GPL-3.0-or-later
"""Vínculos com arquivos, PDF em escala e a aba Integração."""
import os

import pytest
from PySide6.QtGui import QVector3D as V3

from archbim import elementos as E
from archbim import vinculos as V
from conftest import abrir_janela, fechar_janela


@pytest.fixture(autouse=True)
def _qt(app):
    """O PDF e o conversor usam o Qt."""


@pytest.fixture
def cena():
    from core.history import History
    from core.scene import Scene
    s = Scene()
    return s, History(s)


def _dxf(caminho, *linhas):
    import ezdxf
    doc = ezdxf.new()
    doc.layers.add("EIXO")
    for a, b in linhas:
        doc.modelspace().add_line(a, b, dxfattribs={"layer": "EIXO"})
    doc.saveas(caminho)
    return caminho


def _caixa(g):
    from core.group import world_mesh
    from core.group import iter_placements
    pts = [m.map(v.position) for x, m in iter_placements(g) for v in x.mesh.vertices]
    return tuple(round(f(getattr(p, e)() for p in pts), 3) for f in (min, max) for e in "xyz")


def test_vincular_e_recarregar_mantem_a_posicao(cena, tmp_path):
    s, h = cena
    arq = _dxf(tmp_path / "base.dxf", ((0, 0), (10, 0)))
    g = V.vincular(s, h, arq, z=3.0)
    assert _caixa(g) == (0, 0, 3, 10, 0, 3) and not E.todos(s)
    from core.history import MoveGroupCommand
    h.execute(MoveGroupCommand(g, V3(5, 1, 0)))
    g.name, g.hidden = "Base do arquiteto", False
    assert V.estado(V.info(g)) == V.ATUAL
    _dxf(arq, ((0, 0), (10, 0)), ((10, 0), (10, 4)))
    os.utime(arq, (1, 1))
    assert V.estado(V.info(g)) == V.MUDOU
    novo = V.recarregar(s, h, g)
    assert _caixa(novo) == (5, 1, 3, 15, 5, 3) and novo.name == "Base do arquiteto" and V.estado(V.info(novo)) == V.ATUAL
    h.undo()
    assert _caixa(V.todos(s)[0][0]) == (5, 1, 3, 15, 1, 3)


def test_coordenadas_utm_nao_andam_ao_recarregar(cena, tmp_path):
    s, h = cena
    arq = _dxf(tmp_path / "utm.dxf", ((250000, 7400000), (250010, 7400000)))
    g = V.vincular(s, h, arq)
    antes = _caixa(g)
    assert abs(antes[0]) < 10 and V.info(g)["deslocado"][0] == 250000
    _dxf(arq, ((249900, 7399900), (250010, 7400000)))
    assert _caixa(V.recarregar(s, h, g))[3:5] == antes[3:5]


def test_achar_incorporar_ocultar_e_arquivo_sumido(cena, tmp_path):
    s, h = cena
    pasta = tmp_path / "a"
    pasta.mkdir()
    arq = _dxf(pasta / "b.dxf", ((0, 0), (1, 0)))
    g = V.vincular(s, h, arq, projeto=pasta / "casa.igz")
    (tmp_path / "a").rename(tmp_path / "outro")
    dado = V.info(g)
    assert V.estado(dado) == V.SUMIU and V.achar(dado, tmp_path / "outro" / "casa.igz")
    with pytest.raises(ValueError, match="Recarregar de"):
        V.recarregar(s, h, g)
    V.mostrar(s, h, g, False)
    assert g.hidden
    h.undo()
    assert not g.hidden
    V.incorporar(s, h, g)
    assert not V.todos(s) and g in s.groups
    h.undo()
    V.remover(s, h, V.todos(s)[0][0])
    assert not s.groups
    (tmp_path / "vazio.dxf").write_text("nada")
    with pytest.raises(Exception):
        V.vincular(s, h, tmp_path / "vazio.dxf")


def test_vinculo_sobrevive_a_salvar(cena, tmp_path):
    from core.scene import Scene
    from formats import igz
    s, h = cena
    V.vincular(s, h, _dxf(tmp_path / "b.dxf", ((0, 0), (2, 0))))
    destino = tmp_path / "p.igz"
    igz.save_scene(s, destino)
    outra = Scene()
    igz.load_into(outra, destino)
    (g, dado), = V.todos(outra)
    assert V.estado(dado) == V.ATUAL and _caixa(g)[3] == 2


def test_ifc_do_proprio_archbim(cena, tmp_path):
    from archbim import integracao as I
    s, h = cena
    E.criar(s, h, "parede", pontos=[[0, 0], [6, 0]], altura=2.8)
    ifc = I.exportar(s, "ClashBIM", "x", tmp_path)
    g = V.vincular(s, h, ifc)
    assert len(E.todos(s)) == 1 and _caixa(g)[5] == pytest.approx(2.8)


def _pdf(caminho):
    from PySide6.QtCore import QMarginsF, QRectF
    from PySide6.QtGui import QPageSize, QPainter, QPdfWriter
    w = QPdfWriter(str(caminho))
    w.setPageSize(QPageSize(QPageSize.A4))
    w.setPageMargins(QMarginsF(0, 0, 0, 0))
    p = QPainter(w)
    p.fillRect(QRectF(0, 0, 500, 500), "black")
    p.end()
    return caminho


def test_pdf_entra_em_escala(cena, tmp_path):
    from PySide6.QtGui import QImage
    s, h = cena
    arq = _pdf(tmp_path / "planta.pdf")
    assert V.paginas_do_pdf(arq)[0] == pytest.approx((210, 297), abs=0.5)
    img = V.pdf(s, h, arq, 0, 50, 3.0)
    assert img.width() == pytest.approx(10.5, abs=0.03) and img.height() == pytest.approx(14.85, abs=0.03)
    assert s.image_planes == [img] and img.origin.z() == 3.0
    figura = QImage(img.path)
    assert figura.pixelColor(2, 2).lightness() < 50 and figura.pixelColor(figura.width() - 3, figura.height() - 3).lightness() > 250
    for erro in ((arq, 5, 50), (arq, 0, 0)):
        with pytest.raises(ValueError):
            V.pdf(s, h, *erro)
    with pytest.raises(ValueError):
        V.paginas_do_pdf(__file__)


def test_na_janela(app, tmp_path):
    from archbim import aba_integracao as AI
    w, c = abrir_janela()
    try:
        assert not c.faltando and "Integração" in [c.faixa.tabText(i) for i in range(c.faixa.count())]
        assert len(c.menu_integracao.actions()) > 15
        arq = _dxf(tmp_path / "b.dxf", ((0, 0), (10, 0)))
        g = AI.vincular(c, AI.FILTRO_CAD, arq, 1.0)
        d = AI.Gerenciar(c)
        assert d.tabela.item(0, 1).text() == V.ATUAL
        os.utime(arq, (1, 1))
        assert AI.conferir(c) == 1
        d.encher()
        assert d.tabela.item(0, 1).text() == V.MUDOU
        d.recarregar()
        assert d.tabela.item(0, 1).text() == V.ATUAL and g not in c.cena.groups
        d.alternar()
        assert d.tabela.item(0, 2).text() == "não"
        d.remover()
        assert not V.todos(c.cena) and not any(b.isEnabled() for b in d.botoes.values())
    finally:
        fechar_janela(w)
