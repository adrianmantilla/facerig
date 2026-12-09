"""Mide las deformaciones raras de un rig de FaceRig ya construido (herramienta de desarrollo).

    /Applications/Autodesk/maya2027/Maya.app/Contents/bin/mayapy -u herramientas/medir_deformaciones.py \\
        salida.json escena1_facerig.mb [escena2_facerig.mb ...] [--rapido] [--imagenes carpeta] [--solo a,b]

Sirve para comparar antes y después de un cambio con números que se repiten. Abre cada escena (no la guarda ni
la toca), deja la cara en reposo (``Controlador.restablecer``) y la lleva a muchas poses, una a una y siempre
desde el reposo (después lo deja todo como estaba):

* las poses de la biblioteca (``poses.INCLUIDAS``) al 100 %;
* cada canal animable de cada control en su mínimo y en su máximo (``transformLimits`` o el mínimo y el máximo
  del atributo). No se mueven la cabeza entera (``C_cabeza_CTRL``) ni la lengua (no deforman la piel); la mirada,
  que no tiene límites, va hasta donde llega el deslizador del panel (``Controlador.rango``, ±1,5 veces la
  separación del ojo), y los giros libres de las orejas, ±30°;
* combinaciones exigentes (``COMBINACIONES``): boca abierta con sonrisa, con las comisuras estiradas, con labios
  pegajosos, de lado y girada; parpadeo con entrecerrar, con las cejas abajo o con una ceja arriba; cejas arriba y
  ojos muy abiertos; risa; fruncir...;
* las del módulo cartoon (``COMBINACIONES_CARTOON``, solo si el rig tiene todos sus controles): el ojo pequeño
  (``tamano_ojo`` 0,5) o grande (1,8) con el ojo cerrado o con la pupila, y «estirar» (``C_estirar_CTRL``) con el ojo
  cerrado o las cejas arriba. Los canales solos (tamaño del ojo, pupila, estirar) ya salen como canales.

Con ``--rapido``, solo la biblioteca, la boca abierta y el parpadeo.

Medidas en cada pose, sobre las caras de la piel de la cabeza (sin lo que FaceRig añade por dentro, que se dobla
a propósito) y comparando con el reposo del rig. D es la distancia vertical ojo-boca (``plantillas.medidas``):

* estiramiento: r = largo en la pose / largo en reposo de cada arista. Se dan el máximo, el mínimo, el
  percentil 99 de |ln r| y cuántas pasan de r > 1,6 (``LARGA``) o r < 0,55 (``CORTA``), con las 10 peores.
* vueltas: caras cuya normal (Newell) apunta al revés que en reposo (gira más de 90°); «plegadas», más de 100°.
* dobleces: aristas entre dos caras que en la pose forman un pliegue (sus normales a más de 100°) que en reposo no
  había (al menos 45° más que en reposo). Un pliegue sin caras dadas la vuelta también se ve.
* picos: lo que se sale cada vértice de lo que le toca por sus vecinos, en largos de arista:
  |desplazamiento - el que daría la parte afín (mover, girar, escalar) de los vértices de sus caras| / largo
  medio de sus aristas en reposo. Con la parte afín, la mandíbula que gira entera no cuenta (ni en el borde del
  labio); un bulto, un pellizco o un pliegue sí. Se dan el percentil 99, el máximo y cuántos pasan de 0,35
  (``PICO``).
* penetraciones (lo que ya estaba así en reposo no cuenta):
  (a) ojo: piel de alrededor del ojo (a menos de 2 radios del centro y no muy por detrás) que se mete en el globo.
  Se mide con un rayo desde el centro del ojo hasta la piel: la superficie de fuera del ojo, con la córnea; cuenta
  si entra más de 1 % del radio del ojo (``TOL_OJO``). El centro del ojo en cada pose es adonde lleva la deformación
  del ojo su centro de reposo (el joint): el ajuste afín de la malla del ojo de reposo a la pose
  (``deformacion_ojo``; el squash de «estirar» deforma el ojo pero no mueve su joint). Lo que ya se metía en reposo
  se descuenta en proporción a lo largo del rayo (``hondura_ojo_nueva``): si el ojo y la piel se estiran juntos,
  no cuenta. (Hasta la versión 2 se medía desde el joint y se descontaba en largo: con «estirar» salían
  penetraciones de 0,7 a 0,95 D que no existen.) Solo cuenta la piel a menos del radio máximo del ojo;
  (b) dientes: piel que en reposo estaba delante de los dientes (un rayo desde el vértice hacia +Z, hacia donde
  mira la cara, no los corta) y en la pose queda detrás o dentro: lo más lejano que corta el rayo, si pasa de
  0,5 % de D (``TOL_DIENTES``);
  (c) labios: el borde del labio de abajo por encima del de arriba en la misma X (sin las comisuras), más de
  0,5 % de D (``TOL_LABIOS``).
* área: cambio del área de la cara (todas las regiones menos «resto» e «interior») y de cada región, en %.
* desplazamiento: lo más que se mueve cada región, en D (para ver poses que casi no mueven nada o que explotan).
* párpado despegado (``parpado_despegado``, por ojo): lo que el borde de los párpados (los dos bordes de
  ``zonas.Mapa.ojos`` que en reposo tienen el ojo detrás, sin lo que queda a menos de 15 % del ancho del ojo de una
  esquina, ``ESQUINA_OJO``; el borde de cada párpado tiene que pasar a menos de 0,25 radios del ojo de su guía,
  ``GUIA_PARPADO``: si no, se toma el del otro ojo en espejo y, si la malla no es simétrica, ese ojo no se mide,
  ``bordes_parpados``, y la información de la escena lo dice en ``parpados.<lado>.borde_de``) se aleja del centro
  del ojo más que en reposo, medido en el espacio del ojo en reposo
  (``despegado_parpado``: se deshace la parte lineal de la deformación del ojo, así que no cuenta que el ojo gire
  —ni que la córnea se vaya de debajo del párpado al mirar a un lado—, se escale con sus párpados o se estire con
  «estirar»; las formas de la pupila no la tuercen: ``deformacion_ojo``), en D. Deslizar por encima del ojo (girar alrededor de su centro) no despega; levantarse hacia fuera
  (las cejas que tiran del párpado y se ve la cuenca) sí. Solo donde el ojo está abierto (``ojo_abierto``: entre ese
  vértice y el del otro párpado más cercano en X hay más de 3°, ``OJO_ABIERTO``, alrededor del centro del ojo,
  visto de lado): con el ojo cerrado no se ve. Se dan el máximo, la media del borde, cuántos pasan de 0,5 % de D
  (``TOL_DESPEGADO``), cuántos están cerrados y los peores.
  Versión 4: el despegado de cada vértice es lo menos de lo de arriba y lo mismo medido contra la malla del ojo
  deformado (``despegado_malla``: el squash de «estirar» no es afín y su ajuste afín daba párpados despegados que no
  lo están), y el ojo está abierto donde se separan los filos de los párpados, lo que se ve de ellos
  (``filo_parpados``: la piel a menos de medio radio del ojo de cada borde, ``FILO_PARPADO``; ``aberturas``: lo más
  bajo del filo de arriba y lo más alto del de abajo en un tramo de X, ``TRAMO_FILO``, como autocomprobar), no solo
  sus bordes. Lo de la versión 3 sigue en ``max_v3_D`` y ``cerrado_v3`` (para ``nota_v3``).
* ojo que no cierra (``cierre_ojo``, versión 4, por ojo): en las poses que lo tienen que cerrar (el parpadeo a 1,
  ``ojos_que_cierran``), lo que se ve del ojo de frente (``ojo_a_la_vista``: una rejilla de celdas de 0,001 D,
  ``CELDA_OJO``, sobre los párpados, que va con el centro del ojo; el ojo se ve donde está delante de todas las
  caras de la cabeza): ``px`` (celdas), ``area_D2``, ``alto_D`` (lo más alto en una columna, ``alto_columnas``),
  ``ancho_D`` y ``x_D``. Cuenta aunque el párpado no se despegue.
* lagrimal (``lagrimal``, versión 4, por ojo que cierra; no va en la nota): el ángulo de frente de los dos bordes en
  el lagrimal (``angulo_lagrimal``: ~0° con los bordes juntos; una almendra lo abre), lo más que el borde de arriba
  queda por encima del de abajo cerca de él (``hueco_D``, ``hueco_frente``) y cuántas aristas a menos de 0,35 radios
  se doblan más de 30° que en reposo (``pliegues``, ``pliegue_max``).
* dientes de abajo (``dientes_inf``, versión 4, con la boca abierta; no va en la nota): lo que se ve de ellos de
  frente por franjas de 0,05 D de X (``franjas_dientes``) y si el centro queda tapado mientras se ven los lados
  (``huecos``, ``resumen_franjas``: parecen dientes sueltos o colmillos).
* lengua (``lengua``, versión 4, con la boca abierta y la lengua sin mover; no va en la nota): lo que su punta queda
  por delante (``delante_D``) y por encima (``encima_D``) del filo de los incisivos de abajo (``punta_lengua``);
  ``pasa`` si las dos pasan de 0,005 D (``TOL_LENGUA``).
* rendija entre los labios (``rendija_labios``), solo en las poses con la boca cerrada: las que no abren la boca a
  propósito (``boca_cerrada``: la mandíbula no baja más de 0,05 y ningún canal de ``ABREN_BOCA`` la abre: subir el
  labio de arriba o bajar el de abajo, sus retoques, los morritos hacia delante, las visemas A, E, O, F, los labios
  pegajosos o «cerrar_labios» a menos de 1; fruncir, M, apretar los labios, mover la boca entera, las comisuras o la
  mandíbula de lado, adelante o hacia arriba la dejan cerrada). Es la medida que usa también el grupo «boca»:
  - parejas: cada vértice del borde del labio de arriba (``zonas.Mapa.boca``) a menos de 0,85 de media boca del
    centro en X (sin las comisuras), con su pareja en el borde de abajo (``zonas.Mapa.pareja_labio``, la que usa
    el rig para los labios pegajosos), en orden por X;
  - apertura de cada pareja (``apertura_labios``): ``(P_arriba - P_abajo) · n`` en X, Y (lo que se ve de frente), con
    ``n`` la perpendicular hacia arriba a la línea de los labios en la pose (la tangente media de los dos bordes en
    esa pareja). Así no abre la boca que un labio se deslice sobre el otro (la mandíbula de lado o adelante, la boca
    entera de lado) ni que la boca gire entera;
  - rendija = apertura en la pose - max(apertura en reposo, 0) (``rendija``); se da el máximo (``max_D``, en D) y
    dónde (``x_D``), el largo del borde de arriba que se abre más de 0,5 % de D (``largo_D``, ``TOL_RENDIJA``),
    cuántas parejas (``n``), lo que se aprietan o se cruzan (``aprieta_D``) y, para comparar, lo más que crece la
    distancia en 3D entre las parejas (``separacion_max_D``, que también cuenta deslizarse);
  - dientes a la vista: en una rejilla de 240 × 120 puntos de frente sobre la boca (de comisura a comisura más
    0,05 D, y 0,2 D por encima y por debajo de la boca), dónde lo primero que se ve desde delante (hacia -Z) es un
    diente y no la cabeza (también la boca por dentro), menos donde ya se veían en reposo (``dientes_delante``,
    ``z_rejilla``): el área (``dientes_area_D2``, en D²), el ancho (``dientes_ancho_D``), los puntos
    (``dientes_px``) y si se ven (``dientes_visibles``).
* accesorios (``accesorios``, por accesorio unido a la cabeza: ``rig_maya._accesorios_unidos``; pelo, pestañas,
  cejas, barba...): unas 500 muestras de sus vértices (``muestras_accesorio``: los 300 más cerca de la piel y 200
  repartidos). Cada una se ancla en reposo al punto de la piel más cercano (``anclas_piel``: su triángulo y sus
  baricéntricas, que en la pose van con la piel). La deriva es lo que se mueve la muestra respecto a su ancla, en
  los ejes del triángulo del ancla (``relativa_ancla``: a lo largo, a lo ancho y por la normal), de reposo a la pose,
  en D, en la raíz del accesorio: las muestras que en reposo están a menos de 0,02 D de la piel (``ACCESORIO_RAIZ``;
  si no hay ninguna, las más pegadas). Es ~0 si el accesorio va con la piel (el pelo rígido cuando gira la cabeza)
  y crece si la piel se mueve debajo y el accesorio no la sigue (resbala, se separa o se mete). Si el accesorio no
  tiene por qué seguir a la piel de debajo (el flequillo apoyado en la frente, con las cejas arriba), la deriva es lo
  que la piel resbala por debajo, y solo es un defecto si la piel lo cruza (``cruzan``). Se dan el máximo
  (``deriva_D``), lo más que se separa (``separa_D``) y que se acerca (``acerca_D``) por la normal, cuántas pasan de
  0,5 % de D (``TOL_ACCESORIO``), cuántas de las que en reposo están a menos de 0,1 D de la piel
  (``ACCESORIO_PEGADO``) y por fuera quedan por dentro más de 0,5 % de D (``cruzan``: con la distancia al punto de la
  piel más cercano en la pose) y cuántas caras del accesorio se dan la vuelta (``vueltas``: su normal gira más de
  90° respecto al reposo). No van en la nota. Con un FaceRig de antes de los accesorios (sin
  ``rig_maya._accesorios_unidos``), la información de la escena lleva ``"accesorios": None``: no se miden.

Regiones de cada vértice (por la piel, con las guías y los bordes de ``zonas.Mapa``): cada región parte de unos
vértices semilla y llega, andando por la piel, hasta su alcance (``ALCANCE``); cada vértice va a la región a la
que está más cerca en proporción a su alcance, y si no llega a ninguna, a «resto»:

* boca: el borde de los labios (sin borde, los vértices más cercanos a las guías de los labios y las comisuras);
  0,35 D;
* ojo_L, ojo_R: el borde de los párpados de ese ojo (o las guías de los párpados); 0,8 radios del ojo;
* ceja_L, ceja_R: las guías de la ceja (interior, media, exterior y entre ellas); 0,3 D;
* nariz: la punta, las aletas y el puente entre los ojos; 0,3 D;
* mejilla_L, mejilla_R: la guía de la mejilla; 0,55 D;
* menton_cuello: el mentón y la piel de delante 0,4 D más abajo; 1 D;
* frente: la piel de delante 0,5 D por encima de las cejas; 0,7 D;
* interior: la boca y las cuencas por dentro si el modelo las tiene (las que añade FaceRig no son piel): lo que
  desde lo más alto de la cabeza solo se alcanza cruzando el borde de los labios o de los párpados, y lo que en
  reposo queda más de 5 % de D (``DETRAS``) por detrás de lo más adelantado de los dientes que tiene a menos de
  0,1 D en X, Y (``ENVOLVENTE``; el saco y las encías del modelo aunque el saco siga por la nariz). No cuenta en
  las medidas principales, en los puntos calientes ni en la nota (sale aparte en las regiones de cada pose), ni se
  busca en él la piel que se mete en los ojos o en los dientes: está detrás de los dientes y de los párpados.

Pesos (una vez por escena, del skinCluster de la cabeza): por influencia, el salto de peso de cada arista de la
piel dividido por su largo, en 1/D (un paso de 0 a 1 en 0,1 D da 10); las aristas más calientes con su región,
cuántas pasan de 10 (``GRADIENTE``), las islas (un vértice con más de 0,5 y todo su anillo por debajo de 0,1, o al
revés), los vértices con más de 4 influencias y los que no suman 1.

Nota de cada pose (0 = perfecta; ``nota``; el área de la cara es la de todas las regiones menos «resto» e
«interior»): ``nota = nota_v2 + párpado + rendija + cierre`` (versión 4; ``nota_v3 = nota_v2 + párpado + rendija``
con el párpado de la versión 3, ``max_v3_D``), con

* ``nota_v2`` (la de la versión 2, con la penetración en el ojo medida como arriba): 10 por cada 1 % del área de la
  cara con caras dadas la vuelta, 5 por cada 1 % con dobleces, 2 por cada 1 % con picos, 1 por cada 1 % con aristas
  muy estiradas o encogidas, y por cada penetración (ojo, dientes, labios) 1 por cada 1 % de D de lo más hondo (hasta
  10 cada una);
* párpado: 1 por cada 1 % de D que el párpado más despegado (de los dos ojos) pasa de 0,25 % de D, lo que no se ve
  (``PESO_DESPEGADO``, ``DESPEGADO_INVISIBLE``), hasta 10: como una penetración;
* rendija, con la boca cerrada: 2 por cada 1 % de D que la rendija más abierta pasa de 0,25 % de D
  (``PESO_RENDIJA``, ``RENDIJA_INVISIBLE``; una rendija de 1 % de D ya enseña los dientes), hasta 10, más 1 por cada
  0,001 D² de dientes a la vista de frente (``PESO_DIENTES_VISTOS``), hasta 5;
* cierre (versión 4), en las poses que cierran un ojo: 2 por cada 1 % de D que lo más alto que se ve de un ojo pasa
  de 0,25 % de D (``PESO_CIERRE``, ``CIERRE_INVISIBLE``), hasta 10, más 1 por cada 0,001 D² del ojo a la vista
  (los dos ojos juntos, ``PESO_OJO_VISTO``), hasta 5.

Los accesorios, el lagrimal, los dientes de abajo y la lengua no cuentan en la nota. La nota de la escena es la
media de todas sus poses; también se da la peor y la media de las 10 peores (y lo mismo con ``nota_v2`` y
``nota_v3``).

Compatibilidad (``medida_version`` 3 en la información de cada escena): los campos de antes siguen y se calculan
igual, menos ``penetracion.ojo_L``/``ojo_R`` (el centro y el descuento del reposo, arriba) y ``nota``, que suma los
términos nuevos; ``nota_v2`` es la de antes. Los campos nuevos de cada pose son ``nota_v2``,
``parpado_despegado``, ``rendija_labios`` y ``accesorios``; las poses nuevas, las combinaciones de párpados con cejas
y las del módulo cartoon. ``comparar_medidas.py`` compara ``nota_v2`` con la ``nota`` de un archivo de antes.
Versión 4 (``medida_version`` 4): ``nota`` suma el cierre y su párpado despegado es el nuevo; ``nota_v3`` es la de la
versión 3 (igual, pose a pose, que la ``nota`` de un archivo de la versión 3 en el mismo rig). Los campos nuevos de
cada pose son ``nota_v3``, ``cierre_ojo``, ``lagrimal``, ``dientes_inf``, ``lengua`` y, en ``parpado_despegado``,
``max_v3_D`` y ``cerrado_v3``; las poses nuevas, «sonrisa+lado», «fruncir_U+lado» y «cerrar+lado».
``comparar_medidas.py``
compara la ``nota_v3`` con la ``nota`` de un archivo de la versión 3. ``--solo a,b`` mide solo las poses cuyo nombre
contiene alguno de esos textos (para probar).

Escribe ``salida.json`` (por escena: resumen con las peores poses por cada medida, la nota, las medidas de cada
pose, los puntos calientes con su vértice, posición en reposo, región y pose, y los pesos) y una tabla en
castellano. Con ``--imagenes carpeta`` y ``herramientas/render_cara.py`` (``dibujar``), dibuja las 6 peores poses
con el estiramiento o los picos en color, encuadradas en la región peor.

Las funciones de medida no necesitan Maya (``tests/test_medir.py``, ``tests/test_medida_r3.py``).
"""

import heapq
import json
import math
import os
import re
import sys
import tempfile
import time
import traceback
import types

import numpy as np

try:
    sys.stdout.reconfigure(line_buffering=True)
except AttributeError:
    pass

