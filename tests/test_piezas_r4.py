"""Reconocer las piezas (ronda 4): la boca muy abierta (30° a 45°), la mandíbula a un lado, la lengua levantada hacia el
paladar o sacada, los dientes sueltos (cada diente en su malla), los ojos con nombres que confunden, un ojo con las
pestañas del otro y los dos ojos en una sola malla, que se parte en dos para el rig.

La detección se prueba con las mallas de prueba de ``test_piezas`` y ``test_piezas_r3`` (movidas y giradas como la
mandíbula de verdad); lo de Maya, sin Maya, con lo que hace falta de ``cmds`` hecho a mano.
"""

import shutil
import tempfile
import types
import unittest
from unittest import mock

from facerig import deteccion
from test_piezas import COMPLETA, MORDIDA, R_OJO, X_OJO, Y_OJO, Z_OJO, Caja, Elipsoide, Varias, escena_completa, ojo
from test_piezas_r3 import BISAGRA, D, Movida, _abrir, _escena, _giro, _girar_cabeza, _maya, arcada_honda


def _dientes_sueltos(arriba):
    """Una arcada honda (``arcada_honda``) partida en sus trozos, como la deja «Separar»: la encía (el trozo mayor) y
    cada diente en su malla."""
    partes = arcada_honda(arriba).partes
    return partes[-1], partes[:-1]


class BocaMuyAbierta(unittest.TestCase):
    def test_mandibula_girada_hasta_45(self):
        """Con la mandíbula girada de 30° a 45°, la de abajo se va hacia atrás y ya no queda debajo de la de arriba
        vista desde arriba: siguen siendo las dos arcadas (antes, desde 30°, faltaban), con nombres o sin ellos."""
        for grados in (30, 35, 40, 45):
            for con_nombres in (False, True):
                esc, piezas = _escena(con_nombres)
                _abrir(esc, piezas, grados, bajar=0.02 * grados)
                self.assertEqual(esc.reconocer().piezas, piezas, (grados, con_nombres))

    def test_sin_nada_en_medio_de_lado(self):
        """Abierta, la de abajo tiene que quedar debajo de la de arriba vista de frente y, vista de lado, a menos de
        FONDO_ABIERTA: una pieza ancha que queda muy atrás no es la arcada de abajo."""
        esc, piezas = _escena(False)
        _abrir(esc, piezas, 0, bajar=0.3 * D)
        vista = deteccion._Escena(esc.info(), esc.rayo, esc.forma)
        sup, inf = piezas["dientes_sup"], piezas["dientes_inf"]
        self.assertTrue(deteccion._sin_nada_en_medio(vista, sup, inf, [sup, inf], D))
        lejos = Movida(esc.mallas[inf], d=(0.0, 0.0, -(deteccion.FONDO_ABIERTA + 0.6) * D))
        esc.mallas[inf] = lejos
        vista = deteccion._Escena(esc.info(), esc.rayo, esc.forma)
        self.assertFalse(deteccion._sin_nada_en_medio(vista, sup, inf, [sup, inf], D))
        de_lado = Movida(arcada_honda(False), d=(3.0 * D, -0.3 * D, 0.0))
        esc.mallas[inf] = de_lado
        vista = deteccion._Escena(esc.info(), esc.rayo, esc.forma)
        self.assertFalse(deteccion._sin_nada_en_medio(vista, sup, inf, [sup, inf], D))

    def test_por_nombre_aunque_queden_lejos(self):
        """Muy abierta, la de abajo se va tan atrás que no parece debajo de la de arriba: si los nombres dicen cuál es
        la de arriba y cuál la de abajo, son ellas."""
        esc, piezas = _escena(True)
        _abrir(esc, piezas, 0, bajar=0.4 * D)
        esc.mallas[piezas["dientes_inf"]] = Movida(esc.mallas[piezas["dientes_inf"]],
                                                   d=(0.0, 0.0, -(deteccion.FONDO_ABIERTA + 0.3) * D))
        r = esc.reconocer()
        self.assertEqual(r.piezas["dientes_sup"], piezas["dientes_sup"])
        self.assertEqual(r.piezas["dientes_inf"], piezas["dientes_inf"])

    def test_mandibula_a_un_lado(self):
        """La mandíbula movida a un lado (0,25 D) y girada 8°: la de abajo y la lengua quedan lejos del eje, pero
        siguen siendo los dientes de abajo y la lengua (con los de arriba en su sitio)."""
        for con_nombres in (False, True):
            esc, piezas = _escena(con_nombres)
            for p in ("dientes_inf", "lengua"):
                esc.mallas[piezas[p]] = Movida(esc.mallas[piezas[p]], _giro("y", 8.0), BISAGRA, (0.25 * D, 0.0, 0.0))
            self.assertEqual(esc.reconocer().piezas, piezas, con_nombres)

    def test_a_un_lado_con_una_lengua_ancha(self):
        """Con la mandíbula girada a un lado, la caja de una lengua (larga) se ensancha más que la de la arcada: una
        lengua sin nombre de 0,82 del ancho de la arcada de abajo (como la de O4) pasaba de LENGUA_ARCADA y se perdía.
        Las dos se miden en su propio giro (``_de_lado``)."""
        esc, piezas = _escena(False)
        esc.mallas[piezas["lengua"]] = Caja((-2.13, MORDIDA - 1.2, 1.5), (2.13, MORDIDA - 0.55, 6.3))
        self.assertEqual(esc.reconocer().piezas, piezas)
        for p in ("dientes_inf", "lengua"):
            esc.mallas[piezas[p]] = Movida(esc.mallas[piezas[p]], _giro("y", 8.0), BISAGRA, (0.25 * D, 0.0, 0.0))
        self.assertEqual(esc.reconocer().piezas, piezas)

    def test_a_un_lado_un_palo_no_es_la_lengua(self):
        """Lo ancho se mide a lo largo del eje de lado a lado de la arcada de abajo, no en el giro de cada pieza: un
        palo cruzado en la boca (un cigarro, como en N3 y O1), de caja casi tan ancha como la arcada, es delgado en su
        propio giro y, sin lengua, se tomaba por ella al buscarla con la mandíbula a un lado."""
        esc = escena_completa()
        del esc.mallas[COMPLETA["lengua"]]
        palo = Caja((-0.35, MORDIDA - 0.65, 0.0), (0.35, MORDIDA + 0.05, 7.0))
        esc.mallas["palo"] = Movida(palo, _giro("y", 30.0), (0.0, MORDIDA - 0.3, 3.5))
        piezas = esc.reconocer().piezas
        self.assertEqual(piezas, {k: v for k, v in COMPLETA.items() if k != "lengua"})

    def test_a_un_lado_no_cambia_lo_que_ya_habia(self):
        """Lo que se busca lejos del eje solo se queda si encuentra más piezas sin cambiar las que ya había: una pieza
        apartada del eje sin los dientes de arriba no se toma por los de abajo."""
        esc, piezas = _escena(False)
        del esc.mallas[piezas["dientes_sup"]]
        esc.mallas[piezas["dientes_inf"]] = Movida(esc.mallas[piezas["dientes_inf"]], d=(0.25 * D, 0.0, 0.0))
        self.assertNotIn("dientes_inf", esc.reconocer().piezas)


