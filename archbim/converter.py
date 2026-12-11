# SPDX-License-Identifier: GPL-3.0-or-later
"""«Converter em BIM»: reconhece objetos importados (.skp, .dae, .ifc...) pelo nome
e pela forma. Só vira elemento paramétrico o que confere em medidas e volume;
o resto, no máximo, recebe a classe IFC."""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field

from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from core.bim import face_set_volume
from core.group import definition_name
from core.history import Command, CompoundCommand, DeleteGroupCommand, InsertGroupCommand

from . import elementos as E

NOMES = {
    "porta": r"porta|door|puerta", "janela": r"janela|window|ventana", "telhado": r"telhado|cobertura|roof|techo",
    "escada": r"escada|stair|escalera", "pilar": r"pilar|coluna|column|columna", "viga": r"viga|beam",
    "laje": r"laje|slab|losa|piso|floor", "parede": r"parede|wall|muro|alvenaria|pared|wand",
}
_IFC = {v[1]: k for k, v in E.TIPOS.items() if k not in ("objeto", "moldura", "guarda", *E.N.TIPOS)} | {"IfcWallStandardCase": "parede"}
_TOL = 0.003


@dataclass
class Item:
    grupo: object
    nome: str
    por: str                      # "nome", "IFC" ou "forma"
    tipo: str | None
    forma: dict                   # medidas no mundo
    planos: list = field(default_factory=list)      # [(tipo, parâmetros)]; vazio = só classificar
    resumo: str = ""
    marcado: bool = True


# ---- Leitura da geometria ----------------------------------------------------
def _folhas(grupos, base=None, nomes=()):
    for g in grupos:
        if g.hidden or g.locked or g.billboard or g.text3d is not None or E.dados(g):
            continue
        m = g.xform if base is None else (base if g.xform is None else base * g.xform)
        rotulos = (g.name, definition_name(g) or "", g.layer or "", *nomes)
        if g.children:
            yield from _folhas(g.children, m, rotulos)
        elif g.mesh.faces:
            yield g, m, rotulos


def _forma(g, m) -> dict:
    def mundo(p):
        q = m.map(p) if m is not None else p
        return (q.x(), q.y(), q.z())

    faces = [([mundo(p) for p in f.vertices], [[mundo(p) for p in h] for h in f.holes]) for f in g.mesh.faces]
    pts = [p for fora, furos in faces for anel in (fora, *furos) for p in anel]
    volume = face_set_volume(list(g.mesh.faces))
    if volume is not None and m is not None:
        volume *= abs(m.determinant())

    # o retângulo de menor área em planta, entre as direções das arestas
    direcoes = {0.0}
    for fora, _ in faces:
        for a, b in zip(fora, fora[1:] + fora[:1]):
            if math.hypot(b[0] - a[0], b[1] - a[1]) > 0.05:
                direcoes.add(round(math.atan2(b[1] - a[1], b[0] - a[0]) % (math.pi / 2), 5))
    melhor = None
    for ang in direcoes:
        c, s = math.cos(ang), math.sin(ang)
        u = [p[0] * c + p[1] * s for p in pts]
        v = [-p[0] * s + p[1] * c for p in pts]
        area = (max(u) - min(u)) * (max(v) - min(v))
        if melhor is None or area < melhor[0] - 1e-9:
            melhor = (area, ang, min(u), max(u), min(v), max(v))
    _, ang, u0, u1, v0, v1 = melhor
    if v1 - v0 > u1 - u0:                       # u é sempre o lado comprido
        ang += math.pi / 2
        u0, u1, v0, v1 = v0, v1, -u1, -u0
    zs = [p[2] for p in pts]
    c, s = math.cos(ang), math.sin(ang)
    um = (u0 + u1) / 2
    vm = (v0 + v1) / 2
    return {"faces": faces, "pts": pts, "volume": volume, "ang": ang, "u0": u0, "L": u1 - u0, "v0": v0, "t": v1 - v0,
            "z0": min(zs), "H": max(zs) - min(zs), "centro": (um * c - vm * s, um * s + vm * c)}


