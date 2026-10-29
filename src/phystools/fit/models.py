"""
Preset fitting models.
"""
DEFAULT_PRESET = "padé par con exp(g)"
PRESET_MODELS = {
    "padé par con exp(g)": {
        "expression": (
            "x0 + x**2*(a + b*x**2)/(1 + exp(g)*x**2)"
        ),
        "defaults": {
            "x0": (0.0, "", "", False),
            "a":  (1.0, "", "", False),
            "b":  (0.0, "", "", False),
            "g":  (0.0, -20.0, 20.0, False),
        },
    },
    "padé par [4/4]": {
        "expression": (
            "x0 + x**2*(a + b*x**2)"
            "/(1 + c*x**2 + d*x**4)"
        ),
        "defaults": {
            "x0": (0.0, "", "", False),
            "a":  (1.0, "", "", False),
            "b":  (0.0, "", "", False),
            "c":  (1.0, "", "", False),
            "d":  (0.0, "", "", False),
        },
    },
    "polinomio par o(x^4)": {
        "expression": (
            "a0 + a2*x**2 + a4*x**4"
        ),
        "defaults": {
            "a0": (0.0, "", "", False),
            "a2": (0.0, "", "", False),
            "a4": (0.0, "", "", False),
        },
    },
    "polinomio par o(x^6)": {
        "expression": (
            "a0 + a2*x**2 + a4*x**4 + a6*x**6"
        ),
        "defaults": {
            "a0": (0.0, "", "", False),
            "a2": (0.0, "", "", False),
            "a4": (0.0, "", "", False),
            "a6": (0.0, "", "", False),
        },
    },
    "polinomio o(x^4)": {
        "expression": (
            "a0 + a1*x + a2*x**2 + a3*x**3 + a4*x**4"
        ),
        "defaults": {
            "a0": (0.0, "", "", False),
            "a1": (0.0, "", "", False),
            "a2": (0.0, "", "", False),
            "a3": (0.0, "", "", False),
            "a4": (0.0, "", "", False),
        },
    },
    "exponencial": {
        "expression": (
            "y0 + a*exp(-k*x)"
        ),
        "defaults": {
            "y0": (0.0, "", "", False),
            "a":  (1.0, "", "", False),
            "k":  (1.0, "", "", False),
        },
    },
    "saturación exponencial": {
        "expression": (
            "y0 + a*(1 - exp(-k*x))"
        ),
        "defaults": {
            "y0": (0.0, "", "", False),
            "a":  (1.0, "", "", False),
            "k":  (1.0, "", "", False),
        },
    },
    "potencia": {
        "expression": (
            "a + b*x**p"
        ),
        "defaults": {
            "a": (0.0, "", "", False),
            "b": (1.0, "", "", False),
            "p": (1.0, "", "", False),
        },
    },
    "racional simple": {
        "expression": (
            "a + b*x/(1 + c*x)"
        ),
        "defaults": {
            "a": (0.0, "", "", False),
            "b": (1.0, "", "", False),
            "c": (1.0, "", "", False),
        },
    },
    "custom": {
        "expression": (
            "x0 + x**2*(a + b*x**2)/(1 + exp(g)*x**2)"
        ),
        "defaults": {},
    },
}

def get_preset(name):
    """Return one preset model by name."""
    if name not in PRESET_MODELS:
        raise KeyError(
            f"Unknown preset model: {name}"
        )

    return PRESET_MODELS[name]

def preset_names():
    """Return all available preset names."""
    return tuple(PRESET_MODELS.keys())
