"""Visualização 3D isométrica do model. Desenhada com Pillow, sem dependências extras.

Cada face é projetada com a orientação de textura de fora da peça. A ordem de desenho vai
do fundo para a frente, então recessos muito complexos podem sair com pequenas falhas.
É uma prévia, não um renderizador completo: não tem sombreamento por face nem iluminação.
"""

import math
import tkinter as tk

from PIL import Image, ImageChops, ImageDraw, ImageTk

from config import NORMAL
from geometria import pontos_da_face

TAMANHO_IMG = 500  # lado da imagem renderizada
ESCALA_3D = 12  # pixels por unidade do model (1 bloco = 16 unidades)
CENTRO = 8.0  # centro do bloco nas coordenadas do model
FUNDO = (34, 34, 34, 255)
COS30 = math.cos(math.radians(30))
SEN30 = 0.5

# para cada lado, como a textura é vista de fora:
# R = direção em que u cresce, U = direção "para cima" na textura
BASE_LADO = {
    "north": ((-1, 0, 0), (0, 1, 0)),
    "south": ((1, 0, 0), (0, 1, 0)),
    "west": ((0, 0, 1), (0, 1, 0)),
    "east": ((0, 0, -1), (0, 1, 0)),
    "up": ((1, 0, 0), (0, 0, -1)),
    "down": ((1, 0, 0), (0, 0, 1)),
}


def _rot_vec(v, k):
    """Gira um vetor k vezes 90° em torno do eixo Y."""
    c, s = [(1, 0), (0, 1), (-1, 0), (0, -1)][k % 4]
    return (c * v[0] + s * v[2], v[1], -s * v[0] + c * v[2])


def _rot_pt(p, k):
    """Gira um ponto em torno do centro do bloco."""
    rv = _rot_vec((p[0] - CENTRO, p[1] - CENTRO, p[2] - CENTRO), k)
    return (rv[0] + CENTRO, rv[1] + CENTRO, rv[2] + CENTRO)


def _projeta(p, meio):
    """Projeção isométrica de um ponto 3D para a tela."""
    x, y, z = p[0] - CENTRO, p[1] - CENTRO, p[2] - CENTRO
    sx = (x - z) * COS30 * ESCALA_3D + meio
    sy = ((x + z) * SEN30 - y) * ESCALA_3D + meio
    return sx, sy


def _ordena_cantos(R, U, pontos):
    """Devolve (superior_esq, superior_dir, inferior_dir, inferior_esq), vistos de fora."""
    marcados = [
        (sum(p[i] * R[i] for i in range(3)), sum(p[i] * U[i] for i in range(3)), p)
        for p in pontos
    ]
    marcados.sort(key=lambda t: t[0])
    esquerda = sorted(marcados[:2], key=lambda t: -t[1])
    direita = sorted(marcados[2:], key=lambda t: -t[1])
    return esquerda[0][2], direita[0][2], direita[1][2], esquerda[1][2]


def _desenha_face(canvas, imagem, tela, tex):
    """Cola um pedaço da textura numa face projetada.
    tela e tex são (superior_esq, superior_dir, inferior_dir, inferior_esq)."""
    xs = [p[0] for p in tela]
    ys = [p[1] for p in tela]
    x0, y0 = math.floor(min(xs)), math.floor(min(ys))
    w = max(math.ceil(max(xs)) - x0, 1)
    h = max(math.ceil(max(ys)) - y0, 1)

    A = (tela[0][0] - x0, tela[0][1] - y0)  # superior esquerdo
    B = (tela[1][0] - x0, tela[1][1] - y0)  # superior direito
    C = (tela[3][0] - x0, tela[3][1] - y0)  # inferior esquerdo
    D = (B[0] + C[0] - A[0], B[1] + C[1] - A[1])  # inferior direito

    # inversa da matriz que leva a face da tela para o paralelogramo (A, B, C)
    m00, m01 = B[0] - A[0], C[0] - A[0]
    m10, m11 = B[1] - A[1], C[1] - A[1]
    det = m00 * m11 - m01 * m10
    if abs(det) < 1e-9:
        return
    i00, i01 = m11 / det, -m01 / det
    i10, i11 = -m10 / det, m00 / det

    (tu0, tv0), (tu1, tv1), _, (tu3, tv3) = tex
    n00, n01 = tu1 - tu0, tu3 - tu0
    n10, n11 = tv1 - tv0, tv3 - tv0
    k00 = n00 * i00 + n01 * i10
    k01 = n00 * i01 + n01 * i11
    k10 = n10 * i00 + n11 * i10
    k11 = n10 * i01 + n11 * i11
    c0 = tu0 - (k00 * A[0] + k01 * A[1])
    c1 = tv0 - (k10 * A[0] + k11 * A[1])

    tile = imagem.transform(
        (w, h),
        Image.Transform.AFFINE,
        (k00, k01, c0, k10, k11, c1),
        resample=Image.Resampling.NEAREST,
    )
    mascara = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mascara).polygon([A, B, D, C], fill=255)
    tile.putalpha(ImageChops.multiply(tile.getchannel("A"), mascara))
    canvas.alpha_composite(tile, dest=(x0, y0))


