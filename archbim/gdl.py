# SPDX-License-Identifier: GPL-3.0-or-later
"""Interpretador do script 3D em GDL, a linguagem dos objetos do ArchiCAD.

``Maquina(buscar).rodar(objeto)`` executa o script e deixa em ``corpos`` as faces, em metros.
O que não é conhecido vira aviso em ``avisos``; macro que não foi achada vai para ``faltam``.
Escrito a partir do guia público da linguagem. Texto, 2D, luz, NURBS e texturas ficam de fora.
"""
from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass, field

import numpy as np

from . import gdl_formas as F, gsm_binario

PASSOS = 3_000_000                 # um script com laço sem fim para aqui
FUNDO = 40                         # macros dentro de macros

_TOKEN = re.compile(r"""
    (?P<nada>[ \t\r\f\v\u00a0\ufeff]+|![^\n]*|\\[ \t\r]*\n)
  | (?P<pes>\d+(?:\.\d+)?'(?:-?\d+(?:\.\d+)?(?:[ ]\d+/\d+|/\d+)?")?|(?:\d+[ ])?\d+/\d+"|\d*\.?\d+")
  | (?P<num>(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)
  | (?P<txt>"[^"\n]*"?|'[^'\n]*'?|`[^`\n]*`?|“[^”\n]*”?|‘[^’\n]*’?|´[^´\n]*´?)
  | (?P<id>[^\W\d][\w~]*(?:\{\d+\})?|~[\w~]*)
  | (?P<op>\*\*|<=|>=|<>|[-+*/^=<>\#&|@%()\[\],:.;])
  | (?P<nl>\n)
""", re.X)
_CONTINUA = set(",+-*/^=<>#&|@%([") | {"**", "<=", ">=", "<>"}
#: Não desenham faces: os argumentos nem são lidos.
_MUDOS = set("""hotspot hotline hotarc hotspot2 text2 richtext2 picture2 light set shadow
    sect_fill sect_attrs sect_attrs{2} line_type line_property drawindex style fill values values{2} parameters lock
    hideparameter lin_ print breakpoint file_dependence component descriptor ref pen vect coor coor{2} coor{3}
    building_material line2 rect2 poly2 poly2_ arc2 circle2 fragment2 project2 add2 rot2 mul2 wallhole wallniche
    preparefunction closeaddonscope wallblock wallblock{2} wallline wallarc roofhole""".split())
_PALAVRAS = {"then", "else", "endif", "next", "endwhile", "until", "while", "to", "step", "parameters",
             "returned_parameters", "and", "or", "exor", "mod", "do"}


class GdlErro(ValueError):
    pass


class _Sair(Exception):
    pass


class Vetor(dict):
    """Vetor do GDL: índices a partir de 1; em duas dimensões, vetor de vetores."""
    d1 = d2 = 0

    def copia(self):
        novo = Vetor((k, copiar(v)) for k, v in self.items())
        novo.d1, novo.d2 = self.d1, self.d2
        return novo

    def linhas(self):
        return max(self.d1, max(self, default=0))

    def achatar(self):
        for i in range(1, self.linhas() + 1):
            v = self.get(i, 0.0)
            if isinstance(v, Vetor):
                yield from v.achatar()
            elif self.d2 and i not in self:
                yield from [0.0] * self.d2
            else:
                yield v


def copiar(v):
    if isinstance(v, Vetor):
        return v.copia()
    return {k: copiar(x) for k, x in v.items()} if isinstance(v, dict) else v


def num(v) -> float:
    return v if isinstance(v, (int, float)) else 0.0


def verdade(v) -> bool:
    return abs(num(v)) > 1e-12


def iguais(a, b) -> bool:
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    return abs(num(a) - num(b)) < 1e-9


# ---- Leitura -------------------------------------------------------------------
def fichas(texto: str) -> list:
    saida, i, n = [], 0, len(texto)
    while i < n:
        m = _TOKEN.match(texto, i)
        if m is None:                                   # caractere solto (chave, cifrão): não interessa ao 3D
            i += 1
            continue
        i, tipo, t = m.end(), m.lastgroup, m[0]
        if tipo == "nada":
            continue
        if tipo == "nl":
            if saida and saida[-1][0] != "nl" and not (saida[-1][0] == "op" and saida[-1][1] in _CONTINUA):
                saida.append(("nl", "\n"))
            continue
        if tipo == "num":
            t = float(t)
        elif tipo == "pes":
            tipo, t = "num", _imperial(t)
        elif tipo == "txt":
            fecha = {"“": "”", "‘": "’"}.get(t[0], t[0])
            t = t[1:-1] if len(t) > 1 and t[-1] == fecha else t[1:]
        elif tipo == "id":
            t = t.lower()
        saida.append((tipo, t))
    saida += [("nl", "\n"), ("fim", "")]
    return saida


def _imperial(t: str) -> float:
    """2'-6 1/2" em metros."""
    pes, aspas, resto = t.partition("'")
    if not aspas:
        pes, resto = "0", t
    partes = resto.strip('-" ').split()
    return 0.3048 * float(pes) + 0.0254 * sum(float(a) / float(b or 1) for a, _, b in (p.partition("/") for p in partes))


