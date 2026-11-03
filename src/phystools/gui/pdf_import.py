"""Page selection and local PDF rasterization through Poppler."""
from pathlib import Path
import os
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import messagebox, ttk
import matplotlib.image as mpimg


def _poppler(program, arguments):
    executable = shutil.which(program)
    if executable is None:
        raise RuntimeError("Para importar PDF instala Poppler (pdfinfo y pdftoppm).")
    result = subprocess.run([executable, *map(str, arguments)], capture_output=True, text=True,
                            timeout=60, env={**os.environ, "LC_ALL": "C"})
    if result.returncode:
        raise ValueError(result.stderr.strip() or "No se pudo leer el PDF.")
    return result.stdout


def pdf_page_count(path):
    info = _poppler("pdfinfo", [path])
    match = re.search(r"^Pages:\s+(\d+)", info, re.MULTILINE)
    if match is None:
        raise ValueError("No se pudo obtener el número de páginas del PDF.")
    return int(match.group(1))


def render_pdf_page(path, page, dpi):
    if isinstance(page, bool) or isinstance(dpi, bool) or int(page) != page or int(dpi) != dpi:
        raise ValueError("La página y la resolución deben ser enteros.")
    if not 72 <= dpi <= 600:
        raise ValueError("La resolución debe estar entre 72 y 600 dpi.")
    count = pdf_page_count(path)
    if not 1 <= page <= count:
        raise ValueError(f"La página debe estar entre 1 y {count}.")
    info = _poppler("pdfinfo", ["-f", page, "-l", page, path])
    size = re.search(r"(?:Page\s+\d+\s+size|Page size):\s+([\d.]+)\s+x\s+([\d.]+)\s+pts", info)
    if size is None:
        raise ValueError("No se pudo determinar el tamaño de la página.")
    width, height = map(float, size.groups())
    if width * height * (dpi / 72)**2 > 25_000_000:
        raise ValueError("Esta página produciría más de 25 millones de píxeles. Elige una resolución menor.")
    with TemporaryDirectory(prefix="digitlab-pdf-") as directory:
        prefix = Path(directory) / "page"
        _poppler("pdftoppm", ["-f", page, "-l", page, "-r", dpi, "-singlefile", "-png", path, prefix])
        return mpimg.imread(prefix.with_suffix(".png"))


class PdfImportDialog(tk.Toplevel):
    def __init__(self, parent, path, page_count):
        super().__init__(parent)
        self.title("Importar página de PDF")
        self.transient(parent)
        self.result = None
        self.page_count = page_count
        self.page = tk.StringVar(self, "1")
        self.dpi = tk.StringVar(self, "300")
        body = ttk.Frame(self, padding=20)
        body.grid(sticky="nsew")
        body.columnconfigure(1, weight=1)
        ttk.Label(body, text=Path(path).name, style="PlotTitle.TLabel", wraplength=400).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(body, text=f"{page_count} páginas · El proyecto guardará la imagen de la página.",
                  style="Muted.TLabel", wraplength=400).grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 16))
        for row, (label, variable, lower, upper) in enumerate((("Página", self.page, 1, page_count), ("Resolución (dpi)", self.dpi, 72, 600)), start=2):
            ttk.Label(body, text=label).grid(row=row, column=0, sticky="w", pady=6)
            ttk.Spinbox(body, textvariable=variable, from_=lower, to=upper, width=12).grid(row=row, column=1, sticky="ew", padx=(12, 0), pady=6)
        actions = ttk.Frame(body)
        actions.grid(row=4, column=0, columnspan=2, sticky="e", pady=(16, 0))
        ttk.Button(actions, text="Cancelar", command=self.destroy).pack(side="left", padx=6)
        ttk.Button(actions, text="Importar página", style="Primary.TButton", command=self._accept).pack(side="left")
        self.bind("<Return>", lambda _e: self._accept())
        self.bind("<Escape>", lambda _e: self.destroy())
        self.grab_set()
        self.resizable(False, False)

    def _accept(self):
        try:
            page, dpi = int(self.page.get()), int(self.dpi.get())
            if not 1 <= page <= self.page_count or not 72 <= dpi <= 600:
                raise ValueError
        except ValueError:
            messagebox.showerror("Valores inválidos", f"Elige una página entre 1 y {self.page_count} y una resolución entre 72 y 600 dpi.", parent=self)
            return
        self.result = page, dpi
        self.destroy()
