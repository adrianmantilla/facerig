# FaceRig

Rig facial para Autodesk Maya (2026 y 2027, Mac y Windows) en seis pasos guiados: de la malla de la cabeza a una
cara lista para animar. Es **híbrido**: joints donde algo gira (mandíbula, ojos, párpados, lengua) y blendshapes donde
la piel cambia de forma (boca, cejas, mejillas, nariz). Se anima desde los controles de la cara o desde un panel de
expresiones, y se puede reconstruir sin perder los pesos pintados ni las formas esculpidas.

*English summary: FaceRig builds a hybrid facial rig in Maya (joints for jaw, eyes, eyelids and tongue; blendshapes for
mouth, brows, cheeks and nose) in six guided steps: prepare the meshes, place ~30 guides (auto-placed, mirrored and
snapped to the skin), build, refine the generated starting shapes with Maya's sculpt tools, adjust weights and
controls, and test. On-face controls plus an expression panel with 2D sliders, a pose library applied by percentage
and by zone, keys by zone, pose mirroring and a range-of-motion animation. Rebuild keeps painted weights and sculpted
shapes. Native nodes and Python only. Spanish UI, ready for translation. MIT licence.*

## Instalar

1. Descarga o clona esta carpeta y déjala donde vaya a quedarse (por ejemplo `Documentos/maya/FACERIG`).
2. Abre Maya y arrastra `instalar.py` desde el Finder o el Explorador hasta el visor.
3. Aparece el menú **FaceRig**. Se carga solo cada vez que abres Maya.

Para desinstalar, borra `facerig.mod` de la carpeta `modules` de tus preferencias de Maya (la ruta sale en el
Script Editor al instalar).

## Los seis pasos

| Paso | Qué hace |
|---|---|
| **1 · Preparar** | *Reconocer piezas* busca la cabeza, los ojos, los dientes y la lengua (por el nombre o por su forma y su sitio). *Revisar* comprueba historial, transformaciones, pivote, centrado, escala, orientación, simetría, densidad, n-gons, normales, agujeros, ojos (en espejo, sin atravesar los párpados, sin hueco hasta el párpado) si los labios están unidos y si la boca está entreabierta y tiene interior; lo que se puede arreglar tiene botón, y *Arreglar todo* los hace en orden. Pensado también para cabezas generadas (imagen → 3D): tapa agujeros, quita caras sobrantes, quita la piel que tapa los ojos, simetriza, coloca los ojos, cierra las cuencas, separa los labios unidos (por el pliegue o por las guías) y crea el interior de la boca. Plantilla realista o cartoon. |
| **2 · Guías** | Unas 30 guías colocadas solas a partir de la cabeza, los ojos, el borde de los labios y de los párpados. Se mueven las del lado izquierdo del personaje: las del derecho van en espejo, y las de la piel se deslizan pegadas a ella. Se pueden exportar e importar entre cabezas. |
| **3 · Construir** | Joints, `skinCluster` con pesos iniciales medidos por la piel desde el borde de los labios y de los párpados (sin cortes por altura: valen para bocas curvas o inclinadas), `blendShape` con las formas de partida (antes del skin, para que las formas viajen con la mandíbula; las de la boca no dejan la piel detrás de los dientes), controles en la cara pegados a la piel (`proximityPin`), con flechas que dicen hacia dónde se mueven, líneas gruesas que se dibujan siempre delante y un interruptor *Detalle* para ocultar los finos, labios pegajosos que se despegan de las comisuras al centro y conjuntos de selección por zona. Al terminar se comprueba solo (boca abierta, ojos cerrados) y corrige pesos y párpados. Todo en `facerig_GRP`. *Volver a guías* lo quita guardando pesos y formas. |
| **4 · Formas** | Lista por zonas con su estado (de partida, esculpida, en espejo, importada). *Esculpir* abre la forma en el modo de edición del blendShape con la cara en reposo; *Terminar* la cierra. Copiar al otro lado, simetrizar, restablecer, exportar e importar. |
| **5 · Ajustar** | *Comprobar el rig* (boca y párpados, con lo que corrigió), pintar pesos con la influencia elegida, espejo de pesos, volver a los pesos iniciales y tamaño de los controles. *Reconstruir* rehace el rig con las guías nuevas y devuelve lo pintado y lo esculpido. |
| **6 · Probar** | Panel de expresiones (una consola de mezclas por zonas, con deslizadores y casillas, estela desde el reposo, marcas de clave, zonas y simetría), atributos de la boca, biblioteca de poses con miniaturas (alegría, sorpresa, tristeza, enfado, miedo, asco, risa, grito, terror, rabia, mueca, puchero, llanto, aburrimiento, concentración, vergüenza, las asimétricas guiño, picardía, duda y desprecio, y visemas) con porcentaje y por zona, *Mis poses*, clave por zona, espejar y copiar de un lado a otro, restablecer y animación de rango en la línea de tiempo. |

