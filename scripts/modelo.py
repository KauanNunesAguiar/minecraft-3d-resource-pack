"""Monta o model completo: base (com recessos) e relevo positivo de cada face."""

from config import FACES, NOMES_FACE, ORDEM_BLOCKBENCH, PARENT_MODELO, PREFIXO_TEXTURA
from recesso import caixa_do_recesso, decompor_base, elemento_base
from relevo import caixa_do_relevo, elemento_relevo
from retangulos import agrupar_retangulos
from utilidades import parte_negativa, parte_positiva, texturas_usadas


def gerar_elementos(faces, texturas, nomes, tex_de_face):
    """Devolve (elementos, pastas). Base em caixas (com recessos vazios) e relevo positivo por face."""
    recessos = []
    for f in FACES:
        grade = texturas[faces[f]]["relevo"]
        for u0, v0, u1, v1, d in agrupar_retangulos(parte_negativa(grade)):
            de, para = caixa_do_recesso(f, u0, v0, u1, v1, d)
            recessos.append((de, para, f))

    if recessos:
        base = decompor_base(recessos)
    else:
        base = [([0, 0, 0], [16, 16, 16], {d: ("out", d) for d in FACES})]

    elementos, pastas = [], {"Base": []}
    for i, (de, para, lados) in enumerate(base, start=1):
        nome = f"base_{i:03d}"
        elementos.append(elemento_base(nome, de, para, lados, tex_de_face))
        pastas["Base"].append(nome)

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
