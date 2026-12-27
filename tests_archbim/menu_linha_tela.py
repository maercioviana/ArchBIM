# SPDX-License-Identifier: GPL-3.0-or-later
"""Segurar o clique numa linha na janela de verdade, sem aparecer na tela.

Uso: python tests_archbim/menu_linha_tela.py pasta-das-capturas
"""
import os
import sys
import tempfile
from pathlib import Path

SAIDA = Path(sys.argv[1]).resolve()
tmp = tempfile.mkdtemp()
os.environ.update(APPDATA=tmp, LOCALAPPDATA=tmp, INGETRAZO_USER_LIBRARY=tmp)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEventLoop, QPointF, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QVector3D as V  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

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
QMessageBox.question = lambda *a, **k: QMessageBox.Discard
QMessageBox.exec = lambda self: QMessageBox.Discard

from archbim import casca, janela_linha as J, linha as L  # noqa: E402
from views.main_window import MainWindow  # noqa: E402

SAIDA.mkdir(parents=True, exist_ok=True)
w = MainWindow()
w.setAttribute(Qt.WA_DontShowOnScreen)
w.resize(1366, 740)
w.show()
w.load_extensions()
c = casca.montar(w)
vp, s, h = w.viewport, w.viewport.scene, c.historia


def esperar(ms=500):
    laco = QEventLoop()
    QTimer.singleShot(ms, laco.quit)
    laco.exec()


def foto(nome):
    vp.update()
    esperar()
    vp.grabFramebuffer().save(str(SAIDA / nome))


J.JanelaLinha.setAttribute = lambda self, *a: QDialog.setAttribute(self, Qt.WA_DontShowOnScreen)
ls = [s.mesh.add_edge(V(*a, 0), V(*b, 0)) for a, b in (((0, 0), (4, 0)), ((4, 0), (4, 3)), ((0, 5), (4, 5)))]
s.version += 1
c.tres_d()
w._on_zoom_extents()
w._activate_tool("select")
vp.camera.distance *= 1.3
esperar(5000)                                              # os painéis acabam de se acomodar e a vista muda de tamanho
x, y = vp._world_to_pixel(V(1, 0, 0))
p = QPointF(x, y).toPoint()
QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, p)
esperar(J.ESPERA + 200)
QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, p)
f = vp.active_tool
print("abriu:", type(f).__name__)


def ate(x, y):
    f.cursor = V(x, y, 0)


for modo, pontos, cursor in (("no", [], (1, -1.5)), ("curva", [], (2, -1.5)), ("tangente", [], (1, -1.5)), ("arrastar_copia", [], (1, 2)),
                             ("girar", [V(0, 0, 0), V(4, 0, 0)], (3, 3)), ("espelhar_copia", [V(-1, 1, 0)], (5, 2)), ("multiplicar", [V(1, .5, 0)], (1, 3))):
    J.JanelaMultiplicar.exec = lambda self: 1
    f.escolher(modo)
    f.pontos = pontos
    f._atualizar()
    ate(*cursor)
    foto(f"{modo}.png")
    f.dialogo.grab().save(str(SAIDA / f"caixa-{modo}.png"))
for tipo in L.TIPOS:
    d = J.JanelaMultiplicar(w, {**L.MULTIPLICAR, "tipo": tipo, "metodo": "dist"})
    d.ensurePolished()
    d.adjustSize()
    d.grab().save(str(SAIDA / f"multiplicar-{tipo}.png"))
os._exit(0)