**Dos espacios de trabajo de Maya**: *FaceRig* (modo **Normal**) y *FaceRig Avanzado*. Normal son tres pasos
(Cabeza, Guías, Animar) y dos clics de la malla al rig: *Preparar cabeza* (piezas, revisión, arreglos seguros y guías)
y *Construir rig* (construye y comprueba). Avanzado son los seis pasos de arriba en pestañas, con todo a la vista, y el
panel de expresiones y el Channel Box a la derecha. En los dos, los visores se colocan según el paso (cámara frontal
de la cara en Guías, cabeza neutra al lado en Formas, línea de tiempo al animar) y *Salir* devuelve tu espacio y tus
visores.

Estilo propio, oscuro y táctil (superficies en relieve, acento cobre), distinto del de MantiTools.

## Capturas

Probado en Maya 2027 con una cabeza de ejemplo (en `docs/capturas/` están todas).

| Guías colocadas solas | Panel del paso Probar | Panel de expresiones |
|---|---|---|
| ![Guías](docs/capturas/2_guias_frente.jpg) | ![Probar](docs/capturas/6_probar.png) | ![Expresiones](docs/capturas/6_panel_grande.png) |

| Controles en reposo | Con «Detalle» apagado |
|---|---|
| ![Reposo](docs/capturas/6_reposo_frente.jpg) | ![Sin detalle](docs/capturas/6_reposo_sin_detalle.jpg) |

| Alegría | Sorpresa | Boca abierta |
|---|---|---|
| ![Alegría](docs/capturas/6_alegria_frente.jpg) | ![Sorpresa](docs/capturas/6_sorpresa_frente.jpg) | ![Boca abierta](docs/capturas/6_boca_abierta_frente.jpg) |

| Boca algo abierta, labios sueltos | La misma, con labios pegajosos | Control de la comisura sobre la piel |
|---|---|---|
| ![Labios sueltos](docs/capturas/6_labios_libres_32.jpg) | ![Labios pegajosos](docs/capturas/6_labios_pegados_32.jpg) | ![Control sobre la piel](docs/capturas/6_sonrisa_control_en_piel.jpg) |

| Boca entera girada y labios por tramos | Entrecerrar, aletas, mentón y cuello | Retoque de labios y cejas |
|---|---|---|
| ![Boca girada](docs/capturas/7_boca_girada_labios.jpg) | ![Entrecerrar](docs/capturas/7_entrecerrar_aletas_menton_cuello.jpg) | ![Retoque](docs/capturas/7_retoque.jpg) |

| Oreja doblada | Cartoon: ojos grandes, pupila y cabeza estirada |
|---|---|
| ![Oreja](docs/capturas/7_oreja_doblada.jpg) | ![Cartoon](docs/capturas/7_cartoon_ojos_estirar.jpg) |

## Qué crea en la escena

