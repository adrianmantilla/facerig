"""Reconocer qué malla es cada pieza de la cara (cabeza, ojos, dientes y lengua). No depende de Maya.

Se miran todas las mallas por su forma y su sitio, siempre en el mismo orden, y el nombre solo desempata:

- La cabeza es la malla que envuelve a los dos ojos: desde el centro de cada ojo, los rayos hacia los dos lados,
  arriba, abajo y atrás chocan con ella (el pelo no envuelve por debajo; el cuerpo y los dientes no llegan). Entre las
  que envuelven, la de caja mayor. Sin ojos aparte, la caja mayor con uno o dos trozos (el pelo tiene decenas).
- Los ojos, la pareja simétrica más grande de piezas redondas dentro de la cabeza, delante y en la mitad de arriba.
- La boca se estima con los ojos (D, la distancia vertical ojo-boca). Los dientes son las dos piezas que se muerden:
  el filo de abajo de los de arriba, visto de frente, llega al filo de arriba de los de abajo. Una malla con las dos
  arcadas vale para las dos piezas (el rig reparte sus vértices). La lengua, la pieza larga y plana que no pasa de la
  mordida.
- Lo que va pegado a una pieza sale aparte, como «partes» suyas: córnea, iris o pupila (dentro del ojo y tapando su
  centro por delante) y encías sueltas (encima de los dientes de arriba o debajo de los de abajo).
- Lo que va pegado a la cabeza sin ser una pieza ni una parte (pelo, cejas, pestañas, barba, un gorro, unas gafas...)
  es un «accesorio» (``accesorios``): toca la cabeza y casi entero cabe en su caja algo ampliada. El rig le pone un skin
  con los pesos de la piel más cercana a la raíz de cada trozo suyo (``pesos_accesorio``).

``reconocer`` recibe ``{nombre: (caja, vértices)}`` y, si se le dan, dos funciones que miran la malla de verdad (en
Maya, las de ``deteccion_maya``): ``rayo(nombre, origen, dirección)``, la distancia al primer choque con esa malla
(o None), y ``forma(nombre)``, sus puntos y caras en el mundo (o None). Sin ellas decide solo con las cajas.
"""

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
# desde el centro de un ojo: los dos lados, arriba, abajo y atrás (delante suele estar el agujero del ojo)
DIRECCIONES = ((1.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, -1.0))
CHOQUES = 4                 # direcciones que tienen que chocar para envolver (en las 8 de prueba chocan las 5)
ALCANCE = 20.0              # en radios del ojo: un choque más lejos no cuenta (el suelo, una cúpula de cielo)
MAX_TROZOS_CABEZA = 2       # sin ojos aparte, la cabeza tiene uno o dos trozos (el pelo de prueba, 76)
MUCHOS_TROZOS = 10          # una malla con más trozos es pelo, pestañas o restos sueltos, no una cabeza
CAJA_PARTE_OJO = 1.3        # una parte del ojo cabe en su caja ampliada tanto...
TAPA_PARTE_OJO = 1.3        # ... y el rayo hacia delante desde su centro la toca antes de tantos radios

# --- boca (en D, la distancia vertical ojo-boca estimada, y en anchos de la cabeza) ---
ALTO_PIEZA_BOCA = 0.9       # la arcada de arriba con paladar de O2 mide 0,65 D
VENTANA_BOCA = (-0.8, 0.5)  # centro de una pieza de la boca respecto a la boca estimada
EJE_BOCA = 0.05             # |x - eje| máximo
MIN_ANCHO_ARCADA = 0.08     # una arcada sola mide al menos esto del ancho de la cabeza
HUECO_MORDIDA = (-0.15, 0.3)  # filo de los de arriba - filo de los de abajo (negativo: se solapan por delante)
SOLAPE_MORDIDA = 0.35       # los perfiles de delante de dos arcadas apenas se solapan (parte del menor)
ANCHOS_MORDIDA = 0.5        # ancho de la arcada menor / ancho de la mayor
MORDIDA_BOCA = 0.45         # |mordida - boca estimada| máximo
FRENTE = 0.1                # el perfil de delante mira el 10 % más adelantado del fondo de la pieza...
FRANJA = 0.15               # ... en la franja central (|x - centro| ≤ 15 % del ancho)
# la lengua: larga y plana, más estrecha que la arcada de abajo y sin pasar de la mordida
LENGUA_REDONDEZ = 0.45
LENGUA_ALTO = 0.6           # alto / ancho
LENGUA_FONDO = 1.1          # fondo / ancho
LENGUA_ARCADA = 0.9         # ancho / ancho de la arcada de abajo
LENGUA_MORDIDA = 0.15       # su centro, como mucho tanto por encima de la mordida
ENCIA_ANCHO = 0.7           # una encía cubre al menos tanto del ancho de su arcada...
ENCIA_MORDIDA = 0.05        # ... y se queda a tanto de la mordida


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


