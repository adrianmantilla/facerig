"""Ojos y cejas sin Maya (tercera ronda): las formas de la ceja no mueven el borde del párpado (la máscara de junto
al ojo, en el espacio y sin saltos entre vecinos) y el tope del cierre cuenta con todas las formas que lo mueven."""

import math
import unittest
from unittest import mock

import cara_malla
from facerig import autocomprobar, formas, pesos, plantillas, rig_maya, zonas

CEJA = ("ceja_bajar", "ceja_juntar", "ceja_int_bajar", "ceja_med_bajar", "ceja_ext_bajar", "ceja_int_subir",
        "ceja_med_subir", "ceja_ext_subir")


def _cara(bajar_cejas=0.0):
    """Cara de prueba con las guías de las cejas ``bajar_cejas`` más abajo de donde las pone la plantilla con
    ceja_alto D sobre el párpado (con 0,5 quedan a 0,7-1 del borde del ojo, como en las cabezas cartoon: sin la
    máscara, sus formas mueven el borde). Sin perfiles de la cabeza, la plantilla las sube a ``plantillas.altura_ceja``,
    que con los ojos grandes de la cabeza sintética pasa de ceja_alto D: eso también se baja."""
    m = cara_malla.cara()
    pos = dict(cara_malla.guias())
    med = plantillas.medidas(cara_malla.guias())
    if bajar_cejas:
        prop = plantillas.PLANTILLAS["realista"]
        bajar_cejas += plantillas.altura_ceja(prop, med["D"], cara_malla.ojos()["L"][1]) - prop["ceja_alto"] * med["D"]
    for k, (x, y, z) in list(pos.items()):
        if "_ceja_" in k:
            pos[k] = (x, y - bajar_cejas, z)
    mapa = zonas.Mapa(m, cara_malla.ojos())
    return m, pos, med, mapa


def _zonas(m, pos, med, mapa):
    return formas.Zonas(zonas.Lados(m.puntos, pos, med, mapa), None)


def _generar(nombre, m, pos, med, mapa, sin_mascara=False):
    original = formas._mascara_parpado
    if sin_mascara:
        formas._mascara_parpado = lambda *a, **k: {}
    try:
        indices, deltas = formas.generar(nombre, m.puntos, pos, None, med, None, _zonas(m, pos, med, mapa))
    finally:
        formas._mascara_parpado = original
    return dict(zip(indices, deltas))


def _largo(d):
    return math.sqrt(sum(x * x for x in d)) if d else 0.0


def _borde(mapa, lado="L"):
    arriba, abajo, esquinas = mapa.ojos[lado]
    return set(arriba) | set(abajo) | set(esquinas)


def _cerca(m, p):
    return min(range(len(m.puntos)), key=lambda i: math.dist(m.puntos[i], p))


