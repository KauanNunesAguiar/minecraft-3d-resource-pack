"""Cantos das faces das caixas e arredondamento de coordenadas."""

from config import EIXO_DO_LADO


def pontos_da_face(lado, de, para):
    """Os 4 cantos de uma face da caixa (lado = direção da face)."""
    eixo = EIXO_DO_LADO[lado]
    fixo = para[eixo] if lado in ("east", "up", "south") else de[eixo]
    a, b = [i for i in range(3) if i != eixo]
    cantos = []
    for va in (de[a], para[a]):
        for vb in (de[b], para[b]):
            p = [0, 0, 0]
            p[eixo], p[a], p[b] = fixo, va, vb
            cantos.append(p)
    return cantos


def arredonda(valores):
    return [round(v, 4) for v in valores]
