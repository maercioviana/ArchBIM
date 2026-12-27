# SPDX-License-Identifier: GPL-3.0-or-later
"""Anotações da vista: textos, etiquetas, níveis, cotas angulares e radiais, hachuras, nuvens, símbolos.

Cada anotação é uma geometria plana, em milímetros de papel x escala da vista, sobre o plano que a vista
mostra: aparece igual na tela, na prancha e no PDF, e acompanha a mudança de escala. Fica numa camada da
própria vista, como as cotas automáticas. O desenho de cada espécie está em ``anotacao_desenho``.
"""
from __future__ import annotations

import math

from PySide6.QtGui import QMatrix4x4, QVector3D as V
from shapely.geometry import MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union

from core.history import CompoundCommand, DeleteGroupCommand, EditTextLabelCommand, InsertGroupCommand

from . import elementos as E
from . import geometria as G
from .anotacao_desenho import ESPECIES, PADROES, numero, planas, tracar

PREFIXO = "Anotações · "
#: espécies que aceitam pontos repetidos (um clique só, ou alvo e texto no mesmo lugar)
_SOLTAS = ("texto", "nivel", "titulo", "norte", "grafica", "luminaria", "chamada", "etiqueta", "coordenada")


# ---- do papel para o modelo --------------------------------------------------
def base_da_camera(camera):
    """(direita, cima, frente) da vista, em listas."""
    frente = camera.forward().normalized()
    direita = camera.right_vector().normalized()
    cima = V.crossProduct(direita, frente).normalized()
    return [[round(c, 9) for c in v.toTuple()] for v in (direita, cima, frente)]


def no_plano(ponto, frente, profundidade):
    """O ponto levado, na direção do olhar, ao plano das anotações da vista."""
    return ponto - frente * (V.dotProduct(ponto, frente) - profundidade)


def _faces(regiao, d, acima):
    """Faces da região (em mm de papel) no plano da vista, ``acima`` metros na direção de quem olha."""
    o = V(*d["ancoras"][0]) - V(*d["frente"]) * acima
    dr, ci, k = V(*d["direita"]), V(*d["cima"]), d["escala"] / 1000

    def no(anel, anti_horario):
        pts = [(o + dr * (x * k) + ci * (y * k)).toTuple() for x, y in list(anel.coords)[:-1]]
        return pts if anel.is_ccw == anti_horario else pts[::-1]

    saida = []
    for p in getattr(regiao, "geoms", [regiao]):
        if p.geom_type != "Polygon" or p.area < 1e-4:
            continue
        furos = [no(i, False) for i in p.interiors if Polygon(i).area > 1e-4]
        fora = no(p.exterior, True)
        saida.append(G.FaceFurada(fora, furos) if furos else fora)
    return saida


def pecas(d):
    t = tracar(d)
    preto = unary_union(t.polis).simplify(0.01) if t.polis else MultiPolygon()
    saida = [(_faces(r, d, 0.0), cor) for r, cor in t.fundos] + [(_faces(preto, d, 0.002), None)]
    return [p for p in saida if p[0]]


# ---- textos tirados do modelo ------------------------------------------------
_MARCAS = {"porta": "P", "janela": "J", "janela_canto": "JC", "pilar": "PL", "viga": "V", "laje": "L", "luminaria": "LU",
           "escada": "E", "rampa": "R", "trelica": "T"}
_MEDIDAS = ("largura", "altura", "profundidade", "espessura", "abertura", "esquadria", "folhas", "secao", "modelo_luminaria")


def marca(cena, d):
    """O nome dado ao elemento ou um código por tipo de peça igual: P1, P2, J1..."""
    if d.get("nome"):
        return d["nome"]
    letra = _MARCAS.get(d["tipo"])
    if letra is None:
        return E.TIPOS[d["tipo"]][0]

    def igual(x):
        return tuple(x.get(k) for k in _MEDIDAS)
    modelos = list(dict.fromkeys(igual(x) for _g, x in E.todos(cena) if x["tipo"] == d["tipo"] and not x.get("nome")))
    return f"{letra}{modelos.index(igual(d)) + 1}" if igual(d) in modelos else letra