class Lengua(unittest.TestCase):
    def _lengua(self, esc, piezas, **movida):
        esc.mallas[piezas["lengua"]] = Movida(esc.mallas[piezas["lengua"]], **movida)

    def test_levantada_hacia_el_paladar(self):
        """Sin nombre y con la boca abierta, la lengua levantada 30° hacia el paladar: su centro pasa 0,2 D de la
        mordida y lo más bajo de ella, 0,03 D (como en las cabezas de prueba con la lengua levantada). Sigue siendo la
        lengua (antes se perdía: el centro, como mucho 0,15 D, y nada por encima de la mordida)."""
        esc, piezas = _escena(False)
        _abrir(esc, {"dientes_inf": piezas["dientes_inf"], "lengua": None}, 0, bajar=0.3 * D)  # la lengua, aparte
        mordida = MORDIDA - deteccion.HUECO_MORDIDA[1] * D / 2.0  # abierta: un poco por debajo del filo de arriba
        subir = mordida + 0.03 * D - (MORDIDA - 1.2)
        self._lengua(esc, piezas, R=_giro("x", -30.0), pivote=(0.0, MORDIDA - 1.2, 3.2), d=(0.0, subir, 0.0))
        caja = esc.mallas[piezas["lengua"]].caja()
        self.assertGreater((caja[0][1] + caja[1][1]) / 2.0 - mordida, 0.15 * D)
        self.assertEqual(esc.reconocer().piezas.get("lengua"), piezas["lengua"])

    def test_por_encima_de_la_mordida_no(self):
        """Una pieza entera por encima de la mordida (lo más bajo de ella, más que LENGUA_RAIZ) no es la lengua, aunque
        tenga su forma y su centro no pase de LENGUA_MORDIDA."""
        esc = escena_completa()
        esc.mallas["polySurface6"] = Caja((-1.2, MORDIDA + 0.15 * D, 3.2), (1.2, MORDIDA + 0.25 * D, 6.9))
        self.assertNotIn("lengua", esc.reconocer().piezas)

    def test_sacada(self):
        """La lengua sacada hacia delante tiene el centro fuera de la boca: desde un poco más atrás, la cabeza la
        envuelve, y sigue siendo la lengua."""
        for con_nombres in (False, True):
            esc, piezas = _escena(con_nombres)
            _abrir(esc, piezas, 15, bajar=0.3)
            self._lengua(esc, piezas, d=(0.0, 0.0, 6.0))
            r = esc.reconocer()
            self.assertEqual(r.piezas.get("lengua"), piezas["lengua"], con_nombres)
            self.assertEqual(r.piezas["dientes_inf"], piezas["dientes_inf"], con_nombres)

    def test_un_diente_largo_no_es_la_lengua(self):
        """Sin nombre, una lengua es al menos tan ancha como una arcada (MIN_ANCHO_ARCADA): un diente suelto, largo
        y plano, no lo es."""
        esc = escena_completa()
        del esc.mallas["polySurface6"]
        esc.mallas["polySurface7"] = Caja((-0.3, MORDIDA - 1.2, 4.0), (0.3, MORDIDA - 0.9, 6.0))
        r = esc.reconocer()
        self.assertNotIn("lengua", r.piezas)
        self.assertEqual(r.piezas["dientes_inf"], "polySurface5")


