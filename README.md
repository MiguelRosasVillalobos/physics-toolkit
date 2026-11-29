# Physics Toolkit

Run `.venv/bin/python -m phystools.gui.launcher` to choose PlotLab, FitLab,
DigitLab or ReferenceLab. Click **Abrir** or press **1–4** to launch a tool.
Each tool opens in its own process and the launcher closes after selection.

On Linux, run `.venv/bin/python scripts/install-desktop.py` to add **Physics
Toolkit** to your application menu. The desktop entry uses this Python
environment. The installed package also provides the `physics-toolkit` command.

## ReferenceLab

ReferenceLab manages local bibliographies using INSPIRE as its metadata source.
Start it with `referencelab` after installing/updating the package with
`.venv/bin/python -m pip install -e .`, or run
`.venv/bin/python -m phystools.gui.reference_app` directly.

- **Create bibliographies** with **Nueva bibliografía**; each has an independent
  article selection. Rename or delete one with the sidebar controls.
- **Add a DOI** such as `10.1103/PhysRevLett.19.1264`, `doi:10.1103/PhysRevLett.19.1264`,
  or a `https://doi.org/…` link. Metadata is fetched in the background from
  `https://inspirehep.net/api/doi/{doi}`. INSPIRE may not cover a DOI; the app reports
  this without creating an incomplete article. Existing local DOI records are
  reused without a network call.
- **Merge bibliographies** by selecting two or more in the sidebar with Ctrl or
  Shift and choosing **Unir en una nueva…**. This creates their union, omits shared
  articles and preserves the originals. The main table displays the focused
  bibliography when several are selected.
- **Create a subset** by selecting article rows with Ctrl/Shift (Ctrl+A selects
  all), then choosing **Crear con selección…**. **Copiar a…** adds
  the selection to an existing destination and skips articles already there.
  Both operations preserve the source.
- **Inspect metadata** by selecting a row; double-click or **Abrir en INSPIRE**
  opens the source record. **Quitar selección** affects only its
  membership in that bibliography.
- **Explore citations** by selecting one article and choosing **Explorar selección →**,
  or opening **Mapa de citas**. **Qué cita** fetches its indexed references;
  **Quién lo cita** fetches citing articles. Each click loads the next page of up to
  25 records, sorted by INSPIRE's most-recent order. The buttons show loaded/total
  counts and disable when the accessible pages end. You can expand any discovered
  node, including articles without a DOI.
- **Navigate the map.** Arrows point from the citing article to the cited one.
  Teal nodes belong to this bibliography; terracotta nodes are discoveries.
  Nodes are grouped in chronological year bands, with dense years wrapped into
  several columns. Hover for the title; click to select, double-click to open
  INSPIRE. The wheel zooms around the pointer, dragging the background pans, and
  nodes can be dragged vertically. **Ajustar vista** fits the graph. With canvas
  focus, Left/Right select nodes and Enter opens the selected record.
- **Filter by year** under **Filtros…**, using inclusive **Desde/hasta** limits. Blank
  limits are open-ended; **Sin año** includes undated records. **Todos** clears
  the filter. Filtering affects display only and never deletes loaded data.
- **Keep discoveries** with **Añadir a bibliografía**. Exploring alone leaves
  the article list unchanged. **DOI / arXiv** opens the article's available
  identifier; **Abrir en INSPIRE** opens its source record.

### Topics and research exploration

- **Assign your own topics** using **Temas…** on selected bibliography rows,
  **Mis temas…** on a map node, or **Editar mis temas…** in the **Temas** tab.
  Separate topics with semicolons or newlines. Batch operations explicitly add,
  remove or replace personal labels. Labels belong to the article and follow it
  across bibliographies, unions and subsets; metadata updates preserve them.
  Case, Unicode variants and repeated spaces are normalized; synonyms and
  translations are kept distinct unless you curate them yourself.
- **Inspect source keywords** separately. The editor shows the provider and
  provenance from INSPIRE/OpenAlex; selected source words can be explicitly copied
  into your personal labels. **Mis temas** uses personal labels, **INSPIRE** uses
  source keywords, **OpenAlex** uses automatic keywords, **Temas OA** uses its
  main topic, and **Todas** (the default) combines them. **Ambos** preserves the
  earlier personal-labels + INSPIRE view. PACS and PDG codes are
  preserved in the source display but do not silently become thematic groups.
