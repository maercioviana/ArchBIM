# SPDX-License-Identifier: GPL-3.0-or-later
"""Paredes, materiais, montagem, colunas e os comandos novos na janela de verdade, sem aparecer na tela.

Uso: python tests_archbim/paredes043_tela.py pasta-das-capturas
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

from archbim import casca, elementos as E, ferramentas as F  # noqa: E402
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


def desenhar(metodo, pontos, **p):
    c.parametros["parede"].update(metodo=metodo, altura=2.8, espessura=0.2, **p)
    c.ferramenta("parede")
    t = vp.active_tool
    for q in pontos:
        t._ponto(vp, q)
    if t.cliques == 0:
        t.terminar(vp)
    vp.set_active_tool(None)


# método geométrico
desenhar("curva: tangente", [(4, 0), (4, 1), (0, 4)])
desenhar("reta", [(4, 0), (4, -4)])
desenhar("reta", [(4, -4), (0, -4)])
desenhar("trapezoidal", [(0, 4), (-4, 4)], espessura_fim=0.6)
desenhar("contorno", [(-4, 0), (-2, 0), (-2, .4), (-3, 1), (-4, .8)])
desenhar("curva: centro e raio", [(-3, -3), (-1.5, -3), (-1.5, -3)])
curva = next(g for g, d in E.todos(s) if d.get("forma_planta") == "curva" and not d["fechada"])
E.inserir_vao(s, h, "porta", curva, V(2.83, 2.83, 0))
curva = E.por_id(s, E.dados(curva)["id"])
E.inserir_vao(s, h, "janela", curva, V(3.9, 1.0, 1.2))
c.tres_d()
w._on_zoom_extents()
foto("formas.png")
c.parametros["parede"]["metodo"] = "curva: três pontos"
c.ferramenta("parede")
esperar()
c.criacao_rolagem.grab().save(str(SAIDA / "barra.png"))
vp.set_active_tool(None)
c.planta()
foto("formas_planta.png")
