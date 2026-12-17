"""Tests de la impressio d'albarans: `/api/albarans` i el proxy
`/albarans/<docentry>/pdf` cap al servei `serveis/crystal-pdf`, sense SAP, sense
PostgreSQL i sense el servei (es mockeja `requests.get`).

La paritat SQL/SL de `llistar_albarans_dates` es comprova amb
`scripts/paritat_backends.py --funcio llistar_albarans_dates`.
"""
import os
import sys
import types
from datetime import date

import pytest
import requests

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

sys.modules.setdefault("motor", types.ModuleType("motor"))
_models = types.ModuleType("models")
class _Estat:
    value = "OK"
_models.Estat = _Estat
sys.modules.setdefault("models", _models)

PDF = b"%PDF-1.7 fals"


class _Resp:
    def __init__(self, status=200, content=PDF, ctype="application/pdf", docnum="26700148"):
        self.status_code = status
        self.content = content
        self.text = content.decode("latin-1")
        self.headers = {"Content-Type": ctype}
        if docnum is not None:
            self.headers["X-DocNum"] = docnum


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("AUTH_ENABLED", "false")
    monkeypatch.setenv("CRYSTAL_PDF_URL", "http://sap:8095/")
    monkeypatch.setenv("CRYSTAL_PDF_TOKEN", "t" * 32)
    import app as app_module
    app_module._rate_buckets.clear()
    auditats = []
    monkeypatch.setattr(app_module.audit, "log",
                        lambda accio, target=None, detall=None: auditats.append((accio, target, detall)))
    with app_module.app.test_client() as c:
        yield c, app_module, auditats


def _mock_get(monkeypatch, app_module, resposta):
    crides = []

    def fals(url, params=None, headers=None, timeout=None):
        crides.append({"url": url, "params": params, "headers": headers, "timeout": timeout})
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    monkeypatch.setattr(app_module.requests, "get", fals)
    return crides


# --- PDF ----------------------------------------------------------------
def test_pdf_ok_passa_token_i_audita(client, monkeypatch):
    c, app_module, auditats = client
    crides = _mock_get(monkeypatch, app_module, _Resp())
    r = c.get("/albarans/148/pdf")
    assert r.status_code == 200
    assert r.data == PDF
    assert r.headers["Content-Type"] == "application/pdf"
    assert r.headers["Content-Disposition"] == 'inline; filename="Albara_26700148.pdf"'
    assert r.headers["Cache-Control"] == "no-store"
    assert crides == [{"url": "http://sap:8095/pdf",
                       "params": {"tipus": "DLN2", "docentry": 148, "layout": "DLN20011"},
                       "headers": {"X-Token": "t" * 32}, "timeout": 60}]
    assert auditats == [("imprimir_albara", "26700148", {"docentry": 148})]


def test_pdf_layout_configurable_i_buit_es_el_de_sap(client, monkeypatch):
    c, app_module, _ = client
    crides = _mock_get(monkeypatch, app_module, _Resp())
    monkeypatch.setenv("CRYSTAL_PDF_LAYOUT", "DLN20012")
    c.get("/albarans/148/pdf")
    monkeypatch.setenv("CRYSTAL_PDF_LAYOUT", "")
    c.get("/albarans/148/pdf")
    assert [x["params"].get("layout") for x in crides] == ["DLN20012", None]


def test_pdf_docnum_estrany_no_entra_a_la_capcalera(client, monkeypatch):
    c, app_module, _ = client
    _mock_get(monkeypatch, app_module, _Resp(docnum='1"; x=y'))
    r = c.get("/albarans/148/pdf")
    assert r.headers["Content-Disposition"] == 'inline; filename="Albara_148.pdf"'


def test_pdf_apagat_sense_url(client, monkeypatch):
    c, app_module, auditats = client
    monkeypatch.setenv("CRYSTAL_PDF_URL", "")
    crides = _mock_get(monkeypatch, app_module, _Resp())
    r = c.get("/albarans/148/pdf")
    assert r.status_code == 404
    assert "no està activada" in r.get_data(as_text=True)
    assert crides == [] and auditats == []


def test_pdf_servei_caigut(client, monkeypatch):
    c, app_module, auditats = client
    _mock_get(monkeypatch, app_module, requests.ConnectionError("refused"))
    r = c.get("/albarans/148/pdf")
    assert r.status_code == 503
    assert r.headers["Content-Type"].startswith("text/plain")
    assert auditats == []


