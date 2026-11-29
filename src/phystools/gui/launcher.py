"""One entry point for the Physics Toolkit desktop applications."""
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox, ttk

from phystools.gui.theme import configure_theme


APPLICATIONS = (
    ("PlotLab", "Gráficos científicos, funciones y figuras.", "phystools.gui.plot_app"),
    ("FitLab", "Ajuste de modelos a datos experimentales.", "phystools.gui.fit_app"),
    ("DigitLab", "Extracción de puntos desde imágenes y gráficos.", "phystools.gui.digit_app"),
    ("ReferenceLab", "Bibliografías, referencias y mapas de citas.", "phystools.gui.reference_app"),
)


class ToolkitLauncher:
    def __init__(self, root):
        self.root = root
        configure_theme(root)
        root.title("Physics Toolkit")
        root.minsize(510, 470)
        width = min(650, root.winfo_screenwidth() - 80)
        height = min(570, root.winfo_screenheight() - 120)
        x = max(0, (root.winfo_screenwidth() - width) // 2)
        y = max(0, (root.winfo_screenheight() - height) // 2)
        root.geometry(f"{width}x{height}+{x}+{y}")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)

        header = ttk.Frame(root, style="Header.TFrame", padding=(24, 20))
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, text="Physics Toolkit", style="HeaderTitle.TLabel").pack(anchor="w")
        ttk.Label(header, text="Elige una herramienta", style="HeaderSubtitle.TLabel").pack(anchor="w", pady=(4, 0))

        tools = ttk.Frame(root, style="App.TFrame", padding=(18, 14))
        tools.grid(row=1, column=0, sticky="nsew")
        tools.columnconfigure(0, weight=1)
        self.buttons = []
        for index, (name, description, module) in enumerate(APPLICATIONS):
            tools.rowconfigure(index, weight=1)
            card = ttk.Frame(tools, style="Card.TFrame", padding=(16, 10))
            card.grid(row=index, column=0, sticky="nsew", pady=(0, 8))
            card.columnconfigure(0, weight=1)
            ttk.Label(card, text=name, style="PlotTitle.TLabel").grid(row=0, column=0, sticky="w")
            ttk.Label(card, text=description, style="Muted.TLabel", wraplength=360).grid(
                row=1, column=0, sticky="w", pady=(4, 0),
            )
            button = ttk.Button(
                card, text=f"Abrir · {index + 1}", style="Primary.TButton",
                command=lambda selected=module, title=name: self.open_app(selected, title),
            )
            button.grid(row=0, column=1, rowspan=2, padx=(12, 0))
            self.buttons.append(button)
            root.bind(str(index + 1), lambda _event, selected=module, title=name: self.open_app(selected, title))

        ttk.Label(root, text="1–4 para abrir · Esc para cerrar", style="Sidebar.TLabel", padding=(24, 0, 24, 16)).grid(
            row=2, column=0, sticky="w",
        )
        root.bind("<Escape>", lambda _event: root.destroy())
        self.buttons[0].focus_set()

    def open_app(self, module, name):
        try:
            subprocess.Popen([sys.executable, "-m", module], start_new_session=True)
        except OSError as exc:
            messagebox.showerror("No se pudo abrir la herramienta", f"{name}\n{exc}", parent=self.root)
            return
        self.root.destroy()


def main():
    root = tk.Tk(className="PhysicsToolkit")
    ToolkitLauncher(root)
    root.mainloop()


if __name__ == "__main__":
    main()
