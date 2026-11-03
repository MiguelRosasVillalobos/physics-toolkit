# Nuevos flujos científicos

## FitLab

La sesión `.fitlab` es autocontenida: guarda la tabla, el modelo y sus condiciones,
el intervalo, la presentación y los resultados numéricos. Al reabrirla se restaura
el último ajuste sin ejecutar de nuevo el optimizador. Las estimaciones iniciales
se conservan separadas de los valores ajustados. Los trabajos cancelados o
anteriores a una restauración no pueden sobrescribir sus resultados.

El intervalo trabaja en las unidades de X después del escalado. Se puede escribir
cada extremo o seleccionar arrastrando en la figura; los puntos excluidos siguen
visibles. Cambiar el intervalo deja inválido el ajuste anterior y respeta la
preferencia de reajuste automático.

[Intervalo y resultados](captures/fitlab-range.png) ·
[Ventana compacta](captures/fitlab-range-compact.png)

## PlotLab

En Figure, Settings target permite editar los valores generales o un panel.
Los cambios por panel incluyen etiquetas, títulos, límites, escalas, tipografía,
estilo y leyenda. Los paneles sin cambios propios heredan la configuración
general; el botón de restablecer recupera esa herencia. El tamaño físico de
exportación sigue siendo común a toda la figura. Los ejes compartidos detectan
límites o escalas contradictorios y muestran el problema.

El estilo predeterminado `thesis` usa etiquetas y títulos de 30 puntos, y marcas
de ejes y leyendas de 25. La vista previa ajusta los píxeles por punto al espacio
de la ventana; conserva los tamaños tipográficos configurados en los archivos
exportados. La figura de ejemplo con dos paneles usa un tamaño físico de 15×7
pulgadas. Cada panel conserva su título, límites y leyenda, y el segundo usa una
escala Y logarítmica.

Los proyectos nuevos usan versión 2 y siguen abriendo los proyectos de versión 1.

[Dos paneles independientes](captures/plotlab-panels.png) ·
[Vista compacta](captures/plotlab-panels-compact.png)

## DigitLab

La tabla muestra la serie activa en coordenadas calibradas o píxeles. Seleccionar
filas resalta los puntos en la figura. Permite editar X/Y, borrar varios puntos y
mover la selección con Ctrl+flechas (1 px) o Ctrl+Mayús+flechas (0,1 px). Todas
estas operaciones participan en Deshacer/Rehacer. La conversión inversa también
respeta ejes logarítmicos e invertidos.

La exportación permite una serie, todas con una columna de nombre de serie, o un
archivo por serie. Los archivos separados evitan sobrescribir exportaciones
anteriores. Se mantienen unidades, separadores, encabezado y sigma constante.

Los PDF se abren mediante Poppler con elección de página y resolución. El proceso
de renderizado no bloquea la interfaz y el proyecto guarda su imagen, página y
resolución. No se necesita el PDF original al restaurar el proyecto.

[Tabla sincronizada y PDF importado](captures/digitlab-table-pdf.png) ·
[Exportación de series](captures/digitlab-export-series.png) ·
[Selección de página](captures/digitlab-pdf-dialog.png) ·
[Tabla en ventana compacta](captures/digitlab-table-compact.png)

## ReferenceLab

Primera versión de bibliografías locales con SQLite. Añade artículos por DOI o
enlace DOI desde INSPIRE; un registro puede pertenecer a varias bibliografías.
La unión crea una nueva bibliografía sin duplicados y conserva las originales.
Una selección puede copiarse a una bibliografía nueva o existente. Quitar un
artículo o eliminar una bibliografía no altera las otras colecciones.

La consulta se ejecuta en un hilo que entrega resultados a la interfaz mediante
una cola; SQLite y Tk permanecen en el hilo principal. La bibliografía de destino
se fija al iniciar la consulta. Los DOI conocidos se resuelven localmente,
incluidos los DOI alternativos del registro INSPIRE. No se reutilizan los ID de
bibliografías eliminadas, para impedir que una consulta pendiente acabe en una
bibliografía creada después. Los fallos de copia o creación se revierten completos.