def texto_da_etiqueta(cena, d):
    """As linhas da etiqueta do elemento ``d``, separadas por «|»."""
    tipo, m = d["tipo"], marca(cena, d)

    def cm(v):
        return numero(v * 100, 0)
    if tipo in ("porta", "janela"):
        return f"{m}|{cm(d['largura'])} x {cm(d['altura'])}" + (f" / {cm(d['peitoril'])}" if d.get("peitoril") else "")
    if tipo == "ambiente":
        titulo = " ".join(filter(None, [d.get("numero"), d.get("nome") or "Ambiente"]))
        piso = d.get("piso") if isinstance(d.get("piso"), str) else ""
        return "|".join(filter(None, [titulo, f"A = {numero(d.get('area_m2') or 0.0)} m²", piso]))
    if tipo == "parede":
        return f"{d.get('nome') or 'Parede'}|e = {cm(d['espessura'])}"
    if tipo == "laje":
        return f"{m}|h = {cm(d['espessura'])}"
    if tipo in ("pilar", "viga"):
        return f"{m}|{cm(d['largura'])} x {cm(d['profundidade'])}"
    if tipo == "luminaria":
        return f"{m}|{numero(d['potencia'], 0)} W" + (f"|circ. {d['circuito']}" if d.get("circuito") else "")
    if tipo == "rampa":
        return f"{m}|i = {numero(d['inclinacao_pct'])} %"
    if tipo == "telhado":
        return f"{d.get('nome') or 'Telhado'}|i = {numero(math.tan(math.radians(d['inclinacao'])) * 100, 0)} %"
    return m


def _caixa(g):
    m = g.xform if g.xform is not None else QMatrix4x4()
    pts = [m.map(v.position).toTuple() for v in g.mesh.vertices]
    return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]


def _visiveis(cena):
    camadas = {c.name: c.visible for c in cena.layers}
    return [(g, d) for g, d in E.todos(cena) if not g.hidden and camadas.get(g.layer, True) and g.mesh.vertices]


def elemento_sob(cena, ponto, frente):
    """(grupo, dados) do elemento atravessado pela linha de visada; o menor (a porta antes da parede), ou None."""
    f = V(*frente)
    dr = V.crossProduct(f, V(0, 0, 1) if abs(f.z()) < 0.9 else V(0, 1, 0)).normalized()
    ci = V.crossProduct(dr, f)

    def achatar(p):
        return V.dotProduct(p, dr), V.dotProduct(p, ci)
    alvo, melhor, pav = Point(achatar(ponto)), None, E.pavimento(cena)
    for g, d in _visiveis(cena):
        lo, hi = _caixa(g)
        if abs(f.z()) > 0.9 and not (lo[2] < pav["cota"] + pav["altura"] + 0.5 and hi[2] > pav["cota"] - 0.5):
            continue                                       # na planta, só o pavimento ativo
        m = g.xform if g.xform is not None else QMatrix4x4()
        pl = [achatar(m.map(v.position)) for v in g.mesh.vertices]
        x0, y0, x1, y1 = min(p[0] for p in pl), min(p[1] for p in pl), max(p[0] for p in pl), max(p[1] for p in pl)
        area = (x1 - x0) * (y1 - y0)
        if melhor and area >= melhor[0] or not box(x0, y0, x1, y1).buffer(0.05).contains(alvo):
            continue
        if len(g.mesh.faces) > 2000 or any(
                Polygon([achatar(m.map(q)) for q in fc.vertices]).buffer(0.05).contains(alvo) for fc in g.mesh.faces):
            melhor = (area, g, d)
    return melhor[1:] if melhor else None


