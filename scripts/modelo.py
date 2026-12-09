"""Monta o model completo: base (com recessos) e relevo positivo de cada face."""

from config import (
    FACES,
    FRACAO_MIN_BASE,
    NOMES_FACE,
    ORDEM_BLOCKBENCH,
    PARENT_MODELO,
    PASSO_RECESSO,
    PREFIXO_TEXTURA,
    SALTO_MIN_BASE,
)
from recesso import caixa_do_recesso, decompor_base, elemento_base
from relevo import caixa_do_relevo, elemento_relevo
from retangulos import agrupar_retangulos
from utilidades import parte_negativa, parte_positiva, texturas_usadas


def volume_da_caixa(de, para):
    return (para[0] - de[0]) * (para[1] - de[1]) * (para[2] - de[2])


def quantas_na_base(base):
    """Quantas das maiores caixas vão para "Base". Procura a maior queda de volume entre
    caixas seguidas (ignorando as minúsculas) e corta ali. Sem queda clara, só a maior.
    """
    vols = [
        volume_da_caixa(d, p) for d, p, _ in base
    ]  # base já ordenada, da maior para a menor
    corte, melhor = 1, 0.0
    for i in range(len(vols) - 1):
        if vols[i] < FRACAO_MIN_BASE * vols[0]:
            break
        salto = vols[i] / vols[i + 1] if vols[i + 1] > 0 else float("inf")
        if salto > melhor:
            melhor, corte = salto, i + 1
    return corte if melhor >= SALTO_MIN_BASE else 1


def gerar_elementos(faces, texturas, nomes, tex_de_face):
    """Devolve (elementos, pastas). Base em caixas (com recessos vazios) e relevo positivo por face."""
    recessos = []
    for f in FACES:
        grade = texturas[faces[f]]["relevo"]
        for u0, v0, u1, v1, d in agrupar_retangulos(
            parte_negativa(grade, PASSO_RECESSO)
        ):
            de, para = caixa_do_recesso(f, u0, v0, u1, v1, d)
            recessos.append((de, para, f))

    if recessos:
        base = decompor_base(recessos)
    else:
        base = [([0, 0, 0], [16, 16, 16], {d: ("out", d) for d in FACES})]

        base.sort(key=lambda b: volume_da_caixa(b[0], b[1]), reverse=True)
    n_principal = quantas_na_base(base)
    elementos, pastas = [], {"Base": [], "Base2": []}
    for i, (de, para, lados) in enumerate(base, start=1):
        if i <= n_principal:
            grupo, nome = "Base", f"base_{i:03d}"
        else:
            grupo, nome = "Base2", f"base2_{i - n_principal:03d}"
        elementos.append(elemento_base(nome, de, para, lados, tex_de_face))
        pastas[grupo].append(nome)

    for f in FACES:
        pasta = pastas.setdefault(NOMES_FACE[f], [])
        grade = parte_positiva(texturas[faces[f]]["relevo"])
        for i, (u0, v0, u1, v1, h) in enumerate(agrupar_retangulos(grade), start=1):
            nome = f"{NOMES_FACE[f].lower()}_{i:03d}"
            de, para = caixa_do_relevo(f, u0, v0, u1, v1, h)
            elementos.append(
                elemento_relevo(
                    f, de, para, tex_de_face[f], (u0, v0, u1, v1), nome, grade
                )
            )
            pasta.append(nome)
    return elementos, pastas


def gerar_modelo(faces, texturas, nomes):
    usados = texturas_usadas(faces)
    indices = {chave: str(i) for i, chave in enumerate(usados)}
    tex_de_face = {f: f"#{indices[faces[f]]}" for f in FACES}
    elementos, pastas = gerar_elementos(faces, texturas, nomes, tex_de_face)
    for el in elementos:
        el["faces"] = {d: el["faces"][d] for d in ORDEM_BLOCKBENCH if d in el["faces"]}

    # posição de cada elemento no array "elements", que é como o Blockbench referencia
    posicao = {el["name"]: i for i, el in enumerate(elementos)}

    grupos = []
    for pasta, nomes_dos_elementos in pastas.items():
        filhos = [posicao[n] for n in nomes_dos_elementos]
        if filhos:  # faces sem relevo não viram grupo
            grupos.append(
                {
                    "name": pasta,
                    "origin": [8, 8, 8],
                    "scope": 0,
                    "color": 0,
                    "children": filhos,
                }
            )

    modelo = {"parent": PARENT_MODELO, "credit": "Made with Blockbench", "textures": {}}
    for chave in usados:
        modelo["textures"][indices[chave]] = PREFIXO_TEXTURA + nomes[chave]
    modelo["textures"]["particle"] = "#0"
    modelo["elements"] = elementos
    modelo["groups"] = grupos
    return modelo