def _local(f, p):
    c, s = math.cos(f["ang"]), math.sin(f["ang"])
    return p[0] * c + p[1] * s - f["u0"], -p[0] * s + p[1] * c - f["v0"], p[2] - f["z0"]


def _mundo(f, u, v):
    c, s = math.cos(f["ang"]), math.sin(f["ang"])
    u, v = u + f["u0"], v + f["v0"]
    return [u * c - v * s, u * s + v * c]


def _confere(volume, esperado):
    return volume is not None and esperado > 0 and abs(volume - esperado) <= 0.02 * esperado


def _eh_caixa(f):
    return _confere(f["volume"], f["L"] * f["t"] * f["H"])


# ---- Um plano por tipo; ValueError = não dá para converter com segurança -----
def _plano_parede(f):
    L, t, H = f["L"], f["t"], f["H"]
    if not (0.03 <= t <= 0.6 and H >= 0.5 and L >= 2 * t):
        raise ValueError("as medidas não são de parede")
    locais = [([_local(f, p) for p in fora], [[_local(f, p) for p in h] for h in furos]) for fora, furos in f["faces"]]
    if any(min(abs(p[1]), abs(p[1] - t)) > _TOL for fora, furos in locais for a in (fora, *furos) for p in a):
        raise ValueError("não é uma parede reta de espessura constante")
    frente = [Polygon([(p[0], p[2]) for p in fora], [[(p[0], p[2]) for p in h] for h in furos])
              for fora, furos in locais if all(abs(p[1] - t) <= _TOL for p in fora)]
    if not frente:
        raise ValueError("falta a face da parede")
    resto = box(0, 0, L, H).difference(unary_union([p.buffer(0) for p in frente]).buffer(1e-4, join_style="mitre"))
    vaos = []
    for parte in getattr(resto, "geoms", [resto]):
        if parte.area < 0.02:
            continue
        x0, y0, x1, y1 = parte.bounds
        x0, y0, x1, y1 = x0 - 1e-4, max(0.0, y0 - 1e-4), x1 + 1e-4, y1 + 1e-4
        if parte.area < 0.97 * (x1 - x0) * (y1 - y0):
            raise ValueError("há um recorte que não é retangular")
        if x0 < 0.02 or x1 > L - 0.02 or y1 > H - 0.01 or min(x1 - x0, y1 - y0) < 0.2:
            raise ValueError("há um vão na borda da parede ou pequeno demais")
        vaos.append({"x0": round(x0, 3), "x1": round(x1, 3), "peitoril": 0.0 if y0 < 0.03 else round(y0, 3),
                     "altura": round(y1 - (0.0 if y0 < 0.03 else y0), 3)})
    if not _confere(f["volume"], (L * H - sum((v["x1"] - v["x0"]) * v["altura"] for v in vaos)) * t):
        raise ValueError("o volume não confere (sólido aberto ou com outras peças)")
    pts = [_mundo(f, 0, t / 2), _mundo(f, L, t / 2)]
    return {"pontos": pts, "espessura": round(t, 4), "altura": round(H, 4), "fechada": False, "z": f["z0"]}, vaos


def _plano_laje(f):
    H = f["H"]
    if not 0.02 <= H <= 0.6 or any(min(abs(p[2] - f["z0"]), abs(p[2] - f["z0"] - H)) > _TOL for p in f["pts"]):
        raise ValueError("não é uma placa horizontal")
    topo = [Polygon([p[:2] for p in fora], [[p[:2] for p in h] for h in furos]).buffer(0)
            for fora, furos in f["faces"] if all(abs(p[2] - f["z0"] - H) <= _TOL for p in fora)]
    uniao = unary_union(topo).buffer(1e-4, join_style="mitre").buffer(-1e-4, join_style="mitre")
    if uniao.geom_type != "Polygon" or not _confere(f["volume"], uniao.area * H):
        raise ValueError("laje partida em pedaços ou com volume que não confere")
    limpa = uniao.simplify(1e-3)
    d = {"pontos": [list(p) for p in list(limpa.exterior.coords)[:-1]], "espessura": round(H, 4),
         "z": f["z0"] + H, "nivel": 0.0}
    if limpa.interiors:     # os vazios da placa viram furos da laje
        d["furos"] = [[list(p) for p in list(h.coords)[:-1]] for h in limpa.interiors]
    return d


