"""Editor de pistas del modo Animar: la línea de tiempo (pistas y bloques) y lo que vale cada canal en cada
fotograma. No depende de Maya.

Una línea de tiempo tiene pistas. Cada pista es de expresiones (de toda la cara o de una zona), de parpadeo o de
audio, y lleva bloques:

* un bloque de expresión es una pose de la biblioteca (se guarda una copia de sus valores) puesta de ``inicio`` a
  ``inicio + duracion`` (en fotogramas), con una entrada y una salida suaves, una intensidad y, si se pide, en
  espejo. Estirarlo o comprimirlo es cambiar su duración: la expresión se sostiene más o menos tiempo y sus
  entradas y salidas se escalan con ella;
* un bloque de parpadeo cierra los dos ojos y los vuelve a abrir;
* un bloque de audio es un archivo de sonido que empieza en ``inicio``.

En una misma pista los bloques no se solapan. Si dos bloques de pistas distintas se solapan en el tiempo y mueven los
mismos canales, el que empieza después toma el relevo: durante el solape la cara pasa de una expresión a la otra
(transición automática). En los canales que solo mueve uno de los dos, cada uno sigue a lo suyo.

Lo que no mueve ningún bloque se queda en su reposo.
"""

import copy
import json
import math
import random

from facerig import poses

VERSION = 1
TIPOS = ("expresion", "parpadeo", "audio")
# zonas de las pistas de expresión (None: toda la cara)
ZONAS = (None, "boca", "ojos", "cejas", "mejillas", "mandibula")
DURACION_MINIMA = 2.0        # fotogramas
ENTRADA = 4.0                # fotogramas de entrada y salida suaves por defecto
INTENSIDAD = (0.0, 1.5)
# parpadeo: lo que dura (en segundos) y la parte que cierra (el resto abre, más despacio)
PARPADEO_DURA = 0.22
PARPADEO_CIERRA = 0.4
PARPADEO_CANALES = ("L_parpado_CTRL.parpadeo", "R_parpado_CTRL.parpadeo")
# parpadeo automático: cada cuánto (en segundos, al azar entre estos dos) y alguno doble de vez en cuando
PARPADEO_CADA = (2.0, 5.0)
PARPADEO_DOBLE = 0.15


# --- la línea de tiempo --------------------------------------------------------------------------------------

def nueva(fps=24.0):
    """Una línea de tiempo vacía con una pista de expresiones de toda la cara, una de parpadeo y una de audio."""
    linea = {"version": VERSION, "fps": float(fps), "pistas": [], "siguiente": 1}
    anadir_pista(linea, "expresion")
    anadir_pista(linea, "parpadeo")
    anadir_pista(linea, "audio")
    return linea


def _id(linea):
    n = linea.get("siguiente", 1)
    linea["siguiente"] = n + 1
    return n


def anadir_pista(linea, tipo="expresion", zona=None, nombre=None):
    """Añade una pista y la devuelve. Las de expresión van antes que las de parpadeo y audio."""
    if tipo not in TIPOS:
        raise ValueError("tipo de pista: " + str(tipo))
    if zona not in ZONAS:
        raise ValueError("zona de pista: " + str(zona))
    pista = {"id": _id(linea), "tipo": tipo, "zona": zona if tipo == "expresion" else None,
             "nombre": nombre or "", "silencio": False, "solo": False, "bloques": []}
    pistas = linea["pistas"]
    if tipo == "expresion":
        sitio = next((i for i, p in enumerate(pistas) if p["tipo"] != "expresion"), len(pistas))
        pistas.insert(sitio, pista)
    else:
        pistas.append(pista)
    return pista


def quitar_pista(linea, pista_id):
    linea["pistas"] = [p for p in linea["pistas"] if p["id"] != pista_id]


def pista(linea, pista_id):
    for p in linea["pistas"]:
        if p["id"] == pista_id:
            return p
    raise KeyError(pista_id)