def renderizar(modelo, imagens, rotacao=0):
    """Desenha o model. imagens = lista de PIL RGBA na ordem dos índices de textura ("0", "1", ...).
    rotacao = quantos quartos de volta (0 a 3) em torno do eixo Y."""
    meio = TAMANHO_IMG / 2
    canvas = Image.new("RGBA", (TAMANHO_IMG, TAMANHO_IMG), FUNDO)
    faces = []
    for el in modelo["elements"]:
        de, para = el["from"], el["to"]
        for lado, face in el["faces"].items():
            normal = _rot_vec(NORMAL[lado], rotacao)
            if sum(normal) <= 0:  # de costas para a câmera (câmera em +x, +y, +z)
                continue
            pontos = [_rot_pt(p, rotacao) for p in pontos_da_face(lado, de, para)]
            R, U = _rot_vec(BASE_LADO[lado][0], rotacao), _rot_vec(
                BASE_LADO[lado][1], rotacao
            )
            ul, ur, lr, ll = _ordena_cantos(R, U, pontos)
            centro = [sum(p[i] for p in pontos) / 4 for i in range(3)]
            profundidade = sum(centro) - 3 * CENTRO

            idx = int(face["texture"].lstrip("#"))
            u0, v0, u1, v1 = face["uv"]
            tex = ((u0, v0), (u1, v0), (u1, v1), (u0, v1))
            tela = [_projeta(p, meio) for p in (ul, ur, lr, ll)]
            faces.append((profundidade, tela, imagens[idx], tex))

    faces.sort(key=lambda t: t[0])  # do fundo para a frente
    for _, tela, imagem, tex in faces:
        _desenha_face(canvas, imagem, tela, tex)
    return canvas


class JanelaVisualizacao:
    """Janela com a prévia 3D. obter_modelo() devolve (modelo, lista_de_imagens)."""

    def __init__(self, pai, obter_modelo):
        self.obter_modelo = obter_modelo
        self.rotacao = 0
        self.foto = None
        self.janela = tk.Toplevel(pai)
        self.janela.title("Visualização 3D")
        self.janela.transient(pai)

        self.info = tk.Label(self.janela, anchor="w")
        self.info.pack(fill="x", padx=8, pady=(8, 4))
        self.tela = tk.Label(self.janela, bg="#222")
        self.tela.pack(padx=8)

        botoes = tk.Frame(self.janela)
        botoes.pack(fill="x", padx=8, pady=8)
        tk.Button(botoes, text="Girar ◀", command=lambda: self.girar(-1)).pack(
            side="left"
        )
        tk.Button(botoes, text="Girar ▶", command=lambda: self.girar(1)).pack(
            side="left", padx=4
        )
        tk.Button(botoes, text="Atualizar", command=self.atualizar).pack(side="left")

        self.atualizar()

    def girar(self, passo):
        self.rotacao = (self.rotacao + passo) % 4
        self.atualizar()

    def atualizar(self):
        modelo, imagens = self.obter_modelo()
        imagem = renderizar(modelo, imagens, self.rotacao)
        self.foto = ImageTk.PhotoImage(imagem)
        self.tela.config(image=self.foto)
        self.info.config(
            text=f"{len(modelo['elements'])} elementos  |  rotação: {self.rotacao * 90}°"
        )
