"""Junta pixels vizinhos com a mesma altura em retângulos, sem criar bordas internas."""

from config import TAMANHO
from utilidades import altura_em


def retangulo_valido(grade, x0, z0, x1, z1, h):
    """Em cada lado do retângulo, os vizinhos são todos da mesma altura h ou todos diferentes.
    Assim, um lado é ou inteiramente interno (omitido) ou inteiramente exposto, sem meio-termo.
    """
    bordas = [
        [(x0 - 1, z) for z in range(z0, z1)],
        [(x1, z) for z in range(z0, z1)],
        [(x, z0 - 1) for x in range(x0, x1)],
        [(x, z1) for x in range(x0, x1)],
    ]
    for borda in bordas:
        iguais = [altura_em(grade, x, z) == h for x, z in borda]
        if any(iguais) and not all(iguais):
            return False
    return True


def _agrupar(grade):
    visitado = [[False] * TAMANHO for _ in range(TAMANHO)]
    retangulos = []
    for z in range(TAMANHO):
        for x in range(TAMANHO):
            h = grade[z][x]
            if h == 0 or visitado[z][x]:
                continue

            x1, z1 = x + 1, z + 1
            # cresce para a direita (eixo X), só por retângulos válidos
            while (
                x1 < TAMANHO
                and not visitado[z][x1]
                and grade[z][x1] == h
                and retangulo_valido(grade, x, z, x1 + 1, z1, h)
            ):
                x1 += 1

            # cresce para baixo (eixo Z), só se a linha inteira couber
            while (
                z1 < TAMANHO
                and all(not visitado[z1][i] and grade[z1][i] == h for i in range(x, x1))
                and retangulo_valido(grade, x, z, x1, z1 + 1, h)
            ):
                z1 += 1

            for zz in range(z, z1):
                for xx in range(x, x1):
                    visitado[zz][xx] = True
            retangulos.append((x, z, x1, z1, h))
    return retangulos


def agrupar_retangulos(grade):
    """Testa as duas orientações e fica com a que gera menos retângulos."""
    direto = _agrupar(grade)
    transposta = [list(coluna) for coluna in zip(*grade)]
    cruzado = [(z0, x0, z1, x1, h) for (x0, z0, x1, z1, h) in _agrupar(transposta)]
    return min(direto, cruzado, key=len)
