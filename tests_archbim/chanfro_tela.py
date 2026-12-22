# SPDX-License-Identifier: GPL-3.0-or-later
"""Chanfrar e bolear na janela de verdade, sem aparecer na tela.

Uso: python tests_archbim/chanfro_tela.py pasta-das-capturas
"""
import os
import sys
import tempfile
from pathlib import Path

SAIDA = Path(sys.argv[1]).resolve()
tmp = tempfile.mkdtemp()
os.environ.update(APPDATA=tmp, LOCALAPPDATA=tmp, INGETRAZO_USER_LIBRARY=tmp)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEventLoop, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QVector3D as V  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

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

from archbim import casca, chanfro as C, elementos as E  # noqa: E402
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


p = E.criar(s, h, "pilar", ponto=[1, 1], largura=0.6, profundidade=0.6, altura=1.2)
q = E.criar(s, h, "pilar", ponto=[2.4, 1], largura=0.6, profundidade=0.6, altura=1.2)
a = E.criar(s, h, "parede", pontos=[[0, 3], [3.5, 3]], espessura=0.3, altura=1.2)
b = E.criar(s, h, "parede", pontos=[[3.5, 3], [3.5, 0]], espessura=0.3, altura=1.2)
linhas = [s.mesh.add_edge(V(*m, 0), V(*n, 0)) for m, n in (((-1.6, 0), (-0.4, 0)), ((-0.4, 0), (-0.4, 1.2)), ((-0.4, 1.2), (-1.6, 1.2)))]
c.tres_d()
w._on_zoom_extents()
c.chanfrar()
f = vp.active_tool
f.dialogo.setAttribute(Qt.WA_DontShowOnScreen)
f.dialogo.reto.setChecked(True)
f.dialogo.valor.setValue(120)
topo = [e for e in p.mesh.edges if e.a.z() > 1.1 and e.b.z() > 1.1]
for e in topo:
    f._por(p, p.mesh, [e])
f.recalcular()
foto("1-previa.png")
f.dialogo.grab().save(str(SAIDA / "2-dialogo-reto.png"))
f.aplicar()
f.dialogo.medida.setCurrentIndex(f.dialogo.medida.findData("angulo"))
f.dialogo.graus.setValue(60)
f.dialogo.grab().save(str(SAIDA / "3-dialogo-angulo.png"))
f.dialogo.curvo.setChecked(True)
f.dialogo.raio.setValue(100)
f.dialogo.segmentos.setValue(12)
for e in list(q.mesh.edges):
    if e.a.z() > 1.1 or e.b.z() > 1.1:
        f._por(q, q.mesh, [e])
for e in linhas:
    f._por(None, s.mesh, [e])
fora = max((e for e in b.mesh.edges if C.na_junta(e) and abs(e.a.z() - e.b.z()) > 1), key=lambda e: e.a.x() + e.a.y())
for g, m, e in f._conjunto(b, b.mesh, fora, False):
    f._por(g, m, [e])
f.recalcular()
print("erro:", f.erro or "nenhum")
f.dialogo.grab().save(str(SAIDA / "4-dialogo-curvo.png"))
f.aplicar()
foto("5-cortado.png")
f.dialogo.reject()
vp.camera.yaw += 3.14159
foto("6-outro-lado.png")
w.grab().save(str(SAIDA / "7-janela.png"))
os._exit(0)