class MascaraDelParpado(unittest.TestCase):
    def test_el_borde_no_se_mueve(self):
        m, pos, med, mapa = _cara(0.5)
        borde = _borde(mapa)
        for base in CEJA:
            sin = _generar(base + "_L", m, pos, med, mapa, sin_mascara=True)
            con = _generar(base + "_L", m, pos, med, mapa)
            self.assertGreater(max(_largo(sin.get(v)) for v in borde), 0.04, base)  # sin la máscara, sí
            self.assertEqual(max(_largo(con.get(v)) for v in borde), 0.0, base)
            # ni cierra ni abre el ojo
            g = autocomprobar.cierre_forma(m.puntos, list(con), list(con.values()), mapa, "L", pos["L_ojo"],
                                           pesos.radio_parpado(pos, "L"))
            self.assertAlmostEqual(g, 0.0, places=6, msg=base)

    def test_la_ceja_se_mueve_entera(self):
        # lejos del ojo (como en las cabezas realistas), igual que sin la máscara
        m, pos, med, mapa = _cara()
        for base in ("ceja_bajar", "ceja_med_subir", "ceja_ext_bajar", "ceja_int_subir"):
            sin = _generar(base + "_L", m, pos, med, mapa, sin_mascara=True)
            con = _generar(base + "_L", m, pos, med, mapa)
            for g in formas.CEJA_TRAMOS:
                v = _cerca(m, pos["L_" + g])
                if sin.get(v):
                    self.assertGreater(_largo(con.get(v)) / _largo(sin[v]), 0.99, (base, g))
        # cerca del ojo, casi entera
        m, pos, med, mapa = _cara(0.5)
        for base in ("ceja_bajar", "ceja_med_subir", "ceja_ext_bajar", "ceja_int_subir"):
            sin = _generar(base + "_L", m, pos, med, mapa, sin_mascara=True)
            con = _generar(base + "_L", m, pos, med, mapa)
            for g in formas.CEJA_TRAMOS:
                v = _cerca(m, pos["L_" + g])
                if sin.get(v):
                    self.assertGreater(_largo(con.get(v)) / _largo(sin[v]), 0.85, (base, g))

    def test_sin_saltos_entre_vecinos(self):
        # en el espacio, la máscara cambia poco a poco: entre dos vértices vecinos, como mucho lo que da la
        # pendiente del suavizado (1,5 / su largo, que nunca es menos de CEJA_PARPADO_MIN D) por lo que les separa
        m, pos, med, mapa = _cara(0.5)
        mascara = formas._mascara_parpado("L", m.puntos, pos, med, _zonas(m, pos, med, mapa))
        self.assertTrue(mascara)
        minimo = formas.CEJA_PARPADO_MIN * med["D"]
        peor = 0.0
        for cara in m.caras:
            for a, b in zip(cara, cara[1:] + cara[:1]):
                if a in mascara or b in mascara:
                    salto = abs(mascara.get(a, 1.0) - mascara.get(b, 1.0))
                    peor = max(peor, salto / (1.5 * math.dist(m.puntos[a], m.puntos[b]) / minimo))
        self.assertLessEqual(peor, 1.05)

    def test_los_dos_lados_iguales(self):
        m, pos, med, mapa = _cara(0.5)
        z = _zonas(m, pos, med, mapa)
        L = formas._mascara_parpado("L", m.puntos, pos, med, z)
        R = formas._mascara_parpado("R", m.puntos, pos, med, z)
        self.assertEqual(len(L), len(R))
        for i, v in L.items():
            x, y, zz = m.puntos[i]
            self.assertAlmostEqual(R[_cerca(m, (-x, y, zz))], v, places=6)

    def test_sin_guias_ni_borde(self):
        m, pos, med, mapa = _cara(0.5)
        sin_ceja = dict(pos)
        del sin_ceja["L_ceja_ext"]
        self.assertEqual(formas._mascara_parpado("L", m.puntos, sin_ceja, med, _zonas(m, sin_ceja, med, mapa)), {})
        # sin el borde del ojo (sin zonas): a la esfera de los párpados
        mascara = formas._mascara_parpado("L", m.puntos, pos, med)
        centro, r = pos["L_ojo"], pesos.radio_parpado(pos, "L")
        for i, v in mascara.items():
            d = math.dist(m.puntos[i], centro) - r
            self.assertTrue(0.0 <= v < 1.0)
            if d <= 0.0:
                self.assertEqual(v, 0.0)


class FormasDelCierre(unittest.TestCase):
    def test_cuenta_las_de_la_ceja(self):
        # toda forma de un lado con una componente en la ceja (o en el párpado de abajo) mueve los párpados: el
        # tope del cierre tiene que contar con ella
        for f in formas.FORMAS:
            if not f.lateral:
                continue
            centros = {c.centro for c in f.componentes}
            if centros & (set(formas.CEJA_TRAMOS) | {"parpado_inf"}):
                self.assertIn(f.base, autocomprobar.FORMAS_CIERRE, f.base)
        for base in autocomprobar.FORMAS_CIERRE:
            formas.buscar(base + "_L")  # existen


def _hacia_el_ojo(m, pos, d, lado="L"):
    """Lo que acercan al centro del ojo los movimientos ``d`` ({i: delta}) de cada vértice: {i: lo que se acerca}."""
    c = pos[lado + "_ojo"]
    salida = {}
    for i, x in d.items():
        p = m.puntos[i]
        antes = math.dist(p, c)
        salida[i] = antes - math.dist((p[0] + x[0], p[1] + x[1], p[2] + x[2]), c)
    return salida


