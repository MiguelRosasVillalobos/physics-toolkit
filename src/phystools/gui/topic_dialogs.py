"""Explicit topic editing, combined map filters and evidence dialogs."""
import tkinter as tk
import sqlite3
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
import webbrowser

from phystools.references.graph import filter_graph
from phystools.references.topics import clean_topics, compare_topics, external_keywords, topic_catalog


def scroll_tree(parent, columns, headings, widths, **kwargs):
    frame = ttk.Frame(parent)
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(0, weight=1)
    tree = ttk.Treeview(frame, columns=columns, show="headings", **kwargs)
    for key, label, width in zip(columns, headings, widths):
        tree.heading(key, text=label)
        tree.column(key, width=width, minwidth=45, stretch=key == columns[0])
    tree.grid(row=0, column=0, sticky="nsew")
    vertical = ttk.Scrollbar(frame, command=tree.yview)
    vertical.grid(row=0, column=1, sticky="ns")
    horizontal = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
    horizontal.grid(row=1, column=0, sticky="ew")
    tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    return frame, tree


class TopicEditor(tk.Toplevel):
    def __init__(self, parent, store, papers, on_saved, show_error):
        super().__init__(parent)
        self.title("Editar mis temas")
        self.transient(parent.winfo_toplevel())
        self.store, self.papers = store, papers
        self.on_saved, self.show_error = on_saved, show_error
        self.geometry("680x590")
        self.minsize(550, 440)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        body = ttk.Frame(self, padding=16)
        body.grid(row=0, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(6, weight=1)
        count = len(papers)
        ttk.Label(body, text=f"Mis temas · {count} artículos", style="PlotTitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(body, text="Se guardan por artículo y se comparten entre tus bibliografías.\n"
                  "Separa los temas con punto y coma o una línea por tema.", wraplength=620,
                  style="Muted.TLabel").grid(row=1, column=0, sticky="ew", pady=(6, 10))
        self.text = ScrolledText(body, height=4, wrap="word", font="TkTextFont")
        self.text.grid(row=2, column=0, sticky="ew")
        self.mode = tk.StringVar(self, "Reemplazar" if count == 1 else "Añadir")
        if count == 1:
            labels = store.personal_topics().get(next(iter(papers)), {})
            self.text.insert("1.0", "; ".join(labels.values()))
        controls = ttk.Frame(body)
        controls.grid(row=3, column=0, sticky="ew", pady=8)
        ttk.Label(controls, text="Operación:").pack(side="left", padx=(0, 8))
        ttk.Combobox(controls, textvariable=self.mode, values=("Añadir", "Retirar", "Reemplazar"), state="readonly", width=13).pack(side="left")
        ttk.Label(controls, text="Reemplazar sustituye todos los temas personales.", style="Muted.TLabel").pack(side="left", padx=8)
        existing = ttk.Frame(body)
        existing.grid(row=4, column=0, sticky="ew", pady=(0, 8))
        existing.columnconfigure(0, weight=1)
        self.known = ttk.Combobox(existing, values=store.known_topics(), state="readonly")
        self.known.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ttk.Button(existing, text="Insertar tema existente", command=lambda: self.insert_labels([self.known.get()])).grid(row=0, column=1)
        ttk.Label(body, text="Palabras externas (proveedor / procedencia)", style="Muted.TLabel").grid(row=5, column=0, sticky="w", pady=(0, 4))
        frame, self.keywords = scroll_tree(body, ("value", "source"), ("Palabra clave", "Vocabulario / fuente"), (350, 200), height=5, selectmode="extended")
        frame.grid(row=6, column=0, sticky="nsew")
        self.keyword_values = {}
        values = sorted({item for paper in papers.values() for item in external_keywords(paper)})
        for index, (value, source) in enumerate(values):
            self.keywords.insert("", "end", iid=str(index), values=(value, source))
            self.keyword_values[str(index)] = value
        actions = ttk.Frame(body)
        actions.grid(row=7, column=0, sticky="ew", pady=(10, 0))
        ttk.Button(actions, text="Copiar palabras seleccionadas", command=self.adopt).pack(side="left")
        ttk.Button(actions, text="Guardar", command=self.save, style="Primary.TButton").pack(side="right")
        ttk.Button(actions, text="Cancelar", command=self.destroy).pack(side="right", padx=8)
        self.grab_set()
        self.text.focus_set()

    def insert_labels(self, labels):
        try:
            current = clean_topics(self.text.get("1.0", "end"))
            current.update(clean_topics(labels))
        except ValueError as exc:
            self.show_error(exc)
            return
        self.text.delete("1.0", "end")
        self.text.insert("1.0", "; ".join(current.values()))

    def adopt(self):
        self.insert_labels([self.keyword_values[key] for key in self.keywords.selection()])

    def save(self):
        modes = {"Añadir": "add", "Retirar": "remove", "Reemplazar": "replace"}
        try:
            self.store.set_topics(self.papers, self.text.get("1.0", "end"), modes[self.mode.get()])
            self.on_saved()
        except (ValueError, sqlite3.Error) as exc:
            self.show_error(exc)
            return
        self.destroy()


class KeywordLoadDialog(tk.Toplevel):
    def __init__(self, parent, count, on_start):
        super().__init__(parent)
        self.title("Cargar palabras clave")
        self.transient(parent.winfo_toplevel())
        self.on_start = on_start
        self.provider = tk.StringVar(self, "INSPIRE y OpenAlex")
        self.force = tk.BooleanVar(self, False)
        body = ttk.Frame(self, padding=20)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"Completar palabras de {count} artículos", style="PlotTitle.TLabel").pack(anchor="w")
        ttk.Label(body, text="Se usa la selección de la tabla o, si no hay selección, todos los artículos visibles.\n"
                  "INSPIRE actualiza palabras existentes. OpenAlex consulta por DOI y aporta etiquetas automáticas.\n"
                  "Estas consultas son gratuitas; OpenAlex no se busca por título cuando falta DOI.",
                  wraplength=510).pack(anchor="w", pady=12)
        ttk.Combobox(body, textvariable=self.provider, values=("INSPIRE y OpenAlex", "OpenAlex", "INSPIRE"),
                     state="readonly", width=24).pack(fill="x")
        ttk.Checkbutton(body, text="Volver a consultar las fichas ya revisadas", variable=self.force).pack(anchor="w", pady=12)
        ttk.Button(body, text="Cargar en segundo plano", command=self.start, style="Primary.TButton").pack(fill="x")
        ttk.Button(body, text="Cancelar", command=self.destroy).pack(fill="x", pady=(8, 0))
        self.grab_set()

    def start(self):
        providers = {"INSPIRE y OpenAlex": ("inspire", "openalex"), "OpenAlex": ("openalex",), "INSPIRE": ("inspire",)}
        self.on_start(providers[self.provider.get()], self.force.get())
        self.destroy()


