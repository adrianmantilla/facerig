"""Accesorios: lo que va pegado a la cabeza sin ser una pieza ni una parte (pelo, cejas, pestañas, barba, unas gafas,
un sombrero, un cigarro...). Cuáles son lo decide ``deteccion.accesorios``; aquí, cómo siguen a la cara. No depende de
Maya (lo de Maya está en ``rig_maya``, sus skins).

- Rígidos y blandos (``rigido``): unas gafas, un sombrero o un cigarro no se doblan. Van enteros con un solo peso, el
  de la cabeza o el de la mandíbula, el que más pesa donde tocan la piel (``peso_rigido``). El pelo, las cejas, las
  pestañas o una barba copian los pesos de la piel trozo a trozo (``deteccion.pesos_accesorio``).

Las distancias van por el alto de la cabeza (``alto``), como las de ``deteccion.pesos_accesorio``.
"""

import math

from facerig import deteccion

# por el nombre (palabras enteras o su plural, como ``deteccion._es_palabra``); si dice las dos cosas, blando
BLANDOS = ("hair", "pelo", "cabello", "peinado", "flequillo", "fringe", "bangs", "coleta", "ponytail", "trenza",
           "braid", "beard", "barba", "bigote", "moustache", "mustache", "perilla", "goatee", "ceja", "brow",
           "eyebrow", "pestana", "lash", "eyelash")
RIGIDOS = ("gafas", "glasses", "eyeglasses", "sunglasses", "spectacles", "lente", "lens", "montura", "sombrero",
           "hat", "gorra", "gorro", "cap", "casco", "helmet", "visera", "visor", "cigarro", "cigarrillo", "cigar",
           "cigarette", "puro", "pipa", "pipe", "palillo", "toothpick", "lapiz", "pencil", "pendiente", "arete",
           "earring", "piercing", "auricular", "headphone", "headset", "corona", "crown", "diadema", "tiara",
           "monoculo", "monocle", "parche", "eyepatch", "collar", "necklace")

CERCA_BLANDO = 0.03         # sin nombre, blando si al menos PEGADO_BLANDO de sus vértices están a menos de esto de la
PEGADO_BLANDO = 0.25        # piel (o si tiene muchos trozos: pelo, pestañas); unas gafas o un cigarro, mucho menos
DELANTE_OJO = (0.3, 4.0)    # y rígido si está delante de un ojo, lejos de él (entre 1 + tanto y tantos radios de su
                            # centro hacia delante: unas lentes de prueba, a 1,68; un brillo, a menos de 1,2, es una
                            # parte del ojo; unas pestañas, a menos de 1,2): si lo tapa (el rayo hacia delante desde su
RODEA_OJO = (0.5, 2.5)      # centro lo cruza) o lo rodea (sus vértices a tantos radios del eje del ojo lo rodean sin
RODEA_HUECO = 45.0          # un hueco de más de tantos grados: una montura); una ceja no tapa la pupila ni lo rodea
PEGADO_PARPADO = 0.02       # un trozo sigue a un párpado solo si se acerca a la piel a menos de esto (las pestañas,
                            # pegadas al borde; unas gafas, a 0,04 o más, no)


def rigido(nombre, distancias, alto, n_trozos=1, delante_ojo=False):
    """¿Es rígido el accesorio ``nombre``? Por su nombre (BLANDOS o RIGIDOS; si dice las dos cosas, blando) o, sin él,
    por dónde está y cómo se apoya en la piel: lo que está delante de un ojo, lejos de él (``delante_ojo``, de
    ``delante_de_un_ojo``: unas lentes, una montura, una visera), es rígido; uno de muchos trozos (más de
    ``deteccion.MUCHOS_TROZOS``: pelo, pestañas) es blando, y si no, lo es si al menos PEGADO_BLANDO de sus vértices
    están a menos de CERCA_BLANDO·``alto`` de la piel (``distancias``, la de cada vértice): unas cejas o una barba van
    pegadas a ella; unas gafas, un sombrero o un cigarro solo la tocan en un sitio."""
    palabras = deteccion.palabras(nombre)
    if deteccion._es_palabra(palabras, BLANDOS):
        return False
    if deteccion._es_palabra(palabras, RIGIDOS) or delante_ojo:
        return True
    if n_trozos > deteccion.MUCHOS_TROZOS or not distancias:
        return False
    cerca = CERCA_BLANDO * alto
    return sum(1 for d in distancias if d <= cerca) < PEGADO_BLANDO * len(distancias)


