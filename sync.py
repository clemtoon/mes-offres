"""Lit les mails Vinted dans Gmail (lecture seule, corbeille comprise) et met à jour offres.chiffre."""
import base64, copy, datetime as dt, email, email.policy, hashlib, html, http.client, imaplib, json, os, re, time, unicodedata, urllib.error, urllib.request
from zoneinfo import ZoneInfo
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

FICHIER = 'offres.chiffre'
P = r'(€ ?\d[\d .,]*|\d[\d .,]*€)'
MESSAGE = 'message du vendeur, offre à compléter'
FINIES = ('achetée', 'vendue', 'abandonnée', 'remboursée')


# --- lecture d'un mail ---

def net(s):
    return re.sub(r'\s+', ' ', html.unescape(s).replace('’', "'")).strip()

def texte(h):
    return net(re.sub(r'(?s)<(style|title)\b.*?</\1>|<[^>]+>', ' ', h))

def montant(s):
    s = re.sub(r'[^\d.,]', '', s).strip('.,')
    m = re.fullmatch(r'(.*?)[.,](\d{1,2})', s)
    n = float(re.sub(r'\D', '', m[1] if m else s) + '.' + (m[2] if m else '0'))
    return int(n) if n.is_integer() else n

def liens(h):
    """Annonce, conversation et photo. Les deux adresses sont cachées en base64 dans les liens du mail."""
    r = dict(lien='', conv='', photo='')
    for b in re.findall(r'links\.vinted\.com/t/([\w-]+)', h):
        try:
            u = base64.urlsafe_b64decode(b + '=' * (-len(b) % 4)).decode('latin-1')
        except ValueError:
            continue
        if m := re.match(r'https://www\.vinted\.fr/e/item\?id=(\d+)', u):
            r['lien'] = r['lien'] or f'https://www.vinted.fr/items/{m[1]}'
        elif m := re.match(r'https://www\.vinted\.fr/inbox/[\w-]+', u):
            r['conv'] = r['conv'] or m[0]
    if m := re.search(r'https://images\d*\.vinted\.net/[^"\'\s<>]+', h):
        r['photo'] = html.unescape(m[0])
    return r

def lire(sujet, t):
    """Renvoie l'événement décrit par le mail, None s'il ne concerne pas les offres, ValueError s'il a changé de forme."""
    sujet = net(sujet)
    def cherche(motif):
        if m := re.search(motif, t, re.I):
            return m.groups()
        raise ValueError(sujet)
    if m := re.match(r'Ton offre a été refusée pour (.+)', sujet):
        v, = cherche(r'(\S+) vient de refuser ton offre')
        return dict(type='offre', statut='refusée', article=m[1], vendeur=v, offre=montant(cherche('Offre refusée : ?' + P)[0]))
    if m := re.match(r'Ton offre a été acceptée pour (.+)', sujet):
        v, = cherche(r"(\S+) vient d'accepter ton offre")
        n, p = cherche(f'Offre acceptée : ?{P} ?au lieu de {P}')
        return dict(type='offre', statut='acceptée', article=m[1], vendeur=v, offre=montant(n), prix=montant(p))
    if m := re.match(r'Nouvelle offre pour (.+)', sujet):
        v, = cherche(r"(\S+) te propose d'acheter")
        n, p = cherche(f'Nouvelle offre : ?{P} ?au lieu de {P}')
        return dict(type='offre', statut='contre-offre', article=m[1], vendeur=v, contre=montant(n), prix=montant(p))
    if m := re.match(r'Commande mise à jour pour (.+)', sujet):  # sert aussi aux livraisons
        r = re.search(r'ta proposition a été (refusée|acceptée) par (\S+)', t, re.I)
        return r and dict(type='offre', statut=r[1].lower(), article=m[1], vendeur=r[2].rstrip('!'))
    if sujet.startswith('Ton reçu pour la commande'):
        v, a, n = cherche(f'Vendeur (\\S+) Commande (.+?) Montant payé .+? Article {P}')
        return dict(type='reçu', vendeur=v, article=a, montant=montant(n))
    if 'a été remboursée' in sujet:
        v, = cherche(r'paiement que tu as fait à (\S+) a été annulé')
        return dict(type='remboursement', vendeur=v, article=sujet)
    if m := re.match(f'(.+) coûte désormais {P}', sujet):
        v, = cherche(r'(\S+) a baissé le prix')
        return dict(type='baisse', vendeur=v, article=m[1], prix=montant(m[2]))
    if sujet.startswith('Nouveau message à propos'):  # le mail ne donne pas le contenu du message
        v, = cherche(r"(\S+) vient de t'envoyer un message")
        if m := re.search(r'à propos de ce lot de \d+ articles ?: ?• (.+?) Voir le message', t):
            return dict(type='message', vendeur=v, article=m[1].replace(' • ', ' + '))
        return dict(type='message', vendeur=v, article=re.sub('^Nouveau message à propos de ', '', sujet))
    if m := re.match(r'Ton article (.+) a été marqué comme favori', sujet):
        return dict(type='vente', article=m[1])
    if sujet.startswith("Ton article s'est vendu"):
        return dict(type='vente', article=cherche(f'a acheté (.+?) {P}')[0])


