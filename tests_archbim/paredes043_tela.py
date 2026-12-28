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

# materiais, montagem e colunas
from archbim import montagem as MO  # noqa: E402
for g, _d in list(E.todos(s)):
    if g in s.groups:
        E.apagar(s, h, g)
c.painel_de_materiais()
c.dock_materiais.setFloating(True)
c.dock_materiais.resize(380, 640)
esperar()
c.dock_materiais.grab().save(str(SAIDA / "materiais.png"))
c.dock_materiais.hide()
g = E.criar(s, h, "parede", pontos=[[0, 0], [0, 4]], altura=3.0)
outra = E.criar(s, h, "parede", pontos=[[0, 4], [5, 4]], altura=3.0)
s.selection.clear()
s.selection.update((g, outra))
c.atualizar()
c.editar_montagem()
j = c.janela_montagem
j.estrutura.setCurrentText("composta")
j._do_modelo("externa com isolamento 25")
j.inserir_saliencia("saliência")
j._perfil(j.saliencias[0], "clássico 15 cm")
j.inserir_saliencia("friso")
j.saliencias[1].update(distancia=2.0, altura=0.05, profundidade=0.02)
j._mostrar()
j.setAttribute(Qt.WA_DontShowOnScreen)
j.abas.setCurrentIndex(0)
esperar()
j.grab().save(str(SAIDA / "montagem.png"))
j.abas.setCurrentIndex(2)
esperar()
j.grab().save(str(SAIDA / "montagem_saliencias.png"))
j.aplicar()
j.estrutura.setCurrentText("perfil complexo")
j._contorno_de("com capa no topo")
j.abas.setCurrentIndex(1)
esperar()
j.grab().save(str(SAIDA / "montagem_contorno.png"))
j.hide()
E.inserir_vao(s, h, "janela", E.por_id(s, E.dados(outra)["id"]), V(2.5, 4, 1))
for i, nome in enumerate(E.G.ENCAIXES):
    E.criar(s, h, "pilar", ponto=[7 + i % 3, 1 + i // 3], largura=0.3, profundidade=0.5, encaixe=nome)
s.selection.clear()
c.tres_d()
w._on_zoom_extents()
foto("montagem_3d.png")
vp.camera.yaw += 3.0
w._on_zoom_extents()
foto("montagem_fora.png")
c.planta()
foto("montagem_planta.png")
c.ferramenta("pilar")
esperar()
c.criacao_rolagem.grab().save(str(SAIDA / "barra_pilar.png"))
vp.set_active_tool(None)
