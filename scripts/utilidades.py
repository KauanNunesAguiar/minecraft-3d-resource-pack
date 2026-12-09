"""Funções de apoio: grades de relevo, nomes das texturas e imagens em base64."""

import base64
import io
import re

from PIL import Image

from config import FACES, TAMANHO


def nova_grade():
    return [[0.0] * TAMANHO for _ in range(TAMANHO)]


def texturas_usadas(faces):
    return list(dict.fromkeys(faces[f] for f in FACES))


def nomes_das_texturas(usados, texturas):
    """Nome curto, único, em minúsculas e sem espaços para cada textura usada."""
    nomes, ocupados = {}, set()
    for chave in usados:
        base = re.sub(r"[^a-z0-9_]", "_", texturas[chave]["nome"].lower()) or "textura"
        nome, i = base, 2
        while nome in ocupados:
            nome, i = f"{base}_{i}", i + 1
        ocupados.add(nome)
        nomes[chave] = nome
    return nomes


def png_em_base64(imagem):
    buffer = io.BytesIO()
    imagem.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def png_de_base64(texto):
    return Image.open(io.BytesIO(base64.b64decode(texto))).convert("RGBA")


def altura_em(grade, x, z):
    """Valor da grade em (x, z). Fora da textura conta como 0."""
    if 0 <= x < TAMANHO and 0 <= z < TAMANHO:
        return grade[z][x]
    return 0.0


def parte_positiva(grade):
    return [[h if h > 0 else 0.0 for h in linha] for linha in grade]


def parte_negativa(grade, passo=None):
    """Profundidades dos recessos, sempre positivas (0 = sem recesso).
    Com passo, cada profundidade é arredondada para múltiplo do passo (mínimo 1 passo).
    """

    def profundidade(h):
        if h >= 0:
            return 0.0
        d = -h
        if passo:
            d = max(passo, round(d / passo) * passo)
        return round(d, 4)

    return [[profundidade(h) for h in linha] for linha in grade]


def tem_relevo(relevo):
    return any(h != 0 for linha in relevo for h in linha)