- **Browse the Temas tab** using **Bibliografía** for saved articles or
  **Mapa explorado** for all loaded nodes. Select topics with Ctrl/Shift; choose
  **Cualquiera** for their union or **Todos** for their intersection. Search title,
  authors, abstract or topic text. Year limits apply with **Aplicar años** or Enter;
  unapplied draft values do not change comparison scope. **Sin tema** exposes
  unclassified records. Select rows to edit in bulk or create a bibliography.
- **Group the map** with **Organizar → Temas**, alongside the chronological view.
  Each paper appears once, under its first matching selected topic alphabetically,
  or its first topic alphabetically when no topic filter is active. Full multi-topic
  membership remains visible in the tooltip/details and comparison. **Filtros…**
  combines exact topic selection (any/all), inclusive year bounds and undated
  records. **Todos** clears filters; it does not change the selected topic source.
- **Refresh older records** with **Actualizar ficha** on the selected map node.
  New relation pages request source keywords automatically. Refresh runs in the
  background and preserves personal labels, bibliography membership and expansion
  progress. Missing local keywords may mean the metadata has not yet been fetched.
- **Load words in bulk** with **Temas → Cargar palabras…**. The selected table
  rows are used, or all visible rows when there is no selection. Choose INSPIRE,
  OpenAlex or both; **Mapa explorado** includes discovered nodes. INSPIRE repairs
  old sparse records with a small keywords-only response; OpenAlex retrieves a
  work by exact DOI and validates the returned DOI. No title search, paid text
  classification or inference endpoint is used. **Cancelar carga** retains results
  already saved. Checked records are reused; the dialog can explicitly refresh them.
  A limited/unavailable provider is stopped for the rest of the batch and reported.
- **Interpret automatic labels** with their displayed scores and source. OpenAlex
  keywords and its primary topic are separate views; labels with scores below 0.5
  or missing scores are retained in the external snapshot but omitted from grouping.
  Secondary topics are stored for provenance but do not become groups. Missing DOI,
  DOI not found and a successfully checked empty response remain distinct states.
- **Compare two topics** by selecting exactly two in the **Temas** sidebar and
  choosing **Comparar dos temas…**. The report shows articles in each topic,
  overlap, directed citations between the exclusive groups, and the underlying
  articles (double-click to inspect). Comparison uses the chosen scope, source
  and applied year limits, without the text/topic filters. It also shows how many
  relevant papers have queried/exhausted relation pages and how many records are
  unclassified. Few links are an observation in the loaded corpus; this does not
  establish a research gap or measure the full literature.

Changes save automatically in
`${XDG_DATA_HOME:-~/.local/share}/phystools/referencelab.sqlite3`. Metadata,
bibliographies, memberships, explored nodes, directed edges and pagination state
remain available offline. New DOI lookups and expansion pages require internet.
Maps belong to individual bibliographies; merging or creating a subset combines
the saved article selections. Relations already known between those articles can
be displayed offline. To use another library file, run
`referencelab --database /absolute/path/library.sqlite3`; close the application
before copying the SQLite file as a backup. No additional dependency is required.
The exact-DOI OpenAlex endpoint used here is currently free; live verification
worked without an API key. An optional free key can be supplied through
`OPENALEX_API_KEY` (sent as an authorization header). No paid endpoints are used.
Existing version-1/2/3 databases are upgraded with an additive migration to
version 4. External snapshots, identifiers, scores and fetch dates are stored
separately from the INSPIRE payload and personal labels and remain available offline.
Map coverage is limited to relations indexed in INSPIRE;
unlinked references are not fabricated as nodes. INSPIRE's search window permits
up to 10,000 results per query, even when a citation total is higher; the app shows
that limit when reached. Recommendations remain future work.

