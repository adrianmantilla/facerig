"""Transfiere las formas de expresión de ICT FaceKit a otra cabeza por las guías de FaceRig (prototipo, numpy).

1. Encaje: una deformación suave (RBF poliarmónica, φ(r) = r, más una parte afín) que lleva las guías de la cabeza de
   ICT a las de la cabeza nueva; con ella, la piel de ICT queda encima de la nueva.
2. Correspondencia: cada vértice de la cabeza nueva toma los K vértices de ICT encajados más cercanos que miran
   hacia el mismo lado (normales), con pesos por distancia; lejos de la piel de ICT (más de LEJOS·D) no se mueve.
3. Movimiento: el delta de ICT, pasado por la jacobiana del encaje en ese punto (así se escala y se gira con la
   cara) y mezclado con esos pesos.

Uso: ``preparar(carpeta_FaceXModel, json_de_ICT_rigeada, salida.pkl)`` una vez; luego ``formas(fuente, puntos,
normales, pos, D)`` → ``{forma de FaceRig: (indices, deltas)}``.
"""

import os
import pickle
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ict  # noqa: E402

K = 4
LEJOS = (0.04, 0.10)        # en D: del todo hasta lo primero, nada desde lo segundo
FUERA = ("C_lengua_raiz", "C_lengua_punta", "C_cuello")   # guías que no se usan para encajar


def preparar(carpeta, json_ict, salida):
    import json
    datos = json.load(open(json_ict))
    pos = {k: tuple(v) for k, v in datos["guias"].items()}
    puntos, caras = ict.neutra(carpeta)
    a, b = ict.PIEL[0]
    piel = np.array(puntos[a:b + 1])
    fa, fb = ict.PIEL[1]
    normales = _normales(piel, [c for c in caras[fa:fb + 1]])
    formas_ict = sorted({x for v in ict.mapa().values() for x in v})
    deltas = {}
    for f in formas_ict:
        d = ict.deltas(carpeta, f, puntos)
        deltas[f] = (np.array(sorted(d), dtype=np.int64), np.array([d[i] for i in sorted(d)]))
    with open(salida, "wb") as s:
        pickle.dump({"piel": piel, "normales": normales, "pos": pos, "deltas": deltas, "mapa": ict.mapa()}, s)
    return salida


def _normales(p, caras):
    n = np.zeros_like(p)
    for c in caras:
        for k in range(len(c)):
            a, b, d = p[c[k - 1]], p[c[k]], p[c[(k + 1) % len(c)]]
            n[c[k]] += np.cross(d - b, a - b)
    largo = np.linalg.norm(n, axis=1, keepdims=True)
    return n / np.maximum(largo, 1e-12)


def leer(ruta):
    with open(ruta, "rb") as f:
        return pickle.load(f)


def _rbf(origen, destino):
    """Coeficientes (w, A) de la RBF φ(r) = r con parte afín, de ``origen`` (n×3) a ``destino``."""
    n = len(origen)
    r = np.linalg.norm(origen[:, None, :] - origen[None, :, :], axis=2)
    P = np.hstack([np.ones((n, 1)), origen])
    M = np.zeros((n + 4, n + 4))
    M[:n, :n] = r + 1e-9 * np.eye(n)
    M[:n, n:] = P
    M[n:, :n] = P.T
    rhs = np.zeros((n + 4, 3))
    rhs[:n] = destino
    sol = np.linalg.solve(M, rhs)
    return sol[:n], sol[n:]


def _aplicar(x, centros, w, A):
    r = np.linalg.norm(x[:, None, :] - centros[None, :, :], axis=2)
    return r @ w + A[0] + x @ A[1:]


def _jacobiana(x, centros, w, A):
    """J (m×3×3): dy_i/dx_j del encaje en cada punto."""
    dif = x[:, None, :] - centros[None, :, :]            # m×n×3
    r = np.maximum(np.linalg.norm(dif, axis=2), 1e-9)    # m×n
    grad = dif / r[:, :, None]                           # dφ/dx
    J = np.einsum("nk,mnj->mkj", w, grad)                # Σ w_n,k · ∂r_n/∂x_j
    return J + A[1:].T[None, :, :]


def formas(fuente, puntos, normales, pos, D, nombres_formas=None):
    claves = sorted(k for k in fuente["pos"] if k in pos and k not in FUERA)
    origen = np.array([fuente["pos"][k] for k in claves])
    destino = np.array([pos[k] for k in claves])
    w, A = _rbf(origen, destino)
    piel = _aplicar(fuente["piel"], origen, w, A)
    J = _jacobiana(fuente["piel"], origen, w, A)
    nf = np.einsum("mkj,mj->mk", np.linalg.inv(np.transpose(J, (0, 2, 1))), fuente["normales"])  # normales encajadas
    nf /= np.maximum(np.linalg.norm(nf, axis=1, keepdims=True), 1e-12)
    tp = np.asarray(puntos, dtype=float)
    tn = np.asarray(normales, dtype=float)
    # correspondencia: K vecinos con la normal hacia el mismo lado
    vecinos = np.zeros((len(tp), K), dtype=np.int64)
    pesos = np.zeros((len(tp), K))
    cerca = np.zeros(len(tp))
    trozo = 400
    for a in range(0, len(tp), trozo):
        q = tp[a:a + trozo]
        d2 = ((q[:, None, :] - piel[None, :, :]) ** 2).sum(axis=2)
        malas = (tn[a:a + trozo] @ nf.T) < 0.2
        d2[malas] = np.inf
        idx = np.argpartition(d2, K, axis=1)[:, :K]
        dd = np.sqrt(np.take_along_axis(d2, idx, axis=1))
        vecinos[a:a + trozo] = idx
        ww = 1.0 / np.maximum(dd, 1e-6 * D) ** 2
        pesos[a:a + trozo] = ww / ww.sum(axis=1, keepdims=True)
        cerca[a:a + trozo] = dd.min(axis=1)
    t = np.clip((cerca - LEJOS[0] * D) / ((LEJOS[1] - LEJOS[0]) * D), 0.0, 1.0)
    caida = 1.0 - t * t * (3.0 - 2.0 * t)
    salida = {}
    for forma_fr, de_ict in fuente["mapa"].items():
        if nombres_formas is not None and forma_fr not in nombres_formas:
            continue
        ds = np.zeros_like(fuente["piel"])
        for f in de_ict:
            idx, d = fuente["deltas"][f]
            ds[idx] += d
        dj = np.einsum("mkj,mj->mk", J, ds)              # el delta, encajado
        dt = (dj[vecinos] * pesos[:, :, None]).sum(axis=1) * caida[:, None]
        mov = np.abs(dt).sum(axis=1) > 1e-7 * D
        indices = np.nonzero(mov)[0]
        salida[forma_fr] = (indices.tolist(), [tuple(x) for x in dt[indices].tolist()])
    return salida


if __name__ == "__main__":
    print(preparar(sys.argv[1], sys.argv[2], sys.argv[3]))
