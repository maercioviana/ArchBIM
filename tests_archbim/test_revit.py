# SPDX-License-Identifier: GPL-3.0-or-later
"""Famílias do Revit (.rfa), com um Revit de mentira: nenhuma família da Autodesk entra no repositório."""
import json
import os
from pathlib import Path

import pytest

from archbim import bibliotecas, casca, revit
from core.orient import signed_volume


def cubo(material, lado=1.0):
    q = [((0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)), ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)),
         ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)), ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)),
         ((1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1)), ((0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1))]
    return [{"m": material, "v": [c * lado for p in f for c in p], "t": [0, 1, 2, 0, 2, 3]} for f in q]


def tipo(nome, *corpos):
    return {"nome": nome, "corpos": list(corpos), "materiais": {"Vidro": [10, 20, 255, 75], "Madeira": [150, 100, 50, 0]}}


@pytest.fixture
def falso(tmp_path, monkeypatch):
    """O Revit de mentira: responde com ``respostas[nome da família]`` e conta quantas vezes abriu."""
    for v in ("USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(v, str(tmp_path / v))
    monkeypatch.setattr(revit, "instalado", lambda: (2026, Path("Revit.exe")))
    estado = {"respostas": {}, "abriu": 0, "manifesto": tmp_path / "APPDATA/Autodesk/Revit/Addins/2026/ArchBIM.addin"}

    class Processo:
        def __init__(self, _args, env, **_k):
            estado["abriu"] += 1
            assert estado["manifesto"].is_file() and "ArchBIMRevit.dll" in estado["manifesto"].read_text(encoding="utf-8")
            for item in json.loads(Path(env["ARCHBIM_RFA_PEDIDO"]).read_text(encoding="utf-8")):
                resposta = estado["respostas"].get(Path(item["origem"]).stem)
                if resposta:
                    Path(item["saida"]).write_text(json.dumps(resposta), encoding="utf-8")

        def poll(self):
            return 0

    monkeypatch.setattr(revit.subprocess, "Popen", Processo)

    def familia(nome, resposta, pasta="origem"):
        (tmp_path / pasta).mkdir(exist_ok=True)
        (tmp_path / pasta / f"{nome}.rfa").write_bytes(b"x")
        estado["respostas"][nome] = resposta
        return tmp_path / pasta / f"{nome}.rfa"

    estado["familia"] = familia
    return estado


def converter(caminho):
    with revit.Leitura([caminho]) as leitura:
        assert leitura.terminou()
        dados = leitura.resultado(caminho)
    return revit.guardar(caminho, dados)


def test_cada_tipo_vira_uma_peca_com_material_e_faces_inteiras(falso):
    mesa = falso["familia"]("Mesa", {"total": 3, "tipos": [tipo("Pequena", cubo("Vidro")), tipo("Grande", cubo("Madeira", 2)),
                                                           tipo("Vazia")]})
    pecas, avisos = converter(mesa)
    assert [p.stem for p in pecas] == ["Mesa - Grande", "Mesa - Pequena"] and "Vazia" in avisos[0]
    assert not falso["manifesto"].exists()                              # o Revit do dia a dia fica como estava
    pequena = bibliotecas.carregar(pecas[1]).groups[0].mesh
    assert len(pequena.faces) == 6 and abs(signed_volume(pequena) - 1) < 1e-6
    assert all(f.attrs["mat"] == "Vidro" and f.attrs["opacity"] == pytest.approx(0.25) for f in pequena.faces)
    assert revit.convertida(mesa) == pecas
    assert "Famílias do Revit" in dict(bibliotecas.pastas())


def test_familia_mudada_e_familias_de_mesmo_nome(falso):
    um = falso["familia"]("Mesa", {"total": 1, "tipos": [tipo("Mesa", cubo("Vidro"))]})
    pecas, _ = converter(um)
    (pecas[0].parent / "minha.igz").write_bytes(b"da pessoa")
    outra = falso["familia"]("Mesa", {"total": 1, "tipos": [tipo("Mesa", cubo("Vidro", 3))]}, "outra")
    assert revit.convertida(outra) is None
    assert converter(outra)[0][0].parent != pecas[0].parent and revit.convertida(um)
    um.write_bytes(b"mudou")
    assert revit.convertida(um) is None
    assert converter(um)[0] == pecas and (pecas[0].parent / "minha.igz").read_bytes() == b"da pessoa"


def test_peca_de_telhado_desce_para_o_piso_e_a_solta_avisa(falso):
    alta = [{**f, "v": [c + 2.5 * (i % 3 == 2) for i, c in enumerate(f["v"])]} for f in cubo("Vidro")]
    claraboia = {**tipo("A", alta), "pousar": True, "faltam": ["Vão"], "solta": "sem apoio"}
    pecas, avisos = converter(falso["familia"]("Claraboia", {"total": 1, "tipos": [claraboia]}))
    alturas = [v.position.z() for v in bibliotecas.carregar(pecas[0]).groups[0].mesh.vertices]
    assert min(alturas) == pytest.approx(0) and "Vão" in avisos[0] and "outro tipo" in avisos[1]


def test_erros(falso, monkeypatch):
    texto = falso["familia"]("Etiqueta", {"erro": "não é um objeto 3D"})
    with pytest.raises(ValueError, match="3D"):
        converter(texto)
    with pytest.raises(ValueError, match="fechou"):
        converter(falso["familia"]("Nada", None))
    assert not revit.pasta_da_biblioteca().exists() or not any(revit.pasta_da_biblioteca().iterdir())
    monkeypatch.setattr(revit, "instalado", lambda: None)
    with pytest.raises(ValueError, match="2026"):
        revit.Leitura([texto])


def test_menu_abrir_e_biblioteca(falso, app, monkeypatch):
    from conftest import abrir_janela, fechar_janela
    from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

    from archbim import aba_integracao
    mesa = falso["familia"]("Mesa", {"total": 2, "tipos": [tipo("A", cubo("Vidro")), tipo("B", cubo("Vidro", 2))]})
    ruim = falso["familia"]("Etiqueta", {"erro": "não é um objeto 3D"})
    vistos, tipos = [], []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Ok)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: vistos.append(a[2]))
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a, **k: (tipos.append(a[3]) or "B", True))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a, **k: ([str(mesa)], ""))
    assert ".rfa" in casca.ABRIVEIS and ".rfa" not in casca.FECHADOS and ".rvt" in casca.FECHADOS
    w, c = abrir_janela()
    try:
        fn = next(i[3] for i in dict(aba_integracao.grupos(c))["Importar"] if ".rfa" in i[0])
        assert fn().name == "Mesa - B" and tipos == [["A", "B"]] and not vistos
        assert type(w.viewport.active_tool).__name__ == "PlaceGroupTool"
        w.viewport.set_active_tool(None)
        assert w.open_path(mesa) is not False and falso["abriu"] == 1        # a segunda vez não abre o Revit
        assert type(w.viewport.active_tool).__name__ == "PlaceGroupTool"
        monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a, **k: ([str(mesa), str(ruim)], ""))
        assert list(fn()) == [mesa] and "Etiqueta.rfa não entrou" in vistos[-1]
        monkeypatch.setattr(revit, "instalado", lambda: None)
        assert c.inserir_arquivo(ruim) is None and "Revit 2026" in vistos[-1]
        assert c.inserir_arquivo(mesa) is not None                           # convertida: abre sem o Revit
    finally:
        fechar_janela(w)


@pytest.mark.skipif(os.name != "nt", reason="só no Windows")
def test_leitor_compilado_acompanha_o_programa():
    from core.paths import app_root
    pasta = app_root() / "resources" / "revit"
    assert (pasta / "ArchBIMRevit.dll").read_bytes()[:2] == b"MZ"
    assert "ArchBIMRevit.dll" in (pasta / "compilar.py").read_text(encoding="utf-8")
