# SPDX-License-Identifier: GPL-3.0-or-later
"""Reforma, como a paleta de renovação do ArchiCAD: cada elemento é existente,
a demolir ou novo; o filtro escolhe o que aparece e com que cor."""
from __future__ import annotations

from . import elementos as E

FILTROS = ("mostrar tudo", "planejamento (cores)", "antes da reforma", "demolição", "depois da reforma")
CORES = {"existente": (0.62, 0.62, 0.62, 1.0), "demolir": (0.98, 0.82, 0.10, 1.0), "novo": (0.86, 0.20, 0.18, 1.0)}
#: filtro -> (situações ocultas, situações pintadas)
_REGRAS = {
    "mostrar tudo": ((), ()),
    "planejamento (cores)": ((), ("existente", "demolir", "novo")),
    "antes da reforma": (("novo",), ()),
    "demolição": (("novo",), ("demolir",)),
    "depois da reforma": (("demolir",), ()),
}
_OCULTO = "archbim_oculto"


def aplicar(cena, filtro) -> bool:
    """Aplica o filtro aos elementos; True se algo mudou. Só mexe no que ele mesmo escondeu ou pintou."""
    ocultar, pintar = _REGRAS[filtro]
    mudou = False
    for g, d in E.todos(cena):
        situacao = d.get("reforma", "existente")
        if situacao in ocultar:
            if not g.hidden:
                g.hidden, g.ext[_OCULTO], mudou = True, True, True
                cena.selection.discard(g)
        elif g.ext.pop(_OCULTO, False):
            g.hidden, mudou = False, True
        cor = CORES[situacao] if situacao in pintar else None
        for face in g.mesh.faces:
            if cor is not None:
                if face.attrs.get("color") != cor:
                    face.attrs.setdefault("cor_original", face.attrs.get("color"))
                    face.attrs["color"], mudou = cor, True
            elif "cor_original" in face.attrs:
                face.attrs["color"], mudou = face.attrs.pop("cor_original"), True
    if mudou:
        cena.version += 1
    return mudou
