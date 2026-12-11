# SPDX-License-Identifier: GPL-3.0-or-later
"""Rodapés e rodatetos: perfil, varredura, ambientes, portas e modelos próprios."""
import math

import pytest
from PySide6.QtGui import QVector3D as V

from archbim import elementos as E, molduras as M
from core.history import History
from core.scene import Scene

RETO = [[0, 0], [15, 0], [15, 70], [0, 70]]


def volume(g):
    return M._volume([[(p.x(), p.y(), p.z()) for p in f.vertices] for f in g.mesh.faces])


def casa():
    """6 x 4 m (eixos), paredes de 15 cm, com uma divisória em x = 4."""
    s = Scene()
    h = History(s)
    E.criar(s, h, "parede", pontos=[[0, 0], [0, 4], [6, 4], [6, 0]], fechada=True, espessura=0.15)
    E.criar(s, h, "parede", pontos=[[4, 0], [4, 4]], espessura=0.10)
    return s, h


def molduras(s):
    return [(g, d) for g, d in E.todos(s) if d["tipo"] == "moldura"]


def test_modelos_prontos_sao_validos():
    for nome, (onde, perfil) in M.PRONTOS.items():
        assert onde in M.ONDE and M.validar(perfil), nome


def test_perfil_invalido():
    with pytest.raises(ValueError, match="cruzam"):
        M.validar([[0, 0], [10, 10], [10, 0], [0, 10]])
    with pytest.raises(ValueError):
        M.validar([[0, 0], [10, 0]])
    assert M.validar([[5, 5], [25, 5], [25, 75], [5, 75]]) == [[0, 0], [20, 0], [20, 70], [0, 70]]


def test_varredura_com_meia_esquadria():
    perfil = M.em_metros(RETO, 0.07, 0.015)
    # quadrado de 2 m percorrido no sentido anti-horário, perfil para dentro
    faces = M.varrer([(0, 0), (2, 0), (2, 2), (0, 2)], True, perfil, 1, 0.0)
    assert math.isclose(M._volume(faces), (4 - 1.97 ** 2) * 0.07, rel_tol=1e-9)
    xs = [p[0] for f in faces for p in f]
    assert min(xs) == 0 and max(xs) == 2


def test_trechos_com_corte():
    quadrado = [(0, 0), (4, 0), (4, 4), (0, 4)]
    um = M.trechos_livres(quadrado, True, [[0, 1.0, 2.0]])
    assert len(um) == 1 and um[0][0][0] == (2, 0) and um[0][0][-1] == (1, 0)
    dois = M.trechos_livres(quadrado, True, [[0, 1.0, 2.0], [2, 1.0, 2.0]])
    assert len(dois) == 2
    assert M.trechos_livres(quadrado, True, []) == [(quadrado, True)]


def test_ambientes_com_divisoria():
    s, _h = casa()
    areas = sorted(M._area(c) for c in M.ambientes(E.paredes_do_pavimento(s)))
    esperado = sorted([(4 - 0.075 - 0.05) * (4 - 0.15), (2 - 0.05 - 0.075) * (4 - 0.15)])
    assert len(areas) == 2 and all(math.isclose(a, b, abs_tol=1e-3) for a, b in zip(areas, esperado)), areas


def test_divisoria_que_para_na_face():
    s = Scene()
    h = History(s)
    E.criar(s, h, "parede", pontos=[[0, 0], [0, 4], [6, 4], [6, 0]], fechada=True, espessura=0.15)
    E.criar(s, h, "parede", pontos=[[4, 0.075], [4, 3.925]], espessura=0.10)
    assert len(M.ambientes(E.paredes_do_pavimento(s))) == 2


def test_automatico_interrompe_na_porta_e_acompanha():
    s, h = casa()
    assert len(E.molduras_nos_ambientes(s, h, modelo="reto 7 cm")) == 2
    assert not E.molduras_nos_ambientes(s, h, modelo="reto 7 cm")          # não duplica
    antes = {d["id"]: M.comprimento(d) for _g, d in molduras(s)}
    divisoria = [g for g, d in E.todos(s) if d["tipo"] == "parede" and not d["fechada"]][0]
    porta = E.inserir_vao(s, h, "porta", divisoria, V(4.05, 2.0, 1.0), largura=0.80)
    depois = {d["id"]: M.comprimento(d) for _g, d in molduras(s)}
    assert all(math.isclose(antes[k] - depois[k], 0.80, abs_tol=1e-3) for k in antes), (antes, depois)
    h.undo()                                          # um passo só: some a porta e o rodapé volta inteiro
    assert {d["id"]: M.comprimento(d) for _g, d in molduras(s)} == antes
    h.redo()
    E.apagar(s, h, E.atual(s, porta))
    assert {d["id"]: round(M.comprimento(d), 3) for _g, d in molduras(s)} == {k: round(v, 3) for k, v in antes.items()}


def test_rodateto_no_alto_ignora_porta_baixa():
    s, h = casa()
    fora = [g for g, d in E.todos(s) if d["tipo"] == "parede" and d["fechada"]][0]
    E.inserir_vao(s, h, "porta", fora, V(2.0, -0.08, 1.0))
    (g,) = E.molduras_nos_ambientes(s, h, (2.0, 2.0), modelo="meia-cana 8 cm")
    d = E.dados(g)
    assert d["onde"] == "rodateto" and d["cortes"] == [] and math.isclose(d["altura_perfil"], 0.08)
    zs = [v for f in M.pecas(d)[0][0] for v in [p[2] for p in f]]
    assert math.isclose(max(zs), d["z"] + d["teto"]) and math.isclose(min(zs), d["z"] + d["teto"] - 0.08)


def test_encadeada_editar_e_trocar_modelo():
    s = Scene()
    h = History(s)
    g = E.criar(s, h, "moldura", pontos=[[0, 0], [3, 0], [3, 2]], modelo="reto 7 cm")
    v0 = volume(g)
    assert v0 > 0
    g = E.editar(s, h, g, altura_perfil=0.14)
    assert math.isclose(volume(g), 2 * v0, rel_tol=1e-3)
    g = E.editar(s, h, g, modelo="chanfrado 10 cm")
    assert math.isclose(E.dados(g)["altura_perfil"], 0.10) and math.isclose(E.dados(g)["saliencia"], 0.018)
    g = E.editar(s, h, g, face="direita")
    assert volume(g) > 0 and min(v.position.y() for v in g.mesh.vertices) < -0.01


def test_modelo_proprio(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "user_log_dir", lambda: tmp_path)
    M.salvar_modelo("meu", "rodapé", [[0, 0], [30, 0], [0, 90]])
    assert M.modelos()["meu"] == ("rodapé", [[0, 0], [30, 0], [0, 90]])
    with pytest.raises(ValueError):
        M.salvar_modelo("reto 7 cm", "rodapé", RETO)
    s = Scene()
    g = E.criar(s, History(s), "moldura", pontos=[[0, 0], [2, 0]], modelo="meu")
    assert math.isclose(E.dados(g)["saliencia"], 0.03)
    M.excluir_modelo("meu")
    assert "meu" not in M.modelos()
    E.editar(s, History(s), g, elevacao=0.1)          # o perfil fica no elemento, mesmo sem o modelo
