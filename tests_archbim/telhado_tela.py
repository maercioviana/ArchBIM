# SPDX-License-Identifier: GPL-3.0-or-later
"""Fluxo pela janela de verdade: ferramentas, caixa de informações, navegador e arquivos.

Uso: python tests_archbim/fluxo_tela.py [pasta-das-capturas]
Sem pasta roda sem janela (offscreen); com pasta usa a tela e salva imagens.
"""
import os
import sys
import tempfile
from pathlib import Path

SAIDA = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
tmp = tempfile.mkdtemp()
os.environ.update(APPDATA=tmp, LOCALAPPDATA=tmp, INGETRAZO_USER_LIBRARY=tmp)
if SAIDA is None:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QPointF, QSettings, Qt  # noqa: E402
from PySide6.QtGui import QVector3D  # noqa: E402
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
QMessageBox.information = lambda *a, **k: avisos.append(a[2])

from archbim import casca, elementos as E, ifc_importar  # noqa: E402
from tools.base import ToolContext  # noqa: E402
from core.snap import AXIS_COLORS  # noqa: E402
from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtGui import QVector3D as V  # noqa: E402
from views.main_window import MainWindow  # noqa: E402
from formats import ifc  # noqa: E402

w = MainWindow()
w.resize(1366, 740)
w.show()
w.load_extensions()
c = casca.montar(w)
assert not c.faltando, c.faltando
vp = w.viewport
cena = vp.scene

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402


def esperar(ms=400):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def telhado(x, **mais):
    return E.criar(cena, vp.history, "telhado", pontos=[[x, 0], [x + 8, 6]], base=0.5, **mais)


def foto(nome, alvo, distancia, yaw, pitch, janela=False):
    import math
    vp.camera.target = V(*alvo)
    vp.camera.distance = distancia
    vp.camera.yaw, vp.camera.pitch = math.radians(yaw), math.radians(pitch)
    vp.update()
    esperar(1500)
    (w if janela else vp).grab().save(str(SAIDA / nome))


SAIDA.mkdir(parents=True, exist_ok=True)
esperar(800)


def novo(**mais):
    return E.criar(cena, vp.history, "telhado", base=0.5, **mais)


novo(pontos=[[0, 0], [8, 6]], inclinacoes="3=50", tesoura="Howe", telhas="sem telhas")
novo(pontos=[[12, 0], [24, 8]], forma="quatro águas", inclinacoes="1=25; 2=50; 3=40; 4=18")
g = novo(pontos=[[28, 0], [40, 0], [40, 6], [33, 6], [33, 11], [28, 11]])
cena.selection.clear()
cena.selection.add(g)
cena.version += 1
c._visto = None
c.atualizar()
esperar(800)
botoes = [b.text() for b in c.edicao_rolagem.widget().findChildren(QPushButton)]
assert "Águas…" in botoes, botoes
janela = c.aguas_do_telhado()
esperar(800)
janela.campos[0][1].setValue(45)
janela.campos[1][0].setCurrentIndex(1)
esperar(500)
janela.grab().save(str(SAIDA / "aguas.png"))
janela.accept()
esperar(1500)
d = next(x for _g, x in E.todos(cena) if len(x["pontos"]) == 6)
assert (d["inclinacoes"], d["empenas"]) == ("1=45", "2"), d
foto("inclinacoes_3d.png", (20, 4, 1), 40, -60, 30)
foto("inclinacoes_empena.png", (4, 3, 2), 16, 0, 3)
foto("inclinacoes_barra.png", (20, 4, 1), 50, -90, 60, janela=True)
print("OK", flush=True)
w._confirm_discard_documents = w._confirm_close = lambda *a, **k: True
QMessageBox.question = lambda *a, **k: QMessageBox.Discard
QMessageBox.exec = lambda self: QMessageBox.Discard
c.relogio.stop()
w.close()
esperar(500)
