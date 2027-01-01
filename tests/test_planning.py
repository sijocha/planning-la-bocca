"""Tests du planning dans un vrai navigateur (Chrome), avec des données fictives.
Chaque test vérifie un comportement demandé ; un échec bloque la coche verte sur GitHub."""
import pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
JOUR = "2026-11-04"


def maintenir(pg, sel="#pop [data-hold]"):
    """Garde le bouton « maintenir » enfoncé (durée raccourcie dans les tests : window.HOLD_TEST)."""
    b = pg.locator(sel).first; b.scroll_into_view_if_needed(); box = b.bounding_box()
    pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2); pg.mouse.down(); pg.wait_for_timeout(450); pg.mouse.up(); pg.wait_for_timeout(350)


def jour(pg, d=JOUR, tab="planning"):
    pg.evaluate(f"()=>{{view.date='{d}';view.tab='{tab}';view.mode='jour';render(true)}}")
    pg.wait_for_timeout(200)


# ---------- chargement ----------
def test_page_sans_erreur(ouvrir):
    for tel in (False, True):
        pg = ouvrir(tel=tel)
        jour(pg)
        assert pg.evaluate("()=>document.querySelectorAll('.row[data-id]').length") > 3
        assert pg.errs == []


def test_page_tient_dans_l_ecran_telephone(ouvrir):
    pg = ouvrir(tel=True)
    jour(pg)
    assert pg.evaluate("()=>document.documentElement.scrollWidth") <= 391


# ---------- mise à jour fine de l'écran ----------
def test_mise_a_jour_identique_a_une_page_neuve(ouvrir):
    pg = ouvrir()
    jour(pg)
    etapes = [
        "byId('o19').tours[0].s=1", "byId('o19').h='15:30'", "byId('o19').h='07:00'",
        "S.orders.push(Object.assign(clone(byId('o19')),{id:'onew',h:'09:15'}))", "byId('onew').h='22:00'",
        "S.orders=S.orders.filter(o=>o.id!=='onew')", "byId('o19').plus=true", "byId('o20').st='annulee'",
        "delete byId('o20').st", "peers=[{kind:'viewer',presence:{nom:'M',role:'commercial',edit:'o19',editAt:Date.now()}}]", "peers=[]",
    ]
    for js in etapes:
        pg.evaluate(f"()=>{{{js};render(true)}}")
        ok = pg.evaluate("""()=>{const m=document.getElementById('main').cloneNode(true);const t=document.createElement('template');t.innerHTML=dayHTML(view.date);
          m.querySelectorAll('.cf-more').forEach(x=>x.remove());m.querySelectorAll('.cf-tight').forEach(x=>{x.classList.remove('cf-tight');if(!x.className)x.removeAttribute('class')});
          m.querySelectorAll('.r-cam>[hidden],.r-pom>[hidden]').forEach(x=>x.hidden=false);   // « +N » des cases Camion / Pompe (calculé après coup)
          const A=[...t.content.childNodes],B=[...m.childNodes];return A.length===B.length&&A.every((x,i)=>x.isEqualNode(B[i]))}""")
        assert ok, f"écran différent d'une page neuve après : {js}"
    assert pg.errs == []


def test_saisie_en_cours_pas_effacee(ouvrir):
    pg = ouvrir()
    pg.evaluate("()=>{view.tab='adjuvants';render(true)}")
    champ = pg.query_selector("#main input:not([type=checkbox]):not([type=radio])")
    if champ:
        champ.click(); champ.type("ABC")
        pg.evaluate("()=>render()")
        assert champ.input_value().endswith("ABC")


# ---------- compléments ----------
def test_complements(ouvrir):
    pg = ouvrir()
    pg.evaluate(f"()=>{{view.date='{JOUR}';TODAY='{JOUR}';const o=byId('o19');o.tours.forEach(t=>{{t.s=1;t.p='AA'}});o.plus=false;render(true)}}")
    assert pg.evaluate("()=>statut(byId('o19'))") == "terminee"
    pg.click("#row-o19 .t-add"); pg.click("[data-pa=prevu]"); pg.wait_for_timeout(200)
    assert pg.evaluate("()=>[byId('o19').plus,statut(byId('o19'))]") == [True, "encours"]
    ordre = pg.evaluate("()=>[...document.querySelectorAll('#row-o19 .r-tours > *')].map(e=>e.classList.contains('t-plus')?'O':e.classList.contains('t-add')?'+':'t').join('')")
    assert ordre.endswith("O+"), ordre
    pg.click("#row-o19 .t-plus"); pg.click("[data-pa=add]"); pg.wait_for_timeout(200)
    pg.fill("#pk-v", "4"); pg.fill("#pk-t", "EF507VT"); pg.press("#pk-t", "Enter"); pg.wait_for_timeout(400)
    assert "Encore un complément" in pg.evaluate("()=>popEl.querySelector('.pop-h').textContent")
    pg.click("[data-pa=non]"); pg.wait_for_timeout(200)
    assert pg.evaluate("()=>[statut(byId('o19')),byId('o19').plus]") == ["terminee", False]


def test_terminee_a_la_main_retire_le_complement(ouvrir):
    pg = ouvrir()
    pg.evaluate(f"()=>{{view.date='{JOUR}';const o=byId('o19');o.plus=true;render(true);act('statut',document.body,o,{{}})}}")
    pg.evaluate("()=>{const b=[...popEl.querySelectorAll('[data-pa]')].find(b=>/Terminée/.test(b.textContent));b.click()}")
    pg.wait_for_timeout(200)
    if pg.locator("#pop [data-hold=cfok]").count():   # tours non chargés : confirmation (bouton maintenu)
        maintenir(pg)
    assert pg.evaluate("()=>[byId('o19').st,byId('o19').plus,!!document.querySelector('#row-o19 .t-add')]") == ["terminee", False, False]


# ---------- verrou et droits ----------
def test_verrou_bloque_la_commande(ouvrir):
    pg = ouvrir()
    jour(pg)
    pg.evaluate("()=>{peers=[{kind:'viewer',presence:{nom:'Morgan',role:'commercial',edit:'o19',editAt:Date.now()}}];render(true);openOrderForm(byId('o19'))}")
    pg.wait_for_timeout(200)
    assert pg.evaluate("()=>drawerEl.hidden") is True
    pg.evaluate("()=>{peers=[];render(true);openOrderForm(byId('o19'))}"); pg.wait_for_timeout(200)
    assert pg.evaluate("()=>drawerEl.hidden") is False


def test_tours_reserves_au_centraliste(ouvrir):
    for role, attendu in (("labo", False), ("commercial", False), ("centraliste", True)):
        pg = ouvrir(role)
        jour(pg)
        pg.evaluate("()=>act('addtour',document.body,byId('o19'),{})"); pg.wait_for_timeout(150)
        assert pg.evaluate("()=>!popEl.hidden") is attendu, role


def test_journee_cloturee_bloque_le_commercial(ouvrir):
    for role, attendu in (("commercial", True), ("centraliste", False)):
        pg = ouvrir(role)
        pg.evaluate(f"()=>{{day('{JOUR}').cloture={{by:'J',at:'18:00'}};view.date='{JOUR}';render(true);openOrderForm(byId('o19'))}}")
        pg.wait_for_timeout(200)
        assert pg.evaluate("()=>drawerEl.hidden") is attendu, role


def test_lecture_seule_ne_fait_que_consulter(ouvrir):
    pg = ouvrir("commercial")
    pg.evaluate(f"()=>{{ME={{email:'v@x',nom:'Paul',role:'lecture',actif:true}};document.body.classList.add('ro');view.date='{JOUR}';render(true)}}")
    visibles = pg.evaluate("()=>[...document.querySelectorAll('[data-act=menu],[data-act=chat]')].filter(e=>e.offsetParent).length")
    assert visibles == 0
    for sel in ("#row-o19 [data-act=formule]", "#row-o19 .r-client"):
        el = pg.query_selector(sel)
        if el:
            el.evaluate("e=>e.click()")
    pg.evaluate("()=>openOrderForm(null)"); pg.wait_for_timeout(200)
    assert pg.evaluate("()=>[popEl.hidden,drawerEl.hidden]") == [True, True]


# ---------- formulaire, modifications, paiements, labo ----------
def test_modification_du_commercial_detaillee(ouvrir):
    pg = ouvrir("commercial")
    jour(pg)
    n0 = pg.evaluate("()=>S.chantiers.length")
    pg.evaluate("()=>openOrderForm(byId('o19'))"); pg.wait_for_timeout(300)
    pg.fill("#f-h", "09:30"); pg.fill("#f-m3", "36")
    pg.evaluate("()=>document.getElementById('oform').requestSubmit()"); pg.wait_for_timeout(300)
    txt = pg.evaluate("()=>modTxt(byId('o19'))")
    assert "Heure" in txt and "36 m³" in txt
    assert pg.evaluate("()=>S.chantiers.length") == n0


def test_paiements_comptant(ouvrir):
    pg = ouvrir()
    oid = pg.evaluate("()=>{const o=S.orders.find(o=>o.pay&&!o.pay.paye);view.date=o.date;render(true);return o.id}")
    pg.click(f"#row-{oid} [data-act=pay]", button="right"); pg.wait_for_timeout(200)
    pg.fill('.pay-l[data-k="0"] .pay-m', "200"); pg.fill('.pay-l[data-k="0"] .pay-code', "4821")
    pg.click("[data-pa=add]"); pg.fill('.pay-l[data-k="1"] .pay-m', "150,50"); pg.select_option('.pay-l[data-k="1"] .pay-mode', "virement")
    pg.click(".pay-f [type=submit]"); pg.wait_for_timeout(200)
    p = pg.evaluate(f"()=>byId('{oid}').pay")
    assert p["paye"] is True and abs(sum(l["m"] for l in p["lignes"]) - 350.5) < 0.01


def test_formule_proposee_par_le_labo(ouvrir):
    pg = ouvrir("labo")
    oid = pg.evaluate("()=>{const o=S.orders.find(o=>attente(o.f));view.date=o.date;render(true);return o.id}")
    f0 = pg.evaluate(f"()=>byId('{oid}').f")
    pg.evaluate(f"()=>act('formule',document.querySelector('#row-{oid}')||document.body,byId('{oid}'),{{}})"); pg.wait_for_timeout(300)
    pg.fill("#fx-q", "25 20 s3 xc1"); pg.evaluate("()=>document.querySelector('#pop form.pf-fx').requestSubmit()"); pg.wait_for_timeout(200)
    assert pg.evaluate(f"()=>[byId('{oid}').f,!!byId('{oid}').fLabo]") == [f0, True]


# ---------- nuit ----------
def test_nuit_reprise_le_lendemain(ouvrir):
    pg = ouvrir()
    pg.evaluate(f"()=>{{S.orders.push(Object.assign(clone(byId('o19')),{{id:'onuit',date:'{JOUR}',h:'22:00'}}));view.date='2026-11-05';render(true)}}")
    pg.wait_for_timeout(200)
    assert pg.evaluate("()=>!!document.querySelector('#row-onuit.veille')")


# ---------- prise de poste ----------
def test_prise_de_poste_prenom_et_role_imposes(ouvrir):
    pg = ouvrir()
    pg.evaluate("()=>{ME={email:'m@x',nom:'Morgan',role:'commercial',actif:true};peers=[];showGate()}"); pg.wait_for_timeout(200)
    assert pg.evaluate("()=>document.querySelectorAll('#gate button.g2-person').length") == 0
    assert pg.evaluate("()=>[...document.querySelectorAll('#gate input[name=g-role]')].every(i=>i.disabled)")
    pg.evaluate("()=>gateSubmit(document.getElementById('gateform'))")
    assert pg.evaluate("()=>prefs.user") == {"nom": "Morgan", "role": "commercial"}


# ---------- mode d'emploi ----------
def test_mode_d_emploi(ouvrir):
    pg = ouvrir()
    pg.evaluate("()=>{prefs.aideOn=true;view.tab='aide';render(true)}"); pg.wait_for_timeout(200)
    txt = pg.evaluate("()=>document.getElementById('main').textContent")
    for t in ("Ce que chaque rôle peut faire", "Compte en lecture seule", "proposition du labo", "Paiements comptant", "Journée clôturée"):
        assert t in txt, t
    assert pg.errs == []


def test_mode_d_emploi_relie_a_l_ecran(ouvrir):
    pg = ouvrir()
    # chaque rubrique visée (animations, éléments de l'écran) existe vraiment
    manquants = pg.evaluate("""()=>{const T=new Set();AIDE.forEach(([,L])=>L.forEach(([,t])=>T.add(t)));
      return [...Object.keys(AIDE_ANIM),...AIDE_CIBLES.flatMap(([,...ts])=>ts)].filter(t=>!T.has(t))}""")
    assert manquants == []
    # « Qu'est-ce que c'est ? » : toucher l'étiquette paiement ouvre sa rubrique, sans rien modifier
    oid = pg.evaluate("()=>{const o=S.orders.find(o=>o.pay&&!o.pay.paye);view.date=o.date;render(true);return o.id}")
    pg.evaluate("()=>aidePickSet(true)")
    pg.click(f"#row-{oid} [data-act=pay]"); pg.wait_for_timeout(400)
    assert pg.evaluate("()=>view.tab") == "aide"
    assert pg.evaluate("()=>document.querySelector('.aide-d[open] summary').textContent") == "Paiements comptant"
    assert pg.evaluate(f"()=>byId('{oid}').pay.paye") is False
    assert pg.evaluate("()=>[aidePick,document.body.classList.contains('aide-pick')]") == [False, False]
    # rubrique avec exemple animé : on essaie dans l'exemple (pas de « Montrer sur l'écran »)
    assert pg.evaluate("()=>!!document.querySelector('.aide-d[open] .an[data-an]') && !document.querySelector('.aide-d[open] .aide-show')")
    ex = ".aide-d[data-t='Paiements comptant'] .an[data-an]"
    pg.click(ex); pg.click(ex + " .an-s.cur .an-go"); pg.wait_for_timeout(200)
    assert pg.evaluate("()=>anStep['Paiements comptant']") == 1
    # les rubriques ouvertes et l'étape de l'exemple restent après une mise à jour de l'écran
    pg.evaluate("()=>{render(true);render(true)}")
    assert pg.evaluate("()=>[document.querySelector('.aide-d[data-t=\"Paiements comptant\"]').open,[...document.querySelectorAll(\"[data-an='Paiements comptant'] .an-s\")].findIndex(x=>x.classList.contains('cur'))]") == [True, 1]
    # « Montrer sur l'écran » (rubrique sans exemple) : retour au planning, élément entouré
    pg.evaluate("()=>aideOuvrir('Carte du chantier')"); pg.wait_for_timeout(300)
    pg.click(".aide-d[data-t='Carte du chantier'] .aide-show"); pg.wait_for_timeout(400)
    assert pg.evaluate("()=>[view.tab,!!document.querySelector('[data-act=map].aide-spot'),!!document.querySelector('.aide-tip')]") == ["planning", True, True]
    # touche ? : active / Échap : annule
    pg.keyboard.press("?"); assert pg.evaluate("()=>aidePick") is True
    pg.keyboard.press("Escape"); assert pg.evaluate("()=>[aidePick,!!document.getElementById('aidepickbar')]") == [False, False]
    assert pg.errs == []


# ---------- formule rapide et chapes ----------
def test_formule_rapide_resistance_et_chape(ouvrir):
    pg = ouvrir()
    attendu = {"c16 d20 s3": "C16/20 D20 S3", "c20 d20 s4": "C20/25 D20 S4", "25 d20 s4 c1": "C25/30 D20 S4 XC1",
               "cem16": "Cemexa C16", "cem20": "Cemexa C20", "cemexa c20": "Cemexa C20"}
    for q, f in attendu.items():
        assert pg.evaluate(f"()=>FX.line({q!r})") == f, q


