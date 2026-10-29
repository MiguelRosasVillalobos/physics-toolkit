import numpy as np
from types import SimpleNamespace
from phystools.fit.exporters import export_mathematica
from phystools.fit import (
    parse_model,
)

def test_parameter_detection():
    model = parse_model(
        "x0 + x**2*(a + b*x**2)/(1 + exp(g)*x**2)"
    )
    assert (
        model.parameter_names
        == (
            "a",
            "b",
            "g",
            "x0",
        )
    )

def test_simple_evaluation():
    model = parse_model(
        "a + b*x"
    )
    x = np.array(
        [0.0, 1.0, 2.0]
    )
    y = model.evaluate(
        x,
        {
            "a": 1.0,
            "b": 2.0,
        },
    )
    expected = np.array(
        [1.0, 3.0, 5.0]
    )
    assert np.allclose(
        y,
        expected,
    )

def test_constant_model():
    model = parse_model(
        "2.5"
    )
    x = np.array(
        [0.0, 1.0, 2.0]
    )
    y = model.evaluate(
        x,
        {},
    )
    assert np.allclose(
        y,
        2.5,
    )

def test_mathematica_export_preserves_rational_model_structure():
    model = parse_model("x0 + x**2*(a + b*x**2)/(1 + exp(g)*x**2)")
    result = SimpleNamespace(
        model=model,
        parameters={"x0": 0.25, "a": 1.5, "b": 2.0, "g": 0.3},
        free_parameters=("x0", "a", "b", "g"),
        errors={name: 0.1 for name in model.parameter_names},
        statistics=SimpleNamespace(r2=0.9, rmse=0.2, aic=1.0, bic=2.0),
    )
    exported = export_mathematica(result)
    assert "F[x_] := 0.25 +" in exported
    assert "/" in exported
    assert "x0" not in exported.split("F[x_] :=", 1)[1]