def preparar(cena, d, _pedidos=()):
    """Confere os dados e tira do modelo os textos automáticos."""
    sp = d.get("especie")
    if sp not in ESPECIES:
        raise ValueError(f"anotação desconhecida: {sp}")
    G._positivo(**{"altura do texto": d["altura_texto"], "espessura da linha": d["espessura_linha"], "escala": d["escala"]})
    minimo = {"linha": 2, "regiao": 3, "mascara": 3}.get(sp, ESPECIES[sp][2])
    if len(d["ancoras"]) < minimo:
        raise ValueError(f"{ESPECIES[sp][0].lower()}: {ESPECIES[sp][3]}")
    pl = planas(d)
    if sp not in _SOLTAS and math.dist(pl[0], pl[1]) < 1e-4:
        raise ValueError("os dois primeiros pontos são iguais")
    if sp in ("nuvem", "detalhe") and min(abs(v) for v in pl[1]) < 1e-3:
        raise ValueError("os dois cantos precisam formar um retângulo")
    o = d["ancoras"][0]
    em_planta = abs(d["frente"][2]) > 0.5
    if sp == "etiqueta":
        g = E.por_id(cena, d.get("alvo"))
        d["texto_calculado"] = texto_da_etiqueta(cena, E.dados(g)) if g is not None else d.get("texto_calculado") or "?"
    elif sp == "nivel":
        z = o[2]
        if em_planta:
            laje, piso = E.laje_em(cena, o[:2]), E.pavimento(cena)["cota"]
            z = laje[1] if laje is not None and abs(laje[1] - piso) < 1.0 else piso
        d["texto_calculado"] = "±0,00" if abs(z) < 0.005 else f"{z:+.2f}".replace(".", ",")
    elif sp == "coordenada":
        d["texto_calculado"] = "|".join(f"{eixo} = {numero(v, 3)}" for eixo, v in zip("XYZ", o[:2] if em_planta else o))
    elif sp == "inclinacao":
        if not em_planta:
            du, dv = pl[1]
            d["texto_calculado"] = f"i = {numero(abs(dv / du) * 100)} %" if abs(du) > 1e-6 else "vertical"
        else:
            meio = (V(*o) + V(*d["ancoras"][1])) / 2
            achado = next((x for g, x in _visiveis(cena) if x["tipo"] in ("rampa", "telhado")
                           and all(i <= m <= j for i, m, j in zip(_caixa(g)[0][:2], (meio.x(), meio.y()), _caixa(g)[1][:2]))), None)
            if achado is not None:
                pct = (achado["inclinacao_pct"] if achado["tipo"] == "rampa"
                       else math.tan(math.radians(achado["inclinacao"])) * 100)
                d["texto_calculado"] = f"i = {numero(pct)} %"
    elif sp in ("eixo", "detalhe") and not d["texto"]:
        d["texto"] = proximo(cena, sp, d["id"])


def proximo(cena, especie, fora=None):
    """O próximo número livre de eixos ou de detalhes."""
    usados = {d["texto"] for _g, d in todas(cena) if d["especie"] == especie and d["id"] != fora}
    return next(str(i) for i in range(1, 10000) if str(i) not in usados)


# ---- no projeto --------------------------------------------------------------
def todas(cena, camada=None):
    return [(g, d) for g, d in ((g, E.dados(g)) for g in cena.groups)
            if d and d["tipo"] == "anotacao" and (camada is None or g.layer == camada)]


def novo_grupo(cena, especie, ancoras, base, escala, camada, **extra):
    """O grupo pronto, ainda fora do projeto."""
    direita, cima, frente = base
    propios = {}
    if especie == "titulo" and not extra.get("texto"):
        propios["texto"] = camada.removeprefix(PREFIXO).split(" · ")[-1].upper()
    if especie == "norte":
        propios["norte"] = float(getattr(cena, "north_deg", 0.0) or 0.0)
    d = E._novo_dado(cena, "anotacao", {
        "especie": especie, "ancoras": [list(p) for p in ancoras], "direita": direita, "cima": cima, "frente": frente,
        "escala": float(escala), **PADROES.get(especie, {}), **extra, **propios})
    return E._solido(d, camada)


def inserir(cena, historia, grupos):
    for g in grupos:
        E._camada(cena, g.layer)
    E._executar(historia, CompoundCommand([InsertGroupCommand(g) for g in grupos]))
    return grupos


def comandos_de_atualizar(cena, camada=None, escala=None):
    """Comandos que refazem as anotações cujo texto ou escala mudou."""
    saida = []
    for g, d in todas(cena, camada):
        novo = {**d, **({"escala": float(escala)} if escala else {})}
        if novo["especie"] == "luminaria":
            novo["simbolos"] = _simbolos(cena, novo)
        preparar(cena, novo)
        if novo != d:
            saida += [DeleteGroupCommand(g), InsertGroupCommand(E._solido(novo, g.layer, g.xform))]
    return saida


def atualizar(cena, historia, camada=None):
    comandos = comandos_de_atualizar(cena, camada)
    if comandos:
        E._executar(historia, CompoundCommand(comandos))
    return len(comandos) // 2


