# SPDX-License-Identifier: GPL-3.0-or-later
"""Arrastar e soltar: arquivos do Windows na janela e itens da biblioteca no desenho."""
import struct

import pytest
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QTreeWidgetItemIterator

from archbim import elementos as E, soltar
from conftest import abrir_janela, fechar_janela
from core.group import placement_points
from views import place_drag


@pytest.fixture(scope="module")
def jc(app):
    w, c = abrir_janela()
    QTest.qWait(300)                                    # as barras acabam de se ajeitar
    yield w, c
    fechar_janela(w)


@pytest.fixture(autouse=True)
def limpo(jc):
    yield
    place_drag.finished(Qt.IgnoreAction)
    w, _c = jc
    w._activate_tool("select")
    while w.viewport.history.undo_stack:
        w.viewport.history.undo()


def stl(pasta, nome, lado=1.0):
    """Um tetraedro; o STL é o formato mais curto de escrever à mão."""
    p = [(0, 0, 0), (lado, 0, 0), (0, lado, 0), (0, 0, lado)]
    faces = [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)]
    dados = bytes(80) + struct.pack("<I", 4)
    for f in faces:
        dados += struct.pack("<12fH", 0, 0, 0, *(float(v) for i in f for v in p[i]), 0)
    (pasta / nome).write_bytes(dados)
    return pasta / nome


def urls(*caminhos):
    m = QMimeData()
    m.setUrls([QUrl.fromLocalFile(str(p)) for p in caminhos])
    return m


def soltar_em(alvo, mime, ponto):
    """Entra, anda e solta; devolve se o alvo aceitou."""
    entrar = QDragEnterEvent(ponto, place_drag.ACTIONS, mime, Qt.LeftButton, Qt.NoModifier)
    QApplication.sendEvent(alvo, entrar)
    if not entrar.isAccepted():
        return False
    QApplication.sendEvent(alvo, QDragMoveEvent(ponto, place_drag.ACTIONS, mime, Qt.LeftButton, Qt.NoModifier))
    fim = QDropEvent(QPointF(ponto), place_drag.ACTIONS, mime, Qt.LeftButton, Qt.NoModifier)
    QApplication.sendEvent(alvo, fim)
    QApplication.processEvents()
    return fim.isAccepted()


def no_desenho(w):
    return QPoint(w.viewport.width() // 2, w.viewport.height() // 2)


def item(c, tipo):
    it = QTreeWidgetItemIterator(c.biblioteca)
    while it.value():
        if (it.value().data(0, Qt.UserRole) or (None,))[0] == tipo:
            return it.value()
        it += 1


def test_arquivos_do_windows_entram_lado_a_lado_onde_foram_soltos(jc, tmp_path, monkeypatch):
    w, c = jc
    monkeypatch.setattr(w, "_obj_unit", lambda p: 1.0)
    antes = len(w.viewport.scene.groups)
    ponto = w.viewport.mapTo(w, no_desenho(w))
    alvo = w.viewport._build_ctx(soltar._HoverEvent(QPointF(no_desenho(w)), Qt.NoModifier)).world
    assert soltar_em(w, urls(stl(tmp_path, "a.stl"), stl(tmp_path, "b.stl")), ponto)
    a, b = w.viewport.scene.groups[antes:]
    pa, pb = placement_points(a), placement_points(b)
    assert pa[:, 0].max() < pb[:, 0].min() and pa[:, 1].min() == pytest.approx(pb[:, 1].min(), abs=1e-4)
    assert pa[:, 0].min() == pytest.approx(alvo.x(), abs=0.02)


def test_o_arquivo_solto_sobre_o_desenho_chega_a_janela(jc, tmp_path, monkeypatch):
    w, _c = jc
    monkeypatch.setattr(w, "_obj_unit", lambda p: 1.0)
    antes = len(w.viewport.scene.groups)
    assert soltar_em(w.viewport, urls(stl(tmp_path, "a.stl")), no_desenho(w))
    assert len(w.viewport.scene.groups) == antes + 1


def test_documento_abre_e_formato_fechado_explica(jc, tmp_path, monkeypatch):
    w, _c = jc
    abertos = []
    monkeypatch.setattr(w, "open_path", lambda p: abertos.append(p.name))
    for nome in ("casa.igz", "casa.pln", "nota.txt"):
        (tmp_path / nome).write_bytes(b"x")
    assert soltar_em(w, urls(tmp_path / "casa.igz", tmp_path / "casa.pln", tmp_path / "nota.txt"), QPoint(5, 5))
    assert abertos == ["casa.igz", "casa.pln"]
    assert not soltar_em(w, urls(tmp_path / "nota.txt"), QPoint(5, 5))


def test_item_da_biblioteca_e_colocado_onde_e_solto(jc):
    w, c = jc
    mime = c.biblioteca.dados_do_arraste(item(c, "pilar"))
    assert soltar_em(w.viewport, mime, no_desenho(w))
    place_drag.finished(Qt.CopyAction)
    assert [E.dados(g)["tipo"] for g in w.viewport.scene.groups if E.dados(g)] == ["pilar"]


def test_arrastar_nao_troca_o_elemento_selecionado(jc):
    w, c = jc
    for _ in range(2):
        assert soltar_em(w.viewport, c.biblioteca.dados_do_arraste(item(c, "pilar")), no_desenho(w))
        place_drag.finished(Qt.CopyAction)
        w.viewport.scene.select([g for g in w.viewport.scene.groups if E.dados(g)][:1])
        w.viewport.camera.target.setX(w.viewport.camera.target.x() + 3)
    assert len([g for g in w.viewport.scene.groups if E.dados(g)]) == 2


def test_soltar_fora_do_desenho_desiste(jc):
    w, c = jc
    mime = c.biblioteca.dados_do_arraste(item(c, "pilar"))
    QApplication.sendEvent(w.viewport, QDragEnterEvent(no_desenho(w), place_drag.ACTIONS, mime, Qt.LeftButton, Qt.NoModifier))
    assert w.viewport.active_tool.name == E.TIPOS["pilar"][0]
    place_drag.finished(Qt.IgnoreAction)
    assert w.viewport.active_tool.name != E.TIPOS["pilar"][0] and not any(E.dados(g) for g in w.viewport.scene.groups)


def test_a_ajuda_nao_se_arrasta(jc):
    _w, c = jc
    assert c.biblioteca.dados_do_arraste(item(c, "ajuda")) is None
