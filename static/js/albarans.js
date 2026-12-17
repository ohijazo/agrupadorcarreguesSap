// Pantalla "Gestió d'albarans" (oficina). Llista els albarans de l'SGA per
// dates (/api/albarans), obre el PDF del Crystal de SAP (un o diversos de cop,
// seleccionats, en un sol PDF) i, si està activat, els cancel·la a SAP. No fa
// polling: cada consulta va a SAP.
"use strict";

const RANG_KEY = "alb-rang";
const MAX_DIES = 31;
const MAX_PDF = 40;   // el mateix límit que /albarans/pdf (MAX_ALBARANS_PDF)

// `sel`: DocEntry dels albarans seleccionats per imprimir.
const albState = { rang: "avui", albarans: [], pdf: false, peticio: 0, sel: new Set() };

function escA(s) {
    return String(s ?? "").replace(/[&<>"']/g, c => (
        { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
    ));
}

function llegeix(clau, perDefecte) {
    try { return localStorage.getItem(clau) ?? perDefecte; } catch { return perDefecte; }
}
function desa(clau, valor) {
    try { localStorage.setItem(clau, valor); } catch { /* navegador sense storage */ }
}

function isoLocal(d) {
    const mm = String(d.getMonth() + 1).padStart(2, "0");
    const dd = String(d.getDate()).padStart(2, "0");
    return `${d.getFullYear()}-${mm}-${dd}`;
}

function rangDates(rang) {
    const avui = new Date();
    const mes = n => { const d = new Date(avui); d.setDate(d.getDate() + n); return d; };
    switch (rang) {
        case "ahir": return [mes(-1), mes(-1)];
        case "setmana": return [mes(-6), avui];
        case "mes": return [mes(-29), avui];
        default: return [avui, avui];
    }
}

function toast(type, msg) {
    const wrap = document.getElementById("toasts");
    const el = document.createElement("div");
    el.className = `toast toast-${type}`;
    el.innerHTML = `<span class="toast-icon">${type === "error" ? "✕" : "✓"}</span>
                    <div class="toast-body">${escA(msg)}</div>
                    <button class="toast-close" aria-label="Tanca">×</button>`;
    wrap.appendChild(el);
    el.querySelector(".toast-close").addEventListener("click", () => el.remove());
    setTimeout(() => el.remove(), 3500);
}

function getCsrfTok() {
    const m = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
}

async function fetchJ(url, opts = {}) {
    const method = (opts.method || "GET").toUpperCase();
    if (method !== "GET" && method !== "HEAD" && method !== "OPTIONS") {
        const tok = getCsrfTok();
        if (tok) {
            const headers = new Headers(opts.headers || {});
            if (!headers.has("X-CSRF-Token")) headers.set("X-CSRF-Token", tok);
            opts = { ...opts, headers };
        }
    }
    const r = await fetch(url, { credentials: "same-origin", ...opts });
    if (r.status === 401) { window.location.href = "/login"; throw new Error("Sessió caducada"); }
    if (!r.ok) {
        let err = `HTTP ${r.status}`;
        try { const j = await r.json(); if (j.error) err = j.error; } catch {}
        throw new Error(err);
    }
    return r.json();
}

function estat(a) {
    if (a.cancelat) {
        const per = a.cancelat_per ? ` · ${escA(a.cancelat_per)}` : "";
        return `<span class="alb-estat is-cancelat">Cancel·lat${per}</span>`;
    }
    const base = a.obert
        ? `<span class="alb-estat is-obert">Obert</span>`
        : `<span class="alb-estat is-tancat">Tancat</span>`;
    if (!a.parcial) return base;
    const notificat = a.notificat_per
        ? ` <span class="alb-estat is-notificat" title="Avís enviat el ${escA(a.notificat_ts || "")} per ${escA(a.notificat_per)}">✉ Notificat</span>`
        : "";
    return `${base} <span class="alb-estat is-parcial" title="No serveix tota la ${esTrasllat(a) ? "sol·licitud de trasllat" : "comanda"}">⚠ Parcial</span>${notificat}`;
}

// Albarà parcial que encara no s'ha avisat per correu (un sol avís per albarà).
// Si només hi falten palets no cal avisar: el correu no els porta.
function notificable(a) {
    return a.parcial && !a.cancelat && !a.notificat_per && !albState.granel
        && (a.falta || []).some(f => !f.palet);
}

// Els trasllats d'estoc (de la càrrega a un altre magatzem nostre) surten
// amb els albarans; porten DocEntry negatiu (vegeu /api/albarans).
function esTrasllat(a) {
    return a.tipus === "trasllat";
}

// "l'albarà 26700001" / "el trasllat 26020001"
function nomDoc(a) {
    return `${esTrasllat(a) ? "el trasllat" : "l'albarà"} ${a.docnum}`;
}

// Quan es va fer a SAP: "fet 25/11 03:51" (a.creat = "2026-11-25 03:51").
function fetA(a) {
    const m = /^(\d{4})-(\d{2})-(\d{2})(?: (\d{2}:\d{2}))?/.exec(a.creat || "");
    if (!m) return "";
    return `<div class="alb-cli-codi" title="Data i hora en què es va fer a SAP">fet ${m[3]}/${m[2]}${m[4] ? " " + m[4] : ""}</div>`;
}

function pintaFila(a) {
    const pdf = albState.pdf && !a.cancelat
        ? `<a class="btn btn-ghost alb-pdf" href="/albarans/${a.docentry}/pdf" target="_blank" rel="noopener"
              data-docentry="${a.docentry}"
              aria-label="Obre ${escA(nomDoc(a))} en PDF">📄 PDF</a>`
        : "";
    const notif = notificable(a)
        ? `<button type="button" class="btn btn-ghost alb-notif" data-act="notif-alb"
                   data-docentry="${a.docentry}"
                   aria-label="Avisa per correu que ${escA(nomDoc(a))} és parcial">✉ Notifica</button>`
        : "";
    const cancel = a.cancelable
        ? `<button type="button" class="btn btn-ghost alb-cancel" data-act="cancel-alb"
                   data-docentry="${a.docentry}" data-docnum="${escA(a.docnum)}"
                   data-nom="${escA(nomDoc(a))}"
                   aria-label="Cancel·la ${escA(nomDoc(a))} a SAP">✖ Cancel·la</button>`
        : "";
    const sel = albState.sel.has(a.docentry);
    const check = imprimible(a)
        ? `<label class="alb-check">
               <input type="checkbox" data-act="sel-alb" data-docentry="${a.docentry}" ${sel ? "checked" : ""}
                      aria-label="Selecciona ${escA(nomDoc(a))} per imprimir">
           </label>`
        : "";
    return `
        <tr class="${a.cancelat ? "is-cancelat" : ""} ${sel ? "is-sel" : ""}">
            <td class="alb-sel">${check}</td>
            <td data-lbl="Data">${escA(a.data ? fmtData(a.data) : "")}${fetA(a)}</td>
            <td data-lbl="Albarà" class="alb-num">${esTrasllat(a)
                ? `<span class="badge badge-warn" title="Trasllat d'estoc a un altre magatzem">T</span> `
                : ""}${escA(a.docnum)}</td>
            <td data-lbl="Càrrega">${a.carrega != null ? `#${escA(a.carrega)}` : "—"}</td>
            <td data-lbl="Client">
                <div class="alb-cli">${escA(a.cli_nom || a.cli_codi)}</div>
                <div class="alb-cli-codi">${escA(a.cli_codi)}</div>
            </td>
            <td data-lbl="Usuari" class="alb-usuari">${escA(a.usuari_nom || (a.usuari != null ? `#${a.usuari}` : ""))}</td>
            <td data-lbl="Estat">${estat(a)}</td>
            <td class="alb-accions">${pdf}${notif}${cancel}</td>
        </tr>`;
}

// Només es poden imprimir els albarans no cancel·lats, si el PDF està activat.
function imprimible(a) {
    return albState.pdf && !a.cancelat;
}

function normalitza(s) {
    return String(s ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
}

function visibles() {
    const q = normalitza(document.getElementById("alb-cerca").value.trim());
    return q
        ? albState.albarans.filter(a => normalitza(`${a.docnum} ${a.carrega ?? ""} ${a.cli_codi} ${a.cli_nom}`).includes(q))
        : albState.albarans;
}

function pinta() {
    const q = document.getElementById("alb-cerca").value.trim();
    const files = visibles();
    document.getElementById("alb-files").innerHTML = files.map(pintaFila).join("");
    document.getElementById("alb-taula").hidden = files.length === 0;
    const buit = document.getElementById("alb-buit");
    buit.hidden = files.length > 0;
    buit.textContent = albState.albarans.length && q
        ? "Cap albarà coincideix amb la cerca."
        : "No hi ha albarans en aquestes dates.";
    pintaSeleccio();
}

// Casella "Tots" (dels visibles amb la cerca) i barra d'impressió.
function pintaSeleccio() {
    const imprimibles = visibles().filter(imprimible);
    const tots = document.getElementById("alb-sel-tots");
    const n = imprimibles.filter(a => albState.sel.has(a.docentry)).length;
    tots.closest("label").hidden = !albState.pdf;
    tots.disabled = imprimibles.length === 0;
    tots.checked = imprimibles.length > 0 && n === imprimibles.length;
    tots.indeterminate = n > 0 && n < imprimibles.length;

    const total = albState.sel.size;
    const barra = document.getElementById("alb-barra");
    barra.hidden = total === 0;
    const txt = document.getElementById("alb-barra-n");
    const massa = total > MAX_PDF;
    txt.textContent = massa
        ? `${total} seleccionats · màxim ${MAX_PDF} per cop`
        : `${total} ${total === 1 ? "albarà seleccionat" : "albarans seleccionats"}`;
    txt.classList.toggle("is-massa", massa);
    for (const id of ["alb-imprimeix", "alb-previa"]) document.getElementById(id).disabled = massa;
}

function marcaAlbara(docentry, on) {
    if (on) albState.sel.add(docentry); else albState.sel.delete(docentry);
}

// Un sol PDF amb tots els seleccionats, en l'ordre de la llista.
function urlSeleccionats() {
    const tria = albState.albarans.filter(a => albState.sel.has(a.docentry) && imprimible(a));
    if (!tria.length || tria.length > MAX_PDF) return null;
    const qs = new URLSearchParams({
        ids: tria.map(a => a.docentry).join(","),
        nums: tria.map(a => a.docnum).join(","),
    });
    return { url: `/albarans/pdf?${qs}`, n: tria.length };
}

// Abans d'imprimir: si n'hi ha de parcials (no serveixen tota la comanda),
// s'avisa i es pot fer enrere. Torna true per imprimir. Des de l'avís també
// es pot enviar el correu a farinera@ (i llavors no s'imprimeix).
async function avisaParcials(docentries) {
    const parcials = albState.albarans.filter(a => docentries.includes(a.docentry) && a.parcial);
    if (!parcials.length) return true;
    const linies = parcials.map(a => {
        const arts = (a.falta || []).map(f => `· ${f.art_codi} ${f.art_descrip}: falten ${textFalta(f)}`);
        return [`${capitalitza(nomDoc(a))} · ${a.cli_nom || a.cli_codi}`, ...arts].join("\n");
    });
    const pendents = parcials.filter(notificable);
    const resp = await mostrarConfirmacio({
        titol: "⚠ Albarà parcial",
        missatge: (parcials.length === 1
            ? "Compte: aquest albarà no serveix tota la comanda."
            : "Compte: aquests albarans no serveixen tota la comanda.")
            + "\n\n" + linies.join("\n\n"),
        btnOk: "Imprimeix igualment",
        btnCancel: "Torna",
        btnExtra: pendents.length === 1 ? "✉ Envia notificació"
            : pendents.length > 1 ? `✉ Envia ${pendents.length} notificacions` : "",
    });
    if (resp === "extra") {
        await notifica(pendents);
        return false;
    }
    return resp === true;
}

// Avís per correu a farinera@ de cada albarà parcial (el servidor torna a
// mirar què hi falta). Després es refresca la llista per marcar-los.
async function notifica(albarans) {
    let ok = 0;
    for (const a of albarans) {
        try {
            const j = await fetchJ(`/api/albarans/${encodeURIComponent(a.docentry)}/notifica-parcial`,
                                   { method: "POST" });
            ok++;
            if (albarans.length === 1) toast("success", `Avís de ${nomDoc(a)} enviat a ${j.destinatari}`);
        } catch (e) {
            toast("error", `${capitalitza(nomDoc(a))}: ${e.message}`);
        }
    }
    if (albarans.length > 1 && ok) toast("success", `${ok} avisos enviats a farinera@agrienergia.com`);
    refrescar();
}

const fmtQ = new Intl.NumberFormat("ca-ES", { maximumFractionDigits: 1 });

// "12 sacs (300 kg)", "450 kg" o "2 unitats".
function textFalta(f) {
    if (f.sacs != null) return `${fmtQ.format(f.sacs)} sacs (${fmtQ.format(f.kg)} kg)`;
    if (f.kg != null) return `${fmtQ.format(f.kg)} kg`;
    return `${fmtQ.format(f.unitats)} ${f.unitats === 1 ? "unitat" : "unitats"}`;
}

function capitalitza(s) {
    return s.charAt(0).toUpperCase() + s.slice(1);
}

function seleccionats() {
    return albState.albarans.filter(a => albState.sel.has(a.docentry) && imprimible(a)).map(a => a.docentry);
}

// Vista prèvia: el PDF en una pestanya nova.
async function previaSeleccionats() {
    const s = urlSeleccionats();
    if (!s) return;
    if (!await avisaParcials(seleccionats())) return;
    window.open(s.url, "_blank", "noopener");
    toast("success", s.n === 1
        ? "S'obre l'albarà en una pestanya nova."
        : `Generant ${s.n} albarans en un sol PDF. S'obrirà en una pestanya nova d'aquí a uns segons.`);
}

// Imprimeix: el PDF es descarrega aquí mateix i es passa a un iframe amagat
// que obre el diàleg d'impressió, sense cap pestanya. Si el servidor respon
// amb un error, es veu en un toast.
async function imprimeixSeleccionats() {
    const s = urlSeleccionats();
    if (!s) return;
    if (!await avisaParcials(seleccionats())) return;
    const btn = document.getElementById("alb-imprimeix");
    const text = btn.textContent;
    btn.disabled = true;
    btn.textContent = s.n === 1 ? "Generant l'albarà…" : `Generant ${s.n} albarans…`;
    try {
        const r = await fetch(s.url, { credentials: "same-origin" });
        if (r.status === 401) { window.location.href = "/login"; return; }
        if (!r.ok || !(r.headers.get("Content-Type") || "").startsWith("application/pdf")) {
            const msg = (await r.text().catch(() => "")).trim();
            throw new Error(msg || `No s'han pogut generar els albarans (HTTP ${r.status}).`);
        }
        imprimeixPdf(URL.createObjectURL(await r.blob()));
    } catch (e) {
        toast("error", e.message || "No s'han pogut generar els albarans.");
    } finally {
        btn.disabled = false;
        btn.textContent = text;
        pintaSeleccio();
    }
}

