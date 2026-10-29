"""
Numerical fitting engine.
"""
from dataclasses import dataclass
from threading import Event
import numpy as np
from scipy.optimize import curve_fit
from .parser import ParsedModel
from .results import FitResult
from .statistics import calculate_statistics


@dataclass(frozen=True)
class ParameterConfig:
    """
    Configuration of one model parameter.
    """
    value: float = 1.0
    fixed: bool = False
    lower: float = -np.inf
    upper: float = np.inf

def _validate_parameter_config(
    name: str,
    config: ParameterConfig,
):
    """
    Validate one parameter configuration.
    """
    if config.lower >= config.upper:
        raise ValueError(
            f"Invalid bounds for '{name}': "
            "lower must be smaller than upper."
        )

def _initial_inside_bounds(
    value: float,
    lower: float,
    upper: float,
) -> float:
    """
    Move an initial value slightly inside its bounds if needed.
    """
    value = float(value)
    if value <= lower:
        if np.isfinite(lower):
            value = np.nextafter(
                lower,
                upper,
            )

    if value >= upper:
        if np.isfinite(upper):
            value = np.nextafter(
                upper,
                lower,
            )

    if not (
        lower < value < upper
    ):
        if (
            np.isfinite(lower)
            and np.isfinite(upper)
        ):
            value = (
                0.5
                * (lower + upper)
            )

    if not (
        lower < value < upper
    ):
        raise ValueError(
            "Could not construct an initial "
            "value inside the parameter bounds."
        )

    return value

def fit_model(
    x,
    y,
    model: ParsedModel,
    parameters: dict[str, ParameterConfig],
    maxfev: int = 300000,
    cancel_event: Event | None = None,
) -> FitResult:
    """
    Fit one parsed model to x-y data.

    This function is completely independent of any GUI.
    """
    x = np.asarray(
        x,
        dtype=float,
    )
    y = np.asarray(
        y,
        dtype=float,
    )
    if x.ndim != 1:
        raise ValueError(
            "x must be a one-dimensional array."
        )

    if y.ndim != 1:
        raise ValueError(
            "y must be a one-dimensional array."
        )

    if x.shape != y.shape:
        raise ValueError(
            "x and y must have the same length."
        )

    if not np.all(
        np.isfinite(x)
    ):
        raise ValueError(
            "x contains NaN or infinity."
        )

    if not np.all(
        np.isfinite(y)
    ):
        raise ValueError(
            "y contains NaN or infinity."
        )

    fixed_values = {}
    free_names = []
    p0 = []
    lower_bounds = []
    upper_bounds = []
    for name in model.parameter_names:
        if name not in parameters:
            config = ParameterConfig()

        else:
            config = parameters[name]

        _validate_parameter_config(
            name,
            config,
        )
        value = float(
            config.value
        )
        if config.fixed:
            fixed_values[name] = value
            continue

        value = _initial_inside_bounds(
            value=value,
            lower=float(config.lower),
            upper=float(config.upper),
        )
        free_names.append(
            name
        )
        p0.append(
            value
        )
        lower_bounds.append(
            float(config.lower)
        )
        upper_bounds.append(
            float(config.upper)
        )

    if len(x) < max(
        2,
        len(free_names),
    ):
        raise ValueError(
            f"Not enough points ({len(x)}) "
            f"for {len(free_names)} free parameters."
        )

    if free_names:

        def fit_function(
            x_values,
            *free_values,
        ):
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("Fit cancelled.")
            parameter_map = dict(
                fixed_values
            )
            parameter_map.update(
                dict(
                    zip(
                        free_names,
                        free_values,
                    )
                )
            )
            return model.evaluate(
                x_values,
                parameter_map,
            )

        popt, pcov = curve_fit(
            fit_function,
            x,
            y,
            p0=np.asarray(
                p0,
                dtype=float,
            ),
            bounds=(
                np.asarray(
                    lower_bounds,
                    dtype=float,
                ),
                np.asarray(
                    upper_bounds,
                    dtype=float,
                ),
            ),
            maxfev=maxfev,
        )
        fitted_parameters = dict(
            fixed_values
        )
        fitted_parameters.update(
            dict(
                zip(
                    free_names,
                    popt,
                )
            )
        )
        errors = {
            name: 0.0
            for name in fixed_values
        }
        diagonal = np.diag(
            pcov
        )
        for i, name in enumerate(
            free_names
        ):
            variance = diagonal[i]
            if (
                variance >= 0.0
                and np.isfinite(variance)
            ):
                errors[name] = float(
                    np.sqrt(variance)
                )

            else:
                errors[name] = np.nan

    else:
        fitted_parameters = dict(
            fixed_values
        )
        errors = {
            name: 0.0
            for name in fixed_values
        }
        pcov = np.empty(
            (0, 0),
            dtype=float,
        )

    y_fit = model.evaluate(
        x,
        fitted_parameters,
    )
    if not np.all(
        np.isfinite(y_fit)
    ):
        raise ValueError(
            "The fitted model produced NaN or "
            "infinity over the data range."
        )

    statistics = calculate_statistics(
        y=y,
        y_fit=y_fit,
        n_free_parameters=len(
            free_names
        ),
    )
    fixed_names = tuple(
        name
        for name in model.parameter_names
        if name not in free_names
    )
    return FitResult(
        model=model,
        parameters=fitted_parameters,
        errors=errors,
        covariance=pcov,
        covariance_parameters=tuple(
            free_names
        ),
        free_parameters=tuple(
            free_names
        ),
        fixed_parameters=fixed_names,
        y_fit=y_fit,
        statistics=statistics,
    )
