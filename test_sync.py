"""python3 test_sync.py : mails calqués sur de vrais mails Vinted, Gmail simulé."""
import base64, contextlib, copy, datetime as dt, imaplib, os, tempfile
from email.message import EmailMessage
from cryptography.exceptions import InvalidTag
import sync

def url(u):
    return 'https://links.vinted.com/t/' + base64.urlsafe_b64encode((u + '|inv_1|x').encode()).decode()

photo = lambda i: f'https://images1.vinted.net/t/x/150x210/{i}.jpeg?s=ab'
CONV = 'https://www.vinted.fr/inbox/01a2-b'

def mail(sujet, corps, item=None, conv='01a2-b'):
    m = EmailMessage()
    m['Subject'], m['From'] = sujet, 'no-reply@vinted.fr'
    a = f'<a href="{url(f"https://www.vinted.fr/e/item?id={item}")}"><img src="{photo(item)}" alt="Fotografia"/></a>' if item else ''
    m.set_content(f'<html><head><title>E-mail Vinted</title><style>p{{}}</style></head><body><a href="{url("https://www.vinted.fr")}"></a>{corps}{a}'
                  f'<a href="{url(f"https://www.vinted.fr/inbox/{conv}?l=email")}">Répondre</a></body></html>', subtype='html')
    return m.as_bytes()

contre = lambda v, x, n, p, i: mail(f'Nouvelle offre pour {x}', f'<p>moi75,</p><p>{v} te propose d’acheter {x} à un prix plus bas.</p><p>Nouvelle offre :</p><div>{n} au lieu de {p}</div>', i)
refus = lambda v, x, n, i: mail(f'Ton offre a été refusée pour {x}', f'<p>Désolé, {v} vient de refuser ton offre pour {x}.</p><p>Offre refusée :</p><div>{n}</div>', i)
accord = lambda v, x, n, p, i: mail(f'Ton offre a été acceptée pour {x}', f"<p>Bonne nouvelle ! {v} vient d&#39;accepter ton offre pour {x}.</p><p>Offre acceptée :</p><div>{n} au lieu de {p}</div>", i)
recu = lambda v, x, n: mail('Ton reçu pour la commande « Bundle 2 items »', f'<td>Vendeur</td><td>{v}</td><td>Commande</td><td>{x}</td><td>Montant payé</td><td>127,88 €</td><td>Article</td><td>{n}</td><td>Frais de port</td><td>3,28 €</td>')
commande = lambda x, t: mail(f'Commande mise à jour pour {x}', f'<h4>Bonjour, {t}</h4>')

J0 = dt.datetime(2026, 12, 30, 10, tzinfo=dt.timezone.utc)

class FauxIMAP:
    """Dossiers {nom: [(id, date, octets)]} ; échoue si on ouvre autrement qu'en lecture seule."""
    boites = {}
    def __init__(self, *a, **k): pass
    def login(self, u, p): assert p == 'abcdefgh'
    def list(self): return 'OK', [b'(\\HasChildren \\Noselect) "/" "[Gmail]"', b'(\\All \\HasNoChildren) "/" "[Gmail]/Tous les messages"', b'(\\HasNoChildren \\Trash) "/" "[Gmail]/Corbeille"']
    def select(self, d, readonly=False):
        assert readonly
        self.d = self.boites[d]
        return 'OK', [b'1']
    def uid(self, cmd, *a):
        if cmd == 'SEARCH':
            ok = (lambda m: m[0] == int(a[1])) if a[0] == 'X-GM-MSGID' else (lambda m: True)
            return 'OK', [b' '.join(str(i).encode() for i, m in enumerate(self.d) if ok(m))]
        i, quand, brut = self.d[int(a[0])]
        assert 'PEEK' in a[1]
        return 'OK', [(b'1 (X-GM-MSGID %d UID 1 INTERNALDATE "%s" BODY[] {9}' % (i, quand.strftime('%d-%b-%Y %H:%M:%S +0000').encode()), brut), b')']