def _muerden(arriba, abajo, D):
    """¿Se muerden dos arcadas, por sus perfiles de delante ``(lo, hi)``? Devuelve ``(hueco, mordida)`` o None.
    ``D`` es la medida de los márgenes (la distancia ojo-boca o, sin cara, el alto de las arcadas)."""
    if not arriba or not abajo:
        return None
    lo_a, hi_a = arriba
    lo_b, hi_b = abajo
    if not (lo_a > lo_b and hi_a > hi_b):
        return None
    hueco = lo_a - hi_b
    if not HUECO_MORDIDA[0] * D <= hueco <= HUECO_MORDIDA[1] * D:
        return None
    solape = max(0.0, min(hi_a, hi_b) - max(lo_a, lo_b))
    if solape > SOLAPE_MORDIDA * max(min(hi_a - lo_a, hi_b - lo_b), 1e-9):
        return None
    return hueco, (lo_a + hi_b) / 2.0


def arcadas(puntos, caras):
    """Una malla con las dos arcadas (los dientes de arriba y de abajo juntos): ``(arriba, abajo, mordida)``, con
    los índices de los vértices de cada arcada y la altura de la mordida, o None si no se ven dos arcadas.

    Se ordenan los trozos (cada diente suele ser uno; la encía, otro) por la altura de su centro y se busca el corte
    que deja dos grupos que se muerden, con un cuarto de los vértices como poco y anchos parecidos. Cada grupo tiene
    dos trozos o más (o los dos, uno: una malla de dos trozos, una arcada cada uno). Entre los cortes que valen, el del
    salto de altura mayor. Una arcada sola con su encía no se parte: la encía sería un grupo de un solo trozo."""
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
        # sin la cara, los márgenes de la mordida van en altos de arcada
        alto = max(min(ca[1][1] - ca[0][1], cb[1][1] - cb[0][1]), 1e-9)
        muerden = _muerden(perfil_frontal(puntos, arriba), perfil_frontal(puntos, abajo), alto)
        if muerden is None:
            continue
        salto = orden[k][0] - orden[k - 1][0]
        if mejor is None or salto > mejor[0]:
            mejor = (salto, sorted(arriba), sorted(abajo), muerden[1])
    return mejor[1:] if mejor else None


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
    """Lo que se sabe de una malla por su caja y su nombre."""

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

    def llamada(self, *grupos):
        """¿Alguna palabra del nombre empieza por una de las de ``grupos``? (para los nombres de las piezas)"""
        return any(_empieza(self.palabras, opciones) for opciones in grupos)

    def es(self, *grupos):
        """¿Alguna palabra del nombre es una de las de ``grupos`` (o su plural)? (accesorios, párpados, arriba...)"""
        return any(_es_palabra(self.palabras, opciones) for opciones in grupos)


