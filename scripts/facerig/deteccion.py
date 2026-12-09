"""Reconocer qué malla es cada pieza de la cara (cabeza, ojos, dientes y lengua). No depende de Maya.

Se miran todas las mallas por su forma y su sitio, siempre en el mismo orden, y el nombre solo desempata:

- La cabeza es la malla que envuelve a los dos ojos: desde el centro de cada ojo, los rayos hacia los dos lados,
  arriba, abajo y atrás chocan con ella (el pelo no envuelve por debajo; el cuerpo y los dientes no llegan). Entre las
  que envuelven, la de caja mayor. Sin ojos aparte, la caja mayor con uno o dos trozos (el pelo tiene decenas).
- Los ojos, la pareja simétrica más grande de piezas redondas y parecidas dentro de la cabeza, delante y en la mitad
  de arriba. Un nombre de otra pieza (los dientes, la lengua) aparta a una malla de los ojos, salvo que sin ella no
  haya pareja: la forma manda. Con los dos ojos en una sola malla (dos trozos redondos y simétricos), los ojos son
  ella, partida por la mitad (``ojos_juntos``). Con la cabeza girada a un lado, la simetría se mira respecto al plano
  que parte por la mitad lo que mide la cabeza a lo largo de la línea de los ojos, y lo de la boca se mide desde la
  cabeza (``_EnMarco``), como si estuviera derecha.
- La boca se estima con los ojos (D, la distancia vertical ojo-boca). Primero la lengua, por su nombre o por su forma
  (larga, plana y llena, por sus ejes propios: da igual que esté inclinada; sin nombre, tan ancha como una arcada).
  Los dientes son las dos arcadas, una encima de la otra y de anchos parecidos: el filo de los incisivos de arriba,
  visto de frente, llega al de los de abajo o, con la boca abierta, queda por encima sin nada en medio (la de abajo se
  va hacia atrás con la mandíbula). Si el nombre dice cuál es la de arriba y cuál la de abajo, manda. Una malla con las
  dos arcadas vale para las dos piezas (el rig reparte sus vértices). La lengua no pasa de la mordida más que levantada
  hacia el paladar. Si falta lo que va con la mandíbula, se busca también algo apartado del eje (la mandíbula a un
  lado).
- Lo que va pegado a una pieza sale aparte, como «partes» suyas: córnea, iris o pupila (dentro del ojo y tapando su
  centro por delante), encías sueltas (encima de los dientes de arriba o debajo de los de abajo) y dientes sueltos
  (cada diente su malla, dentro de su arcada).
- Lo que va pegado a la cabeza sin ser una pieza ni una parte (pelo, cejas, pestañas, barba, un gorro, unas gafas...)
  es un «accesorio» (``accesorios``): toca la cabeza y casi entero cabe en su caja algo ampliada. El rig le pone un skin
  con los pesos de la piel más cercana a la raíz de cada trozo suyo (``pesos_accesorio``).

``reconocer`` recibe ``{nombre: (caja, vértices)}`` y, si se le dan, dos funciones que miran la malla de verdad (en
Maya, las de ``deteccion_maya``): ``rayo(nombre, origen, dirección)``, la distancia al primer choque con esa malla
(o None), y ``forma(nombre)``, sus puntos y caras en el mundo (o None). Sin ellas decide solo con las cajas.
"""

import bisect
import math
import re
import unicodedata
from collections import deque, namedtuple

from facerig.comprobaciones import MAX_PIEZA_BOCA, MAX_RADIO_OJO

PIEZAS = ("cabeza", "ojo_L", "ojo_R", "dientes_sup", "dientes_inf", "lengua")
# piezas que pueden llevar partes pegadas (que siguen a su mismo joint)
CON_PARTES = ("ojo_L", "ojo_R", "dientes_sup", "dientes_inf")

Reconocimiento = namedtuple("Reconocimiento", "piezas partes")

_NOMBRES = {
    "cabeza": ("cabeza", "cara", "rostro", "head", "face"),
    "ojo": ("ojo", "eye", "globo", "eyeball"),
    "dientes": ("diente", "dentadura", "dental", "teeth", "tooth"),
    "lengua": ("lengua", "tongue"),
}
_ENCIAS = ("encia", "gum", "gingiva")
_NO_OJO = ("ceja", "pestana", "brow", "eyebrow", "lash", "eyelash", "parpado", "lid", "eyelid")
# lo que va con la cabeza sin ser la cabeza (ni un ojo ni una pieza de la boca)
_ACCESORIOS = ("hair", "pelo", "cabello", "peinado", "beard", "barba", "bigote", "moustache", "mustache", "ceja",
               "brow", "eyebrow", "pestana", "lash", "eyelash", "body", "cuerpo", "torso", "cloth", "ropa", "camisa",
               "shirt", "hat", "gorro", "gorra", "sombrero", "casco", "helmet")
_ARRIBA = ("sup", "superior", "upper", "top", "arriba", "up")
_ABAJO = ("inf", "inferior", "lower", "bottom", "abajo", "low", "down")

# --- cabeza y ojos ---
REDONDEZ_OJO = 0.7          # lado menor / lado mayor de la caja (con nombre de ojo basta REDONDEZ_OJO_NOMBRE)
REDONDEZ_OJO_NOMBRE = 0.4
MIN_RADIO_OJO = 0.04        # radio / ancho de la cabeza (el máximo es comprobaciones.MAX_RADIO_OJO)
SIMETRIA_OJOS = 0.1         # |xL + xR| y |yL - yR| frente a la separación de los ojos
RADIOS_PAREJA = 0.6         # radio del ojo menor / radio del mayor
REDONDEZ_PAREJA = 0.15      # los dos ojos, igual de redondos: la diferencia de redondez, como mucho (en las 8 de
                            # prueba, 0,02; las pestañas de O2 junto a su ojo, 0,22)
GIRO_OJOS = 0.6             # la cabeza girada a un lado: |z| de la línea de los ojos (de largo 1), hasta unos 37°
GIRO_CAJA = 0.3             # ... y el centro de su caja, a tanto (por la separación) del plano entre los ojos (a 20°,
                            # las 8 de prueba, hasta 0,16; el medio de lo que mide la cabeza, a 0,012 como mucho)
CABECEO = 10.0              # grados: la arcada de arriba de una cabeza derecha está casi a nivel (las 8 de prueba, a 4°
                            # como mucho); más inclinada, puede que la cabeza cabecee: si a la boca le falta algo, se
                            # mide otra vez enderezada
LADO_ARCADA = 0.8           # para eso, el eje propio de una arcada que va de lado: |x| (de largo 1) como poco...
VARIANZAS_ARCADA = 0.6      # ... y de los otros dos, la varianza menor / la mayor, como mucho
# desde el centro de un ojo: los dos lados, arriba, abajo y atrás (delante suele estar el agujero del ojo)
DIRECCIONES = ((1.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, -1.0))
CHOQUES = 4                 # direcciones que tienen que chocar para envolver (en las 8 de prueba chocan las 5)
ALCANCE = 20.0              # en radios del ojo: un choque más lejos no cuenta (el suelo, una cúpula de cielo)
MAX_TROZOS_CABEZA = 2       # sin ojos aparte, la cabeza tiene uno o dos trozos (el pelo de prueba, 76)
MUCHOS_TROZOS = 10          # una malla con más trozos es pelo, pestañas o restos sueltos, no una cabeza
MITADES = ("#L", "#R")      # los dos ojos en una malla: sus mitades, con el nombre de la malla y esto detrás (ningún
                            # nodo de Maya lleva «#» en el nombre)
CAJA_PARTE_OJO = 1.3        # una parte del ojo cabe en su caja ampliada tanto...
TAPA_PARTE_OJO = 1.3        # ... y el rayo hacia delante desde su centro la toca antes de tantos radios; o es un trozo
                            # del globo (como en O2, que viene partido):
SOBRE_ESFERA = (0.9, 1.15)  # ... casi todos sus vértices (FRACCION_ESFERA) a tantos radios del centro de su esfera (los
FRACCION_ESFERA = 0.9       # de O2, de 0,97 a 1,01 en el FBX y de 1,03 a 1,12 tras mover el ojo sin ellos)...
BORDE_GLOBO = 0.15          # ... y su borde abierto, junto al del globo: a menos de tantos radios (soldado, 0; O2
                            # preparado sin ellos, hasta 0,13); o es un brillo:
BRILLO_OJO = 0.2            # ... todo a menos de tantos radios por fuera del ojo (de lo que más sale de él: en N1, la
                            # córnea sale hasta 1,05 r de su esfera y el brillo de prueba llega a 1,23 r)...
BRILLO_TAM = 0.5            # ... pequeño (lo que más mide, en radios: unas pestañas o una ceja miden más de 2)...
BRILLO_FRENTE = 35.0        # ... y delante, sobre el iris: su centro a menos de tantos grados de +Z (un lagrimal, a 65)

# --- boca (en D, la distancia vertical ojo-boca estimada, y en anchos de la cabeza) ---
ALTO_PIEZA_BOCA = 0.9       # la arcada de arriba con paladar de O2 mide 0,65 D
VENTANA_BOCA = (-0.8, 0.5)  # centro de una pieza de la boca respecto a la boca estimada
EJE_BOCA = 0.05             # |x - eje| máximo
EJE_MANDIBULA = 0.4         # con la mandíbula a un lado, lo que va con ella, hasta tanto (en D) del eje (las 8 de
                            # prueba con la de abajo 0,25 D a un lado y girada 8°: 0,34 D como mucho)
ASOMA_BOCA = 0.25           # una lengua sacada tiene el centro fuera de la boca: se mira tanto de su fondo más atrás
MIN_ANCHO_ARCADA = 0.08     # una arcada (y una lengua sin nombre) mide al menos esto del ancho de la cabeza: un diente
                            # suelto (de 0,013 a 0,043 en las 8 de prueba) no es una arcada ni una lengua
HUECO_MORDIDA = (-0.15, 0.3)  # filo de los de arriba - filo de los de abajo (negativo: se solapan por delante)
HUECO_ABIERTA = 0.9         # con la boca abierta, el hueco llega a tanto (las 8 de prueba: 0,4 D con la mandíbula a -1 y
                            # 0,55 D con la de abajo girada 25°); de más de HUECO_MORDIDA, sin nada en medio
FONDO_ABIERTA = 0.5         # ... y, vistas de lado, la de abajo (que se va hacia atrás con la mandíbula) a tanto (en D)
                            # de la de arriba, como mucho (las 8 de prueba con la de abajo girada 45°: 0,27 D)
SOLAPE_MORDIDA = 0.35       # los perfiles de delante de dos arcadas apenas se solapan (parte del menor)
ANCHOS_MORDIDA = 0.5        # ancho de la arcada menor / ancho de la mayor
MORDIDA_BOCA = 0.45         # |mordida - boca estimada| máximo
FRENTE = 0.1                # el perfil de delante mira el 10 % más adelantado del fondo de la pieza...
FRANJA = 0.15               # ... en la franja central (|x - centro| ≤ 15 % del ancho)
# una malla con las dos arcadas: cada parte es una arcada entera (no lo de delante contra lo de detrás)...
FONDO_ARCADAS = 0.5         # fondo de la parte menor / fondo de la mayor (no se mira si están en el mismo sitio visto
                            # desde arriba: la mandíbula girada lleva la de abajo hacia atrás; en las 8 de prueba, a
                            # 25°, sus fondos se solapan del 5 % al 90 % del menor, y a 30°, en tres, nada)...
FRENTE_ARCADA = 0.2         # ... con lo de delante en medio, visto desde arriba (los incisivos: unas muelas solas, no)...
HUECO_ARCADAS = 4.0         # ... y, abierta, el hueco llega a tantos altos de arcada (como HUECO_ABIERTA)
# la lengua: larga y plana, más estrecha que la arcada de abajo y sin pasar de la mordida
LENGUA_REDONDEZ = 0.45
LENGUA_ALTO = 0.6           # alto / ancho
LENGUA_FONDO = 1.1          # fondo / ancho
LENGUA_LADO = 0.7           # por sus ejes propios: lo largo no va de lado (|x| de su eje mayor; una arcada, 1)
LENGUA_ARCADA = 0.9         # ancho / ancho de la arcada de abajo
LENGUA_MORDIDA = 0.3        # su centro, como mucho tanto por encima de la mordida (levantada hacia el paladar)...
LENGUA_RAIZ = 0.1           # ... y lo más bajo de ella, tanto: la raíz se queda abajo aunque la punta suba
ENCIA_ANCHO = 0.7           # una encía cubre al menos tanto del ancho de su arcada...
ENCIA_MORDIDA = 0.05        # ... y se queda a tanto de la mordida
DIENTE_SUELTO = 0.5         # un diente suelto mide como mucho tanto del ancho de su arcada...
CAJA_SUELTOS = 0.15         # ... y cabe en la caja de su arcada ampliada tanto (en D) por cada lado (los de las 8 de
                            # prueba partidas en sus trozos: 0,093 D como mucho; la otra arcada queda a 0,099 o más)
MIN_SUELTOS = 2             # dientes sueltos son varios: un solo trozo pequeño en la boca (una bolita) no lo es


# --- nombres ---------------------------------------------------------------------------------------------

def _limpio(nombre):
    corto = nombre.split("|")[-1].split(":")[-1]
    sin_tildes = unicodedata.normalize("NFKD", corto).encode("ascii", "ignore").decode("ascii")
    return sin_tildes.lower()


