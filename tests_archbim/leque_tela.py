# SPDX-License-Identifier: GPL-3.0-or-later
"""Escadas em leque, escolha do material na barra e a lista de materiais, na janela de verdade.

Uso: python tests_archbim/leque_tela.py pasta-das-capturas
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
from PySide6.QtWidgets import QApplication, QComboBox, QMessageBox  # noqa: E402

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


def clicar(x, y):
    ctx = ToolContext(vp, V(x, y, 0), QPointF(0, 0), Qt.NoModifier, None)
    vp.active_tool.on_hover(ctx)
    vp.active_tool.on_click(ctx)


def escadas():
    return [(g, d) for g, d in E.todos(cena) if d["tipo"] == "escada"]


def campo(rolagem, texto):
    return next(x for x in rolagem.widget().findChildren(QComboBox) if x.findText(texto) >= 0)


def escolher(texto):
    campo(c.criacao_rolagem, texto).setCurrentText(texto)
    esperar(500)                                   # a barra se refaz quando o material muda


for i, (forma, material) in enumerate((("em L com leque", "concreto armado"), ("em U com leque", "madeira"),
                                       ("em L com leque", "aço"), ("reta", "pedra"))):
    c.ferramenta("escada")
    escolher(material)
    escolher(forma)
    escolher("ambos")
    clicar(i * 6.0, 0)
    clicar(i * 6.0, 1)
    esperar(150)
d = [d for _, d in escadas()]
assert [(x["tipo_escada"], x["material"]) for x in d] == [
    ("em L com leque", "concreto armado"), ("em U com leque", "madeira"), ("em L com leque", "aço"),
    ("reta", "pedra")], (d, avisos)
assert (d[1]["degraus"], d[1]["apoio"], d[2]["espessura_degrau"]) == ("vazados", "longarinas laterais", 0.006), d
assert not avisos, avisos
w.grab().save(str(SAIDA / "leque_barra.png"))


def foto(nome, alvo=None, distancia=None, pitch=None, yaw=None):
    vp.set_active_tool(None)
    cena.selection.clear()
    c.tres_d()
    w._on_zoom_extents()
    if alvo:
        vp.camera.target = V(*alvo)
        vp.camera.distance, vp.camera.pitch = distancia, pitch
        if yaw is not None:
            vp.camera.yaw = yaw
    vp.update()
    esperar(1100)
    vp.grabFramebuffer().save(str(SAIDA / nome))


foto("leque_todas.png")
# de perto: a curva em L (pé em x=0 subindo em +y) e a curva em U
foto("leque_L.png", alvo=(-0.4, 2.4, 1.6), distancia=6.0, pitch=0.95)
foto("leque_U.png", alvo=(5.4, 1.9, 1.6), distancia=6.5, pitch=0.95)

dlg = c.lista_de_materiais()
esperar(500)
nomes = [dlg.tabela.item(i, 0).text() for i in range(dlg.tabela.rowCount())]
for esperado in ("ESCADAS", "Concreto armado:", "Madeira:", "Aço: massa", "Pedra:", "METRO LINEAR"):
    assert any(n.startswith(esperado) for n in nomes), (esperado, nomes)
dlg.grab().save(str(SAIDA / "leque_materiais.png"))
dlg.close()
assert not avisos, avisos
print("OK", flush=True)
w.close()
