"""Garde-fous de mise en page : sur les écrans principaux, à plusieurs largeurs, rien ne dépasse de l'écran
et aucun bouton n'en recouvre un autre. Une retouche de style qui casse un autre écran est repérée ici."""
import pytest

ECRANS = {
    "jour": "()=>{view.tab='planning';view.mode='jour';view.date='2026-11-04';render(true)}",
    "semaine": "()=>{view.tab='planning';view.mode='semaine';view.date='2026-11-04';render(true)}",
    "agregats": "()=>{view.tab='agregats';view.date='2026-11-04';render(true)}",
    "commande": "()=>{view.tab='planning';view.mode='jour';view.date='2026-11-04';render(true);openOrderForm(byId('o19'))}",
    "aide": "()=>{prefs.aideOn=true;view.tab='aide';render(true);document.querySelectorAll('.aide-d').forEach(d=>d.open=true)}",
}
LARGEURS = [("tel", None), ("1100", 1100), ("1366", 1366), ("1920", 1920)]

CONTROLE = """()=>{
  const W=innerWidth,out={deborde:[],chevauche:[]};
  if(document.documentElement.scrollWidth>W+1)out.deborde.push('page '+document.documentElement.scrollWidth+'px');
  const vis=(e,occ=true)=>{const r=e.getBoundingClientRect();if(!r.width||!r.height)return null;const s=getComputedStyle(e);if(s.visibility==='hidden'||+s.opacity===0)return null;
    for(let x=e;x;x=x.parentElement){const cs=getComputedStyle(x);if(cs.display==='none')return null}
    if(!occ)return r;
    const cx=Math.min(Math.max(r.left+r.width/2,1),W-1),cy=r.top+r.height/2;if(cy<0||cy>innerHeight)return r;
    const top=document.elementFromPoint(cx,cy);if(top&&!e.contains(top)&&!top.contains(e)&&!(e.labels&&[...e.labels].some(l=>l.contains(top))))return null;   // caché derrière un bandeau fixe
    return r};
  const dr=document.getElementById('drawer'),ouvert=dr&&!dr.hidden;
  const B=[...document.querySelectorAll(ouvert?'#drawer button,#drawer input,#drawer select':'#main button,#head button,#main input')].filter(e=>!e.closest('.an,.toast,[hidden],.wk-scroll'));
  const R=B.map(e=>[e,vis(e)]).filter(x=>x[1]);
  // boutons qui dépassent de l'écran à droite
  B.map(e=>[e,vis(e,false)]).filter(x=>x[1]).forEach(([e,r])=>{if(r.right>W+2&&!e.closest('.wb-in,.hb-add,.tbl-wrap,.watchbar'))out.deborde.push((e.dataset.act||e.className||e.tagName)+' '+Math.round(r.right))});
  // chevauchements entre boutons voisins (même parent proche)
  for(let i=0;i<R.length;i++)for(let j=i+1;j<R.length;j++){const [a,ra]=R[i],[b,rb]=R[j];if(a.contains(b)||b.contains(a))continue;
    const ix=Math.min(ra.right,rb.right)-Math.max(ra.left,rb.left),iy=Math.min(ra.bottom,rb.bottom)-Math.max(ra.top,rb.top);
    if(ix>4&&iy>4&&ix*iy>0.25*Math.min(ra.width*ra.height,rb.width*rb.height))out.chevauche.push((a.dataset.act||a.textContent.trim().slice(0,18))+' / '+(b.dataset.act||b.textContent.trim().slice(0,18)))}
  out.deborde=[...new Set(out.deborde)].slice(0,8);out.chevauche=[...new Set(out.chevauche)].slice(0,8);return out}"""

@pytest.mark.parametrize("ecran", list(ECRANS))
@pytest.mark.parametrize("nom,w", LARGEURS)
def test_rien_ne_deborde_ni_ne_se_chevauche(ouvrir, ecran, nom, w):
    pg = ouvrir(tel=(nom == "tel"), w=w, h=900 if w else None)
    pg.evaluate(ECRANS[ecran]); pg.wait_for_timeout(450)
    r = pg.evaluate(CONTROLE)
    assert r == {"deborde": [], "chevauche": []}, f"{ecran} à {nom} : {r}"
    assert pg.errs == []
