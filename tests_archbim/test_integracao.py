# SPDX-License-Identifier: GPL-3.0-or-later
"""Integração com EletricaBIM, TubulacaoBIM, EstrutCALC e ClashBIM."""
import pytest

from archbim import elementos as E
from archbim import integracao as I
from core.history import History
from core.scene import Scene


@pytest.fixture
def cena():
    s = Scene()
    h = History(s)
    E.criar(s, h, "parede", pontos=[[0, 0], [6, 0], [6, 4], [0, 4]], fechada=True)
    E.criar(s, h, "pilar", ponto=[3, 2])
    E.criar(s, h, "laje", pontos=[[0, 0], [6, 0], [6, 4], [0, 4]])
    return s


def test_planta_em_dxf_tem_uma_camada_por_tipo(cena, tmp_path):
    destino = tmp_path / "p.dxf"
    n = I.planta_dxf(cena, destino)
    texto = destino.read_text(encoding="utf-8", errors="ignore")
    assert n > 8 and all(c in texto for c in ("PAREDES", "PILARES", "LAJES"))
    with pytest.raises(ValueError):
        I.planta_dxf(Scene(), tmp_path / "vazio.dxf")


@pytest.mark.parametrize("programa, extensao", (("ClashBIM", "ifc"), ("TubulacaoBIM", "igz"),
                                                ("EletricaBIM", "dxf"), ("EstrutCALC", "dxf")))
def test_exportar_no_formato_de_cada_programa(cena, tmp_path, programa, extensao):
    arq = I.exportar(cena, programa, "Casa do Rio / 1", tmp_path)
    assert arq.suffix == f".{extensao}" and arq.parent == tmp_path and arq.stat().st_size > 200
    assert "/" not in arq.name and arq.name.startswith("Casa do Rio _ 1")
    if extensao == "ifc":
        assert arq.read_text(encoding="utf-8", errors="ignore").startswith("ISO-10303-21")
    with pytest.raises(ValueError):
        I.exportar(cena, "Navisworks", "x", tmp_path)


def test_comando_so_leva_arquivo_a_quem_aceita(monkeypatch, tmp_path):
    falsos = {}
    for nome, info in I.PROGRAMAS.items():
        exe = tmp_path / nome / info["exe"]
        exe.parent.mkdir()
        exe.write_bytes(b"")
        falsos[nome] = exe
    monkeypatch.setattr(I, "executavel", lambda p: falsos.get(p))
    assert I.comando("ClashBIM", ["a.ifc", "b.ifc"]) == [str(falsos["ClashBIM"]), "a.ifc", "b.ifc"]
    assert I.comando("TubulacaoBIM", ["m.igz"]) == [str(falsos["TubulacaoBIM"]), "m.igz"]
    assert I.comando("EstrutCALC", ["planta.dxf"]) == [str(falsos["EstrutCALC"])]
    monkeypatch.setattr(I, "executavel", lambda p: None)
    with pytest.raises(ValueError):
        I.comando("ClashBIM")


def test_executavel_pela_pasta_padrao_do_usuario(monkeypatch, tmp_path):
    exe = tmp_path / "Programs" / "ClashBIM" / "ClashBIM.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    import winreg
    monkeypatch.setattr(winreg, "OpenKey", lambda *a, **k: (_ for _ in ()).throw(OSError()))
    assert I.executavel("ClashBIM") == exe
    assert I.executavel("EstrutCALC") is None
    estado = {n: c for n, _p, c in I.situacao()}
    assert estado["ClashBIM"] == exe and estado["EletricaBIM"] is None


def test_outros_modelos_da_pasta_de_troca(tmp_path):
    for n in ("a.ifc", "b.ifc", "c.igz", "d.dxf"):
        (tmp_path / n).write_bytes(b"x")
    assert [p.name for p in I.outros_modelos(tmp_path)] == ["a.ifc", "b.ifc"]
    assert [p.name for p in I.outros_modelos(tmp_path, tmp_path / "a.ifc")] == ["b.ifc"]
    assert I.pasta_de_troca(tmp_path / "nova" / "troca").is_dir()
