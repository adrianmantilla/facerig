"""Icono de FaceRig (línea blanca fina sobre negro, como el resto de herramientas de Adrián)."""

import os

TRAZO = ('<path d="M12 3c-4 0-6.8 3.3-6.8 7.6 0 4.9 3.2 10.4 6.8 10.4s6.8-5.5 6.8-10.4C18.8 6.3 16 3 12 3z"/>'
         '<path d="M7.9 8.3l2.5-.6M13.6 7.7l2.5.6"/>'
         '<circle cx="9.3" cy="10.6" r="1"/><circle cx="14.7" cy="10.6" r="1"/>'
         '<path d="M9.2 15.6q2.8 2 5.6 0"/>'
         '<path d="M12 12.2v1.6"/>')
NOMBRE = "facerig_32.png"


def svg(color="#ffffff", grosor=0.85, fondo="#161616", radio=5):
    base = ""
    trazos = TRAZO
    if fondo:
        base = '<rect x="0" y="0" width="24" height="24" rx="{}" fill="{}" stroke="none"/>'.format(radio, fondo)
        trazos = '<g transform="translate(3.6 3.6) scale(0.7)">{}</g>'.format(TRAZO)
        grosor = grosor / 0.7
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24">{}'
            '<g fill="none" stroke="{}" stroke-width="{}" stroke-linecap="round" stroke-linejoin="round">{}</g>'
            '</svg>').format(base, color, grosor, trazos)


def pixmap(lado=32, fondo="#161616"):
    from facerig.qt import QtCore, QtGui, QtSvg
    if QtSvg is None:
        return None
    render = QtSvg.QSvgRenderer(QtCore.QByteArray(svg(fondo=fondo).encode("utf-8")))
    mapa = QtGui.QPixmap(lado, lado)
    mapa.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(mapa)
    p.setRenderHint(QtGui.QPainter.Antialiasing, True)
    render.render(p)
    p.end()
    return mapa


def asegurar_icono(carpeta):
    ruta = os.path.join(carpeta, NOMBRE)
    if not os.path.isfile(ruta):
        os.makedirs(carpeta, exist_ok=True)
        m = pixmap(32)
        if m is not None:
            m.save(ruta)
    return ruta.replace("\\", "/")
