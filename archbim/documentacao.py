# SPDX-License-Identifier: GPL-3.0-or-later
"""Documentação: listas (schedules), cotas automáticas, modelos de visibilidade, revisões e pacote de publicação.

Reúne o que o ArchiCAD chama de Schedules, Auto-dimension, Graphic Overrides/Model View Options, Revision History e
Publisher, e o que o Revit chama de Schedules, View Templates/Filters, Revisions e Publish.
"""
from __future__ import annotations

import csv
import datetime
import math
from pathlib import Path

from PySide6.QtGui import QMatrix4x4, QVector3D

from core.dimension import Dimension
from core.history import AddDimensionCommand, CompoundCommand, HideCommand, SetPluginDataCommand

from . import ambiente as AM
from . import elementos as E
from . import formas_parede as FP
from . import geometria as G
from . import integracao as IT
from . import rampa as RP
from . import revolver as RV
from .molduras import _volume

# ---- listas -------------------------------------------------------------------------------------------
#: nome -> (tipos incluídos, [(coluna, função(d, g, cena) -> valor)])
LISTAS = {}


def _pavimento_de(cena, z):
    """O pavimento cuja cota é a mais alta sem passar de ``z`` (com meia folga)."""
    pisos = sorted(E.projeto(cena)["pavimentos"], key=lambda p: p["cota"])
    nome = pisos[0]["nome"]
    for p in pisos:
        if p["cota"] <= z + 0.05:
            nome = p["nome"]
    return nome


def volume_do_grupo(g) -> float:
    # por triângulos: o furo pode vir em qualquer sentido, e a soma dos contornos o contava ao contrário
    volume = _volume([[(p.x(), p.y(), p.z()) for p in t] for f in g.mesh.faces for t in f.triangulate()])
    return abs(volume * (g.xform.determinant() if g.xform is not None else 1.0))


def _comprimento(d):
    pts = d.get("pontos") or []
    ciclo = pts + pts[:1] if d.get("fechada") else pts
    return sum(math.dist(a[:2], b[:2]) for a, b in zip(ciclo, ciclo[1:]))


def _area_poligono(d):
    return G.area_laje(d)


_BASE = (("N°", lambda d, g, c: d["id"][:6]), ("Pavimento", lambda d, g, c: _pavimento_de(c, d.get("z", 0.0))))
LISTAS["Portas"] = (("porta",), [*_BASE, ("Largura (m)", lambda d, g, c: d["largura"]), ("Altura (m)", lambda d, g, c: d["altura"]),
                                 ("Folhas", lambda d, g, c: d["folhas"]), ("Abertura", lambda d, g, c: d["abertura"]),
                                 ("Reforma", lambda d, g, c: d.get("reforma", ""))])
LISTAS["Janelas"] = (("janela", "janela_canto"),
                     [*_BASE, ("Largura (m)", lambda d, g, c: d["largura"]), ("Altura (m)", lambda d, g, c: d["altura"]),
                      ("Peitoril (m)", lambda d, g, c: d["peitoril"]), ("Folhas", lambda d, g, c: d["folhas"]),
                      ("Esquadria", lambda d, g, c: d["esquadria"])])
LISTAS["Paredes"] = (("parede", "cortina"),
                     [*_BASE, ("Tipo", lambda d, g, c: E.TIPOS[d["tipo"]][0]), ("Comprimento (m)", lambda d, g, c: _comprimento(d)),
                      ("Espessura (m)", lambda d, g, c: d.get("espessura", "")), ("Altura (m)", lambda d, g, c: d["altura"]),
                      ("Área bruta (m²)", lambda d, g, c: _comprimento(d) * d["altura"]),
                      ("Volume (m³)", lambda d, g, c: volume_do_grupo(g)), ("Reforma", lambda d, g, c: d.get("reforma", ""))])
LISTAS["Pilares e vigas"] = (("pilar", "viga", "trelica"),
                             [*_BASE, ("Tipo", lambda d, g, c: E.TIPOS[d["tipo"]][0]),
                              ("Seção", lambda d, g, c: d.get("secao", "")),
                              ("Comprimento (m)", lambda d, g, c: _comprimento(d) if d["tipo"] != "pilar" else d["altura"]),
                              ("Volume (m³)", lambda d, g, c: volume_do_grupo(g))])
LISTAS["Lajes"] = (("laje",), [*_BASE, ("Espessura (m)", lambda d, g, c: d["espessura"]),
                               ("Área (m²)", lambda d, g, c: _area_poligono(d)), ("Volume (m³)", lambda d, g, c: volume_do_grupo(g))])