def test_chape_jamais_chargee_au_maximum(ouvrir):
    pg = ouvrir()
    assert pg.evaluate("()=>[capOf('','Cemexa C16'),capOf('2SP4','Cemexa C20'),capOf('','C25/30 D20 S4 XC1'),capOf('SP4','C25/30 D20 S4')]") == [7, 3.5, 7.5, 4]
    assert pg.evaluate("()=>genTours(20,capOf('','Cemexa C16')).map(t=>t.v)") == [7, 7, 6]
    # Agilia : plein par défaut ; chape réduite par défaut
    assert pg.evaluate("()=>[capOf('','Agilia MI Dallage SF2'),capOf('','Agilia Chape Nivel')]") == [7.5, 7]
    # formule changée en chape : les tours pas encore chargés sont recalculés, le tour chargé reste
    r = pg.evaluate("()=>{const o=byId('o19');o.tours.forEach(t=>t.s=0);o.tours[0].s=1;const m=total(o),v0=o.tours[0].v;const f0=o.f;o.f='Cemexa C16';reCap(o,f0);return [total(o)===m,o.tours[0].v===v0&&o.tours[0].s===1,o.tours.slice(1).every(t=>t.v<=7)]}")
    assert r == [True, True, True]


# ---------- état de la base Supabase ----------
def test_etat_de_la_base(ouvrir):
    import pathlib, re
    sql = sorted(p.name for p in (pathlib.Path(__file__).parent.parent / "supabase").glob("[0-9]*.sql"))
    pg = ouvrir()
    # le planning connaît tous les scripts, et attend le dernier
    assert pg.evaluate("()=>Object.values(BASE_F).sort()") == sql
    assert pg.evaluate("()=>BASE_V") == int(sql[-1][:2])
    cas = {"ok": "{data:{version:BASE_V,manque:[]}}", "13": "{data:{version:BASE_V,manque:['13']}}", "absent": "{error:{code:'PGRST202'}}"}
    res = {}
    for k, r in cas.items():
        res[k] = pg.evaluate(f"""async()=>{{ME={{email:'a@x',nom:'A',role:'admin',actif:true}};SB={{rpc:async()=>({r})}};BASE_ETAT=null;await baseCheck();
            return [BASE_ETAT.manque,baseHTML().replace(/<[^>]*>/g,'')]}}""")
    assert res["ok"][0] == [] and "à jour" in res["ok"][1]
    assert res["13"][0] == ["13"] and "13_reglages_commercial.sql" in res["13"][1]
    assert res["absent"][0] == [str(BASE_V := pg.evaluate("()=>BASE_V"))] and sql[-1] in res["absent"][1]
    # pas d'appel pour un compte non admin
    assert pg.evaluate("async()=>{ME={email:'c@x',nom:'C',role:'centraliste',actif:true};let n=0;SB={rpc:async()=>{n++;return {data:null}}};await baseCheck();return n}") == 0


# ---------- erreurs du planning ----------
def test_erreurs_envoyees_aux_admins(ouvrir):
    pg = ouvrir()
    pg.evaluate("""()=>{window._env=[];ME={email:'m@x',nom:'Morgan',role:'commercial',actif:true};
      SB={rpc:async(f,a)=>{_env.push([f,a.p]);return {data:null}}};localStorage.removeItem('plb-erreurs')}""")
    for _ in range(3):
        pg.evaluate("()=>setTimeout(()=>{throw new Error('boum dans le planning')})")
    pg.evaluate("()=>setTimeout(()=>{throw new Error('ResizeObserver loop limit exceeded')})")
    pg.evaluate("()=>{Promise.reject(new Error('promesse ratée'))}")
    pg.wait_for_timeout(400)
    env = pg.evaluate("()=>_env")
    msgs = [p["msg"] for f, p in env]
    assert all(f == "erreur_log" for f, _ in env)
    assert msgs.count("Error: boum dans le planning") == 1 and "Error: promesse ratée" in msgs   # une seule fois, rejets de promesse aussi
    assert not any("ResizeObserver" in m for m in msgs)                              # bruit ignoré
    p = env[0][1]
    assert p["nom"] == "JO" and p["version"].startswith("app") and p["vue"].startswith("planning") and "boum" in p["pile"]
    assert set(p) <= {"msg", "src", "pile", "vue", "version", "appareil", "nom", "at"}  # rien d'autre (pas de commande)
    # hors connexion : gardée sur l'appareil, envoyée au retour
    pg.evaluate("()=>{SB=null;setTimeout(()=>{throw new Error('erreur hors ligne')})}"); pg.wait_for_timeout(200)
    assert pg.evaluate("()=>errQueue().map(e=>e.msg)") == ["Error: erreur hors ligne"]
    pg.evaluate("()=>{SB={rpc:async(f,a)=>{_env.push([f,a.p]);return {data:null}}}}")
    pg.evaluate("async()=>{await errFlush()}")
    assert pg.evaluate("()=>[errQueue().length,_env.some(([,p])=>p.msg==='Error: erreur hors ligne')]") == [0, True]


def test_erreurs_dans_l_administration(ouvrir):
    pg = ouvrir()
    html = pg.evaluate("""async()=>{const d=document.createElement('div');d.id='err-box';document.body.appendChild(d);
      const rows=[{at:new Date().toISOString(),nom:'Morgan',role:'commercial',msg:'TypeError: x is undefined',src:'/app.js:1:2',pile:'at f (app.js:1:2)',vue:'planning/jour',version:'app 31',appareil:'Mozilla',n:3},
                  {at:new Date().toISOString(),nom:'Léa',role:'labo',msg:'TypeError: x is undefined',n:1},{at:new Date().toISOString(),nom:'Paul',role:'lecture',msg:'Autre',n:1}];
      SB={from:()=>({select:()=>({order:()=>({limit:async()=>({data:rows})})})})};await errLoadImpl();return d.textContent}""")
    assert "5 erreurs ces 7 derniers jours" in html and "2 différentes" in html and "4×" in html and "Morgan, Léa" in html
    vide = pg.evaluate("async()=>{SB={from:()=>({select:()=>({order:()=>({limit:async()=>({data:[]})})})})};await errLoadImpl();return document.getElementById('err-box').textContent}")
    assert "Aucune erreur" in vide
    assert pg.errs == []


# ---------- téléphone : la fenêtre de formule défile au doigt ----------
def test_formule_defile_au_doigt_apres_le_menu_plus(ouvrir):
    pg = ouvrir(tel=True)
    # ouvrir le compte depuis « Plus » (fenêtre en feuille), puis la refermer
    pg.evaluate("()=>{view.date='2026-11-04';render(true);navMore(document.querySelector('.side .nav-b')||document.body)}"); pg.wait_for_timeout(500)
    pg.evaluate("()=>document.querySelector('.sheet-scrim [data-me]').click()"); pg.wait_for_timeout(700)
    assert pg.evaluate("()=>popEl.classList.contains('as-sheet')")
    pg.evaluate("()=>closePop()"); pg.wait_for_timeout(500)
    pg.evaluate("()=>act('formule',document.querySelector('#row-o19')||document.body,byId('o19'),{})"); pg.wait_for_timeout(600)
    bloque = pg.evaluate("""()=>{const p=popEl,t=p.querySelector('.pf-fx')||p;const r=t.getBoundingClientRect();
      const tc=y=>new Touch({identifier:1,target:t,clientX:r.left+20,clientY:y});
      t.dispatchEvent(new TouchEvent('touchstart',{bubbles:true,cancelable:true,touches:[tc(r.top+200)],changedTouches:[tc(r.top+200)]}));
      const m=new TouchEvent('touchmove',{bubbles:true,cancelable:true,touches:[tc(r.top+120)],changedTouches:[tc(r.top+120)]});t.dispatchEvent(m);
      const m2=new TouchEvent('touchmove',{bubbles:true,cancelable:true,touches:[tc(r.top+260)],changedTouches:[tc(r.top+260)]});t.dispatchEvent(m2);
      t.dispatchEvent(new TouchEvent('touchend',{bubbles:true,cancelable:true,touches:[],changedTouches:[tc(r.top+260)]}));
      return [m.defaultPrevented,m2.defaultPrevented,p.hidden,getComputedStyle(p).overflowY]}""")
    assert bloque == [False, False, False, "auto"]


# ---------- clic droit sur le cubage ----------
def test_clic_droit_cubage(ouvrir):
    pg = ouvrir()
    pg.evaluate("()=>{view.date='2026-11-04';const o=byId('o19');o.tours.forEach(t=>{t.s=0;delete t.p});o.tours[0].s=1;o.tours[0].p='AA';o.plus=false;render(true)}")
    pg.click("#row-o19 .r-vol", button="right"); pg.wait_for_timeout(300)
    pg.fill("#pf0", "22,5"); pg.check("#pf1"); pg.evaluate("()=>popEl.querySelector('form').requestSubmit()"); pg.wait_for_timeout(300)
    assert "30 m³ → 22,5+ m³" in pg.inner_text("#pop")          # double validation
    pg.click("#pop >> text=Oui, changer le cubage"); pg.wait_for_timeout(300)
    r = pg.evaluate("()=>{const o=byId('o19');return [total(o),o.plus,o.tours[0].s,o.tours[0].p,document.querySelector('#row-o19 .r-vol').textContent.replace(/\\s/g,'')]}")
    assert r[0] == 22.5 and r[1] is True and r[2] == 1 and r[3] == "AA" and r[4].endswith("/22,5+")
    # plus petit que le déjà chargé : refusé
    v0 = pg.evaluate("()=>byId('o19').tours[0].v")
    pg.click("#row-o19 .r-vol", button="right"); pg.wait_for_timeout(300)
    pg.fill("#pf0", "1"); pg.uncheck("#pf1"); pg.evaluate("()=>popEl.querySelector('form').requestSubmit()"); pg.wait_for_timeout(300)
    assert pg.evaluate("()=>total(byId('o19'))") == 22.5
    pg.fill("#pf0", str(v0).replace('.', ',')); pg.evaluate("()=>popEl.querySelector('form').requestSubmit()"); pg.wait_for_timeout(300)
    pg.click("#pop >> text=Oui, changer le cubage"); pg.wait_for_timeout(300)
    assert pg.evaluate("()=>[total(byId('o19')),byId('o19').plus,document.querySelector('#row-o19 .r-vol').textContent.includes('+')]") == [v0, False, False]
    # réservé au centraliste
    pg2 = ouvrir("commercial"); pg2.evaluate("()=>{view.date='2026-11-04';render(true)}")
    pg2.click("#row-o19 .r-vol", button="right"); pg2.wait_for_timeout(300)
    assert pg2.evaluate("()=>popEl.hidden")
    assert pg.errs == [] and pg2.errs == []


# ---------- encadrés du haut : même largeur, deux lignes sur écran moyen ----------
def test_encadres_du_haut(ouvrir):
    for w, deux_lignes in ((1920, False), (1366, False), (1100, True)):
        pg = ouvrir(w=w, h=900)
        jour(pg)   # un jour de semaine (le week-end fermé, les encadrés sont masqués)
        L = pg.evaluate("()=>[...document.querySelectorAll('#head .hb-w')].map(e=>{const r=e.getBoundingClientRect();return [Math.round(r.width),Math.round(r.top)]})")
        if deux_lignes:
            assert L[0][1] == L[1][1] and L[2][1] > L[0][1], (w, L)
        else:
            assert max(x[0] for x in L) - min(x[0] for x in L) <= 2, (w, L)


# ---------- tirettes : régler la largeur de chaque encadré du haut ----------
def test_effacer_erreurs_garde_la_confirmation(ouvrir):
    pg = ouvrir(w=1440, h=900); jour(pg)
    pg.evaluate("""()=>{ME={email:'a@x',nom:'A',role:'admin',actif:true};const q={select:()=>q,gte:()=>q,order:()=>q,limit:async()=>({data:[{at:new Date().toISOString(),msg:'TypeError: x',nom:'A',n:1}],error:null}),delete:()=>({gt:async()=>({error:null})})};SB={from:()=>q,rpc:async()=>({data:null})};openConfig();if(!document.getElementById('err-box')){const b=document.createElement('div');b.id='err-box';drawerEl.querySelector('.dr-body,.drawer-b,section,div').appendChild(b)}errLoad()}""")
    pg.wait_for_timeout(600)
    assert pg.locator("#err-clear").count() == 1
    pg.locator("#err-clear").scroll_into_view_if_needed(); pg.click("#err-clear"); pg.wait_for_timeout(300)
    assert not pg.evaluate("()=>popEl.hidden")            # la confirmation reste ouverte
    assert pg.errs == []


def test_administration_mise_a_jour_sans_rechargement(ouvrir):
    pg = ouvrir(w=1440, h=900); jour(pg)
    pg.evaluate("()=>openConfig()"); pg.wait_for_timeout(500)
    avant = pg.evaluate("()=>{const d=document.querySelector('#drawer .drawer');d.scrollTop=400;return d.scrollTop}"); pg.wait_for_timeout(100)
    pg.evaluate("()=>openConfig()"); pg.wait_for_timeout(100)
    r = pg.evaluate("()=>{const d=document.querySelector('#drawer .drawer');return [d.scrollTop,getComputedStyle(d).animationName,drawerEl.classList.contains('re')]}")
    assert avant > 300 and abs(r[0] - avant) <= 40 and r[1] == "none" and r[2]          # même position, pas de nouvelle animation
    pg.evaluate("()=>closeDrawer()"); pg.evaluate("()=>openConfig()"); pg.wait_for_timeout(50)
    assert not pg.evaluate("()=>drawerEl.classList.contains('re')")   # vraie ouverture : animation normale
    assert pg.errs == []


def test_semi_tours_recus_visibles_si_place(ouvrir):
    for w, fit in ((1920, True), (1100, True)):
        pg = ouvrir(w=w, h=900); jour(pg)
        pg.evaluate("()=>{const d=day(view.date);d.semis=[{nom:'Semi 1',h:'07:00',tours:[{prod:'0/4L',carr:'CALLAS',s:1},{prod:'0/4L',carr:'CALLAS',s:1},{prod:'6/20',carr:'CALLAS',s:0}]}];render(true)}"); pg.wait_for_timeout(300)
        assert pg.evaluate("()=>[...document.querySelectorAll('#head .sl:not(.cim) .s-t')].filter(x=>x.offsetParent).length") == 3
        assert pg.locator("#head .sl:not(.cim) .s-more").evaluate("e=>getComputedStyle(e).display") == "none"
        assert pg.errs == []