def etiquetar_todos(cena, historia, tipos, profundidade, base, escala, camada):
    """Uma etiqueta em cada elemento visível dos tipos pedidos que ainda não tem nesta vista."""
    ja = {d.get("alvo") for _g, d in todas(cena, camada) if d["especie"] == "etiqueta"}
    f, pav = V(*base[2]), E.pavimento(cena)
    em_planta, novas = abs(f.z()) > 0.5, []
    for g, d in _visiveis(cena):
        if d["tipo"] not in tipos or d["id"] in ja:
            continue
        lo, hi = _caixa(g)
        if em_planta and not (lo[2] < pav["cota"] + pav["altura"] - 0.01 and hi[2] > pav["cota"] - 0.01):
            continue
        c = V(*((i + j) / 2 for i, j in zip(lo, hi)))
        dentro = d["tipo"] in ("ambiente", "laje") and em_planta
        if dentro:                                         # o meio da caixa de uma sala em L cai fora dela
            m = g.xform if g.xform is not None else QMatrix4x4()
            q = Polygon([m.map(V(p[0], p[1], 0)).toTuple()[:2] for p in d["pontos"]]).buffer(0).representative_point()
            c = V(q.x, q.y, 0)
        c = no_plano(c, f, profundidade)
        k = escala / 1000
        lugar = c if dentro else c + (V(*base[0]) + V(*base[1])) * (7 * k)
        novas.append(novo_grupo(cena, "etiqueta", [c.toTuple(), lugar.toTuple()], base, escala, camada, alvo=d["id"],
                                **({"moldura_texto": "nenhuma"} if dentro else {})))
    if not novas:
        raise ValueError("nesta vista não há elementos desses tipos sem etiqueta")
    return inserir(cena, historia, novas)


def _simbolos(cena, d):
    o, dr, ci = V(*d["ancoras"][0]), V(*d["direita"]), V(*d["cima"])
    return [[[round(V.dotProduct(p - o, dr), 5), round(V.dotProduct(p - o, ci), 5)] for p in linha]
            for g, x in E.todos(cena) if x["tipo"] == "luminaria" and not g.hidden
            and abs(x["z"] - d["piso_da_vista"]) < 0.5 for linha in E.N.LU.simbolo_no_mundo(g, x)]


def simbolos_das_luminarias(cena, historia, profundidade, base, escala, camada):
    """O símbolo de cada luminária do pavimento, como anotação: assim também sai na prancha."""
    piso = E.pavimento(cena)["cota"]
    o = no_plano(V(0, 0, piso), V(*base[2]), profundidade).toTuple()
    simbolos = _simbolos(cena, {"ancoras": [o], "direita": base[0], "cima": base[1], "piso_da_vista": piso})
    if not simbolos:
        raise ValueError("não há luminárias neste pavimento")
    velhas = [DeleteGroupCommand(g) for g, x in todas(cena, camada) if x["especie"] == "luminaria"]
    novo = novo_grupo(cena, "luminaria", [o], base, escala, camada, simbolos=simbolos, piso_da_vista=piso)
    E._camada(cena, camada)
    E._executar(historia, CompoundCommand([*velhas, InsertGroupCommand(novo)]))
    return novo


def substituir(cena, historia, de, para):
    """Troca o texto em todas as anotações e textos do projeto; devolve quantos mudaram."""
    if not de:
        raise ValueError("escreva o texto a localizar")
    return _trocar_textos(cena, historia, lambda t: t.replace(de, para))


CAIXAS = {"MAIÚSCULAS": str.upper, "minúsculas": str.lower, "Primeira letra maiúscula": lambda t: t[:1].upper() + t[1:].lower()}


def mudar_caixa(cena, historia, caixa, so=None):
    """Maiúsculas ou minúsculas nas anotações e textos de ``so`` (None = todos); devolve quantos mudaram."""
    return _trocar_textos(cena, historia, CAIXAS[caixa], so)


def _trocar_textos(cena, historia, troca, so=None):
    comandos, n = [], 0
    for g, d in todas(cena):
        if (so is None or g in so) and d["texto"] and troca(d["texto"]) != d["texto"]:
            novo = {**d, "texto": troca(d["texto"])}
            comandos += [DeleteGroupCommand(g), InsertGroupCommand(E._solido(novo, g.layer, g.xform))]
            n += 1
    for t in cena.text_labels:
        if (so is None or t in so) and troca(t.text) != t.text:
            comandos.append(EditTextLabelCommand(t, troca(t.text)))
            n += 1
    if comandos:
        E._executar(historia, CompoundCommand(comandos))
    return n