class _Escena(object):
    """Las mallas y lo que se pregunta de ellas (rayos y geometría), con lo ya preguntado guardado."""

    def __init__(self, mallas, rayo=None, forma=None):
        self.mallas = {}
        for nombre, valor in mallas.items():
            self.mallas[nombre] = _Malla(nombre, valor[0], valor[1] if len(valor) > 1 else 0)
        self.con_rayos = rayo is not None
        self._rayo, self._forma = rayo, forma
        self._rayos, self._formas, self._trozos, self._perfiles, self._arcadas = {}, {}, {}, {}, {}

    def nombres(self):
        """Todas, de la caja mayor a la menor (y por nombre si empatan): siempre el mismo orden."""
        return sorted(self.mallas, key=lambda n: (-self.mallas[n].volumen, n))

    def rayo(self, nombre, origen, direccion):
        clave = (nombre, tuple(round(v, 6) for v in origen), direccion)
        if clave not in self._rayos:
            self._rayos[clave] = self._rayo(nombre, origen, direccion) if self._rayo else None
        return self._rayos[clave]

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
        if nombre not in self._arcadas:
            f = self.forma(nombre)
            self._arcadas[nombre] = arcadas(f[0], f[1]) if f else None
        return self._arcadas[nombre]


def _ojos_de(esc, cabeza, minimo, libres):
    """La mejor pareja de ojos dentro de ``cabeza``: ``(ojo_L, ojo_R, choques)`` o None.

    Candidatas: redondas, de radio entre MIN_RADIO_OJO y MAX_RADIO_OJO del ancho de la cabeza, en su mitad de arriba,
    delante de su centro, a un lado y envueltas por ella (``minimo`` direcciones). La pareja: una a cada lado,
    simétricas y de tamaño parecido. Gana la de más volumen (y luego la que más envuelve, la que tiene nombre de ojo
    y la de más vértices)."""
    c = esc.mallas[cabeza]
    y0 = c.caja[0][1]
    eje, ancho, alto = c.centro[0], c.tam[0], c.tam[1]
    if min(c.tam) <= 0:
        return None
    lados = {"L": [], "R": []}
    for n in sorted(libres):
        if n == cabeza:
            continue
        m = esc.mallas[n]
        if m.es(_NO_OJO, _ACCESORIOS) or m.llamada(_NOMBRES["dientes"], _NOMBRES["lengua"], _ENCIAS):
            continue
        con_nombre = m.llamada(_NOMBRES["ojo"])
        if m.redondez <= (REDONDEZ_OJO_NOMBRE if con_nombre else REDONDEZ_OJO):
            continue
        if not MIN_RADIO_OJO * ancho <= m.radio <= MAX_RADIO_OJO * ancho:
            continue
        x, y, z = m.centro
        if y <= y0 + 0.45 * alto or z <= c.centro[2] or abs(x - eje) <= 0.05 * ancho or \
                not _punto_dentro(m.centro, c.caja):
            continue
        golpes = esc.choques(cabeza, m.centro, ALCANCE * m.radio)
        if golpes < minimo:
            continue
        lados["L" if x > eje else "R"].append((n, golpes, con_nombre))
    parejas = []
    for l, gl, nl in lados["L"]:
        for r, gr, nr in lados["R"]:
            ml, mr = esc.mallas[l], esc.mallas[r]
            sep = ml.centro[0] - mr.centro[0]
            if abs((ml.centro[0] - eje) + (mr.centro[0] - eje)) > SIMETRIA_OJOS * sep or \
                    abs(ml.centro[1] - mr.centro[1]) > SIMETRIA_OJOS * sep or \
                    min(ml.radio, mr.radio) < RADIOS_PAREJA * max(ml.radio, mr.radio):
                continue
            orden = (-(ml.volumen + mr.volumen), -min(gl, gr), -(nl + nr), -(ml.vertices + mr.vertices), l, r)
            parejas.append((orden, (l, r, min(gl, gr))))
    return min(parejas)[1] if parejas else None


def _cabeza_y_ojos(esc, libres):
    """``(cabeza, (ojo_L, ojo_R) o None)``. Primero, las mallas que envuelven a una pareja de ojos (con CHOQUES
    direcciones; si no hay ninguna, con una menos, pero entonces solo mallas de pocos trozos); si no, la cabeza sin
    ojos."""
    nombres = [n for n in esc.nombres() if n in libres and esc.mallas[n].volumen > 0]
    for minimo in (CHOQUES, CHOQUES - 1):
        opciones = []
        for n in nombres:
            pareja = _ojos_de(esc, n, minimo, libres)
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
    return _cabeza_sin_ojos(esc, nombres), None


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