def _hacia_delante(o, a, b, c):
    """Dónde cruza el rayo hacia delante (+Z) desde ``o`` el triángulo ``a b c``: lo que avanza (puede ser negativo:
    detrás), o None si pasa por fuera."""
    d = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
    if abs(d) <= 1e-12:  # el triángulo, de canto
        return None
    u = ((o[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (o[1] - a[1])) / d
    v = ((b[0] - a[0]) * (o[1] - a[1]) - (o[0] - a[0]) * (b[1] - a[1])) / d
    if u < 0.0 or v < 0.0 or u + v > 1.0:
        return None
    return a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2]) - o[2]


def _rodea(puntos, c, r, cerca, lejos):
    """¿Rodean el eje del ojo (centro ``c``, radio ``r``, mirando a +Z) los ``puntos`` que caen delante de él (entre
    ``cerca`` y ``lejos``) a RODEA_OJO radios de su eje, sin un hueco de más de RODEA_HUECO grados?"""
    angulos = []
    dentro, fuera = (RODEA_OJO[0] * r) ** 2, (RODEA_OJO[1] * r) ** 2
    for p in puntos:
        if cerca <= p[2] - c[2] <= lejos:
            dx, dy = p[0] - c[0], p[1] - c[1]
            if dentro <= dx * dx + dy * dy <= fuera:
                angulos.append(math.degrees(math.atan2(dy, dx)) % 360.0)
    if len(angulos) < 3:
        return False
    angulos.sort()
    huecos = [b - a for a, b in zip(angulos, angulos[1:])] + [angulos[0] + 360.0 - angulos[-1]]
    return max(huecos) <= RODEA_HUECO


def delante_de_un_ojo(puntos, caras, ojos):
    """¿Está una malla (``puntos`` del mundo y ``caras``) delante de algún ojo, lejos de él? ``ojos``: ``[(centro,
    radio)]``. Lo tapa (el rayo hacia delante desde su centro cruza alguna de sus caras entre 1 + DELANTE_OJO[0] y
    DELANTE_OJO[1] radios: unas lentes, un monóculo, una visera) o lo rodea a esa distancia (``_rodea``: una montura).
    Lo pegado al ojo (un brillo, una capa de sombra, unas pestañas) queda más cerca, y una ceja no lo tapa ni lo
    rodea."""
    for c, r in ojos:
        cerca, lejos = (1.0 + DELANTE_OJO[0]) * r, DELANTE_OJO[1] * r
        if _rodea(puntos, c, r, cerca, lejos):
            return True
        for cara in caras:
            if len(cara) < 3:
                continue
            xs = [puntos[v][0] for v in cara]
            ys = [puntos[v][1] for v in cara]
            if not (min(xs) <= c[0] <= max(xs) and min(ys) <= c[1] <= max(ys)):
                continue
            for k in range(1, len(cara) - 1):
                t = _hacia_delante(c, puntos[cara[0]], puntos[cara[k]], puntos[cara[k + 1]])
                if t is not None and cerca <= t <= lejos:
                    return True
    return False


def peso_rigido(cercanos, pesos, influencias, distancias, banda, principal):
    """Los pesos de un accesorio rígido: uno solo para toda la malla, la influencia de ``influencias`` (la cabeza y la
    mandíbula) que más pesa en su raíz, lo que toca la piel (sus vértices a menos de ``banda`` más lejos que el más
    pegado). ``cercanos`` y ``pesos`` como en ``deteccion.pesos_accesorio``; si empatan, ``principal``. Unas gafas
    van enteras con la cabeza, aunque pasen junto a los párpados; un cigarro, con la cabeza o con la mandíbula, sin
    partirse al abrir la boca. Devuelve ``{influencia: [peso por vértice]}`` como ``deteccion.pesos_accesorio``
    (``principal`` siempre, aunque sea a 0)."""
    usadas = [inf for inf in influencias if inf in pesos]
    total = {}
    if usadas and distancias:
        tope = min(distancias) + banda
        for (vertices, baricentricas), d in zip(cercanos, distancias):
            if d <= tope:
                for inf, w in deteccion._copiar_pesos(vertices, baricentricas, pesos, usadas, principal).items():
                    total[inf] = total.get(inf, 0.0) + w
    gana = principal
    for inf in usadas:
        if total.get(inf, 0.0) > total.get(gana, 0.0) + 1e-9:
            gana = inf
    n = len(cercanos)
    salida = {principal: [1.0 if gana == principal else 0.0] * n}
    if gana != principal:
        salida[gana] = [1.0] * n
    return salida
