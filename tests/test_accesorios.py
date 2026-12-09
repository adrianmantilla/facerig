"""Accesorios (``deteccion``): lo que va pegado a la cabeza sin ser una pieza (pelo, cejas, pestañas, barba...). Sin
Maya: mallas hechas de puntos."""

import math
import unittest

from facerig import deteccion

# la cabeza de prueba: 20 de ancho, 30 de alto (con el cuello) y 22 de fondo, apoyada en el origen
CABEZA = ((-10.0, 0.0, -11.0), (10.0, 30.0, 11.0))


def _caja(puntos):
    return (tuple(min(p[k] for p in puntos) for k in range(3)), tuple(max(p[k] for p in puntos) for k in range(3)))


def _malla(puntos):
    return (_caja(puntos), puntos)


def _casquete(radio=(11.5, 10.0, 12.5), centro=(0.0, 21.0, -0.5), y_min=10.0, n=24):
    """Una melena: media esfera algo mayor que el cráneo que cae por los lados y por detrás hasta ``y_min``."""
    puntos = []
    for i in range(n + 1):
        polar = math.pi * i / n
        for j in range(n):
            az = 2.0 * math.pi * j / n
            p = (centro[0] + radio[0] * math.sin(polar) * math.cos(az), centro[1] + radio[1] * math.cos(polar),
                 centro[2] + radio[2] * math.sin(polar) * math.sin(az))
            if p[1] >= y_min and not (p[2] > 4.0 and p[1] < 24.0):  # la cara, al aire
                puntos.append(p)
    return puntos


def _pestanas(x=3.5, y=21.0, z=6.0):
    """Unas pestañas: un arco pequeño delante del ojo."""
    return [(x + 1.5 * math.cos(a), y + 0.6 * math.sin(a), z + 0.3 * math.sin(a))
            for a in (math.pi * k / 10 for k in range(11))]


def _cuerpo():
    """Un torso con cuello que se mete en la cabeza: casi todo queda debajo."""
    puntos = []
    for k in range(40):
        y = -60.0 + 64.0 * k / 39.0  # del suelo de la cadera hasta dentro del cuello
        ancho = 6.0 if y > -2.0 else 20.0
        for a in range(12):
            ang = 2.0 * math.pi * a / 12
            puntos.append((ancho * math.cos(ang), y, 0.6 * ancho * math.sin(ang)))
    return puntos


class Reconocer(unittest.TestCase):
    def test_melena_que_se_sale_un_poco(self):
        pelo = _casquete()
        caja = _caja(pelo)
        self.assertGreater(caja[1][1], CABEZA[1][1])  # se sale por arriba, por los lados y por detrás
        self.assertLess(caja[0][2], CABEZA[0][2])
        self.assertTrue(deteccion.es_accesorio(CABEZA, caja, pelo))

    def test_pestanas_cejas_y_resto_pequeno(self):
        self.assertTrue(deteccion.es_accesorio(CABEZA, *_malla(_pestanas())))
        cuero = [(5.1, 26.9, 1.9), (5.4, 26.9, 2.6), (5.5, 27.4, 2.6), (5.1, 27.4, 1.9)]  # 4 vértices sueltos
        self.assertTrue(deteccion.es_accesorio(CABEZA, *_malla(cuero)))

    def test_cuerpo_suelo_y_decorado_no(self):
        self.assertFalse(deteccion.es_accesorio(CABEZA, *_malla(_cuerpo())))
        suelo = [(-200.0, -60.0, -200.0), (200.0, -60.0, -200.0), (200.0, -60.0, 200.0), (-200.0, -60.0, 200.0)]
        self.assertFalse(deteccion.es_accesorio(CABEZA, *_malla(suelo)))
        # un pedestal en el que se apoya la cabeza: la toca, pero casi entero queda debajo
        pedestal = [(x, y, z) for x in (-12.0, 12.0) for y in (-40.0, -20.0, 0.5) for z in (-12.0, 12.0)]
        self.assertFalse(deteccion.es_accesorio(CABEZA, *_malla(pedestal)))
        # un bastón que cruza por delante de la cara de arriba abajo
        baston = [(14.0, y, 8.0) for y in range(-80, 60, 2)]
        self.assertFalse(deteccion.es_accesorio(CABEZA, *_malla(baston)))

    def test_lejos_no_toca(self):
        # pequeño, pero apartado de la cabeza (otra cabeza al lado, un objeto de la mesa...)
        lejos = [(p[0] + 40.0, p[1], p[2]) for p in _pestanas()]
        self.assertFalse(deteccion.es_accesorio(CABEZA, *_malla(lejos)))
        # dentro de la caja ampliada 1,3 pero sin tocar la ampliada 1,2: tampoco
        casi = [(12.8, 15.0, 0.0), (12.9, 15.5, 0.2)]
        self.assertFalse(deteccion.toca_cabeza(CABEZA, _caja(casi)))
        self.assertFalse(deteccion.es_accesorio(CABEZA, *_malla(casi)))

    def test_sin_vertices(self):
        self.assertFalse(deteccion.es_accesorio(CABEZA, CABEZA, []))

    def test_casi_todos_dentro(self):
        # el 90 % dentro de la caja ampliada vale; menos, no
        dentro = [(0.0, 15.0, 0.0)] * 9
        fuera = [(0.0, -50.0, 0.0)]
        self.assertTrue(deteccion.es_accesorio(CABEZA, *_malla(dentro + fuera)))
        self.assertFalse(deteccion.es_accesorio(CABEZA, *_malla(dentro[:8] + fuera * 2)))

    def test_lista_por_nombre(self):
        mallas = {"pelo": _malla(_casquete()), "cuerpo": _malla(_cuerpo()), "L_pestanas": _malla(_pestanas()),
                  "R_pestanas": _malla(_pestanas(x=-3.5))}
        self.assertEqual(deteccion.accesorios(CABEZA, mallas), ["L_pestanas", "R_pestanas", "pelo"])
        self.assertEqual(deteccion.accesorios(CABEZA, {}), [])


if __name__ == "__main__":
    unittest.main()
