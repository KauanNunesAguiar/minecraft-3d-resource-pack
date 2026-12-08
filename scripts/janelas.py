"""Janelas auxiliares do programa."""

import tkinter as tk

from config import FACES, NOMES_FACE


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
