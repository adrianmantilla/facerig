"""Dibuja la cabeza (en reposo o en una pose) en imágenes PNG, sin la interfaz de Maya (herramienta de desarrollo).

Sirve para MIRAR una cabeza y su rig cuando solo hay mayapy: las guías, la boca abierta con la malla en alambre, los
pesos de un joint como mapa de calor, las caras que se dan la vuelta en una pose... Es un pintor por software con
numpy (z-buffer, luz desde la cámara, sin texturas): cada pieza con un color fijo para que se lea bien.

Desde la terminal (no guarda ni toca la escena; un .fbx se importa en una escena nueva):

    /Applications/Autodesk/maya2027/Maya.app/Contents/bin/mayapy -u herramientas/render_cara.py escena.mb carpeta \\
        [--vistas frente,tres_cuartos_L,perfil_L,abajo] [--pose alegria[,sorpresa...]]
        [--valores '{"C_mandibula_CTRL.translateY": -1}'] [--nombre etiqueta] [--guias] [--peso C_mandibula_jnt[,...]]
        [--alambre] [--encuadre cara|boca|ojo_L|ojo_R|cuello|=x,y,z,lado] [--tam 900] [--hoja] [--sin-otras]
        [--sin-interior]

Escribe ``<escena>_<pose>[_guias][_alambre][_<encuadre>][_sin_...]_<vista>.png`` (``<pose>``: «reposo», la pose,
la etiqueta de --nombre o «valores»; los pesos salen como ``peso_<joint>``) y, con --hoja, una hoja de contactos con
todas. Con una pose, las caras de la piel que se dan la vuelta respecto al reposo salen en magenta (y se cuentan).
Sin rig se ignoran --pose y --peso. Con --encuadre escribe el encuadre en números («--encuadre=x,y,z,lado»), que
sirve para ver lo mismo en la escena original sin rig (que no tiene guías). Termina con «RESULTADO: OK» o, si una
pose o un joint no existen (lo demás se dibuja igual), con «RESULTADO: FALLO» y código de salida 1.

Desde otro script (el núcleo es numpy puro y no necesita Maya; el texto usa Qt si lo hay):

    import render_cara
    img = render_cara.dibujar([{"puntos": pts, "caras": caras, "color": (0.9, 0.7, 0.6)}], vista="perfil_L")
    render_cara.guardar_png(img, "/ruta/cara.png")
    render_cara.hoja([("reposo", img), ("abierta", img2)], 2, "/ruta/hoja.png")

y, dentro de Maya (o de un mayapy con la escena abierta): ``piezas_escena()``, ``guias_escena()``, ``poner_pose()``
y ``pesos_de()`` preparan lo que necesita ``dibujar``.

Vistas (ortográficas; como en FaceRig: Y arriba, la cara mira a +Z y la izquierda del personaje es +X):
    frente          cámara en +Z mirando a -Z, como la «front» de Maya: la izquierda del personaje (L_, +X) sale a la
                    DERECHA de la imagen, como al mirarle a la cara.
    tres_cuartos_L  cámara girada 45° hacia la izquierda del personaje: se ve su mejilla y su oreja izquierdas y la
                    nariz apunta a la izquierda de la imagen (como en perfil_L). tres_cuartos_R, igual al revés.
    perfil_L        cámara en +X (a la izquierda del personaje) mirando a -X: perfil izquierdo, la nariz apunta a la
                    IZQUIERDA de la imagen. perfil_R, cámara en -X: la nariz apunta a la derecha.
    abajo           desde delante y 50° por debajo: bajo la barbilla y el cuello. arriba: desde delante y 55° por
                    encima.
También vale ``(azimut, elevacion)`` en grados (azimut desde +Z hacia +X, elevación positiva desde arriba).
"""

import argparse
import json
import math
import os
import re
import struct
import sys
import tempfile
import time
import unicodedata
import zlib

import numpy as np

try:
    sys.stdout.reconfigure(line_buffering=True)
except AttributeError:
    pass

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.join(RAIZ, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(RAIZ, "scripts"))

# --- colores (r, g, b de 0 a 1) ----------------------------------------------------------------------------------

FONDO = (0.25, 0.26, 0.29)
PIEL = (0.90, 0.73, 0.63)
BLANCO_OJO = (0.95, 0.94, 0.91)
IRIS = (0.27, 0.52, 0.64)
PUPILA = (0.05, 0.05, 0.07)
DIENTES = (0.95, 0.91, 0.77)
LENGUA = (0.88, 0.44, 0.52)
BOCA_DENTRO = (0.47, 0.12, 0.14)   # caras del saco de la boca (interior_boca_SET)
CUENCA = (0.45, 0.29, 0.27)        # caras que cierran las cuencas por detrás de los párpados (interior_ojos_SET)
OTRAS = (0.62, 0.63, 0.66)         # mallas que no son piezas de FaceRig (pelo, cuerpo...)
VUELTA = (1.0, 0.0, 0.85)          # caras dadas la vuelta en una pose (magenta)
SIN_VALOR = (0.66, 0.66, 0.68)     # vértices con valor NaN en un mapa de calor
COLOR_LADO = {"L": (0.30, 0.62, 1.0), "R": (1.0, 0.40, 0.36), "C": (1.0, 0.78, 0.25)}  # como los controles

# azimut (grados desde +Z hacia +X: la cámara se va a la izquierda del personaje) y elevación (+ desde arriba)
VISTAS = {"frente": (0.0, 0.0), "tres_cuartos_L": (45.0, 0.0), "tres_cuartos_R": (-45.0, 0.0),
          "perfil_L": (90.0, 0.0), "perfil_R": (-90.0, 0.0), "abajo": (0.0, -50.0), "arriba": (0.0, 55.0)}
ENCUADRES = ("cara", "boca", "ojo_L", "ojo_R", "cuello")
MARGEN = 0.08         # aire alrededor al encuadrar todo (por lado, en fracción del tamaño)

# luz: un poco de ambiente, una principal desde arriba a la izquierda de la cámara y otra desde la propia cámara;
# con las dos caras iluminadas (la normal se gira hacia la cámara), así una normal al revés no sale negra
AMBIENTE, DIFUSA, FRONTAL = 0.30, 0.50, 0.28

# escalas de color (tramos lineales): secuencial tipo «turbo» (azul → cian → verde → amarillo → rojo, como al pintar
# pesos; el azul del principio, claro para que no parezca sombra) y divergente azul-blanco-rojo (Moreland) con el
# cero en blanco
_SECUENCIAL = np.array([
    (0.20, 0.22, 0.66), (0.24, 0.40, 0.90), (0.16, 0.60, 0.98), (0.10, 0.82, 0.83), (0.25, 0.96, 0.55),
    (0.58, 0.99, 0.24), (0.86, 0.89, 0.21), (0.99, 0.70, 0.20), (0.96, 0.43, 0.10), (0.80, 0.18, 0.03),
    (0.52, 0.03, 0.02)])
_DIVERGENTE = np.array([
    (0.23, 0.30, 0.75), (0.36, 0.48, 0.89), (0.55, 0.69, 0.99), (0.73, 0.83, 0.96), (0.94, 0.94, 0.94),
    (0.96, 0.77, 0.68), (0.96, 0.60, 0.48), (0.87, 0.39, 0.30), (0.71, 0.02, 0.15)])

_LOTE = 1500000       # candidatos (píxel, triángulo) por lote al rasterizar: limita la memoria
_EPS = 2e-5           # holgura de las baricéntricas (sin grietas entre triángulos vecinos)


# --- cámara y encuadre -------------------------------------------------------------------------------------------

def camara(vista):
    """``(derecha, arriba, adelante)`` de la cámara ortográfica de ``vista`` (nombre de ``VISTAS`` o
    ``(azimut, elevacion)`` en grados). «adelante» va de la cámara hacia la cabeza."""
    if isinstance(vista, str):
        if vista not in VISTAS:
            raise ValueError("Vista desconocida: {} (hay {})".format(vista, ", ".join(VISTAS)))
        az, el = VISTAS[vista]
    else:
        az, el = float(vista[0]), float(vista[1])
    a, e = math.radians(az), math.radians(el)
    atras = np.array([math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)])
    adelante = -atras
    derecha = np.cross(adelante, (0.0, 1.0, 0.0))
    if np.linalg.norm(derecha) < 1e-6:  # justo desde arriba o desde abajo
        derecha = np.array([math.cos(a), 0.0, -math.sin(a)])
    derecha /= np.linalg.norm(derecha)
    arriba = np.cross(derecha, adelante)
    return derecha, arriba, adelante


def _lista_puntos(puntos):
    """``puntos`` como lista de ``(posicion, etiqueta, color, radio)``: acepta un dict ``{etiqueta: posicion}`` y
    tuplas sin color o sin radio (en píxeles; sin él, el de las guías). Sin color, el del lado por el prefijo (L_
    azul, R_ rojo, C_ ámbar)."""
    if not puntos:
        return []
    if isinstance(puntos, dict):
        puntos = [(p, k) for k, p in sorted(puntos.items())]
    salida = []
    for item in puntos:
        pos, etiqueta = item[0], (item[1] if len(item) > 1 else "")
        color = item[2] if len(item) > 2 and item[2] is not None else COLOR_LADO.get(str(etiqueta)[:1],
                                                                                    COLOR_LADO["C"])
        radio = float(item[3]) if len(item) > 3 and item[3] else None
        salida.append((np.asarray(pos, float).reshape(3), str(etiqueta or ""), tuple(color), radio))
    return salida


