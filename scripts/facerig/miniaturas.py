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
    "risa": ["M6 5.6Q8.5 4.4 11 5.6M13 5.6Q15.5 4.4 18 5.6", "M7 10.5Q8.5 8.8 10 10.5M14 10.5Q15.5 8.8 17 10.5",
             "M7 14.5Q12 14 17 14.5Q15.5 21 12 21Q8.5 21 7 14.5Z"],
    "grito": ["M6 5L11 7.4M13 7.4L18 5"] + OJOS + ["M8 14Q12 13 16 14L15.4 21Q12 22 8.6 21Z"],
    "terror": ["M6 6Q8.5 4 11 4.4M13 4.4Q15.5 4 18 6", ("elipse", 8.5, 10, 2.1, 2.1), ("elipse", 15.5, 10, 2.1, 2.1),
               ("punto", 8.5, 10, 0.6), ("punto", 15.5, 10, 0.6), "M7 16Q12 14 17 16Q12 21 7 16Z"],
    "rabia": ["M6 4.8L11 8M13 8L18 4.8", "M7 10.4L10 10M14 10L17 10.4", ("punto", 8.5, 10.9, 0.8),
              ("punto", 15.5, 10.9, 0.8), "M7 15L17 15L16 18.5L8 18.5Z", "M7.5 16.8L16.5 16.8"],
    "mueca": ["M6 6.4Q8.5 5.6 11 4.8M13 4.8Q15.5 5.6 18 6.4", "M7 10Q8.5 9 10 10M14 10Q15.5 9 17 10",
              "M6.5 15.5Q12 14.5 17.5 15.5Q12 19 6.5 15.5Z", "M7.5 16.4L16.5 16.4"],
    "puchero": ["M6 7.2Q8.5 6.4 11 5.2M13 5.2Q15.5 6.4 18 7.2"] + OJOS
               + ["M8.5 17.5Q12 15 15.5 17.5", "M9.5 18.2Q12 19.8 14.5 18.2"],
    "llanto": ["M6 7.2Q8.5 6.4 11 5.2M13 5.2Q15.5 6.4 18 7.2", "M7 10Q8.5 11.4 10 10M14 10Q15.5 11.4 17 10",
               "M8.5 12L8.5 14M15.5 12L15.5 14", "M7.5 18Q12 13.5 16.5 18Q12 19.5 7.5 18Z"],
    "aburrimiento": ["M6 6.8L11 6.8M13 6.8L18 6.8", "M7 10L10 10M14 10L17 10", ("punto", 8.5, 10.8, 0.8),
                     ("punto", 15.5, 10.8, 0.8), "M8.5 16.5L15.5 16.8"],
    "concentracion": ["M6 6L11 7.2M13 7.2L18 6", "M7 10L10 10M14 10L17 10", ("punto", 8.5, 10.6, 0.9),
                      ("punto", 15.5, 10.6, 0.9), "M8.5 16.4L15.5 16.4"],
    "verguenza": ["M6 6.4Q8.5 5.6 11 4.8M13 4.8Q15.5 5.6 18 6.4", ("punto", 8.5, 10.8, 1.0), ("punto", 15.5, 10.8, 1.0),
                  "M9 16Q12 18 15 16", "M5.5 13L7 12.4M6 13.8L7.6 13.2M16.4 12.4L18 13M16.9 13.2L18.5 13.8"],
    "guino": [CEJAS, ("punto", 8.5, 10, 1.1), "M14 10Q15.5 11.2 17 10", "M7.5 16Q12 18.5 16.5 14.8"],
    "picardia": ["M6 5Q8.5 3.8 11 5M13 6.8Q15.5 6.2 18 6.6", ("punto", 8.5, 10.3, 1.0), ("punto", 15.5, 10.3, 1.0),
                 "M7 9.6L10 9.6M14 9.8L17 9.8", "M8 16.4Q12 17.4 16.5 14.6"],
    "duda": ["M6 7.4L11 7M13 4.6Q15.5 3.4 18 4.8"] + OJOS + ["M9 16.4Q11.5 16 14 16.8"],
    "desprecio": ["M6 6.4L11 6.4M13 6.4L18 6.4", "M7 10L10 10M14 10L17 10", ("punto", 8.5, 10.7, 0.9),
                  ("punto", 15.5, 10.7, 0.9), "M8.5 16.6Q12 16.6 15.8 15.2"],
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


# --- la cara en directo (para el editor de pistas) ----------------------------------------------------------------

