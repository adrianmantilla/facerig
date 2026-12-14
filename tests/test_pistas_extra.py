"""Lo nuevo de la línea de tiempo: modos de pista, vida, mirada que se adelanta, variación, secuencias,
marcadores, y la voz (lip sync y acentos)."""

import json
import math
import os
import struct
import tempfile
import unittest
import wave

try:
    import numpy
except ImportError:  # Maya 2025 y 2026 no lo traen
    numpy = None

from facerig import pistas, poses, voz

SMILE = "L_comisura_CTRL.translateY"
CEJA = "L_ceja_CTRL.translateY"
MANDIBULA = "C_mandibula_CTRL.translateY"
VIS_A = "C_boca_CTRL.vis_A"
CANALES = [SMILE, CEJA, MANDIBULA, VIS_A, "C_mirada_CTRL.translateX", "C_cabeza_CTRL.rotateX"]
DEF = {c: 0.0 for c in CANALES}


def ev(linea, t, canal):
    return pistas.evaluar(linea, t, [canal], DEF)[canal]


class Modos(unittest.TestCase):

    def setUp(self):
        self.l = pistas.nueva(24)
        self.cara = self.l["pistas"][0]["id"]
        pistas.anadir_expresion(self.l, self.cara, "alegria", {SMILE: 0.8, CEJA: 0.2}, 0, 100)

    def test_lipsync_no_borra_la_emocion(self):
        pistas.poner_visemas(self.l, [{"t": 50, "vis": "A", "intensidad": 1.0, "antes": 3, "despues": 3}])
        self.assertAlmostEqual(ev(self.l, 50, SMILE), 0.8)
        self.assertAlmostEqual(ev(self.l, 50, VIS_A), 1.0)
        self.assertLess(ev(self.l, 50, MANDIBULA), -0.4)
        lip = next(p for p in self.l["pistas"] if p["nombre"] == "Lip sync")
        self.assertEqual((lip["modo"], lip["solapes"]), ("propios", True))

    def test_bocas_seguidas_se_solapan_sin_cerrar(self):
        pistas.poner_visemas(self.l, [{"t": 40, "vis": "A", "antes": 3, "despues": 4},
                                      {"t": 44, "vis": "A", "antes": 4, "despues": 3}])
        lip = next(p for p in self.l["pistas"] if p["nombre"] == "Lip sync")
        self.assertEqual([b["inicio"] for b in lip["bloques"]], [37, 40])  # se pisan
        self.assertGreater(ev(self.l, 42, VIS_A), 0.5)  # entre las dos no se cierra la boca

    def test_acentos_se_suman(self):
        pistas.poner_acentos(self.l, [{"t": 50, "intensidad": 1.0}])
        self.assertAlmostEqual(ev(self.l, 50, CEJA), 0.2 + pistas.ACENTO[CEJA], places=3)
        self.assertAlmostEqual(ev(self.l, 50, SMILE), 0.8)

    def test_vida(self):
        vida = pistas.anadir_pista(self.l, "vida")["id"]
        pistas.vida_automatica(self.l, vida, 0, 240)
        valores = [ev(self.l, t, "C_cabeza_CTRL.rotateX") for t in range(20, 220, 7)]
        self.assertTrue(any(abs(v) > 0.05 for v in valores))
        self.assertTrue(any(abs(v) > 1.0 for v in valores))  # se tiene que ver
        self.assertTrue(all(abs(v) <= pistas.VIDA_RUIDO["C_cabeza_CTRL.rotateX"] + 1e-9 for v in valores))
        self.assertEqual(ev(self.l, 300, "C_cabeza_CTRL.rotateX"), 0.0)
        mirada = {ev(self.l, t, "C_mirada_CTRL.translateX") for t in range(20, 220, 5)}
        self.assertGreater(len(mirada), 3)  # sacadas
        self.assertEqual(valores, [ev(self.l, t, "C_cabeza_CTRL.rotateX") for t in range(20, 220, 7)])
        self.assertNotIn("_sacadas", pistas.a_texto(self.l))

    def test_mirada_se_adelanta(self):
        l = pistas.nueva(24)
        b = pistas.anadir_expresion(l, l["pistas"][0]["id"], "x", {"C_mirada_CTRL.translateX": 1.0}, 20, 40)
        b["entrada"] = 0.0
        self.assertGreater(ev(l, 18, "C_mirada_CTRL.translateX"), 0.9)  # 2 fotogramas antes ya mira
        self.assertEqual(ev(l, 18, SMILE), 0.0)
        l["mirada_adelanto"] = 0.0
        self.assertEqual(ev(l, 18, "C_mirada_CTRL.translateX"), 0.0)