Se importaron realmente `10.1103/PhysRevLett.19.1264` y
`10.1016/0029-5582(61)90469-2`, verificando título, ID INSPIRE y año. Se comprobó
su unión con una selección compartida: dos artículos únicos. Las capturas se
revisaron a 1280×800 y 1024×680, con acceso a los controles inferiores y
desplazamiento horizontal de la tabla. Los datos de verificación usaron una base
temporal y no se añadieron a la biblioteca personal.

[Bibliografías y metadatos](captures/referencelab.png) ·
[Ventana compacta](captures/referencelab-compact.png)

### Mapa de referencias y citas

Selecciona una fila y pulsa **Explorar selección →**, o abre **Mapa de citas**.
**Qué cita** usa `citedby:recid:ID`; **Quién lo cita** usa
`refersto:recid:ID`. Cada acción carga hasta 25 registros y guarda el cursor de
paginación. La flecha siempre va del trabajo citante al citado. Se pueden expandir
los nodos descubiertos, aunque no tengan DOI. Los nodos de bibliografía son azul
petróleo y los descubiertos, terracota; añadirlos a la lista es una acción explícita.

El lienzo admite selección, título al pasar el puntero, apertura con doble clic,
zoom con rueda, desplazamiento arrastrando el fondo y arrastre vertical de nodos.
Se distribuyen por franjas de año; los años con muchos artículos se reparten en
varias columnas para no comprimir todo el grafo en una torre vertical. La vista
se ajusta al redimensionar hasta que el usuario hace zoom o arrastra un nodo.
**Ajustar vista** restablece ese comportamiento. Las flechas del teclado cambian
el nodo seleccionado y Enter abre su registro INSPIRE.

Los filtros de año, disponibles en **Filtros…**, incluyen los límites y permiten conservar u ocultar los
artículos sin año. No modifican los datos ni la paginación. Se guardan los nodos,
enlaces y páginas por bibliografía, disponibles al reabrir sin red; el filtro y
los ajustes manuales del lienzo pertenecen a la vista de la sesión. La migración
SQLite a versión 2 conserva artículos y membresías de las bibliotecas existentes.
Las búsquedas dispersas no borran resúmenes ni otros metadatos ya guardados.

La comprobación real partió de *A Model of Leptons* (INSPIRE 51188): se cargaron
16 referencias indexadas y la primera página de 25 artículos citantes, resultando
42 nodos y 41 enlaces dirigidos. El contador de citas de INSPIRE era 15 600 en
esta consulta; la interfaz mantiene la siguiente página disponible. Un filtro
hasta 1970 dejó 17 nodos y 16 enlaces. Se usó una base temporal, sin añadir datos
a la biblioteca personal. Se revisaron capturas a 1280×800 y 1024×680.

[Mapa completo cargado](captures/referencelab-map.png) ·
[Mapa compacto](captures/referencelab-map-compact.png) ·
[Filtro hasta 1970](captures/referencelab-map-filtered.png)

### Temas y comparación de grupos

La pestaña **Temas** organiza referencias guardadas o el mapa completo explorado.
Las etiquetas personales pertenecen al artículo y se conservan al copiarlo,
unir bibliografías, crear selecciones o actualizar metadatos. La edición en lote
permite añadir, retirar o reemplazar, y una edición individual parte de las
etiquetas existentes. Se normalizan Unicode, espacios y mayúsculas; no se deducen
sinónimos ni traducciones automáticamente. La migración SQLite a versión 3 añade
las tablas de temas sin cambiar las membresías ni los grafos existentes.