def test_reporter_commande(ouvrir):
    pg = ouvrir(w=1440, h=900); jour(pg)
    d = pg.evaluate("()=>{let d=view.date;for(let i=0;i<10;i++){d=addDays(d,1);if(!isWE(d))return d}}")
    # rien de chargé : toute la commande change de jour, la pompe repasse à réserver
    oid = pg.evaluate("()=>{const o=S.orders.find(o=>o.date===view.date&&o.kind==='cmd'&&!TR(o).some(t=>t.s));o.pompe={t:'36',f:'Fica',ml:0,bon:true,resa:'ok'};return o.id}")
    pg.evaluate(f"()=>reportPop(document.getElementById('row-{oid}'),'{oid}','{d}')"); pg.wait_for_timeout(300)
    assert pg.locator("#pop input[name=rep-p]").count() == 2
    pg.evaluate("()=>popEl.querySelector('form.rep-f').requestSubmit()"); pg.wait_for_timeout(300)
    assert pg.evaluate(f"()=>[byId('{oid}').date,byId('{oid}').pompe.resa]") == [d, "todo"]
    # des tours chargés : la suite devient une commande le jour choisi
    oid2 = pg.evaluate("()=>{const o=S.orders.find(o=>o.date===view.date&&o.kind==='cmd'&&TR(o).length>1);o.tours.forEach(t=>t.s=0);o.tours[0].s=1;return o.id}")
    n0 = pg.evaluate("()=>S.orders.length")
    pg.evaluate(f"()=>reportPop(document.getElementById('row-{oid2}'),'{oid2}','{d}')"); pg.wait_for_timeout(300)
    pg.evaluate("()=>popEl.querySelector('form.rep-f').requestSubmit()"); pg.wait_for_timeout(300)
    r = pg.evaluate(f"()=>{{const o=byId('{oid2}'),n=S.orders.find(x=>x.suite==='{oid2}');return [S.orders.length,o.tours.length,n&&n.date,n&&n.tours.every(t=>!t.s)]}}")
    assert r[0] == n0 + 1 and r[1] == 1 and r[2] == d and r[3]
    assert pg.errs == []


def test_fiche_commande_retours_du_2_decembre(ouvrir):
    pg = ouvrir(w=1920, h=1080); jour(pg)
    pg.evaluate("()=>openOrderForm()"); pg.wait_for_timeout(500)
    # client : aucune liste au clic, propositions après 2 lettres, pas de flèche (pas de datalist)
    assert pg.locator("#f-cl").get_attribute("list") is None
    pg.click("#f-cl"); pg.wait_for_timeout(150)
    assert pg.locator(".sug").count() == 0
    pg.keyboard.type("ba"); pg.wait_for_timeout(200)
    assert 0 < pg.locator(".sug .sug-i").count() <= 8
    pg.keyboard.press("ArrowDown"); pg.keyboard.press("Enter"); pg.wait_for_timeout(150)
    assert pg.locator(".sug").count() == 0 and len(pg.input_value("#f-cl")) > 2
    # dérogation : précision cachée tant que « pas de dérogation »
    assert pg.locator("#f-accn-w").is_hidden() and pg.locator(".f-acc").is_hidden()
    pg.locator("input[name=f-der][value=attente]").check(force=True); pg.wait_for_timeout(100)
    assert pg.locator("#f-accn-w").is_visible()
    # pompe sur la ligne du type de camion ; chargé à … m³ max
    assert pg.locator(".cam-l #f-pp").count() == 1 and "m³ max" in pg.locator(".mpc").inner_text().lower()
    assert "ce que dit le client" not in pg.locator("#fx-q").get_attribute("placeholder")
    pg.evaluate("()=>closeDrawer()")
    # ordre des parties réglé par la centrale
    pg.evaluate("()=>{S.config.formOrd=['Où','Qui'];openOrderForm()}"); pg.wait_for_timeout(400)
    assert pg.evaluate("()=>[...document.querySelectorAll('#oform .dr-b>.q .ql')].slice(0,3).map(x=>x.firstChild.textContent.trim())") == ["Où", "Qui", "Quoi"]
    assert pg.errs == []


def test_journal_entretien_et_evenement(ouvrir):
    pg = ouvrir(w=1920, h=1080); jour(pg)
    pg.click("#head [data-act=ev-add]"); pg.wait_for_timeout(300)
    assert pg.locator("#pop .pop-h").inner_text() == "Événement du jour"
    pg.locator("#pop [data-pre]").first.click(); pg.wait_for_timeout(100)
    pg.fill("#j-t", pg.input_value("#j-t") + " (2 camions)"); pg.fill("#j-h", "10:00")
    pg.evaluate("()=>popEl.querySelector('form.j-f').requestSubmit()"); pg.wait_for_timeout(300)
    assert pg.evaluate("()=>day(view.date).events.some(e=>/\\(2 camions\\)/.test(e.t)&&e.h==='10:00')")
    pg.click("#head [data-act=pass-add]"); pg.wait_for_timeout(300)
    pg.fill("#j-t", "Graissage malaxeur"); pg.fill("#j-f", "Marco")
    pg.evaluate("()=>popEl.querySelector('form.j-f').requestSubmit()"); pg.wait_for_timeout(300)
    p = pg.evaluate("()=>day(view.date).passation.slice(-1)[0]")
    assert p["t"] == "Graissage malaxeur" and p["fait"] == "Marco" and p["on"] and "by" not in p
    assert pg.errs == []


def test_lignes_carte_sur_adresse_et_listes(ouvrir):
    pg = ouvrir(w=1920, h=1080); jour(pg)
    pg.evaluate("()=>{prefs.vue='detail';render(true)}"); pg.wait_for_timeout(300)
    assert pg.locator(".row .r-ch span.r-site").count() >= 1 and pg.locator(".row span.r-site[data-act]").count() == 0
    assert pg.locator(".row .r-det .r-adr[data-act=map]").count() >= 1
    oid = pg.evaluate("()=>{const o=S.orders.find(o=>o.date===view.date&&o.kind==='cmd');o.pompe={t:'36',f:'Fica',ml:0,bon:false,resa:'todo'};render(true);return o.id}")
    pg.hover(f"#row-{oid} .r-pom"); pg.wait_for_timeout(700)
    assert pg.locator("#plist").count() == 1 and "Fica" in pg.locator("#plist").inner_text()
    pg.hover(f"#row-{oid} .r-cam"); pg.wait_for_timeout(700)
    assert "Camion" in pg.locator("#plist").inner_text()
    assert pg.evaluate(f"()=>!document.getElementById('row-{oid}').hasAttribute('title')")
    assert pg.errs == []


def test_bandeau_hors_ligne(ouvrir):
    pg = ouvrir(w=1920, h=1080); jour(pg)
    pg.evaluate("()=>{MODE='shared';sync.online=false;pending['orders/x']={body:{},j:''};renderSync()}"); pg.wait_for_timeout(100)
    b = pg.locator("#off-band")
    assert b.count() == 1 and "hors ligne" in b.inner_text().lower() and "1 modification en attente" in b.inner_text()
    pg.evaluate("()=>{delete pending['orders/x'];sync.online=true;sync.last=new Date();renderSync()}"); pg.wait_for_timeout(100)
    assert pg.locator("#off-band").count() == 0
    pg.evaluate("()=>{MODE='local';renderSync()}")
    assert pg.errs == []


def test_pas_de_bulle_geante_et_menage(ouvrir):
    pg = ouvrir(w=1920, h=1080); jour(pg)
    pg.hover("#main", position={"x": 600, "y": 5}); pg.wait_for_timeout(100)
    assert not pg.evaluate("()=>document.getElementById('main').hasAttribute('title')")
    assert pg.evaluate("()=>[...document.querySelectorAll('#main [title]')].every(e=>e.title.length<300)")
    # ménage : un chantier sans commande depuis plus de 12 mois disparaît des listes, son nom reste pour l'archive
    r = pg.evaluate("""()=>{const o=S.orders[0];const ch=S.chantiers.find(c=>c.id===o.ch);S.orders.forEach(x=>{if(x.ch===ch.id)x.date='2024-01-05'});prefs.menage='';menage();return [S.chantiers.some(c=>c.id===ch.id),chan(ch.id)&&chan(ch.id).nom===(ch.nom||''),prefs.menage===TODAY]}""")
    assert r == [False, True, True]
    assert pg.errs == []


def test_panneau_fenetre_native(ouvrir):
    pg = ouvrir(w=1440, h=900); jour(pg)
    pg.evaluate("()=>openOrderForm()"); pg.wait_for_timeout(500)
    assert pg.evaluate("()=>drawerEl.tagName==='DIALOG'&&drawerEl.open&&drawerEl.matches(':modal')")
    # petite fenêtre ouverte depuis le panneau : dedans, donc utilisable
    pg.evaluate("()=>document.querySelector('#f-cl').scrollIntoView({block:'center'})")
    pg.evaluate("()=>openPop(document.querySelector('#f-cl'),'<div class=\"pop-h\">Test</div><button class=\"pop-b\" data-pa=\"x\">OK</button>',{x(){window._ok=1}})"); pg.wait_for_timeout(200)
    assert pg.evaluate("()=>popEl.parentElement===drawerEl")
    pg.click("#pop [data-pa=x]"); pg.wait_for_timeout(200)
    assert pg.evaluate("()=>window._ok===1&&popEl.hidden")
    # message affiché au-dessus du panneau
    pg.evaluate("()=>toast('Bonjour')")
    assert pg.evaluate("()=>[...drawerEl.querySelectorAll(':scope>.toast')].length") >= 1
    # Échap : ferme le panneau, la page reprend la main
    pg.keyboard.press("Escape"); pg.wait_for_timeout(500)
    assert pg.evaluate("()=>!drawerEl.open&&popEl.parentElement===document.body")
    # geste « retour » du téléphone (demande de fermeture) : le panneau se ferme proprement
    pg.evaluate("()=>openConfig()"); pg.wait_for_timeout(400)
    pg.evaluate("()=>drawerEl.dispatchEvent(new Event('cancel',{cancelable:true}))"); pg.wait_for_timeout(500)
    assert pg.evaluate("()=>!drawerEl.open")
    assert pg.errs == []


def test_fenetres_ancrees_et_listes_au_clavier(ouvrir):
    pg = ouvrir(w=1440, h=900); jour(pg)
    oid = pg.evaluate("()=>{const o=S.orders.find(o=>o.date===view.date&&o.kind==='cmd');o.pompe={t:'36',f:'Fica',ml:0,bon:false,resa:'ok'};render(true);return o.id}")
    pg.click(f"#row-{oid} .r-menu"); pg.wait_for_timeout(300)
    if pg.evaluate("()=>ANCRE"):
        assert pg.evaluate("()=>popEl.classList.contains('ancre')")
        r = pg.evaluate("()=>{const p=popEl.getBoundingClientRect();return [p.left>=0,p.right<=innerWidth,p.top>=0,p.bottom<=innerHeight]}")
        assert r == [True, True, True, True]          # toujours dans l'écran
    pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
    assert pg.evaluate("()=>popEl.hidden&&!document.querySelector('[style*=anchor-name]')")
    # liste de la pompe au clavier (Tab), fermée avec Échap
    pg.focus(f"#row-{oid} .r-fo button"); pg.keyboard.press("Tab")
    for _ in range(4):
        if pg.evaluate(f"()=>document.querySelector('#row-{oid} .r-pom').contains(document.activeElement)"): break
        pg.keyboard.press("Tab")
    pg.wait_for_timeout(600)
    assert pg.locator("#plist").count() == 1 and "Fica" in pg.locator("#plist").inner_text()
    pg.keyboard.press("Escape"); pg.wait_for_timeout(100)
    assert pg.locator("#plist").count() == 0
    assert pg.errs == []


def test_reglages_telephone_pleine_largeur(ouvrir):
    pg = ouvrir(tel=True); jour(pg)
    pg.evaluate("()=>navMore(document.querySelector('.side .nav-b')||document.body)"); pg.wait_for_timeout(500)
    pg.click(".sheet-scrim [data-me]"); pg.wait_for_timeout(700)
    w = pg.evaluate("()=>[popEl.classList.contains('as-sheet'),popEl.classList.contains('ancre'),Math.round(popEl.getBoundingClientRect().width),innerWidth]")
    assert w[0] and not w[1] and w[2] >= w[3] - 2, w
    assert pg.errs == []


def test_glisser_encadre_apres_tirette(ouvrir):
    pg = ouvrir(w=1920, h=900); jour(pg)
    # largeurs réglées puis déplacement d'un encadré : pas de plantage
    pg.evaluate("()=>{const L=layoutGet();L.w.ech=1.6;saveMyLayout(L);applyLayout(L);applyLayout({order:['vie','ech','agg'],pos:'top'})}")
    assert pg.evaluate("()=>document.getElementById('head').style.gridTemplateColumns").count("fr") == 3
    assert pg.errs == []


def test_tirettes_largeur_encadres(ouvrir):
    pg = ouvrir(w=1920, h=900)
    jour(pg)
    larg = "()=>[...document.querySelectorAll('#head .hb-w')].sort((a,b)=>a.getBoundingClientRect().left-b.getBoundingClientRect().left).map(e=>Math.round(e.getBoundingClientRect().width))"
    assert pg.locator("#head .hd-grip").count() == 2
    a = pg.evaluate(larg)
    g = pg.locator("#head .hd-grip").first.bounding_box()
    x, y = g["x"] + g["width"] / 2, g["y"] + g["height"] / 2
    pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x + 150, y, steps=6)
    assert pg.locator("#head .hd-grip").first.bounding_box()["x"] > g["x"] + 100   # la tirette suit la souris
    pg.mouse.up(); pg.wait_for_timeout(200)
    b = pg.evaluate(larg)
    assert b[0] > a[0] + 100 and b[1] < a[1] - 100 and abs(b[2] - a[2]) <= 3, (a, b)
    assert pg.evaluate("()=>layoutGet().w.ech") > 1.2    # gardé pour l'utilisateur
    pg.evaluate("()=>render(true)"); pg.wait_for_timeout(200)
    assert abs(pg.evaluate(larg)[0] - b[0]) <= 3          # survit au re-rendu
    pg.locator("#head .hd-grip").first.dblclick(); pg.wait_for_timeout(200)
    c = pg.evaluate(larg)
    assert max(c) - min(c) <= 3, c                         # double-clic : largeurs égales
    pg2 = ouvrir(w=1100, h=900); jour(pg2)
    assert pg2.locator("#head .hd-grip").count() == 0      # deux lignes : pas de tirettes
    assert pg.errs == [] and pg2.errs == []


# ---------- sélectionner du texte dans un panneau ne le ferme pas ----------
def test_selection_texte_ne_ferme_pas_le_panneau(ouvrir):
    pg = ouvrir(w=1440, h=900)
    pg.evaluate("()=>openConfig()"); pg.wait_for_timeout(400)
    assert not pg.evaluate("()=>drawerEl.hidden")
    inp = pg.locator("#drawer input[type=text], #drawer input:not([type])").first
    bx = inp.bounding_box()
    pg.mouse.move(bx["x"] + 5, bx["y"] + bx["height"] / 2); pg.mouse.down()
    pg.mouse.move(5, bx["y"] + bx["height"] / 2, steps=8); pg.mouse.up(); pg.wait_for_timeout(300)
    assert not pg.evaluate("()=>drawerEl.hidden")
    pg.mouse.click(5, 450); pg.wait_for_timeout(300)        # un vrai clic sur le fond ferme toujours
    assert pg.evaluate("()=>drawerEl.hidden")
    assert pg.errs == []


