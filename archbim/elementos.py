# SPDX-License-Identifier: GPL-3.0-or-later
"""Elementos BIM na cena: criar, editar, apagar, pavimentos e biblioteca.

Cada elemento é um grupo do IngeTrazo com ``ext["archbim"]`` (os parâmetros) e
``ifc`` (a classe). Assim o .igz abre no IngeTrazo e o levantamento e o IFC
do programa-base funcionam sem nada a mais. ``xform`` começa identidade: mover
ou girar com as ferramentas comuns fica nela e sobrevive à reedição.
"""
from __future__ import annotations

import contextlib
import copy
import math
import time
import uuid

from PySide6.QtGui import QMatrix4x4, QVector3D, QVector4D

from core import openings
from core import group as _grupos
from core.group import Group
from core.history import Command, CompoundCommand, DeleteGroupCommand, InsertGroupCommand, SetPluginDataCommand
from core.layers import Layer
from core.mesh import PAINT_KEYS, Mesh

from . import acabamentos as AC
from . import escadas as ES
from . import formas_parede as FP
from . import geometria as G
from . import guarda as GD
from . import molduras as M
from . import montagem as MO
from . import novos as N
from . import objetos as O
from . import recorte
from . import telhado as T

CHAVE = "archbim"
VAOS = ("porta", "janela")

#: tipo -> (rótulo, classe IFC, cor, parâmetros editáveis com o padrão; None = vem do pavimento)
#: A caixa do topo mostra os primeiros; «Todos os parâmetros» mostra a lista inteira.
TIPOS = {
    "parede": ("Parede", "IfcWall", (0.86, 0.84, 0.80), {
        "espessura": 0.15, "altura": None, "referencia": "eixo", "elevacao": 0.0, "fechada": False,
        "estrutura": "básica", "composicao": "alvenaria rebocada 15", "perfil": "com rodapé", "camadas_def": [], "perfil_def": {}, "saliencias": [], "forma_topo": "reto",
        "altura_pico": 4.0, "unir": True, "espessura_fim": 0.0}),
    "porta": ("Porta", "IfcDoor", (0.55, 0.36, 0.20), {
        "largura": 0.80, "altura": 2.10, "peitoril": 0.0, "folhas": 1, "abertura": "de abrir", "sentido": "esquerda",
        "graus": 0.0, "batente": 0.04, "espessura_folha": 0.035, "guarnicao": 0.0, "guarnicao_lado": "frente",
        "bandeira": 0.0, "visor": False, "puxador": True, "recuo_folha": 0.0, "soleira": 0.0}),
    "janela": ("Janela", "IfcWindow", (0.92, 0.92, 0.92), {
        "largura": 1.20, "altura": 1.00, "peitoril": 1.10, "folhas": 2, "esquadria": "de correr",
        "sentido": "esquerda", "graus": 0.0, "batente": 0.04, "travessas": 0, "guarnicao": 0.0,
        "guarnicao_lado": "frente", "pingadeira": 0.0, "recuo_folha": None}),
    "pilar": ("Pilar", "IfcColumn", (0.72, 0.72, 0.74), {
        "secao": "retangular", "largura": 0.20, "profundidade": 0.30, "altura": None, "angulo": 0.0,
        "elevacao": 0.0, "alma": 0.0056, "mesa": 0.0085, "chapa": 0.0, "encaixe": "centro"}),
    "viga": ("Viga", "IfcBeam", (0.66, 0.66, 0.70), {
        "secao": "retangular", "largura": 0.15, "profundidade": 0.40, "topo": None, "alma": 0.0056, "mesa": 0.0085,
        "referencia": "eixo", "estrutura": "básica", "composicao": "laminada 3 lamelas"}),
    "laje": ("Laje", "IfcSlab", (0.78, 0.78, 0.76), {"espessura": 0.12, "nivel": 0.0, "plano": "topo",
        "estrutura": "básica", "composicao": "piso + contrapiso + concreto 17", "camadas_def": []}),
    "telhado": ("Telhado", "IfcRoof", (0.70, 0.34, 0.24), {
        "forma": "duas águas", "inclinacao": 30.0, "montagem": "completo", "telha": "cerâmica romana",
        "tesoura": "nenhuma", "beiral": 0.40, "cumeeira": "automática", "espessura": 0.10, "base": None,
        "unir": True, "angulo": 0.0, "empenas": "", "inclinacoes": "",
        # telhas e ripas (0 = a medida própria da telha escolhida)
        "telhas": "fiadas", "telha_espessura": 0.0, "telha_largura": 0.0, "galga": 0.0,
        "ripas": True, "ripa_largura": 0.05, "ripa_altura": 0.015,
        "caibros": True, "caibro_largura": 0.05, "caibro_altura": 0.06, "caibro_espacamento": 0.50,
        "tercas": True, "terca_largura": 0.06, "terca_altura": 0.12, "terca_espacamento": 1.50,
        "cumeeira_largura": 0.06, "cumeeira_altura": 0.16,
        "tesoura_largura": 0.06, "tesoura_altura": 0.12, "tesoura_espacamento": 3.00}),
    "escada": ("Escada", "IfcStair", (0.74, 0.70, 0.64), {
        "tipo_escada": "reta", "material": "concreto armado", "degraus": "laje inclinada", "largura": 1.00, "altura": None, "piso": 0.28,
        "espelho_max": 0.18, "guarda_corpo": "nenhum", "modelo_guarda": GD.PADRAO, "altura_guarda": 0.90,
        "numero_degraus": 0, "degraus_leque": 0, "patamar_apos": 0, "patamar": 0.0, "lado_curva": "esquerda", "vao_central": 0.10,
        "raio_interno": 0.10, "angulo_total": 360.0, "bocel": 0.0, "espessura_degrau": 0.05,
        "espessura_laje": 0.12, "apoio": "nenhum", "longarina_largura": 0.06, "longarina_altura": 0.20,
        "acabamento_piso": 0.0, "mostrar_escada": "completa", "elevacao": 0.0}),
    # as medidas do modelo ficam gravadas no elemento, como o perfil do rodapé
    "guarda": ("Guarda-corpo", "IfcRailing", (0.55, 0.57, 0.60), {
        "modelo_guarda": GD.PADRAO,
        **{k: v for k, v in GD.PRONTOS[GD.PADRAO].items() if k != "perfil_corrimao"},
        "face": "esquerda", "elevacao": 0.0, "fechada": False}),
    "objeto": ("Objeto", "IfcFurniture", (0.66, 0.45, 0.31), {
        "peca": "mesa", "largura": 1.20, "profundidade": 0.80, "altura": 0.76, "angulo": 0.0, "elevacao": 0.0}),
    # o perfil escolhido fica gravado no elemento (perfil_pontos): o projeto abre igual em outro computador
    "moldura": ("Rodapé/Rodateto", "IfcCovering", (0.93, 0.92, 0.88), {
        "modelo": "reto 7 cm", "altura_perfil": 0.07, "saliencia": 0.015, "face": "esquerda", "elevacao": 0.0,
        "teto": None, "interromper": True}),
}
TIPOS.update(N.TIPOS)
for _tipo, _partes in AC.PARTES.items():                    # o material de cada parte; vazio = a cor de fábrica
    TIPOS[_tipo][3].update({"mat_" + p: "" for p in _partes})
#: valem para todos os tipos; vazio = o padrão do tipo
COMUNS = {"nome": "", "cor": "", "camada": "", "reforma": "existente"}
REFORMA = ("existente", "demolir", "novo")
CORES_VAO = {"batente": (0.93, 0.92, 0.88, 1.0), "folha": (0.55, 0.36, 0.20, 1.0), "vidro": (0.55, 0.75, 0.90, 0.35),
             "ferragem": (0.45, 0.46, 0.48, 1.0), "pedra": (0.72, 0.70, 0.66, 1.0)}
ESCOLHAS = {"encaixe": tuple(G.ENCAIXES), "montagem": ("completo", "volume"), "telha": tuple(T.TELHAS), "telhas": T.DESENHOS,
            "tesoura": T.TESOURAS, "secao": G.SECOES, "forma": G.TELHADOS, "referencia": G.REFERENCIAS,
            "abertura": ("de abrir", "de correr", "vão livre"), "sentido": ("esquerda", "direita"),
            "esquadria": ("de correr", "de abrir", "fixa", "maxim-ar"), "guarnicao_lado": ("frente", "verso", "os dois"),
            "cumeeira": ("automática", "em x", "em y"), "reforma": REFORMA,
            "estrutura": G.ESTRUTURAS, "forma_topo": G.FORMAS_TOPO, "plano": G.PLANOS,
            "perfil": tuple(G.PERFIS_PAREDE), "degraus": ES.DEGRAUS, "tipo_escada": ES.FORMAS, "apoio": ES.APOIOS, "mostrar_escada": ES.MOSTRAR, "material": ES.MATERIAIS,
            "lado_curva": ("esquerda", "direita"), "uso": GD.USOS, "fechamento": GD.FECHAMENTOS,
            "acabamento": GD.ACABAMENTOS,
            "guarda_corpo": ("nenhum", "esquerdo", "direito", "ambos"), "peca": tuple(O.PECAS)}
ESCOLHAS.update(N.ESCOLHAS)
eixo = G.eixo


def atualizar_modelos():
    ESCOLHAS["modelo"] = tuple(M.modelos())
    ESCOLHAS["modelo_guarda"] = tuple(GD.modelos())


ESCOLHAS["face"] = ("esquerda", "direita")
atualizar_modelos()


def _preparar_guarda(d, pedidos=()):
    """Como no rodapé: escolher o modelo traz as medidas dele, menos as pedidas junto."""
    if "perfil_corrimao" not in d or ("modelo_guarda" in pedidos and "perfil_corrimao" not in pedidos):
        modelo = GD.modelos().get(d["modelo_guarda"])
        if modelo is None:
            if "perfil_corrimao" in d:
                return
            raise ValueError(f"o modelo «{d['modelo_guarda']}» não existe neste computador")
        d.update({k: v for k, v in modelo.items() if k not in pedidos})


def _preparar_escada(d, pedidos=()):
    """O material traz o jeito de construir; o modelo de guarda-corpo traz as medidas dele."""
    d.setdefault("material", "concreto armado")
    if "material" in pedidos:
        d.update({k: v for k, v in ES.PRESETS.get(d["material"], {}).items() if k not in pedidos})
    _guarda_embutida(d, pedidos)


def _guarda_embutida(d, pedidos=()):
    """O guarda-corpo da escada ou da rampa: as medidas do modelo ficam gravadas no elemento."""
    d.setdefault("modelo_guarda", GD.PADRAO)
    if "guarda_dados" in d and "modelo_guarda" not in pedidos:
        return
    modelo = GD.modelos().get(d["modelo_guarda"])
    if modelo is None:
        return
    d["guarda_dados"] = modelo
    if "modelo_guarda" in pedidos and "altura_guarda" not in pedidos:
        d["altura_guarda"] = modelo["altura_guarda"]


def _preparar_luminaria(cena, d, pedidos):
    pavs = projeto(cena)["pavimentos"]
    piso = min(range(len(pavs)), key=lambda i: abs(pavs[i]["cota"] - d["z"]))
    N.LU.preparar(d, pedidos, cota_do_forro(cena, piso, 0.0) - d["z"])