def _palabras(nombre):
    return [p for p in re.split(r"[^a-z]+", re.sub(r"([a-z])([A-Z])", r"\1_\2", nombre).lower()) if p]


def _empieza(palabras, opciones):
    return any(p.startswith(o) for p in palabras for o in opciones)


def _es_palabra(palabras, opciones):
    """¿Alguna palabra es una de ``opciones`` o su plural? Más estricto que ``_empieza``: «brown» no es «brow» ni
    «lowpoly» es «low»."""
    return any(p == o or p == o + "s" or p == o + "es" for p in palabras for o in opciones)


def palabras(nombre):
    """Las palabras del nombre corto, sin tildes ni espacio de nombres: «L_ojoGeo1» → ["l", "ojo", "geo"]."""
    corto = nombre.split("|")[-1].split(":")[-1]
    return _palabras(unicodedata.normalize("NFKD", corto).encode("ascii", "ignore").decode("ascii"))


# --- cajas -----------------------------------------------------------------------------------------------

def _centro(caja):
    (x0, y0, z0), (x1, y1, z1) = caja
    return ((x0 + x1) / 2.0, (y0 + y1) / 2.0, (z0 + z1) / 2.0)


def _tam(caja):
    (x0, y0, z0), (x1, y1, z1) = caja
    return (x1 - x0, y1 - y0, z1 - z0)


def _redondez(caja):
    t = sorted(_tam(caja))
    return t[0] / t[2] if t[2] > 1e-9 else 0.0


def _dentro(caja, contenedora, holgura=0.05):
    """El centro de ``caja`` está dentro de ``contenedora`` (con una holgura del tamaño de la contenedora)."""
    (a0, b0, c0), (a1, b1, c1) = contenedora
    h = holgura * max(a1 - a0, b1 - b0, c1 - c0)
    c = _centro(caja)
    return a0 - h <= c[0] <= a1 + h and b0 - h <= c[1] <= b1 + h and c0 - h <= c[2] <= c1 + h


def _punto_dentro(p, caja):
    return all(caja[0][k] <= p[k] <= caja[1][k] for k in range(3))


def _contiene(grande, pequena):
    return all(grande[0][k] <= pequena[0][k] and pequena[1][k] <= grande[1][k] for k in range(3))


def _comun(a, b):
    """Volumen de lo que comparten dos cajas."""
    v = 1.0
    for k in range(3):
        v *= max(0.0, min(a[1][k], b[1][k]) - max(a[0][k], b[0][k]))
    return v


def _ampliada(caja, factor):
    c, t = _centro(caja), _tam(caja)
    return (tuple(c[k] - factor * t[k] / 2.0 for k in range(3)), tuple(c[k] + factor * t[k] / 2.0 for k in range(3)))


def _caja_de(puntos, indices=None):
    pts = puntos if indices is None else [puntos[i] for i in indices]
    if not pts:
        return None
    return (tuple(min(p[k] for p in pts) for k in range(3)), tuple(max(p[k] for p in pts) for k in range(3)))


def _distancia2(a, b):
    return sum((a[k] - b[k]) ** 2 for k in range(3))


# --- la malla de verdad (puntos y caras) -----------------------------------------------------------------

def trozos(caras):
    """Los trozos sueltos de una malla (vértices unidos por caras), cada uno como lista ordenada de índices y todos
    por orden de su primer vértice. Los vértices que no están en ninguna cara no cuentan."""
    padre = {}

    def raiz(a):
        while padre[a] != a:
            padre[a] = padre[padre[a]]
            a = padre[a]
        return a

    for cara in caras:
        for v in cara:
            padre.setdefault(v, v)
        if not cara:
            continue
        r0 = raiz(cara[0])
        for v in cara[1:]:
            rv = raiz(v)
            if rv != r0:
                padre[rv] = r0
    grupos = {}
    for v in padre:
        grupos.setdefault(raiz(v), []).append(v)
    return sorted((sorted(g) for g in grupos.values()), key=lambda g: g[0])


def ojos_juntos(puntos, caras):
    """Las dos mitades de una malla que puede llevar los dos ojos juntos (los dos globos, con sus córneas o iris si van
    en ella): sus trozos (``trozos``) quedan a un lado o a otro del centro de la malla en X, sin ninguno a caballo.
    ``(caras de la mitad de +x, caras de la de -x)``, con los índices de las caras en orden, o None. Si es una pareja de
    ojos o no lo dice ``deteccion`` (``_ojos_juntos``), y con estas mitades la parte ``deteccion_maya`` en dos."""
    grupos = trozos(caras)
    if len(grupos) < 2:
        return None
    usados = [v for g in grupos for v in g]
    caja = _caja_de(puntos, usados)
    medio = (caja[0][0] + caja[1][0]) / 2.0
    lado = {}
    for g in grupos:
        xs = [puntos[v][0] for v in g]
        if min(xs) > medio:
            signo = 1
        elif max(xs) < medio:
            signo = -1
        else:
            return None
        for v in g:
            lado[v] = signo
    mas = [k for k, cara in enumerate(caras) if cara and lado[cara[0]] == 1]
    menos = [k for k, cara in enumerate(caras) if cara and lado[cara[0]] == -1]
    return (mas, menos) if mas and menos else None


def con_los_dos_ojos(puntos, caras):
    """¿Lleva la malla los dos ojos juntos? Para avisar si se asigna a mano a un ojo (el rig la giraría entera con el
    joint de ese ojo): se parte en dos mitades (``ojos_juntos``) de tamaño parecido, como una pareja de ojos
    (RADIOS_PAREJA)."""
    partes = ojos_juntos(puntos, caras)
    if not partes:
        return False
    radios = [max(_tam(_caja_de(puntos, sorted({v for k in mitad for v in caras[k]})))) / 2.0 for mitad in partes]
    return min(radios) >= RADIOS_PAREJA * max(radios)


def perfil_frontal(puntos, indices=None):
    """``(y más baja, y más alta)`` de lo de delante y del centro de una pieza, visto de frente: los puntos con
    |x - centro| ≤ FRANJA del ancho y en el FRENTE más adelantado del fondo (si ahí hay muy pocos, se mira más
    fondo). En unos dientes, el filo de los incisivos. None sin puntos."""
    pts = puntos if indices is None else [puntos[i] for i in indices]
    if not pts:
        return None
    (x0, _, _), (x1, _, z1) = _caja_de(pts)
    z0 = min(p[2] for p in pts)
    xc, ancho, fondo = (x0 + x1) / 2.0, x1 - x0, z1 - z0
    centrales = [p for p in pts if abs(p[0] - xc) <= FRANJA * ancho] or pts
    banda = []
    for parte in (FRENTE, 2 * FRENTE, 0.35, 1.0):
        banda = [p for p in centrales if p[2] >= z1 - parte * fondo]
        if len(banda) >= 4:
            break
    banda = banda or centrales
    return min(p[1] for p in banda), max(p[1] for p in banda)


def _muerden(arriba, abajo, D, hueco_max=HUECO_MORDIDA[1]):
    """¿Se muerden dos arcadas, por sus perfiles de delante ``(lo, hi)``? Devuelve ``(hueco, mordida)`` o None.
    ``D`` es la medida de los márgenes (la distancia ojo-boca o, sin cara, el alto de las arcadas) y ``hueco_max``, el
    hueco que se admite entre los filos, en D (con la boca abierta, más que HUECO_MORDIDA)."""
    if not arriba or not abajo:
        return None
    lo_a, hi_a = arriba
    lo_b, hi_b = abajo
    if not (lo_a > lo_b and hi_a > hi_b):
        return None
    hueco = lo_a - hi_b
    if not HUECO_MORDIDA[0] * D <= hueco <= hueco_max * D:
        return None
    solape = max(0.0, min(hi_a, hi_b) - max(lo_a, lo_b))
    if solape > SOLAPE_MORDIDA * max(min(hi_a - lo_a, hi_b - lo_b), 1e-9):
        return None
    return hueco, (lo_a + hi_b) / 2.0


def _delante_en_medio(puntos, caras, indices):
    """¿Llega algo de la pieza (los vértices ``indices``) a lo de delante y en medio, visto desde arriba? Una cara que
    pisa la franja central (FRANJA del ancho) en el FRENTE_ARCADA más adelantado de su fondo. Una arcada entera, sí
    (los incisivos); unas muelas solas, a los lados, no."""
    dentro = set(indices)
    (x0, _, z0), (x1, _, z1) = _caja_de(puntos, indices)
    xc, w, zf = (x0 + x1) / 2.0, x1 - x0, z1 - FRENTE_ARCADA * (z1 - z0)
    for cara in caras:
        if not cara or cara[0] not in dentro:
            continue
        xs = [puntos[i][0] for i in cara]
        if max(xs) < xc - FRANJA * w or min(xs) > xc + FRANJA * w:
            continue
        if max(puntos[i][2] for i in cara) >= zf:
            return True
    return False


def _arcadas(puntos, caras):
    """Lo de ``arcadas`` con, además, el hueco entre los filos y el filo de la de arriba: ``(arriba, abajo, mordida,
    hueco, filo)``, o None."""
    ts = trozos(caras)
    if len(ts) == 2:
        cortes = [1]
    elif len(ts) >= 4:
        cortes = range(2, len(ts) - 1)
    else:
        return None
    total = float(sum(len(t) for t in ts))
    orden = sorted(((sum(puntos[i][1] for i in t) / len(t), t) for t in ts), key=lambda d: (d[0], d[1][0]))
    mejor = None
    for k in cortes:
        abajo = [i for _, t in orden[:k] for i in t]
        arriba = [i for _, t in orden[k:] for i in t]
        if min(len(abajo), len(arriba)) < 0.25 * total:
            continue
        ca, cb = _caja_de(puntos, arriba), _caja_de(puntos, abajo)
        wa, wb = ca[1][0] - ca[0][0], cb[1][0] - cb[0][0]
        if min(wa, wb) < ANCHOS_MORDIDA * max(wa, wb):
            continue
        # cada grupo, una arcada entera, una encima de la otra: de fondo parecido (la boca abierta deja los incisivos
        # de abajo más bajos que las muelas; ese corte no es entre arcadas). Visto desde arriba, no hace falta que
        # estén en el mismo sitio: con la mandíbula girada, la de abajo se va hacia atrás
        fa, fb = ca[1][2] - ca[0][2], cb[1][2] - cb[0][2]
        if min(fa, fb) < FONDO_ARCADAS * max(fa, fb):
            continue
        # sin la cara, los márgenes de la mordida van en altos de arcada
        alto = max(min(ca[1][1] - ca[0][1], cb[1][1] - cb[0][1]), 1e-9)
        perfil_a = perfil_frontal(puntos, arriba)
        muerden = _muerden(perfil_a, perfil_frontal(puntos, abajo), alto, HUECO_ARCADAS)
        if muerden is None or not (_delante_en_medio(puntos, caras, arriba) and
                                   _delante_en_medio(puntos, caras, abajo)):
            continue
        salto = orden[k][0] - orden[k - 1][0]
        if mejor is None or salto > mejor[0]:
            mejor = (salto, sorted(arriba), sorted(abajo), muerden[1], muerden[0], perfil_a[0])
    return mejor[1:] if mejor else None


def arcadas(puntos, caras):
    """Una malla con las dos arcadas (los dientes de arriba y de abajo juntos): ``(arriba, abajo, mordida)``, con
    los índices de los vértices de cada arcada y la altura de la mordida, o None si no se ven dos arcadas.

    Se ordenan los trozos (cada diente suele ser uno; la encía, otro) por la altura de su centro y se busca el corte
    que deja dos grupos que se muerden (o que, con la boca abierta, quedan uno encima del otro), con un cuarto de los
    vértices como poco, anchos y fondos parecidos y con lo de delante en medio (``_delante_en_medio``): cada uno, una
    arcada entera. Visto desde arriba, no tienen que estar en el mismo sitio: la mandíbula girada lleva la de abajo
    hacia atrás. Cada grupo tiene dos trozos o más (o los dos, uno: una malla de dos trozos, una arcada cada uno). Entre
    los cortes que valen, el del salto de altura mayor. Una arcada sola con su encía no se parte: la encía sería un
    grupo de un solo trozo; ni lo de delante de una arcada (con su encía) contra sus muelas, aunque la mandíbula girada
    deje las muelas más altas."""
    partes = _arcadas(puntos, caras)
    return partes[:3] if partes else None


def _jacobi(a):
    """Los valores y los vectores propios de una matriz simétrica 3×3 (lista de filas), por rotaciones de Jacobi:
    ``[(valor, vector)] × 3``, con los vectores de largo 1."""
    a = [list(fila) for fila in a]
    v = [[1.0 if i == j else 0.0 for j in range(3)] for i in range(3)]
    escala = abs(a[0][0]) + abs(a[1][1]) + abs(a[2][2]) + 1e-300
    for _ in range(60):
        p, q = max(((0, 1), (0, 2), (1, 2)), key=lambda pq: abs(a[pq[0]][pq[1]]))
        if abs(a[p][q]) <= 1e-14 * escala:
            break
        theta = (a[q][q] - a[p][p]) / (2.0 * a[p][q])
        t = (1.0 if theta >= 0 else -1.0) / (abs(theta) + math.sqrt(theta * theta + 1.0))
        c = 1.0 / math.sqrt(t * t + 1.0)
        s = t * c
        for k in range(3):
            akp, akq = a[k][p], a[k][q]
            a[k][p], a[k][q] = c * akp - s * akq, s * akp + c * akq
        for k in range(3):
            apk, aqk = a[p][k], a[q][k]
            a[p][k], a[q][k] = c * apk - s * aqk, s * apk + c * aqk
        for k in range(3):
            vkp, vkq = v[k][p], v[k][q]
            v[k][p], v[k][q] = c * vkp - s * vkq, s * vkp + c * vkq
    return [(a[j][j], tuple(v[k][j] for k in range(3))) for j in range(3)]