def _plano_pilar(f):
    if not (_eh_caixa(f) and f["L"] <= 1.5 and f["H"] >= 2 * f["L"]):
        raise ValueError("não é um prisma retangular em pé")
    return {"ponto": list(f["centro"]), "secao": "retangular", "largura": round(f["L"], 4),
            "profundidade": round(f["t"], 4), "angulo": math.degrees(f["ang"]), "altura": round(f["H"], 4),
            "z": f["z0"]}


def _plano_viga(f):
    if not (_eh_caixa(f) and f["L"] >= 2 * max(f["t"], f["H"])):
        raise ValueError("não é um prisma retangular deitado")
    return {"pontos": [_mundo(f, 0, f["t"] / 2), _mundo(f, f["L"], f["t"] / 2)], "secao": "retangular",
            "largura": round(f["t"], 4), "profundidade": round(f["H"], 4), "topo": round(f["H"], 4), "z": f["z0"]}


def _pela_forma(f):
    """Palpite para objeto sem nome revelador; conservador de propósito."""
    L, t, H = f["L"], f["t"], f["H"]
    if H <= 0.35 and t >= 1.0:
        return "laje"
    if L <= 0.6 and H >= 2.0 and _eh_caixa(f):
        return "pilar"
    if 0.05 <= t <= 0.4 and H >= 2.0 and L >= max(0.6, 3 * t):
        return "parede"
    if f["z0"] > 1.8 and H <= 1.0 and t <= 0.5 and L >= max(1.0, 3 * H) and _eh_caixa(f):
        return "viga"
    return None


def definir_tipo(item: Item, tipo) -> None:
    """Recalcula o que será feito com o item no tipo escolhido."""
    item.tipo, item.planos = tipo, []
    if tipo is None:
        item.resumo = "fica como está"
        return
    f = item.forma
    try:
        if tipo == "parede":
            parede, vaos = _plano_parede(f)
            item.planos = [("parede", parede)] + [("vao", v) for v in vaos]
            item.resumo = f"parede {f['L']:.2f} x {f['t']:.2f} x {f['H']:.2f} m"
            if vaos:
                item.resumo += f", {len(vaos)} vão(s) viram porta/janela"
        elif tipo in ("laje", "pilar", "viga"):
            item.planos = [(tipo, {"laje": _plano_laje, "pilar": _plano_pilar, "viga": _plano_viga}[tipo](f))]
            item.resumo = f"{tipo} {f['L']:.2f} x {f['t']:.2f} x {f['H']:.2f} m"
        elif tipo in E.VAOS:
            item.resumo = "trocada pela do ArchBIM se estiver num vão de parede convertida; senão só recebe a classe"
        else:
            item.resumo = "recebe a classe; a geometria não muda"
    except ValueError as erro:
        item.resumo = f"só recebe a classe: {erro}"


def analisar(cena, selecao=None) -> list:
    """Itens reconhecidos (a seleção, se houver grupos nela; senão o modelo todo)."""
    grupos = [g for g in (selecao or []) if g in cena.groups] or cena.groups
    folhas = list(_folhas(grupos))
    vezes: dict = {}
    for g, _m, _r in _folhas(cena.groups):
        vezes[id(g)] = vezes.get(id(g), 0) + 1
    itens = []
    for g, m, rotulos in folhas:
        forma = _forma(g, m)
        tipo, por = _IFC.get((g.ifc or {}).get("class")), "IFC"
        if tipo is None:
            por = "nome"
            for texto in rotulos:
                limpo = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
                tipo = next((t for t, padrao in NOMES.items() if re.search(rf"(?<![a-z])({padrao})", limpo)), None)
                if tipo:
                    break
        if tipo is None:
            tipo, por = _pela_forma(forma), "forma"
        if tipo is None:
            continue
        item = Item(g, g.name or rotulos[1] or "sem nome", por, tipo, forma)
        definir_tipo(item, tipo)
        if por == "forma" and not item.planos:
            continue
        if vezes.get(id(g), 0) > 1:      # peça de componente repetido: apagar uma apagaria todas
            item.planos, item.resumo = [], "só recebe a classe: peça de um componente repetido"
        itens.append(item)
    return itens


