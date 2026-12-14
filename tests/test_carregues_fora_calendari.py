"""El calendari no suma l'article 30000, pero els kg reals del camio si."""
from dades.sql import carregues


def test_kg_total_no_exclou_res():
    sql = carregues._kg_carrega_sql(excloure=())
    assert "30000" not in sql
    assert "SUM(l4.Quantity)" in sql


def test_kg_calendari_exclou_el_30000_de_comandes_albarans_i_trasllats():
    sql = carregues._kg_carrega_sql(excloure=carregues._ARTICLES_FORA_CALENDARI)
    for alias in ("l4", "d4", "m4", "x4"):
        assert f"CASE WHEN {alias}.ItemCode IN ('30000') THEN 0 ELSE {alias}.Quantity END" in sql


def test_sql_llista_escapa_cometes():
    assert carregues._sql_llista(("30000", "O'K")) == "'30000','O''K'"


def test_les_carregues_del_magatzem_14_no_surten_al_calendari(monkeypatch):
    vist = {}

    class Conn:
        def execute(self, s, *params):
            vist.setdefault("sql", " ".join(s.split()))
            return type("R", (), {"fetchall": lambda self: [],
                                  "fetchone": lambda self: type("N", (), {"n": 0})()})()

        def close(self):
            pass

    monkeypatch.setattr(carregues, "connectar", Conn)
    carregues.llistar_carregues("2026-12-14", "2026-12-18")
    s = vist["sql"]
    assert "l8.WhsCode IN ('14')" in s
    # La resta de linies nomes poden ser palets, i sense trasllats.
    assert "l9.WhsCode NOT IN ('14')" in s and "FROM OWTQ q9" in s