def _preparar_anotacao(cena, d, pedidos):
    from . import anotacao
    anotacao.preparar(cena, d, pedidos)


#: tipo -> função(cena, dados, mudanças pedidas) chamada ao criar e ao editar
PREPARAR = {"massa": N.preparar_massa, "rampa": lambda _cena, d, pedidos: _guarda_embutida(d, pedidos), "luminaria": _preparar_luminaria,
            "anotacao": _preparar_anotacao, "parede": MO.preparar, "laje": MO.preparar}


def _preparar_moldura(d, mudou=()):
    """Escolher um modelo traz o perfil e as medidas dele (menos as medidas pedidas junto)."""
    if "perfil_pontos" not in d or ("modelo" in mudou and "perfil_pontos" not in mudou):
        achado = M.modelos().get(d["modelo"])
        if achado is None:
            raise ValueError(f"o modelo «{d['modelo']}» não existe mais")
        d["onde"], d["perfil_pontos"] = achado
    saliencia, altura = M.medidas(d["perfil_pontos"])
    for chave, valor in (("altura_perfil", altura / 1000), ("saliencia", saliencia / 1000)):
        if ("modelo" in mudou or "perfil_pontos" in mudou) and chave not in mudou:
            d[chave] = round(valor, 5)
    return d


def graus_aberta(tipo, valores):
    """Quanto a folha abre quando se escolhe «aberta»; None quando não há folha que abra."""
    modelo = valores.get("abertura", "de abrir") if tipo == "porta" else valores.get("esquadria", "de correr")
    if modelo in ("vão livre", "fixa") or (tipo == "janela" and modelo == "de correr"
                                           and int(valores.get("folhas", 2)) < 2):
        return None
    return 30.0 if modelo == "maxim-ar" else 90.0


def _rgba(texto, padrao):
    """«#rrggbb» -> (r, g, b, 1); qualquer outra coisa devolve o padrão."""
    try:
        t = texto.lstrip("#")
        if len(t) != 6:
            return padrao
        return (*(int(t[i:i + 2], 16) / 255 for i in (0, 2, 4)), 1.0)
    except (ValueError, AttributeError):
        return padrao


def _biblioteca():
    itens = []

    def item(categoria, nome, tipo, **params):
        itens.append((categoria, nome, tipo, params))

    for nome, e in (("Meia-vez 10 cm", .10), ("Alvenaria 15 cm", .15), ("Alvenaria 20 cm", .20),
                    ("Alvenaria 25 cm", .25), ("Drywall 7 cm", .07), ("Drywall 10 cm", .10), ("Concreto 12 cm", .12)):
        item("Paredes", nome, "parede", espessura=e)
    item("Paredes", "Mureta 1,10 m", "parede", espessura=.15, altura=1.10)
    item("Paredes", "Platibanda 0,60 m", "parede", espessura=.15, altura=.60)
    for w in (.60, .70, .80, .90, 1.00):
        item("Portas", f"Porta de abrir {w:.2f} x 2,10", "porta", largura=w, altura=2.10, guarnicao=.05)
    for w in (1.20, 1.60):
        item("Portas", f"Porta dupla {w:.2f} x 2,10", "porta", largura=w, altura=2.10, folhas=2, guarnicao=.05)
    item("Portas", "Porta com visor 0,90", "porta", largura=.90, visor=True)
    item("Portas", "Porta com bandeira 0,80", "porta", largura=.80, altura=2.60, bandeira=.40)
    item("Portas", "Porta de correr 1,60", "porta", largura=1.60, folhas=2, abertura="de correr")
    item("Portas", "Porta de vidro de correr 3,00", "porta", largura=3.00, altura=2.20, folhas=4,
         abertura="de correr", visor=True)
    item("Portas", "Vão livre 1,00", "porta", largura=1.00, abertura="vão livre")
    item("Portas", "Portão de garagem 3,00", "porta", largura=3.00, altura=2.40, folhas=1, puxador=False)
    for w, h, peit, f in ((1.00, 1.00, 1.10, 2), (1.20, 1.00, 1.10, 2), (1.50, 1.20, .90, 2), (2.00, 1.20, .90, 4)):
        item("Janelas", f"De correr {w:.2f} x {h:.2f}", "janela", largura=w, altura=h, peitoril=peit, folhas=f,
             pingadeira=.04)
    for w, f in ((.60, 1), (1.20, 2)):
        item("Janelas", f"De abrir {w:.2f} x 1,00", "janela", largura=w, altura=1.0, folhas=f, esquadria="de abrir")
    for w, h, peit in ((.60, .60, 1.50), (.80, .60, 1.50), (1.20, .60, 1.50)):
        item("Janelas", f"Maxim-ar {w:.2f} x {h:.2f}", "janela", largura=w, altura=h, peitoril=peit, folhas=1,
             esquadria="maxim-ar", graus=20.0)
    item("Janelas", "Fixa 1,00 x 1,00", "janela", largura=1.0, altura=1.0, folhas=1, esquadria="fixa")
    item("Janelas", "Pano de vidro 2,40 x 2,20", "janela", largura=2.4, altura=2.2, peitoril=0.0, folhas=3,
         esquadria="fixa", travessas=1)
    for b, h in ((.14, .26), (.15, .30), (.19, .19), (.20, .20), (.20, .40), (.25, .25), (.30, .30), (.40, .40)):
        item("Pilares", f"Concreto {b * 100:.0f} x {h * 100:.0f}", "pilar", largura=b, profundidade=h)
    for d in (.25, .30, .40, .50):
        item("Pilares", f"Circular Ø{d * 100:.0f}", "pilar", secao="circular", largura=d, profundidade=d)
    for b, h in ((.12, .30), (.14, .40), (.15, .40), (.15, .50), (.20, .50), (.20, .60), (.30, .60)):
        item("Vigas", f"Concreto {b * 100:.0f} x {h * 100:.0f}", "viga", largura=b, profundidade=h)

    def aco(familia, nome, secao, h, b, alma, mesa):
        """Medidas em mm."""
        dados = dict(secao=secao, profundidade=h / 1000, largura=b / 1000, alma=alma / 1000, mesa=mesa / 1000)
        item(f"Aço - pilares/{familia}", nome, "pilar", **dados)
        item(f"Aço - vigas/{familia}", nome, "viga", **dados)

    # Perfis em mm: altura, largura, alma, mesa. Valores de referência: conferir com o fabricante.
    for h, b, a, m in ((80, 46, 3.8, 5.2), (100, 55, 4.1, 5.7), (120, 64, 4.4, 6.3), (140, 73, 4.7, 6.9),
                       (160, 82, 5.0, 7.4), (180, 91, 5.3, 8.0), (200, 100, 5.6, 8.5), (220, 110, 5.9, 9.2),
                       (240, 120, 6.2, 9.8), (270, 135, 6.6, 10.2), (300, 150, 7.1, 10.7), (330, 160, 7.5, 11.5),
                       (360, 170, 8.0, 12.7), (400, 180, 8.6, 13.5), (450, 190, 9.4, 14.6), (500, 200, 10.2, 16.0),
                       (550, 210, 11.1, 17.2), (600, 220, 12.0, 19.0)):
        aco("IPE", f"IPE {h}", G.PERFIL_I, h, b, a, m)
    for n, h, b, a, m in ((100, 96, 100, 5, 8), (120, 114, 120, 5, 8), (140, 133, 140, 5.5, 8.5),
                          (160, 152, 160, 6, 9), (180, 171, 180, 6, 9.5), (200, 190, 200, 6.5, 10),
                          (220, 210, 220, 7, 11), (240, 230, 240, 7.5, 12), (260, 250, 260, 7.5, 12.5),
                          (300, 290, 300, 8.5, 14), (400, 390, 300, 11, 19)):
        aco("HEA", f"HEA {n}", G.PERFIL_I, h, b, a, m)
    for h, b, a, m in ((80, 45, 6, 8), (100, 50, 6, 8.5), (140, 60, 7, 10), (200, 75, 8.5, 11.5)):
        aco("U", f"UPN {h}", "perfil U", h, b, a, m)
    for lado, e in ((40, 4), (50, 5), (75, 6), (100, 8)):
        aco("Cantoneiras", f"L {lado} x {lado} x {e}", "cantoneira L", lado, lado, e, e)
    for h, b, e in ((40, 40, 2), (50, 50, 2), (80, 40, 2), (100, 100, 3), (150, 100, 4.75)):
        aco("Tubos", f"Tubo {h} x {b} x {e}", G.TUBO_RET, h, b, e, e)
    for d, e in ((48.3, 3), (60.3, 3), (88.9, 3.75), (114.3, 4.5)):
        aco("Tubos", f"Tubo Ø{d} x {e}", G.TUBO_CIRC, d, d, e, e)
    for e in (.08, .10, .12, .15, .20, .25):
        item("Lajes", f"Laje {e * 100:.0f} cm", "laje", espessura=e)
    item("Lajes", "Contrapiso 5 cm", "laje", espessura=.05)
    for nome, forma, i, mais in (
            ("Cerâmica duas águas 30°", "duas águas", 30, {}), ("Quatro águas 30°", "quatro águas", 30, {}),
            ("Cerâmica com tesouras Howe", "duas águas", 30, {"tesoura": "Howe"}),
            ("Fibrocimento 10°", "duas águas", 10, {"telha": "fibrocimento", "caibros": False, "ripas": False,
                                                     "terca_espacamento": 1.40}),
            ("Metálica uma água 8°", "uma água", 8, {"telha": "metálica", "caibros": False, "ripas": False}),
            ("Cobertura plana", "plana", 1, {})):
        item("Telhados", nome, "telhado", forma=forma, inclinacao=float(i), **mais)
    for w in (.90, 1.20):
        item("Escadas", f"Escada reta {w:.2f}", "escada", largura=w)
        item("Escadas", f"Com guarda-corpo {w:.2f}", "escada", largura=w, guarda_corpo="ambos")
        item("Escadas", f"Degraus vazados {w:.2f}", "escada", largura=w, degraus="vazados", guarda_corpo="ambos")
        item("Escadas", f"Longarinas laterais {w:.2f}", "escada", largura=w, degraus="vazados",
             apoio="longarinas laterais", guarda_corpo="ambos")
        item("Escadas", f"Viga central {w:.2f}", "escada", largura=w, degraus="vazados", apoio="viga central")
        item("Escadas", f"Laje inclinada {w:.2f}", "escada", largura=w, degraus="laje inclinada")
        item("Escadas", f"Cascata {w:.2f}", "escada", largura=w, degraus="cascata", espessura_degrau=0.04)
        for forma in ("com patamar", "em L", "em U", "em L com leque", "em U com leque"):
            item("Escadas", f"Escada {forma} {w:.2f}", "escada", largura=w, tipo_escada=forma)
        item("Escadas", f"Caracol {w:.2f}", "escada", largura=w, tipo_escada="caracol", degraus="vazados",
             guarda_corpo="esquerdo")
    for material in ES.MATERIAIS[1:]:
        for forma in ("reta", "em L com leque"):
            item("Escadas", f"{material.capitalize()}, {forma}", "escada", material=material, tipo_escada=forma,
                 **ES.PRESETS[material])
    for nome, mais in (("Acessível 8,33 %", {}), ("Acessível 6,25 %", {"inclinacao_pct": 6.25}),
                       ("Suave 5 %", {"inclinacao_pct": 5.0}), ("Acessível em L", {"tipo_rampa": "em L"}),
                       ("Acessível em U", {"tipo_rampa": "em U"}),
                       ("Garagem 20 % (veículos)", {"inclinacao_pct": 20.0, "largura": 3.0, "guarda_corpo": "nenhum",
                                                    "corpo_rampa": "maciça", "desnivel_lance": 10.0})):
        item("Rampas", nome, "rampa", **mais)
    for p, e in ((1.00, 1.00), (1.50, 1.20), (2.00, 1.50)):
        item("Paredes cortina", f"Painéis {p:.2f} x {e:.2f}", "cortina", painel_largura=p, travessa_espacamento=e)
    item("Paredes cortina", "Sem travessas (painel alto)", "cortina", painel_largura=1.50, travessa_espacamento=0.0)
    item("Paredes cortina", "Montantes largos", "cortina", montante_largura=0.08, montante_profundidade=0.15,
         travessa_altura=0.08)
    for w, h, peit in ((1.20, 1.20, 0.90), (1.50, 1.50, 0.90), (2.00, 1.20, 1.00)):
        item("Janelas de canto", f"{w:.2f} x {h:.2f} nas duas paredes", "janela_canto", largura=w, largura_b=w,
             altura=h, peitoril=peit)
    item("Membranas", "Plana 3 cm", "membrana")
    item("Membranas", "Inclinada 15°", "membrana", inclinacao=15.0)
    item("Membranas", "Abóbada (flecha 1 m)", "membrana", curvatura="abóbada", flecha=1.0)
    item("Membranas", "Cúpula (flecha 1,5 m)", "membrana", curvatura="cúpula", flecha=1.5)
    item("Malhas e terreno", "Terreno sólido 1 m", "malha", fundo=1.0)
    item("Malhas e terreno", "Terreno em camadas", "malha", fundo=3.0, camadas="solo 0.3; aterro 1.2; rocha")
    item("Malhas e terreno", "Superfície (sem corpo)", "malha", modo="superfície")
    item("Morphs", "Prisma", "morph")
    item("Morphs", "Pirâmide", "morph", altura=2.0, escala_topo=0.0)
    item("Morphs", "Tronco", "morph", altura=2.0, escala_topo=0.5)
    item("Morphs", "Torcido 45°", "morph", altura=3.0, escala_topo=0.8, giro_topo=45.0)
    for nome, (nos, fechado, proprios) in N.RV.MODELOS.items():
        item("Revolução", nome.capitalize(), "revolucao", perfil=nos, perfil_fechado=fechado, **proprios)
    for nome, h, a in (("Bloco de 3 andares", 9.0, 3), ("Torre de 10 andares", 30.0, 10), ("Volume único", 6.0, 1)):
        item("Massas", nome, "massa", altura=h, andares=a)
    for mat in ("grama", "areia", "brita", "asfalto", "concreto", "água"):
        item("Subregiões do terreno", mat.capitalize(), "subregiao", camada=mat)
    item("Massas", "Torre torcida", "massa", altura=45.0, andares=15, giro_topo=60.0)
    item("Massas", "Torre afunilada", "massa", altura=45.0, andares=15, escala_topo=0.5)
    item("Malhas e terreno", "Com curvas de nível a cada 1 m", "malha", curvas=1.0)
    item("Linhas de divisa", "Divisa sem recuo", "divisa")
    for modelo, forma, extra in (("Pratt", "duas águas", {}), ("Howe", "duas águas", {}), ("Warren", "duas águas", {}),
                                 ("Warren com montantes", "paralela", {"altura": 1.2}), ("Fink", "duas águas", {}),
                                 ("Pratt", "paralela", {"altura": 1.0, "paineis": 8}),
                                 ("Howe", "uma água", {"altura": 1.4, "altura_apoio": 0.3})):
        item("Treliças", f"{modelo}, {forma}", "trelica", sistema=modelo, silhueta=forma, **extra)
    item("Treliças", "Tubular (Pratt)", "trelica", secao="tubo retangular", banzo_largura=0.08, banzo_altura=0.08,
         montante_largura=0.05, montante_altura=0.05, diagonal_largura=0.05, diagonal_altura=0.05, alma=0.004)
    for nome, ang in (("90° (perpendicular)", 90.0), ("60°", 60.0), ("45°", 45.0), ("Paralela", 0.0)):
        item("Estacionamento", f"Vagas {nome}", "estacionamento", angulo_vaga=ang,
             comprimento_vaga=6.0 if ang == 0 else 5.0, largura_vaga=2.5 if ang else 2.2)
    item("Estacionamento", "Vagas com 1 PCD", "estacionamento", pcd=1)
    for rotulo in ("Sala", "Quarto", "Cozinha", "Banheiro", "Circulação"):
        itens.append(("Ambientes", rotulo, "ambiente", {"nome": rotulo, "piso": "Laminado" if rotulo == "Quarto" else "Porcelanato"}))
    for r in (1.5, 3.0, 5.0):
        item("Linhas de divisa", f"Divisa com recuo {r:g} m", "divisa", recuo=r)
    for nome, modelo in GD.PRONTOS.items():
        item("Guarda-corpos e corrimãos", nome, "guarda", modelo_guarda=nome,
             **{k: v for k, v in modelo.items() if k != "perfil_corrimao"})
    for nome, (_onde, perfil) in M.PRONTOS.items():
        saliencia, altura = M.medidas(perfil)
        item("Rodapés e rodatetos", nome, "moldura", modelo=nome, altura_perfil=altura / 1000,
             saliencia=saliencia / 1000)
    for modelo in N.LU.MODELOS:
        item("Luminárias", modelo.capitalize(), "luminaria", modelo_luminaria=modelo, **N.LU.medidas(modelo))
    for peca, (_r, categoria, _c, _cor, tamanhos) in O.PECAS.items():
        for nome, larg, prof, alt, *elev in tamanhos:
            item(categoria, nome, "objeto", peca=peca, largura=larg, profundidade=prof, altura=alt,
                 elevacao=elev[0] if elev else 0.0)
    return itens


