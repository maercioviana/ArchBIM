# SPDX-License-Identifier: GPL-3.0-or-later
"""Cotas de base e topo na janela de verdade: elevação, planta, 3D e corte; clicar, arrastar e barra.

Uso: python tests_archbim/cotas_tela.py pasta-das-capturas
"""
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
from PySide6.QtWidgets import QApplication, QComboBox, QDoubleSpinBox, QInputDialog, QMessageBox  # noqa: E402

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
avisos, perguntas, resposta = [], [], [(0.0, False)]
QMessageBox.warning = lambda *a, **k: avisos.append(a[2])
QMessageBox.question = lambda *a, **k: QMessageBox.Discard
QMessageBox.exec = lambda self: QMessageBox.Discard
QInputDialog.getDouble = lambda *a, **k: (perguntas.append(a[2]), resposta[0])[1]

from archbim import casca, cotas as C, elementos as E  # noqa: E402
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


def um(tipo):
    return next(g for g, d in E.todos(cena) if d["tipo"] == tipo)


def pintar():
    vp.update()
    esperar(700)


def foto(nome):
    pintar()
    vp.grabFramebuffer().save(str(SAIDA / nome))


def selecionar(tipo):
    cena.selection.clear()
    cena.selection.add(um(tipo))
    cena.version += 1
    c.atualizar()
    pintar()


def alvo(qual):
    pintar()
    caixa = next(a for a in reversed(vp._archbim_alvos) if a[1] == qual)[0]
    return caixa, caixa.center().toPoint()


def clicar_cota(qual, valor):
    resposta[0] = (valor, True)
    QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, alvo(qual)[1])
    esperar(500)


def arrastar(qual, metros):
    pintar()
    item = next(a for a in reversed(vp._archbim_alvos) if a[1] == qual)
    x, y, z = item[3]
    por_metro = vp._world_to_pixel(V(x, y, z))[1] - vp._world_to_pixel(V(x, y, z + 1))[1]
    de = item[0].center().toPoint()
    ate = QPoint(de.x(), round(de.y() - metros * por_metro))
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, de)
    p = QPointF(ate)
    app.sendEvent(vp, QMouseEvent(QEvent.MouseMove, p, vp.mapToGlobal(p), Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
    foto("cotas_arrastando.png")
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, ate)
    esperar(600)


def faixa(tipo):
    return tuple(round(v, 3) for v in C.cotas(um(tipo)))


c.ferramenta("parede")
for p in ((0, 0), (6, 0), (6, 4), (0, 4)):
    clicar(*p)
vp.active_tool.terminar(vp, True)
c.ferramenta("janela")
clicar(4.5, -0.07, 1.6)
w._activate_tool("select")

# elevação: clicar na cota e digitar
c.abrir_elevacao("S")
esperar(600)
selecionar("janela")
assert faixa("janela") == (1.1, 2.1)
foto("cotas_elevacao.png")
clicar_cota("base", 0.9)
assert faixa("janela") == (0.9, 1.9) and perguntas, (faixa("janela"), perguntas, avisos)
clicar_cota("topo", 2.3)
assert faixa("janela") == (0.9, 2.3), faixa("janela")
# cancelar não muda nada
resposta[0] = (5.0, False)
QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, alvo("topo")[1])
esperar(400)
assert faixa("janela") == (0.9, 2.3)

# arrastar o topo e depois a base
n = len(perguntas)
arrastar("topo", -0.2)
assert abs(faixa("janela")[1] - 2.1) < 0.02 and len(perguntas) == n, (faixa("janela"), avisos)
arrastar("base", 0.2)
assert abs(faixa("janela")[0] - 1.1) < 0.02, (faixa("janela"), avisos)

# a barra de edição, ao zero e ao pavimento
campo = {s.objectName(): s for s in c.barra_edicao.findChildren(QDoubleSpinBox) if s.objectName()}
assert abs(campo["cota_base"].value() - faixa("janela")[0]) < 1e-3
campo["cota_base"].setValue(1.0)
c.aplicar()
esperar(500)
assert abs(faixa("janela")[0] - 1.0) < 2e-3, (faixa("janela"), avisos)
w.grab().save(str(SAIDA / "cotas_barra.png"))

# planta: base e topo da parede, digitando
c.planta()
w._on_zoom_extents()
selecionar("parede")
foto("cotas_planta.png")
clicar_cota("topo", 3.5)
assert faixa("parede") == (0.0, 3.5), (faixa("parede"), avisos)

# 3D
c.tres_d()
w._on_zoom_extents()
selecionar("parede")
foto("cotas_3d.png")
clicar_cota("base", 0.5)
assert faixa("parede") == (0.5, 4.0), (faixa("parede"), avisos)
assert abs(faixa("janela")[0] - 1.5) < 2e-3          # a janela vai junto

# segundo pavimento: valor relativo ao piso
E.novo_pavimento(cena, c.historia, "1º pavimento", 3.0, 3.0)
c.ferramenta("pilar")
clicar(9, 1, 3.0)
w._activate_tool("select")
c.abrir_elevacao("S")
esperar(600)
selecionar("pilar")
assert faixa("pilar") == (3.0, 6.0), faixa("pilar")
ref = c.barra_edicao.findChild(QComboBox, "cota_ref")
ref.setCurrentIndex(ref.findData("pavimento"))
esperar(500)
campo = {s.objectName(): s for s in c.barra_edicao.findChildren(QDoubleSpinBox) if s.objectName()}
assert abs(campo["cota_base"].value()) < 1e-3 and abs(campo["cota_topo"].value() - 3.0) < 1e-3
campo["cota_topo"].setValue(2.5)
c.aplicar()
esperar(500)
assert faixa("pilar") == (3.0, 5.5), (faixa("pilar"), avisos)
foto("cotas_pavimento.png")

# clicar no nível abre os pavimentos
abertos = []
c.pavimentos = lambda: abertos.append(True)
QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, alvo("nivel")[1])
esperar(400)
assert abertos

# desenhando, o clique em cima de uma cota é da ferramenta
selecionar("pilar")
ponto = alvo("topo")[1]
c.ferramenta("parede")
n = len(perguntas)
QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, ponto)
esperar(300)
assert len(perguntas) == n
vp.set_active_tool(None)

assert not avisos, avisos
print("OK", flush=True)
w.close()