def _encuadre_guias(nombre, guias):
    """``(centro, tamano)`` de un encuadre con nombre a partir de las guías, o None si faltan las que hacen falta."""
    g = {k: np.asarray(v, float) for k, v in guias.items()}
    necesarias = ("L_ojo", "C_labio_sup", "C_labio_inf", "L_comisura")
    if any(k not in g for k in necesarias):
        return None
    boca = (g["C_labio_sup"] + g["C_labio_inf"]) / 2.0
    D = max(g["L_ojo"][1] - boca[1], 1e-6)
    ancho_boca = 2.0 * abs(g["L_comisura"][0])
    menton = g.get("C_menton", boca - np.array([0.0, 0.6 * D, 0.0]))
    if nombre == "cara":
        arriba, abajo = g["L_ojo"][1] + 1.15 * D, menton[1] - 0.3 * D
        centro = np.array([0.0, (arriba + abajo) / 2.0, boca[2]])
        return centro, 1.1 * (arriba - abajo)
    if nombre == "boca":
        centro = np.array([0.0, boca[1] - 0.18 * D, boca[2]])
        return centro, max(2.3 * ancho_boca, 1.7 * D)
    if nombre in ("ojo_L", "ojo_R"):
        ojo = g.get(nombre[-1] + "_ojo", g["L_ojo"] * np.array([1.0 if nombre[-1] == "L" else -1.0, 1.0, 1.0]))
        return ojo + np.array([0.0, 0.1 * D, 0.0]), 1.15 * D
    if nombre == "cuello":
        cuello = g.get("C_cuello", menton - np.array([0.0, 0.6 * D, 0.6 * D]))
        centro = (menton + cuello) / 2.0 - np.array([0.0, 0.25 * D, 0.0])
        return centro, 2.6 * D
    raise ValueError("Encuadre desconocido: {} (hay {})".format(nombre, ", ".join(ENCUADRES)))


def encuadre_de(piezas, vista="frente", encuadre=None, puntos=None):
    """``(centro, tamano)`` que usa ``dibujar``: ``tamano`` es lo que mide (en unidades de la escena) el lado de la
    imagen y ``centro`` el punto que queda en medio. ``encuadre`` None encuadra todas las piezas (menos las que traen
    ``"encuadre": False``); un nombre de ``ENCUADRES`` usa las guías de ``puntos``. Sirve para encuadrar en reposo y
    usar lo mismo con la cara en una pose (así las imágenes se pueden comparar)."""
    if encuadre is not None and not isinstance(encuadre, str):
        centro, tamano = encuadre
        return np.asarray(centro, float).reshape(3), float(tamano)
    if isinstance(encuadre, str) and encuadre not in ("todo", "cabeza"):
        guias = {e: p for p, e, _, _ in _lista_puntos(puntos)}
        r = _encuadre_guias(encuadre, guias)
        if r is not None:
            return r
        print("render_cara: sin guías para encuadrar «{}»; se encuadra todo.".format(encuadre))
    derecha, arriba, _ = camara(vista)
    usadas = [p for p in piezas if p.get("encuadre", True)] or list(piezas)
    sx, sy = [], []
    for p in usadas:
        pts = np.asarray(p["puntos"], float).reshape(-1, 3)
        _, indices = _caras_planas(p["caras"])
        if not len(indices):
            continue
        pts = pts[np.unique(indices)]
        pts = pts[np.all(np.isfinite(pts), axis=1)]
        sx.append(pts @ derecha)
        sy.append(pts @ arriba)
    if not sx:
        return np.zeros(3), 1.0
    sx, sy = np.concatenate(sx), np.concatenate(sy)
    cx, cy = (sx.min() + sx.max()) / 2.0, (sy.min() + sy.max()) / 2.0
    tamano = max(sx.max() - sx.min(), sy.max() - sy.min(), 1e-6) * (1.0 + 2.0 * MARGEN)
    return cx * derecha + cy * arriba, float(tamano)


# --- mallas ------------------------------------------------------------------------------------------------------

def _caras_planas(caras):
    """``(cuentas, indices)`` de una lista de polígonos (o de un array (F, k))."""
    if isinstance(caras, np.ndarray) and caras.ndim == 2:
        return np.full(len(caras), caras.shape[1], np.int64), caras.astype(np.int64).ravel()
    cuentas = np.fromiter((len(c) for c in caras), np.int64, count=len(caras))
    indices = np.fromiter((v for c in caras for v in c), np.int64, count=int(cuentas.sum()))
    return cuentas, indices


def _triangular(cuentas, indices):
    """Triángulos en abanico: ``(tris (T, 3), cara de cada triángulo (T,))``."""
    inicio = np.cumsum(cuentas) - cuentas
    n_tri = np.maximum(cuentas - 2, 0)
    cara = np.repeat(np.arange(len(cuentas)), n_tri)
    k = np.arange(len(cara)) - np.repeat(np.cumsum(n_tri) - n_tri, n_tri)
    base = inicio[cara]
    return np.stack([indices[base], indices[base + 1 + k], indices[base + 2 + k]], axis=1), cara