LISTAS["Escadas"] = (("escada",), [*_BASE, ("Forma", lambda d, g, c: d.get("tipo_escada", "")),
                                   ("Largura (m)", lambda d, g, c: d["largura"]), ("Material", lambda d, g, c: d.get("material", "")),
                                   ("Volume (m³)", lambda d, g, c: volume_do_grupo(g))])
LISTAS["Rampas"] = (("rampa",), [*_BASE, ("Forma", lambda d, g, c: d["tipo_rampa"]), ("Largura (m)", lambda d, g, c: d["largura"]),
                                 ("Desnível (m)", lambda d, g, c: d["altura"]), ("Inclinação (%)", lambda d, g, c: d["inclinacao_pct"]),
                                 ("Lances", lambda d, g, c: RP.lances(d)[0]), ("Volume (m³)", lambda d, g, c: volume_do_grupo(g)),
                                 ("NBR 9050", lambda d, g, c: "; ".join(RP.avisos(d)) or "atende")])
LISTAS["Luminárias"] = (("luminaria",), [*_BASE, ("Modelo", lambda d, g, c: d["modelo_luminaria"]), ("Circuito", lambda d, g, c: d["circuito"]),
                                         ("Altura (m)", lambda d, g, c: round(d["elevacao"], 2)), ("Potência (W)", lambda d, g, c: d["potencia"]),
                                         ("Fluxo (lm)", lambda d, g, c: d["fluxo"]), ("Cor (K)", lambda d, g, c: d["temperatura_cor"])])
LISTAS["Ambientes"] = (("ambiente",),
                       [("Número", lambda d, g, c: d["numero"]), ("Nome", lambda d, g, c: d["nome"]),
                        ("Pavimento", lambda d, g, c: _pavimento_de(c, d.get("z", 0.0))),
                        ("Área (m²)", lambda d, g, c: d["area_m2"]), ("Perímetro (m)", lambda d, g, c: d["perimetro_m"]),
                        ("Pé-direito (m)", lambda d, g, c: d["altura"]), ("Volume (m³)", lambda d, g, c: d["area_m2"] * d["altura"]),
                        ("Piso", lambda d, g, c: d["piso"]), ("Paredes", lambda d, g, c: d["acab_parede"]),
                        ("Forro", lambda d, g, c: d["forro"])])
LISTAS["Massas"] = (("massa",), [*_BASE, ("Andares", lambda d, g, c: d["andares"]), ("Altura (m)", lambda d, g, c: d["altura"]),
                                 ("Projeção (m²)", lambda d, g, c: _area_poligono(d)), ("Área construída (m²)", lambda d, g, c: d.get("area_m2", 0.0)),
                                 ("Volume (m³)", lambda d, g, c: volume_do_grupo(g))])
LISTAS["Sólidos de revolução"] = (("revolucao",), [
    *_BASE, ("Classificação", lambda d, g, c: d["classe_rev"]), ("Corpo", lambda d, g, c: d["corpo_rev"]),
    ("Diâmetro (m)", lambda d, g, c: RV.medidas(d)[2]), ("Altura (m)", lambda d, g, c: RV.medidas(d)[3]),
    ("Superfície (m²)", lambda d, g, c: RV.medidas(d)[1]),
    ("Volume (m³)", lambda d, g, c: volume_do_grupo(g) if d["corpo_rev"] != "superfície" else 0.0)])
LISTAS["Terreno: corte e aterro"] = (("malha",), [*_BASE, ("Área (m²)", lambda d, g, c: d.get("area_m2", 0.0)),
                                                  ("Platôs", lambda d, g, c: len(d.get("platos") or [])),
                                                  ("Corte (m³)", lambda d, g, c: d.get("corte_m3", 0.0)), ("Aterro (m³)", lambda d, g, c: d.get("aterro_m3", 0.0)),
                                                  ("Sobra de terra (m³)", lambda d, g, c: d.get("corte_m3", 0.0) - d.get("aterro_m3", 0.0))])
LISTAS["Materiais"] = ((), [])                # à parte: a soma por material, camada por camada
LISTAS["Resumo por tipo"] = ((), [])          # montada à parte: contagem e volume de cada tipo


