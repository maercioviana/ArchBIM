# SPDX-License-Identifier: GPL-3.0-or-later
"""Os comandos vindos do Revit (conjunto, hospedada, shaft, ambientes, materiais, curvas) sem aparecer na tela.

Uso: python tests_archbim/comandos043_tela.py pasta-das-capturas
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


def hoje(g):
    return E.por_id(s, E.dados(g)["id"])


from archbim import aba_anotar as AA, anotacao as AN, documentacao as DOC, hospedagem as HO, modificar as MD  # noqa: E402

# parede hospedada, com porta e janela atravessando, e o pavimento de cima copiado
cantos = [[0, 0], [0, 6], [8, 6], [8, 0]]
paredes = [E.criar(s, h, "parede", pontos=[a, b], altura=3.0, espessura=0.2, estrutura="composta", composicao="externa com isolamento 25")
           for a, b in zip(cantos, cantos[1:] + cantos[:1])]
E.criar(s, h, "laje", pontos=[[0, 0], [8, 0], [8, 6], [0, 6]], nivel=0.0)
meio = E.criar(s, h, "parede", pontos=[[4, 0], [4, 6]], altura=3.0)
E.criar(s, h, "parede", pontos=[[4, 3], [8, 3]], altura=3.0)
E.inserir_vao(s, h, "porta", hoje(paredes[3]), V(2, 0, 1))
E.inserir_vao(s, h, "janela", hoje(paredes[1]), V(2, 6, 1.5))
E.inserir_vao(s, h, "porta", hoje(meio), V(4, 1.2, 1))
HO.hospedar(s, h, [hoje(paredes[3]), hoje(paredes[0])], "externa", 0.03, espessura=0.05, mat_corpo="Madeira")
for nome, x, y in (("Sala", 2, 3), ("Quarto", 6, 1.5), ("Cozinha", 6, 4.5)):
    E.criar_ambiente_em(s, h, (x, y), nome=nome)
DOC.numerar(s, h, "ambientes")
DOC.numerar(s, h, "portas", prefixo="P")
AN.colorir_ambientes(s, h, "nome")
s.selection.clear()
c.tres_d()
w._on_zoom_extents()
foto("hospedada.png")

c.planta()
base, prof = AA.plano_da_vista(c)
camada, escala = AA.camada(c), c.escala_da_vista()


def anotar(especie, *pontos, **extra):
    pts = [AN.no_plano(V(*p, 0), V(*base[2]), prof).toTuple() for p in pontos]
    return AN.inserir(s, h, [AN.novo_grupo(s, especie, pts, base, escala, camada, **extra)])


anotar("legenda", (10.2, 6))
anotar("etiqueta_material", (8.0, 4.5), (10.2, 2.5), alvo=E.dados(paredes[2])["id"])
AN.etiquetar_todos(s, h, ("ambiente", "porta"), prof, base, escala, camada)
s.selection.clear()
w._on_zoom_extents()
foto("ambientes_planta.png")

E.novo_pavimento(s, h, "1º pavimento", 3.0, 3.0)
E.ativar_pavimento(s, h, 0)
tudo = [g for g, d in E.todos(s) if d["tipo"] in ("parede", "laje") and not d.get("hospedeira")]
MD.copiar_para_pavimentos(s, h, tudo, [1])
E.furar_lajes(s, h, [[1, 4], [2.5, 4], [2.5, 5.5], [1, 5.5]])
s.selection.clear()
c.tres_d()
w._on_zoom_extents()
foto("pavimentos_shaft.png")

for g, _d in list(E.todos(s)):
    if g in s.groups:
        E.apagar(s, h, g)
for g, _d in AN.todas(s):
    g.hidden = True
E.ativar_pavimento(s, h, 0)
E.criar(s, h, "malha", pontos=[[0, 0], [20, 0], [20, 15], [0, 15], [10, 8]], cotas=[0, -3, -6, -1, -7], curvas=0.5)
s.selection.clear()
c.planta()
anotar("cota_curva", (1, 3), (10, 7.5))
w._on_zoom_extents()
foto("curvas.png")

for i, a in enumerate(("Elementos", "Projeto", "Documentação", "Massa e terreno")):
    pagina = next((k for k in range(c.faixa.count()) if c.faixa.tabText(k) == a), None) if hasattr(c.faixa, "tabText") else None
    if pagina is not None:
        c.faixa.setCurrentIndex(pagina)
        esperar(200)
        w.grab().save(str(SAIDA / f"faixa_{i}.png"))
