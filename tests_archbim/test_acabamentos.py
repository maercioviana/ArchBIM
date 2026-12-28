# SPDX-License-Identifier: GPL-3.0-or-later
"""Materiais: a biblioteca, o que cada parte do elemento veste e o que acontece quando o material muda."""
import pytest
from PySide6.QtGui import QVector3D as V

from archbim import acabamentos as AC, elementos as E
from core.history import History, RenameMaterialCommand
from core.scene import Scene


@pytest.fixture
def cena(tmp_path, monkeypatch):
    monkeypatch.setattr(AC, "_arquivo", lambda: tmp_path / "materiais.json")
    s = Scene()
    return s, History(s)


def _mats(g, filtro=lambda n: True):
    return {f.attrs.get("mat") for f in g.mesh.faces if filtro(f.normal())}


def _um(s, tipo):
    return next(g for g, d in E.todos(s) if d["tipo"] == tipo)


def test_cada_lado_da_parede_com_o_seu(cena):
    s, h = cena
    E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]], mat_corpo="Bloco cerâmico", mat_externa="Tijolo aparente")
    p = _um(s, "parede")
    assert _mats(p, lambda n: n.y() > 0.9) == {"Tijolo aparente"}        # a externa é a esquerda do traçado
    assert _mats(p, lambda n: n.y() < 0.9) == {"Bloco cerâmico"}
    assert "Tijolo aparente" in s.materials and s.materials["Tijolo aparente"].texture["path"].endswith("brick_red.png")
    p = E.editar(s, h, p, altura=3.5)                                      # mudar a medida não perde o material
    assert _mats(p, lambda n: n.y() > 0.9) == {"Tijolo aparente"}
    E.criar(s, h, "parede", pontos=[[4, 0], [4, 3]])                       # nem unir com outra
    assert _mats(_um(s, "parede"), lambda n: n.y() > 0.9) >= {"Tijolo aparente"}
    p = E.editar(s, h, _um(s, "parede"), mat_externa="", mat_corpo="")
    assert _mats(p) == {None}
    h.undo()
    assert "Tijolo aparente" in _mats(_um(s, "parede"))


def test_laje_porta_e_objeto(cena):
    s, h = cena
    laje = E.criar(s, h, "laje", pontos=[[0, 0], [4, 0], [4, 3], [0, 3]], mat_topo="Porcelanato cinza")
    assert _mats(laje, lambda n: n.z() > 0.9) == {"Porcelanato cinza"} and _mats(laje, lambda n: n.z() < 0.9) == {None}
    p = E.criar(s, h, "parede", pontos=[[0, 9], [6, 9]])
    porta = E.inserir_vao(s, h, "porta", p, V(2, 9, 0), mat_folha="Madeira")
    assert "Madeira" in _mats(porta) and len(_mats(porta)) > 1
    mesa = E.criar(s, h, "objeto", ponto=[8, 8], peca="mesa", mat_corpo="Granito")
    assert "Granito" in _mats(mesa)
    telhado = E.criar(s, h, "telhado", pontos=[[20, 0], [26, 0], [26, 5], [20, 5]], mat_madeira="Compensado")
    assert _mats(telhado) == {None, "Compensado"}


def test_mudar_o_material_muda_os_elementos(cena):
    s, h = cena
    E.criar(s, h, "pilar", ponto=[0, 0], mat_corpo="Granito")
    AC.salvar(s, h, "Granito", {**AC.ficha(s, "Granito"), "cor": "#ff0000", "condutividade": 2.5}, "Granito")
    g = _um(s, "pilar")
    assert g.mesh.faces[0].attrs["color"][:3] == (1.0, 0.0, 0.0)
    g = E.editar(s, h, g, altura=4.0)                                      # refeito, continua vermelho
    assert g.mesh.faces[0].attrs["color"][:3] == (1.0, 0.0, 0.0)
    assert AC.dados_tecnicos(s, "Granito")["condutividade"] == 2.5
    AC.salvar(s, h, "Pedra do cliente", AC.ficha(s, "Granito"), "Granito")
    assert E.dados(_um(s, "pilar"))["mat_corpo"] == "Pedra do cliente" and "Granito" not in s.materials
    h.undo()
    assert E.dados(_um(s, "pilar"))["mat_corpo"] == "Granito" and _mats(_um(s, "pilar")) == {"Granito"}
    h.execute(RenameMaterialCommand("Granito", "Outro nome"))               # pela janela da base também
    assert E.dados(_um(s, "pilar"))["mat_corpo"] == "Outro nome"
    with pytest.raises(ValueError):
        AC.salvar(s, h, " ", AC.ficha(s, "Outro nome"))


