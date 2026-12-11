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


for chave in ("estacionamento", "mod_matriz", "mod_espelhar", "mod_alinhar", "mod_aparar", "mod_dividir"):
    assert chave in c.botoes, chave

# linhas de estacionamento, com o ângulo e uma vaga PCD vindos da barra
c.planta()
esperar(400)
c.ferramenta("estacionamento")
c.parametros["estacionamento"].update(angulo_vaga=60.0, pcd=1)
clicar(0, 0)
clicar(15, 0)
est = grupos("estacionamento")
assert len(est) == 1 and E.dados(est[0])["angulo_vaga"] == 60.0, avisos

# duas paredes que não se encontram: aparar para o canto pelo botão
c.ferramenta("parede")
for p in ((0, 8), (6, 8)):
    clicar(*p)
vp.active_tool.terminar(vp)
for p in ((9, 4), (9, 14)):
    clicar(*p)
vp.active_tool.terminar(vp)
paredes = grupos("parede")
assert len(paredes) == 2
w._activate_tool("select")
cena.selection.clear()
cena.selection.update(paredes)
c.botoes["mod_aparar"].trigger()
esperar(500)
from archbim import modificar as MD
fins = sorted(tuple(round(v, 3) for v in p) for g in grupos("parede") for p in MD._mundo(g)["pontos"])
assert (9.0, 8.0) in fins, (fins, avisos)

# matriz linear pelo botão: o diálogo é trocado por respostas prontas
respostas = []
c._perguntar = lambda titulo, campos: respostas.pop(0)
respostas.append({"modo": "linear", "copias": 2, "distancia": 0.0, "angulo": 0.0, "raios": 4, "girar": True,
                  "giro": 0.0, "dx": 0.0, "dy": 8.0, "dz": 0.0})
cena.selection.clear()
cena.selection.update(est)
c.botoes["mod_matriz"].trigger()
esperar(500)
assert len(grupos("estacionamento")) == 3, avisos

# espelhar a fileira de baixo em torno do eixo x (sem manter o original)
respostas.append({"eixo": "horizontal", "ang": 0.0, "x": 0.0, "y": -2.0, "copiar": True})
cena.selection.clear()
cena.selection.update(est)
c.botoes["mod_espelhar"].trigger()
esperar(500)
assert len(grupos("estacionamento")) == 4, avisos

cena.selection.clear()
w._activate_tool("select")
c.tres_d()
w._on_zoom_extents()
vp.camera.yaw, vp.camera.pitch = math.radians(20), math.radians(55)
foto("lote3.png")
assert not avisos, avisos
print("OK", flush=True)
w.close()