class Programa:
    """O script em instruções planas ``(função, argumentos)``; assim GOTO e GOSUB são só um salto."""

    def __init__(self, texto: str):
        self.t, self.i = fichas(texto), 0
        self.codigo, self.rotulos = [], {}
        self._bloco(())
        self.t = None

    # fichas
    def _ve(self, *valores):
        tipo, v = self.t[self.i]
        return tipo in ("id", "op") and v in valores

    def _pega(self, *valores):
        if self._ve(*valores):
            self.i += 1
            return True
        return False

    def _exige(self, valor):
        if not self._pega(valor):
            raise GdlErro(f"esperava «{valor}» e veio «{self.t[self.i][1]}»")

    def _acabou(self):
        tipo, v = self.t[self.i]
        return tipo in ("nl", "fim") or (tipo, v) == ("op", ":") or (tipo == "id" and v in ("else", "endif"))

    def _pular(self):
        while not self._acabou():
            self.i += 1

    def _poe(self, *instrucao):
        self.codigo.append(list(instrucao))
        return len(self.codigo) - 1

    # comandos
    def _bloco(self, fins):
        while True:
            while self.t[self.i][0] == "nl" or self._ve(":"):
                self.i += 1
            if self.t[self.i][0] == "fim":
                return ""
            if self._ve(*fins):
                self.i += 1
                return self.t[self.i - 1][1]
            self._comando()

    def _comando(self):
        inicio, marca = self.i, len(self.codigo)
        try:
            self._comando_()
        except GdlErro as erro:                         # uma linha estranha não derruba o objeto
            del self.codigo[marca:]
            self._poe("aviso", f"trecho não entendido ({erro})")
            self.i = max(self.i, inicio + 1)
            self._pular()

    def _comando_(self):
        tipo, v = self.t[self.i]
        if tipo in ("num", "txt") and self.t[self.i + 1] == ("op", ":"):
            self.rotulos[_rotulo(v)] = len(self.codigo)
            self.i += 2
            return
        if tipo != "id":
            raise GdlErro(f"«{v}» fora do lugar")
        self.i += 1
        if v == "let" and self.t[self.i][0] == "id":
            v = self.t[self.i][1]
            self.i += 1
        if self._ve("=", "[", "."):
            caminho = self._caminho()
            self._exige("=")
            self._poe("atribuir", v, caminho, self._expr())
            return
        especial = getattr(self, "_c_" + v, None)
        if especial is not None:
            especial()
        elif v in _MUDOS or v.startswith("ui_"):
            self._pular()
        elif v in ("else", "endif", "next", "endwhile", "until"):
            raise GdlErro(f"{v} sem par")
        else:
            self._poe("comando", v, self._lista())

    def _caminho(self):
        partes = []
        while True:
            if self._pega("["):
                partes.append(None if self._ve("]") else self._expr())
                self._exige("]")
            elif self._ve(".") and self.t[self.i + 1][0] == "id":
                partes.append(self.t[self.i + 1][1])
                self.i += 2
            else:
                return partes

    def _lista(self):
        args = []
        while not self._acabou():
            args.append(self._expr())
            if not self._pega(","):
                break
        if not self._acabou():
            raise GdlErro(f"«{self.t[self.i][1]}» sobrando")
        return args

    def _endif_na_linha(self):
        """IF ... THEN : a : b : ENDIF, o bloco inteiro numa linha."""
        dentro = 0
        for i in range(self.i, len(self.t)):
            tipo, v = self.t[i]
            if tipo in ("nl", "fim"):
                return False
            if tipo == "id" and v == "if":
                dentro += 1
            elif tipo == "id" and v == "endif":
                if not dentro:
                    return True
                dentro -= 1

    def _c_if(self):
        cond = self._expr()
        if self._ve("goto", "gosub"):
            pulo = self._poe("se_nao", cond, None)
            self._comando_()
            self.codigo[pulo][2] = len(self.codigo)
            return
        if self.t[self.i][0] == "nl" and self.t[self.i + 1] == ("id", "then"):
            self.i += 1
        self._exige("then")
        em_linha = self.t[self.i][0] != "nl" and not self._endif_na_linha()
        pulo = self._poe("se_nao", cond, None)

        def um():
            if self.t[self.i][0] in ("num", "txt"):
                self._poe("ir", _rotulo(self.t[self.i][1]))
                self.i += 1
            elif not self._acabou():
                self._comando_()

        if em_linha:
            um()
            if self._pega("else"):
                fim = self._poe("pular", None)
                self.codigo[pulo][2] = len(self.codigo)
                um()
                self.codigo[fim][1] = len(self.codigo)
                self._pega("endif")
                return
            self._pega("endif")
        elif self._bloco(("else", "endif")) == "else":
            fim = self._poe("pular", None)
            self.codigo[pulo][2] = len(self.codigo)
            self._bloco(("endif",))
            self.codigo[fim][1] = len(self.codigo)
            return
        self.codigo[pulo][2] = len(self.codigo)

    def _c_for(self):
        nome = self.t[self.i][1]
        self.i += 1
        self._exige("=")
        de = self._expr()
        self._exige("to")
        ate = self._expr()
        passo = self._expr() if self._pega("step") else None
        chave = f" for{len(self.codigo)}"
        self._poe("para", nome, chave, de, ate, passo)
        teste = self._poe("teste", nome, chave, None)
        self._bloco(("next",))
        if self.t[self.i][0] == "id" and not self._acabou():
            self.i += 1
        self._poe("proximo", nome, chave, teste)
        self.codigo[teste][3] = len(self.codigo)

    def _c_while(self):
        inicio = len(self.codigo)
        pulo = self._poe("se_nao", self._expr(), None)
        self._exige("do")
        self._bloco(("endwhile",))
        self._poe("pular", inicio)
        self.codigo[pulo][2] = len(self.codigo)

    def _c_do(self):
        inicio = len(self.codigo)
        self._bloco(("while",))
        self._poe("se_nao", self._expr(), len(self.codigo) + 2)
        self._poe("pular", inicio)

    def _c_repeat(self):
        inicio = len(self.codigo)
        self._bloco(("until",))
        self._poe("se_nao", self._expr(), inicio)

    def _c_goto(self):
        self._poe("ir", self._expr())

    def _c_gosub(self):
        self._poe("sub", self._expr())

    def _c_return(self):
        self._poe("volta")

    def _c_end(self):
        self._poe("fim", self._lista())

    _c_exit = _c_end

    def _c_dim(self):
        while True:
            nome = self.t[self.i][1]
            self.i += 1
            self._poe("dim", nome, self._caminho())
            if not self._pega(","):
                return

    def _c_dict(self):
        while True:
            self._poe("dict", self.t[self.i][1])
            self.i += 1
            if not self._pega(","):
                return

    def _c_model(self):
        self._poe("modelo", self.t[self.i][1])
        self._pular()

    def _c_del(self):
        if self._pega("top"):
            self._poe("comando", "del", None)
        else:
            self._poe("comando", "del", self._lista())

    def _c_define(self):
        if not self._pega("material"):
            self._pular()
            return
        nome = self._expr()
        self._pega(",")
        try:
            self._poe("definir", nome, self._lista())
        except GdlErro:                                 # BASED_ON e outras variantes: fica sem cor própria
            self._pular()

    def _c_call(self):
        tipo, v = self.t[self.i]
        if tipo == "id" and self.t[self.i + 1][0] != "op":     # nome sem aspas
            self.i += 1
            nome = _const(v)
        else:
            nome = self._expr()
        self._pega(",")
        todos, passados, devolvidos = False, [], []
        self._pega("parameters")
        while not self._acabou():
            if self._pega("returned_parameters"):
                while not self._acabou():
                    alvo = self.t[self.i][1]
                    self.i += 1
                    devolvidos.append((alvo, self._caminho()))
                    if not self._pega(","):
                        break
                break
            if self._pega("all"):
                todos = True
            elif self._pega("default", ","):
                pass
            else:
                alvo = self.t[self.i][1]
                self.i += 1
                caminho = self._caminho()
                self._exige("=")
                passados.append((alvo, caminho, self._expr()))
            self._pega(",")
        self._poe("chamar", nome, todos, passados, devolvidos)

    # expressões: cada uma vira uma função de um argumento, a máquina
    def _binaria(self, abaixo, tabela):
        a = abaixo()
        while self.t[self.i][0] in ("op", "id") and self.t[self.i][1] in tabela:
            op = tabela[self.t[self.i][1]]
            self.i += 1
            a = (lambda a, b, op: lambda m: op(a(m), b(m)))(a, abaixo(), op)
        return a

    def _expr(self):
        return self._binaria(self._ou, {"exor": _xou, "@": _xou})

    def _ou(self):
        return self._binaria(self._e, {"or": _ou, "|": _ou})

    def _e(self):
        return self._binaria(self._rel, {"and": _e, "&": _e})

    def _rel(self):
        return self._binaria(self._soma, _RELACOES)

    def _soma(self):
        return self._binaria(self._prod, {"+": _mais, "-": lambda a, b: num(a) - num(b)})

    def _prod(self):
        return self._binaria(self._pot, {"*": lambda a, b: num(a) * num(b), "/": _dividir, "mod": _resto, "%": _resto})

    def _pot(self):
        return self._binaria(self._unaria, {"^": _elevar, "**": _elevar})

    def _unaria(self):
        if self._pega("-"):
            a = self._pot()                             # -2^2 é -(2^2)
            return lambda m: -num(a(m))
        if self._pega("+"):
            return self._unaria()
        return self._atomo()

    def _atomo(self):
        tipo, v = self.t[self.i]
        self.i += 1
        if tipo in ("num", "txt"):
            return _const(v)
        if (tipo, v) == ("op", "("):
            a = self._expr()
            self._exige(")")
            return a
        if tipo != "id" or v in _PALAVRAS:
            self.i -= 1
            raise GdlErro(f"valor esperado, veio «{v}»")
        if self._ve("(") and v not in _COM_MAQUINA:     # REQUEST{2}, STR{2}: a mesma função
            v = v.split("{")[0]
        if self._ve("(") and (v in _FUNCOES or v in _COM_MAQUINA):
            self.i += 1
            if v == "ind":                              # IND(MATERIAL, "nome"): o próprio nome serve de índice
                self.i += 1
                self._exige(",")
                a = self._expr()
                self._exige(")")
                return a
            if v in ("haskey", "removekey"):
                nome = self.t[self.i][1]
                self.i += 1
                caminho = self._caminho()
                self._exige(")")
                return lambda m: m.chave(nome, caminho, v == "removekey")
            args, crus = [], []
            while not self._pega(")"):
                crus.append(self.t[self.i][1])
                args.append(self._expr())
                self._pega(",")
                if self.t[self.i][0] in ("nl", "fim"):
                    raise GdlErro("parêntese sem fechar")
            if v in _COM_MAQUINA:
                f = _COM_MAQUINA[v]
                return lambda m: f(m, args, crus)
            f = _FUNCOES[v]
            return lambda m: f(*[a(m) for a in args])
        if v == "not":
            a = self._unaria()
            return lambda m: 0.0 if verdade(a(m)) else 1.0
        if v == "pi":
            return _const(math.pi)
        if v in ("nsp", "ntr"):
            return lambda m: _COM_MAQUINA[v](m, (), ())
        caminho = self._caminho()
        if not caminho:
            return lambda m: m.var(v)
        return lambda m: m.ler(v, caminho)