def ejes_propios(puntos):
    """Los ejes propios de unos puntos (los de su covarianza), de mayor a menor extensión: ``[(extensión, eje,
    varianza)] × 3``, con ``eje`` de largo 1, ``extensión`` lo que miden los puntos a lo largo de él y ``varianza`` lo
    que se apartan de su media a lo largo de él. No cambian con el giro de la pieza, a diferencia de su caja. None con
    menos de tres puntos."""
    n = len(puntos)
    if n < 3:
        return None
    xs, ys, zs = [p[0] for p in puntos], [p[1] for p in puntos], [p[2] for p in puntos]
    cx, cy, cz = sum(xs) / n, sum(ys) / n, sum(zs) / n
    dx, dy, dz = [x - cx for x in xs], [y - cy for y in ys], [z - cz for z in zs]
    sxy, sxz, syz = sum(a * b for a, b in zip(dx, dy)), sum(a * b for a, b in zip(dx, dz)), \
        sum(a * b for a, b in zip(dy, dz))
    cov = [[sum(a * a for a in dx), sxy, sxz], [sxy, sum(a * a for a in dy), syz], [sxz, syz, sum(a * a for a in dz)]]
    salida = []
    for valor, e in _jacobi(cov):
        proy = [x * e[0] + y * e[1] + z * e[2] for x, y, z in zip(xs, ys, zs)]
        salida.append((max(proy) - min(proy), e, max(valor, 0.0) / n))
    return sorted(salida, key=lambda d: -d[0])


def _llena(puntos, caras, a, b):
    """¿Tapa la malla, vista en el plano de los ejes ``a`` y ``b``, el centro de lo que ocupa en él? Una lengua, sí;
    una arcada, que es una U, no: ese centro cae en el hueco de dentro."""
    pa = [p[0] * a[0] + p[1] * a[1] + p[2] * a[2] for p in puntos]
    pb = [p[0] * b[0] + p[1] * b[1] + p[2] * b[2] for p in puntos]
    ca, cb = (min(pa) + max(pa)) / 2.0, (min(pb) + max(pb)) / 2.0
    tope = 1e-12 * max(max(pa) - min(pa), max(pb) - min(pb), 1e-12) ** 2
    for cara in caras:
        if len(cara) < 3:
            continue
        x0, y0 = pa[cara[0]] - ca, pb[cara[0]] - cb
        for j in range(1, len(cara) - 1):  # en abanico
            x1, y1 = pa[cara[j]] - ca, pb[cara[j]] - cb
            x2, y2 = pa[cara[j + 1]] - ca, pb[cara[j + 1]] - cb
            d1, d2, d3 = x0 * y1 - x1 * y0, x1 * y2 - x2 * y1, x2 * y0 - x0 * y2
            if abs(d1 + d2 + d3) <= tope:  # triángulo sin área
                continue
            if (d1 >= 0 and d2 >= 0 and d3 >= 0) or (d1 <= 0 and d2 <= 0 and d3 <= 0):
                return True
    return False


def _alto_de_arcada(ejes):
    """Hacia dónde va el alto de una arcada (hacia arriba, +y), por sus ejes propios: de los dos que no van de lado,
    el que va más hacia arriba. None si no se ve claro: ninguno va de lado o los otros dos se apartan casi lo mismo de
    su media (entonces no se sabe cuál es cuál)."""
    if not ejes:
        return None
    lado = max(range(3), key=lambda k: abs(ejes[k][1][0]))
    if abs(ejes[lado][1][0]) < LADO_ARCADA:
        return None
    otros = [k for k in range(3) if k != lado]
    varianzas = [ejes[k][2] for k in otros]
    if min(varianzas) > VARIANZAS_ARCADA * max(varianzas):
        return None
    alto = max((ejes[k][1] for k in otros), key=lambda e: abs(e[1]))
    return alto if alto[1] >= 0 else tuple(-v for v in alto)


def _lengua_por_ejes(forma, ejes):
    """¿Tiene forma de lengua, esté como esté inclinada? Lo de ``_forma_de_lengua``, pero con lo que mide a lo largo de
    sus ejes propios (``ejes``, los de ``ejes_propios``) en vez de su caja: plana, más larga que ancha, con lo largo
    hacia delante y no de lado (una arcada es más ancha que honda) y llena (``_llena``: una arcada es una U).
    ``forma`` es ``(puntos, caras)``."""
    (largo, a1, _), (ancho, a2, _), (alto, _, _) = ejes
    if largo <= 1e-12 or ancho <= 1e-12:
        return False
    if not (alto < LENGUA_REDONDEZ * largo and alto < LENGUA_ALTO * ancho and largo > LENGUA_FONDO * ancho):
        return False
    return abs(a1[0]) < LENGUA_LADO and _llena(forma[0], forma[1], a1, a2)


def reparto_arcadas(puntos, caras, y_corte):
    """Los vértices de la arcada de arriba de una malla con las dos (para repartirla entre la cabeza y la
    mandíbula): los de ``arcadas`` o, si no se ven dos arcadas, los trozos que quedan por encima de ``y_corte``. Un
    trozo que cruza el corte va entero al lado de su centro si es pequeño; si es grande (las dos arcadas soldadas),
    se parte vértice a vértice."""
    partes = arcadas(puntos, caras)
    if partes:
        return set(partes[0])
    if not puntos:
        return set()
    alto = max(p[1] for p in puntos) - min(p[1] for p in puntos)
    arriba = set()
    sueltos = set(range(len(puntos)))
    for t in trozos(caras):
        sueltos.difference_update(t)
        ys = [puntos[i][1] for i in t]
        if max(ys) - min(ys) < 0.5 * alto:
            if sum(ys) / len(ys) >= y_corte:
                arriba.update(t)
        else:
            arriba.update(i for i in t if puntos[i][1] >= y_corte)
    arriba.update(i for i in sueltos if puntos[i][1] >= y_corte)
    return arriba


# --- reconocer -------------------------------------------------------------------------------------------

class _Malla(object):
    """Lo que se sabe de una malla por su caja y su nombre (lo que dice el nombre se mira una vez: con mil mallas en la
    escena se pregunta muchas veces)."""

    def __init__(self, nombre, caja, vertices):
        self.nombre = nombre
        self.caja = (tuple(float(v) for v in caja[0]), tuple(float(v) for v in caja[1]))
        self.vertices = vertices if isinstance(vertices, int) else 0
        self.centro = _centro(self.caja)
        self.tam = _tam(self.caja)
        self.radio = max(self.tam) / 2.0
        self.volumen = self.tam[0] * self.tam[1] * self.tam[2]
        self.redondez = _redondez(self.caja)
        self.palabras = palabras(nombre)
        self._dice = {}

    def llamada(self, *grupos):
        """¿Alguna palabra del nombre empieza por una de las de ``grupos``? (para los nombres de las piezas)"""
        clave = ("llamada",) + grupos
        if clave not in self._dice:
            self._dice[clave] = any(_empieza(self.palabras, opciones) for opciones in grupos)
        return self._dice[clave]

    def es(self, *grupos):
        """¿Alguna palabra del nombre es una de las de ``grupos`` (o su plural)? (accesorios, párpados, arriba...)"""
        clave = ("es",) + grupos
        if clave not in self._dice:
            self._dice[clave] = any(_es_palabra(self.palabras, opciones) for opciones in grupos)
        return self._dice[clave]

    def arriba_o_abajo(self):
        """1 si el nombre dice que es de arriba, -1 si de abajo y 0 si no lo dice (o dice las dos cosas)."""
        return int(self.es(_ARRIBA)) - int(self.es(_ABAJO))


class _Escena(object):
    """Las mallas y lo que se pregunta de ellas (rayos y geometría), con lo ya preguntado guardado."""

    def __init__(self, mallas, rayo=None, forma=None):
        self.mallas = {}
        for nombre, valor in mallas.items():
            self.mallas[nombre] = _Malla(nombre, valor[0], valor[1] if len(valor) > 1 else 0)
        self.con_rayos = rayo is not None
        self._rayo, self._forma = rayo, forma
        self._mitades, self._de = {}, {}
        self._vaciar()

    def _vaciar(self):
        self._rayos, self._formas, self._trozos, self._perfiles, self._arcadas = {}, {}, {}, {}, {}
        self._ejes, self._lenguas, self._extensiones = {}, {}, {}

    def nombres(self):
        """Todas, de la caja mayor a la menor (y por nombre si empatan): siempre el mismo orden."""
        return sorted(self.mallas, key=lambda n: (-self.mallas[n].volumen, n))

    def rayo(self, nombre, origen, direccion):
        clave = (nombre, tuple(round(v, 6) for v in origen), direccion)
        if clave not in self._rayos:
            self._rayos[clave] = self._rayo(self.real(nombre), origen, direccion) if self._rayo else None
        return self._rayos[clave]

    def mitades(self, nombre):
        """Si ``nombre`` puede llevar los dos ojos juntos (``ojos_juntos``), sus dos mitades como dos mallas más de la
        escena: ``[nombre + MITADES[0] (la de +x), nombre + MITADES[1]]``; si no, []. Sus rayos van a la malla entera
        y sus formas son su parte de ella."""
        if nombre not in self._mitades:
            f = self.forma(nombre)
            partes = ojos_juntos(f[0], f[1]) if f and f[0] else None
            salida = []
            for sufijo, caras in zip(MITADES, partes or ()):
                indices = sorted({v for k in caras for v in f[1][k]})
                mitad = nombre + sufijo
                self.mallas[mitad] = _Malla(mitad, _caja_de(f[0], indices), len(indices))
                self._de[mitad] = (nombre, indices)
                salida.append(mitad)
            self._mitades[nombre] = salida
        return self._mitades[nombre]

    def real(self, nombre):
        """La malla de verdad: la de una mitad (``mitades``) o ``nombre`` mismo."""
        return self._de[nombre][0] if nombre in self._de else nombre

    def choques(self, contenedora, origen, alcance):
        """En cuántas de las cinco DIRECCIONES choca con ``contenedora`` un rayo desde ``origen`` a menos de
        ``alcance``. Sin rayos: las cinco si ``origen`` está dentro de su caja y ninguna si no."""
        if not self.con_rayos:
            return len(DIRECCIONES) if _punto_dentro(origen, self.mallas[contenedora].caja) else 0
        n = 0
        for d in DIRECCIONES:
            dist = self.rayo(contenedora, origen, d)
            if dist is not None and dist <= alcance:
                n += 1
        return n

    def forma(self, nombre):
        if nombre not in self._formas:
            if nombre in self._de:  # una mitad: sus puntos y sus caras
                malla, indices = self._de[nombre]
                puntos, caras = self.forma(malla)
                nuevo = {v: k for k, v in enumerate(indices)}
                self._formas[nombre] = ([puntos[v] for v in indices],
                                        [[nuevo[v] for v in cara] for cara in caras if cara and cara[0] in nuevo])
            else:
                self._formas[nombre] = self._forma(nombre) if self._forma else None
        return self._formas[nombre]

    def n_trozos(self, nombre):
        """Cuántos trozos sueltos tiene (None si no se puede mirar la malla)."""
        if nombre not in self._trozos:
            f = self.forma(nombre)
            self._trozos[nombre] = len(trozos(f[1])) if f else None
        return self._trozos[nombre]

    def perfil(self, nombre):
        """El perfil de delante ``(lo, hi)``; sin la malla, el de su caja."""
        if nombre not in self._perfiles:
            f = self.forma(nombre)
            p = perfil_frontal(f[0]) if f and f[0] else None
            if p is None:
                caja = self.mallas[nombre].caja
                p = (caja[0][1], caja[1][1])
            self._perfiles[nombre] = p
        return self._perfiles[nombre]

    def arcadas(self, nombre):
        """Las dos arcadas de una malla con las dos (``_arcadas``: con el hueco y el filo de arriba), o None."""
        if nombre not in self._arcadas:
            f = self.forma(nombre)
            self._arcadas[nombre] = _arcadas(f[0], f[1]) if f else None
        return self._arcadas[nombre]

    def ejes(self, nombre):
        """Sus ejes propios (``ejes_propios``), o None sin la malla."""
        if nombre not in self._ejes:
            f = self.forma(nombre)
            self._ejes[nombre] = ejes_propios(f[0]) if f and f[0] else None
        return self._ejes[nombre]

    def con_forma_de_lengua(self, nombre):
        """¿Tiene forma de lengua? Por su caja (``_forma_de_lengua``) o, mire hacia donde mire, por sus ejes propios
        (``_lengua_por_ejes``: inclinada con la boca abierta, su caja ya no es plana)."""
        if nombre not in self._lenguas:
            ejes = self.ejes(nombre)
            self._lenguas[nombre] = _forma_de_lengua(self.mallas[nombre]) or \
                bool(ejes and _lengua_por_ejes(self.forma(nombre), ejes))
        return self._lenguas[nombre]

    def extension(self, nombre, eje):
        """``(mín, máx)`` de los puntos de la malla a lo largo de ``eje`` (de largo 1), o None sin la malla."""
        clave = (nombre, tuple(round(v, 12) for v in eje))
        if clave not in self._extensiones:
            f = self.forma(nombre)
            valor = None
            if f and f[0]:
                proy = [p[0] * eje[0] + p[1] * eje[1] + p[2] * eje[2] for p in f[0]]
                valor = (min(proy), max(proy))
            self._extensiones[clave] = valor
        return self._extensiones[clave]


