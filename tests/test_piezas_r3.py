"""Reconocer las piezas con la boca abierta, la mandíbula girada, la lengua inclinada y la cabeza girada; en escenas
con muchas mallas, nodos de malla vacíos o dos piezas en el mismo nodo; y sin tocar las piezas con el rig hecho.

La detección se prueba con las mallas de prueba de ``test_piezas`` (movidas y giradas como la mandíbula o la cabeza
de verdad). Lo de Maya se prueba sin Maya, con lo que hace falta de ``cmds`` hecho a mano, como en
``test_integracion``; con Maya de verdad, en los scripts de medida.
"""

import math
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from facerig import deteccion
from facerig.errores import ErrorFaceRig
from test_piezas import COMPLETA, MORDIDA, Caja, Elipsoide, Varias, escena_completa

D = 20.0 - MORDIDA            # de los ojos a la boca, en vertical (Y_OJO - MORDIDA): la medida de la cara
BISAGRA = (0.0, 16.0, -0.5)   # por donde gira la mandíbula: detrás y por encima de los dientes, cerca de la oreja
CENTRO = (0.0, 16.0, 0.0)     # el de la cabeza: por donde gira entera
NOMBRES = {"cabeza": "cabeza_geo", "ojo_L": "L_ojo_geo", "ojo_R": "R_ojo_geo", "dientes_sup": "dientes_sup_geo",
           "dientes_inf": "dientes_inf_geo", "lengua": "lengua_geo"}


# --- mallas movidas y giradas ---------------------------------------------------------------------------------

def _giro(eje, grados):
    a = math.radians(grados)
    c, s = math.cos(a), math.sin(a)
    if eje == "x":
        return ((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c))
    if eje == "y":
        return ((c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c))
    return ((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0))


def _por(R, v):
    return tuple(sum(R[i][j] * v[j] for j in range(3)) for i in range(3))


def _traspuesta(R):
    return tuple(tuple(R[j][i] for j in range(3)) for i in range(3))


def _esquinas(m):
    """Puntos que dan la caja de la malla aunque se gire: las esquinas de las cajas y la superficie entera de los
    elipsoides (``forma`` no llega a los polos)."""
    if isinstance(m, Movida):
        return [m._mundo(p) for p in _esquinas(m.malla)]
    if isinstance(m, Varias):
        return [p for parte in m.partes for p in _esquinas(parte)]
    if isinstance(m, Elipsoide) and m.corte is None:
        salida = []
        for i in range(13):
            lat = math.pi * (i / 12.0 - 0.5)
            for j in range(24):
                lon = 2 * math.pi * j / 24.0
                salida.append((m.c[0] + m.r[0] * math.cos(lat) * math.cos(lon), m.c[1] + m.r[1] * math.sin(lat),
                               m.c[2] + m.r[2] * math.cos(lat) * math.sin(lon)))
        return salida
    (x0, y0, z0), (x1, y1, z1) = m.caja()
    return [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]


class Movida(object):
    """Una malla de prueba girada ``R`` alrededor de ``pivote`` y luego movida ``d``: la mandíbula abierta, la cabeza
    girada. Los rayos se miran en la malla de antes (girar no cambia las distancias)."""

    def __init__(self, malla, R=None, pivote=(0.0, 0.0, 0.0), d=(0.0, 0.0, 0.0)):
        self.malla, self.R = malla, R or _giro("x", 0.0)
        self.pivote, self.d = pivote, d

    def _mundo(self, v):
        w = _por(self.R, [v[k] - self.pivote[k] for k in range(3)])
        return tuple(w[k] + self.pivote[k] + self.d[k] for k in range(3))

    def _local(self, v):
        w = _por(_traspuesta(self.R), [v[k] - self.pivote[k] - self.d[k] for k in range(3)])
        return tuple(w[k] + self.pivote[k] for k in range(3))

    def caja(self):
        pts = [self._mundo(p) for p in _esquinas(self.malla)]
        return tuple(min(p[k] for p in pts) for k in range(3)), tuple(max(p[k] for p in pts) for k in range(3))

    def rayo(self, o, d):
        return self.malla.rayo(self._local(o), _por(_traspuesta(self.R), d))

    def forma(self):
        pts, caras = self.malla.forma()
        return [self._mundo(p) for p in pts], caras


def arcada_honda(arriba, dientes=10):
    """Una arcada como las de las cabezas de prueba: de los incisivos a las muelas, casi tan honda como ancha (fondo
    0,5 D y ancho 0,7 D; las de ``test_piezas.arcada`` tienen la mitad de fondo), con la encía en un trozo que sigue
    a los dientes. Con la mandíbula girada, la de abajo se va hacia atrás, pero sigue debajo de la de arriba, como en
    una cabeza de verdad."""
    dientes_, encia = [], []
    for i in range(dientes):
        x = -2.3 + 4.6 * i / (dientes - 1)
        z = 7.6 - 0.64 * x * x
        if arriba:
            y0, y1, e0, e1 = MORDIDA, MORDIDA + 1.0, MORDIDA + 0.7, MORDIDA + 1.5
        else:
            y0, y1, e0, e1 = MORDIDA - 1.05, MORDIDA - 0.05, MORDIDA - 1.6, MORDIDA - 0.8
            z -= 0.2
        dientes_.append(Caja((x - 0.25, y0, z - 0.6), (x + 0.25, y1, z)))
        encia.append(Caja((x - 0.3, e0, z - 0.8), (x + 0.3, e1, z - 0.1)))  # por detrás del filo de delante
    return Varias(dientes_ + [Varias(encia, soldadas=True)])