class GloboDelOjo(unittest.TestCase):
    """Las formas que cierran el ojo no meten la piel de junto al ojo hacia su centro (``formas._apartar_del_ojo``)."""

    def _sin_globo(self, nombre, m, pos, med, mapa):
        original = formas._apartar_del_ojo
        formas._apartar_del_ojo = lambda *a, **k: None
        try:
            return _generar(nombre, m, pos, med, mapa)
        finally:
            formas._apartar_del_ojo = original

    def test_no_acercan_la_piel_al_ojo(self):
        m, pos, med, mapa = _cara(0.5)
        r = pesos.radio_parpado(pos, "L")
        c = pos["L_ojo"]
        junto = [i for i, p in enumerate(m.puntos) if math.dist(p, c) < formas.GLOBO[0] * r]
        movidos = 0
        for nombre in ("entrecerrar_L", "ojo_apretar_L"):
            sin = _hacia_el_ojo(m, pos, self._sin_globo(nombre, m, pos, med, mapa))
            con = _hacia_el_ojo(m, pos, _generar(nombre, m, pos, med, mapa))
            movidos += sum(1 for i in junto if sin.get(i, 0.0) > 1e-4)
            for i in junto:  # a lo más, lo que acerca el giro (de segundo orden: nada)
                self.assertLessEqual(con.get(i, 0.0), 1e-9, (nombre, i))
        self.assertGreater(movidos, 0)  # sin el globo, alguna sí acercaba la piel

    def test_sumadas_tampoco(self):
        m, pos, med, mapa = _cara(0.5)
        r = pesos.radio_parpado(pos, "L")
        c = pos["L_ojo"]
        suma = {}
        for nombre in ("entrecerrar_L", "ojo_apretar_L"):
            for i, d in _generar(nombre, m, pos, med, mapa).items():
                t = suma.setdefault(i, [0.0, 0.0, 0.0])
                for k in range(3):
                    t[k] += d[k]
        hacia = _hacia_el_ojo(m, pos, suma)
        for i, h in hacia.items():
            if math.dist(m.puntos[i], c) < formas.GLOBO[0] * r:
                self.assertLessEqual(h, 1e-9, i)

    def test_lejos_del_ojo_igual(self):
        m, pos, med, mapa = _cara(0.5)
        r = pesos.radio_parpado(pos, "L")
        c = pos["L_ojo"]
        for nombre in ("ojo_apretar_L", "entrecerrar_L"):
            sin = self._sin_globo(nombre, m, pos, med, mapa)
            con = _generar(nombre, m, pos, med, mapa)
            for i, d in sin.items():
                if math.dist(m.puntos[i], c) >= formas.GLOBO[1] * r:
                    self.assertEqual(tuple(con[i]), tuple(d), (nombre, i))

    def test_las_de_la_boca_no(self):
        self.assertFalse(formas._con_globo(formas.buscar("sonrisa_L")[0]))
        self.assertFalse(formas._con_globo(formas.buscar("fruncir_O")[0]))
        self.assertTrue(formas._con_globo(formas.buscar("ojo_apretar_R")[0]))
        self.assertTrue(formas._con_globo(formas.buscar("entrecerrar_L")[0]))
        # ni las de la ceja ni la mejilla: solas no meten nada y la mejilla se juntaría debajo del ojo
        self.assertFalse(formas._con_globo(formas.buscar("ceja_juntar_L")[0]))
        self.assertFalse(formas._con_globo(formas.buscar("mejilla_arriba_L")[0]))


def _perfil(f, us=None):
    us = us or [k / 20.0 for k in range(1, 20)]
    return [(u, f(u)) for u in us]


