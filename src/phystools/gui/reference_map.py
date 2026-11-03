"""Per-bibliography citation exploration. Network workers never touch Tk or SQLite."""
from queue import Empty, Queue
import sqlite3
from threading import Thread
from urllib.parse import quote
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
import webbrowser

from phystools.gui.citation_canvas import CitationCanvas
from phystools.gui.theme import PALETTE
from phystools.references.graph import filter_graph
from phystools.references.topics import SOURCES, assignments, filter_topics, external_keywords, enrichment_status, thematic_layout
from phystools.gui.topic_dialogs import MapFilterDialog, TopicEditor


class CitationExplorer(ttk.Frame):
    def __init__(self, parent, store, client, on_data_change, show_error):
        super().__init__(parent, padding=12)
        self.store, self.client = store, client
        self.on_data_change, self.show_error = on_data_change, show_error
        self.bibliography_id = None
        self.papers, self.edges, self.visible = {}, set(), {}
        self.members = set()
        self.selected = None
        self.busy = False
        self.closed = False
        self.results = Queue()
        self.lower = tk.StringVar(self)
        self.upper = tk.StringVar(self)
        self.unknown = tk.BooleanVar(self, True)
        self.grouping = tk.StringVar(self, "Año")
        self.topic_source = tk.StringVar(self, "Todas")
        self.selected_topics = set()
        self.topic_match = "any"
        self.topics = {}
        self.title = tk.StringVar(self, "Selecciona un artículo para explorar su entorno")
        self.summary = tk.StringVar(self)
        self.progress = tk.StringVar(self, "Se guarda lo explorado para consultarlo sin conexión.")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)
        ttk.Label(self, textvariable=self.title, style="PlotTitle.TLabel", wraplength=650).grid(row=0, column=0, sticky="ew", pady=(0, 8))
        controls = ttk.Frame(self)
        controls.grid(row=1, column=0, sticky="ew")
        self.references_button = ttk.Button(controls, text="Qué cita (+25)", command=lambda: self.expand("references"))
        self.references_button.pack(side="left", padx=(0, 8))
        self.citations_button = ttk.Button(controls, text="Quién lo cita (+25)", command=lambda: self.expand("citations"))
        self.citations_button.pack(side="left")
        ttk.Label(controls, textvariable=self.summary, style="Muted.TLabel").pack(side="right")
        filters = ttk.Frame(self)
        filters.grid(row=2, column=0, sticky="ew", pady=8)
        ttk.Label(filters, text="Organizar").pack(side="left", padx=(0, 5))
        mode = ttk.Combobox(filters, textvariable=self.grouping, values=("Año", "Temas"), state="readonly", width=8)
        mode.pack(side="left", padx=(0, 8))
        mode.bind("<<ComboboxSelected>>", lambda _e: self.apply_filter())
        source = ttk.Combobox(filters, textvariable=self.topic_source, values=tuple(SOURCES), state="readonly", width=10)
        source.pack(side="left", padx=(0, 8))
        source.bind("<<ComboboxSelected>>", self._topic_source_changed)
        self.filters_button = ttk.Button(filters, text="Filtros…", command=self.show_filters)
        self.filters_button.pack(side="left", padx=(0, 5))
        ttk.Button(filters, text="Todos", command=self.clear_filter).pack(side="left")
        ttk.Button(filters, text="Ajustar vista", command=lambda: self.view.fit()).pack(side="right")
        legend = ttk.Frame(self)
        legend.grid(row=3, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(legend, text="● Bibliografía", foreground=PALETTE["accent"]).pack(side="left", padx=(0, 12))
        ttk.Label(legend, text="● Descubierto", foreground=PALETTE["coral"]).pack(side="left", padx=(0, 12))
        self.legend_label = ttk.Label(legend, text="Cita → citado · Columnas por año", style="Muted.TLabel")
        self.legend_label.pack(side="left")

        panes = ttk.Panedwindow(self, orient="vertical")
        panes.grid(row=4, column=0, sticky="nsew")
        self.view = CitationCanvas(panes, self.select_node, self.open_selected)
        panes.add(self.view, weight=4)
        self.details = ScrolledText(panes, height=2, wrap="word", relief="flat", font="TkTextFont")
        panes.add(self.details, weight=1)
        self._set_details("Selecciona un nodo. Rueda: zoom · Arrastra el fondo: desplazar · Arrastra nodos en vertical.\nDoble clic: abrir INSPIRE · Flechas del teclado: cambiar de nodo · Enter: abrir.")
        actions = ttk.Frame(self)
        actions.grid(row=5, column=0, sticky="ew", pady=(8, 0))
        self.add_button = ttk.Button(actions, text="Añadir a bibliografía", command=self.add_selected, style="Primary.TButton")
        self.add_button.pack(side="left", padx=(0, 8))
        self.open_button = ttk.Button(actions, text="INSPIRE ↗", command=self.open_selected)
        self.open_button.pack(side="left", padx=(0, 8))
        self.article_button = ttk.Button(actions, text="DOI/arXiv ↗", command=self.open_article)
        self.article_button.pack(side="left")
        self.edit_topics_button = ttk.Button(actions, text="Mis temas…", command=self.edit_topics)
        self.edit_topics_button.pack(side="left", padx=(8, 0))
        self.metadata_button = ttk.Button(actions, text="Actualizar ficha", command=self.refresh_selected)
        self.metadata_button.pack(side="left", padx=(8, 0))
        ttk.Label(self, textvariable=self.progress, style="Status.TLabel", wraplength=650).grid(row=6, column=0, sticky="ew", pady=(8, 0))
        self._update_actions()
        self.poll_job = self.after(100, self._poll)

    def _set_details(self, text):
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", text)
        self.details.configure(state="disabled")

    def set_bibliography(self, bibliography_id, name=""):
        changed = bibliography_id != self.bibliography_id
        self.bibliography_id = bibliography_id
        if changed:
            self.selected = None
            self.lower.set("")
            self.upper.set("")
            self.unknown.set(True)
            self.selected_topics = set()
            self.progress.set(f"Mapa de «{name}» · Explora un nodo para cargar sus relaciones." if name else "Crea una bibliografía y añade un DOI.")
        if bibliography_id is None:
            self.papers, self.edges, self.members = {}, set(), set()
        else:
            self.papers, self.edges = self.store.graph_data(bibliography_id)
            self.members = {p.inspire_id for p in self.store.papers(bibliography_id)}
        if self.selected not in self.papers:
            self.selected = next(iter(self.papers), None)
        self.apply_filter(fit=changed)

    def focus_paper(self, paper_id):
        self.clear_filter()
        self.select_node(paper_id)

    def apply_filter(self, fit=True):
        try:
            self.topics = assignments(self.papers, self.store.personal_topics(), SOURCES[self.topic_source.get()])
            visible, edges = filter_graph(self.papers, self.edges, self.lower.get(), self.upper.get(), self.unknown.get())
            self.visible, edges = filter_topics(visible, edges, self.topics, self.selected_topics, self.topic_match)
        except ValueError as exc:
            self.show_error(exc)
            return
        if self.selected not in self.visible:
            self.selected = next(iter(self.visible), None)
        layout = thematic_layout(self.visible, self.topics, self.selected_topics) if self.grouping.get() == "Temas" else None
        self.view.set_graph(self.visible, edges, self.members, self.selected, fit=fit, layout=layout, topic_labels=self.topics)
        active = len(self.selected_topics) + bool(self.lower.get()) + bool(self.upper.get()) + (not self.unknown.get())
        self.filters_button.configure(text=f"Filtros ({active})…" if active else "Filtros…")
        self.legend_label.configure(text="Cita → citado · Primer tema alfabético" if layout is not None else "Cita → citado · Columnas por año")
        self.summary.set(f"{len(self.visible)}/{len(self.papers)} nodos · {len(edges)} enlaces")
        self.select_node(self.selected)

    def clear_filter(self):
        self.lower.set("")
        self.upper.set("")
        self.unknown.set(True)
        self.selected_topics = set()
        self.apply_filter()

    def _topic_source_changed(self, _event=None):
        self.selected_topics = set()
        self.apply_filter()

    def show_filters(self):
        return MapFilterDialog(self, self)

    def edit_topics(self):
        if self.selected in self.visible:
            return TopicEditor(self, self.store, {self.selected: self.visible[self.selected]}, self.on_data_change, self.show_error)

    def select_node(self, paper_id):
        self.selected = paper_id if paper_id in self.visible else None
        self.view.selected = self.selected
        self.view.render()
        paper = self.visible.get(self.selected)
        if paper:
            self.title.set(paper.title)
            relation = "Incluido en esta bibliografía" if paper_id in self.members else "Descubierto · Puedes añadirlo a esta bibliografía"
            personal = "; ".join(self.store.personal_topics().get(paper_id, {}).values()) or "Sin asignar"
            keywords = "\n".join(f"• {value} [{source}]" for value, source in external_keywords(paper))
            self._set_details(f"{'; '.join(paper.authors) or 'Sin autores informados'}\n{paper.year or 'Sin año'} · {paper.journal}\n"
                              f"{relation}\nDOI: {'; '.join(paper.dois) or 'No disponible'}\n{paper.url}\n"
                              f"Mis temas: {personal}\nPalabras externas:\n{keywords or 'No disponibles localmente. Usa Cargar palabras en Temas.'}\n"
                              f"{enrichment_status(paper)}\n\n"
                              f"{paper.abstract or 'Sin resumen disponible en INSPIRE.'}")
        else:
            self.title.set("Selecciona un artículo para explorar su entorno")
            self._set_details("No hay nodos visibles. Añade un artículo o revisa el filtro de años.")
        self._update_actions()

    @staticmethod
    def _enable(button, enabled):
        button.state(["!disabled" if enabled else "disabled"])

    def _update_actions(self):
        for direction, button, title in (("references", self.references_button, "Qué cita"),
                                          ("citations", self.citations_button, "Quién lo cita")):
            state = self.store.expansion_state(self.bibliography_id, self.selected, direction) if self.selected else {"next_page": 1, "total": None}
            if state["total"] is None:
                suffix = "(+25)"
            else:
                if direction == "references":
                    loaded = sum(source == self.selected for source, _ in self.edges)
                else:
                    loaded = sum(target == self.selected for _, target in self.edges)
                suffix = f"({loaded}/{state['total']})"
                if state["next_page"] is not None:
                    suffix += " +25"
            button.configure(text=f"{title} {suffix}")
            self._enable(button, self.selected is not None and not self.busy and state["next_page"] is not None)
        self._enable(self.add_button, self.selected is not None and self.selected not in self.members)
        self._enable(self.open_button, self.selected is not None)
        self._enable(self.edit_topics_button, self.selected is not None)
        self._enable(self.metadata_button, self.selected is not None and not self.busy)
        paper = self.papers.get(self.selected)
        self._enable(self.article_button, bool(paper and (paper.dois or paper.metadata.get("arxiv_eprints"))))

    def expand(self, direction):
        if self.busy or self.selected is None:
            return
        target, paper_id = self.bibliography_id, self.selected
        page = self.store.expansion_state(target, paper_id, direction)["next_page"]
        if page is None:
            return
        self.busy = True
        self._update_actions()
        label = "referencias" if direction == "references" else "artículos citantes"
        self.progress.set(f"Consultando {label} · Página {page} · {self.papers[paper_id].title[:70]}…")

        def fetch():
            try:
                result = self.client.fetch_related(paper_id, direction, page)
            except Exception as exc:
                result = exc
            self.results.put((target, paper_id, direction, page, result))

        Thread(target=fetch, daemon=True).start()

    def refresh_selected(self):
        if self.busy or self.selected is None:
            return
        target, paper_id = self.bibliography_id, self.selected
        self.busy = True
        self._update_actions()
        self.progress.set("Actualizando metadatos y palabras clave desde INSPIRE…")

        def fetch():
            try:
                result = self.client.fetch_record(paper_id)
            except Exception as exc:
                result = exc
            self.results.put((target, paper_id, "metadata", 0, result))

        Thread(target=fetch, daemon=True).start()

    def _poll(self):
        if self.closed:
            return
        try:
            target, paper_id, direction, page, result = self.results.get_nowait()
        except Empty:
            pass
        else:
            self.busy = False
            try:
                if isinstance(result, Exception):
                    raise result
                if direction == "metadata":
                    self.store.refresh_metadata(target, paper_id, result)
                else:
                    self.store.save_expansion(target, paper_id, direction, page, result)
                self.on_data_change()
                if target == self.bibliography_id:
                    if direction == "metadata":
                        self.progress.set("Ficha actualizada. Se conservan tus temas personales.")
                    else:
                        end = "Límite de búsqueda de INSPIRE: 10 000 registros." if result.total > 10000 else "Fin de las relaciones indexadas."
                        self.progress.set(f"Página {page} guardada · {len(result.papers)} registros recibidos de {result.total} en INSPIRE. "
                                          + ("Pulsa de nuevo para cargar más." if result.next_page else end)
                                          + " Los filtros solo ocultan nodos; no borran datos.")
            except Exception as exc:
                self.progress.set(str(exc))
                self.show_error(exc)
            self._update_actions()
        self.poll_job = self.after(100, self._poll)

    def add_selected(self):
        if self.selected is None or self.bibliography_id is None:
            return
        try:
            count = self.store.copy_papers([self.selected], self.bibliography_id)
            self.on_data_change()
            self.progress.set("Artículo añadido a la bibliografía." if count else "El artículo ya estaba en la bibliografía.")
        except (ValueError, sqlite3.Error) as exc:
            self.show_error(exc)

    def open_selected(self):
        if self.selected in self.visible:
            webbrowser.open(self.visible[self.selected].url)

    def open_article(self):
        paper = self.visible.get(self.selected)
        if paper and paper.dois:
            webbrowser.open("https://doi.org/" + quote(paper.dois[0], safe="/"))
        elif paper and paper.metadata.get("arxiv_eprints"):
            webbrowser.open("https://arxiv.org/abs/" + paper.metadata["arxiv_eprints"][0]["value"])

    def close(self):
        self.closed = True
        self.after_cancel(self.poll_job)
