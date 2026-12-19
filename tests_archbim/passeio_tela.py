# SPDX-License-Identifier: GPL-3.0-or-later
"""Abas Passeio e Modelagem 3D na janela de verdade: andar pela casa, sair, booleana viva, dobradiça.

Uso: python tests_archbim/passeio_tela.py pasta-das-capturas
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

from PySide6.QtTest import QTest  # noqa: E402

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

from archbim import casca, elementos as E  # noqa: E402
from views.main_window import MainWindow  # noqa: E402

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


from core import solids  # noqa: E402
from core.group import Group  # noqa: E402
from core.history import InsertGroupCommand  # noqa: E402
from core.mesh import Mesh  # noqa: E402

SAIDA.mkdir(parents=True, exist_ok=True)


def foto(nome):
    esperar(300)
    w.grab().save(str(SAIDA / f"{nome}.png"))
    vp.grabFramebuffer().save(str(SAIDA / f"{nome}_vista.png"))


def aba(nome):
    c.faixa.setCurrentIndex([c.faixa.tabText(i) for i in range(c.faixa.count())].index(nome))


def botao(aba_, rotulo):
    return next(a for a in c.menus_proprios[aba_].actions() if a.text() == rotulo)


def caixa(x, y, z, dx, dy, dz, nome):
    p = [V(x + i * dx, y + j * dy, z + k * dz) for k in (0, 1) for j in (0, 1) for i in (0, 1)]
    m = Mesh()
    for f in ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)):
        m.add_face([p[i] for i in f])
    g = Group(m, name=nome)
    c.historia.execute(InsertGroupCommand(g))
    return g


E.criar(cena, c.historia, "laje", pontos=[[-1, -1], [9, -1], [9, 7], [-1, 7]], z=-0.15, espessura=0.15)
parede = E.criar(cena, c.historia, "parede", pontos=[[0, 0], [8, 0], [8, 6], [0, 6]], fechada=True, altura=2.8)
E.inserir_vao(cena, c.historia, "porta", parede, V(4, 0, 0))
parede = next(g for g, d in E.todos(cena) if d["tipo"] == "parede")
c.planta()
foto("1_planta")
alvo, faca = caixa(11, 0, 0, 2, 2, 2, "Bloco"), caixa(12, -1, 0.5, 2, 2, 1, "Cortador")

# --- passeio, começando pela planta
aba("Passeio")
botao("Passeio", "Percorrer o modelo").trigger()
esperar(1200)
antes = cena.content_version                       # trocar da planta para o 3D já conta como mudança, como sempre
ext = next(o for o in __import__("gc").get_objects() if type(o).__name__ == "Walkthrough")
andar = ext.walk
assert ext.playing and vp.camera.perspective, "o passeio não começou"
foto("2_passeio")
p0 = andar.pos.copy()
QTest.keyPress(vp, Qt.Key_W)
esperar(1500)
QTest.keyRelease(vp, Qt.Key_W)
passo = float(((andar.pos - p0) ** 2).sum() ** 0.5)
print("andou (m):", round(passo, 2))
assert passo > 0.5, "não andou"
foto("3_andou")

# a porta do ArchBIM: fechada ela barra, F abre, ele atravessa, e ao sair tudo volta como estava
porta = next(g for g, d in E.todos(cena) if d["tipo"] == "porta")


def ate_a_porta():
    """Na frente da porta, do lado de fora, olhando para ela (a câmera vai atrás)."""
    andar.pos[:] = (4.0, -0.9, 0.0)
    andar.draw_z = 0.0
    andar.vz = 0.0
    andar.cam_yaw = andar.heading = 1.5707963
    esperar(500)


def tecla(k, ms):
    QTest.keyPress(vp, k)
    esperar(ms)
    QTest.keyRelease(vp, k)
    esperar(150)


malha, ext0 = porta.mesh, porta.ext
ate_a_porta()
tecla(Qt.Key_W, 1800)
print("porta fechada, parou em y =", round(float(andar.pos[1]), 2))
assert andar.pos[1] < 0.1, "atravessou a porta fechada"
ate_a_porta()
tecla(Qt.Key_F, 100)
assert E.dados(porta)["graus"] == 90, "F não abriu a porta"
foto("3b_porta_aberta")
tecla(Qt.Key_W, 1800)
print("porta aberta, chegou a y =", round(float(andar.pos[1]), 2))
assert andar.pos[1] > 0.6, "não passou pela porta aberta"
foto("3c_dentro")
ate_a_porta()
tecla(Qt.Key_F, 100)
assert E.dados(porta)["graus"] == 0, "F não fechou a porta"
tecla(Qt.Key_F, 100)                              # sai com ela aberta: tem de voltar fechada
botao("Passeio", "Sentar / levantar").trigger()
esperar(800)
assert andar.seated
botao("Passeio", "Sair do passeio").trigger()
esperar()
assert not ext.playing and cena.content_version == antes, "o passeio mudou o projeto"
assert porta.mesh is malha and porta.ext is ext0, "a porta não voltou como estava"
botao("Passeio", "Percorrer o modelo").trigger()
esperar(600)
assert ext.playing
c.planta()
esperar()
assert not ext.playing and not vp.camera.perspective
foto("4_planta_de_volta")
for nome, chave in (("Primeira Pessoa", "first_person"), ("Andar", "walk"), ("Olhar ao Redor", "look_around"),
                    ("Posicionar Câmera", "position_camera")):
    botao("Passeio", nome).trigger()
    esperar()
    assert vp.active_tool is w._tools[chave], nome
w._activate_tool("select")

# --- booleana viva pelos cliques: recusa a parede, aceita a peça livre
aba("Modelagem 3D")
c.tres_d()
esperar()
avisos_vp = []
original = vp.flash_status
vp.flash_status = lambda t, *a, **k: (avisos_vp.append(t), original(t, *a, **k))
viva = w._tools["solid_live_cut"]
botao("Modelagem 3D", "Subtração viva").trigger()
esperar()
assert vp.active_tool is viva
faces = len(parede.mesh.faces)
assert viva._execute(vp, [faca, parede]) == [] and len(parede.mesh.faces) == faces
print("aviso:", avisos_vp[-1])
assert viva._execute(vp, [faca, alvo]) and faca.hidden
w._activate_tool("select")
cena.selection = {alvo}
cena.version += 1
esperar()
print("volume do bloco:", round(solids.solid_volume(alvo), 3))
for nome in ("Editar peça", "Aplicar booleana viva", "Remover booleana viva"):
    assert botao("Modelagem 3D", nome).isEnabled(), nome
foto("5_booleana")
botao("Modelagem 3D", "Remover booleana viva").trigger()
esperar()
assert not faca.hidden and abs(solids.solid_volume(alvo) - 8) < 1e-6
cena.selection = {alvo}
cena.version += 1
botao("Modelagem 3D", "Dividir com plano").trigger()
esperar()
foto("6_plano")
print("avisos:", avisos)
assert not avisos and not c.faltando
print("OK")
for doc in list(w._documents):
    doc.saved_content = doc.viewport.scene.content_version
w.close()