def _escena(con_nombres):
    """La cabeza de ``test_piezas`` con las arcadas hondas (``arcada_honda``), con nombres o sin ellos: ``(escena,
    {pieza: malla})``."""
    esc = escena_completa()
    esc.mallas["polySurface4"], esc.mallas["polySurface5"] = arcada_honda(True), arcada_honda(False)
    if con_nombres:
        esc.mallas = {NOMBRES[p]: esc.mallas[n] for p, n in COMPLETA.items()}
    return esc, (NOMBRES if con_nombres else COMPLETA)


def _abrir(esc, piezas, grados=0.0, bajar=0.0):
    """La mandíbula abierta: los dientes de abajo y la lengua, girados ``grados`` por la bisagra y bajados."""
    for p in ("dientes_inf", "lengua"):
        if piezas[p] in esc.mallas:
            esc.mallas[piezas[p]] = Movida(esc.mallas[piezas[p]], _giro("x", grados), BISAGRA, (0.0, -bajar, 0.0))


def _girar_cabeza(esc, eje, grados):
    esc.mallas = {n: Movida(m, _giro(eje, grados), CENTRO) for n, m in esc.mallas.items()}


class BocaAbierta(unittest.TestCase):
    def test_mandibula_bajada(self):
        """La mandíbula bajada hasta 0,65 D: con o sin nombres, cada pieza en su sitio."""
        for bajar in (0.1 * D, 0.3 * D, 0.5 * D, 0.65 * D):
            for con_nombres in (False, True):
                esc, piezas = _escena(con_nombres)
                _abrir(esc, piezas, bajar=bajar)
                self.assertEqual(esc.reconocer().piezas, piezas, (bajar, con_nombres))

    def test_mandibula_girada(self):
        """La mandíbula girada por la bisagra de 5 a 25 grados (y bajada un poco)."""
        for grados in (5, 10, 15, 20, 25):
            for con_nombres in (False, True):
                esc, piezas = _escena(con_nombres)
                _abrir(esc, piezas, grados, bajar=0.02 * grados)
                self.assertEqual(esc.reconocer().piezas, piezas, (grados, con_nombres))

    def test_lengua_inclinada(self):
        """La lengua levantada por delante (sale de la boca o toca el paladar) sigue siendo la lengua: se mira por sus
        ejes, no por cómo cae en su caja."""
        for grados in (-30, -20, 20):
            esc, piezas = _escena(False)
            lengua = esc.mallas[piezas["lengua"]]
            esc.mallas[piezas["lengua"]] = Movida(lengua, _giro("x", grados), (0.0, MORDIDA - 0.9, 5.0))
            _abrir(esc, piezas, 15, bajar=0.3)
            self.assertEqual(esc.reconocer().piezas, piezas, grados)

    def test_lengua_con_nombre_levantada(self):
        """Con la boca abierta y la lengua levantada hacia el paladar (pasa de la mordida), la que se llama lengua sigue
        siendo la lengua."""
        for subir in (3.0, 3.5):
            esc, piezas = _escena(True)
            _abrir(esc, piezas, 20, bajar=0.4)
            esc.mallas[piezas["lengua"]] = Movida(esc.mallas[piezas["lengua"]], d=(0.0, subir, 0.0))
            self.assertEqual(esc.reconocer().piezas, piezas, subir)

    def test_solo_una_arcada_con_la_mandibula_girada(self):
        """Sin los de arriba, la arcada de abajo girada no se parte en dos (ni la encía con los dientes de delante es
        otra arcada): son los de abajo, con o sin nombre."""
        for con_nombres in (False, True):
            esc, piezas = _escena(con_nombres)
            del esc.mallas[piezas["dientes_sup"]]
            _abrir(esc, piezas, 25, bajar=0.5)
            r = esc.reconocer()
            self.assertEqual(r.piezas.get("dientes_inf"), piezas["dientes_inf"], con_nombres)
            self.assertNotIn("dientes_sup", r.piezas)

    def test_arcada_con_nombre_no_se_parte(self):
        """Una malla que se llama como una arcada es una arcada, aunque la mandíbula girada la deje con forma de
        dos."""
        esc, piezas = _escena(True)
        _abrir(esc, piezas, 25, bajar=0.5)
        r = esc.reconocer()
        self.assertEqual(r.piezas["dientes_sup"], "dientes_sup_geo")
        self.assertEqual(r.piezas["dientes_inf"], "dientes_inf_geo")

    def test_dientes_juntos_con_la_boca_abierta(self):
        """Las dos arcadas en una malla y la de abajo bajada con la mandíbula: las dos piezas son ella."""
        for grados, bajar in ((0, 0.3 * D), (15, 0.5), (25, 0.5)):
            esc, _ = _escena(False)
            sup, inf = esc.mallas.pop("polySurface4"), esc.mallas.pop("polySurface5")
            abajo = Movida(inf, _giro("x", grados), BISAGRA, (0.0, -bajar, 0.0))
            esc.mallas["polySurface9"] = Varias(sup.partes + [abajo])
            esc.mallas["polySurface6"] = Movida(esc.mallas["polySurface6"], _giro("x", grados), BISAGRA,
                                                (0.0, -bajar, 0.0))
            r = esc.reconocer()
            self.assertEqual(r.piezas, dict(COMPLETA, dientes_sup="polySurface9", dientes_inf="polySurface9"),
                             (grados, bajar))

    def test_dientes_juntos_se_reparten_enteros(self):
        """Las dos arcadas en una malla, con la de abajo girada por la bisagra hasta 30°: se va hacia atrás y sus
        fondos casi no se solapan con los de la de arriba, pero cada arcada sigue entera (``arcadas`` y
        ``reparto_arcadas``, que usa el skin): ninguna muela de abajo se queda con la cabeza."""
        for grados in (0, 10, 20, 25, 30):
            for bajar in (0.02 * grados, 0.5):
                ps, cs = arcada_honda(True).forma()
                pi, ci = Movida(arcada_honda(False), _giro("x", grados), BISAGRA, (0.0, -bajar, 0.0)).forma()
                n = len(ps)
                puntos = list(ps) + list(pi)
                caras = [list(c) for c in cs] + [[i + n for i in c] for c in ci]
                partes = deteccion.arcadas(puntos, caras)
                self.assertIsNotNone(partes, (grados, bajar))
                self.assertEqual(sorted(partes[0]), list(range(n)), (grados, bajar))
                self.assertEqual(sorted(partes[1]), list(range(n, len(puntos))), (grados, bajar))
                self.assertEqual(deteccion.reparto_arcadas(puntos, caras, MORDIDA), set(range(n)), (grados, bajar))

    def test_el_nombre_desempata(self):
        """Dos mallas iguales donde van los dientes de abajo (una copia encima de la otra): la que se llama así."""
        for copia in ("a_copia", "z_copia"):
            esc, piezas = _escena(True)
            _abrir(esc, piezas, 15, bajar=0.3)
            esc.mallas[copia] = esc.mallas["dientes_inf_geo"]
            self.assertEqual(esc.reconocer().piezas["dientes_inf"], "dientes_inf_geo", copia)