class _MallasEnMarco(dict):
    """``{nombre: _Malla}`` con las cajas en el marco de la cabeza, que se calculan al pedirlas."""

    def __init__(self, vista):
        dict.__init__(self)
        self.vista = vista

    def __missing__(self, nombre):
        m = _Malla(nombre, self.vista.caja(nombre), self.vista.esc.mallas[nombre].vertices)
        self[nombre] = m
        return m

    def __contains__(self, nombre):
        return nombre in self.vista.esc.mallas


class _EnMarco(_Escena):
    """La escena vista desde una cabeza girada (``marco``: un origen, el punto medio de los ojos, que se queda donde
    está, y sus ejes: x por la línea de los ojos, y hacia arriba y z hacia delante). Lo de la boca se mide aquí como si
    la cabeza estuviera derecha: las cajas, los perfiles y las formas salen de los puntos de verdad (sin ellos, de las
    esquinas de la caja). Los rayos no: siguen en el mundo, en ``esc``."""

    def __init__(self, esc, marco):
        self.esc, self.marco = esc, marco
        self.mallas = _MallasEnMarco(self)
        self.con_rayos = esc.con_rayos
        self._rayo, self._forma = None, None
        self._vaciar()

    def nombres(self):
        return self.esc.nombres()

    def rayo(self, nombre, origen, direccion):
        raise NotImplementedError("los rayos van en el mundo (_Escena)")

    def punto(self, p):
        """Un punto del mundo en el marco de la cabeza."""
        o, ejes = self.marco
        d = (p[0] - o[0], p[1] - o[1], p[2] - o[2])
        return tuple(o[k] + d[0] * e[0] + d[1] * e[1] + d[2] * e[2] for k, e in enumerate(ejes))

    def forma(self, nombre):
        if nombre not in self._formas:
            f = self.esc.forma(nombre)
            self._formas[nombre] = ([self.punto(p) for p in f[0]], f[1]) if f else None
        return self._formas[nombre]

    def caja(self, nombre):
        f = self.forma(nombre)
        if f and f[0]:
            return _caja_de(f[0])
        (x0, y0, z0), (x1, y1, z1) = self.esc.mallas[nombre].caja
        return _caja_de([self.punto((x, y, z)) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)])


def _pareja_recta(c, ml, mr):
    """¿Son ``ml`` (a la izquierda del personaje, +x) y ``mr`` los dos ojos de la cabeza ``c`` derecha? Uno a cada lado
    de su centro y simétricos respecto a él, a la misma altura."""
    eje, ancho = c.centro[0], c.tam[0]
    xl, xr = ml.centro[0], mr.centro[0]
    if xl - eje <= 0.05 * ancho or eje - xr <= 0.05 * ancho:
        return False
    sep = xl - xr
    return abs((xl - eje) + (xr - eje)) <= SIMETRIA_OJOS * sep and abs(ml.centro[1] - mr.centro[1]) <= \
        SIMETRIA_OJOS * sep


def _pareja_girada(esc, cabeza, ml, mr):
    """¿Son ``ml`` y ``mr`` los dos ojos de la cabeza girada a un lado (hasta unos 37°, GIRO_OJOS)? La línea que los une
    va de lado y casi a nivel, y el plano que los separa por la mitad parte también por la mitad lo que mide la cabeza a
    lo largo de esa línea (de una oreja a la otra): en una cabeza simétrica es su plano de simetría, esté como esté
    girada (el centro de su caja no: se va hacia un lado). Hacen falta los puntos de la cabeza."""
    c = esc.mallas[cabeza]
    d = [ml.centro[k] - mr.centro[k] for k in range(3)]
    sep = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])
    if sep <= 0.1 * c.tam[0]:
        return False
    u = [v / sep for v in d]
    if abs(u[1]) > SIMETRIA_OJOS or abs(u[2]) > GIRO_OJOS:
        return False
    medio = sum((ml.centro[k] + mr.centro[k]) / 2.0 * u[k] for k in range(3))
    if abs(sum(c.centro[k] * u[k] for k in range(3)) - medio) > GIRO_CAJA * sep:
        return False
    extension = esc.extension(cabeza, u)
    return extension is not None and abs((extension[0] + extension[1]) / 2.0 - medio) <= SIMETRIA_OJOS / 2.0 * sep


def _marco(esc, cabeza, ojos):
    """El marco de la cabeza (``_EnMarco``) si está girada, por sus ojos: ``(origen, (x, y, z))``, con x por la línea
    de los ojos (del derecho al izquierdo), y lo más cerca de arriba que se pueda y z hacia delante. None si está
    derecha (o si los ojos no son una pareja: entonces se mide como siempre)."""
    if not ojos:
        return None
    c, ml, mr = esc.mallas[cabeza], esc.mallas[ojos[0]], esc.mallas[ojos[1]]
    if _pareja_recta(c, ml, mr) or not _pareja_girada(esc, cabeza, ml, mr):
        return None
    d = [ml.centro[k] - mr.centro[k] for k in range(3)]
    largo = math.sqrt(sum(v * v for v in d))
    x = tuple(v / largo for v in d)
    y = [-x[1] * x[0], 1.0 - x[1] * x[1], -x[1] * x[2]]  # (0, 1, 0) sin lo que va por x
    largo = math.sqrt(sum(v * v for v in y))
    y = tuple(v / largo for v in y)
    z = (x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0])
    origen = tuple((ml.centro[k] + mr.centro[k]) / 2.0 for k in range(3))
    return origen, (x, y, z)


def _candidatas_ojo(esc, libres, con_nombres=True):
    """Las mallas que pueden ser un ojo por su nombre y por su forma (redondas), una vez para todas las cabezas que se
    prueban: por cada eje, ``(valores, nombres)`` ordenados por esa coordenada de su centro, para mirar en cada cabeza
    solo las que caen en su caja (con mil mallas en la escena, mirarlas todas en cada una es lento). Un nombre de
    accesorio, de pestaña o de párpado la aparta siempre; uno de otra pieza (dientes, lengua, encía), solo con
    ``con_nombres``."""
    lista = []
    for n in libres:
        m = esc.mallas[n]
        if m.es(_NO_OJO, _ACCESORIOS):
            continue
        if con_nombres and m.llamada(_NOMBRES["dientes"], _NOMBRES["lengua"], _ENCIAS):
            continue
        if m.redondez <= (REDONDEZ_OJO_NOMBRE if m.llamada(_NOMBRES["ojo"]) else REDONDEZ_OJO):
            continue
        lista.append((m.centro, n))
    ejes = []
    for k in range(3):
        orden = sorted((centro[k], n) for centro, n in lista)
        ejes.append(([v for v, _ in orden], [n for _, n in orden]))
    return ejes


def _dentro_de(candidatas, c, y_min):
    """Las candidatas (``_candidatas_ojo``) que pueden caer en la caja de ``c``, delante de su centro y por encima de
    ``y_min``: las del eje en que quedan menos."""
    caja = c.caja
    tramos = ((bisect.bisect_left(candidatas[0][0], caja[0][0]), bisect.bisect_right(candidatas[0][0], caja[1][0])),
              (bisect.bisect_right(candidatas[1][0], y_min), bisect.bisect_right(candidatas[1][0], caja[1][1])),
              (bisect.bisect_right(candidatas[2][0], c.centro[2]), bisect.bisect_right(candidatas[2][0], caja[1][2])))
    k = min(range(3), key=lambda k: tramos[k][1] - tramos[k][0])
    return sorted(candidatas[k][1][tramos[k][0]:tramos[k][1]])


def _ojos_de(esc, cabeza, minimo, candidatas):
    """La mejor pareja de ojos dentro de ``cabeza``: ``(ojo_L, ojo_R, choques)`` o None. ``candidatas`` son las de
    ``_candidatas_ojo``.

    Candidatas: redondas, de radio entre MIN_RADIO_OJO y MAX_RADIO_OJO del ancho de la cabeza, en su mitad de arriba,
    delante de su centro y envueltas por ella (``minimo`` direcciones). La pareja: una a cada lado, simétricas
    (``_pareja_recta`` o, con la cabeza girada, ``_pareja_girada``), de tamaño parecido e igual de redondas
    (REDONDEZ_PAREJA: un ojo con las pestañas del otro, no). Gana la de más volumen (y luego la que más envuelve, la que
    tiene nombre de ojo y la de más vértices). Los rayos se lanzan al final, solo para las parejas que pueden ganar."""
    c = esc.mallas[cabeza]
    y0 = c.caja[0][1]
    ancho, alto = c.tam[0], c.tam[1]
    if min(c.tam) <= 0:
        return None
    dentro = []
    for n in _dentro_de(candidatas, c, y0 + 0.45 * alto):
        m = esc.mallas[n]
        if n == cabeza or not MIN_RADIO_OJO * ancho <= m.radio <= MAX_RADIO_OJO * ancho:
            continue
        if m.centro[1] <= y0 + 0.45 * alto or m.centro[2] <= c.centro[2] or not _punto_dentro(m.centro, c.caja):
            continue
        dentro.append(n)
    parejas = []
    for l in dentro:
        ml = esc.mallas[l]
        for r in dentro:
            mr = esc.mallas[r]
            if ml.centro[0] <= mr.centro[0] or min(ml.radio, mr.radio) < RADIOS_PAREJA * max(ml.radio, mr.radio):
                continue
            if abs(ml.redondez - mr.redondez) > REDONDEZ_PAREJA:
                continue
            parejas.append((-(ml.volumen + mr.volumen), l, r))
    mejor = None
    for volumen, l, r in sorted(parejas):
        if mejor is not None and volumen > mejor[0][0]:  # menos volumen: ya no puede ganar
            break
        ml, mr = esc.mallas[l], esc.mallas[r]
        if not (_pareja_recta(c, ml, mr) or _pareja_girada(esc, cabeza, ml, mr)):
            continue
        golpes = min(esc.choques(cabeza, m.centro, ALCANCE * m.radio) for m in (ml, mr))
        if golpes < minimo:
            continue
        orden = (volumen, -golpes, -(ml.llamada(_NOMBRES["ojo"]) + mr.llamada(_NOMBRES["ojo"])),
                 -(ml.vertices + mr.vertices), l, r)
        if mejor is None or orden < mejor[0]:
            mejor = (orden, (l, r, golpes))
    return mejor[1] if mejor else None


def _cabeza_y_ojos(esc, libres):
    """``(cabeza, (ojo_L, ojo_R) o None)``. Primero, las mallas que envuelven a una pareja de ojos (``_con_ojos``); si
    no hay ninguna, otra vez sin apartar a las que se llaman como otra pieza (la forma manda: unos ojos que se llaman
    «Teeth_R» siguen siendo ojos), y si tampoco, la cabeza sin ojos (``_cabeza_sin_ojos``), con los dos ojos en una
    sola malla si los lleva así (``_ojos_juntos``)."""
    nombres = [n for n in esc.nombres() if n in libres and esc.mallas[n].volumen > 0]
    for con_nombres in (True, False):
        hallada = _con_ojos(esc, nombres, _candidatas_ojo(esc, libres, con_nombres))
        if hallada:
            return hallada
    cabeza = _cabeza_sin_ojos(esc, nombres)
    return cabeza, (_ojos_juntos(esc, cabeza, libres) if cabeza is not None else None)


def _con_ojos(esc, nombres, candidatas):
    """``(cabeza, (ojo_L, ojo_R))`` con la mejor de las mallas de ``nombres`` que envuelven a una pareja de ojos de
    ``candidatas`` (``_candidatas_ojo``): con CHOQUES direcciones o, si no hay ninguna, con una menos, pero entonces
    solo mallas de pocos trozos. None si no hay ninguna."""
    for minimo in (CHOQUES, CHOQUES - 1):
        opciones = []
        for n in nombres:
            pareja = _ojos_de(esc, n, minimo, candidatas)
            if pareja:
                opciones.append((n, pareja))
        if minimo < CHOQUES:
            opciones = [op for op in opciones if (esc.n_trozos(op[0]) or 0) <= MUCHOS_TROZOS]
        if not opciones:
            continue
        varias = len(opciones) > 1

        def orden(op):
            n, pareja = op
            m = esc.mallas[n]
            muchos = varias and (esc.n_trozos(n) or 0) > MUCHOS_TROZOS
            return (m.es(_ACCESORIOS), muchos, -pareja[2], -m.volumen, not m.llamada(_NOMBRES["cabeza"]), n)

        n, pareja = min(opciones, key=orden)
        return n, pareja[:2]
    return None


