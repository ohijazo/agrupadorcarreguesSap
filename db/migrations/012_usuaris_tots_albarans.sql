-- Permis per usuari a Gestio d'albarans: amb `tots_albarans` veu tots els
-- albarans amb carrega, els faci qui els faci a SAP, i no nomes els de l'SGA
-- (ALBARANS_SGA_USUARIS). Es marca des d'Administracio d'usuaris.
-- Idempotent (IF NOT EXISTS): es pot aplicar sense risc sobre una BD ja migrada.

ALTER TABLE usuaris
    ADD COLUMN IF NOT EXISTS tots_albarans BOOLEAN NOT NULL DEFAULT FALSE;
