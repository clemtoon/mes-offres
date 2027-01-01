// node test_page.js : la page dans un téléphone simulé, GitHub remplacé par un faux. Demande Playwright.
const { chromium, devices } = require('playwright'), assert = require('assert'), fs = require('fs'), path = require('path');
// Le faux GitHub chiffre et déchiffre avec sync.py : la page et le script doivent se comprendre
const py = (code, input) => require('child_process').execFileSync('python3', ['-c', `import os,sys,json,sync,tempfile\nsync.FICHIER=tempfile.mktemp()\n${code}\nos.remove(sync.FICHIER)`], { cwd: __dirname, input, env: { ...process.env, MOT_DE_PASSE: 'un-mot-de-passe-de-test' } });
const chiffre = d => py('sync.enregistre(json.load(sys.stdin));sys.stdout.buffer.write(open(sync.FICHIER,"rb").read())', JSON.stringify(d));
const clair = b => JSON.parse(py('open(sync.FICHIER,"wb").write(sys.stdin.buffer.read());print(json.dumps(sync.charge()))', b));
const jour = n => { const d = new Date(Date.now() + n * 864e5); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, 0)}-${String(d.getDate()).padStart(2, 0)}`; };
const o = (article, statut, evt, plus) => ({ article, vendeur: 'vendeur', evt, offre: null, contre: null, prix: null, statut, mail: '', note: '', lien: '', ...plus });
const git = { sha: 1, ko: 0, ecritures: 0, d: { le: '2026-12-30T18:55:56Z', ventes: ['À moi'], offres: {
  a: o('Évoli ★', 'refusée', jour(-15), { offre: 60, prix: 90.5, lien: 'https://www.vinted.fr/items/42', conv: 'https://www.vinted.fr/inbox/01-a', photo: 'https://images1.vinted.net/t/a.jpeg?s=1', mail: 'ab12' }),
  b: o('Mew', 'contre-offre', jour(-14), { contre: 120 }),
  c: o('<img src=x onerror=alert(1)>', 'achetée', jour(-3), { lien: 'javascript:alert(1)', conv: 'javascript:alert(1)', photo: 'https://mechant.test/x.png' }),
  e: o('Partie', 'refusée', jour(-45), { disparue: true }),
  d: o('Raichu', 'refusée', jour(-50), { relance: jour(10) }),
} } };

(async () => {
  const nav = await chromium.launch(), c = await nav.newContext({ ...devices['iPhone 13'], locale: 'fr-FR' }), p = await c.newPage(), erreurs = [], vues = [];
  p.setDefaultTimeout(5000);
  p.on('pageerror', e => erreurs.push(e.message)); p.on('dialog', d => { erreurs.push('alerte'); d.dismiss(); });
  p.on('console', m => /Content Security|Refused/.test(m.text()) && erreurs.push(m.text()));
  await c.route('**/*', async r => {
    const q = r.request(), u = new URL(q.url());
    if (u.host === 'page.test') { const f = path.join(__dirname, 'docs', u.pathname.replace('/suivi/', '') || 'index.html'); return fs.existsSync(f) ? r.fulfill({ path: f }) : r.fulfill({ status: 404 }); }
    if (u.host === 'mechant.test') erreurs.push('image étrangère');
    if (u.host === 'images1.vinted.net') { vues.push(q.headers().referer); return r.fulfill({ path: path.join(__dirname, 'docs/apple-touch-icon.png') }); }
    if (u.host !== 'api.github.com') return r.abort();
    const rep = (status, j) => r.fulfill({ status, json: j, headers: { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*' } });
    if (q.method() === 'OPTIONS') return rep(200, {});
    if (git.ko) return r.abort();
    assert.equal(u.pathname, '/repos/clemtoon/suivi/contents/offres.chiffre');
    const a = q.headers().authorization;
    if (a ? a !== 'Bearer bonne' : q.method() !== 'GET') return rep(401, {});
    if (q.method() === 'GET') return rep(200, { sha: String(git.sha), content: chiffre(git.d).toString('base64').replace(/.{60}/g, '$&\n') });
    const b = q.postDataJSON();
    if (b.sha !== String(git.sha)) return rep(409, {});
    assert(b.author.email.endsWith('@users.noreply.github.com') && b.committer.email === b.author.email, 'adresse mail cachée');
    git.d = clair(Buffer.from(b.content, 'base64')); git.ecritures++;
    return rep(200, { content: { sha: String(++git.sha) } });
  });
  const attendre = async (f, quoi) => { for (let i = 0; i < 100; i++) { if (f()) return; await p.waitForTimeout(50); } assert.fail(quoi); };
  const titres = v => p.locator(`#liste-${v} .nom b`).allTextContents();

  await p.goto('https://page.test/suivi/');
  assert(await p.locator('nav').isHidden(), 'rien sans clé');
  await p.fill('#mdp', 'un-mauvais-mot-de-passe'); await p.fill('#cle', 'mauvaise'); await p.click('#connecter');
  await p.getByText('GitHub ne reconnaît pas').waitFor();
  await p.fill('#cle', 'bonne'); await p.click('#connecter');
  await p.getByText('Mot de passe incorrect').waitFor(); assert(await p.locator('nav').isHidden());
  await p.fill('#mdp', 'un-mot-de-passe-de-test'); await p.click('#connecter');
  const total = n => p.waitForFunction(n => document.getElementById('nb').textContent === n, n);
  await total('1'); assert((await titres('toutes')).includes('Mew'), 'toutes les offres d’abord');

  // Sans clé : on lit, et la première modification demande la clé sans rien perdre
  await p.evaluate(() => localStorage.setItem('offres:cle', 'null')); await p.reload(); await total('1'); await p.click('[data-f=relancer]');
  await p.click('text=+30 jours'); await p.getByText('colle aussi ta clé').waitFor(); assert.equal(git.ecritures, 0);
  await p.fill('#cle', 'bonne'); await p.click('#connecter'); await attendre(() => git.d.offres.a.relance === jour(30), 'envoyée une fois la clé donnée');
  git.d.offres.a.relance = ''; git.sha = 50; await p.reload(); await total('1'); await p.click('[data-f=relancer]');

  await total('1'); assert.deepEqual(await titres('toutes'), ['Évoli ★']);
  await p.click('#actives'); await total('2'); assert.equal(await p.locator('.disparue').first().innerText(), 'Annonce disparue');
  await p.click('#actives'); await total('1');
  assert.match(await p.locator('#liste-toutes .prix').innerText(), /Affiché\s*90,5 €/); assert.match(await p.locator('.annonce').innerText(), /90,5 €/); assert.match(await p.locator('#nombre').innerText(), /^1 offre sans nouvelles depuis 15 jours ou plus, 1 annonce disparue masquée/);

  // +30 jours, puis annuler, puis encore, pendant qu'un mail modifie le fichier de son côté
  await p.click('text=+30 jours'); assert.deepEqual(await titres('toutes'), []);
  await p.click('#msg button'); await attendre(() => git.d.offres.a.relance === '', 'annulation envoyée');
  git.sha = 90; git.d.offres.b.statut = 'acceptée'; git.d.offres.n = o('Nouveau par mail', 'refusée', jour(0));
  await p.click('text=+30 jours'); await attendre(() => git.d.offres.a.relance === jour(30), 'relance envoyée');
  assert.equal(git.d.offres.b.statut, 'acceptée'); assert(git.d.offres.n, 'le mail arrivé entre-temps est gardé'); assert.deepEqual(git.d.ventes, ['À moi']);

  await p.click('#filtres >> text=Toutes');
  assert.equal((await titres('toutes')).length, 5); assert.equal(await p.locator('a[href^="javascript"]').count(), 0);
  await p.fill('#q', 'évoli'); assert.deepEqual(await titres('toutes'), ['Évoli ★']);

  // Modifier : seul le champ changé part
  assert.equal(await p.getAttribute('#liste-toutes a.nom', 'href'), 'https://www.vinted.fr/inbox/01-a?login=true&source=email&t=in&type=conversation');
  await p.locator('#liste-toutes .mini img').evaluate(i => i.decode()); assert.equal(vues[0], undefined, 'Vinted ne sait pas d’où vient la demande');
  await p.click('#liste-toutes >> text=Modifier'); assert.equal(await p.getAttribute('#annonce', 'href'), 'https://www.vinted.fr/items/42'); await p.fill('#offre', 'abc'); await p.click('text=Enregistrer'); await p.getByText('pas un nombre').waitFor();
  await p.fill('#offre', '65,50 €'); await p.click('text=Enregistrer'); await attendre(() => git.d.offres.a.offre === 65.5, 'offre modifiée');
  assert.equal(git.d.offres.a.mail, 'ab12');

  // Ajouter sans réseau, fermer, rouvrir : la modification part au retour du réseau
  await p.locator('#fiche').waitFor({ state: 'hidden' }); git.ko = 1;
  await p.click('#onglet-ajout'); await p.fill('#lien', 'Regarde ! https://www.vinted.fr/items/77-dracaufeu-4-102?referrer=x');
  assert.equal(await p.inputValue('#lien'), 'https://www.vinted.fr/items/77'); assert.equal(await p.inputValue('#article'), 'dracaufeu 4 102');
  await p.click('text=Enregistrer'); await p.getByText('elle partira toute seule').waitFor();
  await p.reload(); assert((await titres('toutes')).includes('dracaufeu 4 102'), 'gardée sur le téléphone');
  const n = git.ecritures; git.ko = 0; await p.reload(); await attendre(() => git.ecritures > n, 'envoyée');
  const ajout = Object.values(git.d.offres).find(x => x.lien.endsWith('/77'));
  assert.equal(ajout.statut, 'en attente'); assert.equal(ajout.prix, null); assert.equal(ajout.mail, '');

  // Trier : par défaut la dernière reçue d'abord, même à date égale
  await p.click('#filtres >> text=Toutes');
  git.d.offres.n.mail = 'ff'; git.d.offres.m = o('Encore après', 'refusée', jour(0), { mail: 'ff1' }); git.sha += 9; await p.reload(); await p.click('#filtres >> text=Toutes');
  await p.locator('text=Encore après').waitFor(); assert.deepEqual((await titres('toutes')).slice(0, 3), ['dracaufeu 4 102', 'Encore après', 'Nouveau par mail']);
  await p.selectOption('#tri', 'plus'); assert.deepEqual((await titres('toutes')).slice(0, 2), ['Mew', 'Évoli ★']);
  await p.selectOption('#tri', 'moins'); assert.deepEqual((await titres('toutes')).slice(0, 2), ['Évoli ★', 'Mew']);
  await p.selectOption('#tri', 'anciennes'); assert.equal((await titres('toutes'))[0], 'Raichu');
  await p.reload(); assert.equal(await p.inputValue('#tri'), 'anciennes');

  // Supprimer, annuler, supprimer pour de bon
  const supprimer = async () => { await p.fill('#q', 'évoli'); await p.click('#liste-toutes >> text=Modifier'); await p.click('#supprimer'); await p.locator('#fiche').waitFor({ state: 'hidden' }); await attendre(() => !git.d.offres.a, 'supprimée'); };
  await supprimer(); assert.deepEqual(git.d.ignorees, ['https://www.vinted.fr/items/42', 'https://www.vinted.fr/inbox/01-a']);
  await p.click('#msg button'); await attendre(() => git.d.offres.a, 'annulée'); assert.equal(git.d.offres.a.offre, 65.5); assert.deepEqual(git.d.ignorees, []);
  await supprimer(); await p.fill('#q', ''); assert(!(await titres('toutes')).includes('Évoli ★'));

  // Glisser au doigt : vers la gauche supprime, un petit geste ou un défilement non
  const doigt = await c.newCDPSession(p), glisse = async (nom, dx, dy) => {
    const b = await p.locator('.ligne', { hasText: nom }).locator('.nom').boundingBox(), x = b.x + b.width - 20, y = b.y + 10;
    const t = (type, i) => doigt.send('Input.dispatchTouchEvent', { type, touchPoints: i == null ? [] : [{ x: x + dx * i / 8, y: y + dy * i / 8 }] });
    await t('touchStart', 0); for (let i = 1; i <= 8; i++) await t('touchMove', i); await t('touchEnd'); await p.waitForTimeout(350);
  };
  const pages = c.pages().length;
  await glisse('Raichu', -60, 0); await glisse('Raichu', -30, 90); await glisse('Raichu', 200, 0); assert(git.d.offres.d && (await titres('toutes')).includes('Raichu'));
  await p.evaluate(() => scrollTo(0, 0)); await glisse('Raichu', -230, 5); assert(!(await titres('toutes')).includes('Raichu')); await attendre(() => !git.d.offres.d, 'supprimée en glissant');
  await p.click('#msg button'); await attendre(() => git.d.offres.d, 'glissement annulé'); assert.equal(git.d.offres.d.relance, jour(10));
  assert.equal(c.pages().length, pages, 'Vinted ne s’ouvre pas en glissant');

  // Rien ne dépasse, tout se touche
  for (const width of [320, 390]) {
    await p.setViewportSize({ width, height: 664 });
    assert.equal(await p.evaluate(() => document.documentElement.scrollWidth), width);
    assert.deepEqual(await p.evaluate(() => [...document.querySelectorAll('button, a')].filter(e => e.offsetWidth && e.offsetHeight < 43.5).map(e => e.outerHTML.slice(0, 80))), []);
  }
  assert.deepEqual(erreurs, []);
  await nav.close(); console.log('ok');
})().catch(e => { console.error(e); process.exit(1); });
