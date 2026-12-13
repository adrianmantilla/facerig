# Guía de uso de FaceRig

FaceRig lleva de la malla de una cabeza a una cara animable. Abre **FaceRig › Panel FaceRig** (o el botón del
estante): Maya pasa al espacio de trabajo de FaceRig, con el panel a la izquierda del visor y los visores colocados
para cada paso. **Salir**, arriba en el panel, te devuelve a tu espacio de trabajo y a tus visores. El rig no cambia.

FaceRig tiene dos modos, que se eligen arriba del panel. Los dos trabajan sobre el mismo rig y se puede cambiar
cuando se quiera:

* **Normal** (espacio *FaceRig*): tres pasos, **Cabeza**, **Guías** y **Animar**, con un botón principal en cada uno.
  *Preparar cabeza* reconoce las piezas, revisa la malla, hace los arreglos seguros y coloca las guías; *Construir
  rig* separa los labios si hace falta, construye y comprueba el rig. De la malla a animar: dos clics, más mover las
  guías que no encajen. Para volver a las guías desde Animar, pulsa el paso *Guías* (las formas esculpidas se guardan).
* **Avanzado** (espacio *FaceRig Avanzado*, con el panel de expresiones y el Channel Box a la derecha): los seis
  pasos de abajo en pestañas, en cualquier orden y con todas las herramientas a la vista.

Si mueves los paneles, Maya guarda el espacio así. **FaceRig › Restablecer espacios de trabajo de FaceRig** los
vuelve a montar como venían.

Lo que sigue explica los seis pasos de Avanzado.

## Antes de empezar: el modelo

| Requisito | Por qué |
|---|---|
| Mirando a +Z, Y arriba, centrado en X = 0, en centímetros | Las guías y el espejo cuentan con esos ejes. |
| Sin historial, transformaciones congeladas, pivote en el origen | El paso 1 lo arregla con un botón. |
| Expresión neutra, ojos abiertos | Las formas se miden desde la cara en reposo. |
| Labios separados, con interior de boca | Si los labios están unidos (la piel pasa de uno a otro), el paso 1 los separa por la línea de la boca. Si falta el interior, también lo crea. |
| Ojos como mallas aparte | Giran con sus joints y los párpados se cierran sobre ellos. |
| Topología simétrica (muy recomendada) | Para copiar formas y pesos de un lado al otro vértice a vértice. Sin ella se hace por proximidad. El paso 1 puede simetrizarla. |
| Quads, bucles alrededor de ojos y boca, 5.000–20.000 caras | Deforma mejor. |

Dientes y lengua son opcionales. Si la boca del modelo está un poco abierta (2–4 mm), elige *Entreabierta*: el rig
crea la forma **Cerrar labios** activada en reposo y la boca se ve cerrada.

## 1 · Preparar

1. Selecciona las mallas de la cara (o nada, para buscar en toda la escena) y pulsa **Reconocer piezas**. Revisa lo
   que ha encontrado y corrige con **Usar selección** lo que falte.
2. Elige la **plantilla**: *Realista* o *Cartoon* (cejas más cerca de los ojos, boca más ancha).
3. Pulsa **Revisar la cabeza**. Verde: bien. Ámbar: se puede seguir, pero mejor arreglarlo (muchos tienen botón
   *Arreglar*). Rojo: hay que arreglarlo antes de construir. Con varios arreglos pendientes sale **Arreglar todo**,
   que los hace en orden.

### Cabezas generadas (imagen → 3D) o escaneadas

Suelen traer problemas que no se ven hasta que la cara se mueve. *Revisar* los busca y *Arreglar* los corrige:

| Aviso | Qué hace *Arreglar* |
|---|---|
| Agujeros y caras de más | Quita las caras sobrantes (aristas con tres caras), tapa los agujeros pequeños, separa los vértices «pellizcados» (dos trozos de piel que solo se tocan en un punto) alisa las arrugas de caras dobladas una sobre otra (las dos cosas Maya no las puede suavizar) y quita los vértices con solo dos caras (una cara doblada sobre otra: Unfold falla con «non-manifold UVs»). No toca la boca, los párpados ni el cuello. |
| Simetría | Conserva la mitad izquierda del personaje (+X) y la refleja. La textura queda en espejo. Así las guías, las formas y los pesos del lado derecho casan con la malla. |
| Normales bloqueadas o aristas duras | Las desbloquea y suaviza (si no, al deformar se ven facetas y costuras) y alisa las arrugas que dejan aristas duras. |
| Piel que tapa los ojos | En algunas cabezas hechas con IA la piel no se abre entre los párpados: sigue por encima del globo del ojo. Quita esa piel (la que está pegada a la esfera del ojo) y deja el hueco entre los párpados, para que se pueda parpadear. |
| Ojos que atraviesan los párpados | Pone los ojos en espejo y los mete lo justo (primero hacia la nariz, luego hacia atrás y, si hace falta, un poco más pequeños) para que el párpado no se meta en el ojo al parpadear. |
| Hueco entre el párpado y el ojo | Cierra el párpado por dentro hasta el ojo (la *cuenca*), para que no se vea el interior de la cabeza. |
| Labios unidos | Corta la piel por la línea de la boca: el pliegue que se ve de frente o, si no lo hay (labios lisos), la línea de las guías de los labios y las comisuras (colócalas antes en el paso 2 y vuelve a *Arreglar*). Los labios quedan juntos en reposo y ya se pueden abrir. |
| Boca sin interior | Crea un saco cosido al borde de los labios que abarca dientes y lengua, con su propio material rojo oscuro. Al abrir la boca ya no se ve el hueco. |
| Escala rara | Lo escala todo a 30 cm de alto desde el origen. |
| UV que Unfold no acepta | Una misma UV usada por varios vértices o por trozos de malla que solo se tocan en un punto, o una cara doblada sobre otra: *Unfold* dice «Mesh has non-manifold UVs». Da a cada uno sus propias UV en el mismo sitio, sin mover el mapa ni cambiar la malla (solo abre esas costuras diminutas). También se puede hacer en cualquier malla, con el rig hecho o sin él, con `herramientas/arreglar_uv.py`. |

Estos arreglos cambian la malla y no se deshacen con Ctrl+Z: la primera vez se guarda una copia de cada pieza en
`originales_facerig_GRP` (oculto). Hay que hacerlos antes de colocar las guías. Lo que FaceRig añade por dentro
(saco de la boca y cuencas) queda marcado en `interior_boca_SET` e `interior_ojos_SET` y no cuenta como borde de los
labios ni de los párpados, que se siguen reconociendo igual. Separar los labios y crear el interior de la boca no
mueven la cara, así que se pueden hacer también con las guías ya puestas.

### Cómo se adapta a cada cabeza

FaceRig no usa medidas fijas: mide cada cabeza. Busca por la piel el borde de los labios y el de los párpados y, desde
ahí, decide qué vértice va con el labio de arriba y cuál con el de abajo (aunque la boca sea curva o esté inclinada),
hasta dónde llega la mandíbula y qué parte de la piel sigue a cada párpado. Lo mismo sirve para las formas de la boca:
cada una mueve solo su labio. Por eso conviene que la cabeza tenga el borde de los labios (o que *Preparar* lo cree).

En modo Avanzado puedes indicar la **Unión al cuerpo**: el joint o control de la cabeza del rig del cuerpo. El rig
facial lo seguirá.

## 2 · Guías

1. Pulsa **Colocar guías automáticamente**. Salen solas a partir de la cabeza, los ojos y los bordes de labios y
   párpados.
2. Muévelas en el visor. Con **Espejo** solo se mueven las del lado izquierdo del personaje (a la derecha en la vista
   frontal); las grises del otro lado siguen en espejo. Con **Pegar a la piel**, las guías de la superficie se
   deslizan sobre ella.
3. Haz clic en una guía de la lista para seleccionarla en la escena.

Las importantes: el **pivote de la mandíbula** va dentro de la cabeza, delante de la oreja; las **comisuras**, justo en
la esquina de los labios; el **centro del ojo**, en el centro de la esfera del ojo.

En Avanzado, **Exportar guías** guarda un archivo que se puede cargar en otra cabeza (se ajusta a su tamaño).

## 3 · Construir

Marca las piezas que quieras y pulsa **Construir el rig**. Se crean los joints, los pesos iniciales, las formas de
partida y los controles. Ya se puede animar.

