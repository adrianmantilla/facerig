#!/bin/bash
# La puerta antes de instalar FaceRig en el Maya de Adrián.
#
#   bash herramientas/antes_de_instalar.sh            # solo comprueba
#   bash herramientas/antes_de_instalar.sh --instalar # comprueba y, si TODO sale bien, instala
#
# Pasa, en este orden, y para en el primer fallo:
#   1. el clon está limpio y subido (se prueba exactamente lo que se va a instalar);
#   2. las pruebas unitarias (incluido el sabotaje de la ventana);
#   3. la prueba de pistas en Maya (prueba_pistas.py);
#   4. los pasos del animador con el editor de verdad sobre copias de escenas reales (prueba_flujos.py).
# Con --instalar: `git pull --ff-only` en el clon que carga Maya y comprueba que quedó en el mismo commit.
# Deja el informe en $INFORMES/<fecha>_<commit>.txt.
#
# Lo que NO cubre: un Maya con ventana (espacios de trabajo, reproducir con Cached Playback de verdad, el ratón
# real). Eso lo confirma Adrián en su Maya.

set -u
CLON="$(cd "$(dirname "$0")/.." && pwd)"
MAYAPY="${MAYAPY:-/Applications/Autodesk/maya2027/Maya.app/Contents/bin/mayapy}"
INSTALADO="${INSTALADO:-$HOME/Documents/DEV/facerig_git}"
CARAS="${CARAS:-$HOME/Documents/3d_MODELS/CARAPLUGIN}"
INFORMES="${INFORMES:-$CARAS/pruebas_mejoras/puerta}"
ESCENAS=(
  "$CARAS/CABEZA_ABUELO/demo_v001.ma"
  "$CARAS/pruebas_mejoras/integracion/nariz/sugerida/nuevas/CHICO_REALISTA_facerig.mb"
  "$CARAS/pruebas_mejoras/integracion/nariz/sugerida/nuevas/CHICA_CARTOON_TEXTURIZADA_OJOS_B_facerig.mb"
)
INSTALAR=0
[ "${1:-}" = "--instalar" ] && INSTALAR=1

cd "$CLON" || exit 2
COMMIT="$(git rev-parse --short HEAD)"
mkdir -p "$INFORMES"
INFORME="$INFORMES/$(date +%Y%m%d_%H%M%S)_$COMMIT.txt"
: > "$INFORME"

decir() { echo "$*" | tee -a "$INFORME"; }
fallo() { decir "PUERTA CERRADA: $*"; decir "No se instala nada. Informe: $INFORME"; exit 1; }

decir "Puerta de FaceRig · commit $COMMIT · $(date '+%Y-%m-%d %H:%M')"

# 1. limpio y subido
if [ -n "$(git status --porcelain -- scripts tests herramientas)" ]; then
  fallo "hay cambios sin hacer commit en el clon (se probaría algo distinto de lo que se instala)"
fi
RAMA="$(git rev-parse --abbrev-ref HEAD)"
git fetch -q origin "$RAMA" 2>/dev/null
if [ "$(git rev-parse HEAD)" != "$(git rev-parse "origin/$RAMA" 2>/dev/null)" ]; then
  fallo "el commit $COMMIT no está subido a origin/$RAMA"
fi
decir "1. clon limpio y subido: ok"

# 2. pruebas unitarias
SALIDA="$(cd tests && PYTHONPATH=../scripts:.:../herramientas QT_QPA_PLATFORM=offscreen \
  "$MAYAPY" -m unittest discover -p 'test_*.py' 2>&1)"
echo "$SALIDA" >> "$INFORME"
echo "$SALIDA" | grep -E "^(FAIL|ERROR):" | head -10
echo "$SALIDA" | tail -1 | grep -q "^OK" || fallo "pruebas unitarias: $(echo "$SALIDA" | grep -E '^Ran|^FAILED' | tr '\n' ' ')"
decir "2. pruebas unitarias: $(echo "$SALIDA" | grep -E '^Ran' ) OK"

# 3. pistas en Maya
SALIDA="$("$MAYAPY" -u herramientas/prueba_pistas.py "${ESCENAS[1]}" 2>&1)"
echo "$SALIDA" >> "$INFORME"
echo "$SALIDA" | grep -q "RESULTADO: OK" || fallo "prueba de pistas en Maya: $(echo "$SALIDA" | grep -E 'MAL|RESULTADO|Error' | head -5)"
decir "3. pistas en Maya: OK"

# 4. pasos del animador con escenas reales
EXISTEN=()
for e in "${ESCENAS[@]}"; do [ -f "$e" ] && EXISTEN+=("$e") || decir "   (falta la escena $e: no se prueba)"; done
[ ${#EXISTEN[@]} -ge 2 ] || fallo "hacen falta al menos dos escenas con rig para probar el cambio de escena"
SALIDA="$("$MAYAPY" -u herramientas/prueba_flujos.py "${EXISTEN[@]}" 2>&1)"
echo "$SALIDA" >> "$INFORME"
echo "$SALIDA" | grep -E "^==|  MAL" | tee -a /dev/null
echo "$SALIDA" | grep -q "RESULTADO: OK" || fallo "pasos del animador: $(echo "$SALIDA" | grep -E 'MAL' | head -8 | tr '\n' ';')"
decir "4. pasos del animador en ${#EXISTEN[@]} escenas: OK ($(echo "$SALIDA" | grep -c '  ok') comprobaciones)"

if [ $INSTALAR -eq 0 ]; then
  decir "PUERTA ABIERTA: todo bien. (Sin --instalar no se ha instalado.) Informe: $INFORME"
  exit 0
fi

# instalar
cd "$INSTALADO" || fallo "no encuentro el clon que carga Maya: $INSTALADO"
[ -z "$(git status --porcelain)" ] || fallo "el clon que carga Maya tiene cambios a mano: no lo toco"
git pull -q --ff-only || fallo "git pull en $INSTALADO no pudo avanzar"
[ "$(git rev-parse --short HEAD)" = "$COMMIT" ] || fallo "tras instalar, $INSTALADO está en $(git rev-parse --short HEAD), no en $COMMIT"
decir "PUERTA ABIERTA: instalado $COMMIT en $INSTALADO. Reinicia Maya para cargarlo. Informe: $INFORME"
