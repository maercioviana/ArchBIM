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


from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QDoubleSpinBox, QLineEdit, QPlainTextEdit, QPushButton, QListWidget

from archbim import ambiente as AM


def dialogo():
    return next(x for x in QApplication.topLevelWidgets() if isinstance(x, QDialog) and x.isVisible())


# Preferências do projeto: o diálogo é preenchido de verdade
def preencher():
    d = dialogo()
    [e for e in d.findChildren(QLineEdit) if "SpinBox" not in e.parent().__class__.__name__][0].setText("Casa do Rio")
    combo = d.findChildren(QComboBox)[0]
    combo.setCurrentIndex(combo.findData("cm"))
    d.findChildren(QDoubleSpinBox)[0].setValue(100.0)
    d.findChildren(QPlainTextEdit)[0].setPlainText("parede.espessura = 0,22" + chr(10) + "porta.largura = 0,9")
    d.accept()


QTimer.singleShot(600, preencher)
c.preferencias_do_projeto()
esperar(500)
prefs = AM.ler(cena)
assert prefs["info"]["nome"] == "Casa do Rio" and prefs["unidades"]["comprimento"] == "cm", (prefs, avisos)
assert c.regua.unidade == "cm" and c.parametros["parede"]["espessura"] == 0.22 and c.parametros["porta"]["largura"] == 0.9
c.historia.undo()
assert AM.ler(cena)["info"]["nome"] == ""
c.historia.redo()

# Ambiente de trabalho: salvar o atual, mudar, carregar de volta
c.parametros["viga"]["largura"] = 0.35
c.salvar_ambiente("Teste de tela")
assert "Teste de tela" in AM.listar_perfis(c._pasta_ambientes())
c.parametros["viga"]["largura"] = 0.99
c.aplicar_ambiente("Teste de tela")
assert c.parametros["viga"]["largura"] == 0.35
c.aplicar_ambiente("Estrutura")
assert c.parametros["pilar"]["largura"] == 0.30 and c.regua.unidade == "cm"
AM.excluir_perfil(c._pasta_ambientes(), "Teste de tela")


# o diálogo do ambiente abre, lista os perfis e fecha
def olhar():
    d = dialogo()
    lista = d.findChildren(QListWidget)[0]
    assert [lista.item(i).text().split("   ")[0] for i in range(lista.count())][:4] == list(AM.INCLUIDOS)
    assert len(d.findChildren(QPushButton)) >= 6
    foto("ambiente.png")
    d.reject()


QTimer.singleShot(600, olhar)
c.ambiente_de_trabalho()
esperar(400)
assert not avisos, avisos
print("OK", flush=True)
w.close()