# ---------- liants : réglés dans l'Administration, choisis dans les agrégats ----------
def test_liants_administration_et_agregats(ouvrir):
    pg = ouvrir(w=1440, h=900); jour(pg)
    pg.evaluate("()=>{S.config.liants=[{n:'52,5N',cat:'ciment'},{n:'LAITIER X',cat:'addition'}];openConfig()}"); pg.wait_for_timeout(400)
    # anciens liants repris dans Formules › Liants, rangés par catégorie
    noms = pg.evaluate("()=>FX.getCfg().cims.map(c=>c.n+':'+(c.t||'base'))")
    assert "52,5N:base" in noms and "LAITIER X:add" in noms
    G = pg.evaluate("()=>[...document.querySelectorAll('#fx-adm .cim-g')].map(e=>e.textContent)")
    assert G[:2] == ["// Ciments", "// Additions minérales"]
    opts = pg.evaluate("()=>[...document.querySelector('#fx-adm [data-ct]').options].map(o=>o.textContent)")
    assert opts == ["BASE", "SR", "SR PM", "ADDITION MINERALE", "ADDITIF", "AUTRE LIANT"]
    assert pg.locator("#fx-adm .lia-fx, #cfg-liants").count() == 0
    # type renommé sous la liste
    pg.locator("#fx-adm [data-tl='4']").fill("ADJUVANT CIMENT"); pg.locator("#fx-adm [data-tl='4']").dispatch_event("change"); pg.wait_for_timeout(300)
    assert pg.evaluate("()=>FX.types().find(t=>t.k==='adj').l") == "ADJUVANT CIMENT"
    assert pg.locator("#fx-adm .ctypes input").count() == 6 and pg.locator("#fx-adm .ctypes [data-tg]").count() == 0   # une case par type
    pg.click("#fxc-add-t"); pg.wait_for_timeout(300)
    assert pg.locator("#fx-adm .ctypes input").count() == 7
    pg.locator("#fx-adm .ctypes .ct-r:last-child .x").click(); pg.wait_for_timeout(300)
    assert pg.locator("#fx-adm .ctypes input").count() == 6
    pg.evaluate("()=>closeDrawer()"); pg.wait_for_timeout(200)
    pg.click("#head [data-act=cim-add]"); pg.wait_for_timeout(300)
    G = pg.evaluate("()=>[...popEl.querySelectorAll('optgroup')].map(g=>[g.label,[...g.children].map(o=>o.textContent)])")
    assert G[0][0] == "Ciments" and all("cde" not in o for g in G for o in g[1])   # que les liants
    assert any(g[0] == "Additions minérales" and "LAITIER X" in g[1] for g in G)
    pg.select_option("#pf0", "LAITIER X")
    pg.evaluate("()=>popEl.querySelector('form').requestSubmit()"); pg.wait_for_timeout(300)
    assert pg.evaluate("()=>day(view.date).ciments.map(c=>c.prod)") == ["LAITIER X"]
    assert pg.errs == []


# ---------- état de la formule : en attente, compo labo, produit commercial ----------
def test_etat_formule_et_demandes(ouvrir):
    pg = ouvrir(w=1440, h=900); jour(pg)
    oid = pg.evaluate("()=>S.orders.find(o=>o.date===view.date&&o.kind==='cmd'&&!o.fst).id")
    pg.evaluate(f"()=>openOrderForm(byId('{oid}'))"); pg.wait_for_timeout(500)
    pg.check("input[name=f-fst][value=prod]"); pg.evaluate("()=>document.querySelector('#oform').requestSubmit()"); pg.wait_for_timeout(500)
    d = pg.evaluate(f"()=>S.demandes.filter(d=>d.oid==='{oid}'&&d.auto==='fst').map(d=>d.pour).sort()")
    assert d == ["commercial", "labo"]
    assert pg.locator(f"#row-{oid} .fst").inner_text() == "PRODUIT À CRÉER"
    pg.click(f"#row-{oid} .fst"); pg.wait_for_timeout(300)
    pg.click("#pop [data-k=ok]"); pg.wait_for_timeout(300)
    assert pg.evaluate(f"()=>[byId('{oid}').fst,S.demandes.filter(d=>d.oid==='{oid}'&&d.auto==='fst').every(d=>d.done)]") == ["ok", True]
    assert pg.locator(f"#row-{oid} .fst").count() == 0
    # en attente : formule vide acceptée
    pg.evaluate("()=>openOrderForm()"); pg.wait_for_timeout(500)
    assert pg.evaluate("()=>document.querySelector('input[name=f-fst]:checked').value") == "ok"
    assert pg.errs == []


def test_etat_formule_depuis_la_formule(ouvrir):
    pg = ouvrir(w=1440, h=900); jour(pg)
    oid = pg.evaluate("()=>{const o=S.orders.find(o=>o.date===view.date&&o.kind==='cmd');o.fst='compo';o.fLabo={f:'C25/30 D20 S4 XC1',by:'LABO'};render(true);return o.id}")
    pg.click(f"#row-{oid} [data-act=formule]"); pg.wait_for_timeout(400)
    assert pg.locator("#pop .pf-flabo [data-pa=flabo]").count() == 1      # proposition du labo, à appliquer
    pg.locator("#pop input[name=pf-fst][value=ok]").check(force=True)
    pg.click("#pop form.pf-fx button[type=submit]", force=True); pg.wait_for_timeout(300)
    if not pg.evaluate("()=>popEl.hidden"):
        pg.click("#pop .btn.primary, #pop [data-pa=ok]", force=True); pg.wait_for_timeout(300)
    assert pg.evaluate(f"()=>byId('{oid}').fst") == "ok"
    assert pg.errs == []


def test_etat_formule_labo_propose(ouvrir):
    pg = ouvrir("labo"); jour(pg)
    oid = pg.evaluate("()=>{const o=S.orders.find(o=>o.date===view.date&&o.kind==='cmd');o.fst='compo';render(true);return o.id}")
    pg.click(f"#row-{oid} .fst"); pg.wait_for_timeout(400)
    assert pg.evaluate("()=>!!popEl.querySelector('#pf-fx')")       # le labo propose la formule
    assert pg.errs == []


# ---------- infos préfabriquées : réglées dans l'Administration ----------
def test_infos_prefabriquees_admin(ouvrir):
    pg = ouvrir(w=1440, h=900); jour(pg)
    pg.evaluate("()=>openConfig()"); pg.wait_for_timeout(300)
    pg.fill("#cf-in", "Pompe en bout de rue"); pg.click("[data-cfgform=infos] button"); pg.wait_for_timeout(300)
    pg.evaluate("()=>{S.config.infos=S.config.infos.filter(x=>x!=='Retard 1 h');closeDrawer()}"); pg.wait_for_timeout(200)
    pg.evaluate("()=>openOrderForm()"); pg.wait_for_timeout(500)
    pre = pg.evaluate("()=>[...document.querySelectorAll('#f-pills [data-pe=pre]')].map(b=>b.dataset.v)")
    assert "Pompe en bout de rue" in pre and "Retard 1 h" not in pre
    assert pg.errs == []


# ---------- tech labo : consulte, ajoute une info, demande ; ne modifie rien ----------
def test_labo_ne_modifie_aucune_commande(ouvrir):
    pg = ouvrir("labo")
    oid = pg.evaluate("()=>{const o=S.orders.find(o=>o.pay&&!o.pay.paye);view.date=o.date;render(true);return o.id}")
    avant = pg.evaluate(f"()=>stable(byId('{oid}'))")
    pg.evaluate(f"()=>openOrderForm(byId('{oid}'))"); pg.wait_for_timeout(200)
    assert pg.evaluate("()=>drawerEl.hidden")
    for a in ("pay", "statut", "pompe", "resa", "tour", "plus", "pill"):
        pg.evaluate(f"()=>{{try{{act('{a}',document.querySelector('#row-{oid}'),byId('{oid}'),{{}})}}catch(e){{}}}}"); pg.wait_for_timeout(80)
    pg.click(f"#row-{oid} [data-act=pay]", button="right"); pg.wait_for_timeout(200)
    assert pg.evaluate(f"()=>stable(byId('{oid}'))") == avant
    # menu ⋯ : demander au commercial / au centraliste, ajouter une info
    pg.evaluate(f"()=>{{closePop();act('menu',document.querySelector('#row-{oid} [data-act=menu]')||document.body,byId('{oid}'),{{}})}}"); pg.wait_for_timeout(300)
    menu = pg.evaluate("()=>[...popEl.querySelectorAll('.pop-b')].map(b=>b.textContent)")
    assert menu == ["Demander au commercial…", "Demander au centraliste…", "Ajouter une info…"]
    pg.evaluate("()=>closePop()"); pg.wait_for_timeout(200)
    # info du labo
    pg.evaluate(f"()=>act('addpill',document.querySelector('#row-{oid}'),byId('{oid}'),{{}})"); pg.wait_for_timeout(300)
    pg.evaluate("()=>{const i=popEl.querySelector('input');i.value='Éprouvettes à prélever';i.form?i.form.requestSubmit():i.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}))}"); pg.wait_for_timeout(300)
    p = pg.evaluate(f"()=>byId('{oid}').pills.slice(-1)[0]")
    assert p["t"] == "Éprouvettes à prélever" and p["lab"] == 1
    assert pg.evaluate(f"()=>!!document.querySelector('#row-{oid} .chip.lab .lab-b')")


def test_info_labo_au_premier_chargement(ouvrir):
    pg = ouvrir()
    pg.evaluate("()=>{const o=byId('o19');view.date=o.date;o.tours.forEach(t=>{t.s=0;delete t.p});o.pills.push({t:'Éprouvettes à prélever',by:'Léa (labo)',lab:1});render(true)}")
    pg.wait_for_timeout(700)
    assert pg.evaluate("()=>popEl.hidden")                       # rien tant qu'aucun camion n'est chargé
    pg.evaluate("()=>{const o=byId('o19');o.tours[0].s=1;o.tours[0].p='AA';render(true)}"); pg.wait_for_timeout(800)
    assert "Éprouvettes à prélever" in pg.evaluate("()=>popEl.hidden?'':popEl.textContent")
    pg.click("[data-pa=vu]"); pg.wait_for_timeout(300)
    assert pg.evaluate("()=>byId('o19').pills.slice(-1)[0].vu") == 1
    pg.evaluate("()=>{byId('o19').tours[1].s=1;render(true)}"); pg.wait_for_timeout(800)
    assert pg.evaluate("()=>popEl.hidden")                       # une seule fois


# ---------- accès du chantier et dérogation ----------
def test_acces_et_derogation(ouvrir):
    pg = ouvrir()
    jour(pg)
    pg.evaluate("()=>openOrderForm(byId('o19'))"); pg.wait_for_timeout(300)
    t0 = pg.evaluate("()=>CFG().camions[0].t")
    # chantier accessible seulement en SP4 ; le camion prévu (8x4) n'est pas autorisé → avertissement
    pg.evaluate("()=>{document.querySelectorAll('input[name=f-acc]').forEach(x=>{x.checked=x.value==='SP4';x.dispatchEvent(new Event('input',{bubbles:true}))});const n=document.getElementById('f-accn');n.value='Chemin étroit, interdit +19 t';n.dispatchEvent(new Event('input',{bubbles:true}))}")
    w = pg.evaluate("()=>{const w=document.getElementById('f-acc-w');return [w.hidden,w.textContent]}")
    assert w[0] is False and "non autorisé" in w[1]
    pg.check("input[name=f-der][value=attente]")
    pg.evaluate("()=>document.getElementById('oform').requestSubmit()"); pg.wait_for_timeout(400)
    r = pg.evaluate("()=>{const o=byId('o19'),c=chan(o.ch);return [o.der,c.acc,c.accNote]}")
    assert r == ["attente", ["SP4"], "Chemin étroit, interdit +19 t"]
    # ligne : DÉROG. ? et ACCÈS SP4 ; « À surveiller » : dérogation en attente
    assert pg.evaluate("()=>[!!document.querySelector('#row-o19 .mo.der.warn'),!!document.querySelector('#row-o19 .mo.acc')]") == [True, True]
    assert "Dérogation en attente" in pg.evaluate("()=>watchItems(view.date).join(' ')")
    # clic sur l'étiquette → Validée
    pg.click("#row-o19 .mo.der"); pg.wait_for_timeout(250)
    pg.click("[data-pa=d][data-v=ok]"); pg.wait_for_timeout(250)
    assert pg.evaluate("()=>[byId('o19').der,watchItems(view.date).join(' ').includes('o19')]") == ["ok", False]
    # sans dérogation, camion non autorisé : alerte « Accès »
    pg.evaluate("()=>{byId('o19').der='';render(true)}")
    assert "Accès SP4" in pg.evaluate("()=>watchItems(view.date).join(' ')")
    # nouvelle commande sur le même chantier : l'accès revient tout seul
    nom = pg.evaluate("()=>chan(byId('o19').ch).nom")
    if nom:
        pg.evaluate("()=>openOrderForm(null)"); pg.wait_for_timeout(300)
        pg.fill("#f-chn", nom); pg.wait_for_timeout(100)
        assert pg.evaluate("()=>[...document.querySelectorAll('input[name=f-acc]:checked')].map(x=>x.value)") == ["SP4"]
    assert pg.errs == []


# ---------- « Annuler » après une action ----------
def test_annuler_apres_une_action(ouvrir):
    pg = ouvrir()
    pg.evaluate("()=>{view.date='2026-11-04';const o=byId('o19');o.tours.forEach(t=>{t.s=0;delete t.p});o.plus=false;render(true)}")
    avant = pg.evaluate("()=>stable(byId('o19'))")
    # statut « Terminée » depuis le menu, puis Annuler
    pg.click("#row-o19 [data-act=menu]"); pg.wait_for_timeout(250)
    pg.click("[data-pa=st][data-v=terminee]"); pg.wait_for_timeout(300)
    maintenir(pg)          # confirmation (bouton maintenu) : tours non chargés retirés
    assert pg.evaluate("()=>[byId('o19').st,TR(byId('o19')).length]") == ["terminee", 0]
    pg.wait_for_timeout(100)
    assert pg.evaluate("()=>!!document.querySelector('.toast .toast-undo')")
    pg.click(".toast .toast-undo"); pg.wait_for_timeout(300)
    strip = "o=>{const y=clone(o);delete y.maj;return stable(y)}"
    assert pg.evaluate(f"()=>({strip})(byId('o19'))") == pg.evaluate(f"()=>({strip})(JSON.parse({avant!r}))")
    # retirer une info : sans confirmation, et annulable
    n = pg.evaluate("()=>{const o=byId('o19');o.pills=[{t:'Appeler avant',by:'J'}];render(true);return o.pills.length}")
    pg.click("#row-o19 [data-act=pill-x]"); pg.wait_for_timeout(300)
    assert pg.evaluate("()=>[byId('o19').pills.length,popEl.hidden]") == [0, True]
    pg.click(".toast .toast-undo"); pg.wait_for_timeout(300)
    assert pg.evaluate("()=>byId('o19').pills.map(p=>p.t)") == ["Appeler avant"]
    # nouvelle commande enregistrée puis annulée : elle disparaît
    nb = pg.evaluate("()=>S.orders.length")
    pg.evaluate("()=>openOrderForm(byId('o19'),{dup:true,date:'2026-11-05'})"); pg.wait_for_timeout(300)
    pg.click("#oform button[type=submit]"); pg.wait_for_timeout(400)
    assert pg.evaluate("()=>S.orders.length") == nb + 1
    pg.click(".toast .toast-undo"); pg.wait_for_timeout(300)
    assert pg.evaluate("()=>S.orders.length") == nb
    assert pg.errs == []


def test_raccourcis_clavier(ouvrir):
    pg = ouvrir()
    jour(pg)
    pg.keyboard.press("ArrowRight"); assert pg.evaluate("()=>view.date") != JOUR
    pg.keyboard.press("s"); assert pg.evaluate("()=>view.mode") == "semaine"
    pg.keyboard.press("s"); assert pg.evaluate("()=>view.mode") == "jour"
    pg.keyboard.press("/"); assert pg.evaluate("()=>document.activeElement.id") == "q"
    pg.keyboard.press("Escape"); pg.evaluate("()=>document.activeElement.blur()")
    pg.keyboard.press("t"); assert pg.evaluate("()=>Math.abs((new Date(view.date)-new Date(TODAY))/864e5)<=3")
    assert pg.errs == []


