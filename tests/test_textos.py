"""Todas las claves de texto que usa el código existen en es.json (y no sobra ninguna)."""

import glob
import json
import os
import re
import unittest

from facerig import formas, plantillas, poses

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARPETA = os.path.join(RAIZ, "scripts", "facerig")


def _es():
    with open(os.path.join(CARPETA, "i18n", "es.json"), encoding="utf-8") as f:
        return json.load(f)


def claves_usadas():
    usadas = set()
    rutas = glob.glob(os.path.join(CARPETA, "*.py")) + [os.path.join(RAIZ, "instalar.py")]
    for ruta in rutas:
        with open(ruta, encoding="utf-8") as f:
            texto = f.read()
        usadas |= set(re.findall(r'\bt\(\s*"([a-zA-Z0-9_]+)"', texto))
        usadas |= set(re.findall(r'ErrorFaceRig\("([a-z_]+)"', texto))
        usadas |= set(re.findall(r'\("(cmd_[a-z_]+)", "', texto))
        usadas |= set(re.findall(r'_seccion\(capa, "([a-z_]+)"', texto))
        usadas |= set(re.findall(r'_pregunta\("([a-z_]+)", "([a-z_]+)"', texto) and
                      [c for par in re.findall(r'_pregunta\("([a-z_]+)", "([a-z_]+)"', texto) for c in par])
        usadas |= set(re.findall(r'self\._hecho\([^,]+, "([a-z_]+)"', texto))
    # claves que se forman al vuelo
    from facerig import panel  # noqa: F401  (comprueba que se importa)
    from facerig.panel import MODULOS, PASOS, PIEZAS, ZONAS_POSE
    usadas |= {"paso_" + p for p in PASOS} | {"ayuda_" + p for p in PASOS}
    usadas |= {"pieza_" + p for p in PIEZAS + ("union",)}
    usadas |= {"plantilla_" + p for p in plantillas.PLANTILLAS} | {"boca_cerrada", "boca_entreabierta"}
    usadas |= {"modulo_" + m for m in MODULOS} | {"modulo_{}_ayuda".format(m) for m in MODULOS}
    usadas |= {"zona_" + (z or "toda") for z in ZONAS_POSE} | {"zona_" + z for z in plantillas.ZONAS}
    usadas |= {"zona_" + f.zona for f in formas.FORMAS}
    usadas |= {"guia_" + g.base for g in plantillas.GUIAS}
    usadas |= {"forma_" + n for n in formas.lista(cerrar_labios=True)}
    usadas |= {"estado_" + e for e in ("partida", "esculpida", "espejo", "importada", "edicion", "anterior")}
    usadas |= {"pose_" + n for n in poses.INCLUIDAS}
    usadas.add("pose_acento")  # la pose de los acentos del editor de pistas
    from facerig import picker
    from facerig.panel import ATRIBUTOS_BOCA, ATRIBUTOS_OJOS, ZONAS_PANEL
    usadas |= {x for h in picker.TIRADORES for x in (h.nombre, h.eje_x, h.eje_y, h.corto) if x}
    usadas |= {clave for _, clave, _, _ in picker.TARJETAS} | {clave for clave, _ in picker.COLUMNAS}
    usadas |= {"lado_corto_L", "lado_corto_R"}
    from facerig import comprobaciones
    usadas |= {"arreglo_" + a for a in comprobaciones.ORDEN_ARREGLOS}
    usadas |= {texto for _, texto in ATRIBUTOS_BOCA} | {texto + "_ayuda" for _, texto in ATRIBUTOS_BOCA}
    usadas |= {texto for _, _, texto, _, _ in ATRIBUTOS_OJOS} | {texto + "_ayuda" for _, _, texto, _, _ in ATRIBUTOS_OJOS}
    usadas |= {"zona_" + z for z in ZONAS_PANEL if z}
    from facerig import autocomprobar
    usadas |= set(autocomprobar.TEXTOS)
    return {u for u in usadas if not u.endswith("_")}


def claves_de_comprobaciones():
    from facerig import comprobaciones
    with open(comprobaciones.__file__, encoding="utf-8") as f:
        texto = f.read()
    estados = {"BIEN": "bien", "AVISO": "aviso", "ERROR": "error"}
    return {"{}_{}".format(c, estados[e]) for c, e in re.findall(r'_r\("([a-z_]+)", (BIEN|AVISO|ERROR)', texto)}


class Textos(unittest.TestCase):
    def test_no_falta_ninguna(self):
        es = _es()
        faltan = sorted((claves_usadas() | claves_de_comprobaciones()) - set(es))
        self.assertEqual(faltan, [])

    def test_no_sobra_ninguna(self):
        sobran = sorted(set(_es()) - claves_usadas() - claves_de_comprobaciones())
        self.assertEqual(sobran, [])

    def test_valores_con_formato(self):
        for clave, texto in _es().items():
            self.assertIsInstance(texto, str, clave)
            self.assertTrue(texto.strip(), clave)
            self.assertEqual(texto.count("{"), texto.count("}"), clave)

    def test_sin_profesor(self):
        for texto in _es().values():
            self.assertNotRegex(texto.lower(), r"profesor|alumn|aula")


if __name__ == "__main__":
    unittest.main()