function imprimeixPdf(blobUrl) {
    document.getElementById("alb-print-frame")?.remove();
    const f = document.createElement("iframe");
    f.id = "alb-print-frame";
    f.className = "alb-print-frame";
    f.setAttribute("aria-hidden", "true");
    f.tabIndex = -1;
    f.addEventListener("load", () => {
        try {
            f.contentWindow.focus();
            f.contentWindow.print();
        } catch {
            // Navegador que no deixa imprimir un PDF des d'un iframe: pestanya.
            window.open(blobUrl, "_blank", "noopener");
            toast("error", "No s'ha pogut obrir el diàleg d'impressió: s'obre el PDF en una pestanya.");
        }
        // El blob ha de viure mentre el diàleg és obert; es neteja al cap d'una estona.
        setTimeout(() => { f.remove(); URL.revokeObjectURL(blobUrl); }, 10 * 60_000);
    }, { once: true });
    f.src = blobUrl;
    document.body.appendChild(f);
}

function datesValides() {
    const desde = document.getElementById("alb-desde").value;
    const fins = document.getElementById("alb-fins").value;
    if (!desde || !fins) return "Cal indicar les dues dates.";
    if (desde > fins) return "La data d'inici és posterior a la de final.";
    // Tots dos dies inclosos: 31 dies = 30 de diferència.
    const dies = (new Date(fins) - new Date(desde)) / 86_400_000 + 1;
    if (dies > MAX_DIES) return `El rang màxim és de ${MAX_DIES} dies.`;
    return null;
}