Al terminar, FaceRig **comprueba el rig solo**: abre la boca del todo y cierra los ojos, mira dónde acaba la piel y
corrige lo que sale mal (un vértice del labio de arriba que baja con la mandíbula, uno del de abajo que se queda
atrás, un párpado que no llega o se pasa). El resultado sale en el paso 5.

Si hay dientes, las formas de la boca los tienen en cuenta: al fruncir los labios (U, O), meterlos o poner la F, la
piel que va por delante de los dientes se adelanta lo justo para no atravesarlos.

Dos opciones vienen marcadas:

- **Controles sobre la piel**: los controles de la cara van pegados a la piel. Si una sonrisa sube la mejilla o la
  mandíbula baja el mentón, sus controles suben o bajan con ella, sin moverse dos veces.
- **Labios pegajosos**: añade al control de la boca **pegajosos** (0 sueltos, 1 pegados) y **despegar** (hacia qué
  apertura de la mandíbula se suelta el centro: a medias en ella, y con la boca abierta del todo, siempre suelto). Con
  la boca poco abierta los labios se quedan juntos, y al abrir más se despegan poco a poco de las comisuras hacia el
  centro. Viene a 0: súbelo cuando lo quieras ver.

### Cómo se leen los controles

- **Colores**: azul el lado izquierdo del personaje, rojo el derecho y ámbar el centro.
- **Flechas**: cada control grande lleva flechas pequeñas hacia donde se puede mover. El punto en el centro de la
  mejilla quiere decir «hacia delante» (hinchar).
- **Formas**: la ceja es una banda arqueada; el párpado, un arco sobre el ojo; la mirada, unas gafas con una diana en
  cada ojo; la mandíbula, una U bajo el mentón. El rombo con rayas del mentón es el control de la boca: no se mueve,
  solo lleva atributos (visemas, fruncir, labios pegajosos).
- **Detalle**: los controles finos (subcejas, labios, nariz y el rombo de la boca) se dibujan más finos. El atributo
  **Detalle** del control de la cabeza los oculta para animar el gesto grande sin ruido.
- Las líneas son más gruesas y se dibujan **siempre delante** de la malla, así que no se esconden al girar la cámara.

### Más control para animar

Además de los controles de siempre, el rig trae:

- **Párpado inferior** (arco bajo cada ojo): sube para **entrecerrar** (la piel de debajo del ojo sube con él) y baja
  para abrir el ojo. Al sonreír, la mejilla también lo empuja un poco.
- **Labios por tramos**: además del centro, cada labio tiene un control a cada lado, entre el centro y la comisura,
  para hacer labios asimétricos (un lado arriba y el otro no). El control central del labio, hacia delante o hacia
  atrás (*Z*), **enrolla** el labio hacia fuera (morritos) o hacia dentro.
- **Boca entera** (la cápsula grande delante de la boca): mueve toda la boca a un lado, arriba y abajo, y al
  **girarla** (rotar en Z) sube una comisura y baja la otra. Para el gesto de lado típico de la animación.
- **Aletas de la nariz**, **mentón** (arriba arruga la barbilla como en un puchero) y **cuello** (tensa el lado del
  cuello, para miedo o esfuerzo). Son controles finos: se ocultan con *Detalle*.
- **Mirada fija en el mundo**: el control de la mirada tiene **sigue cabeza** (1 por defecto). A 0, los ojos se quedan
  mirando al mismo sitio aunque la cabeza gire: lo natural al animar.
- **Apretar los ojos** (atributo *apretar* del párpado, y *Apretar ojos* en el panel Probar): sube el párpado de abajo
  y la mejilla, baja la ceja por el centro y arruga el lado del ojo. Para la risa fuerte, el llanto, la rabia o el
  dolor. Con el ojo cerrado no añade nada.
- **Inclinar la ceja** (girar el control grande de la ceja en Z, o el tirador redondo junto a la ceja en el panel):
  sube el lado de fuera y baja el de dentro, o al revés. Para la tristeza (dentro arriba) y la rabia (dentro abajo).
  Cada tramo de la ceja (dentro, medio, fuera) además sube **y baja** por separado.