def test_pdf_albara_inexistent(client, monkeypatch):
    c, app_module, auditats = client
    _mock_get(monkeypatch, app_module, _Resp(404, b"no existeix", "text/plain", None))
    r = c.get("/albarans/999999/pdf")
    assert r.status_code == 404
    assert "no existeix" in r.get_data(as_text=True)
    assert auditats == []


@pytest.mark.parametrize("resp", [
    _Resp(500, b"Error generant el PDF: No se pudo conectar", "text/plain", None),
    _Resp(401, b"Token incorrecte", "text/plain", None),
    _Resp(200, b"<html>proxy</html>", "text/html", None),
])
def test_pdf_error_del_servei_no_s_exposa(client, monkeypatch, resp):
    c, app_module, auditats = client
    _mock_get(monkeypatch, app_module, resp)
    r = c.get("/albarans/148/pdf")
    assert r.status_code == 503
    text = r.get_data(as_text=True)
    assert "Avisa administració" in text
    assert "Token" not in text and "conectar" not in text
    assert auditats == []


def test_pdf_docentry_no_numeric_no_arriba_al_servei(client, monkeypatch):
    c, app_module, _ = client
    crides = _mock_get(monkeypatch, app_module, _Resp())
    assert c.get("/albarans/abc/pdf").status_code == 404
    assert crides == []


# --- Diversos albarans en un sol PDF --------------------------------------
def _pdf_real(amplada: int) -> bytes:
    """PDF d'una pàgina en blanc; l'amplada identifica l'albarà."""
    from io import BytesIO
    from pypdf import PdfWriter
    w = PdfWriter()
    w.add_blank_page(width=amplada, height=842)
    b = BytesIO()
    w.write(b)
    return b.getvalue()


def _mock_per_albara(monkeypatch, app_module, respostes):
    """`respostes`: {docentry: _Resp | Exception}."""
    crides = []

    def fals(url, params=None, headers=None, timeout=None):
        crides.append(params["docentry"])
        r = respostes[params["docentry"]]
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(app_module.requests, "get", fals)
    return crides


def test_pdf_diversos_un_sol_pdf_en_ordre(client, monkeypatch):
    from io import BytesIO
    from pypdf import PdfReader
    c, app_module, auditats = client
    crides = _mock_per_albara(monkeypatch, app_module, {
        15: _Resp(content=_pdf_real(300), docnum="26700015"),
        12: _Resp(content=_pdf_real(400), docnum="26700012"),
        18: _Resp(content=_pdf_real(500), docnum="26700018"),
    })
    r = c.get("/albarans/pdf?ids=15,12,18,12")
    assert r.status_code == 200
    assert r.headers["Content-Type"] == "application/pdf"
    assert r.headers["Content-Disposition"].startswith('inline; filename="Albarans_')
    assert r.headers["Content-Disposition"].endswith('_3.pdf"')
    assert r.headers["Cache-Control"] == "no-store"
    pagines = PdfReader(BytesIO(r.data)).pages
    assert [round(float(p.mediabox.width)) for p in pagines] == [300, 400, 500]
    assert sorted(crides) == [12, 15, 18]           # el 12 repetit, un cop
    assert auditats == [("imprimir_albarans", "3 albarans",
                         {"docnums": ["26700015", "26700012", "26700018"],
                          "docentries": [15, 12, 18]})]


def test_pdf_diversos_si_un_falla_diu_quin(client, monkeypatch):
    c, app_module, auditats = client
    _mock_per_albara(monkeypatch, app_module, {
        12: _Resp(content=_pdf_real(400)),
        15: _Resp(404, b"no existeix", "text/plain", None),
    })
    r = c.get("/albarans/pdf?ids=12,15&nums=26700012,26700015")
    assert r.status_code == 503
    text = r.get_data(as_text=True)
    assert "26700015" in text and "26700012" not in text
    assert auditats == []


def test_pdf_diversos_servei_caigut(client, monkeypatch):
    c, app_module, auditats = client
    _mock_get(monkeypatch, app_module, requests.ConnectionError("refused"))
    r = c.get("/albarans/pdf?ids=12,15")
    assert r.status_code == 503
    assert "no respon" in r.get_data(as_text=True)
    assert auditats == []


@pytest.mark.parametrize("qs", ["", "ids=", "ids=12,abc", "ids=12,-x", "ids=12,-0", "ids=0",
                                "ids=" + ",".join(str(i) for i in range(1, 42))])
def test_pdf_diversos_valida(client, monkeypatch, qs):
    c, app_module, _ = client
    crides = _mock_get(monkeypatch, app_module, _Resp())
    assert c.get(f"/albarans/pdf?{qs}").status_code == 400
    assert crides == []