BIBLIOTECA = _biblioteca()


# ---- Pavimentos --------------------------------------------------------------
def projeto(cena) -> dict:
    d = cena.plugin_data.get(CHAVE)
    if not d or not d.get("pavimentos"):
        return {**(d or {}), "pavimentos": [{"nome": "Térreo", "cota": 0.0, "altura": 3.0}], "ativo": 0}
    return {**d, "pavimentos": [dict(p) for p in d["pavimentos"]], "ativo": d.get("ativo", 0)}


def pavimento(cena) -> dict:
    d = projeto(cena)
    return d["pavimentos"][min(d["ativo"], len(d["pavimentos"]) - 1)]


def corte_da_planta(cena) -> float:
    """Altura do plano de corte da planta acima do piso."""
    return projeto(cena).get("corte_planta", 1.20)


def cota_do_forro(cena, indice=None, folga=0.02):
    """Altura do plano da planta de forro do pavimento: logo abaixo da laje mais baixa que o cobre.

    Vale a laje cujo fundo fica entre meio metro acima do piso (fora a laje do próprio piso) e o
    teto do pavimento (cota + altura); sem laje, o próprio teto.
    """
    proj = projeto(cena)
    piso = proj["pavimentos"][proj["ativo"] if indice is None else indice]
    teto = piso["cota"] + piso["altura"]
    fundos = []
    for g, d in todos(cena):
        if d["tipo"] != "laje" or g.hidden:
            continue
        m = _matriz(g)
        fundo = min((m.map(v.position).z() for v in g.mesh.vertices), default=None)
        if fundo is not None and piso["cota"] + 0.5 < fundo <= teto + folga:
            fundos.append(fundo)
    return min(fundos, default=teto) - folga


def definir_corte_da_planta(cena, historia, altura):
    d = projeto(cena)
    d["corte_planta"] = float(altura)
    _executar(historia, SetPluginDataCommand(CHAVE, d))


def _executar(historia, comando):
    if not historia.execute(comando):
        raise ValueError(historia.last_rejected or historia.last_error or "o comando falhou")


class _Passos(Command):
    """Comandos já executados, com o que veio atrás de cada um (união, vãos, chanfros), num passo só."""

    def __init__(self, comandos):
        self.commands = list(comandos)

    def do(self, cena):
        for c in self.commands:
            c.do(cena)
            for f in getattr(c, "_followers", None) or ():
                f.do(cena)

    def undo(self, cena):
        for c in reversed(self.commands):
            for f in reversed(getattr(c, "_followers", None) or ()):
                f.undo(cena)
            c.undo(cena)


@contextlib.contextmanager
def um_passo(historia):
    """Tudo o que for executado dentro do bloco se desfaz de uma vez."""
    pilha = historia.undo_stack
    ultimo = pilha[-1] if pilha else None
    try:
        yield
    finally:
        i = next((k + 1 for k in range(len(pilha) - 1, -1, -1) if pilha[k] is ultimo), 0)
        if len(pilha) - i > 1:
            junto = _Passos(pilha[i:])
            junto._history_mesh = pilha[-1]._history_mesh
            pilha[i:] = [junto]


def novo_pavimento(cena, historia, nome, cota, altura):
    d = projeto(cena)
    nome = nome.strip()
    if not nome or any(p["nome"] == nome for p in d["pavimentos"]):
        raise ValueError("dê um nome de pavimento que ainda não exista")
    if not altura > 0:
        raise ValueError("a altura precisa ser maior que zero")
    d["pavimentos"].append({"nome": nome, "cota": float(cota), "altura": float(altura)})
    d["ativo"] = len(d["pavimentos"]) - 1
    _executar(historia, SetPluginDataCommand(CHAVE, d))


def ativar_pavimento(cena, historia, indice):
    d = projeto(cena)
    d["ativo"] = indice
    _executar(historia, SetPluginDataCommand(CHAVE, d))


# ---- Consulta ----------------------------------------------------------------
#: cópias feitas num mesmo gesto (mover/colar/espelhar com cópia): identificador antigo -> novo
_LOTE = {"t": 0.0, "ids": {}, "pendentes": []}


COPIA_DE = "archbim_copia_de"


def _ao_copiar(grupo):
    """Toda cópia de elemento ganha identificador próprio; vãos e janelas de canto copiados junto seguem a cópia.

    shortcut: o «mesmo gesto» é uma janela de 1 s entre cópias; só falha se uma cópia levar mais que isso.
    """
    d = dados(grupo)
    if not d:
        return
    agora = time.monotonic()
    if agora - _LOTE["t"] > 1.0:
        _LOTE.update(ids={}, pendentes=[])
    _LOTE["t"] = agora
    antigo, novo = d["id"], uuid.uuid4().hex[:12]
    d["id"] = _LOTE["ids"][antigo] = novo
    if d["tipo"] == "parede":
        grupo.ext[COPIA_DE] = antigo                 # copiada sozinha, as portas vêm atrás (vaos_seguem)
    resto = []
    for dd, chave in _LOTE["pendentes"]:             # vão copiado antes da parede dele
        if dd[chave] == antigo:
            dd[chave] = novo
        else:
            resto.append((dd, chave))
    _LOTE["pendentes"] = resto
    if d.get("parede") in _LOTE["ids"]:
        d["parede"] = _LOTE["ids"][d["parede"]]
    elif d.get("parede"):
        _LOTE["pendentes"].append((d, "parede"))
    if d.get("canto"):
        d["canto"] = _LOTE["ids"].setdefault("canto:" + d["canto"], uuid.uuid4().hex[:12])
    if d.get("conjunto"):                              # o grupo copiado é um grupo novo
        d["conjunto"] = _LOTE["ids"].setdefault("conjunto:" + d["conjunto"], uuid.uuid4().hex[:12])


