"""Una cara de prueba con caras (sin Maya): una rejilla sobre la parte de delante de la cabeza sintética,
con el hueco de los ojos y la boca abierta (los labios separados), cerrada (labios unidos, con o sin pliegue)
o curvada (las comisuras más altas que el centro, como al sonreír)."""

import math

from facerig import reparar

import sintetica

X0, X1, Y0, Y1, PASO = -6.0, 6.0, 3.0, 19.0, 0.25
Y_BOCA, MEDIA_BOCA = 8.5, 2.4
OJO = (2.8, 13.5)


def _z(x, y, pliegue):
    z = sintetica.sobre(x, y)[2]
    if pliegue and abs(x) < MEDIA_BOCA:  # surco entre los labios
        z -= pliegue * (1.0 - (x / MEDIA_BOCA) ** 2) * math.exp(-((y - Y_BOCA) / 0.18) ** 2)
    return z


def cara(boca="abierta", curva=0.0, hueco=0.3, pliegue=0.0, ojos_tapados=False):
    """``reparar.Malla`` de la cara. ``boca``: "abierta" (labios separados ``hueco`` en el centro) o
    "cerrada" (la piel pasa de un labio a otro). ``curva``: cuánto suben las comisuras (y = curva · x²).
    ``ojos_tapados``: la piel no se abre en los ojos, sigue por encima del globo (como en cabezas hechas con
    IA)."""
    nx = int(round((X1 - X0) / PASO)) + 1
    ny = int(round((Y1 - Y0) / PASO)) + 1
    j_boca = int(round((Y_BOCA - Y0) / PASO))
    puntos, indice = [], {}
    for j in range(ny):
        for i in range(nx):
            x, y = X0 + i * PASO, Y0 + j * PASO
            y += curva * min(x * x, MEDIA_BOCA * MEDIA_BOCA) * math.exp(-((y - Y_BOCA) / 1.2) ** 2)
            indice[(i, j)] = len(puntos)
            puntos.append((x, y, _z(x, y, pliegue)))
    abajo = {}
    if boca == "abierta":  # los vértices de la línea de la boca, sin las comisuras, se duplican abajo
        for i in range(nx):
            x = X0 + i * PASO
            if abs(x) < MEDIA_BOCA - 1e-9:
                v = indice[(i, j_boca)]
                u = 1.0 - (x / MEDIA_BOCA) ** 2
                p = puntos[v]
                abajo[v] = len(puntos)
                puntos.append((p[0], p[1] - hueco / 2.0 * u, p[2]))
                puntos[v] = (p[0], p[1] + hueco / 2.0 * u, p[2])
    caras = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            cx, cy = X0 + (i + 0.5) * PASO, Y0 + (j + 0.5) * PASO
            if ((cx - OJO[0] * (1 if cx > 0 else -1)) / 1.0) ** 2 + ((cy - OJO[1]) / 0.45) ** 2 < 1.0 \
                    and not ojos_tapados:
                continue  # hueco del ojo
            c = [indice[(i, j)], indice[(i + 1, j)], indice[(i + 1, j + 1)], indice[(i, j + 1)]]
            if j + 1 == j_boca:  # fila de debajo de la boca: usa los vértices de abajo
                c = [abajo.get(v, v) if k >= 2 else v for k, v in enumerate(c)]
            caras.append(c)
    if ojos_tapados:  # lo que queda dentro del hueco, sobre la esfera del ojo
        for lado, ((ex, ey, ez), r) in ojos().items():
            for k, (x, y, z) in enumerate(puntos):
                if ((x - ex) / 1.0) ** 2 + ((y - ey) / 0.45) ** 2 < 0.8:
                    puntos[k] = (x, y, ez + math.sqrt(max(r * r - (x - ex) ** 2 - (y - ey) ** 2, 0.0)))
    return reparar.Malla(puntos, caras)


def ojos():
    z = sintetica.sobre(*OJO)[2] - 1.2
    return {"L": ((OJO[0], OJO[1], z), 1.2), "R": ((-OJO[0], OJO[1], z), 1.2)}


def guias(curva=0.0):
    """Guías de la cabeza sintética con la boca de esta cara (labios a ±0,3 de la línea, comisuras en su
    sitio)."""
    pos = dict(sintetica.guias())
    y_com = Y_BOCA + curva * MEDIA_BOCA * MEDIA_BOCA
    pos["C_labio_sup"] = (0.0, Y_BOCA + 0.3, sintetica.sobre(0.0, Y_BOCA + 0.3)[2])
    pos["C_labio_inf"] = (0.0, Y_BOCA - 0.3, sintetica.sobre(0.0, Y_BOCA - 0.3)[2])
    pos["L_comisura"] = (MEDIA_BOCA, y_com, sintetica.sobre(MEDIA_BOCA, y_com)[2])
    pos["R_comisura"] = (-MEDIA_BOCA, y_com, pos["L_comisura"][2])
    return pos