def _ojos_juntos(esc, cabeza, libres):
    """Los dos ojos en una sola malla, dentro de ``cabeza``: de las mallas sin nombre de otra cosa, más anchas que
    altas y con el centro donde van los ojos (dentro de su caja, en su mitad de arriba y delante de su centro), la que
    se parte en dos mitades (``_Escena.mitades``) que son una pareja de ojos de la cabeza (``_ojos_de``, con las mismas
    reglas que dos ojos sueltos); si hay varias, la de más volumen. ``(ojo_L, ojo_R)`` con los nombres de sus mitades
    (``_Escena.real`` da el de la malla), o None."""
    c = esc.mallas[cabeza]
    y_min = c.caja[0][1] + 0.45 * c.tam[1]
    mejor = None
    for n in sorted(libres):
        m = esc.mallas[n]
        if n == cabeza or m.es(_NO_OJO, _ACCESORIOS) or m.llamada(_NOMBRES["dientes"], _NOMBRES["lengua"], _ENCIAS):
            continue
        if m.tam[0] <= m.tam[1] or m.centro[1] <= y_min or m.centro[2] <= c.centro[2] or \
                not _punto_dentro(m.centro, c.caja):
            continue
        mitades = esc.mitades(n)
        if not mitades:
            continue
        candidatas = _candidatas_ojo(esc, mitades)
        for minimo in (CHOQUES, CHOQUES - 1):
            pareja = _ojos_de(esc, cabeza, minimo, candidatas)
            if pareja:
                orden = (-m.volumen, n)
                if mejor is None or orden < mejor[0]:
                    mejor = (orden, pareja[:2])
                break
    return mejor[1] if mejor else None


def _cabeza_sin_ojos(esc, nombres):
    """Sin ojos aparte: de las cinco mallas mayores que no caben en otra, la de uno o dos trozos (el pelo tiene
    decenas), sin nombre de accesorio ni de otra pieza, con nombre de cabeza si lo hay y, si no, la mayor."""
    grandes = []
    for n in nombres:
        if not any(_contiene(esc.mallas[g].caja, esc.mallas[n].caja) for g in grandes):
            grandes.append(n)
            if len(grandes) >= 5:
                break
    if not grandes:
        return None

    def orden(n):
        m = esc.mallas[n]
        t = esc.n_trozos(n)
        trozos_ = 0 if t is None or t <= MAX_TROZOS_CABEZA else (1 if t <= MUCHOS_TROZOS else 2)
        otra = m.llamada(_NOMBRES["ojo"], _NOMBRES["dientes"], _NOMBRES["lengua"], _ENCIAS)
        return (m.es(_ACCESORIOS), trozos_, otra, not m.llamada(_NOMBRES["cabeza"]), -m.volumen, n)

    return min(grandes, key=orden)


def _resolver(a, b):
    """La solución de ``a·x = b`` (``a`` cuadrada, por filas) por Gauss con pivote, o None si es singular."""
    n = len(b)
    m = [[float(v) for v in a[i]] + [float(b[i])] for i in range(n)]
    escala = max(abs(v) for fila in m for v in fila[:n]) or 1.0
    for c in range(n):
        p = max(range(c, n), key=lambda i: abs(m[i][c]))
        if abs(m[p][c]) <= 1e-12 * escala:
            return None
        m[c], m[p] = m[p], m[c]
        for i in range(c + 1, n):
            f = m[i][c] / m[c][c]
            for j in range(c, n + 1):
                m[i][j] -= f * m[c][j]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (m[i][n] - sum(m[i][j] * x[j] for j in range(i + 1, n))) / m[i][i]
    return x


def esfera(puntos):
    """``(centro, radio)`` de la esfera que mejor pasa por ``puntos`` (mínimos cuadrados), o None si no la hay (menos
    de cuatro puntos, o todos en un plano). Un globo partido o con agujero da la esfera entera; su caja, no."""
    n = len(puntos)
    if n < 4:
        return None
    m = [sum(p[k] for p in puntos) / n for k in range(3)]
    ata = [[0.0] * 4 for _ in range(4)]
    atb = [0.0] * 4
    for p in puntos:  # |q|² = 2·c·q + (r² - |c|²), con q = p - m y c el centro respecto a m
        fila = (2.0 * (p[0] - m[0]), 2.0 * (p[1] - m[1]), 2.0 * (p[2] - m[2]), 1.0)
        b = (fila[0] * fila[0] + fila[1] * fila[1] + fila[2] * fila[2]) / 4.0
        for i in range(4):
            atb[i] += fila[i] * b
            for j in range(4):
                ata[i][j] += fila[i] * fila[j]
    x = _resolver(ata, atb)
    if x is None:
        return None
    r2 = x[3] + x[0] * x[0] + x[1] * x[1] + x[2] * x[2]
    if r2 <= 0.0:
        return None
    return (x[0] + m[0], x[1] + m[1], x[2] + m[2]), math.sqrt(r2)


def borde_abierto(caras):
    """Los vértices del borde abierto de una malla (los de las aristas de una sola cara), por orden."""
    cuenta = {}
    for cara in caras:
        for k, a in enumerate(cara):
            b = cara[(k + 1) % len(cara)]
            if a != b:
                clave = (a, b) if a < b else (b, a)
                cuenta[clave] = cuenta.get(clave, 0) + 1
    return sorted({v for arista, n in cuenta.items() if n == 1 for v in arista})


def _globo(esc, ojo):
    """El globo del ojo, para buscar sus trozos y sus brillos: ``(centro, radio, puntos de su borde abierto, fuera)``,
    con la esfera que mejor pasa por sus puntos (``esfera``; sin ella, la de su caja) y lo que más se aleja de su centro
    (``fuera``: una córnea que sale del globo), o None sin la malla."""
    f = esc.forma(ojo)
    if not f or not f[0]:
        return None
    centro_radio = esfera(f[0])
    if centro_radio is None:
        m = esc.mallas[ojo]
        centro_radio = (m.centro, m.radio)
    c, r = centro_radio
    fuera = math.sqrt(max(_distancia2(p, c) for p in f[0]))
    return c, r, [f[0][v] for v in borde_abierto(f[1])], max(fuera, r)


def _trozo_del_globo(esc, n, globo):
    """¿Es ``n`` un trozo del globo del ojo (``_globo``) partido en varias mallas? Casi entero sobre su esfera
    (FRACCION_ESFERA de sus vértices entre SOBRE_ESFERA radios del centro) y con al menos la mitad de su borde abierto
    junto al del globo (a menos de BORDE_GLOBO radios: tapa un agujero suyo). Un globo cerrado no tiene trozos: lo que
    va pegado a él sin tapar su centro (una capa de sombra, la lágrima) no gira con el ojo."""
    c, r, borde, _ = globo
    f = esc.forma(n)
    if not borde or not f or not f[0]:
        return False
    puntos, caras = f
    lo, hi = (SOBRE_ESFERA[0] * r) ** 2, (SOBRE_ESFERA[1] * r) ** 2
    if sum(1 for p in puntos if lo <= _distancia2(p, c) <= hi) < FRACCION_ESFERA * len(puntos):
        return False
    suyo = [puntos[v] for v in borde_abierto(caras)]
    tope = (BORDE_GLOBO * r) ** 2
    junto = sum(1 for p in suyo if any(_distancia2(p, q) <= tope for q in borde))
    return bool(suyo) and junto >= 0.5 * len(suyo)


def _brillo(esc, n, globo):
    """¿Es ``n`` un brillo del ojo (``_globo``)? Pequeño (BRILLO_TAM radios), entero a menos de BRILLO_OJO radios por
    fuera del ojo (de lo que más sale de él) y delante, sobre el iris (su centro, a menos de BRILLO_FRENTE grados de
    +Z). Aunque no tape el centro, gira con el ojo: con la piel, bajaría con el párpado y quedaría flotando sobre el ojo
    cerrado."""
    c, r, _, fuera = globo
    m = esc.mallas[n]
    if max(m.tam) > BRILLO_TAM * r:
        return False
    f = esc.forma(n)
    if f and f[0]:
        puntos = f[0]
    else:
        (x0, y0, z0), (x1, y1, z1) = m.caja
        puntos = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    if any(_distancia2(p, c) > (fuera + BRILLO_OJO * r) ** 2 for p in puntos):
        return False
    d = [m.centro[k] - c[k] for k in range(3)]
    largo = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])
    return largo <= 1e-9 * r or d[2] >= math.cos(math.radians(BRILLO_FRENTE)) * largo


def _tapa_el_centro(esc, o, n, m):
    """¿Tapa ``n`` (``m``, su ``_Malla``) el centro del ojo ``o`` por delante? Su centro está a menos de un radio del
    centro del ojo y el rayo hacia delante desde él la toca enseguida (TAPA_PARTE_OJO radios); sin rayos, su caja tapa
    el centro del ojo visto de frente."""
    if _distancia2(m.centro, o.centro) > o.radio ** 2:
        return False
    if esc.con_rayos:
        d = esc.rayo(n, o.centro, (0.0, 0.0, 1.0))
        return d is not None and d <= TAPA_PARTE_OJO * o.radio
    return m.caja[0][0] <= o.centro[0] <= m.caja[1][0] and m.caja[0][1] <= o.centro[1] <= m.caja[1][1] and \
        m.caja[1][2] >= o.centro[2]


def _partes_ojo(esc, ojo, libres):
    """Lo que gira con el ojo, que cabe en su caja ampliada CAJA_PARTE_OJO: lo de dentro (córnea, iris, pupila; la
    esclerótica, si el ojo elegido es la córnea), que tapa su centro por delante (``_tapa_el_centro``), los trozos del
    globo partido en varias mallas (``_trozo_del_globo``) y los brillos de delante del iris (``_brillo``). Las pestañas
    en anillo dejan el centro al aire y no están sobre la esfera; los lagrimales, tampoco, y quedan a un lado."""
    o = esc.mallas[ojo]
    ampliada = _ampliada(o.caja, CAJA_PARTE_OJO)
    salida = []
    globo = None  # se mira solo si hace falta
    for n in sorted(libres):
        m = esc.mallas[n]
        if n == ojo or m.es(_NO_OJO, _ACCESORIOS) or not _contiene(ampliada, m.caja):
            continue
        if not _tapa_el_centro(esc, o, n, m):
            if globo is None:
                globo = _globo(esc, ojo) or False
            if not globo or not (_trozo_del_globo(esc, n, globo) or _brillo(esc, n, globo)):
                continue
        salida.append(n)
    return salida


class _Boca(object):
    """La boca estimada: dónde buscar las piezas de dentro y con qué medida (D). Con la cabeza girada a un lado
    (``_marco``) o enderezada porque cabecea (``enderezada``), lo de la boca se mide en su marco (``vista``, un
    ``_EnMarco``); derecha, ``vista`` es la escena misma."""

    def __init__(self, esc, cabeza, ojos, marco=None):
        self.cabeza, self.ojos = esc.mallas[cabeza], ojos
        self.marco = marco if marco is not None else _marco(esc, cabeza, ojos)
        self.vista = esc if self.marco is None else _EnMarco(esc, self.marco)
        c = self.cabeza
        self.eje, self.ancho = c.centro[0], max(c.tam[0], 1e-9)
        y0 = c.caja[0][1]
        if ojos:
            l, r = esc.mallas[ojos[0]], esc.mallas[ojos[1]]
            y_ojo = (l.centro[1] + r.centro[1]) / 2.0
            sep = abs(l.centro[0] - r.centro[0])
            if self.marco is not None:  # el plano entre los ojos; la cabeza, en su marco (los ojos, en su origen)
                en_marco = self.vista.mallas[c.nombre]
                self.eje, self.ancho = self.marco[0][0], max(en_marco.tam[0], 1e-9)
                y0 = en_marco.caja[0][1]
                sep = math.sqrt(_distancia2(l.centro, r.centro))
            # en las 8 cabezas de prueba, a menos de un 11 % de la D de verdad
            D = min(0.4 * (y_ojo - y0), 1.25 * sep)
        else:
            y_ojo = y0 + 0.62 * c.tam[1]
            D = 0.25 * c.tam[1]
        self.D = max(D, 1e-6)
        self.y = y_ojo - self.D

    def candidatas(self, esc, libres, lado=False):
        """Las que pueden ser piezas de la boca (``admite``), por nombre."""
        return [n for n in sorted(libres) if self.admite(esc, n, lado)]

    def enderezada(self, esc, nombres):
        """La boca de la cabeza enderezada si cabecea: el marco de ahora, girado alrededor de su x hasta dejar a nivel
        la arcada que llega más arriba de ``nombres`` (la de arriba no se mueve con la mandíbula): la pieza ancha que
        no es la lengua y de la que se ve hacia dónde va su alto (``_alto_de_arcada``). None si no hay ojos ni arcada
        o si está casi a nivel (CABECEO)."""
        if not self.ojos:
            return None
        vista, arcadas = self.vista, []
        for n in nombres:
            m = vista.mallas[n]
            if m.tam[0] < MIN_ANCHO_ARCADA * self.ancho or _es_lengua(vista, n):
                continue
            alto = _alto_de_arcada(vista.ejes(n))
            if alto is not None:
                arcadas.append((-m.caja[1][1], n, alto))
        if not arcadas:
            return None
        alto = min(arcadas)[2]
        angulo = math.atan2(alto[2], alto[1])
        if abs(math.degrees(angulo)) <= CABECEO:
            return None
        if self.marco is None:
            l, r = vista.mallas[self.ojos[0]], vista.mallas[self.ojos[1]]
            origen = tuple((l.centro[k] + r.centro[k]) / 2.0 for k in range(3))
            x, y, z = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
        else:
            origen, (x, y, z) = self.marco
        co, se = math.cos(angulo), math.sin(angulo)
        y = tuple(co * y[k] + se * z[k] for k in range(3))
        z = (x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0])
        return _Boca(esc, self.cabeza.nombre, self.ojos, (origen, (x, y, z)))

    def admite(self, esc, n, lado=False):
        """¿Puede ser una pieza de la boca? Dentro de la cabeza (envuelta por ella y sin ser una copia suya) y, en su
        marco, estrecha, no muy alta, centrada y a la altura de la boca. Con ``lado`` (la mandíbula a un lado), centrada
        a EJE_MANDIBULA. Una lengua sacada asoma con el centro fuera de la boca: si desde él no está envuelta, se mira
        un poco más atrás (ASOMA_BOCA de su fondo). Un nombre de ojo no la aparta (lo de la boca no está donde los
        ojos). Lo que cuesta (los puntos con la cabeza girada, los rayos), al final."""
        m, c = esc.mallas[n], self.cabeza
        if n == c.nombre or m.es(_ACCESORIOS, _NO_OJO):
            return False
        if not _punto_dentro(m.centro, c.caja) or _comun(m.caja, c.caja) > 0.5 * max(c.volumen, 1e-12):
            return False
        if self.marco is not None:
            if max(m.tam) > 2.0 * MAX_PIEZA_BOCA * self.ancho:  # girada, su caja crece menos que esto
                return False
            m = self.vista.mallas[n]
        if max(m.tam) > MAX_PIEZA_BOCA * self.ancho or m.tam[1] > ALTO_PIEZA_BOCA * self.D:
            return False
        tope = max(EJE_BOCA * self.ancho, EJE_MANDIBULA * self.D) if lado else EJE_BOCA * self.ancho
        if abs(m.centro[0] - self.eje) > tope:
            return False
        if not self.y + VENTANA_BOCA[0] * self.D <= m.centro[1] <= self.y + VENTANA_BOCA[1] * self.D:
            return False
        alcance = 2.0 * max(c.tam)
        centro = esc.mallas[n].centro
        if esc.choques(c.nombre, centro, alcance) >= CHOQUES:
            return True
        z = self.marco[1][2] if self.marco is not None else (0.0, 0.0, 1.0)
        atras = tuple(centro[k] - ASOMA_BOCA * m.tam[2] * z[k] for k in range(3))
        return esc.choques(c.nombre, atras, alcance) >= CHOQUES


