# SPDX-License-Identifier: GPL-3.0-or-later
"""Revolver e novidades da 0.42 na janela de verdade, sem aparecer na tela.

Uso: python tests_archbim/revolver_tela.py pasta-das-capturas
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

from archbim import anotacao as AN, casca, chamadas_cota as CC, elementos as E, janela_info, janela_revolver as J, localizar, tempo  # noqa: E402
from core.dimension import Dimension  # noqa: E402
from views.main_window import MainWindow  # noqa: E402

SAIDA.mkdir(parents=True, exist_ok=True)
w = MainWindow()
w.setAttribute(Qt.WA_DontShowOnScreen)
w.resize(1366, 740)
w.show()
w.load_extensions()
c = casca.montar(w)
vp, s, h = w.viewport, w.viewport.scene, c.historia
for classe in (J.JanelaRevolver, localizar.JanelaLocalizar, tempo.JanelaTempo):
    antiga = classe.__init__

    def novo(self, *a, _antiga=antiga, **k):
        _antiga(self, *a, **k)
        self.setAttribute(Qt.WA_DontShowOnScreen)
    classe.__init__ = novo


def esperar(ms=500):
    laco = QEventLoop()
    QTimer.singleShot(ms, laco.quit)
    laco.exec()


def foto(nome, alvo=None):
    vp.update()
    esperar()
    (alvo.grab() if alvo is not None else vp.grabFramebuffer()).save(str(SAIDA / nome))


esperar(4000)                                              # os painéis acabam de se acomodar
c.tres_d()
for i, nome in enumerate(J.R.MODELOS):
    nos, fechado, proprios = J.R.MODELOS[nome]
    E.criar(s, h, "revolucao", ponto=[(i % 4) * 4.0, -(i // 4) * 4.0], perfil=nos, perfil_fechado=fechado, **proprios)
w._on_zoom_extents()
foto("rev_modelos.png")
s.groups.clear()
s.version += 1
c.revolver("pronto")
jan = c.janela_revolver
jan.usar_modelo("taça")
foto("rev_janela.png", jan)
f = vp.active_tool
f._clicar(vp, V(0, 0, 0))
print("menor altura da janela", jan.minimumSizeHint().height(), jan.size(), flush=True)
print("criado", [d["tipo"] for _g, d in E.todos(s)], jan.alvos, jan.isVisible())
w._on_zoom_extents()
for i in range(1, jan.paginas.count()):
    jan.paginas.setCurrentIndex(i)
    foto(f"rev_pagina{i}.png", jan.paginas)
jan.paginas.setCurrentIndex(0)
jan.widgets["angulo_giro"].setValue(250)
esperar(700)
jan.widgets["corpo_rev"].setCurrentIndex(1)
esperar(700)
foto("rev_editado.png")
foto("rev_janela2.png", jan)
# desenhar em pé, com a prévia de arame
jan.novo()
c.revolver("desenhar")
jan.plano.setCurrentText("em pé, ao longo de X")
jan.eixo.setCurrentText("vertical (um clique)")
f = vp.active_tool
f.normal = V(0, 1, 0)
f.pontos = [V(3, 0, 0), V(3.6, 0, 0), V(3.4, 0, 0.8), V(3.7, 0, 1.4)]
f.terminar_perfil()
f.cursor = V(2.8, 0, 0)
s.groups.clear()
s.version += 1
vp.camera.target, vp.camera.distance = V(2.8, 0, 0.7), 5.0
foto("rev_arame.png")
jan.reject()
# demais novidades
s.groups.clear()
s.selection.clear()
s.version += 1
for i, (acab, ver) in enumerate(((0.0, "completa"), (0.03, "completa"), (0.03, "só a estrutura"), (0.03, "só o acabamento"))):
    E.criar(s, h, "escada", pontos=[[0, i * 1.6], [1, i * 1.6]], altura=2.8, acabamento_piso=acab, mostrar_escada=ver)
c._visto = None
c.atualizar()
vp.camera.target, vp.camera.distance, vp.camera.yaw = V(2.4, 2.4, 1.2), 11.0, vp.camera.yaw - 1.0
foto("escadas.png")
s.groups.clear()
E.criar(s, h, "parede", pontos=[[0, 0], [6, 0]])
E.criar(s, h, "parede", pontos=[[6, 0], [6, 4]])
c.planta()
esperar()
d1, d2 = Dimension(V(0, 0, 0.1), V(6, 0, 0.1), V(0, -1.2, 0)), Dimension(V(0, 4, 0.1), V(6, 4, 0.1), V(0, 1.0, 0))
s.dimensions += [d1, d2]
h.execute(CC.MudarChamadas([d1], {"a": {**CC.PADRAO, "avanco": 0.3, "folga": 0.3, "tipo": "tracejada", "cor": "#c62828"},
                                  "b": {**CC.PADRAO, "comprimento": 0.4}}))
planta = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, -1.0]]
camada = AN.PREFIXO + c.barra_vistas.tabText(c.barra_vistas.currentIndex())
quadro = [AN.novo_grupo(s, "texto", [(0.3 + (i % 3) * 1.9, 3.3 - (i // 3) * 0.9, 1.4)], planta, 50, camada, texto=m.replace(" ", "|", 1),
                        moldura_texto=m) for i, m in enumerate(E.N.AD.MOLDURAS[4:])]
quadro += [AN.novo_grupo(s, "prego", [(0.5, 0.8, 1.4), (1.8, 0.8, 1.4)], planta, 50, camada),
           AN.novo_grupo(s, "quebra_canto", [(2.5, 0.6, 1.4), (4.5, 0.6, 1.4), (4.5, 1.6, 1.4)], planta, 50, camada)]
AN.inserir(s, h, quadro)
w._on_zoom_extents()
vp.camera.distance *= 1.6
vp.camera.ortho_scale = getattr(vp.camera, "ortho_scale", 1.0) * 1.0
foto("planta.png")
foto("chamadas.png", CC.DialogoChamadas(w, s, [d1]))
j = c.localizar()
j.tipo.setCurrentIndex(j.tipo.findData("parede"))
j.criterio("Rotação da parede (°)", "=", "90")
j.criterio("Área das janelas (m²)", "<", "2")
foto("localizar.png", j)
prefs = casca.AM.ler(s)
info = janela_info.InfoDoProjeto({**prefs["info"], "nome": "Casa", "Alvará": "123/2026"}, [*prefs["grupos_info"], ["Prefeitura", ["Alvará"]]])
info.resize(560, 420)
foto("info.png", info)
foto("tempo.png", c.controle_de_tempo())
foto("janela.png", w)
print("pronto")
os._exit(0)