def joue(offres, tous, corbeille=(), le=J0):
    date = lambda L, h: [(i, J0 + dt.timedelta(hours=h + n), b) for n, (i, b) in enumerate(L)]
    FauxIMAP.boites = {'"[Gmail]/Tous les messages"': date(tous, 1), '"[Gmail]/Corbeille"': date(corbeille, -500)}
    d = {'le': le.isoformat(), 'offres': copy.deepcopy(offres)}
    return d, sync.synchronise(sync.Gmail('x', 'abcd efgh'), d)

def fiche(article, vendeur, statut='contre-offre', **k):
    return dict(dict(article=article, vendeur=vendeur, evt='2026-11-20', offre=None, contre=None, prix=None, statut=statut, mail='', note=''), **k)

def test_montants():
    for s, n in {'98,00 €': 98, '€55.00': 55, '120.00 €': 120, '1 250,50 €': 1250.5, '1,250.50 €': 1250.5, '1\xa0250 €': 1250, '15 €': 15}.items():
        assert sync.montant(s) == n, s

def test_suivi_complet():
    d, r = joue({
        'a': fiche('Leveinard', 'vendeur_a', relance='2027-02-01', note='perso', mail=f'{77:x}'),
        'b': fiche('Scarabrute 9/64 holo', 'vendeur_b'), 'c': fiche('Kicklee 7/62 Holo', 'vendeur_b'), 'z': fiche('Porygon 39/102', 'vendeur_b'),
        'e': fiche('Mew promo', 'v1', 'abandonnée'), 'f': fiche('tarpaud neo discovery', ''),
    }, [
        (1, contre('jean.p-9', 'Raichu 5/62', '1 200.00 €', '€1300.50', 555)),
        (2, contre('acheteur', 'Raichu - 14/102 - Holographique', '90,00 €', '135,00 €', 556)),
        (3, mail('Ton article Gi Vague a été marqué comme favori', 'x')),
        (4, contre('acheteur', 'Gi Vague', '5,00 €', '9,00 €', 557)),
        (5, refus('vendeur_a', 'Leveinard', '60,00 €', 42)),
        (6, mail('Leveinard coûte désormais 70,00 €', "vendeur_a a baissé le prix d&#39;un article que tu as mis en favori !")),
        (7, recu('vendeur_b', 'scarabrute 9/64 holo Kicklee 7/62 Holographique', '118,00 €')),
        (8, commande('Celebi 3/64', 'Ton colis a été livré dans le Point Relais X.')),
        (9, commande('Carte pokemon', 'Désolé, ta proposition a été refusée par vendeur_d !')),
        (10, accord('jean.p-9', 'Raichu 5/62', '1 100,00 €', '1 300,50 €', 555)),
        (11, contre('v1', 'Mew promo', '50,00 €', '60,00 €', 558)),
        (12, refus('vendeur_c', 'Tarpaud Neo Discovery', '95,00 €', 559)),
        (13, contre('jean.p-9', 'Raichu 5/62', '900,00 €', '950,00 €', 560)),
        (14, mail('Ton offre a été refusée pour X', 'Nouveau format')),
    ], [(77, contre('vendeur_a', 'Leveinard', '80,00 €', '90,00 €', 42))])
    o = d['offres']
    assert o['1'] == dict(article='Raichu 5/62', vendeur='jean.p-9', evt='2026-12-30', offre=1100, contre=1200, prix=1300.5, statut='acceptée', mail='a', note='', lien='https://www.vinted.fr/items/555', conv=CONV, photo=photo(555))
    assert o['a'] == dict(article='Leveinard', vendeur='vendeur_a', evt='2026-12-30', offre=60, contre=80, prix=70, statut='refusée', mail='5', lien='https://www.vinted.fr/items/42', conv=CONV, photo=photo(42),
                          relance='2027-02-01', note='perso ; prix baissé à 70 le 30/12')
    assert o['b']['statut'] == o['c']['statut'] == 'achetée' and o['b']['note'] == 'payée 118 en lot' and o['z']['statut'] == 'contre-offre'
    assert o['e']['statut'] == 'abandonnée'
    assert (o['f']['vendeur'], o['f']['statut'], o['f']['offre']) == ('vendeur_c', 'refusée', 95)
    assert o['9']['statut'] == 'refusée' and o['9']['vendeur'] == 'vendeur_d' and o['9']['conv'] == CONV and 'photo' not in o['9']
    assert o['d']['contre'] == 900  # même titre et même vendeur, mais autre annonce
    assert set(o) == {'a', 'b', 'c', 'z', 'e', 'f', '1', '9', 'd'}, set(o)
    assert r == dict(mails=14, changements=8, photos=1, inconnus=['e']) and d['le'] == '2026-12-31T00:00:00Z'