class TopeDelCierre(unittest.TestCase):
    """Lo que el tope del cierre le quita al parpadeo por una forma (``autocomprobar.cierre_tope``)."""

    def test_forma_que_cierra_igual_en_todo_el_ojo(self):
        base = _perfil(lambda u: 0.0)
        con = _perfil(lambda u: -5.0)
        tope = _perfil(lambda u: 0.0)  # el tope abre lo mismo en todo el ojo
        self.assertAlmostEqual(autocomprobar.cierre_tope(base, con, tope, 5.0), 5.0)
        self.assertEqual(autocomprobar.cierre_tope(base, base, base, 0.0), 0.0)

    def test_sin_rendija_donde_la_forma_cierra_menos(self):
        # junto al lagrimal la forma cierra 0,5° y en el medio 5: quitando 5 quedaría una rendija de 4,5°
        base = _perfil(lambda u: 0.0)
        con = _perfil(lambda u: -0.5 if u < 0.15 else -5.0)
        tope = [(u, c + 5.0) for u, c in con]
        g = autocomprobar.cierre_tope(base, con, tope, 5.0)
        self.assertAlmostEqual(g, 0.5 + autocomprobar.GRADOS_RENDIJA)
        self.assertLessEqual(max(c + g for _, c in con), autocomprobar.GRADOS_RENDIJA + 1e-9)

    def test_donde_el_tope_no_llega_no_cuenta(self):
        # junto al lagrimal los párpados giran menos: el tope casi no abre ahí y no hace falta quitar menos
        base = _perfil(lambda u: 0.0)
        con = _perfil(lambda u: -0.5 if u < 0.15 else -5.0)
        tope = [(u, c + (0.2 if u < 0.15 else 1.0) * 5.0) for u, c in con]
        self.assertAlmostEqual(autocomprobar.cierre_tope(base, con, tope, 5.0), 5.0)

    def test_sin_cruzar_de_mas(self):
        # con el parpadeo solo ya se cruzan 4°; la forma cierra 2° en casi todo el ojo y 9 en un tramo: quitando 2,
        # ese tramo se cruzaría 7° más que sin la forma
        base = _perfil(lambda u: -4.0)
        con = _perfil(lambda u: -13.0 if 0.45 < u < 0.55 else -6.0)
        tope = [(u, c + 2.0) for u, c in con]
        self.assertAlmostEqual(autocomprobar.cierre_tope(base, con, tope, 2.0), 9.0 - autocomprobar.GRADOS_PARPADO)
        # y si así queda una rendija en otro tramo, mejor cruzados que con rendija
        con = _perfil(lambda u: -13.0 if 0.45 < u < 0.55 else (-4.0 if u < 0.15 else -6.0))
        tope = [(u, c + 2.0) for u, c in con]
        self.assertAlmostEqual(autocomprobar.cierre_tope(base, con, tope, 2.0), 4.0 + autocomprobar.GRADOS_RENDIJA)

    def test_forma_que_abre(self):
        # la ceja arriba abre 4° el medio y 1 junto a las esquinas: el tope cierra los 4 (sin cruzar más de 3)
        base = _perfil(lambda u: 0.0)
        con = _perfil(lambda u: 4.0 if 0.2 < u < 0.8 else 1.0)
        tope = [(u, c - 4.0) for u, c in con]
        self.assertAlmostEqual(autocomprobar.cierre_tope(base, con, tope, -4.0), -4.0)


class _MapaDeParpado(object):
    """Lo que mira ``pesos._por_delante_del_borde`` de un ``zonas.Mapa``: un ojo L en el origen (r = 1) con las
    esquinas en x = ±1, el borde de arriba a y = 0,5 y el de abajo a y = -0,4, y una fila de piel por delante de cada
    borde (``hondo`` más cerca de la abertura que él, vista de frente), a 0,2 del borde por la piel."""

    def __init__(self, hondo, xs=(-0.95, -0.6, -0.3, 0.0, 0.3, 0.6, 0.95)):
        self.puntos = [(-1.0, 0.0, 0.5), (1.0, 0.0, 0.5)]
        arriba, abajo = [], []
        for x in (-0.6, -0.2, 0.2, 0.6):
            arriba.append(self._nuevo((x, 0.5, 0.6)))
            abajo.append(self._nuevo((x, -0.4, 0.6)))
        self.delante_sup = [self._nuevo((x, 0.5 - hondo, 0.8)) for x in xs]
        self.delante_inf = [self._nuevo((x, -0.4 + hondo, 0.8)) for x in xs]
        self.ojos = {"L": (arriba, abajo, (0, 1))}

    def _nuevo(self, p):
        self.puntos.append(p)
        return len(self.puntos) - 1

    def dentro(self, i):
        return False

    def borde_ojo(self, lado, i):
        return 0.2 if i in self.delante_sup or i in self.delante_inf else 0.0

    def lado_ojo(self, lado, i):
        return 1 if i in self.delante_sup else (-1 if i in self.delante_inf else 0)


