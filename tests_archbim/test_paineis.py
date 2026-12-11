# SPDX-License-Identifier: GPL-3.0-or-later
"""Painéis acopláveis: flutuam, mudam de borda e a arrumação volta ao reabrir, por ambiente."""
import os
import sys
import tempfile

import pytest

_DADOS = tempfile.mkdtemp()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QDockWidget, QTabBar, QTabWidget  # noqa: E402


@pytest.fixture(scope="module")
def app():
    os.environ.update(APPDATA=_DADOS, LOCALAPPDATA=_DADOS, INGETRAZO_USER_LIBRARY=_DADOS)
    a = QApplication.instance() or QApplication(sys.argv[:1])
    a.setApplicationName("ArchBIMpaineis")
    a.setOrganizationName("ArchBIMpaineis")
    QSettings.setDefaultFormat(QSettings.IniFormat)
    for escopo in (QSettings.UserScope, QSettings.SystemScope):
        QSettings.setPath(QSettings.IniFormat, escopo, _DADOS)
    from core import i18n
    i18n.set_language("pt-BR")
    return a


def _janela():
    from archbim import casca
    from views.main_window import MainWindow
    w = MainWindow()
    w.resize(1300, 800)
    w.show()
    w.load_extensions()
    c = casca.montar(w)
    QApplication.processEvents()
    return w, c


def _fechar(w):
    for doc in list(w._documents):
        doc.saved_content = doc.viewport.scene.content_version
    w._saved_version = w.viewport.scene.version
    w.close()
    QApplication.processEvents()


def _dock(w, nome):
    return w.findChild(QDockWidget, nome)


def test_paineis_flutuam_mudam_de_borda_e_voltam_ao_reabrir(app):
    w, c = _janela()
    assert isinstance(c.abas_navegador, QTabWidget) and isinstance(c.barra_vistas, QTabBar)
    for nome in ("ab_ferramentas", "ab_navegador", "ab_biblioteca", "ab_reforma", "tray_properties", "tray_layers",
                 "tray_bim"):
        d = _dock(w, nome)
        assert d.features() & QDockWidget.DockWidgetFloatable, nome
        assert d.features() & QDockWidget.DockWidgetMovable, nome
        assert d.allowedAreas() == Qt.AllDockWidgetAreas, nome
    nomes = [d.objectName() for d in w.findChildren(QDockWidget)]
    assert len(nomes) == len(set(nomes))
    w.addDockWidget(Qt.LeftDockWidgetArea, _dock(w, "ab_biblioteca"))
    _dock(w, "ab_reforma").setFloating(True)
    QApplication.processEvents()
    _fechar(w)

    w, c = _janela()
    assert w.dockWidgetArea(_dock(w, "ab_biblioteca")) == Qt.LeftDockWidgetArea
    assert _dock(w, "ab_reforma").isFloating()
    assert _dock(w, "tray_properties").features() & QDockWidget.DockWidgetFloatable

    c.layout_padrao()
    QApplication.processEvents()
    assert w.dockWidgetArea(_dock(w, "ab_biblioteca")) == Qt.RightDockWidgetArea
    assert not _dock(w, "ab_reforma").isFloating()
    assert c.acao_layout_padrao.text() == "Restaurar layout padrão dos painéis"
    _fechar(w)


def test_cada_ambiente_lembra_a_sua_arrumacao(app):
    w, c = _janela()
    c.layout_padrao()
    c.salvar_ambiente("Padrão")
    w.addDockWidget(Qt.LeftDockWidgetArea, _dock(w, "ab_navegador"))
    c.salvar_ambiente("Planta")
    c.aplicar_ambiente("Padrão")
    QApplication.processEvents()
    assert w.dockWidgetArea(_dock(w, "ab_navegador")) == Qt.RightDockWidgetArea
    c.aplicar_ambiente("Planta")
    QApplication.processEvents()
    assert w.dockWidgetArea(_dock(w, "ab_navegador")) == Qt.LeftDockWidgetArea
    c.aplicar_ambiente("Padrão")
    _fechar(w)


def test_planta_de_forro_pelo_navegador(app):
    import math
    from archbim import elementos as E
    w, c = _janela()
    s, h = c.cena, c.historia
    E.novo_pavimento(s, h, "Superior", 3.0, 3.0)
    E.ativar_pavimento(s, h, 1)
    E.criar(s, h, "laje", pontos=[[0, 0], [4, 0], [4, 4], [0, 4]])
    E.ativar_pavimento(s, h, 0)
    E.criar(s, h, "parede", pontos=[[0, 0], [4, 0], [4, 4]])
    c._visto = None
    c.atualizar()
    ramo = next(c.navegador.topLevelItem(i) for i in range(c.navegador.topLevelItemCount())
                if c.navegador.topLevelItem(i).text(0) == "Plantas de forro")
    assert [ramo.child(i).text(0) for i in range(ramo.childCount())] == ["Superior", "Térreo"]
    c._navegar(ramo.child(1))
    QApplication.processEvents()
    ativo = s.active_section()
    assert ativo.name == "Forro ArchBIM" and ativo.normal.z() < 0
    assert ativo.point.z() == pytest.approx(3.0 - 0.12 - 0.02)
    cam = w.viewport.camera
    assert cam.pitch == pytest.approx(-math.pi / 2) and not cam.perspective
    assert c.barra_vistas.tabText(c.barra_vistas.currentIndex()) == "Forro · Térreo"
    c._visto = None
    c.atualizar()
    cortes_ = next(c.navegador.topLevelItem(i) for i in range(c.navegador.topLevelItemCount())
                   if c.navegador.topLevelItem(i).text(0) == "Cortes")
    assert cortes_.childCount() == 0                              # o plano do forro não é um corte
    c.tres_d()
    assert s.active_section() is None or s.active_section().name != "Forro ArchBIM"
    _fechar(w)