def test_supprimee():
    ignorees = ['https://www.vinted.fr/items/9']
    FauxIMAP.boites = {'"[Gmail]/Corbeille"': [], '"[Gmail]/Tous les messages"': [(1, J0 + dt.timedelta(hours=1), contre('v', 'Mew', '5 €', '9 €', 9))]}
    d = {'le': J0.isoformat(), 'offres': {}, 'ignorees': ignorees}
    sync.synchronise(sync.Gmail('x', 'abcdefgh'), d)
    assert d['offres'] == {} and d['ignorees'] == ignorees
    FauxIMAP.boites['"[Gmail]/Tous les messages"'] = [(2, J0 + dt.timedelta(hours=2), refus('v', 'Mew', '4 €', 9))]
    sync.synchronise(sync.Gmail('x', 'abcdefgh'), d)
    assert d['offres']['2']['statut'] == 'refusée'

PAGE = '<script type="application/ld+json">{"@type": "BreadcrumbList"}</script><script type="application/ld+json">{cassé</script>' \
       '<script data-x="1" type="application/ld+json">{"@type":"Product","name":"A","offers":{"@type":"Offer","priceCurrency":"EUR","price":"128.99"}}</script>'

def test_prix_annonce():
    assert sync.prix_annonce(PAGE) == 128.99
    assert sync.prix_annonce(PAGE.replace('EUR', 'PLN')) is None and sync.prix_annonce(PAGE.replace('128.99', '0')) is None
    assert sync.prix_annonce('<p>12,00 €</p>') is None

def test_annonces_disparues():
    u, vus = 'https://www.vinted.fr/items/', []
    def rep(codes):
        vus.clear()
        return lambda x: vus.append(x) or (codes[x], PAGE if '/items/' in x else '')
    f = lambda n, statut='refusée', **k: fiche(n, 'v', statut, lien=u + n, photo='p' + n, **k)
    d = {'offres': {'4': f('4') | {'evt': '2026-11-21'}} | {n: f(n) for n in '123'} | {'5': f('5', 'achetée'), '6': fiche('6', 'v')}}
    codes = {'p1': 200, 'p2': 200, 'p3': 404, 'p4': 200, u + '1': 0, u + '2': 200, u + '3': 404, u + '4': 200}
    assert sync.verifie(d, rep(codes), 0, 3) == 1
    assert vus[4:] == [u + '3', u + '1', u + '2']  # photo disparue d'abord, achetée et sans lien jamais, 3 au plus
    assert [d['offres'][n]['prix'] for n in '1234'] == [None, 128.99, None, None]
    assert d['offres']['3']['disparue'] and 'teste' not in d['offres']['1'] and not d['offres']['2']['disparue']
    assert sync.verifie(d, rep(codes), 0, 3) == 1 and not vus  # une fois par jour, même si le script passe toutes les heures
    codes[u + '1'] = 403
    del d['verifie']
    with contextlib.redirect_stdout(None):  # sinon GitHub prendrait l'avertissement pour un vrai
        sync.verifie(d, rep(codes), 0, 3)
    assert vus[-1] == u + '1' and 'teste' not in d['offres']['4']  # premier refus : on arrête