- **Comisura hacia dentro o hacia fuera** (el control de la comisura en Z, o el raíl vertical junto a ella en el
  panel): la mete en la mejilla (el hoyuelo de la sonrisa contenida, el desprecio) o la saca.
- **Apretar los labios** (atributo del control de la boca, *Apretar labios* en el panel): los labios se juntan y se
  adelgazan, con el mentón un poco arriba. Para la concentración, la rabia contenida o el disgusto.

Y tres piezas que se marcan aparte en *Piezas del rig*:

- **Orejas**: dos guías por oreja (raíz y punta; se colocan solas si la oreja sobresale de la cabeza) y dos controles
  de giro por oreja, la base y la punta, en cadena. Para doblar o mover las orejas de personajes cartoon o animales.
- **Capa de retoque**: controles pequeños encima de todo (ocho en los labios y tres por ceja) que empujan la piel en
  cualquier dirección para afinar la silueta de un fotograma. El atributo **Retoque** del control de la cabeza los
  enseña u oculta. Las poses no los tocan.
- **Extras cartoon** (se marca solo con la plantilla cartoon): **estirar y aplastar** la cabeza entera (el control
  redondo encima de la cabeza), y en el control de la mirada de cada ojo **pupila** (más grande o más pequeña) y
  **tamaño del ojo** (el ojo y sus párpados crecen juntos). Pupila y tamaño también están en el panel Probar.

¿Una guía mal puesta? **Volver a guías** quita el rig (guardando lo que hayas pintado y esculpido), mueve la guía y
vuelve a construir.

## 4 · Formas

Cada forma nace aproximada para que el rig funcione desde el principio. Para mejorarla:

1. Elígela en la lista y pulsa **Esculpir**. La cara se pone en reposo y la forma al 100 %.
2. Escúlpela con las herramientas de Maya (Sculpt, Grab, Smooth…). En el espacio de FaceRig tienes al lado la cabeza neutra
   para comparar.
3. Pulsa **Terminar**. La forma vuelve a su control y queda como *esculpida*.
4. Si es de un lado (sonrisa · izq.), **Copiar al otro lado** la pasa al derecho. Si es central (fruncir), puedes
   **Simetrizar** desde la izquierda.

**Ver al 100 %** enseña la forma sin moverla desde su control. **Restablecer** vuelve a la forma de partida.

El **correctivo de boca abierta** entra solo cuando abres la mandíbula del todo: arregla las comisuras y la garganta.
Si con la boca muy abierta queda un rincón marcado entre la papada y el cuello, o las comisuras se ven raras,
esculpe esa forma y comprueba el resultado abriendo la boca con el control de la mandíbula.

En Avanzado, **Exportar formas** guarda todas en un archivo para cargarlas en otra cabeza con la misma topología.

## 5 · Ajustar

- **Comprobar el rig**: repite la comprobación del final de *Construir* (después de pintar pesos, por ejemplo) y
  enseña qué tal salen la boca y los párpados. Verde: bien o ya corregido; ámbar: mira esa zona (dice cuánto baja el
  labio de arriba, cuánto sigue el de abajo a la mandíbula o cuántos grados le faltan al párpado).- **Pintar pesos**: elige la influencia (por ejemplo `C_mandibula_jnt`) y pinta con la herramienta de Maya.
- **Espejo de pesos** copia los del lado izquierdo al derecho.
- **Pesos iniciales** vuelve al reparto por regiones.
- **Tamaño** cambia el tamaño de las curvas de los controles (no mueve nada).
- **Reconstruir** rehace el rig con las guías actuales y devuelve los pesos y las formas.

## 6 · Probar y animar

