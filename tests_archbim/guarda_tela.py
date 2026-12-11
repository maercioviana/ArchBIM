# SPDX-License-Identifier: GPL-3.0-or-later
"""Escadas, guarda-corpo, corrimão e metro linear na janela de verdade.

Uso: python tests_archbim/guarda_tela.py pasta-das-capturas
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
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QMessageBox, QPushButton  # noqa: E402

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

from archbim import casca, elementos as E, guarda as GD  # noqa: E402
from tools.base import ToolContext  # noqa: E402
from views.main_window import MainWindow  # noqa: E402

assert str(GD.user_log_dir()).startswith(tmp), GD.user_log_dir()    # não mexe nos modelos do usuário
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


def de(tipo):
    return [(g, d) for g, d in E.todos(cena) if d["tipo"] == tipo]


def campo(rolagem, texto):
    return next(x for x in rolagem.widget().findChildren(QComboBox) if x.findText(texto) >= 0)


def foto(nome):
    c.tres_d()
    w._on_zoom_extents()
    esperar(1200)
    vp.grabFramebuffer().save(str(SAIDA / nome))


# uma escada de cada tipo, escolhida na barra
for i, (forma, modo) in enumerate((("reta", "laje inclinada"), ("com patamar", "cascata"), ("em L", "maciços"),
                                   ("em U", "vazados"), ("caracol", "vazados"))):
    c.ferramenta("escada")
    campo(c.criacao_rolagem, "caracol").setCurrentText(forma)
    campo(c.criacao_rolagem, "cascata").setCurrentText(modo)
    campo(c.criacao_rolagem, "ambos").setCurrentText("ambos")
    clicar(i * 6.0, 0)
    clicar(i * 6.0, 1)
    esperar(150)
assert [d["tipo_escada"] for _, d in de("escada")] == ["reta", "com patamar", "em L", "em U", "caracol"], avisos
assert not avisos, avisos
c.atualizar()
assert any("degraus · espelho" in x.text() for x in c.criacao_rolagem.widget().findChildren(QLabel))
foto("escadas.png")
w.grab().save(str(SAIDA / "escadas_janela.png"))

# editar a escada em L: modelo de guarda-corpo na barra
vp.set_active_tool(None)
cena.selection.clear()
cena.selection.add(de("escada")[2][0])
cena.version += 1
c.atualizar()
campo(c.edicao_rolagem, "vidro temperado").setCurrentText("vidro temperado")
c.aplicar()
assert not avisos, avisos
assert "vidro temperado" in [d["modelo_guarda"] for _, d in de("escada")]

# laje com guarda-corpo no contorno e um trecho encadeado em cotas diferentes
E.criar(cena, vp.history, "laje", pontos=[[0, 6], [5, 6], [5, 10], [0, 10]], nivel=0.5)
dlg = c.modelos_de_guarda(False)
esperar(500)
dlg.lista.setCurrentRow(1)
esperar(300)
dlg.grab().save(str(SAIDA / "guarda_modelos.png"))
dlg.abas.setCurrentIndex(1)
esperar(300)
dlg.grab().save(str(SAIDA / "guarda_perfil.png"))
dlg.abas.setCurrentIndex(0)
dlg.novo()
dlg.campos["altura_guarda"][0].setValue(1.2)
dlg.campos["barras"][0].setValue(6)
dlg.nome.setText("meu teste")
assert dlg.salvar() == "meu teste", dlg.aviso.text()
dlg.campos["altura_guarda"][0].setValue(0.05)
assert dlg.aviso.text()                         # medida impossível avisa em vez de desenhar
dlg.campos["altura_guarda"][0].setValue(1.2)
dlg.usar("contorno da laje")
esperar(600)
assert vp.active_tool.metodo == "contorno da laje" and c.parametros["guarda"]["barras"] == 6
clicar(2, 8, 0.5)
assert len(de("guarda")) == 1 and de("guarda")[0][1]["altura_guarda"] == 1.2, (de("guarda"), avisos)

c.ferramenta("guarda")
campo(c.criacao_rolagem, "encadeada").setCurrentText("encadeada")
campo(c.criacao_rolagem, "corrimão tubular").setCurrentText("corrimão tubular")
esperar(700)
assert c.parametros["guarda"]["uso"] == "corrimão"
clicar(7, 6)
clicar(10, 6)
clicar(10, 9)
vp.active_tool.terminar(vp)
assert len(de("guarda")) == 2 and de("guarda")[1][1]["uso"] == "corrimão", (de("guarda"), avisos)

# edição: trocar o modelo pela janela, a partir do elemento selecionado
vp.set_active_tool(None)
cena.selection.clear()
cena.selection.add(de("guarda")[1][0])
cena.version += 1
c.atualizar()
assert any(b.text() == "Guarda-corpo e modelos…" for b in c.edicao_rolagem.widget().findChildren(QPushButton))
dlg = c.modelos_de_guarda(True)
esperar(400)
assert dlg.nome.text() == "corrimão tubular"
dlg.lista.setCurrentRow(3)                      # madeira clássica
dlg.aplicar_na_selecao()
esperar(500)
assert "madeira clássica" in [d["modelo_guarda"] for _, d in de("guarda")], de("guarda")

# lista de materiais com o metro linear
E.criar(cena, vp.history, "moldura", pontos=[[0, 12], [4, 12]])
cena.selection.clear()
cena.version += 1
c.atualizar()
dlg = c.lista_de_materiais()
esperar(500)
nomes = [dlg.tabela.item(i, 0).text() for i in range(dlg.tabela.rowCount())]
assert any(n.startswith("METRO LINEAR") for n in nomes) and any(n.startswith("Rodapé") for n in nomes), nomes
assert any("(escada)" in n for n in nomes), nomes
dlg.grab().save(str(SAIDA / "materiais.png"))
dlg.close()
foto("guardas.png")
vp.camera.pitch = 1.55
vp.update()
esperar(900)
vp.grabFramebuffer().save(str(SAIDA / "guardas_cima.png"))
cena.selection.clear()
cena.selection.add(de("escada")[0][0])
cena.version += 1
c.atualizar()
esperar(300)
w.grab().save(str(SAIDA / "escada_edicao.png"))
cena.selection.clear()

from formats import ifc  # noqa: E402

arquivo = Path(tmp) / "casa.ifc"
ifc.save_ifc(cena, arquivo)
texto = arquivo.read_text(encoding="utf-8", errors="replace")
assert texto.count("IFCRAILING(") == 2 and texto.count("IFCSTAIR(") == 5
assert not avisos, avisos
print("OK", flush=True)
w.close()