# canales que mira la cara en directo
CANALES_CARA = ("L_ceja_CTRL.translateY", "R_ceja_CTRL.translateY", "L_ceja_CTRL.rotateZ", "R_ceja_CTRL.rotateZ",
                "L_parpado_CTRL.parpadeo", "R_parpado_CTRL.parpadeo", "L_parpado_CTRL.translateY",
                "R_parpado_CTRL.translateY", "C_mandibula_CTRL.translateY", "L_comisura_CTRL.translateY",
                "R_comisura_CTRL.translateY", "L_comisura_CTRL.translateX", "R_comisura_CTRL.translateX",
                "C_boca_CTRL.vis_A", "C_boca_CTRL.vis_E", "C_boca_CTRL.vis_O", "C_boca_CTRL.vis_M",
                "C_boca_CTRL.fruncir_O", "C_boca_CTRL.fruncir_U", "C_cabeza_CTRL.rotateZ",
                "C_mirada_CTRL.translateX", "C_mirada_CTRL.translateY")


def cara(valores, lado=96, color="#dcdcdc", escala_mirada=1.0):
    """Una cara dibujada a partir de los valores de los canales (``{"control.canal": valor}``): cejas, ojos que
    parpadean y miran, y una boca que abre, sonríe y se redondea. Aproximada: para ver de un vistazo qué hace la
    línea en un fotograma."""
    from facerig.qt import QtCore, QtGui

    def v(clave, defecto=0.0):
        return float(valores.get(clave, defecto))
    mapa = QtGui.QPixmap(lado, lado)
    mapa.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(mapa)
    p.setRenderHint(QtGui.QPainter.Antialiasing, True)
    p.scale(lado / 24.0, lado / 24.0)
    p.translate(12, 12)
    p.rotate(-v("C_cabeza_CTRL.rotateZ") * 2.0)
    p.translate(-12, -12)
    lapiz = QtGui.QPen(QtGui.QColor(color), 1.3)
    lapiz.setCapStyle(QtCore.Qt.RoundCap)
    p.setPen(lapiz)
    p.setBrush(QtCore.Qt.NoBrush)
    p.drawEllipse(QtCore.QRectF(2.5, 1.5, 19, 21.5))
    mx = max(min(v("C_mirada_CTRL.translateX") / (0.1 * escala_mirada or 1.0), 1.0), -1.0)
    my = max(min(v("C_mirada_CTRL.translateY") / (0.1 * escala_mirada or 1.0), 1.0), -1.0)
    for lado_, x in (("L", 15.5), ("R", 8.5)):
        sube = max(min(v(lado_ + "_ceja_CTRL.translateY"), 1.0), -1.0)
        giro = v(lado_ + "_ceja_CTRL.rotateZ") / 30.0 * (1 if lado_ == "L" else -1)
        y = 7.0 - 1.6 * sube
        p.drawLine(QtCore.QPointF(x - 2.4, y + giro), QtCore.QPointF(x + 2.4, y - giro))
        cierre = max(v(lado_ + "_parpado_CTRL.parpadeo"), -v(lado_ + "_parpado_CTRL.translateY"), 0.0)
        alto = max(2.6 * (1.0 - min(cierre, 1.0)), 0.15)
        p.drawEllipse(QtCore.QRectF(x - 1.8, 10.2 - alto / 2, 3.6, alto))
        if alto > 0.6:
            p.setBrush(QtGui.QColor(color))
            p.drawEllipse(QtCore.QPointF(x + 0.7 * mx, 10.2 - 0.5 * my), 0.7, 0.7)
            p.setBrush(QtCore.Qt.NoBrush)
    abre = max(-v("C_mandibula_CTRL.translateY"), 0.0) * 4.0 + v("C_boca_CTRL.vis_A") * 1.2 \
        + v("C_boca_CTRL.vis_O") * 1.0 + v("C_boca_CTRL.vis_E") * 0.4
    abre *= 1.0 - min(v("C_boca_CTRL.vis_M"), 1.0)
    redondo = min(v("C_boca_CTRL.vis_O") + v("C_boca_CTRL.fruncir_O") + v("C_boca_CTRL.fruncir_U"), 1.0)
    sonrisa = (v("L_comisura_CTRL.translateY") + v("R_comisura_CTRL.translateY")) / 2.0
    ancho = 4.2 * (1.0 - 0.45 * redondo) + 0.8 * (v("L_comisura_CTRL.translateX") + v("R_comisura_CTRL.translateX"))
    ancho = max(ancho, 1.2)
    y = 17.0
    abre = min(abre, 4.0)
    curva = -2.2 * sonrisa
    arriba = QtGui.QPainterPath()
    arriba.moveTo(12 - ancho, y + curva)
    arriba.quadTo(12, y - abre * 0.25, 12 + ancho, y + curva)
    if abre > 0.3:
        arriba.quadTo(12, y + abre + curva * 0.3, 12 - ancho, y + curva)
        arriba.closeSubpath()
    else:
        arriba = QtGui.QPainterPath()
        arriba.moveTo(12 - ancho, y + curva)
        arriba.quadTo(12, y - curva * 0.6, 12 + ancho, y + curva)
    p.drawPath(arriba)
    p.end()
    return mapa