Las palabras de INSPIRE conservan vocabulario y procedencia. Se pueden adoptar
explícitamente como temas personales. Los códigos PACS/PDG se muestran en la ficha,
pero no se usan automáticamente como temas. Las fuentes **Mis temas**, **INSPIRE**
y **Ambos** determinan el catálogo usado en filtros y agrupaciones. Las búsquedas
de relaciones nuevas ya incluyen `keywords`; **Actualizar ficha** recupera los
metadatos completos de un nodo antiguo sin modificar sus temas personales.

El mapa alterna entre año y temas. Cada artículo tiene un solo nodo; se coloca
en el primer tema alfabético entre los elegidos o entre todos sus temas si no hay
selección. Los temas múltiples siguen participando en filtros y comparaciones.
Los encabezados temáticos se envuelven y permanecen visibles en la vista compacta.
**Filtros…** combina años y temas, con coincidencia por cualquiera o todos. En la
pestaña Temas se puede buscar en título/autores/resumen/etiquetas y crear una
bibliografía con las filas seleccionadas.

**Comparar dos temas…** informa tamaño de ambos grupos, artículos compartidos y
citas A→B/B→A entre los grupos exclusivos. El informe identifica los artículos que
sustentan esos enlaces y permite abrirlos en INSPIRE. No usa el filtro de texto ni
la selección temática; sí respeta ámbito, fuente y años ya aplicados. La fecha que
el usuario está escribiendo no modifica el ámbito hasta aplicarla, y una
actualización en segundo plano no interpreta ese borrador como filtro activo.
Se muestran también registros sin tema y el estado de las páginas de referencias
y citas consultadas. No se transforma una ausencia de enlaces en una brecha
demostrada: el corpus puede estar parcialmente expandido o mal cubierto/etiquetado.

Se verificaron palabras reales en los 42 artículos del ejemplo de INSPIRE y una
actualización de ficha por ID, conservando una etiqueta personal. Las capturas
usan etiquetas personales de demostración (Teoría electrodébil/Ruptura de simetría)
en siete artículos, no clasificación automática ni afirmaciones atribuidas a INSPIRE.
La comparación produjo un artículo compartido y cinco citas desde el grupo
exclusivo de teoría electrodébil al de ruptura de simetría. Se mantuvieron visibles
los 35 artículos sin etiqueta personal y la expansión incompleta de citas.

[Organización temática](captures/referencelab-topics.png) ·
[Temas en ventana compacta](captures/referencelab-topics-compact.png) ·
[Mapa por temas](captures/referencelab-topic-map.png) ·
[Mapa temático compacto](captures/referencelab-topic-map-compact.png) ·
[Comparación y evidencia](captures/referencelab-topic-comparison.png)

### Carga en lote y OpenAlex

Se detectó una caché temática incompleta: había registros sin `keywords` aunque
el endpoint actual de INSPIRE sí devolvía palabras para ellos. La carga individual
de una ficha no reparaba el conjunto. **Temas → Cargar palabras…** permite ahora
completar la selección o todas las filas visibles, incluyendo el ámbito **Mapa
explorado**. Se elige INSPIRE, OpenAlex o ambos. Se reutilizan las fichas revisadas
y existe una opción explícita para reconsultarlas. **Cancelar carga** conserva los
resultados recibidos; los errores se resumen sin generar un diálogo por artículo.

El lote pide a INSPIRE únicamente ID, título y palabras, conservando el resto de
los metadatos locales. Una respuesta sin palabras se marca explícitamente como
revisada. OpenAlex se consulta por DOI exacto mediante un endpoint gratuito;
se valida el DOI de la respuesta y no se usa una coincidencia por título. Los
estados sin DOI, DOI no encontrado, DOI diferente, respuesta vacía y fallo de conexión
se tratan por separado. Una coincidencia de DOI rechazada se identifica en la
ficha y queda revisada hasta una reconsulta explícita o un cambio de DOI.
Los límites de acceso o fallos de red detienen ese proveedor durante
el resto del lote, conservando los resultados de la otra fuente.

