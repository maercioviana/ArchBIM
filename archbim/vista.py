# SPDX-License-Identifier: GPL-3.0-or-later
"""Controles da vista aberta: escala da planta (por vista, gravada no projeto) e linhas finas na tela.

A escala não muda o modelo: dá o tamanho das anotações, o afastamento das cotas automáticas e a escala
com que a vista entra na prancha, como a barra de controle de vista dos programas BIM.
"""
import dataclasses
import math

from PySide6.QtCore import QSettings

from core.history import SetPluginDataCommand

from . import elementos as E

ESCALAS = (20, 25, 50, 75, 100, 125, 200, 250, 500)
PADRAO = 50.0
LINHAS_FINAS = "archbim/linhas_finas"


def chave(que, qual):
    return que if qual is None else f"{que}:{qual}"


def escala(cena, que=None, qual=None):
    """N de 1:N da vista; a que não tem a sua usa a última escolhida no projeto."""
    d = E.projeto(cena).get("escalas") or {}
    return float(d.get(chave(que, qual)) or d.get("padrao") or PADRAO)


def numero(texto):
    """«1:50», «50» ou «1/50» → 50.0."""
    try:
        n = float(str(texto).replace("/", ":").split(":")[-1].replace(",", ".").strip())
    except ValueError:
        n = 0.0
    if not (math.isfinite(n) and 1 <= n <= 10000):
        raise ValueError("escreva a escala como 1:50 (de 1:1 a 1:10000)")
    return n


def texto(n):
    return f"1:{n:g}".replace(".", ",")


def comando_escala(cena, que, qual, n):
    d = E.projeto(cena)
    d["escalas"] = {**(d.get("escalas") or {}), chave(que, qual): float(n), "padrao": float(n)}
    return SetPluginDataCommand(E.CHAVE, d)


def em_verdadeira_grandeza(vp, n):
    """Aproxima a vista paralela até 1 cm no monitor valer ``n`` cm da obra."""
    ppp = vp.physicalDpiY()
    if not 40 <= ppp <= 400:                  # monitor que não informa o tamanho físico
        ppp = 96.0
    metade = vp.height() / ppp * 0.0254 * n / 2
    vp.camera.distance = metade / math.tan(math.radians(vp.camera.fov_deg) / 2)
    vp.update()


def estilo_fino(estilo):
    """O estilo da tela com toda linha de 1 pixel; pranchas e exportações não passam por aqui."""
    return dataclasses.replace(estilo, section_cut_width=1.0, profile_width=1, depth_cue=False,
                               extensions=False, endpoints=False)


def linhas_finas():
    return str(QSettings().value(LINHAS_FINAS, "0")) == "1"


def definir_linhas_finas(vp, ligado):
    QSettings().setValue(LINHAS_FINAS, "1" if ligado else "0")
    vp.archbim_linhas_finas = bool(ligado)
    vp.update()
