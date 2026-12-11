# SPDX-License-Identifier: GPL-3.0-or-later
"""Alinhamento na janela de verdade, pelo mesmo caminho de captura do mouse.

Uso: python tests_archbim/alinhamento_tela.py pasta-das-capturas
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
from PySide6.QtWidgets import QApplication  # noqa: E402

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

from archbim import casca, elementos as E  # noqa: E402
from tools.base import ToolContext  # noqa: E402
from views.main_window import MainWindow  # noqa: E402

w = MainWindow()
w.resize(1366, 740)
w.show()
w.load_extensions()
c = casca.montar(w)
vp = w.viewport


def esperar(ms=400):
    laco = QEventLoop()
    QTimer.singleShot(ms, laco.quit)
    laco.exec()


def mover(x, y, clicar=False):
    """Cursor a 4 px do ponto pedido, passando pela captura de verdade."""
    px, py = vp._world_to_pixel(V(x, y, 0))[:2]
    px, py = px + 4, py - 3
    snap = vp._snap_at(round(px), round(py), Qt.NoModifier)
    vp._note_snap(snap)
    ctx = ToolContext(vp, snap.point, QPointF(px, py), Qt.NoModifier, snap)
    vp.active_tool.on_hover(ctx)
    if clicar:
        vp.active_tool.on_click(ctx)
    return snap


c.planta()
c.ferramenta("parede")
esperar(1000)
vp.camera.target = V(3, 2, 0)
vp.camera.distance = 16
vp.update()
esperar(600)
mover(0, 0, True)
mover(6, 0, True)
mover(5, 4, True)
tool = vp.active_tool
s = mover(0, 4)                               # alinhado com o 1º (X) e com o 3º (Y)
a, ultimo = tool.pontos[0], tool.pontos[-1]
assert s.kind == "alinhado", s
assert abs(s.point.x() - a[0]) < 1e-5 and abs(s.point.y() - ultimo[1]) < 1e-5, (s.point, a, ultimo)
print("alinhado:", s.label, len(s.guides), flush=True)
SAIDA.mkdir(parents=True, exist_ok=True)
vp.update()
esperar(400)
vp.grabFramebuffer().save(str(SAIDA / "alinhamento.png"))
mover(0, 4, True)
tool.terminar(vp)
paredes = [d for _, d in E.todos(vp.scene) if d["tipo"] == "parede"]
assert len(paredes) == 1 and abs(paredes[0]["pontos"][3][0] - paredes[0]["pontos"][0][0]) < 1e-6, paredes

# antes do 1º clique de uma parede nova, os cantos da primeira também servem de referência
c.ferramenta("parede")
esperar(300)
s = mover(8, 0)
assert s.kind == "alinhado", s
assert abs(s.point.y() - paredes[0]["pontos"][0][1]) < 1e-5, s
print("antes do 1o clique:", s.label, flush=True)
# paralela: um trecho inclinado serve de referência para o próximo
vp.active_tool.on_cancel(vp)
c.ferramenta("parede")
esperar(300)
mover(-4, -3, True)
mover(-1, -1.5, True)                         # inclinação 1:2
vp.active_tool.terminar(vp)
c.ferramenta("parede")
esperar(300)
mover(1, -3, True)
junto = mover(4, -1.52)                       # paralela e na altura do fim da referência
assert junto.kind == "alinhado" and junto.label.startswith("Paralela · Alinhado"), junto
print("junto:", junto.label, flush=True)
s = mover(3.4, -1.82)
ini = vp.active_tool.pontos[0]
assert s.kind == "paralelo", s
ref = [d for _, d in E.todos(vp.scene) if d["tipo"] == "parede"][-1]["pontos"]
inclinacao = (ref[1][1] - ref[0][1]) / (ref[1][0] - ref[0][0])
assert abs((s.point.y() - ini[1]) / (s.point.x() - ini[0]) - inclinacao) < 1e-4, (s.point, ini, ref)
print("paralela:", s.label, flush=True)
vp.update()
esperar(400)
vp.grabFramebuffer().save(str(SAIDA / "paralela.png"))
print("OK", flush=True)
from PySide6.QtWidgets import QMessageBox  # noqa: E402

QMessageBox.question = lambda *a, **k: QMessageBox.Discard       # fechar sem perguntar se salva
QMessageBox.exec = lambda self: QMessageBox.Discard
w.close()
