"""Mide lo fluido que se mueve un rig de FaceRig ya construido: el camino, no solo las poses (herramienta de desarrollo).

    /Applications/Autodesk/maya2027/Maya.app/Contents/bin/mayapy -u herramientas/medir_fluidez.py \\
        salida.json escena1_facerig.mb [escena2_facerig.mb ...] [--pasos 24] [--rapido] [--solo texto]
        [--imagenes carpeta] [--n-imagenes 6] [--causas 12] [--cambios '{"nodo.atributo": valor}']

``medir_deformaciones.py`` mira cada pose quieta; esta mira cómo se llega a ella. Abre cada escena (no la guarda ni la
toca), deja la cara en reposo (``Controlador.restablecer``) y hace barridos de ``PASOS`` pasos, siempre desde el
reposo y en línea (como un deslizador que se arrastra a velocidad constante; después lo deja todo como estaba):

* canal: cada canal animable de cada control del panel, del reposo a cada extremo de su rango (``Controlador.rango``;
  la mirada, hasta donde llega el deslizador del panel; los giros con topes, como los de la lengua desde la ronda 3,
  hasta sus topes, ``rango_de_giro``; los libres de la lengua y las orejas, ±``GIRO_LIBRE``).
  Los canales que solo hacen algo con otro puesto se barren con ese otro (``CONTEXTO``: la altura del cierre con el
  ojo cerrado, «despegar» con los labios pegajosos y la boca a medias...). La cabeza entera va en las combinaciones.
* pose: cada pose de la biblioteca (``poses.INCLUIDAS``) de 0 a 1, como el deslizador de la biblioteca
  (``poses.aplicar``).
* combinación (``COMBINADOS``): un canal barrido con otros quietos puestos: abrir la boca con labios pegajosos, con
  sonrisa o con la mandíbula atrás; parpadear con las cejas abajo o arriba; sonreír con la boca a medias; girar la
  cabeza (con el pelo)... Sin pasar de los topes de giro de cada control (``dentro_de_topes``).

En cada barrido se leen las trayectorias de cada vértice de cada malla: la piel de la cabeza, los ojos, los dientes,
la lengua, las partes de las piezas (córnea, iris...) y los accesorios (pelo, pestañas...). Con ``T`` pasos, ``S[t]``
es lo que anda un vértice del paso t al t+1 (en D, la distancia vertical ojo-boca). Solo cuentan los vértices que se
alejan de donde empiezan más de ``MUEVE`` D:

* saltos: un paso ``K`` veces mayor que el paso típico del vértice (la mediana de sus pasos) y que sobra de él más de
  ``SALTO_MIN`` D. «Brusco» si además lo es frente a sus pasos vecinos (la mediana de los dos de antes y los dos de
  después): el cambio cabe en uno a tres pasos (un octavo del rango), se ve como un golpe. Si no, «concentrado»: casi
  todo el movimiento en un trozo del rango, con su arranque y su frenada (cuenta con las zonas muertas).
  ``exceso`` = el paso menos el típico: lo que salta de más.
* tirones: ``|X[t+1] - 2·X[t] + X[t-1]|`` (cuánto cambia la velocidad, también de dirección, de un paso al otro)
  frente al paso medio del vértice; tirón si pasa de ``TIRON`` y de ``TIRON_MIN`` D (un tope que frena en seco, un
  arranque de golpe).
* vueltas atrás: lo que el vértice desanda por la dirección en la que más se aleja (la mayor caída desde lo más lejos
  que ha llegado hasta entonces); cuenta si pasa de ``VUELTA_MIN`` D y de ``VUELTA_REL`` de lo que se aleja.
* zonas muertas: trozos seguidos del rango (más de ``MUERTA``) en los que nada se mueve (el vértice más rápido anda
  menos de ``QUIETO`` del paso más rápido del barrido).
* saturación temprana: el 95 % del movimiento (la suma de los pasos) ya está hecho antes del ``SATURA`` del rango.

Todo por zonas de la cara (labio de arriba, de abajo, comisuras, párpados de arriba y de abajo, cejas, frente,
mejillas, nariz, mentón, cuello, orejas, interior; con las regiones de ``medir_deformaciones``) y por malla.

Puntos de cada barrido (0 = fluido; en % de D, lo que se ve; los de la malla peor): 100 por cada D de salto brusco de
más, 100 por cada D que se vuelve atrás y 50 por cada D de tirón (la lengua, que casi no se ve, a la mitad:
``ESCONDIDAS``). Aparte, «rango» (0 a 1): lo que se desaprovecha del rango, los tramos muertos más lo que le falta al
95 % del movimiento para llegar al ``SATURA`` del rango (en proporción a lo que se mueve, hasta ``RANGO_VISIBLE`` D).
La nota de la escena es la media de los puntos de los barridos (``resumen_escena``: también por tipo, por zona —la de
lo peor de cada barrido, ``zona_principal``—, cuántos barridos están limpios y cuántos pasan de ``MAL`` puntos). Dos
tandas se comparan con ``comparar_fluidez.py`` (en los barridos que salen en las dos). El JSON no lleva tiempos: dos
pasadas sobre las mismas escenas dan el mismo archivo (con ``PYTHONHASHSEED=0``); los tiempos salen en la consola.

Causas (los ``--causas`` peores barridos de cada escena): en el paso del salto (o de la vuelta, o del tirón) del peor
vértice de la cabeza, cuánto pone cada forma del blendShape (lo que cambia su peso por su delta en ese vértice) y
cada joint del skin (su peso por lo que mueve el vértice su matriz), y la red de nodos que mueve las dos que más ponen
(clamp, remapValue, condition, multDL...). Además, en cada barrido, las formas y los joints que saltan, frenan en seco
o vuelven atrás ellos mismos (sus pesos y sus canales, con las mismas reglas).

Escribe ``salida.json`` (por escena: los barridos con sus medidas por malla y por zona, la curva del movimiento, las
causas, los valores para repetirlo) y ``salida.txt``, un informe en castellano. Con ``--imagenes carpeta`` dibuja, con
``herramientas/render_cara.py``, los ``--n-imagenes`` peores saltos o vueltas de cada escena: cuatro fotogramas
alrededor del paso (de frente y de lado, el vértice marcado, las caras dadas la vuelta en magenta) y el tamaño del
paso en color. ``--cambios``: valores que se ponen en nodos del rig al abrir la escena, en memoria y sin guardar, para
probar un arreglo («¿y si...?»; vale ``*`` en el nombre del nodo). ``--rapido``: solo la biblioteca, la boca, el parpadeo y las combinaciones. ``--solo texto``: solo los
barridos cuyo nombre contiene ese texto (varios, separados por comas).

Las funciones de medida no necesitan Maya.
"""

import json
import math
import os
import sys
import tempfile
import time
import traceback

import numpy as np

try:
    sys.stdout.reconfigure(line_buffering=True)
except AttributeError:
    pass

# FaceRig: el de FACERIG_CLON si se da (para medir con las herramientas de este clon y el código de otro); las
# herramientas (medir_deformaciones, render_cara, comparar_fluidez), siempre las de aquí
AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.environ.get("FACERIG_CLON") or os.path.dirname(AQUI))
for _ruta in (os.path.join(RAIZ, "scripts"), AQUI):
    if _ruta in sys.path:
        sys.path.remove(_ruta)
    sys.path.insert(0, _ruta)

from comparar_fluidez import zona_principal  # noqa: E402

# --- umbrales ----------------------------------------------------------------------------------------------------

PASOS = 24            # pasos de cada barrido (25 muestras con el reposo)
K = 3.0               # salto: paso K veces el típico del vértice
MUEVE = 0.01          # en D: los vértices que se alejan menos no cuentan
SALTO_MIN = 0.002     # en D: lo que tiene que sobrar un salto del paso típico (~1 píxel con la cara entera en pantalla)
TIRON = 1.0           # tirón: cambio de velocidad en un paso frente al paso medio del vértice
TIRON_MIN = 0.002     # en D
VUELTA_MIN = 0.006    # en D: lo que tiene que desandar un vértice
VUELTA_REL = 0.2      # ... y en proporción a lo que se aleja
VUELTA_LEJOS = 0.03   # en D: y solo en los vértices que se alejan más que esto (un camino curvo muy corto se cierra)
MUERTA = 0.15         # fracción del rango sin que nada se mueva
QUIETO = 0.05         # un paso «quieto»: el vértice más rápido anda menos que esto del paso más rápido del barrido
QUIETO_MIN = 0.0003   # en D: y, en cualquier caso, menos que esto
SATURA = 0.6          # saturación temprana: el 95 % del movimiento hecho antes de esta fracción del rango
RANGO_VISIBLE = 0.05  # en D: lo que tiene que moverse una malla para que cuente del todo cómo usa el rango
ESCONDIDAS = {"lengua": 0.5}  # mallas que casi no se ven: sus puntos cuentan menos
GIRO_LIBRE = 30.0     # grados para los giros sin límites (lengua, orejas)
N_PEORES = 12
MAL = 0.15            # puntos a partir de los que un barrido no está limpio en el resumen (como la revisión)
VERSION = 1           # versión de esta herramienta en el JSON (``fluidez_version``)

# zonas de la cara (además, cada malla que no es la cabeza es su propia zona)
ZONAS = ("labio_sup", "labio_inf", "comisura_L", "comisura_R", "parpado_sup_L", "parpado_inf_L", "parpado_sup_R",
         "parpado_inf_R", "ceja_L", "ceja_R", "frente", "mejilla_L", "mejilla_R", "nariz", "menton", "cuello",
         "oreja_L", "oreja_R", "interior", "resto")
