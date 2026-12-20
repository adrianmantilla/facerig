"""Junta imágenes en una hoja de filas (Qt). Uso:
    mayapy hoja_comparar.py salida.png "Título" columnas etiqueta1=ruta1 etiqueta2=ruta2 ...
"""
import sys

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: F401

app = QtGui.QGuiApplication.instance() or QtGui.QGuiApplication(sys.argv[:1])
salida, titulo, columnas = sys.argv[1], sys.argv[2], int(sys.argv[3])
items = [a.split("=", 1) for a in sys.argv[4:]]
imgs = [(e, QtGui.QImage(r)) for e, r in items]
w = max(i.width() for _, i in imgs)
h = max(i.height() for _, i in imgs)
filas = (len(imgs) + columnas - 1) // columnas
cab = 50
hoja = QtGui.QImage(columnas * w, cab + filas * (h + 30), QtGui.QImage.Format_RGB32)
hoja.fill(QtGui.QColor(40, 42, 46))
p = QtGui.QPainter(hoja)
p.setPen(QtGui.QColor(235, 235, 235))
f = p.font()
f.setPointSize(20)
f.setBold(True)
p.setFont(f)
p.drawText(QtCore.QRect(0, 0, columnas * w, cab), QtCore.Qt.AlignCenter, titulo)
f.setPointSize(15)
p.setFont(f)
for k, (e, img) in enumerate(imgs):
    x, y = (k % columnas) * w, cab + (k // columnas) * (h + 30)
    p.drawText(QtCore.QRect(x, y, w, 30), QtCore.Qt.AlignCenter, e)
    p.drawImage(x, y + 30, img)
p.end()
hoja.save(salida)
print("RESULTADO: OK", salida)
