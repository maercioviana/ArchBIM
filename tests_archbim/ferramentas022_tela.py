# SPDX-License-Identifier: GPL-3.0-or-later
"""Corte 3D, capturar/aplicar parâmetros, régua e guias na janela de verdade.

Uso: python tests_archbim/ferramentas022_tela.py pasta-das-capturas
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

from archbim import casca, cortes3d as C3, elementos as E, regua as R  # noqa: E402
from core.section import cut_planes  # noqa: E402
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


def paredes():
    return [(g, d) for g, d in E.todos(cena) if d["tipo"] == "parede"]


c.ferramenta("parede")
clicar(0, 0)
clicar(6, 0)
vp.active_tool.terminar(vp)
c.parametros["parede"]["espessura"] = 0.30
c.parametros["parede"]["altura"] = 2.2
clicar(0, 4)
clicar(6, 4)
vp.active_tool.terminar(vp)
c.parametros["parede"].clear()
w._activate_tool("select")

# ---- capturar com Alt+clique e aplicar com Ctrl+Alt+clique -------------------
c.planta()
w._on_zoom_extents()
vp.camera.distance *= 1.5
esperar(500)
grossa = pixel(V(3, 4, 1.2))
fina = pixel(V(3, 0, 1.2))
QTest.mouseClick(vp, Qt.LeftButton, Qt.AltModifier, grossa)
esperar(500)
assert c.capturado == "parede" and abs(c.parametros["parede"]["espessura"] - 0.30) < 1e-9, c.parametros["parede"]
assert getattr(vp.active_tool, "tipo", None) == "parede"              # a ferramenta fica pronta para desenhar
fina = pixel(V(3, 0, 1.2))                            # a barra muda de altura e a vista se desloca
QTest.mouseClick(vp, Qt.LeftButton, Qt.AltModifier | Qt.ControlModifier, fina)
esperar(600)
assert sorted(d["espessura"] for _, d in paredes()) == [0.30, 0.30], ([d["espessura"] for _, d in paredes()], avisos)
assert sorted(d["altura"] for _, d in paredes()) == [2.2, 2.2]
assert sorted(d["pontos"][0][1] for _, d in paredes()) == [0, 4]      # o traçado não muda
c.historia.undo()
assert sorted(d["espessura"] for _, d in paredes()) == [0.15, 0.30]
# as ferramentas de um clique
w._activate_tool("select")
cena.selection.clear()
c._visto = None
c.atualizar()
c.botoes["injetar"].trigger()
esperar(400)
fina = pixel(V(3, 0, 1.2))
QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, fina)
esperar(500)
assert sorted(d["espessura"] for _, d in paredes()) == [0.30, 0.30], avisos

# ---- régua e guias ----------------------------------------------------------
w._activate_tool("select")
cena.selection.clear()
esperar(300)
assert c.regua.ativa and c.regua.margem() == R.LARGURA
foto("regua_planta_m.png")
alvo = pixel(V(2, 2, 0))
arrastar(QPoint(alvo.x(), 8), alvo)                  # da régua de cima: guia deitada
assert len(cena.guides) == 1, cena.guides
g = cena.guides[0]
assert abs(g.point.y() - 2) < 0.06 and abs(g.direction.x()) > 0.999, (g.point, g.direction)
arrastar(QPoint(8, alvo.y()), pixel(V(1, 2, 0)))     # da régua da esquerda: guia em pé
assert len(cena.guides) == 2 and abs(cena.guides[1].point.x() - 1) < 0.06 and abs(cena.guides[1].direction.y()) > 0.999
c.regua.definir(unidade="cm")
foto("regua_planta_cm.png")
# mover uma guia e devolvê-la à régua
arrastar(pixel(V(4, 2, 0)), pixel(V(4, 3, 0)))
assert abs(cena.guides[0].point.y() - 3) < 0.06, cena.guides[0].point
destino = pixel(V(4, 3, 0))
arrastar(destino, QPoint(destino.x(), 5))
assert len(cena.guides) == 1, [x.point for x in cena.guides]
c.historia.undo()
assert len(cena.guides) == 2

# ---- guias temporárias ao parar sobre um ponto, desenhando ------------------
c.ferramenta("parede")
esperar(300)
n = len(cena.guides)
canto = pixel(V(6, 0, 0))
mover(canto + QPoint(30, 30))
mover(canto)
esperar(1200)
assert len(cena.guides) == n + 2, (len(cena.guides), vp.last_snap)
foto("guias_temporarias.png")
w._activate_tool("select")
esperar(600)
assert len(cena.guides) == n, len(cena.guides)

c.abrir_elevacao("S")
esperar(600)
c.regua.definir(unidade="m")
foto("regua_elevacao.png")
c.tres_d()
esperar(300)
assert c.regua.margem() == 0                          # em perspectiva não há régua

# ---- corte 3D ---------------------------------------------------------------
w._on_zoom_extents()
cena.guides.clear()
antes = foto("corte3d_antes.png")
painel = c.cortes_3d()
c.marcar_corte3d(2)
esperar(200)
vp.camera.distance *= 1.0
clicar(3, -1, 0)
clicar(3, 5, 0)
clicar(5, 2, 0)                                       # some o lado de x > 3
esperar(500)
assert len(C3.listar(cena)) == 1 and len(cut_planes(cena)) == 1, avisos
p = cut_planes(cena)[0]
assert p.side(V(5, 2, 0)) > 0 > p.side(V(1, 2, 0))
painel.eixo(2)                                        # e metade de cima
esperar(500)
assert len(cut_planes(cena)) == 2
um = foto("corte3d_dois.png")
assert um != antes
spin = painel.findChild(QDoubleSpinBox, "inc_2")
spin.setValue(45.0)
esperar(500)
assert abs(C3.listar(cena)[1]["inc"] - 45) < 1e-6
foto("corte3d_obliquo.png")
painel.grab().save(str(SAIDA / "corte3d_painel.png"))
c.planta()
assert all(x.uid > 0 for x in cut_planes(cena))        # a planta ignora os cortes 3D
c.tres_d()
assert len([x for x in cut_planes(cena) if x.uid < 0]) == 2
w.grab().save(str(SAIDA / "janela022.png"))
painel.close()
assert not avisos, avisos
print("OK", flush=True)
w.close()