ZONA = {z: k for k, z in enumerate(ZONAS)}

# Canales que solo hacen algo con otro puesto: se barren con ese otro quieto. «{L}» es el lado del control.
CONTEXTO = {
    "parpado_CTRL.altura_cierre": {"{L}_parpado_CTRL.parpadeo": 1.0},
    "parpado_CTRL.seguimiento": {"C_mirada_CTRL.translateY": "arriba"},
    "C_boca_CTRL.despegar": {"C_boca_CTRL.pegajosos": 1.0, "C_mandibula_CTRL.translateY": -0.3},
    "C_boca_CTRL.pegajosos": {"C_mandibula_CTRL.translateY": -0.3},
    "C_mirada_CTRL.sigue_cabeza": {"C_cabeza_CTRL.rotateY": 30.0},
}

# Combinaciones: (nombre, quietos, barrido {canal: (desde, hasta)}). Los del lado izquierdo y el centro; el derecho se
# pone en espejo (``poses.simetrica``). «arriba» / «abajo»: la mirada hasta donde llega el panel.
COMBINADOS = (
    ("abrir+pegajosos", {"C_boca_CTRL.pegajosos": 1.0}, {"C_mandibula_CTRL.translateY": (0.0, -1.0)}),
    ("abrir+pegajosos+despegar_min", {"C_boca_CTRL.pegajosos": 1.0, "C_boca_CTRL.despegar": 0.1},
     {"C_mandibula_CTRL.translateY": (0.0, -1.0)}),
    ("abrir+sonrisa", {"L_comisura_CTRL.translateY": 1.0}, {"C_mandibula_CTRL.translateY": (0.0, -1.0)}),
    ("abrir+atras", {"C_mandibula_CTRL.translateZ": -1.0}, {"C_mandibula_CTRL.translateY": (0.0, -1.0)}),
    ("abrir+lado", {"C_mandibula_CTRL.translateX": 1.0}, {"C_mandibula_CTRL.translateY": (0.0, -1.0)}),
    ("cerrar_mas+atras", {"C_mandibula_CTRL.translateZ": -1.0}, {"C_mandibula_CTRL.translateY": (0.0, 0.2)}),
    ("atras+abierta_0.5", {"C_mandibula_CTRL.translateY": -0.5}, {"C_mandibula_CTRL.translateZ": (0.0, -1.0)}),
    ("lado+abierta_0.5", {"C_mandibula_CTRL.translateY": -0.5}, {"C_mandibula_CTRL.translateX": (0.0, 1.0)}),
    ("parpadeo+cejas_abajo", {"L_ceja_CTRL.translateY": -1.0}, {"L_parpado_CTRL.parpadeo": (0.0, 1.0)}),
    ("parpadeo+cejas_arriba", {"L_ceja_CTRL.translateY": 1.0}, {"L_parpado_CTRL.parpadeo": (0.0, 1.0)}),
    ("parpadeo+entrecerrar", {"L_parpado_inf_CTRL.translateY": 1.0}, {"L_parpado_CTRL.parpadeo": (0.0, 1.0)}),
    ("parpadeo+apretar", {"L_parpado_CTRL.apretar": 1.0}, {"L_parpado_CTRL.parpadeo": (0.0, 1.0)}),
    ("parpadeo+mirada_arriba", {"C_mirada_CTRL.translateY": "arriba"}, {"L_parpado_CTRL.parpadeo": (0.0, 1.0)}),
    ("parpadeo+mirada_abajo", {"C_mirada_CTRL.translateY": "abajo"}, {"L_parpado_CTRL.parpadeo": (0.0, 1.0)}),
    ("parpadeo+tamano_ojo_1.8", {"L_mirada_CTRL.tamano_ojo": 1.8}, {"L_parpado_CTRL.parpadeo": (0.0, 1.0)}),
    ("sonrisa+abrir_0.5", {"C_mandibula_CTRL.translateY": -0.5}, {"L_comisura_CTRL.translateY": (0.0, 1.0)}),
    ("sonrisa+mejilla", {"L_mejilla_CTRL.translateY": 1.0}, {"L_comisura_CTRL.translateY": (0.0, 1.0)}),
    ("ceja_arriba+ceja_int_arriba", {"L_ceja_int_CTRL.translateY": 1.0}, {"L_ceja_CTRL.translateY": (0.0, 1.0)}),
    ("ceja_abajo+juntar", {"L_ceja_CTRL.translateX": -1.0}, {"L_ceja_CTRL.translateY": (0.0, -1.0)}),
    ("cabeza_giro_Y", {}, {"C_cabeza_CTRL.rotateY": (0.0, 30.0)}),
    ("cabeza_giro_X", {}, {"C_cabeza_CTRL.rotateX": (0.0, 20.0)}),
    ("cabeza_giro_Z", {}, {"C_cabeza_CTRL.rotateZ": (0.0, 20.0)}),
    ("cabeza_giro_Y+abrir", {"C_mandibula_CTRL.translateY": -0.6}, {"C_cabeza_CTRL.rotateY": (0.0, 30.0)}),
    ("lengua_arriba+abrir_0.5", {"C_mandibula_CTRL.translateY": -0.5},
     {"C_lengua01_CTRL.rotateX": (0.0, -20.0), "C_lengua02_CTRL.rotateX": (0.0, -20.0),
      "C_lengua03_CTRL.rotateX": (0.0, -20.0), "C_lengua04_CTRL.rotateX": (0.0, -20.0)}),
)
RAPIDOS = ("C_mandibula_CTRL.translateY", "parpadeo", "pose:")


# --- medidas (sin Maya) ------------------------------------------------------------------------------------------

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


def mediana_vecinos(S):
    """Por paso y vértice, la mediana de los pasos vecinos (los dos de antes y los dos de después que haya, sin él)."""
    T = S.shape[0]
    salida = np.empty_like(S)
    for t in range(T):
        idx = [k for k in (t - 2, t - 1, t + 1, t + 2) if 0 <= k < T]
        salida[t] = np.median(S[idx], axis=0) if idx else 0.0
    return salida


def caida(X):
    """Lo que desanda cada vértice: con ``u`` la dirección hasta lo más lejos que llega, la mayor caída de su avance
    por ``u`` desde lo más que había avanzado hasta entonces. Devuelve ``(caida, paso_de_la_caida, lejos)``: la caída
    (n,), el paso (muestra) donde es mayor y lo más lejos que llega cada vértice (n,)."""
    V = X - X[0]
    dist = np.linalg.norm(V, axis=2)                       # (T+1, n)
    t_lejos = dist.argmax(0)
    lejos = dist.max(0)
    n = X.shape[1]
    u = V[t_lejos, np.arange(n)] / np.maximum(lejos, 1e-12)[:, None]
    d = np.einsum("tnk,nk->tn", V, u)
    bajada = np.maximum.accumulate(d, axis=0) - d
    return bajada.max(0), bajada.argmax(0), lejos


def tramos(mascara):
    """Tramos seguidos de True de un vector booleano: ``[(inicio, fin_exclusivo)]``."""
    salida, inicio = [], None
    for t, m in enumerate(list(mascara) + [False]):
        if m and inicio is None:
            inicio = t
        elif not m and inicio is not None:
            salida.append((inicio, t))
            inicio = None
    return salida


def uso_del_rango(S_activos, T):
    """Cómo se reparte el movimiento por el rango: ``(curva, muertas, f05, f95)``. ``curva``: fracción del movimiento
    (suma de los pasos) en cada paso; ``muertas``: tramos (fracciones del rango) en que nada se mueve más de
    ``MUERTA`` del rango; ``f05``/``f95``: fracción del rango en que ya está hecho el 5 % / 95 % del movimiento."""
    if S_activos.size == 0:
        return [0.0] * T, [], None, None
    total = S_activos.sum(1)
    suma = float(total.sum())
    if suma <= 0.0:
        return [0.0] * T, [], None, None
    curva = total / suma
    rapido = S_activos.max(1)
    quieto = rapido < max(QUIETO * float(rapido.max()), 0.0)
    muertas = [(a / float(T), b / float(T)) for a, b in tramos(quieto) if (b - a) / float(T) > MUERTA]
    acumulado = np.cumsum(curva)
    f05 = (int(np.argmax(acumulado >= 0.05)) + 1) / float(T)
    f95 = (int(np.argmax(acumulado >= 0.95)) + 1) / float(T)
    return [float(c) for c in curva], muertas, f05, f95


