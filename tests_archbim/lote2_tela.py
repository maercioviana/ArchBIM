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


for chave in ("massa", "subregiao", "divisa"):
    assert chave in c.botoes, chave

# terreno em rampa (planta: a cota de cada ponto vem da barra)
c.planta()
esperar(400)
c.ferramenta("malha")
for (x, y), cota in zip(((0, 0), (20, 0), (20, 14), (0, 14)), (0.0, 0.0, 2.0, 2.0)):
    c.parametros["malha"]["cota_ponto"] = cota
    clicar(x, y)
c.parametros["malha"]["cota_ponto"] = 0.0
vp.active_tool.terminar(vp)
assert len(grupos("malha")) == 1, avisos

# subregião sobre o terreno
c.ferramenta("subregiao")
c.parametros["subregiao"].update(camada="areia")
for p in ((3, 3), (10, 3), (10, 9), (3, 9)):
    clicar(*p)
vp.active_tool.terminar(vp)
sub = grupos("subregiao")
assert len(sub) == 1 and E.dados(sub[0])["relevo"] is not None, avisos

# divisa: clicar no 1º ponto fecha
c.ferramenta("divisa")
c.parametros["divisa"].update(recuo=2.0)
for p in ((-4, -4), (24, -4), (24, 18), (-4, 18)):
    clicar(*p)
clicar(-4, -4)
div = grupos("divisa")
assert len(div) == 1 and E.dados(div[0])["fechada"] and E.dados(div[0])["area_m2"] == 28 * 22, (E.dados(div[0]), avisos)

# massa
c.ferramenta("massa")
c.parametros["massa"].update(altura=9.0, andares=3)
for p in ((12, 4), (18, 4), (18, 10), (12, 10)):
    clicar(*p)
vp.active_tool.terminar(vp)
assert len(grupos("massa")) == 1, avisos

c.historia.undo()
assert not grupos("massa")
c.historia.redo()
cena.selection.clear()
w._activate_tool("select")
c.tres_d()
w._on_zoom_extents()
vp.camera.yaw, vp.camera.pitch = math.radians(35), math.radians(32)
foto("lote2.png")
w.grab().save(str(SAIDA / "janela_lote2.png"))
assert not avisos, avisos
print("OK", flush=True)
w.close()