# FaceRig: el de FACERIG_CLON si se da (para medir con las herramientas de un clon y el código de otro)
RAIZ = os.path.abspath(os.environ.get("FACERIG_CLON") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.path.join(RAIZ, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(RAIZ, "scripts"))

# versión de las medidas: 3 = ronda 3 (ojo deformado, párpado despegado, rendija entre los labios, accesorios, nota
# con nota_v2 aparte); 4 = ronda 4 (el párpado despegado contra el ojo deformado y solo donde los filos se separan, el
# ojo que no cierra, el lagrimal, los dientes de abajo y la lengua, poses de la mandíbula de lado, nota con nota_v3
# aparte); los archivos de antes de la 3 no la tienen
VERSION = 4

# umbrales
LARGA, CORTA = 1.6, 0.55     # estiramiento de una arista (largo en la pose / en reposo)
GIRO_VUELTA = 90.0           # grados: la cara apunta al revés
GIRO_PLEGADA = 100.0
DOBLEZ, DOBLEZ_MAS = 100.0, 45.0  # ángulo entre normales vecinas en la pose y cuánto más que en reposo
PICO = 0.35                  # picos: en largos de arista
TOL_OJO = 0.01               # penetración en el ojo: en radios del ojo
TOL_DIENTES = 0.005          # penetración en los dientes: en D
TOL_LABIOS = 0.005           # labio de abajo por encima del de arriba: en D
TOL_DESPEGADO = 0.005        # párpado despegado del ojo: en D
TOL_RENDIJA = 0.005          # rendija entre los labios con la boca cerrada: en D
TOL_ACCESORIO = 0.005        # accesorio que se separa de la piel o la cruza: en D
ACCESORIO_PEGADO = 0.1       # accesorio: si cruza la piel, lo que en reposo está a menos de esto de ella (en D)
ACCESORIO_RAIZ = 0.02        # accesorio: la deriva, en lo que en reposo está a menos de esto de la piel (en D)
OJO_ABIERTO = 3.0            # párpado despegado: solo donde los párpados se separan más de esto (grados)
ESQUINA_OJO = 0.15           # párpado despegado: sin lo que queda tan cerca de una esquina (de 0 a 1 a lo ancho)
GUIA_PARPADO = 0.25          # párpado despegado: el borde de cada párpado pasa así de cerca de su guía (radios del ojo)
ESPEJO_PARPADO = 0.005       # ... si no, el del otro ojo en espejo, si cada vértice tiene uno así de cerca (en D)
AFIN_OJO = 0.01              # ajuste del ojo: si algún punto se sale así de lo afín (en tamaños del ojo)...
EXACTO_OJO = 0.001           # ... y la parte de atrás lo sigue así de bien, vale el de atrás (la pupila no la mueve)
DETRAS_OJO = 60.0            # ... la parte de atrás: a más de esto (grados) de la mirada en reposo (+Z)
GRADIENTE = 10.0             # pesos: salto por arista / largo, en 1/D
GIRO_OREJA = 30.0            # grados para los giros libres de las orejas
DETRAS = 0.05                # interior: lo que en reposo queda así de detrás de los dientes (en D)
ENVOLVENTE = 0.1             # ... de los dientes que tiene a menos de esto en X, Y (en D)
N_PEORES = 10
# nota (ver el principio): lo que suman el párpado despegado y la rendija entre los labios con la boca cerrada, por lo
# que pasan de lo que no se ve (``*_INVISIBLE``, en D), y los dientes a la vista de frente (por su área, en D²)
PESO_DESPEGADO = 100.0       # 1 por cada 1 % de D, hasta 10
DESPEGADO_INVISIBLE = 0.0025
PESO_RENDIJA = 200.0         # 2 por cada 1 % de D, hasta 10
RENDIJA_INVISIBLE = 0.0025
PESO_DIENTES_VISTOS = 1000.0  # 1 por cada 0,001 D² de dientes a la vista, hasta 5
# versión 4: el ojo que tiene que cerrar (el parpadeo a 1, ``CIERRA``) y deja ver el globo de frente: por el alto de la
# rendija que pasa de lo que no se ve (como la de los labios) y por el área a la vista
CIERRA = 0.999               # parpadeo a partir del cual ese ojo tiene que quedar cerrado
PESO_CIERRE = 200.0          # 2 por cada 1 % de D de alto, hasta 10
CIERRE_INVISIBLE = 0.0025
PESO_OJO_VISTO = 1000.0      # 1 por cada 0,001 D² del ojo a la vista, hasta 5
CELDA_OJO = 0.001            # la rejilla de frente sobre el ojo: celdas de esto (en D)
MARGEN_OJO = 0.3             # ... sobre la caja de los bordes de los párpados más esto (radios del ojo)
FILO_PARPADO = 0.5           # ojo abierto: el filo de cada párpado, a menos de esto de su borde (radios del ojo)
TRAMO_FILO = 0.1             # ... en un tramo de X de ± esto (de medio ancho del ojo), como autocomprobar
# lo que se da aparte (no va en la nota): el lagrimal con el ojo cerrado, los dientes de abajo con la boca abierta y
# la punta de la lengua
LAGRIMAL = 0.1               # lagrimal: el ángulo, con los vértices de los bordes a menos de esto de la esquina (0-1)
LAGRIMAL_HUECO = 0.3         # ... el hueco de frente entre los bordes, hasta aquí (0 en el lagrimal, 1 en la otra)
LAGRIMAL_PLIEGUE = 0.35      # ... los pliegues: las aristas a menos de esto de la esquina (radios del ojo)
PLIEGUE_SUBE = 30.0          # ... cuyas caras se doblan más que en reposo esto (grados)
FRANJA = 0.05                # dientes de abajo: franjas de X de esto (en D)
FRANJA_CENTRO = 0.1          # ... las del centro, |x| hasta esto (en D), y las de los lados, hasta FRANJA_LADOS
FRANJA_LADOS = 0.25
TOL_LENGUA = 0.005           # lengua: la punta por delante y por encima del filo de los incisivos de abajo (en D)

REGIONES = ("boca", "ojo_L", "ojo_R", "ceja_L", "ceja_R", "mejilla_L", "mejilla_R", "nariz", "menton_cuello",
            "frente", "interior", "resto")
RESTO = len(REGIONES) - 1
INTERIOR = REGIONES.index("interior")
# alcance de cada región por la piel, en D (el de los ojos, en radios del ojo)
ALCANCE = {"boca": 0.35, "ojo": 0.8, "ceja": 0.3, "nariz": 0.3, "mejilla": 0.55, "menton_cuello": 1.0,
           "frente": 0.7}

# combinaciones exigentes: valores del lado izquierdo y del centro; el derecho se pone en espejo (poses.simetrica)
COMBINACIONES = (
    ("abrir+sonrisas", {"C_mandibula_CTRL.translateY": -1.0, "L_comisura_CTRL.translateY": 1.0}),
    ("abrir+estirar", {"C_mandibula_CTRL.translateY": -1.0, "L_comisura_CTRL.translateX": 1.0}),
    ("abrir+tristeza", {"C_mandibula_CTRL.translateY": -1.0, "L_comisura_CTRL.translateY": -1.0}),
    ("abrir+pegajosos", {"C_mandibula_CTRL.translateY": -1.0, "C_boca_CTRL.pegajosos": 1.0}),
    ("abrir_0.3+pegajosos", {"C_mandibula_CTRL.translateY": -0.3, "C_boca_CTRL.pegajosos": 1.0}),
    ("abrir_0.3+pegajosos+despegar_min", {"C_mandibula_CTRL.translateY": -0.3, "C_boca_CTRL.pegajosos": 1.0,
                                          "C_boca_CTRL.despegar": 0.1}),
    ("parpadeo", {"L_parpado_CTRL.parpadeo": 1.0}),
    ("parpadeo+entrecerrar", {"L_parpado_CTRL.parpadeo": 1.0, "L_parpado_inf_CTRL.translateY": 1.0}),
    ("parpadeo+altura_0", {"L_parpado_CTRL.parpadeo": 1.0, "L_parpado_CTRL.altura_cierre": 0.0}),
    ("parpadeo+altura_1", {"L_parpado_CTRL.parpadeo": 1.0, "L_parpado_CTRL.altura_cierre": 1.0}),
    ("parpadeo+apretar+mejilla", {"L_parpado_CTRL.parpadeo": 1.0, "L_parpado_CTRL.apretar": 1.0,
                                  "L_mejilla_CTRL.translateY": 1.0}),
    ("cejas_arriba+ojos_abiertos", {"L_ceja_CTRL.translateY": 1.0, "L_ceja_int_CTRL.translateY": 1.0,
                                    "L_parpado_CTRL.translateY": 1.0, "L_parpado_inf_CTRL.translateY": -1.0}),
    ("cejas_abajo+juntas+apretar", {"L_ceja_CTRL.translateY": -1.0, "L_ceja_CTRL.translateX": -1.0,
                                    "L_parpado_CTRL.apretar": 1.0, "C_nariz_CTRL.translateY": 1.0}),
    ("risa", {"L_comisura_CTRL.translateY": 1.0, "L_comisura_CTRL.translateX": 0.5, "L_mejilla_CTRL.translateY": 1.0,
              "L_parpado_inf_CTRL.translateY": 1.0, "L_parpado_CTRL.apretar": 1.0,
              "C_mandibula_CTRL.translateY": -0.5}),
    ("abrir+lado", {"C_mandibula_CTRL.translateY": -1.0, "C_mandibula_CTRL.translateX": 1.0}),
    ("abrir+adelante", {"C_mandibula_CTRL.translateY": -1.0, "C_mandibula_CTRL.translateZ": 1.0}),
    ("boca_girada+abrir", {"C_boca_entera_CTRL.rotateZ": 30.0, "C_mandibula_CTRL.translateY": -1.0}),
    ("boca_lado+arriba+abrir", {"C_boca_entera_CTRL.translateX": 1.0, "C_boca_entera_CTRL.translateY": 1.0,
                                "C_mandibula_CTRL.translateY": -0.5}),
    ("fruncir_U+abrir_0.5", {"C_boca_CTRL.fruncir_U": 1.0, "C_mandibula_CTRL.translateY": -0.5}),
    ("fruncir_O+abrir", {"C_boca_CTRL.fruncir_O": 1.0, "C_mandibula_CTRL.translateY": -1.0}),
    ("cerrar_mas+apretar+M", {"C_mandibula_CTRL.translateY": 0.2, "C_boca_CTRL.labios_apretar": 1.0,
                              "C_boca_CTRL.vis_M": 1.0}),
    ("labios_dentro", {"C_labio_sup_CTRL.translateZ": -1.0, "C_labio_inf_CTRL.translateZ": -1.0,
                       "L_comisura_CTRL.translateZ": -1.0}),
    ("asco_fuerte", {"C_labio_sup_CTRL.translateY": 1.0, "L_labio_sup_CTRL.translateY": 1.0,
                     "C_nariz_CTRL.translateY": 1.0, "L_mejilla_CTRL.translateY": 1.0}),
    ("abrir+menton_abajo+cuello", {"C_mandibula_CTRL.translateY": -1.0, "C_menton_CTRL.translateY": -1.0,
                                   "L_cuello_CTRL.translateY": -1.0}),
    ("mirada_arriba+parpadeo_0.5", {"C_mirada_CTRL.translateY": "arriba", "L_parpado_CTRL.parpadeo": 0.5}),
    ("mirada_abajo+seguimiento_1", {"C_mirada_CTRL.translateY": "abajo", "L_parpado_CTRL.seguimiento": 1.0}),
    # los párpados cerrados con las cejas que tiran de ellos: las dos abajo, o una arriba (la R: lo de «L_» se copia
    # en el otro lado y lo de «R_», no)
    ("parpadeo+cejas_abajo", {"L_parpado_CTRL.parpadeo": 1.0, "L_ceja_CTRL.translateY": -1.0}),
    ("parpadeo+ceja_arriba", {"L_parpado_CTRL.parpadeo": 1.0, "R_ceja_CTRL.translateY": 1.0}),
    # (versión 4) la mandíbula de lado con la boca cerrada y algo más (R2C-04, como medir_extra de la revisión):
    # sonreír, fruncir o cerrar más. La mandíbula sola de lado o adelante (±1) ya va en los canales, con la rendija y
    # los dientes medidos
    ("sonrisa+lado", {"C_mandibula_CTRL.translateX": 1.0, "L_comisura_CTRL.translateY": 1.0,
                      "R_comisura_CTRL.translateY": 1.0}),
    ("fruncir_U+lado", {"C_mandibula_CTRL.translateX": 1.0, "C_boca_CTRL.fruncir_U": 1.0}),
    ("cerrar+lado", {"C_mandibula_CTRL.translateY": 0.2, "C_mandibula_CTRL.translateX": 1.0}),
)
# las del módulo cartoon: solo si el rig tiene todos sus controles (sin él, quedarían repetidas las de arriba): el ojo
# pequeño o grande, también cerrado, con la pupila, y estirar con el ojo cerrado o las cejas arriba. Los canales
# solos (tamaño del ojo, pupila, estirar) ya van en los canales.
COMBINACIONES_CARTOON = (
    ("tamano_ojo_0.5+parpadeo", {"L_mirada_CTRL.tamano_ojo": 0.5, "L_parpado_CTRL.parpadeo": 1.0}),
    ("tamano_ojo_1.8+parpadeo", {"L_mirada_CTRL.tamano_ojo": 1.8, "L_parpado_CTRL.parpadeo": 1.0}),
    ("tamano_ojo_1.8+pupila_1", {"L_mirada_CTRL.tamano_ojo": 1.8, "L_mirada_CTRL.pupila": 1.0}),
    ("tamano_ojo_0.5+pupila_-1", {"L_mirada_CTRL.tamano_ojo": 0.5, "L_mirada_CTRL.pupila": -1.0}),
    ("estirar+parpadeo", {"C_estirar_CTRL.translateY": 1.0, "L_parpado_CTRL.parpadeo": 1.0}),
    ("encoger+parpadeo", {"C_estirar_CTRL.translateY": -1.0, "L_parpado_CTRL.parpadeo": 1.0}),
    ("estirar+cejas_arriba", {"C_estirar_CTRL.translateY": 1.0, "L_ceja_CTRL.translateY": 1.0}),
)
RAPIDAS = (("abrir", {"C_mandibula_CTRL.translateY": -1.0}), ("parpadeo", {"L_parpado_CTRL.parpadeo": 1.0}))


# --- topología -------------------------------------------------------------------------------------

def grupos_caras(caras, indices):
    """Las caras ``indices`` agrupadas por número de lados: ``[(ids, matriz F×k de vértices)]``, para calcular
    normales y áreas sin bucles de Python."""
    por_k = {}
    for f in indices:
        c = caras[f]
        ids, vs = por_k.setdefault(len(c), ([], []))
        ids.append(f)
        vs.append(c)
    return [(np.array(ids, dtype=np.int64), np.array(vs, dtype=np.int64)) for _, (ids, vs) in sorted(por_k.items())]


class Topologia(object):
    """Lo que no cambia de una pose a otra: las caras de la piel (``indices``), sus aristas (sin repetir, con sus
    dos caras si las tiene), los vecinos de cada vértice y qué vértices son de la piel.

    ``caras``: lista de listas de vértices (todas las de la malla); ``piel``: ``piel[f]`` es cierto si la cara es
    de la piel (``reparar.Malla.piel``); ``n``: número de vértices.
    """

    def __init__(self, caras, piel, n):
        self.n = n
        self.n_caras = len(caras)
        self.indices = np.array([f for f in range(len(caras)) if piel[f]], dtype=np.int64)
        self.grupos = grupos_caras(caras, self.indices)
        pares, de_cara = [], []
        for ids, V in self.grupos:
            k = V.shape[1]
            pares.append(np.stack([V, np.roll(V, -1, axis=1)], axis=2).reshape(-1, 2))
            de_cara.append(np.repeat(ids, k))
        pares = np.concatenate(pares) if pares else np.zeros((0, 2), dtype=np.int64)
        de_cara = np.concatenate(de_cara) if de_cara else np.zeros(0, dtype=np.int64)
        pares.sort(axis=1)
        self.aristas, inversa = np.unique(pares, axis=0, return_inverse=True)
        inversa = inversa.reshape(-1)
        # las dos caras de cada arista (-1 si es borde; con más de dos, las dos primeras)
        orden = np.argsort(inversa, kind="stable")
        e_ord, f_ord = inversa[orden], de_cara[orden]
        primera = np.ones(len(e_ord), dtype=bool)
        primera[1:] = e_ord[1:] != e_ord[:-1]
        self.caras_arista = np.full((len(self.aristas), 2), -1, dtype=np.int64)
        self.caras_arista[e_ord[primera], 0] = f_ord[primera]
        segunda = np.zeros(len(e_ord), dtype=bool)
        segunda[1:] = (~primera[1:]) & primera[:-1]
        self.caras_arista[e_ord[segunda], 1] = f_ord[segunda]
        self.interiores = np.nonzero(self.caras_arista[:, 1] >= 0)[0]
        self.borde = np.zeros(n, dtype=bool)
        self.borde[self.aristas[self.caras_arista[:, 1] < 0].reshape(-1)] = True
        # vecinos: las aristas en los dos sentidos
        a, b = self.aristas[:, 0], self.aristas[:, 1]
        self.dir_i = np.concatenate([a, b])
        self.dir_j = np.concatenate([b, a])
        self.grado = np.bincount(self.dir_i, minlength=n)
        self.en_piel = self.grado > 0
        # anillo de caras (para los picos): los pares de vértices que comparten alguna cara, en los dos sentidos
        pares_c = [np.stack([V[:, a], V[:, b]], axis=1)
                   for _, V in self.grupos for a in range(V.shape[1]) for b in range(a + 1, V.shape[1])]
        pares_c = np.unique(np.sort(np.concatenate(pares_c), axis=1), axis=0) if pares_c \
            else np.zeros((0, 2), dtype=np.int64)
        self.anillo_i = np.concatenate([pares_c[:, 0], pares_c[:, 1]])
        self.anillo_j = np.concatenate([pares_c[:, 1], pares_c[:, 0]])
        self.grado_anillo = np.bincount(self.anillo_i, minlength=n)
        # región de cada cara: la del vértice del que más tiene (la pone ``poner_regiones``)
        self.region_v = np.full(n, RESTO, dtype=np.int64)
        self.region_c = np.full(self.n_caras, RESTO, dtype=np.int64)

    def poner_regiones(self, region_v):
        self.region_v = np.asarray(region_v, dtype=np.int64)
        cuenta = np.zeros((self.n_caras, len(REGIONES)), dtype=np.int64)
        for ids, V in self.grupos:
            for k in range(V.shape[1]):
                np.add.at(cuenta, (ids, self.region_v[V[:, k]]), 1)
        self.region_c = np.where(cuenta.sum(1) > 0, cuenta.argmax(1), RESTO)


# --- medidas de la malla (sin Maya) ----------------------------------------------------------------

def normales_caras(P, topo):
    """Vector de Newell de cada cara de la piel (normal sin normalizar, de largo 2 · área). ``n_caras × 3``: las
    caras que no son de la piel quedan a cero."""
    N = np.zeros((topo.n_caras, 3))
    for ids, V in topo.grupos:
        A = P[V]
        B = P[np.roll(V, -1, axis=1)]
        N[ids, 0] = ((A[..., 1] - B[..., 1]) * (A[..., 2] + B[..., 2])).sum(1)
        N[ids, 1] = ((A[..., 2] - B[..., 2]) * (A[..., 0] + B[..., 0])).sum(1)
        N[ids, 2] = ((A[..., 0] - B[..., 0]) * (A[..., 1] + B[..., 1])).sum(1)
    return N


def areas_caras(N):
    return 0.5 * np.linalg.norm(N, axis=1)


def normales_vertices(N, topo):
    """Normal unitaria de cada vértice de la piel: la suma de las de sus caras (``N``, de ``normales_caras``, ya
    pesadas por el área); cero en los que no son de la piel."""
    salida = np.zeros((topo.n, 3))
    for ids, V in topo.grupos:
        for k in range(V.shape[1]):
            np.add.at(salida, V[:, k], N[ids])
    largo = np.linalg.norm(salida, axis=1)
    return np.where(largo[:, None] > 1e-300, salida / np.maximum(largo, 1e-300)[:, None], 0.0)


def areas_vertices(areas, topo):
    """Área de cada vértice: la parte que le toca de sus caras (área / número de lados)."""
    salida = np.zeros(topo.n)
    for ids, V in topo.grupos:
        k = V.shape[1]
        np.add.at(salida, V.reshape(-1), np.repeat(areas[ids] / k, k))
    return salida


def largos(P, aristas):
    return np.linalg.norm(P[aristas[:, 0]] - P[aristas[:, 1]], axis=1)


def estiramiento(R, P, aristas):
    """r = largo en la pose / largo en reposo de cada arista (NaN en las de largo 0 en reposo)."""
    l0, l1 = largos(R, aristas), largos(P, aristas)
    r = np.full(len(aristas), np.nan)
    ok = l0 > 1e-12
    r[ok] = l1[ok] / l0[ok]
    return r


def giros(N0, N1, indices):
    """Ángulo (grados) que gira la normal de cada cara de ``indices`` de reposo a la pose. Una cara que se queda
    sin área gira 180° (se ha aplastado); una que ya no tenía área en reposo, 0°."""
    a, b = N0[indices], N1[indices]
    la, lb = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
    salida = np.zeros(len(indices))
    ok = la > 1e-12
    aplastada = ok & (lb <= 1e-9 * np.maximum(la, 1e-30))
    bien = ok & ~aplastada
    cos = (a[bien] * b[bien]).sum(1) / (la[bien] * lb[bien])
    salida[bien] = np.degrees(np.arccos(np.clip(cos, -1.0, 1.0)))
    salida[aplastada] = 180.0
    return salida


def angulos_diedros(N, topo):
    """Ángulo (grados) entre las normales de las dos caras de cada arista interior (``topo.interiores``)."""
    f, g = topo.caras_arista[topo.interiores, 0], topo.caras_arista[topo.interiores, 1]
    a, b = N[f], N[g]
    la, lb = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
    ok = (la > 1e-12) & (lb > 1e-12)
    salida = np.zeros(len(f))
    salida[ok] = np.degrees(np.arccos(np.clip((a[ok] * b[ok]).sum(1) / (la[ok] * lb[ok]), -1.0, 1.0)))
    return salida


def dobleces(N0, N1, topo, limite=DOBLEZ, mas=DOBLEZ_MAS):
    """Aristas interiores (índices en ``topo.aristas``) donde aparece un pliegue: en la pose sus caras forman más
    de ``limite`` grados y al menos ``mas`` grados más que en reposo. Devuelve ``(indices, ángulo en la pose)``."""
    d0, d1 = angulos_diedros(N0, topo), angulos_diedros(N1, topo)
    malas = (d1 > limite) & (d1 - d0 > mas)
    return topo.interiores[malas], d1[malas]


def largo_medio(R, topo):
    """Largo medio de las aristas de la piel que llegan a cada vértice (en reposo)."""
    l0 = largos(R, topo.aristas)
    suma = np.bincount(topo.dir_i, weights=np.concatenate([l0, l0]), minlength=topo.n)
    return suma / np.maximum(topo.grado, 1)


PICO_DISPERSION = 0.01  # picos: direcciones en que los vecinos se separan menos que esto (de la mayor) no se ajustan


def _sumar(i, valores, n):
    """Suma de ``valores`` (filas) por ``i``: matriz n × columnas."""
    return np.stack([np.bincount(i, weights=valores[:, k], minlength=n) for k in range(valores.shape[1])], 1)


def preparar_picos(R, topo, ref=None):
    """Lo de ``picos`` que no cambia de una pose a otra: el centro de los vecinos de cada vértice (los de su anillo
    de caras), dónde está cada vecino respecto a ese centro y la pseudoinversa de cómo se reparten (sin las
    direcciones en que casi no se separan, como la normal en una zona plana)."""
    n = topo.n
    i, j = topo.anillo_i, topo.anillo_j
    cnt = np.maximum(topo.grado_anillo, 1).astype(float)
    pm = _sumar(i, R[j], n) / cnt[:, None]
    q = R[j] - pm[i]
    C = _sumar(i, (q[:, :, None] * q[:, None, :]).reshape(-1, 9), n).reshape(n, 3, 3)
    w, U = np.linalg.eigh(C)
    inv = np.where(w > PICO_DISPERSION * np.maximum(w[:, -1:], 1e-300), 1.0 / np.maximum(w, 1e-300), 0.0)
    Cp = np.einsum("nij,nj,nkj->nik", U, inv, U)
    return {"pm": pm, "q": q, "Cp": Cp, "cnt": cnt, "ref": largo_medio(R, topo) if ref is None else ref}


def picos(R, P, topo, ref=None, prep=None):
    """Lo que se sale cada vértice de lo que le toca por sus vecinos, en largos de arista (ver arriba).

    Para cada vértice se ajusta por mínimos cuadrados el desplazamiento de los vértices de sus caras a una función
    afín de su posición en reposo (d = d̄ + M · (p - p̄)) y se compara el desplazamiento del vértice con el que da
    esa función en su sitio: mover, girar o escalar (aunque sea en el borde) da 0; un bulto o un pellizco, no.
    ``ref``: largo medio de sus aristas (``largo_medio``); ``prep``: ``preparar_picos`` (para no repetirlo en cada
    pose). Los vértices sin vecinos dan 0."""
    if prep is None:
        prep = preparar_picos(R, topo, ref)
    n = topo.n
    i, j = topo.anillo_i, topo.anillo_j
    d = P - R
    dm = _sumar(i, d[j], n) / prep["cnt"][:, None]
    # B = Σ (d_j - d̄) qᵀ = Σ d_j qᵀ, porque las q de cada vértice suman 0
    q = prep["q"]
    B = _sumar(i, (d[j][:, :, None] * q[:, None, :]).reshape(-1, 9), n).reshape(n, 3, 3)
    M = np.matmul(B, prep["Cp"])
    prevista = dm + np.einsum("nij,nj->ni", M, R - prep["pm"])
    salida = np.linalg.norm(d - prevista, axis=1) / np.maximum(prep["ref"], 1e-12)
    salida[topo.grado_anillo == 0] = 0.0
    return salida


def desplazamiento(R, P):
    return np.linalg.norm(P - R, axis=1)


# --- penetraciones (sin Maya) ----------------------------------------------------------------------

def triangulos(caras):
    """Abanico de triángulos de unas caras (lista de listas): matriz T×3."""
    salida = []
    for c in caras:
        for k in range(1, len(c) - 1):
            salida.append((c[0], c[k], c[k + 1]))
    return np.array(salida, dtype=np.int64).reshape(-1, 3)


def rayos_desde(centro, direcciones, V, T, bloque=64):
    """Distancia a lo más lejano que corta cada rayo (desde ``centro`` en cada dirección unitaria) en los triángulos
    ``T`` de los puntos ``V`` (Möller-Trumbore). NaN si el rayo no corta nada."""
    return _rayos(centro, direcciones, V, T, bloque)[0]


def rayos_con_triangulo(centro, direcciones, V, T, bloque=64):
    """Como ``rayos_desde``, y además el triángulo de ``T`` donde corta lo más lejano y sus baricéntricas:
    ``(t, triangulo, u, v)``, con el punto ``V[T[k, 0]] · (1 - u - v) + V[T[k, 1]] · u + V[T[k, 2]] · v``. NaN y -1
    si el rayo no corta nada."""
    return _rayos(centro, direcciones, V, T, bloque, True)


def _rayos(centro, direcciones, V, T, bloque=64, detalle=False):
    centro = np.asarray(centro, dtype=float)
    n = len(direcciones)
    salida = np.full(n, np.nan)
    tri, uu, vv = np.full(n, -1, dtype=np.int64), np.zeros(n), np.zeros(n)
    if not n or not len(T):
        return (salida, tri, uu, vv) if detalle else (salida,)
    v0, v1, v2 = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    e1, e2 = v1 - v0, v2 - v0
    tvec = centro[None, :] - v0
    qvec = np.cross(tvec, e1)
    t_num = (e2 * qvec).sum(1)
    for k in range(0, n, bloque):
        Dr = direcciones[k:k + bloque]
        pvec = np.cross(Dr[:, None, :], e2[None, :, :])
        det = (e1[None] * pvec).sum(-1)
        ok = np.abs(det) > 1e-14
        inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
        u = (tvec[None] * pvec).sum(-1) * inv
        v = (Dr[:, None, :] * qvec[None]).sum(-1) * inv
        t = t_num[None] * inv
        corta = ok & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1.0 + 1e-9) & (t > 0.0)
        tt = np.where(corta, t, -np.inf)
        lejos = tt.max(1)
        salida[k:k + bloque] = np.where(np.isfinite(lejos), lejos, np.nan)
        if detalle:
            j = tt.argmax(1)
            filas = np.arange(len(Dr))
            hay = np.isfinite(lejos)
            tri[k:k + bloque] = np.where(hay, j, -1)
            uu[k:k + bloque] = np.where(hay, u[filas, j], 0.0)
            vv[k:k + bloque] = np.where(hay, v[filas, j], 0.0)
    return (salida, tri, uu, vv) if detalle else (salida,)