def _rotulo(v):
    return v if isinstance(v, str) else int(round(num(v)))


def _const(v):
    return lambda m: v


def _mais(a, b):
    if isinstance(a, str) and isinstance(b, str):
        return a + b
    return num(a) + num(b)


def _dividir(a, b):
    if not num(b):
        raise GdlErro("divisão por zero")
    return num(a) / num(b)


def _resto(a, b):
    a, b = num(a), num(b)
    return a - b * math.floor(a / b + 1e-12) if b else 0.0


def _elevar(a, b):
    try:
        r = num(a) ** num(b)
    except (ZeroDivisionError, OverflowError):
        raise GdlErro("potência impossível") from None
    return r if not isinstance(r, complex) else 0.0


def _ou(a, b):
    return float(verdade(a) or verdade(b))


def _e(a, b):
    return float(verdade(a) and verdade(b))


def _xou(a, b):
    return float(verdade(a) != verdade(b))


def _ordem(teste):
    def f(a, b):
        if isinstance(a, str) and isinstance(b, str):
            return float(teste((a > b) - (a < b)))
        if a is None or b is None:
            return 0.0
        d = num(a) - num(b)
        return float(teste(0 if abs(d) < 1e-9 else d))
    return f


_RELACOES = {"=": lambda a, b: float(iguais(a, b)), "<>": lambda a, b: float(not iguais(a, b)),
             "#": lambda a, b: float(not iguais(a, b)), "<": _ordem(lambda d: d < 0), ">": _ordem(lambda d: d > 0),
             "<=": _ordem(lambda d: d <= 0), ">=": _ordem(lambda d: d >= 0)}


