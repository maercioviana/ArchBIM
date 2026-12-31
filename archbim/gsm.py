# SPDX-License-Identifier: GPL-3.0-or-later
"""Objetos do ArchiCAD (.gsm) lidos direto do arquivo, sem o ArchiCAD.

O arquivo é um índice de seções: os scripts GDL, a tabela de parâmetros com os valores salvos e, em alguns, a
geometria pronta em binário (``gsm_binario``). O script 3D roda em ``gdl``. As macros que o objeto chama são procuradas ao lado dele, nas pastas da
biblioteca e, se houver, nas bibliotecas do ArchiCAD instalado neste computador.
"""
from __future__ import annotations

import mmap
import os
import struct
import zlib
from functools import lru_cache
from pathlib import Path

import numpy as np
from PySide6.QtGui import QVector3D

from . import gdl, gsm_binario

_REAIS = (2, 3, 4)                 # comprimento, ângulo, número real
_TEXTO, _TITULOS, _DICIONARIO = 12, (14, 15), 18
_GRAVADOS = (b"WW", b"mm")          # no Windows e no Mac; o resto é igual
_RESERVADOS = {"CON", "PRN", "AUX", "NUL", *(f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10))}
#: Subtipo «abertura de parede» (portas e janelas): o desenho tem y para cima e z para fora da parede.
_VAO = bytes.fromhex("89a8cd6ab269c54e936ccb1da7032a92")
#: Tons para as superfícies, que o arquivo só cita pelo número que têm no ArchiCAD.
_TONS = ((0.82, 0.80, 0.76), (0.63, 0.50, 0.38), (0.55, 0.58, 0.62), (0.74, 0.66, 0.54), (0.44, 0.47, 0.50),
         (0.69, 0.73, 0.70), (0.52, 0.41, 0.33), (0.86, 0.84, 0.82))
# shortcut: acima disto as faces entram trianguladas, sem juntar as coplanares.
_MAX_FUNDIR = 6000
_MAX_ENTRADAS = 20000
#: pasta das macros e símbolos 2D de um .lcf: os outros objetos os chamam, mas a biblioteca não os lista
SEM_DESENHO = "Sem desenho 3D"
_MAX_OBJETO = 256 << 20           # um objeto descompactado maior que isto não é de verdade