def hondura_ojo(P, candidatos, centro, V, T, radio_max):
    """Cuánto se mete cada vértice ``candidatos`` de la piel (puntos ``P``) dentro del ojo (puntos ``V``, triángulos
    ``T``, centro de giro ``centro``): distancia de la superficie de fuera del ojo al centro en la dirección del
    vértice menos la del vértice. Positivo = dentro; 0 si no puede estar dentro (más lejos que ``radio_max``) o el
    rayo no corta el ojo."""
    salida = np.zeros(len(candidatos))
    if not len(candidatos):
        return salida
    v = P[candidatos] - np.asarray(centro)[None, :]
    rho = np.linalg.norm(v, axis=1)
    cerca = (rho < radio_max) & (rho > 1e-12)
    if cerca.any():
        lejos = rayos_desde(centro, v[cerca] / rho[cerca, None], V, T)
        h = lejos - rho[cerca]
        salida[cerca] = np.where(np.isfinite(h), h, 0.0)
    return salida


def orden_espacial(P, celda):
    """Índices de los puntos ``P`` ordenados por celdas de una rejilla en X, Y (fila a fila), para que los grupos
    seguidos estén juntos."""
    if not len(P):
        return np.zeros(0, dtype=np.int64)
    ij = np.floor(P[:, :2] / float(celda)).astype(np.int64)
    return np.lexsort((P[:, 0], ij[:, 0], ij[:, 1]))


def hondura_dientes(P, candidatos, V, T, bloque=48):
    """Cuánto queda cada vértice ``candidatos`` por detrás de lo más adelantado de los dientes (puntos ``V``,
    triángulos ``T``) justo delante de él: un rayo desde el vértice hacia +Z (hacia donde mira la cara) y la
    distancia al corte más lejano; 0 si no corta nada (positivo = detrás de los dientes o dentro). Conviene que
    ``candidatos`` estén ordenados por zonas (``orden_espacial``): cada grupo de ``bloque`` solo se compara con
    los triángulos que caen en su caja."""
    salida = np.zeros(len(candidatos))
    if not len(candidatos) or not len(T):
        return salida
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    xmin = np.minimum(np.minimum(a[:, 0], b[:, 0]), c[:, 0])
    xmax = np.maximum(np.maximum(a[:, 0], b[:, 0]), c[:, 0])
    ymin = np.minimum(np.minimum(a[:, 1], b[:, 1]), c[:, 1])
    ymax = np.maximum(np.maximum(a[:, 1], b[:, 1]), c[:, 1])
    zmax = np.maximum(np.maximum(a[:, 2], b[:, 2]), c[:, 2])
    e0, e1 = b - a, c - a
    den = e0[:, 0] * e1[:, 1] - e1[:, 0] * e0[:, 1]
    plano = np.abs(den) > 1e-18
    Q = P[candidatos]
    for k in range(0, len(Q), bloque):
        q = Q[k:k + bloque]
        util = np.nonzero(plano & (xmax >= q[:, 0].min()) & (xmin <= q[:, 0].max()) & (ymax >= q[:, 1].min())
                          & (ymin <= q[:, 1].max()) & (zmax > q[:, 2].min()))[0]
        if not len(util):
            continue
        dx = q[:, None, 0] - a[None, util, 0]
        dy = q[:, None, 1] - a[None, util, 1]
        s = (dx * e1[None, util, 1] - e1[None, util, 0] * dy) / den[None, util]
        t = (e0[None, util, 0] * dy - dx * e0[None, util, 1]) / den[None, util]
        dentro = (s >= -1e-9) & (t >= -1e-9) & (s + t <= 1.0 + 1e-9)
        z = a[None, util, 2] + s * e0[None, util, 2] + t * e1[None, util, 2]
        h = np.where(dentro, z - q[:, None, 2], -np.inf).max(1)
        salida[k:k + bloque] = np.maximum(h, 0.0)
    return salida


def detras_de_los_dientes(P, candidatos, V, radio, margen, bloque=256):
    """Cuáles de ``candidatos`` (vértices de ``P``) quedan más de ``margen`` por detrás de lo más adelantado de los
    dientes (puntos ``V``) que tienen a menos de ``radio`` en X, Y: el saco de la boca y las encías del modelo.
    Donde no hay dientes cerca, ninguno."""
    candidatos = np.asarray(candidatos, dtype=np.int64)
    salida = np.zeros(len(candidatos), dtype=bool)
    V = np.asarray(V, dtype=float)
    if not len(candidatos) or not len(V):
        return salida
    Q = P[candidatos]
    caja = ((Q[:, 0] > V[:, 0].min() - radio) & (Q[:, 0] < V[:, 0].max() + radio)
            & (Q[:, 1] > V[:, 1].min() - radio) & (Q[:, 1] < V[:, 1].max() + radio))
    utiles = np.nonzero(caja)[0]
    r2 = float(radio) ** 2
    for k in range(0, len(utiles), bloque):
        idx = utiles[k:k + bloque]
        q = Q[idx]
        d2 = (q[:, None, 0] - V[None, :, 0]) ** 2 + (q[:, None, 1] - V[None, :, 1]) ** 2
        zmax = np.where(d2 < r2, V[None, :, 2], -np.inf).max(1)
        salida[idx] = np.isfinite(zmax) & (q[:, 2] < zmax - margen)
    return salida


def cruce_labios(P, sup, inf):
    """Lo que sube el borde del labio de abajo por encima del de arriba en la X de cada vértice ``sup`` del
    borde de arriba (positivo = cruzados). ``inf``: vértices del borde de abajo (se interpola por X)."""
    if len(sup) == 0 or len(inf) < 2:
        return np.zeros(len(sup))
    xi, yi = P[inf, 0], P[inf, 1]
    orden = np.argsort(xi)
    xs, ys = xi[orden], yi[orden]
    y_inf = np.interp(P[sup, 0], xs, ys)
    fuera = (P[sup, 0] < xs[0]) | (P[sup, 0] > xs[-1])
    return np.where(fuera, 0.0, y_inf - P[sup, 1])


# --- ojos deformados y párpados ------------------------------------------------------------------------

def _afin(V0, V1, c0):
    """``(centro, M, resto)``: el ajuste afín por mínimos cuadrados de ``V0`` a ``V1`` (adónde lleva ``c0``, su parte
    lineal y lo que le falta a cada punto); None con menos de 4 puntos o todos en un plano."""
    if len(V0) < 4:
        return None
    m0, m1 = V0.mean(0), V1.mean(0)
    X = V0 - m0
    sv = np.linalg.svd(X, compute_uv=False)
    if sv[-1] <= 1e-9 * max(sv[0], 1e-300):
        return None
    A = np.linalg.lstsq(X, V1 - m1, rcond=None)[0]
    return m1 + (c0 - m0) @ A, A.T, np.linalg.norm(X @ A + m1 - V1, axis=1)


def deformacion_ojo(V0, V1, c0, n_max=3000):
    """``(centro, M)``: el ajuste afín (por mínimos cuadrados) que lleva los puntos del ojo en reposo ``V0`` a los de la
    pose ``V1`` (``p1 ≈ M · p0 + t``): adónde lleva el centro de reposo ``c0`` y su parte lineal ``M`` (3×3). Es exacto
    si el ojo entero se mueve, gira (alrededor de su joint: da el joint), se escala (el tamaño del ojo) o se estira (el
    squash de «estirar», casi afín en lo que ocupa un ojo). Con menos de 4 puntos, o todos en un plano, mueve ``c0`` lo
    que se mueve su centro y ``M`` es la identidad.

    Una forma del propio ojo por delante (la pupila, que se agranda o se encoge sin mover los párpados) no es afín y
    torcería el ajuste (el párpado saldría despegado sin moverse): si algún punto se sale de lo afín más de ``AFIN_OJO``
    del tamaño del ojo, pero la parte de atrás (a más de ``DETRAS_OJO`` grados de la mirada en reposo, +Z) sigue un
    ajuste casi exacto (``EXACTO_OJO``), vale el de la parte de atrás. El squash de «estirar» no es exacto tampoco
    atrás: con él vale el de todo el ojo."""
    V0 = np.asarray(V0, dtype=float).reshape(-1, 3)
    V1 = np.asarray(V1, dtype=float).reshape(-1, 3)
    c0 = np.asarray(c0, dtype=float)
    if len(V0) > n_max:
        k = np.linspace(0, len(V0) - 1, n_max).astype(np.int64)
        V0, V1 = V0[k], V1[k]
    if not len(V0):
        return c0.copy(), np.eye(3)
    todo = _afin(V0, V1, c0)
    if todo is None:
        return c0 + (V1.mean(0) - V0.mean(0)), np.eye(3)
    tam = math.sqrt(float(((V0 - V0.mean(0)) ** 2).sum(1).mean()))
    if todo[2].max() > AFIN_OJO * tam:
        v = V0 - c0[None, :]
        atras = v[:, 2] < math.cos(math.radians(DETRAS_OJO)) * np.linalg.norm(v, axis=1)
        detras = _afin(V0[atras], V1[atras], c0)
        if detras is not None and detras[2].max() <= EXACTO_OJO * tam:
            return detras[0], detras[1]
    return todo[0], todo[1]


def centro_afin(V0, V1, c0, n_max=3000):
    """Adónde lleva la deformación del ojo su centro de reposo ``c0`` (``deformacion_ojo``)."""
    return deformacion_ojo(V0, V1, c0, n_max)[0]


def corte_ojo(P, idx, centro, V, T):
    """``(rho, lejos)`` de los vértices ``idx`` de ``P``: su distancia al centro del ojo y la de la superficie de fuera
    del ojo (puntos ``V``, triángulos ``T``) en su dirección: lo más lejano que corta el rayo desde el centro (con la
    córnea; si el ojo tiene capas por dentro, no cuentan). ``lejos`` es NaN si el rayo no corta el ojo."""
    idx = np.asarray(idx, dtype=np.int64)
    centro = np.asarray(centro, dtype=float)
    v = P[idx] - centro[None, :]
    rho = np.linalg.norm(v, axis=1)
    lejos = np.full(len(idx), np.nan)
    ok = rho > 1e-12
    if ok.any():
        lejos[ok] = rayos_desde(centro, v[ok] / rho[ok, None], V, T)
    return rho, lejos


def fraccion_ojo(P, idx, centro, V, T, radio_max=np.inf):
    """Lo que se mete cada vértice ``idx`` en el ojo en proporción a la superficie en su dirección:
    ``(lejos - rho) / lejos`` (``corte_ojo``; positivo = dentro, negativo = fuera). 0 si está más lejos que
    ``radio_max`` del centro o el rayo no corta el ojo. Una proporción a lo largo de un rayo no cambia si el ojo y la
    piel se estiran juntos (afín): es lo que se compara con el reposo."""
    salida = np.zeros(len(idx))
    idx = np.asarray(idx, dtype=np.int64)
    cerca = np.nonzero(np.linalg.norm(P[idx] - np.asarray(centro, dtype=float)[None, :], axis=1) < radio_max)[0]
    if not len(cerca):
        return salida
    rho, lejos = corte_ojo(P, idx[cerca], centro, V, T)
    ok = np.isfinite(lejos) & (lejos > 1e-12)
    salida[cerca[ok]] = (lejos[ok] - rho[ok]) / lejos[ok]
    return salida


def hondura_ojo_nueva(P, candidatos, centro, V, T, radio_max, frac_reposo):
    """Lo que se mete cada vértice ``candidatos`` de la piel en el ojo en la pose (centro y puntos del ojo deformado)
    más allá de lo que ya se metía en reposo: ``lejos - rho - max(frac_reposo, 0) · lejos`` (``corte_ojo``;
    ``frac_reposo``: ``fraccion_ojo`` en reposo). En proporción, lo de reposo sigue igual si el ojo y la piel se
    estiran juntos; si solo se mueven o giran, es lo de siempre (la hondura menos la de reposo). Positivo = se mete
    más que en reposo; 0 donde no puede estar dentro (más lejos que ``radio_max``) o el rayo no corta el ojo."""
    salida = np.zeros(len(candidatos))
    if not len(candidatos):
        return salida
    candidatos = np.asarray(candidatos, dtype=np.int64)
    cerca = np.nonzero(np.linalg.norm(P[candidatos] - np.asarray(centro, dtype=float)[None, :], axis=1)
                       < radio_max)[0]
    if not len(cerca):
        return salida
    rho, lejos = corte_ojo(P, candidatos[cerca], centro, V, T)
    ok = np.isfinite(lejos)
    base = np.maximum(np.asarray(frac_reposo, dtype=float)[cerca], 0.0)
    salida[cerca[ok]] = lejos[ok] - rho[ok] - base[ok] * lejos[ok]
    return salida


def ojo_abierto(P, borde, n_arriba, centro, minimo=3.0, filo=None):
    """Máscara de los vértices ``borde`` (los ``n_arriba`` primeros, del párpado de arriba; los demás, del de abajo)
    junto a los que el ojo está abierto en la pose: entre ese vértice y el del otro párpado más cercano en X hay más
    de ``minimo`` grados alrededor del centro del ojo, visto de lado (como ``autocomprobar.medir_parpado``). Con los
    párpados juntos o cruzados (el ojo cerrado ahí) lo que se separe del ojo no se ve. Con ``filo`` (versión 4), entre
    los filos que se ven de los dos párpados (``aberturas``): el borde a veces queda por detrás del filo y los
    vértices del borde se separan aunque el ojo esté cerrado."""
    if filo is not None:
        return aberturas(P, borde, n_arriba, centro, filo) > minimo
    borde = np.asarray(borde, dtype=np.int64)
    salida = np.ones(len(borde), dtype=bool)
    arriba, abajo = borde[:n_arriba], borde[n_arriba:]
    if not len(arriba) or not len(abajo):
        return salida
    c = np.asarray(centro, dtype=float)
    angulo = np.degrees(np.arctan2(P[borde, 1] - c[1], P[borde, 2] - c[2]))
    a_sup, a_inf = angulo[:n_arriba], angulo[n_arriba:]
    cerca = np.abs(P[arriba, 0][:, None] - P[abajo, 0][None, :]).argmin(1)
    salida[:n_arriba] = a_sup - a_inf[cerca] > minimo
    cerca = np.abs(P[abajo, 0][:, None] - P[arriba, 0][None, :]).argmin(1)
    salida[n_arriba:] = a_sup[cerca] - a_inf > minimo
    return salida


def lejos_de_las_esquinas(P, borde, esquinas, margen):
    """Máscara de los vértices ``borde`` del ojo que quedan a más de ``margen`` (de 0 a 1 a lo ancho del ojo, por la
    x de ``P`` entre sus dos ``esquinas``) de las dos esquinas. Junto a las esquinas los párpados se juntan y lo que se
    ve entre ellos (el lagrimal) no es el ojo."""
    borde = np.asarray(borde, dtype=np.int64)
    esquinas = list(esquinas or [])
    if len(esquinas) < 2:
        return np.ones(len(borde), dtype=bool)
    xa, xb = P[esquinas[0]][0], P[esquinas[1]][0]
    if abs(xb - xa) < 1e-12:
        return np.ones(len(borde), dtype=bool)
    u = (P[borde, 0] - xa) / (xb - xa)
    return (u > margen) & (u < 1.0 - margen)


def lejos_de_la_guia(P, borde, guia):
    """Lo que le falta al borde de un párpado (vértices ``borde`` de ``P``) para pasar por su guía (la posición de
    ``<lado>_parpado_sup`` o ``_inf``): la distancia de la guía a su vértice más cercano. 0 sin guía o sin borde (no
    se puede comprobar)."""
    borde = np.asarray(borde, dtype=np.int64)
    if guia is None or not len(borde):
        return 0.0
    return float(np.linalg.norm(P[borde] - np.asarray(guia, dtype=float)[None, :], axis=1).min())


def en_espejo(P, indices, tol):
    """Los vértices de ``P`` en espejo (``x → -x``) de ``indices``, en el mismo orden, o None si a alguno no le queda
    ninguno a menos de ``tol`` (la malla no es simétrica ahí)."""
    indices = np.asarray(indices, dtype=np.int64)
    salida = np.zeros(len(indices), dtype=np.int64)
    for k, q in enumerate(P[indices] * np.array([-1.0, 1.0, 1.0])):
        d = np.linalg.norm(P - q[None, :], axis=1)
        salida[k] = int(np.argmin(d))
        if d[salida[k]] > tol:
            return None
    return salida


def bordes_parpados(P, ojos_mapa, guias, radios, tol_espejo):
    """``{lado: (arriba, abajo, esquinas, de_donde)}``: el borde de los párpados de cada ojo para el párpado despegado.
    ``ojos_mapa``: ``{lado: (arriba, abajo, esquinas)}`` (``zonas.Mapa.ojos``); ``guias``: las posiciones de las guías
    (``<lado>_parpado_sup`` / ``_inf``); ``radios``: el radio de cada ojo; ``P``: los puntos del mapa.

    El borde de un párpado vale si pasa a menos de ``GUIA_PARPADO`` radios del ojo de su guía (``lejos_de_la_guia``):
    el mapa a veces da un pliegue o la cara de dentro del párpado en vez del filo, y entonces el párpado nunca llega al
    de abajo al cerrar y lo que se despega es otra cosa. Si los dos párpados valen, ``de_donde`` es «mapa»; si no, el
    del otro ojo en espejo (``en_espejo``, con ``tol_espejo``), si allí vale y en espejo pasa por las guías de este ojo
    («espejo»); si tampoco, «lejos de la guía», sin vértices: ese ojo no se mide."""
    def lejos(lado, cual, borde):
        return lejos_de_la_guia(P, borde, guias.get(lado + "_parpado_" + cual)) / max(radios.get(lado) or 0.0, 1e-12)

    def valen(lado, arriba, abajo):
        return lejos(lado, "sup", arriba) <= GUIA_PARPADO and lejos(lado, "inf", abajo) <= GUIA_PARPADO

    salida = {}
    for lado, (arriba, abajo, esquinas) in sorted(ojos_mapa.items()):
        if valen(lado, arriba, abajo):
            salida[lado] = (list(arriba), list(abajo), list(esquinas or []), "mapa")
    for lado, (arriba, abajo, esquinas) in sorted(ojos_mapa.items()):
        if lado in salida:
            continue
        otro = salida.get("R" if lado == "L" else "L")
        espejo = [en_espejo(P, parte, tol_espejo) for parte in otro[:3]] if otro and otro[3] == "mapa" else [None]
        if all(e is not None for e in espejo) and valen(lado, espejo[0], espejo[1]):
            salida[lado] = tuple(e.tolist() for e in espejo) + ("espejo",)
        else:
            salida[lado] = ([], [], list(esquinas or []), "lejos de la guía")
    return salida


def despegado_parpado(P, borde, centro, M, base_reposo):
    """Lo que se separa del ojo cada vértice ``borde`` (del borde de los párpados) en la pose más que en reposo, en el
    espacio del ojo en reposo: ``e - base_reposo`` con ``e = |M⁻¹ · (P - centro)|`` (``centro`` y ``M``, la parte
    lineal de la deformación del ojo: ``deformacion_ojo``), pasado al mundo (por ``|P - centro| / e``).
    ``base_reposo``: su distancia al centro del ojo en reposo (o la de la superficie del ojo en su dirección, si en
    reposo estaba dentro). Positivo: el párpado se aleja del ojo y se abre un hueco hacia la cuenca; negativo: se
    acerca o se mete (eso lo mide la penetración). No cuenta que el párpado deslice por encima del ojo (que gire
    alrededor de su centro), ni que el ojo gire, se escale con el párpado o se estire con «estirar» (ni que la córnea
    se vaya de debajo del párpado al mirar a un lado)."""
    borde = np.asarray(borde, dtype=np.int64)
    if not len(borde):
        return np.zeros(0)
    v = P[borde] - np.asarray(centro, dtype=float)[None, :]
    rho = np.linalg.norm(v, axis=1)
    try:
        e = np.linalg.norm(np.linalg.solve(np.asarray(M, dtype=float), v.T).T, axis=1)
    except np.linalg.LinAlgError:
        e = rho
    escala = np.where(e > 1e-12, rho / np.maximum(e, 1e-300), 1.0)
    return (e - np.asarray(base_reposo, dtype=float)) * escala


def despegado_malla(P, borde, centro, V, V0, c0, T, base_reposo):
    """Lo que se separa del ojo cada vértice ``borde`` en la pose más que en reposo, medido contra la malla del ojo
    deformado (versión 4): el rayo del centro del ojo (``centro``) al vértice corta lo más lejano del ojo en un
    punto (``rayos_con_triangulo``: triángulo de ``T`` y baricéntricas); el mismo punto de la malla en reposo (en
    ``V0``) está a ``r0`` del centro de reposo ``c0``, así que el ojo, en esa dirección, se ha escalado
    ``s = t / r0``; el despegado es ``rho - base_reposo · s`` (``rho``: la distancia del vértice al centro). Con un
    ojo que solo gira o se escala igual en todas las direcciones da lo mismo que ``despegado_parpado``; con un squash
    que no es afín (el de «estirar» encoge la parte de delante del ojo menos que su ajuste afín), sigue a la malla.
    NaN donde el rayo no corta el ojo."""
    borde = np.asarray(borde, dtype=np.int64)
    d = np.full(len(borde), np.nan)
    if not len(borde):
        return d
    centro = np.asarray(centro, dtype=float)
    v = P[borde] - centro[None, :]
    rho = np.linalg.norm(v, axis=1)
    ok = np.nonzero(rho > 1e-12)[0]
    if not len(ok):
        return d
    t, tri, a, b = rayos_con_triangulo(centro, v[ok] / rho[ok, None], V, T)
    hay = tri >= 0
    k = ok[hay]
    tr = T[tri[hay]]
    a, b = a[hay][:, None], b[hay][:, None]
    p0 = V0[tr[:, 0]] * (1.0 - a - b) + V0[tr[:, 1]] * a + V0[tr[:, 2]] * b
    r0 = np.linalg.norm(p0 - np.asarray(c0, dtype=float)[None, :], axis=1)
    s = t[hay] / np.maximum(r0, 1e-300)
    d[k] = rho[k] - np.asarray(base_reposo, dtype=float)[k] * s
    return d


def filo_parpados(topo, R, arriba, abajo, radio, fuera=None, alcance=0.5):
    """El filo de cada párpado (lo que se ve del borde, como ``autocomprobar.filo_parpado``): los vértices de la piel a
    menos de ``alcance`` radios del ojo del borde de ese párpado, andando por la piel (``distancias_piel``, con los
    largos de reposo ``R``), y más cerca de su borde que del otro, con los del borde. ``fuera``: máscara de los que no
    valen (el interior de la cuenca). Devuelve ``(sup, inf)``, índices en orden."""
    a, b = topo.aristas[:, 0], topo.aristas[:, 1]
    largo = np.linalg.norm(R[a] - R[b], axis=1)
    limite = alcance * radio
    ds = distancias_piel(topo.n, topo.aristas, largo, list(arriba), limite)
    di = distancias_piel(topo.n, topo.aristas, largo, list(abajo), limite)
    ok = topo.en_piel.copy()
    if fuera is not None:
        ok &= ~np.asarray(fuera, dtype=bool)
    sup = np.union1d(np.nonzero(ok & (ds <= limite) & (ds <= di))[0], np.asarray(list(arriba), dtype=np.int64))
    inf = np.union1d(np.nonzero(ok & (di <= limite) & (di < ds))[0], np.asarray(list(abajo), dtype=np.int64))
    return sup, inf


