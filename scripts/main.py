"""Ponto de entrada: abre a janela do gerador. Rode este arquivo para usar o programa."""

import tkinter as tk

from editor import Editor

if __name__ == "__main__":
    raiz = tk.Tk()
    Editor(raiz)
    raiz.mainloop()