class MapFilterDialog(tk.Toplevel):
    def __init__(self, parent, explorer):
        super().__init__(parent)
        self.title("Filtrar el mapa")
        self.transient(parent.winfo_toplevel())
        self.explorer = explorer
        self.geometry("550x540")
        self.minsize(470, 450)
        body = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(3, weight=1)
        years = ttk.Frame(body)
        years.grid(row=0, column=0, sticky="ew")
        self.lower = tk.StringVar(self, explorer.lower.get())
        self.upper = tk.StringVar(self, explorer.upper.get())
        self.unknown = tk.BooleanVar(self, explorer.unknown.get())
        for label, variable in (("Desde", self.lower), ("hasta", self.upper)):
            ttk.Label(years, text=label).pack(side="left", padx=(0, 5))
            ttk.Entry(years, textvariable=variable, width=7).pack(side="left", padx=(0, 12))
        ttk.Checkbutton(years, text="Incluir sin año", variable=self.unknown).pack(side="left")
        ttk.Label(body, text=f"Temas disponibles · Fuente: {explorer.topic_source.get()}\n"
                  "Ctrl o Mayús para seleccionar varios; sin selección se incluyen todos.",
                  style="Muted.TLabel", wraplength=500).grid(row=1, column=0, sticky="ew", pady=12)
        self.match = tk.StringVar(self, "Cualquiera" if explorer.topic_match == "any" else "Todos")
        ttk.Combobox(body, textvariable=self.match, values=("Cualquiera", "Todos"), state="readonly", width=15).grid(row=2, column=0, sticky="w", pady=(0, 8))
        frame, self.tree = scroll_tree(body, ("topic", "count"), ("Tema", "Artículos"), (370, 80), selectmode="extended")
        frame.grid(row=3, column=0, sticky="nsew")
        self.keys = {}
        for index, (key, label, count) in enumerate(topic_catalog(explorer.topics)):
            iid = str(index)
            self.keys[iid] = key
            self.tree.insert("", "end", iid=iid, values=(label, count))
            if key in explorer.selected_topics:
                self.tree.selection_add(iid)
        actions = ttk.Frame(body)
        actions.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        ttk.Button(actions, text="Sin selección", command=lambda: self.tree.selection_remove(self.tree.selection())).pack(side="left")
        ttk.Button(actions, text="Aplicar filtros", command=self.apply, style="Primary.TButton").pack(side="right")
        self.grab_set()

    def apply(self):
        try:
            filter_graph(self.explorer.papers, self.explorer.edges, self.lower.get(), self.upper.get(), self.unknown.get())
        except ValueError as exc:
            self.explorer.show_error(exc)
            return
        self.explorer.lower.set(self.lower.get())
        self.explorer.upper.set(self.upper.get())
        self.explorer.unknown.set(self.unknown.get())
        self.explorer.selected_topics = {self.keys[iid] for iid in self.tree.selection()}
        self.explorer.topic_match = "any" if self.match.get() == "Cualquiera" else "all"
        self.explorer.apply_filter()
        self.destroy()