class DientesSueltos(unittest.TestCase):
    def _escena(self, con_nombres=False, grados=0.0, bajar=0.0):
        """Las dos arcadas partidas en sus trozos: la encía de cada una es la pieza y cada diente, una malla más."""
        esc, piezas = _escena(con_nombres)
        sueltos = {}
        for p, arriba in (("dientes_sup", True), ("dientes_inf", False)):
            encia, dientes = _dientes_sueltos(arriba)
            esc.mallas[piezas[p]] = encia
            sueltos[p] = []
            for i, d in enumerate(dientes):
                nombre = "polySurface{}".format(100 + 20 * arriba + i)
                esc.mallas[nombre] = d
                sueltos[p].append(nombre)
        if grados or bajar:
            for p in ("dientes_inf", "lengua"):
                for n in [piezas[p]] + sueltos.get(p, []):
                    esc.mallas[n] = Movida(esc.mallas[n], _giro("x", grados), BISAGRA, (0.0, -bajar, 0.0))
        return esc, piezas, sueltos

    def test_van_con_su_arcada(self):
        """Cada diente suelto es una parte de su arcada: los de arriba van con la cabeza y los de abajo con la
        mandíbula. Ninguno es una arcada ni la lengua."""
        for con_nombres in (False, True):
            esc, piezas, sueltos = self._escena(con_nombres)
            r = esc.reconocer()
            self.assertEqual(r.piezas, piezas, con_nombres)
            self.assertEqual({k: sorted(v) for k, v in r.partes.items()},
                             {k: sorted(v) for k, v in sueltos.items()}, con_nombres)

    def test_con_la_boca_abierta(self):
        for grados, bajar in ((0, 0.3 * D), (20, 0.4), (30, 0.6)):
            esc, piezas, sueltos = self._escena(False, grados, bajar)
            r = esc.reconocer()
            self.assertEqual(r.piezas, piezas, grados)
            self.assertEqual({k: sorted(v) for k, v in r.partes.items()},
                             {k: sorted(v) for k, v in sueltos.items()}, grados)

    def test_un_trozo_solo_no(self):
        """Dientes sueltos son varios (MIN_SUELTOS): un trozo pequeño solo en la boca no es una parte de los dientes."""
        esc = escena_completa()
        esc.mallas["pSphere98"] = Elipsoide((0.0, MORDIDA + 0.5, 6.0), (0.2, 0.2, 0.2))
        self.assertEqual(esc.reconocer().partes, {})

    def test_lo_de_fuera_de_la_boca_no(self):
        """Lo pequeño que no cabe en la caja de una arcada (un pendiente, un piercing en la nariz) no es un diente."""
        esc, piezas, sueltos = self._escena()
        esc.mallas["pSphere90"] = Elipsoide((0.0, MORDIDA + 3.0, 9.0), (0.2, 0.2, 0.2))
        esc.mallas["pSphere91"] = Elipsoide((8.5, MORDIDA + 2.0, 0.0), (0.3, 0.3, 0.3))
        partes = esc.reconocer().partes
        self.assertNotIn("pSphere90", partes.get("dientes_sup", []) + partes.get("dientes_inf", []))
        self.assertNotIn("pSphere91", partes.get("dientes_sup", []) + partes.get("dientes_inf", []))

    def test_de_lo_que_se_llama_lengua_o_pelo_no(self):
        esc, piezas, sueltos = self._escena()
        n = sueltos["dientes_inf"][0]
        esc.mallas["hair_" + n] = esc.mallas.pop(n)
        partes = esc.reconocer().partes
        self.assertNotIn("hair_" + n, partes["dientes_inf"])
        self.assertEqual(len(partes["dientes_inf"]), len(sueltos["dientes_inf"]) - 1)


class CabezaCabeceando(unittest.TestCase):
    def test_la_de_arriba_sola_no_es_las_dos(self):
        """Con la cabeza cabeceando y la boca abierta, la arcada de arriba sola puede parecer las dos (``arcadas``):
        si enderezada salen dos mallas distintas, se queda eso."""
        for con_nombres in (False, True):
            esc, piezas = _escena(con_nombres)
            _abrir(esc, piezas, 0, bajar=0.3 * D)
            _girar_cabeza(esc, "x", 30.0)
            r = esc.reconocer()
            self.assertNotEqual(r.piezas.get("dientes_sup"), r.piezas.get("dientes_inf"), con_nombres)


class OjosConNombresQueConfunden(unittest.TestCase):
    def test_nombres_de_otra_pieza(self):
        """El nombre solo desempata: unos ojos que se llaman «Tongue_L» y «Teeth_R», una cabeza «Body», unos dientes
        «Eye_upper» y «Eye_lower» y una lengua «Head_tongue» son lo que dicen su forma y su sitio (antes, sin ojos)."""
        nombres = {"polySurface1": "Body", "polySurface2": "Tongue_L", "polySurface3": "Teeth_R",
                   "polySurface4": "Eye_upper", "polySurface5": "Eye_lower", "polySurface6": "Head_tongue"}
        esc = escena_completa()
        esc.mallas = {nombres[n]: m for n, m in esc.mallas.items()}
        self.assertEqual(esc.reconocer().piezas, {p: nombres[n] for p, n in COMPLETA.items()})

    def test_con_ojos_de_verdad_el_nombre_aparta(self):
        """Con una pareja de ojos sin nombres raros, lo redondo que se llama como otra pieza no compite con ella."""
        esc = escena_completa()
        esc.mallas["teeth_L"] = Elipsoide((X_OJO + 0.2, Y_OJO + 0.1, Z_OJO - 0.2), (1.6, 1.6, 1.6))
        esc.mallas["teeth_R"] = Elipsoide((-X_OJO - 0.2, Y_OJO + 0.1, Z_OJO - 0.2), (1.6, 1.6, 1.6))
        self.assertEqual(esc.reconocer().piezas, COMPLETA)