async function refrescar() {
    const errBox = document.getElementById("alb-error");
    const err = datesValides();
    if (err) { errBox.textContent = err; errBox.hidden = false; return; }
    // Cada petició té un número: si mentrestant se n'ha fet una altra (canvi
    // de rang, refresc després de cancel·lar), la resposta vella es descarta.
    const num = ++albState.peticio;
    const qs = new URLSearchParams({
        desde: document.getElementById("alb-desde").value,
        fins: document.getElementById("alb-fins").value,
    });
    try {
        const j = await fetchJ(`/api/albarans?${qs}`);
        if (num !== albState.peticio) return;
        albState.albarans = j.albarans || [];
        albState.pdf = !!j.pdf;
        albState.granel = !!j.granel;   // el rol 'granel' no pot enviar avisos
        const subtitol = document.getElementById("alb-subtitol");
        if (subtitol && j.tots) {   // permis `tots_albarans` (Administracio d'usuaris)
            subtitol.textContent = "Tots els albarans de venda de les càrregues, els faci qui els faci a SAP";
        }
        // La selecció es manté pels albarans que encara hi són i es poden imprimir.
        const ara = new Set(albState.albarans.filter(imprimible).map(a => a.docentry));
        for (const d of [...albState.sel]) if (!ara.has(d)) albState.sel.delete(d);
        pinta();
        errBox.hidden = true;
        document.getElementById("alb-actualitzat").textContent =
            `${albState.albarans.length} albarans · actualitzat a les ${new Date().toLocaleTimeString("ca-ES", { hour: "2-digit", minute: "2-digit" })}`;
    } catch (e) {
        if (num !== albState.peticio) return;
        errBox.textContent = `No s'han pogut carregar els albarans de SAP (${e.message}).`;
        errBox.hidden = false;
    }
}