def angulos_lado(P, idx, centro):
    """Ángulo (grados) de cada vértice ``idx`` alrededor del centro del ojo, visto de lado: ``atan2(y, z)``."""
    c = np.asarray(centro, dtype=float)
    idx = np.asarray(idx, dtype=np.int64)
    return np.degrees(np.arctan2(P[idx, 1] - c[1], P[idx, 2] - c[2]))


def aberturas(P, borde, n_arriba, centro, filo=None):
    """Lo abierto que está el ojo (grados, alrededor del centro, visto de lado; negativo: cruzado) junto a cada
    vértice ``borde`` (los ``n_arriba`` primeros, del párpado de arriba): entre él y el vértice del otro párpado más
    cercano en X (versión 3). Con ``filo`` (versión 4; ``{"sup", "inf"}``: ``filo_parpados``; ``"x_sup"``,
    ``"x_inf"``, ``"x_borde"``: sus X de reposo, y ``"tramo"``), entre lo más bajo del filo de arriba y lo más alto del
    de abajo (lo que se ve) en un tramo de X de ±``tramo`` (de reposo) alrededor del vértice, como
    ``autocomprobar._faltas``, contando también los dos vértices de antes."""
    borde = np.asarray(borde, dtype=np.int64)
    salida = np.zeros(len(borde))
    arriba, abajo = borde[:n_arriba], borde[n_arriba:]
    if not len(arriba) or not len(abajo):
        return salida
    angulo = angulos_lado(P, borde, centro)
    a_sup, a_inf = angulo[:n_arriba], angulo[n_arriba:]
    cerca_s = np.abs(P[arriba, 0][:, None] - P[abajo, 0][None, :]).argmin(1)
    cerca_i = np.abs(P[abajo, 0][:, None] - P[arriba, 0][None, :]).argmin(1)
    sup_k = np.concatenate([a_sup, a_sup[cerca_i]])        # por vértice del borde: el de arriba (él o su vecino)
    inf_k = np.concatenate([a_inf[cerca_s], a_inf])        # ... y el de abajo
    if filo is not None and len(filo["sup"]) and len(filo["inf"]):
        xb = np.asarray(filo["x_borde"], dtype=float)
        en_s = np.abs(xb[:, None] - np.asarray(filo["x_sup"])[None, :]) <= filo["tramo"]
        en_i = np.abs(xb[:, None] - np.asarray(filo["x_inf"])[None, :]) <= filo["tramo"]
        a_fs, a_fi = angulos_lado(P, filo["sup"], centro), angulos_lado(P, filo["inf"], centro)
        sup_k = np.minimum(sup_k, np.where(en_s, a_fs[None, :], np.inf).min(1))
        inf_k = np.maximum(inf_k, np.where(en_i, a_fi[None, :], -np.inf).max(1))
    return sup_k - inf_k


def rejilla_ojo(R, bordes, radio, D, celda=0.001, margen=0.3):
    """Rejilla de frente sobre un ojo (``(x0, x1, nx, y0, y1, ny)``, como ``z_rejilla``): la caja de los vértices
    ``bordes`` (los dos bordes de los párpados y las esquinas) en reposo más ``margen`` radios del ojo, en celdas de
    ``celda`` D (entre 16 y 400 por lado)."""
    vs = np.asarray(list(bordes), dtype=np.int64)
    x0, x1 = R[vs, 0].min() - margen * radio, R[vs, 0].max() + margen * radio
    y0, y1 = R[vs, 1].min() - margen * radio, R[vs, 1].max() + margen * radio
    nx = int(min(max(math.ceil((x1 - x0) / (celda * D)), 16), 400))
    ny = int(min(max(math.ceil((y1 - y0) / (celda * D)), 16), 400))
    return (float(x0), float(x1), nx, float(y0), float(y1), ny)


def rejilla_movida(rejilla, desplazamiento):
    """La rejilla movida en X, Y (lo que se mueve el centro del ojo)."""
    x0, x1, nx, y0, y1, ny = rejilla
    dx, dy = float(desplazamiento[0]), float(desplazamiento[1])
    return (x0 + dx, x1 + dx, nx, y0 + dy, y1 + dy, ny)


def ojo_a_la_vista(P, T_cab, V, T_ojo, rejilla):
    """Máscara de la rejilla (``z_rejilla``) donde lo primero que se ve de frente (desde +Z) es el ojo (puntos ``V``,
    triángulos ``T_ojo``) y no la cabeza (``P``, ``T_cab``: todas sus caras, también las de dentro)."""
    zc = z_rejilla(P, T_cab, rejilla)
    zo = z_rejilla(V, T_ojo, rejilla)
    return np.isfinite(zo) & (zo > zc)


def alto_columnas(mascara, rejilla):
    """``(alto, x, columnas)``: lo más alto que ocupa la máscara en una columna de la rejilla (en unidades de la
    escena; las celdas de la columna, juntas o no), la X de esa columna y cuántas columnas tienen alguna."""
    x0, x1, nx, y0, y1, ny = rejilla
    cuenta = np.asarray(mascara, dtype=bool).reshape(ny, nx).sum(0)
    if not len(cuenta) or not cuenta.any():
        return 0.0, None, 0
    j = int(np.argmax(cuenta))
    dy, dx = (y1 - y0) / max(ny - 1, 1), (x1 - x0) / max(nx - 1, 1)
    return float(cuenta[j] * dy), float(x0 + j * dx), int((cuenta > 0).sum())


def ojos_que_cierran(valores, minimo=0.999):
    """Los lados (``["L", "R"]``) cuyo ojo tiene que quedar cerrado en una pose (``{"control.canal": valor}``): los que
    tienen el parpadeo a 1 (``minimo``) o más."""
    return [lado for lado in ("L", "R")
            if float((valores or {}).get(lado + "_parpado_CTRL.parpadeo", 0.0) or 0.0) >= minimo]


def esquina_dentro(R, esquinas):
    """``(lagrimal, la otra)``: de las dos esquinas de un ojo, la más cerca de X = 0 en reposo y la otra."""
    a, b = int(esquinas[0]), int(esquinas[1])
    return (a, b) if abs(R[a, 0]) <= abs(R[b, 0]) else (b, a)


def hueco_frente(P, R, arriba, abajo, esquinas):
    """Visto de frente (X, Y), lo que queda cada vértice del borde de arriba por encima del borde de abajo (la
    polilínea de sus vértices y las dos esquinas, en orden por la X de la pose): ``(u, hueco)``, con ``u`` de 0 en el
    lagrimal a 1 en la otra esquina (por la X de reposo). Con el ojo cerrado, positivo: los bordes no se juntan (una
    almendra o una rendija); negativo: el de arriba baja por delante del de abajo."""
    dentro, fuera = esquina_dentro(R, esquinas)
    linea = np.asarray(list(abajo) + [dentro, fuera], dtype=np.int64)
    orden = np.argsort(P[linea, 0], kind="stable")
    arriba = np.asarray(list(arriba), dtype=np.int64)
    hueco = P[arriba, 1] - np.interp(P[arriba, 0], P[linea[orden], 0], P[linea[orden], 1])
    ancho = R[fuera, 0] - R[dentro, 0]
    u = (R[arriba, 0] - R[dentro, 0]) / (ancho if abs(ancho) > 1e-12 else 1.0)
    return u, hueco


def angulo_lagrimal(P, R, arriba, abajo, esquinas, alcance=0.1):
    """Ángulo (grados, de frente) que forman en el lagrimal los dos bordes: de la esquina a la media de los vértices
    del borde de arriba a menos de ``alcance`` (de 0 a 1 a lo ancho del ojo, en reposo) de ella, y lo mismo con el de
    abajo (sin ninguno tan cerca, el más cercano). Con el ojo cerrado y los bordes juntos, ~0°; una almendra o un
    lazo en la esquina lo abren."""
    dentro, fuera = esquina_dentro(R, esquinas)
    ancho = R[fuera, 0] - R[dentro, 0]
    ancho = ancho if abs(ancho) > 1e-12 else 1.0

    def hacia(borde):
        borde = np.asarray(list(borde), dtype=np.int64)
        u = (R[borde, 0] - R[dentro, 0]) / ancho
        cerca = borde[u <= alcance]
        if not len(cerca):
            cerca = borde[[int(np.argmin(u))]]
        return P[cerca, :2].mean(0) - P[dentro, :2]

    a, b = hacia(arriba), hacia(abajo)
    largo = float(np.linalg.norm(a) * np.linalg.norm(b))
    if largo <= 1e-300:
        return 0.0
    return math.degrees(math.acos(max(-1.0, min(1.0, float(a @ b) / largo))))


# --- labios con la boca cerrada ------------------------------------------------------------------------

# Lo que abre la boca a propósito: con algo de esto no se mide la rendija entre los labios. (control.canal, signo,
# reposo, margen): abre si signo · (valor - reposo) > margen. La mandíbula, si baja más de 0,05; «cerrar_labios»,
# si no está entero.
ABREN_BOCA = (
    ("C_mandibula_CTRL.translateY", -1.0, 0.0, 0.05),
    ("C_labio_sup_CTRL.translateY", 1.0, 0.0, 1e-6), ("C_labio_inf_CTRL.translateY", -1.0, 0.0, 1e-6),
    ("C_labio_sup_CTRL.translateZ", 1.0, 0.0, 1e-6), ("C_labio_inf_CTRL.translateZ", 1.0, 0.0, 1e-6),
    ("L_labio_sup_CTRL.translateY", 1.0, 0.0, 1e-6), ("R_labio_sup_CTRL.translateY", 1.0, 0.0, 1e-6),
    ("L_labio_inf_CTRL.translateY", -1.0, 0.0, 1e-6), ("R_labio_inf_CTRL.translateY", -1.0, 0.0, 1e-6),
    ("C_boca_CTRL.vis_A", 1.0, 0.0, 1e-6), ("C_boca_CTRL.vis_E", 1.0, 0.0, 1e-6),
    ("C_boca_CTRL.vis_O", 1.0, 0.0, 1e-6), ("C_boca_CTRL.vis_F", 1.0, 0.0, 1e-6),
    ("C_boca_CTRL.pegajosos", 1.0, 0.0, 1e-6), ("C_boca_CTRL.cerrar_labios", -1.0, 1.0, 1e-6),
    ("C_retoque_labio_sup_CTRL.translateY", 1.0, 0.0, 1e-6), ("L_retoque_labio_sup_CTRL.translateY", 1.0, 0.0, 1e-6),
    ("R_retoque_labio_sup_CTRL.translateY", 1.0, 0.0, 1e-6), ("C_retoque_labio_inf_CTRL.translateY", -1.0, 0.0, 1e-6),
    ("L_retoque_labio_inf_CTRL.translateY", -1.0, 0.0, 1e-6), ("R_retoque_labio_inf_CTRL.translateY", -1.0, 0.0, 1e-6),
)


def boca_cerrada(valores):
    """¿Una pose (``{"control.canal": valor}``; lo que no está, en reposo) deja la boca cerrada? Sí salvo que la
    mandíbula baje más de 0,05 o algún canal o atributo de ``ABREN_BOCA`` abra los labios (fruncir, «M», apretar
    los labios o la mandíbula cerrando más la dejan cerrada)."""
    for clave, signo, reposo, margen in ABREN_BOCA:
        v = valores.get(clave)
        if v is not None and signo * (float(v) - reposo) > margen:
            return False
    return True


def apertura_labios(P, sup, inf):
    """Lo abierta que está la boca en cada pareja de los labios (``sup[k]`` del borde del labio de arriba, ``inf[k]`` su
    pareja en el de abajo, en orden por x): ``(P[sup] - P[inf]) · n`` en X, Y (lo que se ve de frente), con ``n`` la
    perpendicular a la línea de los labios en la pose (la del borde de arriba y la del de abajo en esa pareja, hacia
    arriba). Positivo: el de arriba por encima del de abajo; negativo: cruzados. Lo que un labio se desliza sobre el
    otro (la mandíbula de lado o adelante) no abre la boca."""
    sup, inf = np.asarray(sup, dtype=np.int64), np.asarray(inf, dtype=np.int64)
    if not len(sup):
        return np.zeros(0)
    if len(sup) < 2:
        return P[sup, 1] - P[inf, 1]
    t = np.gradient(P[sup, :2], axis=0) + np.gradient(P[inf, :2], axis=0)
    n = np.stack([-t[:, 1], t[:, 0]], axis=1)
    largo = np.linalg.norm(n, axis=1)
    n = np.where(largo[:, None] > 1e-12, n / np.maximum(largo, 1e-300)[:, None], np.array([0.0, 1.0]))
    n = np.where(n[:, 1:2] < 0.0, -n, n)
    return ((P[sup, :2] - P[inf, :2]) * n).sum(1)


def rendija(P, sup, inf, abierta_reposo):
    """La rendija entre los labios en la pose: lo que se abre cada pareja (``apertura_labios``) más allá de lo abierta
    que estaba en reposo (``abierta_reposo``; si en reposo se cruzaban, desde 0: abrirse hasta tocarse no es rendija).
    Positivo: se abre una rendija; negativo: se aprietan o se cruzan."""
    if not len(sup):
        return np.zeros(0)
    return apertura_labios(P, sup, inf) - np.maximum(np.asarray(abierta_reposo, dtype=float), 0.0)


def largo_abierto(g, tramo, umbral):
    """Largo del borde que se abre más de ``umbral``: la suma de los tramos (``tramo[k]``, entre las parejas ``k`` y
    ``k + 1`` en orden por x) con la media de sus dos parejas (``g``, ``rendija``) por encima."""
    g = np.asarray(g, dtype=float)
    if len(g) < 2:
        return 0.0
    medio = (g[1:] + g[:-1]) / 2.0
    return float(np.asarray(tramo, dtype=float)[medio > umbral].sum())


def z_delante(P, T, q, bloque=256):
    """Z de lo más adelantado (lo que se ve de frente, desde +Z) de los triángulos ``T`` de los puntos ``P`` en cada
    punto ``q`` (x, y); -inf donde no hay nada."""
    q = np.asarray(q, dtype=float)
    salida = np.full(len(q), -np.inf)
    if not len(T) or not len(q):
        return salida
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    xmin = np.minimum(np.minimum(a[:, 0], b[:, 0]), c[:, 0])
    xmax = np.maximum(np.maximum(a[:, 0], b[:, 0]), c[:, 0])
    ymin = np.minimum(np.minimum(a[:, 1], b[:, 1]), c[:, 1])
    ymax = np.maximum(np.maximum(a[:, 1], b[:, 1]), c[:, 1])
    e0, e1 = b - a, c - a
    den = e0[:, 0] * e1[:, 1] - e1[:, 0] * e0[:, 1]
    plano = np.abs(den) > 1e-18
    den = np.where(plano, den, 1.0)
    orden = np.lexsort((q[:, 0], q[:, 1]))
    for k in range(0, len(q), bloque):
        idx = orden[k:k + bloque]
        qq = q[idx]
        util = np.nonzero(plano & (xmax >= qq[:, 0].min()) & (xmin <= qq[:, 0].max()) & (ymax >= qq[:, 1].min())
                          & (ymin <= qq[:, 1].max()))[0]
        if not len(util):
            continue
        dx = qq[:, None, 0] - a[None, util, 0]
        dy = qq[:, None, 1] - a[None, util, 1]
        s = (dx * e1[None, util, 1] - e1[None, util, 0] * dy) / den[None, util]
        t = (e0[None, util, 0] * dy - dx * e0[None, util, 1]) / den[None, util]
        dentro = (s >= -1e-9) & (t >= -1e-9) & (s + t <= 1.0 + 1e-9)
        z = a[None, util, 2] + s * e0[None, util, 2] + t * e1[None, util, 2]
        salida[idx] = np.where(dentro, z, -np.inf).max(1)
    return salida


def z_rejilla(P, T, rejilla):
    """Como ``z_delante`` en los centros de una rejilla regular (``rejilla``: ``(x0, x1, nx, y0, y1, ny)``, los puntos
    de ``np.meshgrid(linspace(x0, x1, nx), linspace(y0, y1, ny))`` en fila): cada triángulo se mira solo en las celdas
    de su caja. Devuelve un vector de ``nx · ny`` (fila a fila, como ``ravel``)."""
    x0, x1, nx, y0, y1, ny = rejilla
    salida = np.full(nx * ny, -np.inf)
    if not len(T):
        return salida
    dx, dy = (x1 - x0) / max(nx - 1, 1), (y1 - y0) / max(ny - 1, 1)
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    i0 = np.ceil((np.minimum(np.minimum(a[:, 0], b[:, 0]), c[:, 0]) - x0) / dx - 1e-9).astype(np.int64)
    i1 = np.floor((np.maximum(np.maximum(a[:, 0], b[:, 0]), c[:, 0]) - x0) / dx + 1e-9).astype(np.int64)
    j0 = np.ceil((np.minimum(np.minimum(a[:, 1], b[:, 1]), c[:, 1]) - y0) / dy - 1e-9).astype(np.int64)
    j1 = np.floor((np.maximum(np.maximum(a[:, 1], b[:, 1]), c[:, 1]) - y0) / dy + 1e-9).astype(np.int64)
    i0, i1 = np.maximum(i0, 0), np.minimum(i1, nx - 1)
    j0, j1 = np.maximum(j0, 0), np.minimum(j1, ny - 1)
    ancho, alto = i1 - i0 + 1, j1 - j0 + 1
    e0, e1 = b - a, c - a
    den = e0[:, 0] * e1[:, 1] - e1[:, 0] * e0[:, 1]
    util = np.nonzero((ancho > 0) & (alto > 0) & (np.abs(den) > 1e-18))[0]
    if not len(util):
        return salida
    cuantas = ancho[util] * alto[util]
    tri = np.repeat(util, cuantas)
    local = np.arange(int(cuantas.sum())) - np.repeat(np.cumsum(cuantas) - cuantas, cuantas)
    ci = i0[tri] + local % ancho[tri]
    cj = j0[tri] + local // ancho[tri]
    qx, qy = x0 + ci * dx - a[tri, 0], y0 + cj * dy - a[tri, 1]
    s = (qx * e1[tri, 1] - e1[tri, 0] * qy) / den[tri]
    t = (e0[tri, 0] * qy - qx * e0[tri, 1]) / den[tri]
    dentro = (s >= -1e-9) & (t >= -1e-9) & (s + t <= 1.0 + 1e-9)
    z = a[tri, 2] + s * e0[tri, 2] + t * e1[tri, 2]
    np.maximum.at(salida, (cj * nx + ci)[dentro], z[dentro])
    return salida


def dientes_delante(P, T_cab, dientes, T_dientes, q):
    """Máscara de los puntos ``q`` (x, y; o una rejilla, ``z_rejilla``) donde lo primero que se ve de frente es un
    diente (triángulos ``T_dientes`` de ``dientes``) y no la cabeza (triángulos ``T_cab`` de ``P``, también la boca por
    dentro)."""
    z = z_rejilla if isinstance(q, tuple) else z_delante
    zc = z(P, T_cab, q)
    zd = z(dientes, T_dientes, q)
    return np.isfinite(zd) & (zd > zc)


def franjas_dientes(P, T_cab, inf, T_inf, D, sup=None, T_sup=None, celdas=120, franja=0.05):
    """Qué se ve de frente de los dientes de abajo (puntos ``inf``, triángulos ``T_inf``), como el revisor visual
    (P02): en una rejilla sobre su caja (``celdas`` a lo ancho, celdas cuadradas), dónde lo primero que se ve desde
    delante es un diente de abajo y no la cabeza (``P``, ``T_cab``: también la boca por dentro) ni los de arriba
    (``sup``, ``T_sup``). Devuelve ``{x: (vistos, dientes)}`` por franja de ``franja`` D de X (la X de su centro, en
    D, redondeada a ``franja``; la del centro, siempre 0.0 y no -0.0, que depende del último bit de las posiciones):
    las celdas donde se ve un diente de abajo y las que tienen diente de abajo."""
    inf = np.asarray(inf, dtype=float)
    if not len(inf) or not len(T_inf):
        return {}
    lo, hi = inf.min(0), inf.max(0)
    paso = max((hi[0] - lo[0]) / float(celdas), 1e-12)
    nx = celdas + 1
    ny = int(min(max(math.ceil((hi[1] - lo[1]) / paso), 1), 4 * celdas)) + 1
    rejilla = (float(lo[0]), float(lo[0] + (nx - 1) * paso), nx, float(lo[1]), float(lo[1] + (ny - 1) * paso), ny)
    zi = z_rejilla(inf, T_inf, rejilla)
    delante = z_rejilla(P, T_cab, rejilla)
    if sup is not None and T_sup is not None and len(T_sup):
        delante = np.maximum(delante, z_rejilla(np.asarray(sup, dtype=float), T_sup, rejilla))
    hay = np.isfinite(zi)
    vistos = hay & (zi > delante)
    x = lo[0] + (np.arange(nx * ny) % nx) * paso
    clave = np.round(np.round(x / D / franja) * franja, 2)
    salida = {}
    for k in np.unique(clave[hay]):
        en = clave == k
        salida[float(k) + 0.0] = (int((vistos & en).sum()), int((hay & en).sum()))
    return salida


def resumen_franjas(franjas, centro=0.1, lados=0.25):
    """De ``franjas_dientes``: lo que se ve de los dientes de abajo en el centro (franjas con ``|x| <= centro`` D) y a
    los lados (``centro < |x| <= lados``), en celdas y en proporción a los dientes que hay en ellas, y si quedan
    huecos: el centro tapado (menos de un cuarto de la proporción de los lados) mientras se ven los lados (al menos
    un 5 %): parecen dientes sueltos o colmillos (P02)."""
    vc = dc = vl = dl = 0
    for x, (v, d) in franjas.items():
        if abs(x) <= centro + 1e-9:
            vc, dc = vc + v, dc + d
        elif abs(x) <= lados + 1e-9:
            vl, dl = vl + v, dl + d
    fc = vc / float(dc) if dc else 0.0
    fl = vl / float(dl) if dl else 0.0
    return {"centro_px": vc, "lados_px": vl, "centro_frac": fc, "lados_frac": fl,
            "huecos": bool(fl >= 0.05 and fc < 0.25 * fl)}


def punta_lengua(L, dientes_inf, D):
    """Dónde queda la punta de la lengua (su vértice más adelantado, puntos ``L``) frente a los incisivos de abajo
    (``dientes_inf``), como el revisor visual (P05): ``(delante, encima)`` en D: lo que está por delante de lo más
    adelantado de los incisivos (el percentil 97 de su Z) y por encima de su filo (lo más alto de los vértices de
    delante: Z por encima de su percentil 90). Positivos los dos: la punta pasa por encima del filo."""
    L = np.asarray(L, dtype=float)
    I = np.asarray(dientes_inf, dtype=float)
    punta = L[int(np.argmax(L[:, 2]))]
    zi = float(np.percentile(I[:, 2], 97))
    filo = float(I[I[:, 2] >= np.percentile(I[:, 2], 90), 1].max())
    return (float(punta[2]) - zi) / D, (float(punta[1]) - filo) / D


# --- accesorios -------------------------------------------------------------------------------------------

def punto_mas_cercano(p, a, b, c):
    """El punto del triángulo (``a``, ``b``, ``c``) más cercano a ``p``, para N puntos y N triángulos a la vez (N×3;
    Ericson, «Real-Time Collision Detection», 5.1.5)."""
    p, a, b, c = (np.asarray(x, dtype=float) for x in (p, a, b, c))

    def punto(x, y):
        return (x * y).sum(1)

    def div(x, y):
        return x / np.where(np.abs(y) > 1e-300, y, 1.0)

    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = punto(ab, ap), punto(ac, ap)
    bp = p - b
    d3, d4 = punto(ab, bp), punto(ac, bp)
    cp = p - c
    d5, d6 = punto(ab, cp), punto(ac, cp)
    va = d3 * d6 - d5 * d4
    vb = d5 * d2 - d1 * d6
    vc = d1 * d4 - d3 * d2
    total = va + vb + vc
    v, w = div(vb, total), div(vc, total)
    q = a + ab * v[:, None] + ac * w[:, None]                     # dentro del triángulo
    zona = (va <= 0) & (d4 - d3 >= 0) & (d5 - d6 >= 0)            # arista bc
    t = div(d4 - d3, (d4 - d3) + (d5 - d6))
    q[zona] = (b + (c - b) * t[:, None])[zona]
    zona = (vb <= 0) & (d2 >= 0) & (d6 <= 0)                      # arista ac
    t = div(d2, d2 - d6)
    q[zona] = (a + ac * t[:, None])[zona]
    zona = (d6 >= 0) & (d5 <= d6)                                 # vértice c
    q[zona] = c[zona]
    zona = (vc <= 0) & (d1 >= 0) & (d3 <= 0)                      # arista ab
    t = div(d1, d1 - d3)
    q[zona] = (a + ab * t[:, None])[zona]
    zona = (d3 >= 0) & (d4 <= d3)                                 # vértice b
    q[zona] = b[zona]
    zona = (d1 <= 0) & (d2 <= 0)                                  # vértice a
    q[zona] = a[zona]
    return q