def _partes_ojo(esc, ojo, libres):
    """Lo que va dentro del ojo (córnea, iris, pupila; la esclerótica, si el ojo elegido es la córnea): cabe en su caja
    ampliada CAJA_PARTE_OJO, su centro está a menos de un radio del centro del ojo y tapa ese centro por delante (el
    rayo hacia delante la toca enseguida). Las pestañas en anillo dejan el centro al aire; los lagrimales, también."""
    o = esc.mallas[ojo]
    ampliada = _ampliada(o.caja, CAJA_PARTE_OJO)
    salida = []
    for n in sorted(libres):
        m = esc.mallas[n]
        if n == ojo or m.es(_NO_OJO, _ACCESORIOS) or not _contiene(ampliada, m.caja):
            continue
        if _distancia2(m.centro, o.centro) > o.radio ** 2:
            continue
        if esc.con_rayos:
            d = esc.rayo(n, o.centro, (0.0, 0.0, 1.0))
            if d is None or d > TAPA_PARTE_OJO * o.radio:
                continue
        elif not (m.caja[0][0] <= o.centro[0] <= m.caja[1][0] and m.caja[0][1] <= o.centro[1] <= m.caja[1][1] and
                  m.caja[1][2] >= o.centro[2]):  # sin rayos: su caja tapa el centro del ojo visto de frente
            continue
        salida.append(n)
    return salida


class _Boca(object):
    """La boca estimada: dónde buscar las piezas de dentro y con qué medida (D)."""

    def __init__(self, esc, cabeza, ojos):
        c = esc.mallas[cabeza]
        self.cabeza = c
        self.eje, self.ancho = c.centro[0], max(c.tam[0], 1e-9)
        y0 = c.caja[0][1]
        if ojos:
            l, r = esc.mallas[ojos[0]], esc.mallas[ojos[1]]
            y_ojo = (l.centro[1] + r.centro[1]) / 2.0
            # en las 8 cabezas de prueba, a menos de un 11 % de la D de verdad
            D = min(0.4 * (y_ojo - y0), 1.25 * abs(l.centro[0] - r.centro[0]))
        else:
            y_ojo = y0 + 0.62 * c.tam[1]
            D = 0.25 * c.tam[1]
        self.D = max(D, 1e-6)
        self.y = y_ojo - self.D

    def admite(self, esc, n):
        """¿Puede ser una pieza de la boca? Estrecha, no muy alta, centrada, a la altura de la boca, envuelta por la
        cabeza y sin ser una copia de ella."""
        m, c = esc.mallas[n], self.cabeza
        if n == c.nombre or m.es(_ACCESORIOS, _NO_OJO) or m.llamada(_NOMBRES["ojo"]):
            return False
        if max(m.tam) > MAX_PIEZA_BOCA * self.ancho or m.tam[1] > ALTO_PIEZA_BOCA * self.D:
            return False
        if abs(m.centro[0] - self.eje) > EJE_BOCA * self.ancho:
            return False
        if not self.y + VENTANA_BOCA[0] * self.D <= m.centro[1] <= self.y + VENTANA_BOCA[1] * self.D:
            return False
        if not _punto_dentro(m.centro, c.caja) or _comun(m.caja, c.caja) > 0.5 * max(c.volumen, 1e-12):
            return False
        return esc.choques(c.nombre, m.centro, 2.0 * max(c.tam)) >= CHOQUES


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


