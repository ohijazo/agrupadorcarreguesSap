"""Facana de les consultes de carregues contra SAP B1.

La implementacio real viu a `dades/`: `dades/sql/carregues.py` (SQL Server
directe, la de sempre) i `dades/sl/carregues.py` (Service Layer, en migracio).
Aquest modul manté la mateixa superficie d'import que tenia abans, aixi que
`app.py` i `agregador.py` no s'han de tocar per commutar de backend.

Quin backend s'usa el decideix `dades/backend.py` a partir del .env. Vegeu-hi
la documentacio de les variables `SAP_BACKEND*`.
"""
from __future__ import annotations

import logging
import os
import sys
import time

# --- Carrega .env local -------------------------------------------------
# Es manté aqui (i no nomes a app.py) perque hi ha scripts que importen
# aquest modul directament. Els submoduls de dades/ confien que l'entorn
# ja estigui carregat quan s'importen.
_env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(_env_path):
    with open(_env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())

# La capa de lectura del Service Layer i el commutador viuen a l'app germana
# (una sola copia del codi de sessio, compartida per les dues apps). Inserim el
# seu path aqui i no nomes a app.py perque hi ha scripts i tests que importen
# aquest modul directament.
# Append, no insert(0): els moduls LOCALS han de guanyar. Amb insert(0), el
# directori `tests/` de l'app germana tapava el nostre i pytest carregava el
# seu conftest. Es la mateixa convencio que ja segueix el _bootstrap d'alla.
_PREP = os.environ.get("PREPARACIO_PATH", "")
if _PREP and os.path.isdir(_PREP) and _PREP not in sys.path:
    sys.path.append(_PREP)

from dades import backend as _b  # noqa: E402

_log = logging.getLogger(__name__)
from dades import pistolejat as _pistolejat  # noqa: E402
from dades.sql import carregues as _sql  # noqa: E402
from dades.sql import albarans as _sql_alb  # noqa: E402
from dades.sql import etiquetes as _sql_etq  # noqa: E402
from dades.sql import pistolejat as _sql_pist  # noqa: E402

# Implementacio Service Layer: encara no existeix cap funcio migrada. A mesura
# que es migrin, aqui s'anira important `dades.sl.carregues` i es passara al
# `despatxa` corresponent. Mentre val None, `despatxa` usa SQL sempre.
try:  # pragma: no cover
    from dades.sl import carregues as _sl  # type: ignore
except ImportError:  # pragma: no cover
    _sl = None  # type: ignore
try:  # pragma: no cover
    from dades.sl import pistolejat as _sl_pist  # type: ignore
except ImportError:  # pragma: no cover
    _sl_pist = None  # type: ignore
try:  # pragma: no cover
    from dades.sl import albarans as _sl_alb  # type: ignore
except ImportError:  # pragma: no cover
    _sl_alb = None  # type: ignore
try:  # pragma: no cover
    from dades.sl import etiquetes as _sl_etq  # type: ignore
except ImportError:  # pragma: no cover
    _sl_etq = None  # type: ignore

# Noms de les funcions de dades, per a /health i per al comptador de fallbacks.
FUNCIONS = [
    "llistar_carregues",
    "llistar_estats_carregues",
    "llistar_transportistes",
    "cercar_articles",
    "obtenir_descrip_articles",
    "obtenir_comandes_carrega",
    "resum_carrega",
    "obtenir_dades_pistolejat",
    "llistar_albarans_carregues",
    "llistar_albarans_dates",
    "obtenir_adreces_comandes",
]


def _impl_sl(nom: str):
    return getattr(_sl, nom, None) if _sl is not None else None


# `connectar` NO passa pel commutador: es la connexio a SQL Server i la
# necessiten /health i els scripts de diagnostic, independentment del backend.
# Tambe la necessita el motor d'embalatges de l'app germana, que seguira
# llegint per SQL fins que es migri (vegeu el pla de migracio).
connectar = _sql.connectar


def llistar_carregues(*args, **kwargs):
    return _b.despatxa("llistar_carregues", _sql.llistar_carregues,
                       _impl_sl("llistar_carregues"), *args, **kwargs)


def llistar_estats_carregues(*args, **kwargs):
    return _b.despatxa("llistar_estats_carregues", _sql.llistar_estats_carregues,
                       _impl_sl("llistar_estats_carregues"), *args, **kwargs)


def llistar_transportistes(*args, **kwargs):
    return _b.despatxa("llistar_transportistes", _sql.llistar_transportistes,
                       _impl_sl("llistar_transportistes"), *args, **kwargs)


def cercar_articles(*args, **kwargs):
    return _b.despatxa("cercar_articles", _sql.cercar_articles,
                       _impl_sl("cercar_articles"), *args, **kwargs)


def obtenir_descrip_articles(*args, **kwargs):
    return _b.despatxa("obtenir_descrip_articles", _sql.obtenir_descrip_articles,
                       _impl_sl("obtenir_descrip_articles"), *args, **kwargs)


