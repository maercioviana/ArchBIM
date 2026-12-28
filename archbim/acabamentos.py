# SPDX-License-Identifier: GPL-3.0-or-later
"""Materiais dos elementos: a biblioteca, os dados técnicos e o que cada parte do elemento veste.

O elemento guarda em ``materiais`` a receita de cada parte ({"externa": {"mat": nome, "color": …}}), como o rodapé
guarda o perfil dele: refazer o sólido não perde a pintura. O nome liga a receita ao registro da base
(``scene.materials``), e mudar o material lá muda todos os elementos que o usam.
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

from core import history
from core.materials import Material
from core.paths import user_log_dir

CHAVE = "archbim"
_TEXTURAS = Path(__file__).resolve().parent.parent / "resources" / "textures" / "library"
CLASSES = ("alvenaria", "concreto", "argamassa e revestimento", "cerâmica", "pedra", "madeira", "metal", "vidro",
           "isolante", "gesso", "impermeabilização", "pintura", "solo e vegetação", "outros")
#: dados técnicos: condutividade (W/m·K), densidade (kg/m³) e carbono incorporado (kg CO₂e/m³; 0 = não informado)
DADOS = {"classe": "outros", "condutividade": 0.0, "densidade": 0.0, "carbono": 0.0, "descricao": ""}
#: partes que recebem material, por tipo; "corpo" é o que não tem nome próprio
PARTES = {"parede": ("corpo", "externa", "interna"), "laje": ("corpo", "topo", "base"),
          "telhado": ("corpo", "madeira"), "porta": ("folha", "batente", "vidro", "ferragem", "pedra"), "janela": ("batente", "vidro", "pedra"),
          "cortina": ("ferragem", "vidro"), "guarda": ("ferragem", "folha", "vidro"),
          **dict.fromkeys(("pilar", "viga", "escada", "rampa", "objeto", "moldura", "membrana", "malha", "morph", "massa",
                           "trelica", "revolucao", "luminaria"), ("corpo",))}
NOMES_PARTE = {"corpo": "corpo", "madeira": "madeiramento", "externa": "face externa", "interna": "face interna", "topo": "face de cima",
               "base": "face de baixo", "folha": "folha", "batente": "batente e esquadria", "vidro": "vidro",
               "ferragem": "ferragem e metal", "pedra": "soleira e pingadeira"}


def _m(classe, cor, condutividade, densidade, textura=None, sw=1.0, sh=1.0, opacidade=None):
    return {"cor": cor, "textura": textura and {"arquivo": textura, "sw": sw, "sh": sh}, "opacidade": opacidade,
            "classe": classe, "condutividade": condutividade, "densidade": densidade}


#: condutividade e densidade: valores usuais da ABNT NBR 15220-2, para o cálculo preliminar
PRONTOS = {
    "Bloco cerâmico": _m("alvenaria", "#c7704d", 0.90, 1600, "brick/brick_clay.png", 1.0, 0.6),
    "Tijolo aparente": _m("alvenaria", "#a8553c", 0.90, 1600, "brick/brick_red.png", 1.0, 0.6),
    "Bloco de concreto": _m("alvenaria", "#a9a9a6", 1.75, 2300, "concrete/concrete_blocks.png", 0.8, 0.8),
    "Concreto aparente": _m("concreto", "#b3b3b3", 1.75, 2400, "concrete/concrete_exposed.png", 1.2, 1.2),
    "Concreto armado": _m("concreto", "#b3b3b3", 1.75, 2400),
    "Reboco": _m("argamassa e revestimento", "#e6e0d4", 1.15, 2000),
    "Contrapiso": _m("argamassa e revestimento", "#c9c4ba", 1.15, 2000),
    "Pintura branca": _m("pintura", "#f7f7f5", 0.0, 0),
    "Pintura areia": _m("pintura", "#e3d3b3", 0.0, 0),
    "Pintura cinza": _m("pintura", "#a9adb0", 0.0, 0),
    "Cerâmica branca": _m("cerâmica", "#efefec", 0.90, 1600, "floor/floor_ceramic_white.png", 0.9, 0.9),
    "Porcelanato cinza": _m("cerâmica", "#b9bbbd", 0.90, 1600, "floor/floor_ceramic_gray.png", 1.2, 1.2),
    "Granito": _m("pedra", "#6b6a6c", 3.00, 2600),
    "Pedra em bloco": _m("pedra", "#a39c8f", 3.00, 2600, "stone/stone_ashlar.png", 1.2, 0.9),
    "Madeira": _m("madeira", "#b8854d", 0.23, 800),
    "Compensado": _m("madeira", "#c9a06b", 0.15, 500),
    "Aço": _m("metal", "#8f959b", 55.0, 7800),
    "Alumínio": _m("metal", "#c9ccd0", 230.0, 2700),
    "Vidro comum": _m("vidro", "#8cbfe6", 1.00, 2500, opacidade=0.35),
    "Gesso acartonado": _m("gesso", "#f2f2ed", 0.35, 900),
    "Lã de vidro": _m("isolante", "#edcc59", 0.045, 50),
    "Poliestireno expandido (EPS)": _m("isolante", "#f4f6f8", 0.040, 25),
    "Manta asfáltica": _m("impermeabilização", "#333338", 0.23, 1100),
    "Solo": _m("solo e vegetação", "#8a6b4c", 0.52, 1700),
    "Grama": _m("solo e vegetação", "#6f9950", 0.52, 1700),
}


def hexa(cor):
    return "#%02x%02x%02x" % tuple(round(max(0.0, min(1.0, c)) * 255) for c in cor[:3])


def rgba(texto):
    return (*(int(texto.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)), 1.0)


# ---- biblioteca do usuário ----------------------------------------------------
def _arquivo():
    return user_log_dir() / "materiais.json"


def meus() -> dict:
    try:
        return {str(n): {**_m("outros", "#c0c0c0", 0.0, 0.0), **v} for n, v in
                json.loads(_arquivo().read_text(encoding="utf-8")).items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def biblioteca() -> dict:
    return {**PRONTOS, **meus()}


def _gravar(todos):
    novo = _arquivo().with_suffix(".tmp")
    novo.write_text(json.dumps(todos, ensure_ascii=False, indent=1), encoding="utf-8")
    novo.replace(_arquivo())


def guardar_na_biblioteca(nome, ficha):
    if nome in PRONTOS:
        raise ValueError("esse nome é de um material que vem com o programa; escolha outro")
    _gravar({**meus(), nome: ficha})


def excluir_da_biblioteca(nome):
    _gravar({n: v for n, v in meus().items() if n != nome})


# ---- fichas: o que a janela edita ----------------------------------------------
def material(nome, ficha) -> Material:
    """O material da base com a aparência da ficha."""
    t = ficha.get("textura")
    if t:
        arquivo = Path(t["arquivo"])
        t = {"path": str(arquivo if arquivo.is_absolute() else _TEXTURAS / arquivo), "sw": float(t["sw"]), "sh": float(t["sh"])}
    return Material(nome, rgba(ficha["cor"]), t or None, ficha.get("opacidade"))


def nomes(materiais):
    """Os do projeto primeiro, depois os da biblioteca que ele ainda não usa."""
    return sorted(materiais) + [n for n in sorted(biblioteca()) if n not in materiais]


def dados_tecnicos(cena, nome):
    guardado = ((cena.plugin_data.get(CHAVE) or {}).get("materiais") or {}).get(nome)
    achado = guardado or biblioteca().get(nome) or {}
    return {k: achado.get(k, v) for k, v in DADOS.items()}


def ficha(cena, nome):
    """Aparência e dados de um material do projeto ou da biblioteca; None se não existe."""
    m = cena.materials.get(nome)
    if m is None:
        f = biblioteca().get(nome)
        return None if f is None else {**DADOS, **f}
    t = m.texture
    return {"cor": hexa(m.color or (0.8, 0.8, 0.8)), "opacidade": m.opacity,
            "textura": {"arquivo": t.get("path", ""), "sw": t.get("sw", 1.0), "sh": t.get("sh", 1.0)} if t else None,
            **dados_tecnicos(cena, nome)}


def receita(cena, nome):
    """O que as faces recebem; o material da biblioteca entra no projeto no primeiro uso."""
    if nome not in cena.materials:
        f = biblioteca().get(nome)
        if f is None:
            raise ValueError(f"o material «{nome}» não existe")
        cena.materials[nome] = material(nome, f)
    return cena.materials[nome].face_attrs()


def salvar(cena, historia, nome, f, antigo=None):
    """Grava a ficha no projeto; ``antigo`` é o nome de antes. Tudo que usa o material muda junto."""
    from . import elementos as E
    nome = nome.strip()
    if not nome:
        raise ValueError("dê um nome ao material")
    if nome != antigo and nome in cena.materials:
        raise ValueError("já existe um material com esse nome neste projeto")
    novo = material(nome, f)
    projeto = E.projeto(cena)
    fichas = {k: v for k, v in (projeto.get("materiais") or {}).items() if k != antigo}
    projeto["materiais"] = {**fichas, nome: {k: f.get(k, v) for k, v in DADOS.items()}}
    with E.um_passo(historia):
        if antigo in cena.materials:
            velho = cena.materials[antigo]
            novo.finish, novo.render, novo.maps = velho.finish, velho.render, velho.maps
            E._executar(historia, history.RestampMaterialCommand(antigo, novo))
        else:
            E._executar(historia, history.SetFaceMaterialTagCommand([], nome, novo))
        E._executar(historia, history.SetPluginDataCommand(CHAVE, projeto))


class Tirar(history.Command):
    """Tira do projeto um material que ninguém usa."""

    def __init__(self, nome):
        self.nome = nome

    def do(self, cena):
        self.velho = cena.materials.pop(self.nome)
        cena.version += 1

    def undo(self, cena):
        cena.materials[self.nome] = self.velho
        cena.version += 1


def usos(cena, nome):
    """Quantas faces, na cena inteira, vestem o material."""
    malhas = {id(g.mesh): g.mesh for g in cena.groups if g.mesh is not None}
    return sum(f.attrs.get("mat") == nome for m in [cena.loose_mesh, *malhas.values()] if m is not None for f in m.faces)


# ---- nos elementos --------------------------------------------------------------
def aceitar(cena, d):
    """Os campos ``mat_<parte>`` guardam o nome; ``materiais`` fica com a receita de cada um."""
    antes, novas = d.pop("materiais", None) or {}, {}
    for parte in PARTES.get(d["tipo"], ()):
        nome = d.get("mat_" + parte)
        if not nome:
            continue
        velha = antes.get(parte)
        if velha and velha["mat"] == nome and nome not in cena.materials and nome not in PRONTOS:
            cena.materials[nome] = Material(nome, velha.get("color"), velha.get("texture"), velha.get("opacity"))
        # shortcut: o material usado entra no registro fora do desfazer; sem uso, a limpeza da base o tira
        novas[parte] = receita(cena, nome)
    if novas:
        d["materiais"] = novas


def receitas(d):
    """Todas as receitas guardadas no elemento, para ler ou trocar no lugar."""
    saida = list((d.get("materiais") or {}).values())
    saida += [c["receita"] for c in [*(d.get("camadas_def") or []), *(d.get("saliencias") or [])] if c.get("receita")]
    return saida


def da_face(d, nome, parte=None):
    """A receita de uma face: ``nome`` é a cor da peça (None = o corpo) e ``parte``, o lado dela; None = a de fábrica."""
    mats = d.get("materiais")
    if isinstance(nome, dict):                              # camada com material próprio
        return (mats or {}).get(parte) or nome
    if not mats:
        return None
    if mats.get(parte):
        return mats[parte]
    if d["tipo"] == "telhado" and isinstance(nome, tuple):
        from . import telhado as T
        return mats.get("madeira" if nome in T.MADEIRAS else "corpo")
    if isinstance(nome, str) and nome in mats:
        return mats[nome]
    if d["tipo"] == "objeto":
        from . import objetos as O
        return mats.get("corpo") if nome in (None, O.PECAS.get(d["peca"], O.PECAS["volume"])[3]) else None
    if nome is None or isinstance(nome, tuple) and d["tipo"] not in ("parede", "laje"):
        return mats.get("corpo")
    return None


def pintar(face, r):
    """Veste a face com a receita (que, relida do arquivo, traz listas no lugar de tuplas)."""
    for k in ("mat", "color", "texture", "opacity"):
        face.attrs.pop(k, None)
    face.attrs.update({k: tuple(v) if k == "color" else copy.deepcopy(v) for k, v in r.items()})


def atualizar(cena, nome=None, nova=None):
    """[(grupo, dados novos)] dos elementos cuja receita não é mais a do registro (ou a ``nova`` de ``nome``)."""
    from . import elementos as E
    mudaram = []
    for g, d in E.todos(cena):
        if not receitas(d):
            continue
        novo = copy.deepcopy(d)
        for r in receitas(novo):
            m = nova if r["mat"] == nome else cena.materials.get(r["mat"])
            if m is not None:
                r.clear()
                r.update(m.face_attrs())
        for parte, r in (novo.get("materiais") or {}).items():
            novo["mat_" + parte] = r["mat"]
        if novo != d:
            mudaram.append((g, novo))
    return mudaram


def ao_abrir(cena):
    """O projeto aberto traz as imagens noutra pasta: as receitas dos elementos apontam para ela."""
    for g, novo in atualizar(cena):
        g.ext[CHAVE] = novo


class Seguidor:
    """Material mudado no registro (por qualquer janela): os elementos guardam a receita nova."""

    com_comando = True

    @staticmethod
    def antes(_cena):
        return True

    @staticmethod
    def depois(cena, _antes, comando):
        trocas = [c for c in _todos(comando) if isinstance(c, history.RestampMaterialCommand)]
        exts = {}
        for c in trocas:
            for g, novo in atualizar(cena, c._name, c._new):
                exts[id(g)] = (g, copy.deepcopy(g.ext), {**copy.deepcopy(g.ext), CHAVE: novo})
        if not exts:
            return None
        from .juntas import RefazerParedes
        passo = RefazerParedes([], list(exts.values()))
        passo.do(cena)
        return passo


def _todos(comando):
    return [comando, *(x for c in getattr(comando, "commands", None) or () for x in _todos(c))]


# ---- desempenho ------------------------------------------------------------------
def resistencia(cena, camadas):
    """(resistência das camadas em m²·K/W, os nomes sem condutividade informada); ``camadas``: [(nome, espessura)]."""
    total, faltam = 0.0, []
    for nome, espessura in camadas:
        k = dados_tecnicos(cena, nome)["condutividade"]
        if k > 0:
            total += espessura / k
        elif espessura > 0:
            faltam.append(nome)
    return total, faltam


def transmitancia(resistencia_das_camadas, horizontal=False):
    """U em W/m²·K, com as resistências superficiais da NBR 15220-2 (fluxo horizontal na parede, ascendente na laje)."""
    return 1.0 / (resistencia_das_camadas + (0.10 if horizontal else 0.13) + 0.04)


def area_da_face(f):
    return sum(math.dist((0, 0, 0), _cruz(t)) / 2 for t in f.triangulate())


def _cruz(t):
    a, b, c = (p.toTuple() for p in t)
    u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
    return u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]


#: os nomes do projeto aberto, para os campos (a casca o preenche)
def do_projeto():
    return ()


history.SEGUIDORES.append(Seguidor)
