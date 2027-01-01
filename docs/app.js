// Page de suivi : les offres vivent dans offres.chiffre, à la racine du dépôt, illisible sans le mot de passe.
const DEPOT = location.pathname.split('/')[1]; // clemtoon.github.io/<dépôt>/
const FICHIER = `https://api.github.com/repos/clemtoon/${DEPOT}/contents/offres.chiffre`;
const AUTEUR = { name: 'clemtoon', email: 'clemtoon@users.noreply.github.com' }; // sans lui, GitHub signerait chaque modification avec l'adresse mail du compte
const STATUTS = ['en attente', 'refusée', 'contre-offre', 'acceptée', 'à vérifier', 'achetée', 'remboursée', 'vendue', 'abandonnée'];
const OUVERTS = STATUTS.slice(0, 5), RELANCES = STATUTS.slice(0, 3);
const CHAMPS = ['lien', 'article', 'vendeur', 'statut', 'offre', 'contre', 'prix', 'evt', 'relance', 'note'], PRIX = ['offre', 'contre', 'prix'];
const $ = id => document.getElementById(id);
const el = (balise, props = {}, ...enfants) => { const e = Object.assign(document.createElement(balise), props); e.append(...enfants); return e; };

/* --- Dates et règles de relance --- */
const jour = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, 0)}-${String(d.getDate()).padStart(2, 0)}`;
const plus = (s, n) => { const [a, m, j] = s.split('-').map(Number); return jour(new Date(a, m - 1, j + n)); };
const joli = s => { const [a, m, j] = s.split('-').map(Number), d = new Date(a, m - 1, j); return d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: Math.abs(d - Date.now()) < 300 * 864e5 ? undefined : 'numeric' }); };
// Une date choisie à la main vaut jusqu'à une réponse plus récente qu'elle ; sinon DELAI jours après la dernière réponse
const DELAI = 15;
const relance = o => o.relance && o.relance >= o.evt ? o.relance : RELANCES.includes(o.statut) ? plus(o.evt, DELAI) : '';
const ouverte = o => OUVERTS.includes(o.statut);
const due = o => ouverte(o) && !!relance(o) && relance(o) <= jour();
const euros = n => n.toLocaleString('fr-FR', { maximumFractionDigits: 2 }) + ' €';
const photoSure = u => /^https:\/\/images\d*\.vinted\.net\//.test(u || '') ? u : '';
const lienSur = u => /^https:\/\/www\.vinted\.[a-z.]+\//.test(u || '') ? u : '';

/* --- Données : copie sur le téléphone, puis GitHub --- */
// Préfixe : les autres pages de clemtoon.github.io partagent la même mémoire
const garder = (nom, v) => localStorage.setItem('offres:' + nom, JSON.stringify(v));
const reprendre = (nom, defaut) => { try { return JSON.parse(localStorage.getItem('offres:' + nom)) ?? defaut; } catch { return defaut; } };
let cle = reprendre('cle', null), mdp = reprendre('mdp', null), donnees = reprendre('donnees', { le: '', offres: {} }), sha = null;
const attente = reprendre('attente', []); // modifications pas encore envoyées : [identifiant, champs changés, ou null pour supprimer]

async function github(options) {
  const r = await fetch(FICHIER, { cache: 'no-store', signal: AbortSignal.timeout(20000), headers: { Accept: 'application/vnd.github+json', ...cle && { Authorization: 'Bearer ' + cle } }, ...options });
  if (!r.ok) throw Object.assign(new Error('GitHub ' + r.status), { code: r.status });
  return r.json();
}
function appliquer([id, champs]) {
  const avant = donnees.offres[id], { lien, conv } = champs ?? avant ?? {}, adresses = [lien, conv].filter(Boolean);
  if (!champs) {
    delete donnees.offres[id];
    donnees.ignorees = [...new Set([...donnees.ignorees ?? [], ...adresses])]; // sync.py ne la fera pas revenir pour une simple contre-offre ou un message
  } else if (avant || champs.article) { // sinon, supprimée entre-temps depuis un autre appareil
    donnees.offres[id] = { ...avant, ...champs };
    if (!avant && donnees.ignorees) donnees.ignorees = donnees.ignorees.filter(a => !adresses.includes(a));
  }
}
// Même format que charge() et enregistre() dans sync.py : sel (16 octets), iv (12), JSON en AES-GCM
let sel, coffre;
async function ouvrirCoffre(s) {
  if (coffre && String(s) === String(sel)) return;
  const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(mdp), 'PBKDF2', false, ['deriveKey']);
  coffre = await crypto.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt: s, iterations: 600000 }, base, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
  sel = s;
}
async function dechiffrer(texte) {
  const b = Uint8Array.from(atob(texte), c => c.charCodeAt());
  await ouvrirCoffre(b.slice(0, 16));
  return JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: b.slice(16, 28) }, coffre, b.slice(28))));
}
async function chiffrer(d) {
  const iv = crypto.getRandomValues(new Uint8Array(12)), c = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, coffre, new TextEncoder().encode(JSON.stringify(d)));
  return btoa(Array.from([...sel, ...iv, ...new Uint8Array(c)], b => String.fromCharCode(b)).join(''));
}
async function lire() {
  const j = await github();
  donnees = await dechiffrer(j.content);
  sha = j.sha;
  attente.forEach(appliquer);
  garder('donnees', donnees);
  dessiner();
}
async function envoyer() {
  if (attente.length && !cle) return deconnecter('Pour modifier, colle aussi ta clé GitHub. Ta modification est gardée.');
  for (let essais = 0; attente.length;) {
    if (!sha) await lire();
    const n = attente.length, content = await chiffrer(donnees);
    try {
      const j = await github({ method: 'PUT', body: JSON.stringify({ message: 'Modifie une offre depuis la page', author: AUTEUR, committer: AUTEUR, content, sha }) });
      sha = j.content.sha; attente.splice(0, n); garder('attente', attente);
    } catch (e) {
      if (e.code !== 409 || ++essais > 3) throw e;
      sha = null; // le fichier a changé entre-temps : on le relit et on y remet nos modifications
    }
  }
}
// Un seul échange avec GitHub à la fois
let file = Promise.resolve();
const synchroniser = () => { if (mdp) file = file.then(async () => { await lire(); await envoyer(); }).catch(echec); };
function changer(id, champs) {
  attente.push([id, champs]); appliquer([id, champs]);
  garder('attente', attente); garder('donnees', donnees);
  dessiner();
  file = file.then(envoyer).catch(echec);
}
function echec(e) {
  console.error(e);
  if (e.name === 'OperationError') return deconnecter('Le mot de passe a changé, entre le nouveau.');
  if (e.code === 401) return deconnecter('Cette clé n’est plus valable. Crée-en une nouvelle.');
  if (e.code === 403 || e.code === 404) return dire(attente.length ? 'Pas enregistré : ta clé doit avoir le droit « Contents : Read and write ».' : 'GitHub refuse la lecture pour l’instant, réessaie plus tard.', 8000);
  dire(attente.length ? 'Pas de réseau : ta modification est gardée, elle partira toute seule.' : 'Pas de réseau : voici la dernière version connue.', 5000);
}

/* --- Gestes, repris d'EasyList --- */
document.addEventListener('touchstart', () => {}, { passive: true }); // sans lui, l'iPhone n'applique pas :active aux boutons
const calme = matchMedia('(prefers-reduced-motion: reduce)');
let finMessage;
const taire = () => $('msg').classList.remove('vu');
function dire(texte, ms = 3000, action) {
  clearTimeout(finMessage);
  $('msg').replaceChildren(el('span', { textContent: texte }), ...action ? [el('button', { textContent: action[0], onclick: () => { taire(); action[1](); } })] : []);
  $('msg').classList.add('vu');
  finMessage = setTimeout(taire, ms);
}
const fiche = $('fiche');
async function replier() {
  if (!fiche.open) return;
  fiche.classList.add('sort');
  if (!calme.matches) await fiche.animate([{}, { transform: 'translateY(100%)' }], { duration: 220, easing: 'cubic-bezier(.4, 0, 1, 1)', fill: 'forwards' }).finished.catch(() => {});
  fiche.close(); fiche.classList.remove('sort'); fiche.getAnimations().forEach(a => a.cancel());
}
fiche.onclick = e => { if (e.target === fiche) replier(); };
fiche.oncancel = e => { e.preventDefault(); replier(); };
fiche.querySelector('.croix').onclick = replier;
visualViewport?.addEventListener('resize', () => document.documentElement.style.setProperty('--clavier', Math.max(0, innerHeight - visualViewport.height) + 'px'));
const placer = duree => { const s = $('filtres'), b = s.querySelector('[aria-pressed="true"]'); if (b.offsetWidth) for (const [k, v] of [['--d', duree], ['--x', b.offsetLeft + 'px'], ['--l', b.offsetWidth + 'px']]) s.style.setProperty(k, v); };
new ResizeObserver(() => placer('0s')).observe($('filtres'));

/* --- Affichage --- */
let actives = true;
const disparue = o => ouverte(o) && !!o.disparue; // adresse testée chaque matin par sync.py
const visible = o => !actives || !disparue(o);
$('actives').onclick = () => {
  $('actives').ariaPressed = actives = !actives;
  dessiner();
};
let filtre = 'cours';
const FILTRES = { cours: ouverte, relancer: due, achetees: o => o.statut === 'achetée', toutes: () => true };
// Sur l'étiquette, le prix le plus bas du vendeur ; à défaut, ton offre
const lesMontants = o => [...[['Contre-offre', o.contre], ['Affiché', o.prix]].sort((a, b) => a[1] - b[1]), ['Ton offre', o.offre]].filter(m => m[1] != null);
function ligne([id, o]) {
  const montants = lesMontants(o), autres = montants.slice(1).filter(([n]) => n !== 'Affiché'), r = ouverte(o) && relance(o), photo = photoSure(o.photo), cible = lienSur(o.conv) ? o.conv + '?login=true&source=email&t=in&type=conversation' : lienSur(o.lien); // comme dans les mails
  // Toucher la photo ou le nom ouvre la conversation Vinted ; à défaut l'annonce, à défaut la fiche
  const versVinted = (classe, ...enfants) => cible ? el('a', { className: classe, href: cible, target: '_blank', rel: 'noopener' }, ...enfants) : el('button', { className: classe, onclick: () => ouvrir(id) }, ...enfants);
  const mini = versVinted(disparue(o) ? 'mini disparue' : 'mini', ...disparue(o) ? ['Annonce disparue'] : photo ? [el('img', { src: photo, alt: '', loading: 'lazy', onerror: e => e.target.remove() })] : []);
  mini.tabIndex = -1; mini.ariaHidden = 'true'; // même lien que le nom, juste à côté
  return glisser(id, el('li', { className: 'ligne' },
    el('div', { className: 'gauche' }, mini, o.prix != null ? el('span', { className: 'annonce' }, 'Affiché ', el('b', { textContent: euros(o.prix) })) : ''),
    versVinted('nom', el('b', { textContent: o.article }),
      el('span', { className: 'doux petit' }, el('span', { className: 'etat ' + o.statut.split(' ').pop(), textContent: o.statut }), [o.vendeur, joli(o.evt)].filter(Boolean).join(' · ')),
      ...autres.length ? [el('span', { className: 'doux petit', textContent: autres.map(([n, v]) => n + ' ' + euros(v)).join(' · ') })] : [],
      ...o.note ? [el('span', { className: 'doux petit', textContent: o.note })] : []),
    montants.length ? el('div', { className: 'prix' }, el('span', { textContent: montants[0][0] }), euros(montants[0][1])) : '',
    el('div', { className: 'bas-ligne' },
      r ? el('button', { className: 'leger', textContent: '+30 jours', onclick: () => repousser(id) }) : '',
      el('button', { className: 'leger', textContent: 'Modifier', onclick: () => ouvrir(id) }),
      r ? el('span', { className: 'petit ' + (due(o) ? 'due' : 'doux'), textContent: (due(o) ? 'Depuis le ' : 'Relance le ') + joli(r) }) : '')));
}
function supprimer(id) {
  const avant = donnees.offres[id];
  if (!avant) return;
  changer(id, null);
  dire('Offre supprimée', 6000, ['Annuler', () => changer(id, avant)]);
}
// Au doigt, glisser une offre vers la gauche la supprime ; relâchée avant le rouge, elle revient
function glisser(id, li) {
  let x = null, y, dx, tire = false;
  const assez = () => dx < -Math.min(150, li.offsetWidth * .4);
  li.onpointerdown = e => { tire = false; if (e.pointerType !== 'mouse' && e.isPrimary) { x = e.clientX; y = e.clientY; dx = 0; } };
  li.onpointermove = e => {
    if (x === null || !e.isPrimary) return;
    dx = Math.min(0, e.clientX - x);
    const dy = Math.abs(e.clientY - y);
    if (!tire) {
      if (dy > 8 && dy >= -dx) x = null; // il fait défiler la page
      if (x === null || dx > -8) return;
      tire = true; li.classList.add('tire');
    }
    li.classList.toggle('pret', assez());
    li.style.transform = `translateX(${dx}px)`;
  };
  li.onpointerup = li.onpointercancel = async e => {
    if (x === null || !e.isPrimary) return;
    x = null;
    if (!tire) return;
    const adieu = e.type === 'pointerup' && assez();
    if (!calme.matches) await li.animate([{}, { transform: `translateX(${adieu ? '-100vw' : 0})` }], { duration: 200, easing: 'ease-out' }).finished.catch(() => {});
    li.style.transform = ''; li.classList.remove('tire', 'pret');
    if (adieu) supprimer(id);
  };
  li.addEventListener('click', e => { if (tire && e.detail) { e.preventDefault(); e.stopPropagation(); } }, true); // la fin du geste n'ouvre pas Vinted
  return li;
}
const TRIS = { anciennes: 'Plus anciennes', recentes: 'Plus récentes', moins: 'Moins chères', plus: 'Plus chères' };
let tri = reprendre('tri', '');
if (!TRIS[tri]) tri = 'recentes';
$('tri').append(...Object.entries(TRIS).map(([value, textContent]) => el('option', { value, textContent })));
$('tri').value = tri;
$('tri').onchange = () => { tri = $('tri').value; garder('tri', tri); dessiner(); };
function trier([, a], [, b]) {
  const sens = tri === 'recentes' || tri === 'plus' ? -1 : 1, prix = o => lesMontants(o)[0]?.[1];
  // Le même jour, l'identifiant du mail donne l'ordre d'arrivée ; une offre ajoutée à la main passe pour la dernière
  if (tri === 'anciennes' || tri === 'recentes') return sens * (a.evt.localeCompare(b.evt) || (a.mail || 'z').localeCompare(b.mail || 'z'));
  return (prix(a) == null) - (prix(b) == null) || sens * (prix(a) - prix(b)) || 0; // sans montant : à la fin
}
function dessiner() {
  const L = Object.entries(donnees.offres), V = L.filter(([, o]) => visible(o));
  $('nb').textContent = V.filter(([, o]) => due(o)).length; $('nb').hidden = $('nb').textContent === '0';
  const lu = new Date(donnees.le);
  $('lu').textContent = isNaN(lu) ? '' : 'Dernier mail Vinted lu : ' + lu.toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
  const q = $('q').value.trim().toLowerCase();
  const F = L.filter(([, o]) => q ? (o.article + ' ' + o.vendeur).toLowerCase().includes(q) : FILTRES[filtre](o)); // la recherche trouve aussi les disparues
  const T = F.filter(([, o]) => q || visible(o)).sort(trier);
  const cachees = F.length - T.length, s = n => n > 1 ? 's' : '', suite = V.filter(([, o]) => ouverte(o)).map(([, o]) => relance(o)).filter(Boolean).sort()[0];
  $('nombre').textContent = (T.length ? `${T.length} offre${s(T.length)}` + (filtre === 'relancer' && !q ? ` sans nouvelles depuis ${DELAI} jours ou plus` : '')
    : q ? 'Aucune carte ne correspond' : filtre === 'relancer' ? 'Rien à relancer' + (suite > jour() ? ' avant le ' + joli(suite) : '') : 'Aucune offre ici')
    + (cachees ? `, ${cachees} annonce${s(cachees)} disparue${s(cachees)} masquée${s(cachees)}` : '') + '.';
  $('liste-toutes').replaceChildren(...T.map(ligne));
}
$('onglet-toutes').onclick = () => scrollTo(0, 0);
$('onglet-ajout').onclick = () => ouvrir();
$('q').oninput = dessiner;
$('effacer').onclick = () => { $('q').value = ''; dessiner(); $('q').focus(); };
$('filtres').onclick = e => {
  const f = e.target.closest('[data-f]')?.dataset.f;
  if (!f) return;
  filtre = f; $('q').value = '';
  for (const b of $('filtres').children) b.ariaPressed = b.dataset.f === filtre;
  placer('.32s'); dessiner();
};
function repousser(id) {
  const avant = donnees.offres[id].relance ?? '', date = plus(jour(), 30);
  changer(id, { relance: date });
  dire('Relance le ' + joli(date), 5000, ['Annuler', () => changer(id, { relance: avant })]);
}

/* --- Fiche : ajouter ou modifier --- */
let ouverteId;
$('statut').append(...STATUTS.map(s => el('option', { textContent: s })));
function ouvrir(id) {
  ouverteId = id;
  const o = donnees.offres[id] ?? { statut: 'en attente', evt: jour() };
  $('fiche-titre').textContent = id ? 'Modifier l’offre' : 'Ajouter une offre'; $('fiche-erreur').textContent = '';
  for (const c of CHAMPS) $(c).value = o[c] ?? '';
  $('annonce').hidden = !lienSur(o.lien); $('annonce').href = o.lien ?? ''; $('supprimer').hidden = !id;
  $('mail').hidden = !/^\w+$/.test(o.mail || ''); $('mail').href = 'https://mail.google.com/mail/#all/' + o.mail;
  fiche.showModal(); fiche.scrollTop = 0;
}
$('supprimer').onclick = () => {
  replier();
  supprimer(ouverteId);
};
// Un lien collé depuis Vinted donne aussi le nom de la carte
$('lien').oninput = () => {
  const m = $('lien').value.match(/(https:\/\/www\.vinted\.[a-z.]+\/items\/\d+)(?:-([\w-]+))?/);
  if (!m) return;
  $('lien').value = m[1];
  if (m[2] && !$('article').value) $('article').value = m[2].replace(/-/g, ' ');
};
$('fiche-form').onsubmit = e => {
  e.preventDefault();
  const avant = donnees.offres[ouverteId] ?? {}, o = Object.fromEntries(CHAMPS.map(c => [c, $(c).value.trim()]));
  for (const c of PRIX) {
    o[c] = o[c] === '' ? null : Number(o[c].replace(/[\s€]/g, '').replace(',', '.'));
    if (o[c] !== null && !(o[c] >= 0)) return $('fiche-erreur').textContent = 'Un des prix n’est pas un nombre.';
  }
  if (o.lien && !lienSur(o.lien)) return $('fiche-erreur').textContent = 'Le lien doit commencer par https://www.vinted.fr/';
  // Seuls les champs changés partent : le reste a pu être mis à jour par un mail entre-temps
  const champs = ouverteId ? Object.fromEntries(CHAMPS.filter(c => o[c] !== (avant[c] ?? (PRIX.includes(c) ? null : ''))).map(c => [c, o[c]])) : { ...o, mail: '' };
  if (Object.keys(champs).length) { changer(ouverteId ?? crypto.randomUUID(), champs); dire(ouverteId ? 'Offre modifiée' : 'Offre ajoutée'); }
  replier();
};

/* --- Clé d'accès --- */
function deconnecter(texte = '') {
  cle = null; garder('cle', null);
  $('cle').value = ''; $('mdp').value = mdp ?? ''; $('connexion-erreur').textContent = texte; document.body.classList.add('dehors');
  if (fiche.open) fiche.close();
}
$('connexion-form').onsubmit = async e => {
  e.preventDefault();
  $('connecter').disabled = true; $('connexion-erreur').textContent = '';
  cle = $('cle').value.trim(); mdp = $('mdp').value.trim(); coffre = null;
  try {
    await lire();
    garder('cle', cle); garder('mdp', mdp); $('cle').value = $('mdp').value = ''; document.body.classList.remove('dehors');
    navigator.storage?.persist?.();
    synchroniser();
  } catch (x) {
    console.error(x); cle = mdp = null;
    $('connexion-erreur').textContent = x.name === 'OperationError' ? 'Mot de passe incorrect.' : x.code === 401 ? 'GitHub ne reconnaît pas cette clé.' : x.code ? 'GitHub refuse l’accès à ' + DEPOT + '.' : 'Pas de réponse de GitHub, réessaie.';
  }
  $('connecter').disabled = false;
};
$('oublier').onclick = () => {
  if (attente.length) return dire('Une modification n’est pas encore envoyée, réessaie avec du réseau.', 5000);
  for (const nom of ['cle', 'mdp', 'donnees', 'attente', 'tri']) localStorage.removeItem('offres:' + nom);
  location.reload();
};

document.addEventListener('visibilitychange', () => { if (!document.hidden) { habiller(); synchroniser(); } });
addEventListener('online', synchroniser);
for (const e of document.querySelectorAll('.depot')) e.textContent = DEPOT;
if (mdp) { document.body.classList.remove('dehors'); dessiner(); synchroniser(); }