def _forma_de_lengua(m):
    ancho = max(m.tam[0], 1e-9)
    return m.redondez < LENGUA_REDONDEZ and m.tam[1] / ancho < LENGUA_ALTO and m.tam[2] > LENGUA_FONDO * ancho


def _encia_arriba(esc, n):
    """Una arcada con la encía en un trozo aparte: True si ese trozo (el mayor, con diferencia) es el de más arriba,
    False si es el de más abajo y None si no se sabe."""
    f = esc.forma(n)
    if not f:
        return None
    ts = trozos(f[1])
    if len(ts) < 3:
        return None
    alturas = sorted((len(t), sum(f[0][i][1] for i in t) / len(t)) for t in ts)
    n_mayor, y_mayor = alturas[-1]
    if n_mayor < 2 * alturas[-2][0]:
        return None
    ys = [a[1] for a in alturas]
    if y_mayor >= max(ys):
        return True
    if y_mayor <= min(ys):
        return False
    return None


def _es_lengua(esc, n):
    """¿Puede ser la lengua? Por su nombre o por su forma: la de su caja (``_forma_de_lengua``, como siempre) o, si no
    se llama como unos dientes o una encía, la de sus ejes propios (``_Escena.con_forma_de_lengua``)."""
    m = esc.mallas[n]
    if m.llamada(_NOMBRES["lengua"]) or _forma_de_lengua(m):
        return True
    return not m.llamada(_NOMBRES["dientes"], _ENCIAS) and esc.con_forma_de_lengua(n)


def _referencia(mordida, hueco, filo, D):
    """La altura de la mordida con la que se mira la boca estimada y la lengua: entre los filos de los incisivos; con
    la boca abierta (más hueco que HUECO_MORDIDA), un poco por debajo del filo de los de arriba, que no se mueven con la
    mandíbula."""
    return mordida if hueco <= HUECO_MORDIDA[1] * D else filo - HUECO_MORDIDA[1] * D / 2.0


def _sin_nada_en_medio(esc, a, b, posibles, D):
    """Con la boca abierta, ¿quedan ``a`` (arriba) y ``b`` (abajo) una encima de la otra y sin otra arcada en medio?
    Vistas de frente se solapan de lado a lado; vistas de lado, la de abajo puede haberse ido hacia atrás con la
    mandíbula, pero no más de FONDO_ABIERTA (en D, ``D``); y ninguna otra pieza ancha tiene su perfil de delante entre
    los dos filos (con la boca cerrada, la encía de arriba y la de abajo también quedan así, pero con los dientes en
    medio)."""
    ma, mb = esc.mallas[a], esc.mallas[b]
    if min(ma.caja[1][0], mb.caja[1][0]) <= max(ma.caja[0][0], mb.caja[0][0]):
        return False
    if max(ma.caja[0][2], mb.caja[0][2]) - min(ma.caja[1][2], mb.caja[1][2]) > FONDO_ABIERTA * D:
        return False
    filo_a, filo_b = esc.perfil(a)[0], esc.perfil(b)[1]
    ancho = ANCHOS_MORDIDA * max(ma.tam[0], mb.tam[0])
    for n in posibles:
        if n in (a, b) or esc.mallas[n].tam[0] < ancho:
            continue
        lo, hi = esc.perfil(n)
        if filo_b < (lo + hi) / 2.0 < filo_a:
            return False
    return True


def _parejas(esc, boca, posibles):
    """Las parejas ``(arriba, abajo)`` que pueden ser los dientes: de anchos parecidos (y anchas como una arcada:
    MIN_ANCHO_ARCADA; dos dientes sueltos no son una pareja de arcadas), una encima de la otra y que se muerden
    (``_muerden``) o, con la boca abierta, sin nada en medio (o con nombres que dicen cuál es la de arriba y cuál la de
    abajo); con la mordida (``_referencia``) a la altura de la boca estimada. Cada una con su orden: ``(nombre, abierta,
    puntos, -volumen, arriba, abajo, mordida)``.

    - ``nombre``: si el nombre dice cuál es la de arriba y cuál la de abajo, manda (-2: lo dicen bien).
    - ``abierta``: las que se muerden van antes, como siempre (con la boca cerrada no cambia nada).
    - ``puntos``: cerradas, lo lejos que queda la mordida de la boca estimada más el hueco entre las dos (un solape
      cuenta doble: una encía se monta sobre sus dientes); abiertas, lo lejos que queda el filo de los de arriba (que no
      se mueve con la mandíbula).
    - Si empatan, la mayor."""
    D = boca.D
    pares = []
    for a in posibles:
        ma = esc.mallas[a]
        for b in posibles:
            mb = esc.mallas[b]
            if a == b or min(ma.tam[0], mb.tam[0]) < ANCHOS_MORDIDA * max(ma.tam[0], mb.tam[0]):
                continue
            if min(ma.tam[0], mb.tam[0]) < MIN_ANCHO_ARCADA * boca.ancho:
                continue
            muerden = _muerden(esc.perfil(a), esc.perfil(b), D, HUECO_ABIERTA)
            if muerden is None:
                continue
            hueco, mordida = muerden
            filo = esc.perfil(a)[0]
            mordida = _referencia(mordida, hueco, filo, D)
            if abs(mordida - boca.y) > MORDIDA_BOCA * D:
                continue
            nombre = mb.arriba_o_abajo() - ma.arriba_o_abajo()
            if hueco <= HUECO_MORDIDA[1] * D:
                puntos = (abs(mordida - boca.y) + abs(hueco) + max(0.0, -hueco)) / D
            elif nombre == -2 or _sin_nada_en_medio(esc, a, b, posibles, D):
                puntos = abs(filo - boca.y) / D
            else:
                continue
            abierta = hueco > HUECO_MORDIDA[1] * D
            pares.append((nombre, abierta, puntos, -(ma.volumen + mb.volumen), a, b, mordida))
    return pares


def _dientes(esc, boca, candidatas):
    """``(dientes_sup, dientes_inf, mordida, ancho de la arcada de abajo)``; lo que falte, None. ``esc`` es lo que se
    mira de la boca (``_Boca.vista``) y ``candidatas``, las piezas de la boca que no son la lengua.

    1. Dos arcadas una encima de la otra (``_parejas``): si hay varias (una encía suelta que muerde a su arcada, las
       dos encías), la que tiene el nombre que lo dice y si no, la de la mordida más cerca de la boca estimada.
    2. Si no, una malla con las dos arcadas (si su nombre no dice que es una sola): las dos piezas son ella.
    3. Si no, las dos que el nombre dice que son la de arriba y la de abajo (``_por_nombre``), aunque con la boca muy
       abierta ya no se vean una encima de la otra.
    4. Si no, una arcada sola: arriba o abajo por el nombre, por dónde tiene la encía o por si queda encima o debajo
       de la boca estimada; la mayor de las que quedan a la altura de la boca."""
    D = boca.D
    posibles = [n for n in candidatas
                if not (esc.mallas[n].llamada(_ENCIAS) and not esc.mallas[n].llamada(_NOMBRES["dientes"]))]
    pares = _parejas(esc, boca, posibles)
    if pares:
        sup, inf, mordida = min(pares)[-3:]
        return sup, inf, mordida, esc.mallas[inf].tam[0]
    for n in sorted(posibles, key=lambda n: (-esc.mallas[n].volumen, n)):
        if esc.mallas[n].arriba_o_abajo():  # su nombre dice que es una arcada sola: no se parte
            continue
        partes = esc.arcadas(n)
        if not partes:
            continue
        mordida = _referencia(partes[2], partes[3], partes[4], D)
        if abs(mordida - boca.y) <= MORDIDA_BOCA * D:
            abajo = _caja_de(esc.forma(n)[0], partes[1])
            return n, n, mordida, abajo[1][0] - abajo[0][0]
    sueltas = [n for n in posibles if esc.mallas[n].tam[0] >= MIN_ANCHO_ARCADA * boca.ancho]
    nombradas = _por_nombre(esc, boca, sueltas)
    if nombradas:
        return nombradas
    for n in sorted(sueltas, key=lambda n: (not esc.mallas[n].llamada(_NOMBRES["dientes"]), -esc.mallas[n].volumen,
                                            n)):
        m = esc.mallas[n]
        lo, hi = esc.perfil(n)
        if m.es(_ABAJO) != m.es(_ARRIBA):
            arriba = m.es(_ARRIBA)
        else:
            arriba = _encia_arriba(esc, n)
            if arriba is None:
                arriba = m.centro[1] >= boca.y
        filo = lo if arriba else hi
        if abs(filo - boca.y) <= MORDIDA_BOCA * D:
            return (n, None, lo, None) if arriba else (None, n, hi, m.tam[0])
    return None, None, None, None


def _por_nombre(esc, boca, sueltas):
    """Las dos arcadas por su nombre, si de ``sueltas`` (las piezas anchas como una arcada) una sola dice que es la de
    arriba y una sola que es la de abajo, de anchos parecidos, la de arriba encima y con su filo a la altura de la boca:
    ``(dientes_sup, dientes_inf, mordida, ancho de la de abajo)`` (la mordida, un poco por debajo del filo de la de
    arriba, como con la boca abierta: ``_referencia``), o None."""
    arriba = [n for n in sueltas if esc.mallas[n].arriba_o_abajo() == 1]
    abajo = [n for n in sueltas if esc.mallas[n].arriba_o_abajo() == -1]
    if len(arriba) != 1 or len(abajo) != 1:
        return None
    ma, mb = esc.mallas[arriba[0]], esc.mallas[abajo[0]]
    if min(ma.tam[0], mb.tam[0]) < ANCHOS_MORDIDA * max(ma.tam[0], mb.tam[0]) or ma.centro[1] <= mb.centro[1]:
        return None
    filo = esc.perfil(arriba[0])[0]
    if abs(filo - boca.y) > MORDIDA_BOCA * boca.D:
        return None
    return arriba[0], abajo[0], filo - HUECO_MORDIDA[1] * boca.D / 2.0, mb.tam[0]


def _eje_de_lado(esc, n):
    """El eje propio de ``n`` (``ejes_propios``) más de lado a lado, o None sin la malla. El de la arcada de abajo gira
    con la mandíbula."""
    ejes = esc.ejes(n)
    return max(ejes, key=lambda e: abs(e[1][0]))[1] if ejes else None


def _de_lado(esc, n, eje):
    """Lo que mide ``n`` de lado a lado: a lo largo de ``eje`` si es menos que su caja (sin eje o sin la malla, su
    caja)."""
    m = esc.mallas[n]
    ext = esc.extension(n, eje) if eje else None
    return min(m.tam[0], ext[1] - ext[0]) if ext else m.tam[0]


def _lengua(esc, boca, lenguas, mordida, ancho_abajo, eje=None):
    """La lengua, de las que pueden serlo (``_es_lengua``): más estrecha que la arcada de abajo (``ancho_abajo``; con
    ``eje``, el de lado a lado de la arcada de abajo, las dos medidas a lo largo de él: ``_de_lado``) y sin pasar de la
    mordida (levantada hacia el paladar, su centro pasa un poco, LENGUA_MORDIDA, pero lo más bajo de ella no: la raíz se
    queda abajo), salvo la que se llama lengua (con la boca abierta, levantada hacia el paladar, pasa de la mordida). Si
    hay varias, la que se llama lengua y luego la mayor."""
    salida = []
    for n in lenguas:
        m = esc.mallas[n]
        con_nombre = m.llamada(_NOMBRES["lengua"])
        ancho = _de_lado(esc, n, eje) if eje else m.tam[0]
        if ancho_abajo and not con_nombre and ancho >= LENGUA_ARCADA * ancho_abajo:
            continue
        if mordida is not None and not con_nombre and (m.centro[1] > mordida + LENGUA_MORDIDA * boca.D or
                                                       m.caja[0][1] >= mordida + LENGUA_RAIZ * boca.D):
            continue
        salida.append((not con_nombre, -m.volumen, n))
    return min(salida)[2] if salida else None