def listar(cena, nome):
    """(cabeçalho, linhas) da lista: um valor por coluna, números arredondados."""
    if nome not in LISTAS:
        raise ValueError(f"lista desconhecida: {nome}")
    tipos, colunas = LISTAS[nome]
    if nome == "Materiais":
        return materiais_do_modelo(cena)
    if nome == "Resumo por tipo":
        soma = {}
        for g, d in E.todos(cena):
            if g.hidden:
                continue
            t = soma.setdefault(d["tipo"], [0, 0.0])
            t[0] += 1
            t[1] += volume_do_grupo(g)
        return ["Tipo", "Quantidade", "Volume (m³)"], [[E.TIPOS[t][0], n, round(v, 3)] for t, (n, v) in sorted(soma.items())]
    linhas = []
    for g, d in E.todos(cena):
        if d["tipo"] in tipos and not g.hidden:
            linhas.append([round(v, 3) if isinstance(v, float) else v for v in (f(d, g, cena) for _c, f in colunas)])
    return [c for c, _f in colunas], sorted(linhas, key=lambda r: (str(r[1]) if nome == "Ambientes" else str(r[1]), str(r[0])))


def materiais_do_modelo(cena):
    """(cabeçalho, linhas) por material e tipo de elemento: área, volume, massa e carbono, já sem os vãos."""
    from . import acabamentos as AC
    from . import montagem as MO
    soma = {}

    def juntar(material, tipo, area, volume):
        s = soma.setdefault((material, E.TIPOS[tipo][0]), [0.0, 0.0])
        s[0] += area
        s[1] += volume
    for g, d in E.todos(cena):
        tipo, corpo = d["tipo"], d.get("mat_corpo")
        if g.hidden:
            continue
        if tipo in ("parede", "laje") and d.get("estrutura") == "composta":
            # shortcut: as saliências entram divididas pelas camadas; separar quando houver quantitativo de frisos
            area = volume_do_grupo(g) / d["espessura"]
            for nome, esp, *_resto in G.camadas(tipo, d):
                juntar(nome, tipo, area, area * esp)
        elif corpo or tipo in ("parede", "laje", "pilar", "viga", "escada"):
            juntar(corpo or (d["material"] if tipo == "escada" else "sem material definido"), tipo, 0.0, volume_do_grupo(g))
        for parte in AC.PARTES.get(tipo, ()):                # o que só reveste uma face conta em área
            nome = d.get("mat_" + parte)
            if nome and parte != "corpo" and nome != corpo:
                juntar(nome, tipo, sum(AC.area_da_face(f) for f in g.mesh.faces if f.attrs.get("mat") == nome), 0.0)
    linhas = []
    for (material, tipo), (area, volume) in sorted(soma.items()):
        conhecido = material in cena.materials or material in AC.biblioteca()
        f = AC.dados_tecnicos(cena, material if conhecido else MO.TECNICO.get(material, material))
        linhas.append([material, tipo, round(area, 2) or "", round(volume, 3) or "", round(volume * f["densidade"], 1) or "",
                       round(volume * f["carbono"], 1) or ""])
    return ["Material", "Onde", "Área (m²)", "Volume (m³)", "Massa (kg)", "Carbono (kg CO₂e)"], linhas


# ---- numeração por regra ------------------------------------------------------------------------------
#: o que se numera -> tipos
NUMERAVEIS = {"ambientes": ("ambiente",), "portas": ("porta",), "janelas": ("janela", "janela_canto"), "pilares": ("pilar",),
              "vigas": ("viga",), "paredes": ("parede",), "lajes": ("laje",), "vagas de estacionamento": ("estacionamento",)}
ORDENS = ("linhas: da esquerda para a direita, de cima para baixo", "colunas: de cima para baixo, da esquerda para a direita")
CONTAGENS = ("recomeça em cada pavimento", "contínua no projeto", "centena do pavimento (101, 201…)")