// Cancel·la a SAP un albarà de l'SGA. La signa un operari de magatzem amb el
// seu codi (no es veu en pantalla); a la llista només hi surt el seu nom. El
// motiu queda a l'app (a SAP la cancel·lació la signa l'usuari del SL).
async function cancelaAlbara(btn) {
    const nom = btn.dataset.nom;   // "l'albarà N" / "el trasllat N"
    const resp = await window.mostrarInput({
        titol: `Cancel·lar ${nom} a SAP`,
        secret: { label: "Codi d'operari", placeholder: "El teu codi" },
        etiqueta: "Motiu de la cancel·lació (obligatori). Això no es pot desfer.",
        placeholder: "Ex.: lot equivocat, s'ha de tornar a pistolejar",
        btnOk: nom.startsWith("el trasllat") ? "Cancel·la el trasllat" : "Cancel·la l'albarà",
        btnCancel: "No",
        maxlength: 200,
    });
    if (resp === null) return;
    const codi = resp.secret.trim();
    const motiu = resp.valor;
    if (!codi) {
        toast("error", "Cal escriure el codi d'operari.");
        return;
    }
    if (motiu.trim().length < 5) {
        toast("error", "Cal escriure el motiu (mínim 5 caràcters).");
        return;
    }
    btn.disabled = true;
    btn.textContent = "Cancel·lant…";
    try {
        const j = await fetchJ(`/api/albarans/${encodeURIComponent(btn.dataset.docentry)}/cancelar`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ codi, motiu: motiu.trim() }),
        });
        const Nom = nom.charAt(0).toUpperCase() + nom.slice(1);
        toast("success", `${Nom} cancel·lat a SAP per ${j.operari}`);
    } catch (e) {
        toast("error", e.message);
    }
    refrescar();
}