def bloque(linea, bloque_id):
    """``(pista, bloque)`` del bloque con ese id."""
    for p in linea["pistas"]:
        for b in p["bloques"]:
            if b["id"] == bloque_id:
                return p, b
    raise KeyError(bloque_id)


def fin(b):
    return b["inicio"] + b["duracion"]


def _ordenar(p):
    p["bloques"].sort(key=lambda b: b["inicio"])


def hueco_libre(p, inicio, duracion, ignorar=None):
    """El inicio más cercano a ``inicio`` en el que cabe un bloque de ``duracion`` en la pista sin solaparse con otro
    (``ignorar``: el id de un bloque que no cuenta, el que se mueve). Si no cabe en ningún hueco, al final."""
    otros = sorted((b for b in p["bloques"] if b["id"] != ignorar), key=lambda b: b["inicio"])
    huecos = []
    previo = -math.inf
    for b in otros:
        huecos.append((previo, b["inicio"]))
        previo = fin(b)
    huecos.append((previo, math.inf))
    mejor = None
    for a, z in huecos:
        if z - a < duracion - 1e-9:
            continue
        x = min(max(inicio, a), z - duracion)
        if mejor is None or abs(x - inicio) < abs(mejor - inicio):
            mejor = x
    return mejor if mejor is not None else previo


def anadir_expresion(linea, pista_id, nombre, valores, inicio, duracion=None, intensidad=1.0, espejo=False):
    """Pone la pose ``nombre`` (``valores``: ``{"control.canal": valor}``) en la pista. Devuelve el bloque."""
    p = pista(linea, pista_id)
    if p["tipo"] != "expresion":
        raise ValueError("solo las pistas de expresión llevan expresiones")
    duracion = max(float(duracion if duracion is not None else linea["fps"]), DURACION_MINIMA)
    b = {"id": _id(linea), "tipo": "expresion", "pose": nombre, "valores": dict(valores),
         "inicio": 0.0, "duracion": duracion, "entrada": min(ENTRADA, duracion / 2.0),
         "salida": min(ENTRADA, duracion / 2.0), "intensidad": _intensidad(intensidad), "espejo": bool(espejo)}
    b["inicio"] = hueco_libre(p, float(inicio), duracion)
    p["bloques"].append(b)
    _ordenar(p)
    return b


def anadir_parpadeo(linea, pista_id, inicio, duracion=None, intensidad=1.0):
    p = pista(linea, pista_id)
    if p["tipo"] != "parpadeo":
        raise ValueError("los parpadeos van en una pista de parpadeo")
    duracion = max(float(duracion if duracion is not None else PARPADEO_DURA * linea["fps"]), DURACION_MINIMA)
    b = {"id": _id(linea), "tipo": "parpadeo", "inicio": 0.0, "duracion": duracion,
         "intensidad": _intensidad(intensidad)}
    b["inicio"] = hueco_libre(p, float(inicio), duracion)
    p["bloques"].append(b)
    _ordenar(p)
    return b


def anadir_audio(linea, pista_id, ruta, inicio, duracion):
    p = pista(linea, pista_id)
    if p["tipo"] != "audio":
        raise ValueError("el sonido va en una pista de audio")
    duracion = max(float(duracion), 1.0)
    b = {"id": _id(linea), "tipo": "audio", "ruta": ruta, "inicio": 0.0, "duracion": duracion}
    b["inicio"] = hueco_libre(p, float(inicio), duracion)
    p["bloques"].append(b)
    _ordenar(p)
    return b


def _intensidad(v):
    return min(max(float(v), INTENSIDAD[0]), INTENSIDAD[1])


# --- editar bloques ------------------------------------------------------------------------------------------