def numerar(cena, historia, quais, prefixo="", inicio=1, algarismos=2, ordem=ORDENS[0], contagem=CONTAGENS[1], so=None):
    """Numera pela posição em planta; ambiente recebe o número e os demais, o nome. As etiquetas acompanham."""
    from . import anotacao as AN
    itens = [(g, d) for g, d in E.todos(cena) if d["tipo"] in NUMERAVEIS[quais] and (so is None or g in so)]
    if not itens:
        raise ValueError(f"não há {quais} para numerar")
    if inicio < 0 or not 1 <= algarismos <= 6:
        raise ValueError("o início não pode ser negativo e os algarismos vão de 1 a 6")
    pisos = [p["nome"] for p in sorted(E.projeto(cena)["pavimentos"], key=lambda p: p["cota"])]

    def lugar(item):
        lo, hi = AN._caixa(item[0])
        x, y = (lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2
        # fileiras de 1 m: um desalinhamento pequeno não muda a ordem
        return pisos.index(_pavimento_de(cena, lo[2] + 0.1)), *((round(y), x) if ordem == ORDENS[0] else (round(x), y))
    proximos, passos = {}, []
    for item in sorted(itens, key=lugar):
        piso = lugar(item)[0]
        balde = 0 if contagem == CONTAGENS[1] else piso
        n = proximos[balde] = proximos.get(balde, inicio - 1) + 1
        passos.append((item[0], f"{prefixo}{n + (100 * (piso + 1) if contagem == CONTAGENS[2] else 0):0{algarismos}d}"))
    with E.um_passo(historia):
        for g, texto in passos:
            campo = "numero" if E.dados(g)["tipo"] == "ambiente" else "nome"
            if E.dados(g).get(campo) != texto:
                E.editar(cena, historia, E.por_id(cena, E.dados(g)["id"]) or g, **{campo: texto})
        AN.atualizar(cena, historia)
    return len(passos)


def para_csv(cabecalho, linhas, destino):
    """CSV que o Excel em português abre direto: ponto e vírgula, vírgula decimal, UTF-8 com BOM."""
    with open(destino, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(cabecalho)
        for linha in linhas:
            w.writerow([str(v).replace(".", ",") if isinstance(v, float) else v for v in linha])
    return Path(destino)


# ---- cotas automáticas --------------------------------------------------------------------------------
def cotar_paredes(cena, historia, grupos=None, afastamento=0.6, contorno_total=True):
    """Uma cota por trecho de parede e as duas cotas totais do conjunto; devolve quantas foram criadas."""
    alvo = [g for g in (grupos if grupos is not None else [g for g, _d in E.todos(cena)])
            if E.dados(g) and E.dados(g)["tipo"] in ("parede", "cortina") and not g.hidden]
    if not alvo:
        raise ValueError("não há paredes para cotar")
    camada = E._camada(cena, "Cotas")
    cotas, todos = [], []
    for g in alvo:
        d = E.dados(g)
        m = g.xform if g.xform is not None else QMatrix4x4()
        pts = [m.map(QVector3D(x, y, d["z"])) for x, y in E.eixo(d)]
        todos += pts
        ciclo = pts + pts[:1] if d.get("fechada") else pts
        for a, b in zip(ciclo, ciclo[1:]) if FP.forma(d) == FP.RETA else ():     # faceta de curva não se cota
            if (b - a).length() < 0.05:
                continue
            direcao = (b - a).normalized()
            lado = QVector3D(-direcao.y(), direcao.x(), 0.0)
            cotas.append(Dimension(a, b, lado * afastamento, layer=camada))
    if contorno_total and len(alvo) >= 1 and todos:
        x0, x1 = min(p.x() for p in todos), max(p.x() for p in todos)
        y0, y1 = min(p.y() for p in todos), max(p.y() for p in todos)
        z = todos[0].z()
        if x1 - x0 > 0.05:
            cotas.append(Dimension(QVector3D(x0, y0, z), QVector3D(x1, y0, z), QVector3D(0, -2 * afastamento, 0), layer=camada, axis="x"))
        if y1 - y0 > 0.05:
            cotas.append(Dimension(QVector3D(x1, y0, z), QVector3D(x1, y1, z), QVector3D(2 * afastamento, 0, 0), layer=camada, axis="y"))
    if not cotas:
        raise ValueError("os trechos são curtos demais para cotar")
    E._executar(historia, CompoundCommand([AddDimensionCommand(c) for c in cotas]))
    return len(cotas)


# ---- visibilidade por tipo (filtros e modelos de vista) -------------------------------------------------
def tipos_presentes(cena):
    return sorted({d["tipo"] for _g, d in E.todos(cena)})


def ocultar_tipos(cena, historia, tipos):
    """Mostra tudo e oculta os grupos dos tipos dados, num passo só de desfazer."""
    tipos = set(tipos)
    for t in tipos:
        if t not in E.TIPOS:
            raise ValueError(f"tipo desconhecido: {t}")
    mostrar = [g for g, d in E.todos(cena) if g.hidden and d["tipo"] not in tipos]
    esconder = [g for g, d in E.todos(cena) if not g.hidden and d["tipo"] in tipos]
    comandos = ([HideCommand(mostrar, False)] if mostrar else []) + ([HideCommand(esconder, True)] if esconder else [])
    if comandos:
        E._executar(historia, CompoundCommand(comandos))
    return len(esconder), len(mostrar)


def modelos_de_vista(cena) -> dict:
    return dict(E.projeto(cena).get("modelos_de_vista", {}))


def salvar_modelo(cena, historia, nome, tipos_ocultos):
    nome = (nome or "").strip()
    if not nome:
        raise ValueError("dê um nome ao modelo de vista")
    for t in tipos_ocultos:
        if t not in E.TIPOS:
            raise ValueError(f"tipo desconhecido: {t}")
    d = E.projeto(cena)
    d.setdefault("modelos_de_vista", {})[nome] = {"ocultar": sorted(set(tipos_ocultos))}
    E._executar(historia, SetPluginDataCommand(E.CHAVE, d))


def excluir_modelo(cena, historia, nome):
    d = E.projeto(cena)
    if nome not in d.get("modelos_de_vista", {}):
        raise ValueError(f"não existe o modelo de vista «{nome}»")
    del d["modelos_de_vista"][nome]
    E._executar(historia, SetPluginDataCommand(E.CHAVE, d))


def aplicar_modelo(cena, historia, nome):
    modelo = modelos_de_vista(cena).get(nome)
    if modelo is None:
        raise ValueError(f"não existe o modelo de vista «{nome}»")
    return ocultar_tipos(cena, historia, modelo["ocultar"])


# ---- revisões ----------------------------------------------------------------------------------------
def _letra(n):
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def revisoes(cena) -> list:
    return [dict(r) for r in E.projeto(cena).get("revisoes", [])]


def nova_revisao(cena, historia, descricao, autor="", data=None):
    """Acrescenta a próxima revisão (A, B, ... Z, AA) e a deixa como a revisão vigente do projeto."""
    descricao = (descricao or "").strip()
    if not descricao:
        raise ValueError("descreva a revisão")
    d = E.projeto(cena)
    lista = list(d.get("revisoes", []))
    rev = {"rev": _letra(len(lista)), "data": data or datetime.date.today().isoformat(), "descricao": descricao,
           "autor": autor or AM.ler(cena)["info"]["autor"]}
    lista.append(rev)
    prefs = AM.ler(cena)
    prefs["info"]["revisao"] = rev["rev"]
    d["revisoes"] = lista
    d[AM.CHAVE_PREFS] = AM.validar(prefs)
    E._executar(historia, SetPluginDataCommand(E.CHAVE, d))
    return rev


def excluir_ultima_revisao(cena, historia):
    d = E.projeto(cena)
    if not d.get("revisoes"):
        raise ValueError("não há revisões")
    d["revisoes"] = d["revisoes"][:-1]
    prefs = AM.ler(cena)
    prefs["info"]["revisao"] = d["revisoes"][-1]["rev"] if d["revisoes"] else AM.PADRAO["info"]["revisao"]
    d[AM.CHAVE_PREFS] = AM.validar(prefs)
    E._executar(historia, SetPluginDataCommand(E.CHAVE, d))


# ---- pacote de publicação -------------------------------------------------------------------------------
def publicar(cena, pasta, pdf=None) -> list:
    """Pasta com tudo: listas e revisões em CSV, IFC, planta em DXF, resumo e (se ``pdf`` for dada) as pranchas.

    ``pdf(destino)`` grava o PDF das pranchas e fica a cargo da janela, que tem o compositor; devolve os arquivos.
    """
    prefs = AM.ler(cena)
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    nome = IT.nome_de_arquivo(prefs["info"]["nome"] or "projeto")
    feitos = []
    for lista in LISTAS:
        cab, linhas = listar(cena, lista)
        if linhas:
            feitos.append(para_csv(cab, linhas, pasta / f"{nome} - lista - {lista}.csv"))
    rev = revisoes(cena)
    if rev:
        feitos.append(para_csv(["Rev", "Data", "Descrição", "Autor"], [[r["rev"], r["data"], r["descricao"], r["autor"]] for r in rev],
                               pasta / f"{nome} - revisoes.csv"))
    if E.todos(cena):
        from formats import ifc
        ifc.save_ifc(cena, pasta / f"{nome}.ifc", prefs["info"]["nome"] or "ArchBIM")
        feitos.append(pasta / f"{nome}.ifc")
        IT.planta_dxf(cena, pasta / f"{nome} - planta.dxf")
        feitos.append(pasta / f"{nome} - planta.dxf")
    if pdf is not None:
        feitos += [Path(p) for p in pdf(pasta / f"{nome} - pranchas.pdf")]
    info = prefs["info"]
    resumo = pasta / f"{nome} - resumo.txt"
    resumo.write_text("\n".join([
        f"Projeto: {info['nome']}", f"Cliente: {info['cliente']}", f"Endereço: {info['endereco']}", f"Autor: {info['autor']}",
        f"Número: {info['numero']}", f"Revisão vigente: {info['revisao']}", f"Publicado em: {datetime.date.today().isoformat()}",
        "", "Arquivos:", *[f"  {p.name}" for p in feitos]]), encoding="utf-8")
    feitos.append(resumo)
    return feitos
