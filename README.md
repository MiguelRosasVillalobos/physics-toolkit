# Physics Toolkit

PlotLab builds publication-ready figures from data files and mathematical functions. Start it with `plotlab` after installing the project, or run `python -m phystools.gui.plot_app` from the environment where `phystools` is installed.

DigitLab digitizes plotted data from local image files. Start it with `digitlab` or `python -m phystools.gui.digit_app`. Open a PNG, JPG, TIFF, or BMP and place X1, X2, Y1, and Y2 at known tick positions. Enter their numeric values and select linear or logarithmic scaling independently for each axis; reversed axes work by entering the reference values in their displayed order. Add further X or Y tick references to improve the calibration: DigitLab fits all references and displays the residual RMS and approximate one-pixel coordinate resolution, warning when the residual is large. With only the two required references per axis, the fit has no independent residual check. Drag the colored anchors to refine them.

Select a series and click the image to add points manually. Drag a point to move it or right-click to remove it; Undo and Redo also work with Ctrl+Z and Ctrl+Y. Create additional named series to digitize multiple curves.

CSV export supports custom X/Y column names and units, comma/semicolon/tab separators, optional headers, and an optional constant `sigma_y` column. **Abrir CSV en FitLab** launches FitLab with the exported file loaded. Save a `.digitlab` project to bundle the image, calibration, scale choices, and all named point series for later editing.

## PlotLab workflow

- **Import several files at once.** For each file, choose the X column and one or more Y columns. Turn on **First row contains column names** when the file has a header. To add more series later, select a dataset and choose **Add more Y columns from this file**.
- **Add mathematical functions.** Use the **Function** button and enter an expression such as `a*exp(-k*x)`, its X range, sample count, and optional values such as `a=2, k=0.5`. Supported functions include `exp`, `log`, `sqrt`, `sin`, `cos`, `tan`, `sinh`, `cosh`, `tanh`, and `abs`. Powers use `**`.
- **Order and label series.** Rename a series in its controls. **Move up** and **Move down** change both the drawing order and the legend order.
- **Edit functions after adding them.** Select a function and use **Edit function** to change its formula, note, legend label, range, sample count, or parameter values.
- **Style each series.** Set line type, markers, width, transparency, and color. Leave color empty to use the selected style preset's color cycle.
- **Place labels and legends.** Axis and title sizes can be set individually. Optional positions use axes coordinates in `x, y` form; for example, `0.5, -0.15` places the X label below the axes. The legend has a location, optional anchor coordinates, font size, number of columns, and title. Blank size and position fields use Matplotlib's preset defaults.
- **Export figures** as PDF, SVG, or PNG. PDF and SVG stay vector-based; PNG resolution can be set in dpi (300 by default).
- **Save and reopen projects** with **Save project** and **Load project** in the Export panel. A `.plotlab` file includes the plot settings, ordered series, function definitions and parameters, and the imported data tables, so it remains usable if the original CSV files move. Because it embeds the tables, large projects can produce larger files.

Function expressions are limited to arithmetic, `x`, numeric constants, and the supported mathematical functions. They are parsed as formulas, not evaluated as Python code.
