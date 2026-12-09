"""Relevo negativo (recesso): cria a base do cubo cortada em caixas, com os buracos vazios."""

import heapq
from itertools import permutations, product

from config import (
    EIXO_DO_LADO,
    FACES,
    NORMAL,
    PROJECAO,
    TAMANHO,
    TOLERANCIA_ROTULO_MISTO,
)
from geometria import arredonda, pontos_da_face


def caixa_do_recesso(face, u0, v0, u1, v1, d):
    """Caixa vazia que entra na peça a partir da face: de 0 até d px para dentro."""
    if face == "north":
        return [16 - u1, 16 - v1, 0], [16 - u0, 16 - v0, d]
    if face == "south":
        return [u0, 16 - v1, 16 - d], [u1, 16 - v0, 16]
    if face == "west":
        return [0, 16 - v1, u0], [d, 16 - v0, u1]
    if face == "east":
        return [16 - d, 16 - v1, 16 - u1], [16, 16 - v0, 16 - u0]
    if face == "up":
        return [u0, 16 - d, v0], [u1, 16, v1]
    return [u0, 0, 16 - v1], [u1, d, 16 - v0]  # down


def preparar_celulas(recessos):
    """Grade de cortes: só as bordas do cubo e as bordas dos recessos (sem linhas extras).
    Devolve também, para cada célula vazia, as faces de recesso que a ocupam."""
    eixos = [{0.0, 16.0} for _ in range(3)]
    for de, para, _ in recessos:
        for e in range(3):
            eixos[e].add(round(de[e], 4))
            eixos[e].add(round(para[e], 4))
    xs, ys, zs = (sorted(e) for e in eixos)
    fontes = {}
    for de, para, face in recessos:
        i0, i1 = xs.index(round(de[0], 4)), xs.index(round(para[0], 4))
        j0, j1 = ys.index(round(de[1], 4)), ys.index(round(para[1], 4))
        k0, k1 = zs.index(round(de[2], 4)), zs.index(round(para[2], 4))
        for i in range(i0, i1):
            for j in range(j0, j1):
                for k in range(k0, k1):
                    fontes.setdefault((i, j, k), []).append(face)
    return xs, ys, zs, fontes


def celulas(caixa):
    i0, i1, j0, j1, k0, k1 = caixa
    return [
        (i, j, k) for i in range(i0, i1) for j in range(j0, j1) for k in range(k0, k1)
    ]


def camada_da_caixa(caixa, d):
    """Células da borda da caixa que olham para a direção d."""
    i0, i1, j0, j1, k0, k1 = caixa
    if d == "west":
        return [(i0, j, k) for j in range(j0, j1) for k in range(k0, k1)]
    if d == "east":
        return [(i1 - 1, j, k) for j in range(j0, j1) for k in range(k0, k1)]
    if d == "down":
        return [(i, j0, k) for i in range(i0, i1) for k in range(k0, k1)]
    if d == "up":
        return [(i, j1 - 1, k) for i in range(i0, i1) for k in range(k0, k1)]
    if d == "north":
        return [(i, j, k0) for i in range(i0, i1) for j in range(j0, j1)]
    return [(i, j, k1 - 1) for i in range(i0, i1) for j in range(j0, j1)]  # south


def rotulo_da_face(cel, d, ctx):
    """O que aparece na face d da célula:
    None se o vizinho é peça cheia (face escondida),
    ('out', d) se é a borda do cubo,
    ('rec', f) se é um recesso da face f (fundo se f == d, parede se não)."""
    viz = (cel[0] + NORMAL[d][0], cel[1] + NORMAL[d][1], cel[2] + NORMAL[d][2])
    if not (
        0 <= viz[0] < ctx["nx"] and 0 <= viz[1] < ctx["ny"] and 0 <= viz[2] < ctx["nz"]
    ):
        return ("out", d)
    origens = ctx["fontes"].get(viz)
    if origens is None:
        return None
    return ("rec", d if d in origens else origens[0])


def _area_da_celula(cel, d, ctx):
    """Área da face d da célula (produto das medidas nos dois eixos paralelos à face)."""
    eixo = EIXO_DO_LADO[d]
    area = 1.0
    for e in range(3):
        if e != eixo:
            area *= ctx["medidas"][e][cel[e]]
    return area


