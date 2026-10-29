"""
Export fitted models to Python, Mathematica/Wolfram Language,
and LaTeX.

The exported functions contain the numerical fitted parameter
values already substituted into the model expression.
"""
import keyword
import re
import numpy as np
import sympy as sp
from sympy.printing.mathematica import (
    mathematica_code,
)
from sympy.printing.numpy import (
    NumPyPrinter,
)

# ============================================================
# Name handling
# ============================================================

def safe_python_name(
    name: str,
    default: str = "F",
) -> str:
    """
    Convert a string into a valid Python identifier.
    """
    name = str(name).strip()
    if not name:
        name = default

    name = re.sub(
        r"\W",
        "_",
        name,
    )
    if name[0].isdigit():
        name = f"F_{name}"

    if keyword.iskeyword(name):
        name = f"{name}_fit"

    return name

def safe_mathematica_name(
    name: str,
    default: str = "F",
) -> str:
    """
    Convert a string into a simple Mathematica symbol name.

    Mathematica uses underscore for pattern syntax, so underscores
    are removed from user-provided function names.
    """
    name = str(name).strip()
    if not name:
        name = default

    # Mathematica underscores have syntactic meaning.
    name = name.replace(
        "_",
        "",
    )
    name = re.sub(
        r"[^A-Za-z0-9$]",
        "",
        name,
    )
    if not name:
        name = default

    if name[0].isdigit():
        name = f"F{name}"

    return name

def safe_variable_name(
    name: str,
    default: str = "x",
) -> str:
    """
    Generate a simple symbolic variable name.
    """
    name = str(name).strip()
    if not name:
        name = default

    name = re.sub(
        r"[^A-Za-z0-9]",
        "",
        name,
    )
    if not name:
        name = default

    if name[0].isdigit():
        name = f"x{name}"

    return name

# ============================================================
# Expression preparation
# ============================================================

def fitted_expression(
    result,
    variable_name: str = "x",
    digits: int = 16,
    preserve_structure: bool = False,
):
    """
    Return the fitted SymPy expression with all model parameters
    replaced by their numerical fitted values.

    Parameters
    ----------
    result
        FitResult instance.

    variable_name
        Name used for the independent variable in the exported
        expression.

    digits
        Numerical precision used when inserting fitted parameters.
    """
    substitutions = {}
    for symbol in (
        result.model.parameter_symbols
    ):
        name = symbol.name
        value = (
            result.parameters[name]
        )
        substitutions[symbol] = (
            sp.Float(
                float(value),
                digits,
            )
        )

    variable_name = (
        safe_variable_name(
            variable_name
        )
    )
    new_variable = sp.Symbol(
        variable_name
    )
    if preserve_structure:
        # Substituting numeric values in SymPy first can combine terms across
        # a rational expression and obscure the model the user actually fit.
        expression = result.model.expression.xreplace(
            {result.model.x_symbol: new_variable}
        )
        return expression, substitutions

    expression = result.model.expression.subs(substitutions)
    expression = expression.subs(result.model.x_symbol, new_variable)
    return sp.N(expression, digits)

# ============================================================
# Parameter metadata
# ============================================================

def _parameter_description_lines(
    result,
):
    """
    Generate plain-text descriptions of the fitted parameters.
    """
    lines = []
    for name in (
        result.model.parameter_names
    ):
        value = (
            result.parameters[name]
        )
        if name in (
            result.free_parameters
        ):
            error = (
                result.errors.get(
                    name,
                    np.nan,
                )
            )
            lines.append(
                (
                    name,
                    value,
                    error,
                    False,
                )
            )

        else:
            lines.append(
                (
                    name,
                    value,
                    0.0,
                    True,
                )
            )

    return lines

# ============================================================
# Python
# ============================================================

def export_python(
    result,
    function_name: str = "F",
    variable_name: str = "x",
    digits: int = 16,
) -> str:
    """
    Export the fitted model as executable Python/NumPy code.
    """
    function_name = safe_python_name(
        function_name
    )
    variable_name = safe_python_name(
        variable_name,
        default="x",
    )

    # Avoid conflict with:
    # import numpy as np
    if variable_name == "np":
        variable_name = "x_np"

    expression, substitutions = fitted_expression(
        result,
        variable_name=variable_name,
        digits=digits,
        preserve_structure=True,
    )
    printer = NumPyPrinter()
    expression_code = (
        printer
        .doprint(expression)
        .replace(
            "numpy.",
            "np.",
        )
    )
    stats = result.statistics
    lines = [
        '"""',
        "Fit exported by phystools FitLab.",
        "",
        f"Original model: {result.model.expression}",
        "",
        "Fitted parameters:",
    ]
    for (
        name,
        value,
        error,
        fixed,
    ) in _parameter_description_lines(
        result
    ):
        if fixed:
            lines.append(
                (
                    f"    {name} = "
                    f"{value:.16g} "
                    "[fixed]"
                )
            )

        else:
            lines.append(
                (
                    f"    {name} = "
                    f"{value:.16g} "
                    f"+/- {error:.8g}"
                )
            )

    lines.extend(
        [
            "",
            "Fit quality:",
            (
                f"    R^2  = "
                f"{stats.r2:.12g}"
            ),
            (
                f"    RMSE = "
                f"{stats.rmse:.12g}"
            ),
            (
                f"    AIC  = "
                f"{stats.aic:.12g}"
            ),
            (
                f"    BIC  = "
                f"{stats.bic:.12g}"
            ),
            '"""',
            "",
            "import numpy as np",
            "",
            "",
            (
                f"def {function_name}"
                f"({variable_name}):"
            ),
            '    """Numerical fitted function."""',
            (
                f"    return "
                f"{expression_code}"
            ),
            "",
        ]
    )
    return "\n".join(lines)

