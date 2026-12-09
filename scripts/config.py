"""Constantes do gerador. Valores como resolução, escala e limite do relevo ficam aqui."""

TAMANHO = 16  # resolução da textura (16x16)
ESCALA = 24  # tamanho de cada pixel na tela (16 * 24 = 384 px)
RELEVO_MAX = 1.5  # relevo máximo em px (1 bloco = 16 px), para fora e para dentro
PASSO_RELEVO = 0.05  # resolução do slider
DESFAZER_MAX = 50  # quantas ações ficam guardadas para desfazer
EPS_BORDA = 0.02  # afastamento (em px) das bordas do relevo que tocam a borda do bloco
SALTO_MIN_BASE = (
    2.0  # queda mínima de volume entre duas caixas seguidas para separar Base de Base2
)
FRACAO_MIN_BASE = (
    0.01  # só considera cortes entre caixas com pelo menos 1% do volume da maior
)
PASSO_RECESSO = None  # ex.: 0.1 arredonda a profundidade dos recessos para múltiplos de 0,1 (menos peças)
TOLERANCIA_ROTULO_MISTO = 0.02  # fração máxima da área visível de uma face que pode ter rótulo diferente do dominante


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

# ordem das faces dentro de cada elemento, no estilo do Blockbench
ORDEM_BLOCKBENCH = ["down", "up", "north", "south", "west", "east"]

# vetor para fora da peça em cada face (usado para achar o vizinho de uma célula)
NORMAL = {
    "north": (0, 0, -1),
    "south": (0, 0, 1),
    "west": (-1, 0, 0),
    "east": (1, 0, 0),
    "up": (0, 1, 0),
    "down": (0, -1, 0),
}

# eixo (0 = x, 1 = y, 2 = z) de cada lado da caixa
EIXO_DO_LADO = {"west": 0, "east": 0, "down": 1, "up": 1, "north": 2, "south": 2}

# como cada face projeta a posição 3D na textura (u, v)
PROJECAO = {
    "north": lambda x, y, z: (16 - x, 16 - y),
    "south": lambda x, y, z: (x, 16 - y),
    "west": lambda x, y, z: (z, 16 - y),
    "east": lambda x, y, z: (16 - z, 16 - y),
    "up": lambda x, y, z: (x, z),
    "down": lambda x, y, z: (x, 16 - z),
}

PREFIXO_TEXTURA = "minecraft:block/"
PARENT_MODELO = "model_templates:block/bases/block"