def areas_por_rotulo(caixa, d, ctx):
    """Área visível de cada rótulo na face d da caixa (células escondidas são ignoradas)."""
    areas = {}
    for c in camada_da_caixa(caixa, d):
        r = rotulo_da_face(c, d, ctx)
        if r is not None:
            areas[r] = areas.get(r, 0.0) + _area_da_celula(c, d, ctx)
    return areas


def caixa_valida(caixa, ctx):
    """Em cada face, vale o rótulo dominante. Rótulos minoritários são tolerados
    enquanto somarem pouca área (TOLERANCIA_ROTULO_MISTO)."""
    for d in FACES:
        areas = areas_por_rotulo(caixa, d, ctx)
        if len(areas) > 1:
            total = sum(areas.values())
            if total - max(areas.values()) > TOLERANCIA_ROTULO_MISTO * total:
                return False
    return True


def _fatia_livre(caixa, eixo, livres):
    """Verdadeiro se a camada nova da caixa (no eixo dado) só tem células livres."""
    i0, i1, j0, j1, k0, k1 = caixa
    faixas = [range(i0, i1), range(j0, j1), range(k0, k1)]
    camada = caixa[2 * eixo + 1] - 1
    faixas[eixo] = range(camada, camada + 1)
    return all(c in livres for c in product(*faixas))


def _run_livre(semente, eixo, dim, livres):
    """Quantas células livres seguidas existem a partir da semente no eixo dado."""
    p, n = list(semente), 0
    while p[eixo] < dim[eixo] and tuple(p) in livres:
        n += 1
        p[eixo] += 1
    return n


def _crescer_resto(caixa, eixos, dim, livres, ctx):
    """Cresce os eixos restantes até o limite livre e recua até a caixa ficar válida."""
    for eixo in eixos:
        maximo = list(caixa)
        while True:
            n = list(maximo)
            n[2 * eixo + 1] += 1
            if n[2 * eixo + 1] > dim[eixo] or not _fatia_livre(n, eixo, livres):
                break
            maximo = n
        while maximo[2 * eixo + 1] > caixa[2 * eixo] + 1 and not caixa_valida(
            maximo, ctx
        ):
            maximo[2 * eixo + 1] -= 1
        caixa = maximo
    return caixa


def _melhor_caixa(semente, dim, livres, ctx, volume, medidas):
    """Para cada ordem de eixos (a, b, c), testa vários comprimentos em 'a' (do maior para o menor),
    cresce b e c o máximo possível e fica com a caixa válida de maior volume.
    Testar comprimentos menores em 'a' é o que acha caixas como x de 0,1 a 15,9
    quando o espaço livre vai até 16 mas, mais adiante, a coluna da borda está ocupada.
    """
    melhor = None
    runs = [_run_livre(semente, e, dim, livres) for e in range(3)]
    for a, b, c in permutations((0, 1, 2)):
        for comp in range(runs[a], 0, -1):
            if melhor is not None:
                lim = 1.0  # limite superior do volume com este comprimento em 'a'
                for e, n in ((a, comp), (b, runs[b]), (c, runs[c])):
                    lim *= sum(medidas[e][semente[e] + t] for t in range(n))
                if lim <= volume(melhor) + 1e-9:
                    break
            caixa = [
                semente[0],
                semente[0] + 1,
                semente[1],
                semente[1] + 1,
                semente[2],
                semente[2] + 1,
            ]
            caixa[2 * a + 1] = semente[a] + comp
            caixa = _crescer_resto(caixa, (b, c), dim, livres, ctx)
            if not caixa_valida(caixa, ctx):
                continue
            if melhor is None or volume(caixa) > volume(melhor):
                melhor = caixa
    if melhor is None:  # a célula sozinha sempre é válida
        melhor = [
            semente[0],
            semente[0] + 1,
            semente[1],
            semente[1] + 1,
            semente[2],
            semente[2] + 1,
        ]
    return melhor


def _limite_superior(semente, dim, livres, medidas):
    """Volume máximo que uma caixa com esta semente (como canto mínimo) poderia ter:
    produto do comprimento livre em cada eixo. Serve só para ordenar a fila."""
    volume = 1.0
    for eixo in range(3):
        p, tamanho = list(semente), 0.0
        while p[eixo] < dim[eixo] and tuple(p) in livres:
            tamanho += medidas[eixo][p[eixo]]
            p[eixo] += 1
        volume *= tamanho
    return volume