def analizar(X, D, zona_v=None, nombre_zona=None, topo=None):
    """Medidas de fluidez de una malla en un barrido. ``X``: trayectorias ((T+1) × n × 3, en el mundo); ``zona_v``:
    zona de cada vértice (índices de ``ZONAS``; sin ella, toda la malla es ``nombre_zona``); ``topo``: (cuentas,
    índices, máscara de los polígonos que cuentan) para los pliegues.

    Devuelve ``(resumen, detalle)``: el resumen va al JSON; el detalle (arrays por vértice) sirve para las causas y
    las imágenes."""
    X = np.asarray(X, dtype=float)
    T, n = X.shape[0] - 1, X.shape[1]
    dX = np.diff(X, axis=0)
    S = np.linalg.norm(dX, axis=2)                          # (T, n)
    medio = S.sum(0) / T
    cae, t_cae, lejos = caida(X)
    if zona_v is None:
        zona_v = np.zeros(n, dtype=np.int64)
        nombres_z = (nombre_zona or "malla",)
        mueve_todo = mueve = lejos > MUEVE * D
    else:
        nombres_z = ZONAS
        mueve_todo = lejos > MUEVE * D
        mueve = mueve_todo & (zona_v != ZONA["interior"])  # lo de dentro de la boca se dobla a propósito
    resumen = {"vertices": int(n), "mueven": int(mueve.sum()),
               "lejos_D": _r(float(lejos[mueve].max()) / D if mueve.any() else 0.0)}
    if not mueve.any():
        resumen.update({"puntos": 0.0, "curva": [0.0] * T})
        return resumen, None
    # saltos
    tipico = np.median(S, axis=0)
    vecinos = mediana_vecinos(S)
    # (``*_todo``: también lo de dentro de la boca, que sale por zonas pero no da puntos)
    salto_todo = mueve_todo[None, :] & (S > K * tipico[None, :]) & (S - tipico[None, :] > SALTO_MIN * D)
    brusco_todo = salto_todo & (S > K * vecinos) & (S - vecinos > SALTO_MIN * D)
    salto, brusco = salto_todo & mueve[None, :], brusco_todo & mueve[None, :]
    exceso = np.where(salto, S - tipico[None, :], 0.0)
    exceso_b = np.where(brusco, S - np.maximum(tipico, 0.0)[None, :], 0.0)
    exceso_b_todo = np.where(brusco_todo, S - np.maximum(tipico, 0.0)[None, :], 0.0)
    # tirones
    A = np.linalg.norm(X[2:] - 2.0 * X[1:-1] + X[:-2], axis=2) if T >= 2 else np.zeros((0, n))
    J = A / np.maximum(medio, 1e-12)[None, :]
    tiron_todo = mueve_todo[None, :] & (J > TIRON) & (A > TIRON_MIN * D)
    tiron = tiron_todo & mueve[None, :]
    # vueltas atrás
    vuelta_todo = mueve_todo & (lejos > VUELTA_LEJOS * D) & (cae > VUELTA_MIN * D) & (cae > VUELTA_REL * lejos)
    vuelta = vuelta_todo & mueve

    def peor_de(matriz, mascara):
        if not mascara.any():
            return None
        m = np.where(mascara, matriz, -np.inf)
        t, v = np.unravel_index(int(np.argmax(m)), m.shape)
        return int(t), int(v)

    def zona_de(v):
        return nombres_z[int(zona_v[v])] if nombres_z is ZONAS else nombres_z[0]

    saltos = {"n": int(salto.any(0).sum()), "n_bruscos": int(brusco.any(0).sum())}
    p = peor_de(exceso_b, brusco)
    if p is None:
        p = peor_de(exceso, salto)
    if p is not None:
        t, v = p
        saltos["peor"] = {"v": v, "paso": t, "zona": zona_de(v), "paso_D": _r(S[t, v] / D),
                          "tipico_D": _r(tipico[v] / D), "vecinos_D": _r(vecinos[t, v] / D),
                          "ratio": _r(S[t, v] / max(tipico[v], 1e-12)) if tipico[v] > 1e-9 else None,
                          "exceso_D": _r((S[t, v] - tipico[v]) / D), "brusco": bool(brusco[t, v]),
                          "lejos_D": _r(lejos[v] / D)}
    saltos["exceso_brusco_D"] = _r(float(exceso_b.max()) / D)
    saltos["exceso_D"] = _r(float(exceso.max()) / D)
    tirones = {"n": int(tiron.any(0).sum())}
    p = peor_de(A, tiron)
    if p is not None:
        t, v = p
        tirones["peor"] = {"v": v, "paso": t + 1, "zona": zona_de(v), "cambio_D": _r(A[t, v] / D),
                           "relativo": _r(J[t, v]), "con_salto": bool(salto[max(t, 0):t + 2, v].any())}
    tirones["max_D"] = _r(float(np.where(tiron, A, 0.0).max()) / D) if A.size else 0.0
    vueltas = {"n": int(vuelta.sum())}
    if vuelta.any():
        v = int(np.argmax(np.where(vuelta, cae, -np.inf)))
        vueltas["peor"] = {"v": v, "paso": int(t_cae[v]), "zona": zona_de(v), "caida_D": _r(cae[v] / D),
                           "lejos_D": _r(lejos[v] / D), "relativo": _r(cae[v] / max(lejos[v], 1e-12))}
    vueltas["max_D"] = _r(float(np.where(vuelta, cae, 0.0).max()) / D)
    curva, muertas, f05, f95 = uso_del_rango(S[:, mueve], T)
    resumen.update({"saltos": saltos, "tirones": tirones, "vueltas": vueltas, "curva": [_r(c, 3) for c in curva],
                    "muertas": [[_r(a, 3), _r(b, 3)] for a, b in muertas], "f05": _r(f05, 3), "f95": _r(f95, 3),
                    "satura": bool(f95 is not None and f95 <= SATURA)})
    # cuándo acaba cada vértice: la fracción del rango en que ya ha hecho el 50 % y el 95 % de su camino
    acum = np.cumsum(S, axis=0) / np.maximum(S.sum(0), 1e-12)[None, :]
    f50_v = (np.argmax(acum >= 0.5, axis=0) + 1) / float(T)
    f95_v = (np.argmax(acum >= 0.95, axis=0) + 1) / float(T)
    # por zona (también lo de dentro)
    zonas = {}
    for k in np.unique(zona_v[mueve_todo]):
        en = mueve_todo & (zona_v == k)
        c, m, a, b = uso_del_rango(S[:, en], T)
        z = {"n": int(en.sum()), "lejos_D": _r(float(lejos[en].max()) / D), "f05": _r(a, 3), "f95": _r(b, 3),
             "f50_v": _r(float(np.median(f50_v[en])), 3), "f95_v": _r(float(np.median(f95_v[en])), 3),
             "pronto_v": _r(float(np.mean(f95_v[en] <= 0.4)), 3),
             "muertas": [[_r(x, 3), _r(y, 3)] for x, y in m],
             "saltos": int(salto_todo[:, en].any(0).sum()), "bruscos": int(brusco_todo[:, en].any(0).sum()),
             "exceso_brusco_D": _r(float(exceso_b_todo[:, en].max()) / D),
             "tirones": int(tiron_todo[:, en].any(0).sum()),
             "vuelta_D": _r(float(np.where(vuelta_todo & en, cae, 0).max()) / D),
             "vueltas": int((vuelta_todo & en).sum())}
        zonas[nombres_z[int(k)] if nombres_z is ZONAS else nombres_z[0]] = z
    resumen["zonas"] = zonas
    if topo is not None:
        pl = pliegues(X, *topo)
        if pl:
            resumen["pliegues"] = pl
    resumen["puntos"] = _r(puntos_malla(resumen) * ESCONDIDAS.get(nombre_zona, 1.0))
    resumen["rango"] = _r(rango_malla(resumen), 3)
    detalle = {"S": S, "salto": salto, "brusco": brusco, "exceso": exceso, "exceso_b": exceso_b, "A": A,
               "tiron": tiron, "cae": cae, "t_cae": t_cae, "lejos": lejos, "mueve": mueve, "vuelta": vuelta}
    return resumen, detalle


def normales_caras(X, cuentas, indices):
    """Normales (de Newell, sin normalizar) de los polígonos en cada muestra: ``X`` ((T+1) × n × 3) → (T+1, F, 3)."""
    cuentas = np.asarray(cuentas, dtype=np.int64)
    indices = np.asarray(indices, dtype=np.int64)
    inicio = np.cumsum(cuentas) - cuentas
    cara = np.repeat(np.arange(len(cuentas)), cuentas)
    pos = np.arange(len(indices))
    sig = pos + 1
    ultimo = pos == inicio[cara] + cuentas[cara] - 1
    sig[ultimo] = inicio[cara][ultimo]
    P, Q = X[:, indices[pos]], X[:, indices[sig]]
    salida = np.zeros((X.shape[0], len(cuentas), 3))
    for t in range(X.shape[0]):
        p, q = P[t], Q[t]
        salida[t, :, 0] = np.bincount(cara, (p[:, 1] - q[:, 1]) * (p[:, 2] + q[:, 2]), len(cuentas))
        salida[t, :, 1] = np.bincount(cara, (p[:, 2] - q[:, 2]) * (p[:, 0] + q[:, 0]), len(cuentas))
        salida[t, :, 2] = np.bincount(cara, (p[:, 0] - q[:, 0]) * (p[:, 1] + q[:, 1]), len(cuentas))
    return salida


def pliegues(X, cuentas, indices, mirar=None):
    """Caras que se dan la vuelta (su normal, frente a la del reposo, con coseno < 0) en cada paso del barrido.
    ``mirar``: máscara de los polígonos que cuentan (sin ella, todos). Devuelve un dict con el máximo por el camino,
    el paso del máximo, las del final y las «de paso» (dadas la vuelta en algún paso intermedio y no al final: un
    pliegue que no se ve en la pose quieta), o None si no hay ninguna."""
    N = normales_caras(np.asarray(X, dtype=float), cuentas, indices)
    largo = np.linalg.norm(N, axis=2)
    ok = (largo[0] > 1e-12)[None, :] & (largo > 1e-12)
    cos = np.einsum("tfk,fk->tf", N, N[0]) / np.where(ok, largo * largo[0][None, :], 1.0)
    vuelta = ok & (cos < 0.0)
    if mirar is not None:
        vuelta &= np.asarray(mirar, dtype=bool)[None, :]
    por_paso = vuelta.sum(1)
    if not por_paso.any():
        return None
    de_paso = vuelta[1:-1].any(0) & ~vuelta[-1]
    t = int(por_paso.argmax())
    return {"max": int(por_paso.max()), "paso_max": t, "final": int(por_paso[-1]), "de_paso": int(de_paso.sum()),
            "caras_de_paso": [int(f) for f in np.flatnonzero(de_paso)[:50]], "por_paso": [int(c) for c in por_paso]}


