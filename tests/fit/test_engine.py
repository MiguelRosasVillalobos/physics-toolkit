import numpy as np
from phystools.fit import (
    ParameterConfig,
    fit_model,
    parse_model,
)

def test_linear_fit():
    x = np.linspace(
        0.0,
        5.0,
        30,
    )
    y = (
        3.0
        + 2.0 * x
    )
    model = parse_model(
        "a + b*x"
    )
    parameters = {
        "a": ParameterConfig(
            value=0.0
        ),
        "b": ParameterConfig(
            value=1.0
        ),
    }
    result = fit_model(
        x=x,
        y=y,
        model=model,
        parameters=parameters,
    )
    assert np.isclose(
        result.parameters["a"],
        3.0,
        atol=1e-8,
    )
    assert np.isclose(
        result.parameters["b"],
        2.0,
        atol=1e-8,
    )
    assert np.isclose(
        result.statistics.r2,
        1.0,
    )

def test_fixed_parameter():
    x = np.linspace(
        0.0,
        5.0,
        30,
    )
    y = (
        3.0
        + 2.0 * x
    )
    model = parse_model(
        "a + b*x"
    )
    parameters = {
        "a": ParameterConfig(
            value=3.0,
            fixed=True,
        ),
        "b": ParameterConfig(
            value=1.0,
        ),
    }
    result = fit_model(
        x=x,
        y=y,
        model=model,
        parameters=parameters,
    )
    assert (
        result.parameters["a"]
        == 3.0
    )
    assert np.isclose(
        result.parameters["b"],
        2.0,
        atol=1e-8,
    )
    assert (
        "a"
        in result.fixed_parameters
    )
    assert (
        "b"
        in result.free_parameters
    )

def test_bounds():
    x = np.linspace(
        0.0,
        5.0,
        30,
    )
    y = (
        1.0
        + 4.0 * x
    )
    model = parse_model(
        "a + b*x"
    )
    parameters = {
        "a": ParameterConfig(
            value=0.0,
        ),
        "b": ParameterConfig(
            value=1.0,
            lower=0.0,
            upper=10.0,
        ),
    }
    result = fit_model(
        x=x,
        y=y,
        model=model,
        parameters=parameters,
    )
    assert (
        0.0
        <= result.parameters["b"]
        <= 10.0
    )
