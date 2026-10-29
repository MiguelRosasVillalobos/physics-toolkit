"""
Fit result containers.
"""
from dataclasses import dataclass
import numpy as np
from .parser import ParsedModel
from .statistics import FitStatistics


@dataclass
class FitResult:
    """
    Complete result of one fit.
    """
    model: ParsedModel
    parameters: dict[str, float]
    errors: dict[str, float]
    covariance: np.ndarray
    covariance_parameters: tuple[str, ...]
    free_parameters: tuple[str, ...]
    fixed_parameters: tuple[str, ...]
    y_fit: np.ndarray
    statistics: FitStatistics

    def evaluate(
        self,
        x,
    ):
        """
        Evaluate the fitted model.
        """
        return self.model.evaluate(
            x,
            self.parameters,
        )

    def parameter(
        self,
        name: str,
    ) -> float:
        """
        Get one fitted parameter.
        """
        return self.parameters[name]

    def error(
        self,
        name: str,
    ) -> float:
        """
        Get the uncertainty of one parameter.
        """
        return self.errors[name]

    def summary_text(
        self,
        x_scale: float | None = None,
        y_scale: float | None = None,
    ) -> str:
        """
        Produce a human-readable summary.
        """
        lines = [
            "model",
            "=" * 42,
            str(self.model.expression),
            "",
        ]
        if (
            x_scale is not None
            or y_scale is not None
        ):
            lines.extend(
                [
                    "scaling",
                    "-" * 42,
                ]
            )
            if x_scale is not None:
                lines.append(
                    f"x = {x_scale:.10g} * xcsv"
                )

            if y_scale is not None:
                lines.append(
                    f"y = {y_scale:.10g} * ycsv"
                )

            lines.append("")

        lines.extend(
            [
                "parameters",
                "-" * 42,
            ]
        )
        for name in self.model.parameter_names:
            value = self.parameters[name]
            if name in self.free_parameters:
                error = self.errors.get(
                    name,
                    np.nan,
                )
                lines.append(
                    f"{name:>10s} = "
                    f"{value:.12g}   "
                    f"+/- {error:.5g}"
                )

            else:
                lines.append(
                    f"{name:>10s} = "
                    f"{value:.12g}   "
                    "[fixed]"
                )

        stats = self.statistics
        lines.extend(
            [
                "",
                "fit quality",
                "-" * 42,
                f"R^2          = {stats.r2:.10f}",
                f"RMSE         = {stats.rmse:.10g}",
                f"RSS          = {stats.ss_res:.10g}",
                f"dof          = {stats.dof}",
                f"RSS/dof      = {stats.reduced_rss:.10g}",
                f"AIC          = {stats.aic:.10g}",
                f"BIC          = {stats.bic:.10g}",
            ]
        )
        return "\n".join(lines)