class ParpadoConGrosor(unittest.TestCase):
    """La piel del párpado de arriba más baja que el borde del hueco (el filo de delante de un párpado con grosor)
    guarda su factor como el borde (``pesos._por_delante_del_borde``)."""

    def test_parpado_con_grosor(self):
        mapa = _MapaDeParpado(0.2)
        salida = pesos._por_delante_del_borde(mapa.puntos, mapa, "L", (0.0, 0.0, 0.0), 1.0)
        # los del medio, sí; los de junto a las esquinas (x = ±0,95, fuera de TRAMO_GROSOR) y los del de abajo, no
        self.assertEqual(salida, set(mapa.delante_sup[1:-1]))

    def test_filo_apenas_mas_bajo(self):
        # O4: el filo 0,06 r más bajo que el borde en todo el párpado se alisa como siempre
        mapa = _MapaDeParpado(0.06)
        self.assertEqual(pesos._por_delante_del_borde(mapa.puntos, mapa, "L", (0.0, 0.0, 0.0), 1.0), set())

    def test_un_vertice_hondo_basta(self):
        # con grosor (alguno a más de GROSOR_MINIMO), cuentan también los que están poco más bajos que el borde
        mapa = _MapaDeParpado(0.06)
        x, y, z = mapa.puntos[mapa.delante_sup[3]]
        mapa.puntos[mapa.delante_sup[3]] = (x, 0.5 - 0.2, z)
        salida = pesos._por_delante_del_borde(mapa.puntos, mapa, "L", (0.0, 0.0, 0.0), 1.0)
        self.assertEqual(salida, set(mapa.delante_sup[1:-1]))

    def test_cara_de_prueba_y_mapa_sin_lados(self):
        m, pos, med, mapa = _cara()
        for lado in ("L", "R"):
            self.assertEqual(pesos._por_delante_del_borde(m.puntos, mapa, lado, pos[lado + "_ojo"],
                                                          pesos.radio_parpado(pos, lado)), set())

        class SinLados(object):
            ojos = mapa.ojos

        self.assertEqual(pesos._por_delante_del_borde(m.puntos, SinLados(), "L", pos["L_ojo"], 1.0), set())


class EntrecejoEnLaRabia(unittest.TestCase):
    """Las formas que bajan y juntan las cejas en la rabia, sumadas en los dos lados: la piel de entre las cejas se
    encoge sin doblarse (``ceja_int_bajar`` cae en alto con 0,30 D; con 0,25, en O2 se daban la vuelta 6 caras)."""

    PESOS = {"ceja_int_bajar": 1.0, "ceja_juntar": 0.8, "arrugar_nariz": 0.8, "ojo_apretar": 0.4, "ceja_bajar": 0.9}

    def _menor(self):
        m, pos, med, mapa = _cara()
        zon = _zonas(m, pos, med, mapa)
        D = med["D"]
        P = [list(p) for p in m.puntos]
        for base, w in self.PESOS.items():
            for lado in ("L", "R"):
                indices, deltas = formas.generar(base + "_" + lado, m.puntos, pos, None, med, None, zon)
                for i, d in zip(indices, deltas):
                    for k in range(3):
                        P[i][k] += w * d[k]
        y_ceja, y_nariz = pos["L_ceja_int"][1], pos["C_nariz"][1]
        menor = math.inf
        for cara in m.caras:
            for k in range(len(cara)):
                a, b = cara[k], cara[(k + 1) % len(cara)]
                pa, pb = m.puntos[a], m.puntos[b]
                if max(abs(pa[0]), abs(pb[0])) < 0.25 * D and y_nariz < min(pa[1], pb[1]) and \
                        max(pa[1], pb[1]) < y_ceja + 0.1 * D:
                    menor = min(menor, math.dist(P[a], P[b]) / math.dist(pa, pb))
        return menor

    def test_el_entrecejo_no_se_encoge_de_golpe(self):
        # en la cara de prueba: 0,57 con la caída de 0,30 D y 0,54 con la de 0,25
        self.assertGreater(self._menor(), 0.55)