_grupos.COPY_HOOKS.append(_ao_copiar)


def dados(grupo):
    ext = getattr(grupo, "ext", None)
    d = ext.get(CHAVE) if isinstance(ext, dict) else None
    return d if isinstance(d, dict) and d.get("tipo") in TIPOS else None


def todos(cena):
    """[(grupo, dados)] do que é construído; as anotações ficam em ``anotacao.todas``."""
    return [(g, d) for g, d in ((g, dados(g)) for g in cena.groups) if d and d["tipo"] != "anotacao"]


def por_id(cena, ident):
    return next((g for g, d in todos(cena) if d["id"] == ident), None)


def vaos_de(cena, parede):
    ident = dados(parede)["id"]
    return [g for g, d in todos(cena) if d.get("parede") == ident]


# ---- Telhados que se unem -----------------------------------------------------
def _montado(d):
    return d["tipo"] == "telhado" and d.get("montagem") == "completo" and d["forma"] != "plana"


def _deslocamento(matriz):
    """(x, y, z) se o grupo só foi transladado; None se foi girado ou escalado."""
    m = QMatrix4x4(matriz)
    t = m.column(3)
    m.setColumn(3, QVector4D(0, 0, 0, 1))
    return (t.x(), t.y(), t.z()) if m.isIdentity() else None


def _retangulo_no_mundo(d, matriz):
    desloca = _deslocamento(matriz)
    if desloca is None or d["tipo"] != "telhado":
        return None
    xs, ys = zip(*[q for contorno, _b, _g in T.planta(d) for q in contorno])
    return min(xs) + desloca[0], min(ys) + desloca[1], max(xs) + desloca[0], max(ys) + desloca[1]


def _sobrepoem(a, b):
    return bool(a and b) and a[0] < b[2] - 0.01 and b[0] < a[2] - 0.01 and a[1] < b[3] - 0.01 and b[1] < a[3] - 0.01


def _une(d):
    return _montado(d) and d.get("unir", True)


def _telhados(cena):
    """[(grupo, dados, matriz)] dos telhados."""
    return [(g, d, g.xform if g.xform is not None else QMatrix4x4()) for g, d in todos(cena) if d["tipo"] == "telhado"]


def vizinhos_do_telhado(d, matriz, telhados):
    """Parâmetros dos telhados unidos a ``d``, já nas coordenadas dele."""
    meu = _retangulo_no_mundo(d, matriz)
    if not (_une(d) and meu):
        return []
    desloca = _deslocamento(matriz)
    saida = []
    for _g, outro, m in telhados:
        if outro is d or not (_une(outro) and _sobrepoem(meu, _retangulo_no_mundo(outro, m))):
            continue
        dx, dy, dz = (a - b for a, b in zip(_deslocamento(m), desloca))
        movido = {**outro, "pontos": [[x + dx, y + dy] for x, y in outro["pontos"]], "z": outro["z"] + dz}
        if T.se_encontram(d, movido):
            saida.append(movido)
    if saida and not T.pecas_telhado(d, saida):      # coberto por inteiro: fica como é, para não sumir
        return []
    return saida


def _reunir(cena, fora, novos, mexidos):
    """(comandos, grupos novos) para um passo que tira ``fora``, põe ``novos`` e refaz os telhados afetados.

    ``novos``: [(dados, camada, matriz)]; ``mexidos``: retângulos (antes e depois) que mudaram.
    """
    ficam = [t for t in _telhados(cena) if not any(t[0] is g for g in fora)]
    refazer = [t for t in ficam if _une(t[1])
               and any(_sobrepoem(_retangulo_no_mundo(t[1], t[2]), r) for r in mexidos)]
    depois = ficam + [(None, d, m) for d, _c, m in novos]
    montados = [_solido(d, c, m, vizinhos_do_telhado(d, m, depois)) for d, c, m in novos]
    vizinhos = []
    for g, d, m in refazer:
        novo = _solido(d, g.layer, m, vizinhos_do_telhado(d, m, depois))
        novo.hidden = g.hidden
        vizinhos.append(novo)
    saem, entram = [], []
    for g, d in todos(cena):                     # o telhado que muda recorta (ou devolve) as paredes
        if d["tipo"] != "parede" or any(g is f for f in fora):
            continue
        nova = recorte.recortar(_solido(d, g.layer, g.xform), [(t[1], t[2]) for t in depois])
        if _forma(nova) != _forma(g):
            nova.hidden = g.hidden
            saem.append(g)
            entram.append(nova)
    comandos = [DeleteGroupCommand(g) for g in [*fora, *(t[0] for t in refazer), *saem]]
    return comandos + [InsertGroupCommand(g) for g in [*montados, *vizinhos, *entram]], montados


def _forma(grupo):
    return sorted(tuple(round(c, 4) for c in v.position.toTuple()) for v in grupo.mesh.vertices)


def _sob_telhados(cena, grupo):
    """A parede recortada pelos telhados do projeto; os outros elementos passam como estão."""
    if dados(grupo)["tipo"] != "parede":
        return grupo
    return recorte.recortar(grupo, [(d, m) for _g, d, m in _telhados(cena)])


def _matriz(grupo):
    return grupo.xform if grupo.xform is not None else QMatrix4x4()


def atualizar_telhados(cena, historia):
    """Refaz as junções de todos os telhados (depois de mover um com as ferramentas comuns)."""
    lista = [t for t in _telhados(cena) if _montado(t[1])]
    comandos, _ = _reunir(cena, [], [], [r for r in (_retangulo_no_mundo(d, m) for _g, d, m in lista) if r])
    if comandos:
        _executar(historia, CompoundCommand(comandos))
    return len(lista)


def telhados_do_levantamento(cena, grupos=()):
    """[(grupo, dados, matriz)]: os de ``grupos`` com tudo o que se une a eles, ou todos."""
    lista = _telhados(cena)
    escolhidos = [t for t in lista if any(t[0] is g for g in grupos)] or lista
    for _g, d, m in escolhidos:                       # a lista cresce enquanto é percorrida
        ids = {v["id"] for v in vizinhos_do_telhado(d, m, lista)}
        escolhidos += [t for t in lista if t[1]["id"] in ids and not any(t[0] is e[0] for e in escolhidos)]
    return [t for t in escolhidos if _montado(t[1])]


def materiais(cena, grupos=(), perda=10.0):
    """Levantamento dos telhados montados (ver ``telhados_do_levantamento``)."""
    lista = _telhados(cena)
    escolhidos = telhados_do_levantamento(cena, grupos)
    if not escolhidos:
        raise ValueError("não há telhado com montagem completa")
    return T.levantamento([(d, vizinhos_do_telhado(d, m, lista)) for _g, d, m in escolhidos], perda)


def atual(cena, grupo):
    """O próprio grupo, ou o que o substituiu quando a junção de telhados o refez."""
    if any(g is grupo for g in cena.groups):
        return grupo
    d = dados(grupo)
    return por_id(cena, d["id"]) if d else None


# ---- Rodapés e rodatetos -------------------------------------------------------
def _vaos_no_mundo(cena, extras=(), fora=()):
    """Os vãos como ``molduras.cortes_do_tracado`` espera. ``extras``/``fora``: o que muda neste passo."""
    novos = [g for g in extras if dados(g)]
    paredes = {d["id"]: (g, d) for g, d in [*todos(cena), *((g, dados(g)) for g in novos)]
               if d["tipo"] == "parede" and not any(g is f for f in fora)}
    saida = []
    for g, d in [*todos(cena), *((g, dados(g)) for g in novos)]:
        if d["tipo"] not in VAOS or d.get("parede") not in paredes or any(g is f for f in fora):
            continue
        parede, pd = paredes[d["parede"]]
        a, ux, uy, _comp = _local_na_parede(pd, d["segmento"])
        m = _matriz(parede)
        p = m.map(QVector3D(a[0] + ux * d["posicao"], a[1] + uy * d["posicao"], pd["z"]))
        q = m.map(QVector3D(a[0] + ux * (d["posicao"] + 1), a[1] + uy * (d["posicao"] + 1), pd["z"]))
        direcao = G._direcao((p.x(), p.y()), (q.x(), q.y()))[:2]
        base = p.z() + pd.get("elevacao", 0.0) + d["peitoril"]
        saida.append(((p.x(), p.y()), direcao, d["largura"] / 2 + d.get("guarnicao", 0.0), pd["espessura"],
                      base, base + d["altura"]))
    return saida


def paredes_do_pavimento(cena):
    """[(a, b, espessura)] dos eixos das paredes visíveis do pavimento ativo."""
    cota = pavimento(cena)["cota"]
    saida = []
    for g, d in todos(cena):
        if d["tipo"] != "parede" or g.hidden or d.get("reforma") == "demolir" or abs(d["z"] - cota) > 0.5:
            continue
        m = _matriz(g)
        pts = [m.map(QVector3D(x, y, d["z"])) for x, y in eixo(d)]
        if d.get("fechada"):
            pts.append(pts[0])
        saida += [((a.x(), a.y()), (b.x(), b.y()), d["espessura"]) for a, b in zip(pts, pts[1:])]
    return saida


def _com_cortes(d, vaos):
    d["cortes"] = M.cortes_do_tracado(d, vaos)
    return d


def _molduras_refeitas(cena, extras=(), fora=()):
    """Comandos que refazem os rodapés cujos vãos mudam neste passo."""
    vaos = None
    comandos = []
    for g, d in todos(cena):
        if d["tipo"] != "moldura" or _deslocamento(_matriz(g)) is None:
            continue
        vaos = _vaos_no_mundo(cena, extras, fora) if vaos is None else vaos
        dx, dy, dz = _deslocamento(_matriz(g))
        locais = [((c[0] - dx, c[1] - dy), u, meia, e, a - dz, b - dz) for c, u, meia, e, a, b in vaos]
        novo = _com_cortes(dict(d), locais)
        if novo["cortes"] == d.get("cortes", []):
            continue
        try:
            grupo = _solido(novo, g.layer, g.xform)
        except ValueError:
            continue                       # os vãos cobririam tudo: fica como estava
        grupo.hidden = g.hidden
        comandos += [DeleteGroupCommand(g), InsertGroupCommand(grupo)]
    return comandos


def criar_molduras(cena, historia, contornos, **extra):
    """Um rodapé ou rodateto por contorno, num passo só de desfazer; pula o que já existe igual."""
    vaos = _vaos_no_mundo(cena)
    feitos = []
    existentes = [d for _g, d in todos(cena) if d["tipo"] == "moldura"]
    for pontos in contornos:
        d = _novo_dado(cena, "moldura", {**extra, "pontos": [list(p) for p in pontos]})
        _preparar_moldura(d, [k for k in extra if k != "modelo"] if "perfil_pontos" in extra else
                          ("modelo", *(k for k in ("altura_perfil", "saliencia") if k in extra)))
        if any(e["pontos"] == d["pontos"] and e["onde"] == d["onde"] and e["z"] == d["z"] for e in existentes):
            continue
        feitos.append(_solido(_com_cortes(d, vaos), pavimento(cena)["nome"]))
    if feitos:
        for g in feitos:
            _camada(cena, g.layer)
        _executar(historia, CompoundCommand([InsertGroupCommand(g) for g in feitos]))
    return feitos


