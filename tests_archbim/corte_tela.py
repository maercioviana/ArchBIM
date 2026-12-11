# SPDX-License-Identifier: GPL-3.0-or-later
"""Corte na janela de verdade: planta, 3D e elevação; ângulo digitado, setas, abrir, girar e excluir.

Uso: python tests_archbim/corte_tela.py pasta-das-capturas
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
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

import main as programa  # noqa: E402

programa._configure_surface_format()
app = QApplication([])
app.setApplicationName("ArchBIMteste")
app.setOrganizationName("ArchBIMteste")
QSettings.setDefaultFormat(QSettings.IniFormat)
from core import i18n  # noqa: E402
from views.theme import LIGHT, apply_theme, save_theme  # noqa: E402

save_theme(LIGHT)
apply_theme(app)
i18n.set_language("pt-BR")
avisos = []
QMessageBox.warning = lambda *a, **k: avisos.append(a[2])
QMessageBox.question = lambda *a, **k: QMessageBox.Discard
QMessageBox.exec = lambda self: QMessageBox.Discard

from archbim import casca, cortes as CT  # noqa: E402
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


def pairar(x, y, z=0.0):
    vp.active_tool.on_hover(ToolContext(vp, V(x, y, z), QPointF(0, 0), Qt.NoModifier, None))


def foto(nome):
    vp.update()
    esperar(900)
    vp.grabFramebuffer().save(str(SAIDA / nome))


def botao_corte():
    c.botoes["corte"].trigger()
    esperar(200)
    assert isinstance(vp.active_tool, CT.Corte), vp.active_tool


def ultimo():
    return CT.cortes(cena)[-1]


c.ferramenta("parede")
for p in ((0, 0), (6, 0), (6, 4), (0, 4)):
    clicar(*p)
vp.active_tool.terminar(vp, True)
c.ferramenta("janela")
clicar(4.5, -0.07, 1.6)

# planta: ângulo livre por dois cliques; a vista continua sendo a planta
c.planta()
w._on_zoom_extents()
vp.camera.distance *= 1.3
planta = cena.active_section()
botao_corte()
clicar(0.5, 0.5)
clicar(3.5, 2.232)                       # 30 graus
pairar(1, 3)
foto("corte_marcando.png")
clicar(1, 3)
esperar(300)
assert abs(CT.angulo(ultimo()) - 30) < 0.1, CT.angulo(ultimo())
assert cena.active_section() is planta and abs(vp.camera.pitch - 1.5708) < 0.01
assert not isinstance(vp.active_tool, CT.Corte)

# seta → : ao longo de X; seta ← : ao longo de Y
botao_corte()
vp.setFocus()
QTest.keyClick(vp, Qt.Key_Right)
clicar(1, 2)
clicar(1, 3)
assert CT.angulo(ultimo()) < 1e-3, (CT.angulo(ultimo()), avisos)
botao_corte()
QTest.keyClick(vp, Qt.Key_Left)
clicar(3, 1)
clicar(5, 1)
assert abs(CT.angulo(ultimo()) - 90) < 1e-3, CT.angulo(ultimo())

# ângulo digitado depois do 1º ponto
botao_corte()
vp.setFocus()
clicar(2, 2)
QTest.keyClicks(vp, "135")
QTest.keyClick(vp, Qt.Key_Return)
esperar(200)
clicar(5, 4)
assert abs(CT.angulo(ultimo()) - 135) < 1e-3, CT.angulo(ultimo())
assert len(CT.cortes(cena)) == 4 and cena.active_section() is planta
foto("corte_planta.png")

# abrir pelo navegador: de frente para o plano, em qualquer ângulo
ramo = next(c.navegador.topLevelItem(i) for i in range(c.navegador.topLevelItemCount())
            if c.navegador.topLevelItem(i).text(0) == "Cortes")
nomes = [ramo.child(i).text(0) for i in range(ramo.childCount())]
assert nomes == ["Corte A-A  (30°)", "Corte B-B  (0°)", "Corte C-C  (90°)", "Corte D-D  (135°)"], nomes
c._navegar(ramo.child(0))
esperar(700)
a = CT.cortes(cena)[0]
assert cena.active_section() is a and not vp.camera.perspective and abs(vp.camera.pitch) < 1e-6
assert abs(vp.camera.yaw - CT.guinada(a)) < 1e-6
foto("corte_a_de_frente.png")

# girar o corte aberto pela janela do menu
d = c.ajustar_corte()
esperar(300)
d.graus.setValue(60.0)
d.grab().save(str(SAIDA / "corte_ajuste.png"))
d.accept()
esperar(700)
assert abs(CT.angulo(a) - 60) < 1e-3 and abs(vp.camera.yaw - CT.guinada(a)) < 1e-6, CT.angulo(a)

# no 3D o corte marcado aparece cortando na hora
c.tres_d()
assert cena.active_section() is None
w._on_zoom_extents()
n = len(CT.cortes(cena))
botao_corte()
clicar(3, 2)
clicar(3, 3)                             # ao longo de Y
clicar(0.5, 2)                           # olhando para -X
esperar(500)
assert len(CT.cortes(cena)) == n + 1 and cena.active_section() is ultimo(), avisos
assert abs(CT.angulo(ultimo()) - 90) < 1e-3
foto("corte_3d.png")

# na elevação, um clique põe o corte perpendicular à tela e a vista não muda
c.abrir_elevacao("S")
esperar(600)
assert cena.active_section() is None
botao_corte()
clicar(2.0, 0.0, 1.0)
clicar(3.5, 0.0, 1.0)
esperar(400)
assert abs(CT.angulo(ultimo()) - 90) < 1e-3 and cena.active_section() is None, (CT.angulo(ultimo()), avisos)
assert abs(ultimo().point.x() - 2.0) < 1e-3 and (-ultimo().normal).x() > 0.99
assert abs(vp.camera.pitch) < 1e-6
foto("corte_na_elevacao.png")

# desfazer e excluir
n = len(CT.cortes(cena))
c.historia.undo()
assert len(CT.cortes(cena)) == n - 1
c.abrir_corte(ultimo())
c.excluir_corte()
assert len(CT.cortes(cena)) == n - 2 and not avisos, avisos
w.grab().save(str(SAIDA / "corte_janela.png"))
print("OK", flush=True)
w.close()