function posaRang(rang) {
    albState.rang = rang;
    albState.sel.clear();
    const [d, f] = rangDates(rang);
    document.getElementById("alb-desde").value = isoLocal(d);
    document.getElementById("alb-fins").value = isoLocal(f);
    marcaRang();
}

function marcaRang() {
    document.querySelectorAll(".pend-rang").forEach(b => {
        const on = b.dataset.rang === albState.rang;
        b.classList.toggle("is-on", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
    });
}

document.addEventListener("DOMContentLoaded", () => {
    posaRang(llegeix(RANG_KEY, "avui"));

    document.querySelectorAll(".pend-rang").forEach(b => b.addEventListener("click", () => {
        posaRang(b.dataset.rang);
        desa(RANG_KEY, albState.rang);
        refrescar();
    }));
    for (const id of ["alb-desde", "alb-fins"]) {
        document.getElementById(id).addEventListener("change", () => {
            albState.rang = "";
            albState.sel.clear();
            marcaRang();
            refrescar();
        });
    }
    document.getElementById("alb-cerca").addEventListener("input", pinta);
    document.getElementById("alb-refresca").addEventListener("click", refrescar);
    document.getElementById("alb-files").addEventListener("click", async ev => {
        const btn = ev.target.closest('[data-act="cancel-alb"]');
        if (btn && !btn.disabled) cancelaAlbara(btn);
        const nb = ev.target.closest('[data-act="notif-alb"]');
        const na = nb && albState.albarans.find(x => x.docentry === Number(nb.dataset.docentry));
        if (na && !nb.disabled) {
            nb.disabled = true;
            nb.textContent = "Enviant…";
            notifica([na]);
        }
        // El PDF d'un albarà parcial: primer l'avís.
        const pdf = ev.target.closest("a.alb-pdf");
        const a = pdf && albState.albarans.find(x => x.docentry === Number(pdf.dataset.docentry));
        if (a && a.parcial) {
            ev.preventDefault();
            if (await avisaParcials([a.docentry])) window.open(pdf.href, "_blank", "noopener");
        }
    });
    document.getElementById("alb-files").addEventListener("change", ev => {
        const cb = ev.target.closest('[data-act="sel-alb"]');
        if (!cb) return;
        marcaAlbara(Number(cb.dataset.docentry), cb.checked);
        cb.closest("tr").classList.toggle("is-sel", cb.checked);
        pintaSeleccio();
    });
    document.getElementById("alb-sel-tots").addEventListener("change", ev => {
        for (const a of visibles().filter(imprimible)) marcaAlbara(a.docentry, ev.target.checked);
        pinta();
    });
    document.getElementById("alb-sel-treu").addEventListener("click", () => {
        albState.sel.clear();
        pinta();
    });
    document.getElementById("alb-imprimeix").addEventListener("click", imprimeixSeleccionats);
    document.getElementById("alb-previa").addEventListener("click", previaSeleccionats);

    refrescar();
});
