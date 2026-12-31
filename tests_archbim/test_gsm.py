# SPDX-License-Identifier: GPL-3.0-or-later
"""Objetos do ArchiCAD (.gsm). Os arquivos são montados aqui: nenhum objeto da Graphisoft entra no repositório."""
import struct

import numpy as np
import pytest

from archbim import bibliotecas, gdl, gsm, gsm_binario
from core.scene import Scene

COMPRIMENTO, INTEIRO, TEXTO = 2, 0, 12


def arquivo(script, parametros=(), mestre="", chama=(), quem=b"\0" * 32, subtipo=b""):
    """Um .gsm como o ArchiCAD grava: índice de seções, tabela de parâmetros e scripts em UTF-8."""
    registros, area = b"", b""
    inicio = 0x10 + 72 * len(parametros)
    for nome, tipo, valor in parametros:
        d1, cru, onde = 0, b"\0" * 8, 0
        dados = b""
        if tipo == TEXTO:
            dados = valor.encode("utf-16-le") + b"\0\0"
        elif isinstance(valor, list):
            d1, dados = len(valor), struct.pack(f"<{len(valor)}d", *valor)
        else:
            cru = struct.pack("<d", valor) if tipo == COMPRIMENTO else struct.pack("<ii", valor, 0)
        if dados:
            onde = inicio + len(area)
            area += dados
        registros += (struct.pack("<3I", tipo, d1, 0) + b"\0" * 4 + cru + nome.encode().ljust(32, b"\0")
                      + struct.pack("<2I", onde, len(dados)) + b"\0" * 8)
    pard = b"DRAPWW\x1b".ljust(0x41, b"\0") + struct.pack("<I", len(parametros)) + b"\0" * 12 + registros + area
    mcrs = b"\0" * 18 + struct.pack("<I", len(chama))
    for nome, qual in chama:
        mcrs += struct.pack("<HI", 1, len(nome)) + nome.encode("utf-16-le") + qual
    texto = lambda t: b"\0" * 16 + b"\xef\xbb\xbf" + t.encode()  # noqa: E731
    secoes = {"PARD": pard, "MCRS": mcrs, "1DSC": texto(mestre), "3DSC": texto(script), "ANCS": b"\0" * 16 + subtipo}
    corpo, indice, onde = b"", b"", 0x80 + 16 * len(secoes)
    for tag, dados in secoes.items():
        indice += tag.encode()[::-1] + struct.pack("<3I", onde + len(corpo), len(dados), 0)
        corpo += dados
    cabeca = b"WW".ljust(0x34, b"\0") + struct.pack("<II", 0x80, len(indice))
    return cabeca.ljust(0x48, b"\0")[:0x48] + quem.ljust(0x38, b"\0") + indice + corpo


@pytest.fixture
def ler(tmp_path, monkeypatch):
    monkeypatch.setattr(gsm, "_indice_archicad", dict)          # como num computador sem o ArchiCAD
    monkeypatch.setattr(bibliotecas, "pastas_do_usuario", list)

    def f(script, *a, **k):
        (tmp_path / "peca.gsm").write_bytes(arquivo(script, *a, **k))
        return gsm.ler(tmp_path / "peca.gsm")
    return f


def caixa(corpos):
    p = np.array([q for c in corpos for loops, _ in c.faces for r in loops for q in r])
    return [round(float(v), 4) for v in (*p.min(0), *p.max(0))]


def volume(corpos):
    return sum(float(np.dot(t[0], np.cross(t[1], t[2]))) for c in corpos for t, _m in c.triangulos()) / 6


def test_parametros_salvos_mandam_na_medida(ler):
    corpos, _cores, avisos = ler("BLOCK A, B, h[2]", [("A", COMPRIMENTO, 0.6), ("B", COMPRIMENTO, 0.4), ("h", COMPRIMENTO, [1.0, 0.75])])
    assert avisos == [] and caixa(corpos) == [0, 0, 0, 0.6, 0.4, 0.75]
    assert volume(corpos) == pytest.approx(0.6 * 0.4 * 0.75)


