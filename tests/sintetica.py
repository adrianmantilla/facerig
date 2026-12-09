"""Una cabeza de prueba sin Maya: puntos sobre un elipsoide, simétricos en X, con rasgos."""

import math

from facerig import plantillas

RX, RY, RZ = 8.0, 11.0, 9.0
CENTRO = (0.0, 11.0, 0.0)


def puntos(n_lat=48, n_lon=64):
    salida = []
    for i in range(1, n_lat):
        a = math.pi * i / n_lat
        for j in range(n_lon):
            b = 2 * math.pi * j / n_lon
            x = RX * math.sin(a) * math.sin(b)
            y = CENTRO[1] + RY * math.cos(a)
            z = RZ * math.sin(a) * math.cos(b)
            salida.append((round(x, 9), y, z))
    return salida


def normales(pts):
    salida = []
    for x, y, z in pts:
        n = (x / RX ** 2, (y - CENTRO[1]) / RY ** 2, z / RZ ** 2)
        l = math.sqrt(sum(c * c for c in n)) or 1.0
        salida.append(tuple(c / l for c in n))
    return salida


def caja():
    return ((-RX, CENTRO[1] - RY, -RZ), (RX, CENTRO[1] + RY, RZ))


def sobre(x, y):
    """Punto de la superficie delantera en (x, y)."""
    u = 1.0 - (x / RX) ** 2 - ((y - CENTRO[1]) / RY) ** 2
    return (x, y, RZ * math.sqrt(max(u, 0.0)))


def rasgos(plantilla="realista"):
    ojo = (2.8, 13.5, sobre(2.8, 13.5)[2] - 1.2)
    return {"caja": caja(), "ojos": {"L": (ojo, 1.2), "R": ((-ojo[0], ojo[1], ojo[2]), 1.2)},
            "boca": {"izq": sobre(2.4, 8.5), "der": sobre(-2.4, 8.5), "arriba": sobre(0, 8.65),
                     "abajo": sobre(0, 8.35), "hueco": 0.3},
            "nariz": (0.0, 10.8, RZ + 1.0)}


def guias(plantilla="realista"):
    pos, _ = plantillas.estimar(rasgos(plantilla), plantilla)
    return pos


def x_craneo(y, z):
    """X (> 0) de la piel del elipsoide en (y, z), o None si el rayo de lado no lo toca."""
    u = 1.0 - ((y - CENTRO[1]) / RY) ** 2 - (z / RZ) ** 2
    return RX * math.sqrt(u) if u > 0.0 else None


# oreja de prueba (lado +X): una aleta separada del cráneo por un hueco y, debajo, un lóbulo pegado
ALETA_Y, ALETA_Z = (10.0, 13.5), (-2.0, -0.5)
LOBULO_Y, LOBULO_Z = (9.5, 10.0), (-1.6, -0.9)
HUECO, GROSOR, LOBULO = 0.4, 0.25, 0.5


def rejilla_lateral(oreja=True, pegada=False, paso=0.2):
    """Rayos de lado (desde +X) sobre la cabeza sintética, como ``guias_maya.rejilla_lateral``: la rejilla alrededor
    del ojo con las X de los cortes de fuera hacia dentro. Con ``oreja``, una aleta (``pegada``: maciza, sin hueco
    detrás) y un lóbulo pegado debajo."""
    ojo, r = rasgos()["ojos"]["L"]
    D = ojo[1] - 8.5
    ys = [ojo[1] - 1.3 * D + i * paso for i in range(int(2.0 * D / paso) + 1)]
    zs = [-RZ + j * paso for j in range(int((ojo[2] - r + RZ) / paso) + 1)]
    filas = []
    for y in ys:
        fila = []
        for z in zs:
            x = x_craneo(y, z)
            if x is None:
                fila.append([])
                continue
            if oreja and ALETA_Y[0] <= y <= ALETA_Y[1] and ALETA_Z[0] <= z <= ALETA_Z[1]:
                fuera = x + HUECO + GROSOR
                fila.append([fuera, -x] if pegada else [fuera, x + HUECO, x, -x])
            elif oreja and LOBULO_Y[0] <= y < LOBULO_Y[1] and LOBULO_Z[0] <= z <= LOBULO_Z[1]:
                fila.append([x + LOBULO, -x])
            else:
                fila.append([x, -x])
        filas.append(fila)
    return {"y": ys, "z": zs, "x": filas}
