"""Miniaturas dibujadas de las poses (caras de línea clara sobre fondo oscuro) para la lista de poses.

Cada pose es una lista de trazos en un cuadro de 24 × 24: rutas con M, L, Q y Z, elipses y puntos.
Las poses propias (guardadas por el usuario) llevan una cara neutra.
"""

import re

CEJAS = "M6 6.5Q8.5 5.5 11 6.5M13 6.5Q15.5 5.5 18 6.5"
OJOS = [("punto", 8.5, 10, 1.1), ("punto", 15.5, 10, 1.1)]
OJOS_GRANDES = [("elipse", 8.5, 10, 1.9, 1.9), ("elipse", 15.5, 10, 1.9, 1.9)]

DIBUJOS = {
    "alegria": [CEJAS] + OJOS + ["M7 15Q12 20.5 17 15"],
    "sorpresa": ["M6 5Q8.5 3 11 5M13 5Q15.5 3 18 5"] + OJOS_GRANDES + [("elipse", 12, 17, 2.2, 2.8)],
    "tristeza": ["M6 7.4Q8.5 6.4 11 5.2M13 5.2Q15.5 6.4 18 7.4"] + OJOS + ["M7.5 18Q12 14 16.5 18"],
    "enfado": ["M6 5.2L11 7.6M13 7.6L18 5.2"] + OJOS + ["M8 17.2Q12 15.6 16 17.2"],
    "miedo": ["M6 6.2Q8.5 4.4 11 4.8M13 4.8Q15.5 4.4 18 6.2"] + OJOS_GRANDES
             + ["M7.5 16.5Q12 14.5 16.5 16.5Q12 19 7.5 16.5Z"],
    "asco": ["M6 7.4L11 6.8M13 5.4Q15.5 4.6 18 5.8"] + OJOS
            + ["M7.5 16.8Q10 15.2 12 16.2Q14 14.6 16.5 15.6", "M10.6 12.6L11.6 13.4L12.6 12.6"],
    "vis_A": [CEJAS] + OJOS + ["M9.5 14.2Q12 13.4 14.5 14.2Q15 20 12 20.6Q9 20 9.5 14.2Z"],
    "vis_E": [CEJAS] + OJOS + ["M7 15.2Q12 14 17 15.2Q12 18.6 7 15.2Z"],
    "vis_O": [CEJAS] + OJOS + [("elipse", 12, 17, 2.6, 3.0)],
    "vis_U": [CEJAS] + OJOS + [("elipse", 12, 16.8, 1.6, 1.8)],
    "vis_M": [CEJAS] + OJOS + ["M8 16.2Q12 17.4 16 16.2M8.6 17.6Q12 18.6 15.4 17.6"],
    "vis_F": [CEJAS] + OJOS + ["M7.6 15.4Q12 14.4 16.4 15.4M8.4 17.2Q12 16.2 15.6 17.2",
                               "M10 15.5L10 16.4M12 15.4L12 16.3M14 15.5L14 16.4"],
}
NEUTRA = [CEJAS] + OJOS + ["M8 16Q12 16.8 16 16"]

_FICHAS = re.compile(r"[MLQZ]|-?\d*\.?\d+")


def trazos(nombre):
    return DIBUJOS.get(nombre, NEUTRA)


def ruta(texto, QtCore, QtGui):
    """QPainterPath de una ruta sencilla (M, L, Q, Z)."""
    fichas = _FICHAS.findall(texto)
    camino = QtGui.QPainterPath()
    i, orden = 0, None
    while i < len(fichas):
        f = fichas[i]
        if f in "MLQZ":
            orden = f
            i += 1
            if f == "Z":
                camino.closeSubpath()
            continue
        n = [float(x) for x in fichas[i:i + (4 if orden == "Q" else 2)]]
        if orden == "M":
            camino.moveTo(n[0], n[1])
            orden = "L"
        elif orden == "L":
            camino.lineTo(n[0], n[1])
        elif orden == "Q":
            camino.quadTo(n[0], n[1], n[2], n[3])
        i += len(n)
    return camino


def pixmap(nombre, lado=40, color="#dcdcdc"):
    from facerig.qt import QtCore, QtGui
    mapa = QtGui.QPixmap(lado, lado)
    mapa.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(mapa)
    p.setRenderHint(QtGui.QPainter.Antialiasing, True)
    p.scale(lado / 24.0, lado / 24.0)
    lapiz = QtGui.QPen(QtGui.QColor(color), 1.5)
    lapiz.setCapStyle(QtCore.Qt.RoundCap)
    lapiz.setJoinStyle(QtCore.Qt.RoundJoin)
    for trazo in trazos(nombre):
        if isinstance(trazo, str):
            p.setPen(lapiz)
            p.setBrush(QtCore.Qt.NoBrush)
            p.drawPath(ruta(trazo, QtCore, QtGui))
        elif trazo[0] == "punto":
            p.setPen(QtCore.Qt.NoPen)
            p.setBrush(QtGui.QColor(color))
            p.drawEllipse(QtCore.QPointF(trazo[1], trazo[2]), trazo[3], trazo[3])
        else:
            p.setPen(lapiz)
            p.setBrush(QtCore.Qt.NoBrush)
            p.drawEllipse(QtCore.QPointF(trazo[1], trazo[2]), trazo[3], trazo[4])
    p.end()
    return mapa