def _n(f):
    def g(*a):
        try:
            return float(f(*(num(x) for x in a)))
        except (ValueError, OverflowError):
            raise GdlErro("conta impossível") from None
    return g


def _prende(x):
    return max(-1.0, min(1.0, x))


def _achatados(args):
    for a in args:
        if isinstance(a, Vetor):
            yield from (num(x) for x in a.achatar())
        else:
            yield num(a)


def _str(*a):
    """STR(valor, largura, casas) ou STR(formato, valor): só o número, sem as unidades do formato."""
    if isinstance(a[0], str):
        casas = re.search(r"\.(\d+)", a[0])
        return f"{num(a[1]) if len(a) > 1 else 0:.{int(casas[1]) if casas else 0}f}"
    return f"{num(a[0]):{int(num(a[1])) if len(a) > 1 else 0}.{int(num(a[2])) if len(a) > 2 else 0}f}"


_FUNCOES = {
    "abs": _n(abs), "int": _n(lambda x: math.floor(x + 1e-9)), "ceil": _n(lambda x: math.ceil(x - 1e-9)),
    "fra": _n(lambda x: x - math.floor(x)), "round_int": _n(lambda x: math.floor(x + 0.5)),
    "sgn": _n(lambda x: (x > 0) - (x < 0)), "sqr": _n(lambda x: math.sqrt(x if x > 0 or x < -1e-9 else 0)),
    "sin": _n(lambda x: math.sin(math.radians(x))), "cos": _n(lambda x: math.cos(math.radians(x))),
    "tan": _n(lambda x: math.tan(math.radians(x))), "asn": _n(lambda x: math.degrees(math.asin(_prende(x)))),
    "acs": _n(lambda x: math.degrees(math.acos(_prende(x)))), "atn": _n(lambda x: math.degrees(math.atan(x))),
    "exp": _n(math.exp), "lgt": _n(math.log10), "log": _n(math.log),
    "not": lambda x: 0.0 if verdade(x) else 1.0, "rnd": _n(lambda x: random.Random(1).random() * x),
    "min": lambda *a: min(_achatados(a), default=0.0), "max": lambda *a: max(_achatados(a), default=0.0),
    "bittest": _n(lambda x, b: int(x) >> int(b) & 1),
    "bitset": _n(lambda x, b, v=1: int(x) | 1 << int(b) if v else int(x) & ~(1 << int(b))),
    "str": _str, "_": lambda x="": x, "strlen": lambda s: float(len(s)) if isinstance(s, str) else 0.0,
    "strstr": lambda s, p, *_: float(str(s).find(str(p)) + 1),
    "strsub": lambda s, i, n: str(s)[max(0, int(num(i)) - 1):max(0, int(num(i)) - 1) + int(num(n))],
    "strtoupper": lambda s: str(s).upper(), "strtolower": lambda s: str(s).lower(),
    "vardim1": lambda v: float(v.linhas()) if isinstance(v, Vetor) else 0.0,
    "vardim2": lambda v: float(v.d2) if isinstance(v, Vetor) else 0.0,
    "vartype": lambda v: 2.0 if isinstance(v, str) else 3.0 if isinstance(v, dict) and not isinstance(v, Vetor) else 1.0,
    "ind": None,
}
_NEUTRAS = ("request", "req", "application_query", "libraryglobal", "parvalue_description", "stw", "split", "haskey",
            "removekey", "callfunction", "string", "open", "input", "output", "isectlines")


