"""Revisión de la ronda 4 (piezas): lo que se busca lejos del eje con la mandíbula a un lado (``deteccion._boca``) no
toma por la lengua, en una cabeza sin lengua, lo que hay en la boca apartado del eje: un cigarrillo en la comisura o
una pastilla. La mandíbula a un lado explica que falte la arcada de abajo o una lengua que ya se había visto y no
cabía; nada más.

Con los dos ojos en una malla, lo que lleva algo de los dos en otra (las córneas o los iris de los dos juntos) es una
parte de los dos ojos y se parte como ellos (``deteccion._partes_ojos``, ``deteccion_maya.elegir``): antes era un
accesorio que se pegaba a los párpados (se deformaba al parpadear y no giraba con la mirada).

Con las mallas de prueba de ``test_piezas`` y ``test_piezas_r3``, sin Maya (lo de Maya, con ``cmds`` hecho a mano).
"""

import unittest
from unittest import mock

from test_piezas import COMPLETA, MORDIDA, R_OJO, X_OJO, Y_OJO, Z_OJO, Caja, Elipsoide, Varias, escena_completa, ojo
from test_piezas_r3 import BISAGRA, D, Movida, _escena, _giro, _maya

SIN_LENGUA = {k: v for k, v in COMPLETA.items() if k != "lengua"}


def _sin_lengua():
    esc = escena_completa()
    del esc.mallas[COMPLETA["lengua"]]
    return esc


def _pastilla(dx):
    """Plana, más honda que ancha y ancha como una lengua pequeña (con forma de lengua por su caja), dentro de la boca
    a ``dx`` (en D) del eje."""
    return Elipsoide((dx * D, MORDIDA - 0.8, 5.0), (0.8, 0.3, 1.2))


def _cigarrillo(dx, grados=20.0, largo=0.7, dentro=0.7):
    """Delgado, metido entre los labios a ``dx`` (en D) del eje, con ``dentro`` de su largo dentro de la boca y girado
    hacia fuera ``grados`` alrededor de los labios (lo de dentro, hacia el eje)."""
    x, labios = dx * D, 10.1
    palo = Caja((x - 0.28, MORDIDA - 0.3, labios - dentro * largo * D),
                (x + 0.28, MORDIDA + 0.26, labios + (1.0 - dentro) * largo * D))
    return Movida(palo, _giro("y", grados), (x, MORDIDA, labios))


class LoApartadoDelEjeSinLengua(unittest.TestCase):
    def test_una_pastilla(self):
        """En la cabeza de siempre, sin lengua, una pastilla apartada del eje más de lo que se mira de ordinario
        (EJE_BOCA) y menos de lo que se mira con la mandíbula a un lado (EJE_MANDIBULA) no es la lengua: se tomaba por
        ella porque, sin lengua, siempre se buscaba con la mandíbula a un lado."""
        for dx in (0.2, 0.3, 0.38):
            esc = _sin_lengua()
            esc.mallas["pSphere9"] = _pastilla(dx)
            self.assertEqual(esc.reconocer().piezas, SIN_LENGUA, dx)

    def test_un_cigarrillo_en_la_comisura(self):
        for dx in (0.2, 0.25, 0.3):
            esc = _sin_lengua()
            esc.mallas["pCylinder1"] = _cigarrillo(dx)
            self.assertEqual(esc.reconocer().piezas, SIN_LENGUA, dx)

    def test_sin_la_arcada_de_abajo(self):
        """Sin los dientes de abajo (ni lengua), lo que se busca lejos del eje tiene que traer la arcada de abajo: la
        pastilla sola no es la lengua."""
        esc = _sin_lengua()
        del esc.mallas[COMPLETA["dientes_inf"]]
        esc.mallas["pSphere9"] = _pastilla(0.3)
        piezas = esc.reconocer().piezas
        self.assertEqual(piezas, {k: v for k, v in SIN_LENGUA.items() if k != "dientes_inf"})

    def test_con_la_mandibula_a_un_lado_sigue(self):
        """Lo que sí explica la mandíbula a un lado sigue saliendo: los dientes de abajo y la lengua movidos 0,25 D y
        girados 8°, también con una pastilla en la boca (la lengua de verdad es mayor)."""
        for con_pastilla in (False, True):
            esc, piezas = _escena(False)
            for p in ("dientes_inf", "lengua"):
                esc.mallas[piezas[p]] = Movida(esc.mallas[piezas[p]], _giro("y", 8.0), BISAGRA, (0.25 * D, 0.0, 0.0))
            if con_pastilla:
                esc.mallas["pSphere9"] = _pastilla(-0.3)
            self.assertEqual(esc.reconocer().piezas, piezas, con_pastilla)

    def test_cerca_del_eje_como_siempre(self):
        """Lo que queda tan cerca del eje como una lengua se mira como siempre (como en v3): sin lengua, una pastilla
        en el eje es la lengua."""
        esc = _sin_lengua()
        esc.mallas["pSphere9"] = _pastilla(0.0)
        self.assertEqual(esc.reconocer().piezas, dict(SIN_LENGUA, lengua="pSphere9"))