def obtenir_comandes_carrega(*args, **kwargs):
    return _b.despatxa("obtenir_comandes_carrega", _sql.obtenir_comandes_carrega,
                       _impl_sl("obtenir_comandes_carrega"), *args, **kwargs)


# Trasllats d'una carrega per al motor d'embalatges: nomes SQL, com el motor.
def obtenir_trasllats_carrega(*args, **kwargs):
    return _b.despatxa("obtenir_trasllats_carrega", _sql.obtenir_trasllats_carrega,
                       None, *args, **kwargs)


def resum_carrega(*args, **kwargs):
    return _b.despatxa("resum_carrega", _sql.resum_carrega,
                       _impl_sl("resum_carrega"), *args, **kwargs)


def obtenir_dades_pistolejat(*args, **kwargs):
    return _b.despatxa("obtenir_dades_pistolejat", _sql_pist.obtenir_dades_pistolejat,
                       getattr(_sl_pist, "obtenir_dades_pistolejat", None), *args, **kwargs)


def llistar_albarans_carregues(*args, **kwargs):
    return _b.despatxa("llistar_albarans_carregues", _sql_alb.llistar_albarans_carregues,
                       getattr(_sl_alb, "llistar_albarans_carregues", None), *args, **kwargs)


def obtenir_adreces_comandes(*args, **kwargs):
    return _b.despatxa("obtenir_adreces_comandes", _sql_etq.obtenir_adreces_comandes,
                       getattr(_sl_etq, "obtenir_adreces_comandes", None), *args, **kwargs)


def obtenir_adreces_trasllats(*args, **kwargs):
    return _b.despatxa("obtenir_adreces_trasllats", _sql_etq.obtenir_adreces_trasllats,
                       None, *args, **kwargs)


def llistar_albarans_dates(*args, **kwargs):
    return _b.despatxa("llistar_albarans_dates", _sql_alb.llistar_albarans_dates,
                       getattr(_sl_alb, "llistar_albarans_dates", None), *args, **kwargs)


# Rol 'granel': nomes SQL (no hi ha implementacio SL; el commutador usa SQL).
def llistar_albarans_granel_dates(*args, **kwargs):
    return _b.despatxa("llistar_albarans_granel_dates", _sql_alb.llistar_albarans_granel_dates,
                       None, *args, **kwargs)


# Nomes SQL: l'avis per correu d'un albara parcial.
def parcial_albara(*args, **kwargs):
    return _b.despatxa("parcial_albara", _sql_alb.parcial_albara,
                       None, *args, **kwargs)


def albarans_posteriors(*args, **kwargs):
    return _b.despatxa("albarans_posteriors", _sql_alb.albarans_posteriors,
                       None, *args, **kwargs)


def albarans_granel_propi(*args, **kwargs):
    return _b.despatxa("albarans_granel_propi", _sql_alb.albarans_granel_propi,
                       None, *args, **kwargs)


def llistar_pendents_pistolejar(desde: str, fins: str, nomes_pendents: bool = True) -> dict:
    """Articles pendents de pistolejar de les carregues que surten entre
    `desde` i `fins`. No es una funcio de dades mes, sino la composicio de dues
    que ja passen pel commutador (capcaleres i linies); el calcul es a
    `dades/pistolejat.py`."""
    t0 = time.monotonic()
    # Nomes capcaleres: els 4 camps derivats no calen aqui i al SQL son 4
    # subconsultes per carrega.
    carregues = llistar_carregues(desde, fins, limit=1000, derivats=False)["items"]
    t1 = time.monotonic()
    ids = [int(c["car_numero"]) for c in carregues if str(c.get("car_numero", "")).isdigit()]
    dades = obtenir_dades_pistolejat(ids, amb_lots=True)
    t2 = time.monotonic()
    r = _pistolejat.construir(carregues, dades, nomes_pendents)
    _log.info("pendents: %d carregues · capcaleres %d ms · pistolejat %d ms · calcul %d ms",
              len(ids), (t1 - t0) * 1000, (t2 - t1) * 1000, (time.monotonic() - t2) * 1000)
    return r


def progres_carregues(ids: list[int]) -> dict[int, dict]:
    """% pistolejat de cada carrega sencera (DocEntry), agrupada o no. Per a
    la pagina principal; vegeu `dades.pistolejat.progres_per_carrega`."""
    if not ids:
        return {}
    # Amb els trasllats: tambe es pistolegen i compten per a la carrega.
    return _pistolejat.progres_per_carrega(
        obtenir_dades_pistolejat(ids, incloure_tancades=True, amb_trasllats=True))


def progres_articles_carrega(docentry: int) -> dict[str, dict]:
    """Pistolejat de cada article de cada comanda d'una carrega (DocEntry),
    per al detall del calendari; vegeu `dades.pistolejat.progres_per_article`."""
    return _pistolejat.progres_per_article(
        obtenir_dades_pistolejat([docentry], incloure_tancades=True, amb_trasllats=True,
                                 amb_servits=True))