class UnOjoConPestanas(unittest.TestCase):
    def test_no_hacen_pareja(self):
        """Sin el ojo derecho, las pestañas del otro lado (igual de grandes pero menos redondas: 0,72 frente a 1, como
        las de O2) no hacen pareja con el izquierdo (REDONDEZ_PAREJA): sin ojos, en vez de un ojo y unas pestañas."""
        esc = escena_completa()
        del esc.mallas["polySurface3"]
        esc.mallas["polySurface9"] = Elipsoide((-X_OJO, Y_OJO, Z_OJO), (R_OJO, 0.72 * R_OJO, R_OJO))
        piezas = esc.reconocer().piezas
        self.assertNotIn("ojo_L", piezas)
        self.assertNotIn("ojo_R", piezas)
        self.assertEqual(piezas["cabeza"], "polySurface1")

    def test_dos_ojos_un_poco_distintos_si(self):
        """Dos ojos de verdad casi igual de redondos (un poco aplastado uno) siguen siendo pareja."""
        esc = escena_completa()
        esc.mallas["polySurface3"] = Elipsoide((-X_OJO, Y_OJO, Z_OJO), (R_OJO, 0.9 * R_OJO, R_OJO))
        self.assertEqual(esc.reconocer().piezas, COMPLETA)


class OjosJuntos(unittest.TestCase):
    def _escena(self, nombre="polySurface9", girada=0.0):
        """La cabeza de prueba con los dos ojos en una sola malla, ``nombre``."""
        esc = escena_completa()
        esc.mallas[nombre] = Varias([esc.mallas.pop("polySurface3"), esc.mallas.pop("polySurface2")])
        if girada:
            _girar_cabeza(esc, "y", girada)
        return esc

    def test_los_dos_en_una_malla(self):
        """Los dos ojos en una malla (dos trozos redondos y simétricos donde van los ojos): los dos ojos son ella,
        con nombre o sin él, y la boca se mide igual que con los ojos sueltos (antes, sin ojos)."""
        for nombre in ("polySurface9", "Eyes", "pSphere_ojos"):
            r = self._escena(nombre).reconocer()
            esperado = dict(COMPLETA, ojo_L=nombre, ojo_R=nombre)
            self.assertEqual(r.piezas, esperado, nombre)
            self.assertEqual(r.partes, {}, nombre)

    def test_con_la_cabeza_girada(self):
        r = self._escena(girada=20.0).reconocer()
        self.assertEqual(r.piezas["ojo_L"], "polySurface9")
        self.assertEqual(r.piezas["ojo_R"], "polySurface9")
        self.assertEqual(r.piezas["dientes_sup"], "polySurface4")

    def test_con_sus_partes(self):
        """El iris de cada ojo, en otra malla, es una parte de su mitad (del ojo de su lado)."""
        esc = self._escena()
        esc.mallas["iris_a"] = Elipsoide((X_OJO, Y_OJO, Z_OJO + 1.2), (0.6, 0.6, 0.3))
        esc.mallas["iris_b"] = Elipsoide((-X_OJO, Y_OJO, Z_OJO + 1.2), (0.6, 0.6, 0.3))
        self.assertEqual(esc.reconocer().partes, {"ojo_L": ["iris_a"], "ojo_R": ["iris_b"]})

    def test_por_donde_se_parte(self):
        """``ojos_juntos`` da las caras de cada mitad: las del de +x (el izquierdo) y las del de -x, en orden."""
        pts, caras = Varias([ojo(-1), ojo(1)]).forma()
        n = len(ojo(1).forma()[1])
        self.assertEqual(deteccion.ojos_juntos(pts, caras), (list(range(n, 2 * n)), list(range(n))))

    def test_lo_que_no_se_parte(self):
        """Un trozo solo, o un trozo a caballo de la mitad (una máscara, unas gafas con su puente), no se parte."""
        self.assertIsNone(deteccion.ojos_juntos(*Varias([ojo(-1), ojo(1)], soldadas=True).forma()))
        puente = Caja((-X_OJO, Y_OJO + 1.0, Z_OJO), (X_OJO, Y_OJO + 1.2, Z_OJO + 0.2))
        self.assertIsNone(deteccion.ojos_juntos(*Varias([ojo(-1), ojo(1), puente]).forma()))
        self.assertIsNone(deteccion.ojos_juntos(*ojo(1).forma()))

    def test_con_los_dos_ojos(self):
        """``con_los_dos_ojos`` (para avisar al asignar un ojo a mano): dos mitades de tamaño parecido, sí; un ojo
        solo, o un ojo con algo pequeño a un lado (un brillo, una lágrima), no."""
        self.assertTrue(deteccion.con_los_dos_ojos(*Varias([ojo(-1), ojo(1)]).forma()))
        self.assertTrue(deteccion.con_los_dos_ojos(*Varias([ojo(-1, 0.8 * R_OJO), ojo(1)]).forma()))
        self.assertFalse(deteccion.con_los_dos_ojos(*ojo(1).forma()))
        brillo = Elipsoide((X_OJO + 4.0 * R_OJO, Y_OJO, Z_OJO), (0.2, 0.2, 0.2))  # a un lado: dos mitades
        self.assertIsNotNone(deteccion.ojos_juntos(*Varias([ojo(1), brillo]).forma()))
        self.assertFalse(deteccion.con_los_dos_ojos(*Varias([ojo(1), brillo]).forma()))

    def test_con_ojos_sueltos_mandan_ellos(self):
        """Solo se busca si no hay una pareja de ojos sueltos: con los dos ojos aparte, una malla con las dos córneas
        (dos esferas algo mayores que los ojos) no cambia nada."""
        esc = escena_completa()
        esc.mallas["polySurface9"] = Varias([Elipsoide((x, Y_OJO, Z_OJO), (1.6, 1.6, 1.6)) for x in (-X_OJO, X_OJO)])
        self.assertEqual(esc.reconocer().piezas, COMPLETA)

    def test_otra_cosa_con_dos_trozos_no(self):
        """Las cejas en una malla (dos trozos alargados) o una malla que se llama pestañas no son los ojos."""
        esc = escena_completa()
        del esc.mallas["polySurface2"], esc.mallas["polySurface3"]
        esc.mallas["polySurface9"] = Varias([Caja((x - 1.5, Y_OJO + 2.0, Z_OJO), (x + 1.5, Y_OJO + 2.4, Z_OJO + 0.8))
                                             for x in (-X_OJO, X_OJO)])
        esc.mallas["eyelashes"] = Varias([ojo(-1), ojo(1)])
        piezas = esc.reconocer().piezas
        self.assertNotIn("ojo_L", piezas)
        self.assertNotIn("ojo_R", piezas)

    def test_sin_la_malla_no(self):
        """Sin la malla (solo las cajas, como en ``render_cara``), no se puede partir: sin ojos, como antes."""
        piezas = self._escena().reconocer(con_malla=False).piezas
        self.assertNotIn("ojo_L", piezas)