# ---- Execução ----------------------------------------------------------------
class _Classificar(Command):
    keeps_paint = True

    def __init__(self, grupo, classe):
        self.grupo, self.novo = grupo, {"class": classe, "name": grupo.name}

    def do(self, scene):
        self.velho, self.grupo.ifc = self.grupo.ifc, self.novo
        scene.version += 1

    def undo(self, scene):
        self.grupo.ifc = self.velho
        scene.version += 1


def _na_parede(item, f, parede, vao):
    """O objeto porta/janela ``item`` ocupa este vão?"""
    u, v, z = _local(f, (*item.forma["centro"], item.forma["z0"] + item.forma["H"] / 2))
    return (vao["x0"] <= u <= vao["x1"] and vao["peitoril"] <= z <= vao["peitoril"] + vao["altura"]
            and -0.25 <= v <= parede["espessura"] + 0.25 and item.forma["L"] <= vao["x1"] - vao["x0"] + 0.25)


def converter(cena, historia, itens) -> tuple:
    """Aplica os itens marcados num só passo de desfazer: (convertidos, só classificados)."""
    itens = [i for i in itens if i.marcado and i.tipo]
    soltos = [i for i in itens if i.tipo in E.VAOS]
    apagar, inserir, classificar, usados = [], [], [], set()
    convertidos = 0
    for item in itens:
        if item.tipo in E.VAOS:
            continue
        if not item.planos:
            classificar.append(item)
            continue
        camada = item.grupo.layer or E.pavimento(cena)["nome"]
        try:
            tipo, dados = item.planos[0]
            novo = E._solido(E._novo_dado(cena, tipo, dict(dados)), camada)
            vaos, trocados = [], []
            for _, vao in item.planos[1:]:
                achado = next((s for s in soltos if id(s) not in usados and s not in trocados
                               and _na_parede(s, item.forma, dados, vao)), None)
                tipo_vao = achado.tipo if achado else ("porta" if vao["peitoril"] == 0 else "janela")
                largura = round(vao["x1"] - vao["x0"], 3)
                d = E._novo_dado(cena, tipo_vao, {
                    "largura": largura, "altura": vao["altura"], "peitoril": vao["peitoril"], "z": dados["z"],
                    "folhas": (2 if largura > 1.3 else 1) if tipo_vao == "porta" else (2 if largura >= 0.8 else 1)})
                d.update(parede=E.dados(novo)["id"], segmento=0, posicao=(vao["x0"] + vao["x1"]) / 2, lado=1)
                if achado:
                    trocados.append(achado)
                    _, v, _ = _local(item.forma, (*achado.forma["centro"], achado.forma["z0"]))
                    d["lado"] = 1 if v >= dados["espessura"] / 2 else -1
                vaos.append(E._vao(novo, d))
        except ValueError as erro:
            item.resumo = f"só recebe a classe: {erro}"
            classificar.append(item)
            continue
        usados.update(id(s) for s in trocados)
        apagar += [item.grupo, *(s.grupo for s in trocados)]
        inserir += [novo, *vaos]
        convertidos += 1
    classificar += [s for s in soltos if id(s) not in usados]
    comandos = ([DeleteGroupCommand(g) for g in apagar] + [InsertGroupCommand(g) for g in inserir]
                + [_Classificar(i.grupo, E.TIPOS[i.tipo][1]) for i in classificar])
    if comandos:
        for g in inserir:
            E._camada(cena, g.layer)
        E._executar(historia, CompoundCommand(comandos))
        cena.selection.clear()
    return convertidos, len(classificar)