def puntos_malla(r):
    """Puntos de una malla en un barrido (ver el principio): 0 = fluido. En % de D: lo que salta de golpe, lo que
    vuelve atrás y la mitad de lo que cambia la velocidad en un tirón."""
    if not r.get("mueven"):
        return 0.0
    p = 100.0 * (r["saltos"].get("exceso_brusco_D") or 0.0)
    p += 100.0 * (r["vueltas"].get("max_D") or 0.0)
    p += 50.0 * (r["tirones"].get("max_D") or 0.0)
    return p


def rango_malla(r):
    """Lo que se desaprovecha del rango (0 a 1): los tramos muertos más lo que le falta al 95 % del movimiento para
    llegar al ``SATURA`` del rango, en proporción a lo que se mueve la malla hasta ``RANGO_VISIBLE`` D (lo que
    apenas se mueve no se nota)."""
    if not r.get("mueven"):
        return 0.0
    perdido = sum(b - a for a, b in r.get("muertas") or [])
    if r.get("f95") is not None and r["f95"] < SATURA:
        perdido += SATURA - r["f95"]
    return min(perdido, 1.0) * min((r.get("lejos_D") or 0.0) / RANGO_VISIBLE, 1.0)


def analizar_curva(x, minimo):
    """Lo mismo para la curva de un conductor (el peso de una forma, un canal de un joint): ``x`` (T+1,). Devuelve
    None si casi no cambia (menos de ``minimo`` en total) o un dict con lo que tenga: salto brusco, frenazo (tirón),
    vuelta atrás, tramos muertos y dónde está hecho el 95 %."""
    x = np.asarray(x, dtype=float)
    T = len(x) - 1
    dx = np.diff(x)
    recorrido = float(np.abs(dx).sum())
    if recorrido < minimo:
        return None
    S = np.abs(dx)[:, None]
    tipico = float(np.median(S))
    vecinos = mediana_vecinos(S)[:, 0]
    salida = {"desde": _r(x[0]), "hasta": _r(x[-1]), "min": _r(x.min()), "max": _r(x.max()), "recorrido": _r(recorrido)}
    piso = 0.04 * recorrido
    salto = (S[:, 0] > K * tipico) & (S[:, 0] - tipico > piso) & (S[:, 0] > K * vecinos) & (S[:, 0] - vecinos > piso)
    if salto.any():
        t = int(np.argmax(np.where(salto, S[:, 0], -1)))
        salida["salto"] = {"paso": t, "cambio": _r(dx[t]), "de_su_recorrido": _r(S[t, 0] / recorrido)}
    medio = recorrido / T
    if T >= 2:
        a = np.abs(x[2:] - 2 * x[1:-1] + x[:-2])
        rel = a / max(medio, 1e-12)
        if (rel > 1.5).any() and a.max() > piso:
            t = int(np.argmax(rel))
            salida["frenazo"] = {"paso": t + 1, "relativo": _r(rel[t])}
    neto = abs(float(x[-1] - x[0]))
    lejos = float(np.abs(x - x[0]).max())
    if lejos > 0:
        signo = 1.0 if x[int(np.argmax(np.abs(x - x[0])))] >= x[0] else -1.0
        d = signo * (x - x[0])
        bajada = np.maximum.accumulate(d) - d
        if bajada.max() > max(0.15 * lejos, piso):
            salida["vuelta"] = {"paso": int(np.argmax(bajada)), "cae": _r(bajada.max()), "de_lo_lejos": _r(bajada.max() / lejos)}
    activo = S[:, 0] > max(QUIETO * S.max(), 1e-9)
    muertas = [(a / float(T), b / float(T)) for a, b in tramos(~activo) if (b - a) / float(T) > MUERTA]
    if muertas:
        salida["muertas"] = [[_r(a, 3), _r(b, 3)] for a, b in muertas]
    acumulado = np.cumsum(S[:, 0]) / recorrido
    salida["f95"] = _r((int(np.argmax(acumulado >= 0.95)) + 1) / float(T), 3)
    salida["neto"] = _r(neto)
    return salida


def puntos_barrido(mallas):
    """Puntos del barrido: los de la malla peor, y cuál es; y lo peor que usa el rango alguna malla."""
    peor = max(mallas.items(), key=lambda kv: kv[1].get("puntos") or 0.0, default=(None, {}))
    rango = max([m.get("rango") or 0.0 for m in mallas.values()] + [0.0])
    return peor[1].get("puntos") or 0.0, peor[0], rango


def resumen_escena(barridos):
    """El resumen de una escena, comparable entre tandas con los mismos barridos: ``nota`` (la media de los puntos),
    ``por_tipo`` (canal, pose, combinación), ``rango_medio``, cuántos barridos (``n_barridos``), ``limpios`` (sin puntos ni rango
    perdido), con más de ``MAL`` puntos (``mal``), el peor (``peor``: nombre y puntos) y ``por_zona`` (por la zona de
    lo peor de cada barrido, ``zona_principal``: cuántos barridos y la suma de sus puntos; las sumas de todas las
    zonas dan la de la escena)."""
    puntos = [f.get("puntos") or 0.0 for f in barridos]
    salida = {"nota": _r(float(np.mean(puntos))) if puntos else 0.0,
              "rango_medio": _r(float(np.mean([f.get("rango") or 0.0 for f in barridos])), 3) if barridos else 0.0,
              "por_tipo": {tipo: _r(float(np.mean([f.get("puntos") or 0.0 for f in barridos if f["tipo"] == tipo])))
                           for tipo in ("canal", "pose", "combinacion") if any(f["tipo"] == tipo for f in barridos)},
              "n_barridos": len(barridos),
              "limpios": sum(1 for f in barridos if not (f.get("puntos") or 0.0) and not (f.get("rango") or 0.0)),
              "mal": sum(1 for p in puntos if p > MAL)}
    if barridos:
        k = int(np.argmax(puntos))
        salida["peor"] = [barridos[k]["nombre"], _r(puntos[k])]
    zonas = {}
    for f in barridos:
        z = zona_principal(f)
        if z is None:
            continue
        n, suma = zonas.get(z, (0, 0.0))
        zonas[z] = (n + 1, suma + (f.get("puntos") or 0.0))
    salida["por_zona"] = {z: {"barridos": n, "puntos": _r(suma)} for z, (n, suma) in sorted(zonas.items())}
    return salida


def chispa(curva):
    """La curva del movimiento en una línea de bloques (▁ a █)."""
    bloques = "▁▂▃▄▅▆▇█"
    mx = max(curva) if curva else 0.0
    if mx <= 0:
        return "·" * len(curva)
    return "".join(" " if c <= 0.0 else bloques[min(int(c / mx * 7.999), 7)] for c in curva)


# --- barridos ------------------------------------------------------------------------------------------------------

def valores_en(barrido, f):
    """``{"control.canal": valor}`` del barrido en la fracción ``f`` (0 a 1) del rango (con sus quietos)."""
    salida = dict(barrido["quietos"])
    for k, a in barrido["inicio"].items():
        b = barrido["fin"][k]
        salida[k] = a + (b - a) * f
    return salida


def _quietos(quietos, mirada, lado=None):
    salida = {}
    for k, v in quietos.items():
        if lado:
            k = k.replace("{L}", lado)
        if isinstance(v, str):
            v = mirada[1] if v == "arriba" else mirada[0]
        salida[k] = v
    return salida


def rango_de_giro(rango):
    """El rango que se barre en un giro de la lengua o de las orejas: el del control si tiene topes (``rango``, de
    ``Controlador.rango``; la lengua los tiene desde la ronda 3); sin topes (-180 a 180), ±``GIRO_LIBRE``."""
    rango = (float(rango[0]), float(rango[1]))
    return (-GIRO_LIBRE, GIRO_LIBRE) if rango == (-180.0, 180.0) else rango


def dentro_de_topes(valor, rango):
    """``valor`` sin pasar de los topes ``rango`` (``(mín, máx)``); sin topes (-180 a 180), tal cual."""
    mn, mx = float(rango[0]), float(rango[1])
    if (mn, mx) == (-180.0, 180.0):
        return valor
    return min(max(valor, mn), mx)


def _al_tope(c, cmds, clave, valor):
    """``valor`` dentro de los topes de giro del control, si los tiene (``dentro_de_topes``)."""
    control, canal = clave.split(".", 1)
    if not canal.startswith("rotate") or not cmds.objExists(control):
        return valor
    return dentro_de_topes(valor, c.rango(control, canal))


