"""Relevo negativo (recesso): cria a base do cubo cortada em caixas, com os buracos vazios."""

from itertools import permutations, product

from config import EIXO_DO_LADO, FACES, NORMAL, PROJECAO, TAMANHO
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


def caixa_valida(caixa, ctx):
    """Cada face da caixa precisa ser homogênea: toda escondida, ou toda visível com um só rótulo.
    Assim nenhuma face fica parcialmente interna (o que causaria linhas vistas através do bloco).
    """
    for d in FACES:
        rotulos = {rotulo_da_face(c, d, ctx) for c in camada_da_caixa(caixa, d)}
        if len(rotulos) > 1:
            return False
    return True


def _fatia_livre(caixa, eixo, livres):
    """Verdadeiro se a camada nova da caixa (no eixo dado) só tem células livres."""
    i0, i1, j0, j1, k0, k1 = caixa
    faixas = [range(i0, i1), range(j0, j1), range(k0, k1)]
    camada = caixa[2 * eixo + 1] - 1
    faixas[eixo] = range(camada, camada + 1)
    return all(c in livres for c in product(*faixas))


def _expandir(caixa, ordem, dim, livres, ctx):
    cresceu = True
    while cresceu:
        cresceu = False
        for eixo in ordem:
            nova = list(caixa)
            nova[2 * eixo + 1] += 1
            if nova[2 * eixo + 1] > dim[eixo]:
                continue
            if not _fatia_livre(nova, eixo, livres):
                continue
            if caixa_valida(nova, ctx):
                caixa = nova
                cresceu = True
    return caixa


def decompor_base(recessos):
    """Corta o cubo cheio em caixas, deixando os recessos vazios. Para cada semente,
    testa as 6 ordens de crescimento e fica com a caixa de maior volume."""
    xs, ys, zs, fontes = preparar_celulas(recessos)
    dim = (len(xs) - 1, len(ys) - 1, len(zs) - 1)
    ctx = {"nx": dim[0], "ny": dim[1], "nz": dim[2], "fontes": fontes}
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

    caixas = []
    for k in range(dim[2]):
        for j in range(dim[1]):
            for i in range(dim[0]):
                if (i, j, k) not in livres:
                    continue
                melhor = None
                for ordem in permutations((0, 1, 2)):
                    candidata = _expandir(
                        [i, i + 1, j, j + 1, k, k + 1], ordem, dim, livres, ctx
                    )
                    if melhor is None or volume(candidata) > volume(melhor):
                        melhor = candidata
                livres.difference_update(celulas(melhor))
                caixas.append(melhor)

    saida = []
    for caixa in caixas:
        i0, i1, j0, j1, k0, k1 = caixa
        de = [xs[i0], ys[j0], zs[k0]]
        para = [xs[i1], ys[j1], zs[k1]]
        lados = {}
        for d in FACES:
            rotulo = rotulo_da_face(camada_da_caixa(caixa, d)[0], d, ctx)  # homogêneo
            if rotulo is not None:
                lados[d] = rotulo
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