class Gsm:
    def __init__(self, dados: bytes, nome: str):
        self.nome, self.secoes, self.binarios = nome, {}, {}
        try:
            if dados[:4] == b"\0\x70\0\0":
                return self._muito_antigo(dados)
            if dados[:2] not in _GRAVADOS:
                raise ValueError("o arquivo não parece um objeto do ArchiCAD (.gsm)")
            inicio, tamanho = struct.unpack_from("<II", dados, 0x34)
            for i in range(tamanho // 16):
                tag, onde, quanto, numero = struct.unpack_from("<4sIII", dados, inicio + 16 * i)
                if tag == b"NBD3":
                    self.binarios[numero] = dados[onde + 16:onde + quanto]
                self.secoes.setdefault(tag[::-1].decode("latin-1"), dados[onde:onde + quanto])
            self.parametros = self._parametros(self.secoes["PARD"])
            self.chamados = dict(self._chamados(self.secoes.get("MCRS", b"")))
        except (struct.error, KeyError, IndexError):
            raise ValueError("o arquivo .gsm está danificado ou é de uma versão que o ArchBIM não conhece") from None

    def _muito_antigo(self, dados):
        """Objetos do ArchiCAD 6 e anteriores: lugares fixos, só com medidas entre os parâmetros."""
        lugar = struct.unpack_from("<13I", dados, 0)
        self.secoes = {"3DSC": bytes(16) + dados[lugar[3]:lugar[3] + lugar[4]]}
        p = dados[lugar[9]:lugar[9] + lugar[10]]
        self.parametros = {p[o:o + 1].decode("latin-1").lower(): struct.unpack_from("<d", p, o + 40)[0]
                           for o in range(64, len(p) - 47, 48) if p[o:o + 1].isalpha()}
        self.binarios, self.chamados = {1: dados[lugar[11]:lugar[11] + lugar[12]]}, {}

    @staticmethod
    def _chamados(p):
        """(macro, identidade dela): há macros de mesmo nome e versão diferente nas bibliotecas."""
        o = 22
        while o + 6 < len(p):
            letras = struct.unpack_from("<I", p, o + 2)[0]
            fim = o + 6 + 2 * letras
            yield p[o + 6:fim].decode("utf-16-le", "replace").lower(), p[fim:fim + 32]
            o = fim + 32

    @staticmethod
    def _parametros(p) -> dict:
        versao = struct.unpack_from("<H", p, 6)[0]
        if versao < 0x14:
            return _parametros_antigos(p)
        # do ArchiCAD 22 em diante a tabela começa noutro lugar; o registro cresceu no 17
        base, registro = (0x41, 72) if versao >= 0x1B else (0x70, 72 if versao >= 0x16 else 64)
        saida = {}
        for i in range(struct.unpack_from("<I", p, base)[0]):
            o = base + 16 + registro * i
            tipo, d1, d2 = struct.unpack_from("<3I", p, o)
            tipo &= 0xFF
            if tipo in _TITULOS:
                continue
            nome = p[o + 24:o + 56].split(b"\0")[0].decode("latin-1").lower()
            onde, quanto = struct.unpack_from("<2I", p, o + 56)
            if registro == 64:                          # sem o tamanho: o texto vai até o zero
                quanto = len(p) if d1 else 2048
            area = p[base + onde:base + onde + quanto]
            area = area[:len(area) & ~1]
            if tipo == _DICIONARIO:
                saida[nome] = {}
            elif d1:
                saida[nome] = _vetor(tipo, d1, d2, area)
            elif tipo == _TEXTO:
                saida[nome] = area.decode("utf-16-le", "replace").split("\0")[0]
            else:
                saida[nome] = float(struct.unpack_from("<d" if tipo in _REAIS else "<i", p, o + 16)[0])
        return saida

    def script(self, tag: str) -> str:
        texto = self.secoes.get(tag, b"")[16:]
        if not texto and not (tag == "3DSC" and self.binarios):
            return ""
        try:
            texto = texto.decode("utf-8-sig")
        except UnicodeDecodeError:                      # objetos antigos: página de código do Windows
            texto = texto.decode("cp1252", "replace")
        if tag == "3DSC" and self.binarios and not texto.strip("\0 \r\n\t"):
            return "BINARY 1"                           # só o desenho pronto, sem script que o mostre
        if sum(ord(c) < 9 or 13 < ord(c) < 32 for c in texto[:400].rstrip("\0")) > 8:
            raise ValueError("o objeto está protegido por senha")
        return texto.rstrip("\0")


def _parametros_antigos(p) -> dict:
    """ArchiCAD 8 e anteriores: registros de tamanho variável, com o número sempre real e o texto depois do nome."""
    saida, o = {}, 0x70
    for _ in range(struct.unpack_from("<H", p, 0x32)[0]):
        tamanho, tipo, d1, _d2 = struct.unpack_from("<4I", p, o)
        if tamanho < 32:
            raise IndexError
        nome, _, resto = p[o + 24:o + tamanho].partition(b"\0")
        tipo &= 0xFF
        # shortcut: listas ficam de fora (nenhum arquivo de exemplo as tinha); ler quando aparecer um
        if tipo not in _TITULOS and not d1:
            saida[nome.decode("latin-1").lower()] = (
                resto.split(b"\0")[0].decode("cp1252", "replace") if tipo == _TEXTO else struct.unpack_from("<d", p, o + 16)[0])
        o += tamanho
    return saida


def _vetor(tipo, d1, d2, area):
    n = d1 * (d2 or 1)
    if tipo == _TEXTO:
        valores = (area.decode("utf-16-le", "replace").split("\0") + [""] * n)[:n]
    else:
        valores = [float(v) for v in struct.unpack_from(f"<{n}{'d' if tipo in _REAIS else 'i'}", area)]
    v = gdl.Vetor()
    v.d1, v.d2 = d1, d2
    for i in range(d1):
        if d2:
            linha = v[i + 1] = gdl.Vetor(enumerate(valores[i * d2:(i + 1) * d2], 1))
            linha.d1 = d2
        else:
            v[i + 1] = valores[i]
    return v


# ---- Onde estão as macros --------------------------------------------------------
def _abrir(dados: bytes) -> bytes:
    """O objeto como estava antes de entrar no .lcf, que costuma compactá-lo."""
    if dados[:2] in _GRAVADOS:
        return dados
    z = zlib.decompressobj()
    aberto = z.decompress(dados, _MAX_OBJETO)
    if z.unconsumed_tail or aberto[:2] not in _GRAVADOS:
        raise zlib.error("não é um objeto")
    return aberto


def _recipiente(b, inicio=0, pai=()):
    """(nome, começo, tamanho, pastas) dos .gsm num .lcf ou .libpack, que é um arquivo com pastas dentro."""
    if b[inicio:inicio + 4] != b"GLCF":
        return
    p = b.find(b"FLDR", inicio, inicio + 256)
    abertas = []                                        # [nome, quantos itens ainda faltam nela]
    while 0 <= p < len(b) - 0x58:
        tag = b[p:p + 4]
        while abertas and abertas[-1][1] <= 0:
            abertas.pop()
        if abertas:
            abertas[-1][1] -= 1
        if tag == b"FLDR":
            letras = struct.unpack_from(">I", b, p + 0x38)[0]
            nome = b[p + 0x3C:p + 0x3C + 2 * letras].decode("utf-16-be", "replace")
            abertas.append([nome, struct.unpack_from(">I", b, p + 0x0C)[0]])
            p += 0x3C + 2 * letras
        elif tag == b"FILE":
            total, dados, letras = (struct.unpack_from(">I", b, p + k)[0] for k in (0x10, 0x40, 0x54))
            nome = b[p + 0x58:p + 0x58 + 2 * letras].decode("utf-16-be", "replace")
            pastas = (*pai, *(n for n, _ in abertas))
            if nome.lower().endswith(".gsm"):
                yield nome, p + total - dados, dados, pastas
            elif nome.lower().endswith(".lcf"):
                yield from _recipiente(b, p + total - dados, pastas)
            if not total:
                return
            p += total
        else:
            return


def pasta_da_biblioteca() -> Path:
    return Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Documents" / "ArchBIM" / "Biblioteca ArchiCAD"


def _nome_de_arquivo(nome: str) -> str:
    """Um nome que o Windows aceita e que não sai da pasta."""
    limpo = "".join("_" if c in '<>:"/\\|?*' or ord(c) < 32 else c for c in nome)[:100].strip(" .")
    return "_" + limpo if not limpo or limpo.split(".")[0].upper() in _RESERVADOS else limpo


def extrair(caminho):
    """Tira os objetos de um .lcf para a biblioteca: (pasta, quantos têm desenho 3D, quantos não deu para ler)."""
    caminho = Path(caminho)
    destino, bons, ruins = pasta_da_biblioteca() / _nome_de_arquivo(caminho.stem), 0, 0
    with open(caminho, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as b:
        if b[:4] != b"GLCF":
            raise ValueError("o arquivo não parece uma biblioteca do ArchiCAD (.lcf)")
        for nome, onde, quanto, pastas in _recipiente(b):
            try:
                dados = _abrir(b[onde:onde + quanto])
                desenha = bool(Gsm(dados, nome).script("3DSC").strip())
                pasta = destino.joinpath(*(() if desenha else (SEM_DESENHO,)), *map(_nome_de_arquivo, pastas))
                pasta.mkdir(parents=True, exist_ok=True)
                (pasta / _nome_de_arquivo(nome)).write_bytes(dados)
                bons += desenha
            except (zlib.error, ValueError):            # protegido por senha ou danificado
                ruins += 1
    return destino, bons, ruins


def _pastas_do_archicad() -> list:
    base = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "GRAPHISOFT"
    return sorted((p for p in base.glob("Arch*") if p.is_dir()), reverse=True)


@lru_cache(maxsize=1)
def _indice_archicad() -> dict:
    """{macro: [(arquivo, começo, tamanho)]} das bibliotecas do ArchiCAD instalado; vazio se não houver."""
    indice = {}
    for programa in _pastas_do_archicad():
        for arquivo in sorted([*programa.glob("*Library*/**/*"), *programa.glob("*.lcf")],
                              key=lambda a: a.suffix.lower() != ".libpack"):
            if arquivo.suffix.lower() not in (".lcf", ".libpack") or "Migration" in str(arquivo):
                continue
            try:
                with open(arquivo, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as b:
                    for nome, onde, quanto, _ in _recipiente(b):
                        indice.setdefault(nome[:-4].lower(), []).append((arquivo, onde, quanto))
            except (OSError, ValueError, struct.error):
                continue
    return indice


def _arquivos_ao_lado(pastas) -> dict:
    achados, saldo = {}, _MAX_ENTRADAS
    for pasta in pastas:
        for raiz, _dirs, nomes in os.walk(pasta):
            for nome in nomes:
                if nome.lower().endswith(".gsm"):
                    achados.setdefault(nome[:-4].lower(), []).append((Path(raiz) / nome, 0, -1))
            saldo -= len(nomes) + 1
            if saldo < 0:
                return achados
    return achados


class Macros:
    def __init__(self, caminho: Path):
        from .bibliotecas import pastas_do_usuario
        self.lidas, self.quais = {}, {}
        self.ao_lado = _arquivos_ao_lado([caminho.parent, pasta_da_biblioteca(), *pastas_do_usuario()])

    def anotar(self, objeto):
        """Guarda quais versões das macros este objeto chama."""
        for nome, qual in objeto.chamados.items():
            self.quais.setdefault(nome, qual)
        return objeto

    def __call__(self, nome: str):
        chave = nome.lower().removesuffix(".gsm")
        if chave not in self.lidas:
            self.lidas[chave] = self._ler(chave)
        return self.lidas[chave]

    def _ler(self, chave):
        qual, reserva = self.quais.get(chave, b""), None
        for lugar in (lambda: self.ao_lado, _indice_archicad):
            for arquivo, onde, quanto in lugar().get(chave, ()):
                try:
                    with open(arquivo, "rb") as f:
                        f.seek(onde)
                        dados = f.read(quanto)
                    dados = _abrir(dados)
                    if dados[0x48:0x68] == qual:
                        return self.anotar(Gsm(dados, chave))
                    if reserva is None or dados[0x48:0x58] == qual[:16] != reserva[0x48:0x58]:
                        reserva = dados
                except (OSError, zlib.error):
                    continue
            if reserva and not qual:
                break
        try:
            return self.anotar(Gsm(reserva, chave)) if reserva else None
        except ValueError:
            return None


# ---- Para a cena -----------------------------------------------------------------
def ler(caminho):
    """(faces, cores, avisos): as faces em metros, com z para cima, e o que não deu para ler."""
    caminho = Path(caminho)
    objeto = Gsm(caminho.read_bytes(), caminho.stem)
    macros = Macros(caminho)
    macros.anotar(objeto)
    maquina = gdl.Maquina(macros)
    avisos = set()
    try:
        maquina.rodar(objeto)
    except (gdl.GdlErro, RecursionError) as erro:       # o que já foi desenhado aproveita-se
        avisos.add(str(erro) or "as macros chamam umas às outras sem parar")
    if maquina.faltam:
        avisos.add("macros não encontradas: " + ", ".join(sorted(maquina.faltam)))
    corpos = maquina.corpos
    if _VAO in objeto.secoes.get("ANCS", b""):
        em_pe = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1.0]])
        corpos = [c.levar(em_pe) for c in corpos]
    return corpos, maquina.cores, sorted(avisos | maquina.avisos)