class TopicComparisonDialog(tk.Toplevel):
    def __init__(self, parent, store, bibliography_id, papers, edges, topics, keys, names, scope):
        super().__init__(parent)
        comparison = compare_topics(papers, edges, topics, *keys)
        self.title("Comparar temas · Evidencia local")
        self.transient(parent.winfo_toplevel())
        self.geometry("820x620")
        self.minsize(640, 480)
        self.papers = papers
        self.scope = scope
        body = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(2, weight=1)
        ttk.Label(body, text=f"{names[0]}  ↔  {names[1]}", style="PlotTitle.TLabel", wraplength=760).grid(row=0, column=0, sticky="ew")
        rows = [f"Ámbito: {scope}. {len(papers)} artículos cargados.",
                f"Tema A: {len(comparison.a)} artículos · Tema B: {len(comparison.b)} · Ambos: {len(comparison.shared)}",
                f"Citas A → B: {len(comparison.a_to_b)} · B → A: {len(comparison.b_to_a)}",
                "Las citas cruzadas cuentan solo los grupos exclusivos (A sin B y B sin A)."]
        relevant = comparison.a | comparison.b
        for direction, label in (("references", "referencias"), ("citations", "citas")):
            states = [store.expansion_state(bibliography_id, key, direction) for key in relevant]
            queried = sum(state["total"] is not None for state in states)
            complete = sum(state["total"] is not None and state["next_page"] is None and state["total"] <= 10000 for state in states)
            rows.append(f"{label.capitalize()}: consultadas en {queried}/{len(relevant)} artículos; páginas agotadas en {complete}.")
        untagged = sum(not topics.get(key) for key in papers)
        rows.append(f"Sin tema en este ámbito: {untagged}/{len(papers)}. Compara sobre el corpus cargado, sin el filtro de texto/temas.")
        ttk.Label(body, text="\n".join(rows), wraplength=760, justify="left").grid(row=1, column=0, sticky="ew", pady=12)
        frame, self.tree = scroll_tree(body, ("title", "evidence", "year"), ("Artículo", "Evidencia", "Año"), (440, 210, 60), selectmode="browse")
        frame.grid(row=2, column=0, sticky="nsew")
        evidence = {key: {"Ambos temas"} for key in comparison.shared}
        for label, links in (("Cita A → B", comparison.a_to_b), ("Cita B → A", comparison.b_to_a)):
            for source, target in links:
                evidence.setdefault(source, set()).add(label + " (origen)")
                evidence.setdefault(target, set()).add(label + " (destino)")
        for key in sorted(evidence, key=lambda key: papers[key].title.casefold()):
            self.tree.insert("", "end", iid=key, values=(papers[key].title, "; ".join(sorted(evidence[key])), papers[key].year))
        self.tree.bind("<Double-1>", self.open_selected)
        ttk.Label(body, text="Pocos enlaces o ninguno son una observación local, no una brecha demostrada. "
                  "Revisa cobertura, vocabulario y contenido de los artículos antes de formular una hipótesis.",
                  style="Muted.TLabel", wraplength=760).grid(row=3, column=0, sticky="ew", pady=(12, 0))
        self.grab_set()

    def open_selected(self, _event=None):
        selected = self.tree.selection()
        if selected:
            webbrowser.open(self.papers[selected[0]].url)