def mover(linea, bloque_id, inicio, pista_id=None):
    """Mueve el bloque a ``inicio`` (y a otra pista del mismo tipo, si se da), al hueco libre más cercano."""
    p, b = bloque(linea, bloque_id)
    destino = p if pista_id is None else pista(linea, pista_id)
    if destino["tipo"] != b["tipo"]:
        destino = p
    b["inicio"] = hueco_libre(destino, float(inicio), b["duracion"], ignorar=b["id"])
    if destino is not p:
        p["bloques"].remove(b)
        destino["bloques"].append(b)
    _ordenar(destino)
    return b


def estirar(linea, bloque_id, borde, t):
    """Estira o comprime el bloque arrastrando su ``borde`` («inicio» o «fin») hasta el fotograma ``t``, sin pasar de
    sus vecinos de pista. Las entradas y salidas suaves se escalan con él (como al estirar un clip). El audio no se
    estira: su borde solo recorta."""
    p, b = bloque(linea, bloque_id)
    vecinos = [o for o in p["bloques"] if o["id"] != b["id"]]
    antes = max((fin(o) for o in vecinos if fin(o) <= b["inicio"] + 1e-9), default=-math.inf)
    despues = min((o["inicio"] for o in vecinos if o["inicio"] >= fin(b) - 1e-9), default=math.inf)
    viejo = b["duracion"]
    if borde == "inicio":
        final = fin(b)
        t = min(max(float(t), antes), final - DURACION_MINIMA)
        b["inicio"], b["duracion"] = t, final - t
    else:
        t = max(min(float(t), despues), b["inicio"] + DURACION_MINIMA)
        b["duracion"] = t - b["inicio"]
    if b["tipo"] == "expresion" and viejo > 0:
        k = b["duracion"] / viejo
        b["entrada"], b["salida"] = b["entrada"] * k, b["salida"] * k
        _ajustar_suaves(b)
    return b


def _ajustar_suaves(b):
    b["entrada"] = min(max(b["entrada"], 0.0), b["duracion"])
    b["salida"] = min(max(b["salida"], 0.0), b["duracion"] - b["entrada"])


def poner(linea, bloque_id, **cambios):
    """Cambia la intensidad, el espejo, la entrada o la salida de un bloque."""
    _, b = bloque(linea, bloque_id)
    for k, v in cambios.items():
        if k == "intensidad":
            b[k] = _intensidad(v)
        elif k == "espejo":
            b[k] = bool(v)
        elif k in ("entrada", "salida"):
            b[k] = float(v)
        else:
            raise KeyError(k)
    if b["tipo"] == "expresion":
        _ajustar_suaves(b)
    return b


def cortar(linea, bloque_id, t):
    """Corta el bloque en el fotograma ``t``: quedan dos (devuelve los dos). La primera mitad termina sin salida y la
    segunda empieza sin entrada, así que juntas se ven como antes."""
    p, b = bloque(linea, bloque_id)
    t = float(t)
    if not b["inicio"] + DURACION_MINIMA <= t <= fin(b) - DURACION_MINIMA:
        return None
    segundo = copy.deepcopy(b)
    segundo["id"] = _id(linea)
    segundo["inicio"], segundo["duracion"] = t, fin(b) - t
    b["duracion"] = t - b["inicio"]
    if b["tipo"] == "expresion":
        segundo["entrada"] = 0.0
        b["salida"] = 0.0
        _ajustar_suaves(b)
        _ajustar_suaves(segundo)
    p["bloques"].append(segundo)
    _ordenar(p)
    return b, segundo


def duplicar(linea, bloque_id):
    """Una copia del bloque justo después de él (o en el siguiente hueco)."""
    p, b = bloque(linea, bloque_id)
    nuevo = copy.deepcopy(b)
    nuevo["id"] = _id(linea)
    nuevo["inicio"] = hueco_libre(p, fin(b), b["duracion"])
    p["bloques"].append(nuevo)
    _ordenar(p)
    return nuevo


def borrar(linea, ids):
    """Borra los bloques (un id o varios)."""
    ids = {ids} if isinstance(ids, int) else set(ids)
    for p in linea["pistas"]:
        p["bloques"] = [b for b in p["bloques"] if b["id"] not in ids]