def _encias(esc, boca, candidatas, sup, inf, mordida):
    """Encías sueltas: piezas de la boca casi tan anchas como su arcada, que la tocan y quedan por encima (las de
    arriba) o por debajo (las de abajo) de la mordida, sin llegar a ella. Van con sus dientes."""
    salida = {"dientes_sup": [], "dientes_inf": []}
    if mordida is None:
        return salida
    for n in candidatas:
        m = esc.mallas[n]
        lo, hi = esc.perfil(n)
        for clave, arcada, sitio in (("dientes_sup", sup, lo > mordida + ENCIA_MORDIDA * boca.D),
                                     ("dientes_inf", inf, hi < mordida - ENCIA_MORDIDA * boca.D)):
            if not arcada or not sitio:
                continue
            a = esc.mallas[arcada]
            if m.tam[0] < ENCIA_ANCHO * a.tam[0] or _comun(m.caja, a.caja) <= 0.0:
                continue
            salida[clave].append(n)
            break
    return salida


def _dientes_sueltos(esc, boca, libres, sup, inf, mordida):
    """Dientes sueltos (cada diente en su malla, como los deja «Separar» una arcada): lo pequeño (como mucho
    DIENTE_SUELTO del ancho de su arcada) que cabe en la caja de una arcada ampliada CAJA_SUELTOS (en D) por cada lado y
    que la cabeza envuelve, si son al menos MIN_SUELTOS. Cada uno va con la arcada que menos hay que ampliar para que
    quepa (si da igual, por si queda encima o debajo de la mordida): los de arriba, con la cabeza, y los de abajo, con
    la mandíbula. Lo que se llama como un accesorio o como la lengua, no."""
    salida = {"dientes_sup": [], "dientes_inf": []}
    arcadas = [(k, n) for k, n in (("dientes_sup", sup), ("dientes_inf", inf)) if n]
    if not arcadas:
        return salida
    vista, c = boca.vista, boca.cabeza
    for n in libres:
        m = vista.mallas[n]
        if m.es(_ACCESORIOS, _NO_OJO) or m.llamada(_NOMBRES["lengua"]):
            continue
        opciones = []
        for clave, arcada in arcadas:
            a = vista.mallas[arcada]
            if m.tam[0] > DIENTE_SUELTO * a.tam[0]:
                continue
            falta = max(0.0, max(max(a.caja[0][k] - m.caja[0][k], m.caja[1][k] - a.caja[1][k]) for k in range(3)))
            if falta <= CAJA_SUELTOS * boca.D:
                arriba = mordida is not None and m.centro[1] >= mordida
                opciones.append((falta, (clave == "dientes_sup") != arriba, clave))
        if opciones and esc.choques(c.nombre, esc.mallas[n].centro, 2.0 * max(c.tam)) >= CHOQUES:
            salida[min(opciones)[2]].append(n)
    if len(salida["dientes_sup"]) + len(salida["dientes_inf"]) < MIN_SUELTOS:
        return {"dientes_sup": [], "dientes_inf": []}
    return salida


def _piezas_boca(esc, boca, libres, lado=False):
    """Dientes y lengua medidos con ``boca``: ``({pieza: nombre}, candidatas, lenguas)``. Primero se apartan las que
    pueden ser la lengua (por su nombre o por su forma, esté como esté inclinada; sin nombre, anchas como una arcada: un
    diente suelto, largo y plano, no es una lengua): con la boca abierta, la lengua se tomaba por los dientes de abajo.
    Con ``lado``, las candidatas pueden estar más lejos del eje (``_Boca.admite``) y lo ancho de la lengua y de la
    arcada de abajo se mide a lo largo del eje de lado a lado de la arcada (``_eje_de_lado``): con la mandíbula girada a
    un lado, la caja de una lengua, que es larga, se ensancha más que la de la arcada; lo que la cruza de lado (un
    cigarro) mide a lo largo de él lo mismo que su caja."""
    vista = boca.vista
    candidatas = boca.candidatas(esc, libres, lado)
    lenguas = [n for n in candidatas if _es_lengua(vista, n) and (
        vista.mallas[n].llamada(_NOMBRES["lengua"]) or vista.mallas[n].tam[0] >= MIN_ANCHO_ARCADA * boca.ancho)]
    sup, inf, mordida, ancho_abajo = _dientes(vista, boca, [n for n in candidatas if n not in lenguas])
    piezas = {k: v for k, v in (("dientes_sup", sup), ("dientes_inf", inf)) if v}
    eje = _eje_de_lado(vista, inf) if lado and inf and inf != sup else None
    if eje:
        ancho_abajo = _de_lado(vista, inf, eje)
    lengua = _lengua(vista, boca, lenguas, mordida, ancho_abajo, eje)
    if lengua:
        piezas["lengua"] = lengua
    return piezas, candidatas, lenguas


def _boca(esc, cabeza, ojos, libres):
    """Dientes y lengua: ``({pieza: nombre}, boca)``, con la ``_Boca`` con que se han medido. Si falta una arcada o la
    lengua (aunque no haya ninguna que pueda serlo: con la cabeza cabeceando, su caja crece y se sale de lo que mide una
    pieza de la boca), o si las dos arcadas han salido de una sola malla (cabeceando, la de arriba sola puede parecer
    las dos):

    - si la cabeza parece cabecear (``_Boca.enderezada``), se miden otra vez con ella enderezada y se queda lo que
      encuentre más piezas o, si encuentra las mismas, más mallas distintas;
    - si no, con los dientes de arriba ya encontrados, se busca lo que va con la mandíbula también apartado del eje (la
      mandíbula a un lado: ``lado``) y se queda si encuentra más piezas sin cambiar las que ya había y trae lo que la
      mandíbula a un lado explica que falte: la arcada de abajo o una lengua que ya se había visto y no cabía (girada,
      su caja se ensancha más que la de la arcada). En una cabeza sin lengua, lo que hay en la boca apartado del eje
      (un cigarrillo en la comisura, una pastilla) no es la lengua.

    Si no, lo de siempre."""
    boca = _Boca(esc, cabeza, ojos)
    piezas, candidatas, lenguas = _piezas_boca(esc, boca, libres)
    sup, inf = piezas.get("dientes_sup"), piezas.get("dientes_inf")
    if sup and inf and sup != inf and "lengua" in piezas:
        return piezas, boca
    enderezada = boca.enderezada(esc, candidatas)
    if enderezada is not None:
        otras = _piezas_boca(esc, enderezada, libres)[0]
        if (len(otras), len(set(otras.values()))) > (len(piezas), len(set(piezas.values()))):
            return otras, enderezada
    if sup and (not inf or lenguas):
        de_lado = _piezas_boca(esc, boca, libres, lado=True)[0]
        trae = "dientes_inf" in de_lado if not inf else de_lado.get("lengua") in lenguas
        if trae and len(de_lado) > len(piezas) and all(de_lado.get(k) == v for k, v in piezas.items()):
            return de_lado, boca
    return piezas, boca


def _mordida(esc, boca, sup, inf):
    """La altura de la mordida con unos dientes ya elegidos (con la boca abierta, la de ``_referencia``)."""
    if sup and sup == inf:
        partes = esc.arcadas(sup)
        return _referencia(partes[2], partes[3], partes[4], boca.D) if partes else None
    if sup and inf:
        muerden = _muerden(esc.perfil(sup), esc.perfil(inf), boca.D, HUECO_ABIERTA)
        if muerden:
            return _referencia(muerden[1], muerden[0], esc.perfil(sup)[0], boca.D)
        return (esc.perfil(sup)[0] + esc.perfil(inf)[1]) / 2.0
    if sup:
        return esc.perfil(sup)[0]
    return esc.perfil(inf)[1] if inf else None


def _partes_ojos(esc, piezas, libres):
    """Las partes de cada ojo (``_partes_ojo``, entre ``libres``): ``{ojo: [nombres]}``. Con los dos ojos en una malla
    (las dos piezas son sus mitades: ``_Escena.mitades``), lo que lleva algo de los dos ojos en otra malla (las córneas
    o los iris de los dos, o los globos si los ojos son las córneas) se mira además por mitades: si la de cada lado es
    una parte del ojo de ese lado, la malla es una parte de los dos (para el rig hay que partirla como a los ojos:
    ``deteccion_maya.elegir``); si solo una mitad lo es, de ninguno."""
    partes = {}
    candidatas = list(libres)
    for clave in ("ojo_L", "ojo_R"):
        if piezas.get(clave):
            partes[clave] = _partes_ojo(esc, piezas[clave], candidatas)
            candidatas = [n for n in candidatas if n not in partes[clave]]
    ojos = [piezas.get("ojo_L"), piezas.get("ojo_R")]
    if not (all(ojos) and all(esc.real(o) != o for o in ojos)):
        return partes
    zona = _ampliada(esc.mallas[esc.real(ojos[0])].caja, CAJA_PARTE_OJO)  # partir cada malla sería lento
    mitades = [m for n in candidatas if _contiene(zona, esc.mallas[n].caja) for m in esc.mitades(n)]
    partidas = []
    for clave in ("ojo_L", "ojo_R"):
        de_este = _partes_ojo(esc, piezas[clave], mitades)
        mitades = [n for n in mitades if n not in de_este]
        partidas.append({esc.real(n) for n in de_este})
    for n in sorted(partidas[0] & partidas[1]):
        partes["ojo_L"].append(n)
        partes["ojo_R"].append(n)
    return partes


def _partes(esc, piezas, libres, boca=None):
    """Las partes de los ojos y de los dientes, con las piezas ya elegidas: ``{pieza: [nombres]}``. ``boca`` es la
    ``_Boca`` con que se eligieron los dientes (si no, se estima). De los ojos, ``_partes_ojos`` (una malla con algo de
    los dos ojos, partida como los ojos, es una parte de los dos). De los dientes, primero las encías (``_encias``) y
    luego los dientes sueltos (``_dientes_sueltos``)."""
    libres = sorted(n for n in libres if n not in piezas.values())
    partes = _partes_ojos(esc, piezas, libres)
    usadas = {n for lista in partes.values() for n in lista}
    libres = [n for n in libres if n not in usadas]
    sup, inf = piezas.get("dientes_sup"), piezas.get("dientes_inf")
    if piezas.get("cabeza") and (sup or inf):
        if boca is None:
            ojos = (piezas["ojo_L"], piezas["ojo_R"]) if piezas.get("ojo_L") and piezas.get("ojo_R") else None
            boca = _Boca(esc, piezas["cabeza"], ojos)
        candidatas = boca.candidatas(esc, libres)
        mordida = _mordida(boca.vista, boca, sup, inf)
        partes.update(_encias(boca.vista, boca, candidatas, sup, inf, mordida))
        usadas = set(partes.get("dientes_sup", []) + partes.get("dientes_inf", []))
        for clave, lista in _dientes_sueltos(esc, boca, [n for n in libres if n not in usadas], sup, inf,
                                             mordida).items():
            partes[clave] = partes.get(clave, []) + lista
    return {k: v for k, v in partes.items() if v}


def reconocer(mallas, rayo=None, forma=None):
    """``mallas`` es ``{nombre: (caja, vértices)}``. Devuelve ``Reconocimiento(piezas, partes)``: ``{pieza: nombre}``
    con lo reconocido y ``{pieza: [nombres]}`` con lo que va pegado a una pieza. Con los dientes de arriba y de abajo
    en una sola malla, las dos piezas apuntan a ella; con los dos ojos en una sola malla, también los dos ojos (para el
    rig hay que partirla: ``ojos_juntos`` dice por dónde), y lo que lleve algo de los dos en otra malla (las córneas de
    los dos) es una parte de los dos (``_partes_ojos``: también hay que partirla)."""
    esc = _Escena(mallas, rayo, forma)
    todas = set(esc.mallas)
    libres = set(todas)
    cabeza, ojos = _cabeza_y_ojos(esc, libres)
    if cabeza is None:
        return Reconocimiento({}, {})
    piezas = {"cabeza": cabeza}
    libres.discard(cabeza)
    if ojos:
        piezas["ojo_L"], piezas["ojo_R"] = ojos
        libres -= {esc.real(o) for o in ojos}
        for clave in ("ojo_L", "ojo_R"):  # lo de dentro de los ojos no es de la boca
            libres -= set(_partes_ojo(esc, piezas[clave], libres))
    de_la_boca, boca = _boca(esc, cabeza, ojos, libres)
    piezas.update(de_la_boca)
    partes = _partes(esc, piezas, todas - {esc.real(n) for n in piezas.values()}, boca)
    return Reconocimiento({k: esc.real(n) for k, n in piezas.items()}, partes)


def buscar_partes(mallas, piezas, rayo=None, forma=None):
    """Las partes (``{pieza: [nombres]}``) de unas piezas ya elegidas, a mano o reconocidas."""
    esc = _Escena(mallas, rayo, forma)
    piezas = {k: v for k, v in piezas.items() if k in PIEZAS and v in esc.mallas}
    return _partes(esc, piezas, set(esc.mallas))


