"""Topic organization for saved references and the explored citation corpus."""
import sqlite3
import tkinter as tk
from tkinter import simpledialog, ttk
from tkinter.scrolledtext import ScrolledText

from phystools.gui.topic_dialogs import TopicComparisonDialog, TopicEditor, scroll_tree
from phystools.references.graph import filter_graph
from phystools.references.topics import SOURCES, UNTAGGED, assignments, filter_topics, external_keywords, enrichment_status, topic_catalog


class TopicWorkspace(ttk.Frame):
    def __init__(self, parent, store, on_changed, show_error, load_words=None):
        super().__init__(parent, padding=12)
        self.store, self.on_changed, self.show_error = store, on_changed, show_error
        self.bibliography_id = None
        self.papers, self.edges, self.topics, self.visible = {}, set(), {}, {}
        self.topic_keys = {}
        self.selected_topics = set()
        self.source = tk.StringVar(self, "Todas")
        self.scope = tk.StringVar(self, "Bibliografía")
        self.query = tk.StringVar(self)
        self.match = tk.StringVar(self, "Cualquiera")
        self.lower = tk.StringVar(self)
        self.upper = tk.StringVar(self)
        self.unknown = tk.BooleanVar(self, True)
        self.applied_years = ("", "", True)
        self.status = tk.StringVar(self)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        ttk.Label(self, text="Organizar por temas", style="PlotTitle.TLabel").grid(row=0, column=0, sticky="w")
        controls = ttk.Frame(self)
        controls.grid(row=1, column=0, sticky="ew", pady=8)
        for label, variable, values, width in (
            ("Ámbito", self.scope, ("Bibliografía", "Mapa explorado"), 15),
            ("Fuente", self.source, tuple(SOURCES), 11),
            ("Coincidir", self.match, ("Cualquiera", "Todos"), 11),
        ):
            ttk.Label(controls, text=label).pack(side="left", padx=(0, 5))
            combo = ttk.Combobox(controls, textvariable=variable, values=values, state="readonly", width=width)
            combo.pack(side="left", padx=(0, 8))
            combo.bind("<<ComboboxSelected>>", self._source_changed if variable is not self.match else lambda _e: self.filter_table())
        filters = ttk.Frame(self)
        filters.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        filters.columnconfigure(0, weight=1)
        entry = ttk.Entry(filters, textvariable=self.query, width=12)
        entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        entry.bind("<KeyRelease>", lambda _e: self.filter_table())
        entry.bind("<Return>", lambda _e: self.refresh())
        for column, (label, variable) in enumerate((("Desde", self.lower), ("hasta", self.upper)), start=1):
            box = ttk.Frame(filters)
            box.grid(row=0, column=column)
            ttk.Label(box, text=label).pack(side="left", padx=(0, 5))
            year = ttk.Entry(box, textvariable=variable, width=6)
            year.pack(side="left", padx=(0, 8))
            year.bind("<Return>", lambda _e: self.refresh())
        ttk.Checkbutton(filters, text="Sin año", variable=self.unknown).grid(row=0, column=3)
        ttk.Button(filters, text="Aplicar años", command=self.refresh).grid(row=0, column=4, padx=(8, 0))
        panes = ttk.Panedwindow(self, orient="horizontal")
        panes.grid(row=3, column=0, sticky="nsew")
        side = ttk.Frame(panes)
        side.columnconfigure(0, weight=1)
        side.rowconfigure(1, weight=1)
        panes.add(side, weight=0)
        ttk.Label(side, text="Temas · Ctrl / Mayús", style="Muted.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 6))
        frame, self.topic_tree = scroll_tree(side, ("label", "count"), ("Tema", "Art."), (160, 42), height=6, selectmode="extended")
        frame.grid(row=1, column=0, sticky="nsew")
        self.topic_tree.bind("<<TreeviewSelect>>", lambda _e: self.filter_table())
        ttk.Button(side, text="Todos los temas", command=self.clear_topics).grid(row=2, column=0, sticky="ew", pady=(8, 0))
        self.compare_button = ttk.Button(side, text="Comparar dos temas…", command=self.compare)
        self.compare_button.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        right = ttk.Panedwindow(panes, orient="vertical")
        panes.add(right, weight=1)
        frame, self.table = scroll_tree(right, ("title", "year", "personal", "inspire"),
                                        ("Artículo", "Año", "Mis temas", "Palabras externas"), (270, 55, 210, 250), height=7, selectmode="extended")
        right.add(frame, weight=3)
        self.table.bind("<<TreeviewSelect>>", self._selection_changed)
        self.table.bind("<Control-a>", self.select_all)
        self.details = ScrolledText(right, height=3, wrap="word", font="TkTextFont", relief="flat")
        right.add(self.details, weight=1)
        actions = ttk.Frame(self)
        actions.grid(row=4, column=0, sticky="ew", pady=(8, 0))
        self.edit_button = ttk.Button(actions, text="Editar mis temas…", command=self.edit_selected, style="Primary.TButton")
        self.edit_button.pack(side="left", padx=(0, 8))
        self.create_button = ttk.Button(actions, text="Bibliografía con selección…", command=self.create_bibliography)
        self.create_button.pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Seleccionar todo", command=self.select_all).pack(side="left")
        self.load_button = ttk.Button(actions, text="Cargar palabras…", command=load_words)
        self.load_button.pack(side="left", padx=(8, 0))
        ttk.Label(self, textvariable=self.status, style="Status.TLabel", wraplength=650).grid(row=5, column=0, sticky="ew", pady=(8, 0))
        self.filter_table()

    def set_bibliography(self, bibliography_id):
        changed = bibliography_id != self.bibliography_id
        self.bibliography_id = bibliography_id
        if changed:
            self.selected_topics = set()
            self.query.set("")
            self.lower.set("")
            self.upper.set("")
            self.unknown.set(True)
            self.applied_years = ("", "", True)
        self.refresh(apply_years=False)

    def _source_changed(self, _event=None):
        self.selected_topics = set()
        self.topic_tree.selection_remove(self.topic_tree.selection())
        self.refresh(apply_years=False)

    def refresh(self, apply_years=True):
        if self.bibliography_id is None:
            papers, edges = {}, set()
        else:
            papers, edges = self.store.graph_data(self.bibliography_id)
            if self.scope.get() == "Bibliografía":
                members = {p.inspire_id for p in self.store.papers(self.bibliography_id)}
                papers = {key: paper for key, paper in papers.items() if key in members}
        try:
            bounds = (self.lower.get(), self.upper.get(), self.unknown.get()) if apply_years else self.applied_years
            filtered, links = filter_graph(papers, edges, *bounds)
        except ValueError as exc:
            self.show_error(exc)
            return
        self.applied_years = bounds
        self.papers, self.edges = filtered, links
        self.personal = self.store.personal_topics()
        self.topics = assignments(self.papers, self.personal, SOURCES[self.source.get()])
        self.topic_tree.delete(*self.topic_tree.get_children())
        self.topic_keys = {}
        for index, (key, label, count) in enumerate(topic_catalog(self.topics)):
            iid = str(index)
            self.topic_keys[iid] = key
            self.topic_tree.insert("", "end", iid=iid, values=(label, count))
            if key in self.selected_topics:
                self.topic_tree.selection_add(iid)
        self.filter_table()

    def filter_table(self):
        self.selected_topics = {self.topic_keys[iid] for iid in self.topic_tree.selection() if iid in self.topic_keys}
        self.visible, _ = filter_topics(self.papers, self.edges, self.topics, self.selected_topics,
                                       "any" if self.match.get() == "Cualquiera" else "all", self.query.get())
        selected = set(self.table.selection())
        self.table.delete(*self.table.get_children())
        personal = self.store.personal_topics()
        for key, paper in self.visible.items():
            external = "; ".join(value for value, _source in external_keywords(paper))
            self.table.insert("", "end", iid=key, values=(paper.title, paper.year, "; ".join(personal.get(key, {}).values()), external))
            if key in selected:
                self.table.selection_add(key)
        count_without = sum(not labels for labels in self.topics.values())
        self.status.set(f"{len(self.visible)}/{len(self.papers)} artículos · {count_without} sin tema en esta fuente. "
                        "«Cargar palabras» completa fichas antiguas y consulta OpenAlex por DOI.")
        self.compare_button.state(["!disabled" if len(self.selected_topics) == 2 and UNTAGGED not in self.selected_topics else "disabled"])
        self._selection_changed()

    def clear_topics(self):
        self.selected_topics = set()
        self.topic_tree.selection_remove(self.topic_tree.selection())
        self.filter_table()

    def _selection_changed(self, _event=None):
        selected = self.table.selection()
        for button in (self.edit_button, self.create_button):
            button.state(["!disabled" if selected else "disabled"])
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        if len(selected) == 1:
            paper = self.visible[selected[0]]
            labels = self.store.personal_topics().get(paper.inspire_id, {})
            external = "\n".join(f"• {value} [{source}]" for value, source in external_keywords(paper))
            self.details.insert("1.0", f"{paper.title}\nMis temas: {'; '.join(labels.values()) or 'Sin asignar'}\n"
                                f"Palabras externas:\n{external or 'No disponibles en los metadatos locales.'}\n"
                                f"{enrichment_status(paper)}\n\n{paper.abstract}")
        else:
            self.details.insert("1.0", f"{len(selected)} artículos seleccionados. Puedes asignar temas en lote o crear una bibliografía con ellos.")
        self.details.configure(state="disabled")

    def select_all(self, _event=None):
        self.table.selection_set(self.table.get_children())
        self._selection_changed()
        return "break"

    def edit_selected(self):
        papers = {key: self.visible[key] for key in self.table.selection()}
        if papers:
            return TopicEditor(self, self.store, papers, self.on_changed, self.show_error)

    def create_bibliography(self):
        selected = self.table.selection()
        if not selected:
            return
        name = simpledialog.askstring("Bibliografía temática", f"Nombre para {len(selected)} artículos seleccionados:", parent=self)
        if name is not None:
            try:
                self.store.create_bibliography(name, selected)
                self.on_changed()
            except (ValueError, sqlite3.Error) as exc:
                self.show_error(exc)

    def compare(self):
        if len(self.selected_topics) != 2 or UNTAGGED in self.selected_topics:
            return
        keys = sorted(self.selected_topics)
        names = {key: label for key, label, _count in topic_catalog(self.topics)}
        lower, upper, unknown = self.applied_years
        period = f"{lower or '…'}–{upper or '…'}"
        return TopicComparisonDialog(self, self.store, self.bibliography_id, self.papers, self.edges,
                                     self.topics, keys, [names[key] for key in keys],
                                     f"{self.scope.get()}, fuente {self.source.get()}, años {period}, sin año {'incluidos' if unknown else 'excluidos'}")