def criar_ambiente_em(cena, historia, ponto, **extra):
    """Cria o ambiente (zona) fechado pelas paredes em volta do ponto; o número segue a ordem de criação."""
    contorno = M.ambiente_em(paredes_do_pavimento(cena), ponto)
    if not contorno:
        raise ValueError("não achei ambiente fechado por paredes neste ponto")
    if not extra.get("numero"):
        extra["numero"] = f"{sum(1 for _g, d in todos(cena) if d['tipo'] == 'ambiente') + 1:02d}"
    return criar(cena, historia, "ambiente", **{**extra, "pontos": [list(p) for p in contorno]})


def molduras_nos_ambientes(cena, historia, ponto=None, **extra):
    """Coloca no ambiente sob ``ponto``, ou em todos os do pavimento."""
    paredes = paredes_do_pavimento(cena)
    if ponto is None:
        contornos = M.ambientes(paredes)
    else:
        achado = M.ambiente_em(paredes, ponto)
        contornos = [achado] if achado else []
    if not contornos:
        raise ValueError("não achei ambiente fechado por paredes" + (" neste ponto" if ponto else " neste pavimento"))
    return criar_molduras(cena, historia, contornos, **{**extra, "fechada": True, "face": "esquerda"})


# ---- Guarda-corpo na laje e metro linear ---------------------------------------
def _lajes_em(cena, ponto):
    """[(cota do topo, ordem, contorno anti-horário no mundo, grupo)] das lajes visíveis sob o ponto (x, y)."""
    achadas = []
    for g, d in todos(cena):
        if d["tipo"] != "laje" or g.hidden:
            continue
        m = _matriz(g)
        contorno = [[q.x(), q.y()] for q in (m.map(QVector3D(x, y, 0.0)) for x, y, *_ in d["pontos"])]
        if M.contem(contorno, ponto):
            topo = max(m.map(v.position).z() for v in g.mesh.vertices)
            achadas.append((topo, len(achadas), contorno if M._area(contorno) > 0 else contorno[::-1], g))
    return achadas


def laje_em(cena, ponto):
    """(contorno anti-horário no mundo, cota do topo) da laje mais alta sob o ponto (x, y), ou None."""
    achadas = _lajes_em(cena, ponto)
    if not achadas:
        return None
    topo, _i, contorno, _g = max(achadas, key=lambda a: a[:2])
    return contorno, topo


# ---- Furos e perímetro da laje ---------------------------------------------------
def furar_laje(cena, historia, contorno, laje=None):
    """Furo passante (todas as camadas) com ``contorno`` no mundo, na laje dada ou na mais alta sob ele."""
    if len(contorno) < 3:
        raise ValueError("o furo precisa de 3 pontos ou mais")
    centro = (sum(p[0] for p in contorno) / len(contorno), sum(p[1] for p in contorno) / len(contorno))
    if laje is None:
        achadas = _lajes_em(cena, centro)
        if not achadas:
            raise ValueError("desenhe o furo sobre uma laje")
        laje = max(achadas, key=lambda a: a[:2])[3]
    inversa, _ok = _matriz(laje).inverted()
    local = [[round(q.x(), 6), round(q.y(), 6)] for q in (inversa.map(QVector3D(p[0], p[1], 0.0)) for p in contorno)]
    return editar(cena, historia, laje, furos=[*(dados(laje).get("furos") or []), local])


def furar_lajes(cena, historia, contorno):
    """O shaft: o mesmo furo em todas as lajes que contêm o contorno, de baixo até em cima, num passo só."""
    feitas = []
    with um_passo(historia):
        for *_c, limite, laje in _lajes_em(cena, [sum(p[i] for p in contorno) / len(contorno) for i in (0, 1)]):
            if all(M.contem(limite, p) for p in contorno):
                feitas.append(furar_laje(cena, historia, contorno, laje))
    if not feitas:
        raise ValueError("nenhuma laje contém o contorno do shaft inteiro")
    return feitas


def remover_furo(cena, historia, laje, indice):
    furos = list(dados(laje).get("furos") or [])
    if not 0 <= indice < len(furos):
        raise ValueError("este furo não existe")
    del furos[indice]
    return editar(cena, historia, laje, furos=furos)


def editar_furo(cena, historia, laje, indice, dx=0.0, dy=0.0, largura=None, profundidade=None):
    """Desloca o furo e, se pedido, muda a largura (X) e a profundidade (Y) dele a partir do centro."""
    furos = [list(map(list, h)) for h in dados(laje).get("furos") or []]
    if not 0 <= indice < len(furos):
        raise ValueError("este furo não existe")
    h = furos[indice]
    xs, ys = [p[0] for p in h], [p[1] for p in h]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    sx = largura / (max(xs) - min(xs)) if largura else 1.0
    sy = profundidade / (max(ys) - min(ys)) if profundidade else 1.0
    furos[indice] = [[round(cx + dx + (p[0] - cx) * sx, 6), round(cy + dy + (p[1] - cy) * sy, 6)] for p in h]
    return editar(cena, historia, laje, furos=furos)


#: lado que fica parado ao ajustar o perímetro
ANCORAS = ("centro", "lado esquerdo (−X)", "lado direito (+X)", "lado de baixo (−Y)", "lado de cima (+Y)")


def perimetro_ajustado(d, dx, dy, ancora="centro"):
    """(pontos, furos) da laje alongada ``dx`` em X e ``dy`` em Y; o contorno escala a partir da âncora
    e cada furo é levado junto (o centro dele acompanha a escala, a medida do furo não muda)."""
    pts = [list(p[:2]) for p in d["pontos"]]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    largura, fundo = max(xs) - min(xs), max(ys) - min(ys)
    if largura + dx <= 1e-3 or fundo + dy <= 1e-3:
        raise ValueError("a laje ficaria sem largura ou sem profundidade")
    ax = {ANCORAS[1]: min(xs), ANCORAS[2]: max(xs)}.get(ancora, (min(xs) + max(xs)) / 2)
    ay = {ANCORAS[3]: min(ys), ANCORAS[4]: max(ys)}.get(ancora, (min(ys) + max(ys)) / 2)
    sx, sy = (largura + dx) / largura, (fundo + dy) / fundo

    def escala(p):
        return [round(ax + (p[0] - ax) * sx, 6), round(ay + (p[1] - ay) * sy, 6)]

    furos = []
    for h in d.get("furos") or []:
        cx, cy = sum(p[0] for p in h) / len(h), sum(p[1] for p in h) / len(h)
        nx, ny = escala((cx, cy))
        furos.append([[round(p[0] + nx - cx, 6), round(p[1] + ny - cy, 6)] for p in h])
    return [escala(p) for p in pts], furos


def ajustar_perimetro(cena, historia, laje, dx, dy, ancora="centro"):
    pontos, furos = perimetro_ajustado(dados(laje), dx, dy, ancora)
    return editar(cena, historia, laje, pontos=pontos, **({"furos": furos} if furos else {}))


def guarda_na_laje(cena, historia, ponto, **extra):
    """Guarda-corpo em toda a borda da laje clicada."""
    achada = laje_em(cena, ponto)
    if achada is None:
        raise ValueError("não há laje neste ponto")
    contorno, topo = achada
    recuo = extra.get("montante", TIPOS["guarda"][3]["montante"]) / 2 + 0.02
    pontos = M._por_dentro(contorno, [recuo] * len(contorno))
    return criar(cena, historia, "guarda", **{**extra, "pontos": pontos, "fechada": True, "z": topo})


def lineares(cena, grupos=()):
    """[(item, (largura, altura) da seção, metros, quantidade de elementos)] de rodapés, rodatetos,
    guarda-corpos e corrimãos: os selecionados, ou todos."""
    lista = todos(cena)
    escolhidos = [(g, d) for g, d in lista if any(g is s for s in grupos)] or lista
    soma = {}

    def juntar(nome, largura, altura, metros):
        chave = (nome, round(largura, 4), round(altura, 4))
        total, n = soma.get(chave, (0.0, 0))
        soma[chave] = (total + metros, n + 1)

    for _g, d in escolhidos:
        if d["tipo"] == "moldura":
            juntar(f"{d.get('onde', 'rodapé').capitalize()} {d['modelo']}", d["saliencia"], d["altura_perfil"],
                   M.comprimento(d))
            continue
        if d["tipo"] == "guarda":
            trechos, modelo, nome = [(_caminho_da_guarda(d), bool(d.get("fechada")))], d, d["modelo_guarda"]
        elif d["tipo"] in ("escada", "rampa"):
            caminhos, modelo = (ES if d["tipo"] == "escada" else N.RP).guardas_no_mundo(d)
            trechos, nome = [(pts, False) for pts, _p, _l in caminhos], d.get("modelo_guarda")
        else:
            continue
        if not trechos:
            continue
        largura, altura = (v / 1000 for v in M.medidas(modelo["perfil_corrimao"]))
        uso = modelo["uso"].capitalize()
        juntar(f"{uso} {nome}" + (f" ({d['tipo']})" if d["tipo"] != "guarda" else ""), largura, altura,
               sum(GD.comprimento(pts, fechado) for pts, fechado in trechos))
    return [(nome, (largura, altura), metros, n) for (nome, largura, altura), (metros, n) in sorted(soma.items())]


def escadas_por_material(cena, grupos=()):
    """[(material, escadas, degraus, volume m³, área de pisos m²)]: das selecionadas, ou de todas."""
    lista = todos(cena)
    escolhidos = [(g, d) for g, d in lista if any(g is s for s in grupos)] or lista
    soma = {}
    for _g, d in escolhidos:
        if d["tipo"] == "escada":
            material = d.get("material", "concreto armado")
            degraus, volume, area = ES.quantitativo({**d, "material": material})
            antes = soma.get(material, (0, 0, 0.0, 0.0))
            soma[material] = (antes[0] + 1, antes[1] + degraus, antes[2] + volume, antes[3] + area)
    return [(material, *soma[material]) for material in ES.MATERIAIS if material in soma]