def lista_barridos(c, cmds, rapido=False, solo=None):
    """Los barridos que se van a hacer: dicts con nombre, tipo, quietos (lo que está puesto todo el barrido), inicio y
    fin (``{"control.canal": valor}``, en línea de uno a otro)."""
    from facerig import animacion_maya, poses
    salida = []
    mirada = c.rango("C_mirada_CTRL", "translateY") if cmds.objExists("C_mirada_CTRL") else (-1.0, 1.0)
    existe = lambda k: cmds.objExists(k)  # noqa: E731
    # canales
    for control in animacion_maya.controles_rig():
        if control == "C_cabeza_CTRL":
            continue
        for canal in animacion_maya.canales(control):
            clave = control + "." + canal
            if canal.startswith("rotate") and ("lengua" in control or "oreja" in control):
                rango = rango_de_giro(c.rango(control, canal))
            else:
                rango = tuple(c.rango(control, canal))
            reposo = animacion_maya.defecto(clave)
            contexto = {}
            for patron, q in CONTEXTO.items():
                if clave.endswith(patron) and (patron.startswith("C_") or control[:2] in ("L_", "R_")):
                    contexto = _quietos(q, mirada, control[0])
            contexto = {k: v for k, v in contexto.items() if existe(k) and k != clave}
            for extremo in rango:
                if abs(extremo - reposo) < 1e-6:
                    continue
                nombre = "{}→{}".format(clave, _r(extremo, 3))
                if contexto:
                    nombre += " [" + ", ".join("{}={}".format(k, _r(v, 3)) for k, v in sorted(contexto.items())) + "]"
                salida.append({"nombre": nombre, "tipo": "canal", "canal": clave, "quietos": contexto,
                               "inicio": {clave: reposo}, "fin": {clave: extremo}})
    # poses de la biblioteca (como el deslizador: poses.aplicar desde el reposo)
    lista = animacion_maya.todos_los_canales()
    defectos = animacion_maya.defectos(lista)
    for nombre in poses.INCLUIDAS:
        fin = poses.aplicar(poses.INCLUIDAS[nombre], 1.0, lista, defectos)
        cambian = {k: v for k, v in fin.items() if abs(v - defectos.get(k, 0.0)) > 1e-9}
        if cambian:
            salida.append({"nombre": "pose:" + nombre, "tipo": "pose", "quietos": {},
                           "inicio": {k: defectos.get(k, 0.0) for k in cambian}, "fin": cambian})
    # combinaciones
    for nombre, quietos, barre in COMBINADOS:
        q = _quietos(poses.simetrica({k: v for k, v in quietos.items() if not isinstance(v, str)}), mirada)
        q.update(_quietos({k: v for k, v in quietos.items() if isinstance(v, str)}, mirada))
        inicio = poses.simetrica({k: a for k, (a, b) in barre.items()})
        fin = poses.simetrica({k: b for k, (a, b) in barre.items()})
        fin = {k: _al_tope(c, cmds, k, v) for k, v in fin.items()}  # sin pasar de los topes del control
        if not all(existe(k) for k in fin) or not all(existe(k) for k in q):
            continue
        salida.append({"nombre": "combo:" + nombre, "tipo": "combinacion", "quietos": q, "inicio": inicio, "fin": fin})
    if rapido:
        salida = [b for b in salida if b["tipo"] != "canal" or any(r in b["nombre"] for r in RAPIDOS)]
    if solo:
        salida = [b for b in salida if any(s in b["nombre"] for s in solo)]
    return salida


# --- Maya ----------------------------------------------------------------------------------------------------------

class Lector(object):
    """Lee, en cada paso, los puntos de las mallas que se miden y los conductores (pesos de las formas y canales de
    los joints)."""

    def __init__(self, c, cmds, om, esc):
        from facerig import malla_maya, nombres, pesos, rig_maya
        self.cmds, self.om = cmds, om
        datos = c.datos()
        mallas = c.mallas()
        self.mallas = []  # (nombre, MFnMesh)
        vistos = set()

        def anadir(nombre, malla):
            if not malla or not malla_maya.es_malla(malla):
                return
            t = cmds.ls(malla_maya.transform_de(malla), long=True)[0]
            if t in vistos:
                return
            vistos.add(t)
            self.mallas.append((nombre, om.MFnMesh(malla_maya.dag(malla_maya.forma_de(malla)))))

        anadir("cabeza", mallas.get("cabeza"))
        for k in ("ojo_L", "ojo_R", "dientes_sup", "dientes_inf", "lengua"):
            anadir(k, mallas.get(k))
        for pieza, lista in (datos.get("partes") or {}).items():
            for p in lista:
                anadir("parte:" + p.split("|")[-1], p)
        for a in datos.get("accesorios") or []:
            anadir("accesorio:" + a.split("|")[-1], a)
        # conductores: pesos del blendShape y canales de los joints del rig
        self.bs = nombres.BLENDSHAPE if cmds.objExists(nombres.BLENDSHAPE) else None
        self.formas = []
        if self.bs:
            indices = cmds.getAttr(self.bs + ".weight", multiIndices=True) or []
            alias = {}
            datos_alias = cmds.aliasAttr(self.bs, query=True) or []
            for i in range(0, len(datos_alias), 2):
                alias[datos_alias[i + 1]] = datos_alias[i]
            self.formas = [alias.get("weight[{}]".format(i), "weight[{}]".format(i)) for i in indices]
        self.joints = sorted(cmds.ls(type="joint") or [])
        self.joints = [j for j in self.joints if cmds.listRelatives(j, allParents=True) and
                       cmds.ls(j, long=True)[0].startswith("|" + nombres.GRUPO)]
        # para las causas: deltas de las formas, pesos del skin y matrices de partida de sus influencias
        self.skin = nombres.SKIN if cmds.objExists(nombres.SKIN) else None
        self.influencias, self.W, self.bind = [], None, {}
        if self.skin:
            tabla = rig_maya.leer_pesos(self.skin, mallas["cabeza"])
            self.influencias = list(tabla)
            self.W = np.array([tabla[k] for k in self.influencias], dtype=float).T
            for i in cmds.getAttr(self.skin + ".matrix", multiIndices=True) or []:
                fuente = cmds.listConnections("{}.matrix[{}]".format(self.skin, i), source=True, destination=False)
                if fuente:
                    self.bind[fuente[0]] = np.array(cmds.getAttr("{}.bindPreMatrix[{}]".format(self.skin, i)),
                                                    dtype=float).reshape(4, 4)
        self.deltas = None
        self.base = esc.base

    def cargar_deltas(self):
        """``{forma: (indices, deltas)}`` de todas las formas (solo para las causas)."""
        if self.deltas is None:
            from facerig import formas_maya
            self.deltas = {}
            if self.bs:
                for nombre, (i, d) in formas_maya.leer_todas().items():
                    self.deltas[nombre] = (np.asarray(i, dtype=np.int64), np.asarray(d, dtype=float).reshape(-1, 3))
        return self.deltas

    def puntos(self):
        om = self.om
        return [np.array(fn.getPoints(om.MSpace.kWorld), dtype=float)[:, :3] for _, fn in self.mallas]

    def conductores(self):
        cmds = self.cmds
        w = np.array(cmds.getAttr(self.bs + ".weight")[0], dtype=float) if self.bs and self.formas else np.zeros(0)
        canales = np.array([cmds.getAttr(j + ".rotate")[0] + cmds.getAttr(j + ".translate")[0] +
                            cmds.getAttr(j + ".scale")[0] for j in self.joints], dtype=float).reshape(-1, 9)
        matrices = np.array([cmds.getAttr(j + ".worldMatrix[0]") for j in self.bind], dtype=float).reshape(-1, 4, 4)
        return w, canales, matrices


def zonas_cabeza(esc, lector, cmds):
    """Zona (índice de ``ZONAS``) de cada vértice de la cabeza, con las regiones de ``medir_deformaciones`` y el mapa
    de la boca y los ojos."""
    import medir_deformaciones as md
    from facerig import pesos
    R = esc.base
    D = esc.D
    pos = esc.pos
    region = esc.topo.region_v
    nombres_r = md.REGIONES
    zona = np.full(esc.topo.n, ZONA["resto"], dtype=np.int64)
    mapa = getattr(esc, "mapa", None)
    y_boca = (pos["C_labio_sup"][1] + pos["C_labio_inf"][1]) / 2.0
    for v in range(esc.topo.n):
        r = nombres_r[region[v]]
        if r == "boca":
            dl = math.dist(R[v], pos["L_comisura"])
            dr = math.dist(R[v], pos["R_comisura"])
            if min(dl, dr) < 0.12 * D:
                z = "comisura_L" if dl < dr else "comisura_R"
            else:
                abajo = mapa.de_abajo(v) if mapa is not None and mapa.boca else None
                if abajo is None:
                    abajo = R[v][1] < y_boca
                z = "labio_inf" if abajo else "labio_sup"
        elif r in ("ojo_L", "ojo_R"):
            lado = r[-1]
            s = mapa.lado_ojo(lado, v) if mapa is not None else None
            if s is None:
                s = R[v][1] - pos[lado + "_ojo"][1]
            z = ("parpado_sup_" if s > 0 else "parpado_inf_") + lado
        elif r in ("ceja_L", "ceja_R", "mejilla_L", "mejilla_R", "nariz", "frente"):
            z = r
        elif r == "menton_cuello":
            z = "menton" if R[v][1] > pos["C_menton"][1] - 0.2 * D else "cuello"
        elif r == "interior":
            z = "interior"
        else:
            z = "resto"
        zona[v] = ZONA[z]
    # orejas: lo que pesan sus joints
    if lector.W is not None:
        for lado in ("L", "R"):
            cols = [k for k, inf in enumerate(lector.influencias) if inf in (pesos.oreja(lado, 1), pesos.oreja(lado, 2))]
            if cols:
                zona[lector.W[:, cols].sum(1) > 0.3] = ZONA["oreja_" + lado]
    return zona


def poner(cmds, valores):
    for k, v in valores.items():
        try:
            cmds.setAttr(k, v)
        except RuntimeError:
            pass


