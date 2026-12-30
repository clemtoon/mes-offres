import sync, urllib.request, urllib.error, urllib.robotparser, time, collections
UA = {'User-Agent': 'suivi-personnel/1.0', 'Accept-Language': 'fr'}
def code(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=15) as r:
            return r.status, '/items/' in r.url, len(r.read())
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get('server'), e.headers.get('cf-mitigated')
    except Exception as e:
        return type(e).__name__
print('RES robots', code('https://www.vinted.fr/robots.txt'))
try:
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(urllib.request.urlopen(urllib.request.Request('https://www.vinted.fr/robots.txt', headers=UA), timeout=15).read().decode().splitlines())
    print('RES robots autorise /items/ :', rp.can_fetch('suivi-personnel', 'https://www.vinted.fr/items/1'))
except Exception as e:
    print('RES robots illisible', type(e).__name__)
O = sorted((o for o in sync.charge()['offres'].values() if o.get('lien') and o.get('photo')), key=lambda o: o['evt'])
P = [code(o['photo']) for o in O]
print('RES photos', collections.Counter(str(p[0]) if isinstance(p, tuple) else p for p in P))
print('RES photos absentes, par rang', [i for i, p in enumerate(P) if not isinstance(p, tuple) or p[0] != 200])
for i in (0, 1, 2, len(O) - 1):
    print('RES annonce', i, O[i]['statut'], code(O[i]['lien'])); time.sleep(3)
