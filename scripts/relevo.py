"""Relevo positivo (para fora): placas finas que saem de cada face da peça."""

from config import EIXO_DO_LADO, FACES, OPOSTA, PROJECAO, EPS_BORDA
from geometria import arredonda, pontos_da_face
from utilidades import altura_em


def caixa_do_relevo(face, u0, v0, u1, v1, h):
    """Caixa que sai da face: começa dentro do cubo (0) e vai até h px para fora."""
    if face == "north":
        return [16 - u1, 16 - v1, -h], [16 - u0, 16 - v0, 0]
    if face == "south":
        return [u0, 16 - v1, 16], [u1, 16 - v0, 16 + h]
    if face == "west":
        return [-h, 16 - v1, u0], [0, 16 - v0, u1]
    if face == "east":
        return [16, 16 - v1, 16 - u1], [16 + h, 16 - v0, 16 - u0]
    if face == "up":
        return [u0, 16, v0], [u1, 16 + h, v1]
    return [u0, -h, 16 - v1], [u1, 0, 16 - v0]  # down


def uv_do_lado(face, lado, de, para, regiao):
    """UV de uma face da caixa. A face de fora usa o retângulo pintado;
    as laterais usam só a borda desse retângulo (1 px de largura)."""
    u0, v0, u1, v1 = regiao
    pontos = [PROJECAO[face](*p) for p in pontos_da_face(lado, de, para)]
    us = [p[0] for p in pontos]
    vs = [p[1] for p in pontos]
    ulo, uhi, vlo, vhi = min(us), max(us), min(vs), max(vs)
    if uhi == ulo:  # lateral perpendicular ao eixo u
        ulo, uhi = (u0, u0 + 1) if ulo == u0 else (u1 - 1, u1)
    if vhi == vlo:  # lateral perpendicular ao eixo v
        vlo, vhi = (v0, v0 + 1) if vlo == v0 else (v1 - 1, v1)
    return [ulo, vlo, uhi, vhi]


def vizinhos_do_lado(face, lado, de, para, regiao):
    """Pixels da textura que ficam do outro lado de uma parede lateral da caixa."""
    u0, v0, u1, v1 = regiao
    pontos = [PROJECAO[face](*p) for p in pontos_da_face(lado, de, para)]
    us = [p[0] for p in pontos]
    vs = [p[1] for p in pontos]
    if max(us) - min(us) < 1e-9:  # parede em u constante
        c = us[0]
        coluna = c - 1 if abs(c - u0) < 1e-9 else c
        return [(coluna, v) for v in range(v0, v1)]
    linha = vs[0] - 1 if abs(vs[0] - v0) < 1e-9 else vs[0]  # parede em v constante
    return [(u, linha) for u in range(u0, u1)]


def _afasta_bordas(de, para, face):
    """Recua as arestas do relevo que caem nas bordas do bloco, nos eixos paralelos à face.
    Assim a peça não fica no mesmo plano das faces do bloco vizinho, que é o que causa o pisca.
    """
    normal = EIXO_DO_LADO[face]
    novo_de, novo_para = list(de), list(para)
    for eixo in range(3):
        if eixo == normal:  # o eixo que sai do bloco fica como está
            continue
        novo_de[eixo] = min(max(de[eixo], EPS_BORDA), 16 - EPS_BORDA)
        novo_para[eixo] = min(max(para[eixo], EPS_BORDA), 16 - EPS_BORDA)
    return novo_de, novo_para


def elemento_relevo(face, de, para, tex, regiao, nome, grade):
    """Caixa de relevo. Inclui a face encostada no cubo (senão aparece fresta por baixo).
    Não gera paredes laterais que encostam em outro pedaço do mesmo relevo.
    As UVs são calculadas com as coordenadas originais; só as coordenadas emitidas são recuadas.
    """
    h = grade[regiao[1]][regiao[0]]
    saida = {}
    for lado in FACES:
        if lado not in (face, OPOSTA[face]):
            vizinhos = vizinhos_do_lado(face, lado, de, para, regiao)
            if all(altura_em(grade, x, z) == h for x, z in vizinhos):
                continue  # parede interna: fica escondida entre dois pedaços do relevo
        cara = {"uv": uv_do_lado(face, lado, de, para, regiao), "texture": tex}
        if lado == face:  # face de fora: some quando o vizinho é cheio
            cara["cullface"] = face
        saida[lado] = cara
    de_emitido, para_emitido = _afasta_bordas(de, para, face)
    return {
        "name": nome,
        "from": arredonda(de_emitido),
        "to": arredonda(para_emitido),
        "faces": saida,
    }