def _get(m, args, _):
    n = int(num(args[0](m)))
    tirados = m.pilha[:n]
    del m.pilha[:n]
    return tirados


def _fgrupo(op):
    def f(m, args, _):
        a, b = (m.grupo(x(m)) for x in args[:2])
        return F.booleana(op, a, b, m.avisos)
    return f


_COM_MAQUINA = {"get": _get, "use": lambda m, args, _: m.pilha[:int(num(args[0](m)))],
                "nsp": lambda m, a, _: float(len(m.pilha)), "ntr": lambda m, a, _: float(len(m.matrizes) - m.base),
                **{f"{k}{s}": _fgrupo(op) for k, op in (("addgroup", "+"), ("subgroup", "-"), ("isectgroup", "^"))
                   for s in ("", "{2}", "{3}")},
                **{k: (lambda m, a, _: 0.0) for k in _NEUTRAS},
                "initaddonscope": lambda m, a, _: m.avisos.add(f"usa um complemento do ArchiCAD ({a[0](m)})") or 0.0}


# ---- Execução ------------------------------------------------------------------
@dataclass
class _Estado:
    """O que uma macro herda e não devolve mudado."""
    material: object = 0.0
    arco: tuple = ("resol", 36)
    fio: bool = False


@dataclass
class _Corte:
    alvo: list
    cortador: object
    nivel: int = 0


#: O que o ArchiCAD diria ao objeto: vista 3D, escala 1:100, parede de 15 cm.
GLOBAIS = {"glob_script_type": 3.0, "glob_context": 3.0, "glob_view_type": 3.0, "glob_scale": 100.0, "a_": 100.0,
           "glob_frame_nr": -1.0, "wall_thickness": 0.15, "wido_sill": 0.0, "glob_hstory_height": 3.0,
           "glob_modpar_name": "", "wall_height": 3.0}