class TamanoSinApretar(unittest.TestCase):
    """La piel de alrededor del ojo se aparta con el tamaño del ojo en línea recta (``pesos.TAMANO_OJO_ALCANCE``):
    se encoge lo mismo en toda la franja y no toda junto al borde del ojo, donde con el parpadeo se daban la vuelta
    caras del pliegue y del lagrimal."""

    def _radial(self, s, direccion):
        """``[(d, d')]``: la distancia al centro del ojo de puntos de la cara de prueba antes y con el ojo a ``s``."""
        _, pos, _, _ = _cara()
        e, r = pos["L_ojo"], pesos.radio_parpado(pos, "L")
        salida = []
        for k in range(1, 400):
            d = 0.01 * k * r
            p = tuple(e[j] + d * direccion[j] for j in range(3))
            salida.append((d, d * (1.0 + (s - 1.0) * pesos.peso_tamano_ojo(p, pos, "L"))))
        return salida

    def test_se_encoge_poco_con_el_ojo_grande(self):
        a0, a1 = pesos.TAMANO_OJO_ALCANCE
        for direccion in ((0, 1, 0), (0.6, 0.0, 0.8), (-0.6, -0.48, 0.64)):
            pares = self._radial(1.8, direccion)
            menor = min((b1 - b0) / (d1 - d0) for (d0, b0), (d1, b1) in zip(pares, pares[1:]))
            self.assertAlmostEqual(menor, 1.0 - 0.8 * a0 / (a1 - a0), delta=0.02)
            self.assertGreater(menor, 0.55)  # con r²/d², 0,2 junto al borde del ojo

    def test_sin_doblarse_hasta_casi_el_triple(self):
        for s in (0.3, 2.5, 2.9):
            for direccion in ((0, 1, 0), (-0.6, -0.48, 0.64)):
                pares = self._radial(s, direccion)
                for (_, b0), (_, b1) in zip(pares, pares[1:]):
                    self.assertGreater(b1, b0)

    def test_dentro_entera_y_fuera_nada(self):
        _, pos, _, _ = _cara()
        e, r = pos["L_ojo"], pesos.radio_parpado(pos, "L")
        a0, a1 = pesos.TAMANO_OJO_ALCANCE
        self.assertEqual(pesos.peso_tamano_ojo((e[0], e[1] + 0.99 * a0 * r, e[2]), pos, "L"), 1.0)
        self.assertAlmostEqual(pesos.peso_tamano_ojo((e[0], e[1] + 1.001 * a0 * r, e[2]), pos, "L"), 1.0, delta=0.01)
        self.assertEqual(pesos.peso_tamano_ojo((e[0], e[1], e[2] + a1 * r), pos, "L"), 0.0)
        # el apartamiento baja en línea recta: a medio camino, la mitad del del borde de dentro
        medio = 0.5 * (a0 + a1) * r
        w = pesos.peso_tamano_ojo((e[0], e[1], e[2] + medio), pos, "L")
        self.assertAlmostEqual(w * medio, 0.5 * a0 * r, places=9)


class _CmdsDelTope(object):
    """Lo de ``maya.cmds`` que usa ``rig_maya._cierres_cerrado``: atributos con valor, conexiones de los pesos."""

    def __init__(self, valores, conexiones, sin=()):
        self.valores, self.conexiones, self.sin = dict(valores), dict(conexiones), set(sin)

    def objExists(self, nombre):
        return nombre.split(".")[0] not in self.sin

    def attributeQuery(self, *a, **k):
        return True

    def getAttr(self, attr, settable=False):
        return True if settable else self.valores.get(attr, 0.0)

    def setAttr(self, attr, valor):
        self.valores[attr] = valor

    def listConnections(self, attr, **k):
        return [self.conexiones[attr]] if attr in self.conexiones else []

    def disconnectAttr(self, origen, attr):
        del self.conexiones[attr]

    def connectAttr(self, origen, attr, force=False):
        self.conexiones[attr] = origen
        self.valores[attr] = self.valores.get(origen, 0.0)  # el valor, el de lo que lo mueve (en reposo, 0)


