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