# ---- Construção --------------------------------------------------------------
def _grupo(d, pecas, camada, matriz):
    rotulo, classe, cor, _ = TIPOS[d["tipo"]]
    cores = CORES_VAO
    if d["tipo"] == "objeto":
        _r, _cat, classe, principal, tamanhos = O.PECAS.get(d["peca"], O.PECAS["volume"])
        rotulo, cor = d["peca"].capitalize(), _rgba(O.CORES[principal], (*cor, 1.0))[:3]
        cores = {k: _rgba(v, None) for k, v in O.CORES.items()}
        cores["vidro"] = (*cores["vidro"][:3], 0.35)
    if d["tipo"] == "luminaria":
        rotulo, cores = f"Luminária {d['modelo_luminaria']}", {k: _rgba(v, None) for k, v in N.LU.CORES_LUZ.items()}
    if d["tipo"] == "revolucao":
        classe = N.RV.CLASSES.get(d["classe_rev"], classe)
    if d["tipo"] == "escada":
        cor = ES.CORES.get(d.get("material"), cor)
    escolhida = _rgba(d.get("cor"), None)
    if escolhida:                       # a cor escolhida pinta o corpo: folha na porta, batente na janela
        cor = escolhida[:3]
        if d["tipo"] in VAOS:
            cores = {**cores, ("folha" if d["tipo"] == "porta" else "batente"): escolhida}
    malha = Mesh()
    triangulos = set()
    pecas = list(pecas)
    for i, (faces, nome_cor) in enumerate(pecas):
        for k, pts in enumerate(faces):
            f = malha.add_face([QVector3D(*p) for p in pts], [[QVector3D(*p) for p in h] for h in getattr(pts, "furos", ())])
            parte = getattr(faces, "parte", None)
            if d["tipo"] == "laje":                         # ``extrusao``: a primeira face é a de baixo, a segunda a de cima
                parte = "topo" if k == 1 and i == 0 else "base" if k == 0 and i == len(pecas) - 1 else None
            receita = AC.da_face(d, nome_cor, parte)
            if receita:
                AC.pintar(f, receita)
            else:                       # uma camada de composição traz a própria cor
                f.attrs["color"] = nome_cor if isinstance(nome_cor, tuple) else cores.get(nome_cor) or (*cor, 1.0)
            if len(pts) == 3:
                triangulos.add(id(f))
    if d["tipo"] in ("escada", "subregiao", "membrana"):    # o fundo torcido do leque se lê como uma superfície só
        for aresta in malha.edges:
            if sum(id(f) in triangulos for f in aresta.faces) > 1:
                aresta.soft = True
    if d["tipo"] == "revolucao" and d["suave"]:
        N.RV.suavizar(malha, d)
    if d["tipo"] == "parede":                               # a meia-esquadria do canto não é aresta: nada a mostrar
        for aresta in malha.edges:
            f, *outras = aresta.faces
            aresta.hidden = len(outras) == 1 and f.attrs["color"] == outras[0].attrs["color"] \
                and f.attrs.get("mat") == outras[0].attrs.get("mat") \
                and QVector3D.dotProduct(f.normal(), outras[0].normal()) > 0.9999
        if FP.forma(d) == FP.CURVA:
            G.alisar_curva(malha)
    if d["tipo"] == "malha":
        if d.get("curvas") or d.get("platos"):              # com curvas ou platôs o relevo se lê sem os triângulos
            for aresta in malha.edges:
                if sum(id(f) in triangulos for f in aresta.faces) > 1:
                    aresta.soft = True
        if d.get("curvas"):
            for z, p, q in N.TE.curvas(N.relevo_de(d), d["curvas"]):
                malha.add_edge(QVector3D(*p, z + 0.01), QVector3D(*q, z + 0.01))
    if d["tipo"] == "anotacao":                             # letra e traço não têm contorno
        rotulo = N.AD.ESPECIES[d["especie"]][0]
        for aresta in malha.edges:
            aresta.soft = True
    g = Group(malha, name=d.get("nome") or rotulo)
    g.ext = {CHAVE: d}
    g.ifc = {"class": classe, "name": g.name}
    g.layer = camada
    g.xform = QMatrix4x4(matriz)
    return g


def _caminho_da_guarda(d):
    base = d["z"] + d.get("elevacao", 0.0)
    return [(p[0], p[1], base + c) for p, c in zip(d["pontos"], G.cotas(d))]


def _solido(d, camada, matriz=None, vizinhos=()):
    tipo = d["tipo"]
    if d.get("estrutura") == "composta" and tipo in ("parede", "laje"):
        d["espessura"] = round(sum(c[1] for c in G.camadas(tipo, d)), 4)      # a soma das camadas manda
    if tipo == "parede" and FP.forma(d) == FP.POLIGONAL and len(d["pontos"]) >= 3:
        lados = zip(d["pontos"], d["pontos"][1:] + d["pontos"][:1])     # espessura média, para as listas e o orçamento
        d["espessura"] = round(G.area_laje(d) / max(math.dist(a[:2], b[:2]) for a, b in lados), 4)
    if tipo == "objeto":
        pecas = O.montar(d)
    elif tipo == "moldura":
        pecas = M.pecas(d)
    elif tipo == "escada":
        pecas = ES.pecas(d)
    elif tipo == "guarda":
        pecas = GD.pecas(_caminho_da_guarda(d), bool(d.get("fechada")), d,
                         lado=-1 if d.get("face") == "direita" else 1)
    elif tipo == "telhado":
        pecas = T.pecas_telhado(d, vizinhos) if _montado(d) else [(T.volume(d), None)]
    elif tipo == "anotacao":
        from . import anotacao
        pecas = anotacao.pecas(d)
    elif tipo in N.PECAS:
        pecas = N.PECAS[tipo](d)
    elif tipo in ("parede", "laje", "viga"):
        pecas = getattr(G, "pecas_" + tipo)(d)
    else:
        pecas = [(getattr(G, tipo)(d), None)]
    return _grupo(d, pecas, d.get("camada") or camada, matriz or QMatrix4x4())


def _local_na_parede(parede_d, segmento):
    pts = eixo(parede_d)
    a, b = pts[segmento], pts[(segmento + 1) % len(pts)]
    ux, uy, comp = G._direcao(a, b)
    return a, ux, uy, comp


def _cotas_do_trecho(parede_d, segmento):
    c = G.cotas(parede_d)
    return c[segmento], c[(segmento + 1) % len(c)]


def _margens(parede_d, segmento):
    """Folga em cada ponta do trecho: no canto, a parede vizinha ocupa meia espessura."""
    n = len(parede_d["pontos"])
    if FP.forma(parede_d) == FP.CURVA:                      # as facetas já deixam o espaço (``FP.abrir_espaco``)
        return 0.0, 0.0
    meia = parede_d["espessura"] / 2 + 0.02
    fechada = parede_d.get("fechada")
    return (meia if fechada or segmento > 0 else 0.02,
            meia if fechada or segmento < n - 2 else 0.02)


def _vao(parede, d):
    """O grupo da porta ou janela ``d`` sobre ``parede`` (já com os parâmetros novos)."""
    pd = dados(parede)
    if pd.get("estrutura") == "perfil complexo":
        raise ValueError("porta e janela não entram em parede de perfil complexo")
    if FP.forma(pd) == FP.POLIGONAL or pd.get("espessura_fim"):
        raise ValueError("porta e janela não entram em parede trapezoidal ou poligonal")
    segmentos = len(pd["pontos"]) - (0 if pd.get("fechada") else 1)
    if not 0 <= d["segmento"] < segmentos:
        raise ValueError("o trecho da parede não existe mais")
    a, ux, uy, comp = _local_na_parede(pd, d["segmento"])
    m0, m1 = _margens(pd, d["segmento"])
    w, h, t = d["largura"], d["altura"], pd["espessura"]
    if d["tipo"] == "porta" and d.get("peitoril", 0) < 0:
        raise ValueError("porta: o peitoril não pode ser negativo")
    if w > comp - m0 - m1 + 1e-9:
        raise ValueError(f"{d['tipo']} de {w:.2f} m não cabe no trecho de {comp:.2f} m")
    d["posicao"] = min(max(d["posicao"], m0 + w / 2), comp - m1 - w / 2)
    za, zb = _cotas_do_trecho(pd, d["segmento"])
    # parede inclinada: o vão é a prumo, apoiado no lado mais alto da base
    desce = abs(zb - za) / comp * w
    apoio = za + (zb - za) * d["posicao"] / comp + desce / 2 + (0.005 if desce else 0.0)
    if d["peitoril"] < 0 or d["peitoril"] + h > pd["altura"] - desce - 0.01:
        raise ValueError(f"{d['tipo']}: peitoril + altura passam da altura da parede")
    d["espessura_parede"] = t
    s = d["lado"]
    nx, ny = -uy * s, ux * s                 # normal para fora da face escolhida
    xx, xy = -ny, nx                         # x local = cima × normal
    ox = a[0] + ux * d["posicao"] + nx * t / 2 - xx * w / 2
    oy = a[1] + uy * d["posicao"] + ny * t / 2 - xy * w / 2
    m = QMatrix4x4()
    m.setColumn(0, QVector4D(xx, xy, 0, 0))
    m.setColumn(1, QVector4D(0, 0, 1, 0))
    m.setColumn(2, QVector4D(nx, ny, 0, 0))
    m.setColumn(3, QVector4D(ox, oy, pd["z"] + pd.get("elevacao", 0.0) + apoio + d["peitoril"], 1))
    g = _grupo(d, getattr(G, d["tipo"])(d), d.get("camada") or parede.layer, parede.xform * m)
    openings.set_ext_entry(g, {"on": not pd.get("saliencias")})      # com saliências, quem abre o vão é ``juntas``
    return g


def _sem_sobreposicao(vaos):
    for i, a in enumerate(vaos):
        for b in vaos[i + 1:]:
            x, y = dados(a), dados(b)
            if (x["segmento"] == y["segmento"]
                    and abs(x["posicao"] - y["posicao"]) < (x["largura"] + y["largura"]) / 2 + 0.01
                    and x["peitoril"] < y["peitoril"] + y["altura"]
                    and y["peitoril"] < x["peitoril"] + x["altura"]):
                raise ValueError("os vãos se sobrepõem")


def _novo_dado(cena, tipo, extra):
    piso = pavimento(cena)
    d = {"tipo": tipo, "id": uuid.uuid4().hex[:12], **COMUNS, **TIPOS[tipo][3], "z": piso["cota"], **extra}
    for chave in ("altura", "topo", "base", "teto"):
        if chave in d and d[chave] is None:
            d[chave] = piso["altura"]
    if tipo == "guarda":
        _preparar_guarda(d, extra)
    elif tipo == "escada":
        _preparar_escada(d, extra)
    elif tipo == "malha":
        N.preparar_malha(d)
    elif tipo == "subregiao":
        N.fixar_relevo(d, [x for _g, x in todos(cena) if x["tipo"] == "malha"])
    elif tipo == "divisa":
        N.preparar_divisa(d)
    elif tipo == "trelica":
        N.TR.preparar(d)
    elif tipo == "ambiente":
        N.preparar_ambiente(d)
    elif tipo in PREPARAR:
        PREPARAR[tipo](cena, d, tuple(extra))
    AC.aceitar(cena, d)
    if tipo == "moldura":
        _preparar_moldura(d, tuple(extra))
    cota = d.pop("cota_zero", None)                         # a base pedida em relação ao nível 0 do projeto
    if cota is not None and tipo not in VAOS and cotas.parametro(tipo) in d:
        d.update(cotas.mudanca(_solido(d, ""), "base", cota))
    return d


def _camada(cena, nome):
    if not any(c.name == nome for c in cena.layers):
        cena.layers.append(Layer(nome))
    return nome


def criar(cena, historia, tipo, **extra):
    """Cria um elemento solto (tudo menos porta e janela)."""
    if tipo == "moldura":
        extra.setdefault("fechada", False)
        pontos = extra.pop("pontos")
        feitos = criar_molduras(cena, historia, [pontos], **extra)
        if not feitos:
            raise ValueError("já existe um igual neste traçado")
        return feitos[0]
    d = _novo_dado(cena, tipo, extra)
    if tipo == "telhado":
        mexido = [_retangulo_no_mundo(d, QMatrix4x4())] if _une(d) else []
        comandos, (grupo,) = _reunir(cena, [], [(d, pavimento(cena)["nome"], QMatrix4x4())], mexido)
        _camada(cena, grupo.layer)
        _executar(historia, CompoundCommand(comandos))
        return grupo
    grupo = _sob_telhados(cena, _solido(d, pavimento(cena)["nome"]))
    _camada(cena, grupo.layer)
    _executar(historia, InsertGroupCommand(grupo))
    return grupo