def barrer(c, cmds, lector, barrido, T):
    """Hace el barrido y devuelve las trayectorias de cada malla [(T+1) × n × 3] y los conductores por paso."""
    c.restablecer()
    poner(cmds, barrido["quietos"])
    puntos = []
    w, canales, matrices = [], [], []
    try:
        for t in range(T + 1):
            f = t / float(T)
            poner(cmds, {k: a + (barrido["fin"][k] - a) * f for k, a in barrido["inicio"].items()})
            puntos.append(lector.puntos())
            a, b, m = lector.conductores()
            w.append(a)
            canales.append(b)
            matrices.append(m)
    finally:
        c.restablecer()
    X = [np.stack([p[k] for p in puntos]) for k in range(len(lector.mallas))]
    return X, np.stack(w), np.stack(canales), np.stack(matrices)


def analizar_conductores(lector, w, canales, D):
    """Formas y joints que, ellos mismos, saltan, frenan en seco, vuelven atrás o tienen tramos muertos."""
    salida = {}
    for k, nombre in enumerate(lector.formas):
        r = analizar_curva(w[:, k], 0.02)
        if r and any(x in r for x in ("salto", "frenazo", "vuelta", "muertas")):
            salida["forma:" + nombre] = r
    nombres_c = ("rotateX", "rotateY", "rotateZ", "translateX", "translateY", "translateZ", "scaleX", "scaleY",
                 "scaleZ")
    for j, joint in enumerate(lector.joints):
        for k, canal in enumerate(nombres_c):
            minimo = 0.5 if k < 3 else (0.002 * D if k < 6 else 0.01)
            r = analizar_curva(canales[:, j, k], minimo)
            if r and any(x in r for x in ("salto", "frenazo", "vuelta", "muertas")):
                salida["{}.{}".format(joint, canal)] = r
    return salida


def causas_en(lector, v, t, w, matrices, D):
    """Cuánto pone cada forma y cada joint en el paso ``t`` → ``t+1`` del vértice ``v`` de la cabeza (en D), de más a
    menos."""
    salida = []
    deltas = lector.cargar_deltas()
    if lector.bs:
        dw = w[t + 1] - w[t]
        for k, nombre in enumerate(lector.formas):
            if abs(dw[k]) < 1e-6 or nombre not in deltas:
                continue
            idx, d = deltas[nombre]
            pos_ = np.searchsorted(idx, v)
            if pos_ < len(idx) and idx[pos_] == v:
                m = float(np.linalg.norm(d[pos_])) * abs(dw[k])
                if m > 0:
                    salida.append(("forma", nombre, m, float(w[t, k]), float(w[t + 1, k])))
    if lector.W is not None:
        p = np.append(lector.base[v], 1.0)
        for k, joint in enumerate(lector.bind):
            if joint not in lector.influencias:
                continue
            peso = lector.W[v, lector.influencias.index(joint)]
            if peso < 1e-4:
                continue
            bp = lector.bind[joint]
            a = p @ bp @ matrices[t, k]
            b = p @ bp @ matrices[t + 1, k]
            m = peso * float(np.linalg.norm(b[:3] - a[:3]))
            if m > 0:
                salida.append(("joint", joint, m, float(peso), None))
    total = sum(s[2] for s in salida) or 1.0
    salida.sort(key=lambda s: -s[2])
    return [{"tipo": s[0], "nombre": s[1], "mueve_D": _r(s[2] / D), "parte": _r(s[2] / total, 3),
             "peso_antes": _r(s[3], 3), "peso_despues": _r(s[4], 3) if s[4] is not None else None}
            for s in salida[:6]]


_AJUSTES_NODO = {
    "remapValue": ("inputMin", "inputMax", "outputMin", "outputMax"),
    "clamp": ("minR", "maxR", "minG", "maxG"),
    "condition": ("operation", "secondTerm", "colorIfTrueR", "colorIfFalseR"),
    "multDoubleLinear": ("input2",), "multDL": ("input2",), "addDoubleLinear": ("input2",), "addDL": ("input2",),
    "plusMinusAverage": ("operation",), "multiplyDivide": ("operation",),
    "setRange": ("minX", "maxX", "oldMinX", "oldMaxX"),
}


def red(cmds, plug, profundidad=7):
    """La red de nodos que mueve ``plug`` (hacia atrás hasta los controles), en líneas de texto."""
    lineas, vistos = [], set()

    def ajustes(nodo):
        tipo = cmds.nodeType(nodo)
        partes = []
        for a in _AJUSTES_NODO.get(tipo, ()):
            try:
                if cmds.listConnections(nodo + "." + a, source=True, destination=False):
                    partes.append(a + "=←")
                else:
                    v = cmds.getAttr(nodo + "." + a)
                    partes.append("{}={}".format(a, _r(v, 3) if isinstance(v, float) else v))
            except (RuntimeError, ValueError):
                pass
        if tipo == "remapValue":
            try:
                interp = [cmds.getAttr("{}.value[{}].value_Interp".format(nodo, j)) for j in (0, 1)]
                partes.append("interp={}".format(interp))
            except (RuntimeError, ValueError):
                pass
        return tipo, " ".join(partes)

    def bajar(p, nivel):
        fuentes = cmds.listConnections(p, source=True, destination=False, plugs=True, skipConversionNodes=True) or []
        for f in fuentes:
            nodo = f.split(".")[0]
            tipo, extra = ajustes(nodo)
            lineas.append("{}← {} ({}{})".format("  " * nivel, f, tipo, ", " + extra if extra else ""))
            if nodo in vistos or nodo.endswith("_CTRL") or nivel >= profundidad:
                continue
            vistos.add(nodo)
            entradas = cmds.listConnections(nodo, source=True, destination=False, connections=True, plugs=True,
                                            skipConversionNodes=True) or []
            for k in range(0, len(entradas), 2):
                bajar(entradas[k], nivel + 1)

    bajar(plug, 0)
    return lineas[:60]


def leer_escena_fluidez(c, cmds, om):
    """La escena de ``medir_deformaciones`` (topología, regiones, D, guías, mapa) para las zonas."""
    import medir_deformaciones as md
    return md.leer_escena(c, cmds, om)


def medir_escena(ruta, T=PASOS, rapido=False, solo=None, imagenes=None, n_imagenes=6, n_causas=12, cambios=None):
    from maya import cmds
    import maya.api.OpenMaya as om

    from facerig.ajustes import Ajustes
    from facerig.api import Controlador

    t0 = time.time()
    cmds.file(ruta, open=True, force=True)
    cmds.undoInfo(stateWithoutFlush=False)
    for plug, valor in (cambios or {}).items():  # «¿y si...?»: cambia nodos del rig en memoria (no se guarda)
        nodo, atributo = plug.split(".", 1)
        for n in (cmds.ls(nodo) or []) if "*" in nodo else [nodo]:
            cmds.setAttr(n + "." + atributo, valor)
    c = Controlador(Ajustes(os.path.join(tempfile.mkdtemp(), "prefs")))
    if not c.construido():
        raise RuntimeError("la escena no tiene el rig construido: " + ruta)
    esc = leer_escena_fluidez(c, cmds, om)
    D = esc.D
    lector = Lector(c, cmds, om, esc)
    zona_v = zonas_cabeza(esc, lector, cmds)
    # los polígonos de la piel (ninguno de sus vértices dentro de la boca) para los pliegues
    cuentas, indices = lector.mallas[0][1].getVertices()
    cuentas, indices = np.array(cuentas, dtype=np.int64), np.array(indices, dtype=np.int64)
    dentro = zona_v[indices] == ZONA["interior"]
    cara = np.repeat(np.arange(len(cuentas)), cuentas)
    piel = np.bincount(cara, dentro.astype(float), len(cuentas)) == 0
    topo_cabeza = (cuentas, indices, piel)
    info = {"escena": ruta, "nombre": os.path.splitext(os.path.basename(ruta))[0], "D": _r(D), "pasos": T,
            "fluidez_version": VERSION, "cambios": cambios or {},
            "modulos": c.datos().get("modulos"), "plantilla": c.datos().get("plantilla"),
            "mallas": {n: int(fn.numVertices) for n, fn in lector.mallas},
            "zonas_n": {z: int((zona_v == k).sum()) for k, z in enumerate(ZONAS)}}
    lista = lista_barridos(c, cmds, rapido, solo)
    print("  {} barridos, {} mallas ({} vértices), D = {:.4g}".format(
        len(lista), len(lector.mallas), sum(info["mallas"].values()), D))
    resultados = []
    t1 = time.time()
    for i, b in enumerate(lista):
        X, w, canales, matrices = barrer(c, cmds, lector, b, T)
        mallas = {}
        for (nombre, _), Xm in zip(lector.mallas, X):
            if nombre == "cabeza":
                r, _ = analizar(Xm, D, zona_v, topo=topo_cabeza)
            else:
                r, _ = analizar(Xm, D, None, nombre)
            if r.get("mueven"):
                mallas[nombre] = r
        puntos, peor, rango = puntos_barrido(mallas)
        fila = {"nombre": b["nombre"], "tipo": b["tipo"], "quietos": {k: _r(v) for k, v in b["quietos"].items()},
                "inicio": {k: _r(v) for k, v in b["inicio"].items()}, "fin": {k: _r(v) for k, v in b["fin"].items()},
                "mallas": mallas, "puntos": _r(puntos), "peor_malla": peor, "rango": _r(rango, 3),
                "conductores": analizar_conductores(lector, w, canales, D)}
        resultados.append(fila)
        if (i + 1) % 25 == 0:
            print("    {}/{} barridos ({:.0f} s)".format(i + 1, len(lista), time.time() - t1))
    print("  barridos: {:.1f} s".format(time.time() - t1))  # los tiempos no van al JSON (que sea igual cada vez)
    info["barridos"] = resultados
    info.update(resumen_escena(resultados))
    # causas de los peores (en la cabeza): se repite el barrido con el detalle
    orden = sorted(range(len(resultados)), key=lambda k: -(resultados[k]["puntos"] or 0.0))
    con_causa = [k for k in orden if "cabeza" in resultados[k]["mallas"]][:n_causas]
    detalles = {}
    for k in con_causa:
        b = lista[k]
        X, w, canales, matrices = barrer(c, cmds, lector, b, T)
        r, det = analizar(X[0], D, zona_v)
        detalles[k] = (X, det, w)
        fila = resultados[k]
        causas = {}
        for que in ("saltos", "vueltas", "tirones"):
            peor = r[que].get("peor") if r.get(que) else None
            if not peor:
                continue
            v, t = peor["v"], peor["paso"]
            if que == "vueltas":  # el paso de la vuelta: el que más desanda alrededor de la caída
                t = max(min(t, T) - 1, 0)
            if que == "tirones":
                t = max(min(t, T - 1), 0)
            t = min(t, T - 1)
            causas[que] = {"v": v, "paso": t, "zona": peor["zona"], "pos": _pos(esc.base[v]),
                           "valores_antes": {kk: _r(vv) for kk, vv in valores_en(b, t / float(T)).items()},
                           "valores_despues": {kk: _r(vv) for kk, vv in valores_en(b, (t + 1) / float(T)).items()},
                           "aporta": causas_en(lector, v, t, w, matrices, D)}
            redes = {}
            for a in causas[que]["aporta"][:2]:
                if a["tipo"] == "forma":
                    plug = "{}.{}".format(lector.bs, a["nombre"])
                else:
                    plug = a["nombre"] + ".rotate"
                try:
                    redes[a["nombre"]] = red(cmds, plug)
                except Exception as error:  # noqa: BLE001
                    redes[a["nombre"]] = ["(no se pudo leer: {})".format(error)]
                if a["tipo"] == "joint":
                    redes[a["nombre"] + " (translate)"] = red(cmds, a["nombre"] + ".translate")
            causas[que]["redes"] = redes
        fila["causas"] = causas
    c.restablecer()
    if imagenes:
        info["imagenes"] = dibujar_peores(c, cmds, esc, lector, lista, resultados, detalles, imagenes, info["nombre"],
                                          T, n_imagenes)
    print("  escena: {:.1f} s".format(time.time() - t0))
    return info