def rango(linea):
    """``(primer fotograma, último)`` con bloques, o None si no hay ninguno."""
    bloques = [b for p in linea["pistas"] for b in p["bloques"]]
    if not bloques:
        return None
    return min(b["inicio"] for b in bloques), max(fin(b) for b in bloques)


# --- parpadeo automático -------------------------------------------------------------------------------------

def parpadeos_automaticos(linea, pista_id, inicio, final, semilla=1, cada=PARPADEO_CADA):
    """Llena la pista de parpadeo de ``inicio`` a ``final`` con parpadeos a intervalos naturales (al azar entre
    ``cada`` segundos, a veces dos seguidos). Quita los que ya había en ese tramo. Devuelve los nuevos."""
    p = pista(linea, pista_id)
    if p["tipo"] != "parpadeo":
        raise ValueError("los parpadeos van en una pista de parpadeo")
    fps = linea["fps"]
    p["bloques"] = [b for b in p["bloques"] if fin(b) <= inicio or b["inicio"] >= final]
    azar = random.Random(semilla)
    dura = max(PARPADEO_DURA * fps, DURACION_MINIMA)
    t = inicio + azar.uniform(0.3, 1.0) * cada[0] * fps
    nuevos = []
    while t + dura <= final:
        if hueco_libre(p, t, dura) == t:
            nuevos.append(anadir_parpadeo(linea, pista_id, t, dura))
            if azar.random() < PARPADEO_DOBLE and t + 2.6 * dura <= final:
                t2 = t + 1.6 * dura
                if hueco_libre(p, t2, dura) == t2:
                    nuevos.append(anadir_parpadeo(linea, pista_id, t2, dura))
        t += azar.uniform(*cada) * fps
    return nuevos


# --- qué vale cada canal -------------------------------------------------------------------------------------

def _suave(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3.0 - 2.0 * x)


def envolvente(b, t, entrada=None):
    """Lo que pesa el bloque en ``t`` (0 fuera; sube en su entrada y baja en su salida). ``entrada`` cambia la suya
    (la de una transición)."""
    a, z = b["inicio"], fin(b)
    if t < a or t > z:
        return 0.0
    e = b.get("entrada", 0.0) if entrada is None else entrada
    s = b.get("salida", 0.0)
    w = 1.0
    if e > 1e-9:
        w = min(w, _suave((t - a) / e))
    if s > 1e-9:
        w = min(w, _suave((z - t) / s))
    return w


def parpadeo(b, t):
    """Cuánto cierra un bloque de parpadeo en ``t``: sube deprisa hasta cerrado y vuelve más despacio."""
    a, z = b["inicio"], fin(b)
    if t <= a or t >= z:
        return 0.0
    u = (t - a) / (z - a)
    if u < PARPADEO_CIERRA:
        v = _suave(u / PARPADEO_CIERRA)
    else:
        v = 1.0 - _suave((u - PARPADEO_CIERRA) / (1.0 - PARPADEO_CIERRA))
    return v * b.get("intensidad", 1.0)


def _zona_de(clave):
    return poses.zona(clave.split(".")[0])


def _mueve(p, b, clave):
    """¿El bloque ``b`` de la pista ``p`` mueve ese canal? Una pose fija toda su zona (lo que no nombra va al reposo),
    menos la cabeza, la mirada y la lengua, que solo se mueven si la pose las nombra."""
    if p["zona"] is not None and _zona_de(clave) != p["zona"]:
        return False
    if clave in _valores(b):
        return True
    return not poses.libre(clave.split(".")[0])


def _valores(b):
    v = b.get("_valores")
    if v is None:
        v = poses.espejar(b["valores"]) if b.get("espejo") else b["valores"]
        b["_valores"] = v
    return v


def _activas(linea):
    pistas = [p for p in linea["pistas"] if not p.get("silencio")]
    if any(p.get("solo") for p in pistas):
        pistas = [p for p in pistas if p.get("solo")]
    return pistas


