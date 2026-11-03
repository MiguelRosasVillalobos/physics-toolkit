"""ReferenceLab: local bibliographies populated by DOI through INSPIRE."""
import argparse
from pathlib import Path
from queue import Empty, Queue
import sqlite3
from threading import Thread
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from tkinter.scrolledtext import ScrolledText
import webbrowser

from phystools.gui.theme import PALETTE, configure_theme
from phystools.gui.widgets import build_header
from phystools.gui.reference_map import CitationExplorer
from phystools.gui.topic_workspace import TopicWorkspace
from phystools.gui.topic_dialogs import TopicEditor, KeywordLoadDialog
from phystools.gui.keyword_loader import KeywordLoader
from phystools.references.openalex import OpenAlexClient
from phystools.references.topics import external_keywords
from phystools.references.inspire import InspireClient, normalize_doi
from phystools.references.store import BibliographyStore, default_database_path


class ReferenceLab:
    def __init__(self, root, database=None, client=None, topic_client=None):
        self.root = root
        self.store = BibliographyStore(database if database is not None else default_database_path())
        self.client = client or InspireClient()
        self.topic_client = topic_client or OpenAlexClient()
        self.active_id = None
        self.paper_rows = {}
        self.results = Queue()
        self.busy = False
        self.closed = False
        self.poll_job = None
        self.library_names = {}
        self.doi = tk.StringVar(root)
        self.status = tk.StringVar(root, "Listo · Los cambios se guardan automáticamente.")
        self.heading = tk.StringVar(root, "Crea una bibliografía para comenzar")
        self.selection_text = tk.StringVar(root, "0 artículos seleccionados")
        configure_theme(root)
        root.title("ReferenceLab — Physics Toolkit")
        root.geometry("1280x800")
        root.minsize(1024, 680)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)
        build_header(root, "ReferenceLab", "Bibliografías locales · Metadatos de INSPIRE")
        self._build_workspace()
        self.keyword_loader = KeywordLoader(root, self.store, self.client, self.topic_client,
                                            self.refresh_libraries, self.status.set, self._keywords_loaded)
        ttk.Label(root, textvariable=self.status, style="Status.TLabel", padding=(16, 9),
                  wraplength=980).grid(row=2, column=0, sticky="ew")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh_libraries()
        self.poll_job = root.after(100, self._poll_results)

    def _build_workspace(self):
        panes = ttk.Panedwindow(self.root, orient="horizontal")
        panes.grid(row=1, column=0, sticky="nsew", padx=12, pady=12)
        side = ttk.Frame(panes, padding=12, width=290, style="Sidebar.TFrame")
        side.columnconfigure(0, weight=1)
        side.rowconfigure(2, weight=1)
        panes.add(side, weight=0)
        self.notebook = ttk.Notebook(panes)
        panes.add(self.notebook, weight=1)
        main = ttk.Frame(self.notebook, padding=16)
        self.notebook.add(main, text="Bibliografía")
        self.explorer = CitationExplorer(self.notebook, self.store, self.client,
                                        self.refresh_libraries, self._error)
        self.notebook.add(self.explorer, text="Mapa de citas")
        self.topic_workspace = TopicWorkspace(self.notebook, self.store, self.refresh_libraries, self._error, self.load_words)
        self.notebook.add(self.topic_workspace, text="Temas")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(3, weight=1)
        self.root.after_idle(lambda: panes.sashpos(0, 290))

        ttk.Label(side, text="BIBLIOGRAFÍAS", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Button(side, text="+ Nueva bibliografía", command=self.new_bibliography,
                   style="Primary.TButton").grid(row=1, column=0, sticky="ew", pady=(12, 12))
        libraries_frame = ttk.Frame(side)
        libraries_frame.grid(row=2, column=0, sticky="nsew")
        libraries_frame.columnconfigure(0, weight=1)
        libraries_frame.rowconfigure(0, weight=1)
        self.libraries = ttk.Treeview(libraries_frame, columns=("count",), selectmode="extended", height=8)
        self.libraries.heading("#0", text="Nombre")
        self.libraries.heading("count", text="Art.")
        self.libraries.column("#0", width=185, minwidth=100)
        self.libraries.column("count", width=46, minwidth=40, stretch=False, anchor="e")
        self.libraries.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(libraries_frame, command=self.libraries.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.libraries.configure(yscrollcommand=scroll.set)
        self.libraries.bind("<<TreeviewSelect>>", self._library_selected)
        actions = ttk.Frame(side, style="Sidebar.TFrame")
        actions.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        actions.columnconfigure((0, 1), weight=1)
        self.rename_button = ttk.Button(actions, text="Renombrar", command=self.rename_bibliography)
        self.rename_button.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.delete_button = ttk.Button(actions, text="Eliminar", command=self.delete_bibliography)
        self.delete_button.grid(row=0, column=1, sticky="ew")
        self.merge_button = ttk.Button(side, text="Unir en una nueva…", command=self.merge_bibliographies)
        self.merge_button.grid(row=4, column=0, sticky="ew", pady=(10, 0))
        ttk.Label(side, text="Ctrl o Mayús: selecciona varias\nbibliografías para unirlas.\nLos originales se conservan.",
                  style="Sidebar.TLabel", wraplength=250).grid(row=5, column=0, sticky="w", pady=(10, 0))

        ttk.Label(main, textvariable=self.heading, style="PlotTitle.TLabel", wraplength=650).grid(
            row=0, column=0, sticky="ew", pady=(0, 16))
        importer = ttk.LabelFrame(main, text="Añadir artículo por DOI", style="Card.TLabelframe")
        importer.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        importer.columnconfigure(0, weight=1)
        self.doi_entry = ttk.Entry(importer, textvariable=self.doi)
        self.doi_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        self.doi_entry.bind("<Return>", lambda _event: self.add_doi())
        self.add_button = ttk.Button(importer, text="Añadir desde INSPIRE", command=self.add_doi,
                                     style="Primary.TButton")
        self.add_button.grid(row=0, column=1, sticky="e")
        ttk.Label(importer, text="Acepta DOI o enlace https://doi.org/… · Las referencias guardadas se reutilizan sin conexión.",
                  style="Muted.TLabel", wraplength=620).grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))

        toolbar = ttk.Frame(main)
        toolbar.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        toolbar.columnconfigure(0, weight=1)
        ttk.Label(toolbar, textvariable=self.selection_text, style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Button(toolbar, text="Seleccionar todo", command=self.select_all).grid(row=0, column=1)
        self.explore_button = ttk.Button(toolbar, text="Explorar selección →", command=self.explore_selection)
        self.explore_button.grid(row=0, column=2, padx=(8, 0))
        self.tags_button = ttk.Button(toolbar, text="Temas…", command=self.edit_selected_topics)
        self.tags_button.grid(row=0, column=3, padx=(8, 0))

        contents = ttk.Panedwindow(main, orient="vertical")
        contents.grid(row=3, column=0, sticky="nsew")
        table_frame = ttk.Frame(contents)
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)
        contents.add(table_frame, weight=3)
        columns = ("year", "title", "authors", "doi")
        self.papers = ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="extended", height=8)
        for name, label, width in (("year", "Año", 55), ("title", "Artículo", 330),
                                   ("authors", "Autores", 175), ("doi", "DOI", 210)):
            self.papers.heading(name, text=label)
            self.papers.column(name, width=width, minwidth=width if name == "year" else 100,
                               stretch=name == "title")
        self.papers.grid(row=0, column=0, sticky="nsew")
        yscroll = ttk.Scrollbar(table_frame, command=self.papers.yview)
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll = ttk.Scrollbar(table_frame, orient="horizontal", command=self.papers.xview)
        xscroll.grid(row=1, column=0, sticky="ew")
        self.papers.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.papers.bind("<<TreeviewSelect>>", self._paper_selected)
        self.papers.bind("<Control-a>", self.select_all)
        self.papers.bind("<Double-1>", lambda _event: self.open_article())
        details_frame = ttk.LabelFrame(contents, text="Detalle del artículo", style="Card.TLabelframe")
        contents.add(details_frame, weight=1)
        self.details = ScrolledText(details_frame, height=6, wrap="word", relief="flat", borderwidth=0,
                                   background=PALETTE["surface"], foreground=PALETTE["text"], font="TkTextFont")
        self.details.pack(fill="both", expand=True)
        self._set_details("Añade un DOI para comenzar. Selecciona artículos con Ctrl o Mayús para crear otra bibliografía.")

        transfers = ttk.Frame(main)
        transfers.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        transfers.columnconfigure((0, 1, 2, 3), weight=1)
        self.subset_button = ttk.Button(transfers, text="Crear con selección…", command=self.create_from_selection)
        self.subset_button.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.copy_button = ttk.Button(transfers, text="Copiar a…", command=self.copy_selection)
        self.copy_button.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        self.remove_button = ttk.Button(transfers, text="Quitar selección", command=self.remove_selection)
        self.remove_button.grid(row=0, column=2, sticky="ew", padx=(0, 8))
        self.open_button = ttk.Button(transfers, text="Abrir en INSPIRE ↗", command=self.open_article)
        self.open_button.grid(row=0, column=3, sticky="ew")

    def _error(self, exc):
        self.status.set(str(exc))
        messagebox.showerror("ReferenceLab", str(exc), parent=self.root)

    def _run(self, action):
        try:
            return action()
        except (ValueError, sqlite3.Error, OSError) as exc:
            self._error(exc)
            return None

    @staticmethod
    def _enabled(widget, enabled):
        widget.state(["!disabled" if enabled else "disabled"])

    def _update_actions(self):
        libraries = self.libraries.selection()
        selected = self.papers.selection()
        self._enabled(self.add_button, self.active_id is not None and not self.busy)
        self._enabled(self.doi_entry, self.active_id is not None and not self.busy)
        self._enabled(self.rename_button, len(libraries) == 1)
        self._enabled(self.delete_button, len(libraries) == 1)
        self._enabled(self.merge_button, len(libraries) >= 2)
        for button in (self.subset_button, self.copy_button, self.remove_button):
            self._enabled(button, bool(selected))
        self._enabled(self.open_button, len(selected) == 1)
        self._enabled(self.explore_button, len(selected) == 1)
        self._enabled(self.tags_button, bool(selected))
        self.selection_text.set(f"{len(self.paper_rows)} artículos · {len(selected)} seleccionados")

    def refresh_libraries(self, select_id=None):
        selected = select_id if select_id is not None else self.active_id
        self.library_names = {row["id"]: row["name"] for row in self.store.bibliographies()}
        self.libraries.delete(*self.libraries.get_children())
        for row in self.store.bibliographies():
            self.libraries.insert("", "end", iid=str(row["id"]), text=row["name"], values=(row["count"],))
        if selected not in self.library_names:
            selected = next(iter(self.library_names), None)
        if selected is not None:
            self.libraries.selection_set(str(selected))
            self.libraries.focus(str(selected))
            self.libraries.see(str(selected))
        self.active_id = selected
        self.refresh_papers()

    def _library_selected(self, _event=None):
        selection = self.libraries.selection()
        focus = self.libraries.focus()
        selected = int(focus if focus in selection else selection[0]) if selection else None
        if selected != self.active_id:
            self.active_id = selected
            self.refresh_papers()
        self._update_actions()

    def refresh_papers(self, select_id=None):
        self.papers.delete(*self.papers.get_children())
        self.paper_rows = {p.inspire_id: p for p in self.store.papers(self.active_id)} if self.active_id is not None else {}
        self.heading.set(self.library_names.get(self.active_id, "Crea una bibliografía para comenzar"))
        for paper in self.paper_rows.values():
            self.papers.insert("", "end", iid=paper.inspire_id,
                               values=(paper.year, paper.title, "; ".join(paper.authors), "; ".join(paper.dois)))
        if select_id in self.paper_rows:
            self.papers.selection_set(select_id)
            self.papers.see(select_id)
        self._paper_selected()
        self.explorer.set_bibliography(self.active_id, self.library_names.get(self.active_id, ""))
        self.topic_workspace.set_bibliography(self.active_id)

    def _set_details(self, text):
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", text)
        self.details.configure(state="disabled")

    def _paper_selected(self, _event=None):
        selection = self.papers.selection()
        if len(selection) == 1:
            paper = self.paper_rows[selection[0]]
            topics = "; ".join(self.store.personal_topics().get(paper.inspire_id, {}).values()) or "Sin asignar"
            keywords = "; ".join(value for value, _source in external_keywords(paper)) or "No disponibles en la ficha local"
            self._set_details(f"{paper.title}\n\n{'; '.join(paper.authors) or 'Sin autores informados'}\n"
                              f"{paper.year} · {paper.journal}\nDOI: {'; '.join(paper.dois)}\n"
                              f"{paper.url}\nMis temas: {topics}\nPalabras externas: {keywords}\n\n"
                              f"{paper.abstract or 'INSPIRE no proporciona un resumen para este registro.'}")
        else:
            self._set_details("Selecciona un artículo para ver sus metadatos." if self.paper_rows else
                              "Esta bibliografía está vacía. Añade un artículo por DOI o copia artículos de otra bibliografía.")
        self._update_actions()

    def new_bibliography(self):
        name = simpledialog.askstring("Nueva bibliografía", "Nombre:", parent=self.root)
        if name is not None:
            target = self._run(lambda: self.store.create_bibliography(name))
            if target is not None:
                self.refresh_libraries(target)
                self.status.set("Bibliografía creada y guardada.")
                self.doi_entry.focus_set()

    def rename_bibliography(self):
        if self.active_id is None or len(self.libraries.selection()) != 1:
            return
        name = simpledialog.askstring("Renombrar bibliografía", "Nombre:",
                                      initialvalue=self.library_names[self.active_id], parent=self.root)
        if name is not None:
            if self._run(lambda: self.store.rename_bibliography(self.active_id, name)):
                self.refresh_libraries()

    def delete_bibliography(self):
        if self.active_id is None or len(self.libraries.selection()) != 1:
            return
        name = self.library_names[self.active_id]
        if messagebox.askyesno("Eliminar bibliografía", f"¿Eliminar «{name}»?\nLas otras bibliografías conservarán sus artículos.", parent=self.root):
            if self._run(lambda: self.store.delete_bibliography(self.active_id)):
                self.refresh_libraries()

    def merge_bibliographies(self):
        sources = [int(key) for key in self.libraries.selection()]
        if len(sources) < 2:
            return
        name = simpledialog.askstring("Unir bibliografías", "Nombre de la nueva bibliografía (se omiten duplicados):", parent=self.root)
        if name is not None:
            target = self._run(lambda: self.store.merge_bibliographies(name, sources))
            if target is not None:
                self.refresh_libraries(target)
                self.status.set("Unión guardada. Las bibliografías originales se conservan.")

    def select_all(self, _event=None):
        self.papers.selection_set(self.papers.get_children())
        self._paper_selected()
        return "break"

    def create_from_selection(self):
        selected = self.papers.selection()
        if not selected:
            return
        name = simpledialog.askstring("Crear con selección", f"Nombre para la bibliografía de {len(selected)} artículos:", parent=self.root)
        if name is not None:
            target = self._run(lambda: self.store.create_bibliography(name, selected))
            if target is not None:
                self.refresh_libraries(target)
                self.status.set("Selección copiada a una nueva bibliografía.")

    def copy_selection(self):
        selected = self.papers.selection()
        if not selected:
            return
        targets = [(key, name) for key, name in self.library_names.items() if key != self.active_id]
        if not targets:
            self.status.set("Crea otra bibliografía o utiliza «Crear con selección…».")
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Copiar artículos")
        dialog.transient(self.root)
        body = ttk.Frame(dialog, padding=20)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"Copiar {len(selected)} artículos a:").pack(anchor="w")
        combo = ttk.Combobox(body, state="readonly", values=[name for _, name in targets], width=40)
        combo.pack(fill="x", pady=12)
        combo.current(0)

        def copy():
            target = targets[combo.current()][0]
            count = self._run(lambda: self.store.copy_papers(selected, target))
            if count is not None:
                self.refresh_libraries()
                self.status.set(f"{count} artículos añadidos; {len(selected) - count} ya estaban en el destino.")
                dialog.destroy()

        ttk.Button(body, text="Copiar selección", command=copy, style="Primary.TButton").pack(fill="x")
        ttk.Button(body, text="Cancelar", command=dialog.destroy).pack(fill="x", pady=(8, 0))
        dialog.grab_set()
        combo.focus_set()
        self.root.wait_window(dialog)

    def remove_selection(self):
        selected = self.papers.selection()
        if selected and messagebox.askyesno("Quitar artículos", f"¿Quitar {len(selected)} artículos de esta bibliografía?\nLas otras bibliografías los conservarán.", parent=self.root):
            if self._run(lambda: self.store.remove_papers(self.active_id, selected)):
                self.refresh_libraries()
                self.status.set("Selección retirada de esta bibliografía.")

    def open_article(self):
        selected = self.papers.selection()
        if len(selected) == 1:
            webbrowser.open(self.paper_rows[selected[0]].url)

    def explore_selection(self):
        selected = self.papers.selection()
        if len(selected) == 1:
            self.notebook.select(self.explorer)
            self.explorer.focus_paper(selected[0])

    def edit_selected_topics(self):
        papers = {key: self.paper_rows[key] for key in self.papers.selection()}
        if papers:
            return TopicEditor(self.root, self.store, papers, self.refresh_libraries, self._error)

    def load_words(self):
        if self.keyword_loader.busy:
            self.keyword_loader.cancel()
            return
        workspace = self.topic_workspace
        keys = workspace.table.selection() or tuple(workspace.visible)
        papers = {key: workspace.visible[key] for key in keys}
        bibliography_id = self.active_id
        if not papers or bibliography_id is None:
            self.status.set("Selecciona artículos o usa «Mapa explorado» para completar todos los nodos cargados.")
            return

        def start(providers, force):
            if self.keyword_loader.start(bibliography_id, papers, providers, force):
                workspace.load_button.configure(text="Cancelar carga")

        return KeywordLoadDialog(self.root, len(papers), start)

    def _keywords_loaded(self, stats):
        self.topic_workspace.load_button.configure(text="Cargar palabras…")
        outcome = "Carga cancelada" if stats['canceled'] else ("Carga parcial" if stats['errors'] or stats['skipped'] else "Carga terminada")
        message = (f"{outcome} · {stats['saved']} fichas guardadas · "
                   f"{stats['without_data']} sin palabras/coincidencia · {stats['cached']} reutilizadas · "
                   f"{len(stats['errors'])} errores · {stats['skipped']} consultas omitidas por error del proveedor.")
        if stats["errors"]:
            message += " " + stats["errors"][0]
        self.status.set(message)
        self.topic_workspace.status.set(message)

    def add_doi(self):
        if self.busy or self.active_id is None:
            return
        try:
            doi = normalize_doi(self.doi.get())
            cached = self.store.find_doi(doi)
        except (ValueError, sqlite3.Error) as exc:
            self._error(exc)
            return
        target = self.active_id
        if cached:
            self._save_lookup(target, cached, doi, cached=True)
            return
        self.busy = True
        self._update_actions()
        self.status.set(f"Consultando INSPIRE · {doi} → {self.library_names[target]}…")

        def lookup():
            try:
                result = self.client.fetch_doi(doi)
            except Exception as exc:
                result = exc
            # The worker only publishes data; Tk and SQLite stay on the UI thread.
            self.results.put((target, doi, result))

        Thread(target=lookup, daemon=True).start()

    def _save_lookup(self, target, paper, doi, cached=False):
        count = self._run(lambda: self.store.add_paper(target, paper))
        if count is None:
            return
        self.refresh_libraries()
        if self.active_id == target:
            self.refresh_papers(paper.inspire_id)
        if self.doi.get().strip() and normalize_doi(self.doi.get()) == doi:
            self.doi.set("")
        name = self.library_names.get(target, "bibliografía")
        self.status.set(f"{'Artículo añadido a' if count else 'El artículo ya estaba en'} «{name}»."
                        + (" Reutilizado sin conexión." if cached else " Guardado localmente."))

    def _poll_results(self):
        if self.closed:
            return
        try:
            target, doi, result = self.results.get_nowait()
        except Empty:
            pass
        else:
            self.busy = False
            self._update_actions()
            if isinstance(result, Exception):
                self._error(result)
            else:
                self._save_lookup(target, result, doi)
        self.poll_job = self.root.after(100, self._poll_results)

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.poll_job is not None:
            self.root.after_cancel(self.poll_job)
        self.explorer.close()
        self.keyword_loader.close()
        self.store.close()
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description="ReferenceLab: bibliografías locales con INSPIRE")
    parser.add_argument("--database", type=Path, help="Archivo SQLite local alternativo")
    args = parser.parse_args()
    root = tk.Tk()
    try:
        ReferenceLab(root, database=args.database)
    except (ValueError, sqlite3.Error, OSError) as exc:
        messagebox.showerror("ReferenceLab", f"No se pudo abrir la biblioteca:\n{exc}", parent=root)
        root.destroy()
        return
    root.mainloop()


if __name__ == "__main__":
    main()