def test_lacos_desvios_e_sub_rotina_do_mestre(ler):
    corpos, _c, avisos = ler("""
        n = 3
        FOR i = 1 TO n
            IF i = 2 THEN : lado = 0.2 : ELSE : lado = 0.1 : ENDIF
            GOSUB "perna"
            ADDX 1
        NEXT i
        DEL n
        IF modelo = "alto" THEN
            ADDZ 1' : BLOCK 1, 1, 6" : DEL 1
        ENDIF
        END""", [("modelo", TEXTO, "alto")], mestre='GOTO "fim"\n"perna":\nBLOCK lado, lado, 1\nRETURN\n"fim":\n')
    assert avisos == [] and len(corpos) == 4
    assert volume(corpos) == pytest.approx(0.01 + 0.04 + 0.01 + 0.1524)
    assert caixa(corpos[3:]) == [0, 0, 0.3048, 1, 1, 0.4572]


def test_corte_grupo_e_furo(ler):
    corpos, _c, avisos = ler("""
        CUTPLANE 0, 0, 0.5
        BLOCK 1, 1, 1
        CUTEND
        ADDX 2
        GROUP "a" : BLOCK 1, 1, 1 : ENDGROUP
        GROUP "b" : ADDZ 0.5 : BLOCK 1, 1, 1 : DEL TOP : ENDGROUP
        r = SUBGROUP("a", "b")
        PLACEGROUP r
        ADDX 2
        PRISM_ 10, 1,  0,0,15, 1,0,15, 1,1,15, 0,1,15, 0,0,-1,
                       .25,.25,15, .75,.25,15, .75,.75,15, .25,.75,15, .25,.25,-1""")
    assert avisos == [] and volume(corpos) == pytest.approx(0.5 + 0.5 + 0.75)
    assert caixa(corpos) == [0, 0, 0, 5, 1, 1]


def test_solidos_redondos_fecham(ler):
    for script, esperado in (("CYLIND 1, 0.5", np.pi / 4), ("SPHERE 0.5", np.pi / 6), ("CONE 1, 0.5, 0.25, 90, 90", np.pi * 0.4375 / 3),
                             ("REVOLVE 2, 360, 3, 0, 0.5, 0, 1, 0.5, 0", np.pi / 4),
                             ("EXTRUDE 5, 0, 0, 2, 63, 0,0,0, 1,0,0, 1,1,0, 0,1,0, 0,0,-1", 2)):
        corpos, _c, avisos = ler("RESOL 72\n" + script)
        assert avisos == [] and volume(corpos) == pytest.approx(esperado, rel=0.01), script


def test_porta_fica_em_pe(ler):
    """Em portas e janelas o desenho tem y para cima."""
    corpos, _c, _a = ler("BLOCK 0.9, 2.1, 0.04", subtipo=gsm._VAO)
    x0, y0, z0, x1, y1, z1 = caixa(corpos)
    assert (x1 - x0, round(y1 - y0, 4), z0, z1) == (0.9, 0.04, 0, 2.1)


def test_macro_da_versao_certa(ler, tmp_path):
    velha, nova = b"v" * 32, b"n" * 32
    for pasta, qual, lado in (("a", velha, 1), ("b", nova, 2)):
        (tmp_path / pasta).mkdir()
        (tmp_path / pasta / "Cubo.gsm").write_bytes(
            arquivo(f"BLOCK t, t, {lado}\nEND 7", [("t", COMPRIMENTO, 1.0)], quem=qual))
    corpos, _c, avisos = ler('CALL "Cubo" PARAMETERS t = 0.5 RETURNED_PARAMETERS r\nADDX r\nBLOCK 1, 1, 1', chama=[("Cubo", nova)])
    assert avisos == [] and caixa(corpos[:1]) == [0, 0, 0, 0.5, 0.5, 2] and caixa(corpos[1:])[0] == 7


def test_o_que_falta_vira_aviso(ler, tmp_path):
    corpos, _c, avisos = ler('BLOCK 1, 1, 1\nCALL "NaoTem" PARAMETERS ALL\nINVENTADO 3\nBLOCK 1, 1, 1')
    assert len(corpos) == 2 and "macros não encontradas: NaoTem" in avisos and any("INVENTADO" in a for a in avisos)
    with pytest.raises(ValueError, match="NaoTem"):
        (tmp_path / "peca.gsm").write_bytes(arquivo('CALL "NaoTem"'))
        bibliotecas.carregar(tmp_path / "peca.gsm")
    for ruim in (b"", b"PK\x03\x04", b"WW" + b"\xff" * 200):
        (tmp_path / "peca.gsm").write_bytes(ruim)
        with pytest.raises(ValueError):
            gsm.ler(tmp_path / "peca.gsm")