class CabezaGirada(unittest.TestCase):
    def test_de_lado_y_cabeceando(self):
        """La cabeza entera girada 20 grados a un lado o arriba y abajo, con la boca cerrada o abierta."""
        for eje in ("y", "x"):
            for grados in (-20, 20):
                for abierta in (0, 15):
                    for con_nombres in (False, True):
                        esc, piezas = _escena(con_nombres)
                        _abrir(esc, piezas, abierta, bajar=0.02 * abierta)
                        _girar_cabeza(esc, eje, grados)
                        self.assertEqual(esc.reconocer().piezas, piezas, (eje, grados, abierta, con_nombres))


class MuchasMallas(unittest.TestCase):
    def test_mil_mallas_lejos(self):
        """Mil cubos lejos de la cabeza (un decorado, un personaje entero) no cambian nada ni lo hacen lento: cada
        malla se mira contra las que tiene cerca, no contra todas."""
        esc = escena_completa()
        for i in range(1000):
            x = 100.0 + i % 50
            esc.mallas["relleno_cubo_{}".format(i)] = Caja((x - 0.5, -0.5, -0.5), (x + 0.5, 0.5, 0.5))
        t0 = time.time()
        r = esc.reconocer()
        self.assertEqual(r.piezas, COMPLETA)
        self.assertLess(time.time() - t0, 1.5)

    def test_mil_mallas_debajo(self):
        """Un cuerpo de mil piezas debajo de la cabeza (ropa, botones...): tampoco."""
        esc = escena_completa()
        for i in range(1000):
            x, z = -12.0 + (i % 25), -6.0 + (i // 25) % 12
            y = -40.0 + 0.9 * (i // 300)
            esc.mallas["pieza_{}".format(i)] = Caja((x, y, z), (x + 0.8, y + 0.8 + 0.01 * (i % 7), z + 0.8))
        t0 = time.time()
        self.assertEqual(esc.reconocer().piezas, COMPLETA)
        self.assertLess(time.time() - t0, 1.5)


# --- lo de Maya, sin Maya ---------------------------------------------------------------------------------------

def _maya():
    """``deteccion_maya`` y ``api`` (se importan sin Maya; ``cmds`` está vacío y cada prueba pone lo que usa)."""
    from facerig import api, deteccion_maya
    return api, deteccion_maya


class NodosQueSeVen(unittest.TestCase):
    def test_los_grupos_se_miran_una_vez(self):
        """Mil mallas dentro de los mismos grupos: cada grupo se mira una vez, no una por malla."""
        _, dm = _maya()
        mirados = []

        def atributo(nodo, atributo, defecto):
            mirados.append(nodo)
            return False if (nodo, atributo) == ("|oculto", "visibility") else defecto

        vistos = {}
        with mock.patch.object(dm, "_atributo", atributo):
            self.assertTrue(all(dm._se_ve("|ropa|capa|m{0}|m{0}Shape".format(i), vistos) for i in range(1000)))
            self.assertFalse(dm._se_ve("|oculto|m|mShape", vistos))
        self.assertEqual(mirados.count("|ropa"), 4)  # visibility, lodVisibility, template, overrideEnabled
        self.assertEqual(mirados.count("|ropa|capa"), 4)

    def test_atada_mira_los_grupos_una_vez(self):
        """``atada`` con ``vistos``: mil mallas dentro de los mismos grupos preguntan una vez por cada grupo; una
        restricción en un grupo de encima ata a todas las de dentro."""
        _, dm = _maya()
        preguntas = []

        def conexiones(nodo, **_):
            preguntas.append(nodo)
            if nodo == "|rig":  # una restricción en el grupo de arriba del todo
                return ["|rig.translateX", "rig_parentConstraint1.constraintTranslateX"]
            return ["{}.drawOverride".format(nodo), "capa.drawInfo"] if nodo.endswith("capa") else []

        with mock.patch.object(dm.cmds, "listConnections", conexiones, create=True), \
                mock.patch.object(dm.cmds, "listHistory", lambda *a, **k: [], create=True), \
                mock.patch.object(dm.cmds, "ls", lambda n, **k: [n] if isinstance(n, str) else [], create=True), \
                mock.patch.object(dm.cmds, "nodeType", lambda n: "parentConstraint" if "Constraint" in n
                                  else "transform", create=True), \
                mock.patch.object(dm.cmds, "listRelatives", lambda n, **k: None if k.get("shapes") else
                                  ([n.rsplit("|", 1)[0]] if n.count("|") > 1 else None), create=True), \
                mock.patch.object(dm.malla_maya, "transform_de", lambda n: n), \
                mock.patch.object(dm.malla_maya, "forma_de", lambda t: t + "|" + t.split("|")[-1] + "Shape"):
            vistos = {}
            self.assertFalse(any(dm.atada("|ropa|capa|m{}".format(i), vistos) for i in range(1000)))
            self.assertTrue(dm.atada("|rig|brazo|pulsera", vistos))
            self.assertFalse(dm.atada("|ropa|capa|otra"))  # sin ``vistos``, como antes
        self.assertEqual(preguntas.count("|ropa"), 2)  # una con ``vistos`` y otra sin
        self.assertEqual(preguntas.count("|ropa|capa"), 2)
        self.assertEqual(preguntas.count("|rig"), 1)

    def test_respaldos_y_grupos_de_facerig(self):
        _, dm = _maya()
        respaldos = {"|originales_facerig_GRP|cara_frRespaldo", "|copia_marcada"}
        self.assertTrue(dm._forma_de_facerig("|originales_facerig_GRP|cara_frRespaldo|caraShape", respaldos))
        self.assertTrue(dm._forma_de_facerig("|copia_marcada|copia_marcadaShape", respaldos))
        self.assertTrue(dm._forma_de_facerig("|ns:facerig_GRP|x|xShape", respaldos))
        self.assertFalse(dm._forma_de_facerig("|personaje|cabeza|cabezaShape", respaldos))


class NodosDeMallaVacios(unittest.TestCase):
    """Un nodo de malla sin vértices (``createNode mesh``): OpenMaya no lo abre. No se mira y se avisa de él."""

    def test_no_se_miran_y_quedan_para_avisar(self):
        _, dm = _maya()
        vertices = {"|cabeza|cabezaShape": 500, "|malla_vacia|malla_vaciaShape": 0}
        with mock.patch.object(dm, "_formas_visibles", lambda *a: sorted(vertices)), \
                mock.patch.object(dm, "_vertices", lambda f: vertices[f]), \
                mock.patch.object(dm.cmds, "listRelatives", lambda n, **k: [n.rsplit("|", 1)[0]], create=True), \
                mock.patch.object(dm.malla_maya, "caja", lambda f: ((0, 0, 0), (1, 1, 1))):
            c = dm.Candidatas()
        self.assertEqual(c.vacias, ["|malla_vacia|malla_vaciaShape"])
        self.assertEqual(c.info, {"|cabeza": (((0, 0, 0), (1, 1, 1)), 500)})

    def test_vertices_sin_geometria(self):
        _, dm = _maya()

        def no_la_abre(*_):
            raise ValueError("object is incompatible with MFnMesh constructor")

        with mock.patch.object(dm.om, "MFnMesh", no_la_abre, create=True), \
                mock.patch.object(dm.malla_maya, "dag", lambda f: f):
            self.assertEqual(dm._vertices("|malla_vacia|malla_vaciaShape"), 0)

    def test_no_se_puede_asignar(self):
        from facerig.ajustes import Ajustes
        api, dm = _maya()
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        c = api.Controlador(Ajustes(carpeta))
        with mock.patch.object(api.Controlador, "construido", lambda c: False), \
                mock.patch.object(api.malla_maya, "es_malla", lambda n: True), \
                mock.patch.object(dm, "vacia", lambda n: True), \
                mock.patch.object(api.escena, "escribir", lambda *a: self.fail("no se guarda nada")):
            with self.assertRaises(ErrorFaceRig) as e:
                c.asignar("dientes_inf", "malla_vacia")
        self.assertEqual(e.exception.clave, "error_malla_vacia")
        self.assertEqual(e.exception.valores, {"nombre": "malla_vacia"})


class DosPiezasEnUnNodo(unittest.TestCase):
    """``deteccion_maya.elegir``: de las formas reconocidas a los transforms; cada pieza queda como la única malla de
    su nodo (si no, el skin del rig no se puede hacer)."""

    def _elegir(self, piezas, partes, formas):
        """``formas``: las formas de malla de cada transform, en orden (la primera es la que mira FaceRig)."""
        _, dm = _maya()
        hechos = []

        def separar(forma):
            hechos.append(("separar", forma))
            return "|" + dm._sin_shape(forma)

        def relativos(n, **k):
            return list(formas.get(n, [])) if k.get("shapes") else [n.rsplit("|", 1)[0]]

        with mock.patch.object(dm.cmds, "listRelatives", relativos, create=True), \
                mock.patch.object(dm.cmds, "ls", lambda n, **k: [n] if n else [], create=True), \
                mock.patch.object(dm.malla_maya, "forma_de", lambda t: (formas.get(t) or [None])[0]), \
                mock.patch.object(dm, "separar", separar):
            return dm.elegir(piezas, partes) + (hechos,)

    def test_las_dos_arcadas_en_un_nodo(self):
        """La de abajo pasa a su nodo; la encía de abajo, que estaba en el mismo, también, y sigue siendo su parte."""
        piezas = {"cabeza": "|cabeza|cabezaShape", "dientes_sup": "|DENTADURA_SUP|DENTADURA_SUPShape",
                  "dientes_inf": "|DENTADURA_SUP|DENTADURA_INFShape"}
        formas = {"|cabeza": ["|cabeza|cabezaShape"], "|iris_L": ["|iris_L|iris_LShape"],
                  "|DENTADURA_SUP": ["|DENTADURA_SUP|DENTADURA_SUPShape", "|DENTADURA_SUP|DENTADURA_INFShape",
                                     "|DENTADURA_SUP|encia_infShape"]}
        salida, partes, separadas, hechos = self._elegir(
            piezas, {"dientes_inf": ["|DENTADURA_SUP|encia_infShape"], "ojo_L": ["|iris_L|iris_LShape"]}, formas)
        self.assertEqual(salida, {"cabeza": "|cabeza", "dientes_sup": "|DENTADURA_SUP", "dientes_inf": "|DENTADURA_INF"})
        self.assertEqual(separadas, [("dientes_inf", "|DENTADURA_SUP", "|DENTADURA_INF"),
                                     (None, "|DENTADURA_SUP", "|encia_inf")])
        self.assertEqual(hechos, [("separar", "|DENTADURA_SUP|DENTADURA_INFShape"),
                                  ("separar", "|DENTADURA_SUP|encia_infShape")])
        self.assertEqual(partes, {"dientes_inf": ["|encia_inf"], "ojo_L": ["|iris_L"]})

    def test_se_queda_la_que_ya_era_la_primera(self):
        piezas = {"dientes_sup": "|D|supShape", "dientes_inf": "|D|infShape"}
        salida, _, separadas, hechos = self._elegir(piezas, {}, {"|D": ["|D|infShape", "|D|supShape"]})
        self.assertEqual(salida, {"dientes_sup": "|sup", "dientes_inf": "|D"})
        self.assertEqual(hechos, [("separar", "|D|supShape")])

    def test_se_queda_la_que_se_llama_como_el_nodo(self):
        """Aunque no sea la primera forma: así ningún nodo se queda con el nombre de otra pieza."""
        piezas = {"dientes_sup": "|DENTADURA_SUP|DENTADURA_SUPShape",
                  "dientes_inf": "|DENTADURA_SUP|DENTADURA_INFShape"}
        salida, _, separadas, hechos = self._elegir(
            piezas, {}, {"|DENTADURA_SUP": ["|DENTADURA_SUP|DENTADURA_INFShape", "|DENTADURA_SUP|DENTADURA_SUPShape"]})
        self.assertEqual(salida, {"dientes_sup": "|DENTADURA_SUP", "dientes_inf": "|DENTADURA_INF"})
        self.assertEqual(separadas, [("dientes_inf", "|DENTADURA_SUP", "|DENTADURA_INF")])
        self.assertEqual(hechos, [("separar", "|DENTADURA_SUP|DENTADURA_INFShape")])

    def test_copia_sin_nombres_repetidos(self):
        """En la copia de respaldo de un nodo de dos formas, la que se llama como la que pasa a su propio nodo cambia de
        nombre (dos nodos con el mismo nombre corto no se pueden seleccionar por su nombre); la otra, no."""
        _, dm = _maya()
        copia = "|originales_facerig_GRP|DENTADURA_SUP_frRespaldo"
        formas = [copia + "|DENTADURA_SUP_frRespaldoShape", copia + "|DENTADURA_INFShape"]
        cuantos = {"DENTADURA_SUP_frRespaldoShape": 1, "DENTADURA_INFShape": 2}
        renombradas = []
        with mock.patch.object(dm.cmds, "listRelatives", lambda n, **k: list(formas), create=True), \
                mock.patch.object(dm.cmds, "ls", lambda n, **k: ["x"] * cuantos[n], create=True), \
                mock.patch.object(dm.cmds, "rename", lambda a, b: renombradas.append((a, b)), create=True):
            dm._sin_nombres_repetidos(copia)
        self.assertEqual(renombradas, [(copia + "|DENTADURA_INFShape", "DENTADURA_SUP_frRespaldoShape#")])

    def test_nombre_del_nodo_nuevo(self):
        _, dm = _maya()
        self.assertEqual(dm._sin_shape("|cara|ns:DENTADURA_INFShape"), "DENTADURA_INF")
        self.assertEqual(dm._sin_shape("|cara|DENTADURA_INFShape1"), "DENTADURA_INF1")
        self.assertEqual(dm._sin_shape("|cara|polySurface3"), "polySurface3_malla")

    def test_dientes_juntos_y_una_malla_de_mas(self):
        """Las dos arcadas en una misma forma no se separan; una malla de más en el nodo de una pieza (aunque sea la
        primera) pasa a su nodo."""
        piezas = {"dientes_sup": "|D|DShape", "dientes_inf": "|D|DShape", "lengua": "|L|lenguaShape"}
        salida, _, separadas, hechos = self._elegir(piezas, {}, {"|D": ["|D|DShape"],
                                                                 "|L": ["|L|restoShape", "|L|lenguaShape"]})
        self.assertEqual(salida, {"dientes_sup": "|D", "dientes_inf": "|D", "lengua": "|L"})
        self.assertEqual(separadas, [(None, "|L", "|resto")])
        self.assertEqual(hechos, [("separar", "|L|restoShape")])

    def test_copia_del_ojo_en_su_nodo(self):
        """Una copia ×4 del ojo como primera forma de su nodo (CHICO REALISTA_SOLO_UV): se queda el ojo."""
        salida, partes, separadas, hechos = self._elegir({"ojo_L": "|OJO|OJOShape"}, {},
                                                         {"|OJO": ["|OJO|OJOShape1", "|OJO|OJOShape"]})
        self.assertEqual(salida, {"ojo_L": "|OJO"})
        self.assertEqual(separadas, [(None, "|OJO", "|OJO1")])
        self.assertEqual(partes, {})


class UsarSeleccion(unittest.TestCase):
    def test_deja_una_malla_en_el_nodo(self):
        """«Usar selección» con un nodo de dos mallas: la pieza es la primera y la otra pasa a su nodo, con aviso."""
        from facerig.ajustes import Ajustes
        from facerig.i18n import t
        api, dm = _maya()
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        c = api.Controlador(Ajustes(carpeta))
        datos = {"mallas": {}, "a_mano": [], "modulos": []}
        avisos, separadas = [], []

        def una_malla(forma):
            separadas.append(forma)
            return {"|D|infShape": "|inf"}

        def poner(d, clave, nodo):
            d["mallas"][clave] = nodo.split("|")[-1]
            return d["mallas"][clave]

        with mock.patch.object(api.Controlador, "construido", lambda c: False), \
                mock.patch.object(api.Controlador, "datos", lambda c: datos), \
                mock.patch.object(api.Controlador, "_buscar_partes", lambda c, d: None), \
                mock.patch.object(api.Controlador, "_accesorios_sin_piezas", lambda c, d: None), \
                mock.patch.object(api.malla_maya, "es_malla", lambda n: True), \
                mock.patch.object(api.malla_maya, "forma_de", lambda n: "|D|supShape"), \
                mock.patch.object(api.malla_maya, "transform_de", lambda n: n.rsplit("|", 1)[0]), \
                mock.patch.object(dm, "vacia", lambda n: False), mock.patch.object(dm, "una_malla", una_malla), \
                mock.patch.object(dm, "poner", poner), \
                mock.patch.object(api.cmds, "ls", lambda n, **k: [n], create=True), \
                mock.patch.object(api.cmds, "warning", avisos.append, create=True), \
                mock.patch.object(api.escena, "escribir", lambda d: None):
            self.assertEqual(c.asignar("dientes_sup", "D"), "D")
        self.assertEqual(separadas, ["|D|supShape"])
        self.assertEqual(datos["mallas"], {"dientes_sup": "D"})
        self.assertEqual(avisos, ["FaceRig: " + t("aviso_malla_separada", nombre="D", nuevo="inf")])


class ArreglarFormas(unittest.TestCase):
    """«Arreglar» las formas de más (``_arreglar_formas``) en una escena de antes en la que las dos arcadas eran dos
    formas del mismo nodo y las dos piezas, ese nodo: separada la de abajo, se vuelven a reconocer los dientes entre
    los dos nodos (si no, la de abajo se quedaría fuera del rig y no seguiría a la mandíbula)."""

    def _arreglar(self, mallas_datos, sobrantes):
        from facerig.ajustes import Ajustes
        api, dm = _maya()
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        c = api.Controlador(Ajustes(carpeta))
        datos = {"mallas": dict(mallas_datos), "a_mano": [], "modulos": []}
        seleccion, avisos, separadas, detectados = ["|otra_cosa"], [], [], []

        def ls(*args, **kwargs):
            if kwargs.get("selection"):
                return list(seleccion)
            return list(args[0]) if isinstance(args[0], list) else [args[0]]

        def select(*args, **kwargs):
            seleccion[:] = [] if kwargs.get("clear") else list(args[0])

        def separar(forma):
            separadas.append(forma)
            return "|" + forma.split("|")[-1].replace("Shape", "")

        with mock.patch.object(api.Controlador, "datos", lambda c: datos), \
                mock.patch.object(api.Controlador, "detectar", lambda c: detectados.append(list(seleccion))), \
                mock.patch.object(api.malla_maya, "es_malla", lambda n: True), \
                mock.patch.object(api.malla_maya, "transform_de", lambda n: n), \
                mock.patch.object(api.malla_maya, "formas_sobrantes", lambda n: sobrantes.pop(n, [])), \
                mock.patch.object(api.malla_maya, "respaldo", lambda n: None), \
                mock.patch.object(dm, "separable", lambda n: True), \
                mock.patch.object(dm, "separar", separar), \
                mock.patch.object(api.cmds, "ls", ls, create=True), \
                mock.patch.object(api.cmds, "select", select, create=True), \
                mock.patch.object(api.cmds, "getAttr", lambda a: False, create=True), \
                mock.patch.object(api.cmds, "warning", avisos.append, create=True):
            c._arreglar_formas([m for k, m in mallas_datos.items() if k != "union"])
        return separadas, detectados, avisos, seleccion

    def test_nodo_de_dos_piezas(self):
        from facerig.i18n import t
        separadas, detectados, avisos, seleccion = self._arreglar(
            {"cabeza": "|cab", "dientes_sup": "|D", "dientes_inf": "|D"}, {"|D": ["|D|infShape"]})
        self.assertEqual(separadas, ["|D|infShape"])
        self.assertEqual(detectados, [["|D", "|inf"]])  # se reconoce entre los dos nodos
        self.assertEqual(seleccion, ["|otra_cosa"])  # y la selección vuelve a ser la de antes
        self.assertIn("FaceRig: " + t("aviso_formas_varias_piezas", nombre="D", piezas="dientes de arriba y dientes "
                                      "de abajo"), avisos)

    def test_nodo_de_una_pieza(self):
        """Una malla de más en el nodo de una sola pieza pasa a su nodo, sin volver a reconocer nada."""
        separadas, detectados, avisos, _ = self._arreglar(
            {"cabeza": "|cab", "dientes_sup": "|D", "dientes_inf": "|I"}, {"|D": ["|D|restoShape"]})
        self.assertEqual(separadas, ["|D|restoShape"])
        self.assertEqual(detectados, [])
        self.assertEqual(len(avisos), 1)


class ConElRigHecho(unittest.TestCase):
    """Con el rig hecho, «Reconocer piezas», «Usar selección» y × no cambian las piezas: antes, volver a guías."""

    def setUp(self):
        from facerig.ajustes import Ajustes
        api, _ = _maya()
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        self.c = api.Controlador(Ajustes(self.carpeta))
        parche = mock.patch.object(api.Controlador, "construido", lambda c: True)
        parche.start()
        self.addCleanup(parche.stop)

    def _error(self, accion, *args):
        with self.assertRaises(ErrorFaceRig) as e:
            accion(*args)
        self.assertEqual(e.exception.clave, "error_piezas_con_rig")

    def test_asignar_y_quitar(self):
        for clave in ("cabeza", "ojo_L", "dientes_inf", "lengua", "union"):
            self._error(self.c.asignar, clave, "malla")
            self._error(self.c.quitar, clave)

    def test_los_accesorios_si(self):
        api, _ = _maya()
        with mock.patch.object(api.Controlador, "_anadir_accesorios", lambda c, n=None: "PELO"), \
                mock.patch.object(api.Controlador, "_quitar_accesorios", lambda c: None):
            self.assertEqual(self.c.asignar("accesorios"), "PELO")
            self.c.quitar("accesorios")

    def test_reconocer_mira_pero_no_cambia_nada(self):
        api, dm = _maya()
        datos = {"mallas": {}, "a_mano": [], "modulos": []}

        def no(*args, **kwargs):
            raise AssertionError("con el rig hecho no se toca la escena")

        self.c._avisos_piezas = ["de antes"]
        with mock.patch.object(api.cmds, "ls", lambda *a, **k: [], create=True), \
                mock.patch.object(api.Controlador, "datos", lambda c: datos), \
                mock.patch.object(dm, "sigue", lambda *a, **k: None), \
                mock.patch.object(dm, "reconocer", lambda *a: ({"cabeza": "|c|cShape"}, {}, None, [])), \
                mock.patch.object(dm, "elegir", no), mock.patch.object(api.escena, "escribir", no):
            self._error(self.c.detectar)
        self.assertEqual(self.c.avisos_piezas(), [])


class Avisos(unittest.TestCase):
    def test_mallas_vacias_y_piezas_separadas(self):
        from facerig.i18n import t
        api, _ = _maya()
        avisos = api.avisos_mallas(["|malla_vacia|malla_vaciaShape", "|polySurface1|polySurfaceShape1"],
                                   [("dientes_inf", "|cara|DENTADURA_SUP", "|cara|DENTADURA_INF"),
                                    (None, "|cara|OJO", "|cara|OJO1")])
        self.assertEqual(avisos, [t("aviso_mallas_vacias", n=2, mallas="malla_vacia, polySurface1"),
                                  t("aviso_pieza_separada", pieza=t("pieza_dientes_inf"), nombre="DENTADURA_SUP",
                                    nuevo="DENTADURA_INF"),
                                  t("aviso_malla_separada", nombre="OJO", nuevo="OJO1")])
        self.assertEqual(api.avisos_mallas([], []), [])
        muchas = api.avisos_mallas(["|v{0}|v{0}Shape".format(i) for i in range(30)], [])
        self.assertIn("…", muchas[0])


class OjosConSusPartes(unittest.TestCase):
    """El arreglo de los ojos (``reparar_maya.ojos``) mueve y escala con cada ojo sus partes (córnea, iris...)."""

    def setUp(self):
        from facerig import reparar_maya
        self.rm = reparar_maya

    def test_lo_que_se_mueve_con_el_ojo(self):
        """El ojo y sus partes, una vez cada uno; lo que cuelga de otro de ellos va con él."""
        with mock.patch.object(self.rm.cmds, "ls", lambda n, **k: [n], create=True), \
                mock.patch.object(self.rm.malla_maya, "transform_de", lambda n: n):
            self.assertEqual(self.rm._con_el_ojo("|g|OJO", ["|g|cornea", "|g|OJO|iris", "|g|cornea"]),
                             ["|g|OJO", "|g|cornea"])
            self.assertEqual(self.rm._con_el_ojo("|g|OJO"), ["|g|OJO"])

    def test_las_partes_se_escalan_y_mueven_con_el(self):
        """Con copia de cada una; el ojo, con el pivote en su centro nuevo; la parte, con el suyo donde iba."""
        hechos = []
        pivotes = {"|iris": (1.0, 0.0, 1.0)}

        def xform(t, query=False, **k):
            if query:
                return list(pivotes[t])
            hechos.append(("pivote", t, [round(x, 6) for x in k["pivots"]]))

        with mock.patch.object(self.rm.cmds, "ls", lambda n, **k: [n], create=True), \
                mock.patch.object(self.rm.cmds, "xform", xform, create=True), \
                mock.patch.object(self.rm.cmds, "scale", lambda f, *a, **k: hechos.append(("escala", a[2], f)),
                                  create=True), \
                mock.patch.object(self.rm.cmds, "move", lambda x, y, z, t, **k: hechos.append(("mover", t, (x, y, z))),
                                  create=True), \
                mock.patch.object(self.rm.cmds, "makeIdentity", lambda *a, **k: None, create=True), \
                mock.patch.object(self.rm.malla_maya, "transform_de", lambda n: n), \
                mock.patch.object(self.rm.malla_maya, "respaldo", lambda t: hechos.append(("copia", t))), \
                mock.patch.object(self.rm.malla_maya, "soltar_animacion", lambda t: None):
            self.rm._mover_ojo("|OJO", ((1.0, 0.0, 0.0), 1.0), ((2.0, 0.0, 0.0), 0.5), ["|iris"])
        for t in ("|OJO", "|iris"):
            self.assertIn(("copia", t), hechos)
            self.assertIn(("escala", t, 0.5), hechos)
            self.assertIn(("mover", t, (1.0, 0.0, 0.0)), hechos)
        self.assertEqual([h for h in hechos if h[0] == "pivote"][-3:],
                         [("pivote", "|OJO", [2.0, 0.0, 0.0]), ("pivote", "|iris", [1.0, 0.0, 0.0]),
                          ("pivote", "|iris", [2.0, 0.0, 0.5])])

    def test_parte_conectada_no_se_mueve_nada(self):
        """Una parte con una restricción no se puede congelar: error antes de mover ningún ojo."""
        movidos = []
        with mock.patch.object(self.rm.cmds, "ls", lambda n, **k: [n], create=True), \
                mock.patch.object(self.rm.malla_maya, "transform_de", lambda n: n), \
                mock.patch.object(self.rm, "_movida", lambda t: t == "|iris_R"), \
                mock.patch.object(self.rm, "_base", lambda c: movidos.append(("base", c))), \
                mock.patch.object(self.rm, "_mover_ojo", lambda *a: movidos.append(a)):
            with self.assertRaises(ErrorFaceRig) as e:
                self.rm.ojos("|cabeza", {"L": "|OJO_L", "R": "|OJO_R"}, {"R": ["|iris_R"]})
        self.assertEqual(e.exception.clave, "error_pieza_conectada")
        self.assertEqual(e.exception.valores, {"nombre": "iris_R"})
        self.assertEqual(movidos, [])


class PanelConElRigHecho(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6 import QtWidgets
        from falsos import ControladorFalso
        from facerig.ajustes import Ajustes
        from facerig.panel import PanelFaceRig
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        ajustes = Ajustes(self.carpeta)
        ajustes["modo"] = "avanzado"
        self.c = ControladorFalso(ajustes, os.path.join(self.carpeta, "poses.json"))
        self.p = PanelFaceRig(self.c)
        self.p.show()

    def tearDown(self):
        self.p.cerrar()
        self.p.close()
        self.p.deleteLater()

    def test_botones_de_las_piezas(self):
        from PySide6 import QtWidgets
        from facerig.i18n import t
        p = self.p
        p.ir_a(0)
        self.assertTrue(p.boton_reconocer.isEnabled())
        self.assertEqual(len(p.botones_piezas), 2 * 7)  # «Usar selección» y × de las seis piezas y la unión
        self.c.detectar()
        self.c.colocar_guias()
        self.c.construir()
        p.refrescar()
        self.assertFalse(p.boton_reconocer.isEnabled())
        self.assertEqual(p.boton_reconocer.toolTip(), t("rig_construido"))
        self.assertFalse(any(b.isEnabled() for b in p.botones_piezas))
        accesorios = [b for b in p.findChildren(QtWidgets.QPushButton) if b.toolTip() == t("accesorios_anadir_ayuda")]
        self.assertTrue(accesorios and all(b.isEnabled() for b in accesorios))  # los accesorios, sí
        self.c.volver_a_guias()
        p.refrescar()
        self.assertTrue(p.boton_reconocer.isEnabled())
        self.assertTrue(all(b.isEnabled() for b in p.botones_piezas))


if __name__ == "__main__":
    unittest.main()
