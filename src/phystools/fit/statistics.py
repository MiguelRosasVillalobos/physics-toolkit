"""
Statistical quantities associated with a fit.
"""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class FitStatistics:
    residuals: np.ndarray
    ss_res: float
    ss_tot: float
    r2: float
    rmse: float
    n_points: int
    n_free_parameters: int
    dof: int
    reduced_rss: float
    aic: float
    bic: float

def calculate_statistics(
    y,
    y_fit,
    n_free_parameters: int,
) -> FitStatistics:
    """
    Calculate unweighted fit statistics.

    AIC and BIC are computed assuming independent Gaussian
    residuals with an unknown common variance.
    """
    y = np.asarray(
        y,
        dtype=float,
    )
    y_fit = np.asarray(
        y_fit,
        dtype=float,
    )
    if y.shape != y_fit.shape:
        raise ValueError(
            "y and y_fit must have the same shape."
        )

    residuals = (
        y - y_fit
    )
    ss_res = float(
        np.sum(
            residuals**2
        )
    )
    mean_y = float(
        np.mean(y)
    )
    ss_tot = float(
        np.sum(
            (y - mean_y)**2
        )
    )
    if ss_tot > 0.0:
        r2 = (
            1.0
            - ss_res / ss_tot
        )

    else:
        r2 = np.nan

    rmse = float(
        np.sqrt(
            np.mean(
                residuals**2
            )
        )
    )
    n_points = int(
        len(y)
    )
    n_free_parameters = int(
        n_free_parameters
    )
    dof = (
        n_points
        - n_free_parameters
    )
    if dof > 0:
        reduced_rss = (
            ss_res / dof
        )

    else:
        reduced_rss = np.nan

    if n_points > 0:
        if ss_res > 0.0:
            log_term = (
                n_points
                * np.log(
                    ss_res / n_points
                )
            )
            aic = (
                log_term
                + 2 * n_free_parameters
            )
            bic = (
                log_term
                + n_free_parameters
                * np.log(n_points)
            )

        else:
            aic = -np.inf
            bic = -np.inf

    else:
        aic = np.nan
        bic = np.nan

    return FitStatistics(
        residuals=residuals,
        ss_res=ss_res,
        ss_tot=ss_tot,
        r2=r2,
        rmse=rmse,
        n_points=n_points,
        n_free_parameters=n_free_parameters,
        dof=dof,
        reduced_rss=reduced_rss,
        aic=float(aic),
        bic=float(bic),
    )