def test_pdf_diversos_40_es_el_maxim(client, monkeypatch):
    c, app_module, _ = client
    _mock_get(monkeypatch, app_module, _Resp(content=_pdf_real(300)))
    r = c.get("/albarans/pdf?ids=" + ",".join(str(i) for i in range(1, 41)))
    assert r.status_code == 200


def test_pdf_diversos_apagat(client, monkeypatch):
    c, app_module, _ = client
    monkeypatch.setenv("CRYSTAL_PDF_URL", "")
    crides = _mock_get(monkeypatch, app_module, _Resp())
    assert c.get("/albarans/pdf?ids=12").status_code == 404
    assert crides == []


# --- Llista ---------------------------------------------------------------
def test_api_albarans(client, monkeypatch):
    c, app_module, _ = client
    rebut = []
    monkeypatch.setenv("ALBARANS_SGA_USUARIS", "23, 22")
    monkeypatch.setattr(app_module, "llistar_albarans_dates",
                        lambda d, f, u: rebut.append((d, f, u)) or [{"docentry": 148}])
    r = c.get("/api/albarans?desde=2026-11-01&fins=2026-11-09")
    assert r.status_code == 200
    assert r.get_json() == {"albarans": [{"docentry": 148, "cancelable": False}],
                            "pdf": True, "cancelar": False, "tots": False}
    assert rebut == [(date(2026, 11, 1), date(2026, 11, 9), [22, 23])]


@pytest.mark.parametrize("qs", ["", "desde=2026-11-01", "fins=2026-11-01",
                                "desde=2026-11-09&fins=2026-11-01",
                                "desde=2026-13-01&fins=2026-13-02",
                                "desde=2026-10-01&fins=2026-11-09",
                                "carregues=98"])
def test_api_albarans_valida(client, monkeypatch, qs):
    c, app_module, _ = client
    monkeypatch.setattr(app_module, "llistar_albarans_dates",
                        lambda *a: pytest.fail("no s'havia de consultar SAP"))
    assert c.get(f"/api/albarans?{qs}").status_code == 400


def test_api_albarans_31_dies_es_el_maxim(client, monkeypatch):
    c, app_module, _ = client
    monkeypatch.setattr(app_module, "llistar_albarans_dates", lambda *a: [])
    # Tots dos dies inclosos: de l'1 al 31 d'octubre son 31 dies.
    assert c.get("/api/albarans?desde=2026-10-01&fins=2026-10-31").status_code == 200
    assert c.get("/api/albarans?desde=2026-10-01&fins=2026-11-01").status_code == 400


def test_preparacio_ja_no_ensenya_albarans(client, monkeypatch):
    c, app_module, _ = client
    monkeypatch.setattr(app_module.agrupacions_store, "obtenir", lambda _id: {"nom": "A"})
    html = c.get("/magatzem/x").data
    assert b"mag-albarans" not in html and b"Albarans de SAP" not in html


def test_pantalla_gestio_albarans(client):
    c, _, _ = client
    r = c.get("/albarans")
    assert r.status_code == 200
    assert b"js/albarans.js" in r.data and b"js/dialogs.js" in r.data


# --- Rols -----------------------------------------------------------------
@pytest.fixture
def amb_rol(client, monkeypatch):
    c, app_module, _ = client
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setattr(app_module, "llistar_albarans_dates", lambda *a: [])
    monkeypatch.setattr(app_module.auth, "veu_tots_albarans", lambda _id: False)
    _mock_get(monkeypatch, app_module, _Resp())

    def entra(rol):
        with c.session_transaction() as sess:
            sess.update(user_id=1, user_name="Prova", user_username="prova@pytest.local", user_rol=rol)
        return c
    return entra


@pytest.mark.parametrize("url", ["/albarans", "/api/albarans?desde=2026-11-09&fins=2026-11-09",
                                 "/albarans/148/pdf", "/albarans/pdf?ids=148"])
def test_magatzem_no_hi_te_acces(amb_rol, url):
    assert amb_rol("magatzem").get(url).status_code == 403


@pytest.mark.parametrize("rol", ["admin", "oficina"])
def test_oficina_i_admin_hi_tenen_acces(amb_rol, rol):
    c = amb_rol(rol)
    r = c.get("/albarans")
    assert r.status_code == 200
    assert b'href="/albarans"' in r.data  # entrada del menu
    assert c.get("/api/albarans?desde=2026-11-09&fins=2026-11-09").status_code == 200
    assert c.get("/albarans/148/pdf").status_code == 200


