# Botones redondeados y acciones reconocibles

La revisión anterior dejaba algunas acciones secundarias con un fondo casi
indistinguible del panel. Esta actualización da cuerpo y contorno a todos los
botones ttk compartidos por FitLab, PlotLab, DigitLab y ReferenceLab.

- Acciones principales: relleno azul petróleo y texto blanco en negrita.
- Acciones secundarias: relleno azul grisáceo y borde visible.
- Acciones destructivas: fondo rojo suave, texto y borde rojos.
- Cabecera: botones redondeados sobre el fondo oscuro.
- Estados: normal, puntero encima, pulsado, foco de teclado y deshabilitado.

La forma se dibuja mediante imágenes de borde de nueve zonas. Los controles
siguen siendo `ttk.Button`: mantienen sus comandos, navegación por teclado,
activación con Espacio y estados nativos. Las esquinas se mezclan con el color
del panel contenedor, tanto blanco como gris o azul oscuro. El tamaño y los
bordes respetan el escalado inicial de Tk.

La implementación está centralizada en `src/phystools/gui/button_theme.py`,
invocada desde el tema compartido. Los colores por función están en `_ROLES`.
Las imágenes se generan al arrancar y se conservan durante la vida de la
interfaz; no hay archivos de imagen externos que cargar. Pillow se declara como
dependencia directa; ya estaba instalado como dependencia de Matplotlib.

## Validación

Se revisaron capturas de las cuatro aplicaciones a 1450×900 y 1024×680, además
de una vista de los estados. Se comprobaron clic, activación con Espacio,
botones deshabilitados, cambios de comando/texto/estado, conservación de las
imágenes, reaplicación del tema y escalado de DPI alto.

La ejecución de `test_gui_workflows`, `test_workflow_features` y
`test_reference_gui` produjo 19 pruebas aprobadas y 3 fallos en aserciones
existentes que esperan ejes de 30 puntos. El estilo encontrado al iniciar este
trabajo usa ejes de 22 puntos. Esos mismos tres fallos se reprodujeron en una
copia temporal con el tema anterior. Sus flujos restantes también pasaron al
usar, exclusivamente en una copia temporal de las pruebas, los tamaños del
estilo actual. Los archivos de PlotLab y sus estilos que ya tenían cambios
locales se conservaron idénticos.

## Capturas

- [Estados de los botones](captures/rounded-buttons/button-states.png)
- [PlotLab](captures/rounded-buttons/plotlab.png)
- [PlotLab compacto](captures/rounded-buttons/plotlab-compact.png)
- [FitLab](captures/rounded-buttons/fitlab.png)
- [DigitLab](captures/rounded-buttons/digitlab.png)
- [ReferenceLab compacto](captures/rounded-buttons/referencelab-compact.png)
