"""Rounded image borders for native ttk buttons, shared by all Toolkit windows.

Nine-slice images provide the shape; ttk still owns focus, keyboard activation,
commands and disabled states. Pillow is already required by Matplotlib.
"""
from tkinter import ttk
from PIL import Image, ImageDraw, ImageTk


# Every action has a visible body and outline, including secondary actions.
_ROLES = {
    "TButton": {
        "fill": "#e8f0f4", "hover": "#d8e9ef", "pressed": "#c5dde7",
        "border": "#78919d", "text": "#203b49", "parent": "#ffffff",
    },
    "Primary.TButton": {
        "fill": "#086878", "hover": "#087b8d", "pressed": "#064752",
        "border": "#075664", "text": "#ffffff", "parent": "#ffffff",
    },
    "Accent.TButton": {
        "fill": "#086878", "hover": "#087b8d", "pressed": "#064752",
        "border": "#075664", "text": "#ffffff", "parent": "#ffffff",
    },
    "Secondary.TButton": {
        "fill": "#e8f0f4", "hover": "#d8e9ef", "pressed": "#c5dde7",
        "border": "#78919d", "text": "#203b49", "parent": "#ffffff",
    },
    "Quiet.TButton": {
        "fill": "#e1eaf0", "hover": "#d2e3eb", "pressed": "#bed5e0",
        "border": "#78919d", "text": "#203b49", "parent": "#eef1f1",
    },
    "Danger.TButton": {
        "fill": "#fff0ed", "hover": "#fce0da", "pressed": "#f2c8c0",
        "border": "#b96a5e", "text": "#a02e26", "parent": "#ffffff",
    },
    "Header.TButton": {
        "fill": "#2b5361", "hover": "#366c7c", "pressed": "#1d404d",
        "border": "#709eac", "text": "#ffffff", "parent": "#142f38",
    },
}


def _border_image(root, size, radius, fill, border, focus=None):
    """Draw once at 4x resolution, keeping corners smooth at native display DPI."""
    factor = 4
    image = Image.new("RGBA", (size * factor, size * factor))
    draw = ImageDraw.Draw(image)
    if focus:
        draw.rounded_rectangle((factor, factor, (size - 1) * factor, (size - 1) * factor),
                               radius=(radius + 3) * factor, outline=focus, width=2 * factor)
    inset = max(3, round(size * .075))
    draw.rounded_rectangle((inset * factor, inset * factor, (size - inset) * factor, (size - inset) * factor),
                           radius=radius * factor, fill=fill, outline=border, width=factor)
    image = image.resize((size, size), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(image, master=root)


def configure_buttons(root, style, font):
    """Install rounded skins without replacing widgets or their native bindings."""
    scale = max(.8, float(root.tk.call("tk", "scaling")) / (96 / 72))
    size = round(40 * scale)
    radius = round(11 * scale)
    border_width = round(15 * scale)
    # Images must live as long as their Tcl interpreter, including its dialogs.
    owner = root._root()
    owner.option_add("*TButton.cursor", "hand2")
    assets = getattr(owner, "_phystools_button_assets", {})
    for index, (name, colors) in enumerate(_ROLES.items()):
        element = f"ToolkitRound{index}.border"
        if element not in style.element_names():
            focus = "#81dfeb" if name == "Header.TButton" else "#08778b"
            hover_border = colors["text"] if name == "Danger.TButton" else "#9fcbd5" if name == "Header.TButton" else "#08778b"
            states = {
                "normal": (colors["fill"], colors["border"], None),
                "active": (colors["hover"], hover_border, None),
                "pressed": (colors["pressed"], colors["border"], None),
                "focus": (colors["fill"], colors["border"], focus),
                "active_focus": (colors["hover"], colors["border"], focus),
                "pressed_focus": (colors["pressed"], colors["border"], focus),
                "disabled": ("#e5eaed", "#c1cdd2", None),
            }
            images = {key: _border_image(root, size, radius, fill, border, ring)
                      for key, (fill, border, ring) in states.items()}
            style.element_create(element, "image", images["normal"],
                                 ("disabled", images["disabled"]),
                                 ("pressed", "focus", images["pressed_focus"]),
                                 ("active", "focus", images["active_focus"]),
                                 ("focus", images["focus"]),
                                 ("pressed", images["pressed"]),
                                 ("active", images["active"]),
                                 border=border_width, padding=0, sticky="nswe")
            assets[element] = images
        style.layout(name, [(element, {"sticky": "nswe", "children": [
            ("Button.padding", {"sticky": "nswe", "children": [("Button.label", {"sticky": "nswe"})]}),
        ]})])
        prominent = name in ("Primary.TButton", "Accent.TButton")
        style.configure(name, padding=(round(14 * scale), round(9 * scale)), anchor="center",
                        background=colors["parent"], foreground=colors["text"],
                        font=(font, 10, "bold" if prominent else "normal"),
                        borderwidth=0, relief="flat", focusthickness=0)
        # The image supplies the fill; the widget background only fills the
        # transparent space outside the rounded corners and focus outline.
        style.map(name, background=[("disabled", colors["parent"]), ("!disabled", colors["parent"])],
                  foreground=[("disabled", "#62747a"), ("!disabled", colors["text"])])
    owner._phystools_button_assets = assets
    _match_parent_background(owner, style)


def _match_parent_background(root, style):
    """Let rounded corners blend into a sidebar as well as a white card."""
    if getattr(root, "_phystools_button_contexts", None) is not None:
        return
    contexts = root._phystools_button_contexts = {}

    def on_map(event):
        button = event.widget
        if not isinstance(button, ttk.Button):
            return
        name = str(button.cget("style")) or "TButton"
        base = contexts.get(name, name)
        parent = button.master
        if isinstance(parent, ttk.Widget):
            parent_style = str(parent.cget("style")) or parent.winfo_class()
            background = style.lookup(parent_style, "background")
        else:
            background = parent.cget("background")
        if not background or background == style.lookup(base, "background"):
            return
        name = f"On{background.replace('#', '')}.{base}"
        if name not in contexts:
            style.configure(name, background=background)
            style.map(name, background=[("disabled", background), ("!disabled", background)])
            contexts[name] = base
        button.configure(style=name)

    root.bind_class("TButton", "<Map>", on_map, add="+")
