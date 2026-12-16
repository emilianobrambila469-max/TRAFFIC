"""
TRAFFIC — interfaz gráfica del compilador (Documentación técnica, sección 9.2).

Usa el mismo compilador que la línea de comandos (traffic.compiler) y muestra cada fase en
su propia pestaña:

    Léxico       tabla de tokens, arreglo de tokens, tabla de símbolos y autómata
    Sintáctico   gramática con FIRST/FOLLOW, matriz predictiva, traza de la pila,
                 árbol de derivación y AST
    Semántico    tabla de declaraciones
    Diagnósticos los errores del programa y el catálogo de errores sintácticos

Se abre con doble clic en TRAFFIC.pyw o con:  python -m traffic.gui
"""

import glob
import json
import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from .arbol_layout import acomodar, tamano_total
from .compiler.ast_nodes import BloqueSi, Condicion, Entero, Identificador, Luz, Programa, etiqueta, hijos
from .compiler.derivacion import etiqueta as etiqueta_derivacion
from .compiler.diagnostics import CATALOGO_SINTACTICO, NO_APLICA_SINTACTICO
from .compiler.gramatica import (NO_TERMINALES, PRIMEROS, SIGUIENTES, SIMBOLO, TERMINALES,
                                 TODAS_LAS_PRODUCCIONES, conjunto_texto, texto_celda)
from .compiler.cli import ver_error, ver_lexema, ver_recorrido, ver_valor
from .compiler.lexer import ACEPTACION, ALFABETO, DELTA, NOMBRES_CLASE, NOMBRES_ESTADO, TABLA_TOKENS
from .compiler.tokens import OPERADORES_RELACIONALES, SIMBOLOS_PATRON
from .compiler.pipeline import compilar

PROYECTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EJEMPLOS_DIR = os.path.join(PROYECTO, "ejemplos")

PROGRAMA_INICIAL = "SI autos > 40\n    VERDE 60s\n    AMARILLO 5s\n    ROJO 30s\nFIN\n"
DESCRIPCION_VALIDOS = {
    "obra.trf": "Programa del primer avance",
    "referencia.trf": "Programa de referencia ampliado (sección 6.9)",
    "minimo.trf": "Programa mínimo (anexo A.1)",
    "evento.trf": "Luz fuera de bloque y comentarios (anexo A.1)",
    "hora_pico.trf": "Hora pico: dos bloques con comentarios",
    "complejo.trf": "Programa complejo: luces sueltas y tres bloques",
}


def cargar_ejemplos():
    """Lee los programas de ejemplos/validos y ejemplos/errores: [(grupo, etiqueta, ruta)]."""
    lista = []
    for ruta in sorted(glob.glob(os.path.join(EJEMPLOS_DIR, "validos", "*.trf"))):
        nombre = os.path.basename(ruta)
        lista.append(("Válidos", f"{DESCRIPCION_VALIDOS.get(nombre, nombre)}  ({nombre})", ruta))
    try:
        with open(os.path.join(EJEMPLOS_DIR, "esperados.json"), encoding="utf-8") as f:
            esperados = json.load(f)
    except (OSError, ValueError):
        esperados = {}
    for ruta in sorted(glob.glob(os.path.join(EJEMPLOS_DIR, "errores", "*.trf"))):
        nombre = os.path.basename(ruta)
        datos = esperados.get(nombre, {})
        codigos = sorted({d["codigo"] for d in datos.get("diagnosticos", [])})
        etiqueta_menu = f"{', '.join(codigos)} · {datos.get('descripcion', nombre)}" if codigos else nombre
        lista.append(("Con errores y advertencias", etiqueta_menu, ruta))
    return lista


# Color de cada tipo de token en el editor: (color, negrita)
COLOR_TOKEN = {
    "KW_SI": ("#1d4ed8", True),
    "KW_FIN": ("#1d4ed8", True),
    "KW_VERDE": ("#15803d", True),
    "KW_AMARILLO": ("#b45309", True),
    "KW_ROJO": ("#b91c1c", True),
    "ID": ("#6d28d9", False),
    "ENTERO": ("#c2410c", False),
    "TIEMPO": ("#0f766e", False),
    "CADENA": ("#0369a1", False),
}
COLOR_TOKEN.update({op: ("#be185d", True) for op in sorted(OPERADORES_RELACIONALES)})
GRIS = "#6b7280"
ROJO_ERROR = "#b91c1c"
FONDO_ERROR = "#fee2e2"
NARANJA_SINT = "#c2410c"
FONDO_SINT = "#ffedd5"
MORADO_SEM = "#7e22ce"
FONDO_SEM = "#f3e8ff"
AMBAR_ADV = "#92400e"
FONDO_ADV = "#fef3c7"
# Etiqueta del editor y color de cada clase de diagnóstico
ESTILO_DIAG = {
    "léxica": ("error", ROJO_ERROR),
    "sintáctica": ("error_sint", NARANJA_SINT),
    "semántica": ("error_sem", MORADO_SEM),
    "advertencia": ("advertencia", AMBAR_ADV),
}


def _una_linea(texto: str) -> str:
    """Un comentario sin cerrar puede ocupar varias líneas: en las tablas se muestra en una."""
    una = texto.replace("\r\n", "⏎").replace("\n", "⏎").replace("\r", "⏎")
    return una if len(una) <= 40 else una[:37] + "…"


def clase_diag(d) -> str:
    return "advertencia" if d.es_advertencia else d.fase
RESALTE = "#fde68a"


def fuente_mono():
    familias = set(tkfont.families())
    for f in ("Consolas", "Menlo", "SF Mono", "Cascadia Mono", "DejaVu Sans Mono",
              "Liberation Mono", "Courier New"):
        if f in familias:
            return f
    return "Courier"


class Tooltip:
    """Recuadro flotante para explicar un error al pasar el mouse."""

    def __init__(self, master):
        self.master = master
        self.ventana = None
        self.texto = ""

    def mostrar(self, x, y, texto):
        if self.ventana is not None and self.texto == texto:
            self.ventana.wm_geometry(f"+{x + 14}+{y + 18}")
            return
        self.ocultar()
        self.texto = texto
        self.ventana = tw = tk.Toplevel(self.master)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x + 14}+{y + 18}")
        tk.Label(tw, text=texto, justify="left", background="#111827", foreground="white",
                 padx=10, pady=6, wraplength=420).pack()

    def ocultar(self):
        if self.ventana is not None:
            self.ventana.destroy()
            self.ventana = None