class TopeConSuControl(unittest.TestCase):
    """``rig_maya._cierres_cerrado``: las formas cuyo control también sube el párpado de abajo (entrecerrar, la
    mejilla) se miden con el ojo cerrado y su control puesto; solas no van nunca y cierran otra cosa."""

    FORMAS = ("entrecerrar_L", "ojo_apretar_L")

    def _medir(self, sin=()):
        nodos = {f: "frn_L_parpado_" + rig_maya._CIERRE_FORMA.format(f) for f in self.FORMAS}
        peso = {f: "bs." + f for f in self.FORMAS}
        cmds_ = _CmdsDelTope({n + ".input2": -7.0 for n in nodos.values()},
                             {peso[f]: "driver_" + f + ".output" for f in self.FORMAS}, sin)

        def posar_y_leer(cabeza, valores):
            # el medio del ojo cerrado: entrecerrar cierra 5° sola y 3° con el párpado de abajo subido por su
            # control; ojo_apretar, 4°; el tope abre lo que le quita a cada una
            t = valores.get("L_parpado_inf_CTRL.translateY", 0.0)
            v = cmds_.valores
            w_e, w_a = v.get(peso["entrecerrar_L"], 0.0), v.get(peso["ojo_apretar_L"], 0.0)
            tope_e, tope_a = -v[nodos["entrecerrar_L"] + ".input2"], -v[nodos["ojo_apretar_L"] + ".input2"]
            return w_e * (tope_e - (5.0 - 2.0 * t)) + w_a * (tope_a - 4.0)

        _, pos, _, _ = _cara()
        perfil = lambda medio: [(u, medio) for u in (0.2, 0.5, 0.8)]  # noqa: E731
        with mock.patch.object(rig_maya, "cmds", cmds_), \
                mock.patch.object(rig_maya, "posar_y_leer", posar_y_leer), \
                mock.patch.object(rig_maya.formas_maya, "peso", lambda f, *a: peso[f]), \
                mock.patch.object(rig_maya.autocomprobar_, "medir_parpado", lambda p, *a: p), \
                mock.patch.object(rig_maya.autocomprobar_, "_faltas", lambda p, *a, **k: perfil(p)):
            salida = rig_maya._cierres_cerrado("cabeza", "L", object(), pos, self.FORMAS)
        return salida, cmds_, nodos, peso

    def test_con_su_control(self):
        salida, cmds_, nodos, peso = self._medir()
        self.assertAlmostEqual(salida["entrecerrar_L"], 3.0)  # sola habría salido 5: con su control, de más
        self.assertAlmostEqual(salida["ojo_apretar_L"], 4.0)
        # todo como estaba: los topes, los pesos conectados a lo suyo
        for n in nodos.values():
            self.assertEqual(cmds_.valores[n + ".input2"], -7.0)
        for f in self.FORMAS:
            self.assertEqual(cmds_.conexiones[peso[f]], "driver_" + f + ".output")

    def test_sin_su_control_se_mide_sola(self):
        salida, _, _, _ = self._medir(sin=("L_parpado_inf_CTRL",))
        self.assertAlmostEqual(salida["entrecerrar_L"], 5.0)

    def test_contexto(self):
        cmds_ = _CmdsDelTope({}, {})
        with mock.patch.object(rig_maya, "cmds", cmds_):
            self.assertEqual(rig_maya._contexto_cierre("entrecerrar_L", "L"), {"L_parpado_inf_CTRL.translateY": 1.0})
            self.assertEqual(rig_maya._contexto_cierre("mejilla_arriba_R", "R"), {"R_mejilla_CTRL.translateY": 1.0})
            self.assertEqual(rig_maya._contexto_cierre("ojo_apretar_L", "L"), {})
            self.assertEqual(rig_maya._contexto_cierre("ceja_bajar_L", "L"), {})


if __name__ == "__main__":
    unittest.main()