class Parpadeos(unittest.TestCase):

    def test_linea_corta_lleva_al_menos_uno(self):
        l = pistas.nueva(24)
        nuevos = pistas.parpadeos_automaticos(l, l["pistas"][1]["id"], 10, 34)
        self.assertEqual(len(nuevos), 1)
        self.assertTrue(10 <= nuevos[0]["inicio"] and pistas.fin(nuevos[0]) <= 34)
        self.assertEqual(pistas.parpadeos_automaticos(l, l["pistas"][1]["id"], 10, 12), [])


class Variar(unittest.TestCase):

    def test_repetida_sale_distinta(self):
        l = pistas.nueva(24)
        cara = l["pistas"][0]["id"]
        pistas.anadir_expresion(l, cara, "alegria", {SMILE: 0.8}, 0, 20)
        pistas.anadir_expresion(l, cara, "alegria", {SMILE: 0.8}, 40, 20)
        a, b = ev(l, 10, SMILE), ev(l, 50, SMILE)
        self.assertAlmostEqual(a, 0.8)
        self.assertNotAlmostEqual(b, 0.8)
        self.assertLess(abs(b - 0.8), 0.8 * pistas.VARIACION + 1e-9)
        l["variar"] = False
        self.assertAlmostEqual(ev(l, 50, SMILE), 0.8)

    def test_un_corte_sigue_igual(self):
        l = pistas.nueva(24)
        cara = l["pistas"][0]["id"]
        pistas.anadir_expresion(l, cara, "alegria", {SMILE: 0.8}, 0, 20)
        b = pistas.anadir_expresion(l, cara, "alegria", {SMILE: 0.8}, 40, 40)
        antes = ev(l, 70, SMILE)
        pistas.cortar(l, b["id"], 60)
        self.assertAlmostEqual(ev(l, 70, SMILE), antes)

    def test_retocar_una_repetida(self):
        l = pistas.nueva(24)
        cara = l["pistas"][0]["id"]
        pistas.anadir_expresion(l, cara, "alegria", {SMILE: 0.8, CEJA: 0.3}, 0, 20)
        b = pistas.anadir_expresion(l, cara, "alegria", {SMILE: 0.8, CEJA: 0.3}, 40, 20)
        ceja = ev(l, 50, CEJA)
        pistas.retocar(l, b["id"], 50, {SMILE: 0.5}, DEF)
        self.assertAlmostEqual(ev(l, 50, SMILE), 0.5)
        self.assertAlmostEqual(ev(l, 50, CEJA), ceja)  # lo demás se queda como se veía