# --- en Maya (sin Maya: ``cmds`` hecho a mano) -------------------------------------------------------------------

class ElegirOjosJuntos(unittest.TestCase):
    """``deteccion_maya.elegir`` con los dos ojos en una malla: se parte en dos (``partir_ojos``) y cada ojo es un
    nodo; si no se puede, los ojos se quedan sin malla y sin partes, y se avisa."""

    def _elegir(self, partidos):
        _, dm = _maya()
        formas = {"|cab": ["|cab|cabShape"], "|Eyes": ["|Eyes|EyesShape"], "|iris": ["|iris|irisShape"]}
        piezas = {"cabeza": "|cab|cabShape", "ojo_L": "|Eyes|EyesShape", "ojo_R": "|Eyes|EyesShape"}
        partes = {"ojo_L": ["|iris|irisShape"]}
        partir = []

        def relativos(n, **k):
            return list(formas.get(n, [])) if k.get("shapes") else [n.rsplit("|", 1)[0]]

        with mock.patch.object(dm.cmds, "listRelatives", relativos, create=True), \
                mock.patch.object(dm.cmds, "ls", lambda n, **k: [n] if n else [], create=True), \
                mock.patch.object(dm.malla_maya, "forma_de", lambda t: (formas.get(t) or [None])[0]), \
                mock.patch.object(dm, "partir_ojos", lambda n: partir.append(n) or partidos):
            salida = dm.elegir(piezas, partes)
        self.assertEqual(partir, ["|Eyes"])
        return salida

    def test_se_parte(self):
        salida, partes, separadas = self._elegir(("|Eyes", "|Eyes_R"))
        self.assertEqual(salida, {"cabeza": "|cab", "ojo_L": "|Eyes", "ojo_R": "|Eyes_R"})
        self.assertEqual(partes, {"ojo_L": ["|iris"]})
        self.assertEqual(separadas, [("ojos", "|Eyes", "|Eyes_R")])

    def test_no_se_puede_partir(self):
        salida, partes, separadas = self._elegir(None)
        self.assertEqual(salida, {"cabeza": "|cab", "ojo_L": None, "ojo_R": None})
        self.assertEqual(partes, {})
        self.assertEqual(separadas, [("ojos", "|Eyes", None)])


