# FaceRig

**Rig facial para Autodesk Maya, de la malla a la animación en pasos guiados.**

Maya 2025, 2026 y 2027 · macOS y Windows · Python y nodos nativos de Maya · Licencia MIT

FaceRig convierte una cabeza modelada en una cara lista para animar: reconoce las piezas, coloca las guías, construye
el rig y te da las herramientas para animarlo, desde un panel de expresiones hasta un editor de pistas con lip sync y
captura facial desde vídeo. El rig resultante solo usa nodos de Maya, así que la escena se abre aunque el plugin no
esté instalado.

<p align="center"><img src="docs/capturas/demo_senor.gif" alt="Cabeza de anciano animada con FaceRig" width="360"></p>

> *English summary: FaceRig builds a hybrid facial rig in Maya (joints for jaw, eyes, eyelids and tongue; blendshapes
> for mouth, brows, cheeks and nose) in six guided steps, from mesh to animation. It includes an expression panel, a
> pose library, chain-reaction and wrinkle shapes, and a track-based timeline editor with lip sync, procedural "life",
> and facial capture from video. Rebuilding keeps painted weights and sculpted shapes. Native nodes and Python only.
> Spanish UI, ready for translation. MIT licence.*

## Contenido

1. [Cómo funciona](#cómo-funciona)
2. [Instalar](#instalar)
3. [Primer rig en cinco minutos](#primer-rig-en-cinco-minutos)
4. [Los seis pasos](#los-seis-pasos)
5. [Una cara que reacciona entera](#una-cara-que-reacciona-entera)
6. [Animar](#animar)
7. [Capturas](#capturas)
8. [Qué crea en la escena](#qué-crea-en-la-escena)
9. [Lo que necesita el modelo](#lo-que-necesita-el-modelo)
10. [Si algo falla](#si-algo-falla)
11. [Para desarrollar](#para-desarrollar)

La [guía de uso](GUIA_DE_USO.md) explica cada botón con detalle.

## Cómo funciona

Una cara se mueve de dos maneras, y FaceRig usa la herramienta adecuada para cada una:

- **Lo que gira va con joints**: mandíbula, ojos, párpados, lengua y orejas. Un joint gira alrededor de un punto,
  igual que la mandíbula alrededor de la articulación.
- **Lo que cambia de forma va con blendshapes**: boca, cejas, mejillas y nariz. Son formas esculpidas que se suman a
  la cara en reposo, como la piel al sonreír.

Tú mueves **controles**, que son curvas sobre la piel. Cada control enciende una o varias formas y joints. Las formas
de partida se generan solas a partir de la cabeza. Después puedes esculpirlas con las herramientas de Maya, y al
reconstruir el rig se conservan junto con los pesos pintados.

## Instalar

Funciona en Mac y en Windows, con Maya 2025, 2026 y 2027.

1. Descarga o clona este repositorio y déjalo en una carpeta fija, por ejemplo `Documentos/maya/FACERIG`.
2. Abre Maya y arrastra `instalar.py` desde el Finder o el Explorador hasta el visor.
3. Aparece el menú **FaceRig**, que se carga solo cada vez que abres Maya.

Basta con instalarlo en una versión: las demás versiones de Maya del ordenador cargan FaceRig solas la primera vez
que las abres. El instalador también mira si cada versión tiene **numpy** (Maya 2027 lo trae; 2025 y 2026, no) y, si
falta, lo instala para tu usuario, sin permisos de administrador. Para eso necesita internet; sin numpy todo funciona
igual y solo el análisis de la voz va más lento. Al terminar enseña un informe por versión y ofrece instalar la captura
de vídeo, que también puedes dejar para la primera vez que la uses.

Para desinstalar, arrastra `desinstalar.py` al visor de Maya. Quita FaceRig de todas las versiones de Maya del
ordenador (módulo, carga automática, atajos, espacios de trabajo, ajustes y captura de vídeo) y pregunta si quitar
también numpy y la carpeta del plugin. Las escenas no se tocan. Con Maya cerrado también vale `mayapy desinstalar.py`.

> **Al actualizar FaceRig, reconstruye el rig de tus escenas.** Las funciones nuevas, como la reactividad, se crean al
> construir, y un rig hecho con una versión anterior puede dar problemas en el visor. Con *Volver a guías* y
> *Construir* conservas los pesos pintados y las formas esculpidas.

## Primer rig en cinco minutos

En el menú **FaceRig**, abre el panel en modo **Normal**:

1. **Cabeza** → *Preparar cabeza*. Reconoce la cabeza, los ojos, los dientes y la lengua, revisa la malla, aplica los
   arreglos seguros y coloca las guías.
2. **Guías** → revisa las guías del lado izquierdo del personaje: las del derecho van en espejo y todas se deslizan
   pegadas a la piel. Pulsa *Construir rig*.
3. **Animar** → mueve los controles en la cara o en el panel de expresiones, aplica poses de la biblioteca o arrastra
   expresiones al editor de pistas.

El modo **Avanzado** muestra los seis pasos completos en pestañas, con todas las opciones a la vista.

## Los seis pasos

| Paso | Para qué sirve | Lo más importante |
|---|---|---|
| **1 · Preparar** | Dejar la malla lista para riguear. | *Reconocer piezas* y *Revisar*. La revisión comprueba historial, escala, orientación, simetría, n-gons, normales, agujeros, ojos y labios. Lo que tiene arreglo lleva su botón, y *Arreglar todo* los hace en orden. También sirve para cabezas generadas con IA o escaneadas: tapa agujeros, simetriza, cierra las cuencas, separa los labios y crea el interior de la boca. |
| **2 · Guías** | Marcar dónde está cada rasgo. | Unas 30 guías colocadas solas. Se edita un lado y el otro va en espejo. Se pueden exportar e importar entre cabezas. |
| **3 · Construir** | Crear el rig. | Joints, `skinCluster`, `blendShape` y controles pegados a la piel. Al terminar, el rig se comprueba solo (boca abierta, ojos cerrados) y corrige pesos y párpados. |
| **4 · Formas** | Esculpir las formas a tu gusto. | Cada forma muestra su estado: de partida, esculpida, en espejo o importada. *Esculpir* la abre en el modo de edición de Maya. También puedes copiarla al otro lado, simetrizarla, exportarla o importarla. |
| **5 · Ajustar** | Afinar pesos y controles. | *Comprobar el rig*, pintar pesos, pesos en espejo y tamaño de los controles. *Reconstruir* rehace el rig con las guías nuevas y conserva lo pintado y lo esculpido. |
| **6 · Probar** | Comprobar que la cara expresa bien. | Panel de expresiones, biblioteca de poses, claves por zona, espejar poses y animación de rango. |

En los dos modos, los visores se colocan según el paso: cámara frontal en Guías, cabeza neutra al lado en Formas y
línea de tiempo al animar. *Salir* devuelve tu espacio de trabajo y tus visores tal como estaban.

## Una cara que reacciona entera

En una cara real nada se mueve solo. Al sonreír, la mejilla sube y empuja el párpado inferior, se arruga el rabillo
del ojo, la aleta de la nariz se levanta y la piel se estira hasta el cuello. FaceRig reproduce esa **reacción en
cadena** con formas que acompañan a cada gesto:

| Gesto | Lo que arrastra |
|---|---|
| Sonrisa | Mejilla arriba y adelante, párpado inferior, rabillo del ojo, aleta, barbilla, cuello y sien. |
| Tristeza | La barbilla sube y se arruga, el labio inferior se abomba y aparece un pliegue bajo la comisura. |
| Boca abierta | Las mejillas se hunden, el párpado inferior baja y el cuello se estira por delante. |
| Cejas | Arrastran la frente y el puente de la nariz. |
| Arrugar la nariz | Sube el labio, la mejilla y el párpado. |
| Fruncir y apretar | Los labios se abultan y los carrillos se meten, como si conservaran su volumen. |

Además aparecen **arrugas por compresión** donde la piel se encoge: frente, entrecejo, patas de gallo, nariz, barbilla
y surco nasogeniano.

Hay dos deslizadores en el control de la cabeza (`C_cabeza_CTRL`), en el Channel Box:

- **Reactividad** (0 a 2): cuánto se propaga cada gesto. Con 0 se apaga la reacción, y con 1,5 a 2 el estilo es más
  marcado.
- **Arrugas** (0 a 2): cuánto se marcan las arrugas.

Cada forma de reacción y de arrugas aparece en el paso Formas y se esculpe como las demás.

> **Las arrugas dependen de la malla.** Con pocos polígonos en la frente o la nariz, la arruga se queda en un
> abultado suave para que no salgan dientes de sierra. Para arrugas finas en mallas ligeras, combina el rig con mapas
> de normales.

![Sonrisa antes (arriba) y con reactividad (abajo). A la derecha, el mapa de tensión: rojo encoge, azul estira](docs/capturas/8_reactividad_sonrisa.png)

## Animar

### Panel de expresiones

Es una consola con un tirador por control, ordenada como la cara: cejas, ojos, nariz y mejillas, boca y mandíbula.

- **Mover un control**: arrastra su tirador.
- **Seleccionarlo en Maya**: haz clic en él. Con Mayús, se añade a la selección.
- **Volver al reposo**: doble clic.
- **Qué está tocado**: lo que se aleja del reposo deja una estela.
- **Claves**: un rombo relleno marca una clave en este fotograma, y uno hueco, un control animado.

Los botones de zona limitan lo que se puede tocar, y **Simetría** mueve los dos lados a la vez. El *Panel grande* se
acopla donde quieras dentro de Maya.

La casilla **Ver controles** enseña u oculta las curvas de la cara en el visor. Está en el panel FaceRig, en el panel
grande y en el editor de pistas.

### Biblioteca de poses

Más de 25 expresiones con miniatura:

- **Emociones**: alegría, sorpresa, tristeza, enfado, miedo, asco, risa, grito, terror, rabia, mueca, puchero, llanto,
  aburrimiento, concentración y vergüenza.
- **Asimétricas**: guiño, picardía, duda y desprecio.
- **Visemas** para hablar.

Cada pose se aplica con un porcentaje y por zona, y se mezcla con lo que ya hay en la cara. *Guardar pose…* añade la
cara actual a **Mis poses**.

### Editor de pistas

En el modo **Animar**, la animación se monta como en un editor de vídeo: arrastras expresiones a una línea de tiempo,
en bloques. Cada bloque entra, se mantiene y sale, y FaceRig calcula las transiciones.

| Tipo de pista | Qué hace |
|---|---|
| **Expresión** | Bloques con poses de la biblioteca. Una pista puede ser de toda la cara o de una zona. |
| **Parpadeo** | Parpadeos, que se pueden poner solos de forma automática y natural. |
| **Voz** | Un WAV o AIFF que se oye en Maya. Genera el **lip sync** (las bocas de cada sílaba) y los **acentos** (cejas y cabeceo en los golpes de voz). |
| **Vida** | Micromovimientos de cabeza, mirada y cejas, para que la cara no esté nunca congelada. |
| **Captura** | La cara de un vídeo, traducida a los controles del rig. Ver [Captura facial desde vídeo](#captura-facial-desde-vídeo). |
| **A mano** | Lo que mueves directamente en el visor se guarda aquí, como un bloque en ese fotograma que se suma al resto. |

**Opciones de cada bloque.** Haz clic en un bloque para cambiar:

- **Intensidad**: cuánto se nota.
- **Mezcla**: qué parte del bloque es transición. Con 0 % la expresión entra de golpe, y con 100 % está siempre
  fundiéndose.
- **Duración, Entrada y Salida**, en fotogramas.
- **Espejo**: la expresión pasa al otro lado.

**Retocar con los tiradores.** Elige un bloque, pon el cursor dentro y mueve los controles. Al soltar, el bloque se
queda así. *Volver a la expresión de la biblioteca* deshace el retoque.

**Más herramientas:**

- Variantes de cada expresión con Mayús + clic.
- Secuencias guardadas.
- Copiar y pegar bloques, también entre escenas.
- Marcadores y bucle de reproducción.
- Playblast con tiradores.
- Exportar e importar la línea entera.

**Del montaje a las claves.** *Crear animación* pasa la línea a una capa de animación de Maya, que se actualiza sola
con cada cambio. *Quitar animación* la borra.

### Captura facial desde vídeo

Arrastra un vídeo (`.mov`, `.mp4`, `.mkv`…) a la línea de tiempo. FaceRig analiza la cara en cada fotograma con
MediaPipe (52 formas de expresión, más el giro de la cabeza) y las traduce a los controles del rig. El bloque
«Captura» se ajusta como cualquier otro:

- **Intensidad por zonas**: boca, mandíbula, ojos, cejas, cabeza y mirada.
- **Suavizado**.
- **Cara neutra**: automática, o el fotograma que elijas.
- **Espejo**.

La primera vez, el botón *Instalar captura de vídeo* crea un Python aparte con MediaPipe (unos 330 MB) en tu
carpeta de FaceRig, a partir del Python que trae el propio Maya: no hace falta tener Python instalado en el ordenador.
Maya no se modifica.

## Capturas

Probado en Maya 2027 con cabezas realistas y cartoon. Todas las imágenes están en `docs/capturas/`.

| Guías colocadas solas | Panel del paso Probar | Panel de expresiones |
|---|---|---|
| ![Guías](docs/capturas/2_guias_frente.jpg) | ![Probar](docs/capturas/6_probar.png) | ![Expresiones](docs/capturas/6_panel_grande.png) |

| Controles en reposo | Con «Detalle» apagado |
|---|---|
| ![Reposo](docs/capturas/6_reposo_frente.jpg) | ![Sin detalle](docs/capturas/6_reposo_sin_detalle.jpg) |

| Alegría | Sorpresa | Boca abierta |
|---|---|---|
| ![Alegría](docs/capturas/6_alegria_frente.jpg) | ![Sorpresa](docs/capturas/6_sorpresa_frente.jpg) | ![Boca abierta](docs/capturas/6_boca_abierta_frente.jpg) |

| Labios sueltos | Labios pegajosos | Control de la comisura sobre la piel |
|---|---|---|
| ![Labios sueltos](docs/capturas/6_labios_libres_32.jpg) | ![Labios pegajosos](docs/capturas/6_labios_pegados_32.jpg) | ![Control sobre la piel](docs/capturas/6_sonrisa_control_en_piel.jpg) |

| Boca girada y labios por tramos | Entrecerrar, aletas, mentón y cuello | Capa de retoque |
|---|---|---|
| ![Boca girada](docs/capturas/7_boca_girada_labios.jpg) | ![Entrecerrar](docs/capturas/7_entrecerrar_aletas_menton_cuello.jpg) | ![Retoque](docs/capturas/7_retoque.jpg) |

| Oreja doblada | Cartoon: ojos grandes, pupila y cabeza estirada |
|---|---|
| ![Oreja](docs/capturas/7_oreja_doblada.jpg) | ![Cartoon](docs/capturas/7_cartoon_ojos_estirar.jpg) |

## Qué crea en la escena

Todo el rig cuelga de `facerig_GRP`. Los prefijos indican el lado del personaje: `L_` es su izquierda (+X), `R_` su
derecha y `C_` el centro. Los nodos auxiliares se llaman `frn_*`.

| Nombre | Qué es |
|---|---|
| `C_mandibula_jnt`, `L_ojo_jnt`, `L_parpadoSup_jnt`, `C_lengua01_jnt`… | Joints, ocultos en `facerig_rig_GRP`. |
| `C_mandibula_CTRL`, `L_comisura_CTRL`, `C_mirada_CTRL`… | Controles en `facerig_controles_GRP`. Sus canales van de -1 a 1. Los colores son azul a la izquierda, rojo a la derecha y ámbar en el centro. |
| `C_cabeza_CTRL` | Control de la cabeza. Atributos: **Reactividad**, **Arrugas**, *detalle* (enseña los controles finos) y *retoque* (enseña la capa de retoque). |
| `L_parpado_CTRL` | Párpado: *parpadeo*, *apretar*, altura del cierre y seguimiento de la mirada. |
| `C_boca_CTRL` | Boca: *labios pegajosos*, *fruncir O* y *U*, *apretar labios* y visemas. |
| `L_labio_sup_CTRL`, `C_boca_entera_CTRL`, `L_aleta_CTRL`, `C_menton_CTRL`, `L_cuello_CTRL` | Labios por tramos, toda la boca, aletas, mentón y cuello. |
| `L_oreja_CTRL`, `L_retoque_*_CTRL` | Orejas y capa de retoque, cuando la cabeza las tiene. |
| `C_estirar_CTRL`, `L_mirada_CTRL` | Extras cartoon: estirar y aplastar la cabeza; pupila y tamaño del ojo en el control de la mirada. |
| `facerig_formas`, `facerig_skin` | El blendShape y el skinCluster de la cabeza. |
| `facerig_boca_SET`, `facerig_ojos_SET`… | Conjuntos de selección por zona. |
| `facerig_guias_GRP` | Guías, ocultas mientras el rig está construido. |
| `facerig_datos` | El proyecto (mallas, plantilla, guías y estado de cada forma), para retomarlo al reabrir. |
| `originales_facerig_GRP`, `interior_boca_SET`… | Lo que dejan los arreglos de *Preparar*: copia de las mallas originales e interior de la boca y de los ojos. Quitar el rig no los borra. |

## Lo que necesita el modelo

| Requisito | Si no lo cumple |
|---|---|
| Polígonos mirando a +Z, con Y arriba y centrado en X = 0 | *Preparar* lo detecta y lo arregla. |
| Expresión neutra con los ojos abiertos | Recomendable para que las formas de partida salgan bien. |
| Labios separados, con interior de boca | *Preparar* separa los labios y crea el interior. |
| Ojos como mallas aparte | *Preparar* los reconoce y los coloca. |
| Topología simétrica, con bucles alrededor de ojos y boca, entre 5.000 y 20.000 caras | Funciona igual, pero las formas y las arrugas salen mejor con bucles. |

Más detalle en la [guía de uso](GUIA_DE_USO.md).

## Si algo falla

- **El visor no muestra el manipulador o la selección en una escena rigueada antes de actualizar**: reconstruye el rig,
  o riguea la cabeza en una escena nueva.
- **La boca no se abre bien**: mira *Comprobar el rig* en el paso 5. Si no encuentra el borde de los labios, vuelve a
  *Revisar* en el paso 1. Si no es eso, mueve la guía de la mandíbula más atrás y arriba, delante de la oreja.
- **El párpado atraviesa el ojo**: baja la *altura del cierre* o retoca los pesos de los párpados.
- **Un control no se queda donde lo dejo al animar con pistas**: el editor de pistas lo guarda en la pista «A mano».
  Si quieres cambiar el bloque, activa *Retocar con los tiradores*.
- **En otra versión de Maya no aparece el menú FaceRig**: vuelve a arrastrar `instalar.py` en esa versión. El informe
  final dice qué ha hecho en cada una.
- **El informe dice «sin numpy»**: no hacía falta internet para instalar FaceRig, pero sí para numpy. Vuelve a arrastrar
  `instalar.py` con conexión; mientras tanto, todo funciona.
- **Quiero empezar de cero**: en Avanzado, paso 3, *Borrar FaceRig de la escena*. Las mallas quedan como estaban.

En el editor de pistas, el botón **Diagnóstico** copia al portapapeles lo necesario para informar de un error.

## Para desarrollar

```bash
# Pruebas de la lógica y del panel, sin abrir Maya
cd tests && PYTHONPATH=../scripts:.:../herramientas mayapy -m unittest discover -p 'test_*.py'

# Antes de instalar en el Maya de trabajo: pruebas, flujos del animador y escenas de control
bash herramientas/antes_de_instalar.sh --instalar
```

| Herramienta (`mayapy -u herramientas/…`) | Para qué |
|---|---|
| `prueba_cabezas.py salida a.mb b.fbx …` | De *Preparar* al rig en varias cabezas, con medidas. |
| `prueba_flujos.py escena_rig.mb` | Lo que hace un animador: poses, pistas, voz, captura, mover a mano… |
| `medir_deformaciones.py salida.json a_facerig.mb …` | Deformaciones raras en cientos de poses, con nota. |
| `comparar_medidas.py --antes a.json --despues b.json` | Compara dos tandas de medidas (con `python3`, sin Maya). |
| `render_cara.py escena.mb carpeta [--pose alegria] [--hoja]` | La cabeza en PNG, sin interfaz. |
| `mapa_tension.py escena_rig.mb carpeta --pose alegria` | Render con mapa de tensión: rojo encoge, azul estira. |
| `preparar_cabeza.py escena.mb` | *Revisar* + *Arreglar todo*. Guarda `<escena>_preparada.mb`. |
| `exportar_poses.py`, `exportar_cara.py`, `revisar_escena.py`, `arreglar_uv.py` | Exportar y revisar fuera de Maya. |
| `video_gestos.py`, `demo_captura.py` | Comprobar la captura de vídeo con gestos conocidos. |

La lógica que no necesita Maya (guías, pesos, formas, espejo, controles, poses, pistas, captura, comprobaciones y
arreglos de la malla) está separada de los módulos que hablan con Maya (`*_maya.py`) y de la interfaz (`panel.py`,
`picker.py` y `editor_pistas.py`), que solo habla con `api.Controlador`.

Ajustes del usuario en `<preferencias de Maya>/facerig/ajustes.json`.

---

Licencia [MIT](LICENSE).