def trechos(d):
    """Os dados de ``d`` (parede de vários pontos) partidos em um por trecho: z e desnível de cada um."""
    if FP.forma(d) != FP.RETA:                              # a curva e a poligonal são uma parede só
        return [d]
    pts, c = d["pontos"], G.cotas(d)
    n = len(pts)
    saida = []
    for i in range(n if d.get("fechada") else n - 1):
        j = (i + 1) % n
        t = {**d, "pontos": [list(pts[i]), list(pts[j])], "fechada": False, "z": d["z"] + c[i]}
        t.pop("cotas", None)
        if d.get("chanfros"):
            t["chanfros"] = chanfro.soltos(d)
        if abs(c[j] - c[i]) > 1e-9:
            t["cotas"] = [0.0, c[j] - c[i]]
        saida.append(t)
    return saida


def separar_em_trechos(cena, historia, grupo):
    """Parte a parede de vários trechos em paredes de um trecho só, num passo; as portas e janelas vão junto.

    As partes ficam agrupadas (``conjunto``), como estavam; devolve os grupos novos.
    """
    d = dados(grupo)
    if not d or d["tipo"] != "parede":
        raise ValueError("selecione uma parede")
    partes = trechos(d)
    if len(partes) < 2:
        raise ValueError("a parede já tem um trecho só")
    conjunto = d.get("conjunto") or uuid.uuid4().hex[:12]
    novos = []
    for i, t in enumerate(partes):
        t.update(id=d["id"] if i == 0 else uuid.uuid4().hex[:12], conjunto=conjunto)
        novos.append(_sob_telhados(cena, _solido(t, grupo.layer, grupo.xform)))
    vaos, refeitos = vaos_de(cena, grupo), []
    for v in vaos:
        dv = {**dados(v), "segmento": 0}
        dv["parede"] = partes[dados(v)["segmento"]]["id"]
        refeitos.append(_vao(novos[dados(v)["segmento"]], dv))
    velhos = [*vaos, grupo]
    refeitas = _molduras_refeitas(cena, extras=[*novos, *refeitos], fora=velhos)
    _executar(historia, CompoundCommand([DeleteGroupCommand(g) for g in velhos]
                                        + [InsertGroupCommand(g) for g in [*novos, *refeitos]] + refeitas))
    return novos


def criar_varios(cena, historia, tipo, lista):
    """Vários elementos do mesmo tipo num passo só de desfazer."""
    grupos = [_sob_telhados(cena, _solido(_novo_dado(cena, tipo, dict(extra)), pavimento(cena)["nome"]))
              for extra in lista]
    for g in grupos:
        _camada(cena, g.layer)
    _executar(historia, CompoundCommand([InsertGroupCommand(g) for g in grupos]))
    return grupos


def localizar(parede, ponto):
    """(segmento, posição, lado, distância) do ponto do mundo em relação à parede."""
    pd = dados(parede)
    inv, _ = parede.xform.inverted()
    p = inv.map(ponto)
    melhor = None
    for i in range(len(pd["pontos"]) - (0 if pd.get("fechada") else 1)):
        a, ux, uy, comp = _local_na_parede(pd, i)
        rx, ry = p.x() - a[0], p.y() - a[1]
        s, fora = rx * ux + ry * uy, -rx * uy + ry * ux
        dist = math.hypot(s - min(max(s, 0.0), comp), fora)
        if melhor is None or dist < melhor[3]:
            melhor = (i, s, 1 if fora >= 0 else -1, dist)
    return melhor


def parede_em(cena, ponto, folga=0.15):
    """A parede sob o ponto, ou None."""
    achadas = []
    for g, d in todos(cena):
        if d["tipo"] != "parede" or g.hidden:
            continue
        dist = localizar(g, ponto)[3]
        inv, _ = g.xform.inverted()
        z = inv.map(ponto).z()
        segmento, posicao = localizar(g, ponto)[:2]
        za, zb = _cotas_do_trecho(d, segmento)
        comp = _local_na_parede(d, segmento)[3]
        base = d["z"] + d.get("elevacao", 0.0) + za + (zb - za) * min(max(posicao / comp, 0.0), 1.0)
        if dist <= d["espessura"] / 2 + folga and base - 0.05 <= z <= base + d["altura"] + 0.05:
            achadas.append((dist, len(achadas), g))
    return min(achadas)[2] if achadas else None


#: como o pilar encosta na parede (ou na borda da laje)
ALINHAMENTOS = ("face externa", "face interna", "eixo")


def pilar_alinhado(cena, ponto, modo, profundidade, z=0.0, tolerancia=0.5):
    """(centro no mundo, ângulo em graus) do pilar encostado na parede ou na borda de laje mais perto do ponto.

    Na parede a face externa é a esquerda do traçado (a da 1ª camada); na laje, a borda: «face externa»
    põe a face do pilar rente à borda, por dentro; «face interna» põe o pilar do lado de fora, encostado.
    """
    if modo not in ALINHAMENTOS:
        raise ValueError("alinhamento inválido")
    x, y = ponto[0], ponto[1]
    meia = profundidade / 2
    parede = parede_em(cena, QVector3D(x, y, z + 0.05), folga=tolerancia)
    if parede is not None:
        d = dados(parede)
        seg, s, _lado, _dist = localizar(parede, QVector3D(x, y, z))
        a, ux, uy, comp = _local_na_parede(d, seg)
        s = min(max(s, 0.0), comp)
        recuo = {"face externa": d["espessura"] / 2 - meia, "face interna": meia - d["espessura"] / 2}.get(modo, 0.0)
        m = _matriz(parede)
        centro = m.map(QVector3D(a[0] + ux * s - uy * recuo, a[1] + uy * s + ux * recuo, 0.0))
        direcao = m.map(QVector3D(ux, uy, 0.0)) - m.map(QVector3D(0.0, 0.0, 0.0))
        return [centro.x(), centro.y()], math.degrees(math.atan2(direcao.y(), direcao.x()))
    melhor = None
    for g, d in todos(cena):
        if d["tipo"] != "laje" or g.hidden:
            continue
        m = _matriz(g)
        c = [[q.x(), q.y()] for q in (m.map(QVector3D(p[0], p[1], 0.0)) for p in d["pontos"])]
        if M._area(c) < 0:
            c = c[::-1]
        for a, b in zip(c, c[1:] + c[:1]):
            ux, uy, comp = G._direcao(a, b)
            s = min(max((x - a[0]) * ux + (y - a[1]) * uy, 0.0), comp)
            dist = math.hypot(a[0] + ux * s - x, a[1] + uy * s - y)
            if dist <= tolerancia and (melhor is None or dist < melhor[0]):
                melhor = (dist, a, ux, uy, s)
    if melhor is None:
        raise ValueError("clique perto de uma parede ou da borda de uma laje")
    _dist, a, ux, uy, s = melhor
    fora = {"face externa": -meia, "face interna": meia}.get(modo, 0.0)      # anti-horário: fora é à direita
    return [a[0] + ux * s + uy * fora, a[1] + uy * s - ux * fora], math.degrees(math.atan2(uy, ux))


def luminaria_na_parede(cena, ponto, z, alcance=0.8):
    """(ponto na face, ângulo) da luminária de parede: as costas na face mais perto do clique; None sem parede."""
    parede = parede_em(cena, QVector3D(ponto[0], ponto[1], z), folga=alcance)
    if parede is None:
        return None
    d = dados(parede)
    seg, s, lado, _dist = localizar(parede, QVector3D(ponto[0], ponto[1], z))
    a, ux, uy, comp = _local_na_parede(d, seg)
    s, meia = min(max(s, 0.0), comp), d["espessura"] / 2 * lado
    m = _matriz(parede)
    face = m.map(QVector3D(a[0] + ux * s - uy * meia, a[1] + uy * s + ux * meia, 0.0))
    v = m.map(QVector3D(uy * lado, -ux * lado, 0.0)) - m.map(QVector3D(0.0, 0.0, 0.0))     # da face para a parede
    return [face.x(), face.y()], math.degrees(math.atan2(v.y(), v.x())) - 90.0


def _peitoril_da_cota(parede, extra):
    """``cota_zero`` do vão: a cota da base dele ao nível 0 vira o peitoril nesta parede."""
    cota, pd = extra.pop("cota_zero", None), dados(parede)
    if cota is not None:
        # shortcut: na parede de base inclinada conta da base do início; se fizer falta, somar o apoio de ``_vao``
        extra["peitoril"] = round(cota - _matriz(parede).map(QVector3D(0, 0, pd["z"] + pd.get("elevacao", 0.0))).z(), 4)


def inserir_vao(cena, historia, tipo, parede, ponto, **extra):
    _peitoril_da_cota(parede, extra)
    segmento, posicao, lado, _ = localizar(parede, ponto)
    d = _novo_dado(cena, tipo, {"altura": TIPOS[tipo][3]["altura"], **extra})
    d.update(parede=dados(parede)["id"], segmento=segmento, posicao=posicao, lado=lado)
    if FP.forma(dados(parede)) == FP.CURVA:
        return _na_curva(cena, historia, parede, d)
    grupo = _vao(parede, d)
    _sem_sobreposicao(vaos_de(cena, parede) + [grupo])
    refeitas = _molduras_refeitas(cena, extras=[grupo])
    _executar(historia, CompoundCommand([InsertGroupCommand(grupo), *refeitas]) if refeitas
              else InsertGroupCommand(grupo))
    return grupo


def _na_curva(cena, historia, parede, d, velho=None, mudancas=()):
    """Põe (ou troca ``velho`` por) o vão ``d`` na parede curva, refazendo as facetas para ele caber numa só."""
    vaos = [v for v in vaos_de(cena, parede) if v is not velho]
    lista = [*(dict(dados(v)) for v in vaos), d]
    pd = copy.deepcopy(dados(parede))
    FP.abrir_espaco(pd, G.eixo, lista)
    nova = _sob_telhados(cena, _solido(pd, parede.layer, parede.xform))
    feitos = [_vao(nova, x) for x in lista]
    _sem_sobreposicao(feitos)
    _manter(parede, nova)
    for v, f in zip(vaos, feitos):
        _manter(v, f)
    if velho is not None:
        _manter(velho, feitos[-1], mudancas)
        vaos.append(velho)
    _camada(cena, feitos[-1].layer)
    refeitas = _molduras_refeitas(cena, extras=[nova, *feitos], fora=[*vaos, parede])
    _executar(historia, CompoundCommand([DeleteGroupCommand(g) for g in [*vaos, parede]]
                                        + [InsertGroupCommand(g) for g in [nova, *feitos]] + refeitas))
    return feitos[-1]


def _pontos_do_eixo(grupo):
    return [grupo.xform.map(QVector3D(x, y, 0.0)) for x, y in eixo(dados(grupo))]