# --- rapprochement avec les offres suivies ---

def mots(s):
    s = unicodedata.normalize('NFKD', s.lower())
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return set(re.findall(r'\d+/\d+|\w+', s)) - {'carte', 'cartes', 'pokemon', 'de', 'la', 'le', 'du', 'et', 'en', 'pour'}

def proche(a, b, contenu=False):
    """Part des mots communs (0 à 1). contenu : a est cherché dans b, un lot par exemple."""
    a, b = mots(a), mots(b)
    na, nb = ({x for x in s if '/' in x} for s in (a, b))
    if not a or not b or na and nb and not na & nb:
        return 0
    return len(a & b) / (len(a) if contenu else min(len(a), len(b)))

def trouve(offres, ev):
    if ev.get('lien'):
        for o in offres.values():
            if o.get('lien') == ev['lien']:
                return o
    notes = []
    for o in offres.values():
        if ev.get('lien') and o.get('lien'):
            continue  # deux annonces différentes
        s = proche(o['article'], ev['article'])
        if o['vendeur'].lower() == ev['vendeur'].lower() and s >= .5 or not o['vendeur'] and s >= .7:
            notes.append((s, o['evt'], o))
    return max(notes, key=lambda x: x[:2])[2] if notes else None

def appliquer(data, ev):
    """Met à jour data ; renvoie True si une offre a changé."""
    offres, v = data['offres'], data.setdefault('ventes', [])
    jour = ev['date'].astimezone(ZoneInfo('Europe/Paris'))
    evt = jour.date().isoformat()
    if ev['type'] == 'vente':
        if ev['article'] not in v:
            v.append(ev['article'])
        return False
    if ev['type'] in ('reçu', 'remboursement'):
        achat = ev['type'] == 'reçu'
        L = [o for o in offres.values() if o['vendeur'].lower() == ev['vendeur'].lower()
             and (o['statut'] not in FINIES if achat else o['statut'] == 'achetée')
             and proche(o['article'], ev['article'], contenu=True) >= .5]
        for o in L:
            o.update(statut='achetée' if achat else 'remboursée', evt=evt)
            if achat:
                noter(o, f"payée {ev['montant']:g}" + (' en lot' if len(L) > 1 else ''))
        if achat and not L:  # achetée sans offre suivie
            offres[ev['mail']] = dict(article=ev['article'], vendeur=ev['vendeur'], evt=evt, offre=None, contre=None, prix=ev['montant'], statut='achetée', mail=ev['mail'], note=f"payée {ev['montant']:g}")
            return True
        return bool(L)
    o = trouve(offres, ev)
    if ev['type'] == 'message':  # un vendeur m'écrit : sans doute une offre à laquelle il n'a pas répondu
        connues = {*data.get('ignorees', []), *(x.get('conv') for x in offres.values())}
        if o or ev.get('conv') in connues or ev.get('lien') in connues:
            return False
        offres[ev['mail']] = dict(article=ev['article'], vendeur=ev['vendeur'], evt=evt, offre=None, contre=None, prix=None, statut='en attente', mail=ev['mail'],
                                  note=MESSAGE, **{k: ev.get(k, '') for k in ('lien', 'conv', 'photo')})
        return True
    if ev['type'] == 'baisse':
        if not o or o['statut'] in FINIES:
            return False
        o['prix'] = ev['prix']
        noter(o, f"prix baissé à {ev['prix']:g} le {jour:%d/%m}")
        return True
    if o and o['statut'] in FINIES and o['statut'] != 'remboursée':
        return False
    if not o:
        # Le même mail « Nouvelle offre » arrive quand un acheteur négocie un de MES articles.
        # shortcut: reconnus par leur titre (« Nom - 1/102 - … » ou déjà vus dans un mail de vente), compléter "ventes" si un autre passe.
        if ev['statut'] == 'contre-offre' and (ev['article'] in v or re.search(r' - \d+/\d+ - ', ev['article'])):
            return False
        if ev['statut'] == 'contre-offre' and ev.get('lien') in data.get('ignorees', []):
            return False  # supprimée du suivi : le vendeur (ou un acheteur) ne la fait pas revenir, une nouvelle offre de ma part si
        o = offres[ev['mail']] = dict(article=ev['article'], vendeur=ev['vendeur'], evt=evt, offre=None, contre=None, prix=None, statut='', mail='', note='')
    o.update({k: ev[k] for k in ('statut', 'offre', 'contre', 'prix', 'mail') if k in ev}, evt=evt, vendeur=o['vendeur'] or ev['vendeur'])
    o.update({k: ev[k] for k in ('conv', 'photo') if ev.get(k)})
    if o.get('note') == MESSAGE:
        o['note'] = ''
    if ev.get('lien') and not o.get('lien'):
        o['lien'] = ev['lien']
    return True

