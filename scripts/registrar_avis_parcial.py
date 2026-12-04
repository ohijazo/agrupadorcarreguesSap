"""Registra a `albarans_notificats` un avis d'albara parcial que ja s'ha enviat
pero no s'ha pogut desar (el correu ha sortit i l'INSERT ha fallat). No envia
cap correu.

Us:
    python scripts/registrar_avis_parcial.py <docentry> "<enviat_per>"

El DocEntry es el de la llista d'albarans (negatiu per als trasllats); surt al
log: "POST /api/albarans/<docentry>/notifica-parcial".
"""
import os
import sys

# `import app` primer: carrega el .env i posa PREPARACIO_PATH al sys.path.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
import app  # noqa: E402

import db  # noqa: E402
import notificacions  # noqa: E402


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    docentry, enviat_per = int(sys.argv[1]), sys.argv[2]
    a = app.parcial_albara(docentry)
    if a is None:
        print(f"ERROR: l'albara {docentry} no existeix a SAP", file=sys.stderr)
        return 1
    comandes = sorted({f["comanda"] for f in a["falta"] if f.get("comanda")})
    n = db.execute(
        "INSERT INTO albarans_notificats (docentry, docnum, enviat_per, destinatari, comandes) "
        "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (docentry) DO NOTHING",
        (docentry, a["docnum"], enviat_per, notificacions.destinatari_parcial(), comandes))
    print(f"OK - albara {a['docnum']} (DocEntry {docentry}), comandes {comandes}: "
          f"{'registrat' if n else 'ja hi era'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