class PartirOjos(unittest.TestCase):
    """``deteccion_maya.partir_ojos``: el nodo se queda con el ojo izquierdo y una copia, con el derecho; antes, una
    copia de respaldo. No se toca nada si lo mueve otra cosa o lleva deformadores."""

    def _partir(self, movido=False, deformadores=(), hijos=()):
        _, dm = _maya()
        pts, caras = Varias([ojo(-1), ojo(1)]).forma()
        leida = types.SimpleNamespace(puntos=pts, caras=caras)
        hechos = []

        def ls(n, **k):
            if k.get("uuid"):
                return ["UUID-" + n]
            if k.get("type") == "geometryFilter":
                return list(deformadores)
            if isinstance(n, str) and n.startswith("UUID-"):
                return [n[5:]]
            return [n] if isinstance(n, str) else list(n)

        def duplicar(n, name):
            hechos.append(("copia", n, name))
            return ["|" + name]

        with mock.patch.object(dm.cmds, "ls", ls, create=True), \
                mock.patch.object(dm.cmds, "listHistory", lambda *a, **k: ["historial"], create=True), \
                mock.patch.object(dm.cmds, "duplicate", duplicar, create=True), \
                mock.patch.object(dm.cmds, "listRelatives", lambda n, **k: list(hijos), create=True), \
                mock.patch.object(dm.cmds, "delete", lambda *a, **k: hechos.append(("borrar", a, k)), create=True), \
                mock.patch.object(dm.malla_maya, "forma_de", lambda t: t + "|EyesShape"), \
                mock.patch.object(dm.malla_maya, "leer_mundo", lambda t: leida), \
                mock.patch.object(dm.malla_maya, "respaldo", lambda t: hechos.append(("respaldo", t))), \
                mock.patch.object(dm.malla_maya, "caras_componentes",
                                  lambda t, i: ["{}.f[{}:{}]".format(t, min(i), max(i))]), \
                mock.patch.object(dm, "_movido", lambda t: movido):
            return dm.partir_ojos("|Eyes"), hechos

    def test_se_parte_en_dos(self):
        salida, hechos = self._partir(hijos=["|Eyes_R|pestanas"])
        n = len(ojo(1).forma()[1])
        self.assertEqual(salida, ("|Eyes", "|Eyes_R"))
        self.assertEqual(hechos[:2], [("respaldo", "|Eyes"), ("copia", "|Eyes", "Eyes_R")])
        self.assertIn(("borrar", ("|Eyes_R|pestanas",), {}), hechos)  # lo que cuelga, en la copia, sobra
        # el nodo se queda con el de +x (borra las caras del otro) y la copia con el de -x
        self.assertIn(("borrar", (["|Eyes.f[0:{}]".format(n - 1)],), {}), hechos)
        self.assertIn(("borrar", (["|Eyes_R.f[{}:{}]".format(n, 2 * n - 1)],), {}), hechos)
        self.assertIn(("borrar", ("|Eyes",), {"constructionHistory": True}), hechos)
        self.assertIn(("borrar", ("|Eyes_R",), {"constructionHistory": True}), hechos)

    def test_no_se_toca_si_lo_mueve_otra_cosa_o_tiene_deformadores(self):
        for movido, deformadores in ((True, ()), (False, ("skinCluster1",)), (False, ("blendShape1",))):
            salida, hechos = self._partir(movido, deformadores)
            self.assertIsNone(salida)
            self.assertEqual(hechos, [])


class AsignarOjoConLosDos(unittest.TestCase):
    """«Usar selección» en un ojo con la malla de los dos: se asigna (lo ha pedido), pero se avisa."""

    def _asignar(self, forma):
        from facerig.ajustes import Ajustes
        api, dm = _maya()
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        c = api.Controlador(Ajustes(carpeta))
        datos = {"mallas": {}, "a_mano": [], "modulos": []}
        avisos = []
        leida = types.SimpleNamespace(puntos=forma[0], caras=forma[1])

        def poner(d, clave, nodo):
            d["mallas"][clave] = nodo.split("|")[-1]
            return d["mallas"][clave]

        with mock.patch.object(api.Controlador, "construido", lambda c_: False), \
                mock.patch.object(api.Controlador, "datos", lambda c_: datos), \
                mock.patch.object(api.Controlador, "_buscar_partes", lambda c_, d: None), \
                mock.patch.object(api.Controlador, "_accesorios_sin_piezas", lambda c_, d: None), \
                mock.patch.object(api.malla_maya, "es_malla", lambda n: True), \
                mock.patch.object(api.malla_maya, "forma_de", lambda n: "|Eyes|EyesShape"), \
                mock.patch.object(api.malla_maya, "transform_de", lambda n: n.rsplit("|", 1)[0]), \
                mock.patch.object(api.malla_maya, "leer_mundo", lambda n: leida), \
                mock.patch.object(dm, "vacia", lambda n: False), \
                mock.patch.object(dm, "una_malla", lambda f: {}), mock.patch.object(dm, "poner", poner), \
                mock.patch.object(api.cmds, "ls", lambda n, **k: [n], create=True), \
                mock.patch.object(api.cmds, "warning", avisos.append, create=True), \
                mock.patch.object(api.escena, "escribir", lambda d: None):
            self.assertEqual(c.asignar("ojo_L", "Eyes"), "Eyes")
        self.assertEqual(datos["mallas"], {"ojo_L": "Eyes"})
        return avisos

    def test_con_los_dos_se_avisa(self):
        from facerig.i18n import t
        avisos = self._asignar(Varias([ojo(-1), ojo(1)]).forma())
        self.assertEqual(avisos, ["FaceRig: " + t("aviso_ojo_con_los_dos", nombre="Eyes",
                                                  pieza=t("pieza_ojo_L").lower())])

    def test_un_ojo_no(self):
        self.assertEqual(self._asignar(ojo(1).forma()), [])