- **Panel de expresiones**: una consola de mezclas con un tirador por control. Cada zona (cejas, ojos, nariz y
  mejillas, boca, mandíbula) es una tarjeta, de arriba abajo como en la cara, con tres columnas: el lado R a la
  izquierda, el centro y el lado L a la derecha (como en la cámara frontal). Arrastra un punto para mover su
  control; clic para seleccionarlo en Maya (Mayús añade); doble clic para devolverlo al reposo.
  - Lo que va en un eje es un deslizador; lo que va en dos, una casilla hundida con una cruz en el reposo. Cada uno
    lleva su nombre corto debajo. Al moverlo
    sale una estela desde el reposo y la casilla se tiñe, así se ve de un vistazo qué está tocado.
  - Al pasar el ratón sale el nombre del control y sus valores.
  - Un rombo rojo relleno marca los controles con clave en este fotograma; uno hueco, los animados.
  - En *Cejas*, el deslizador del centro (cartoon) estira la cabeza; en *Mandíbula*, los de los lados tensan el cuello.
  - Los botones de arriba (*Cejas*, *Ojos*, *Boca*…) dejan tocar solo esa zona (su tarjeta se enciende en cobre y el
    resto se apaga) y la ponen también en Poses y Animar.
  - **Simetría**: al mover un lado, el otro se mueve igual. *Poner clave al soltar* anima mientras arrastras.
    *Panel grande* lo abre en un panel de Maya aparte: sale flotando y, arrastrándolo por su pestaña, se encaja
    donde quieras (junto al visor, debajo del panel FaceRig, como pestaña…). Maya lo guarda con tu espacio de trabajo.
    Lleva arriba su propia **Simetría**, *Poner clave al soltar* y **Poner clave** (clave en este fotograma a la zona
    elegida o a toda la cara), a la par con las de Probar. También se abre solo, desde el menú o el estante.
- **Boca**: *Labios pegajosos*, *Fruncir O* y *Fruncir U* mueven esos atributos del control de la boca.
- **Ojos**: *Mirada sigue a la cabeza* y, con los extras cartoon, *Pupila* y *Tamaño del ojo* (los dos ojos a la vez).
- **Poses**: cada una con su miniatura. Elige una, la zona (toda la cara, boca, ojos…) y arrastra **Intensidad** para mezclarla con lo que
  hay. *Aplicar* la pone desde el reposo. *Guardar pose…* añade la cara actual a *Mis poses*. Además de las seis
  emociones básicas y los visemas trae **risa, grito, terror, rabia, mueca, puchero, llanto, aburrimiento,
  concentración y vergüenza**, y cuatro **asimétricas**: **guiño, picardía, duda y desprecio** (*Espejar pose* las
  pasa al otro lado).
- **Animar**: *Poner clave* a todos los controles de una zona, *Seleccionar* la zona, *Restablecer* la zona,
  *Espejar pose* (la pasa al otro lado) y *Copiar izq. → der.*
- **Animación de rango**: pone en la línea de tiempo abrir la boca, parpadear, alegría, sorpresa, enfado y visemas
  para revisar cómo deforma la cara. *Quitar animación* borra las claves de la cara.

Los párpados tienen tres atributos en su control: **parpadeo** (0 abierto, 1 cerrado), **altura del cierre** (dónde se
juntan los párpados) y **seguimiento** (cuánto siguen a la mirada).

## Atajos

En el Editor de atajos (*Custom Scripts › FaceRig*) puedes poner tecla a: abrir el panel, el panel de expresiones,
seleccionar los controles de la cara, poner clave a toda la cara, restablecer la cara y espejar la pose.

## Si algo falla

- **«La cara no mira hacia +Z»**: gira la cabeza y los ojos para que miren a +Z y congela.
- **«Este arreglo cambia la malla»**: los arreglos de malla del paso 1 se hacen antes de las guías. Quita guías y rig
  con *Borrar FaceRig de la escena*, arregla y vuelve a colocar las guías.
- **Quiero la malla de antes de los arreglos**: está oculta en `originales_facerig_GRP` (`<nombre>_original`).
- **La boca no se abre bien**: mira *Comprobar el rig* (paso 5). Si dice que no encuentra el borde de los labios,
  vuelve a *Revisar* en el paso 1 y separa los labios. Si no, mueve el pivote de la mandíbula (paso 2) más atrás y
  arriba, delante de la oreja.
- **«No se ha encontrado por dónde separar los labios»**: los labios son lisos y no hay pliegue que seguir. Coloca las
  guías (paso 2), pon las de los labios y las comisuras en la línea de la boca y vuelve a *Arreglar*.
- **El párpado atraviesa el ojo**: baja *altura del cierre* o retoca los pesos de los joints `parpadoSup`/`parpadoInf`.
- **Quiero empezar de cero**: en Avanzado, paso 3, *Borrar FaceRig de la escena*. Las mallas quedan como estaban.