def noter(o, s):
    o['note'] = ' ; '.join(filter(None, [o.get('note'), s]))


# --- Gmail et fichier ---

class Gmail:
    def __init__(self, compte, mdp):
        self.m = imaplib.IMAP4_SSL('imap.gmail.com', timeout=60)
        self.m.login(compte, mdp.replace(' ', ''))
        # Les noms de dossiers dépendent de la langue, pas leurs attributs.
        D = [re.match(r'\((.*?)\) "[^"]*" (.+)', l.decode()) for l in self.ok(self.m.list())]
        self.dossiers = [d[2] for a in (r'\All', r'\Trash') for d in D if d and a in d[1].split()]
        if len(self.dossiers) != 2:
            raise RuntimeError('Dossiers Gmail introuvables : active « Tous les messages » et « Corbeille » pour IMAP.')

    @staticmethod
    def ok(r):
        if r[0] != 'OK':
            raise RuntimeError(f'Gmail a répondu {r[0]}')
        return [x for x in r[1] if x]

    def cherche(self, *critere):
        """(identifiant Gmail, date, mail) pour chaque message trouvé. Dossiers ouverts en lecture seule, rien n'est marqué lu."""
        for d in self.dossiers:
            self.ok(self.m.select(d, readonly=True))
            for uid in b' '.join(self.ok(self.m.uid('SEARCH', *critere))).split():
                R = self.ok(self.m.uid('FETCH', uid, '(X-GM-MSGID INTERNALDATE BODY.PEEK[])'))
                brut = next(x[1] for x in R if isinstance(x, tuple))
                e = b' '.join(x[0] if isinstance(x, tuple) else x for x in R).decode()
                quand = dt.datetime.strptime(re.search(r'INTERNALDATE "([^"]+)"', e)[1].strip(), '%d-%b-%Y %H:%M:%S %z')
                yield f"{int(re.search(r'X-GM-MSGID (\d+)', e)[1]):x}", quand, email.message_from_bytes(brut, policy=email.policy.default)

def corps(msg):
    p = msg.get_body(('html', 'plain'))
    return p.get_content() if p else ''

def cle(sel):
    mdp = os.environ['MOT_DE_PASSE'].strip()
    if len(mdp) < 16:
        raise SystemExit('MOT_DE_PASSE trop court : 16 caractères au moins, le fichier chiffré est public.')
    return AESGCM(hashlib.pbkdf2_hmac('sha256', mdp.encode(), sel, 600_000))

def charge():
    """Fichier : sel (16 octets), iv (12), puis JSON chiffré en AES-GCM. La page (docs/app.js) lit et écrit le même format."""
    with open(FICHIER, 'rb') as f:
        b = f.read()
    return json.loads(cle(b[:16]).decrypt(b[16:28], b[28:], None))

def enregistre(d):
    sel, iv = os.urandom(16), os.urandom(12)
    b = sel + iv + cle(sel).encrypt(iv, json.dumps(d, ensure_ascii=False).encode(), None)
    with open(FICHIER, 'wb') as f:
        f.write(b)

def deja_achete(gmail, ev):
    vendeur = re.sub(r'[^\w.-]', '', ev['vendeur'])
    for _, _, msg in gmail.cherche('X-GM-RAW', f'"from:no-reply@vinted.fr subject:commande {vendeur}"'):
        try:
            a = lire(msg['subject'] or '', texte(corps(msg))) or {}
        except ValueError:
            continue
        if a.get('type') == 'reçu' and a['vendeur'] == ev['vendeur'] and proche(ev['article'], a['article']) >= .5:
            return True
    return False

