"""Clicar num item da biblioteca troca o elemento selecionado: os padrões do tipo mais o que o item define."""
from archbim import casca
from archbim import elementos as E


def item(nome):
    return next(p for _c, n, t, p in E.BIBLIOTECA if t == "parede" and n == nome)


def test_item_repoe_o_que_outro_item_mudou():
    mureta = casca.mudancas_do_item("parede", item("Mureta 1,10 m"))
    assert (mureta["espessura"], mureta["altura"]) == (0.15, 1.1)
    alvenaria = casca.mudancas_do_item("parede", item("Alvenaria 20 cm"))     # a parede mantém a altura que tem
    assert alvenaria["espessura"] == 0.2 and "altura" not in alvenaria
    assert "fechada" not in alvenaria and "metodo" not in alvenaria