INSPIRE API reference: [official documentation](https://github.com/inspirehep/rest-api-doc).
OpenAlex: [free exact-ID lookups](https://help.openalex.org/api/get-single-entities/),
[keywords](https://help.openalex.org/data/keywords/) and [topics](https://help.openalex.org/data/topics/).

PlotLab builds publication-ready figures from data files and mathematical functions. Start it with `plotlab` after installing the project, or run `python -m phystools.gui.plot_app` from the environment where `phystools` is installed.

DigitLab digitizes plotted data from local image files. Start it with `digitlab` or `python -m phystools.gui.digit_app`. Open a PNG, JPG, TIFF, or BMP and place X1, X2, Y1, and Y2 at known tick positions. Enter their numeric values and select linear or logarithmic scaling independently for each axis; reversed axes work by entering the reference values in their displayed order. Add further X or Y tick references to improve the calibration: DigitLab fits all references and displays the residual RMS and approximate one-pixel coordinate resolution, warning when the residual is large. With only the two required references per axis, the fit has no independent residual check. Drag the colored anchors to refine them.

Select a series and click the image to add points manually. Drag a point to move it or right-click to remove it; Undo and Redo also work with Ctrl+Z and Ctrl+Y. Create additional named series to digitize multiple curves.

CSV export supports custom X/Y column names and units, comma/semicolon/tab separators, optional headers, and an optional constant `sigma_y` column. **Abrir CSV en FitLab** launches FitLab with the exported file loaded. Save a `.digitlab` project to bundle the image, calibration, scale choices, and all named point series for later editing.

## PlotLab workflow

- **Import several files at once.** For each file, choose the X column and one or more Y columns. Turn on **First row contains column names** when the file has a header. To add more series later, select a dataset and choose **Add more Y columns from this file**.
- **Add mathematical functions.** Use the **Function** button and enter an expression such as `a*exp(-k*x)`, its X range, sample count, and optional values such as `a=2, k=0.5`. Supported functions include `exp`, `log`, `sqrt`, `sin`, `cos`, `tan`, `sinh`, `cosh`, `tanh`, and `abs`. Powers use `**`.
- **Order and label series.** Rename a series in its controls. **Move up** and **Move down** change the drawing order, which the legend follows by default. **Figure → Legend order…** orders legend entries independently. Each band has one legend entry that overlays its mean line on the fill.
- **Edit functions after adding them.** Select a function and use **Edit function** to change its formula, note, legend label, range, sample count, or parameter values.
- **Style each series.** Set line type, markers, width, transparency, and color. Leave color empty to use the selected style preset's color cycle.
- **Edit shaded bands.** In **Tools → Uncertainty bands**, select a band and choose **Edit band…**, double-click its row, or press Enter. Change its lower/upper curves, color, opacity or legend label and choose **Save changes**. Cancel leaves the original band untouched. The selection survives redraws, and the updated band is stored in the `.plotlab` project. Both curves must belong to the same panel.
- **Place labels and legends.** Axis and title sizes can be set individually. Optional positions use axes coordinates in `x, y` form; for example, `0.5, -0.15` places the X label below the axes. The legend has a location, optional anchor coordinates, font size, number of columns, and title. Blank size and position fields use Matplotlib's preset defaults.
- **Edit annotation text.** Double-click text on the graph or choose it under **Tools → Annotations → Edit selected text…**. Edit its content, font size, color, position in data coordinates, rotation, alignment, bold or italic style, and optional background and border. Text attached to arrows, regions and braces uses the same editor. Styles are saved in `.plotlab` projects and used in the export preview and exported figures.
- **Customize plot colors.** In **Figure → Plot colors…**, set the color of axes and tick marks, tick labels, each axis label, the title, grid, and legend text, background, or border. Blank fields inherit the figure colors in a panel and use the preset colors in Figure defaults. Both colors and legend order follow the chosen figure or panel settings target and are saved with the project.
- **Export figures** as PDF, SVG, or PNG. PDF and SVG stay vector-based; PNG resolution can be set in dpi (300 by default).
- **Choose PDF colors and background.** Select RGB for screens or CMYK for print. Choose a white, transparent or custom background. Custom colors accept HTML hex (such as `#DCEBFA`), RGB channels (0–255), or CMYK percentages (0–100). A framed legend uses its custom background when specified. With a blank legend background field, the fill follows the PDF background color or uses opaque white on a transparent figure. CMYK export requires Ghostscript on your PATH. One choice applies to the whole batch when exporting multiple PDFs.
- **Save and reopen projects** with **Save project** and **Load project** in the Export panel. A `.plotlab` file includes the plot settings, ordered series, function definitions and parameters, and the imported data tables, so it remains usable if the original CSV files move. Because it embeds the tables, large projects can produce larger files.

Function expressions are limited to arithmetic, `x`, numeric constants, and the supported mathematical functions. They are parsed as formulas, not evaluated as Python code.

## FitLab sessions and fit intervals

Start with `fitlab`, `fitlab data.csv`, or `fitlab session.fitlab`.
**Save session…** (Ctrl+S) stores the embedded input table, selected columns,
model expression, initial values, bounds and fixed flags, scale factors, labels,
fit interval, automatic-refit preference, and completed fit results including
uncertainties and covariance. **Open session…** (Ctrl+Shift+O) restores that state
without rerunning the optimizer or requiring the original CSV. Portable `.phfunc`
exports remain available for sharing the fitted function with PlotLab.

In **Data → Fit interval**, enter either or both bounds in scaled-X units, or
choose **Select on plot…** and drag horizontally. Bounds are inclusive. Excluded
points remain visible in gray and the original table is retained. **Use all data**
clears the interval. Changing the interval invalidates the previous result and
refits if automatic refitting is enabled; otherwise use **Run fit**.

## Independent PlotLab panels

Create a grid under **Tools → Subplot grid** and assign series to panels in the
Series tab. In **Figure → Settings target**, choose **Figure defaults** or a
specific panel. Each panel can have its own labels, title, limits, axis scales,
font sizes, legend and style. Panels inherit the figure defaults until customized;
**Reset this panel to figure defaults** restores that inheritance. Legend dragging
and double-click label edits affect the corresponding panel. Physical export
width and height always belong to the whole figure.

Shared X/Y axes require matching limits and scales in the populated panels;
conflicting configurations show a message rather than silently overriding one
panel. `.plotlab` version 2 stores the independent settings and editing target;
version 1 projects can still be opened.

## PlotLab presets and export size

In **Figure → Style**, choose a preset for the figure's intended use.
**Use suggested export size** sets the physical dimensions for the whole figure.
Switching presets alone keeps the current dimensions.

| Preset | Suggested canvas | Axis labels | Tick labels and legend | Default design |
| --- | --- | --- | --- | --- |
| Thesis | 6 × 4 in | 12 pt | 10 pt | Serif type, minor ticks and a framed legend for close reading on a thesis page |
| Paper | 3.35 × 2.55 in | 9 pt | 8 pt | Compact sans-serif type and fine strokes for an 85 mm journal column |
| Presentation (default) | 11 × 6.2 in | 30 pt | 25 pt | Large sans-serif type, heavier strokes and simpler axes for projection |

Paper uses a single-column width close to [APS guidance](https://journals.aps.org/authors/style-basics).
Check the target journal's rules for fonts and figure dimensions.
Presentation uses the scale recommended for viewing slides at a distance.
[University of Minnesota slide accessibility guide](https://accessibility.umn.edu/guides-resources/accessible-documents-messages/slide-presentations)

Explicit font and line settings still override the preset. For new curves, a
blank line width inherits the preset and **auto** assigns stroke patterns so
curves can also be distinguished in grayscale. The preview scales to the
window. Export with the suggested size to preserve the canvas dimensions,
and place the exported figure at that width to retain the listed point sizes.
Adjust the physical size in **Export** for larger layouts or dense panel grids.

## DigitLab tables, multi-series export and PDF

- **Edit points in a table.** The Puntos tab lists the active series in calibrated
  or pixel coordinates. Select rows to highlight those points in the image.
  For a single row, edit X/Y and choose **Aplicar coordenadas** or press Enter.
  While the table has focus, Ctrl+arrow moves selected points by 1 pixel;
  Ctrl+Shift+arrow moves them by 0.1 pixel. Delete removes the selection.
  These operations support Undo/Redo and calibrated editing supports reversed
  and logarithmic axes. Point coordinates must remain within the image.
- **Export multiple series.** In Exportar, choose **Serie activa**, **Todas en un
  CSV**, or **Un CSV por serie**. Combined files include a `serie` column; separate
  files use safe series names and new numbered names when a file already exists.
  Units, separators, header choice and optional constant `sigma_y` apply to all
  exported series. **Abrir serie activa en FitLab** exports/opens the active curve.
- **Import PDF pages.** **Imagen o PDF…** accepts PDFs as well as image files.
  Choose the page and resolution (72–600 dpi; 300 by default). Rasterization runs
  in the background. Pages above 25 million pixels require a lower resolution.
  The `.digitlab` project embeds the rendered image, page number and resolution,
  so reopening it does not require the PDF. Existing image projects still open.

PDF import uses the local Poppler tools `pdfinfo` and `pdftoppm` (the `poppler`
package on Arch Linux). No Python PDF dependency is required.

## Verification

Run `.venv/bin/python -m unittest discover -s tests -v` (no additional test
dependency is required). Core numerical, font and
PDF checks run without a display; graphical interaction tests require a Tk display
and explicitly skip if it is unavailable. The graphical tests cover fit sessions,
interval selection, independent panels, legacy projects, point editing, CSV
variants, PDF project persistence, legend dragging and exports.

See [workflow and verification notes](docs/ui/WORKFLOWS.md).
