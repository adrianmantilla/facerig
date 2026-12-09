"""Compara dos tandas de ``medir_fluidez.py`` (antes y después de un cambio), cabeza a cabeza y barrido a barrido.

    python3 herramientas/comparar_fluidez.py --antes a.json [b.json ...] --despues c.json [d.json ...]
        [--peor 0.3] [--n 10] [--sin texto,texto]
    python3 herramientas/comparar_fluidez.py --tabla a.json [b.json ...]

No necesita Maya ni numpy. Empareja las cabezas por nombre (sin ``_facerig`` ni ``_preparada``; se escriben con su
nombre corto, N1..N3 y O1..O5) y, dentro de cada cabeza, los barridos que salen en las dos tandas (por su nombre). Por
cabeza da, en los barridos comunes: la nota (la media de sus puntos; 0 = fluido), los barridos limpios (sin puntos ni
rango perdido), los que pasan de ``MAL`` puntos (0,15), el rango perdido medio y la suma de los puntos; y los barridos
que empeoran o mejoran más de ``--peor`` puntos (0,3: lo que no puede empeorar un barrido sin explicarlo), contados
por zona (la de lo peor del barrido, ``zona_principal``: la de después si empeora, la de antes si mejora) y los
``--n`` que más cambian, con sus puntos. ``--sin``: barridos que no se listan (los que contienen alguno de esos
textos; sí cuentan). Termina con los totales de todas las cabezas (la nota, la suma de las notas medias) y lo que
empeora y mejora por zona. Un número más bajo siempre es mejor.

Con ``--tabla``, una tanda sola: una línea por cabeza (plantilla, nota, barridos, limpios, con más de ``MAL`` puntos,
con más de 0,1 de rango perdido, con caras dadas la vuelta de paso y los cuatro peores) y el TOTAL.
"""

import json
import sys

MAL = 0.15
PEOR = 0.3
CORTOS = (("CHICO_CARTOON_TEXTURIZADO_OJOS_B", "N2"), ("CHICA_CARTOON_TEXTURIZADA_OJOS_B", "N3"),
          ("CHICO_REALISTA", "N1"), ("CABEZA_HUMANA_HOMBRE", "O2"), ("CABEZA_3D_DEMO", "O3"), ("CABEZA_3D_C", "O4"),
          ("CABEZA_A_TEXT_RIGUEADOÇ", "O5"), ("CABEZA_3D_Chica_preparando_para_RIG_A", "O1"))


def clave(nombre):
    """El nombre de la cabeza sin ``_facerig`` ni ``_preparada`` (para emparejar las dos tandas)."""
    n = nombre or ""
    for sufijo in ("_facerig", "_preparada"):
        while n.endswith(sufijo):
            n = n[: -len(sufijo)]
    return n


def corto(nombre):
    """N1..N3, O1..O5 para las cabezas de prueba; si no, la clave."""
    n = clave(nombre)
    for largo, c in CORTOS:
        if n == largo:
            return c
    return n


def cargar(rutas):
    """``{clave: escena}`` de los JSON de ``medir_fluidez.py`` (sin las escenas con error)."""
    salida = {}
    for ruta in rutas:
        with open(ruta, encoding="utf-8") as f:
            datos = json.load(f)
        for info in datos if isinstance(datos, list) else [datos]:
            if "error" in info:
                print("  (sin medidas: {} en {}: {})".format(info.get("nombre"), ruta, info["error"]))
                continue
            salida[clave(info.get("nombre"))] = info
    return salida


def zona_principal(fila):
    """La zona de lo peor de un barrido (una fila del JSON de ``medir_fluidez``): de su malla peor, la del término que
    más puntos pone (salto brusco, vuelta atrás o tirón, como ``medir_fluidez.puntos_malla``); en una malla que no es
    la cabeza, la malla. None si el barrido no tiene puntos."""
    if not (fila.get("puntos") or 0.0):
        return None
    malla = fila.get("peor_malla")
    m = (fila.get("mallas") or {}).get(malla or "") or {}
    if malla != "cabeza":
        return malla
    terminos = []
    s = m.get("saltos") or {}
    if (s.get("peor") or {}).get("brusco"):
        terminos.append((100.0 * (s.get("exceso_brusco_D") or 0.0), s["peor"].get("zona")))
    v = m.get("vueltas") or {}
    if v.get("peor"):
        terminos.append((100.0 * (v.get("max_D") or 0.0), v["peor"].get("zona")))
    t = m.get("tirones") or {}
    if t.get("peor"):
        terminos.append((50.0 * (t.get("max_D") or 0.0), t["peor"].get("zona")))
    if not terminos:
        return malla
    return max(terminos, key=lambda x: x[0])[1] or malla