class Editar(unittest.TestCase):

    def setUp(self):
        self.l = pistas.nueva(24)
        self.cara = self.l["pistas"][0]["id"]
        self.a = pistas.anadir_expresion(self.l, self.cara, "alegria", {SMILE: 0.8}, 10, 20)
        self.b = pistas.anadir_parpadeo(self.l, self.l["pistas"][1]["id"], 20)

    def test_reemplazar(self):
        self.a["retocada"] = True
        pistas.poner(self.l, self.a["id"], intensidad=0.5)
        pistas.reemplazar(self.l, self.a["id"], "enfado", {CEJA: -0.5})
        self.assertEqual((self.a["pose"], self.a["intensidad"], self.a["inicio"]), ("enfado", 0.5, 10))
        self.assertNotIn("retocada", self.a)

    def test_mover_y_escalar_varios(self):
        pistas.mover_varios(self.l, [self.a["id"], self.b["id"]], 5)
        self.assertEqual((self.a["inicio"], self.b["inicio"]), (15, 25))
        pistas.mover_varios(self.l, [self.a["id"], self.b["id"]], -100)
        self.assertEqual(self.a["inicio"], 0)
        pistas.escalar(self.l, [self.a["id"], self.b["id"]], 0, 2.0)
        self.assertEqual((self.a["duracion"], self.b["inicio"]), (40, 20))

    def test_secuencia(self):
        datos = pistas.copiar(self.l, [self.a["id"], self.b["id"]])
        json.dumps(datos)
        otra = pistas.nueva(24)
        nuevos = pistas.pegar(otra, datos, 100)
        self.assertEqual([b["inicio"] for b in nuevos], [100, 110])
        self.assertEqual(nuevos[0]["pose"], "alegria")
        # una pista que no hay se crea
        boca = pistas.anadir_pista(self.l, "expresion", "boca")["id"]
        c = pistas.anadir_expresion(self.l, boca, "x", {SMILE: 1.0}, 0, 10)
        n = len(otra["pistas"])
        pistas.pegar(otra, pistas.copiar(self.l, [c["id"]]), 0)
        self.assertEqual(len(otra["pistas"]), n + 1)

    def test_marcadores(self):
        m = pistas.anadir_marcador(self.l, 30, "entra")
        pistas.anadir_marcador(self.l, 10, "")
        self.assertEqual([x["t"] for x in self.l["marcadores"]], [10, 30])
        self.assertEqual(pistas.marcador_vecino(self.l, 12), 30)
        self.assertEqual(pistas.marcador_vecino(self.l, 12, adelante=False), 10)
        pistas.mover_marcador(self.l, m["id"], 5)
        pistas.renombrar_marcador(self.l, m["id"], "sale")
        self.assertEqual(self.l["marcadores"][0]["nombre"], "sale")
        otra = pistas.de_texto(pistas.a_texto(self.l))
        self.assertEqual(len(otra["marcadores"]), 2)
        self.assertGreater(otra["siguiente"], m["id"])
        pistas.quitar_marcador(self.l, m["id"])
        self.assertEqual(len(self.l["marcadores"]), 1)


def voz_sintetica(ruta, silabas=6, sr=16000, formato="wav", canales=1, extensible=False):
    """Sílabas sintéticas: ráfagas de vocal (dos formantes) separadas por silencios cortos (sin numpy)."""
    x = [0.0] * int(0.2 * sr)
    formantes = [(750, 1300), (450, 2000), (500, 900)]
    for i in range(silabas):
        f1, f2 = formantes[i % 3]
        n = int(0.18 * sr)
        for k in range(n):
            t = k / float(sr)
            env = math.sin(math.pi * k / n) ** 2
            x.append(env * (math.sin(2 * math.pi * f1 * t) + 0.6 * math.sin(2 * math.pi * f2 * t)
                            + 0.3 * math.sin(2 * math.pi * 130 * t)))
        x.extend([0.0] * int(0.07 * sr))
    x.extend([0.0] * int(0.3 * sr))
    tope = max(abs(v) for v in x)
    enteros = [int(v / tope * 20000) for v in x]
    intercalados = [v for v in enteros for _ in range(canales)]
    if formato == "wav" and not extensible:
        with wave.open(ruta, "wb") as w:
            w.setnchannels(canales)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(struct.pack("<{}h".format(len(intercalados)), *intercalados))
    elif formato == "wav":  # WAVE_FORMAT_EXTENSIBLE, como los de ffmpeg (el wave de Python 3.11 no los abre)
        datos = struct.pack("<{}h".format(len(intercalados)), *intercalados)
        guid_pcm = b"\x01\x00\x00\x00\x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71"
        fmt = struct.pack("<HHIIHH", 0xFFFE, canales, sr, sr * 2 * canales, 2 * canales, 16)
        fmt += struct.pack("<HHI", 22, 16, 3 if canales == 2 else 4) + guid_pcm
        cuerpo = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(datos)) + datos
        with open(ruta, "wb") as f:
            f.write(b"RIFF" + struct.pack("<I", len(cuerpo)) + cuerpo)
    else:  # AIFF a mano
        datos = struct.pack(">{}h".format(len(enteros)), *enteros)
        exp = 16383 + 13  # 16000 = 1.953125 * 2^13
        mant = int(sr / 2.0 ** 13 * 2 ** 63)
        comm = struct.pack(">hIh", 1, len(enteros), 16) + struct.pack(">HQ", exp, mant)
        ssnd = struct.pack(">II", 0, 0) + datos
        cuerpo = b"AIFF" + b"COMM" + struct.pack(">I", len(comm)) + comm + b"SSND" + struct.pack(">I", len(ssnd)) + ssnd
        with open(ruta, "wb") as f:
            f.write(b"FORM" + struct.pack(">I", len(cuerpo)) + cuerpo)
    return len(x) / float(sr)


