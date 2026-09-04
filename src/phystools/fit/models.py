preset_models = {
    "padé par con exp(g)": {
        "expression": "x0 + x**2*(a + b*x**2)/(1 + exp(g)*x**2)",
        "defaults": {
            "x0": (0.0, "", "", false),
            "a":  (1.0, "", "", false),
            "b":  (0.0, "", "", false),
            "g":  (0.0, -20.0, 20.0, false),
        },
    },

    "padé par [4/4]": {
        "expression": "x0 + x**2*(a + b*x**2)/(1 + c*x**2 + d*x**4)",
        "defaults": {
            "x0": (0.0, "", "", false),
            "a":  (1.0, "", "", false),
            "b":  (0.0, "", "", false),
            "c":  (1.0, "", "", false),
            "d":  (0.0, "", "", false),
        },
    },

    "polinomio par o(x^4)": {
        "expression": "a0 + a2*x**2 + a4*x**4",
        "defaults": {
            "a0": (0.0, "", "", false),
            "a2": (0.0, "", "", false),
            "a4": (0.0, "", "", false),
        },
    },

    "polinomio par o(x^6)": {
        "expression": "a0 + a2*x**2 + a4*x**4 + a6*x**6",
        "defaults": {
            "a0": (0.0, "", "", false),
            "a2": (0.0, "", "", false),
            "a4": (0.0, "", "", false),
            "a6": (0.0, "", "", false),
        },
    },

    "polinomio o(x^4)": {
        "expression": "a0 + a1*x + a2*x**2 + a3*x**3 + a4*x**4",
        "defaults": {
            "a0": (0.0, "", "", false),
            "a1": (0.0, "", "", false),
            "a2": (0.0, "", "", false),
            "a3": (0.0, "", "", false),
            "a4": (0.0, "", "", false),
        },
    },

    "exponencial": {
        "expression": "y0 + a*exp(-k*x)",
        "defaults": {
            "y0": (0.0, "", "", false),
            "a":  (1.0, "", "", false),
            "k":  (1.0, "", "", false),
        },
    },

    "saturación exponencial": {
        "expression": "y0 + a*(1 - exp(-k*x))",
        "defaults": {
            "y0": (0.0, "", "", false),
            "a":  (1.0, "", "", false),
            "k":  (1.0, "", "", false),
        },
    },

    "potencia": {
        "expression": "a + b*x**p",
        "defaults": {
            "a": (0.0, "", "", false),
            "b": (1.0, "", "", false),
            "p": (1.0, "", "", false),
        },
    },

    "racional simple": {
        "expression": "a + b*x/(1 + c*x)",
        "defaults": {
            "a": (0.0, "", "", false),
            "b": (1.0, "", "", false),
            "c": (1.0, "", "", false),
        },
    },

    "custom": {
        "expression": "x0 + x**2*(a + b*x**2)/(1 + exp(g)*x**2)",
        "defaults": {},
    },
}


