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


def grupos(tipo):
    return [g for g, d in E.todos(cena) if d["tipo"] == tipo]


for chave in ("trelica", "mod_trelica"):
    assert chave in c.botoes, chave

c.planta()
esperar(400)
c.ferramenta("trelica")
c.parametros["trelica"].update(sistema="Howe", silhueta="duas águas", altura=2.0, paineis=6)
clicar(0, 0)
clicar(12, 0)
tr = grupos("trelica")
assert len(tr) == 1 and E.dados(tr[0])["sistema"] == "Howe", avisos

# segunda treliça: paralela Warren, para comparar
c.parametros["trelica"].update(sistema="Warren com montantes", forma="paralela", altura=1.2, paineis=6)
c.ferramenta("trelica")
clicar(0, 5)
clicar(12, 5)
assert len(grupos("trelica")) == 2

# Editar treliça pelo botão: o diálogo é executado de verdade e fechado por um temporizador
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog, QTableWidget
from PySide6.QtCore import Qt


def preencher():
    d = next(x for x in QApplication.topLevelWidgets() if isinstance(x, QDialog) and x.isVisible())
    tabelas = d.findChildren(QTableWidget)
    barras = next(t for t in tabelas if t.columnCount() == 4)
    nos = next(t for t in tabelas if t.columnCount() == 5)
    barras.item(3, 3).setCheckState(Qt.Checked)
    nos.item(9, 4).setText("0.4")
    d.accept()


cena.selection.clear()
cena.selection.add(tr[0])
QTimer.singleShot(600, preencher)
c.botoes["mod_trelica"].trigger()
esperar(900)
nova = grupos("trelica")
editada = next(E.dados(g) for g in nova if E.dados(g)["sistema"] == "Howe")
assert editada["removidos"] == [3] and editada["nos"] == {"9": [0.0, 0.4]}, (editada, avisos)

cena.selection.clear()
w._activate_tool("select")
c.tres_d()
w._on_zoom_extents()
vp.camera.yaw, vp.camera.pitch = math.radians(25), math.radians(20)
foto("trelica.png")
assert not avisos, avisos
print("OK", flush=True)
w.close()
