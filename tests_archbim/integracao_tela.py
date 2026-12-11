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


import os
import tempfile

from archbim import integracao as IT

# a pasta de troca vai para um lugar temporário e nenhum programa de verdade é aberto
troca = Path(tempfile.mkdtemp())
os.environ["USERPROFILE"] = str(troca)
lancados = []
IT.abrir = lambda nome, arquivos=(): lancados.append((nome, [str(a) for a in arquivos]))
avisos_info = []
QMessageBox.information = staticmethod(lambda *a, **k: avisos_info.append(a[2]))
from PySide6.QtGui import QGuiApplication

titulos = [a.text() for a in w.menuBar().actions()]
assert "Integração" in titulos and titulos.index("Integração") == titulos.index("ArchBIM") + 1, titulos

c.planta()
esperar(300)
c.ferramenta("parede")
for p in ((0, 0), (6, 0), (6, 4), (0, 4)):
    clicar(*p)
clicar(0, 0)
assert [g for g, _d in E.todos(cena)], avisos

arq = c.enviar_para("ClashBIM")
assert arq.suffix == ".ifc" and arq.exists() and lancados[-1] == ("ClashBIM", [str(arq)]), (lancados, avisos)
arq = c.enviar_para("TubulacaoBIM")
assert arq.suffix == ".igz" and lancados[-1][0] == "TubulacaoBIM"
arq = c.enviar_para("EstrutCALC")
assert arq.suffix == ".dxf" and lancados[-1][0] == "EstrutCALC", lancados[-1]
assert "Importar base" in avisos_info[-1] and QGuiApplication.clipboard().text() == str(arq)
(IT.pasta_de_troca() / "de-outro-programa.ifc").write_bytes(b"x")
c.enviar_para("ClashBIM", com_outros=True)
nomes = [Path(x).name for x in lancados[-1][1]]
assert len(nomes) == 2 and all(n.endswith(".ifc") for n in nomes), nomes      # o novo + o de outro programa
c.programas_instalados()
assert "ClashBIM" in avisos_info[-1] and "Pasta de troca" in avisos_info[-1]
assert not avisos, avisos
print("OK", flush=True)
w.close()