class Voz(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.carpeta = tempfile.mkdtemp()
        cls.wav = os.path.join(cls.carpeta, "voz.wav")
        cls.aiff = os.path.join(cls.carpeta, "voz.aiff")
        cls.dura = voz_sintetica(cls.wav)
        voz_sintetica(cls.aiff, formato="aiff")

    def test_leer_wav_y_aiff(self):
        a, sr = voz.leer(self.wav)
        b, sr2 = voz.leer(self.aiff)
        self.assertEqual((sr, sr2), (16000, 16000))
        self.assertEqual(len(a), len(b))
        self.assertLess(max(abs(float(p) - float(q)) for p, q in zip(a, b)), 1e-4)

    def test_silabas_y_bocas(self):
        x, sr = voz.leer(self.wav)
        an = voz.analizar(x, sr, 24)
        self.assertEqual(an["n"], math.ceil(len(x) / (sr / 24.0)))
        self.assertEqual(len(voz.silabas(an)), 6)
        eventos = voz.visemas_audio(an)
        vocales = [e["vis"] for e in eventos if e["vis"] in "AEOU"]
        self.assertEqual(vocales[:3], ["A", "E", "O"])
        json.dumps(eventos)  # se guardan en la escena

    def test_texto(self):
        self.assertEqual("".join(v for v, _ in voz.fonemas("Hola, me llamo Pablo y hoy")),
                         "OAMEAMOMAMOEO")
        self.assertEqual("".join(v for v, _ in voz.fonemas("que guiso fue")), "EEOFE")
        x, sr = voz.leer(self.wav)
        an = voz.analizar(x, sr, 24)
        eventos = voz.visemas_texto(an, "ma pe mo ma pe mo")
        self.assertEqual([e["vis"] for e in eventos], list("MAMEMOMAMEMO"))
        ts = [e["t"] for e in eventos]
        self.assertEqual(ts, sorted(ts))

    def test_acentos(self):
        x, sr = voz.leer(self.wav)
        an = voz.analizar(x, sr, 24)
        ac = voz.acentos(an, separacion=0.3)
        self.assertTrue(ac)
        json.dumps(ac)
        self.assertEqual(voz.desplazar(ac, 10)[0]["t"], ac[0]["t"] + 10)

    def test_wav_extensible_y_estereo(self):
        """Los WAV «extensibles» (ffmpeg) y en estéreo se leen igual en Maya 2025, 2026 y 2027."""
        ruta = os.path.join(self.carpeta, "extensible.wav")
        voz_sintetica(ruta, canales=2, extensible=True)
        a, sr = voz.leer(self.wav)
        b, sr2 = voz.leer(ruta)
        self.assertEqual((sr, len(a)), (sr2, len(b)))
        self.assertLess(max(abs(float(p) - float(q)) for p, q in zip(a, b)), 1e-4)


class VozSinNumpy(unittest.TestCase):
    """En Maya 2025 y 2026 no hay numpy: la voz sale igual en Python puro."""

    @classmethod
    def setUpClass(cls):
        cls.carpeta = tempfile.mkdtemp()
        cls.wav = os.path.join(cls.carpeta, "voz.wav")
        voz_sintetica(cls.wav)

    def tearDown(self):
        voz.SIN_NUMPY = False

    def _todo(self, sin):
        voz.SIN_NUMPY = sin
        x, sr = voz.leer(self.wav)
        an = voz.analizar(x, sr, 24)
        return (an, [e["vis"] for e in voz.visemas_audio(an)], [e["vis"] for e in voz.visemas_texto(an, "ma pe mo")],
                [a["t"] for a in voz.acentos(an, separacion=0.3)])

    def test_funciona_sin_numpy(self):
        an, audio, texto, acentos = self._todo(True)
        self.assertFalse(voz.con_numpy())
        self.assertEqual(len(voz.silabas(an)), 6)
        self.assertEqual([v for v in audio if v in "AEOU"][:3], ["A", "E", "O"])
        self.assertTrue(acentos)

    @unittest.skipIf(numpy is None, "sin numpy no hay con qué comparar")
    def test_igual_con_y_sin_numpy(self):
        con, sin = self._todo(False), self._todo(True)
        self.assertEqual(con[1:], sin[1:])
        for clave in ("energia", "cruces"):
            self.assertLess(max(abs(p - q) for p, q in zip(con[0][clave], sin[0][clave])), 1e-5)


if __name__ == "__main__":
    unittest.main()


class Fundir(unittest.TestCase):

    def test_seguidas_no_vuelven_a_reposo(self):
        l = pistas.nueva(24)
        l["variar"], l["mirada_adelanto"] = False, 0
        pid = l["pistas"][0]["id"]
        c = "C_mandibula_CTRL.translateY"
        pistas.anadir_expresion(l, pid, "A", {c: 1.0}, 0, 24)
        pistas.anadir_expresion(l, pid, "B", {c: -1.0}, 26, 24)
        valor = lambda f: pistas.evaluar(l, f, [c], {c: 0.0})[c]
        self.assertAlmostEqual(valor(25), 1.0)          # en el hueco aguanta
        self.assertAlmostEqual(valor(35), -1.0)
        self.assertTrue(-1.0 < valor(28) < 1.0)
        l["fundir"] = False
        self.assertAlmostEqual(valor(25), 0.0)           # sin fundir, vuelve a reposo

    def test_lejos_no_se_funden(self):
        l = pistas.nueva(24)
        l["variar"], l["mirada_adelanto"] = False, 0
        pid = l["pistas"][0]["id"]
        c = "C_mandibula_CTRL.translateY"
        pistas.anadir_expresion(l, pid, "A", {c: 1.0}, 0, 24)
        pistas.anadir_expresion(l, pid, "B", {c: -1.0}, 40, 24)
        self.assertAlmostEqual(pistas.evaluar(l, 32, [c], {c: 0.0})[c], 0.0)


class Hueco(unittest.TestCase):

    def test_duracion_que_cabe(self):
        l = pistas.nueva(24)
        p = l["pistas"][0]
        pistas.anadir_expresion(l, p["id"], "A", {}, 0, 24)
        pistas.anadir_expresion(l, p["id"], "B", {}, 34, 24)
        self.assertEqual(pistas.duracion_que_cabe(p, 24, 24), 10.0)
        self.assertEqual(pistas.duracion_que_cabe(p, 30, 24), 24)    # menos que AJUSTE_MINIMO: no recorta
        self.assertEqual(pistas.duracion_que_cabe(p, 10, 24), 24)    # encima de un bloque
        self.assertEqual(pistas.duracion_que_cabe(p, 80, 24), 24)


class CapturaEnPistas(unittest.TestCase):
    """El bloque de captura en el motor: se suma, con su envolvente, desfase al recortar e intensidad por zonas."""

    def setUp(self):
        import json
        import tempfile
        datos = {"fps": 24, "fotogramas": [{"formas": {"jawOpen": 0.0}, "cabeza": [0, 0, 0]}] * 24 +
                 [{"formas": {"jawOpen": 1.0}, "cabeza": [0, 0, 0]}] * 24}
        self.ruta = os.path.join(tempfile.mkdtemp(), "c.json")
        with open(self.ruta, "w") as f:
            json.dump(datos, f)
        self.l = pistas.nueva(24)
        self.p = pistas.anadir_pista(self.l, "captura")
        self.c = "C_mandibula_CTRL.translateY"

    def valor(self, f):
        return pistas.evaluar(self.l, f, [self.c], {self.c: 0.0})[self.c]

    def test_suma_recorta_y_zonas(self):
        b = pistas.anadir_captura(self.l, self.p["id"], self.ruta, 10, 48)
        self.assertEqual(self.valor(5), 0.0)
        self.assertAlmostEqual(self.valor(40), -1.0)
        pistas.poner(self.l, b["id"], zonas={"mandibula": 0.5})
        self.assertAlmostEqual(self.valor(45), -0.5)
        pistas.estirar(self.l, b["id"], "inicio", 20)      # recortar por delante no mueve lo capturado
        self.assertEqual(b["desfase"], 10.0)
        self.assertAlmostEqual(self.valor(45), -0.5)
        texto = pistas.a_texto(self.l)
        self.assertNotIn("_curvas", texto)
        otra = pistas.de_texto(texto)
        self.assertEqual(pistas.bloque(otra, b["id"])[1]["desfase"], 10.0)

    def test_solo_en_su_pista(self):
        e = pistas.anadir_pista(self.l, "expresion")
        with self.assertRaises(ValueError):
            pistas.anadir_captura(self.l, e["id"], self.ruta, 0, 10)
