"""
Gerador de model JSON para Minecraft (Java Edition) a partir de texturas 16x16.

Instalação: pip install pillow
Uso:        python gerador_model.py

  - Escolha a face nos botões e carregue a textura. Ela pode ser aplicada a várias faces de uma vez.
  - Ferramentas: pincel, balde por cor (toda a textura) e balde por área conectada.
  - Botão esquerdo pinta com o valor do slider (-1.5 a 1.5 px); botão direito apaga (0).
  - Vermelho = relevo para fora da peça | Azul = recesso para dentro
  - Ctrl+Z desfaz a última ação.
  - Importar JSON abre um model salvo por este script (o JSON guarda os dados do gerador).
  - Gerar JSON salva o model e as texturas PNG na mesma pasta.
"""

import base64
import io
import json
import os
import re
import tkinter as tk
from tkinter import filedialog, messagebox

from PIL import Image, ImageTk

TAMANHO = 16  # resolução da textura (16x16)
ESCALA = 24  # tamanho de cada pixel na tela (16 * 24 = 384 px)
RELEVO_MAX = 1.5  # relevo máximo em px (1 bloco = 16 px), para fora e para dentro
PASSO_RELEVO = 0.05  # resolução do slider
DESFAZER_MAX = 50  # quantas ações ficam guardadas para desfazer
FACES = ["north", "south", "west", "east", "up", "down"]
NOMES_FACE = {
    "north": "Norte",
    "south": "Sul",
    "west": "Oeste",
    "east": "Leste",
    "up": "Cima",
    "down": "Baixo",
}
OPOSTA = {
    "north": "south",
    "south": "north",
    "west": "east",
    "east": "west",
    "up": "down",
    "down": "up",
}
PADRAO = "__padrao__"  # textura cinza das faces que ainda não têm textura

# eixo (0 = x, 1 = y, 2 = z) de cada lado da caixa e como cada face projeta a posição 3D na textura (u, v)
EIXO_DO_LADO = {"west": 0, "east": 0, "down": 1, "up": 1, "north": 2, "south": 2}
PROJECAO = {
    "north": lambda x, y, z: (16 - x, 16 - y),
    "south": lambda x, y, z: (x, 16 - y),
    "west": lambda x, y, z: (z, 16 - y),
    "east": lambda x, y, z: (16 - z, 16 - y),
    "up": lambda x, y, z: (x, z),
    "down": lambda x, y, z: (x, 16 - z),
}


# ---------- utilidades ----------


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


def escolher_faces(pai, titulo, marcadas):
    """Janela com uma caixa por face. Devolve a lista de faces escolhidas, ou None se cancelar."""
    janela = tk.Toplevel(pai)
    janela.title(titulo)
    janela.transient(pai)
    variaveis = {}
    corpo = tk.Frame(janela)
    corpo.pack(padx=12, pady=8)
    for f in FACES:
        var = tk.BooleanVar(value=f in marcadas)
        variaveis[f] = var
        tk.Checkbutton(corpo, text=NOMES_FACE[f], variable=var).pack(anchor="w")

    resultado = {"valor": None}

    def confirmar():
        resultado["valor"] = [f for f in FACES if variaveis[f].get()]
        janela.destroy()

    def marcar_todas():
        for var in variaveis.values():
            var.set(True)

    botoes = tk.Frame(janela)
    botoes.pack(fill="x", padx=12, pady=(0, 10))
    tk.Button(botoes, text="Todas", command=marcar_todas).pack(side="left")
    tk.Button(botoes, text="Cancelar", command=janela.destroy).pack(side="right")
    tk.Button(botoes, text="OK", command=confirmar).pack(side="right", padx=4)
    pai.wait_window(janela)
    return resultado["valor"]


def agrupar_retangulos(alturas):
    """Junta pixels vizinhos com a mesma altura em retângulos."""
    visitado = [[False] * TAMANHO for _ in range(TAMANHO)]
    retangulos = []
    for z in range(TAMANHO):
        for x in range(TAMANHO):
            h = alturas[z][x]
            if h == 0 or visitado[z][x]:
                continue

            # cresce para a direita (eixo X)
            x1 = x
            while (
                x1 + 1 < TAMANHO and not visitado[z][x1 + 1] and alturas[z][x1 + 1] == h
            ):
                x1 += 1

            # cresce para baixo (eixo Z), só se a linha inteira couber
            z1 = z
            while z1 + 1 < TAMANHO and all(
                not visitado[z1 + 1][i] and alturas[z1 + 1][i] == h
                for i in range(x, x1 + 1)
            ):
                z1 += 1

            for zz in range(z, z1 + 1):
                for xx in range(x, x1 + 1):
                    visitado[zz][xx] = True

            retangulos.append((x, z, x1 + 1, z1 + 1, h))
    return retangulos


