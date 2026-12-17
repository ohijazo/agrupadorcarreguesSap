"""Genera el manual d'operació de l'Agrupador de Càrregues (variant SAP) per a
Sistemes: com funciona, com s'engega i què cal fer si hi ha algun problema
mentre l'Oscar no hi és.

Ús:
    python scripts/generar_pdf_manual_sistemes.py

Sortida:
    docs/Manual_Operacio_AgrupacioCarreguesSAP_Sistemes.pdf

Reutilitza l'estil de `generar_pdf_desplegament.py`. Mateixa limitació: les
fonts base de fpdf2 són latin-1, així que res de fletxes, guions llargs ni
cometes tipogràfiques. Les línies de codi han de tenir menys de ~95 caràcters
perquè `code_block` no les parteix, i les cel·les de `table` tampoc es parteixen.
Cap secret: només els noms de les variables.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generar_pdf_desplegament import GuiaPDF, GITHUB_REPO, _commit_actual  # noqa: E402

TITOL = "Manual d'operació - Agrupador de Càrregues SAP"
APP_DIR = "/var/www/agrupacio-carregues-sap"
SVC = "agrupacio-carregues-sap"
URL = "http://agrupacions-sap.agrienergia.local"
WEB_HOST = "ae01farwebsrv.agrienergia.local (192.168.11.244)"
SAP_HOST = "AE01SAPSQL.Agrienergia.local (192.168.11.238)"
PG_DB = "agrupaciocarregues_sap"
PG_USER = "app_agrupacions_sap"

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(_ROOT, "docs", "Manual_Operacio_AgrupacioCarreguesSAP_Sistemes.pdf")


class Pdf(GuiaPDF):
    def header(self):
        if self.page_no() > 1:
            self.set_font("Helvetica", "I", 8)
            self.set_text_color(150, 150, 150)
            self.cell(0, 8, TITOL, align="C")
            self.ln(10)


def problema(pdf, titol, passos):
    pdf.sub_title(titol)
    pdf.bullets(passos)


def generate():
    commit = _commit_actual()
    pdf = Pdf()
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()

    # ---------------- Portada ----------------
    pdf.ln(18)
    pdf.set_font("Helvetica", "B", 22)
    pdf.set_text_color(26, 32, 44)
    pdf.multi_cell(0, 10, "Manual d'operació", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 15)
    pdf.set_text_color(74, 85, 104)
    pdf.multi_cell(0, 8, "Agrupador de Càrregues (variant SAP B1)\nCom funciona, com s'engega "
                   "i què fer si hi ha un problema", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)
    pdf.set_draw_color(43, 108, 176)
    pdf.set_line_width(0.8)
    pdf.line(60, pdf.get_y(), 150, pdf.get_y())
    pdf.set_line_width(0.2)
    pdf.ln(10)

    pdf.table(
        ["Camp", "Valor"],
        [
            ["Destinatari", "Departament de Sistemes"],
            ["Autor", "Oscar Hijazo (ohijazo@agrienergia.com)"],
            ["Adreça de l'aplicació", URL],
            ["Servidor web", WEB_HOST],
            ["Carpeta", APP_DIR],
            ["Servei systemd", SVC],
            ["Servidor de SAP", SAP_HOST],
            ["Versió desplegada", f"branca main, commit {commit}"],
            ["Codi font", GITHUB_REPO],
        ],
        [55, 135],
    )
    pdf.ln(2)
    pdf.info_box(
        "PER A QUI ÉS AQUEST DOCUMENT: per a Sistemes, mentre l'Oscar és de vacances. Explica "
        "com està muntada l'aplicació, com s'engega i s'atura, com es comprova si va bé i què "
        "cal fer davant de cada problema conegut.",
        "info",
    )
    pdf.info_box(
        "A QUI S'AVISA: si el problema és de SAP (SQL Server, Service Layer, SGA, dades de "
        "comandes o albarans), a SEIDOR. Si és de la mateixa aplicació i aquest manual no ho "
        "resol, no hi ha suport: es deixa com està (o amb la funció afectada apagada, secció 6) "
        "fins que torni l'Oscar. NO feu canvis de codi ni desplegaments.",
        "danger",
    )

    # ---------------- 1. Que es ----------------
    pdf.add_page()
    pdf.section_title(1, "Què és l'aplicació")
    pdf.body_text(
        "És una aplicació web interna (Python/Flask) que fa servir l'oficina i el magatzem de "
        "la farinera per agrupar les ordres de càrrega de SAP, calcular els embalatges, seguir "
        "la preparació (pistolejat de l'SGA) i gestionar els albarans. Llegeix les dades de "
        "SAP i guarda les seves pròpies dades (agrupacions, usuaris, auditoria) a un "
        "PostgreSQL local. Hi conviu la variant antiga de KAIS (port 50004), que no s'ha de tocar."
    )
    pdf.sub_title("1.1 Pantalles i rols")
    pdf.table(
        ["Pantalla", "Adreça", "Qui hi entra"],
        [
            ["Agrupar càrregues", "/", "admin, oficina"],
            ["Agrupacions", "/magatzem", "admin, oficina, magatzem"],
            ["Preparació de comanda", "/magatzem/pendents", "admin, oficina, magatzem"],
            ["Gestió d'albarans (PDF, cancel·lar)", "/albarans", "admin, oficina, granel"],
            ["Calendari de càrregues", "/calendari", "públic (també dins Comandes)"],
            ["Etiquetes de palets", "/etiquetes", "admin, oficina, magatzem"],
            ["Ajuda (manual d'usuari)", "/ajuda", "tothom amb sessió"],
            ["Administració d'usuaris", "/admin/usuaris", "admin"],
        ],
        [70, 50, 70],
    )
    pdf.sub_title("1.2 De què depèn")
    pdf.code_block(
        "Navegador --> Apache :80 (agrupacions-sap.agrienergia.local)\n"
        "                 |\n"
        "                 v\n"
        "         Gunicorn 127.0.0.1:50006  (servei agrupacio-carregues-sap)\n"
        "           |        |          |             |               |\n"
        "           v        v          v             v               v\n"
        "     SQL Server  Service   PostgreSQL   comandes-venda-sap  CrystalPdf\n"
        "     SAP (1433)  Layer     local        (motor.py)          :8095 (PDF)\n"
        "     lectura     :50000    agrupacions  /var/www/...        servidor SAP"
    )
    pdf.table(
        ["Dependència", "On és", "Si falla"],
        [
            ["SQL Server de SAP", "AE01SAPSQL:1433, BD DB_FARINERA", "No surt cap dada"],
            ["Service Layer de SAP", "192.168.11.238:50000", "No es pot cancel·lar"],
            ["PostgreSQL", "local, BD " + PG_DB, "No entra ningú"],
            ["App germana (motor)", "/var/www/comandes-venda-sap", "No calcula embalatges"],
            ["App KAIS (models)", "/var/www/comandes-venda", "No calcula embalatges"],
            ["Servei CrystalPdf", "servidor de SAP, port 8095", "No surten els PDF"],
            ["Microsoft Graph", "Internet (Office 365)", "No s'envien els avisos"],
        ],
        [45, 80, 65],
    )
    pdf.body_text(
        "A SQL Server l'aplicació només hi llegeix. L'única escriptura a SAP és cancel·lar "
        "albarans de l'SGA des de Gestió d'albarans, pel Service Layer (vegeu la secció 6)."
    )

    # ---------------- 2. Components al servidor ----------------
    pdf.section_title(2, "Components al servidor web")
    pdf.table(
        ["Unitat systemd", "Què fa", "Quan"],
        [
            [SVC + ".service", "L'aplicació (Gunicorn, 2 workers)", "Sempre"],
            [SVC + "-pistolejat.timer", "Copia el pistolejat de l'SGA", "Cada 2 min"],
            [SVC + "-avisos.timer", "Rectifica avisos d'albarà parcial", "Cada 2 min"],
            [SVC + "-agregats.timer", "Refresca agregats (només SL)", "Cada 2 min"],
            [SVC + "-agregats-complet.timer", "Refresc complet d'agregats", "03:30"],
        ],
        [72, 78, 40],
    )
    pdf.body_text(
        "Tots s'executen amb l'usuari www-data, des de " + APP_DIR + ", i llegeixen el fitxer "
        ".env de la mateixa carpeta. El servei es reinicia sol si cau (Restart=always). "
        "Apache (vhost agrupacio-carregues-sap.conf) fa de proxy cap al port 50006 i serveix "
        "/static directament."
    )
    pdf.sub_title("2.1 Fitxers importants")
    pdf.table(
        ["Fitxer", "Què és"],
        [
            [APP_DIR + "/.env", "Configuració i contrasenyes (chmod 600)"],
            [APP_DIR + "/agrupacio.log", "Log de l'aplicació (rota sol, 5 x 2 MB)"],
            [APP_DIR + "/error.log", "Errors de Gunicorn"],
            [APP_DIR + "/access.log", "Peticions (Gunicorn)"],
            ["/var/log/apache2/agrupacio-carregues-sap-*.log", "Logs d'Apache"],
            ["/etc/systemd/system/" + SVC + "*", "Unitats systemd"],
            ["/etc/apache2/sites-available/" + SVC + ".conf", "Vhost d'Apache"],
        ],
        [95, 95],
    )

    # ---------------- 3. Engegar / aturar ----------------
    pdf.section_title(3, "Engegar, aturar i comprovar")
    pdf.sub_title("3.1 Ordres bàsiques (al servidor web, amb sudo)")
    pdf.code_block(
        f"sudo systemctl status {SVC}          # està en marxa?\n"
        f"sudo systemctl restart {SVC}         # reiniciar (la solució més habitual)\n"
        f"sudo systemctl stop {SVC}            # aturar\n"
        f"sudo systemctl start {SVC}           # engegar\n"
        f"systemctl list-timers '{SVC}*'      # els timers i la propera execució\n"
        f"sudo systemctl restart {SVC}-pistolejat.timer   # (igual per a -avisos)"
    )
    pdf.sub_title("3.2 Comprovar que va bé: /health")
    pdf.code_block(
        "curl -s http://127.0.0.1:50006/health | python3 -m json.tool\n"
        "\n"
        '{"ok": true, "db": {"ok": true}, "pg": {"ok": true}, "motor": {"ok": true}, ...}'
    )
    pdf.table(
        ["Camp", "Comprova", "Si és false, vegeu"],
        [
            ["ok", "Tot plegat (HTTP 200; si no, 503)", "el camp que falla"],
            ["db", "Connexió al SQL Server de SAP", "secció 5.2"],
            ["pg", "Connexió al PostgreSQL local", "secció 5.3"],
            ["motor", "L'app germana comandes-venda-sap", "secció 5.4"],
            ["sl", "Service Layer (només si s'hi llegeix)", "secció 5.5"],
            ["agregats", "Agregats al dia (només amb SL)", "secció 5.5"],
        ],
        [25, 95, 70],
    )
    pdf.body_text(
        "El resultat es guarda 5 segons. La resposta no porta el detall de l'error; el detall "
        "és al log (secció 4)."
    )
    pdf.sub_title("3.3 Després de reiniciar el servidor")
    pdf.body_text(
        "Tot arrenca sol: postgresql, apache2, comandes-venda-sap i " + SVC + " estan "
        "habilitats. Si /health no dona ok al cap de 2-3 minuts, comproveu-los en aquest ordre:"
    )
    pdf.code_block(
        "sudo systemctl status postgresql apache2 comandes-venda-sap " + SVC
    )

    # ---------------- 4. Logs ----------------
    pdf.section_title(4, "Logs")
    pdf.code_block(
        f"sudo journalctl -u {SVC} -n 100 --no-pager        # darreres línies\n"
        f"sudo journalctl -u {SVC} -f                       # en directe\n"
        f"sudo journalctl -u {SVC}-pistolejat -n 20          # (igual -avisos, -agregats)\n"
        f"sudo tail -n 100 {APP_DIR}/agrupacio.log\n"
        f"sudo tail -n 50 {APP_DIR}/error.log\n"
        "sudo tail -n 50 /var/log/apache2/agrupacio-carregues-sap-error.log"
    )
    pdf.bullets([
        "Busqueu les línies amb ERROR o Traceback: diuen què ha fallat.",
        "\"slow request\" només avisa que una petició ha trigat més de 500 ms. No és un error.",
        "Errors de connexió a AE01SAPSQL o al port 50000 apunten a SAP: cal avisar SEIDOR.",
    ])

    # ---------------- 5. Problemes ----------------
    pdf.section_title(5, "Què fer si hi ha un problema")
    pdf.info_box(
        "Primer pas sempre: curl a /health (secció 3.2) i mirar el log (secció 4). Si no és "
        "clar, un reinici del servei (sudo systemctl restart " + SVC + ") no fa mal: no es "
        "perd cap dada i els usuaris només han de recarregar la pàgina.",
        "info",
    )
    problema(pdf, "5.1 La web no respon, o surt \"Service Unavailable\" / error 502", [
        f"sudo systemctl status {SVC}. Si està aturat o en error: sudo systemctl restart {SVC}.",
        f"Si no arrenca: sudo journalctl -u {SVC} -n 50 i mirar l'error.",
        "Si el servei va però la web no: sudo systemctl status apache2 i "
        "sudo apache2ctl configtest.",
        "Comproveu que el disc no és ple: df -h.",
    ])
    problema(pdf, "5.2 /health diu db: false (no surten càrregues ni dades)", [
        "nc -zv AE01SAPSQL.Agrienergia.local 1433. Si no connecta, és la xarxa o el SQL "
        "Server de SAP.",
        "Si SAP funciona per a la resta de gent i aquí no, mireu el log: pot ser l'usuari "
        "de lectura (SAP_SQL_USER al .env) bloquejat o amb la contrasenya canviada.",
        "És un problema de SAP: avisar SEIDOR. L'aplicació es recupera sola quan torna SAP.",
    ])
    problema(pdf, "5.3 /health diu pg: false (no pot entrar ningú)", [
        "sudo systemctl status postgresql. Si està aturat: sudo systemctl start postgresql i "
        f"després sudo systemctl restart {SVC}.",
        "Si PostgreSQL va: la contrasenya PG_PASSWORD del .env no coincideix amb la de la BD. "
        f"No la canvieu sense saber-ho segur (rol {PG_USER}).",
    ])
    problema(pdf, "5.4 /health diu motor: false (no calcula embalatges)", [
        "sudo systemctl status comandes-venda-sap i comproveu que existeixen "
        "/var/www/comandes-venda-sap i /var/www/comandes-venda.",
        "Si algú ha actualitzat o mogut l'app de Comandes, és la causa. Reinicieu "
        f"{SVC} després que Comandes estigui bé.",
    ])
    problema(pdf, "5.5 /health diu sl: false o agregats: false", [
        "El Service Layer de SAP (https://192.168.11.238:50000) no respon o no deixa entrar "
        "l'usuari SAP_SL_USER: avisar SEIDOR.",
        "Agregats endarrerits: sudo journalctl -u " + SVC + "-agregats -n 20 i "
        "sudo systemctl restart " + SVC + "-agregats.timer.",
        "Si cal, la lectura pot tornar a SQL Server amb SAP_BACKEND=sql (secció 6).",
    ])
    problema(pdf, "5.6 A Gestió d'albarans no surten els PDF", [
        "El PDF el fa el servei Windows CrystalPdf al servidor de SAP (port 8095).",
        "Des del servidor web: curl http://AE01SAPSQL.Agrienergia.local:8095/health ha de "
        "tornar ok.",
        "Si no: al servidor de SAP, PowerShell com a administrador: Restart-Service CrystalPdf. "
        "Log a C:\\Serveis\\CrystalPdf\\logs\\AAAA-MM.log.",
        "Només accepta peticions de 192.168.11.244 (el servidor web). Error 401: el token "
        "del servei i CRYSTAL_PDF_TOKEN del .env no coincideixen.",
    ])
    problema(pdf, "5.7 No arriben els correus d'albarà parcial", [
        "S'envien per Microsoft Graph amb les credencials MAIL_* (les mateixes que l'app de "
        "Comandes KAIS). Si allà tampoc funcionen, és la credencial d'Office 365.",
        "Mireu el log de l'aplicació i sudo journalctl -u " + SVC + "-avisos -n 20.",
    ])
    problema(pdf, "5.8 En obrir una càrrega surt \"Not Found\" (404)", [
        "El vhost d'Apache ha perdut AllowEncodedSlashes NoDecode o el nocanon del ProxyPass "
        "(els identificadors de càrrega porten \"/\"). Comproveu-ho amb sudo apache2ctl -S i "
        "el fitxer del vhost.",
    ])
    problema(pdf, "5.9 Un usuari no pot entrar", [
        "Un administrador de l'aplicació li pot canviar la contrasenya o reactivar-lo a "
        "Administració d'usuaris (/admin/usuaris).",
        "Si no queda cap administrador, creeu-ne un al servidor (demana la contrasenya):",
    ])
    pdf.code_block(
        f"cd {APP_DIR}\n"
        "sudo -u www-data venv/bin/python scripts/crear_admin.py \\\n"
        "    --username nom@agrienergia.com --nom \"Nom Cognom\" --rol admin"
    )
    problema(pdf, "5.10 Tothom ha de tornar a iniciar sessió després de cada reinici", [
        "Falta FLASK_SECRET_KEY al .env (si no hi és, se'n genera una de nova a cada "
        "arrencada). No l'esborreu mai.",
    ])

    # ---------------- 6. Interruptors ----------------
    pdf.section_title(6, "Apagar una funció en cas d'emergència")
    pdf.body_text(
        "Si una funció dona problemes, es pot apagar sense tocar el codi: editeu el .env, "
        "canvieu la línia i reinicieu el servei. Feu-ne abans una còpia."
    )
    pdf.code_block(
        f"sudo cp {APP_DIR}/.env /root/env-agrupacio-$(date +%Y%m%d-%H%M)\n"
        f"sudo nano {APP_DIR}/.env\n"
        f"sudo systemctl restart {SVC}"
    )
    pdf.table(
        ["Línia al .env", "Efecte"],
        [
            ["CANCELAR_ALBARANS=false", "Ningú pot cancel·lar albarans a SAP (l'única escriptura)"],
            ["CRYSTAL_PDF_URL=", "(buit) Desapareixen els botons de PDF"],
            ["SAP_BACKEND=sql", "Tota la lectura per SQL Server, sense Service Layer"],
        ],
        [65, 125],
    )
    pdf.body_text("Per aturar els avisos automàtics per correu:")
    pdf.code_block(f"sudo systemctl disable --now {SVC}-avisos.timer")
    pdf.body_text(
        "Apunteu què heu canviat i quan, perquè l'Oscar ho pugui tornar a posar a la tornada."
    )

    # ---------------- 7. Actualitzacions ----------------
    pdf.section_title(7, "Actualitzacions i tornar enrere")
    pdf.info_box(
        "Durant les vacances NO s'ha de desplegar cap versió nova. Aquesta secció és només "
        "per si cal desfer un desplegament que hagi anat malament.",
        "warning",
    )
    pdf.body_text(
        "El desplegament normal és sudo bash " + APP_DIR + "/deploy.sh: baixa la darrera "
        "versió de GitHub (branca main), aplica les migracions de la BD i reinicia. Escriu "
        "\"Versio: ANTIGA -> NOVA\". Per tornar a la versió d'ara (commit " + commit + "):"
    )
    pdf.code_block(
        f"cd {APP_DIR}\n"
        f"sudo -u www-data git reset --hard {commit}\n"
        f"sudo systemctl restart {SVC}\n"
        "curl -s http://127.0.0.1:50006/health"
    )

    # ---------------- 8. Copies ----------------
    pdf.section_title(8, "Còpies de seguretat")
    pdf.body_text(
        "Les dades pròpies (agrupacions, usuaris, preparació, auditoria) són a PostgreSQL, BD "
        + PG_DB + ". Les dades de SAP no són aquí. Còpia manual:"
    )
    pdf.code_block(
        f"sudo -u postgres pg_dump -Fc {PG_DB} > /root/agrupacio-$(date +%Y%m%d).dump"
    )
    pdf.body_text(
        "El .env té contrasenyes: si se'n fa còpia, que quedi al servidor (/root) i no es "
        "posi en cap carpeta compartida ni correu."
    )

    # ---------------- 9. Tasques ----------------
    pdf.section_title(9, "Tasques habituals")
    pdf.bullets([
        "Alta, baixa, rol o contrasenya d'un usuari: Administració d'usuaris (/admin/usuaris), "
        "amb un usuari admin. Els rols són admin, oficina, magatzem i granel.",
        "Que un usuari vegi tots els albarans a Gestió d'albarans (no només els de l'SGA): "
        "a Administració d'usuaris, editar-lo i marcar \"Veu tots els albarans\".",
        "Consultar l'estat real d'un albarà a SAP (només lectura): "
        "sudo -u www-data venv/bin/python scripts/estat_albara_sap.py <DocEntry>",
        "Si un avís d'albarà parcial s'ha enviat però la pantalla no el marca: "
        "scripts/registrar_avis_parcial.py <docentry> \"<qui l'ha enviat>\" (no envia res).",
    ])

    # ---------------- 10. Variables ----------------
    pdf.section_title(10, "Variables del .env (sense valors)")
    pdf.table(
        ["Variables", "Per a què", "Secreta"],
        [
            ["SAP_SQL_SERVER / _DATABASE / _USER", "SQL Server de SAP (lectura)", "no"],
            ["SAP_SQL_PASSWORD", "Contrasenya SQL Server", "SÍ"],
            ["SAP_SL_URL / _COMPANY / _USER", "Service Layer de SAP", "no"],
            ["SAP_SL_PASSWORD", "Contrasenya Service Layer", "SÍ"],
            ["SAP_BACKEND (i SAP_BACKEND_*)", "Llegir per SQL o per SL", "no"],
            ["PG_HOST / _PORT / _DATABASE / _USER", "PostgreSQL local", "no"],
            ["PG_PASSWORD", "Contrasenya PostgreSQL", "SÍ"],
            ["FLASK_SECRET_KEY", "Sessions dels usuaris", "SÍ"],
            ["ADMIN_KEY, PBI_API_KEY", "Clau interna; clau de Power BI", "SÍ"],
            ["AUTH_ENABLED", "Login obligatori (true)", "no"],
            ["CRYSTAL_PDF_URL / _TIMEOUT / _LAYOUT", "Servei de PDF", "no"],
            ["CRYSTAL_PDF_TOKEN", "Token del servei de PDF", "SÍ"],
            ["CANCELAR_ALBARANS", "Permet cancel·lar albarans", "no"],
            ["ALBARANS_SGA_USUARIS", "Usuaris SAP de l'SGA (22,23)", "no"],
            ["ALBARANS_PARCIAL_MAIL_TO", "Destinatari dels avisos", "no"],
            ["PREPARACIO_PATH", "Carpeta de l'app germana", "no"],
        ],
        [78, 82, 30],
    )
    pdf.body_text(
        "Les credencials de correu (MAIL_*) no són en aquest .env: es llegeixen del de l'app "
        "de Comandes KAIS (/var/www/comandes-venda/.env). KAIS_APP_PATH i el port 50006 "
        "els fixa la unitat systemd, no el .env. Els valors amb # o espais han d'anar entre "
        "cometes simples."
    )

    # ---------------- 11. Contactes ----------------
    pdf.section_title(11, "Contactes")
    pdf.table(
        ["Tema", "Qui", "Telèfon / correu"],
        [
            ["SAP, Service Layer, SGA, dades", "SEIDOR", ""],
            ["L'aplicació (a la tornada)", "Oscar Hijazo", "ohijazo@agrienergia.com"],
            ["", "", ""],
        ],
        [70, 50, 70],
    )
    pdf.info_box(
        "Resum: 1) curl /health, 2) mirar el log, 3) reiniciar el servei, 4) si és SAP, "
        "SEIDOR; si és l'aplicació i no es resol, apagar la funció afectada (secció 6) i "
        "esperar que torni l'Oscar.",
        "success",
    )

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    pdf.output(OUT)
    return OUT


if __name__ == "__main__":
    try:
        print(f"OK - PDF generat: {generate()}")
    except Exception as e:
        print(f"ERROR: {e}")
        sys.exit(1)