def _puntos(fila):
    if fila is None:
        return 0.0
    return fila.get("puntos") or 0.0


def resumen(barridos):
    """De una lista de barridos (filas): ``nota`` (media de los puntos), ``suma``, ``limpios``, ``mal`` y ``rango``
    (medio)."""
    n = len(barridos)
    suma = sum(_puntos(f) for f in barridos)
    return {"nota": suma / n if n else 0.0, "suma": suma, "barridos": n,
            "limpios": sum(1 for f in barridos if not _puntos(f) and not (f.get("rango") or 0.0)),
            "mal": sum(1 for f in barridos if _puntos(f) > MAL),
            "rango": sum((f.get("rango") or 0.0) for f in barridos) / n if n else 0.0}


def comparar_cabeza(antes, despues, peor=PEOR):
    """Lo que cambia en una cabeza entre dos tandas: ``comunes`` (nombres de los barridos de las dos, en el orden de
    después), ``solo_antes``, ``solo_despues``, ``antes`` y ``despues`` (``resumen`` de los comunes), ``empeoran`` y
    ``mejoran`` (``[(cambio, nombre, puntos antes, puntos después, zona)]``, de más a menos cambio, con más de ``peor``
    puntos) y ``por_zona`` (``{zona: [empeoran, mejoran]}``)."""
    fa = {f["nombre"]: f for f in antes.get("barridos") or []}
    fd = {f["nombre"]: f for f in despues.get("barridos") or []}
    comunes = [n for n in fd if n in fa]
    salida = {"comunes": comunes, "solo_antes": [n for n in fa if n not in fd],
              "solo_despues": [n for n in fd if n not in fa],
              "antes": resumen([fa[n] for n in comunes]), "despues": resumen([fd[n] for n in comunes])}
    empeoran, mejoran, por_zona = [], [], {}
    for n in comunes:
        pa, pd = _puntos(fa[n]), _puntos(fd[n])
        cambio = pd - pa
        if cambio > peor:
            z = zona_principal(fd[n]) or "-"
            empeoran.append((cambio, n, pa, pd, z))
            por_zona.setdefault(z, [0, 0])[0] += 1
        elif cambio < -peor:
            z = zona_principal(fa[n]) or "-"
            mejoran.append((cambio, n, pa, pd, z))
            por_zona.setdefault(z, [0, 0])[1] += 1
    empeoran.sort(key=lambda x: (-x[0], x[1]))
    mejoran.sort(key=lambda x: (x[0], x[1]))
    salida.update({"empeoran": empeoran, "mejoran": mejoran, "por_zona": dict(sorted(por_zona.items()))})
    return salida


def tabla(escenas):
    """Las líneas de ``--tabla`` (``escenas``: ``{clave: escena}``, en ese orden)."""
    lineas = ["{:<5} {:<9} {:>7} {:>5} {:>7} {:>6} {:>6} {:>8}  {}".format(
        "cab", "plantilla", "nota", "barr", "limpios", "mal", "rango", "pliegue", "peores (puntos)")]
    total = 0.0
    for k, e in escenas.items():
        b = e.get("barridos") or []
        r = resumen(b)
        rango = sum(1 for f in b if (f.get("rango") or 0.0) > 0.1)
        pl = sum(1 for f in b if (((f.get("mallas") or {}).get("cabeza") or {}).get("pliegues") or {}).get("de_paso", 0))
        peores = sorted(b, key=lambda f: (-_puntos(f), f["nombre"]))[:4]
        lineas.append("{:<5} {:<9} {:>7} {:>5} {:>7} {:>6} {:>6} {:>8}  {}".format(
            corto(k)[:5], str(e.get("plantilla"))[:9], fmt(r["nota"]), len(b), r["limpios"], r["mal"], rango, pl,
            "; ".join("{} {}".format(f["nombre"][:40], fmt(_puntos(f))) for f in peores if _puntos(f))))
        total += r["nota"]
    lineas.append("TOTAL (suma de las notas) {}".format(fmt(total)))
    return lineas


def fmt(v, n=4):
    if v is None:
        return "-"
    if isinstance(v, float):
        return ("{:." + str(n) + "g}").format(v)
    return str(v)


def _lista(args, nombre):
    if nombre not in args:
        return []
    k = args.index(nombre) + 1
    salida = []
    while k < len(args) and not args[k].startswith("--"):
        salida.append(args[k])
        k += 1
    return salida