def test_activation_notifications_passe_par_push_abonner(ouvrir):
    pg = ouvrir()
    r = pg.evaluate("""async()=>{const appels=[];ME={email:'a@x',nom:'JO',role:'admin',actif:true};
      SB={rpc:async(f,a)=>{appels.push([f,a.p.endpoint,a.p.role]);return {error:null}},from:()=>({upsert:async()=>{appels.push(['upsert']);return {error:null}},update:()=>({eq:async()=>({error:null})})})};
      const sub={toJSON:()=>({endpoint:'https://push/x',keys:{p256dh:'k',auth:'a'}})};await notifSave(sub);
      // base sans le script 17 : repli, puis message clair si l'appareil appartient à un autre compte
      SB={rpc:async()=>({error:{code:'PGRST202',message:'Could not find the function public.push_abonner'}}),from:()=>({upsert:async()=>({error:{message:'new row violates row-level security policy (USING expression) for table "push_abonnements"'}})})};
      let msg='';try{await notifSave(sub)}catch(e){msg=e.message}return [appels,msg]}""")
    assert r[0] == [["push_abonner", "https://push/x", "centraliste"]]
    assert "17_push_abonner.sql" in r[1]


# ---------- impression : noir et blanc, encadrés du jour sur chaque page ----------
def test_impression_noir_et_blanc_avec_encadres(ouvrir):
    pg = ouvrir()
    html = pg.evaluate("()=>{const d=day('2026-11-04');d.ciments=[{prod:'42,5R',rec:[{h:'07:00',s:1}]}];return printHTML(['2026-11-04','2026-11-05'],'A4')}")
    css = html.split("<style>")[1].split("</style>")[0]
    assert "background" not in css and "print-color-adjust" not in css      # aucun aplat de couleur
    assert html.count("<h4>Planning camions</h4>") == 2 and html.count("<h4>Journal de bord</h4>") == 2 and html.count("<h4>Agrégats · ciments</h4>") == 2
    assert "42,5R" in html and 'class="ok"' in html
    assert pg.errs == []


def test_a_surveiller_defile_au_doigt(ouvrir):
    pg = ouvrir(tel=True)
    jour(pg)
    r = pg.evaluate("""()=>{const w=document.getElementById('watchbar'),a=w.querySelector('.wb-in');a.scrollLeft=150;render(true);
      const meme=w.querySelector('.wb-in')===a;            // rien n'a changé : la barre n'est pas reconstruite
      w._touch=1;byId('o19').pay={paye:false};render(true);const pendant=w.querySelector('.wb-in')===a;   // doigt posé : pas de reconstruction
      w._touch=0;render(true);const n=w.querySelector('.wb-in');return [meme,pendant,n!==a&&n.scrollLeft>0,getComputedStyle(n).overflowX,getComputedStyle(n).touchAction]}""")
    assert r == [True, True, True, "auto", "pan-x"]


def test_demande_a_plusieurs_destinataires(ouvrir):
    pg = ouvrir()
    jour(pg)
    n0 = pg.evaluate("()=>S.demandes.length")
    pg.evaluate("()=>demPop(document.querySelector('#row-o19'),'o19')"); pg.wait_for_timeout(250)
    pg.check("input[name=dm-pour][value=commercial]"); pg.check("input[name=dm-pour][value=labo]")
    pg.fill("#dm-t", "Vérifier la formule et l'accès"); pg.evaluate("()=>popEl.querySelector('form').requestSubmit()"); pg.wait_for_timeout(300)
    d = pg.evaluate(f"()=>S.demandes.slice({n0}).map(r=>[r.pour,r.t,r.oid,!!r.grp])")
    assert sorted(d) == [["commercial", "Vérifier la formule et l'accès", "o19", True], ["labo", "Vérifier la formule et l'accès", "o19", True]]


def test_impression_pdf_noir_et_blanc(ouvrir):
    import base64
    pg = ouvrir()
    b = pg.evaluate("""async()=>{const ab=await planningPDF(['2026-11-04'],'A4');let s='';const u=new Uint8Array(ab);for(let i=0;i<u.length;i++)s+=String.fromCharCode(u[i]);return btoa(s)}""")
    pdf = base64.b64decode(b)
    for t in (b"PLANNING CAMIONS", b"JOURNAL DE BORD", b"CIMENTS"):
        assert t in pdf
    assert b"0.071 0.631 0.314 rg" not in pdf      # plus de vert de remplissage (bulles chargées)
    assert pg.errs == []


# ---------- m³ par camion dans la commande ----------
def test_m3_par_camion(ouvrir):
    pg = ouvrir()
    jour(pg)
    pg.evaluate("()=>openOrderForm(null)"); pg.wait_for_timeout(300)
    pg.fill("#f-cl", "BATISUD"); pg.fill("#f-chn", "Résidence Les Oliviers"); pg.fill("#fx-q", "25 d20 s4 c1"); pg.fill("#f-m3", "20")
    pg.fill("#f-mpc", "6"); pg.wait_for_timeout(100)
    pg.evaluate("()=>document.getElementById('oform').requestSubmit()"); pg.wait_for_timeout(400)
    o = pg.evaluate("()=>{const o=S.orders[S.orders.length-1];return [o.mpc,o.tours.map(t=>t.v),capO(o)]}")
    assert o == [6, [6, 6, 6, 2], 6]
    # indépendant du type de camion : SP4 n'y change rien
    pg.evaluate("()=>{const o=S.orders[S.orders.length-1];o.cam='SP4';render(true)}")
    assert pg.evaluate("()=>capO(S.orders[S.orders.length-1])") == 6
    # vide = automatique
    assert pg.evaluate("()=>capO({cam:'',f:'C25/30 D20 S4'})") == 7.5


# ---------- Chronolia : résistance en MPa ----------
def test_chronolia_mpa(ouvrir):
    pg = ouvrir()
    for q, f in (("chrono 6h m20", "Chronolia 6 h · 20 MPa"), ("chronolia 24 h 5 mpa", "Chronolia 24 h · 5 MPa")):
        r = pg.evaluate(f"()=>FX.line({q!r})")
        assert "MPa" in r and "°C" not in r, (q, r)
    assert "°C" in pg.evaluate("()=>FX.line('bag beton t20')")


def test_option_bqa_sur_tous_les_betons(ouvrir):
    pg = ouvrir()
    for q, f in (("25 d20 s4 c1 bqa", "C25/30 D20 S4 XC1 · BQA"), ("agilia bqa", "Agilia · BQA"), ("cem16 bqa", "Cemexa C16 · BQA"), ("25 d20 s4 tuyau", "C25/30 D20 S4 · BQA")):
        assert pg.evaluate(f"()=>FX.line({q!r})") == f, q
    # pompe BQA : l'alerte « BQA requise » disparaît quand la formule porte l'option
    pg.evaluate("()=>{const o=byId('o19');o.pompe={t:'BQA',f:'BST',bon:false};o.f='C25/30 D20 S4 XC2';view.date=o.date;render(true)}")
    assert "BQA requise" in pg.evaluate("()=>watchItems(view.date).join(' ')")
    pg.evaluate("()=>{byId('o19').f='C25/30 D20 S4 XC2 · BQA';render(true)}")
    assert "BQA requise" not in pg.evaluate("()=>watchItems(view.date).join(' ')")


# ---------- Bandeau « Commande à valider » : menus visibles à l'écran ----------
def test_bandeau_a_valider_menus_a_l_ecran(ouvrir):
    pg = ouvrir()
    pg.evaluate("()=>{const o=S.orders.find(o=>o.kind==='aplacer');view.tab='planning';view.mode='jour';view.date=o.date;view.apPeek=o.id;render(true)}")
    b = pg.locator("#peek .pk-m"); assert "MODIFIER LA COMMANDE" in b.inner_text().upper()
    for sel in ("#peek .pk-m", "#peek [data-act=ap-ok]"):
        pg.click(sel); pg.wait_for_timeout(250)
        r = pg.evaluate("()=>{const p=document.getElementById('pop');const q=p.getBoundingClientRect();return [p.hidden,q.top,q.left,q.bottom<=innerHeight+1,q.right<=innerWidth+1,q.width]}")
        assert r[0] is False and r[1] >= 0 and r[2] >= 0 and r[3] and r[4] and r[5] > 50, (sel, r)
        pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
    assert not pg.errs


# ---------- Paiement : type réel du client, modifiable ----------
def test_paiement_type_du_client(ouvrir):
    pg = ouvrir()
    pg.evaluate("()=>{const o=S.orders.find(o=>o.kind==='cmd');const c=cl(o.cl);c.t='comptant';view.date=o.date;render(true);openOrderForm(o)}")
    pg.wait_for_timeout(300)
    assert pg.input_value("#f-ct") == "comptant"
    pg.select_option("#f-ct", "compte")
    pg.evaluate("()=>document.getElementById('oform').requestSubmit()"); pg.wait_for_timeout(400)
    assert pg.evaluate("()=>cl(S.orders.find(o=>o.kind==='cmd').cl).t") != "comptant"
    assert not pg.errs


# ---------- Clic sur les m³ : cubage avec double validation ----------
def test_clic_m3_double_validation(ouvrir):
    pg = ouvrir(); jour(pg)
    id = pg.evaluate("()=>{const r=document.querySelector('.row .r-vol[data-act=vol]');return r.closest('[data-id]').dataset.id}")
    avant = pg.evaluate(f"()=>total(byId('{id}'))")
    pg.click(f"[data-id='{id}'] .r-vol"); pg.wait_for_timeout(250)
    inp = pg.locator("#pf0"); inp.fill(str(avant + 6).replace(".0","")); inp.press("Enter"); pg.wait_for_timeout(250)
    assert "Changer le cubage" in pg.inner_text("#pop")
    assert pg.evaluate(f"()=>total(byId('{id}'))") == avant          # rien tant que non confirmé
    pg.click("#pop >> text=Oui, changer le cubage"); pg.wait_for_timeout(300)
    assert abs(pg.evaluate(f"()=>total(byId('{id}'))") - (avant + 6)) < .01
    assert not pg.errs


# ---------- Case Camion : abréviations et « +N » ----------
def test_case_camion_abreviations_et_plus_n(ouvrir):
    pg = ouvrir(w=1100, h=800); jour(pg)
    # étiquettes d'information (RES, DRG) : cachées dans « +N », listées dans son infobulle
    pg.evaluate("()=>{const o=ordersOn(view.date).find(o=>o.cam&&/SP/.test(o.cam));o.resa='ok';o.der='ok';render(true);window._id=o.id}"); pg.wait_for_timeout(200)
    r = pg.evaluate("()=>{const c=document.querySelector('#row-'+_id+' .r-cam');const m=c.querySelector('.cf-more');return m&&[c.scrollWidth<=c.clientWidth+1,m.textContent,m.title]}")
    assert r and r[0] and r[1].startswith("+") and "cachée" in r[2], r
    # étiquettes d'action (À RES, DRG ?) : jamais cachées, toujours cliquables
    pg.evaluate("()=>{const o=byId(_id);o.resa=false;o.der='att';render(true)}"); pg.wait_for_timeout(200)
    r = pg.evaluate("()=>{const c=document.querySelector('#row-'+_id+' .r-cam');return [...c.querySelectorAll('.resa.todo,.der.warn')].map(x=>x.hidden)}")
    assert r and not any(r), r
    pg2 = ouvrir(w=1440, h=900); jour(pg2)
    assert "À RES" in pg2.inner_text("#main")
    # survol : détail complet + « Modifier la commande » qui ouvre la commande
    pg2.evaluate("()=>document.querySelector('.row .r-cam:has(.resa)').scrollIntoView({block:'center'})"); pg2.wait_for_timeout(400)
    pg2.hover(".row .r-cam:has(.resa)"); pg2.wait_for_timeout(700)
    t = pg2.evaluate("()=>[...document.querySelectorAll('.plist')].filter(x=>!x.hidden).map(x=>x.innerText).join(' ')")
    assert "Réservation" in t and "MODIFIER LA COMMANDE" in t.upper(), t
    pg2.click(".plist:not([hidden]) [data-act=edit]"); pg2.wait_for_timeout(500)
    assert pg2.evaluate("()=>drawerEl.open") is True
    assert not pg.errs and not pg2.errs


# ---------- Annuler → Masquer → Supprimer définitivement ----------
def test_masquer_restaurer_supprimer(ouvrir):
    pg = ouvrir(); jour(pg); pg.evaluate("()=>{prefs.vue='detail';render(true)}")
    id = pg.evaluate("()=>ordersOn(view.date).find(o=>!TR(o).some(t=>t.s)&&statut(o)==='attente').id")
    m3 = pg.evaluate(f"()=>total(byId('{id}'))"); t0 = pg.evaluate("()=>totals(view.date).m3")
    # masquer refusé tant que la commande n'est pas annulée
    pg.click(f"#row-{id} .r-menu"); pg.wait_for_timeout(250)
    assert pg.get_attribute("#pop [data-pa=masq]", "aria-disabled") == "true"
    pg.click("#pop [data-pa=masq]", force=True); pg.wait_for_timeout(200)
    assert pg.evaluate(f"()=>!byId('{id}').masq")
    # annuler (confirmation) puis masquer
    pg.click(f"#row-{id} .r-menu"); pg.wait_for_timeout(250)
    pg.click("#pop [data-pa=st][data-v=annulee]"); pg.wait_for_timeout(200)
    assert "Annuler cette commande" in pg.inner_text("#pop")
    assert pg.locator("#pop [data-hold]").count() == 0          # simple confirmation
    pg.click("#pop [data-pa=cfok]"); pg.evaluate("()=>{if(!popEl.hidden)closePop()}"); pg.wait_for_timeout(200)
    assert abs(pg.evaluate("()=>totals(view.date).m3") - (t0 - m3)) < .01
    pg.click(f"#row-{id} .r-menu"); pg.wait_for_timeout(250)
    pg.click("#pop [data-pa=masq]"); pg.wait_for_timeout(300)
    assert "Masquer cette commande" in pg.inner_text("#pop") and not pg.evaluate(f"()=>byId('{id}').masq")
    pg.click("#pop [data-pa=cfok]"); pg.wait_for_timeout(300)
    r = pg.evaluate(f"""()=>[!!byId('{id}').masq,!!document.getElementById('row-{id}'),ordersOn(view.date).some(o=>o.id==='{id}'),
        watchItems(view.date).join(' ').includes(cl(byId('{id}').cl).n+' · '+siteName(byId('{id}')))]""")
    assert r[:3] == [True, False, False]
    # recherche : masquée seulement si le réglage est actif
    nom = pg.evaluate(f"()=>cl(byId('{id}').cl).n")
    pg.fill("#q", nom[:6]); pg.wait_for_timeout(200)
    assert "Masquée" not in pg.inner_text("#qres")
    # réglage « Afficher les commandes masquées » : section grisée en bas de la vue Détaillé
    pg.evaluate("()=>{document.getElementById('qres').hidden=true}")
    pg.evaluate("()=>{prefs.voirMasq=true;render(true)}"); pg.wait_for_timeout(200)
    assert "COMMANDES MASQUÉES" in pg.inner_text(".half-l.masq").upper()
    assert "masq" in pg.get_attribute(f"#row-{id}", "class")
    pg.fill("#q", ""); pg.fill("#q", nom[:6]); pg.wait_for_timeout(200)
    assert "MASQUÉE" in pg.inner_text("#qres").upper()
    pg.evaluate("()=>{document.getElementById('qres').hidden=true}")
    # en vue En cours / Simple : pas de section masquée
    pg.evaluate("()=>{prefs.vue='simple';render(true)}"); assert pg.locator(".half-l.masq").count() == 0
    pg.evaluate("()=>{prefs.vue='detail';render(true)}")
    # restaurer
    pg.click(f"#row-{id} .r-menu"); pg.wait_for_timeout(250)
    pg.click("#pop [data-pa=restaure]"); pg.wait_for_timeout(300)
    assert pg.evaluate(f"()=>[!byId('{id}').masq,statut(byId('{id}'))]") == [True, "annulee"]
    # supprimer définitivement : seulement masquée, bouton maintenu 3 s (un simple clic ne fait rien)
    pg.evaluate(f"()=>{{byId('{id}').masq={{at:new Date().toISOString(),by:'x'}};render(true)}}")
    pg.click(f"#row-{id} .r-menu"); pg.wait_for_timeout(250)
    pg.click("#pop [data-pa=del]"); pg.wait_for_timeout(200)
    pg.click("#pop [data-hold=delok]"); pg.wait_for_timeout(300)
    assert pg.evaluate(f"()=>!!byId('{id}')")          # simple clic : rien
    maintenir(pg, "#pop [data-hold=delok]")
    assert pg.evaluate(f"()=>!byId('{id}')")
    assert not pg.errs