def triangulos_cercanos(puntos, P, T, k=32, bloque=256):
    """Los ``k`` triángulos (``T`` de ``P``) con el centro más cerca de cada punto: matriz puntos × k de índices de
    ``T`` (menos si no hay tantos)."""
    puntos = np.asarray(puntos, dtype=float)
    centros = P[T].mean(1)
    k = min(k, len(T))
    salida = np.zeros((len(puntos), k), dtype=np.int64)
    for i in range(0, len(puntos), bloque):
        d2 = ((puntos[i:i + bloque, None, :] - centros[None, :, :]) ** 2).sum(-1)
        salida[i:i + bloque] = np.argpartition(d2, k - 1, axis=1)[:, :k] if k < len(T) else np.argsort(d2, axis=1)
    return salida


def anclas_piel(puntos, P, T, cercanos):
    """El punto de la piel más cercano a cada punto (``puntos[i]``), buscando en sus triángulos ``cercanos[i]``
    (``triangulos_cercanos``) de ``T`` (puntos ``P``): ``(triangulo, baricentricas, distancia con signo)``, con
    ``triangulo`` la fila de ``T`` y ``baricentricas`` (N×3) el punto dentro de él (sirven para llevar ese mismo punto
    de la piel a otra pose: ``punto_anclado``). La distancia es positiva por fuera, hacia donde mira la normal del
    triángulo."""
    puntos = np.asarray(puntos, dtype=float)
    n, k = cercanos.shape
    if not n or not k:
        return np.zeros(n, dtype=np.int64), np.zeros((n, 3)), np.zeros(n)
    tri = T[cercanos.reshape(-1)]
    a, b, c = P[tri[:, 0]], P[tri[:, 1]], P[tri[:, 2]]
    pp = np.repeat(puntos, k, axis=0)
    q = punto_mas_cercano(pp, a, b, c)
    d = np.linalg.norm(pp - q, axis=1).reshape(n, k)
    mejor = d.argmin(1)
    fila = np.arange(n) * k + mejor
    a, b, c, q = a[fila], b[fila], c[fila], q[fila]
    normal = np.cross(b - a, c - a)
    signo = np.where(((puntos - q) * normal).sum(1) < 0.0, -1.0, 1.0)
    v0, v1, v2 = b - a, c - a, q - a
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
    den = d00 * d11 - d01 * d01
    bien = np.abs(den) > 1e-300
    den = np.where(bien, den, 1.0)
    bv = np.where(bien, (d11 * d20 - d01 * d21) / den, 1.0 / 3.0)
    bw = np.where(bien, (d00 * d21 - d01 * d20) / den, 1.0 / 3.0)
    bar = np.stack([1.0 - bv - bw, bv, bw], axis=1)
    return cercanos[np.arange(n), mejor], bar, signo * d[np.arange(n), mejor]


def punto_anclado(P, T, triangulo, baricentricas):
    """Los puntos de la piel (``T`` de ``P``) que dicen ``triangulo`` y ``baricentricas`` (``anclas_piel``)."""
    tri = T[np.asarray(triangulo, dtype=np.int64)]
    return (P[tri] * np.asarray(baricentricas, dtype=float)[:, :, None]).sum(1)


def relativa_ancla(puntos, P, T, triangulo, baricentricas):
    """Dónde está cada punto respecto a su ancla en la piel (``punto_anclado``: el punto de la piel que en reposo era
    el más cercano, llevado con la piel), en los ejes de su triángulo (``(a lo largo de su primera arista, a lo ancho,
    por su normal)``): N×3. Si el punto va con la piel (gira, se mueve y se estira con ella), no cambia de reposo a la
    pose; si la piel resbala por debajo, se separa o se mete, sí. La tercera es la distancia con signo (por fuera,
    hacia donde mira la normal)."""
    puntos = np.asarray(puntos, dtype=float)
    tri = T[np.asarray(triangulo, dtype=np.int64)]
    a, b, c = P[tri[:, 0]], P[tri[:, 1]], P[tri[:, 2]]
    q = punto_anclado(P, T, triangulo, baricentricas)
    e1, normal = b - a, np.cross(b - a, c - a)
    l1, ln = np.linalg.norm(e1, axis=1), np.linalg.norm(normal, axis=1)
    bien = (l1 > 1e-300) & (ln > 1e-300)
    e1 = np.where(bien[:, None], e1 / np.where(bien, l1, 1.0)[:, None], np.array([1.0, 0.0, 0.0]))
    n = np.where(bien[:, None], normal / np.where(bien, ln, 1.0)[:, None], np.array([0.0, 0.0, 1.0]))
    e2 = np.cross(n, e1)
    r = puntos - q
    return np.stack([(r * e1).sum(1), (r * e2).sum(1), (r * n).sum(1)], axis=1)


def distancia_piel(puntos, P, T, cercanos):
    """Distancia con signo de cada punto (``puntos[i]``) a la piel (triángulos ``T`` de los puntos ``P``), buscando en
    sus triángulos ``cercanos[i]`` (``triangulos_cercanos`` en reposo; la piel y el accesorio se mueven juntos, así que
    siguen siendo los suyos). Positiva por fuera, hacia donde mira la normal del triángulo más cercano."""
    return anclas_piel(puntos, P, T, cercanos)[2]