def preparar(linea):
    """Lo que ``evaluar`` necesita de la línea, calculado una vez: los bloques de expresión y de parpadeo que suenan.
    Hay que volver a prepararla después de cambiarla."""
    for p in linea["pistas"]:
        for b in p["bloques"]:
            b.pop("_valores", None)
    expresiones, parpadeos = [], []
    for p in _activas(linea):
        if p["tipo"] == "expresion":
            expresiones.extend((p, b) for b in p["bloques"])
        elif p["tipo"] == "parpadeo":
            parpadeos.extend(p["bloques"])
    expresiones.sort(key=lambda pb: (pb[1]["inicio"], pb[1]["id"]))
    return {"expresiones": expresiones, "parpadeos": parpadeos}


def evaluar(linea, t, canales, defectos, limites=None, preparada=None):
    """``{canal: valor}`` en el fotograma ``t`` para los ``canales`` (``"control.canal"``) de ``defectos`` (su
    reposo). ``limites``: ``{canal: (mínimo, máximo)}`` para no pasarse con la intensidad."""
    prep = preparada or preparar(linea)
    activas = [(p, b) for p, b in prep["expresiones"] if b["inicio"] <= t <= fin(b)]
    salida = {}
    for clave in canales:
        reposo = defectos.get(clave, 0.0)
        mueven = [(p, b) for p, b in activas if _mueve(p, b, clave)]
        valor = reposo
        if mueven:
            pesos = []
            for i, (_, b) in enumerate(mueven):
                # transición: si empieza dentro de otro que mueve este canal, entra a lo largo del solape
                entrada = None
                for _, o in mueven[:i]:
                    if o["inicio"] < b["inicio"] < fin(o):
                        solape = min(fin(o), fin(b)) - b["inicio"]
                        if fin(o) < fin(b):
                            entrada = max(entrada or 0.0, solape, b.get("entrada", 0.0))
                pesos.append(envolvente(b, t, entrada))
            # cada uno cede lo que toman los que empiezan después que él
            for i in range(len(mueven)):
                w = pesos[i]
                for j in range(i + 1, len(mueven)):
                    w *= 1.0 - pesos[j]
                b = mueven[i][1]
                objetivo = _valores(b).get(clave, reposo)
                valor += w * b.get("intensidad", 1.0) * (objetivo - reposo)
        if clave in PARPADEO_CANALES and prep["parpadeos"]:
            cierre = max((parpadeo(b, t) for b in prep["parpadeos"]), default=0.0)
            valor = max(valor, reposo + cierre * (1.0 - reposo))
        if limites and clave in limites:
            mn, mx = limites[clave]
            valor = min(max(valor, mn), mx)
        salida[clave] = valor
    return salida


def canales_de(linea, bloque_id, canales):
    """De ``canales``, los que mueve el bloque (según su pista y su pose)."""
    p, b = bloque(linea, bloque_id)
    if b["tipo"] != "expresion":
        return []
    return [c for c in canales if _mueve(p, b, c)]


def _poner_valor(b, clave, valor):
    """Cambia el valor de un canal en la pose del bloque (si va en espejo, en el canal del otro lado)."""
    b["valores"].update(poses.espejar({clave: valor}) if b.get("espejo") else {clave: valor})
    b.pop("_valores", None)