def decompor_base(recessos):
    """Corta o cubo cheio em caixas, deixando os recessos vazios.
    Escolhe sempre a maior caixa disponível (guloso por volume), então a lista devolvida
    já vem ordenada da maior para a menor."""
    xs, ys, zs, fontes = preparar_celulas(recessos)
    dim = (len(xs) - 1, len(ys) - 1, len(zs) - 1)
    coords = (xs, ys, zs)
    medidas = [[c[n + 1] - c[n] for n in range(len(c) - 1)] for c in coords]
    ctx = {
        "nx": dim[0],
        "ny": dim[1],
        "nz": dim[2],
        "fontes": fontes,
        "medidas": medidas,
    }

    livres = {
        (i, j, k)
        for i in range(dim[0])
        for j in range(dim[1])
        for k in range(dim[2])
        if (i, j, k) not in fontes
    }

    def volume(c):
        i0, i1, j0, j1, k0, k1 = c
        return (xs[i1] - xs[i0]) * (ys[j1] - ys[j0]) * (zs[k1] - zs[k0])

    # fila de prioridade "preguiçosa": a chave é um limite superior, recalculado ao sair da fila
    fila = [(-_limite_superior(s, dim, livres, medidas), s) for s in livres]
    heapq.heapify(fila)

    caixas = []
    while fila:
        _, semente = heapq.heappop(fila)
        if semente not in livres:  # já foi consumida por outra caixa
            continue

        caixa = _melhor_caixa(semente, dim, livres, ctx, volume, medidas)
        v = volume(caixa)
        if (
            fila and v < -fila[0][0] - 1e-9
        ):  # outra semente pode render mais: volta pra fila
            heapq.heappush(fila, (-v, semente))
            continue
        livres.difference_update(celulas(caixa))
        caixas.append(caixa)

    saida = []
    for caixa in caixas:  # já em ordem decrescente de volume
        i0, i1, j0, j1, k0, k1 = caixa
        de = [xs[i0], ys[j0], zs[k0]]
        para = [xs[i1], ys[j1], zs[k1]]
        lados = {}
        for d in FACES:
            areas = areas_por_rotulo(caixa, d, ctx)
            if areas:  # rótulo dominante entre as células visíveis
                lados[d] = max(areas, key=areas.get)

        if lados:  # caixa totalmente escondida não precisa de elemento
            saida.append((de, para, lados))
    return saida


def pixel_do_vazio(f, d, de, para):
    """Ponto (u, v) da textura da face f logo à frente da parede d, do lado do vazio."""
    centro = [(de[e] + para[e]) / 2 for e in range(3)]
    eixo = EIXO_DO_LADO[d]
    centro[eixo] = para[eixo] if d in ("east", "up", "south") else de[eixo]
    centro = [centro[e] + 0.5 * NORMAL[d][e] for e in range(3)]
    return PROJECAO[f](*centro)


def uv_da_face_base(f, d, de, para):
    """UV de uma face de caixa do cubo, lido com a textura da face f.
    Faces de fora e fundos de recesso usam a projeção inteira; paredes usam
    a coluna (ou linha) do pixel que fica do lado do vazio."""
    pontos = [PROJECAO[f](*p) for p in pontos_da_face(d, de, para)]
    us = [p[0] for p in pontos]
    vs = [p[1] for p in pontos]
    ulo, uhi, vlo, vhi = min(us), max(us), min(vs), max(vs)
    if uhi - ulo < 1e-9 or vhi - vlo < 1e-9:
        amostra = pixel_do_vazio(f, d, de, para)
        if uhi - ulo < 1e-9:
            c = min(max(int(amostra[0] // 1), 0), TAMANHO - 1)
            ulo, uhi = c, c + 1
        if vhi - vlo < 1e-9:
            c = min(max(int(amostra[1] // 1), 0), TAMANHO - 1)
            vlo, vhi = c, c + 1
    return arredonda([ulo, vlo, uhi, vhi])


def elemento_base(nome, de, para, lados, tex_de_face):
    faces = {}
    for d, (tipo, f) in lados.items():
        cara = {"uv": uv_da_face_base(f, d, de, para), "texture": tex_de_face[f]}
        if tipo == "out":  # borda do cubo: some quando o bloco vizinho é cheio
            cara["cullface"] = d
        faces[d] = cara
    return {"name": nome, "from": arredonda(de), "to": arredonda(para), "faces": faces}