def muestras_accesorio(A, P, en_piel, D, raices=300, resto=200, bloque=512):
    """Los vértices de un accesorio (puntos ``A``) que se miden en cada pose: los ``raices`` más cerca de la piel (los
    vértices ``en_piel`` de ``P``; las raíces del pelo o de las pestañas) y ``resto`` repartidos entre los demás (las
    puntas). Si son pocos, todos."""
    A = np.asarray(A, dtype=float)
    if len(A) <= raices + resto:
        return np.arange(len(A), dtype=np.int64)
    paso = max(len(A) // 6000, 1)
    mirar = np.arange(0, len(A), paso)
    piel = P[np.asarray(en_piel, dtype=bool)]
    caja = ((piel >= A.min(0) - 0.3 * D) & (piel <= A.max(0) + 0.3 * D)).all(1)
    piel = piel[caja] if caja.any() else piel
    cerca = np.empty(len(mirar))
    for i in range(0, len(mirar), bloque):
        q = A[mirar[i:i + bloque]]
        cerca[i:i + bloque] = np.sqrt(((q[:, None, :] - piel[None, :, :]) ** 2).sum(-1).min(1))
    orden = mirar[np.argsort(cerca, kind="stable")]
    elegidos = orden[:raices]
    demas = np.setdiff1d(np.arange(len(A)), elegidos)
    if len(demas):
        elegidos = np.concatenate([elegidos, demas[np.linspace(0, len(demas) - 1, min(resto, len(demas))).astype(
            np.int64)]])
    return np.unique(elegidos)


# --- pesos (sin Maya) ------------------------------------------------------------------------------

def gradientes_pesos(W, R, aristas, D):
    """Salto de cada influencia en cada arista dividido por su largo, en 1/D: matriz aristas × influencias."""
    l0 = largos(R, aristas)
    return np.abs(W[aristas[:, 0]] - W[aristas[:, 1]]) / np.maximum(l0, 1e-12)[:, None] * D


def islas_pesos(W, topo, alto=0.5, bajo=0.1):
    """Vértices aislados de cada influencia: con más de ``alto`` y todos sus vecinos por debajo de ``bajo``, o con
    menos de ``bajo`` y todos sus vecinos por encima de ``alto``. Matriz booleana vértices × influencias."""
    n = topo.n
    con = topo.grado > 0
    i, j = topo.dir_i, topo.dir_j
    vmax = np.full((n, W.shape[1]), -np.inf)
    vmin = np.full((n, W.shape[1]), np.inf)
    np.maximum.at(vmax, i, W[j])
    np.minimum.at(vmin, i, W[j])
    salida = ((W > alto) & (vmax < bajo)) | ((W < bajo) & (vmin > alto))
    salida[~con] = False
    return salida


# --- regiones (sin Maya) ---------------------------------------------------------------------------

def componentes(n, aristas, quitar=None):
    """Etiqueta de la pieza conexa de cada vértice por las ``aristas`` (sin pasar por los vértices ``quitar``)."""
    padre = list(range(n))
    quitar = quitar.tolist() if quitar is not None else [False] * n

    def raiz(a):
        while padre[a] != a:
            padre[a] = padre[padre[a]]
            a = padre[a]
        return a

    for a, b in aristas.tolist():
        if quitar[a] or quitar[b]:
            continue
        ra, rb = raiz(a), raiz(b)
        if ra != rb:
            padre[ra] = rb
    return np.array([raiz(a) for a in range(n)], dtype=np.int64)


def interior_de(topo, barrera, inicio):
    """Vértices de la piel a los que desde ``inicio`` (un vértice de fuera, como lo más alto de la cabeza) solo se
    llega cruzando la ``barrera`` (los bordes de los labios y de los párpados): la boca y las cuencas por dentro,
    si el modelo las tiene (las que añade FaceRig ya no son piel). Nada si la barrera no cierra o si saldría más de
    la mitad de la piel (entonces la barrera no es lo que parece)."""
    dentro = np.zeros(topo.n, dtype=bool)
    barrera = np.asarray(sorted(set(int(v) for v in barrera)), dtype=np.int64)
    if not len(barrera) or not topo.en_piel[inicio]:
        return dentro
    en_barrera = np.zeros(topo.n, dtype=bool)
    en_barrera[barrera] = True
    con = componentes(topo.n, topo.aristas)
    sin = componentes(topo.n, topo.aristas, en_barrera)
    pieza = topo.en_piel & (con == con[inicio])
    dentro = pieza & ~en_barrera & (sin != sin[inicio])
    if dentro.sum() > 0.5 * pieza.sum():
        dentro[:] = False
    return dentro


def distancias_piel(n, aristas, largo, fuentes, limite=np.inf):
    """Distancia por las aristas desde el vértice más cercano de ``fuentes`` (Dijkstra), hasta ``limite``."""
    d = np.full(n, np.inf)
    orden = np.argsort(np.concatenate([aristas[:, 0], aristas[:, 1]]), kind="stable")
    destino = np.concatenate([aristas[:, 1], aristas[:, 0]])[orden]
    peso = np.concatenate([largo, largo])[orden]
    inicio = np.searchsorted(np.concatenate([aristas[:, 0], aristas[:, 1]])[orden], np.arange(n + 1))
    cola = []
    for s in set(int(f) for f in fuentes):
        d[s] = 0.0
        cola.append((0.0, s))
    heapq.heapify(cola)
    destino, peso, inicio = destino.tolist(), peso.tolist(), inicio.tolist()
    dl = d.tolist()
    while cola:
        dv, v = heapq.heappop(cola)
        if dv > dl[v]:
            continue
        for k in range(inicio[v], inicio[v + 1]):
            w = destino[k]
            nd = dv + peso[k]
            if nd < dl[w] and nd <= limite:
                dl[w] = nd
                heapq.heappush(cola, (nd, w))
    return np.array(dl)


def _cercano(P, en_piel, p):
    """Vértice de la piel más cercano a ``p``."""
    d = np.linalg.norm(P - np.asarray(p)[None, :], axis=1)
    d[~en_piel] = np.inf
    return int(np.argmin(d))


def _delante(P, en_piel, x, y, radio):
    """Vértice de la piel más adelantado (Z mayor) cerca de (x, y) — lo que se ve de frente ahí —, o el más
    cercano en X, Y si no hay ninguno a menos de ``radio``."""
    dxy = np.hypot(P[:, 0] - x, P[:, 1] - y)
    dxy[~en_piel] = np.inf
    cerca = dxy < radio
    if cerca.any():
        z = np.where(cerca, P[:, 2], -np.inf)
        return int(np.argmax(z))
    return int(np.argmin(dxy))


def _tramo(a, b, n=4):
    return [tuple(a[k] + (b[k] - a[k]) * t / float(n) for k in range(3)) for t in range(n + 1)]


def semillas_regiones(P, en_piel, pos, D, bordes=None, radios_ojo=None):
    """``{región: (vértices semilla, alcance)}`` (ver el principio). ``bordes``: ``{"boca": [vértices del borde
    de los labios], "ojo_L": [...], "ojo_R": [...]}`` si se conocen; ``radios_ojo``: ``{"L": r, "R": r}``."""
    salida = {}
    bordes = bordes or {}
    radios_ojo = radios_ojo or {}
    boca = list(bordes.get("boca") or [])
    if not boca:
        for a in ("R_comisura", "L_comisura"):
            for b in ("C_labio_sup", "C_labio_inf"):
                boca.extend(_cercano(P, en_piel, p) for p in _tramo(pos[a], pos[b]))
    salida["boca"] = (boca, ALCANCE["boca"] * D)
    for lado in ("L", "R"):
        r = radios_ojo.get(lado) or max(abs(pos[lado + "_parpado_sup"][1] - pos[lado + "_ojo"][1]), 0.05 * D)
        ojo = list(bordes.get("ojo_" + lado) or [])
        if not ojo:
            ojo = [_cercano(P, en_piel, pos[lado + "_parpado_sup"]), _cercano(P, en_piel, pos[lado + "_parpado_inf"])]
        salida["ojo_" + lado] = (ojo, max(ALCANCE["ojo"] * r, 0.08 * D))
        ceja = []
        for a, b in (("ceja_int", "ceja_med"), ("ceja_med", "ceja_ext")):
            ceja.extend(_cercano(P, en_piel, p) for p in _tramo(pos[lado + "_" + a], pos[lado + "_" + b], 2))
        salida["ceja_" + lado] = (ceja, ALCANCE["ceja"] * D)
        salida["mejilla_" + lado] = ([_cercano(P, en_piel, pos[lado + "_mejilla"])], ALCANCE["mejilla"] * D)
    y_puente = (pos["L_ojo"][1] + pos["C_nariz"][1]) / 2.0
    nariz = [_cercano(P, en_piel, pos["C_nariz"]), _cercano(P, en_piel, pos["L_aleta"]),
             _cercano(P, en_piel, pos["R_aleta"]), _delante(P, en_piel, 0.0, y_puente, 0.08 * D)]
    salida["nariz"] = (nariz, ALCANCE["nariz"] * D)
    menton = pos["C_menton"]
    salida["menton_cuello"] = ([_cercano(P, en_piel, menton), _delante(P, en_piel, 0.0, menton[1] - 0.4 * D, 0.08 * D)],
                               ALCANCE["menton_cuello"] * D)
    ceja = pos["L_ceja_med"]
    frente = [_delante(P, en_piel, 0.0, ceja[1] + 0.5 * D, 0.1 * D),
              _delante(P, en_piel, ceja[0], ceja[1] + 0.45 * D, 0.1 * D),
              _delante(P, en_piel, -ceja[0], ceja[1] + 0.45 * D, 0.1 * D)]
    salida["frente"] = (frente, ALCANCE["frente"] * D)
    return salida


def regiones(P, topo, pos, D, bordes=None, radios_ojo=None, dentro=None):
    """Región de cada vértice (índice en ``REGIONES``): la de distancia por la piel más pequeña en proporción a su
    alcance, o «resto» si no llega a ninguna; «interior» para ``dentro`` (``interior_de``). ``P``: puntos en
    reposo."""
    largo = largos(P, topo.aristas)
    semillas = semillas_regiones(P, topo.en_piel, pos, D, bordes, radios_ojo)
    mejor = np.full(topo.n, np.inf)
    salida = np.full(topo.n, RESTO, dtype=np.int64)
    for k, nombre in enumerate(REGIONES):
        if nombre not in semillas:
            continue
        fuentes, alcance = semillas[nombre]
        d = distancias_piel(topo.n, topo.aristas, largo, fuentes, limite=alcance) / alcance
        gana = d < np.minimum(mejor, 1.0)
        salida[gana] = k
        mejor = np.minimum(mejor, d)
    if dentro is not None:
        salida[np.asarray(dentro, dtype=bool)] = INTERIOR
    salida[~topo.en_piel] = RESTO
    return salida


# --- una pose ----------------------------------------------------------------------------------------

def _r(v, n=4):
    """Número redondeado a ``n`` cifras significativas (para el JSON)."""
    if v is None:
        return None
    v = float(v)
    if not math.isfinite(v):
        return None
    if v == 0.0:
        return 0.0
    return round(v, max(n - 1 - int(math.floor(math.log10(abs(v)))), 0))


def _pos(p):
    return [round(float(c), 4) for c in p]


class Escena(object):
    """Lo que se mide de una cabeza, sin Maya: topología, reposo, regiones, D y lo que hace falta para las
    penetraciones. Se rellena desde Maya (``leer_escena``) o a mano en las pruebas."""

    def __init__(self, caras, piel, R, D, region_v=None):
        self.topo = Topologia(caras, piel, len(R))
        self.R = np.asarray(R, dtype=float)
        self.D = float(D)
        if region_v is not None:
            self.topo.poner_regiones(region_v)
        self.N0 = normales_caras(self.R, self.topo)
        self.A0 = areas_caras(self.N0)
        self.Av0 = areas_vertices(self.A0, self.topo)
        self.ref = largo_medio(self.R, self.topo)
        self.prep_picos = preparar_picos(self.R, self.topo, self.ref)
        self.ojos = {}           # lado -> {"candidatos", "T", "radio", "hondura_reposo", "frac_reposo"}
        self.dientes = None      # {"candidatos", "T", "hondura_reposo"}
        self.labios = None       # (sup, inf, cruce en reposo)
        self.parpados = {}       # lado -> {"borde", "n_arriba", "base_reposo"} (necesita el ojo en ``ojos``)
        self.bordes_parpado = {}  # lado -> de dónde sale el borde de sus párpados (``bordes_parpados``)
        self.rendija = None      # {"sup", "inf", "d0", "tramo", "x"} y, con dientes, la rejilla de frente
        self.accesorios = []     # [{"nombre", "muestras", "cercanos", "ancla", "bar", "s0", "cerca", "raiz", ...}]
        self.T_piel = None       # triángulos de la piel (para los accesorios)
        self.accesorios_medidos = True  # False: el FaceRig de la escena no une accesorios (no se miden)
        # versión 4
        self.cierre = {}         # lado -> {"rejilla", "arriba", "abajo", "esquinas", "pliegue", "angulo_reposo"}
        self.T_cab = None        # triángulos de todas las caras de la cabeza (de frente: lo que tapa el ojo, los dientes)
        self.franjas = None      # {"inf": (desde, hasta), "T_inf", "sup": (desde, hasta) | None, "T_sup"}
        self._mascaras()

    def poner_regiones(self, region_v):
        self.topo.poner_regiones(region_v)
        self._mascaras()

    def _mascaras(self):
        """Lo que cuenta en las medidas principales y en la nota: todo menos el interior de la boca y de las cuencas
        (que va aparte, en su región); ``cara``: además sin «resto» (el área de referencia de la nota)."""
        topo = self.topo
        self.cuenta_v = topo.en_piel & (topo.region_v != INTERIOR)
        self.cuenta_c = topo.region_c != INTERIOR
        a, b = topo.aristas[:, 0], topo.aristas[:, 1]
        self.cuenta_e = (topo.region_v[a] != INTERIOR) & (topo.region_v[b] != INTERIOR)
        self.cara = (topo.region_c != RESTO) & self.cuenta_c

    def frente_a(self, R):
        """La misma escena medida desde otro reposo ``R`` (para comparar el reposo del rig con el modelo): sin
        ojos, dientes ni labios."""
        otra = Escena.__new__(Escena)
        otra.__dict__.update(self.__dict__)
        otra.R = np.asarray(R, dtype=float)
        otra.N0 = normales_caras(otra.R, self.topo)
        otra.A0 = areas_caras(otra.N0)
        otra.Av0 = areas_vertices(otra.A0, self.topo)
        otra.ref = largo_medio(otra.R, self.topo)
        otra.prep_picos = preparar_picos(otra.R, self.topo, otra.ref)
        otra.ojos, otra.dientes, otra.labios = {}, None, None
        otra.parpados, otra.rendija, otra.accesorios = {}, None, []
        otra.cierre, otra.franjas = {}, None
        return otra

    def area_cara(self):
        caras = self.topo.indices[self.cara[self.topo.indices]]
        return max(float(self.A0[caras].sum()), 1e-12)


def medir_pose(esc, P, ojos=None, dientes=None, n_peores=N_PEORES, cerrada=None, accesorios=None, cierran=None,
               lengua=None):
    """Todas las medidas de una pose (``P``: puntos de la cabeza en el mundo, en el orden de la malla).

    ``ojos``: ``{lado: (centro, puntos del ojo[, M])}`` en la pose (el centro del ojo deformado y la parte lineal de
    su deformación: ``deformacion_ojo``; sin ``M``, se calcula con el ojo de reposo si se tiene);
    ``dientes``: puntos de los dientes en la pose (o None); ``cerrada``: si la pose deja la boca cerrada
    (``boca_cerrada``; None: no se mide la rendija entre los labios ni, con False, los dientes de abajo);
    ``accesorios``: ``{nombre: puntos}`` en la pose; ``cierran``: los lados cuyo ojo tiene que quedar cerrado
    (``ojos_que_cierran``; None o vacío: no se mide el cierre ni el lagrimal); ``lengua``: los puntos de la lengua (si
    se mide: la boca abierta y la lengua sin mover). Devuelve un diccionario con las medidas (ver el principio), sus
    peores elementos y la nota. Las medidas principales y la nota no cuentan la región «interior» (la boca y las
    cuencas por dentro, si el modelo las tiene), que sale aparte en ``regiones``."""
    topo, R, D = esc.topo, esc.R, esc.D
    P = np.asarray(P, dtype=float)
    reg_v, reg_c = topo.region_v, topo.region_c
    area_cara = esc.area_cara()
    salida = {}

    # estiramiento
    r = estiramiento(R, P, topo.aristas)
    ok = np.isfinite(r)
    lnr = np.abs(np.log(np.where(ok & (r > 0), r, 1.0)))
    largas = ok & (r > LARGA)
    cortas = ok & (r < CORTA)
    ok_c, lnr_c = ok & esc.cuenta_e, np.where(esc.cuenta_e, lnr, 0.0)
    largas_c, cortas_c = largas & esc.cuenta_e, cortas & esc.cuenta_e
    peores = np.argsort(-lnr_c)[:n_peores]
    salida["estiramiento"] = {
        "max": _r(np.max(r[ok_c]) if ok_c.any() else 1.0), "min": _r(np.min(r[ok_c]) if ok_c.any() else 1.0),
        "p99_ln": _r(np.percentile(lnr[ok_c], 99) if ok_c.any() else 0.0), "n_largas": int(largas_c.sum()),
        "n_cortas": int(cortas_c.sum()),
        "peores": [{"arista": [int(a) for a in topo.aristas[e]], "r": _r(r[e]),
                    "region": REGIONES[reg_v[topo.aristas[e, 0]]], "pos": _pos(R[topo.aristas[e]].mean(0))}
                   for e in peores if ok_c[e] and lnr[e] > 1e-6]}
    caras_estiradas = np.unique(topo.caras_arista[np.nonzero(largas_c | cortas_c)[0]].reshape(-1))
    caras_estiradas = caras_estiradas[caras_estiradas >= 0]

    # vueltas y dobleces
    N1 = normales_caras(P, topo)
    giro = giros(esc.N0, N1, topo.indices)
    cuenta = esc.cuenta_c[topo.indices]
    vuelta = giro > GIRO_VUELTA
    caras_vuelta = topo.indices[vuelta]               # todas (para las regiones)
    caras_vuelta_c = topo.indices[vuelta & cuenta]
    giro_c = np.where(cuenta, giro, 0.0)
    orden = np.argsort(-giro_c)[:n_peores]
    salida["vueltas"] = {
        "n": int((vuelta & cuenta).sum()), "n_100": int(((giro > GIRO_PLEGADA) & cuenta).sum()),
        "area_pct": _r(100.0 * esc.A0[caras_vuelta_c].sum() / area_cara),
        "peores": [{"cara": int(topo.indices[k]), "giro": _r(giro[k]), "region": REGIONES[reg_c[topo.indices[k]]],
                    "pos": _pos(_centro_cara(esc, topo.indices[k]))} for k in orden if giro_c[k] > GIRO_VUELTA]}
    malas_d, angulo_d = dobleces(esc.N0, N1, topo)
    malas_d_c = esc.cuenta_e[malas_d]
    caras_doblez = np.unique(topo.caras_arista[malas_d[malas_d_c]].reshape(-1))
    caras_doblez = caras_doblez[caras_doblez >= 0]
    orden = [k for k in np.argsort(-angulo_d) if malas_d_c[k]][:n_peores]
    salida["dobleces"] = {
        "n": int(malas_d_c.sum()), "area_pct": _r(100.0 * esc.A0[caras_doblez].sum() / area_cara),
        "peores": [{"arista": [int(a) for a in topo.aristas[malas_d[k]]], "angulo": _r(angulo_d[k]),
                    "region": REGIONES[reg_v[topo.aristas[malas_d[k], 0]]],
                    "pos": _pos(R[topo.aristas[malas_d[k]]].mean(0))} for k in orden]}

    # picos
    pk = picos(R, P, topo, esc.ref, esc.prep_picos)
    pk_c = np.where(esc.cuenta_v, pk, 0.0)
    con_pico = (pk > PICO) & topo.en_piel
    con_pico_c = con_pico & esc.cuenta_v
    orden = np.argsort(-pk_c)[:n_peores]
    salida["picos"] = {
        "p99": _r(np.percentile(pk[esc.cuenta_v], 99) if esc.cuenta_v.any() else 0.0),
        "max": _r(pk_c.max() if len(pk_c) else 0.0),
        "n": int(con_pico_c.sum()), "area_pct": _r(100.0 * esc.Av0[con_pico_c].sum() / area_cara),
        "peores": [{"v": int(v), "valor": _r(pk[v]), "region": REGIONES[reg_v[v]], "pos": _pos(R[v])}
                   for v in orden if pk_c[v] > 1e-6]}

    # penetraciones
    pen = {}
    hondo = {}
    for lado, datos in sorted(esc.ojos.items()):
        if not ojos or lado not in ojos:
            continue
        centro, V = ojos[lado][:2]
        cand = datos["candidatos"]
        radio_max = float(np.linalg.norm(V - np.asarray(centro)[None, :], axis=1).max()) * 1.001
        if datos.get("frac_reposo") is None:  # lo de reposo solo en largo (escenas de antes, a mano)
            nueva = hondura_ojo(P, cand, centro, V, datos["T"], radio_max) - np.maximum(datos["hondura_reposo"], 0.0)
        else:
            nueva = hondura_ojo_nueva(P, cand, centro, V, datos["T"], radio_max, datos["frac_reposo"])
        malas = nueva > TOL_OJO * datos["radio"]
        pen["ojo_" + lado] = _penetracion(esc, cand, nueva, malas, n_peores, radio=datos["radio"])
    if pen:
        hondo["ojo"] = max(p["max_D"] for p in pen.values())
    if esc.dientes is not None and dientes is not None:
        cand = esc.dientes["candidatos"]
        h = hondura_dientes(P, cand, dientes, esc.dientes["T"])
        nueva = h - np.maximum(esc.dientes["hondura_reposo"], 0.0)
        malas = nueva > TOL_DIENTES * D
        pen["dientes"] = _penetracion(esc, cand, nueva, malas, n_peores)
        hondo["dientes"] = pen["dientes"]["max_D"]
    if esc.labios is not None:
        sup, inf, antes = esc.labios
        c = cruce_labios(P, sup, inf)
        nueva = c - np.maximum(antes, 0.0)
        malas = nueva > TOL_LABIOS * D
        pen["labios"] = _penetracion(esc, sup, nueva, malas, n_peores)
        hondo["labios"] = pen["labios"]["max_D"]
    salida["penetracion"] = pen

    # párpados despegados del ojo (versión 4: lo menos despegado de lo de la versión 3, en el espacio del ojo en
    # reposo, y lo medido contra la malla del ojo deformado; solo donde los filos de los párpados se separan; lo de la
    # versión 3, para nota_v3), el ojo que tiene que cerrar y el lagrimal, rendija entre los labios con la boca
    # cerrada, dientes de abajo y lengua con la boca abierta, y accesorios
    despegado = {}
    for lado, datos in sorted(esc.parpados.items()):
        if not ojos or lado not in ojos or lado not in esc.ojos:
            continue
        centro, V = ojos[lado][:2]
        o = esc.ojos[lado]
        if len(ojos[lado]) > 2:
            M = ojos[lado][2]
        elif "V0" in o:
            M = deformacion_ojo(o["V0"], V, o["c0"])[1]
        else:
            M = np.eye(3)
        d3 = despegado_parpado(P, datos["borde"], centro, M, datos["base_reposo"])
        abierto3 = ojo_abierto(P, datos["borde"], datos["n_arriba"], centro, OJO_ABIERTO)
        d = d3
        if "V0" in o and "c0" in o:
            d = np.fmin(d3, despegado_malla(P, datos["borde"], centro, V, o["V0"], o["c0"], o["T"],
                                            datos["base_reposo"]))
        abierto = abierto3
        if datos.get("filo") is not None:
            abierto = ojo_abierto(P, datos["borde"], datos["n_arriba"], centro, OJO_ABIERTO, datos["filo"])
        despegado[lado] = _despegado(esc, datos, np.where(abierto, d, 0.0), n_peores)
        despegado[lado]["cerrado"] = int((~abierto).sum())
        d3 = np.where(abierto3, d3, 0.0)
        d3 = np.where(d3 > 1e-9 * D, d3, 0.0)
        despegado[lado]["max_v3_D"] = _r(float(d3.max()) / D if len(d3) else 0.0)
        despegado[lado]["cerrado_v3"] = int((~abierto3).sum())
    salida["parpado_despegado"] = despegado
    cierre, lagrimal = {}, {}
    for lado in sorted(cierran or []):
        datos = esc.cierre.get(lado)
        if datos is None or not ojos or lado not in ojos or lado not in esc.ojos or esc.T_cab is None:
            continue
        centro, V = ojos[lado][:2]
        o = esc.ojos[lado]
        rej = rejilla_movida(datos["rejilla"], np.asarray(centro, dtype=float) - o["c0"]) if "c0" in o \
            else datos["rejilla"]
        vista = ojo_a_la_vista(P, esc.T_cab, V, o["T"], rej)
        alto, x, columnas = alto_columnas(vista, rej)
        cx, cy = (rej[1] - rej[0]) / max(rej[2] - 1, 1), (rej[4] - rej[3]) / max(rej[5] - 1, 1)
        cierre[lado] = {"px": int(vista.sum()), "area_D2": _r(float(vista.sum()) * cx * cy / (D * D)),
                        "alto_D": _r(alto / D), "ancho_D": _r(columnas * cx / D),
                        "x_D": _r((x - float(centro[0])) / D) if x is not None else None}
        u, h = hueco_frente(P, esc.R, datos["arriba"], datos["abajo"], datos["esquinas"])
        cerca = u < LAGRIMAL_HUECO
        if getattr(esc, "diedros0", None) is None:
            esc.diedros0 = angulos_diedros(esc.N0, topo)
        sube = (angulos_diedros(N1, topo) - esc.diedros0)[datos["pliegue"]]
        lagrimal[lado] = {"angulo": _r(angulo_lagrimal(P, esc.R, datos["arriba"], datos["abajo"], datos["esquinas"],
                                                      LAGRIMAL), 3),
                          "hueco_D": _r(float(h[cerca].max()) / D) if cerca.any() else None,
                          "pliegues": int((sube > PLIEGUE_SUBE).sum()),
                          "pliegue_max": _r(float(sube.max()) if len(sube) else 0.0, 3)}
    if cierre:
        salida["cierre_ojo"] = cierre
        salida["lagrimal"] = lagrimal
    if esc.rendija is not None and cerrada is not None:
        salida["rendija_labios"] = _rendija(esc, P, dientes, cerrada, n_peores)
    f = esc.franjas
    if f is not None and dientes is not None and cerrada is False and esc.T_cab is not None:
        inf = dientes[f["inf"][0]:f["inf"][1]]
        sup = dientes[f["sup"][0]:f["sup"][1]] if f.get("sup") else None
        franjas = franjas_dientes(P, esc.T_cab, inf, f["T_inf"], D, sup, f.get("T_sup"), franja=FRANJA)
        res = resumen_franjas(franjas, FRANJA_CENTRO, FRANJA_LADOS)
        salida["dientes_inf"] = {"centro_px": res["centro_px"], "lados_px": res["lados_px"],
                                 "centro_frac": _r(res["centro_frac"], 3), "lados_frac": _r(res["lados_frac"], 3),
                                 "huecos": res["huecos"],
                                 "franjas": [[x, v, n] for x, (v, n) in sorted(franjas.items())]}
        if lengua is not None and len(lengua) and len(inf):
            delante, encima = punta_lengua(lengua, inf, D)
            salida["lengua"] = {"delante_D": _r(delante), "encima_D": _r(encima),
                                "pasa": bool(delante > TOL_LENGUA and encima > TOL_LENGUA)}
    if esc.accesorios and accesorios is not None:
        salida["accesorios"] = {a["nombre"]: _accesorio(esc, a, P, accesorios[a["nombre"]], n_peores)
                                for a in esc.accesorios if a["nombre"] in accesorios}

    # área y desplazamiento por región (aquí sí, todas las regiones, también el interior)
    A1 = areas_caras(N1)
    caras_cara = topo.indices[esc.cara[topo.indices]]
    salida["area_pct"] = _r(100.0 * (A1[caras_cara].sum() / area_cara - 1.0))
    desp = desplazamiento(R, P)
    por_region = {}
    for k, nombre in enumerate(REGIONES):
        vs = topo.en_piel & (reg_v == k)
        if not vs.any():
            continue
        cs = topo.indices[reg_c[topo.indices] == k]
        a0 = esc.A0[cs].sum()
        ea = np.nonzero(reg_v[topo.aristas[:, 0]] == k)[0]
        por_region[nombre] = {
            "desp_max_D": _r(desp[vs].max() / D), "area_pct": _r(100.0 * (A1[cs].sum() / a0 - 1.0)) if a0 > 0 else 0.0,
            "vueltas": int(np.isin(caras_vuelta, cs).sum()), "picos": int((con_pico & (reg_v == k)).sum()),
            "largas": int(largas[ea].sum()), "cortas": int(cortas[ea].sum()),
            "pico_max": _r(pk[vs].max()), "ln_r_max": _r(lnr[ea].max() if len(ea) else 0.0)}
    salida["regiones"] = por_region

    # nota
    pct_vuelta = 100.0 * esc.A0[caras_vuelta_c].sum() / area_cara
    pct_doblez = 100.0 * esc.A0[caras_doblez].sum() / area_cara
    pct_pico = 100.0 * esc.Av0[con_pico_c].sum() / area_cara
    pct_estirada = 100.0 * esc.A0[caras_estiradas].sum() / area_cara
    nota = 10.0 * pct_vuelta + 5.0 * pct_doblez + 2.0 * pct_pico + 1.0 * pct_estirada
    for valor in hondo.values():
        nota += min(100.0 * (valor or 0.0), 10.0)
    salida["nota_v2"] = _r(nota)
    salida["nota_v3"] = _r(nota + sum(_terminos_v3(salida).values()))
    salida["nota"] = _r(nota + sum(_terminos_nuevos(salida).values()))
    salida["_vectores"] = {"r": np.where(esc.cuenta_e, r, 1.0), "picos": pk_c, "vuelta": caras_vuelta_c,
                           "desp": desp}
    return salida


def _terminos_nuevos(m, version=VERSION):
    """Lo que suman a la nota (sobre ``nota_v2``) el párpado despegado, la rendija entre los labios y (versión 4) el
    ojo que no cierra (ver el principio): ``{"parpado": ..., "rendija": ..., "cierre": ...}``. Con ``version`` 3, lo
    de la versión 3 (``nota_v3``): el párpado despegado de entonces (``max_v3_D``, si está) y sin el cierre."""
    salida = {}
    campo = "max_v3_D" if version == 3 else "max_D"
    desp = [d.get(campo, d.get("max_D")) or 0.0 for d in (m.get("parpado_despegado") or {}).values()]
    if desp:
        salida["parpado"] = min(PESO_DESPEGADO * max(max(desp) - DESPEGADO_INVISIBLE, 0.0), 10.0)
    r = m.get("rendija_labios") or {}
    if r.get("cerrada"):
        salida["rendija"] = min(PESO_RENDIJA * max((r.get("max_D") or 0.0) - RENDIJA_INVISIBLE, 0.0), 10.0) + \
            min(PESO_DIENTES_VISTOS * (r.get("dientes_area_D2") or 0.0), 5.0)
    c = m.get("cierre_ojo") or {}
    if c and version >= 4:
        alto = max(x.get("alto_D") or 0.0 for x in c.values())
        area = sum(x.get("area_D2") or 0.0 for x in c.values())
        salida["cierre"] = min(PESO_CIERRE * max(alto - CIERRE_INVISIBLE, 0.0), 10.0) + \
            min(PESO_OJO_VISTO * area, 5.0)
    return salida


def _terminos_v3(m):
    """Los términos de la nota de la versión 3 (``nota_v3 = nota_v2 + ...``)."""
    return _terminos_nuevos(m, 3)


def _despegado(esc, datos, d, n_peores):
    D = esc.D
    borde = datos["borde"]
    pos = np.where(d > 1e-9 * D, d, 0.0)  # sin el ruido de redondeo
    orden = np.argsort(-d)[:n_peores]
    return {"max_D": _r(float(pos.max()) / D if len(d) else 0.0),
            "media_D": _r(float(pos.mean()) / D if len(d) else 0.0),
            "n": int((d > TOL_DESPEGADO * D).sum()),
            "peores": [{"v": int(borde[k]), "despegado_D": _r(d[k] / D),
                        "parpado": "arriba" if k < datos["n_arriba"] else "abajo", "pos": _pos(esc.R[borde[k]])}
                       for k in orden if d[k] > TOL_DESPEGADO * D]}


def _rendija(esc, P, dientes, cerrada, n_peores):
    if not cerrada:
        return {"cerrada": False}
    r, D = esc.rendija, esc.D
    g = rendija(P, r["sup"], r["inf"], r["abierta_reposo"])
    k = int(np.argmax(g)) if len(g) else 0
    separan = np.linalg.norm(P[r["sup"]] - P[r["inf"]], axis=1) - r["d0"] if len(g) else np.zeros(0)
    salida = {"cerrada": True, "max_D": _r(max(float(g.max()), 0.0) / D if len(g) else 0.0),
              "x_D": _r(r["x"][k] / D) if len(g) else None,
              "largo_D": _r(largo_abierto(g, r["tramo"], TOL_RENDIJA * D) / D),
              "n": int((g > TOL_RENDIJA * D).sum()),
              "aprieta_D": _r(max(float(-g.min()), 0.0) / D if len(g) else 0.0),
              "separacion_max_D": _r(max(float(separan.max()), 0.0) / D if len(g) else 0.0),
              "peores": [{"v": int(r["sup"][j]), "pareja": int(r["inf"][j]), "rendija_D": _r(g[j] / D),
                          "pos": _pos(esc.R[r["sup"][j]])} for j in np.argsort(-g)[:n_peores]
                         if g[j] > TOL_RENDIJA * D]}
    vistos = np.zeros(0, dtype=bool)
    if r.get("T_dientes") is not None and dientes is not None:
        vistos = dientes_delante(P, r["T_cab"], dientes, r["T_dientes"], r["q"]) & ~r["vistos_reposo"]
        columnas = np.unique(np.nonzero(vistos)[0] % r["nx"])
        salida["dientes_area_D2"] = _r(float(vistos.sum()) * r["area_celda"])
        salida["dientes_ancho_D"] = _r(len(columnas) * r["ancho_celda"])
    salida["dientes_px"] = int(vistos.sum())
    salida["dientes_visibles"] = bool(vistos.any())
    return salida


def _accesorio(esc, a, P, A, n_peores):
    D = esc.D
    A = np.asarray(A, dtype=float)
    m = a["muestras"]
    cerca, raiz = a["cerca"], a["raiz"]
    deriva = np.zeros(len(m))  # lo que se mueve respecto a su ancla, en los ejes de su triángulo
    ds = np.zeros(len(m))      # lo que se separa (+) o se acerca (-) a la piel por la normal
    s1 = np.zeros(len(m))
    if raiz.any():
        r1 = relativa_ancla(A[m[raiz]], P, esc.T_piel, a["ancla"][raiz], a["bar"][raiz])
        deriva[raiz] = np.linalg.norm(r1 - a["r0"][raiz], axis=1)
        ds[raiz] = r1[:, 2] - a["r0"][raiz][:, 2]
    if cerca.any():
        s1[cerca] = distancia_piel(A[m[cerca]], P, esc.T_piel, a["cercanos"][cerca])
    cruzan = cerca & (a["s0"] >= 0.0) & (s1 < -TOL_ACCESORIO * D)
    vuelta = giros(a["N0"], normales_caras(A, a["malla"]), a["indices"]) > GIRO_VUELTA
    orden = np.argsort(-deriva)[:n_peores]
    return {"deriva_D": _r(float(deriva.max()) / D if len(deriva) else 0.0),
            "separa_D": _r(max(float(ds.max()), 0.0) / D if len(ds) else 0.0),
            "acerca_D": _r(max(float(-ds.min()), 0.0) / D if len(ds) else 0.0),
            "n": int((deriva > TOL_ACCESORIO * D).sum()), "cruzan": int(cruzan.sum()),
            "vueltas": int(vuelta.sum()),
            "peores": [{"v": int(m[k]), "deriva_D": _r(deriva[k] / D), "normal_D": _r(ds[k] / D),
                        "distancia_reposo_D": _r(a["s0"][k] / D), "pos": _pos(a["A0"][m[k]])}
                       for k in orden if deriva[k] > TOL_ACCESORIO * D]}


def _centro_cara(esc, f):
    for ids, V in esc.topo.grupos:
        k = np.nonzero(ids == f)[0]
        if len(k):
            return esc.R[V[k[0]]].mean(0)
    return np.zeros(3)


def _penetracion(esc, candidatos, hondura, malas, n_peores, radio=None):
    D = esc.D
    orden = np.argsort(-hondura)[:n_peores]
    salida = {"n": int(malas.sum()), "max_D": _r(max(float(hondura.max()), 0.0) / D if len(hondura) else 0.0),
              "peores": [{"v": int(candidatos[k]), "hondo_D": _r(hondura[k] / D),
                          "region": REGIONES[esc.topo.region_v[candidatos[k]]], "pos": _pos(esc.R[candidatos[k]])}
                         for k in orden if malas[k]]}
    if radio:
        salida["max_pct_radio"] = _r(100.0 * max(float(hondura.max()), 0.0) / radio if len(hondura) else 0.0)
    return salida


# --- pesos de la escena ----------------------------------------------------------------------------

def medir_pesos(esc, nombres_inf, W, n_peores=5):
    """Calidad de los pesos del skin de la cabeza (ver el principio). ``W``: vértices × influencias."""
    topo, R, D = esc.topo, esc.R, esc.D
    W = np.asarray(W, dtype=float)
    piel = topo.en_piel
    suma = W.sum(1)
    mal_suma = piel & (np.abs(suma - 1.0) > 1e-3)
    n_inf = (W > 1e-4).sum(1)
    muchas = piel & (n_inf > 4)
    G = gradientes_pesos(W, R, topo.aristas, D)
    islas = islas_pesos(W, topo)
    por_inf = {}
    for k, nombre in enumerate(nombres_inf):
        if W[:, k].max() <= 1e-6:
            por_inf[nombre] = {"vacia": True}
            continue
        g = G[:, k]
        orden = np.argsort(-g)[:n_peores]
        vs_isla = np.nonzero(islas[:, k] & piel)[0]
        por_inf[nombre] = {
            "gradiente_max": _r(g.max()), "n_calientes": int((g > GRADIENTE).sum()),
            "calientes": [{"arista": [int(a) for a in topo.aristas[e]], "gradiente": _r(g[e]),
                           "pesos": [_r(W[topo.aristas[e, 0], k], 3), _r(W[topo.aristas[e, 1], k], 3)],
                           "region": REGIONES[topo.region_v[topo.aristas[e, 0]]],
                           "pos": _pos(R[topo.aristas[e]].mean(0))} for e in orden if g[e] > 0],
            "islas": int(len(vs_isla)),
            "ejemplos_islas": [{"v": int(v), "peso": _r(W[v, k], 3), "region": REGIONES[topo.region_v[v]],
                                "pos": _pos(R[v])} for v in vs_isla[:n_peores]]}
    return {"influencias": list(nombres_inf), "vertices_mas_de_4": int(muchas.sum()),
            "max_influencias": int(n_inf[piel].max()) if piel.any() else 0,
            "suma_distinta_de_1": int(mal_suma.sum()),
            "max_error_suma": _r(np.abs(suma[piel] - 1.0).max() if piel.any() else 0.0),
            "islas": int((islas & piel[:, None]).sum()),
            "calientes": int((G > GRADIENTE).sum()), "por_influencia": por_inf}


# --- resumen ----------------------------------------------------------------------------------------

CLAVES_RESUMEN = (
    ("nota", lambda m: m["nota"]),
    ("vueltas", lambda m: m["vueltas"]["n"]),
    ("dobleces", lambda m: m["dobleces"]["n"]),
    ("picos", lambda m: m["picos"]["n"]),
    ("pico_max", lambda m: m["picos"]["max"]),
    ("aristas_largas", lambda m: m["estiramiento"]["n_largas"]),
    ("aristas_cortas", lambda m: m["estiramiento"]["n_cortas"]),
    ("estiramiento_max", lambda m: m["estiramiento"]["max"]),
    ("pen_ojo_D", lambda m: max([v["max_D"] for k, v in m["penetracion"].items() if k.startswith("ojo")] or [0.0])),
    ("pen_dientes_D", lambda m: m["penetracion"].get("dientes", {}).get("max_D", 0.0)),
    ("cruce_labios_D", lambda m: m["penetracion"].get("labios", {}).get("max_D", 0.0)),
    ("area_pct_abs", lambda m: abs(m["area_pct"] or 0.0)),
    ("nota_v2", lambda m: m.get("nota_v2", m["nota"])),
    ("parpado_despegado_D", lambda m: max([d.get("max_D") or 0.0 for d in m.get("parpado_despegado", {}).values()]
                                          or [0.0])),
    ("rendija_labios_D", lambda m: (m.get("rendija_labios") or {}).get("max_D") or 0.0),
    ("dientes_vistos_D2", lambda m: (m.get("rendija_labios") or {}).get("dientes_area_D2") or 0.0),
    ("acc_deriva_D", lambda m: max([a.get("deriva_D") or 0.0 for a in m.get("accesorios", {}).values()] or [0.0])),
    ("acc_vueltas", lambda m: sum(a.get("vueltas") or 0 for a in m.get("accesorios", {}).values())),
    # versión 4
    ("nota_v3", lambda m: m.get("nota_v3", m["nota"])),
    ("ojo_sin_cerrar_D", lambda m: max([c.get("alto_D") or 0.0 for c in (m.get("cierre_ojo") or {}).values()]
                                       or [0.0])),
    ("ojo_visto_D2", lambda m: sum(c.get("area_D2") or 0.0 for c in (m.get("cierre_ojo") or {}).values())),
    ("lagrimal_angulo", lambda m: max([c.get("angulo") or 0.0 for c in (m.get("lagrimal") or {}).values()]
                                      or [0.0])),
    ("lagrimal_hueco_D", lambda m: max([c.get("hueco_D") or 0.0 for c in (m.get("lagrimal") or {}).values()]
                                       or [0.0])),
    ("lagrimal_pliegues", lambda m: sum(c.get("pliegues") or 0 for c in (m.get("lagrimal") or {}).values())),
    ("dientes_inf_huecos", lambda m: (m.get("dientes_inf") or {}).get("lados_frac") or 0.0
     if (m.get("dientes_inf") or {}).get("huecos") else 0.0),
    ("lengua_encima_D", lambda m: (m.get("lengua") or {}).get("encima_D") or 0.0
     if (m.get("lengua") or {}).get("pasa") else 0.0),
)


def resumir(medidas, n=5):
    """Las peores poses por cada medida y la nota de la escena."""
    salida = {"peores": {}}
    for clave, valor in CLAVES_RESUMEN:
        filas = sorted(((valor(m) or 0.0, nombre) for nombre, m in medidas.items()), reverse=True)[:n]
        salida["peores"][clave] = [[nombre, _r(v)] for v, nombre in filas if v > 0]
    notas = sorted((m["nota"] or 0.0 for m in medidas.values()), reverse=True)
    salida["nota"] = _r(sum(notas) / max(len(notas), 1))
    salida["nota_max"] = _r(notas[0] if notas else 0.0)
    salida["nota_10_peores"] = _r(sum(notas[:10]) / max(min(len(notas), 10), 1))
    for campo in ("nota_v2", "nota_v3"):
        notas = sorted((m.get(campo, m["nota"]) or 0.0 for m in medidas.values()), reverse=True)
        salida[campo] = _r(sum(notas) / max(len(notas), 1))
        salida[campo + "_max"] = _r(notas[0] if notas else 0.0)
        salida[campo + "_10_peores"] = _r(sum(notas[:10]) / max(min(len(notas), 10), 1))
    salida["poses"] = len(medidas)
    # lo nuevo: cuántas poses lo tienen y lo peor
    cerradas = [m["rendija_labios"] for m in medidas.values() if (m.get("rendija_labios") or {}).get("cerrada")]
    salida["boca_cerrada"] = {"poses": len(cerradas),
                              "con_rendija": sum(1 for r in cerradas if (r.get("max_D") or 0.0) > TOL_RENDIJA),
                              "con_dientes_vistos": sum(1 for r in cerradas if r.get("dientes_visibles"))}
    salida["parpado_despegado"] = {"poses": sum(1 for m in medidas.values() if any(
        (d.get("max_D") or 0.0) > TOL_DESPEGADO for d in m.get("parpado_despegado", {}).values()))}
    # versión 4: los ojos que tienen que cerrar, el lagrimal, los dientes de abajo y la lengua
    cierres = [c for m in medidas.values() for c in (m.get("cierre_ojo") or {}).values()]
    salida["cierre_ojo"] = {"ojos": len(cierres),
                            "sin_cerrar": sum(1 for c in cierres if (c.get("alto_D") or 0.0) > CIERRE_INVISIBLE),
                            "con_ojo_visto": sum(1 for c in cierres if c.get("px"))}
    lagrimales = [c for m in medidas.values() for c in (m.get("lagrimal") or {}).values()]
    salida["lagrimal"] = {"ojos": len(lagrimales),
                          "angulo_max": _r(max([c.get("angulo") or 0.0 for c in lagrimales] or [0.0]), 3),
                          "angulo_medio": _r(float(np.mean([c.get("angulo") or 0.0 for c in lagrimales]))
                                             if lagrimales else 0.0, 3),
                          "con_pliegues": sum(1 for c in lagrimales if c.get("pliegues"))}
    abiertas = [m["dientes_inf"] for m in medidas.values() if m.get("dientes_inf")]
    salida["dientes_inf"] = {"poses": len(abiertas), "con_huecos": sum(1 for d in abiertas if d.get("huecos"))}
    lenguas = [m["lengua"] for m in medidas.values() if m.get("lengua")]
    salida["lengua"] = {"poses": len(lenguas), "pasa": sum(1 for d in lenguas if d.get("pasa")),
                        "encima_max_D": _r(max([d.get("encima_D") or 0.0 for d in lenguas if d.get("pasa")]
                                               or [0.0]))}
    return salida


def calientes(esc, vectores, n=20):
    """Puntos calientes de toda la escena: los vértices con más picos, las aristas más estiradas o encogidas y las
    caras que más veces se dan la vuelta (cada uno con la pose en que fue peor y en cuántas poses pasa el umbral)."""
    topo, R = esc.topo, esc.R
    nombres_p = list(vectores)
    if not nombres_p:
        return {}
    salida = {}
    pk = np.stack([vectores[k]["picos"] for k in nombres_p])
    peor, valor = pk.argmax(0), pk.max(0)
    valor[~topo.en_piel] = 0.0
    salida["picos"] = [{"v": int(v), "valor": _r(valor[v]), "pose": nombres_p[peor[v]],
                        "n_poses": int((pk[:, v] > PICO).sum()), "region": REGIONES[topo.region_v[v]],
                        "pos": _pos(R[v])} for v in np.argsort(-valor)[:n] if valor[v] > PICO]
    r = np.stack([vectores[k]["r"] for k in nombres_p])
    r = np.where(np.isfinite(r) & (r > 0), r, 1.0)
    lnr = np.abs(np.log(r))
    peor, valor = lnr.argmax(0), lnr.max(0)
    malas = (r > LARGA) | (r < CORTA)
    salida["estiramiento"] = [{"arista": [int(a) for a in topo.aristas[e]], "r": _r(r[peor[e], e]),
                               "pose": nombres_p[peor[e]], "n_poses": int(malas[:, e].sum()),
                               "region": REGIONES[topo.region_v[topo.aristas[e, 0]]],
                               "pos": _pos(R[topo.aristas[e]].mean(0))}
                              for e in np.argsort(-valor)[:n] if malas[peor[e], e]]
    cuenta = {}
    for k in nombres_p:
        for f in vectores[k]["vuelta"]:
            cuenta.setdefault(int(f), []).append(k)
    filas = sorted(cuenta.items(), key=lambda kv: -len(kv[1]))[:n]
    salida["vueltas"] = [{"cara": f, "n_poses": len(ps), "poses": ps[:5], "region": REGIONES[topo.region_c[f]],
                          "pos": _pos(_centro_cara(esc, f))} for f, ps in filas]
    return salida


# --- Maya ---------------------------------------------------------------------------------------------

def _puntos(fn, om):
    return np.array(fn.getPoints(om.MSpace.kWorld), dtype=float)[:, :3]


def leer_escena(c, cmds, om):
    """``Escena`` de la escena abierta (con el rig en reposo) y lo que hace falta para leer las poses."""
    from facerig import guias_maya, malla_maya, nombres, plantillas, rig_maya
    datos = c.datos()
    mallas = c.mallas()
    cabeza = mallas["cabeza"]
    c.restablecer()
    fn = om.MFnMesh(malla_maya.dag(malla_maya.forma_de(cabeza)))
    R = _puntos(fn, om)
    m = malla_maya.leer(cabeza, espacio=om.MSpace.kWorld, con_uv=False)
    piel = [m.piel(f) for f in range(len(m.caras))]
    try:
        pos = guias_maya.leer(False)
    except Exception:  # noqa: BLE001 - guías borradas: las guardadas en la escena
        pos = {k: tuple(v) for k, v in datos["guias"].items()}
    med = plantillas.medidas(pos)
    D = med["D"]
    base = np.array(malla_maya.puntos_base(cabeza, om.MSpace.kWorld), dtype=float)
    try:
        mapa = rig_maya.mapa_cabeza(mallas, cabeza)
    except Exception:  # noqa: BLE001 - sin mapa, regiones por las guías y sin cruce de labios
        traceback.print_exc()
        mapa = None
    bordes = {}
    if mapa is not None and mapa.boca:
        arriba, abajo, esquinas = mapa.boca
        bordes["boca"] = list(arriba) + list(abajo) + list(esquinas)
    if mapa is not None:
        for lado, (arriba, abajo, esquinas) in mapa.ojos.items():
            bordes["ojo_" + lado] = list(arriba) + list(abajo) + list(esquinas)
    ojos = {}
    for clave in ("ojo_L", "ojo_R"):
        o = mallas.get(clave)
        if o and malla_maya.es_malla(o):
            centro, radio = malla_maya.centro_y_radio(o)
            ojos["L" if centro[0] >= 0 else "R"] = (o, centro, radio)
    esc = Escena(m.caras, piel, R, D)
    # dientes (sus puntos en reposo y sus triángulos; dónde empieza y acaba cada parte en los puntos juntos)
    esc.fn_dientes = []
    T_dientes, desde = [], 0
    partes_dientes = {}
    for clave in ("dientes_sup", "dientes_inf"):
        d = mallas.get(clave)
        if d and malla_maya.es_malla(d):
            f = om.MFnMesh(malla_maya.dag(malla_maya.forma_de(d)))
            esc.fn_dientes.append(f)
            T_local = triangulos(malla_maya.leer(d, con_uv=False).caras)
            T_dientes.append(T_local + desde)
            partes_dientes[clave] = ((desde, desde + f.numVertices), T_local)
            desde += f.numVertices
    if "dientes_inf" in partes_dientes:
        sup = partes_dientes.get("dientes_sup")
        esc.franjas = {"inf": partes_dientes["dientes_inf"][0], "T_inf": partes_dientes["dientes_inf"][1],
                       "sup": sup[0] if sup else None, "T_sup": sup[1] if sup else None}
    # la lengua (versión 4: la punta frente a los incisivos de abajo)
    esc.fn_lengua = None
    lengua = mallas.get("lengua")
    if lengua and malla_maya.es_malla(lengua):
        esc.fn_lengua = om.MFnMesh(malla_maya.dag(malla_maya.forma_de(lengua)))
    # todas las caras de la cabeza (también las de dentro): lo que tapa el ojo o los dientes de frente
    esc.T_cab = triangulos(m.caras)
    V_dientes = np.concatenate([_puntos(f, om) for f in esc.fn_dientes]) if esc.fn_dientes else np.zeros((0, 3))
    # lo de dentro de la boca y de las cuencas (si el modelo lo tiene): lo que está detrás de los bordes de labios
    # y párpados (por la piel) y lo que está bien detrás de los dientes
    barrera = [v for vs in bordes.values() for v in vs]
    arriba_del_todo = int(np.argmax(np.where(esc.topo.en_piel, base[:, 1], -np.inf)))
    dentro = interior_de(esc.topo, barrera, arriba_del_todo)
    if len(V_dientes):
        cerca = np.nonzero(esc.topo.en_piel & ~dentro)[0]
        dentro[cerca[detras_de_los_dientes(R, cerca, V_dientes, ENVOLVENTE * D, DETRAS * D)]] = True
    esc.poner_regiones(regiones(base, esc.topo, pos, D, bordes, {lado: v[2] for lado, v in ojos.items()}, dentro))
    esc.nombre_cabeza = cabeza
    esc.base = base
    esc.pos = pos
    esc.med = med
    esc.fn = fn
    # ojos: piel cerca de cada ojo, triángulos del ojo y cuánto se mete ya en reposo (en largo y en proporción). El
    # centro en reposo es el joint del ojo; en cada pose, adonde lo lleva la deformación del ojo (``centro_afin``)
    esc.fn_ojos = {}
    for lado, (o, centro, radio) in ojos.items():
        joint = nombres.joint(lado, "ojo")
        fo = om.MFnMesh(malla_maya.dag(malla_maya.forma_de(o)))
        mo = malla_maya.leer(o, con_uv=False)
        T = triangulos(mo.caras)
        c0 = np.array(cmds.xform(joint, q=True, ws=True, t=True)) if cmds.objExists(joint) else np.array(centro)
        v = R - c0[None, :]
        rho = np.linalg.norm(v, axis=1)
        cand = np.nonzero(esc.cuenta_v & (rho < 2.0 * radio) & (v[:, 2] > -0.5 * radio))[0]
        V0 = _puntos(fo, om)
        radio_max = float(np.linalg.norm(V0 - c0[None, :], axis=1).max()) * 1.001
        h0 = hondura_ojo(R, cand, c0, V0, T, radio_max)
        esc.ojos[lado] = {"candidatos": cand, "T": T, "radio": radio, "hondura_reposo": h0,
                          "frac_reposo": fraccion_ojo(R, cand, c0, V0, T, radio_max), "c0": c0, "V0": V0}
        esc.fn_ojos[lado] = (fo, joint if cmds.objExists(joint) else None, c0)
    # el borde de los párpados (sin las esquinas) que en reposo tiene el ojo detrás: el del mapa si pasa por las guías
    # de los párpados; si no, el del otro ojo en espejo (``bordes_parpados``)
    esc.bordes_parpado = {}
    if mapa is not None:
        de_ojos = {lado: b for lado, b in mapa.ojos.items() if lado in esc.ojos}
        radios = {lado: o["radio"] for lado, o in esc.ojos.items()}
        interior = esc.topo.region_v == INTERIOR
        for lado, (arriba, abajo, esquinas, de_donde) in bordes_parpados(base, de_ojos, pos, radios,
                                                                        ESPEJO_PARPADO * D).items():
            esc.bordes_parpado[lado] = de_donde
            o = esc.ojos[lado]
            borde = np.array(list(arriba) + list(abajo), dtype=np.int64)
            rho0, lejos0 = corte_ojo(R, borde, o["c0"], o["V0"], o["T"])
            ok = np.isfinite(lejos0) & (lejos0 > 1e-12) & lejos_de_las_esquinas(base, borde, esquinas, ESQUINA_OJO)
            if ok.any():
                esc.parpados[lado] = {"borde": borde[ok], "n_arriba": int(ok[:len(arriba)].sum()),
                                      "base_reposo": np.maximum(rho0[ok], lejos0[ok]),
                                      "fuera_reposo_D": (rho0[ok] - lejos0[ok]) / esc.D}
            if not len(arriba) or not len(abajo) or len(esquinas) < 2:
                continue
            # versión 4: el filo que se ve de cada párpado (para saber dónde está abierto el ojo), la rejilla de frente
            # sobre el ojo (para el ojo que tiene que cerrar) y las aristas junto al lagrimal
            sup, inf = filo_parpados(esc.topo, R, arriba, abajo, o["radio"], interior, FILO_PARPADO)
            if lado in esc.parpados:
                esc.parpados[lado]["filo"] = {
                    "sup": sup, "inf": inf, "x_sup": R[sup, 0], "x_inf": R[inf, 0], "x_borde": R[borde[ok], 0],
                    "tramo": TRAMO_FILO * abs(R[esquinas[0], 0] - R[esquinas[1], 0]) / 2.0}
            dentro, _ = esquina_dentro(R, esquinas)
            medio = 0.5 * (R[esc.topo.aristas[esc.topo.interiores, 0]] + R[esc.topo.aristas[esc.topo.interiores, 1]])
            esc.cierre[lado] = {
                "rejilla": rejilla_ojo(R, list(arriba) + list(abajo) + list(esquinas[:2]), o["radio"], D, CELDA_OJO,
                                       MARGEN_OJO),
                "arriba": list(arriba), "abajo": list(abajo), "esquinas": list(esquinas[:2]),
                "pliegue": np.linalg.norm(medio - R[dentro][None, :], axis=1) < LAGRIMAL_PLIEGUE * o["radio"],
                "angulo_reposo": angulo_lagrimal(R, R, arriba, abajo, esquinas[:2], LAGRIMAL),
                "filo": (int(len(sup)), int(len(inf)))}
    # dientes: la piel de delante de los dientes en reposo (un rayo hacia +Z no los corta)
    if esc.fn_dientes:
        V0 = V_dientes
        T = np.concatenate(T_dientes)
        x0, y0 = V0[:, 0].min(), V0[:, 1].min()
        x1, y1 = V0[:, 0].max(), V0[:, 1].max()
        zona = (esc.cuenta_v & (R[:, 0] > x0 - 0.4 * D) & (R[:, 0] < x1 + 0.4 * D) & (R[:, 1] > y0 - 0.6 * D)
                & (R[:, 1] < y1 + 0.4 * D) & (R[:, 2] > V0[:, 2].min()))
        cand = np.nonzero(zona)[0]
        cand = cand[orden_espacial(R[cand], 0.05 * D)]
        h0 = hondura_dientes(R, cand, V0, T)
        delante = h0 <= 0.0
        esc.dientes = {"candidatos": cand[delante], "T": T, "hondura_reposo": h0[delante],
                       "detras_en_reposo": int((~delante).sum())}
    # labios: el borde de cada labio (sin las comisuras)
    if mapa is not None and mapa.boca:
        arriba, abajo, _ = mapa.boca
        cx = mapa.media_boca() or 1.0
        sup = np.array([v for v in arriba if abs(base[v][0]) < 0.8 * cx], dtype=np.int64)
        inf = np.array(list(abajo), dtype=np.int64)
        if len(sup) and len(inf) >= 2:
            esc.labios = (sup, inf, cruce_labios(R, sup, inf))
        esc.rendija = preparar_rendija(esc, mapa, R, base, pos, med, m.caras,
                                       (V_dientes, np.concatenate(T_dientes)) if esc.fn_dientes else None)
    esc.mapa = mapa
    # accesorios unidos a la cabeza: sus muestras, sus triángulos de la piel cercanos y su distancia en reposo. Un
    # FaceRig de antes de los accesorios no los une (ni sabe cuáles son): no se miden
    esc.T_piel = triangulos([m.caras[f] for f in esc.topo.indices])
    esc.fn_accesorios = {}
    esc.accesorios_medidos = hasattr(rig_maya, "_accesorios_unidos")
    try:
        unidos = rig_maya._accesorios_unidos(datos) if esc.accesorios_medidos else []
    except Exception:  # noqa: BLE001 - un FaceRig sin accesorios
        unidos = []
    for t in unidos:
        if not malla_maya.es_malla(t):
            continue
        fa = om.MFnMesh(malla_maya.dag(malla_maya.forma_de(t)))
        caras = malla_maya.leer(t, con_uv=False).caras
        a = preparar_accesorio(t.split("|")[-1], _puntos(fa, om), caras, esc)
        if a is not None:
            esc.accesorios.append(a)
            esc.fn_accesorios[a["nombre"]] = fa
    return esc


def preparar_rendija(esc, mapa, R, base, pos, med, caras, dientes=None, celdas=(240, 120)):
    """Lo que hace falta para medir la rendija entre los labios (``esc.rendija``; ver el principio): las parejas (cada
    vértice del borde de arriba, sin las comisuras, con su pareja en el de abajo, ``zonas.Mapa.pareja_labio``, la
    que usa el rig para los labios pegajosos), su distancia y los tramos del borde en reposo y, con ``dientes``
    (``(puntos, triángulos)`` en reposo), la rejilla de frente sobre la boca, los triángulos de la cabeza cerca de la
    boca (también la boca por dentro) y dónde se ven ya los dientes en reposo. None sin parejas."""
    D = esc.D
    arriba, _, _ = mapa.boca
    cx = mapa.media_boca() or 1.0
    pares = []
    for u in arriba:
        if abs(base[u][0]) >= 0.85 * cx:
            continue
        w = mapa.pareja_labio(u)
        if w is not None:
            pares.append((base[u][0], u, w))
    if not pares:
        return None
    pares.sort()
    sup = np.array([p[1] for p in pares], dtype=np.int64)
    inf = np.array([p[2] for p in pares], dtype=np.int64)
    r = {"sup": sup, "inf": inf, "x": R[sup, 0], "d0": np.linalg.norm(R[sup] - R[inf], axis=1),
         "abierta_reposo": apertura_labios(R, sup, inf),
         "tramo": np.linalg.norm(np.diff(R[sup], axis=0), axis=1) if len(sup) > 1 else np.zeros(0),
         "T_dientes": None}
    if dientes is not None and len(dientes[1]):
        V0, T_d = dientes
        xs = [pos[k][0] for k in ("L_comisura", "R_comisura") if k in pos] or [-cx, cx]
        x0, x1 = min(xs) - 0.05 * D, max(xs) + 0.05 * D
        y0, y1 = med["y_boca"] - 0.2 * D, med["y_boca"] + 0.2 * D
        caja = (R[:, 0] > x0 - 0.3 * D) & (R[:, 0] < x1 + 0.3 * D) & (R[:, 1] > y0 - 0.5 * D) & (R[:, 1] < y1 + 0.5 * D)
        r.update({"q": (x0, x1, celdas[0], y0, y1, celdas[1]), "nx": celdas[0],
                  "area_celda": (x1 - x0) / (celdas[0] - 1) * (y1 - y0) / (celdas[1] - 1) / (D * D),
                  "ancho_celda": (x1 - x0) / (celdas[0] - 1) / D,
                  "T_cab": triangulos([c for c in caras if all(caja[v] for v in c)]), "T_dientes": T_d})
        r["vistos_reposo"] = dientes_delante(R, r["T_cab"], V0, T_d, r["q"])
    return r


def preparar_accesorio(nombre, A0, caras, esc, k=32):
    """Lo que hace falta para medir un accesorio (puntos ``A0`` en reposo, ``caras``) en cada pose: sus muestras
    (``muestras_accesorio``), los triángulos de la piel cerca de cada una, el punto de la piel más cercano a cada una
    en reposo (su ancla, ``anclas_piel``) y su distancia, cuáles están cerca de la piel (``cerca``, a menos de
    ``ACCESORIO_PEGADO``: las que pueden cruzarla) y cuáles son su raíz (``raiz``, a menos de ``ACCESORIO_RAIZ``, o
    si no hay ninguna tan pegada, las más pegadas: donde se mide la deriva) y las normales de sus caras en reposo.
    None si no tiene caras."""
    A0 = np.asarray(A0, dtype=float)
    if not len(caras) or not len(A0) or esc.T_piel is None or not len(esc.T_piel):
        return None
    muestras = muestras_accesorio(A0, esc.R, esc.topo.en_piel, esc.D)
    cercanos = triangulos_cercanos(A0[muestras], esc.R, esc.T_piel, k)
    ancla, bar, s0 = anclas_piel(A0[muestras], esc.R, esc.T_piel, cercanos)
    indices = np.arange(len(caras), dtype=np.int64)
    malla = types.SimpleNamespace(n_caras=len(caras), grupos=grupos_caras(caras, indices))
    d0 = np.abs(s0)
    raiz = d0 < ACCESORIO_RAIZ * esc.D
    if not raiz.any() and len(d0):  # nada tan pegado (unas gafas, un gorro): lo más pegado que tenga
        raiz = d0 <= d0.min() + 0.01 * esc.D
    return {"nombre": nombre, "muestras": muestras, "cercanos": cercanos, "ancla": ancla, "bar": bar, "s0": s0,
            "r0": relativa_ancla(A0[muestras], esc.R, esc.T_piel, ancla, bar),
            "cerca": d0 < ACCESORIO_PEGADO * esc.D, "raiz": raiz, "malla": malla, "indices": indices,
            "N0": normales_caras(A0, malla), "A0": A0, "vertices": int(len(A0))}


def leer_pose_completa(esc, cmds, om, extra=False):
    """Puntos de la cabeza, de los ojos (``(centro, puntos, M)``: adonde lleva la deformación del ojo el centro de
    reposo y su parte lineal, ``deformacion_ojo``; el joint no va con el squash de «estirar»), de los dientes y de los
    accesorios en la pose actual. Con ``extra`` (versión 4), un quinto valor: ``{"lengua": puntos | None}``."""
    P = _puntos(esc.fn, om)
    ojos = {}
    for lado, (fo, joint, c0) in esc.fn_ojos.items():
        V = _puntos(fo, om)
        datos = esc.ojos.get(lado) or {}
        centro, M = deformacion_ojo(datos["V0"], V, c0) if "V0" in datos else (c0, np.eye(3))
        ojos[lado] = (centro, V, M)
    dientes = np.concatenate([_puntos(f, om) for f in esc.fn_dientes]) if esc.fn_dientes else None
    accesorios = {k: _puntos(f, om) for k, f in getattr(esc, "fn_accesorios", {}).items()}
    if not extra:
        return P, ojos, dientes, accesorios
    fl = getattr(esc, "fn_lengua", None)
    return P, ojos, dientes, accesorios, {"lengua": _puntos(fl, om) if fl is not None else None}


def leer_pose(esc, cmds, om):
    """Lo de antes de la ronda 3, para los scripts que ya lo usan: puntos de la cabeza, de los ojos (``(centro,
    puntos)``, con el centro del ojo deformado) y de los dientes en la pose actual (lo demás,
    ``leer_pose_completa``)."""
    P, ojos, dientes, _ = leer_pose_completa(esc, cmds, om)
    return P, {lado: o[:2] for lado, o in ojos.items()}, dientes


def _rango_canal(c, cmds, control, canal):
    """(mínimo, máximo) de un canal para probarlo, o None si no se prueba (ver el principio)."""
    if control == "C_cabeza_CTRL" or "lengua" in control:
        return None
    if canal.startswith("rotate"):
        eje = canal[-1].lower()
        activo = cmds.transformLimits(control, query=True, **{"er" + eje: True})
        if activo and all(activo):
            return tuple(cmds.transformLimits(control, query=True, **{"r" + eje: True}))
        return (-GIRO_OREJA, GIRO_OREJA)
    return tuple(c.rango(control, canal))


def poses_a_medir(c, cmds, rapido=False):
    """``[(nombre, tipo, valores | None)]``: biblioteca (valores None: se usa ``aplicar_pose``), canales y
    combinaciones. Los valores son ``{"control.canal": valor}`` con los que existen en el rig."""
    from facerig import animacion_maya, poses
    salida = [("reposo", "reposo", {})]
    for nombre in poses.INCLUIDAS:
        salida.append(("pose:" + nombre, "biblioteca", None))
    combinaciones = RAPIDAS if rapido else COMBINACIONES
    if not rapido:
        for control in animacion_maya.controles_rig():
            for canal in animacion_maya.canales(control):
                rango = _rango_canal(c, cmds, control, canal)
                if rango is None:
                    continue
                reposo = animacion_maya.defecto(control + "." + canal)
                for v in rango:
                    if abs(v - reposo) > 1e-6:
                        salida.append(("{}.{}={}".format(control, canal, _r(v)), "canal", {control + "." + canal: v}))
    mirada = c.rango("C_mirada_CTRL", "translateY") if cmds.objExists("C_mirada_CTRL") else (-1.0, 1.0)
    todas = [(n, v, False) for n, v in combinaciones] + ([] if rapido else [(n, v, True) for n, v in
                                                                         COMBINACIONES_CARTOON])
    for nombre, valores, enteras in todas:
        completos = poses.simetrica({k: v for k, v in valores.items() if not isinstance(v, str)})
        for k, v in valores.items():
            if isinstance(v, str):  # la mirada: hasta donde llega el panel
                completos[k] = mirada[1] if v == "arriba" else mirada[0]
        existen = {k: v for k, v in completos.items() if cmds.objExists(k)}
        if existen and (not enteras or len(existen) == len(completos)):
            salida.append(("combo:" + nombre, "combinacion", existen))
    return salida


def posar(c, cmds, valores, nombre=None):
    """Pone la pose (``valores`` o, si es None, la de la biblioteca ``nombre``) y devuelve cómo deshacerla."""
    if valores is None:
        c.aplicar_pose(nombre, 1.0)
        return None
    antes = {}
    for attr, v in valores.items():
        if cmds.objExists(attr) and cmds.getAttr(attr, settable=True):
            antes[attr] = cmds.getAttr(attr)
            cmds.setAttr(attr, v)
    return antes


def deshacer(c, cmds, antes):
    if antes is None:
        c.restablecer()
        return
    for attr, v in antes.items():
        cmds.setAttr(attr, v)


def _info_parpados(esc):
    """Por ojo, el borde de los párpados que se mide: cuántos vértices (y del de arriba), lo que están fuera del ojo en
    reposo (mínimo, mediana y máximo, en D) y de dónde sale (``borde_de``: «mapa», «espejo» o «lejos de la guía», ver
    ``bordes_parpados``; el último, sin vértices: ese ojo no se mide)."""
    salida = {}
    for lado in sorted(set(esc.parpados) | set(esc.bordes_parpado)):
        p = esc.parpados.get(lado)
        salida[lado] = {"borde": int(len(p["borde"])) if p else 0, "arriba": p["n_arriba"] if p else 0}
        if p:
            salida[lado]["fuera_reposo_D"] = [_r(float(p["fuera_reposo_D"].min())),
                                              _r(float(np.median(p["fuera_reposo_D"]))),
                                              _r(float(p["fuera_reposo_D"].max()))]
        if lado in esc.bordes_parpado:
            salida[lado]["borde_de"] = esc.bordes_parpado[lado]
        cierre = getattr(esc, "cierre", {}).get(lado)
        if cierre:  # versión 4
            salida[lado]["filo"] = list(cierre["filo"])
            salida[lado]["rejilla_ojo"] = [cierre["rejilla"][2], cierre["rejilla"][5]]
            salida[lado]["lagrimal_angulo_reposo"] = _r(cierre["angulo_reposo"], 3)
            salida[lado]["lagrimal_aristas"] = int(cierre["pliegue"].sum())
    return salida


def medir_escena(ruta, rapido=False, imagenes=None, solo=None):
    from maya import cmds
    import maya.api.OpenMaya as om

    from facerig import nombres, rig_maya
    from facerig.ajustes import Ajustes
    from facerig.api import Controlador

    t0 = time.time()
    cmds.file(ruta, open=True, force=True)
    cmds.undoInfo(stateWithoutFlush=False)  # cientos de poses: que no se llene la pila de deshacer
    c = Controlador(Ajustes(os.path.join(tempfile.mkdtemp(), "prefs")))
    if not c.construido():
        raise RuntimeError("la escena no tiene el rig construido: " + ruta)
    esc = leer_escena(c, cmds, om)
    t_leer = time.time() - t0
    datos = c.datos()
    info = {"escena": ruta, "nombre": os.path.splitext(os.path.basename(ruta))[0], "D": _r(esc.D),
            "plantilla": datos.get("plantilla"), "medida_version": VERSION,
            "vertices": int(esc.topo.n), "caras_piel": int(len(esc.topo.indices)),
            "regiones": {nombre: int(((esc.topo.region_v == k) & esc.topo.en_piel).sum())
                         for k, nombre in enumerate(REGIONES)},
            "ojos": {lado: {"candidatos": int(len(o["candidatos"])), "radio": _r(o["radio"]),
                            "dentro_en_reposo": int((o["hondura_reposo"] > TOL_OJO * o["radio"]).sum())}
                     for lado, o in esc.ojos.items()},
            "dientes": ({"candidatos": int(len(esc.dientes["candidatos"])),
                         "detras_en_reposo": esc.dientes["detras_en_reposo"]} if esc.dientes else None),
            "labios": ({"sup": int(len(esc.labios[0])), "inf": int(len(esc.labios[1])),
                        "cruce_reposo_D": _r(max(float(esc.labios[2].max()), 0.0) / esc.D)} if esc.labios else None),
            "parpados": _info_parpados(esc),
            "dientes_inf": esc.franjas is not None, "lengua": getattr(esc, "fn_lengua", None) is not None,
            "rendija": ({"parejas": int(len(esc.rendija["sup"])), "con_dientes": esc.rendija["T_dientes"] is not None,
                         "dientes_vistos_en_reposo_px": int(esc.rendija["vistos_reposo"].sum())
                         if esc.rendija["T_dientes"] is not None else 0} if esc.rendija else None),
            "accesorios": {a["nombre"]: {"vertices": a["vertices"], "muestras": int(len(a["muestras"])),
                                         "cerca": int(a["cerca"].sum()), "raiz": int(a["raiz"].sum()),
                                         "caras": int(len(a["indices"])),
                                         "distancia_reposo_D": [_r(float(a["s0"].min()) / esc.D),
                                                                _r(float(a["s0"].max()) / esc.D)]}
                           for a in esc.accesorios} if esc.accesorios_medidos else None,
            "mallas": c.mallas(), "modulos": datos.get("modulos")}
    # pesos
    if cmds.objExists(nombres.SKIN):
        tabla = rig_maya.leer_pesos(nombres.SKIN, esc.nombre_cabeza)
        nombres_inf = list(tabla)
        W = np.array([tabla[k] for k in nombres_inf], dtype=float).T
        info["pesos"] = medir_pesos(esc, nombres_inf, W)
    # el reposo del rig frente al modelo (lo que mueve el rig sin tocar nada: «cerrar labios»...)
    reposo_modelo = medir_pose(esc.frente_a(esc.base), esc.R)
    reposo_modelo.pop("_vectores")
    info["reposo_frente_al_modelo"] = reposo_modelo
    # poses
    from facerig import poses as poses_facerig
    lista = poses_a_medir(c, cmds, rapido)
    if solo:  # para probar: solo las poses cuyo nombre contiene alguno de los textos (y el reposo)
        lista = [p for p in lista if p[0] == "reposo" or any(t in p[0] for t in solo)]
    medidas, vectores, valores = {}, {}, {}
    t1 = time.time()
    for nombre, tipo, vals in lista:
        c.restablecer()
        antes = posar(c, cmds, vals, nombre[5:] if vals is None else None)
        try:
            P, ojos, dientes, accesorios, extra = leer_pose_completa(esc, cmds, om, extra=True)
        finally:
            deshacer(c, cmds, antes)
        valores_pose = vals if vals is not None else poses_facerig.INCLUIDAS.get(nombre[5:], {})
        cerrada = boca_cerrada(valores_pose)
        mueve_lengua = any("lengua" in k for k in (valores_pose or {}))
        m = medir_pose(esc, P, ojos, dientes, cerrada=cerrada, accesorios=accesorios,
                       cierran=ojos_que_cierran(valores_pose, CIERRA),
                       lengua=None if cerrada or mueve_lengua else extra.get("lengua"))
        vectores[nombre] = m.pop("_vectores")
        m["tipo"] = tipo
        if vals:
            m["valores"] = {k: _r(v) for k, v in vals.items()}
        medidas[nombre] = m
        if imagenes:
            valores[nombre] = (vals, P, ojos, dientes)
    c.restablecer()
    t_poses = time.time() - t1
    cero = medidas["reposo"]
    info["reposo_da_cero"] = bool(cero["nota"] == 0 and cero["vueltas"]["n"] == 0 and cero["picos"]["n"] == 0
                                  and (cero["picos"]["max"] or 0.0) < 1e-6 and cero["dobleces"]["n"] == 0
                                  and abs(cero["estiramiento"]["max"] - 1.0) < 1e-6
                                  and abs(cero["estiramiento"]["min"] - 1.0) < 1e-6 and abs(cero["area_pct"]) < 1e-6
                                  and all(p["n"] == 0 and not p["max_D"] for p in cero["penetracion"].values())
                                  and all(not d["max_D"] for d in cero.get("parpado_despegado", {}).values())
                                  and not (cero.get("rendija_labios") or {}).get("max_D")
                                  and not (cero.get("rendija_labios") or {}).get("dientes_px")
                                  and all(not a["deriva_D"] and not a["vueltas"]
                                          for a in cero.get("accesorios", {}).values())
                                  and cero.get("nota_v3") == 0 and not cero.get("cierre_ojo"))
    info["resumen"] = resumir(medidas)
    info["resumen"]["por_tipo"] = {
        tipo: _r(np.mean([m["nota"] or 0.0 for m in medidas.values() if m["tipo"] == tipo]))
        for tipo in ("biblioteca", "canal", "combinacion") if any(m["tipo"] == tipo for m in medidas.values())}
    info["calientes"] = calientes(esc, vectores)
    info["poses"] = medidas
    info["tiempo_s"] = {"leer": round(t_leer, 1), "poses": round(t_poses, 1), "total": round(time.time() - t0, 1),
                        "por_pose_ms": round(1000.0 * t_poses / max(len(lista), 1), 1)}
    if imagenes:
        info["imagenes"] = dibujar_peores(esc, medidas, vectores, valores, imagenes, info["nombre"])
    return info


# --- imágenes (si está herramientas/render_cara.py) --------------------------------------------------

def dibujar_peores(esc, medidas, vectores, valores, carpeta, nombre, n=6):
    """Dibuja las ``n`` peores poses (por la nota) con ``render_cara`` (si está): de frente y de tres cuartos por
    el lado de la región peor, encuadradas en ella, con los picos o el estiramiento (|ln r| de la peor arista de
    cada vértice) en color y las caras dadas la vuelta en magenta, con los ojos y los dientes de la pose. Si
    ``render_cara`` no está o falla, no hace nada. Devuelve las rutas de lo que dibujó."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import render_cara
        dibujar, hoja = render_cara.dibujar, render_cara.hoja
    except (ImportError, AttributeError):
        return []
    os.makedirs(carpeta, exist_ok=True)
    topo = esc.topo
    ids = np.concatenate([g for g, _ in topo.grupos]) if topo.grupos else np.zeros(0, dtype=np.int64)
    caras = [list(map(int, V[k])) for _, V in topo.grupos for k in range(len(V))]
    sitio = np.full(topo.n_caras, -1, dtype=np.int64)
    sitio[ids] = np.arange(len(ids))
    hechas = []
    peores = [k for k in sorted(medidas, key=lambda k: -(medidas[k]["nota"] or 0.0)) if k in valores][:n]
    for k, pose in enumerate(peores):
        m, vec = medidas[pose], vectores[pose]
        _, P, ojos, dientes = valores[pose]
        if (m["picos"]["n"] or 0) >= (m["estiramiento"]["n_largas"] + m["estiramiento"]["n_cortas"]):
            valor, que, rango = vec["picos"], "picos (largos de arista)", (0.0, 2.0 * PICO)
        else:
            lnr = np.abs(np.log(np.where(np.isfinite(vec["r"]) & (vec["r"] > 0), vec["r"], 1.0)))
            valor = np.zeros(topo.n)
            np.maximum.at(valor, topo.aristas[:, 0], lnr)
            np.maximum.at(valor, topo.aristas[:, 1], lnr)
            que, rango = "estiramiento |ln r|", (0.0, 2.0 * math.log(LARGA))
        por_region = m["regiones"]
        region = max((r for r in por_region if r != "resto"),
                     key=lambda r: (por_region[r]["vueltas"], por_region[r]["picos"],
                                    por_region[r]["largas"] + por_region[r]["cortas"]), default="boca")
        vs = np.nonzero((topo.region_v == REGIONES.index(region)) & topo.en_piel)[0]
        if len(vs):
            lo, hi = P[vs].min(0), P[vs].max(0)
            encuadre = (((lo + hi) / 2.0).tolist(), max(float((hi - lo).max()) * 1.8, 0.4 * esc.D))
        else:
            encuadre = None
        # las caras dadas la vuelta, aparte y en magenta (el mapa de color taparía su color)
        vuelta = np.zeros(len(caras), dtype=bool)
        vuelta[sitio[vec["vuelta"]][sitio[vec["vuelta"]] >= 0]] = True
        piezas = [{"puntos": P, "caras": [f for f, v in zip(caras, vuelta) if not v], "valores": valor,
                   "color": render_cara.PIEL}]
        if vuelta.any():
            piezas.append({"puntos": P, "caras": [f for f, v in zip(caras, vuelta) if v], "color": render_cara.VUELTA,
                           "encuadre": False})
        for lado, (_, V) in sorted((ojos or {}).items()):
            if lado in esc.ojos:
                piezas.append({"puntos": V, "caras": esc.ojos[lado]["T"].tolist(), "color": render_cara.BLANCO_OJO,
                               "encuadre": False})
        if dientes is not None and esc.dientes is not None:
            piezas.append({"puntos": dientes, "caras": esc.dientes["T"].tolist(), "color": render_cara.DIENTES,
                           "encuadre": False})
        lado = "R" if region.endswith("_R") else "L"
        titulo = "{} · nota {} · {} · {}".format(pose, m["nota"], region, que)
        ruta = os.path.join(carpeta, "{}_{}_{}.png".format(nombre, k + 1, re.sub(r"[^\w.+-]+", "_", pose)))
        try:
            imgs = [(vista, dibujar(piezas, vista, 700, encuadre, False, None, titulo if not t else None, rango))
                    for t, vista in enumerate(("frente", "tres_cuartos_" + lado))]
            hoja(imgs, 2, ruta)
            hechas.append(ruta)
        except Exception:  # noqa: BLE001 - las imágenes son un extra
            traceback.print_exc()
    return hechas


# --- tabla ------------------------------------------------------------------------------------------

def tabla(info, n=12):
    lineas = []
    res = info["resumen"]
    lineas.append("== {}  ({} poses, {} s, {} ms por pose)  D = {}".format(
        info["nombre"], res["poses"], info["tiempo_s"]["total"], info["tiempo_s"]["por_pose_ms"], info["D"]))
    lineas.append("  nota media {} (v3 {}, v2 {}) · 10 peores {} · peor {}   por tipo: {}   reposo a cero: {}".format(
        res["nota"], res.get("nota_v3"), res.get("nota_v2"), res["nota_10_peores"], res["nota_max"],
        ", ".join("{} {}".format(k, v) for k, v in res["por_tipo"].items()), "sí" if info["reposo_da_cero"] else "NO"))
    ci, la = res.get("cierre_ojo") or {}, res.get("lagrimal") or {}
    di, le = res.get("dientes_inf") or {}, res.get("lengua") or {}
    lineas.append("  ojos que tienen que cerrar: {}, sin cerrar (>{} D) {}, con el ojo a la vista {} · lagrimal: "
                  "ángulo máx {}° (medio {}°), con pliegues {} · dientes de abajo: {} poses con la boca abierta, "
                  "con huecos {} · lengua: {} poses, pasa el filo {} (máx {} D)".format(
                      ci.get("ojos", 0), CIERRE_INVISIBLE, ci.get("sin_cerrar", 0), ci.get("con_ojo_visto", 0),
                      la.get("angulo_max"), la.get("angulo_medio"), la.get("con_pliegues", 0), di.get("poses", 0),
                      di.get("con_huecos", 0), le.get("poses", 0), le.get("pasa", 0), le.get("encima_max_D")))
    bc = res.get("boca_cerrada") or {}
    lineas.append("  boca cerrada: {} poses, con rendija (>{} D) {}, con dientes a la vista {} · párpado despegado "
                  "(>{} D) en {} poses · accesorios: {}".format(
                      bc.get("poses", 0), TOL_RENDIJA, bc.get("con_rendija", 0), bc.get("con_dientes_vistos", 0),
                      TOL_DESPEGADO, (res.get("parpado_despegado") or {}).get("poses", 0),
                      "no se miden (este FaceRig no los une)" if info.get("accesorios") is None
                      else ", ".join(sorted(info["accesorios"])) or "ninguno"))
    filas = [("pose", "nota", "vuel", "dobl", "picos", "pmax", "r>1.6", "r<.55", "rmax", "ojo%D", "dien%D",
              "lab%D", "desp%D", "rend%D", "dientes", "cier%D", "acc%D", "área%")]
    peores = sorted(info["poses"].items(), key=lambda kv: -(kv[1]["nota"] or 0.0))[:n]
    for nombre, m in peores:
        pen = m["penetracion"]
        ojo = max([v["max_D"] for k, v in pen.items() if k.startswith("ojo")] or [0.0])
        desp = max([d.get("max_D") or 0.0 for d in m.get("parpado_despegado", {}).values()] or [0.0])
        rend = m.get("rendija_labios") or {}
        acc = max([a.get("deriva_D") or 0.0 for a in m.get("accesorios", {}).values()] or [0.0])
        cier = max([c.get("alto_D") or 0.0 for c in (m.get("cierre_ojo") or {}).values()] or [0.0])
        filas.append((nombre[:44], str(m["nota"]), str(m["vueltas"]["n"]), str(m["dobleces"]["n"]),
                      str(m["picos"]["n"]), str(m["picos"]["max"]), str(m["estiramiento"]["n_largas"]),
                      str(m["estiramiento"]["n_cortas"]), str(m["estiramiento"]["max"]),
                      str(_r(100 * (ojo or 0.0), 3)), str(_r(100 * (pen.get("dientes", {}).get("max_D") or 0.0), 3)),
                      str(_r(100 * (pen.get("labios", {}).get("max_D") or 0.0), 3)), str(_r(100 * desp, 3)),
                      str(_r(100 * (rend.get("max_D") or 0.0), 3)) if rend.get("cerrada") else "-",
                      str(rend.get("dientes_px", "-")) if rend.get("cerrada") else "-",
                      str(_r(100 * cier, 3)) if m.get("cierre_ojo") else "-", str(_r(100 * acc, 3)),
                      str(m["area_pct"])))
    anchos = [max(len(f[k]) for f in filas) for k in range(len(filas[0]))]
    for f in filas:
        lineas.append("  " + "  ".join(f[k].ljust(anchos[k]) for k in range(len(f))))
    p = info.get("pesos")
    if p:
        peor_g = max(((v.get("gradiente_max") or 0.0, k) for k, v in p["por_influencia"].items()), default=(0, ""))
        lineas.append("  pesos: más de 4 influencias {} · no suman 1 {} · islas {} · aristas calientes (>{}/D) {} "
                      "· gradiente máx {}/D ({})".format(p["vertices_mas_de_4"], p["suma_distinta_de_1"], p["islas"],
                                                       int(GRADIENTE), p["calientes"], peor_g[0], peor_g[1]))
    rm = info.get("reposo_frente_al_modelo")
    if rm:
        lineas.append("  reposo del rig frente al modelo: nota {} · vueltas {} · picos {} (máx {}) · r máx {} · "
                      "r mín {}".format(rm["nota"], rm["vueltas"]["n"], rm["picos"]["n"], rm["picos"]["max"],
                                        rm["estiramiento"]["max"], rm["estiramiento"]["min"]))
    for clave in ("vueltas", "picos", "pen_ojo_D", "pen_dientes_D", "cruce_labios_D", "aristas_largas",
                  "parpado_despegado_D", "rendija_labios_D", "dientes_vistos_D2", "ojo_sin_cerrar_D",
                  "lagrimal_angulo", "dientes_inf_huecos", "lengua_encima_D", "acc_deriva_D", "acc_vueltas"):
        filas_c = res["peores"].get(clave) or []
        if filas_c:
            lineas.append("  peores por {}: {}".format(clave, ", ".join("{} ({})".format(a, b) for a, b in filas_c)))
    return "\n".join(lineas)


def main():
    args = sys.argv[1:]
    rapido = "--rapido" in args
    imagenes = None
    if "--imagenes" in args:
        k = args.index("--imagenes")
        imagenes = os.path.abspath(args[k + 1])
        del args[k:k + 2]
    solo = None
    if "--solo" in args:
        k = args.index("--solo")
        solo = [t for t in args[k + 1].split(",") if t]
        del args[k:k + 2]
    args = [a for a in args if a != "--rapido"]
    if len(args) < 2:
        print(__doc__)
        os._exit(2)
    salida = os.path.abspath(args[0])
    rutas = [os.path.abspath(a) for a in args[1:]]
    import maya.standalone
    maya.standalone.initialize(name="python")
    from maya import cmds
    print("Maya", cmds.about(version=True), "-", cmds.about(operatingSystem=True))
    carpeta = os.path.dirname(salida)
    if carpeta:
        os.makedirs(carpeta, exist_ok=True)
    informes = []
    for ruta in rutas:
        print("\n==", ruta)
        try:
            info = medir_escena(ruta, rapido, imagenes, solo)
        except Exception as error:  # noqa: BLE001 - que una escena no pare las demás
            traceback.print_exc()
            info = {"escena": ruta, "nombre": os.path.basename(ruta), "error": repr(error)}
        informes.append(info)
        if "error" not in info:
            print(tabla(info))
        with open(salida, "w", encoding="utf-8") as f:  # después de cada escena, por si una tumba a Maya
            json.dump(informes, f, ensure_ascii=False)
    print("\nGuardado:", salida)
    print("RESULTADO:", "OK" if not any("error" in i for i in informes) else "CON ERRORES")
    os._exit(0)


if __name__ == "__main__":
    main()