def test_script_que_nao_termina_para(ler, monkeypatch):
    monkeypatch.setattr(gdl, "PASSOS", 5000)
    corpos, _c, avisos = ler("BLOCK 1, 1, 1\nWHILE 1 DO\n x = 1\nENDWHILE")
    assert len(corpos) == 1 and any("não termina" in a for a in avisos)


def test_entra_como_componente_com_materiais(ler, tmp_path):
    ler('MATERIAL 5\nBLOCK 1, 1, 1\nDEFINE MATERIAL "vermelho" 2, 1, 0, 0\nMATERIAL "vermelho"\nADDZ 1\nBLOCK 1, 1, 1')
    cena, avisos = Scene(), []
    comp = bibliotecas.componente(cena, tmp_path / "peca.gsm", avisos=avisos)
    assert comp.name == "peca" and len(comp.mesh.faces) == 12 and avisos == []
    assert len({f.attrs["mat"] for f in comp.mesh.faces}) == 2 and set(cena.materials) >= {"Superfície 5", "vermelho"}
    assert tuple(cena.materials["vermelho"].color[:3]) == (1, 0, 0)


def test_gsm_aparece_na_biblioteca_e_lcf_abre(tmp_path):
    from archbim import casca
    for nome in ("mesa.gsm", "tudo.lcf"):
        (tmp_path / nome).write_bytes(b"x")
    assert [a.name for a in bibliotecas.listar(tmp_path)["arquivos"]] == ["mesa.gsm"]
    assert ".gsm" in casca.ABRIVEIS and ".gsm" not in casca.FECHADOS and ".lcf" in casca.ABRIVEIS and ".lcf" not in casca.FECHADOS


def test_menu_importar_e_abrir_prendem_o_objeto_ao_cursor(ler, app, tmp_path, monkeypatch):
    from conftest import abrir_janela, fechar_janela
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    from archbim import aba_integracao
    ler('BLOCK 1, 1, 1\nCALL "NaoTem"')
    vistos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: vistos.append(a[2]))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(tmp_path / "peca.gsm"), ""))
    w, c = abrir_janela()
    try:
        itens = dict(aba_integracao.grupos(c))["Importar"]
        fn = next(i[3] for i in itens if ".gsm" in i[0])
        assert fn().name == "peca" and "NaoTem" in vistos[-1]
        assert type(w.viewport.active_tool).__name__ == "PlaceGroupTool"
        w.viewport.set_active_tool(None)
        assert w.open_path(tmp_path / "peca.gsm") is not False
        assert type(w.viewport.active_tool).__name__ == "PlaceGroupTool" and len(vistos) == 2
    finally:
        fechar_janela(w)


