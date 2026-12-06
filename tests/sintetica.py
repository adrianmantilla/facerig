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