def test_commande_chargee_verrouillee_et_terminee_manuelle(ouvrir):
    pg = ouvrir(); jour(pg); pg.evaluate("()=>{prefs.vue='detail';render(true)}")
    id = pg.evaluate("()=>{const o=ordersOn(view.date).find(o=>TR(o).length>=3&&!o.st);o.tours.forEach(t=>{t.s=0;delete t.p});TR(o)[0].s=1;TR(o)[0].p='AA';render(true);return o.id}")
    pg.click(f"#row-{id} .r-menu"); pg.wait_for_timeout(250)
    assert pg.get_attribute("#pop [data-pa=st][data-v=annulee]", "aria-disabled") == "true"
    pg.click("#pop [data-pa=st][data-v=annulee]", force=True); pg.wait_for_timeout(200)
    assert pg.evaluate(f"()=>statut(byId('{id}'))") != "annulee"
    # En cours à la main, sans tour chargé : verrouillée aussi
    assert pg.evaluate(f"()=>{{const o=byId('{id}');const t=o.tours.map(x=>x.s);o.tours.forEach(x=>x.s=0);o.st='encours';const r=LOCK(o);o.tours.forEach((x,i)=>x.s=t[i]);delete o.st;return r}}") is True
    # Terminée à la main : confirmation, tours non chargés retirés
    n, liv, tot = pg.evaluate(f"()=>{{const o=byId('{id}');return [TR(o).filter(t=>!t.s).length,livre(o),total(o)]}}")
    pg.evaluate("()=>closePop()"); pg.click(f"#row-{id} .r-menu"); pg.wait_for_timeout(250)
    pg.click("#pop [data-pa=st][data-v=terminee]"); pg.wait_for_timeout(200)
    t = pg.inner_text("#pop")
    assert f"{n} tours non chargés seront retirés" in t and "m³ livrés sur" in t, t
    maintenir(pg)
    assert pg.evaluate(f"()=>{{const o=byId('{id}');return [statut(o),total(o)===livre(o)]}}") == ["terminee", True]
    assert not pg.errs


def test_masquer_droits_et_purge(ouvrir):
    pg = ouvrir("commercial"); jour(pg)
    r = pg.evaluate("""()=>{const o=ordersOn(view.date).find(o=>!TR(o).some(t=>t.s));o.st='annulee';
        o.by=author();const a=peutMasquer(o);o.by='Quelqu\\'un d\\'autre';const b=peutMasquer(o);return [a,b,peutSupprimer()]}""")
    assert r == [True, False, False]
    pl = ouvrir("labo"); jour(pl)
    assert pl.evaluate("()=>peutMasquer(ordersOn(view.date)[0])") is False
    # purge automatique : masquées depuis plus de 90 jours (réglable 30/60/90)
    pc = ouvrir(); jour(pc)
    r = pc.evaluate("""()=>{const L=ordersOn(view.date);const a=L[0],b=L[1];
        a.masq={at:new Date(Date.now()-95*864e5).toISOString(),by:'x'};b.masq={at:new Date(Date.now()-40*864e5).toISOString(),by:'x'};
        prefs.menage='';menage();const r1=[!byId(a.id),!!byId(b.id)];S.config.masqJ=30;prefs.menage='';menage();return r1.concat([!byId(b.id)])}""")
    assert r == [True, True, True]
    # réglage par poste, désactivé par défaut
    assert not pc.evaluate("()=>!!prefs.voirMasq")
    pc.evaluate("()=>act('settings',document.querySelector('.top [data-act=settings]')||document.body,null,{})"); pc.wait_for_timeout(300)
    pc.click("#pop [data-pa=voirmasq] .tg"); pc.wait_for_timeout(100)
    assert pc.evaluate("()=>[!!prefs.voirMasq,document.querySelector('#pop [data-pa=voirmasq]').getAttribute('aria-checked')]") == [True, "true"]
    assert not pg.errs and not pl.errs and not pc.errs


# ---------- Vues SIMPLE | EN COURS | DÉTAILLÉ ----------
def test_vue_en_cours(ouvrir):
    pg = ouvrir()
    assert pg.evaluate("()=>{localStorage.clear();return VUES.map(v=>v[0]).join()}") == "simple,encours,detail"
    # aujourd'hui : on recopie la journée de démo sur TODAY
    pg.evaluate(f"""()=>{{S.orders.forEach(o=>{{if(o.date==='{JOUR}')o.date=TODAY}});view.date=TODAY;view.tab='planning';view.mode='jour';prefs.vue='encours';render(true)}}""")
    b = pg.locator(".foot [data-v=encours]"); assert b.inner_text().upper() == "EN COURS" and b.get_attribute("title") == "En cours et à venir"
    tot = pg.evaluate("()=>totals(TODAY)")
    ids = pg.evaluate("()=>ordersOn(TODAY).filter(o=>statut(o)!=='annulee').map(o=>o.id)")
    a, t = ids[0], ids[1]
    # une terminée depuis longtemps disparaît, une terminée il y a 2 min reste grisée
    pg.evaluate(f"""()=>{{const x=byId('{a}');x.st='terminee';x.fin=new Date(Date.now()-3600e3).toISOString();
        const y=byId('{t}');y.st='terminee';y.fin=new Date(Date.now()-120e3).toISOString();render(true)}}""")
    assert pg.locator(f"#row-{a}").count() == 0
    assert "fin-r" in pg.get_attribute(f"#row-{t}", "class")
    # totaux : toujours la journée entière, plus « reste »
    f = pg.inner_text(".foot").replace("\n", " ").lower()
    assert "reste" in f
    assert pg.evaluate("()=>totals(TODAY).m3") == tot["m3"]
    # une annulée n'apparaît pas ; en Détaillé tout revient
    pg.evaluate("()=>{prefs.vue='detail';render(true)}")
    assert pg.locator(f"#row-{a}").count() == 1 and "reste" not in pg.inner_text(".foot").lower()
    # heure de fin posée au moment où la commande se termine
    r = pg.evaluate(f"""()=>{{const o=byId('{ids[2]}');delete o.st;delete o.fin;synced['orders/'+o.id]=stable(o);
        o.tours.forEach(x=>{{x.s=1;x.p=x.p||'AA'}});o.plus=false;commit();return [statut(o),!!o.fin]}}""")
    assert r == ["terminee", True]
    # jour passé : « Journée terminée » et bouton vers Détaillé
    pg.evaluate("()=>{S.orders.forEach(o=>{if(o.date===TODAY)o.date='2026-11-04'});view.date='2026-11-04';prefs.vue='encours';render(true)}")
    assert "JOURNÉE TERMINÉE" in pg.inner_text("#main").upper()
    pg.click("#main [data-act=vue][data-v=detail]"); pg.wait_for_timeout(200)
    assert pg.evaluate("()=>prefs.vue") == "detail" and pg.locator("#main .row").count() > 3
    assert not pg.errs


def test_ancienne_vue_normal_devient_en_cours(ouvrir):
    pg = ouvrir()
    pg.evaluate("()=>{const p=JSON.parse(localStorage.getItem(LS_PREF)||'{}');p.vue='normal';localStorage.setItem(LS_PREF,JSON.stringify(p));location.reload()}")
    pg.wait_for_timeout(800)
    assert pg.evaluate("()=>prefs.vue") == "encours"


# ---------- Comptant : prix et paiement dès la saisie ----------
def test_comptant_prix_et_paiement_dans_la_fiche(ouvrir):
    pg = ouvrir("commercial"); jour(pg)
    pg.evaluate("()=>openOrderForm(null)"); pg.wait_for_timeout(300)
    assert pg.evaluate("()=>document.getElementById('f-pay').hidden") is True
    pg.fill("#f-cl", "DUPONT Jean"); pg.fill("#f-chn", "Garage"); pg.fill("#fx-q", "25 d20 s4 c1"); pg.fill("#f-m3", "3")
    pg.select_option("#f-ct", "comptant"); pg.wait_for_timeout(100)
    assert pg.evaluate("()=>document.getElementById('f-pay').hidden") is False
    pg.fill("#f-pay .pay-m", "540")      # prix, mode « Attente » par défaut
    pg.evaluate("()=>document.getElementById('oform').requestSubmit()"); pg.wait_for_timeout(400)
    o = pg.evaluate("()=>{const o=S.orders[S.orders.length-1];return [o.kind,o.pay.paye,payTxt(o.pay)]}")
    assert o[1] is False and o[2].startswith("540 €") and "Attente" in o[2], o
    # le centraliste rouvre : paiement reçu par CB
    pc = ouvrir(); jour(pc)
    pc.evaluate("()=>{const c={id:'cx',n:'DUPONT Jean',t:'comptant'};S.clients.push(c);const o=S.orders.find(o=>o.kind==='cmd');o.cl='cx';o.pay={paye:false,lignes:[{m:540,mode:'attente',code:''}]};openOrderForm(o)}")
    pc.wait_for_timeout(300)
    assert pc.input_value("#f-pay .pay-m") == "540"
    pc.select_option("#f-pay .pay-mode", "cb"); pc.fill("#f-pay .pay-code", "4321")
    pc.evaluate("()=>document.getElementById('oform').requestSubmit()"); pc.wait_for_timeout(400)
    assert pc.evaluate("()=>{const o=S.orders.find(o=>o.cl==='cx');return [o.pay.paye,payTxt(o.pay)]}") == [True, "540 € CB ·4321"]
    # vue Simple : l'étiquette complète
    pc.evaluate("()=>{prefs.vue='simple';const o=S.orders.find(o=>o.cl==='cx');o.pay.paye=false;view.date=o.date;render(true)}")
    assert "€ ATTENTE" in pc.inner_text("#main").upper()
    assert not pg.errs and not pc.errs


def test_vue_simple_menu_etroit(ouvrir):
    pg = ouvrir(w=1920, h=900); pg.evaluate("()=>{prefs.vue='simple'}"); jour(pg)
    w = pg.evaluate("()=>[...document.querySelectorAll('#main .row .r-menu')].map(x=>Math.round(x.getBoundingClientRect().width))")
    assert w and max(w) <= 34, w
    assert pg.evaluate("()=>{const r=document.querySelector('#main .row');return Math.round(r.lastElementChild.getBoundingClientRect().right)>=Math.round(r.getBoundingClientRect().right)-2}")


# ---------- Administration : BQA décochable, pas de saut après une suppression ----------
def test_admin_bqa_decochable_et_defilement(ouvrir):
    pg = ouvrir(w=1440, h=900); jour(pg)
    pg.evaluate("()=>openConfig()"); pg.wait_for_timeout(600)
    cb = pg.locator("[data-go='0'][data-v='BQA']")
    cb.scroll_into_view_if_needed(); assert cb.is_checked()
    cb.uncheck(); pg.wait_for_timeout(300)
    assert not pg.locator("[data-go='0'][data-v='BQA']").is_checked()
    assert pg.evaluate("()=>FX.getCfg().prods[0].bqa") is False
    pg.locator("[data-go='0'][data-v='BQA']").check(); pg.wait_for_timeout(300)
    assert pg.locator("[data-go='0'][data-v='BQA']").is_checked()
    # supprimer une info préfabriquée : la page reste où elle est
    pg.evaluate("()=>document.querySelector('#cfg-infos').scrollIntoView({block:'center'})"); pg.wait_for_timeout(300)
    y0 = pg.evaluate("()=>Math.round(document.querySelector('#cfg-infos').getBoundingClientRect().top)")
    n0 = pg.locator("#cfg-infos .chip").count()
    pg.click("#cfg-infos .chip .x >> nth=0"); pg.wait_for_timeout(300); maintenir(pg); pg.wait_for_timeout(400)
    assert pg.locator("#cfg-infos .chip").count() == n0 - 1
    y1 = pg.evaluate("()=>Math.round(document.querySelector('#cfg-infos').getBoundingClientRect().top)")
    assert abs(y1 - y0) <= 2, (y0, y1)
    assert not pg.errs


# ---------- Tablette : tirette du menu latéral au doigt ; téléphone : ⋯ dans la ligne ----------
def test_tirette_menu_lateral_au_doigt(ouvrir):
    pg = ouvrir(w=1280, h=800); jour(pg)
    r = pg.evaluate("""async()=>{const h=document.querySelector('.side-rz'),b=h.getBoundingClientRect(),x=b.left+b.width/2,y=b.top+b.height/2;
      const ev=(t,cx)=>h.dispatchEvent(new PointerEvent(t,{bubbles:true,cancelable:true,pointerId:7,pointerType:'touch',isPrimary:true,clientX:cx,clientY:y,button:0}));
      const w0=document.getElementById('side').offsetWidth;ev('pointerdown',x);for(let i=1;i<=8;i++){ev('pointermove',x-i*10);await new Promise(r=>requestAnimationFrame(r))}ev('pointerup',x-80);
      await new Promise(r=>setTimeout(r,300));const w1=prefs.sideW;
      ev('pointerdown',x);ev('pointerup',x);await new Promise(r=>setTimeout(r,300));const w2=prefs.sideW;
      return [w0,w1,w2,getComputedStyle(h).touchAction]}""")
    assert r[1] < r[0] - 40 and r[2] in (72, 176) and r[2] != r[1] and r[3] == "none", r

def test_telephone_menu_dans_la_ligne(ouvrir):
    for w in (360, 412):
        pg = ouvrir(w=w, h=900, tel=True); jour(pg)
        ok = pg.evaluate("()=>[...document.querySelectorAll('#main .row')].every(r=>{const m=r.querySelector('.r-menu');const a=r.getBoundingClientRect(),b=m.getBoundingClientRect();return b.right<=a.right+.5&&b.top>=a.top-.5&&b.bottom<=a.bottom+.5&&b.width>=40&&b.height>=44})")
        assert ok, w


# ---------- Clavier virtuel : la page revient en place quand le champ perd le focus ----------
def test_page_remise_en_place_apres_clavier(ouvrir):
    pg = ouvrir(w=1024, h=768); jour(pg)
    r = pg.evaluate("""async()=>{const ta=document.createElement('textarea');ta.style.cssText='position:fixed;bottom:0;left:0';document.body.appendChild(ta);
      // Safari remonte la page à l'ouverture du clavier : on le simule
      const sp=document.createElement('div');sp.style.height='2000px';document.body.appendChild(sp);document.body.style.overflow='visible';document.documentElement.style.overflow='visible';
      ta.focus();window.scrollTo(0,400);const avant=window.scrollY;ta.blur();await new Promise(r=>setTimeout(r,200));
      const apres=window.scrollY;sp.remove();ta.remove();document.body.style.overflow='';document.documentElement.style.overflow='';return [avant,apres]}""")
    assert r[0] > 0 and r[1] == 0, r
    assert "interactive-widget=resizes-content" in pg.evaluate("()=>document.querySelector('meta[name=viewport]').content")