def _opcion(args, nombre, defecto, tipo=float):
    return tipo(args[args.index(nombre) + 1]) if nombre in args else defecto


def main(argv):
    if "--tabla" in argv:
        print("\n".join(tabla(cargar([a for a in argv if a != "--tabla"]))))
        return 0
    if "--antes" not in argv or "--despues" not in argv:
        print(__doc__)
        return 2
    peor = _opcion(argv, "--peor", PEOR)
    n_filas = _opcion(argv, "--n", 10, int)
    sin = [s for s in _opcion(argv, "--sin", "", str).split(",") if s]
    antes, despues = cargar(_lista(argv, "--antes")), cargar(_lista(argv, "--despues"))
    comunes = [k for k in despues if k in antes]
    solo = sorted(set(antes) ^ set(despues))
    if solo:
        print("Solo en una de las dos tandas:", ", ".join(corto(k) for k in solo))
    total = {"antes": 0.0, "despues": 0.0, "barridos": 0, "empeoran": 0, "mejoran": 0, "limpios_a": 0,
             "limpios_d": 0, "mal_a": 0, "mal_d": 0}
    zonas = {}
    for k in comunes:
        A, B = antes[k], despues[k]
        c = comparar_cabeza(A, B, peor)
        ra, rd = c["antes"], c["despues"]
        print("\n== {}  ({} barridos comunes; plantilla {} → {}; solo antes {}, solo después {})".format(
            corto(k), len(c["comunes"]), A.get("plantilla") or "?", B.get("plantilla") or "?", len(c["solo_antes"]),
            len(c["solo_despues"])))
        for etiqueta, lista in (("solo antes", c["solo_antes"]), ("solo después", c["solo_despues"])):
            if lista:
                print("   {}: {}".format(etiqueta, ", ".join(lista[:20]) + (" …" if len(lista) > 20 else "")))
        print("  {:<22} {:>10} {:>10} {:>9}".format("medida", "antes", "después", "cambio"))
        for campo in ("nota", "suma", "limpios", "mal", "rango"):
            va, vd = ra[campo], rd[campo]
            print("  {:<22} {:>10} {:>10} {:>9}".format(campo, fmt(va), fmt(vd),
                                                        ("+" if vd - va > 0 else "") + fmt(vd - va)))
        print("  empeoran > {}: {} · mejoran > {}: {} · por zona (empeoran/mejoran): {}".format(
            peor, len(c["empeoran"]), peor, len(c["mejoran"]),
            ", ".join("{} {}/{}".format(z, e, m) for z, (e, m) in c["por_zona"].items()) or "-"))
        for titulo, filas in (("empeoran", c["empeoran"]), ("mejoran", c["mejoran"])):
            filas = [f for f in filas if not any(s in f[1] for s in sin)]
            for cambio, nombre, pa, pd, z in filas[:n_filas]:
                print("    {:<8} {:<64} {:>7} → {:<7} ({}{}) [{}]".format(
                    titulo, nombre[:64], fmt(pa), fmt(pd), "+" if cambio > 0 else "", fmt(cambio), z))
        total["antes"] += ra["nota"]
        total["despues"] += rd["nota"]
        total["barridos"] += len(c["comunes"])
        total["empeoran"] += len(c["empeoran"])
        total["mejoran"] += len(c["mejoran"])
        total["limpios_a"] += ra["limpios"]
        total["limpios_d"] += rd["limpios"]
        total["mal_a"] += ra["mal"]
        total["mal_d"] += rd["mal"]
        for z, (e, m) in c["por_zona"].items():
            zonas.setdefault(z, [0, 0])
            zonas[z][0] += e
            zonas[z][1] += m
    if comunes:
        print("\n== TOTAL ({} cabezas, {} barridos comunes; nota = suma de las notas medias)".format(
            len(comunes), total["barridos"]))
        print("  nota {} → {} ({}{})".format(fmt(total["antes"]), fmt(total["despues"]),
                                            "+" if total["despues"] - total["antes"] > 0 else "",
                                            fmt(total["despues"] - total["antes"])))
        print("  limpios {} → {} · con más de {} puntos {} → {}".format(total["limpios_a"], total["limpios_d"], MAL,
                                                                     total["mal_a"], total["mal_d"]))
        print("  empeoran > {}: {} · mejoran > {}: {}".format(peor, total["empeoran"], peor, total["mejoran"]))
        if zonas:
            print("  por zona (empeoran/mejoran): " + ", ".join(
                "{} {}/{}".format(z, e, m) for z, (e, m) in sorted(zonas.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