# ---------- relevo negativo (recesso) ----------

NORMAL = {
    "north": (0, 0, -1),
    "south": (0, 0, 1),
    "west": (-1, 0, 0),
    "east": (1, 0, 0),
    "up": (0, 1, 0),
    "down": (0, -1, 0),
}
ORDEM_BLOCKBENCH = ["down", "up", "north", "south", "west", "east"]


def parte_positiva(grade):
    return [[h if h > 0 else 0.0 for h in linha] for linha in grade]


def parte_negativa(grade):
    """Profundidades dos recessos, sempre positivas (0 = sem recesso)."""
    return [[-h if h < 0 else 0.0 for h in linha] for linha in grade]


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
    """Grade de cortes (linhas de 1 px e profundidades dos recessos).
    Devolve também, para cada célula vazia, as faces de recesso que a ocupam."""
    eixos = [set(range(17)) for _ in range(3)]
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
    """Cada face da caixa pode ter só um tipo de textura visível."""
    for d in FACES:
        rotulos = {
            r
            for r in (rotulo_da_face(c, d, ctx) for c in camada_da_caixa(caixa, d))
            if r is not None
        }
        if len(rotulos) > 1:
            return False
    return True


def decompor_base(recessos):
    """Corta o cubo cheio em caixas, deixando os recessos vazios."""
    xs, ys, zs, fontes = preparar_celulas(recessos)
    nx, ny, nz = len(xs) - 1, len(ys) - 1, len(zs) - 1
    ctx = {"nx": nx, "ny": ny, "nz": nz, "fontes": fontes}
    livres = {
        (i, j, k)
        for i in range(nx)
        for j in range(ny)
        for k in range(nz)
        if (i, j, k) not in fontes
    }

    caixas = []
    for k in range(nz):
        for j in range(ny):
            for i in range(nx):
                if (i, j, k) not in livres:
                    continue
                caixa = [i, i + 1, j, j + 1, k, k + 1]
                crescendo = True
                while crescendo:
                    crescendo = False
                    for eixo, maximo in ((0, nx), (1, ny), (2, nz)):
                        nova = list(caixa)
                        nova[2 * eixo + 1] += 1
                        if nova[2 * eixo + 1] > maximo:
                            continue
                        if all(c in livres for c in celulas(nova)) and caixa_valida(
                            nova, ctx
                        ):
                            caixa = nova
                            crescendo = True
                livres.difference_update(celulas(caixa))
                caixas.append(caixa)

    saida = []
    for caixa in caixas:
        i0, i1, j0, j1, k0, k1 = caixa
        de = [xs[i0], ys[j0], zs[k0]]
        para = [xs[i1], ys[j1], zs[k1]]
        lados = {}
        for d in FACES:
            for c in camada_da_caixa(caixa, d):
                r = rotulo_da_face(c, d, ctx)
                if r is not None:
                    lados[d] = r
                    break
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


# ---------- relevo positivo (para fora) ----------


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


def arredonda(valores):
    return [round(v, 4) for v in valores]


def elemento_relevo(face, de, para, tex, regiao, nome):
    saida = {}
    for lado in FACES:
        if lado == OPOSTA[face]:  # encostada no cubo, não aparece
            continue
        cara = {"uv": uv_do_lado(face, lado, de, para, regiao), "texture": tex}
        if lado == face:  # face de fora: some quando o vizinho é cheio
            cara["cullface"] = face
        saida[lado] = cara
    return {"name": nome, "from": arredonda(de), "to": arredonda(para), "faces": saida}


# ---------- geração do model ----------


def tem_relevo(relevo):
    return any(h != 0 for linha in relevo for h in linha)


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
                elemento_relevo(f, de, para, tex_de_face[f], (u0, v0, u1, v1), nome)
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

    modelo = {"credit": "Made with Blockbench", "textures": {}}
    for chave in usados:
        modelo["textures"][indices[chave]] = f"block/{nomes[chave]}"
    modelo["textures"]["particle"] = "#0"
    modelo["elements"] = elementos
    modelo["groups"] = grupos
    return modelo