def retocar(linea, bloque_id, t, deseados, defectos, umbral=0.05):
    """Retoca la pose del bloque para que en el fotograma ``t`` la cara dé ``deseados`` (``{canal: valor}``, lo que
    se ha movido con los tiradores). Tiene en cuenta cuánto pesa el bloque en ``t`` (entrada, salida, transiciones,
    intensidad): el valor de un canal es lineal en el de la pose, y la pendiente se mide. Si el bloque apenas pesa
    en ``t`` (menos de ``umbral``) no se toca ese canal. Devuelve los canales retocados."""
    p, b = bloque(linea, bloque_id)
    if b["tipo"] != "expresion":
        return []
    cambiados = []
    for clave, quiero in deseados.items():
        if not _mueve(p, b, clave):
            continue
        reposo = defectos.get(clave, 0.0)
        objetivo = _valores(b).get(clave, reposo)
        ahora = evaluar(linea, t, [clave], defectos)[clave]
        _poner_valor(b, clave, objetivo + 1.0)
        pendiente = evaluar(linea, t, [clave], defectos)[clave] - ahora
        if abs(pendiente) < umbral:
            _poner_valor(b, clave, objetivo)
            continue
        _poner_valor(b, clave, objetivo + (quiero - ahora) / pendiente)
        cambiados.append(clave)
    if cambiados:
        b["retocada"] = True
    return cambiados


def restaurar_pose(linea, bloque_id, valores):
    """Devuelve el bloque a la pose de la biblioteca (``valores``), quitando los retoques."""
    _, b = bloque(linea, bloque_id)
    b["valores"] = dict(valores)
    b.pop("_valores", None)
    b.pop("retocada", None)


def muestrear(linea, canales, defectos, limites=None, inicio=None, final=None, paso=1.0):
    """``{canal: [(fotograma, valor)...]}`` de cada fotograma, solo de los canales que se mueven en algún momento.
    Por defecto del primer bloque al último, con un fotograma de reposo a cada lado."""
    r = rango(linea)
    if r is None:
        return {}
    inicio = math.floor(r[0]) - 1 if inicio is None else inicio
    final = math.ceil(r[1]) + 1 if final is None else final
    prep = preparar(linea)
    tiempos = []
    t = float(inicio)
    while t <= final + 1e-9:
        tiempos.append(t)
        t += paso
    curvas = {k: [] for k in canales}
    for t in tiempos:
        for k, v in evaluar(linea, t, canales, defectos, limites, prep).items():
            curvas[k].append((t, v))
    return {k: c for k, c in curvas.items() if any(abs(v - defectos.get(k, 0.0)) > 1e-6 for _, v in c)}


def simplificar(curva, tolerancia=1e-3):
    """Quita los puntos que se pueden sacar interpolando en línea entre sus vecinos (con ``tolerancia``): las claves
    de «Crear animación»."""
    if len(curva) <= 2:
        return list(curva)
    salida = [curva[0]]
    for i in range(1, len(curva) - 1):
        (t0, v0), (t1, v1), (t2, v2) = salida[-1], curva[i], curva[i + 1]
        u = (t1 - t0) / (t2 - t0) if t2 != t0 else 0.0
        if abs(v0 + (v2 - v0) * u - v1) > tolerancia:
            salida.append(curva[i])
    salida.append(curva[-1])
    return salida


# --- guardar -------------------------------------------------------------------------------------------------

def a_texto(linea):
    limpia = copy.deepcopy(linea)
    for p in limpia["pistas"]:
        for b in p["bloques"]:
            b.pop("_valores", None)
    return json.dumps(limpia, ensure_ascii=False, sort_keys=True)


def de_texto(texto, fps=24.0):
    """La línea guardada en ``texto``; una nueva si está vacío o no se entiende."""
    try:
        linea = json.loads(texto) if texto else None
    except ValueError:
        linea = None
    if not isinstance(linea, dict) or not isinstance(linea.get("pistas"), list):
        return nueva(fps)
    linea.setdefault("version", VERSION)
    linea.setdefault("fps", float(fps))
    mayor = 0
    for p in linea["pistas"]:
        p.setdefault("silencio", False)
        p.setdefault("solo", False)
        p.setdefault("nombre", "")
        p.setdefault("zona", None)
        p.setdefault("bloques", [])
        mayor = max(mayor, p.get("id", 0), *(b.get("id", 0) for b in p["bloques"]))
    linea["siguiente"] = max(linea.get("siguiente", 1), mayor + 1)
    return linea