def test_pintura_feita_a_mao_fica(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]])
    face = next(f for f in p.mesh.faces if f.normal().y() < -0.9)
    face.attrs["color"] = (0.0, 0.0, 1.0, 1.0)
    p = E.editar(s, h, p, mat_externa="Reboco")
    assert next(f for f in p.mesh.faces if f.normal().y() < -0.9).attrs["color"][:3] == (0.0, 0.0, 1.0)
    assert _mats(p, lambda n: n.y() > 0.9) == {"Reboco"}
    p = E.editar(s, h, p, mat_externa="Granito")
    assert _mats(p, lambda n: n.y() > 0.9) == {"Granito"}


def test_biblioteca_do_usuario(cena):
    s, h = cena
    with pytest.raises(ValueError):
        AC.guardar_na_biblioteca("Granito", AC.PRONTOS["Granito"])
    AC.guardar_na_biblioteca("Cobogó", {**AC.PRONTOS["Bloco cerâmico"], "cor": "#123456"})
    assert AC.biblioteca()["Cobogó"]["cor"] == "#123456"
    assert _mats(E.criar(s, h, "pilar", ponto=[0, 0], mat_corpo="Cobogó")) == {"Cobogó"}
    AC.excluir_da_biblioteca("Cobogó")
    assert "Cobogó" not in AC.biblioteca() and "Cobogó" in AC.nomes(s.materials)
    r, faltam = AC.resistencia(s, [("Reboco", 0.025), ("Bloco cerâmico", 0.14), ("Pintura branca", 0.001)])
    assert r == pytest.approx(0.025 / 1.15 + 0.14 / 0.90) and faltam == ["Pintura branca"]


def test_arquivo_aberto_em_outra_pasta(cena):
    s, h = cena
    E.criar(s, h, "pilar", ponto=[0, 0], mat_corpo="Tijolo aparente")
    s.materials["Tijolo aparente"].texture["path"] = "C:/outra/brick_red.png"
    AC.ao_abrir(s)
    assert E.dados(_um(s, "pilar"))["materiais"]["corpo"]["texture"]["path"] == "C:/outra/brick_red.png"


def test_painel_aplica_e_grava(app, tmp_path, monkeypatch):
    from conftest import abrir_janela, fechar_janela
    monkeypatch.setattr(AC, "_arquivo", lambda: tmp_path / "materiais.json")
    w, c = abrir_janela()
    try:
        w.show()
        s, h = c.cena, c.historia
        E.criar(s, h, "pilar", ponto=[0, 0])
        s.selection.add(_um(s, "pilar"))
        c.painel_de_materiais()
        c.atualizar()
        m = c.materiais
        m._visto = None
        m.atualizar()
        assert m.parte.currentData() == "corpo" and m.lista.count() >= len(AC.PRONTOS)
        m.escolher("Granito")
        m.aplicar()
        assert _mats(_um(s, "pilar")) == {"Granito"} and s.selection
        m.escolher("Granito")
        m.cor.setText("#00ff00")
        m.campo_nome.setText("Granito verde")
        m.gravar()
        assert E.dados(_um(s, "pilar"))["mat_corpo"] == "Granito verde"
        assert _um(s, "pilar").mesh.faces[0].attrs["color"][:3] == (0.0, 1.0, 0.0)
        with pytest.raises(ValueError):
            m.excluir()                                                     # em uso
        m.na_biblioteca()
        assert "Granito verde" in AC.meus()
        c.propriedades._visto = None
        c.propriedades.atualizar()
        m.aplicar(retirar=True)
        assert _mats(_um(s, "pilar")) == {None}
    finally:
        fechar_janela(w)
