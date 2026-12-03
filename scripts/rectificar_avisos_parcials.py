"""Envia la rectificacio dels avisos d'albara parcial que ja no ho son: l'albara
avisat s'ha cancel·lat i se n'ha fet un de complet per a les mateixes comandes.

Us:
    python scripts/rectificar_avisos_parcials.py            # avisos dels ultims 7 dies
    python scripts/rectificar_avisos_parcials.py --dies 2

Al servidor va amb un timer de systemd cada 2 minuts. Vegeu avisos_parcials.py.
"""
import argparse
import logging
import os
import sys

# `import app` primer: carrega el .env (i les credencials MAIL_*) i posa
# PREPARACIO_PATH al sys.path.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
import app  # noqa: F401,E402

import avisos_parcials  # noqa: E402

log = logging.getLogger("agrupacio")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--dies", type=int, default=7,
                   help="Avisos enviats fa menys d'aquests dies (per defecte 7).")
    args = p.parse_args()
    try:
        r = avisos_parcials.rectifica_pendents(args.dies)
    except Exception as e:
        log.exception("rectificacio dels avisos d'albara parcial fallida")
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(f"OK - {r['revisats']} avisos revisats, {r['rectificats']} rectificats")
    return 0


if __name__ == "__main__":
    sys.exit(main())