# --- imágenes ------------------------------------------------------------------------------------------------------

def dibujar_peores(c, cmds, esc, lector, lista, resultados, detalles, carpeta, nombre, T, n=6, n_pliegues=3):
    """Cuatro fotogramas alrededor del salto (o de la vuelta, o del tirón) del peor vértice de los ``n`` peores
    barridos y del pliegue de paso de los ``n_pliegues`` barridos con más caras dadas la vuelta a mitad del camino, de
    frente y de tres cuartos, con el vértice marcado y las caras dadas la vuelta en magenta, y lo que anda de más cada
    vértice en ese paso, en color."""
    try:
        import render_cara as rc
    except ImportError:
        print("  (sin render_cara: no hay imágenes)")
        return []
    os.makedirs(carpeta, exist_ok=True)
    trabajos = []  # (k, que, v, t)
    for k in sorted(detalles, key=lambda k: -(resultados[k]["puntos"] or 0.0))[:n]:
        fila = resultados[k]
        causas = fila.get("causas") or {}
        cab = fila["mallas"].get("cabeza") or {}
        peso_que = {"saltos": 100.0 * ((cab.get("saltos") or {}).get("exceso_brusco_D") or 0.0),
                    "vueltas": 100.0 * ((cab.get("vueltas") or {}).get("max_D") or 0.0),
                    "tirones": 50.0 * ((cab.get("tirones") or {}).get("max_D") or 0.0)}
        posibles = [q for q in ("saltos", "vueltas", "tirones") if q in causas and (fila["puntos"] or 0) > 0]
        if posibles:
            que = max(posibles, key=lambda q: peso_que[q])  # lo que más pesa en los puntos del barrido
            trabajos.append((k, que, causas[que]["v"], causas[que]["paso"]))
    cuentas, indices = lector.mallas[0][1].getVertices()
    cuentas, indices = np.array(cuentas, dtype=np.int64), np.array(indices, dtype=np.int64)
    inicio_cara = np.cumsum(cuentas) - cuentas
    con_pliegues = [k for k in range(len(resultados))
                    if ((resultados[k]["mallas"].get("cabeza") or {}).get("pliegues") or {}).get("de_paso", 0) >= 3]
    con_pliegues.sort(key=lambda k: -resultados[k]["mallas"]["cabeza"]["pliegues"]["de_paso"])
    for k in con_pliegues[:n_pliegues]:
        pl = resultados[k]["mallas"]["cabeza"]["pliegues"]
        cara = pl["caras_de_paso"][0]
        v = int(indices[inicio_cara[cara]])
        trabajos.append((k, "pliegues", v, max(pl["paso_max"] - 1, 0)))
    hechas = []
    c.restablecer()
    reposo = rc.piezas_escena(c)
    p_reposo = {p["nombre"]: p for p in reposo}
    D = esc.D
    for k, que, v, t in trabajos:
        b, fila = lista[k], resultados[k]
        if k in detalles:
            Xc, S = detalles[k][0][0], detalles[k][1]["S"]
        else:
            Xs = barrer(c, cmds, lector, b, T)[0]
            Xc = Xs[0]
            S = np.linalg.norm(np.diff(Xc, axis=0), axis=2)
        t = min(max(t, 0), T - 1)
        fotos = sorted(set(max(min(f, T), 0) for f in (t - 1, t, t + 1, t + 2)))
        centro = Xc[t + 1, v]
        lado_v = "L" if esc.base[v][0] >= 0 else "R"
        vistas = ("frente", "tres_cuartos_" + lado_v)
        tam = 1.2 * D
        imgs = []
        for vista in vistas:
            for f in fotos:
                c.restablecer()
                poner(cmds, valores_en(b, f / float(T)))
                piezas = rc.piezas_escena(c)
                dibujo = []
                for p in piezas:
                    q = dict(p)
                    p0 = p_reposo.get(p["nombre"])
                    if p["pieza"] == "cabeza" and p0 is not None and len(p0["puntos"]) == len(p["puntos"]):
                        interior = p.get("interior") or [None] * len(p["caras"])
                        piel = [i for i, e in enumerate(interior) if e is None]
                        marca = rc.caras_dadas_la_vuelta(p0["puntos"], p["puntos"], [p["caras"][i] for i in piel])
                        colores = list(p.get("caras_color") if p.get("caras_color") is not None
                                       else [None] * len(interior))
                        for i in np.asarray(piel)[marca]:
                            colores[i] = rc.VUELTA
                        q["caras_color"] = colores
                    dibujo.append(q)
                marca_v = [(Xc[f, v], "", (0.1, 0.9, 0.2), 6.0)]
                leyenda = "{} · {}\npaso {}/{} · {}".format(fila["nombre"][:60], vista, f, T, que)
                img = rc.dibujar(dibujo, vista, 420, (centro, tam), False, marca_v, leyenda)
                imgs.append(("{} paso {}".format(vista, f), img))
            # lo que anda de más cada vértice en el paso t → t+1 (frente a su paso típico), en color, en la cabeza
            c.restablecer()
            poner(cmds, valores_en(b, (t + 1) / float(T)))
            piezas = rc.piezas_escena(c)
            dibujo = []
            de_mas = np.maximum(S[t] - np.median(S, axis=0), 0.0) / D
            for p in piezas:
                q = dict(p)
                if p["pieza"] == "cabeza":
                    q["valores"] = de_mas
                    q.pop("caras_color", None)
                dibujo.append(q)
            img = rc.dibujar(dibujo, vista, 420, (centro, tam), False, [(Xc[t + 1, v], "", (0.1, 0.9, 0.2), 6.0)],
                             "paso {}→{}: lo que anda de más (D)".format(t, t + 1),
                             rango=(0.0, max(float(de_mas.max()), 1e-6)))
            imgs.append(("{} paso {}→{} de más".format(vista, t, t + 1), img))
        c.restablecer()
        ruta = os.path.join(carpeta, "{}_{:02d}_{}{}.png".format(nombre, len(hechas) + 1, _limpio(fila["nombre"])[:60],
                                                                "_pliegue" if que == "pliegues" else ""))
        rc.hoja(imgs, len(fotos) + 1, ruta, titulo="{} · {} · {}".format(nombre, fila["nombre"], que))
        hechas.append({"barrido": fila["nombre"], "que": que, "v": v, "paso": t, "ruta": ruta})
        fila.setdefault("imagenes", []).append(ruta)
        fila["imagen"] = ruta
        print("    imagen:", ruta)
    return hechas


def _limpio(texto):
    import re
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", texto).strip("_") or "x"


# --- informe -------------------------------------------------------------------------------------------------------

def _valor_canal(b, que):
    """«canal a → b» de lo que cambia en un barrido (los primeros)."""
    partes = []
    for k in list(b["inicio"])[:3]:
        partes.append("{} {}→{}".format(k, b["inicio"][k], b["fin"][k]))
    return "; ".join(partes) + (" …" if len(b["inicio"]) > 3 else "")


