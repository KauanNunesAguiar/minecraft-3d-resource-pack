"""Interface: a classe Editor cuida da janela, dos cliques e do JSON."""

import json
import os
import tkinter as tk
from tkinter import filedialog, messagebox

from PIL import Image, ImageTk

from config import (
    DESFAZER_MAX,
    ESCALA,
    FACES,
    NOMES_FACE,
    PADRAO,
    PASSO_RELEVO,
    RELEVO_MAX,
    TAMANHO,
)
from ferramentas import (
    alvos_do_balde,
    espelhar,
    girar,
    inverter,
    preencher,
    preencher_retangulo,
)
from janelas import escolher_faces
from modelo import gerar_modelo
from utilidades import (
    nomes_das_texturas,
    nova_grade,
    png_de_base64,
    png_em_base64,
    tem_relevo,
    texturas_usadas,
)
from visualizador import JanelaVisualizacao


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
        self._inicio = None  # início do retângulo, enquanto o botão está pressionado
        self._valor_traco = 0.0  # valor usado no traço atual (esquerdo ou direito)
        self._janela_3d = None
        self.face_atual = tk.StringVar(value="north")
        self.ferramenta = tk.StringVar(value="pincel")
        self.nivel = tk.DoubleVar(value=0.5)
        self.nome = tk.StringVar(value="bloco")
        self.esconder = tk.BooleanVar(value=False)

        self._montar_barra()
        self._montar_seletor()
        self._montar_tela()
        self._montar_ferramentas()
        self._montar_acoes()
        self._montar_valores()
        self._montar_atalhos()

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

    # ----- montagem da interface -----

    def _montar_barra(self):
        barra = tk.Frame(self.raiz)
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

    def _montar_seletor(self):
        seletor = tk.Frame(self.raiz)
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

        linha_textura = tk.Frame(self.raiz)
        linha_textura.pack(fill="x", padx=8, pady=(4, 0))
        self.lbl_textura = tk.Label(linha_textura, anchor="w")
        self.lbl_textura.pack(side="left", fill="x", expand=True)
        tk.Checkbutton(
            linha_textura,
            text="Esconder textura (ver só o relevo)",
            variable=self.esconder,
            command=self._atualizar,
        ).pack(side="right")

    def _montar_tela(self):
        tamanho_tela = TAMANHO * ESCALA
        self.canvas = tk.Canvas(
            self.raiz,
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
        self.raiz.bind_all("<Control-z>", lambda e: self.desfazer())
        self.raiz.bind_all("<Command-z>", lambda e: self.desfazer())

    def _montar_ferramentas(self):
        ferramentas = tk.Frame(self.raiz)
        ferramentas.pack(fill="x", padx=8)
        tk.Label(ferramentas, text="Ferramenta:").pack(side="left")
        for valor, texto in [
            ("pincel", "Pincel (P)"),
            ("retangulo", "Retângulo (R)"),
            ("balde_cor", "Balde, mesma cor (B)"),
            ("balde_area", "Balde, área conectada (A)"),
            ("pipeta", "Pipeta, pega o relevo (I)"),
        ]:
            tk.Radiobutton(
                ferramentas,
                text=texto,
                value=valor,
                variable=self.ferramenta,
                indicatoron=False,
            ).pack(side="left", padx=2)

    def _montar_acoes(self):
        linha1 = tk.Frame(self.raiz)
        linha1.pack(fill="x", padx=8, pady=(4, 0))
        tk.Button(linha1, text="Desfazer (Ctrl+Z)", command=self.desfazer).pack(
            side="left"
        )
        tk.Button(linha1, text="Preencher com o nível", command=self._preencher).pack(
            side="left", padx=4
        )
        tk.Button(linha1, text="Limpar relevo", command=self._limpar).pack(side="left")
        tk.Button(linha1, text="Inverter (+/-)", command=self._inverter).pack(
            side="left", padx=4
        )

        linha2 = tk.Frame(self.raiz)
        linha2.pack(fill="x", padx=8, pady=(0, 4))
        tk.Button(
            linha2,
            text="Espelhar H (textura e relevo)",
            command=lambda: self._espelhar(True),
        ).pack(side="left")
        tk.Button(
            linha2,
            text="Espelhar V (textura e relevo)",
            command=lambda: self._espelhar(False),
        ).pack(side="left", padx=4)
        tk.Button(linha2, text="Girar 90°", command=self._girar).pack(side="left")
        tk.Button(linha2, text="Prévia de elementos", command=self._previa).pack(
            side="left", padx=4
        )
        tk.Button(linha2, text="Visualizar 3D", command=self._visualizar_3d).pack(
            side="left"
        )

    def _montar_valores(self):
        linha = tk.Frame(self.raiz)
        linha.pack(fill="x", padx=8, pady=(0, 4))
        tk.Label(linha, text="Valores rápidos (px):").pack(side="left")
        for valor in (-1.5, -1.0, -0.5, -0.25, 0.25, 0.5, 1.0, 1.5):
            tk.Button(
                linha, text=f"{valor:+g}", command=lambda v=valor: self.nivel.set(v)
            ).pack(side="left", padx=2)

    def _montar_atalhos(self):
        atalhos = {
            "p": "pincel",
            "r": "retangulo",
            "b": "balde_cor",
            "a": "balde_area",
            "i": "pipeta",
        }

        def trocar(evento, valor):
            if isinstance(evento.widget, tk.Entry):  # não atrapalha ao digitar o nome
                return
            self.ferramenta.set(valor)

        for tecla, valor in atalhos.items():
            for variante in {tecla, tecla.upper()}:  # minúscula e maiúscula (Caps Lock)
                self.raiz.bind_all(f"<Key-{variante}>", lambda e, v=valor: trocar(e, v))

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
        x, z = evento.x // ESCALA, evento.y // ESCALA
        if not (0 <= x < TAMANHO and 0 <= z < TAMANHO):
            return
        ferramenta = self.ferramenta.get()
        if ferramenta == "pipeta":  # pega o relevo do pixel, sem pintar
            self.nivel.set(round(self._relevo_atual()[z][x], 2))
            return
        self._pendente = self._capturar()
        self._valor_traco = valor
        if ferramenta == "retangulo":
            self._inicio = (x, z)  # o retângulo é pintado quando o botão solta
            return
        self._pintar(evento, valor)

    def _arrastou(self, evento, valor):
        if (
            self.ferramenta.get() == "pincel"
        ):  # balde, pipeta e retângulo agem só no clique
            self._pintar(evento, valor)

    def _soltou(self, evento):
        if self._inicio is not None:
            x = min(max(evento.x // ESCALA, 0), TAMANHO - 1)
            z = min(max(evento.y // ESCALA, 0), TAMANHO - 1)
            x0, z0 = self._inicio
            mudou = preencher_retangulo(
                self._relevo_atual(), x0, z0, x, z, self._valor_traco
            )
            if mudou and self._pendente is not None:
                self._empilhar(self._pendente)
            self._inicio = None
            self._atualizar()
        self._pendente = None

    def _pintar(self, evento, valor):
        x, z = evento.x // ESCALA, evento.y // ESCALA
        if not (0 <= x < TAMANHO and 0 <= z < TAMANHO):
            return
        ferramenta = self.ferramenta.get()
        if ferramenta == "pincel":
            alvos = [(x, z)]
        else:
            alvos = alvos_do_balde(
                self._textura_atual()["imagem"],
                x,
                z,
                contiguo=ferramenta == "balde_area",
            )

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

    def _mostrar_info(self, evento):
        x, z = evento.x // ESCALA, evento.y // ESCALA
        if 0 <= x < TAMANHO and 0 <= z < TAMANHO:
            h = self._relevo_atual()[z][x]
            cor = self._textura_atual()["imagem"].getpixel((x, z))
            self.info.config(text=f"Pixel ({x}, {z}) — relevo: {h:.2f} px — cor: {cor}")

    # ----- ferramentas de edição -----

    def _preencher(self):
        self._salvar_estado()
        preencher(self._relevo_atual(), round(self.nivel.get(), 2))
        self._atualizar()

    def _limpar(self):
        self._salvar_estado()
        self._textura_atual()["relevo"] = nova_grade()
        self._atualizar()

    def _inverter(self):
        self._salvar_estado()
        inverter(self._relevo_atual())
        self._atualizar()

    def _espelhar(self, horizontal):
        self._salvar_estado()
        textura = self._textura_atual()
        textura["relevo"], textura["imagem"] = espelhar(
            textura["relevo"], textura["imagem"], horizontal
        )
        self._atualizar()

    def _girar(self):
        self._salvar_estado()
        textura = self._textura_atual()
        textura["relevo"], textura["imagem"] = girar(
            textura["relevo"], textura["imagem"]
        )
        self._atualizar()

    def _previa(self):
        usados = texturas_usadas(self.faces)
        nomes = nomes_das_texturas(usados, self.texturas)
        modelo = gerar_modelo(self.faces, self.texturas, nomes)
        linhas = [f"{g['name']}: {len(g['children'])}" for g in modelo["groups"]]
        messagebox.showinfo(
            "Prévia de elementos",
            f"Total: {len(modelo['elements'])} elementos\n\n" + "\n".join(linhas),
        )

    def _obter_modelo_3d(self):
        usados = texturas_usadas(self.faces)
        nomes = nomes_das_texturas(usados, self.texturas)
        modelo = gerar_modelo(self.faces, self.texturas, nomes)
        imagens = [
            self.texturas[c]["imagem"] for c in usados
        ]  # mesma ordem dos índices "#0", "#1"...
        return modelo, imagens

    def _visualizar_3d(self):
        self._janela_3d = JanelaVisualizacao(self.raiz, self._obter_modelo_3d)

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
