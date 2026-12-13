"""La captura de vídeo: de los valores del analizador (MediaPipe) a los canales de FaceRig, sin Maya ni MediaPipe."""

import unittest

from facerig import captura


def fotograma(cabeza=(0.0, 0.0, 0.0), **formas):
    return {"formas": formas, "cabeza": list(cabeza)}


class Traducir(unittest.TestCase):

    def test_reposo_calibrado(self):
        reposo = fotograma(mouthPucker=0.3, jawOpen=0.1)
        self.assertEqual({k: v for k, v in captura.traducir(reposo, reposo).items() if abs(v) > 1e-9}, {})
        boca = captura.traducir(fotograma(mouthPucker=0.3, jawOpen=1.0), reposo)
        self.assertAlmostEqual(boca["C_mandibula_CTRL.translateY"], -1.0)

    def test_izquierda_y_espejo(self):
        sonrisa = fotograma(mouthSmileLeft=1.0)
        self.assertAlmostEqual(captura.traducir(sonrisa)["L_comisura_CTRL.translateY"], 1.0)
        self.assertNotIn("R_comisura_CTRL.translateY", captura.traducir(sonrisa))
        self.assertAlmostEqual(captura.traducir(sonrisa, espejo=True)["R_comisura_CTRL.translateY"], 1.0)

    def test_parpadeo_reescalado(self):
        self.assertAlmostEqual(captura.traducir(fotograma(eyeBlinkLeft=0.5))["L_parpado_CTRL.parpadeo"], 1.0)
        self.assertNotIn("L_parpado_CTRL.parpadeo", captura.traducir(fotograma(eyeBlinkLeft=0.05)))

    def test_cabeza_y_zonas(self):
        reposo = fotograma((1.0, 2.0, 0.0))
        giro = captura.traducir(fotograma((1.0, 22.0, 0.0), jawOpen=1.0), reposo, zonas={"cabeza": 0.5})
        self.assertAlmostEqual(giro["C_cabeza_CTRL.rotateY"], 10.0)
        self.assertAlmostEqual(giro["C_mandibula_CTRL.translateY"], -1.0)
        self.assertIsNone(captura.traducir(None))

    def test_mirada(self):
        izquierda = captura.traducir(fotograma(eyeLookOutLeft=1.0, eyeLookInRight=1.0))
        self.assertGreater(izquierda["C_mirada_CTRL.translateX"], 0.0)


class Curvas(unittest.TestCase):

    def test_remuestrear_suavizar_y_huecos(self):
        fs = [fotograma(jawOpen=0.0)] + [fotograma(jawOpen=1.0)] * 4 + [None, fotograma(jawOpen=1.0)]
        datos = {"fps": 30.0, "fotogramas": fs}
        c = captura.curvas(datos, 15.0, suavizado=0, defectos={"C_mandibula_CTRL.translateY": 0.5})
        serie = c["C_mandibula_CTRL.translateY"]
        self.assertEqual(len(serie), 4)                 # 7 fotogramas a 30 → 0..6 → 4 a 15 fps
        self.assertAlmostEqual(serie[0], 0.5)
        self.assertAlmostEqual(serie[1], -0.5)
        self.assertAlmostEqual(serie[3], -0.5)          # el hueco sin cara sigue con el último valor
        suave = captura.suavizar([0.0, 0.0, 1.0, 0.0, 0.0], 1)
        self.assertTrue(0.0 < suave[1] < suave[2] < 1.0)


if __name__ == "__main__":
    unittest.main()


class Proceso(unittest.TestCase):

    def test_video_y_salida(self):
        import os
        import tempfile
        from facerig import captura_proceso
        carpeta = tempfile.mkdtemp()
        video = os.path.join(carpeta, "Cara.MOV")
        open(video, "w").close()
        self.assertTrue(captura_proceso.es_video(video))
        self.assertFalse(captura_proceso.es_video(os.path.join(carpeta, "voz.wav")))
        self.assertEqual(captura_proceso.salida_para(video, carpeta),
                         os.path.join(carpeta, "facerig_captura", "Cara.json"))