def describir(fila, T):
    """Una línea con lo peor de un barrido."""
    m = fila["mallas"].get(fila.get("peor_malla") or "", {})
    partes = []
    s = m.get("saltos", {}).get("peor")
    if s and s.get("brusco"):
        partes.append("salto brusco {} D (paso típico {} D) en {}, paso {}→{}".format(
            s["exceso_D"], s["tipico_D"], s["zona"], s["paso"], s["paso"] + 1))
    v = m.get("vueltas", {}).get("peor")
    if v:
        partes.append("vuelve atrás {} D de {} D en {} (hasta el paso {})".format(v["caida_D"], v["lejos_D"], v["zona"],
                                                                                v["paso"]))
    ti = m.get("tirones", {}).get("peor")
    if ti and not ti.get("con_salto"):
        partes.append("tirón {} D (×{}) en {}, paso {}".format(ti["cambio_D"], ti["relativo"], ti["zona"], ti["paso"]))
    if m.get("muertas"):
        partes.append("muerto en " + ", ".join("{}–{}".format(a, b) for a, b in m["muertas"]))
    if m.get("satura"):
        partes.append("95 % hecho al {} del rango".format(m["f95"]))
    pronto = []
    for z, d in sorted((m.get("zonas") or {}).items(), key=lambda kv: kv[1].get("f95") or 1.0):
        if (d.get("lejos_D") or 0.0) >= 0.03 and d.get("f95") is not None and d["f95"] <= SATURA and \
                z != "interior" and not m.get("satura"):
            pronto.append("{} {} D al {}".format(z, d["lejos_D"], d["f95"]))
    if pronto:
        partes.append("zonas que acaban pronto: " + ", ".join(pronto[:4]))
    return "; ".join(partes)


def informe(info, n=N_PEORES):
    T = info["pasos"]
    L = []
    L.append("== {}  (D = {}, {} barridos de {} pasos)  plantilla {}  módulos {}".format(
        info["nombre"], info["D"], len(info["barridos"]), T, info.get("plantilla"),
        ",".join(info.get("modulos") or [])))
    L.append("  nota media {} · por tipo {} · rango perdido medio {} · limpios {} · con más de {} puntos {}".format(
        info["nota"], ", ".join("{} {}".format(k, v) for k, v in info["por_tipo"].items()), info.get("rango_medio"),
        info.get("limpios"), MAL, info.get("mal")))
    if info.get("por_zona"):
        L.append("  por zona (de lo peor de cada barrido: barridos, puntos): " + "; ".join(
            "{} {} {}".format(z, d["barridos"], d["puntos"]) for z, d in sorted(
                info["por_zona"].items(), key=lambda kv: -(kv[1]["puntos"] or 0.0))))
    filas = sorted(info["barridos"], key=lambda f: -(f["puntos"] or 0.0))
    L.append("  Peores barridos (puntos; malla; lo peor; curva del movimiento de la malla, un bloque por paso):")
    for i, f in enumerate(filas[:n]):
        m = f["mallas"].get(f.get("peor_malla") or "", {})
        L.append("  {:2d}. {:<62} {:>6} r{:<5} {:<12} {}".format(i + 1, f["nombre"][:62], f["puntos"], f.get("rango"),
                                                                  f.get("peor_malla"), describir(f, T)))
        L.append("      curva |{}|".format(chispa(m.get("curva") or [])))
        for que, cz in (f.get("causas") or {}).items():
            aporta = ", ".join("{} {} {}%{}".format(a["tipo"], a["nombre"], int(round(100 * (a["parte"] or 0))),
                                                     " ({}→{})".format(a["peso_antes"], a["peso_despues"])
                                                     if a["tipo"] == "forma" else "")
                               for a in cz["aporta"][:4])
            L.append("      causa del {} (v{} {}, paso {}→{}): {}".format(que, cz["v"], cz["zona"], cz["paso"],
                                                                         cz["paso"] + 1, aporta))
        cond = f.get("conductores") or {}
        raros = []
        for k, r in cond.items():
            etiquetas = [e for e in ("salto", "frenazo", "vuelta") if e in r]
            if etiquetas:
                raros.append("{} [{}]".format(k, ",".join(
                    "{}@{}".format(e, r[e]["paso"]) for e in etiquetas)))
        if raros:
            L.append("      conductores raros: " + "; ".join(raros[:6]) + (" …" if len(raros) > 6 else ""))
        if f.get("imagen"):
            L.append("      imagen: " + f["imagen"])
    # resumen por categoría
    for titulo, clave, campo in (("saltos bruscos", "saltos", "exceso_brusco_D"), ("vueltas atrás", "vueltas", "max_D"),
                                 ("tirones", "tirones", "max_D")):
        filas_c = []
        for f in info["barridos"]:
            for malla, m in f["mallas"].items():
                val = (m.get(clave) or {}).get(campo) or 0.0
                if val > 0:
                    filas_c.append((val, f["nombre"], malla, (m[clave].get("peor") or {}).get("zona")))
        filas_c.sort(reverse=True)
        if filas_c:
            L.append("  Peores por {} (D): {}".format(titulo, "; ".join(
                "{} {} [{} {}]".format(a, b[:50], c, d) for a, b, c, d in filas_c[:8])))
    por_rango = sorted((f for f in info["barridos"] if (f.get("rango") or 0) > 0), key=lambda f: -f["rango"])
    if por_rango:
        L.append("  Peor uso del rango (rango perdido, 0 a 1):")
        for f in por_rango[:n]:
            m = f["mallas"].get("cabeza") or f["mallas"].get(f.get("peor_malla") or "", {})
            L.append("      {:<62} r{:<6} |{}| {}".format(f["nombre"][:62], f["rango"], chispa(m.get("curva") or []),
                                                          describir(dict(f, peor_malla="cabeza" if "cabeza" in f["mallas"]
                                                                         else f.get("peor_malla")), T)))
    muertos = [(f["nombre"], m["muertas"], malla) for f in info["barridos"] for malla, m in f["mallas"].items()
               if malla == "cabeza" and m.get("muertas")]
    if muertos:
        L.append("  Con tramos muertos (cabeza): {}".format("; ".join(
            "{} {}".format(a[:50], ",".join("{}–{}".format(x, y) for x, y in b)) for a, b, _ in muertos[:12])))
    satura = [(f["nombre"], m["f95"]) for f in info["barridos"] for malla, m in f["mallas"].items()
              if malla == "cabeza" and m.get("satura")]
    if satura:
        L.append("  Saturan pronto (cabeza, 95 % hecho en): {}".format("; ".join("{} {}".format(a[:50], b)
                                                                                for a, b in satura[:12])))
    pl = [(f["mallas"]["cabeza"]["pliegues"], f["nombre"]) for f in info["barridos"]
          if (f["mallas"].get("cabeza") or {}).get("pliegues")]
    de_paso = sorted([x for x in pl if x[0]["de_paso"] > 0], key=lambda x: -x[0]["de_paso"])
    if pl:
        L.append("  Caras de la piel dadas la vuelta por el camino: {} barridos con alguna; {} con pliegues de paso "
                 "(dadas la vuelta a mitad y no al final):".format(len(pl), len(de_paso)))
        for d, nombre in de_paso[:n]:
            L.append("      {:<62} de paso {:>4}  máx {:>4} en el paso {:>2}  al final {:>4}".format(
                nombre[:62], d["de_paso"], d["max"], d["paso_max"], d["final"]))
    sin = [f["nombre"] for f in info["barridos"] if not f["mallas"]]
    if sin:
        L.append("  Sin movimiento (nada se aleja más de {} D): {}".format(MUEVE, ", ".join(sin[:20])
                                                                         + (" …" if len(sin) > 20 else "")))
    return "\n".join(L)


def main():
    args = sys.argv[1:]

    def opcion(nombre, defecto=None, tipo=str):
        if nombre in args:
            k = args.index(nombre)
            valor = args[k + 1]
            del args[k:k + 2]
            return tipo(valor)
        return defecto

    T = opcion("--pasos", PASOS, int)
    imagenes = opcion("--imagenes")
    n_imagenes = opcion("--n-imagenes", 6, int)
    n_causas = opcion("--causas", 12, int)
    solo = opcion("--solo")
    cambios = opcion("--cambios")
    cambios = json.loads(cambios) if cambios else None
    solo = [s for s in solo.split(",") if s] if solo else None
    rapido = "--rapido" in args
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
    if os.path.dirname(salida):
        os.makedirs(os.path.dirname(salida), exist_ok=True)
    informes = []
    textos = []
    for ruta in rutas:
        print("\n==", ruta)
        try:
            info = medir_escena(ruta, T, rapido, solo, os.path.abspath(imagenes) if imagenes else None, n_imagenes,
                                n_causas, cambios)
        except Exception as error:  # noqa: BLE001 - que una escena no pare las demás
            traceback.print_exc()
            info = {"escena": ruta, "nombre": os.path.basename(ruta), "error": repr(error)}
        informes.append(info)
        if "error" not in info:
            texto = informe(info)
            textos.append(texto)
            print(texto)
        with open(salida, "w", encoding="utf-8") as f:  # después de cada escena, por si una tumba a Maya
            json.dump(informes, f, ensure_ascii=False)
        with open(os.path.splitext(salida)[0] + ".txt", "w", encoding="utf-8") as f:
            f.write("\n\n".join(textos) + "\n")
    print("\nGuardado:", salida)
    print("RESULTADO:", "OK" if not any("error" in i for i in informes) else "CON ERRORES")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - que mayapy no se quede colgado
        traceback.print_exc()
        sys.stdout.flush()
        os._exit(1)