| Nombre | Qué es |
|---|---|
| `facerig_GRP` | Grupo del rig: `facerig_rig_GRP` (joints, ocultos) y `facerig_controles_GRP`. |
| `C_mandibula_jnt`, `L_ojo_jnt`, `L_parpadoSup_jnt`, `C_lengua01_jnt`… | Joints. Prefijo `L_` (izquierda del personaje, +X), `R_` o `C_`. |
| `C_mandibula_CTRL`, `L_comisura_CTRL`, `C_mirada_CTRL`… | Controles. Los canales van de -1 a 1; azul izquierda, rojo derecha, ámbar centro. `C_cabeza_CTRL.detalle` oculta los finos. |
| `L_parpado_inf_CTRL`, `L_labio_sup_CTRL`, `C_boca_entera_CTRL`, `L_aleta_CTRL`, `C_menton_CTRL`, `L_cuello_CTRL` | Párpado inferior, labios por tramos, toda la boca (también girada en Z), aletas, mentón y cuello. `C_mirada_CTRL.sigue_cabeza` a 0 deja la mirada fija en el mundo. |
| `L_oreja_CTRL`, `L_oreja_punta_CTRL`, `L_oreja01_jnt`… | Orejas (pieza aparte): cadena de joints con dos controles de giro. |
| `L_retoque_labio_sup_CTRL`, `L_retoque_ceja_int_jnt`… | Capa de retoque (pieza aparte): un joint por control. `C_cabeza_CTRL.retoque` la oculta. |
| `L_parpado_CTRL.apretar`, `C_boca_CTRL.labios_apretar`, `L_ceja_CTRL` (rotar Z), `L_comisura_CTRL` (Z) | Apretar los ojos, apretar los labios, inclinar la ceja y meter o sacar la comisura. |
| `originales_facerig_GRP`, `interior_boca_SET`, `interior_ojos_SET`, `boca_interior_MAT` | Lo que dejan los arreglos de *Preparar*: copia oculta de las mallas de antes, caras añadidas por dentro (saco de la boca y cuencas de los párpados) y material del interior de la boca. Quitar el rig no los borra. |
| `C_estirar_CTRL`, `frn_estirar`, `frn_L_ojo_formas` | Extras cartoon: estirar y aplastar la cabeza (squash), pupila y tamaño del ojo (en `L_mirada_CTRL`). |
| `facerig_formas` | El blendShape, con formas `sonrisa_L`, `fruncir_O`, `vis_A`… |
| `facerig_skin` | El skinCluster de la cabeza. |
| `facerig_boca_SET`, `facerig_ojos_SET`… | Controles por zona. |
| `facerig_guias_GRP` | Guías (`L_ceja_med_guia`…), ocultas mientras el rig está construido. |
| `facerig_datos` | Nodo con el proyecto (mallas, plantilla, guías, estado de cada forma) para retomarlo al reabrir. |

Los nodos auxiliares se llaman `frn_*`. Solo se usan nodos de Maya: el rig se abre sin el plugin.

## Lo que necesita el modelo

Polígonos limpios mirando a +Z con Y arriba, centrado en X = 0 y en centímetros; expresión neutra con los ojos
abiertos; labios separados con interior de boca (si están unidos, *Preparar* los separa); ojos como mallas aparte. Muy
recomendable: topología simétrica y bucles alrededor de ojos y boca, entre 5.000 y 20.000 caras. Con la boca
entreabierta se crea la forma *Cerrar labios* activada en reposo. Si falta algo de esto (simetría, interior de la
boca, ojos bien encajados…), *Preparar* lo arregla. Más detalle en la [guía de uso](GUIA_DE_USO.md).

## Ajustes

En `<preferencias de Maya>/facerig/ajustes.json`: modo (Normal o Avanzado), plantilla, espejo y pegado de guías, tamaño de los controles y carpeta de datos (*Mis poses*, guías y formas
exportadas).

## Para desarrollar

```
python -m pytest tests                                  # lógica y panel sin Maya (PySide6 para las del panel)
mayapy herramientas/prueba_maya.py [escena.mb]          # dentro de Maya, de las mallas al rig y vuelta
mayapy -u herramientas/preparar_cabeza.py escena.mb       # Revisar + Arreglar todo, guarda <escena>_preparada.mb
mayapy -u herramientas/arreglar_uv.py escena.mb          # quita las «non-manifold UVs» (Unfold), guarda <escena>_uvok.mb
mayapy -u herramientas/revisar_escena.py escena.mb        # informe de la escena y sus mallas en OBJ
mayapy -u herramientas/exportar_poses.py escena_rig.mb    # la cara en cada pose, para mirarla fuera de Maya
mayapy -u herramientas/exportar_cara.py escena.mb cara.json   # mallas, guías, pesos y poses de prueba en JSON
mayapy -u herramientas/prueba_cabezas.py salida a.mb b.fbx …  # de Preparar al rig en varias cabezas, con medidas
mayapy -u herramientas/medir_deformaciones.py salida.json a_facerig.mb … [--rapido] [--imagenes carpeta]
                                                          # deformaciones raras del rig en cientos de poses, con nota
python3 herramientas/comparar_medidas.py --antes a.json --despues b.json   # compara dos tandas de medidas
mayapy -u herramientas/render_cara.py escena.mb carpeta [--guias] [--pose alegria] [--valores '{...}']
       [--peso C_mandibula_jnt] [--alambre] [--encuadre boca] [--hoja]   # la cabeza en PNG, sin la interfaz
```

La lógica que no necesita Maya (guías, pesos, formas de partida, espejo, controles, poses, comprobaciones, arreglos
de la malla en `reparar.py`, zonas por la piel en `zonas.py`, separar labios en `labios.py`, autocomprobación en
`autocomprobar.py`) está en
módulos aparte de los que hablan con Maya (`*_maya.py`) y del panel (`panel.py`, `picker.py`), que solo habla con
`api.Controlador`.

Licencia MIT.