# ---------- Grosse commande : les bulles de tours passent à la ligne sur PC ----------
def test_grosse_commande_bulles_a_la_ligne(ouvrir):
    for w in (1366, 1920):
        pg = ouvrir(w=w, h=800)
        r = pg.evaluate(f"""()=>{{S.orders.forEach(o=>{{if(o.date==='{JOUR}')o.date=TODAY}});view.tab='planning';view.mode='jour';view.date=TODAY;prefs.vue='detail';
          const o=ordersOn(TODAY).find(o=>o.kind==='cmd');o.tours=genTours(302.5,8);render(true);
          const row=document.getElementById('row-'+o.id),c=row.querySelector('.r-tours'),b=c.getBoundingClientRect(),R=row.getBoundingClientRect();
          const T=[...c.querySelectorAll('.t')];return [T.length,T.filter(t=>{{const x=t.getBoundingClientRect();return x.right>b.right+1||x.bottom>R.bottom+1}}).length]}}""")
        assert r[0] >= 38 and r[1] == 0, (w, r)


# ---------- 31 déc. : annulation / réactivation, pompe BQA, heure, couleurs des infos ----------
def _aujourdhui(pg):
    pg.evaluate(f"()=>{{S.orders.forEach(o=>{{if(o.date==='{JOUR}')o.date=TODAY}});view.tab='planning';view.mode='jour';view.date=TODAY;prefs.vue='detail';render(true)}}")

def test_annulation_libere_les_reservations_et_reactivation(ouvrir):
    pg = ouvrir(w=1440, h=900); _aujourdhui(pg)
    id = pg.evaluate("()=>{const o=ordersOn(TODAY).find(o=>!TR(o).some(t=>t.s)&&!o.st);o.pompe={t:'36',f:'X',bon:false,resa:'ok'};o.cam='SP4';o.resa='ok';render(true);return o.id}")
    pg.click(f"#row-{id} .r-menu"); pg.wait_for_timeout(250); pg.click("#pop [data-pa=st][data-v=annulee]"); pg.wait_for_timeout(250)
    assert pg.evaluate(f"()=>statut(byId('{id}'))") != "annulee"
    pg.click("#pop [data-pa=cfok]"); pg.wait_for_timeout(300)          # simple confirmation
    t = pg.inner_text("#pop")
    assert pg.evaluate(f"()=>statut(byId('{id}'))") == "annulee" and "libérez les réservations" in t.lower() and "SP4" in t and "pompe" in t
    pg.click("#pop [data-pa=ok]"); pg.wait_for_timeout(200)
    assert pg.locator(f"#row-{id} [data-act=pompe]").count() == 0          # plus de bon de pompe demandé
    pg.click(f"#row-{id} .r-menu"); pg.wait_for_timeout(250); pg.click("#pop [data-pa=st][data-v=attente]"); pg.wait_for_timeout(300)
    assert "réactivée" in pg.inner_text("#pop") and pg.evaluate(f"()=>statut(byId('{id}'))") == "attente"
    pg.click("#pop [data-pa=ok]"); pg.wait_for_timeout(200)
    assert pg.locator(f"#row-{id} [data-act=pompe]").count() == 1
    assert not pg.errs

def test_alerte_pompe_bqa_formule_non_bqa(ouvrir):
    pg = ouvrir(w=1440, h=900); _aujourdhui(pg)
    id = pg.evaluate("()=>{const o=ordersOn(TODAY).find(o=>!/BQA/.test(o.f));o.pompe={t:'BQA',f:'X',bon:false};render(true);return o.id}")
    assert "BQA ?" in pg.inner_text(f"#row-{id}")
    assert pg.evaluate("()=>watchItems(TODAY).join(' ').includes('Pompe BQA, formule non BQA')")
    pg.evaluate(f"()=>{{byId('{id}').f='BQA C25/30';render(true)}}")
    assert "BQA ?" not in pg.inner_text(f"#row-{id}")

def test_heure_modifiable_avant_chargement(ouvrir):
    pg = ouvrir(w=1440, h=900); _aujourdhui(pg)
    id = pg.evaluate("()=>{const o=ordersOn(TODAY).find(o=>!TR(o).some(t=>t.s)&&!o.st);return o.id}")
    h0 = pg.evaluate(f"()=>byId('{id}').h")
    pg.click(f"#row-{id} .r-time"); pg.wait_for_timeout(250)
    pg.fill("#pf0", "10:15"); pg.select_option("#pf1", "retard")
    pg.evaluate("()=>popEl.querySelector('form').requestSubmit()"); pg.wait_for_timeout(250)
    assert f"{h0} → 10:15" in pg.inner_text("#pop")
    assert pg.evaluate(f"()=>byId('{id}').h") == h0                         # pas avant confirmation
    pg.click("#pop [data-pa=cfok]"); pg.wait_for_timeout(300)
    r = pg.evaluate(f"()=>{{const o=byId('{id}');return [o.h,o.pills.some(p=>p.c==='o'&&/Décalée/.test(p.t))]}}")
    assert r == ["10:15", True]
    # après un chargement : l'heure ne se change plus depuis le planning
    pg.evaluate(f"()=>{{const o=byId('{id}');TR(o)[0].s=1;render(true)}}")
    assert pg.get_attribute(f"#row-{id} .r-time", "data-act") is None
    assert not pg.errs

def test_couleurs_des_infos(ouvrir):
    pg = ouvrir(w=1440, h=900); _aujourdhui(pg)
    id = pg.evaluate("()=>{const o=ordersOn(TODAY)[0];o.pills=[{t:'Accès difficile',on:false}];S.config.infoC={'Appeler avant départ':'r'};render(true);return o.id}")
    pg.evaluate(f"()=>pillsPop(document.querySelector('#row-{id} .r-menu'),'{id}')"); pg.wait_for_timeout(250)
    pg.select_option("#pop .pe-r >> nth=0 >> select", "o")
    pg.click("#pop [data-pe=pre][data-v='Appeler avant départ']"); pg.wait_for_timeout(100)
    pg.evaluate("()=>popEl.querySelector('form').requestSubmit()"); pg.wait_for_timeout(300)
    r = pg.evaluate(f"()=>byId('{id}').pills.map(p=>p.t+':'+(p.c||''))")
    assert r == ["Accès difficile:o", "Appeler avant départ:r"], r
    assert pg.locator(f"#row-{id} .chip.c-r").count() == 1 and pg.locator(f"#row-{id} .chip.c-o").count() == 1
    assert not pg.errs


def test_fenetre_nouveautes_version(ouvrir):
    md = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    for tel in (False, True):
        pg = ouvrir(tel=tel) if tel else ouvrir(w=1440, h=900)
        assert pg.evaluate("md=>nouvPop(md)", md)
        d = pg.locator("dialog#nouv")
        assert d.is_visible()
        v = pg.evaluate("()=>REL.v")
        assert d.locator(".nv-v").inner_text() == "version " + v
        assert d.locator(".nv-b h4").count() >= 1 and d.locator(".nv-b li").count() >= 1
        assert "**" not in d.locator(".nv-b").inner_text()
        if tel:
            pg.wait_for_timeout(450); box = d.bounding_box(); vp = pg.viewport_size
            assert abs(box["y"] + box["height"] - vp["height"]) < 2 and box["width"] >= vp["width"] - 1, box   # feuille en bas d'écran
            d.locator(".nv-h [data-nv=x]").click()
        else:
            d.locator(".nv-f [data-nv=x]").click()
        pg.wait_for_timeout(100)
        assert pg.locator("dialog#nouv").count() == 0
        assert pg.evaluate("()=>prefs.vuRel") == v
        assert not pg.evaluate("md=>nouvPop(md)", md), "déjà vue sur cet appareil : ne revient pas"
        assert pg.evaluate("md=>nouvPop(md,true)", md)
        pg.keyboard.press("Escape"); pg.wait_for_timeout(100)
        assert pg.locator("dialog#nouv").count() == 0
        assert not pg.errs


def test_version_du_changelog_et_sections():
    import re
    txt = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    heads = re.findall(r"^## (.*)$", txt, flags=re.M)
    vs = [re.search(r"version ([\d.]+)$", h) for h in heads]
    assert all(vs), "chaque publication porte un numéro de version : " + str([h for h, v in zip(heads, vs) if not v])
    nums = [tuple(int(x) for x in v.group(1).split(".")) for v in vs]
    assert nums == sorted(nums, reverse=True) and len(set(nums)) == len(nums), "versions croissantes et uniques"


KAI_CARTE = """(a)=>{const o=ordersOn(TODAY)[0];const me=monEmail();prefs.chatTab='kai';S.chat=[{id:'k1',ts:Date.now(),by:'Kai',role:'bot',t:'Le client demande 8 h',ref:null,
  card:{aid:'act_1',type:a,oid:o.id,titre:'Modifier la commande',qui:'Client · '+TODAY,lignes:[{l:'Heure',av:'07:30',ap:'08:00'}],statut:'attente',exp:new Date(Date.now()+36e5).toISOString(),conf:[me],noms:['Morgan']}}];
  return o.id}"""


def test_kai_carte_dans_le_chat(ouvrir):
    pg = ouvrir(role="commercial", w=1440, h=900); _aujourdhui(pg)
    pg.evaluate(KAI_CARTE, "update"); pg.evaluate("()=>chatOpen()"); pg.wait_for_timeout(200)
    m = pg.locator(".chatwin .cw-m.r-bot")
    assert m.count() == 1 and "🤖" in m.locator(".cw-a").inner_text()
    c = m.locator(".kai-card")
    assert "07:30" in c.inner_text() and "08:00" in c.inner_text()
    assert c.locator("[data-kai=ok]").count() == 1 and c.locator("[data-kai=no]").count() == 1
    # une autre personne voit qui doit confirmer, sans bouton
    pg.evaluate("()=>{S.chat[0].card.conf=['autre@x'];chatRender(true)}")
    assert c.locator("[data-kai]").count() == 0 and "À confirmer par Morgan" in c.inner_text()
    # carte expirée / confirmée
    pg.evaluate("()=>{S.chat[0].card.exp=new Date(Date.now()-1000).toISOString();chatRender(true)}")
    assert "Expirée" in c.inner_text()
    pg.evaluate("()=>{Object.assign(S.chat[0].card,{statut:'confirmee',par:'Morgan'});chatRender(true)}")
    assert "Confirmée par Morgan" in c.inner_text()
    # en démo, le clic ne contacte aucun serveur
    pg.evaluate("()=>{Object.assign(S.chat[0].card,{conf:[monEmail()],statut:'attente',exp:new Date(Date.now()+36e5).toISOString()});chatRender(true)}")
    c.locator("[data-kai=ok]").click(); pg.wait_for_timeout(100)
    assert "Démo" in pg.locator(".toast").last.inner_text()
    assert not pg.errs


def test_kai_application_comme_une_saisie(ouvrir):
    pg = ouvrir(role="commercial", w=1440, h=900); _aujourdhui(pg)
    r = pg.evaluate("""()=>{const o=ordersOn(TODAY).find(x=>x.kind==='cmd'&&!TR(x).some(t=>t.s));delete o.modv;
      const res=kaiApply({type:'update',commandeId:o.id,changes:{heure:'08:05',m3:15,commentaire:'Prévenir le chef de chantier'}});
      return {res,h:o.h,m3:total(o),modv:!!o.modv,info:o.pills.at(-1)}}""")
    assert r["res"]["ok"] and r["h"] == "08:05" and r["m3"] == 15, r
    assert r["modv"], "modification du commercial : à valider par le centraliste"
    assert r["info"]["t"] == "Prévenir le chef de chantier" and r["info"]["c"] == "o"
    j = pg.evaluate("()=>JSON.stringify(pending).includes('Kai (confirmé par')||JSON.stringify(S.journal||{}).includes('Kai (confirmé par')")
    assert j, "noté au journal"
    # commande en chargement : jour et heure figés, annulation refusée
    r = pg.evaluate("""()=>{const o=ordersOn(TODAY).find(x=>x.kind==='cmd');o.tours[0].s=1;
      return [kaiApply({type:'update',commandeId:o.id,changes:{heure:'09:00'}}).ok,kaiApply({type:'cancel',commandeId:o.id,changes:{}}).ok]}""")
    assert r == [False, False]
    # nouvelle commande proposée par Kai, confirmée par le commercial : part en « à placer »
    r = pg.evaluate("""()=>{const n=S.clients.length;const res=kaiApply({type:'create',changes:{date:TODAY,heure:'10:00',m3:9,client:'Client Kai Démo',chantier:'Lot 4',adresse:'2 rue Imaginaire'}});
      const o=byId(res.oid);return {ok:res.ok,kind:o.kind,m3:total(o),cl:cl(o.cl).n,ch:chan(o.ch).nom,nc:S.clients.length-n}}""")
    assert r == {"ok": True, "kind": "aplacer", "m3": 9, "cl": "Client Kai Démo", "ch": "Lot 4", "nc": 1}, r
    assert not pg.errs


KAI_SERVEUR = """(action)=>{MODE='shared';SB={auth:{getSession:async()=>({data:{session:{access_token:'jeton-test'}}})},rpc:async()=>({data:null,error:{message:'x'}})};
  window._appels=[];window.fetch=async(u,o)=>{const b=JSON.parse(o.body||'{}');_appels.push([u.replace(/^.*\\/kai/,''),b]);
    const j=/\\/confirm$/.test(u)?{status:'confirmed',action}:{status:'ok'};return new Response(JSON.stringify(j),{status:200})}}"""


