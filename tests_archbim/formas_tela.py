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


def tipos():
    return [d["tipo"] for _g, d in E.todos(cena)]


def grupos(tipo):
    return [g for g, d in E.todos(cena) if d["tipo"] == tipo]


# a paleta tem os botões novos
for chave in ("cortina", "janela_canto", "membrana", "malha", "morph", "solid_union", "solid_subtract",
              "solid_intersect", "solid_trim", "solid_split", "outer_shell"):
    assert chave in c.botoes, chave

# parede cortina: traçado em L
c.ferramenta("cortina")
for p in ((0, 0), (6, 0), (6, 4)):
    clicar(*p)
vp.active_tool.terminar(vp)
assert tipos() == ["cortina"], (tipos(), avisos)
cort = E.dados(grupos("cortina")[0])
assert cort["pontos"] == [[0, 0], [6, 0], [6, 4]] and not cort["fechada"]

# janela de canto: duas paredes que se encontram
c.ferramenta("parede")
for p in ((10, 0), (16, 0)):
    clicar(*p)
vp.active_tool.terminar(vp)
for p in ((16, 0), (16, 5)):
    clicar(*p)
vp.active_tool.terminar(vp)
c.ferramenta("janela_canto")
c.parametros["janela_canto"].update(largura=1.0, largura_b=1.4, peitoril=0.9)
clicar(15.6, 0, 1.2)
janelas = [E.dados(g) for g in grupos("janela")]
assert len(janelas) == 2 and sorted(j["largura"] for j in janelas) == [1.0, 1.4], (janelas, avisos)
c.historia.undo()
assert not grupos("janela")
c.historia.redo()
assert len(grupos("janela")) == 2

# membrana em abóbada
c.ferramenta("membrana")
c.parametros["membrana"].update(curvatura="abóbada", flecha=1.2)
for p in ((0, 8), (6, 8), (6, 12), (0, 12)):
    clicar(*p)
vp.active_tool.terminar(vp)
assert E.dados(grupos("membrana")[0])["curvatura"] == "abóbada", avisos

# malha: a cota de cada ponto vem da barra (na planta)
c.planta()
esperar(400)
c.ferramenta("malha")
for (x, y), cota in zip(((20, 0), (26, 0), (26, 6), (20, 6), (23, 3)), (0.0, 0.5, 1.0, 0.2, 2.0)):
    c.parametros["malha"]["cota_ponto"] = cota
    clicar(x, y)
c.parametros["malha"].update(camadas="solo 0.3; aterro 1.0; rocha", fundo=3.0, cota_ponto=0.0)
vp.active_tool.terminar(vp)
m = E.dados(grupos("malha")[0])
assert m["cotas"] == [0.0, 0.5, 1.0, 0.2, 2.0] and m["cotas_texto"] == "0; 0.5; 1; 0.2; 2", (m, avisos)
g = E.editar(cena, c.historia, grupos("malha")[0], cotas_texto="0; 0.5; 1; 0.2; 4")
assert max(v.position.z() for v in g.mesh.vertices) == 4.0

# morph: pirâmide truncada
c.ferramenta("morph")
c.parametros["morph"].update(altura=2.0, escala_topo=0.4, giro_topo=30.0)
for p in ((20, 10), (24, 10), (24, 14), (20, 14)):
    clicar(*p)
vp.active_tool.terminar(vp)
assert len(grupos("morph")) == 1, avisos

# operações com sólidos: dois morphs que se cruzam, subtração pela paleta
c.parametros["morph"].update(altura=1.0, escala_topo=1.0, giro_topo=0.0)
c.ferramenta("morph")
for p in ((22, 12), (27, 12), (27, 16), (22, 16)):
    clicar(*p)
vp.active_tool.terminar(vp)
dois = grupos("morph")
assert len(dois) == 2
antes = len(cena.groups)
w._activate_tool("select")
cena.selection.clear()
cena.selection.update(dois)
c.botoes["solid_union"].trigger()
esperar(800)
assert len(cena.groups) == antes - 1, (antes, len(cena.groups), avisos)
c.historia.undo()
assert len(cena.groups) == antes

# vista geral
cena.selection.clear()
w._activate_tool("select")
c.tres_d()
w._on_zoom_extents()
vp.camera.yaw, vp.camera.pitch = math.radians(40), math.radians(30)
foto("formas_livres.png")
w.grab().save(str(SAIDA / "janela_formas.png"))
assert not avisos, avisos
print("OK", flush=True)
w.close()