class SepararConElNodoMovido(unittest.TestCase):
    """Si al nodo de varias formas lo mueve otra cosa (una restricción, una animación), ``separar`` no hace nada: en un
    nodo propio, la forma dejaría de seguirlo. ``elegir`` deja esa pieza sin malla, para avisar."""

    def test_separar_no_toca_nada(self):
        _, dm = _maya()
        tocado = []
        with mock.patch.object(dm.cmds, "ls", lambda n, **k: [n], create=True), \
                mock.patch.object(dm.cmds, "listRelatives", lambda n, **k: ["|D"], create=True), \
                mock.patch.object(dm.malla_maya, "respaldo", lambda t: tocado.append(t)), \
                mock.patch.object(dm, "_movido", lambda t: True):
            self.assertIsNone(dm.separar("|D|infShape"))
        self.assertEqual(tocado, [])

    def test_elegir_deja_la_pieza_sin_malla(self):
        _, dm = _maya()
        formas = {"|D": ["|D|supShape", "|D|infShape"]}

        def relativos(n, **k):
            return list(formas.get(n, [])) if k.get("shapes") else [n.rsplit("|", 1)[0]]

        with mock.patch.object(dm.cmds, "listRelatives", relativos, create=True), \
                mock.patch.object(dm.cmds, "ls", lambda n, **k: [n] if n else [], create=True), \
                mock.patch.object(dm.malla_maya, "forma_de", lambda t: (formas.get(t) or [None])[0]), \
                mock.patch.object(dm, "separar", lambda f: None):
            salida, _, separadas = dm.elegir({"dientes_sup": "|D|supShape", "dientes_inf": "|D|infShape"}, {})
        self.assertEqual(salida, {"dientes_sup": "|D", "dientes_inf": None})
        self.assertEqual(separadas, [("dientes_inf", "|D", None)])


class AvisosR4(unittest.TestCase):
    def test_ojos_y_lo_que_no_se_separa(self):
        from facerig.i18n import t
        api, _ = _maya()
        avisos = api.avisos_mallas([], [("ojos", "|cara|Eyes", "|cara|Eyes_R"), ("ojos", "|Eyes", None),
                                        ("dientes_inf", "|cara|D", None), (None, "|cara|OJO", None)])
        self.assertEqual(avisos, [t("aviso_ojos_separados", nombre="Eyes", nuevo="Eyes_R"),
                                  t("aviso_ojos_juntos", nombre="Eyes"),
                                  t("aviso_pieza_no_separada", pieza=t("pieza_dientes_inf"), nombre="D"),
                                  t("aviso_malla_no_separada", nombre="OJO")])

    def test_dientes_sueltos(self):
        """Más de una parte por arcada (que sería su encía): los dientes van sueltos y se avisa."""
        from facerig.i18n import t
        api, _ = _maya()
        self.assertEqual(api.avisos_deteccion({}, {}, [], {"dientes_sup": ["encia"], "dientes_inf": ["encia2"]}), [])
        partes = {"dientes_sup": ["d{}".format(i) for i in range(12)], "dientes_inf": ["e{}".format(i) for i in
                                                                                       range(16)]}
        self.assertEqual(api.avisos_deteccion({}, {}, [], partes),
                         [t("aviso_dientes_sueltos", n=28, sup=12, inf=16)])
        self.assertEqual(api.avisos_deteccion({}, {}, []), [])


class ArreglarFormasR4(unittest.TestCase):
    """«Arreglar» las formas de más: las que no son mallas se avisan aparte («formas», no «mallas»), y si al nodo lo
    mueve otra cosa no se separa nada."""

    def _arreglar(self, sobrantes, mallas_forma, separar, movido=False):
        from facerig.ajustes import Ajustes
        api, dm = _maya()
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        c = api.Controlador(Ajustes(carpeta))
        datos = {"mallas": {"cabeza": "|cab"}, "a_mano": [], "modulos": []}
        avisos, self.copias = [], []
        with mock.patch.object(api.Controlador, "datos", lambda c: datos), \
                mock.patch.object(api.malla_maya, "es_malla", lambda n: n == "|cab" or n in mallas_forma), \
                mock.patch.object(api.malla_maya, "transform_de", lambda n: n), \
                mock.patch.object(api.malla_maya, "formas_sobrantes", lambda n: sobrantes.pop(n, [])), \
                mock.patch.object(api.malla_maya, "respaldo", self.copias.append), \
                mock.patch.object(dm, "separable", lambda n: not movido), \
                mock.patch.object(dm, "separar", separar), \
                mock.patch.object(api.cmds, "ls", lambda n, **k: [n], create=True), \
                mock.patch.object(api.cmds, "getAttr", lambda a: False, create=True), \
                mock.patch.object(api.cmds, "warning", avisos.append, create=True):
            self.quietos = c._arreglar_formas(["|cab"])
        return avisos

    def test_curvas_y_mallas_por_separado(self):
        from facerig.i18n import t
        avisos = self._arreglar({"|cab": ["|cab|restoShape", "|cab|curvaShape"]}, {"|cab|restoShape"},
                                lambda f: "|" + f.split("|")[-1].replace("Shape", ""))
        self.assertEqual(self.quietos, [])
        self.assertEqual(avisos, ["FaceRig: " + t("aviso_formas_separadas", n=1, mallas="resto"),
                                  "FaceRig: " + t("aviso_formas_otras_separadas", n=1, formas="curva")])

    def test_nodo_movido(self):
        """Ni se separa ni se guarda la copia: el nodo se queda como estaba (la copia de un nodo con una restricción
        se llevaría otra restricción, sin nada que la mueva)."""
        from facerig.i18n import t
        separadas = []
        avisos = self._arreglar({"|cab": ["|cab|restoShape"]}, {"|cab|restoShape"}, separadas.append, movido=True)
        self.assertEqual(avisos, ["FaceRig: " + t("aviso_formas_movido", nombre="cab")])
        self.assertEqual(self.quietos, ["|cab"])  # para que construir no siga (``_una_malla_por_pieza``)
        self.assertEqual((separadas, self.copias), ([], []))


