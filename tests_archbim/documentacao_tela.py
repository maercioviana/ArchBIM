# SPDX-License-Identifier: GPL-3.0-or-later
"""Parede cortina, janela de canto, membrana, malha, morph e operações com sólidos na janela de verdade.

Uso: python tests_archbim/ferramentas022_tela.py pasta-das-capturas
"""
import math
import os
import sys
import tempfile
from pathlib import Path

SAIDA = Path(sys.argv[1]).resolve()
tmp = tempfile.mkdtemp()
os.environ.update(APPDATA=tmp, LOCALAPPDATA=tmp, INGETRAZO_USER_LIBRARY=tmp)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEvent, QEventLoop, QPoint, QPointF, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QMouseEvent, QVector3D as V  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDoubleSpinBox, QMessageBox  # noqa: E402

import main as programa  # noqa: E402

programa._configure_surface_format()
app = QApplication([])
app.setApplicationName("ArchBIMteste")
app.setOrganizationName("ArchBIMteste")
QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, tmp)
from core import i18n  # noqa: E402
from views.theme import LIGHT, apply_theme, save_theme  # noqa: E402

save_theme(LIGHT)
apply_theme(app)
i18n.set_language("pt-BR")
avisos = []
QMessageBox.warning = lambda *a, **k: avisos.append(a[2])
QMessageBox.question = lambda *a, **k: QMessageBox.Discard
QMessageBox.exec = lambda self: QMessageBox.Discard

from archbim import casca, elementos as E  # noqa: E402
from tools.base import ToolContext  # noqa: E402
from views.main_window import MainWindow  # noqa: E402

SAIDA.mkdir(parents=True, exist_ok=True)
w = MainWindow()
w.resize(1366, 740)
w.show()
w.load_extensions()
c = casca.montar(w)
vp = w.viewport
cena = vp.scene


def esperar(ms=400):
    laco = QEventLoop()
    QTimer.singleShot(ms, laco.quit)
    laco.exec()


def clicar(x, y, z=0.0):
    ctx = ToolContext(vp, V(x, y, z), QPointF(0, 0), Qt.NoModifier, None)
    vp.active_tool.on_hover(ctx)
    vp.active_tool.on_click(ctx)


def foto(nome):
    vp.update()
    esperar(900)
    img = vp.grabFramebuffer()
    img.save(str(SAIDA / nome))
    return img


def pixel(p):
    q = vp._world_to_pixel(p)
    return QPoint(round(q[0]), round(q[1]))


def mover(ponto, botoes=Qt.NoButton):
    p = QPointF(ponto)
    app.sendEvent(vp, QMouseEvent(QEvent.MouseMove, p, vp.mapToGlobal(p), Qt.NoButton, botoes, Qt.NoModifier))


def arrastar(de, ate):
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, de)
    mover(ate, Qt.LeftButton)
    esperar(150)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, ate)
    esperar(300)


from archbim import documentacao as DOC
import os
import tempfile
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QTableWidget, QFileDialog

pasta = Path(tempfile.mkdtemp())
os.environ["USERPROFILE"] = str(pasta)
titulos = [a.text() for a in w.menuBar().actions()]
assert "Documentação" in titulos, titulos

c.planta()
esperar(300)
c.ferramenta("parede")
for p in ((0, 0), (6, 0), (6, 4), (0, 4)):
    clicar(*p)
clicar(0, 0)
c.ferramenta("ambiente")
clicar(3, 2)
esperar(200)
assert any(d["tipo"] == "ambiente" for _g, d in E.todos(cena)), avisos

lido = {}
def olhar():
    for d in QApplication.topLevelWidgets():
        if isinstance(d, QDialog) and d.isVisible() and hasattr(d, "tabela"):
            lido["linhas"] = d.tabela.rowCount()
            lido["col"] = d.tabela.horizontalHeaderItem(1).text()
            d.reject()
QTimer.singleShot(500, olhar)
c.lista("Ambientes")
assert lido.get("linhas") == 1 and lido["col"] == "Nome", lido

c.cotar_paredes()
assert len(cena.dimensions) >= 5, len(cena.dimensions)

c._perguntar = lambda titulo, campos: {"descricao": "Emissão inicial", "autor": "Teste"}
c.revisoes()
assert DOC.revisoes(cena)[0]["rev"] == "A"

QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: str(pasta / "pub"))
feitos = c.publicar()
nomes = [p.name for p in feitos]
assert any(n.endswith(".ifc") for n in nomes) and any("Ambientes.csv" in n for n in nomes), nomes
assert not avisos, avisos
print("OK", flush=True)
w.close()