# ---- desenho em binário, versões antigas e bibliotecas .lcf ---------------------------------------------------
def tetraedro(versao=4017):
    """Um corpo no formato do bloco 3DBN, na disposição da versão."""
    cabeca, corpo, faixas, pol, ar, real, mat = gsm_binario._DISPOSICOES[versao]
    pontos = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
    arestas = [(0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)]
    voltas = [(-3, -2, -1), (1, 5, -4), (2, 6, -5), (3, 4, -6)]
    longo = pol == 32
    dados = bytearray(cabeca + corpo)
    struct.pack_into("<7I", dados, 0, versao, 0, 1, 4, 12, 6, 4)
    struct.pack_into("<I", dados, 48, 1)
    struct.pack_into("<8i", dados, faixas, 1, 4, 1, 12, 1, 6, 1, 4)
    for i in range(4):
        r = [0] * (pol // 4)
        r[1 if longo else 0] = 1 << 16
        r[(4 if longo else 3):(6 if longo else 5)] = 3 * i, 3 * i + 2
        dados += struct.pack(f"<{len(r)}i", *r)
    dados += struct.pack("<12i", *(s for v in voltas for s in v))
    for a in arestas:
        r = [0] * (ar // 4)
        r[(2 if longo else 1):(4 if longo else 3)] = a
        dados += struct.pack(f"<{len(r)}i", *r)
    dados += struct.pack("<12" + real[1:].replace("f4", "f").replace("f8", "d"), *(c for p in pontos for c in p))
    m = bytearray(mat)
    m[:4] = b"Aco\0"
    struct.pack_into("<3H", m, 34, 65535, 0, 0)
    return bytes(dados + m)


@pytest.mark.parametrize("versao", sorted(gsm_binario._DISPOSICOES))
def test_desenho_em_binario_de_cada_versao(versao):
    (corpo,), ((nome, cor),) = gsm_binario.ler(tetraedro(versao))
    assert (nome, cor) == ("Aco", (1.0, 0.0, 0.0)) and [m for _l, m in corpo] == [1] * 4
    assert sorted({p for loops, _m in corpo for p in loops[0]}) == [(0, 0, 0), (0, 0, 1), (0, 1, 0), (1, 0, 0)]


def test_binario_cortado_e_recusado():
    with pytest.raises(ValueError):
        gsm_binario.ler(tetraedro()[:300])


def pard(versao, parametros):
    """A tabela de parâmetros do ArchiCAD 8 (registros soltos), do 10 ao 16 (64 bytes) e do 17 ao 21 (72)."""
    dados = bytearray(b"DRAPWW" + struct.pack("<H", versao)).ljust(0x70, b"\0")
    if versao < 0x14:
        struct.pack_into("<H", dados, 0x32, len(parametros))
        for nome, valor in parametros:
            r = (nome.encode() + b"\0\0").ljust(8, b"\0")
            dados += struct.pack("<4Id", 24 + len(r), COMPRIMENTO, 0, 0, valor) + r
        return bytes(dados)
    dados += struct.pack("<I", len(parametros)) + bytes(12)
    for nome, valor in parametros:
        r = struct.pack("<4Id", COMPRIMENTO, 0, 0, 0, valor) + nome.encode().ljust(32, b"\0")
        dados += r.ljust(64 if versao < 0x16 else 72, b"\0")
    return bytes(dados)


@pytest.mark.parametrize("versao", [0x10, 0x14, 0x15, 0x16, 0x1A])
def test_parametros_das_versoes_antigas(versao):
    medidas = [("A", 0.6), ("B", 0.4), ("altura_do_assento", 0.45)]
    assert gsm.Gsm._parametros(pard(versao, medidas)) == {n.lower(): v for n, v in medidas}


def lcf(objetos):
    """Uma biblioteca com uma pasta e os objetos [(nome, dados)] dentro."""
    letras = lambda t: struct.pack(">I", len(t)) + t.encode("utf-16-be")  # noqa: E731
    saida = b"GLCF".ljust(32, b"\0") + b"FLDR" + bytes(8) + struct.pack(">I", len(objetos)) + bytes(0x28) + letras("Mesas")
    for nome, dados in objetos:
        cabeca = b"FILE".ljust(0x54, b"\0") + letras(nome)
        r = bytearray(cabeca + dados)
        struct.pack_into(">I", r, 0x10, len(r))
        struct.pack_into(">I", r, 0x40, len(dados))
        saida += r
    return saida + bytes(0x60)


def test_lcf_vira_pasta_da_biblioteca_e_nada_sai_dela(tmp_path, monkeypatch):
    import zlib
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    bom = arquivo("BLOCK 1, 2, 3")
    (tmp_path / "Moveis.lcf").write_bytes(lcf([("mesa.gsm", zlib.compress(bom)), ("..\\..\\fora.gsm", zlib.compress(bom)),
                                               ("fechada.gsm", b"\x01\x02protegido"), ("macro.gsm", zlib.compress(arquivo("")))]))
    pasta, bons, ruins = gsm.extrair(tmp_path / "Moveis.lcf")
    assert (pasta.name, bons, ruins) == ("Moveis", 2, 1)
    assert {p.parent for p in tmp_path.rglob("*.gsm")} == {pasta / "Mesas", pasta / gsm.SEM_DESENHO / "Mesas"}
    assert list(bibliotecas.listar(pasta)["pastas"]) == ["Mesas"]
    assert ("Biblioteca ArchiCAD: Moveis", pasta) in bibliotecas.pastas()
    monkeypatch.setattr(gsm, "_indice_archicad", dict)
    cena = Scene()
    assert gsm.carregar(cena, pasta / "Mesas" / "mesa.gsm") == [] and len(cena.groups) == 1