**Fuente → OpenAlex** agrupa por sus palabras automáticas; **Temas OA**, por su
tema principal; **Todas** combina etiquetas personales y fuentes externas. Se
mantiene **Ambos** para la combinación anterior de temas personales e INSPIRE.
Solo se agrupan etiquetas automáticas con puntuación al menos 0,5. Se conservan
en caché los identificadores, puntuaciones, tema principal/secundarios y fecha de
consulta. La puntuación no se presenta como certeza científica.

La migración aditiva a versión 4 crea `paper_enrichments`, separada del JSON de
INSPIRE y de las etiquetas personales. Una actualización posterior desde INSPIRE
conserva las etiquetas de OpenAlex. El trabajador de red entrega resultados por
cola; solo el hilo principal escribe SQLite o modifica Tk. El destino se fija al
iniciar el lote y puede cambiarse de bibliografía sin mezclar datos.

Se verificaron consultas públicas por DOI sin clave, la reparación sobre una copia
de tres fichas existentes y las vistas con términos reales como *finite energy
sum rules*. Se inspeccionó el botón de carga y las nuevas fuentes a 1280×800 y
1024×680 en una biblioteca de demostración temporal. La reparación de la biblioteca
existente usa previamente una copia consistente mediante SQLite backup y comprueba
que bibliografías, membresías, grafos, paginación y etiquetas personales no cambian.

[Palabras de OpenAlex](captures/referencelab-openalex.png) ·
[Vista compacta](captures/referencelab-openalex-compact.png) ·
[Agrupación por tema principal](captures/referencelab-openalex-map.png)

## Validación

Las 52 pruebas automatizadas pasaron con pantalla gráfica (14 de las otras
aplicaciones y 38 de ReferenceLab). Las pruebas de ReferenceLab cubren consulta y errores de API,
identidad de registros y DOI alternativos, unión, selección, copia, eliminación,
reapertura SQLite, atomicidad y resultados de red al cambiar de bibliografía.
También cubren dirección de enlaces, paginación y su límite, registros sin DOI,
filtros inclusivos y años desconocidos, distribución de años densos, migración,
selección y arrastre mediante eventos del lienzo, zoom, apertura de enlaces,
incorporación de descubrimientos y cierre con una consulta pendiente.
Las pruebas temáticas verifican procedencia de palabras, normalización Unicode,
edición en lote y su reversión ante errores, conservación entre bibliografías y
metadatos, migración de versión 2, unión/intersección de temas, nodos sin etiqueta,
comparación de grupos exclusivos, distribución temática y sus filtros de año,
adopción explícita de palabras externas y creación de bibliografías temáticas.
Las pruebas de OpenAlex verifican coincidencia exacta por DOI, rechazo de otra
identidad, respuestas malformadas, límites de API, DOI ausente y alternativas,
separación entre palabras y tema principal, conservación de caché y etiquetas,
reutilización de respuestas, cancelación de lotes y destinos fijados al iniciarlos.
Se probaron las
interfaces reales de Tk/Matplotlib con datos sintéticos y rutas de archivo
controladas. Se verificaron el ajuste y la selección por eventos del
ratón, restauración sin CSV original, precisión de datos y resultados no finitos,
configuración por panel y reapertura de versiones 1 y 2, exportaciones PNG/SVG/PDF,
selección y edición de puntos, deshacer/rehacer, CSV de todas las series y PDF de
varias páginas a distintas resoluciones. Los proyectos de PDF se reabrieron tras
borrar el archivo original. Las capturas se revisaron en ventanas normales y
compactas (1024×680).

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Las pruebas gráficas necesitan una pantalla Tk; una omisión por falta de pantalla
no se considera validación visual. Se incluye una comprobación de que las etiquetas
de los paneles quedan dentro de la figura compacta manteniendo sus tamaños en puntos.