# --- Permis 'tots_albarans' (Administracio d'usuaris) ------------------------
# Tots els albarans amb carrega, de qualsevol usuari de SAP; nomes es poden
# cancel·lar els de l'SGA.
@pytest.mark.parametrize("rol", ["admin", "oficina"])
def test_tots_albarans_sense_filtre_d_usuari(amb_rol, monkeypatch, rol):
    c = amb_rol(rol)
    import app as app_module
    rebut = []
    monkeypatch.setenv("ALBARANS_SGA_USUARIS", "22,23")
    monkeypatch.setenv("CANCELAR_ALBARANS", "true")
    monkeypatch.setattr(app_module.auth, "veu_tots_albarans", lambda _id: True)
    monkeypatch.setattr(app_module, "llistar_albarans_dates", lambda d, f, u: rebut.append(u) or [
        {"docentry": 1, "usuari": 22, "obert": True, "cancelat": False},
        {"docentry": 2, "usuari": 5, "obert": True, "cancelat": False}])
    j = c.get("/api/albarans?desde=2026-11-09&fins=2026-11-09").get_json()
    assert rebut == [None]
    assert j["tots"] is True
    assert {a["docentry"]: a["cancelable"] for a in j["albarans"]} == {1: True, 2: False}


def test_sense_tots_albarans_nomes_els_de_l_sga(amb_rol, monkeypatch):
    c = amb_rol("oficina")
    import app as app_module
    rebut = []
    monkeypatch.setenv("ALBARANS_SGA_USUARIS", "22,23")
    monkeypatch.setattr(app_module, "llistar_albarans_dates", lambda d, f, u: rebut.append(u) or [])
    j = c.get("/api/albarans?desde=2026-11-09&fins=2026-11-09").get_json()
    assert rebut == [[22, 23]] and j["tots"] is False


def test_tots_albarans_si_pg_falla_nomes_els_de_l_sga(amb_rol, monkeypatch):
    c = amb_rol("oficina")
    import app as app_module
    rebut = []

    def peta(_id):
        raise RuntimeError("PG caigut")
    monkeypatch.setenv("ALBARANS_SGA_USUARIS", "22,23")
    monkeypatch.setattr(app_module.auth, "veu_tots_albarans", peta)
    monkeypatch.setattr(app_module, "llistar_albarans_dates", lambda d, f, u: rebut.append(u) or [])
    assert c.get("/api/albarans?desde=2026-11-09&fins=2026-11-09").status_code == 200
    assert rebut == [[22, 23]]


def test_menu_magatzem_sense_gestio_albarans(amb_rol):
    html = amb_rol("magatzem").get("/magatzem/pendents").data
    assert "Preparació de comanda" in html.decode()
    assert b'href="/albarans"' not in html


def test_menu_amaga_gestio_albarans_sense_cap_funcio(amb_rol, monkeypatch):
    monkeypatch.setenv("CRYSTAL_PDF_URL", "")
    monkeypatch.setenv("CANCELAR_ALBARANS", "")
    html = amb_rol("oficina").get("/magatzem").data
    assert b'href="/albarans"' not in html


# --- Rol 'granel' -----------------------------------------------------------
# Nomes "Gestió d'albarans", amb els albarans de granel amb transport propi
# (els faci qui els faci); pot imprimir-los pero no cancel·lar-ne cap.
GRANEL = [{"docentry": 46, "docnum": 26700046, "data": "2026-11-23", "carrega": None,
           "cli_codi": "C1", "cli_nom": "TURRIS PANEM", "usuari": 1, "obert": True,
           "cancelat": False}]


@pytest.fixture
def granel(amb_rol, monkeypatch):
    c = amb_rol("granel")
    import app as app_module
    crides = {"llista": [], "permesos": []}

    def llista(desde, fins):
        crides["llista"].append((desde, fins))
        return [dict(a) for a in GRANEL]

    def permesos(ids):
        crides["permesos"].append(list(ids))
        return {a["docentry"] for a in GRANEL} & set(ids)

    monkeypatch.setattr(app_module, "llistar_albarans_granel_dates", llista)
    monkeypatch.setattr(app_module, "albarans_granel_propi", permesos)
    monkeypatch.setattr(app_module, "llistar_albarans_dates",
                        lambda *a: pytest.fail("el rol granel no ha de veure els de l'SGA"))
    monkeypatch.setenv("CANCELAR_ALBARANS", "true")
    return c, crides


def test_granel_inici_va_a_albarans(granel):
    c, _ = granel
    r = c.get("/")
    assert r.status_code == 302 and r.headers["Location"].endswith("/albarans")