def synchronise(gmail, data):
    # D'abord les liens et photos manquants : les liens rendent le rapprochement des nouveaux mails plus sûr.
    recuperes = 0
    for o in data['offres'].values():
        if 'photo' not in o and o.get('mail'):
            if '/inbox/' in o.get('lien', ''):  # ancien rangement
                o['conv'] = o.pop('lien')
            o['photo'] = ''  # reste vide si le mail a été purgé
            for _, _, msg in gmail.cherche('X-GM-MSGID', str(int(o['mail'], 16))):
                h = corps(msg)
                o.update({k: v for k, v in liens(h).items() if v and not o.get(k)})
                try:
                    ev = lire(msg['subject'] or '', texte(h)) or {}
                except ValueError:
                    ev = {}
                o.update({k: ev[k] for k in ('offre', 'contre', 'prix') if k in ev and o[k] is None})
            recuperes += bool(o['photo'])
    le = dt.datetime.fromisoformat(data['le'])
    M = [m for m in gmail.cherche('X-GM-RAW', f'"from:no-reply@vinted.fr after:{int(le.timestamp())}"') if m[1] > le]
    change, inconnus = 0, []
    for mail, quand, msg in sorted(M, key=lambda m: m[1]):
        h = corps(msg)
        try:
            ev = lire(msg['subject'] or '', texte(h))
        except ValueError:
            inconnus.append(mail)
            continue
        if ev and ev['type'] == 'message' and ('TO-BUYER' not in h or deja_achete(gmail, ev)):
            continue  # un acheteur de mes articles, ou le vendeur d'une carte déjà payée
        if ev:
            change += appliquer(data, dict(ev, mail=mail, date=quand, **liens(h)))
    if M:
        data['le'] = max(m[1] for m in M).astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return dict(mails=len(M), changements=change, photos=recuperes, inconnus=inconnus)

def prix_annonce(page):
    """Le prix en euros de la fiche produit (JSON-LD) d'une annonce, ou None. Les articles similaires n'y sont pas."""
    for bloc in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', page, re.S):
        try:
            d = json.loads(bloc)
            for p in d if isinstance(d, list) else [d]:
                if p.get('@type') == 'Product' and p['offers']['priceCurrency'] == 'EUR' and float(p['offers']['price']) > 0:
                    return float(p['offers']['price'])
        except (ValueError, KeyError, TypeError, AttributeError):
            pass

def reponse(url):
    """(code, contenu) ; code 0 si le réseau a lâché."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'suivi-personnel/1.0'}), timeout=15) as r:
            return r.status, r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, ''
    except (OSError, http.client.HTTPException):
        return 0, ''

def verifie(data, reponse=reponse, pause=4, maxi=8):
    """Marque les offres en cours dont l'annonce n'existe plus, et relève le prix affiché des autres.
    Vinted refuse au-delà d'une quinzaine de demandes : un seul passage de quelques annonces par jour, et on arrête s'il dit non."""
    jour = dt.date.today()
    disparues = lambda: sum(o.get('disparue', False) for o in data['offres'].values())
    if data.get('verifie') == jour.isoformat():
        return disparues()
    data['verifie'] = jour.isoformat()
    semaine = (jour - dt.timedelta(days=7)).isoformat()
    def rang(o):  # d'abord celles dont la photo a disparu, puis les moins récemment testées, sans prix et plus vieilles offres devant ; les disparues en dernier
        suspecte = not o.get('disparue') and o.get('teste', '') < semaine and o.get('photo') and reponse(o['photo'])[0] in (404, 410)
        return o.get('disparue', False), not suspecte, o.get('teste', ''), o['prix'] is not None, o['evt']
    L = [o for o in data['offres'].values() if o['statut'] not in FINIES and '/items/' in o.get('lien', '')]
    vues = lus = 0
    for o in sorted(L, key=rang)[:maxi]:
        c, page = reponse(o['lien'])
        if c in (403, 429):
            print('::warning::Vinted refuse la vérification des annonces, arrêtée pour aujourd’hui')
            break
        if c in (200, 404, 410):
            o['teste'] = jour.isoformat()
            o['disparue'] = c != 200
        if c == 200:
            vues += 1
            if prix := prix_annonce(page):
                lus += 1
                o['prix'] = prix
        time.sleep(pause)
    print(f'{vues} annonces ouvertes, {lus} prix lus')
    return disparues()

if __name__ == '__main__':
    data = charge()
    avant = copy.deepcopy(data)
    r = synchronise(Gmail(os.environ['GMAIL_USER'], os.environ['GMAIL_APP_PASSWORD']), data)
    disparues = verifie(data)
    if data != avant:
        enregistre(data)
    print(f"{r['mails']} mails lus, {r['changements']} changements, {r['photos']} photos récupérées, {disparues} annonces disparues")
    if r['inconnus']:
        print('::warning::Mails non compris, format sans doute modifié par Vinted :', *r['inconnus'])