def test_message():
    def message(v, x, conv, role='BUYER'):
        return mail(f'Nouveau message à propos de {x}', f'<img src="https://core.vinted.com/t?email_code=NEW-MSG-TO-{role}"/><p>{v} vient de t&#39;envoyer un message à propos de l&#39;article {x}.</p>', conv=conv)
    lot = mail("Nouveau message à propos d'un lot de 2 articles", '<img src="https://core.vinted.com/t?email_code=NEW-MSG-BUNDLE-TO-BUYER"/><p>v3 vient de t&#39;envoyer un message à propos de ce lot de 2 articles : <br/>• Raikou 13/64<br/>• Suicune 14/64<br/></p><a>Voir le message</a>', 9, conv='c3')
    d = {'le': J0.isoformat(), 'ignorees': ['https://www.vinted.fr/inbox/c5'], 'offres': {'a': fiche('Mew', 'v1', 'refusée', lien='https://www.vinted.fr/items/1')}}
    L = [message('v1', 'Mew', 'c1'), message('v2', 'Voltali holo 4/64', 'c2'), message('v2', 'Voltali holo 4/64', 'c2'), lot, message('acheteur', 'Dracaufeu', 'c4', 'SELLER'),
         message('v5', 'Supprimée', 'c5'), recu('v6', 'Celebi 3/64', '75,00 €'), message('v6', 'Celebi 3/64', 'c6'), refus('v2', 'Voltali holo 4/64', '40 €', 7)]
    FauxIMAP.boites = {'"[Gmail]/Corbeille"': [(77, J0 - dt.timedelta(days=9), recu('v8', 'Aquali 12/64', '9,00 €'))],
                       '"[Gmail]/Tous les messages"': [(i + 1, J0 + dt.timedelta(hours=i + 1), m) for i, m in enumerate(L + [message('v8', 'Aquali 12/64', 'c8')])]}
    sync.synchronise(sync.Gmail('x', 'abcdefgh'), d)
    o = d['offres']
    assert {k: (x['article'], x['vendeur'], x['statut']) for k, x in o.items()} == {'a': ('Mew', 'v1', 'refusée'), '2': ('Voltali holo 4/64', 'v2', 'refusée'), '4': ('Raikou 13/64 + Suicune 14/64', 'v3', 'en attente'), '7': ('Celebi 3/64', 'v6', 'achetée')}, o
    assert o['4']['conv'] == 'https://www.vinted.fr/inbox/c3' and o['4']['photo'] == photo(9) and o['2']['offre'] == 40 and o['2']['note'] == '' and o['2']['lien'].endswith('/7')

def test_achat_sans_offre():
    d, r = joue({'a': fiche('Mew', 'v', 'refusée')}, [(1, recu('autre', 'Kapoera promo 37', '77,50 €'))])
    assert d['offres']['a']['statut'] == 'refusée' and r['changements'] == 1
    assert {k: d['offres']['1'][k] for k in ('article', 'vendeur', 'prix', 'statut', 'evt', 'note')} == dict(article='Kapoera promo 37', vendeur='autre', prix=77.5, statut='achetée', evt='2026-12-30', note='payée 77.5')

def test_remboursement_et_rien_de_neuf():
    achat = {'a': fiche('Kicklee 7/62 Holo', 'vendeur_b', 'achetée')}
    d, _ = joue(achat, [(1, mail('La commande "scarabrute 9/64 holo, Kicklee  7/62 Holographique" a été remboursée !', 'Le paiement que tu as fait à <b>vendeur_b</b> a été annulé.'))])
    assert d['offres']['a']['statut'] == 'remboursée'
    d2, r = joue(d['offres'], [(1, b'')], le=J0 + dt.timedelta(days=9))
    assert d2['offres'] == d['offres'] and r['mails'] == 0 and d2['le'] == (J0 + dt.timedelta(days=9)).isoformat()

def test_fichier_chiffre():
    d = {'le': 'x', 'ventes': [], 'offres': {'a': fiche('Évoli ★', 'vendeur-secret')}}
    vrai, sync.FICHIER = sync.FICHIER, os.path.join(tempfile.mkdtemp(), 'essai')
    try:
        os.environ['MOT_DE_PASSE'] = 'un-mot-de-passe-de-test'
        sync.enregistre(d)
        assert sync.charge() == d and b'vendeur' not in open(sync.FICHIER, 'rb').read()
        os.environ['MOT_DE_PASSE'] = 'un-autre-mot-de-passe'
        try:
            sync.charge()
        except InvalidTag:
            return
        raise AssertionError('lu avec un mauvais mot de passe')
    finally:
        sync.FICHIER = vrai

if __name__ == '__main__':
    imaplib.IMAP4_SSL = FauxIMAP
    for n, f in list(globals().items()):
        if n.startswith('test_'):
            f()
            print('ok', n)