def _dientes(esc, boca, candidatas):
    """``(dientes_sup, dientes_inf, mordida, ancho de la arcada de abajo)``; lo que falte, None.

    1. Dos piezas que se muerden a la altura de la boca. Si hay varias parejas (una encía suelta que muerde a su
       arcada, las dos encías), la que tiene la mordida más cerca de la boca estimada y menos hueco entre las dos (un
       solape cuenta doble: una encía se monta sobre sus dientes); si empatan, la mayor.
    2. Si no, una malla con las dos arcadas: las dos piezas son ella.
    3. Si no, una arcada sola: arriba o abajo por el nombre, por dónde tiene la encía o por si queda encima o debajo
       de la boca estimada."""
    D = boca.D
    posibles = [n for n in candidatas if not _forma_de_lengua(esc.mallas[n]) and
                not esc.mallas[n].llamada(_NOMBRES["lengua"]) and
                not (esc.mallas[n].llamada(_ENCIAS) and not esc.mallas[n].llamada(_NOMBRES["dientes"]))]
    pares = []
    for a in posibles:
        for b in posibles:
            ma, mb = esc.mallas[a], esc.mallas[b]
            if a == b or min(ma.tam[0], mb.tam[0]) < ANCHOS_MORDIDA * max(ma.tam[0], mb.tam[0]):
                continue
            muerden = _muerden(esc.perfil(a), esc.perfil(b), D)
            if muerden is None or abs(muerden[1] - boca.y) > MORDIDA_BOCA * D:
                continue
            hueco, mordida = muerden
            pares.append(((abs(mordida - boca.y) + abs(hueco) + max(0.0, -hueco)) / D, -(ma.volumen + mb.volumen),
                          a, b, mordida))
    if pares:
        _, _, sup, inf, mordida = min(pares)
        return sup, inf, mordida, esc.mallas[inf].tam[0]
    for n in sorted(posibles, key=lambda n: (-esc.mallas[n].volumen, n)):
        partes = esc.arcadas(n)
        if partes and abs(partes[2] - boca.y) <= MORDIDA_BOCA * D:
            abajo = _caja_de(esc.forma(n)[0], partes[1])
            return n, n, partes[2], abajo[1][0] - abajo[0][0]
    sueltas = [n for n in posibles if esc.mallas[n].tam[0] >= MIN_ANCHO_ARCADA * boca.ancho]
    if not sueltas:
        return None, None, None, None
    n = min(sueltas, key=lambda n: (not esc.mallas[n].llamada(_NOMBRES["dientes"]), -esc.mallas[n].volumen, n))
    m = esc.mallas[n]
    lo, hi = esc.perfil(n)
    if m.es(_ABAJO) != m.es(_ARRIBA):
        arriba = m.es(_ARRIBA)
    else:
        arriba = _encia_arriba(esc, n)
        if arriba is None:
            arriba = m.centro[1] >= boca.y
    filo = lo if arriba else hi
    if abs(filo - boca.y) > MORDIDA_BOCA * D:
        return None, None, None, None
    return (n, None, lo, None) if arriba else (None, n, hi, m.tam[0])


def _lengua(esc, boca, candidatas, mordida, ancho_abajo):
    """La lengua: con forma de lengua (o con su nombre), más estrecha que la arcada de abajo y sin pasar de la
    mordida. Si hay varias, la que se llama lengua y luego la mayor."""
    salida = []
    for n in candidatas:
        m = esc.mallas[n]
        con_nombre = m.llamada(_NOMBRES["lengua"])
        if not (con_nombre or _forma_de_lengua(m)):
            continue
        if ancho_abajo and not con_nombre and m.tam[0] >= LENGUA_ARCADA * ancho_abajo:
            continue
        if mordida is not None and (m.centro[1] > mordida + LENGUA_MORDIDA * boca.D or m.caja[0][1] >= mordida):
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


def _boca(esc, cabeza, ojos, libres):
    """Dientes y lengua: ``{pieza: nombre}``."""
    boca = _Boca(esc, cabeza, ojos)
    candidatas = [n for n in sorted(libres) if boca.admite(esc, n)]
    sup, inf, mordida, ancho_abajo = _dientes(esc, boca, candidatas)
    piezas = {k: v for k, v in (("dientes_sup", sup), ("dientes_inf", inf)) if v}
    lengua = _lengua(esc, boca, [n for n in candidatas if n not in (sup, inf)], mordida, ancho_abajo)
    if lengua:
        piezas["lengua"] = lengua
    return piezas


def _mordida(esc, boca, sup, inf):
    """La altura de la mordida con unos dientes ya elegidos."""
    if sup and sup == inf:
        partes = esc.arcadas(sup)
        return partes[2] if partes else None
    if sup and inf:
        muerden = _muerden(esc.perfil(sup), esc.perfil(inf), boca.D)
        return muerden[1] if muerden else (esc.perfil(sup)[0] + esc.perfil(inf)[1]) / 2.0
    if sup:
        return esc.perfil(sup)[0]
    return esc.perfil(inf)[1] if inf else None