def carregar(cena, caminho) -> list:
    """Põe o objeto em ``cena`` como um grupo e devolve os avisos."""
    from core.group import Group
    from core.materials import Material, register

    corpos, cores, avisos = ler(caminho)
    nomes = {}

    def atributos(mat):
        if mat not in nomes:
            if isinstance(mat, str):
                m = Material(mat, color=cores.get(mat, _TONS[len(nomes) % len(_TONS)]))
            else:
                m = Material(f"Superfície {int(gdl.num(mat))}", color=_TONS[int(gdl.num(mat)) % len(_TONS)])
            m.name = register(cena.materials, m)
            nomes[mat] = m.face_attrs()
        return nomes[mat]

    malha = malha_de(corpos, atributos)
    if malha.faces:
        cena.groups.append(Group(malha, name=Path(caminho).stem))
    return avisos


def malha_de(corpos, atributos):
    """Uma malha com as ``faces`` [(contornos, material)] de cada corpo; ``atributos(material)`` dá os da face."""
    from core.history import soften_by_angle
    from core.mesh import Mesh
    from formats.fuse import fuse_coplanar_loops

    malha = Mesh()
    for corpo in corpos:
        inteiras, soltas = [], []
        for loops, mat in corpo.faces:
            if len(loops[0]) > 3 and gdl.F.plana(loops):
                inteiras.append((loops, atributos(mat)))
            else:
                soltas += [(t, atributos(mat)) for t in gdl.F.triangular(loops)]
        soltas = [([QVector3D(*p) for p in t], a) for t, a in soltas if np.linalg.norm(gdl.F.normal(t)) > 1e-10]
        regioes = [([QVector3D(*p) for p in l[0]], [[QVector3D(*p) for p in c] for c in l[1:]], a, None) for l, a in inteiras]
        regioes += (fuse_coplanar_loops(soltas) if len(soltas) <= _MAX_FUNDIR else [(p, [], a, [p]) for p, a in soltas])
        for fora, furos, a, originais in regioes:
            try:
                novas = [malha.add_face(fora, furos or None)]
            except Exception:  # noqa: BLE001 - região irregular: entra em pedaços
                novas = []
                for p in originais or ([QVector3D(*q) for q in t] for t in
                                       gdl.F.triangular([[(q.x(), q.y(), q.z()) for q in c] for c in (fora, *furos)])):
                    try:
                        novas.append(malha.add_face(p))
                    except ValueError:                  # triângulo que some na tolerância da malha
                        continue
            for f in novas:
                f.attrs.update(a)
    if malha.faces:
        for e in soften_by_angle(malha.edges, 25.0)[0]:
            e.soft = True
    return malha