@dataclass
class Maquina:
    buscar: object = lambda nome: None                  # nome da macro -> objeto com ``parametros`` e ``script(tag)``
    corpos: list = field(default_factory=list)
    cores: dict = field(default_factory=dict)           # materiais definidos no próprio script
    avisos: set = field(default_factory=set)
    faltam: set = field(default_factory=set)

    def __post_init__(self):
        self.alvo, self.cortes = self.corpos, []
        self.matrizes, self.base = [np.eye(4)], 1
        self.pilha, self.vars, self.nomes = [], {}, ()
        self.estado, self.grupos, self.passos, self.fundo = _Estado(), {}, 0, 0
        self.programas, self.prim, self.objeto = {}, F.Primitivas(), None

    # variáveis
    def var(self, nome):
        v = self.vars.get(nome)
        return GLOBAIS.get(nome, 0.0) if v is None else v

    def ler(self, nome, caminho):
        v = self.vars.get(nome)
        for p in caminho:
            if isinstance(p, str):
                v = v.get(p) if isinstance(v, dict) else None       # chave que não existe não é maior nem menor
            else:
                v = v.get(int(round(num(p(self)))), 0.0) if isinstance(v, Vetor) else 0.0
        return v

    def chave(self, nome, caminho, tirar):
        """HASKEY e REMOVEKEY: 1 se o dicionário tem a chave."""
        no, partes = self.vars, [nome, *(p if isinstance(p, str) else int(round(num(p(self)))) for p in caminho)]
        for p in partes[:-1]:
            no = no.get(p)
            if not isinstance(no, dict):
                return 0.0
        achou = float(partes[-1] in no)
        if tirar:
            no.pop(partes[-1], None)
        return achou

    def escrever(self, nome, caminho, valor):
        so_um = isinstance(valor, list) and not isinstance(valor, F.Grupo) and len(valor) == 1
        valor = copiar(valor[0] if so_um else valor)
        if isinstance(valor, list) and not isinstance(valor, F.Grupo):
            novo = Vetor(enumerate(valor, 1))
            novo.d1 = len(valor)
            valor = novo
        if not caminho:
            self.vars[nome] = valor
            return
        no, chave = self.vars, nome
        for p in caminho:
            tipo = dict if isinstance(p, str) else Vetor
            prox = no.get(chave)
            if not isinstance(prox, tipo):
                prox = no[chave] = tipo()
                if isinstance(no, Vetor):
                    no.d1 = max(no.d1, chave)
            no, chave = prox, p if isinstance(p, str) else int(round(num(p(self)))) if p else 1
        no[chave] = valor

    # execução
    def rodar(self, objeto, vals=None):
        """O objeto inteiro: script mestre e depois o 3D. Devolve o que o END entregou."""
        self.vars = {**{k: copiar(v) for k, v in objeto.parametros.items()}, **(vals or {})}
        self.nomes, self.objeto = tuple(objeto.parametros), objeto
        for nome, chave in (("symb_a_size", "a"), ("symb_b_size", "b"), ("symb_z_size", "zzyzx")):
            self.vars[nome] = self.vars.get(chave, 0.0)
        self.pilha = []
        # um script só: o 3D chama sub-rotinas que estão no mestre
        if id(objeto) not in self.programas:
            self.programas[id(objeto)] = Programa(objeto.script("1DSC") + "\n" + objeto.script("3DSC"))
        prog, pc, volta, retorno = self.programas[id(objeto)], 0, [], []
        cortes = len(self.cortes)
        while pc < len(prog.codigo):
            self.passos += 1
            if self.passos > PASSOS:
                raise GdlErro("o script é longo demais ou não termina")
            ins = prog.codigo[pc]
            pc += 1
            op = ins[0]
            try:
                if op == "comando":
                    self._comando(ins[1], ins[2])
                elif op == "atribuir":
                    self.escrever(ins[1], ins[2], ins[3](self))
                elif op == "se_nao":
                    if not verdade(ins[1](self)):
                        pc = ins[2]
                elif op == "pular":
                    pc = ins[1]
                elif op == "teste":
                    ate, passo = self.vars[ins[2]]
                    if (self.vars[ins[1]] - ate) * (1 if passo >= 0 else -1) > 1e-9:
                        pc = ins[3]
                elif op == "proximo":
                    self.vars[ins[1]] = num(self.var(ins[1])) + self.vars[ins[2]][1]
                    pc = ins[3]
                elif op == "para":
                    passo = num(ins[5](self)) if ins[5] else 1.0
                    if not passo:
                        raise _Sair("laço FOR com passo zero")
                    self.vars[ins[1]] = num(ins[3](self))
                    self.vars[ins[2]] = (num(ins[4](self)), passo)
                elif op in ("ir", "sub"):
                    alvo = ins[1](self) if callable(ins[1]) else ins[1]
                    destino = prog.rotulos.get(_rotulo(alvo))
                    if destino is None:
                        raise _Sair(f"o rótulo {alvo} não existe")
                    if op == "sub":
                        volta.append(pc)
                    pc = destino
                elif op == "volta":
                    if not volta:
                        break
                    pc = volta.pop()
                elif op == "fim":
                    retorno = [v for a in ins[1] for v in _soltar(a(self))]
                    break
                elif op == "chamar":
                    self._chamar(*ins[1:])
                elif op == "dim":
                    self._dim(ins[1], ins[2])
                elif op == "dict":
                    self.vars[ins[1]] = {}
                elif op == "modelo":
                    self.estado.fio = ins[1] == "wire"
                elif op == "definir":
                    self._definir(ins[1](self), [a(self) for a in ins[2]])
                elif op == "aviso":
                    self.avisos.add(ins[1])
            except _Sair as erro:
                raise GdlErro(str(erro)) from None
            except (GdlErro, F.FormaErro) as erro:
                onde = ins[1].upper() if op == "comando" else "cálculo"
                self.avisos.add(f"{onde}: {erro}")
            except (IndexError, ZeroDivisionError, OverflowError, TypeError, ValueError) as erro:
                onde = ins[1].upper() if op == "comando" else "cálculo"
                self.avisos.add(f"{onde}: argumentos fora do esperado ({type(erro).__name__})")
        self._fechar_primitivas()
        while len(self.cortes) > cortes:                # CUTEND esquecido: o corte vale até o fim do script
            self._cutend()
        return retorno

    def _dim(self, nome, dims):
        medidas = [int(num(d(self))) if d else 0 for d in dims]
        velho = self.vars.get(nome)
        novo = Vetor()
        novo.d1, novo.d2 = medidas[0] if medidas else 0, medidas[1] if len(medidas) > 1 else 0
        if isinstance(velho, Vetor):
            novo.update((k, v) for k, v in velho.items() if k <= novo.d1 or not novo.d1)
        if novo.d2:
            for i in range(1, novo.d1 + 1):
                linha = novo.get(i)
                if not isinstance(linha, Vetor):
                    linha = novo[i] = Vetor()
                linha.d1 = novo.d2
        self.vars[nome] = novo

    def _definir(self, nome, args):
        rgb = [num(v) for v in args[1:4]]
        if isinstance(nome, str) and len(rgb) == 3:
            self.cores[nome] = tuple(max(0.0, min(1.0, c)) for c in rgb)

    def _chamar(self, nome, todos, passados, devolvidos):
        nome = nome(self)
        nome = nome if isinstance(nome, str) else ""
        valores = [(alvo, caminho, copiar(v(self))) for alvo, caminho, v in passados]
        if not nome:
            return
        objeto = self.buscar(nome)
        if objeto is None:
            self.faltam.add(nome)
            return
        if self.fundo >= FUNDO:
            raise GdlErro("macros chamando macros sem parar")
        self._fechar_primitivas()
        guarda = (self.vars, self.nomes, self.pilha, self.estado, self.base, self.grupos, self.prim, self.objeto)
        n = len(self.matrizes)
        herdados = {k: self.vars.get(k) for k in self.nomes if k in objeto.parametros} if todos else {}
        self.estado = _Estado(**vars(self.estado))
        self.base, self.grupos, self.prim = n, {}, F.Primitivas()
        self.fundo += 1
        try:
            de_fora = self.vars
            self.vars = {k: copiar(v) for k, v in {**objeto.parametros, **herdados}.items()}
            for alvo, caminho, v in valores:
                if alvo in objeto.parametros:
                    dentro, self.vars = self.vars, de_fora      # os índices são contas de quem chamou
                    indices = [p if isinstance(p, str) else _const(p(self)) for p in caminho]
                    self.vars = dentro
                    self.escrever(alvo, indices, v)
            retorno = self.rodar(objeto, self.vars)
        finally:
            self.fundo -= 1
            del self.matrizes[n:]
            self.vars, self.nomes, self.pilha, self.estado, self.base, self.grupos, self.prim, self.objeto = guarda
        # um vetor entra inteiro na variável; só se faltam valores é que ele se espalha por várias
        if len(retorno) < len(devolvidos):
            retorno = [x for v in retorno for x in _espalhar(v)]
        for (alvo, caminho), v in zip(devolvidos, retorno):
            self.escrever(alvo, caminho, v)

    # comandos
    def grupo(self, g):
        if isinstance(g, F.Grupo):
            return g
        achado = self.grupos.get(g)
        if achado is None:
            raise GdlErro(f"o grupo {g} não existe")
        return achado

    def _comando(self, nome, args):
        if nome == "del":
            grupo = max((c.nivel + 1 for c in self.cortes if c.cortador is None), default=0)
            sobra = len(self.matrizes) - max(self.base, grupo)      # DEL TOP num grupo só desfaz o que é do grupo
            if args is None:
                n = sobra
            else:
                a = [int(num(x(self))) for x in args]
                n = a[0] if a else 1
                if len(a) > 1:                          # DEL n, a partir de qual: refaz o que ficou
                    return self._del_meio(n, a[1])
            n = max(0, min(n, sobra))
            if n:
                del self.matrizes[-n:]
            return None
        a = []
        for x in args:
            a.extend(_espalhar(x(self)))
        if nome == "put":
            self.pilha.extend(a)
            return None
        m = F.transformacao(nome, [num(v) for v in a]) if nome in F.TRANSFORMACOES else None
        if m is not None:
            self.matrizes.append(self.matrizes[-1] @ m)
            return None
        fixo = getattr(self, "_f_" + nome.split("{")[0], None)
        if fixo is not None:
            return fixo(nome, a)
        if self.prim.aceita(nome):
            corpo = self.prim.comando(nome, a, self.matrizes[-1], self.estado.material)
            if corpo:
                self._entregar(corpo)
            return None
        if nome.startswith("cut"):
            self._fechar_primitivas()
            self.cortes.append(_Corte(self.alvo, F.cortador(nome, a, self.matrizes[-1], self.arco)))
            self.alvo = []
            return None
        if nome.startswith(("text", "richtext")):
            raise GdlErro("letras em 3D não são lidas")
        forma = F.FORMAS.get(nome)
        if forma is None:
            raise GdlErro("comando ainda não tratado")
        self._fechar_primitivas()
        self.prim = F.Primitivas()                      # um sólido pronto recomeça a numeração dos vértices
        if not self.estado.fio:
            self._entregar(forma(F.Pincel(self.estado.material, self.arco), a).levar(self.matrizes[-1]))
        return None

    def _del_meio(self, n, inicio):
        proprias = self.matrizes[self.base - 1:]
        passos = [np.linalg.inv(a) @ b for a, b in zip(proprias, proprias[1:])]
        i = inicio - 1
        del passos[max(0, i + n + 1 if n < 0 else i):max(0, i + 1 if n < 0 else i + n)]
        del self.matrizes[self.base:]
        for p in passos:
            self.matrizes.append(self.matrizes[-1] @ p)

    def _entregar(self, corpo):
        if corpo.faces and not self.estado.fio:
            self.alvo.append(corpo)

    def _fechar_primitivas(self):
        corpo = self.prim.fechar()
        if corpo:
            self._entregar(corpo)

    def arco(self, raio, graus=360.0) -> int:
        """Quantos trechos retos um arco leva, pelo RESOL, TOLER ou RADIUS em vigor."""
        tipo, *v = self.estado.arco
        if tipo == "resol":
            n = max(3.0, v[0])
        elif tipo == "toler":
            n = 360.0 / max(5.0, 2 * math.degrees(math.acos(max(-1.0, 1 - v[0] / raio)))) if raio > v[0] > 0 else 6
        else:
            rmin, rmax = v
            n = 6 if raio < rmin else 36 if raio >= rmax else 6 + 30 * (raio - rmin) / (rmax - rmin)
        return max(1, math.ceil(n * abs(graus) / 360.0 - 1e-6))

    def _f_material(self, _nome, a):
        self.estado.material = a[0] if a else 0.0

    def _f_resol(self, _nome, a):
        self.estado.arco = ("resol", min(360.0, num(a[0])))

    def _f_toler(self, _nome, a):
        self.estado.arco = ("toler", num(a[0]))

    def _f_radius(self, _nome, a):
        self.estado.arco = ("radius", num(a[0]), num(a[1]))

    def _f_cutend(self, _nome, _a):
        self._fechar_primitivas()
        if self.cortes and self.cortes[-1].cortador is not None:
            self._cutend()

    def _cutend(self):
        corte = self.cortes.pop()
        dentro, self.alvo = self.alvo, corte.alvo
        if corte.cortador is None:                      # GROUP sem ENDGROUP
            return
        for corpo in dentro:
            self.alvo.extend(corte.cortador(corpo, self.avisos))

    def _f_binary(self, _nome, a):
        """BINARY modo, seção, elemento: o desenho pronto que o objeto traz gravado."""
        modo, secao, elemento = (int(num(v)) for v in [*a, *(0, 1, 0)[len(a):]][:3])
        if secao not in self.objeto.binarios:
            raise GdlErro(f"a parte {secao} da geometria gravada não está no arquivo")
        corpos, materiais = gsm_binario.ler(self.objeto.binarios[secao])
        self._fechar_primitivas()
        self.prim = F.Primitivas()
        for i, faces in enumerate(corpos, 1):
            if elemento in (0, i):
                novas = []
                for loops, k in faces:
                    # modo 0: a superfície em vigor; nos outros, a que veio gravada
                    mat = materiais[k - 1][0] if modo and 0 < k <= len(materiais) else self.estado.material
                    if mat is not self.estado.material:
                        self.cores.setdefault(mat, materiais[k - 1][1])
                    novas.append((loops, mat))
                self._entregar(F.Corpo(novas).levar(self.matrizes[-1]))

    def _f_group(self, _nome, a):
        self._fechar_primitivas()
        self.cortes.append(_Corte(self.alvo, None, len(self.matrizes)))
        self.alvo = F.Grupo()
        self.alvo.nome = a[0]
        self.matrizes.append(np.eye(4))

    def _f_endgroup(self, _nome, _a):
        self._fechar_primitivas()
        while self.cortes and self.cortes[-1].cortador is not None:
            self._cutend()
        if not self.cortes:
            raise GdlErro("ENDGROUP sem GROUP")
        corte = self.cortes.pop()
        self.grupos[self.alvo.nome], self.alvo = self.alvo, corte.alvo
        del self.matrizes[corte.nivel:]

    def _f_placegroup(self, _nome, a):
        self._fechar_primitivas()
        for corpo in self.grupo(a[0]):
            self._entregar(corpo.levar(self.matrizes[-1]))

    def _f_killgroup(self, _nome, a):
        if isinstance(a[0], str):
            self.grupos.pop(a[0], None)

    def _f_body(self, _nome, _a):
        self._f_base(_nome, _a)                         # BODY também recomeça a numeração

    def _f_base(self, _nome, _a):
        self._fechar_primitivas()
        self.prim = F.Primitivas()


def _soltar(v):
    return v if isinstance(v, list) and not isinstance(v, F.Grupo) else [v]


def _espalhar(v):
    if isinstance(v, F.Grupo):
        return [v]
    if isinstance(v, Vetor):
        return list(v.achatar())
    return list(v) if isinstance(v, list) else [v]