class ConstruirConVariasMallas(unittest.TestCase):
    """Antes de construir, cada pieza tiene que ser la única malla de su nodo (``_una_malla_por_pieza``). Si no se ha
    podido separar (al nodo lo mueve otra cosa: ``_arreglar_formas`` lo devuelve), error claro, no el del skin de
    Maya."""

    def _construir(self, quietos):
        from facerig.ajustes import Ajustes
        from facerig.errores import ErrorFaceRig
        api, _ = _maya()
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        c = api.Controlador(Ajustes(carpeta))
        formas = {"|D": ["|D|supShape", "|D|infShape"], "|cab": ["|cab|cabShape"]}
        datos = {"mallas": {"cabeza": "|cab", "dientes_sup": "|D"}, "a_mano": [], "modulos": []}
        arreglados = []
        with mock.patch.object(api.Controlador, "datos", lambda c_: datos), \
                mock.patch.object(api.Controlador, "_arreglar_formas",
                                  lambda c_, nodos: arreglados.extend(nodos) or quietos), \
                mock.patch.object(api.malla_maya, "es_malla", lambda n: n in formas), \
                mock.patch.object(api.malla_maya, "transform_de", lambda n: n), \
                mock.patch.object(api.cmds, "ls", lambda n, **k: [n], create=True), \
                mock.patch.object(api.cmds, "listRelatives", lambda n, **k: list(formas.get(n, [])), create=True):
            try:
                c._una_malla_por_pieza()
            except ErrorFaceRig as error:
                return arreglados, error
        return arreglados, None

    def test_separadas_sigue(self):
        self.assertEqual(self._construir([]), (["|D"], None))

    def test_sin_separar_error(self):
        arreglados, error = self._construir(["|D"])
        self.assertEqual(arreglados, ["|D"])
        self.assertEqual((error.clave, error.valores), ("error_pieza_varias_mallas", {"nombre": "D"}))


class PanelConDatosViejos(unittest.TestCase):
    """El panel no lista piezas cuya malla ya no está en la escena (datos viejos de otra versión: la lengua de N3)."""

    def setUp(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6 import QtWidgets
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        from falsos import ControladorFalso
        from facerig.ajustes import Ajustes
        from facerig.panel import PanelFaceRig
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        self.ajustes = Ajustes(carpeta)
        self.c = ControladorFalso(self.ajustes, os.path.join(carpeta, "poses.json"))
        self.c._datos["mallas"].update(cabeza="CARA", ojo_L="L_ojo_geo", ojo_R="R_ojo_geo", lengua="lengua_vieja")
        self.c.ausentes = {"lengua_vieja"}
        self.Panel = PanelFaceRig

    def _filas(self):
        from PySide6 import QtWidgets
        self.ajustes["modo"] = "sencillo"
        p = self.Panel(self.c)
        p._pregunta = lambda *a, **k: True
        self.addCleanup(p.deleteLater)
        self.addCleanup(p.close)
        self.addCleanup(p.cerrar)
        return p, lambda: [e.text() for e in p.findChildren(QtWidgets.QLabel)]

    def test_al_abrir(self):
        from facerig.i18n import t
        _, textos = self._filas()
        esperada = "\u2713  " + t("n_estado_piezas", piezas=", ".join(t("pieza_" + k) for k in
                                                                    ("cabeza", "ojo_L", "ojo_R")))
        filas = [x for x in textos() if x.startswith("\u2713  " + t("n_estado_piezas", piezas="")[:6])]
        self.assertEqual(filas, [esperada])

    def test_controlador(self):
        from facerig.ajustes import Ajustes
        api, _ = _maya()
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        c = api.Controlador(Ajustes(carpeta))
        datos = {"mallas": {"cabeza": "CARA", "lengua": "lengua_vieja", "ojo_L": "", "union": "Body"}}
        with mock.patch.object(api.Controlador, "datos", lambda c_: datos), \
                mock.patch.object(api.malla_maya, "es_malla", lambda n: n in ("CARA", "Body")):
            self.assertEqual(c.piezas_en_escena(), ["cabeza"])

    def test_al_preparar(self):
        from facerig.i18n import t
        p, textos = self._filas()
        p.boton_preparar.click()
        filas = [x for x in textos() if x.startswith("\u2713  " + t("n_estado_piezas", piezas="")[:6])]
        self.assertTrue(filas)
        self.assertFalse([x for x in filas if t("pieza_lengua") in x])


if __name__ == "__main__":
    unittest.main()
