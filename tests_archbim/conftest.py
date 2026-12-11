# SPDX-License-Identifier: GPL-3.0-or-later
"""A janela de verdade, sem tela, para os testes que precisam dela (fixture ``app`` e ``abrir``)."""
import os
import sys
import tempfile

import pytest

_DADOS = tempfile.mkdtemp()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


@pytest.fixture(scope="session")
def app():
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    os.environ.update(APPDATA=_DADOS, LOCALAPPDATA=_DADOS, INGETRAZO_USER_LIBRARY=_DADOS)
    a = QApplication.instance() or QApplication(sys.argv[:1])
    a.setApplicationName("ArchBIMtestes")
    a.setOrganizationName("ArchBIMtestes")
    QSettings.setDefaultFormat(QSettings.IniFormat)
    for escopo in (QSettings.UserScope, QSettings.SystemScope):
        QSettings.setPath(QSettings.IniFormat, escopo, _DADOS)
    from core import i18n
    i18n.set_language("pt-BR")
    return a


def abrir_janela():
    from PySide6.QtWidgets import QApplication
    from archbim import casca
    from views.main_window import MainWindow
    w = MainWindow()
    w.resize(1300, 800)
    w.show()
    w.load_extensions()
    c = casca.montar(w)
    QApplication.processEvents()
    return w, c


def fechar_janela(w):
    from PySide6.QtWidgets import QApplication
    for doc in list(w._documents):
        doc.saved_content = doc.viewport.scene.content_version
    w._saved_version = w.viewport.scene.version
    w.close()
    QApplication.processEvents()