def inserir_janela_de_canto(cena, historia, parede, ponto, **extra):
    """Duas janelas de uma vez, uma em cada parede do canto mais próximo do ponto clicado."""
    _peitoril_da_cota(parede, extra)
    pd = dados(parede)
    seg, pos, lado, _ = localizar(parede, ponto)
    comp = _local_na_parede(pd, seg)[3]
    pts = _pontos_do_eixo(parede)
    extremo = 0 if pos < comp / 2 else 1
    canto = pts[seg] if extremo == 0 else pts[(seg + 1) % len(pts)]
    outra = None
    for g, d in todos(cena):
        if d["tipo"] != "parede" or g.hidden:
            continue
        q = _pontos_do_eixo(g)
        for j in range(len(q) if d.get("fechada") else len(q) - 1):
            if g is parede and j == seg:
                continue
            for ext, p in ((0, q[j]), (1, q[(j + 1) % len(q)])):
                if (p - canto).length() < 0.06 and outra is None:
                    outra = (g, d, j, ext)
    if outra is None:
        raise ValueError("não há outra parede neste canto: clique perto do encontro de duas paredes")
    grupo_b, db, seg_b, extremo_b = outra
    base = {k: v for k, v in extra.items() if k not in ("largura", "largura_b")}
    base["canto"] = uuid.uuid4().hex[:12]

    def janela(par, dp, segmento, ext, largura, folga, lado_):
        c = _local_na_parede(dp, segmento)[3]
        centro = folga + largura / 2
        d = _novo_dado(cena, "janela", {**base, "largura": largura})
        d.update(parede=dp["id"], segmento=segmento, posicao=centro if ext == 0 else c - centro, lado=lado_)
        return _vao(par, d)

    a = janela(parede, pd, seg, extremo, extra.get("largura", 1.20), db["espessura"] / 2, lado)
    b = janela(grupo_b, db, seg_b, extremo_b, extra.get("largura_b", 1.20), pd["espessura"] / 2,
               localizar(grupo_b, ponto)[2])
    for par in (parede, grupo_b):
        meus = [v for v in (a, b) if dados(v)["parede"] == dados(par)["id"]]
        _sem_sobreposicao(vaos_de(cena, par) + meus)
    refeitas = _molduras_refeitas(cena, extras=[a, b])
    _executar(historia, CompoundCommand([InsertGroupCommand(a), InsertGroupCommand(b), *refeitas]))
    return a, b


#: mudanças que trocam a cor ou a natureza do elemento: o que estava pintado por cima não volta
_REPINTAM = {"cor", "estrutura", "composicao", "perfil", "peca", "modelo_luminaria", "classe_rev"}


def _igual(a, b):
    """A cor relida do arquivo pode vir em lista."""
    return a == b or isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and list(a) == list(b)


def _manter(velho, novo, mudancas=()):
    """O elemento refeito continua oculto, travado, com o nome, o material, as propriedades IFC e a pintura que tinha."""
    d, trocou = dados(novo), _REPINTAM & set(mudancas)
    vestiu = any(k.startswith("mat_") for k in mudancas)
    # o que o filtro de reforma escondeu, ele mesmo decide de novo
    novo.hidden = velho.hidden and not velho.ext.get("archbim_oculto")
    for campo in ("locked", "casts_shadows", "receives_shadows"):
        setattr(novo, campo, getattr(velho, campo))
    if not (trocou or vestiu):
        novo.material = velho.material
    if not (d.get("nome") or "nome" in mudancas or trocou):
        novo.name = velho.name
    if isinstance(velho.ifc, dict):
        novo.ifc = {**novo.ifc, **({k: v for k, v in velho.ifc.items() if not (trocou and k == "class")}), "name": novo.name}
    if d["tipo"] in ("parede", "laje", "pilar", "viga") and not trocou:
        novas = [(f, dict(f.attrs)) for f in novo.mesh.faces]
        fabrica = [a for _f, a in novas]
        if vestiu:                                          # o material de antes não é pintura feita à mão
            fabrica += [*AC.receitas(dados(velho)), {"color": _rgba(d.get("cor"), (*TIPOS[d["tipo"]][2], 1.0))}]

        def a_mao(attrs):
            return not any(all(_igual(attrs.get(k), a.get(k)) for k in PAINT_KEYS) for a in fabrica)
        if any(a_mao(f.attrs) for f in velho.mesh.faces if not f.attrs.get("junta")):
            juntas._manter_pintura(velho.mesh, novo.mesh, longe=True)
            for f, a in novas if vestiu else ():
                if not a_mao(f.attrs):
                    f.attrs.clear()
                    f.attrs.update(a)


def editar(cena, historia, grupo, **mudancas):
    """Reconstrói o elemento com os parâmetros novos; nada muda se algum for inválido.

    Além dos parâmetros do tipo aceita ``comprimento`` (parede reta e viga),
    ``x``/``y`` (pilar e objeto) e ``inverter_face`` (porta e janela).
    """
    antigo = dados(grupo)
    # elemento gravado por versão anterior não tem os parâmetros novos: vale o padrão
    d = {**{k: v for k, v in TIPOS[antigo["tipo"]][3].items() if v is not None}, **antigo, **mudancas}
    AC.aceitar(cena, d)
    desnivel = d.pop("desnivel", None)
    if desnivel is not None:
        if len(d["pontos"]) != 2:
            raise ValueError("o desnível só se ajusta em trecho único")
        d["cotas"] = [0.0, float(desnivel)]
    comprimento = d.pop("comprimento", None)
    if comprimento is not None:
        if len(d["pontos"]) != 2 or not comprimento > 0:
            raise ValueError("o comprimento só se ajusta em trecho único e precisa ser maior que zero")
        a, b = d["pontos"]
        ux, uy, _ = G._direcao(a, b)
        d["pontos"] = [list(a), [a[0] + ux * comprimento, a[1] + uy * comprimento]]
    raio, arco = d.pop("raio_arco", None), d.pop("arco_graus", None)
    vaos_da_curva = None
    if d["tipo"] == "parede" and FP.forma(d) == FP.CURVA:
        vaos_da_curva = [dict(dados(v)) for v in vaos_de(cena, grupo)]
        if raio is not None or arco is not None:
            FP.mudar_arco(d, raio, arco)
        if vaos_da_curva:                                   # os vãos ficam onde estavam no arco
            FP.abrir_espaco(d, G.eixo, vaos_da_curva, antigo)
    if "x" in d or "y" in d:
        x, y = d["ponto"]
        d["ponto"] = [d.pop("x", x), d.pop("y", y)]
    if d.pop("inverter_face", False):
        d["lado"] = -d["lado"]
    if d["tipo"] in VAOS:
        parede = por_id(cena, d["parede"])
        if parede is None:
            raise ValueError("a parede deste vão não existe mais")
        if FP.forma(dados(parede)) == FP.CURVA:
            return _na_curva(cena, historia, parede, d, grupo, mudancas)
        novo = _vao(parede, d)
        _sem_sobreposicao([v for v in vaos_de(cena, parede) if v is not grupo] + [novo])
        velhos, novos = [grupo], [novo]
    elif d["tipo"] == "telhado":
        matriz = _matriz(grupo)
        mexidos = [r for r in (_retangulo_no_mundo(antigo, matriz), _retangulo_no_mundo(d, matriz)) if r]
        comandos, (novo,) = _reunir(cena, [grupo], [(d, d.get("camada") or grupo.layer, matriz)], mexidos)
        _manter(grupo, novo, mudancas)
        _camada(cena, novo.layer)
        _executar(historia, CompoundCommand(comandos))
        return novo
    elif d["tipo"] in ("guarda", "escada"):
        (_preparar_guarda if d["tipo"] == "guarda" else _preparar_escada)(d, tuple(mudancas))
        novo = _solido(d, grupo.layer, grupo.xform)
        _camada(cena, novo.layer)
        velhos, novos = [grupo], [novo]
    elif d["tipo"] == "moldura":
        _preparar_moldura(d, tuple(mudancas))
        if _deslocamento(_matriz(grupo)) is not None:
            dx, dy, dz = _deslocamento(_matriz(grupo))
            _com_cortes(d, [((c[0] - dx, c[1] - dy), u, meia, e, a - dz, b - dz)
                            for c, u, meia, e, a, b in _vaos_no_mundo(cena)])
        novo = _solido(d, grupo.layer, grupo.xform)
        _camada(cena, novo.layer)
        velhos, novos = [grupo], [novo]
    else:
        if d["tipo"] == "malha":
            N.preparar_malha(d, tuple(mudancas))
        elif d["tipo"] == "subregiao":
            N.fixar_relevo(d, [x for _g, x in todos(cena) if x["tipo"] == "malha"])
        elif d["tipo"] == "divisa":
            N.preparar_divisa(d)
        elif d["tipo"] == "trelica":
            N.TR.preparar(d, tuple(mudancas))
        elif d["tipo"] == "ambiente":
            N.preparar_ambiente(d)
        elif d["tipo"] in PREPARAR:
            PREPARAR[d["tipo"]](cena, d, tuple(mudancas))
        novo = _sob_telhados(cena, _solido(d, grupo.layer, grupo.xform))
        _camada(cena, novo.layer)
        velhos, novos = [grupo], [novo]
        if d["tipo"] == "malha":                            # as subregiões acompanham o terreno que mudou
            for g, x in todos(cena):
                if x["tipo"] == "subregiao" and N.sobre(d, x):
                    x = dict(x)
                    N.fixar_relevo(x, [d])
                    velhos.append(g)
                    novos.append(_solido(x, g.layer, g.xform))
        if d["tipo"] == "parede":
            vaos = vaos_de(cena, grupo)
            refeitos = [_vao(novo, x) for x in vaos_da_curva or [dict(dados(v)) for v in vaos]]
            _sem_sobreposicao(refeitos)
            for v, r in zip(vaos, refeitos):
                _manter(v, r)
            velhos, novos = [*vaos, grupo], [novo, *refeitos]
    _manter(grupo, novo, mudancas)
    refeitas = (_molduras_refeitas(cena, extras=novos, fora=velhos)
                if d["tipo"] in VAOS or d["tipo"] == "parede" else [])
    _executar(historia, CompoundCommand([DeleteGroupCommand(g) for g in velhos]
                                        + [InsertGroupCommand(g) for g in novos] + refeitas))
    return novo


def apagar(cena, historia, grupo):
    """Apaga o elemento; uma parede leva os seus vãos."""
    d = dados(grupo)
    if d and d["tipo"] == "telhado":
        r = _retangulo_no_mundo(d, _matriz(grupo))
        comandos, _ = _reunir(cena, [grupo], [], [r] if r else [])
        _executar(historia, CompoundCommand(comandos))
        return
    extras = vaos_de(cena, grupo) if d and d["tipo"] == "parede" else []
    refeitas = _molduras_refeitas(cena, fora=[*extras, grupo]) if d and d["tipo"] in (*VAOS, "parede") else []
    _executar(historia, CompoundCommand([DeleteGroupCommand(g) for g in [*extras, grupo]] + refeitas))


from . import cotas  # noqa: E402  (usa os elementos: vem depois deles)
from . import hospedagem, juntas  # noqa: E402,F401  (as paredes se unem depois de cada comando)
from . import vaos_seguem  # noqa: E402,F401  (e as portas e janelas vão com elas)
from . import chanfro  # noqa: E402,F401  (e os chanfros voltam depois da união)