def _ojos_juntos(**otras):
    """La cabeza de prueba con los dos ojos en una sola malla, «Eyes», y ``otras`` mallas."""
    esc = escena_completa()
    esc.mallas["Eyes"] = Varias([esc.mallas.pop("polySurface3"), esc.mallas.pop("polySurface2")])
    esc.mallas.update(otras)
    return esc


def _corneas(lados=(-1, 1)):
    """Las córneas de los ojos de ``lados`` en una malla: algo mayores que el ojo y un poco por delante."""
    return Varias([Elipsoide((lado * X_OJO, Y_OJO, Z_OJO + 0.05 * R_OJO), (1.04 * R_OJO,) * 3) for lado in lados])


def _iris():
    return Varias([Elipsoide((lado * X_OJO, Y_OJO, Z_OJO + 1.2), (0.6, 0.6, 0.3)) for lado in (-1, 1)])


SIN_OJOS = {k: v for k, v in COMPLETA.items() if k not in ("ojo_L", "ojo_R")}


class CapasDeLosOjosJuntas(unittest.TestCase):
    def test_los_iris_juntos(self):
        """Los iris de los dos ojos en una malla, con los ojos en otra: es una parte de los dos ojos."""
        r = _ojos_juntos(Iris=_iris()).reconocer()
        self.assertEqual(r.piezas, dict(SIN_OJOS, ojo_L="Eyes", ojo_R="Eyes"))
        self.assertEqual(r.partes, {"ojo_L": ["Iris"], "ojo_R": ["Iris"]})

    def test_las_corneas_juntas(self):
        """Las córneas de los dos en una malla, mayores que los ojos: los ojos son ellas (como con los ojos sueltos,
        la mayor) y la malla de los globos es una parte de los dos (antes, un accesorio pegado a los párpados)."""
        r = _ojos_juntos(Corneas=_corneas()).reconocer()
        self.assertEqual(r.piezas, dict(SIN_OJOS, ojo_L="Corneas", ojo_R="Corneas"))
        self.assertEqual(r.partes, {"ojo_L": ["Eyes"], "ojo_R": ["Eyes"]})

    def test_con_sus_partes_sueltas_tambien(self):
        """Con los iris de cada ojo en su malla y las córneas juntas, cada ojo tiene su iris y los dos, las córneas."""
        iris = {"iris_a": Elipsoide((X_OJO, Y_OJO, Z_OJO + 1.2), (0.6, 0.6, 0.3)),
                "iris_b": Elipsoide((-X_OJO, Y_OJO, Z_OJO + 1.2), (0.6, 0.6, 0.3))}
        esc = _ojos_juntos(**iris)
        esc.mallas["Corneas"] = _corneas()
        r = esc.reconocer()
        self.assertEqual(r.piezas["ojo_L"], "Corneas")
        self.assertEqual(r.partes, {"ojo_L": ["iris_a", "Eyes"], "ojo_R": ["iris_b", "Eyes"]})

    def test_si_solo_una_mitad_es_del_ojo_de_ninguno(self):
        """Una malla con la córnea de un ojo y una gota junto al otro, sin taparlo: una mitad no es parte de su ojo,
        así que la malla no es de ninguno (queda para los accesorios, como antes)."""
        gota = Elipsoide((-X_OJO + 1.0, Y_OJO - 1.6, Z_OJO + 0.5), (0.2, 0.2, 0.2))
        mitad = Varias(_corneas((1,)).partes + [gota])
        r = _ojos_juntos(Corneas=mitad).reconocer()
        self.assertEqual(r.piezas, dict(SIN_OJOS, ojo_L="Eyes", ojo_R="Eyes"))
        self.assertEqual(r.partes, {})

    def test_con_ojos_sueltos_como_antes(self):
        """Con los ojos sueltos no se parte nada: las córneas juntas no son una parte (como en v3)."""
        esc = escena_completa()
        esc.mallas["Corneas"] = Varias([Elipsoide((x, Y_OJO, Z_OJO + 0.3), (1.3, 1.3, 1.3)) for x in (-X_OJO, X_OJO)])
        r = esc.reconocer()
        self.assertEqual(r.piezas, COMPLETA)
        self.assertEqual(r.partes, {})

    def test_lo_de_fuera_de_los_ojos_no_se_parte(self):
        """Solo se mira por mitades lo que cabe donde van los ojos: las arcadas (dos trozos a cada lado del centro, en
        la boca) siguen como siempre."""
        r = _ojos_juntos(Iris=_iris()).reconocer()
        self.assertEqual({k: r.piezas[k] for k in ("dientes_sup", "dientes_inf", "lengua")},
                         {k: COMPLETA[k] for k in ("dientes_sup", "dientes_inf", "lengua")})
        self.assertNotIn("dientes_sup", r.partes)