def clasificar(mallas, rayo=None, forma=None):
    """``mallas`` es ``{nombre: (caja, vertices)}``. Devuelve ``{pieza: nombre}`` con lo reconocido."""
    return reconocer(mallas, rayo, forma).piezas


def _dos_dientes(a, b):
    return {a, b} == {"dientes_sup", "dientes_inf"}


def combinar(reconocidas, previas, a_mano=(), vistas=None):
    """Lo que queda de cada pieza al volver a reconocer: ``(final, conservadas, avisos)``, con ``{pieza: malla o
    None}``, las piezas que se quedan como estaban aunque no se hayan reconocido así y ``[(pieza, la que se queda,
    la reconocida)]`` de lo asignado a mano que ahora se reconocería distinto.

    ``reconocidas`` y ``previas`` son ``{pieza: malla}``: lo reconocido ahora y lo que había y sigue en la escena.
    ``vistas`` son las mallas seleccionadas que se han mirado, o None si se ha mirado toda la escena.

    - Lo asignado a mano (``a_mano``) se queda, y lo reconocido con esa malla le deja el sitio.
    - Mirando toda la escena manda lo reconocido: lo que no aparece queda vacío.
    - Con una selección solo cambia lo que se ha reconocido en ella; una pieza que no se ha reconocido se queda como
      estaba, salvo que su malla se haya reconocido ahora como otra pieza.

    Los dientes de arriba y de abajo pueden ser la misma malla (las dos arcadas juntas)."""
    final = {k: reconocidas.get(k) for k in PIEZAS}
    conservadas, avisos = [], []
    for k in PIEZAS:  # primero lo asignado a mano: puede quitar el sitio a lo reconocido
        previa = previas.get(k)
        if not previa or previa == final[k] or k not in a_mano:
            continue
        if final[k]:
            avisos.append((k, previa, final[k]))
        for otra in PIEZAS:
            if otra != k and final[otra] == previa and not _dos_dientes(k, otra):
                final[otra] = None
        final[k] = previa
        conservadas.append(k)
    if vistas is not None:  # con una selección, lo que no se ha reconocido se queda como estaba
        for k in PIEZAS:
            previa = previas.get(k)
            if not previa or final[k] or any(final[o] == previa for o in PIEZAS if o != k and not _dos_dientes(k, o)):
                continue
            final[k] = previa
            conservadas.append(k)
    return final, conservadas, avisos


# --- accesorios ------------------------------------------------------------------------------------------
# Lo que va pegado a la cabeza sin ser una pieza ni una parte: pelo, cejas, pestañas, barba, un gorro, unas gafas...

TOCA_ACCESORIO = 1.2        # su caja toca la de la cabeza ampliada tanto (como lo que se escala con ella)...
CAJA_ACCESORIO = 1.3        # ... y casi todos sus vértices caen dentro de la caja de la cabeza ampliada tanto:
DENTRO_ACCESORIO = 0.9      # al menos esta parte (el pelo de N3, el 99,9 %; un cuerpo, un suelo o un decorado, poco)
RAIZ_ACCESORIO = 0.01       # la raíz de un trozo: hasta esto (por el alto de la cabeza) más lejos que su vértice más
                            # pegado a la piel
MINIMO_RAIZ = 0.1           # una influencia con menos de esto en la raíz no mueve el trozo (el pelo de N3 roza la
                            # mandíbula: 0,016)
SUELTO_ACCESORIO = 0.08     # un trozo que no se acerca a la piel a menos de esto (por el alto de la cabeza) va con la
                            # cabeza: las puntas sueltas del pelo de N3, a 0,12 o más; las pestañas de O2, a 0,03


def toca_cabeza(cabeza, caja, ampliar=TOCA_ACCESORIO):
    """¿Toca ``caja`` la caja de la cabeza (``cabeza``) ampliada ``ampliar`` veces?"""
    a = _ampliada(cabeza, ampliar)
    return all(caja[0][k] <= a[1][k] and caja[1][k] >= a[0][k] for k in range(3))


def es_accesorio(cabeza, caja, puntos):
    """¿Va pegada a la cabeza (de caja ``cabeza``) una malla de caja ``caja`` y vértices ``puntos`` (del mundo)? La
    toca (``toca_cabeza``) y al menos DENTRO_ACCESORIO de sus vértices caen dentro de la caja de la cabeza ampliada
    CAJA_ACCESORIO veces: el pelo que se sale un poco por los lados vale; un cuerpo, un suelo o un decorado, no."""
    if not puntos or not toca_cabeza(cabeza, caja):
        return False
    dentro = _ampliada(cabeza, CAJA_ACCESORIO)
    return sum(1 for p in puntos if _punto_dentro(p, dentro)) >= DENTRO_ACCESORIO * len(puntos)


def accesorios(cabeza, mallas):
    """Las mallas de ``mallas`` (``{nombre: (caja, puntos)}``, sin las piezas ni sus partes) que van pegadas a la
    cabeza de caja ``cabeza`` (``es_accesorio``), por orden de nombre."""
    return sorted(n for n, (caja, puntos) in mallas.items() if es_accesorio(cabeza, caja, puntos))


def _sumar_uno(valores, principal):
    """``{influencia: peso}`` que vuelve a sumar 1; si no queda nada, todo de ``principal``."""
    total = sum(valores.values())
    if total <= 1e-6:
        return {principal: 1.0}
    return {inf: w / total for inf, w in valores.items()}


def _copiar_pesos(vertices, baricentricas, pesos, usadas, principal):
    """Los pesos de la piel en un punto de un triángulo (sus ``vertices`` y las ``baricentricas`` del punto), solo de
    las influencias ``usadas`` y sumando 1."""
    b = [max(0.0, float(x)) for x in baricentricas]
    suma_b = sum(b)
    b = [x / suma_b for x in b] if suma_b > 1e-12 else [1.0 / len(b)] * len(b)
    valores = {}
    for inf in usadas:
        w = sum(x * pesos[inf][i] for i, x in zip(vertices, b))
        if w > 1e-6:
            valores[inf] = w
    return _sumar_uno(valores, principal)


def _arbol(indices, puntos):
    """Árbol k-d de los ``puntos`` de ``indices``, para ``_mas_cercano``: cada nodo es ``(índice, eje, izquierda,
    derecha, caja)``, con la caja de los puntos que cuelgan de él, y parte por la mediana en el eje en el que más se
    extienden (una malla plana no se parte en el eje en el que no tiene grosor)."""
    if not indices:
        return None
    minimo = [min(puntos[i][k] for i in indices) for k in range(3)]
    maximo = [max(puntos[i][k] for i in indices) for k in range(3)]
    extension = [maximo[k] - minimo[k] for k in range(3)]
    eje = extension.index(max(extension))
    orden = sorted(indices, key=lambda i: (puntos[i][eje], i))
    m = len(orden) // 2
    return orden[m], eje, _arbol(orden[:m], puntos), _arbol(orden[m + 1:], puntos), tuple(minimo + maximo)


def _mas_cercano(arbol, p, puntos, pista=None):
    """El índice del punto del árbol (``_arbol``) más cercano a ``p``. ``pista``, uno de sus puntos que ya cae cerca
    (el de un vecino), acota la búsqueda desde el principio: llega antes al mismo punto (o a uno igual de cerca)."""
    mejor, dmejor = None, float("inf")
    if pista is not None:
        q = puntos[pista]
        mejor, dmejor = pista, (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 + (q[2] - p[2]) ** 2
    x, y, z = p[0], p[1], p[2]
    pila = [arbol]
    while pila:
        nodo = pila.pop()
        if nodo is None:
            continue
        i, eje, izquierda, derecha, (x0, y0, z0, x1, y1, z1) = nodo
        dx = x0 - x if x < x0 else (x - x1 if x > x1 else 0.0)
        dy = y0 - y if y < y0 else (y - y1 if y > y1 else 0.0)
        dz = z0 - z if z < z0 else (z - z1 if z > z1 else 0.0)
        if dx * dx + dy * dy + dz * dz >= dmejor:  # nada de lo que cuelga de aquí está más cerca
            continue
        q = puntos[i]
        d = (q[0] - x) ** 2 + (q[1] - y) ** 2 + (q[2] - z) ** 2
        if d < dmejor:
            mejor, dmejor = i, d
        if p[eje] < q[eje]:  # primero el lado de p
            pila.append(derecha)
            pila.append(izquierda)
        else:
            pila.append(izquierda)
            pila.append(derecha)
    return mejor


def _desde_la_raiz(copiados, caras, distancias, banda, principal, suelto=None, puntos=None, parpados=(),
                   pegado=None):
    """Cada trozo suelto del accesorio (``trozos``) se agarra por su raíz: sus vértices hasta ``banda`` más lejos de
    la piel que el más pegado. La raíz se queda con los pesos copiados de la piel; el resto del trozo, con los del
    vértice de la raíz más cercano: en el espacio si se dan los ``puntos`` del accesorio (la cara de fuera de una barba
    o de unas cejas con grosor va como la de dentro, que tiene debajo), si no por la malla (el de menos saltos, que en
    una malla con grosor da la vuelta por el borde y cizalla la cara de fuera). Una influencia que en la raíz no llega
    de media a MINIMO_RAIZ no mueve el trozo, y un trozo que no se acerca a la piel a menos de ``suelto`` (una punta
    suelta del pelo) va entero con ``principal``. Con ``pegado``, los ``parpados`` solo mueven los trozos que se
    acercan a la piel a menos de eso (las pestañas, pegadas al borde del párpado): lo que flota delante del ojo (unas
    gafas, un brillo) no parpadea."""
    vecinos = {}
    for cara in caras:
        for k, a in enumerate(cara):
            b = cara[(k + 1) % len(cara)]
            if a != b:
                vecinos.setdefault(a, set()).add(b)
                vecinos.setdefault(b, set()).add(a)
    salida = list(copiados)
    for grupo in trozos(caras):
        dmin = min(distancias[v] for v in grupo)
        if suelto is not None and dmin > suelto:
            for v in grupo:
                salida[v] = {principal: 1.0}
            continue
        raiz = [v for v in grupo if distancias[v] <= dmin + banda]
        reparto = {}
        for v in raiz:
            for inf, w in copiados[v].items():
                reparto[inf] = reparto.get(inf, 0.0) + w / len(raiz)
        quedan = {inf for inf, w in reparto.items() if w >= MINIMO_RAIZ} | {principal}
        if pegado is not None and dmin > pegado:
            quedan -= set(parpados) - {principal}
        if quedan == {principal}:  # el trozo entero con la principal (el pelo de N3): no hay nada que buscar
            for v in grupo:
                salida[v] = {principal: 1.0}
            continue
        origen = {v: v for v in raiz}
        arbol = _arbol(raiz, puntos) if puntos is not None else None
        cola = deque(raiz)
        while cola:  # desde la raíz hacia fuera: el de un vecino ya cae cerca
            v = cola.popleft()
            for u in sorted(vecinos.get(v, ())):
                if u not in origen:
                    origen[u] = origen[v] if arbol is None else _mas_cercano(arbol, puntos[u], puntos, origen[v])
                    cola.append(u)
        for v in grupo:
            salida[v] = _sumar_uno({inf: w for inf, w in copiados[origen[v]].items() if inf in quedan}, principal)
    return salida


def pesos_accesorio(cercanos, pesos, influencias, principal, caras=None, distancias=None, banda=0.0, suelto=None,
                    puntos=None, parpados=(), pegado=None):
    """Los pesos de un accesorio, copiados de la piel de la cabeza más cercana: ``cercanos`` dice, por cada vértice del
    accesorio, los vértices de la cabeza del triángulo más cercano y sus baricéntricas (``((i, j, k), (a, b, c))``), y
    ``pesos`` es ``{influencia: [peso por vértice de la cabeza]}``. Solo cuentan las ``influencias`` dadas (la cabeza,
    la mandíbula y los párpados; ni las orejas ni los retoques), que vuelven a sumar 1; lo que se queda sin ninguna va
    con ``principal`` (la cabeza).

    Con las ``caras`` del accesorio y la distancia de cada vértice a la piel (``distancias``), solo copia la raíz de
    cada trozo suelto (``_desde_la_raiz``, con ``banda``: lo que está pegado a la piel o, si el trozo flota, su parte
    más cercana); el resto del trozo va con el vértice de su raíz más cercano (con los ``puntos`` del accesorio, en el
    espacio), y un trozo que no llega a ``suelto`` de la piel va con ``principal``. Así el pelo va con la cabeza
    aunque roce la mandíbula o caiga junto a un ojo, las pestañas (hasta la punta) con su párpado y una barba con la
    mandíbula, por dentro y por fuera. Con ``pegado``, los ``parpados`` solo mueven los trozos pegados a la piel (a
    menos de eso: las pestañas), no lo que flota delante del ojo.

    Devuelve ``{influencia: [peso por vértice del accesorio]}`` con las que reciben algo (``principal``, siempre), en
    el orden de ``influencias``."""
    usadas = [inf for inf in influencias if inf in pesos]
    copiados = [_copiar_pesos(vertices, baricentricas, pesos, usadas, principal)
                for vertices, baricentricas in cercanos]
    if caras is not None and distancias is not None:
        copiados = _desde_la_raiz(copiados, caras, distancias, banda, principal, suelto, puntos, parpados, pegado)
    if principal not in usadas:
        usadas.append(principal)
    salida = {inf: [c.get(inf, 0.0) for c in copiados] for inf in usadas}
    return {inf: col for inf, col in salida.items() if inf == principal or any(col)}