class LienzoArbol(ttk.Frame):
    """Dibuja un árbol (de derivación o AST) con nodos y líneas, como en los libros.

    `estilo(nodo)` devuelve (líneas de texto, forma, relleno, borde, color del texto); la forma
    es "ovalo", "caja" o "texto". Se puede desplazar con las barras, con la rueda del mouse o
    arrastrando el fondo, y acercar o alejar con los botones − y +."""

    def __init__(self, master, al_elegir=None, titulo="Árbol", aparte=True):
        super().__init__(master)
        self.al_elegir = al_elegir
        self.titulo = titulo
        barra = ttk.Frame(self)
        barra.pack(side="top", fill="x", pady=(0, 4))
        ttk.Button(barra, text="−", width=3, command=lambda: self.zoom(-1)).pack(side="left")
        ttk.Button(barra, text="+", width=3, command=lambda: self.zoom(1)).pack(side="left", padx=(2, 2))
        ttk.Button(barra, text="Ajustar", command=self.ajustar_al_ancho).pack(side="left", padx=(0, 2))
        if aparte:
            ttk.Button(barra, text="Ventana grande", command=self.abrir_aparte).pack(side="left", padx=(0, 8))
        ttk.Label(barra, text="Arrastra el fondo para moverte; clic en un nodo para verlo en el programa",
                  foreground=GRIS, wraplength=330, justify="left").pack(side="left")
        marco = ttk.Frame(self)
        marco.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(marco, background="white", highlightthickness=1, highlightbackground="#d1d5db")
        sx = ttk.Scrollbar(marco, orient="horizontal", command=self.canvas.xview)
        sy = ttk.Scrollbar(marco, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=sx.set, yscrollcommand=sy.set)
        sx.pack(side="bottom", fill="x")
        sy.pack(side="right", fill="y")
        self.canvas.pack(fill="both", expand=True)
        self.tam = 10
        self.fuente = tkfont.Font(family="TkDefaultFont", size=self.tam)
        self.fuente_negrita = tkfont.Font(family="TkDefaultFont", size=self.tam, weight="bold")
        self.datos = None
        self._medidas = {}
        self.ajustar = True           # reducir la letra para que el árbol quepa a lo ancho
        self._ancho_visto = 0
        self.ids = {}                 # id del dibujo → nodo
        self.marcos = {}              # nodo → id de su figura
        self.elegido = None
        self.canvas.bind("<ButtonPress-1>", self._presionar)
        self.canvas.bind("<B1-Motion>", lambda e: self.canvas.scan_dragto(e.x, e.y, gain=1))
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.canvas.bind("<Shift-MouseWheel>", lambda e: self.canvas.xview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.canvas.bind("<Button-4>", lambda e: self.canvas.yview_scroll(-1, "units"))
        self.canvas.bind("<Button-5>", lambda e: self.canvas.yview_scroll(1, "units"))
        self.canvas.bind("<Configure>", self._al_cambiar_tamano)

    def _al_cambiar_tamano(self, evento):
        # Al mostrar la pestaña o cambiar el tamaño de la ventana se vuelve a acomodar
        if self.datos and self.ajustar and abs(evento.width - self._ancho_visto) > 20:
            self.after_idle(lambda: self.dibujar(*self.datos))

    def abrir_aparte(self):
        """Abre el mismo árbol en una ventana propia, casi del tamaño de la pantalla."""
        if not self.datos:
            return
        v = tk.Toplevel(self)
        v.title(f"{self.titulo} — TRAFFIC")
        ancho, alto = int(v.winfo_screenwidth() * 0.9), int(v.winfo_screenheight() * 0.85)
        v.geometry(f"{ancho}x{alto}+20+20")
        grande = LienzoArbol(v, self.al_elegir, self.titulo, aparte=False)
        grande.pack(fill="both", expand=True, padx=8, pady=8)
        grande.datos = self.datos              # se dibuja al mostrarse (evento <Configure>)
        self.ventanas = getattr(self, "ventanas", []) + [grande]

    def ajustar_al_ancho(self):
        self.ajustar = True
        self.tam = 10
        if self.datos:
            self.dibujar(*self.datos)

    def zoom(self, paso):
        self.ajustar = False
        self.tam = min(16, max(6, self.tam + paso))
        if self.datos:
            self.dibujar(*self.datos)

    def _ancho_texto(self, texto):
        # Medir texto con tkinter es lento: se guarda lo medido por tamaño de letra
        clave = (self.tam, texto)
        if clave not in self._medidas:
            self._medidas[clave] = self.fuente_negrita.measure(texto)
        return self._medidas[clave]

    def _medir(self, nodo):
        lineas, forma = self.estilo(nodo)[:2]
        ancho = max(self._ancho_texto(l) for l in lineas)
        if ("alto", self.tam) not in self._medidas:
            self._medidas["alto", self.tam] = self.fuente.metrics("linespace")
        alto = self._medidas["alto", self.tam] * len(lineas)
        if forma == "ovalo":
            return (ancho * 1.2 + 22, alto + 16)
        if forma == "caja":
            return (ancho + 18, alto + 12)
        return (ancho + 6, alto + 4)

    def _acomodar(self, raiz, hijos_de):
        self.fuente.configure(size=self.tam)
        self.fuente_negrita.configure(size=self.tam)
        escala = self.tam / 10
        return acomodar(raiz, hijos_de, self._medir, separacion=12 * escala, entre_niveles=30 * escala)

    def dibujar(self, raiz, hijos_de, estilo):
        self.datos = (raiz, hijos_de, estilo)
        self.estilo = estilo
        c = self.canvas
        c.delete("all")
        self.ids, self.marcos, self.elegido = {}, {}, None
        visible = c.winfo_width()
        self._ancho_visto = visible
        if self.ajustar:
            self.tam = 10
        cajas = self._acomodar(raiz, hijos_de)
        # Con «ajustar», se reduce la letra hasta que el árbol quepa a lo ancho (mínimo 7 puntos)
        while self.ajustar and visible > 50 and tamano_total(cajas)[0] > visible and self.tam > 7:
            self.tam -= 1
            cajas = self._acomodar(raiz, hijos_de)
        for caja in cajas.values():                       # primero las líneas, para que queden debajo
            for h in caja.hijos:
                c.create_line(caja.x, caja.y + caja.alto / 2, h.x, h.y - h.alto / 2, fill="#9ca3af", width=1.2)
        for nodo, caja in cajas.items():
            lineas, forma, relleno, borde, color = estilo(nodo)
            x0, y0, x1, y1 = caja.izquierda, caja.y - caja.alto / 2, caja.derecha, caja.y + caja.alto / 2
            if forma == "ovalo":
                figura = c.create_oval(x0, y0, x1, y1, fill=relleno, outline=borde, width=1.3)
            elif forma == "caja":
                figura = c.create_rectangle(x0, y0, x1, y1, fill=relleno, outline=borde, width=1.3)
            else:
                figura = c.create_rectangle(x0, y0, x1, y1, fill="", outline="")
            texto = c.create_text(caja.x, caja.y, text="\n".join(lineas), fill=color, justify="center",
                                  font=self.fuente_negrita if forma == "ovalo" else self.fuente)
            for i in (figura, texto):
                self.ids[i] = nodo
            self.marcos[nodo] = (figura, borde)
        ancho, alto = tamano_total(cajas)
        c.configure(scrollregion=(0, 0, ancho, alto))
        # Si no cabe, se empieza mostrando la raíz al centro, arriba
        c.xview_moveto(max(0.0, (cajas[raiz].x - max(visible, 1) / 2) / max(ancho, 1)) if ancho > visible else 0)
        c.yview_moveto(0)

    def _presionar(self, evento):
        self.canvas.scan_mark(evento.x, evento.y)
        item = self.canvas.find_withtag("current")
        if item and item[0] in self.ids:
            self.elegir(self.ids[item[0]])

    def elegir(self, nodo):
        if self.elegido in self.marcos:
            figura, borde = self.marcos[self.elegido]
            self.canvas.itemconfigure(figura, outline=borde, width=1.3)
        self.elegido = nodo
        if nodo in self.marcos:
            self.canvas.itemconfigure(self.marcos[nodo][0], outline="#2563eb", width=3)
        if self.al_elegir:
            self.al_elegir(nodo)


def estilo_derivacion(nodo):
    """Cómo se dibuja un nodo del árbol de derivación."""
    if nodo.simbolo == "ε":
        return (["ε"], "texto", "", "", "#6b7280")
    problema = nodo.estado in ("falta", "incompleto", "error")
    if nodo.es_terminal:
        nombre = SIMBOLO.get(nodo.simbolo, nodo.simbolo)
        t = nodo.token
        if t is None:
            lineas = [nombre, "(falta)"]
        elif nodo.simbolo == "SALTO" and not t.lexema:
            lineas = [nombre, "(virtual)"]
        elif getattr(t, "original", None) is not None:
            lineas = [nombre, f"(era '{t.original.lexema}')"]       # corregido por recuperación por frase
            problema = True
        elif nodo.simbolo == "SALTO" or t.lexema == nombre:
            lineas = [nombre]
        else:
            lineas = [nombre, t.lexema]
        return (lineas, "caja", "#fed7aa" if problema else "#e0f2fe", "#ea580c" if problema else "#0284c7",
                "#0c4a6e")
    texto = nodo.simbolo + (f" [{nodo.produccion.numero}]" if nodo.produccion else "")
    if nodo.estado == "error":
        texto += "  ⚠"
    return ([texto], "ovalo", "#fed7aa" if problema else "#ecfccb", "#ea580c" if problema else "#65a30d",
            "#1a2e05")


COLOR_LUZ = {"VERDE": ("#dcfce7", "#16a34a"), "AMARILLO": ("#fef9c3", "#ca8a04"), "ROJO": ("#fee2e2", "#dc2626")}


def estilo_ast(anotar):
    """Cómo se dibuja un nodo del AST; `anotar(nodo)` da la anotación semántica (o "")."""
    def estilo(nodo):
        nota = anotar(nodo) if not isinstance(nodo, Programa) else ""
        extra = [parte.strip() for parte in nota.split("  ") if parte.strip()] if nota else []
        if isinstance(nodo, Programa):
            return (["PROGRAMA"], "caja", "#f3f4f6", "#4b5563", "#111827")
        if isinstance(nodo, BloqueSi):
            if not nodo.cerrado:
                return (["BLOQUE_SI", f"línea {nodo.linea}", "⚠ sin FIN"] + extra, "caja", "#fed7aa", "#ea580c",
                        "#7c2d12")
            return (["BLOQUE_SI", f"línea {nodo.linea}"] + extra, "caja", "#dbeafe", "#2563eb", "#1e3a8a")
        if isinstance(nodo, Condicion):
            return ([f"CONDICION  {nodo.operador}"] + extra, "caja", "#fce7f3", "#db2777", "#831843")
        if isinstance(nodo, Identificador):
            return (["IDENTIFICADOR", nodo.nombre] + extra, "caja", "#ede9fe", "#7c3aed", "#4c1d95")
        if isinstance(nodo, Entero):
            return (["ENTERO", str(nodo.valor)] + extra, "caja", "#fef3c7", "#d97706", "#78350f")
        if isinstance(nodo, Luz):
            relleno, borde = COLOR_LUZ[nodo.color]
            return ([f"LUZ {nodo.color}", f"{nodo.segundos}s"] + extra, "caja", relleno, borde, "#111827")
        return ([etiqueta(nodo)], "caja", "white", "#6b7280", "#111827")
    return estilo


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.archivo = None
        self.modificado = False
        self.tokens, self.diags = [], []
        self.ast = None
        self.resultado = None
        self.nodos_ast = {}             # iid del árbol → nodo del AST
        self.rangos_error = []          # (inicio, fin, error) en índices del editor
        self._pendiente = None
        self._cargando = False
        self.en_vivo = tk.BooleanVar(value=True)
        self.tam = 13

        mono = fuente_mono()
        self.f_codigo = tkfont.Font(family=mono, size=self.tam)
        self.f_negrita = tkfont.Font(family=mono, size=self.tam, weight="bold")
        self.f_italica = tkfont.Font(family=mono, size=self.tam, slant="italic")
        self.f_tabla = tkfont.Font(family=mono, size=11)

        self._estilos()
        self._construir()
        self._atajos()
        self.root.protocol("WM_DELETE_WINDOW", self.salir)

        inicial = os.path.join(EJEMPLOS_DIR, "validos", "obra.trf")
        if os.path.exists(inicial):
            with open(inicial, encoding="utf-8-sig") as f:
                self.cargar_texto(f.read(), None)
        else:
            self.cargar_texto(PROGRAMA_INICIAL, None)

    # ------------------------------------------------------------------ UI
    def _estilos(self):
        estilo = ttk.Style()
        if sys.platform.startswith("linux"):
            estilo.theme_use("clam")
        estilo.configure("Treeview", font=self.f_tabla, rowheight=int(self.f_tabla.metrics("linespace") * 1.5))
        estilo.configure("Titulo.TLabel", font=("TkDefaultFont", 10, "bold"))
        # Ocho apartados: pestañas compactas para que quepan junto al editor
        estilo.configure("TNotebook.Tab", padding=(6, 3), font=("TkDefaultFont", 9))

    def _construir(self):
        r = self.root
        r.title("TRAFFIC — Compilador")
        r.geometry("1240x740")
        r.minsize(900, 520)

        # Barra de herramientas
        barra = ttk.Frame(r, padding=(8, 6))
        barra.pack(fill="x")
        ttk.Button(barra, text="Nuevo", command=self.nuevo).pack(side="left")
        ttk.Button(barra, text="Abrir…", command=self.abrir).pack(side="left", padx=(4, 0))
        ttk.Button(barra, text="Guardar", command=self.guardar).pack(side="left", padx=(4, 0))
        ttk.Separator(barra, orient="vertical").pack(side="left", fill="y", padx=10)

        tk.Button(barra, text="▶  Analizar  (F5)", command=self.analizar, bg="#15803d", fg="white",
                  activebackground="#166534", activeforeground="white", relief="flat",
                  padx=14, pady=3, font=("TkDefaultFont", 10, "bold"), cursor="hand2").pack(side="left")

        ejemplos = ttk.Menubutton(barra, text="Ejemplos")
        menu = tk.Menu(ejemplos, tearoff=False)
        submenus = {}
        for grupo, texto, ruta in cargar_ejemplos():
            if grupo not in submenus:
                submenus[grupo] = tk.Menu(menu, tearoff=False)
                menu.add_cascade(label=grupo, menu=submenus[grupo])
            submenus[grupo].add_command(label=texto, command=lambda r=ruta: self.cargar_ejemplo(r))
        if not submenus:
            menu.add_command(label="(no se encontró la carpeta ejemplos)", state="disabled")
        ejemplos["menu"] = menu
        ejemplos.pack(side="left", padx=(10, 0))

        ttk.Checkbutton(barra, text="Analizar mientras escribo", variable=self.en_vivo).pack(side="left", padx=12)

        ttk.Button(barra, text="A+", width=3, command=lambda: self.zoom(1)).pack(side="right")
        ttk.Button(barra, text="A−", width=3, command=lambda: self.zoom(-1)).pack(side="right", padx=(0, 4))

        # Barra de estado con semáforo (se empaca antes para que nunca quede oculta)
        estado = ttk.Frame(r, padding=(8, 4))
        estado.pack(side="bottom", fill="x")
        self.semaforo = tk.Canvas(estado, width=64, height=22, highlightthickness=0, bg="#1f2937")
        self.semaforo.pack(side="left")
        self.luces = [self.semaforo.create_oval(5 + i * 20, 4, 19 + i * 20, 18, outline="") for i in range(3)]
        self.lbl_estado = ttk.Label(estado, text="", font=("TkDefaultFont", 10, "bold"))
        self.lbl_estado.pack(side="left", padx=10)
        self.lbl_cursor = ttk.Label(estado, text="Lín 1, Col 1", foreground=GRIS)
        self.lbl_cursor.pack(side="right")

        # Panel dividido: editor | resultados
        panel = ttk.PanedWindow(r, orient="horizontal")
        panel.pack(fill="both", expand=True, padx=8)
        self.panel = panel

        izq = ttk.Frame(panel)
        ttk.Label(izq, text="Programa TRAFFIC", style="Titulo.TLabel").pack(anchor="w", pady=(0, 4))
        marco = tk.Frame(izq, bd=1, relief="solid", highlightthickness=0)
        marco.pack(fill="both", expand=True)

        self.lineas = tk.Text(marco, width=4, padx=6, takefocus=0, bd=0, state="disabled",
                              background="#f3f4f6", foreground="#9ca3af", font=self.f_codigo, cursor="arrow")
        self.lineas.pack(side="left", fill="y")
        self.editor = tk.Text(marco, wrap="none", undo=True, bd=0, padx=8, pady=0, font=self.f_codigo,
                              insertwidth=2, selectbackground="#bfdbfe", spacing1=2, spacing3=2)
        self.lineas.configure(spacing1=2, spacing3=2)
        sy = ttk.Scrollbar(marco, orient="vertical", command=self._scroll_y)
        sx = ttk.Scrollbar(izq, orient="horizontal", command=self.editor.xview)
        self.editor.configure(yscrollcommand=lambda a, b: self._sync_scroll(sy, a, b), xscrollcommand=sx.set)
        sy.pack(side="right", fill="y")
        self.editor.pack(side="left", fill="both", expand=True)
        sx.pack(fill="x")

        leyenda = ttk.Frame(izq)
        leyenda.pack(fill="x", pady=(6, 0))
        for texto, tipo in (("SI / FIN", "KW_SI"), ("VERDE", "KW_VERDE"), ("AMARILLO", "KW_AMARILLO"),
                            ("ROJO", "KW_ROJO"), ("identificador", "ID"), ("entero", "ENTERO"),
                            ("tiempo", "TIEMPO"), ("operador", "OP_MAYOR"), ("cadena", "CADENA")):
            tk.Label(leyenda, text=texto, fg=COLOR_TOKEN[tipo][0], font=("TkDefaultFont", 9, "bold")).pack(side="left", padx=(0, 8))
        tk.Label(leyenda, text="# /* comentario */", fg=GRIS, font=("TkDefaultFont", 9, "italic")).pack(side="left", padx=(0, 8))
        leyenda2 = ttk.Frame(izq)
        leyenda2.pack(fill="x", pady=(2, 0))
        for texto, fg, bg in ((" error léxico ", ROJO_ERROR, FONDO_ERROR), (" error sintáctico ", NARANJA_SINT, FONDO_SINT),
                              (" error semántico ", MORADO_SEM, FONDO_SEM), (" advertencia ", AMBAR_ADV, FONDO_ADV)):
            tk.Label(leyenda2, text=texto, fg=fg, bg=bg, font=("TkDefaultFont", 9, "underline")).pack(side="left", padx=(0, 6))
        panel.add(izq, weight=1)

        der = ttk.Frame(panel)
        self.notebook = ttk.Notebook(der)
        self.notebook.pack(fill="both", expand=True)
        panel.add(der, weight=1)

        # Una pestaña por fase; las de léxico y sintáctico tienen sus propios apartados
        self.nb_lex = ttk.Notebook(self.notebook)
        self.nb_sin = ttk.Notebook(self.notebook)
        self.notebook.add(self.nb_lex, text="Análisis léxico")
        self.notebook.add(self.nb_sin, text="Análisis sintáctico")
        self._tab_tabla_tokens(self.nb_lex)
        self._tab_patrones(self.nb_lex)
        self._tab_arreglo(self.nb_lex)
        self._tab_tabla_simbolos(self.nb_lex)
        self._tab_automata(self.nb_lex)
        self._tab_gramatica(self.nb_sin)
        self._tab_matriz(self.nb_sin)
        self._tab_traza(self.nb_sin)
        self._tab_derivacion(self.nb_sin)
        self._tab_ast(self.nb_sin)
        self._tab_declaraciones(self.notebook)
        self._tab_errores(self.notebook)

        # El editor ocupa ~38 % del ancho; el resto es para las tablas
        self.root.after(50, lambda: self.panel.sashpos(0, int(self.root.winfo_width() * 0.38)))

        # Etiquetas de color del editor
        for tipo, (color, negrita) in COLOR_TOKEN.items():
            self.editor.tag_configure(tipo, foreground=color, font=self.f_negrita if negrita else self.f_codigo)
        self.editor.tag_configure("comentario", foreground=GRIS, font=self.f_italica)
        self.editor.tag_configure("error", foreground=ROJO_ERROR, background=FONDO_ERROR, underline=True)
        self.editor.tag_configure("error_sint", foreground=NARANJA_SINT, background=FONDO_SINT, underline=True)
        self.editor.tag_configure("error_sem", foreground=MORADO_SEM, background=FONDO_SEM, underline=True)
        self.editor.tag_configure("advertencia", foreground=AMBAR_ADV, background=FONDO_ADV, underline=True)
        self.editor.tag_configure("resaltado", background=RESALTE)
        for tag in ("advertencia", "error_sem", "error_sint", "error"):
            self.editor.tag_raise(tag)
        self.editor.tag_raise("resaltado")
        self.editor.tag_raise("sel")

        self.tooltip = Tooltip(self.root)
        for tag in ("error", "error_sint", "error_sem", "advertencia"):
            self.editor.tag_bind(tag, "<Motion>", self._tooltip_error)
            self.editor.tag_bind(tag, "<Leave>", lambda e: self.tooltip.ocultar())

    def _tab_tabla_tokens(self, nb):
        """Tabla de tokens de referencia: estática, no depende del programa."""
        f = ttk.Frame(nb, padding=6)
        ttk.Label(f, text="Tabla de tokens (referencia): las reglas con que el analizador léxico reconoce "
                          "cada token. Si dos reglas reconocen el mismo lexema gana la de menor número de "
                          "prioridad (SI es KEYWORD_SI y no IDENTIFICADOR).",
                  foreground=GRIS, wraplength=560, justify="left").pack(anchor="w", pady=(0, 6))
        cols = ("prioridad", "token", "patron", "accion")
        titulos = ("Prioridad", "Token", "Patrón (Expresión Regular)", "Acción")
        anchos = (70, 150, 260, 330)
        self.t_tabla_tokens = ttk.Treeview(f, columns=cols, show="headings", selectmode="browse")
        for c, t, a in zip(cols, titulos, anchos):
            self.t_tabla_tokens.heading(c, text=t, anchor="w")
            self.t_tabla_tokens.column(c, width=a, minwidth=50, anchor="center" if c == "prioridad" else "w",
                                       stretch=(c == "accion"))
        self.t_tabla_tokens.tag_configure("descartar", foreground=GRIS)
        self.t_tabla_tokens.tag_configure("ERROR", foreground=ROJO_ERROR)
        for i, regla in enumerate(TABLA_TOKENS):
            tags = ("ERROR",) if regla.token == "ERROR" else (("descartar",) if regla.retorno is None else ())
            self.t_tabla_tokens.insert("", "end", iid=str(i), tags=tags, values=(
                regla.prioridad, regla.token, regla.patron, regla.accion_texto))
        sy = ttk.Scrollbar(f, orient="vertical", command=self.t_tabla_tokens.yview)
        sx = ttk.Scrollbar(f, orient="horizontal", command=self.t_tabla_tokens.xview)
        self.t_tabla_tokens.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        sx.pack(side="bottom", fill="x")
        sy.pack(side="right", fill="y")
        self.t_tabla_tokens.pack(fill="both", expand=True)
        nb.add(f, text="Tabla de tokens")

    def _tab_patrones(self, nb):
        """Qué significa cada símbolo de los patrones, y el alfabeto del autómata (estáticos)."""
        f = ttk.Frame(nb, padding=6)
        ttk.Label(f, text="Símbolos de los patrones: qué significa cada símbolo de la columna «Patrón (Expresión "
                          "Regular)» de la Tabla de tokens, con un patrón de la tabla donde aparece. Haz clic en "
                          "un renglón para leerlo completo.",
                  foreground=GRIS, wraplength=560, justify="left").pack(anchor="w", pady=(0, 6))
        arriba = ttk.Frame(f)
        arriba.pack(fill="both", expand=True)
        cols = ("simbolo", "significado", "ejemplo", "token")
        t = ttk.Treeview(arriba, columns=cols, show="headings", selectmode="browse", height=7)
        for c, titulo, ancho in (("simbolo", "Símbolo", 100), ("significado", "Significado", 360),
                                 ("ejemplo", "Ejemplo en la tabla", 170), ("token", "Token", 130)):
            t.heading(c, text=titulo, anchor="w")
            t.column(c, width=ancho, minwidth=60, anchor="w", stretch=(c == "significado"))
        for x in SIMBOLOS_PATRON:
            t.insert("", "end", values=(x.simbolo, x.significado, x.ejemplo, x.token))
        sy = ttk.Scrollbar(arriba, orient="vertical", command=t.yview)
        sx = ttk.Scrollbar(arriba, orient="horizontal", command=t.xview)
        t.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        sx.pack(side="bottom", fill="x")
        sy.pack(side="right", fill="y")
        t.pack(fill="both", expand=True)
        detalle = ttk.Label(f, text="", foreground=GRIS, wraplength=560, justify="left")
        detalle.pack(anchor="w", fill="x", pady=(4, 0))

        def ver_simbolo(_evento=None):
            sel = t.selection()
            if sel:
                x = SIMBOLOS_PATRON[t.index(sel[0])]
                detalle.configure(text=f"{x.simbolo}  →  {x.significado}\nEjemplo: {x.ejemplo}  (token {x.token})")
        t.bind("<<TreeviewSelect>>", ver_simbolo)
        ttk.Label(f, text="Alfabeto del autómata: las 19 clases de caracteres (columnas de la tabla δ)",
                  style="Titulo.TLabel").pack(anchor="w", pady=(8, 2))
        detalle2 = ttk.Label(f, text="", foreground=GRIS, wraplength=560, justify="left")
        detalle2.pack(side="bottom", anchor="w", fill="x", pady=(4, 0))     # siempre visible, abajo
        abajo = ttk.Frame(f)
        abajo.pack(fill="both", expand=True)
        t2 = ttk.Treeview(abajo, columns=("clase", "caracteres", "uso"), show="headings", selectmode="browse",
                          height=7)
        for c, titulo, ancho in (("clase", "Clase", 60), ("caracteres", "Caracteres", 200),
                                 ("uso", "Para qué sirve", 470)):
            t2.heading(c, text=titulo, anchor="w")
            t2.column(c, width=ancho, minwidth=50, anchor="w", stretch=(c == "uso"))
        for nombre, caracteres, uso, _ in ALFABETO:
            t2.insert("", "end", values=(nombre, caracteres, uso))
        sy2 = ttk.Scrollbar(abajo, orient="vertical", command=t2.yview)
        sx2 = ttk.Scrollbar(abajo, orient="horizontal", command=t2.xview)
        t2.configure(yscrollcommand=sy2.set, xscrollcommand=sx2.set)
        sx2.pack(side="bottom", fill="x")
        sy2.pack(side="right", fill="y")
        t2.pack(fill="both", expand=True)

        def ver_clase(_evento=None):
            sel = t2.selection()
            if sel:
                nombre, caracteres, uso, _ = ALFABETO[t2.index(sel[0])]
                detalle2.configure(text=f"Clase {nombre}: {caracteres}\n{uso}")
        t2.bind("<<TreeviewSelect>>", ver_clase)
        nb.add(f, text="Símbolos de los patrones")

    def _tab_arreglo(self, nb):
        """Arreglo de tokens: lo que el léxico entregó al sintáctico, con sus atributos."""
        f = ttk.Frame(nb, padding=6)
        ttk.Label(f, text="Arreglo de tokens: los tokens que el analizador léxico entregó al sintáctico, "
                          "en orden, con sus atributos.",
                  foreground=GRIS, wraplength=560, justify="left").pack(anchor="w", pady=(0, 6))
        cols = ("n", "tipo", "codigo", "lexema", "linea", "columna", "valor", "error")
        titulos = ("#", "Tipo", "Código", "Lexema", "Línea", "Columna", "Valor", "Error")
        anchos = (34, 112, 62, 122, 48, 70, 52, 200)
        self.t_tokens = ttk.Treeview(f, columns=cols, show="headings", selectmode="browse")
        self.t_tokens.tag_configure("ERROR", foreground=ROJO_ERROR)
        for c, t, a in zip(cols, titulos, anchos):
            self.t_tokens.heading(c, text=t, anchor="w")
            self.t_tokens.column(c, width=a, minwidth=36, anchor="w", stretch=(c == "error"))
        sb = ttk.Scrollbar(f, orient="vertical", command=self.t_tokens.yview)
        self.t_tokens.configure(yscrollcommand=sb.set)
        # Debajo: la secuencia de tipos que recibe el analizador sintáctico, una instrucción por renglón
        self.secuencia = tk.Text(f, font=self.f_tabla, wrap="word", bd=1, relief="solid", padx=8, pady=4,
                                 height=4, state="disabled", background="#f9fafb")
        self.secuencia.pack(side="bottom", fill="x")
        ttk.Label(f, text="Secuencia de tokens que recibe el analizador sintáctico (una instrucción por renglón):",
                  foreground=GRIS).pack(side="bottom", anchor="w", pady=(6, 2))
        self.detalle = ttk.Label(f, text="Selecciona un token para verlo en el programa y en el autómata.",
                                 foreground=GRIS, wraplength=520, justify="left")
        self.detalle.pack(side="bottom", fill="x", pady=(6, 0))
        sb.pack(side="right", fill="y")
        self.t_tokens.pack(fill="both", expand=True)
        self.t_tokens.bind("<<TreeviewSelect>>", self._sel_token)
        nb.add(f, text="Arreglo de tokens")

    def _tab_tabla_simbolos(self, nb):
        f = ttk.Frame(nb, padding=6)
        ttk.Label(f, text="Tabla de símbolos: cada lexema que encontró el analizador léxico, incluidos los "
                          "errores, en orden de aparición. Los espacios, comentarios y saltos de línea no "
                          "generan entradas.",
                  foreground=GRIS, wraplength=560, justify="left").pack(anchor="w", pady=(0, 6))
        cols = ("n", "lexema", "tipo", "linea", "columna")
        titulos = ("#", "Lexema", "Tipo de Token", "Línea", "Columna")
        anchos = (40, 190, 176, 60, 82)
        self.t_simbolos = ttk.Treeview(f, columns=cols, show="headings", selectmode="browse")
        for c, t, a in zip(cols, titulos, anchos):
            self.t_simbolos.heading(c, text=t, anchor="w")
            self.t_simbolos.column(c, width=a, minwidth=36, anchor="w", stretch=(c == "lexema"))
        self.t_simbolos.tag_configure("ERROR", foreground=ROJO_ERROR)
        sb = ttk.Scrollbar(f, orient="vertical", command=self.t_simbolos.yview)
        self.t_simbolos.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.t_simbolos.pack(fill="both", expand=True)
        self.t_simbolos.bind("<<TreeviewSelect>>", self._sel_simbolo)
        nb.add(f, text="Tabla de símbolos")

    def _vista_doble(self, f, dibujo, lista):
        """Botones Dibujo / Lista para alternar entre el árbol dibujado y la lista con sangrías."""
        modo = tk.StringVar(value="dibujo")
        barra = ttk.Frame(f)
        barra.pack(anchor="w", pady=(0, 4))
        ttk.Label(barra, text="Ver como:").pack(side="left", padx=(0, 6))

        def cambiar():
            if modo.get() == "dibujo":
                lista.pack_forget()
                dibujo.pack(fill="both", expand=True)
            else:
                dibujo.pack_forget()
                lista.pack(fill="both", expand=True)
        for texto, valor in (("Dibujo", "dibujo"), ("Lista", "lista")):
            ttk.Radiobutton(barra, text=texto, value=valor, variable=modo, command=cambiar).pack(side="left", padx=(0, 8))
        return cambiar

    def _tab_ast(self, nb):
        f = ttk.Frame(nb, padding=6)
        ttk.Label(f, text="Árbol de sintaxis abstracta (sección 6.6), con las anotaciones del análisis "
                          "semántico (sección 7.3). Haz clic en un nodo para verlo en el programa.",
                  foreground=GRIS, wraplength=560, justify="left").pack(anchor="w", pady=(0, 6))
        self.lbl_ast = ttk.Label(f, text="", foreground=GRIS, wraplength=560, justify="left")
        cont = ttk.Frame(f)
        self.dib_ast = LienzoArbol(cont, al_elegir=self._mostrar_nodo_ast, titulo="AST")
        lista = ttk.Frame(cont)
        mostrar = self._vista_doble(f, self.dib_ast, lista)
        self.lbl_ast.pack(side="bottom", fill="x", pady=(6, 0))
        cont.pack(fill="both", expand=True)
        self.t_ast = ttk.Treeview(lista, show="tree", selectmode="browse")
        self.t_ast.column("#0", width=500, stretch=True)
        self.t_ast.tag_configure("bloque", foreground="#1d4ed8")
        self.t_ast.tag_configure("abierto", foreground=NARANJA_SINT)
        self.t_ast.tag_configure("cond", foreground="#be185d")
        self.t_ast.tag_configure("VERDE", foreground="#15803d")
        self.t_ast.tag_configure("AMARILLO", foreground="#b45309")
        self.t_ast.tag_configure("ROJO", foreground="#b91c1c")
        sb = ttk.Scrollbar(lista, orient="vertical", command=self.t_ast.yview)
        self.t_ast.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.t_ast.pack(fill="both", expand=True)
        self.t_ast.bind("<<TreeviewSelect>>", self._sel_ast)
        mostrar()
        nb.add(f, text="AST")
        self.tab_ast = f

    def _tab_declaraciones(self, nb):
        f = ttk.Frame(nb, padding=6)
        ttk.Label(f, text="Tabla de declaraciones (sección 7.3): se precarga con el sensor y las acciones, "
                          "y el análisis semántico registra cada uso.",
                  foreground=GRIS, wraplength=560, justify="left").pack(anchor="w", pady=(0, 6))
        cols = ("id", "cat", "tipo", "ambito", "usos", "atrib")
        titulos = ("Identificador", "Categoría", "Tipo", "Ámbito", "Usos (lín:col)", "Atributos")
        anchos = (116, 84, 176, 100, 110, 300)
        self.t_declaraciones = ttk.Treeview(f, columns=cols, show="headings", selectmode="none", height=6)
        for c, t, a in zip(cols, titulos, anchos):
            self.t_declaraciones.heading(c, text=t, anchor="w")
            self.t_declaraciones.column(c, width=a, minwidth=50, anchor="w", stretch=(c == "atrib"))
        sx = ttk.Scrollbar(f, orient="horizontal", command=self.t_declaraciones.xview)
        self.t_declaraciones.configure(xscrollcommand=sx.set)
        self.t_declaraciones.pack(fill="x")
        sx.pack(fill="x")
        self.lbl_declaraciones = ttk.Label(f, text="", foreground=GRIS, wraplength=560, justify="left")
        self.lbl_declaraciones.pack(anchor="w", pady=(8, 0))
        nb.add(f, text="Análisis semántico")

    def _tab_errores(self, nb):
        contenedor = ttk.Notebook(nb)
        f = ttk.Frame(contenedor, padding=6)
        cols = ("codigo", "fase", "pos", "mensaje", "sugerencia")
        titulos = ("Código", "Fase", "Lín:Col", "Diagnóstico", "Sugerencia o corrección")
        anchos = (76, 96, 62, 260, 290)
        self.t_errores = ttk.Treeview(f, columns=cols, show="headings", selectmode="browse")
        for c, t, a in zip(cols, titulos, anchos):
            self.t_errores.heading(c, text=t, anchor="w")
            self.t_errores.column(c, width=a, minwidth=50, anchor="w", stretch=(c == "sugerencia"))
        for clase, (_tag, color) in ESTILO_DIAG.items():
            self.t_errores.tag_configure(clase, foreground=color)
        sb = ttk.Scrollbar(f, orient="vertical", command=self.t_errores.yview)
        self.t_errores.configure(yscrollcommand=sb.set)
        self.detalle_error = ttk.Label(f, text="Haz clic en un diagnóstico para ir a él en el programa.",
                                       foreground=GRIS, wraplength=520, justify="left")
        self.detalle_error.pack(side="bottom", fill="x", pady=(6, 0))
        sb.pack(side="right", fill="y")
        self.t_errores.pack(fill="both", expand=True)
        self.t_errores.bind("<<TreeviewSelect>>", self._sel_error)
        contenedor.add(f, text="Del programa")
        self._tab_catalogo(contenedor)
        self.tab_errores = contenedor
        nb.add(contenedor, text="Diagnósticos (0)")

    def _tab_catalogo(self, nb):
        """Catálogo de errores sintácticos (adaptado del de GameScript), con un ejemplo de cada uno."""
        f = ttk.Frame(nb, padding=6)
        ttk.Label(f, text="Catálogo de errores sintácticos: qué celda de la matriz los detecta y un ejemplo. "
                          "Haz clic en un renglón para cargar el ejemplo en el editor.",
                  foreground=GRIS, wraplength=560, justify="left").pack(anchor="w", pady=(0, 6))
        cols = ("codigo", "categoria", "detecta", "ejemplo", "correccion")
        titulos = ("Código", "Categoría", "Lo detecta", "Ejemplo", "Sugerencia o corrección")
        anchos = (70, 190, 190, 170, 200)
        self.t_catalogo = ttk.Treeview(f, columns=cols, show="headings", selectmode="browse", height=9)
        for c, t, a in zip(cols, titulos, anchos):
            self.t_catalogo.heading(c, text=t, anchor="w")
            self.t_catalogo.column(c, width=a, minwidth=50, anchor="w", stretch=(c == "correccion"))
        for i, e in enumerate(CATALOGO_SINTACTICO):
            self.t_catalogo.insert("", "end", iid=str(i), values=(
                e.codigo, e.categoria, e.detecta, _una_linea(e.ejemplo), _una_linea(e.sugerencia)))
        sx = ttk.Scrollbar(f, orient="horizontal", command=self.t_catalogo.xview)
        self.t_catalogo.configure(xscrollcommand=sx.set)
        self.t_catalogo.pack(fill="x")
        sx.pack(fill="x")
        self.t_catalogo.bind("<<TreeviewSelect>>", self._sel_catalogo)
        ttk.Label(f, text="No aplican en TRAFFIC (sí en lenguajes como GameScript):",
                  style="Titulo.TLabel").pack(anchor="w", pady=(10, 2))
        ttk.Label(f, text="\n".join("• " + x for x in NO_APLICA_SINTACTICO), foreground=GRIS,
                  wraplength=560, justify="left").pack(anchor="w")
        nb.add(f, text="Catálogo de errores sintácticos")

    # ---------------------------------------------------- análisis sintáctico
    def _tab_gramatica(self, nb):
        """Gramática BNF numerada y conjuntos FIRST y FOLLOW (estáticos)."""
        f = ttk.Frame(nb, padding=6)
        ttk.Label(f, text="Gramática LL(1) en BNF. Los conjuntos FIRST y FOLLOW se calculan con el algoritmo "
                          "de punto fijo y con ellos se llena la matriz predictiva.",
                  foreground=GRIS, wraplength=560, justify="left").pack(anchor="w", pady=(0, 6))
        arriba = ttk.Frame(f)
        arriba.pack(fill="x")
        t = ttk.Treeview(arriba, columns=("n", "prod"), show="headings", selectmode="none", height=6)
        t.heading("n", text="#", anchor="w")
        t.heading("prod", text="Producción", anchor="w")
        t.column("n", width=40, stretch=False, anchor="w")
        t.column("prod", width=520, stretch=True, anchor="w")
        t.tag_configure("error", foreground=NARANJA_SINT)
        for p in TODAS_LAS_PRODUCCIONES:
            extra = f"      (producción de error, {p.error})" if p.error else ""
            t.insert("", "end", values=(f"{p.numero}{'*' if p.error else ''}", p.texto() + extra),
                     tags=("error",) if p.error else ())
        sy = ttk.Scrollbar(arriba, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sy.set)
        sy.pack(side="right", fill="y")
        t.pack(fill="both", expand=True)
        ttk.Label(f, text="Conjuntos FIRST y FOLLOW", style="Titulo.TLabel").pack(anchor="w", pady=(8, 2))
        t2 = ttk.Treeview(f, columns=("a", "first", "follow"), show="headings", selectmode="none",
                          height=len(NO_TERMINALES))
        for c, titulo, ancho in (("a", "No terminal", 104), ("first", "FIRST", 300), ("follow", "FOLLOW", 300)):
            t2.heading(c, text=titulo, anchor="w")
            t2.column(c, width=ancho, anchor="w", stretch=(c != "a"))
        for a in NO_TERMINALES:
            t2.insert("", "end", values=(a, conjunto_texto(PRIMEROS[a]), conjunto_texto(SIGUIENTES[a])))
        sx2 = ttk.Scrollbar(f, orient="horizontal", command=t2.xview)
        sy2 = ttk.Scrollbar(f, orient="vertical", command=t2.yview)
        t2.configure(xscrollcommand=sx2.set, yscrollcommand=sy2.set)
        sx2.pack(side="bottom", fill="x")
        sy2.pack(side="right", fill="y")
        t2.pack(fill="both", expand=True)
        nb.add(f, text="Gramática")

    def _tab_matriz(self, nb):
        f = ttk.Frame(nb, padding=6)
        ttk.Label(f, text="Matriz predictiva M[A, a]: con el no terminal de la cima de la pila (renglón) y el "
                          "token actual (columna) se elige la producción. Sin conflictos: la gramática es LL(1).",
                  foreground=GRIS, wraplength=560, justify="left").pack(anchor="w", pady=(0, 6))
        cols = ["a"] + list(TERMINALES)
        self.t_matriz = ttk.Treeview(f, columns=cols, show="headings", selectmode="none",
                                     height=len(NO_TERMINALES))
        medir = self.f_tabla.measure
        self.t_matriz.heading("a", text="M", anchor="w")
        self.t_matriz.column("a", width=max(medir(a) for a in NO_TERMINALES) + 14, anchor="w", stretch=False)
        for t in TERMINALES:
            ancho = max([medir(SIMBOLO[t])] + [medir(texto_celda(a, t)) for a in NO_TERMINALES]) + 14
            self.t_matriz.heading(t, text=SIMBOLO[t])
            self.t_matriz.column(t, width=ancho, minwidth=ancho, anchor="center", stretch=False)
        self.t_matriz.tag_configure("usado", background=RESALTE)
        for a in NO_TERMINALES:
            self.t_matriz.insert("", "end", iid=a, values=[a] + [texto_celda(a, t) for t in TERMINALES])
        sx = ttk.Scrollbar(f, orient="horizontal", command=self.t_matriz.xview)
        self.t_matriz.configure(xscrollcommand=sx.set)
        self.t_matriz.pack(fill="x")
        sx.pack(fill="x")
        ttk.Label(f, text="Número: producción que se aplica (pestaña Gramática).   24*: producción de error "
                          "(SI anidado, TR-E204).   E202, E203: error específico.   Vacía: error TR-E201.\n"
                          "Al elegir un paso de expansión en la Traza, se marca aquí su renglón.",
                  foreground=GRIS, wraplength=560, justify="left").pack(anchor="w", pady=(8, 0))
        nb.add(f, text="Matriz predictiva")

    def _tab_traza(self, nb):
        f = ttk.Frame(nb, padding=6)
        ttk.Label(f, text="Traza del analizador predictivo: en cada paso, la pila (cima a la derecha), lo que "
                          "falta de la entrada y la acción. Haz clic en un paso para ver su token en el programa.",
                  foreground=GRIS, wraplength=560, justify="left").pack(anchor="w", pady=(0, 6))
        cols = ("n", "pila", "entrada", "accion")
        self.t_traza = ttk.Treeview(f, columns=cols, show="headings", selectmode="browse")
        for c, titulo, ancho in (("n", "Paso", 44), ("pila", "Pila", 230), ("entrada", "Entrada", 200),
                                 ("accion", "Acción", 380)):
            self.t_traza.heading(c, text=titulo, anchor="w")
            self.t_traza.column(c, width=ancho, minwidth=40, anchor="e" if c == "pila" else "w",
                                stretch=False)
        self.t_traza.tag_configure("error", foreground=NARANJA_SINT)
        self.t_traza.tag_configure("emparejar", foreground="#1d4ed8")
        self.t_traza.tag_configure("aceptar", foreground="#15803d")
        sy = ttk.Scrollbar(f, orient="vertical", command=self.t_traza.yview)
        sx = ttk.Scrollbar(f, orient="horizontal", command=self.t_traza.xview)
        self.t_traza.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.lbl_traza = ttk.Label(f, text="", foreground=GRIS, wraplength=560, justify="left")
        self.lbl_traza.pack(side="bottom", fill="x", pady=(6, 0))
        sx.pack(side="bottom", fill="x")
        sy.pack(side="right", fill="y")
        self.t_traza.pack(fill="both", expand=True)
        self.t_traza.bind("<<TreeviewSelect>>", self._sel_traza)
        nb.add(f, text="Traza")

    def _tab_derivacion(self, nb):
        f = ttk.Frame(nb, padding=6)
        ttk.Label(f, text="Árbol de derivación: cada no terminal muestra la producción que se le aplicó; las "
                          "hojas, leídas de izquierda a derecha, son los tokens del programa. Haz clic en un nodo "
                          "para ver en el programa lo que deriva.",
                  foreground=GRIS, wraplength=560, justify="left").pack(anchor="w", pady=(0, 6))
        self.lbl_derivacion = ttk.Label(f, text="", foreground=GRIS, wraplength=560, justify="left")
        cont = ttk.Frame(f)
        self.dib_derivacion = LienzoArbol(cont, al_elegir=self._mostrar_nodo_derivacion, titulo="Árbol de derivación")
        lista = ttk.Frame(cont)
        mostrar = self._vista_doble(f, self.dib_derivacion, lista)
        self.lbl_derivacion.pack(side="bottom", fill="x", pady=(6, 0))
        cont.pack(fill="both", expand=True)
        self.t_derivacion = ttk.Treeview(lista, columns=("pos",), show="tree headings", selectmode="browse")
        self.t_derivacion.heading("#0", text="Símbolo", anchor="w")
        self.t_derivacion.heading("pos", text="Lín:Col", anchor="w")
        self.t_derivacion.column("#0", width=470, stretch=True)
        self.t_derivacion.column("pos", width=70, stretch=False, anchor="w")
        self.t_derivacion.tag_configure("terminal", foreground="#1d4ed8")
        self.t_derivacion.tag_configure("epsilon", foreground=GRIS)
        self.t_derivacion.tag_configure("problema", foreground=NARANJA_SINT)
        sy = ttk.Scrollbar(lista, orient="vertical", command=self.t_derivacion.yview)
        self.t_derivacion.configure(yscrollcommand=sy.set)
        sy.pack(side="right", fill="y")
        self.t_derivacion.pack(fill="both", expand=True)
        self.t_derivacion.bind("<<TreeviewSelect>>", self._sel_derivacion)
        mostrar()
        nb.add(f, text="Árbol de derivación")

    def _tab_automata(self, nb):
        f = ttk.Frame(nb, padding=6)
        ttk.Label(f, text=f"Tabla de transiciones δ del AFD: {len(DELTA)} estados × {len(NOMBRES_CLASE)} clases "
                          "(q0–q12 son los del Avance 2; q13–q20 reconocen cadenas, comentarios /* */ e "
                          "identificadores inválidos). Al seleccionar un token se marcan los estados que recorrió.",
                  foreground=GRIS, wraplength=560, justify="left").pack(anchor="w", pady=(0, 6))
        cols = ["q"] + [f"c{i}" for i in range(len(NOMBRES_CLASE))] + ["nombre"]
        self.t_automata = ttk.Treeview(f, columns=cols, show="headings", selectmode="none", height=len(DELTA))
        self.t_automata.heading("q", text="Estado", anchor="w")
        self.t_automata.column("q", width=62, minwidth=50, anchor="w", stretch=False)
        for i, nombre in enumerate(NOMBRES_CLASE):
            self.t_automata.heading(f"c{i}", text=nombre)
            self.t_automata.column(f"c{i}", width=42, minwidth=34, anchor="center", stretch=False)
        self.t_automata.heading("nombre", text="Significado", anchor="w")
        self.t_automata.column("nombre", width=140, minwidth=80, anchor="w", stretch=True)
        self.t_automata.tag_configure("visitado", background=RESALTE)
        self.t_automata.tag_configure("final", background="#86efac")
        for q, fila in enumerate(DELTA):
            nombre = ("→ " if q == 0 else "   ") + f"q{q}" + ("*" if q in ACEPTACION else "")
            celdas = [f"q{d}" if d is not None else "—" for d in fila]
            self.t_automata.insert("", "end", iid=f"q{q}", values=[nombre] + celdas + [NOMBRES_ESTADO[q]])
        sx = ttk.Scrollbar(f, orient="horizontal", command=self.t_automata.xview)
        sy = ttk.Scrollbar(f, orient="vertical", command=self.t_automata.yview)
        self.t_automata.configure(xscrollcommand=sx.set, yscrollcommand=sy.set, height=12)
        self.lbl_recorrido = ttk.Label(f, text="* estado de aceptación   — sin transición",
                                       foreground=GRIS, wraplength=560, justify="left")
        self.lbl_recorrido.pack(side="bottom", anchor="w", pady=(8, 0))
        sx.pack(side="bottom", fill="x")
        sy.pack(side="right", fill="y")
        self.t_automata.pack(fill="both", expand=True)
        nb.add(f, text="Autómata")

    def _atajos(self):
        r = self.root
        r.bind("<F5>", lambda e: self.analizar())
        for mod in ("Control", "Command"):
            r.bind(f"<{mod}-o>", lambda e: self.abrir())
            r.bind(f"<{mod}-s>", lambda e: self.guardar())
            r.bind(f"<{mod}-n>", lambda e: self.nuevo())
            r.bind(f"<{mod}-plus>", lambda e: self.zoom(1))
            r.bind(f"<{mod}-equal>", lambda e: self.zoom(1))
            r.bind(f"<{mod}-minus>", lambda e: self.zoom(-1))
        self.editor.bind("<<Modified>>", self._al_modificar)
        self.editor.bind("<Tab>", lambda e: (self.editor.insert("insert", "    "), "break")[1])
        self.editor.bind("<KeyRelease>", self._mostrar_cursor)
        self.editor.bind("<ButtonRelease-1>", self._mostrar_cursor)

    # ------------------------------------------------------------ editor
    def _scroll_y(self, *args):
        self.editor.yview(*args)
        self.lineas.yview(*args)

    def _sync_scroll(self, barra, primero, ultimo):
        barra.set(primero, ultimo)
        self.lineas.yview_moveto(primero)

    def _actualizar_lineas(self):
        n = int(self.editor.index("end-1c").split(".")[0])
        self.lineas.configure(state="normal", width=max(3, len(str(n))) + 1)
        self.lineas.delete("1.0", "end")
        self.lineas.insert("1.0", "\n".join(str(i).rjust(len(str(n))) for i in range(1, n + 1)))
        self.lineas.configure(state="disabled")
        self.lineas.yview_moveto(self.editor.yview()[0])

    def _al_modificar(self, _evento=None):
        if not self.editor.edit_modified():
            return
        self.editor.edit_modified(False)
        self._actualizar_lineas()
        if self._cargando:
            return
        if not self.modificado:
            self.modificado = True
            self._titulo()
        if self.en_vivo.get():
            if self._pendiente:
                self.root.after_cancel(self._pendiente)
            self._pendiente = self.root.after(350, self.analizar)

    def _mostrar_cursor(self, _evento=None):
        lin, col = self.editor.index("insert").split(".")
        self.lbl_cursor.configure(text=f"Lín {lin}, Col {int(col) + 1}")

    @staticmethod
    def _indice(linea, columna, largo=0):
        base = f"{linea}.{columna - 1}"
        return (base, f"{base}+{largo}c") if largo else base

    def _ir_a(self, linea, columna, largo):
        inicio, fin = self._indice(linea, columna, max(largo, 1))
        self.editor.tag_remove("resaltado", "1.0", "end")
        self.editor.tag_add("resaltado", inicio, fin)
        self.editor.mark_set("insert", inicio)
        self.editor.see(inicio)
        self._mostrar_cursor()

    def _tooltip_error(self, evento):
        pos = self.editor.index(f"@{evento.x},{evento.y}")
        for inicio, fin, e in self.rangos_error:
            if self.editor.compare(inicio, "<=", pos) and self.editor.compare(pos, "<", fin):
                tipo = "Advertencia" if e.es_advertencia else "Error"
                ayuda = (f"¿Quiso decir: {_una_linea(e.correccion.strip())}?" if e.correccion
                         else f"Sugerencia: {e.sugerencia}")
                self.tooltip.mostrar(evento.x_root, evento.y_root,
                                     f"{tipo} {e.codigo} [fase {e.fase}]: {e.mensaje}\n{ayuda}")
                return
        self.tooltip.ocultar()

    # ----------------------------------------------------------- análisis
    def analizar(self):
        self._pendiente = None
        texto = self.editor.get("1.0", "end-1c")
        r = compilar(texto)
        self.resultado = r
        self.tokens, self.diags, self.ast = r.tokens, r.diagnosticos, r.ast
        self._colorear(texto)
        self._llenar_tokens()
        self._llenar_traza()
        self._llenar_derivacion()
        self._llenar_ast()
        self._llenar_tabla_simbolos()
        self._llenar_declaraciones()
        self._llenar_errores()
        self._llenar_secuencia()
        self._marcar_automata(())
        self._actualizar_estado(texto)

    def _colorear(self, texto):
        for tag in list(COLOR_TOKEN) + ["comentario", "error", "error_sint", "error_sem", "advertencia", "resaltado"]:
            self.editor.tag_remove(tag, "1.0", "end")
        for t in self.tokens:
            if t.tipo in COLOR_TOKEN:
                self.editor.tag_add(t.tipo, *self._indice(t.linea, t.columna, len(t.lexema)))
        # Comentarios que el analizador léxico descartó (# … y /* … */)
        for linea, columna, lexema in self.resultado.comentarios:
            self.editor.tag_add("comentario", *self._indice(linea, columna, len(lexema)))
        self.rangos_error = []
        for e in self.diags:
            inicio, fin = self._indice(e.linea, e.columna, max(len(e.lexema), 1))
            self.editor.tag_add(ESTILO_DIAG[clase_diag(e)][0], inicio, fin)
            self.rangos_error.append((inicio, fin, e))

    def _llenar_tokens(self):
        self.t_tokens.delete(*self.t_tokens.get_children())
        for i, t in enumerate(self.tokens):
            self.t_tokens.insert("", "end", iid=str(i), tags=(t.tipo,), values=(
                i + 1, t.tipo, t.codigo, _una_linea(ver_lexema(t)), t.linea, t.columna,
                _una_linea(ver_valor(t)), ver_error(t)))
        self.detalle.configure(text="Selecciona un token para verlo en el programa y en el autómata.")

    def _llenar_tabla_simbolos(self):
        self.t_simbolos.delete(*self.t_simbolos.get_children())
        for e in self.resultado.tabla_simbolos:
            self.t_simbolos.insert("", "end", iid=str(e.numero), tags=(e.tipo_token,), values=(
                e.numero, _una_linea(e.lexema), e.tipo_token, e.linea, e.columna))

    def _llenar_errores(self):
        self.t_errores.delete(*self.t_errores.get_children())
        for i, e in enumerate(self.diags):
            ayuda = f"¿Quiso decir: {_una_linea(e.correccion.strip())}?" if e.correccion else e.sugerencia
            self.t_errores.insert("", "end", iid=str(i), tags=(clase_diag(e),), values=(
                e.codigo, e.fase, f"{e.linea}:{e.columna}", e.mensaje, ayuda))
        n = len(self.diags)
        self.notebook.tab(self.tab_errores, text=f"Diagnósticos ({n})" + ("  ⚠" if n else ""))
        self.detalle_error.configure(text="Haz clic en un diagnóstico para ir a él en el programa."
                                     if n else "Sin errores ni advertencias.")

    def _llenar_ast(self):
        self.t_ast.delete(*self.t_ast.get_children())
        self.nodos_ast = {}

        def agregar(padre, nodo):
            if isinstance(nodo, BloqueSi):
                tags = ("bloque",) if nodo.cerrado else ("abierto",)
            elif isinstance(nodo, Luz):
                tags = (nodo.color,)
            elif etiqueta(nodo).startswith("CONDICION"):
                tags = ("cond",)
            else:
                tags = ()
            nota = self.resultado.anotacion(nodo)
            texto = etiqueta(nodo) + (f"   {nota}" if nota else "")
            iid = self.t_ast.insert(padre, "end", text=texto, open=True, tags=tags)
            self.nodos_ast[iid] = nodo
            for h in hijos(nodo):
                agregar(iid, h)

        raiz = self.t_ast.insert("", "end", text="PROGRAMA", open=True)
        for s in self.ast.sentencias:
            agregar(raiz, s)
        self.dib_ast.dibujar(self.ast, hijos, estilo_ast(self.resultado.anotacion))
        sintacticos = [d for d in self.diags if d.fase in ("léxica", "sintáctica")]
        bloques = sum(isinstance(s, BloqueSi) for s in self.ast.sentencias)
        luces = sum(len(s.luces) if isinstance(s, BloqueSi) else 1 for s in self.ast.sentencias)
        if self.resultado.semantica_ejecutada:
            nota = "  ·  anotado por el análisis semántico"
        else:
            nota = ("\n⚠ AST parcial: se omitieron las instrucciones con errores y no tiene anotaciones; "
                    "corrige primero los errores léxicos y sintácticos" if sintacticos else "")
        self.lbl_ast.configure(text=f"{bloques} bloque{'s' if bloques != 1 else ''} SI  ·  "
                                    f"{luces} {'luz' if luces == 1 else 'luces'}{nota}")

    def _llenar_traza(self):
        self.t_traza.delete(*self.t_traza.get_children())
        # La cima de la pila está a la derecha: si no cabe, se recorta por la izquierda
        cabe = max(8, int(self.t_traza.column("pila", "width") / self.f_tabla.measure("0")) - 1)
        for i, (n, pila, entrada, accion, _t) in enumerate(self.resultado.traza):
            if len(pila) > cabe:
                pila = "…" + pila[-(cabe - 1):]
            tag = ("error",) if accion.startswith("error") or "producción de error" in accion else (
                ("emparejar",) if accion.startswith("emparejar") else (("aceptar",) if accion == "aceptar" else ()))
            self.t_traza.insert("", "end", iid=str(i), values=(n, pila, entrada, accion), tags=tag)
        for a in NO_TERMINALES:
            self.t_matriz.item(a, tags=())
        errores = sum(1 for fila in self.resultado.traza if fila[3].startswith("error"))
        final = self.resultado.traza[-1][3] if self.resultado.traza else ""
        self.lbl_traza.configure(text=f"{len(self.resultado.traza)} pasos · "
                                      + ("la entrada se aceptó" if final == "aceptar" and not errores else
                                         f"{errores} recuperación{'es' if errores != 1 else ''} en modo pánico"))

    def _llenar_derivacion(self):
        self.t_derivacion.delete(*self.t_derivacion.get_children())
        self.nodos_derivacion = {}

        def agregar(padre, nodo):
            if nodo.simbolo == "ε":
                tags = ("epsilon",)
            elif nodo.estado:
                tags = ("problema",)
            elif nodo.es_terminal:
                tags = ("terminal",)
            else:
                tags = ()
            t = nodo.token
            pos = f"{t.linea}:{t.columna}" if t is not None else ""
            iid = self.t_derivacion.insert(padre, "end", text=etiqueta_derivacion(nodo).split("  (")[0],
                                           values=(pos,), open=True, tags=tags)
            self.nodos_derivacion[iid] = nodo
            for h in nodo.hijos:
                agregar(iid, h)

        raiz = self.resultado.derivacion
        agregar("", raiz)
        self.dib_derivacion.dibujar(raiz, lambda n: n.hijos, estilo_derivacion)
        hojas = [h for h in raiz.hojas() if h.token is not None]
        problemas = sum(1 for n in self.nodos_derivacion.values() if n.estado)
        self.lbl_derivacion.configure(
            text=f"{len(self.nodos_derivacion)} nodos · {len(hojas)} hojas con token"
                 + (f" · ⚠ árbol parcial: {problemas} nodo{'s' if problemas != 1 else ''} con error (en naranja)"
                    if problemas else ""))

    def _llenar_declaraciones(self):
        self.t_declaraciones.delete(*self.t_declaraciones.get_children())
        r = self.resultado
        if not r.semantica_ejecutada:
            self.lbl_declaraciones.configure(text="El análisis semántico no se ejecutó porque hay errores léxicos o "
                                             "sintácticos. Corrígelos para ver la tabla con los usos registrados.")
            return
        for s in r.declaraciones:
            usos = ", ".join(f"{l}:{c}" for l, c in s.usos) or "—"
            self.t_declaraciones.insert("", "end", values=(s.nombre, s.categoria, s.tipo, s.ambito, usos, s.atributos))
        self.lbl_declaraciones.configure(text="En la versión 1 el único sensor es autos; VERDE, AMARILLO y ROJO "
                                         "son acciones integradas que reciben una duración y emiten una luz.")

    def _sel_ast(self, _evento=None):
        sel = self.t_ast.selection()
        if sel and sel[0] in self.nodos_ast:
            self._mostrar_nodo_ast(self.nodos_ast[sel[0]])

    def _mostrar_nodo_ast(self, nodo):
        """Marca en el programa el lugar del nodo (desde el dibujo o desde la lista)."""
        if isinstance(nodo, Programa):
            return
        if True:
            if isinstance(nodo, BloqueSi):
                largo = 2                                   # «SI»
            elif isinstance(nodo, Luz):
                largo = len(nodo.color)
            elif hasattr(nodo, "nombre"):
                largo = len(nodo.nombre)
            elif hasattr(nodo, "valor"):
                largo = len(str(nodo.valor))
            else:                                           # condición: desde su primer operando
                largo = len(getattr(nodo.izquierdo, "nombre", str(getattr(nodo.izquierdo, "valor", ""))))
            self._ir_a(nodo.linea, nodo.columna, largo)

    def _llenar_secuencia(self):
        lineas, actual = [], []
        for t in self.tokens:
            actual.append(t.tipo)
            if t.tipo in ("SALTO", "FIN_ARCHIVO"):
                lineas.append(" ".join(actual))
                actual = []
        self.secuencia.configure(state="normal")
        self.secuencia.delete("1.0", "end")
        self.secuencia.insert("1.0", "\n".join(lineas))
        self.secuencia.configure(state="disabled")

    def _actualizar_estado(self, texto):
        apagado = "#374151"
        colores = [apagado, apagado, apagado]
        if not texto.strip():
            colores[1] = "#f59e0b"
            msg = "Escribe un programa TRAFFIC o abre un ejemplo."
            color = GRIS
        elif self.resultado.errores:
            colores[0] = "#ef4444"
            errores = self.resultado.errores
            por_fase = {}
            for e in errores:
                por_fase[e.fase] = por_fase.get(e.fase, 0) + 1
            adjetivo = {"léxica": "léxico", "sintáctica": "sintáctico", "semántica": "semántico"}
            partes = [f"{n} {adjetivo.get(fase, fase)}{'s' if n != 1 else ''}" for fase, n in por_fase.items()]
            n = len(errores)
            msg = f"{n} error{'es' if n != 1 else ''} ({', '.join(partes)}) · pasa el mouse sobre lo marcado"
            color = ROJO_ERROR
        elif self.resultado.advertencias:
            colores[1] = "#f59e0b"
            n = len(self.resultado.advertencias)
            msg = (f"Sin errores · {n} advertencia{'s' if n != 1 else ''} "
                   f"(no impide{'n' if n != 1 else ''} compilar)")
            color = AMBAR_ADV
        else:
            colores[2] = "#22c55e"
            msg = f"Sin errores ni advertencias · {len(self.tokens)} tokens"
            color = "#15803d"
        for luz, c in zip(self.luces, colores):
            self.semaforo.itemconfigure(luz, fill=c)
        self.lbl_estado.configure(text=msg, foreground=color)

    # -------------------------------------------------------- selección
    def _sel_token(self, _evento=None):
        sel = self.t_tokens.selection()
        if not sel:
            return
        t = self.tokens[int(sel[0])]
        if t.tipo != "FIN_ARCHIVO":
            self._ir_a(t.linea, t.columna, len(t.lexema))
        valor = f"  ·  valor {_una_linea(ver_valor(t))}" if ver_valor(t) else ""
        error = f"\nError {t.error.codigo}: {t.error.mensaje}" if t.error else ""
        nombre = f" ({t.nombre} en la tabla de tokens)" if t.nombre != t.tipo else ""
        self.detalle.configure(
            text=f"{t.tipo}{nombre}, código {t.codigo}  ·  {_una_linea(ver_lexema(t))!r}  ·  línea {t.linea}, "
                 f"columna {t.columna}{valor}{error}\nRecorrido en el autómata: {ver_recorrido(t.recorrido)}")
        self._marcar_automata(t.recorrido, f"{t.tipo} {ver_lexema(t)!r}")

    def _sel_traza(self, _evento=None):
        sel = self.t_traza.selection()
        if not sel:
            return
        n, pila, entrada, accion, t = self.resultado.traza[int(sel[0])]
        fila = accion[2:].split(",")[0] if accion.startswith("M[") else None
        for a in NO_TERMINALES:
            self.t_matriz.item(a, tags=("usado",) if a == fila else ())
        if t.tipo != "FIN_ARCHIVO" and t.lexema:
            self._ir_a(t.linea, t.columna, len(t.lexema))
        self.lbl_traza.configure(text=f"Paso {n}: pila {pila}\nToken actual: {t.tipo} {t.lexema!r} en "
                                      f"{t.linea}:{t.columna}\nAcción: {accion}")

    def _sel_derivacion(self, _evento=None):
        sel = self.t_derivacion.selection()
        if sel:
            self._mostrar_nodo_derivacion(self.nodos_derivacion[sel[0]])

    def _mostrar_nodo_derivacion(self, nodo):
        tokens = [t for t in nodo.frontera() if t.lexema]
        self.editor.tag_remove("resaltado", "1.0", "end")
        if tokens:
            inicio = self._indice(tokens[0].linea, tokens[0].columna)
            fin = self._indice(tokens[-1].linea, tokens[-1].columna, len(tokens[-1].lexema))[1]
            self.editor.tag_add("resaltado", inicio, fin)
            self.editor.mark_set("insert", inicio)
            self.editor.see(inicio)
            self._mostrar_cursor()
        if nodo.produccion is not None:
            texto = f"{nodo.simbolo}: se aplicó la producción {nodo.produccion.numero}  {nodo.produccion.texto()}"
        elif nodo.es_terminal and nodo.token is not None:
            texto = f"Terminal {SIMBOLO.get(nodo.simbolo, nodo.simbolo)} emparejado con el token {nodo.token.tipo}"
        else:
            texto = etiqueta_derivacion(nodo)
        if nodo.token is not None and getattr(nodo.token, "original", None) is not None:
            texto += (f"\n⚠ En el programa dice '{nodo.token.original.lexema}' (error léxico "
                      f"{nodo.token.original.error.codigo}); el sintáctico lo corrigió a '{nodo.token.lexema}'")
        estados = {"falta": "se sacó de la pila sin emparejarse (error)",
                   "incompleto": "se sacó de la pila sin expandirse (error)",
                   "error": "producción de error: el bloque se analiza pero el AST lo descarta"}
        if nodo.estado:
            texto += f"\n⚠ {estados[nodo.estado]}"
        self.lbl_derivacion.configure(text=texto + f"\nDeriva: {' '.join(t.lexema for t in tokens) or 'ε'}")

    def _sel_catalogo(self, _evento=None):
        sel = self.t_catalogo.selection()
        if sel:
            e = CATALOGO_SINTACTICO[int(sel[0])]
            if self._confirmar_descartar():
                self.cargar_texto(e.ejemplo + "\n", None)

    def _sel_simbolo(self, _evento=None):
        sel = self.t_simbolos.selection()
        if sel:
            e = self.resultado.tabla_simbolos[int(sel[0]) - 1]
            self._ir_a(e.linea, e.columna, len(e.lexema))

    def _sel_error(self, _evento=None):
        sel = self.t_errores.selection()
        if not sel:
            return
        e = self.diags[int(sel[0])]
        self._ir_a(e.linea, e.columna, len(e.lexema))
        if e.recorrido:
            quien = f"el autómata, en {e.estado}  ({ver_recorrido(e.recorrido)})"
        elif e.fase == "sintáctica":
            quien = f"{e.estado} (analizador predictivo) · categoría: {e.categoria}"
        else:
            quien = f"la regla semántica {e.estado} (sección 6.7)"
        tipo = "Advertencia" if e.es_advertencia else "Error"
        ayuda = (f"¿Quiso decir?  {e.correccion.strip()}" if e.correccion and "\n" not in e.correccion else
                 "¿Quiso decir?\n" + e.correccion if e.correccion else f"Sugerencia: {e.sugerencia}")
        self.detalle_error.configure(
            text=f"{tipo} {e.codigo} en línea {e.linea}, columna {e.columna}: {e.mensaje}\n"
                 f"Lo detectó: {quien}\n{ayuda}")
        self._marcar_automata(e.recorrido, f"error {e.codigo} {e.lexema!r}")

    def _marcar_automata(self, recorrido, que=""):
        visitados = set(recorrido)
        final = recorrido[-1] if recorrido else None
        for q in range(len(DELTA)):
            tags = ("final",) if q == final else (("visitado",) if q in visitados else ())
            self.t_automata.item(f"q{q}", tags=tags)
        if recorrido:
            self.lbl_recorrido.configure(
                text=f"Recorrido de {que}: {ver_recorrido(recorrido)}\n"
                     f"Amarillo: estados visitados · Verde: estado donde se detuvo.\n"
                     f"* estado de aceptación   — sin transición")
        else:
            self.lbl_recorrido.configure(text="* estado de aceptación   — sin transición")

    # ---------------------------------------------------------- archivos
    def _titulo(self):
        nombre = os.path.basename(self.archivo) if self.archivo else "Sin título"
        self.root.title(f"{'● ' if self.modificado else ''}{nombre} — TRAFFIC")

    def _confirmar_descartar(self):
        if not self.modificado:
            return True
        r = messagebox.askyesnocancel("Cambios sin guardar", "¿Quieres guardar los cambios antes de continuar?")
        if r is None:
            return False
        if r:
            return self.guardar()
        return True

    def cargar_texto(self, texto, archivo):
        self._cargando = True
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", texto)
        self.editor.edit_reset()
        self.root.update_idletasks()
        self._al_modificar()
        self._cargando = False
        self.archivo = archivo
        self.modificado = False
        self._titulo()
        self.editor.mark_set("insert", "1.0")
        self.editor.focus_set()
        self.analizar()

    def cargar_ejemplo(self, ruta):
        if not self._confirmar_descartar():
            return
        try:
            with open(ruta, encoding="utf-8-sig") as f:
                self.cargar_texto(f.read(), None)
        except (OSError, UnicodeDecodeError) as e:
            messagebox.showerror("No se pudo abrir el ejemplo", str(e))

    def nuevo(self):
        if self._confirmar_descartar():
            self.cargar_texto("", None)

    def abrir(self):
        if not self._confirmar_descartar():
            return
        ruta = filedialog.askopenfilename(
            title="Abrir programa TRAFFIC",
            initialdir=EJEMPLOS_DIR,
            filetypes=[("Programas TRAFFIC", "*.trf"), ("Texto", "*.txt"), ("Todos los archivos", "*.*")])
        if not ruta:
            return
        try:
            with open(ruta, encoding="utf-8-sig") as f:      # -sig: quita el BOM si lo hay
                texto = f.read()
        except UnicodeDecodeError:
            messagebox.showerror("TR-E001", f"{os.path.basename(ruta)} no está en UTF-8.\n"
                                            "Guárdalo como UTF-8 e intenta de nuevo.")
            return
        except OSError as e:
            messagebox.showerror("No se pudo abrir", str(e))
            return
        self.cargar_texto(texto, ruta)

    def guardar(self):
        if not self.archivo:
            ruta = filedialog.asksaveasfilename(
                title="Guardar programa TRAFFIC", defaultextension=".trf",
                filetypes=[("Programas TRAFFIC", "*.trf"), ("Todos los archivos", "*.*")])
            if not ruta:
                return False
            self.archivo = ruta
        try:
            with open(self.archivo, "w", encoding="utf-8", newline="\n") as f:
                f.write(self.editor.get("1.0", "end-1c"))
        except OSError as e:
            messagebox.showerror("No se pudo guardar", str(e))
            return False
        self.modificado = False
        self._titulo()
        return True

    def zoom(self, paso):
        self.tam = min(28, max(9, self.tam + paso))
        for f in (self.f_codigo, self.f_negrita, self.f_italica):
            f.configure(size=self.tam)

    def salir(self):
        if self._confirmar_descartar():
            self.root.destroy()


def main():
    if sys.platform == "win32":                 # texto nítido en pantallas con escala
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
