# Physics Toolkit — diseño del espacio de trabajo

## Diagnóstico y dirección

El problema dominante era la composición: FitLab situaba modelo, acción de ajuste,
exportaciones y resultados debajo de varias pantallas de controles. PlotLab
reservaba demasiado espacio para botones antes de mostrar sus series y sus
columnas solicitaban más ancho del disponible. DigitLab mezclaba calibración,
puntos, opciones de archivo y proyectos en una única columna. Las acciones de
importancia distinta compartían colores saturados, y el tamaño de texto dependía
de una reducción forzada de DPI en FitLab.

La dirección elegida es un escritorio científico sobrio: cabecera compacta azul
petróleo, superficies claras, títulos discretos y un único acento para selección
y acciones principales. Se usan controles Tk/ttk nativos, sin nuevas dependencias,
sombras ni efectos decorativos. Los estilos de publicación de Matplotlib siguen
siendo independientes del tema de la aplicación.

## Sistema visual

| Uso | Color | Contraste sobre blanco |
| --- | --- | --- |
| Texto | `#20343c` | 12,98:1 |
| Texto secundario | `#536970` | 5,80:1 |
| Acción / selección | `#086878` | 6,44:1 con texto blanco |
| Borde de campos | `#7e9299` | 3,25:1 |
| Error | `#a92f28` | 6,72:1 |
| Éxito | `#21633c` | 7,20:1 |
| Aviso | `#865009` | 6,63:1 |

La cabecera usa `#142f38`, el fondo `#eef1f1` y los paneles blanco. Las tipografías
se seleccionan entre Inter, Noto Sans y DejaVu Sans; para expresiones y resultados,
JetBrains Mono, Iosevka o DejaVu Sans Mono. Tamaños en puntos: aplicación 20,
títulos de vista 12, etiquetas/campos/botones 10, notas 9. Se respeta el escalado de
Tk del sistema. Los espacios se organizan en incrementos de 4 px, con márgenes de
12–20 px y separación consistente entre acciones relacionadas.

## Distribución e interacciones

- **FitLab:** pestañas Data, Model y Export. Acción de ajuste y estado persistentes.
  Figura y resultados en paneles verticales ajustables. Las estimaciones iniciales
  se distinguen de los resultados: primero se muestran parámetros ajustados e
  incertidumbres, seguidos del informe completo, seleccionable y desplazable.
- **PlotLab:** pestañas Series, Figure, Tools y Export. La lista de series aparece
  antes de las acciones, usa todo el ancho disponible y tiene desplazamiento
  propio. La vista vacía permite importar datos o crear una función directamente.
  Los controles de fórmulas usan botones ttk y conservan la inserción con Enter.
- **DigitLab:** pestañas Calibrar, Puntos y Exportar. La calibración se divide en
  imagen, referencias y escalas. Se conservan las anclas arrastrables, la lupa,
  edición de puntos, series, deshacer/rehacer y formato de proyectos.
- **Compartido:** separador arrastrable entre inspector y figura; desplazamiento
  local con rueda y Page Up/Down. Al recibir foco, un control situado fuera de la
  zona visible se revela automáticamente. Las acciones de cabecera se apilan
  cuando falta espacio. El mínimo de ventana es 1024×680.

El foco se identifica mediante contorno; la selección mediante fondo y texto de
alto contraste. Los campos contemplan estados deshabilitado, solo lectura,
inválido y foco. Los errores incluyen un mensaje además de color. FitLab muestra
actividad durante el ajuste y deshabilita temporalmente su botón. DigitLab señala
referencias no numéricas, no finitas o incompatibles con una escala logarítmica.

Mover los controles a pestañas reduce desplazamiento y búsquedas; los resultados
permanentes evitan alternar entre configurar y comprobar. Se mantienen los
formatos de archivo, cálculos, operaciones y atajos existentes.

## Mantenimiento

- `src/phystools/gui/theme.py`: colores, tipografía y estados ttk.
- `src/phystools/gui/widgets.py`: cabecera, paneles, inspector desplazable y
  apariencia de la barra de Matplotlib, compartidos por las tres aplicaciones.
- Los módulos de cada aplicación conservan sus controles y sus callbacks.

Durante la verificación se corrigieron dos errores existentes: conversión de
coordenadas al soltar la leyenda de PlotLab y referencias a artistas eliminados al
reabrir imágenes/proyectos en DigitLab. Ambos tienen pruebas de regresión.

## Comprobación realizada

Se ejecutaron las interfaces reales de Tk/Matplotlib en la sesión gráfica de
Linux, usando datos sintéticos y rutas de diálogo controladas. Se inspeccionaron
capturas a 1024×680, 1280×800, 1600×1000 y el tamaño de presentación 1380×860.

Se comprobaron ajuste numérico, errores y recuperación, exportación `.phfunc`,
importación en PlotLab, guardado/reapertura `.plotlab`, inserción de fórmulas,
arrastre de leyenda seguido de redibujado, calibración y arrastre de anclas,
deshacer/rehacer, CSV y guardado/reapertura `.digitlab`. Las exportaciones PNG, PDF
y SVG se comprobaron verificando que restauran el tamaño de la vista previa. También el acceso por
teclado a controles fuera de vista y la tabla de parámetros con inspector de
400 px. Las comprobaciones de sintaxis y `git diff --check` pasaron.

Las dos regresiones reproducibles se ejecutan con:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Requieren acceso a una pantalla Tk; se omiten explícitamente en entornos sin
pantalla. No se interpreta esa omisión como validación gráfica.

## Capturas

| Aplicación | 1380×860 | 1024×680 |
| --- | --- | --- |
| FitLab | [Vista principal](captures/fitlab.png) | [Compacta](captures/fitlab-compact.png) |
| PlotLab | [Vista principal](captures/plotlab.png) | [Compacta](captures/plotlab-compact.png) |
| DigitLab | [Vista principal](captures/digitlab.png) | [Compacta](captures/digitlab-compact.png) |