# ---------- interface ----------


class Editor:
    def __init__(self, raiz):
        self.raiz = raiz
        raiz.title("Gerador de model JSON - Minecraft")

        # cada textura guarda a imagem e o relevo; faces com a mesma textura compartilham o relevo
        self.texturas = {
            PADRAO: {
                "nome": "padrao",
                "imagem": Image.new("RGBA", (TAMANHO, TAMANHO), (120, 120, 120, 255)),
                "relevo": nova_grade(),
            }
        }
        self.faces = {f: PADRAO for f in FACES}  # face -> chave da textura
        self.historico = []  # ações anteriores, para desfazer
        self._pendente = None  # estado guardado no início de um traço de pincel/balde
        self.face_atual = tk.StringVar(value="north")
        self.ferramenta = tk.StringVar(value="pincel")
        self.nivel = tk.DoubleVar(value=0.5)
        self.nome = tk.StringVar(value="bloco")
        self.esconder = tk.BooleanVar(value=False)

        barra = tk.Frame(raiz)
        barra.pack(fill="x", padx=8, pady=(8, 4))
        tk.Button(barra, text="Textura desta face...", command=self.abrir).pack(
            side="left"
        )
        tk.Button(
            barra, text="Copiar textura para faces...", command=self.copiar_para_faces
        ).pack(side="left", padx=4)
        tk.Button(barra, text="Importar JSON...", command=self.importar_json).pack(
            side="left"
        )
        tk.Button(barra, text="Gerar JSON...", command=self.gerar).pack(
            side="left", padx=4
        )
        tk.Label(barra, text="Nome:").pack(side="left", padx=(12, 2))
        tk.Entry(barra, textvariable=self.nome, width=14).pack(side="left")

        seletor = tk.Frame(raiz)
        seletor.pack(fill="x", padx=8)
        for f in FACES:
            tk.Radiobutton(
                seletor,
                text=NOMES_FACE[f],
                value=f,
                variable=self.face_atual,
                command=self._atualizar,
                indicatoron=False,
            ).pack(side="left", padx=2)

        linha_textura = tk.Frame(raiz)
        linha_textura.pack(fill="x", padx=8, pady=(4, 0))
        self.lbl_textura = tk.Label(linha_textura, anchor="w")
        self.lbl_textura.pack(side="left", fill="x", expand=True)
        tk.Checkbutton(
            linha_textura,
            text="Esconder textura (ver só o relevo)",
            variable=self.esconder,
            command=self._atualizar,
        ).pack(side="right")

        tamanho_tela = TAMANHO * ESCALA
        self.canvas = tk.Canvas(
            raiz,
            width=tamanho_tela,
            height=tamanho_tela,
            highlightthickness=0,
            bg="#222",
        )
        self.canvas.pack(padx=8, pady=4)
        self.imagem_id = self.canvas.create_image(0, 0, anchor="nw")
        for i in range(1, TAMANHO):  # grade para facilitar a pintura
            self.canvas.create_line(
                i * ESCALA, 0, i * ESCALA, tamanho_tela, fill="#555"
            )
            self.canvas.create_line(
                0, i * ESCALA, tamanho_tela, i * ESCALA, fill="#555"
            )

        self.canvas.bind(
            "<Button-1>", lambda e: self._pressionou(e, round(self.nivel.get(), 2))
        )
        self.canvas.bind(
            "<B1-Motion>", lambda e: self._arrastou(e, round(self.nivel.get(), 2))
        )
        self.canvas.bind("<ButtonRelease-1>", self._soltou)
        self.canvas.bind("<Button-3>", lambda e: self._pressionou(e, 0.0))
        self.canvas.bind("<B3-Motion>", lambda e: self._arrastou(e, 0.0))
        self.canvas.bind("<ButtonRelease-3>", self._soltou)
        self.canvas.bind("<Motion>", self._mostrar_info)
        raiz.bind_all("<Control-z>", lambda e: self.desfazer())
        raiz.bind_all("<Command-z>", lambda e: self.desfazer())

        ferramentas = tk.Frame(raiz)
        ferramentas.pack(fill="x", padx=8)
        tk.Label(ferramentas, text="Ferramenta:").pack(side="left")
        for valor, texto in [
            ("pincel", "Pincel"),
            ("balde_cor", "Balde (mesma cor, toda a textura)"),
            ("balde_area", "Balde (mesma cor, área conectada)"),
        ]:
            tk.Radiobutton(
                ferramentas,
                text=texto,
                value=valor,
                variable=self.ferramenta,
                indicatoron=False,
            ).pack(side="left", padx=2)

        acoes = tk.Frame(raiz)
        acoes.pack(fill="x", padx=8, pady=4)
        tk.Button(acoes, text="Desfazer (Ctrl+Z)", command=self.desfazer).pack(
            side="left"
        )
        tk.Button(acoes, text="Preencher com o nível", command=self._preencher).pack(
            side="left", padx=4
        )
        tk.Button(acoes, text="Limpar relevo", command=self._limpar).pack(side="left")
        tk.Button(acoes, text="Inverter (+/-)", command=self._inverter).pack(
            side="left", padx=4
        )
        tk.Button(
            acoes,
            text="Espelhar H (textura e relevo)",
            command=lambda: self._espelhar(True),
        ).pack(side="left")
        tk.Button(
            acoes,
            text="Espelhar V (textura e relevo)",
            command=lambda: self._espelhar(False),
        ).pack(side="left", padx=4)

        tk.Scale(
            raiz,
            from_=-RELEVO_MAX,
            to=RELEVO_MAX,
            resolution=PASSO_RELEVO,
            orient="horizontal",
            variable=self.nivel,
            label="Relevo em px: positivo sai da peça (vermelho), negativo entra (azul)",
        ).pack(fill="x", padx=8)
        self.info = tk.Label(
            raiz, text="Abra uma textura 16x16 ou comece a pintar", anchor="w"
        )
        self.info.pack(fill="x", padx=8, pady=(4, 8))

        self._atualizar()

    # ----- acesso à textura atual -----

    def _textura_atual(self):
        return self.texturas[self.faces[self.face_atual.get()]]

    def _relevo_atual(self):
        return self._textura_atual()["relevo"]

    # ----- desfazer -----

    def _capturar(self):
        return {
            "faces": dict(self.faces),
            "texturas": {
                k: {
                    "nome": t["nome"],
                    "imagem": t["imagem"].copy(),
                    "relevo": [linha[:] for linha in t["relevo"]],
                }
                for k, t in self.texturas.items()
            },
        }

    def _empilhar(self, estado):
        self.historico.append(estado)
        del self.historico[:-DESFAZER_MAX]

    def _salvar_estado(self):
        self._empilhar(self._capturar())

    def desfazer(self):
        if not self.historico:
            return
        estado = self.historico.pop()
        self.faces = estado["faces"]
        self.texturas = estado["texturas"]
        self._pendente = None
        self._atualizar()

    # ----- tela -----

    def _atualizar(self):
        chave = self.faces[self.face_atual.get()]
        textura = self.texturas[chave]
        usada_em = [NOMES_FACE[f] for f in FACES if self.faces[f] == chave]
        self.lbl_textura.config(
            text=f"Textura: {textura['nome']}   |   usada em: {', '.join(usada_em)}"
        )

        if self.esconder.get():
            base = Image.new("RGBA", (TAMANHO, TAMANHO), (200, 200, 200, 255))
        else:
            base = textura["imagem"]

        camada = Image.new("RGBA", (TAMANHO, TAMANHO), (0, 0, 0, 0))
        for z in range(TAMANHO):
            for x in range(TAMANHO):
                h = textura["relevo"][z][x]
                if h != 0:
                    t = min(abs(h) / RELEVO_MAX, 1)
                    cor = (
                        (255, 0, 0) if h > 0 else (0, 160, 255)
                    )  # vermelho sai, azul entra
                    camada.putpixel((x, z), (*cor, int(80 + 175 * t)))
        imagem = Image.alpha_composite(base, camada)
        imagem = imagem.resize((TAMANHO * ESCALA, TAMANHO * ESCALA), Image.NEAREST)
        self.foto = ImageTk.PhotoImage(imagem)
        self.canvas.itemconfig(self.imagem_id, image=self.foto)

    def _pressionou(self, evento, valor):
        self._pendente = self._capturar()
        self._pintar(evento, valor)

    def _arrastou(self, evento, valor):
        if self.ferramenta.get() == "pincel":  # balde só age no clique
            self._pintar(evento, valor)

    def _soltou(self, evento):
        self._pendente = None

    def _pintar(self, evento, valor):
        x, z = evento.x // ESCALA, evento.y // ESCALA
        if not (0 <= x < TAMANHO and 0 <= z < TAMANHO):
            return
        ferramenta = self.ferramenta.get()
        if ferramenta == "pincel":
            alvos = [(x, z)]
        else:
            alvos = self._alvos_do_balde(x, z, contiguo=ferramenta == "balde_area")

        relevo = self._relevo_atual()
        alterados = [(a, b) for a, b in alvos if relevo[b][a] != valor]
        if not alterados:
            return
        if (
            self._pendente is not None
        ):  # primeira mudança do traço: guarda para desfazer
            self._empilhar(self._pendente)
            self._pendente = None
        for a, b in alterados:
            relevo[b][a] = valor
        self._atualizar()

    def _alvos_do_balde(self, x, z, contiguo):
        """Pixels com a mesma cor do clicado. Contíguo = só os que estão ligados ao clique."""
        pixels = self._textura_atual()["imagem"].load()
        cor = pixels[x, z]
        if not contiguo:
            return [
                (a, b)
                for b in range(TAMANHO)
                for a in range(TAMANHO)
                if pixels[a, b] == cor
            ]
        pilha, visto, saida = [(x, z)], {(x, z)}, []
        while pilha:
            a, b = pilha.pop()
            saida.append((a, b))
            for na, nb in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                if (
                    0 <= na < TAMANHO
                    and 0 <= nb < TAMANHO
                    and (na, nb) not in visto
                    and pixels[na, nb] == cor
                ):
                    visto.add((na, nb))
                    pilha.append((na, nb))
        return saida

    def _mostrar_info(self, evento):
        x, z = evento.x // ESCALA, evento.y // ESCALA
        if 0 <= x < TAMANHO and 0 <= z < TAMANHO:
            h = self._relevo_atual()[z][x]
            cor = self._textura_atual()["imagem"].getpixel((x, z))
            self.info.config(text=f"Pixel ({x}, {z}) — relevo: {h:.2f} px — cor: {cor}")

    # ----- ferramentas de edição -----

    def _preencher(self):
        self._salvar_estado()
        valor = round(self.nivel.get(), 2)
        relevo = self._relevo_atual()
        for z in range(TAMANHO):
            for x in range(TAMANHO):
                relevo[z][x] = valor
        self._atualizar()

    def _limpar(self):
        self._salvar_estado()
        self._textura_atual()["relevo"] = nova_grade()
        self._atualizar()

    def _inverter(self):
        self._salvar_estado()
        relevo = self._relevo_atual()
        for z in range(TAMANHO):
            for x in range(TAMANHO):
                relevo[z][x] = -relevo[z][x]
        self._atualizar()

    def _espelhar(self, horizontal):
        self._salvar_estado()
        textura = self._textura_atual()
        grade = [linha[:] for linha in textura["relevo"]]
        if horizontal:
            textura["relevo"] = [linha[::-1] for linha in grade]
            textura["imagem"] = textura["imagem"].transpose(
                Image.Transpose.FLIP_LEFT_RIGHT
            )
        else:
            textura["relevo"] = grade[::-1]
            textura["imagem"] = textura["imagem"].transpose(
                Image.Transpose.FLIP_TOP_BOTTOM
            )
        self._atualizar()

    # ----- texturas e faces -----

    def abrir(self):
        caminho = filedialog.askopenfilename(
            filetypes=[("PNG", "*.png"), ("Todos os arquivos", "*.*")]
        )
        if not caminho:
            return
        try:
            imagem = Image.open(caminho).convert("RGBA")
        except OSError as erro:
            messagebox.showerror("Erro", f"Não consegui abrir a imagem:\n{erro}")
            return
        if imagem.size != (TAMANHO, TAMANHO):
            messagebox.showerror(
                "Tamanho inválido",
                f"A textura precisa ser {TAMANHO}x{TAMANHO} px. "
                f"A sua tem {imagem.width}x{imagem.height}.",
            )
            return
        escolhidas = escolher_faces(
            self.raiz, "Aplicar a textura em quais faces?", [self.face_atual.get()]
        )
        if not escolhidas:
            return
        self._salvar_estado()
        # se o mesmo arquivo já foi carregado antes, reaproveita o relevo dele
        if caminho not in self.texturas:
            self.texturas[caminho] = {
                "nome": os.path.splitext(os.path.basename(caminho))[0],
                "imagem": imagem,
                "relevo": nova_grade(),
            }
        for f in escolhidas:
            self.faces[f] = caminho
        self._atualizar()

    def copiar_para_faces(self):
        origem = self.faces[self.face_atual.get()]
        escolhidas = escolher_faces(
            self.raiz, "Copiar esta textura para quais faces?", []
        )
        if not escolhidas:
            return
        self._salvar_estado()
        for f in escolhidas:
            self.faces[f] = origem
        self._atualizar()

    # ----- JSON -----

    def _dados_do_gerador(self):
        """Tudo que é preciso para reabrir o projeto: texturas (em PNG), relevo e faces."""
        indices = {chave: str(i) for i, chave in enumerate(self.texturas)}
        return {
            "versao": 1,
            "nome": self.nome.get().strip() or "bloco",
            "faces": {f: indices[self.faces[f]] for f in FACES},
            "texturas": {
                indices[chave]: {
                    "nome": t["nome"],
                    "relevo": t["relevo"],
                    "png": png_em_base64(t["imagem"]),
                }
                for chave, t in self.texturas.items()
            },
        }

    def importar_json(self):
        caminho = filedialog.askopenfilename(
            filetypes=[("JSON", "*.json"), ("Todos os arquivos", "*.*")]
        )
        if not caminho:
            return
        try:
            with open(caminho, encoding="utf-8") as arq:
                dados = json.load(arq)
        except (OSError, json.JSONDecodeError) as erro:
            messagebox.showerror("Erro", f"Não consegui ler o arquivo:\n{erro}")
            return

        g = dados.get("gerador_dados") if isinstance(dados, dict) else None
        if not g:
            messagebox.showerror(
                "Sem dados do gerador",
                "Este JSON não tem os dados do gerador. Importe um JSON salvo por este script "
                "(gerado a partir desta versão). Arquivos antigos ou editados no Blockbench "
                "não servem para importar.",
            )
            return

        try:
            novas, mapa = {}, {}
            for i, (antiga, t) in enumerate(g["texturas"].items()):
                chave = f"__importada_{i}"
                novas[chave] = {
                    "nome": t["nome"],
                    "imagem": png_de_base64(t["png"]),
                    "relevo": [[float(v) for v in linha] for linha in t["relevo"]],
                }
                mapa[antiga] = chave
            faces = {f: mapa[g["faces"][f]] for f in FACES}
            nome = g.get("nome", "bloco")
        except (KeyError, ValueError, TypeError, OSError) as erro:
            messagebox.showerror(
                "Erro", f"Os dados do gerador estão incompletos:\n{erro}"
            )
            return

        self._salvar_estado()
        self.texturas = novas
        self.faces = faces
        self.nome.set(nome)
        self._atualizar()

    def limpar_tudo_nao_usado(self):
        pass

    def gerar(self):
        usados = texturas_usadas(self.faces)
        if not any(tem_relevo(self.texturas[c]["relevo"]) for c in usados):
            messagebox.showwarning(
                "Sem relevo", "Pinte algum relevo antes de gerar o JSON."
            )
            return
        nome = self.nome.get().strip() or "bloco"
        nomes = nomes_das_texturas(usados, self.texturas)
        modelo = gerar_modelo(self.faces, self.texturas, nomes)
        modelo["gerador_dados"] = self._dados_do_gerador()
        caminho = filedialog.asksaveasfilename(
            defaultextension=".json",
            initialfile=f"{nome}.json",
            filetypes=[("JSON", "*.json")],
        )
        if not caminho:
            return
        with open(caminho, "w", encoding="utf-8") as arq:
            json.dump(modelo, arq, indent=2)

        pasta = os.path.dirname(caminho)
        for c in usados:
            self.texturas[c]["imagem"].save(os.path.join(pasta, f"{nomes[c]}.png"))

        arquivos = "\n".join(f"{nomes[c]}.png" for c in usados)
        messagebox.showinfo(
            "Pronto",
            f"Model salvo em:\n{caminho}\n\n"
            f"Texturas salvas na mesma pasta:\n{arquivos}\n\n"
            "Mova os PNG para textures/block/ do pack.",
        )


if __name__ == "__main__":
    raiz = tk.Tk()
    Editor(raiz)
    raiz.mainloop()
