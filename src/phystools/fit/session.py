"""Portable FitLab sessions, including data and completed numerical results."""
import json
import math
from pathlib import Path
import numpy as np
import pandas as pd
from .parser import parse_model
from .results import FitResult
from .statistics import calculate_statistics


def json_numbers(value):
    """Represent non-finite numerical results without non-standard JSON literals."""
    if isinstance(value, np.ndarray):
        return json_numbers(value.tolist())
    if isinstance(value, (np.floating, float)):
        return float(value) if math.isfinite(value) else str(float(value))
    if value is pd.NA:
        return None
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, dict):
        return {key: json_numbers(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [json_numbers(item) for item in value]
    return value


def encode_result(result, x, y):
    if result is None:
        return None
    return json_numbers({
        "expression": result.model.expression_string,
        "parameters": result.parameters, "errors": result.errors,
        "covariance": result.covariance,
        "covariance_parameters": result.covariance_parameters,
        "free_parameters": result.free_parameters, "fixed_parameters": result.fixed_parameters,
        "x": np.asarray(x), "y": np.asarray(y), "y_fit": result.y_fit,
    })


def decode_result(payload):
    if payload is None:
        return None, None, None
    model = parse_model(payload["expression"])
    parameters = {name: float(value) for name, value in payload["parameters"].items()}
    if set(parameters) != set(model.parameter_names) or not all(map(math.isfinite, parameters.values())):
        raise ValueError("Saved fitted parameters do not match the model.")
    x, y, y_fit = (np.asarray(payload[key], dtype=float) for key in ("x", "y", "y_fit"))
    if x.ndim != 1 or len(x) < 2 or x.shape != y.shape or x.shape != y_fit.shape:
        raise ValueError("Saved fit arrays have incompatible sizes.")
    if not all(np.isfinite(array).all() for array in (x, y, y_fit)):
        raise ValueError("Saved fit data must be finite.")
    free, fixed = tuple(payload["free_parameters"]), tuple(payload["fixed_parameters"])
    if set(free) & set(fixed) or set(free) | set(fixed) != set(parameters):
        raise ValueError("Invalid saved free/fixed parameter lists.")
    covariance_names = tuple(payload["covariance_parameters"])
    covariance = np.asarray(payload["covariance"], dtype=float)
    if covariance.size == 0:
        covariance = covariance.reshape((0, 0))
    if covariance.shape != (len(covariance_names), len(covariance_names)):
        raise ValueError("Invalid saved covariance dimensions.")
    if set(covariance_names) != set(free):
        raise ValueError("Invalid saved covariance parameter names.")
    result = FitResult(model=model, parameters=parameters,
                       errors={name: float(value) for name, value in payload["errors"].items()},
                       covariance=covariance, covariance_parameters=covariance_names,
                       free_parameters=free, fixed_parameters=fixed, y_fit=y_fit,
                       statistics=calculate_statistics(y, y_fit, len(free)))
    return result, x, y


def write_session(path, payload):
    path = Path(path)
    text = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False)
    # Construct the complete payload before replacing an existing project.
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=f".{path.name}.", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(text)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def read_session(path):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("format") != "phystools-fitlab" or payload.get("version") != 1:
        raise ValueError("This is not a supported FitLab session.")
    table = payload["data"]
    data = None if table is None else pd.DataFrame(table["rows"], columns=table["columns"])
    if data is not None and "dtypes" in table:
        for index, dtype in enumerate(table["dtypes"]):
            data.isetitem(index, data.iloc[:, index].astype(dtype))
    controls = payload["controls"]
    model = parse_model(controls["expression"])
    if set(controls["parameters"]) != set(model.parameter_names):
        raise ValueError("Saved initial parameters do not match the expression.")
    if data is not None:
        if data.shape[1] < 2:
            raise ValueError("The embedded data table needs at least two columns.")
        for name in ("x_column", "y_column"):
            if not 0 <= int(controls[name]) < data.shape[1]:
                raise ValueError("A selected column is missing from the saved table.")
    for name in ("x_scale", "y_scale"):
        if not math.isfinite(float(controls[name])):
            raise ValueError("Saved scale factors must be finite.")
    lower, upper = controls["fit_range"]
    for bound in (lower, upper):
        if bound is not None and not math.isfinite(float(bound)):
            raise ValueError("Fit range limits must be finite.")
    if lower is not None and upper is not None and float(lower) >= float(upper):
        raise ValueError("Fit range minimum must be smaller than its maximum.")
    result, x, y = decode_result(payload.get("result"))
    return payload, data, result, x, y