# ============================================================
# Mathematica
# ============================================================

def export_mathematica(
    result,
    function_name: str = "F",
    variable_name: str = "x",
    digits: int = 16,
) -> str:
    """
    Export the fitted model as Mathematica/Wolfram Language code.
    """
    function_name = (
        safe_mathematica_name(
            function_name
        )
    )
    variable_name = (
        safe_mathematica_name(
            variable_name,
            default="x",
        )
    )
    expression, substitutions = fitted_expression(
        result,
        variable_name=variable_name,
        digits=digits,
        preserve_structure=True,
    )
    expression_code = mathematica_code(expression)
    for symbol, value in substitutions.items():
        numeric_code = mathematica_code(value)
        expression_code = re.sub(
            rf"(?<![A-Za-z0-9$]){re.escape(symbol.name)}(?![A-Za-z0-9$])",
            f"({numeric_code})",
            expression_code,
        )
    stats = result.statistics
    lines = [
        "(* ================================================ *)",
        "(* Fit exported by phystools FitLab                 *)",
        "(* ================================================ *)",
        "",
        (
            "(* Original model: "
            f"{result.model.expression} *)"
        ),
        "",
        "(* Fitted parameters:",
    ]
    for (
        name,
        value,
        error,
        fixed,
    ) in _parameter_description_lines(
        result
    ):
        if fixed:
            lines.append(
                (
                    f"   {name} = "
                    f"{value:.16g} "
                    "[fixed]"
                )
            )

        else:
            lines.append(
                (
                    f"   {name} = "
                    f"{value:.16g} "
                    f"+/- {error:.8g}"
                )
            )

    lines.extend(
        [
            "",
            "   Fit quality:",
            (
                f"   R^2  = "
                f"{stats.r2:.12g}"
            ),
            (
                f"   RMSE = "
                f"{stats.rmse:.12g}"
            ),
            (
                f"   AIC  = "
                f"{stats.aic:.12g}"
            ),
            (
                f"   BIC  = "
                f"{stats.bic:.12g}"
            ),
            "*)",
            "",
            (
                f"{function_name}"
                f"[{variable_name}_] := "
                f"{expression_code};"
            ),
            "",
        ]
    )
    return "\n".join(lines)

# ============================================================
# LaTeX
# ============================================================

def _latex_function_name(
    name: str,
) -> str:
    """
    Convert common function names into a reasonable LaTeX form.

    Examples
    --------
    F   -> F
    F1  -> F_{1}
    F12 -> F_{12}
    """
    name = str(name).strip()
    if not name:
        return "F"

    simple_match = re.fullmatch(
        r"([A-Za-z]+)(\d+)",
        name,
    )
    if simple_match:
        prefix = simple_match.group(1)
        number = simple_match.group(2)
        return (
            f"{prefix}_{{{number}}}"
        )

    if re.fullmatch(
        r"[A-Za-z]+",
        name,
    ):
        return name

    escaped = (
        name
        .replace(
            "\\",
            r"\backslash "
        )
        .replace(
            "_",
            r"\_"
        )
    )
    return (
        rf"\mathrm{{{escaped}}}"
    )

def export_latex(
    result,
    function_name: str = "F",
    variable_name: str = "x",
    digits: int = 16,
) -> str:
    """
    Export the fitted function as a LaTeX equation.
    """
    variable_name = (
        safe_variable_name(
            variable_name
        )
    )
    expression = fitted_expression(
        result,
        variable_name=variable_name,
        digits=digits,
    )
    expression_latex = sp.latex(
        expression
    )
    function_latex = (
        _latex_function_name(
            function_name
        )
    )
    variable_latex = sp.latex(
        sp.Symbol(
            variable_name
        )
    )
    stats = result.statistics
    lines = [
        "% ================================================",
        "% Fit exported by phystools FitLab",
        "% ================================================",
        "%",
        (
            "% Original model: "
            f"{result.model.expression}"
        ),
        "%",
        "% Fitted parameters:",
    ]
    for (
        name,
        value,
        error,
        fixed,
    ) in _parameter_description_lines(
        result
    ):
        if fixed:
            lines.append(
                (
                    f"% {name} = "
                    f"{value:.16g} "
                    "[fixed]"
                )
            )

        else:
            lines.append(
                (
                    f"% {name} = "
                    f"{value:.16g} "
                    f"+/- {error:.8g}"
                )
            )

    lines.extend(
        [
            "%",
            (
                f"% R^2  = "
                f"{stats.r2:.12g}"
            ),
            (
                f"% RMSE = "
                f"{stats.rmse:.12g}"
            ),
            (
                f"% AIC  = "
                f"{stats.aic:.12g}"
            ),
            (
                f"% BIC  = "
                f"{stats.bic:.12g}"
            ),
            "",
            r"\begin{equation}",
            (
                f"{function_latex}"
                f"\\left({variable_latex}\\right)"
                " = "
                f"{expression_latex}"
            ),
            r"\end{equation}",
            "",
        ]
    )
    return "\n".join(lines)