def test_kai_confirmer_au_dessus_du_chat_et_signale_au_serveur(ouvrir):
    for tel in (False, True):
        pg = ouvrir(role="commercial", tel=tel) if tel else ouvrir(role="commercial", w=1440, h=900)
        _aujourdhui(pg)
        pg.evaluate(KAI_SERVEUR, {"id": "act_1", "type": "create", "commandeId": None, "changes": {"date": "2027-01-04", "heure": "15:30", "m3": 8, "client": "Client Kai Démo", "chantier": "Lot 9", "formule": "", "pompe": {"type": "36", "fournisseur": "Fica", "ml": 0}, "complementPossible": True}})
        pg.evaluate(KAI_CARTE, "create"); pg.evaluate("()=>chatOpen()"); pg.wait_for_timeout(200)
        pg.locator(".kai-card [data-kai=ok]").click(); pg.wait_for_timeout(250)
        b = pg.locator("#pop [data-pa=cfok]")
        assert b.is_visible()
        box = b.bounding_box()
        dessus = pg.evaluate("([x,y])=>!!document.elementFromPoint(x,y).closest('#pop')", [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
        assert dessus, "la confirmation s'ouvre au-dessus du chat"
        b.click(); pg.wait_for_timeout(400)
        appels = pg.evaluate("()=>_appels")
        assert [a[0] for a in appels] == ["/actions/act_1/confirm", "/actions/act_1/applied"], appels
        assert appels[1][1]["ok"] is True, appels[1][1]
        o = pg.evaluate(f"()=>{{const o=byId('{appels[1][1]['commandeId']}');return {{f:o.f,h:o.h,date:o.date,p:o.pompe&&o.pompe.t+'/'+o.pompe.f,plus:o.plus,kind:o.kind}}}}")
        assert o == {"f": "", "h": "15:30", "date": "2027-01-04", "p": "36/Fica", "plus": True, "kind": "aplacer"}, o
        assert not pg.errs


def test_kai_echec_d_application_signale(ouvrir):
    pg = ouvrir(role="commercial", w=1440, h=900); _aujourdhui(pg)
    pg.evaluate(KAI_SERVEUR, {"id": "act_1", "type": "update", "commandeId": "nexistepas", "changes": {"heure": "08:00"}})
    pg.evaluate(KAI_CARTE, "update"); pg.evaluate("()=>chatOpen()"); pg.wait_for_timeout(200)
    pg.locator(".kai-card [data-kai=ok]").click(); pg.wait_for_timeout(200)
    pg.locator("#pop [data-pa=cfok]").click(); pg.wait_for_timeout(400)
    appels = pg.evaluate("()=>_appels")
    assert appels[1][0] == "/actions/act_1/applied" and appels[1][1] == {"ok": False, "error": "commande introuvable"}, appels
    assert "Non appliquée" in pg.locator(".toast").last.inner_text()
    assert not pg.errs


def test_chat_message_affiche_tout_de_suite_et_kai_ecrit(ouvrir):
    pg = ouvrir(role="centraliste", tel=True)
    pg.evaluate("()=>{S.chat=[];prefs.chatTab='kai';chatOpen()}"); pg.wait_for_timeout(150)
    # le message apparaît dans le même instant, sans attendre le serveur ni un rendu du planning
    n = pg.evaluate("()=>{window.render=()=>{};chatSend('Bonjour tout de suite');return document.querySelectorAll('.chatwin .cw-m').length}")
    assert n == 1
    assert "Bonjour tout de suite" in pg.locator(".chatwin .cw-m").inner_text()
    # « Kai écrit… » diffusé par le serveur
    pg.evaluate("()=>kaiTyping({until:new Date(Date.now()+18e4).toISOString()})")
    t = pg.locator(".chatwin .cw-typing")
    assert t.is_visible() and "Kai écrit" in t.inner_text()
    # disparaît dès que Kai poste
    pg.evaluate("()=>{S.chat.push({id:'k9',ts:Date.now(),by:'Kai',role:'bot',t:'Voilà'});chatRender()}")
    assert pg.locator(".chatwin .cw-typing").count() == 0
    # et tout seul au bout du délai (jamais plus de 3 minutes)
    pg.evaluate("()=>kaiTyping({until:new Date(Date.now()+300).toISOString()})")
    assert pg.locator(".chatwin .cw-typing").count() == 1
    pg.wait_for_timeout(600)
    assert pg.locator(".chatwin .cw-typing").count() == 0
    j = pg.evaluate("()=>{kaiTyping({until:new Date(Date.now()+36e5).toISOString()});return KAI_T.jusqua-Date.now()}")
    assert j <= 180000
    pg.evaluate("()=>kaiTyping({stop:true})")
    assert pg.locator(".chatwin .cw-typing").count() == 0
    assert not pg.errs


def test_appui_craie_remplit_depuis_le_doigt_et_glisse(ouvrir):
    pg = ouvrir(role="centraliste", tel=True)
    nav = pg.locator(".nav-b")
    b = nav.nth(1); bx = b.bounding_box()
    pg.mouse.move(bx["x"] + 15, bx["y"] + 12); pg.mouse.down(); pg.wait_for_timeout(300)
    r = pg.evaluate("()=>{const d=document.querySelector('.nav-b .tf-d');return d&&[d.style.getPropertyValue('--px'),parseFloat(d.style.getPropertyValue('--r'))]}")
    assert r and r[0] == "15.0px" and r[1] > 20, r          # le disque part du doigt et grandit
    assert "tf-inv" in b.get_attribute("class")              # texte inversé sur le disque
    pg.mouse.up(); pg.wait_for_timeout(700)
    assert pg.locator(".tf-d").count() == 0                   # puis se vide et disparaît
    # glisser le doigt d'un onglet à son voisin : l'action part sur l'onglet visé
    nav.nth(0).click(); pg.wait_for_timeout(600)
    t0 = pg.evaluate("()=>view.tab")
    a, c = nav.nth(0).bounding_box(), nav.nth(1).bounding_box()
    pg.evaluate("""([x0,y,x1])=>{const t=document.elementFromPoint(x0,y);const ev=(n,x,el)=>el.dispatchEvent(new PointerEvent(n,{bubbles:true,clientX:x,clientY:y,pointerId:7,isPrimary:true,pointerType:'touch'}));
      ev('pointerdown',x0,t);ev('pointermove',(x0+x1)/2,t);ev('pointermove',x1,t);ev('pointerup',x1,document.elementFromPoint(x1,y))}""",
                [a["x"] + a["width"] / 2, a["y"] + a["height"] / 2, c["x"] + c["width"] / 2])
    pg.wait_for_timeout(300)
    assert pg.evaluate("()=>view.tab") == "demandes" and t0 != "demandes"
    assert not pg.errs


def test_chat_onglets_equipe_et_kai(ouvrir):
    pg = ouvrir(role="centraliste", tel=True)
    pg.evaluate("""()=>{prefs.chatTab='equipe';S.chat=[{id:'h1',ts:Date.now()-9e4,by:'Morgan',role:'commercial',t:'Entre nous'},
      {id:'k1',ts:Date.now()-6e4,by:'Kai',role:'bot',t:'Réponse de Kai'},{id:'h2',ts:Date.now()-3e4,by:'Morgan',role:'commercial',t:'Kai, la commande de 8 h ?',canal:'kai'}];
      prefs.chatSeen=0;prefs.chatSeenK=0;chatOpen()}""")
    pg.wait_for_timeout(200)
    txt = pg.locator(".chatwin .cw-l").inner_text()
    assert "Entre nous" in txt and "Réponse de Kai" not in txt and "la commande de 8 h" not in txt
    assert pg.locator(".cw-tabs [data-cw=kai] .cw-n").inner_text().strip() == "2", "non-lus de l'onglet Kai"
    # message écrit dans l'onglet Équipe : pas pour Kai
    pg.evaluate("()=>chatSend('Bonjour l\\'équipe')")
    assert pg.evaluate("()=>S.chat.at(-1).canal") is None
    pg.locator(".cw-tabs [data-cw=kai]").click(); pg.wait_for_timeout(200)
    txt = pg.locator(".chatwin .cw-l").inner_text()
    assert "Réponse de Kai" in txt and "la commande de 8 h" in txt and "Entre nous" not in txt
    assert pg.locator(".cw-tabs [data-cw=kai] .cw-n").inner_text().strip() == ""
    pg.evaluate("()=>chatSend('Kai, merci')")
    assert pg.evaluate("()=>S.chat.at(-1).canal") == "kai", "message de l'onglet Kai transmis à Kai"
    # « Kai écrit… » se voit sur l'onglet quand on est dans Équipe
    pg.locator(".cw-tabs [data-cw=equipe]").click(); pg.wait_for_timeout(150)
    pg.evaluate("()=>kaiTyping({until:new Date(Date.now()+6e4).toISOString()})")
    assert "écrit" in pg.locator(".cw-tabs [data-cw=kai]").inner_text()
    assert pg.locator(".chatwin .cw-typing").count() == 0
    assert not pg.errs


def test_appui_long_sur_une_ligne_ouvre_son_menu(ouvrir):
    pg = ouvrir(role="centraliste", tel=True); jour(pg)
    row = pg.locator(".row[data-id]").first
    bx = row.locator(".r-client, .r-site, .r-h").first.bounding_box() or row.bounding_box()
    pg.mouse.move(bx["x"] + 8, bx["y"] + 6); pg.mouse.down(); pg.wait_for_timeout(250)
    assert "lp-row" in row.get_attribute("class")
    pg.wait_for_timeout(350); pg.mouse.up(); pg.wait_for_timeout(250)
    assert pg.locator("#pop").is_visible(), "le menu de la commande est ouvert et le reste après le lever du doigt"
    pg.keyboard.press("Escape"); pg.wait_for_timeout(150)
    # un clic normal juste après n'est pas avalé
    pg.wait_for_timeout(900)
    # le doigt qui glisse (défilement) n'ouvre rien
    pg.mouse.move(bx["x"] + 8, bx["y"] + 6); pg.mouse.down(); pg.mouse.move(bx["x"] + 8, bx["y"] + 40, steps=3); pg.wait_for_timeout(600); pg.mouse.up()
    assert not pg.locator("#pop").is_visible()
    assert not pg.errs


def test_interrupteur_et_onglet_ouvert_sans_effet_inutile(ouvrir):
    pg = ouvrir(role="centraliste", tel=True)
    on = pg.locator(".nav-b.on").first
    bx = on.bounding_box(); pg.mouse.move(bx["x"] + 10, bx["y"] + 10); pg.mouse.down(); pg.wait_for_timeout(200)
    assert pg.locator(".tf-d").count() == 0, "pas de remplissage sur l'onglet déjà ouvert"
    pg.mouse.up()
    assert pg.evaluate("()=>getComputedStyle(document.documentElement).webkitTapHighlightColor") in ("rgba(0, 0, 0, 0)", "transparent")
    pg.evaluate("()=>{prefs.voirMasq=false}")
    pg.evaluate("()=>document.getElementById('me').click()"); pg.wait_for_timeout(400)
    tg = pg.locator("[data-pa=voirmasq]")
    assert tg.count() == 1
    if tg.count():
        b = tg.bounding_box(); pg.mouse.click(b["x"] + 20, b["y"] + b["height"] / 2); pg.wait_for_timeout(200)
        assert pg.evaluate("()=>!!prefs.voirMasq") is False, "le texte de la ligne ne bascule pas"
        tg.locator(".tg").click(); pg.wait_for_timeout(200)
        assert pg.evaluate("()=>!!prefs.voirMasq") is True, "l'interrupteur bascule"
    assert not pg.errs


def test_actions_sans_evenement_et_reglages_avant_chargement(ouvrir):
    pg = ouvrir(role="centraliste", tel=True); jour(pg)
    # menu ⋯ → « Itinéraire » appelle act() sans vrai événement : ne doit pas planter
    pg.evaluate("()=>{const o=ordersOn(view.date).find(x=>x.ch)||ordersOn(view.date)[0];window.open=()=>null;act('map',document.body,o,{})}")
    pg.evaluate("()=>{const s=S.days;S.days=null;try{dayRO('2026-11-04')}finally{S.days=s}}")
    assert not pg.errs, pg.errs


def test_kai_desactive_masque_son_onglet(ouvrir):
    pg = ouvrir(role="centraliste", tel=True)
    pg.evaluate("()=>{KAI={actif:false};prefs.chatTab='kai';S.chat=[{id:'k1',ts:Date.now(),by:'Kai',role:'bot',t:'Réponse de Kai'},{id:'h1',ts:Date.now(),by:'Morgan',role:'commercial',t:'Entre nous'}];chatOpen()}")
    pg.wait_for_timeout(200)
    assert not pg.locator(".cw-tabs").is_visible()
    txt = pg.locator(".chatwin .cw-l").inner_text()
    assert "Entre nous" in txt and "Réponse de Kai" not in txt
    pg.evaluate("()=>chatSend('Bonjour')")
    assert pg.evaluate("()=>S.chat.at(-1).canal") is None, "Kai désactivé : rien n'est envoyé à Kai"
    pg.evaluate("()=>{KAI={actif:true};chatRender()}")
    assert pg.locator(".cw-tabs").is_visible()
    assert not pg.errs


def _appui(pg, loc, ms):
    """vrai geste tactile (le navigateur n'envoie pas de clic après un appui long)"""
    cdp = pg.context.new_cdp_session(pg)
    b = loc.bounding_box(); pt = {"x": b["x"] + b["width"] / 2, "y": b["y"] + b["height"] / 2}
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [pt]}); pg.wait_for_timeout(ms)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []}); pg.wait_for_timeout(450)


def test_appui_long_ouvre_menus_et_boutons(ouvrir):
    pg = ouvrir(role="centraliste", tel=True)
    _appui(pg, pg.locator(".nav-b").last, 900)
    assert pg.locator(".sheet-scrim").count() == 1, "« Plus » s'ouvre et reste ouvert au lever du doigt"
    it = pg.locator(".sheet-it").nth(1); v = it.get_attribute("data-v")
    _appui(pg, it, 900)
    assert pg.evaluate("()=>view.tab") == v and pg.locator(".sheet-scrim").count() == 0
    _appui(pg, pg.locator(".nav-b").last, 60)      # appui bref : toujours une seule ouverture
    assert pg.locator(".sheet-scrim").count() == 1
    _appui(pg, pg.locator(".sheet-me"), 900)
    assert pg.evaluate("()=>popEl.classList.contains('as-sheet')")
    haut, date = pg.evaluate("()=>[popEl.getBoundingClientRect().top,document.querySelector('.top .t-c').getBoundingClientRect().bottom]")
    assert 0 <= haut - date < 12, "les Réglages montent jusque sous la date"
    b = pg.locator("#pop .pop-b", has_text="Imprimer").first; b.scroll_into_view_if_needed(); pg.wait_for_timeout(100)
    _appui(pg, b, 900)
    assert "Imprimer ou sauvegarder" in pg.locator("#pop").inner_text()
    assert not pg.errs


def test_annee_de_la_semaine(ouvrir):
    pg = ouvrir(role="centraliste")
    assert pg.evaluate("()=>[anSem('2027-01-01'),isoWeek('2027-01-01'),anSem('2027-01-04'),isoWeek('2027-01-04')]") == [2026, 53, 2027, 1]


def test_vues_du_jour_visibles_sur_ordinateur(ouvrir):
    for w, h in ((1920, 1006), (1440, 900), (1100, 800)):
        pg = ouvrir(role="centraliste", w=w, h=h); jour(pg); pg.wait_for_timeout(150)
        v = pg.locator(".foot .vue-c"); b = v.bounding_box(); f = pg.locator(".foot").bounding_box()
        assert abs(b["x"] + b["width"] / 2 - f["x"] - f["width"] / 2) < 3, (w, b)
        for k in ("encours", "simple", "detail"):
            bt = v.locator(f"[data-v={k}]")
            if bt.count():
                bt.click(timeout=3000); pg.wait_for_timeout(100)
                assert pg.evaluate("()=>prefs.vue") == k
        assert not pg.errs


def test_fenetre_formule_sur_telephone(ouvrir):
    """⋯ puis Formule : marge du menu, feuille pleine largeur, rien ne dépasse, poignée et Enregistrer visibles."""
    for largeur in (320, 360, 394, 430):
        pg = ouvrir("centraliste", tel=True, w=largeur, h=780)
        jour(pg)
        pg.locator(".row .r-menu").nth(1).click()
        pg.wait_for_timeout(300)
        m = pg.evaluate("()=>{const r=popEl.getBoundingClientRect();return [r.x,innerWidth-r.right]}")
        assert min(m) >= 6, m
        pg.locator("#pop .om-q", has_text="Formule").click()
        pg.wait_for_timeout(600)
        r = pg.evaluate("""()=>{popEl.scrollTop=200;const p=popEl.getBoundingClientRect(),g=popEl.querySelector('.sheet-grab').getBoundingClientRect(),
          s=popEl.querySelector('button[type=submit]').getBoundingClientRect(),d=[...popEl.querySelectorAll('.pf-fx *')].filter(e=>{const q=e.getBoundingClientRect();return q.width&&(q.right>p.right+1||q.left<p.left-1)}).map(e=>e.className);
          return {x:p.x,w:p.width,iw:innerWidth,sw:popEl.scrollWidth-popEl.clientWidth,d,g:g.height,bas:innerHeight-s.bottom,gauche:popEl.querySelector('.fst-r label').getBoundingClientRect().left-popEl.querySelector('.qrow').getBoundingClientRect().left}}""")
        assert r["x"] == 0 and r["w"] == r["iw"] and r["sw"] <= 0 and not r["d"], r
        assert r["g"] >= 24 and abs(r["bas"]) <= 1 and abs(r["gauche"]) <= 1, r
