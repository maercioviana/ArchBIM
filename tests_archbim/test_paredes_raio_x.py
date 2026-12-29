# SPDX-License-Identifier: GPL-3.0-or-later
"""Durante o comando, as paredes já clicadas e a que segue o cursor aparecem em raio X; no fim viram paredes normais."""
import math
from types import SimpleNamespace

import pytest

from archbim import elementos as E
from archbim import ferramentas as F
from core.history import History
from core.scene import Scene


def _ferramenta(vp, metodo="poligonal", **params):
    return F.FerramentaBIM("parede", SimpleNamespace(viewport=vp),
                           {"metodo": metodo, "altura": 2.8, "espessura": 0.2, **params})


def _vista():
    s = Scene()
    return SimpleNamespace(scene=s, history=History(s), flash_status=lambda *a: None, update=lambda: None)


def _caixa(faces):
    pts = [v.position if hasattr(v, "position") else v for f in faces for v in getattr(f, "vertices", None) or f.loop]
    return [r(c) for c in ([p.x() for p in pts], [p.y() for p in pts], [p.z() for p in pts]) for r in (min, max)]


CASOS = [
    ("poligonal", [(0, 0), (4, 0), (4, 3)], {}),
    ("poligonal", [(4, 3), (4, 0), (0, 0)], {"referencia": "face externa"}),
    ("poligonal", [(0, 0), (4, 0), (4, 3)], {"estrutura": "composta"}),
    ("reta", [(0, 0), (4, 1)], {}),
    ("reta", [(0, 0), (4, 0)], {"forma_topo": "oitão", "altura_pico": 4.0}),
    ("retangular", [(0, 0), (4, 3)], {}),
    ("retangular rotacionado", [(0, 0), (4, 1), (3, 4)], {}),
    ("curva: centro e raio", [(0, 0), (4, 0), (0, 4)], {}),
    ("curva: três pontos", [(4, 0), (4 * math.cos(.7), 4 * math.sin(.7)), (0, 4)], {}),
    ("curva: tangente", [(4, 0), (4, 1), (0, 4)], {}),
    ("trapezoidal", [(4, 0), (0, 0)], {"espessura_fim": 0.4}),
    ("contorno", [(0, 0), (4, 0), (4, 3)], {}),
]


@pytest.mark.parametrize("metodo, pontos, params", CASOS)
def test_a_previa_ocupa_o_lugar_da_parede_que_vai_nascer(metodo, pontos, params):
    vp = _vista()
    t = _ferramenta(vp, metodo, **params)
    for p in pontos[:-1]:
        t._ponto(vp, p)
    t.cursor = pontos[-1]
    faces = list(t.preview_faces())
    assert t.preview_xray and faces and len(t.rubber_band_lines()) > len(t._traco())
    assert not E.todos(vp.scene) and not vp.history.undo_stack           # nada entra no projeto antes do fim
    t._ponto(vp, pontos[-1])
    if t.cliques == 0:
        t.terminar(vp)
    paredes = [g for g, d in E.todos(vp.scene) if d["tipo"] == "parede"]
    assert paredes
    assert _caixa(faces) == pytest.approx(_caixa([f for g in paredes for f in g.mesh.faces]), abs=1e-4)
    assert not t.preview_faces()                                         # terminou: sem prévia


def test_as_paredes_ja_clicadas_ficam_e_o_cursor_no_primeiro_ponto_fecha():
    vp = _vista()
    t = _ferramenta(vp)
    t._ponto(vp, (0, 0))
    t.cursor = (0, 0)
    assert not t.preview_faces()                                         # um ponto só ainda não é parede
    t._ponto(vp, (4, 0))
    t.cursor = (4, 0)
    uma = len(t.preview_faces())
    t._ponto(vp, (4, 3))
    t.cursor = (4, 3)
    duas = len(t.preview_faces())
    assert duas > uma > 0
    t.cursor = (0, 0.01)
    fechada = t.preview_faces()
    assert len(fechada) == 12                                            # 3 trechos × 4 lados, sem tampas
    assert t.preview_faces() is fechada                                  # parado, não refaz
    t.on_cancel(vp)
    assert not t.preview_faces() and not t.rubber_band_lines() and not E.todos(vp.scene)


def test_a_previa_nao_registra_material_no_projeto():
    from archbim import acabamentos as AC
    vp = _vista()
    t = _ferramenta(vp, mat_externa=next(iter(AC.PRONTOS)))
    t._ponto(vp, (0, 0))
    t.cursor = (4, 0)
    antes = dict(vp.scene.materials)
    assert t.preview_faces() and vp.scene.materials == antes


def test_so_a_parede_tem_previa_solida():
    vp = _vista()
    t = F.FerramentaBIM("viga", SimpleNamespace(viewport=vp), {})
    t._ponto(vp, (0, 0))
    t.cursor = (4, 0)
    assert not t.preview_faces() and not t.preview_xray and len(t.rubber_band_lines()) == 1