def _partes(esc, piezas, libres):
    """Las partes de los ojos y de los dientes, con las piezas ya elegidas: ``{pieza: [nombres]}``."""
    partes = {}
    libres = sorted(n for n in libres if n not in piezas.values())
    for clave in ("ojo_L", "ojo_R"):
        if piezas.get(clave):
            partes[clave] = _partes_ojo(esc, piezas[clave], libres)
            libres = [n for n in libres if n not in partes[clave]]
    sup, inf = piezas.get("dientes_sup"), piezas.get("dientes_inf")
    if piezas.get("cabeza") and (sup or inf):
        ojos = (piezas["ojo_L"], piezas["ojo_R"]) if piezas.get("ojo_L") and piezas.get("ojo_R") else None
        boca = _Boca(esc, piezas["cabeza"], ojos)
        candidatas = [n for n in libres if boca.admite(esc, n)]
        partes.update(_encias(esc, boca, candidatas, sup, inf, _mordida(esc, boca, sup, inf)))
    return {k: v for k, v in partes.items() if v}


def reconocer(mallas, rayo=None, forma=None):
    """``mallas`` es ``{nombre: (caja, vértices)}``. Devuelve ``Reconocimiento(piezas, partes)``: ``{pieza: nombre}``
    con lo reconocido y ``{pieza: [nombres]}`` con lo que va pegado a una pieza. Con los dientes de arriba y de abajo
    en una sola malla, las dos piezas apuntan a ella."""
    esc = _Escena(mallas, rayo, forma)
    libres = set(esc.mallas)
    cabeza, ojos = _cabeza_y_ojos(esc, libres)
    if cabeza is None:
        return Reconocimiento({}, {})
    piezas = {"cabeza": cabeza}
    libres.discard(cabeza)
    if ojos:
        piezas["ojo_L"], piezas["ojo_R"] = ojos
        libres -= set(ojos)
        for clave in ("ojo_L", "ojo_R"):  # lo de dentro de los ojos no es de la boca
            libres -= set(_partes_ojo(esc, piezas[clave], libres))
    piezas.update(_boca(esc, cabeza, ojos, libres))
    return Reconocimiento(piezas, _partes(esc, piezas, set(esc.mallas)))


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


def _desde_la_raiz(copiados, caras, distancias, banda, principal, suelto=None, puntos=None):
    """Cada trozo suelto del accesorio (``trozos``) se agarra por su raíz: sus vértices hasta ``banda`` más lejos de
    la piel que el más pegado. La raíz se queda con los pesos copiados de la piel; el resto del trozo, con los del
    vértice de la raíz más cercano: en el espacio si se dan los ``puntos`` del accesorio (la cara de fuera de una barba
    o de unas cejas con grosor va como la de dentro, que tiene debajo), si no por la malla (el de menos saltos, que en
    una malla con grosor da la vuelta por el borde y cizalla la cara de fuera). Una influencia que en la raíz no llega
    de media a MINIMO_RAIZ no mueve el trozo, y un trozo que no se acerca a la piel a menos de ``suelto`` (una punta
    suelta del pelo) va entero con ``principal``."""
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
                    puntos=None):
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
    mandíbula, por dentro y por fuera.

    Devuelve ``{influencia: [peso por vértice del accesorio]}`` con las que reciben algo (``principal``, siempre), en
    el orden de ``influencias``."""
    usadas = [inf for inf in influencias if inf in pesos]
    copiados = [_copiar_pesos(vertices, baricentricas, pesos, usadas, principal)
                for vertices, baricentricas in cercanos]
    if caras is not None and distancias is not None:
        copiados = _desde_la_raiz(copiados, caras, distancias, banda, principal, suelto, puntos)
    if principal not in usadas:
        usadas.append(principal)
    salida = {inf: [c.get(inf, 0.0) for c in copiados] for inf in usadas}
    return {inf: col for inf, col in salida.items() if inf == principal or any(col)}