def _aristas(cuentas, indices):
    """Aristas sin repetir del contorno de cada polígono (no las diagonales de los triángulos): (E, 2)."""
    inicio = np.cumsum(cuentas) - cuentas
    cara = np.repeat(np.arange(len(cuentas)), cuentas)
    pos = np.arange(len(indices))
    sig = pos + 1
    ultimo = pos == inicio[cara] + cuentas[cara] - 1
    sig[ultimo] = inicio[cara][ultimo]
    a, b = indices[pos], indices[sig]
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    n = int(hi.max()) + 1 if len(hi) else 1
    clave = np.unique(lo * n + hi)
    return np.stack([clave // n, clave % n], axis=1)


def normales_caras(puntos, caras):
    """Normal (sin normalizar, de Newell) de cada polígono: (F, 3)."""
    pts = np.asarray(puntos, float).reshape(-1, 3)
    cuentas, indices = _caras_planas(caras)
    inicio = np.cumsum(cuentas) - cuentas
    cara = np.repeat(np.arange(len(cuentas)), cuentas)
    pos = np.arange(len(indices))
    sig = pos + 1
    ultimo = pos == inicio[cara] + cuentas[cara] - 1
    sig[ultimo] = inicio[cara][ultimo]
    p, q = pts[indices[pos]], pts[indices[sig]]
    n = np.zeros((len(cuentas), 3))
    n[:, 0] = np.bincount(cara, (p[:, 1] - q[:, 1]) * (p[:, 2] + q[:, 2]), len(cuentas))
    n[:, 1] = np.bincount(cara, (p[:, 2] - q[:, 2]) * (p[:, 0] + q[:, 0]), len(cuentas))
    n[:, 2] = np.bincount(cara, (p[:, 0] - q[:, 0]) * (p[:, 1] + q[:, 1]), len(cuentas))
    return n


def caras_dadas_la_vuelta(antes, despues, caras):
    """Máscara (F,) de los polígonos cuya normal se da la vuelta (coseno < 0) de ``antes`` a ``despues``: la misma
    medida que ``prueba_cabezas.caras_al_reves``."""
    a, b = normales_caras(antes, caras), normales_caras(despues, caras)
    la, lb = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
    ok = (la > 1e-12) & (lb > 1e-12)
    cos = np.einsum("ij,ij->i", a, b) / np.where(ok, la * lb, 1.0)
    return ok & (cos < 0.0)


def _normales(puntos, tris):
    """Normales unitarias de los triángulos y de los vértices (media pesada por el área)."""
    a, b, c = puntos[tris[:, 0]], puntos[tris[:, 1]], puntos[tris[:, 2]]
    nt = np.cross(b - a, c - a)
    nv = np.zeros_like(puntos)
    if len(tris):
        for k in range(3):
            nv[:, k] = np.bincount(tris.ravel(), np.repeat(nt[:, k], 3), len(puntos))
    largo = np.linalg.norm(nt, axis=1, keepdims=True)
    nt = nt / np.where(largo > 1e-30, largo, 1.0)
    largo = np.linalg.norm(nv, axis=1, keepdims=True)
    return nt, nv / np.where(largo > 1e-30, largo, 1.0), largo[:, 0] > 1e-30


class _Juntas(object):
    """Todas las piezas en arrays: puntos, triángulos, color por triángulo, valores por vértice y aristas."""

    def __init__(self, piezas, alambre):
        puntos, tris, color, cara, pieza, aristas, valores, con_valores = [], [], [], [], [], [], [], []
        zonas_v, self.zonas = [], {}
        base = 0
        for k, p in enumerate(piezas):
            pts = np.asarray(p["puntos"], float).reshape(-1, 3)
            cuentas, indices = _caras_planas(p["caras"])
            t, c = _triangular(cuentas, indices)
            puntos.append(pts)
            tris.append(t + base)
            cara.append(c)
            pieza.append(np.full(len(t), k, np.int64))
            propio = np.asarray(p.get("color") or PIEL, float).reshape(3)
            if p.get("caras_color") is not None:
                lista = [propio if col is None else col for col in p["caras_color"]]
                por_cara = np.asarray(lista, float).reshape(-1, 3)
                if len(por_cara) < len(cuentas):  # menos colores que caras: el resto, el de la pieza
                    por_cara = np.vstack([por_cara, np.tile(propio, (len(cuentas) - len(por_cara), 1))])
                color.append(por_cara[c])
            else:
                color.append(np.tile(propio, (len(t), 1)))
            if p.get("valores") is not None:
                v = np.asarray(p["valores"], float).reshape(-1)
                if len(v) != len(pts):
                    raise ValueError("«valores» de la pieza {} tiene {} números y {} puntos".format(k, len(v),
                                                                                              len(pts)))
                valores.append(v)
                con_valores.append(np.ones(len(t), bool))
            else:
                valores.append(np.full(len(pts), np.nan))
                con_valores.append(np.zeros(len(t), bool))
            if p.get("zonas") is not None:
                v, tabla = p["zonas"]
                v = np.asarray(v, float).reshape(-1)
                if len(v) != len(pts):
                    raise ValueError("«zonas» de la pieza {} tiene {} números y {} puntos".format(k, len(v), len(pts)))
                zonas_v.append(v)
                self.zonas[k] = sorted((float(u), tuple(float(x) for x in col)) for u, col in tabla)
            else:
                zonas_v.append(np.full(len(pts), np.nan))
            if p.get("alambre", alambre) and len(cuentas):
                aristas.append(_aristas(cuentas, indices) + base)
            base += len(pts)
        self.puntos = np.concatenate(puntos) if puntos else np.zeros((0, 3))
        self.tris = np.concatenate(tris) if tris else np.zeros((0, 3), np.int64)
        self.color = np.concatenate(color) if color else np.zeros((0, 3))
        self.cara = np.concatenate(cara) if cara else np.zeros(0, np.int64)
        self.pieza = np.concatenate(pieza) if pieza else np.zeros(0, np.int64)
        self.valores = np.concatenate(valores) if valores else np.zeros(0)
        self.con_valores = np.concatenate(con_valores) if con_valores else np.zeros(0, bool)
        self.zonas_v = np.concatenate(zonas_v) if zonas_v else np.zeros(0)
        self.aristas = np.concatenate(aristas) if aristas else np.zeros((0, 2), np.int64)
        malos = ~np.all(np.isfinite(self.puntos), axis=1)
        if malos.any():  # un punto roto no puede tumbar el dibujo: sus triángulos fuera
            fuera = malos[self.tris].any(axis=1)
            self.tris, self.color, self.cara = self.tris[~fuera], self.color[~fuera], self.cara[~fuera]
            self.pieza, self.con_valores = self.pieza[~fuera], self.con_valores[~fuera]
            self.puntos = np.where(malos[:, None], 0.0, self.puntos)
            if len(self.aristas):
                self.aristas = self.aristas[~malos[self.aristas].any(axis=1)]
        self.normal_tri, self.normal_vert, self.normal_ok = _normales(self.puntos, self.tris)


# --- rasterizar --------------------------------------------------------------------------------------------------

def _rasterizar(sx, sy, sz, tris, ancho, alto):
    """Z-buffer de los triángulos en pantalla (``sx``, ``sy`` en píxeles con y hacia abajo; ``sz`` profundidad, más
    lejos cuanto mayor). Devuelve, por píxel: profundidad (inf si no hay nada), triángulo visible (-1) y sus
    baricéntricas de los vértices 1 y 2.

    Los triángulos van por lotes según el tamaño de su caja en pantalla (potencias de dos): en cada lote se prueban
    a la vez todos los píxeles de las cajas, sin bucles por píxel en Python."""
    n_pix = ancho * alto
    prof = np.full(n_pix, np.inf, np.float32)
    quien = np.full(n_pix, -1, np.int64)
    bar1 = np.zeros(n_pix, np.float32)
    bar2 = np.zeros(n_pix, np.float32)
    if not len(tris):
        return prof, quien, bar1, bar2
    x0, x1, x2 = sx[tris[:, 0]], sx[tris[:, 1]], sx[tris[:, 2]]
    y0, y1, y2 = sy[tris[:, 0]], sy[tris[:, 1]], sy[tris[:, 2]]
    z0, z1, z2 = sz[tris[:, 0]], sz[tris[:, 1]], sz[tris[:, 2]]
    area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
    # píxeles cuyo centro (i + 0.5) puede caer dentro
    i0 = np.maximum(np.ceil(np.minimum(np.minimum(x0, x1), x2) - 0.5), 0)
    i1 = np.minimum(np.floor(np.maximum(np.maximum(x0, x1), x2) - 0.5), ancho - 1)
    j0 = np.maximum(np.ceil(np.minimum(np.minimum(y0, y1), y2) - 0.5), 0)
    j1 = np.minimum(np.floor(np.maximum(np.maximum(y0, y1), y2) - 0.5), alto - 1)
    ok = np.isfinite(area) & (np.abs(area) > 1e-12) & (i1 >= i0) & (j1 >= j0)
    ids = np.flatnonzero(ok)
    if not len(ids):
        return prof, quien, bar1, bar2
    i0, j0 = i0[ids].astype(np.int64), j0[ids].astype(np.int64)
    bw, bh = i1[ids].astype(np.int64) - i0 + 1, j1[ids].astype(np.int64) - j0 + 1
    cw = np.left_shift(1, np.ceil(np.log2(bw)).astype(np.int64))
    ch = np.left_shift(1, np.ceil(np.log2(bh)).astype(np.int64))
    clase = cw * (1 << 20) + ch
    orden = np.argsort(clase, kind="stable")
    clase = clase[orden]
    cortes = np.flatnonzero(np.diff(clase)) + 1
    for grupo in np.split(orden, cortes):
        w, h = int(cw[grupo[0]]), int(ch[grupo[0]])
        por_lote = max(1, _LOTE // (w * h))
        ox = np.arange(w, dtype=np.float32)[None, None, :]
        oy = np.arange(h, dtype=np.float32)[None, :, None]
        for inicio in range(0, len(grupo), por_lote):
            s = grupo[inicio:inicio + por_lote]
            t = ids[s]
            inv = 1.0 / area[t]
            ax, ay = (y2[t] - y0[t]) * inv, -(x2[t] - x0[t]) * inv     # d(b1)/dx, d(b1)/dy
            bx, by = -(y1[t] - y0[t]) * inv, (x1[t] - x0[t]) * inv     # d(b2)/dx, d(b2)/dy
            cx, cy = i0[s] + 0.5 - x0[t], j0[s] + 0.5 - y0[t]
            a0 = (ax * cx + ay * cy).astype(np.float32)[:, None, None]
            b0 = (bx * cx + by * cy).astype(np.float32)[:, None, None]
            ax, ay = ax.astype(np.float32)[:, None, None], ay.astype(np.float32)[:, None, None]
            bx, by = bx.astype(np.float32)[:, None, None], by.astype(np.float32)[:, None, None]
            b1 = a0 + ax * ox + ay * oy
            b2 = b0 + bx * ox + by * oy
            dentro = (b1 >= -_EPS) & (b2 >= -_EPS) & (b1 + b2 <= 1.0 + _EPS)
            if w > 1:
                dentro &= ox < bw[s][:, None, None]
            if h > 1:
                dentro &= oy < bh[s][:, None, None]
            k = np.flatnonzero(dentro)
            if not len(k):
                continue
            tl = k // (w * h)
            resto = k - tl * (w * h)
            fila = resto // w
            pix = (j0[s][tl] + fila) * ancho + i0[s][tl] + (resto - fila * w)
            c1, c2 = b1.reshape(-1)[k], b2.reshape(-1)[k]
            tt = t[tl]
            z = (z0[tt] + c1 * (z1[tt] - z0[tt]) + c2 * (z2[tt] - z0[tt])).astype(np.float32)
            np.minimum.at(prof, pix, z)
            gana = z <= prof[pix]
            pix = pix[gana]
            quien[pix] = tt[gana]
            bar1[pix] = c1[gana]
            bar2[pix] = c2[gana]
    return prof, quien, bar1, bar2


def _muestras_aristas(sx, sy, sz, aristas, ancho, alto):
    """Píxeles (índice), profundidad y largo en píxeles de la arista de cada muestra de las aristas en pantalla."""
    if not len(aristas):
        return np.zeros(0, np.int64), np.zeros(0), np.zeros(0)
    a, b = aristas[:, 0], aristas[:, 1]
    dx, dy, dz = sx[b] - sx[a], sy[b] - sy[a], sz[b] - sz[a]
    largo = np.maximum(np.abs(dx), np.abs(dy))
    fuera = ((np.maximum(sx[a], sx[b]) < 0) | (np.minimum(sx[a], sx[b]) > ancho)
             | (np.maximum(sy[a], sy[b]) < 0) | (np.minimum(sy[a], sy[b]) > alto))
    n = np.where(fuera, 0, np.minimum(np.ceil(largo).astype(np.int64) + 1, 4 * (ancho + alto)))
    e = np.repeat(np.arange(len(aristas)), n)
    k = np.arange(len(e)) - np.repeat(np.cumsum(n) - n, n)
    t = k / np.maximum(n[e] - 1, 1)
    x = sx[a][e] + t * dx[e]
    y = sy[a][e] + t * dy[e]
    z = sz[a][e] + t * dz[e]
    xi, yi = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    ok = (xi >= 0) & (xi < ancho) & (yi >= 0) & (yi < alto)
    return (yi * ancho + xi)[ok], z[ok], largo[e][ok]


# --- color -------------------------------------------------------------------------------------------------------

def _rampa(t, tabla):
    t = np.clip(np.nan_to_num(t, nan=0.0), 0.0, 1.0) * (len(tabla) - 1)
    i = np.minimum(t.astype(np.int64), len(tabla) - 2)
    f = (t - i)[..., None]
    return tabla[i] * (1.0 - f) + tabla[i + 1] * f


def _rango(valores, rango):
    """``(lo, hi, divergente)``: con valores negativos y positivos, divergente con el cero en medio."""
    if rango is not None:
        lo, hi = float(rango[0]), float(rango[1])
    else:
        finitos = valores[np.isfinite(valores)]
        lo, hi = (float(finitos.min()), float(finitos.max())) if len(finitos) else (0.0, 1.0)
    if hi <= lo:
        hi = lo + 1e-6
    return lo, hi, lo < 0.0 < hi


def color_de_valores(v, lo, hi, divergente):
    """Colores (…, 3) de los valores ``v`` con la escala que usa ``dibujar`` (NaN en gris)."""
    v = np.asarray(v, float)
    if divergente:
        m = max(-lo, hi)
        col = _rampa(0.5 + 0.5 * v / m, _DIVERGENTE)
    else:
        col = _rampa((v - lo) / (hi - lo), _SECUENCIAL)
    return np.where(np.isfinite(v)[..., None], col, SIN_VALOR)


def _numero(v):
    if v == 0:
        return "0"
    a = abs(v)
    if a >= 100:
        return "{:.0f}".format(v)
    if a >= 1:
        return "{:.2f}".format(v).rstrip("0").rstrip(".")
    return "{:.3f}".format(v).rstrip("0").rstrip(".") if a >= 0.001 else "{:.1e}".format(v)


# --- texto y dibujos encima (Qt, o un tipo de letra de píxeles si no hay Qt) ------------------------------------

_QT = None          # QtGui si se puede dibujar texto con Qt; False si no
_APP = None         # la QGuiApplication que se crea aquí (si no había ninguna)


def _qt():
    """QtGui si Qt puede dibujar texto. En mayapy, ``maya.standalone`` ya crea una QGuiApplication (antes o después
    de llamar aquí, da igual); en un Python suelto se crea una sin pantalla (QT_QPA_PLATFORM=offscreen). Si ya hay
    una QCoreApplication (sin interfaz) no se pueden usar tipos de letra: None, y se usa el de píxeles."""
    global _QT, _APP
    if _QT is not None:
        return _QT or None
    _QT = False
    try:
        from PySide6 import QtCore, QtGui
    except ImportError:
        try:
            from PySide2 import QtCore, QtGui
        except ImportError:
            return None
    try:
        app = QtCore.QCoreApplication.instance()
        if app is None:
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
            argv = [sys.argv[0] if sys.argv and sys.argv[0] else "render_cara"]
            try:  # QApplication (y no solo QGuiApplication): así quien venga después aún puede crear ventanas
                from PySide6 import QtWidgets
            except ImportError:
                QtWidgets = None
            _APP = QtWidgets.QApplication(argv) if QtWidgets is not None else QtGui.QGuiApplication(argv)
        elif not isinstance(app, QtGui.QGuiApplication):
            return None
    except Exception:  # noqa: BLE001 - sin Qt se dibuja igual, con el tipo de letra de píxeles
        return None
    _QT = QtGui
    _QT.QtCore = QtCore  # QPointF, QRectF y Qt están en QtCore
    return QtGui


def _formato_rgba(QtGui):
    try:
        return QtGui.QImage.Format.Format_RGBA8888
    except AttributeError:
        return QtGui.QImage.Format_RGBA8888


def _a_qimage(QtGui, img):
    alto, ancho = img.shape[:2]
    rgba = np.empty((alto, ancho, 4), np.uint8)
    rgba[..., :3] = img
    rgba[..., 3] = 255
    return QtGui.QImage(rgba.tobytes(), ancho, alto, 4 * ancho, _formato_rgba(QtGui)).copy()


def _de_qimage(QtGui, qimg):
    qimg = qimg.convertToFormat(_formato_rgba(QtGui))
    alto, ancho, bpl = qimg.height(), qimg.width(), qimg.bytesPerLine()
    datos = np.frombuffer(qimg.constBits(), np.uint8, count=alto * bpl).reshape(alto, bpl)
    return datos[:, :4 * ancho].reshape(alto, ancho, 4)[..., :3].copy()


_FAMILIA = None
_FAMILIAS = ("Helvetica Neue", "Helvetica", "Arial", "Segoe UI", "DejaVu Sans", "Liberation Sans", "Noto Sans")


def _familia(QtGui):
    """Un tipo de letra que exista: sin pedirlo, Qt sin pantalla busca «Sans Serif» y tarda (y lo avisa)."""
    global _FAMILIA
    if _FAMILIA is None:
        try:
            hay = set(QtGui.QFontDatabase.families())
        except Exception:  # noqa: BLE001 - Qt antiguo: el que dé Qt
            hay = set()
        _FAMILIA = next((f for f in _FAMILIAS if f in hay), "")
        if not _FAMILIA:
            try:
                _FAMILIA = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.GeneralFont).family()
            except AttributeError:
                _FAMILIA = QtGui.QFont().family()
    return _FAMILIA


class _LienzoQt(object):
    """Texto, discos y líneas con QPainter sobre la imagen (con suavizado)."""

    def __init__(self, QtGui, img):
        self.Q = QtGui
        self.C = QtGui.QtCore
        self.qimg = _a_qimage(QtGui, img)
        self.p = QtGui.QPainter(self.qimg)
        self.p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        self.p.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing, True)
        self._fuentes = {}

    def _fuente(self, px, negrita):
        clave = (px, negrita)
        if clave not in self._fuentes:
            Q = self.Q
            f = Q.QFont(_familia(Q))
            f.setPixelSize(int(px))
            f.setBold(negrita)
            self._fuentes[clave] = (f, Q.QFontMetrics(f))
        return self._fuentes[clave]

    def _color(self, rgb, alfa=1.0):
        return self.Q.QColor.fromRgbF(float(rgb[0]), float(rgb[1]), float(rgb[2]), float(alfa))

    def medir(self, texto, px, negrita=False):
        _, m = self._fuente(px, negrita)
        return m.horizontalAdvance(texto), m.height()

    def rect(self, x0, y0, x1, y1, rgb, alfa=1.0):
        self.p.setPen(self.C.Qt.PenStyle.NoPen)
        self.p.setBrush(self._color(rgb, alfa))
        self.p.drawRoundedRect(self.C.QRectF(x0, y0, x1 - x0, y1 - y0), 3.0, 3.0)

    def texto(self, x, y, texto, px, rgb=(1, 1, 1), negrita=False):
        """Texto con la esquina de arriba a la izquierda en (x, y)."""
        f, m = self._fuente(px, negrita)
        self.p.setFont(f)
        self.p.setPen(self._color(rgb))
        self.p.drawText(self.C.QPointF(x, y + m.ascent()), texto)

    def disco(self, x, y, r, rgb, relleno=True, borde=(0.0, 0.0, 0.0)):
        Q, C = self.Q, self.C
        if relleno:
            self.p.setPen(Q.QPen(self._color(borde, 0.9), max(1.0, r * 0.3)))
            self.p.setBrush(self._color(rgb))
        else:
            self.p.setPen(Q.QPen(self._color(rgb, 0.95), max(1.5, r * 0.35)))
            self.p.setBrush(C.Qt.BrushStyle.NoBrush)
        self.p.drawEllipse(C.QPointF(x, y), r, r)

    def linea(self, x0, y0, x1, y1, rgb, grosor=1.0, alfa=1.0):
        self.p.setPen(self.Q.QPen(self._color(rgb, alfa), grosor))
        self.p.drawLine(self.C.QPointF(x0, y0), self.C.QPointF(x1, y1))

    def imagen(self):
        self.p.end()
        return _de_qimage(self.Q, self.qimg)


# tipo de letra de píxeles de 5x8 (ASCII 32-126), por si no hay Qt: 8 filas por letra, cada una en base 32
_LETRAS = (
    "0000000044444040aaa00000aavavaa04fke5u40op248j30cik8lid044400000248884208422248004lel400044v440000000c48000v0000"
    "00000cc001248g00ehjlphe04c4444e0eh1248v0v2421he026aiv220vgu11he068guhhe0v1248880ehhehhe0ehhf12c00cc0cc000cc0c480"
    "248g842000v0v00084212480eh124040eh1dlle0ehhvhhh0uhhuhhu0ehggghe0sihhhis0vgguggv0vgguggg0ehgnhhf0hhhvhhh0e44444e0"
    "72222ic0hikokih0ggggggv0hrllhhh0hhpljhh0ehhhhhe0uhhuggg0ehhhlid0uhhukih0fgge11u0v4444440hhhhhhe0hhhhha40hhhllla0"
    "hha4ahh0hhha4440v1248gv0e88888e00g842100e22222e04ah000000000000v8420000000e1fhf0ggmphhu000egghe011djhhf000ehvge0"
    "698s888000fhhf1eggmphhh040c444e0206222icggikoki0c44444e000qllhh000mphhh000ehhhe000uhhugg00fhhf1100mpggg000fge1u0"
    "88s8896000hhhjd000hhha4000hhlla000ha4ah000hhhf1e00v248v0244844204444444084424480008l2000")
_GLIFOS = None


def _glifos():
    global _GLIFOS
    if _GLIFOS is None:
        filas = np.array([int(c, 32) for c in _LETRAS]).reshape(95, 8)
        _GLIFOS = ((filas[:, :, None] >> np.arange(4, -1, -1)) & 1).astype(bool)  # (95, 8, 5)
    return _GLIFOS


class _LienzoNumpy(object):
    """Lo mismo que ``_LienzoQt`` sin Qt: tipo de letra de píxeles (sin tildes) y discos sin suavizar."""

    def __init__(self, img):
        self.img = img.astype(np.float32) / 255.0

    @staticmethod
    def _escala(px):
        return max(1, int(round(px / 8.0)))

    @staticmethod
    def _ascii(texto):
        limpio = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
        return "".join(c if 32 <= ord(c) < 127 else "?" for c in limpio)

    def medir(self, texto, px, negrita=False):
        e = self._escala(px)
        return 6 * e * len(self._ascii(texto)), 9 * e

    def _pintar(self, mascara, x, y, rgb, alfa=1.0):
        alto, ancho = self.img.shape[:2]
        h, w = mascara.shape
        x, y = int(round(x)), int(round(y))
        xa, ya, xb, yb = max(x, 0), max(y, 0), min(x + w, ancho), min(y + h, alto)
        if xa >= xb or ya >= yb:
            return
        m = mascara[ya - y:yb - y, xa - x:xb - x].astype(np.float32)[..., None] * alfa
        zona = self.img[ya:yb, xa:xb]
        zona[:] = zona * (1.0 - m) + np.asarray(rgb, np.float32) * m

    def rect(self, x0, y0, x1, y1, rgb, alfa=1.0):
        self._pintar(np.ones((max(int(y1 - y0), 0), max(int(x1 - x0), 0)), bool), x0, y0, rgb, alfa)

    def texto(self, x, y, texto, px, rgb=(1, 1, 1), negrita=False):
        e = self._escala(px)
        g = _glifos()
        for i, c in enumerate(self._ascii(texto)):
            m = np.kron(g[ord(c) - 32], np.ones((e, e), bool))
            if negrita:
                m = m | np.roll(m, 1, axis=1)
            self._pintar(m, x + 6 * e * i, y + e, rgb)

    def disco(self, x, y, r, rgb, relleno=True, borde=(0.0, 0.0, 0.0)):
        n = int(math.ceil(r)) + 2
        yy, xx = np.mgrid[-n:n + 1, -n:n + 1]
        d = np.sqrt((xx + 0.5 - (x % 1.0)) ** 2 + (yy + 0.5 - (y % 1.0)) ** 2)
        if relleno:
            self._pintar(d <= r + 1.0, int(x) - n, int(y) - n, borde, 0.9)
            self._pintar(d <= r - 0.5, int(x) - n, int(y) - n, rgb)
        else:
            self._pintar((d <= r + 0.8) & (d >= r - 1.2), int(x) - n, int(y) - n, rgb)

    def linea(self, x0, y0, x1, y1, rgb, grosor=1.0, alfa=1.0):
        n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
        alto, ancho = self.img.shape[:2]
        t = np.linspace(0.0, 1.0, n)
        x = np.round(x0 + t * (x1 - x0)).astype(np.int64)
        y = np.round(y0 + t * (y1 - y0)).astype(np.int64)
        ok = (x >= 0) & (x < ancho) & (y >= 0) & (y < alto)
        self.img[y[ok], x[ok]] = self.img[y[ok], x[ok]] * (1.0 - alfa) + np.asarray(rgb, np.float32) * alfa

    def imagen(self):
        return np.clip(self.img * 255.0 + 0.5, 0, 255).astype(np.uint8)


def _lienzo(img):
    QtGui = _qt()
    if QtGui is not None:
        try:
            return _LienzoQt(QtGui, img)
        except Exception as error:  # noqa: BLE001 - sin texto de Qt, el de píxeles
            print("render_cara: Qt no puede dibujar ({}); tipo de letra de píxeles.".format(error))
    return _LienzoNumpy(img)


def _claro(rgb, k=0.45):
    return tuple(c + (1.0 - c) * k for c in rgb)


def _poner_etiquetas(lienzo, marcas, ancho, alto, px):
    """Discos y etiquetas de las guías. Cada etiqueta busca un sitio libre alrededor de su disco (primero hacia
    fuera de la cara), sin pisar otras etiquetas ni discos; si se aleja, una línea la une a su disco. Las guías
    tapadas por la malla van huecas y, si coinciden con una visible (el otro lado en un perfil), sin etiqueta."""
    r = max(3.5, 0.0062 * ancho)
    ocupados = [(m["x"] - r - 1, m["y"] - r - 1, m["x"] + r + 1, m["y"] + r + 1) for m in marcas
                if m["etiqueta"]]  # las marcas sin etiqueta (caras dadas la vuelta) no apartan etiquetas
    # las tapadas debajo de las que se ven, y entre ellas las R debajo (en un perfil caen juntas: manda la L)
    for m in sorted(marcas, key=lambda m: (m["visible"], m["etiqueta"][:1] != "R")):
        lienzo.disco(m["x"], m["y"], m.get("radio", r), m["color"], relleno=m["visible"])

    def libre(caja):
        x0, y0, x1, y1 = caja
        if x0 < 2 or y0 < 2 or x1 > ancho - 2 or y1 > alto - 2:
            return False
        return all(x1 < a0 or x0 > a1 or y1 < b0 or y0 > b1 for a0, b0, a1, b1 in ocupados)

    puestas = [m for m in marcas if m["visible"] and m["etiqueta"]]
    for m in sorted(marcas, key=lambda m: (not m["visible"], m["etiqueta"][:1] == "R", m["y"])):
        if not m["etiqueta"]:
            continue
        if not m["visible"]:  # en un perfil, la del otro lado cae encima: una sola etiqueta
            if any(math.hypot(v["x"] - m["x"], v["y"] - m["y"]) < 2.2 * r for v in puestas):
                continue
            puestas.append(m)
        w, h = lienzo.medir(m["etiqueta"], px)
        w, h = w + 6, h + 2
        fuera = 1.0 if m["x"] >= ancho / 2.0 else -1.0
        direcciones = [(fuera, 0.0), (fuera, -0.7), (fuera, 0.7), (0.0, -1.0), (0.0, 1.0), (-fuera, 0.0),
                       (-fuera, -0.7), (-fuera, 0.7)]
        elegida = None
        for d in (r + 3, r + 12, r + 24, r + 40, r + 60, r + 85):
            for ux, uy in direcciones:
                cx, cy = m["x"] + ux * (d + w / 2.0), m["y"] + uy * (d + h / 2.0)
                caja = (cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0)
                if libre(caja):
                    elegida = caja
                    break
            if elegida:
                break
        if elegida is None:  # no cabe sin pisar: a su derecha (o izquierda) y que se lea lo que se pueda
            cx = min(max(m["x"] + fuera * (r + 3 + w / 2.0), w / 2.0 + 2), ancho - w / 2.0 - 2)
            cy = min(max(m["y"], h / 2.0 + 2), alto - h / 2.0 - 2)
            elegida = (cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0)
        ocupados.append(elegida)
        x0, y0, x1, y1 = elegida
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        if math.hypot(cx - m["x"], cy - m["y"]) > r + 6 + max(w, h) / 2.0:
            px_, py_ = min(max(m["x"], x0), x1), min(max(m["y"], y0), y1)
            lienzo.linea(m["x"], m["y"], px_, py_, m["color"], 1.2, 0.85)
        lienzo.rect(x0, y0, x1, y1, (0.06, 0.06, 0.07), 0.72 if m["visible"] else 0.5)
        lienzo.texto(x0 + 3, y0 + 1, m["etiqueta"], px, _claro(m["color"]) if m["visible"] else (0.72, 0.72, 0.74))


def _poner_titulo(lienzo, texto, ancho, px):
    """Título arriba a la izquierda: la primera línea más grande, las demás iguales entre sí."""
    y = 8
    for i, linea in enumerate(str(texto).split("\n")):
        t = px if i == 0 else max(int(round(px * 0.78)), 11)
        w, h = lienzo.medir(linea, t, True)
        lienzo.rect(8, y, 8 + w + 12, y + h + 6, (0.05, 0.05, 0.06), 0.68)
        lienzo.texto(14, y + 3, linea, t, (1.0, 1.0, 1.0), True)
        y += h + 8


def _poner_barra(lienzo, lo, hi, divergente, hay_nan, texto_nan, ancho, alto, px):
    """Barra de colores abajo a la izquierda con el mínimo, el medio y el máximo (y el gris de los NaN)."""
    w, h = int(0.40 * ancho), max(10, int(0.016 * alto))
    x0, y0 = 14, alto - h - px - 22
    lienzo.rect(x0 - 8, y0 - 8, x0 + w + 8 + (int(0.2 * ancho) if hay_nan else 0), alto - 6, (0.05, 0.05, 0.06), 0.68)
    if divergente:
        m = max(-lo, hi)
        lo, hi = -m, m
    paso = max(1, w // 128)
    for i in range(0, w, paso):
        v = lo + (hi - lo) * (i + paso / 2.0) / w
        lienzo.rect(x0 + i, y0, x0 + i + paso + 0.6, y0 + h, color_de_valores(v, lo, hi, divergente))
    for v, ancla in ((lo, 0.0), ((lo + hi) / 2.0, 0.5), (hi, 1.0)):
        t = _numero(v)
        tw, _ = lienzo.medir(t, px)
        lienzo.texto(x0 + ancla * w - ancla * tw, y0 + h + 4, t, px, (0.95, 0.95, 0.95))
    if hay_nan:
        xn = x0 + w + 14
        lienzo.rect(xn, y0, xn + h, y0 + h, SIN_VALOR)
        lienzo.texto(xn + h + 6, y0 - 2, texto_nan, px, (0.95, 0.95, 0.95))


# --- dibujar -----------------------------------------------------------------------------------------------------

def dibujar(piezas, vista="frente", tam=900, encuadre=None, alambre=False, puntos=None, leyenda=None, rango=None,
            sin_valor="sin valor", contornos=True, umbral_gris=None):
    """Dibuja las piezas y devuelve la imagen como array uint8 (alto, ancho, 3) (cuadrada, ``tam`` de lado).

    ``piezas``: lista de dicts con ``puntos`` (N, 3) en el mundo y ``caras`` (polígonos con índices de ``puntos``,
    se triangulan en abanico) y, opcionales: ``color`` (r, g, b de 0 a 1), ``caras_color`` (un color por cara; None
    en una cara = el de la pieza), ``valores`` (un número por punto: mapa de calor interpolado por las caras; NaN =
    sin valor, en gris), ``zonas`` (``(un número por punto, [(umbral, color), ...])``: cada píxel toma el color del
    umbral más alto que alcanza el número interpolado; así salen el iris y la pupila), ``alambre`` (dibujar sus
    aristas, manda sobre el ``alambre`` general) y ``encuadre`` (False: no cuenta al encuadrar todo).
    ``vista``: ver ``VISTAS`` (o ``(azimut, elevacion)``). ``encuadre``: None (todo), ``(centro, tamano)`` o un
    nombre de ``ENCUADRES`` (con las guías en ``puntos``). ``puntos``: guías u otras marcas, lista de
    ``(posicion, etiqueta, color)`` o dict ``{etiqueta: posicion}``; se dibujan encima de todo, huecas si la malla
    las tapa. ``leyenda``: título arriba a la izquierda (puede tener varias líneas). ``rango``: (mín, máx) de la
    escala de color de ``valores`` (sin él, el de los valores); si va de negativo a positivo, azul-blanco-rojo con
    el cero en blanco; si no, secuencial de azul a rojo. ``sin_valor``: texto del gris en la barra.
    ``contornos``: línea oscura donde cambia mucho la profundidad (siluetas). ``umbral_gris``: los valores (en
    absoluto) por debajo salen en gris, que se funde con la escala hasta el doble (para pesos: 0.005 deja ver hasta
    dónde llega un joint con un borde suave, sin la escalera que haría cortar por caras)."""
    tam = int(tam)
    ancho = alto = tam
    marcas = _lista_puntos(puntos)
    centro, tamano = encuadre_de(piezas, vista, encuadre, marcas)
    derecha, arriba, adelante = camara(vista)
    j = _Juntas(piezas, alambre)
    escala = tam / tamano
    rel = j.puntos - centro
    sx = (rel @ derecha) * escala + ancho / 2.0
    sy = alto / 2.0 - (rel @ arriba) * escala
    sz = rel @ adelante
    prof, quien, bar1, bar2 = _rasterizar(sx, sy, sz, j.tris, ancho, alto)

    img = np.empty((alto * ancho, 3), np.float32)
    img[:] = FONDO
    hay = np.flatnonzero(quien >= 0)
    lo = hi = None
    divergente = hay_nan = False
    if len(hay):
        t = quien[hay]
        c1, c2 = bar1[hay].astype(np.float64), bar2[hay].astype(np.float64)
        c0 = 1.0 - c1 - c2
        v0, v1, v2 = j.tris[t, 0], j.tris[t, 1], j.tris[t, 2]
        n = j.normal_vert[v0] * c0[:, None] + j.normal_vert[v1] * c1[:, None] + j.normal_vert[v2] * c2[:, None]
        largo = np.linalg.norm(n, axis=1)
        malas = largo < 0.2  # normales de vértice que se anulan (pliegues): la del triángulo
        n = np.where(malas[:, None], j.normal_tri[t], n / np.where(largo > 1e-12, largo, 1.0)[:, None])
        hacia = -adelante
        s = n @ hacia
        n = np.where((s < 0)[:, None], -n, n)
        luz = hacia + 0.55 * arriba - 0.40 * derecha
        luz /= np.linalg.norm(luz)
        brillo = AMBIENTE + DIFUSA * np.clip(n @ luz, 0.0, None) + FRONTAL * np.abs(s)
        color = j.color[t]
        if j.zonas:  # por píxel, no por cara: el borde del iris sale redondo aunque la malla sea gruesa
            de_pieza = j.pieza[t]
            for k, tabla in j.zonas.items():
                u = np.flatnonzero(de_pieza == k)
                vals = j.zonas_v[j.tris[t[u]]]
                v = vals[:, 0] * c0[u] + vals[:, 1] * c1[u] + vals[:, 2] * c2[u]
                for umbral, col in tabla:
                    color[u[v >= umbral]] = col
        usa = j.con_valores[t]
        if usa.any():
            lo, hi, divergente = _rango(j.valores[np.unique(j.tris[j.con_valores])], rango)
            u = np.flatnonzero(usa)
            vals = j.valores[j.tris[t[u]]]                       # (n, 3)
            pesos = np.stack([c0[u], c1[u], c2[u]], axis=1)
            validos = np.isfinite(vals)
            suma = (pesos * validos).sum(axis=1)
            v = (np.where(validos, vals, 0.0) * pesos).sum(axis=1) / np.where(suma > 1e-12, suma, 1.0)
            v = np.where(suma >= 0.5, v, np.nan)                 # más de medio triángulo sin valor: gris
            hay_nan = bool(np.isnan(v).any())
            color[u] = color_de_valores(v, lo, hi, divergente)
            if umbral_gris:
                f = np.clip((np.abs(np.nan_to_num(v)) - umbral_gris) / umbral_gris, 0.0, 1.0)[:, None]
                color[u] = color[u] * f + np.asarray(SIN_VALOR) * (1.0 - f)
                hay_nan = True
            brillo[u] = 0.55 + 0.45 * np.minimum(brillo[u], 1.0)  # el color manda: menos sombra
        img[hay] = np.clip(color * brillo[:, None], 0.0, 1.0)
    img = img.reshape(alto, ancho, 3)

    cubierto = (quien >= 0).reshape(alto, ancho)
    if contornos and len(hay):
        p = np.where(np.isfinite(prof), prof, 1e30).reshape(alto, ancho).astype(np.float64)
        umbral = 0.012 * tamano
        borde = np.zeros((alto, ancho), bool)
        borde[:, :-1] |= p[:, 1:] - p[:, :-1] > umbral
        borde[:, 1:] |= p[:, :-1] - p[:, 1:] > umbral
        borde[:-1, :] |= p[1:, :] - p[:-1, :] > umbral
        borde[1:, :] |= p[:-1, :] - p[1:, :] > umbral
        borde &= cubierto
        img[borde] = img[borde] * 0.3 + 0.02
    if len(j.aristas):
        pix, z, largo = _muestras_aristas(sx, sy, sz, j.aristas, ancho, alto)
        delante = z <= prof[pix] + 0.006 * tamano
        cobertura = np.zeros(alto * ancho, np.float32)
        # aristas muy cortas (malla densa o aplastada) un poco más claras: si no, una mancha negra
        cobertura[pix[delante]] = (0.62 * np.clip(largo[delante] / 4.0, 0.45, 1.0)).astype(np.float32)
        cobertura = cobertura.reshape(alto, ancho, 1)
        img = img * (1.0 - cobertura) + np.float32(0.06) * cobertura

    img = np.clip(img * 255.0 + 0.5, 0, 255).astype(np.uint8)
    if not marcas and not leyenda and lo is None:
        return img
    lienzo = _lienzo(img)
    px = max(10, int(round(0.0148 * tam)))
    if marcas:
        lista = []
        for pos, etiqueta, color, radio in marcas:
            r = pos - centro
            x, y, z = r @ derecha * escala + ancho / 2.0, alto / 2.0 - r @ arriba * escala, r @ adelante
            if not (0 <= x < ancho and 0 <= y < alto):
                continue
            xi, yi = int(x), int(y)
            ventana = prof.reshape(alto, ancho)[max(yi - 2, 0):yi + 3, max(xi - 2, 0):xi + 3]
            visible = bool(z <= float(ventana.max()) + 0.015 * tamano) if ventana.size else True
            lista.append({"x": x, "y": y, "etiqueta": etiqueta, "color": color, "visible": visible})
            if radio:
                lista[-1]["radio"] = radio
        _poner_etiquetas(lienzo, lista, ancho, alto, px)
    if lo is not None:
        _poner_barra(lienzo, lo, hi, divergente, hay_nan, sin_valor, ancho, alto, px)
    if leyenda:
        _poner_titulo(lienzo, leyenda, ancho, max(12, int(round(0.021 * tam))))
    return lienzo.imagen()


# --- guardar -----------------------------------------------------------------------------------------------------

def _png_zlib(img, ruta):
    """PNG con zlib (por si no hay Qt): RGB de 8 bits, sin filtros."""
    alto, ancho = img.shape[:2]
    filas = np.zeros((alto, ancho * 3 + 1), np.uint8)
    filas[:, 1:] = img.reshape(alto, ancho * 3)

    def trozo(tipo, datos):
        return (struct.pack(">I", len(datos)) + tipo + datos
                + struct.pack(">I", zlib.crc32(tipo + datos) & 0xffffffff))

    cabecera = struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0)
    with open(ruta, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", cabecera) + trozo(b"IDAT", zlib.compress(filas.tobytes(), 6))
                + trozo(b"IEND", b""))


def guardar_png(imagen, ruta):
    """Guarda la imagen (array uint8 (alto, ancho, 3)) como PNG (con QImage; sin Qt, con zlib). Devuelve la ruta."""
    img = np.ascontiguousarray(imagen, np.uint8)
    if img.ndim == 2:
        img = np.repeat(img[..., None], 3, axis=2)
    img = img[..., :3]
    carpeta = os.path.dirname(os.path.abspath(ruta))
    os.makedirs(carpeta, exist_ok=True)
    QtGui = _qt()
    if QtGui is not None:
        try:
            if _a_qimage(QtGui, img).save(ruta, "PNG"):
                return ruta
        except Exception:  # noqa: BLE001 - sin Qt, zlib
            pass
    _png_zlib(img, ruta)
    return ruta


def hoja(lista, columnas=3, ruta=None, titulo=None):
    """Hoja de contactos: ``lista`` de ``(titulo, imagen)`` en ``columnas`` columnas, con el título encima de cada
    una. Devuelve la imagen y, con ``ruta``, la guarda en PNG."""
    lista = [(str(t), np.asarray(im, np.uint8)) for t, im in lista]
    if not lista:
        raise ValueError("hoja: no hay imágenes")
    columnas = max(1, min(int(columnas), len(lista)))
    filas = int(math.ceil(len(lista) / float(columnas)))
    w = max(im.shape[1] for _, im in lista)
    h = max(im.shape[0] for _, im in lista)
    px = max(12, int(round(0.02 * w)))
    banda, sep = px + 14, 6
    arriba = (int(px * 1.5) + 16) if titulo else 0
    ancho = columnas * w + (columnas + 1) * sep
    alto = arriba + filas * (h + banda) + (filas + 1) * sep
    img = np.empty((alto, ancho, 3), np.uint8)
    img[:] = 22
    posiciones = []
    for i, (t, im) in enumerate(lista):
        f, c = divmod(i, columnas)
        x = sep + c * (w + sep)
        y = arriba + sep + f * (h + banda + sep)
        img[y + banda:y + banda + im.shape[0], x:x + im.shape[1]] = im[..., :3]
        posiciones.append((x, y, t))
    lienzo = _lienzo(img)
    for x, y, t in posiciones:
        lienzo.texto(x + 4, y + 4, t, px, (0.95, 0.95, 0.95), True)
    if titulo:
        lienzo.texto(sep + 4, 8, titulo, int(px * 1.5), (1.0, 1.0, 1.0), True)
    img = lienzo.imagen()
    if ruta:
        guardar_png(img, ruta)
    return img


# --- Maya: piezas, guías, poses y pesos de la escena abierta -----------------------------------------------------

def _controlador(controlador=None):
    if controlador is not None:
        return controlador
    from facerig.ajustes import Ajustes
    from facerig.api import Controlador
    return Controlador(Ajustes(os.path.join(tempfile.mkdtemp(), "prefs")))


def _excluida(t):
    from facerig import espacio_maya, nombres
    partes = t.split("|")
    return any(g in partes for g in (nombres.ORIGINALES, nombres.GRUPO, nombres.GRUPO_REFERENCIA,
                                     espacio_maya.REFERENCIA))


def mallas_facerig(controlador=None):
    """``{pieza: transform (ruta larga)}`` de las piezas de FaceRig: las guardadas en la escena o, si no hay cabeza,
    las que reconocería «Reconocer piezas» (sin escribir nada en la escena)."""
    from maya import cmds

    from facerig import deteccion, malla_maya
    c = _controlador(controlador)
    guardadas = {k: v for k, v in c.datos()["mallas"].items() if k != "union" and v and malla_maya.es_malla(v)}
    if "cabeza" not in guardadas:
        info = {}
        for forma in cmds.ls(type="mesh", long=True, noIntermediate=True) or []:
            t = cmds.listRelatives(forma, parent=True, fullPath=True)[0]
            if cmds.ls(t, visible=True) and not _excluida(t):
                info[t] = (malla_maya.caja(t), cmds.polyEvaluate(t, vertex=True))
        guardadas = deteccion.clasificar(info)
    salida = {}
    for pieza, nombre in guardadas.items():
        largos = [n for n in cmds.ls(malla_maya.transform_de(nombre), long=True) or [] if not _excluida(n)]
        if largos:
            salida[pieza] = largos[0]
    return salida


def _zonas_ojo(t):
    """``zonas`` del ojo para ``dibujar``: el coseno del ángulo con +Z de cada punto, visto desde el centro del ojo
    en reposo (la malla sin deformar), con el iris a menos de 28° y la pupila a menos de 11°. Va con los puntos, así
    que el iris gira con el ojo y se ve hacia dónde mira y cuánto lo tapa el párpado."""
    import maya.api.OpenMaya as om

    from facerig import malla_maya
    pts = np.asarray(malla_maya.puntos_base(t, om.MSpace.kObject), float)
    m = om.MFnDagNode(malla_maya.dag(t)).getPath().inclusiveMatrix()
    mat = np.array([[m.getElement(i, k) for k in range(4)] for i in range(4)])
    pts = pts @ mat[:3, :3] + mat[3, :3]
    d = pts - (pts.min(axis=0) + pts.max(axis=0)) / 2.0
    cos = d[:, 2] / np.maximum(np.linalg.norm(d, axis=1), 1e-12)
    return cos, [(math.cos(math.radians(28.0)), IRIS), (math.cos(math.radians(11.0)), PUPILA)]


def piezas_escena(controlador=None, con_interior=True, otras=True):
    """Las mallas visibles de la escena abierta, como las pide ``dibujar`` (puntos del mundo tal como están ahora,
    con el rig en la pose que tenga): la cabeza en color piel (las caras del saco de la boca en rojo oscuro y las de
    las cuencas más oscuras; sin ellas con ``con_interior=False``), los ojos blancos con iris y pupila, los dientes
    marfil, la lengua rosa y las demás mallas en gris (sin contar al encuadrar; fuera con ``otras=False``). Cada
    pieza lleva además ``nombre`` (la malla), ``pieza`` (cabeza, ojo_L... o None) e ``interior`` (etiqueta de cada
    cara, solo en la cabeza)."""
    import maya.api.OpenMaya as om
    from maya import cmds

    from facerig import malla_maya
    piezas_fr = mallas_facerig(controlador)
    de_quien = {t: p for p, t in piezas_fr.items()}
    color_pieza = {"cabeza": PIEL, "ojo_L": BLANCO_OJO, "ojo_R": BLANCO_OJO, "dientes_sup": DIENTES,
                   "dientes_inf": DIENTES, "lengua": LENGUA}
    salida, vistas = [], set()
    for forma in cmds.ls(type="mesh", noIntermediate=True, long=True) or []:
        t = cmds.listRelatives(forma, parent=True, fullPath=True)[0]
        if t in vistas or _excluida(t) or not cmds.ls(t, visible=True):
            continue
        vistas.add(t)
        pieza = de_quien.get(t)
        if pieza is None and not otras:
            continue
        m = malla_maya.leer(t, espacio=om.MSpace.kWorld, con_uv=False)
        caras, etiquetas = m.caras, m.etiquetas
        d = {"nombre": t.split("|")[-1], "pieza": pieza, "puntos": np.asarray(m.puntos, float),
             "color": color_pieza.get(pieza, OTRAS)}
        if pieza == "cabeza":
            if not con_interior:
                quedan = [i for i, e in enumerate(etiquetas) if e is None]
                caras, etiquetas = [caras[i] for i in quedan], [etiquetas[i] for i in quedan]
            tinte = {"boca": BOCA_DENTRO, "cuenca": CUENCA}  # etiquetas de malla_maya.leer (nombres.INTERIOR)
            if any(e is not None for e in etiquetas):
                d["caras_color"] = [tinte.get(e) for e in etiquetas]
            d["interior"] = etiquetas
        elif pieza in ("ojo_L", "ojo_R"):
            try:
                zonas = _zonas_ojo(t)
                if len(zonas[0]) != len(d["puntos"]):
                    raise ValueError("{} puntos en reposo y {} ahora".format(len(zonas[0]), len(d["puntos"])))
                d["zonas"] = zonas
            except Exception as error:  # noqa: BLE001 - sin iris, el ojo blanco
                print("render_cara: iris de {}: {}".format(d["nombre"], error))
        elif pieza is None:
            d["encuadre"] = False
        d["caras"] = caras
        salida.append(d)
    if not salida:
        print("render_cara: la escena no tiene mallas visibles.")
    return salida


def guias_escena(controlador=None):
    """Las guías como ``puntos`` de ``dibujar`` (``(posicion, clave, color)``, color por el lado): las de la escena
    (``guias_maya.leer``, también con el rig hecho, que las deja ocultas) o, si no hay, las guardadas en
    ``facerig_datos``. Lista vacía si no hay guías."""
    from maya import cmds

    from facerig import guias_maya, plantillas
    c = _controlador(controlador)
    pos = {}
    if guias_maya.existen():
        try:
            pos = guias_maya.leer(True, True)
        except Exception:  # noqa: BLE001 - faltan algunas (sin lengua, sin orejas...): las que haya
            for clave in plantillas.todas(True, True):
                nodo = guias_maya.nodo(clave)
                if cmds.objExists(nodo):
                    pos[clave] = tuple(cmds.xform(nodo, query=True, worldSpace=True, translation=True))
    if not pos:
        pos = c.datos().get("guias") or {}
    return [(tuple(float(v) for v in p), k, COLOR_LADO.get(k[:1], COLOR_LADO["C"])) for k, p in sorted(pos.items())]


def hay_rig():
    from facerig import rig_maya
    return rig_maya.construido()


def poner_pose(controlador, nombre_o_valores):
    """Deja el rig en reposo y pone una pose: el nombre de una pose de la biblioteca (al 100 %; «reposo» o "" la
    deja en reposo) o un dict ``{"control.canal": valor}``. Devuelve False si no hay rig (los valores de atributos
    que existan se ponen igual)."""
    from maya import cmds
    c = _controlador(controlador)
    rig = hay_rig()
    if rig:
        c.restablecer()
    if isinstance(nombre_o_valores, str):
        nombre = nombre_o_valores.strip()
        if nombre in ("", "reposo", "neutra"):
            return rig
        if not rig:
            print("render_cara: sin rig, no hay pose «{}».".format(nombre))
            return False
        if nombre not in c.poses():
            raise ValueError("Pose desconocida: {} (hay {})".format(nombre, ", ".join(c.poses())))
        c.aplicar_pose(nombre, 1.0)
        return True
    for attr, valor in dict(nombre_o_valores or {}).items():
        if not cmds.objExists(attr):
            print("render_cara: no existe {}".format(attr))
            continue
        try:
            cmds.setAttr(attr, valor)
        except RuntimeError as error:
            print("render_cara: no se puede poner {} = {} ({})".format(attr, valor, str(error).strip()))
    return rig


def pesos_de(influencia, controlador=None):
    """Peso de ``influencia`` (un joint) en cada vértice de la cabeza, del skinCluster de FaceRig (o del primero de
    su historial): array (N,)."""
    from maya import cmds

    from facerig import nombres, rig_maya
    cabeza = mallas_facerig(controlador).get("cabeza")
    if not cabeza:
        raise ValueError("No encuentro la cabeza.")
    skin = nombres.SKIN if cmds.objExists(nombres.SKIN) else \
        (cmds.ls(cmds.listHistory(cabeza, pruneDagObjects=True) or [], type="skinCluster") or [None])[0]
    if not skin:
        raise ValueError("La cabeza no tiene skinCluster.")
    tabla = rig_maya.leer_pesos(skin, cabeza)
    if influencia not in tabla:
        raise ValueError("{} no es una influencia de {} (hay {})".format(influencia, skin, ", ".join(sorted(tabla))))
    return np.asarray(tabla[influencia], float)


# --- terminal ----------------------------------------------------------------------------------------------------

def _abrir(ruta):
    from maya import cmds
    if ruta.lower().endswith(".fbx"):
        cmds.file(new=True, force=True)
        if not cmds.pluginInfo("fbxmaya", query=True, loaded=True):
            cmds.loadPlugin("fbxmaya")
        cmds.file(ruta, i=True, type="FBX", ignoreVersion=True, force=True)
    else:
        cmds.file(ruta, open=True, force=True)


def _limpio(texto):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", texto).strip("_") or "x"


def _argumentos(argv):
    a = argparse.ArgumentParser(prog="render_cara.py", description="Dibuja la cabeza de una escena en PNG.")
    a.add_argument("escena", help=".mb, .ma o .fbx")
    a.add_argument("carpeta", help="carpeta de salida")
    a.add_argument("--vistas", default="frente,tres_cuartos_L,perfil_L,abajo",
                   help="separadas por comas: " + ", ".join(VISTAS))
    a.add_argument("--pose", default="", help="poses de la biblioteca, separadas por comas (reposo = sin pose)")
    a.add_argument("--valores", default="", help='JSON {"control.canal": valor}')
    a.add_argument("--nombre", default="", help="etiqueta de los archivos con --valores")
    a.add_argument("--guias", action="store_true", help="dibujar las guías")
    a.add_argument("--peso", default="", help="joints (separados por comas): mapa de calor de sus pesos")
    a.add_argument("--alambre", action="store_true", help="aristas de la cabeza, los dientes y la lengua")
    a.add_argument("--encuadre", default="",
                   help="cara, boca, ojo_L, ojo_R o cuello (con guías) o «x,y,z,lado» (el que escribe otra pasada, "
                        "para comparar con la escena sin rig); sin él, la cabeza")
    a.add_argument("--tam", type=int, default=900, help="lado de la imagen en píxeles")
    a.add_argument("--hoja", action="store_true", help="hoja de contactos con todas")
    a.add_argument("--sin-otras", action="store_true", help="sin las mallas que no son piezas (pelo...)")
    a.add_argument("--sin-interior", action="store_true", help="sin el saco de la boca ni las cuencas")
    return a.parse_args(argv)


def main(argv=None):
    args = _argumentos(sys.argv[1:] if argv is None else argv)
    vistas = [v.strip() for v in args.vistas.split(",") if v.strip()]
    for v in vistas:
        camara(v)  # falla ya si la vista no existe
    escena, carpeta = os.path.abspath(args.escena), os.path.abspath(args.carpeta)
    os.makedirs(carpeta, exist_ok=True)
    import maya.standalone
    maya.standalone.initialize(name="python")
    from maya import cmds
    try:
        cmds.loadPlugin(os.path.join(RAIZ, "plug-ins", "facerig_plugin.py"), quiet=True)
    except RuntimeError:
        pass
    t0 = time.time()
    _abrir(escena)
    print("Escena abierta en {:.1f} s: {}".format(time.time() - t0, escena))

    c = _controlador()
    rig = hay_rig()
    if rig:
        c.restablecer()
    reposo = piezas_escena(c, con_interior=not args.sin_interior, otras=not args.sin_otras)
    print("Piezas:", {p["pieza"] or p["nombre"]: len(p["puntos"]) for p in reposo}, "rig:", rig)
    guias = guias_escena(c)
    if args.guias and not guias:
        print("render_cara: la escena no tiene guías.")
    encuadre = nombre_encuadre = args.encuadre.strip() or None
    if encuadre and re.match(r"^[-+0-9.,eE ]+$", encuadre):
        numeros = [float(x) for x in encuadre.split(",") if x.strip()]
        if len(numeros) != 4:
            raise ValueError("--encuadre con números: x,y,z,lado (4 números), no «{}»".format(encuadre))
        encuadre, nombre_encuadre = (numeros[:3], numeros[3]), "encuadre"
    encuadres = {v: encuadre_de(reposo, v, encuadre, guias) for v in vistas}
    if nombre_encuadre:  # para repetirlo en otra escena (la misma cabeza sin rig, otra versión...)
        centro, lado = encuadres[vistas[0]]
        print("Encuadre{}: --encuadre={:.4g},{:.4g},{:.4g},{:.4g}".format(
            "" if nombre_encuadre == "encuadre" else " " + nombre_encuadre, *(list(centro) + [lado])))

    trabajos = []  # (etiqueta, pose para poner_pose o None, influencia o None)
    poses_pedidas = [p.strip() for p in args.pose.split(",") if p.strip()]
    pesos_pedidos = [p.strip() for p in args.peso.split(",") if p.strip()]
    if args.valores:
        trabajos.append((_limpio(args.nombre or "valores"), json.loads(args.valores), None))
    for p in poses_pedidas:
        trabajos.append((_limpio(p), None if p in ("reposo", "neutra") else p, None))
    if not trabajos and not pesos_pedidos:
        trabajos.append(("reposo", None, None))
    for inf in pesos_pedidos:
        trabajos.append(("peso_" + _limpio(inf), None, inf))

    base = _limpio(os.path.splitext(os.path.basename(escena))[0])
    sufijo = ("_guias" if args.guias else "") + ("_alambre" if args.alambre else "") + \
        ("_" + _limpio(nombre_encuadre) if nombre_encuadre else "") + \
        ("_sin_interior" if args.sin_interior else "") + ("_sin_otras" if args.sin_otras else "")
    con_alambre = ("cabeza", "dientes_sup", "dientes_inf", "lengua")  # los ojos son tan densos que serían negros
    hechas, tiempos, etiquetas, fallos = [], [], [], []
    for etiqueta, pose, influencia in trabajos:
        piezas = reposo
        if pose is not None:
            if not rig and isinstance(pose, str):
                print("render_cara: sin rig, se ignora --pose {}".format(pose))
                continue
            try:
                poner_pose(c, pose)
            except ValueError as error:  # una pose mal escrita no tira las demás, pero el resultado es FALLO
                print("render_cara:", error)
                fallos.append(str(error))
                c.restablecer()
                continue
            piezas = piezas_escena(c, con_interior=not args.sin_interior, otras=not args.sin_otras)
        valores_peso = None
        if influencia:
            if not rig:
                print("render_cara: sin rig, se ignora --peso {}".format(influencia))
                continue
            try:
                valores_peso = pesos_de(influencia, c)
            except ValueError as error:
                print("render_cara:", error)
                fallos.append(str(error))
                continue
        lineas = [base, "peso de " + influencia if influencia else etiqueta]
        if isinstance(pose, dict):
            lineas.append(", ".join("{} = {}".format(k, v) for k, v in pose.items()))
        dibujo, marcas = [], []
        por_nombre = {p["nombre"]: p for p in reposo}
        for p in piezas:
            q = dict(p, alambre=bool(args.alambre and p["pieza"] in con_alambre))
            p0 = por_nombre.get(p["nombre"])
            if p["pieza"] == "cabeza" and pose is not None and p0 is not None \
                    and len(p["puntos"]) == len(p0["puntos"]):
                interior = p.get("interior") or [None] * len(p["caras"])
                piel = [i for i, e in enumerate(interior) if e is None]  # el saco de la boca se dobla a propósito
                marca = caras_dadas_la_vuelta(p0["puntos"], p["puntos"], [p["caras"][i] for i in piel])
                colores = list(p.get("caras_color") if p.get("caras_color") is not None else [None] * len(interior))
                for i in np.asarray(piel)[marca]:
                    colores[i] = VUELTA
                    # un anillo en cada una: suelen ser pocas y pequeñas, o estar tapadas (bajo la barbilla)
                    marcas.append((p["puntos"][p["caras"][i]].mean(axis=0), "", VUELTA, 4.5 * args.tam / 900.0))
                q["caras_color"] = colores
                lineas.append("{} caras de la piel dadas la vuelta (magenta)".format(int(marca.sum())))
                print("  {}: {} caras de la piel dadas la vuelta respecto al reposo".format(etiqueta,
                                                                                           int(marca.sum())))
            if p["pieza"] == "cabeza" and valores_peso is not None:
                q["valores"] = valores_peso
                lineas.append("gris = peso 0 (menos de 0.005); escala de 0 a 1")
            dibujo.append(q)
        for vista in vistas:
            t = time.time()
            leyenda = "\n".join([lineas[0], lineas[1] + " · " + vista] + lineas[2:])
            img = dibujar(dibujo, vista, args.tam, encuadres[vista], args.alambre,
                          (list(guias) if args.guias else []) + marcas, leyenda,
                          rango=(0.0, 1.0) if valores_peso is not None else None, sin_valor="peso 0",
                          umbral_gris=0.005 if valores_peso is not None else None)
            ruta = os.path.join(carpeta, "{}_{}{}_{}.png".format(base, etiqueta, sufijo, vista))
            guardar_png(img, ruta)
            tiempos.append(time.time() - t)
            hechas.append(("{} · {}".format(lineas[1], vista), img))
            print("  {:.2f} s  {}".format(tiempos[-1], ruta))
            if etiqueta not in etiquetas:
                etiquetas.append(etiqueta)
        if pose is not None and rig:
            c.restablecer()
    if args.hoja and hechas:
        ruta = os.path.join(carpeta, "{}_{}{}_hoja.png".format(base, "-".join(etiquetas), sufijo))
        n = len(hechas)
        hoja(hechas, n if n <= 3 else int(math.ceil(math.sqrt(n))), ruta, titulo=base)
        print("  hoja:", ruta)
    if tiempos:
        print("Imágenes: {}, {:.2f} s de media (máx. {:.2f} s)".format(len(tiempos), sum(tiempos) / len(tiempos),
                                                                         max(tiempos)))
    if fallos:
        print("RESULTADO: FALLO ({} sin hacer: {})".format(len(fallos), " / ".join(f[:80] for f in fallos)))
        raise SystemExit(1)
    print("RESULTADO: OK")


if __name__ == "__main__":
    try:
        main()
    except SystemExit as salida:  # argparse (--help o argumentos mal puestos)
        sys.stdout.flush()
        os._exit(salida.code if isinstance(salida.code, int) else (0 if salida.code is None else 1))
    except Exception:  # noqa: BLE001 - que mayapy no se quede colgado
        import traceback
        traceback.print_exc()
        print("RESULTADO: FALLO")
        sys.stdout.flush()
        os._exit(1)
    sys.stdout.flush()
    os._exit(0)