def test_granel_nomes_veu_gestio_albarans(granel):
    c, _ = granel
    html = c.get("/albarans").data.decode()
    assert 'href="/albarans"' in html
    for altra in ('href="/"', 'href="/magatzem"', 'href="/magatzem/pendents"',
                  'href="/calendari"', 'href="/ajuda"'):
        assert altra not in html, altra
    assert "granel amb transport propi" in html
    assert "cancel·lació d'albarans no està activada" not in html


def test_granel_llista_els_de_granel_sense_cancel(granel):
    c, crides = granel
    j = c.get("/api/albarans?desde=2026-11-23&fins=2026-11-23").get_json()
    assert crides["llista"] == [(date(2026, 11, 23), date(2026, 11, 23))]
    assert [a["docnum"] for a in j["albarans"]] == [26700046]
    assert j["cancelar"] is False and j["granel"] is True
    assert all(a["cancelable"] is False for a in j["albarans"])


def test_granel_no_pot_cancel_lar(granel):
    c, _ = granel
    import app as app_module
    app_module.app.config["CSRF_ENABLED"] = False
    try:
        r = c.post("/api/albarans/46/cancelar", json={"codi": "1", "motiu": "prova granel"})
    finally:
        app_module.app.config["CSRF_ENABLED"] = True
    assert r.status_code == 403


def test_granel_imprimeix_un_de_granel(granel):
    c, _ = granel
    r = c.get("/albarans/46/pdf")
    assert r.status_code == 200 and r.data == PDF


def test_granel_no_imprimeix_un_que_no_es_de_granel(granel):
    c, crides = granel
    r = c.get("/albarans/148/pdf")
    assert r.status_code == 403
    assert "granel" in r.data.decode()
    assert crides["permesos"] == [[148]]


def test_granel_pdf_conjunt_tot_o_res(granel, monkeypatch):
    c, _ = granel
    import app as app_module
    _mock_get(monkeypatch, app_module, _Resp(content=_pdf_real(100)))
    assert c.get("/albarans/pdf?ids=46").status_code == 200
    assert c.get("/albarans/pdf?ids=46,148").status_code == 403


@pytest.mark.parametrize("url", ["/magatzem", "/magatzem/pendents", "/api/agrupacions"])
def test_granel_sense_acces_a_la_resta(granel, url):
    c, _ = granel
    assert c.get(url).status_code == 403


def test_oficina_no_passa_pel_filtre_granel(amb_rol, monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "albarans_granel_propi",
                        lambda ids: pytest.fail("oficina no s'ha de filtrar per granel"))
    assert amb_rol("oficina").get("/albarans/148/pdf").status_code == 200


# --- Trasllats d'estoc (DocEntry negatiu) -----------------------------------
def test_pdf_trasllat_demana_wtr1_amb_el_docentry_positiu(client, monkeypatch):
    c, app_module, auditats = client
    from io import BytesIO
    from pypdf import PdfReader
    crides = _mock_get(monkeypatch, app_module, _Resp(content=_pdf_real(300), docnum="26020001"))
    r = c.get("/albarans/-1/pdf")
    assert r.status_code == 200
    assert r.headers["Content-Disposition"] == 'inline; filename="Trasllat_26020001.pdf"'
    assert crides[0]["params"] == {"tipus": "WTR1", "docentry": 1}
    # El layout de SAP en treu una: l'app en fa 3 (a Salzadella o Mallorca).
    assert len(PdfReader(BytesIO(r.data)).pages) == 3


def test_pdf_copies_trasllat_configurables(client, monkeypatch):
    from io import BytesIO
    from pypdf import PdfReader
    c, app_module, _ = client
    _mock_get(monkeypatch, app_module, _Resp(content=_pdf_real(300)))
    monkeypatch.setenv("CRYSTAL_PDF_COPIES_TRASLLAT", "1")
    assert len(PdfReader(BytesIO(c.get("/albarans/-1/pdf").data)).pages) == 1
    # Els albarans no es tripliquen: les seves copies les fa el layout de SAP.
    monkeypatch.delenv("CRYSTAL_PDF_COPIES_TRASLLAT")
    assert len(PdfReader(BytesIO(c.get("/albarans/148/pdf").data)).pages) == 1


def test_pdf_conjunt_barreja_albarans_i_trasllats(client, monkeypatch):
    c, app_module, _ = client
    vist = []

    def fals(url, params=None, headers=None, timeout=None):
        vist.append((params["tipus"], params["docentry"]))
        return _Resp(content=_pdf_real(300 + len(vist)))

    monkeypatch.setattr(app_module.requests, "get", fals)
    r = c.get("/albarans/pdf?ids=148,-1")
    assert r.status_code == 200
    assert sorted(vist) == [("DLN2", 148), ("WTR1", 1)]