# --- en Maya (sin Maya: ``cmds`` hecho a mano) -------------------------------------------------------------------

class ElegirPartesDeLosDos(unittest.TestCase):
    """``deteccion_maya.elegir`` con una parte de los dos ojos: se parte como los ojos (``partir_ojos``) y cada ojo se
    queda con su mitad; si no se puede, con ninguna, y se avisa. Si va en el nodo de una pieza (no se ha podido
    separar), no se parte."""

    def _elegir(self, corneas, ojos=("|Eyes", "|Eyes_R"), formas_corneas=("|Corneas|CorneasShape",)):
        _, dm = _maya()
        formas = {"|cab": ["|cab|cabShape"], "|Eyes": ["|Eyes|EyesShape"], "|Corneas": list(formas_corneas)}
        piezas = {"cabeza": "|cab|cabShape", "ojo_L": "|Eyes|EyesShape", "ojo_R": "|Eyes|EyesShape"}
        partes = {"ojo_L": ["|Corneas|CorneasShape"], "ojo_R": ["|Corneas|CorneasShape"]}
        partidos = {"|Eyes": ojos, "|Corneas": corneas}
        self.partir = []

        def relativos(n, **k):
            return list(formas.get(n, [])) if k.get("shapes") else [n.rsplit("|", 1)[0]]

        with mock.patch.object(dm.cmds, "listRelatives", relativos, create=True), \
                mock.patch.object(dm.cmds, "ls", lambda n, **k: [n] if n else [], create=True), \
                mock.patch.object(dm.malla_maya, "forma_de", lambda t: (formas.get(t) or [None])[0]), \
                mock.patch.object(dm, "separar", lambda f: None), \
                mock.patch.object(dm, "partir_ojos", lambda n: self.partir.append(n) or partidos[n]):
            return dm.elegir(piezas, partes)

    def test_cada_ojo_su_mitad(self):
        salida, partes, separadas = self._elegir(("|Corneas", "|Corneas_R"))
        self.assertEqual(self.partir, ["|Eyes", "|Corneas"])
        self.assertEqual(salida, {"cabeza": "|cab", "ojo_L": "|Eyes", "ojo_R": "|Eyes_R"})
        self.assertEqual(partes, {"ojo_L": ["|Corneas"], "ojo_R": ["|Corneas_R"]})
        self.assertEqual(separadas, [("ojos", "|Eyes", "|Eyes_R"), ("partes_ojos", "|Corneas", "|Corneas_R")])

    def test_si_no_se_puede_partir_con_ninguno(self):
        salida, partes, separadas = self._elegir(None)
        self.assertEqual(salida["ojo_R"], "|Eyes_R")
        self.assertEqual(partes, {})
        self.assertEqual(separadas, [("ojos", "|Eyes", "|Eyes_R"), ("partes_ojos", "|Corneas", None)])

    def test_sin_ojos_no_se_parte(self):
        """Si los ojos no se han podido partir, se quedan sin malla y sin partes: las córneas no se tocan."""
        salida, partes, separadas = self._elegir(("|Corneas", "|Corneas_R"), ojos=None)
        self.assertEqual(self.partir, ["|Eyes"])
        self.assertEqual(partes, {})
        self.assertEqual(separadas, [("ojos", "|Eyes", None)])

    def test_con_otra_malla_en_su_nodo_no_se_parte(self):
        """Si su nodo lleva otra malla antes (la que se partiría), no se parte la que no es: con ninguno, y se avisa."""
        _, partes, separadas = self._elegir(("|Corneas", "|Corneas_R"),
                                             formas_corneas=("|Corneas|otraShape", "|Corneas|CorneasShape"))
        self.assertEqual(self.partir, ["|Eyes"])
        self.assertEqual(partes, {})
        self.assertEqual(separadas, [("ojos", "|Eyes", "|Eyes_R"), ("partes_ojos", "|Corneas", None)])

    def test_separada_del_nodo_de_los_ojos_y_partida(self):
        """Las córneas como otra forma del nodo de los ojos: pasan a su nodo (``separar``) y ese nodo se parte."""
        _, dm = _maya()
        formas = {"|cab": ["|cab|cabShape"], "|Eyes": ["|Eyes|EyesShape", "|Eyes|CorneasShape"]}
        piezas = {"cabeza": "|cab|cabShape", "ojo_L": "|Eyes|EyesShape", "ojo_R": "|Eyes|EyesShape"}
        partes = {"ojo_L": ["|Eyes|CorneasShape"], "ojo_R": ["|Eyes|CorneasShape"]}
        partidos = {"|Eyes": ("|Eyes", "|Eyes_R"), "|Corneas": ("|Corneas", "|Corneas_R")}
        partir = []

        def relativos(n, **k):
            return list(formas.get(n, [])) if k.get("shapes") else [n.rsplit("|", 1)[0]]

        with mock.patch.object(dm.cmds, "listRelatives", relativos, create=True), \
                mock.patch.object(dm.cmds, "ls", lambda n, **k: [n] if n else [], create=True), \
                mock.patch.object(dm.malla_maya, "forma_de", lambda t: (formas.get(t) or [None])[0]), \
                mock.patch.object(dm, "separar", lambda f: "|Corneas" if f == "|Eyes|CorneasShape" else None), \
                mock.patch.object(dm, "partir_ojos", lambda n: partir.append(n) or partidos[n]):
            salida, partes, separadas = dm.elegir(piezas, partes)
        self.assertEqual(partir, ["|Eyes", "|Corneas"])
        self.assertEqual(salida, {"cabeza": "|cab", "ojo_L": "|Eyes", "ojo_R": "|Eyes_R"})
        self.assertEqual(partes, {"ojo_L": ["|Corneas"], "ojo_R": ["|Corneas_R"]})
        self.assertEqual(separadas, [(None, "|Eyes", "|Corneas"), ("ojos", "|Eyes", "|Eyes_R"),
                                     ("partes_ojos", "|Corneas", "|Corneas_R")])

    def test_en_el_nodo_de_una_pieza_no_se_parte(self):
        """Las córneas como otra forma del nodo de la cabeza, que no se ha podido separar (lo mueve otra cosa): ni
        se parten ni van con un ojo (ya se avisa de que no se ha separado)."""
        _, dm = _maya()
        formas = {"|cab": ["|cab|cabShape", "|cab|CorneasShape"], "|Eyes": ["|Eyes|EyesShape"]}
        piezas = {"cabeza": "|cab|cabShape", "ojo_L": "|Eyes|EyesShape", "ojo_R": "|Eyes|EyesShape"}
        partes = {"ojo_L": ["|cab|CorneasShape"], "ojo_R": ["|cab|CorneasShape"]}
        partir = []

        def relativos(n, **k):
            return list(formas.get(n, [])) if k.get("shapes") else [n.rsplit("|", 1)[0]]

        with mock.patch.object(dm.cmds, "listRelatives", relativos, create=True), \
                mock.patch.object(dm.cmds, "ls", lambda n, **k: [n] if n else [], create=True), \
                mock.patch.object(dm.malla_maya, "forma_de", lambda t: (formas.get(t) or [None])[0]), \
                mock.patch.object(dm, "separar", lambda f: None), \
                mock.patch.object(dm, "partir_ojos", lambda n: partir.append(n) or ("|Eyes", "|Eyes_R")):
            _, partes, separadas = dm.elegir(piezas, partes)
        self.assertEqual(partir, ["|Eyes"])
        self.assertEqual(partes, {})
        self.assertEqual(separadas, [(None, "|cab", None), ("ojos", "|Eyes", "|Eyes_R")])


class AvisosPartesDeLosDos(unittest.TestCase):
    def test_partida_y_sin_partir(self):
        from facerig.i18n import t
        api, _ = _maya()
        avisos = api.avisos_mallas([], [("partes_ojos", "|cara|Corneas", "|cara|Corneas_R"),
                                        ("partes_ojos", "|Iris", None)])
        self.assertEqual(avisos, [t("aviso_partes_ojos_separadas", nombre="Corneas", nuevo="Corneas_R"),
                                  t("aviso_partes_ojos_juntas", nombre="Iris")])


if __name__ == "__main__":
    unittest.main()
