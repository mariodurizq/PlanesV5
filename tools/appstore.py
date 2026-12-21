#!/usr/bin/env python3
"""App Store Connect: estado, ficha y envío a revisión. Lo usa .github/workflows/app-store.yml.
Los registros de GitHub son públicos: aquí no se imprime ningún dato personal ni ninguna clave."""
import base64, hashlib, json, os, re, sys, time, glob
import jwt, requests
API = 'https://api.appstoreconnect.apple.com'; BUNDLE = 'com.merentamazo.app'
def token():
    n = int(time.time())
    return jwt.encode({'iss': os.environ['ISSUER'], 'iat': n, 'exp': n + 1000, 'aud': 'appstoreconnect-v1'}, os.environ['KEY_P8'], algorithm='ES256', headers={'kid': os.environ['KEY_ID']})
def api(m, ruta, cuerpo=None, ok=True, **params):
    r = requests.request(m, API + ruta, params=params or None, json=cuerpo, headers={'Authorization': 'Bearer ' + token()}, timeout=60)
    if r.status_code >= 400:
        err = [(e.get('code'), e.get('detail')) for e in r.json().get('errors', [])] if r.text else r.status_code
        if ok: sys.exit(f'✘ {m} {ruta.split("?")[0]} → {r.status_code} {err}')
        print('  ⚠', m, re.sub(r'/[0-9a-f-]{20,}', '/…', ruta), r.status_code, err); return None
    return r.json() if r.text else {}
def uno(j): return (j or {}).get('data') or None
def app():
    d = api('GET', '/v1/apps', **{'filter[bundleId]': BUNDLE})['data']
    if not d: sys.exit('✘ La app no existe todavía en App Store Connect: hay que crearla allí (Apps → +).')
    return d[0]
def version(a):
    v = api('GET', f'/v1/apps/{a["id"]}/appStoreVersions', **{'filter[platform]': 'IOS', 'limit': 5})['data']
    return v[0] if v else None
def build(a):
    b = api('GET', '/v1/builds', **{'filter[app]': a['id'], 'sort': '-uploadedDate', 'limit': 5})['data']
    return b
def estado():
    a = app(); print('App:', a['attributes']['name'], '·', a['attributes']['primaryLocale'], '· derechos de contenido:', a['attributes'].get('contentRightsDeclaration'))
    v = version(a); print('Versión:', v and (v['attributes']['versionString'], v['attributes'].get('appVersionState') or v['attributes']['appStoreState'], v['attributes'].get('releaseType')))
    for b in build(a): print('Compilación', b['attributes']['version'], b['attributes']['processingState'], b['attributes']['uploadedDate'], 'cifrado:', b['attributes'].get('usesNonExemptEncryption'))
    inf = api('GET', f'/v1/apps/{a["id"]}/appInfos', include='primaryCategory,secondaryCategory')['data']
    for i in inf:
        print('Info:', i['attributes'].get('state') or i['attributes'].get('appStoreState'), 'edad:', i['attributes'].get('appStoreAgeRating'), 'cat:', (i['relationships'].get('primaryCategory', {}).get('data') or {}).get('id'))
        for l in api('GET', f'/v1/appInfos/{i["id"]}/appInfoLocalizations')['data']: print('  ', {k: x for k, x in l['attributes'].items()})
        e = uno(api('GET', f'/v1/appInfos/{i["id"]}/ageRatingDeclaration', ok=False)); print('  Edad:', e and e['attributes'])
    if v:
        for l in api('GET', f'/v1/appStoreVersions/{v["id"]}/appStoreVersionLocalizations')['data']:
            at = l['attributes']; print('  Textos', at['locale'], {k: len(x or '') for k, x in at.items() if k != 'locale'})
            for s in api('GET', f'/v1/appStoreVersionLocalizations/{l["id"]}/appScreenshotSets')['data']: print('   capturas', s['attributes']['screenshotDisplayType'], len(api('GET', f'/v1/appScreenshotSets/{s["id"]}/appScreenshots')['data']))
        d = uno(api('GET', f'/v1/appStoreVersions/{v["id"]}/appStoreReviewDetail', ok=False))
        print('  Contacto de revisión:', d and {k: bool(x) for k, x in d['attributes'].items()})
        print('  Compilación elegida:', bool(uno(api('GET', f'/v1/appStoreVersions/{v["id"]}/build', ok=False))))
    print('Precio:', bool(uno(api('GET', f'/v1/apps/{a["id"]}/appPriceSchedule', ok=False))), '· Disponibilidad:', bool(uno(api('GET', f'/v1/apps/{a["id"]}/appAvailabilityV2', ok=False))))
    for r in (api('GET', '/v1/reviewSubmissions', ok=False, **{'filter[app]': a['id']}) or {}).get('data', []): print('Envío:', r['attributes'])
if __name__ == '__main__': {'estado': estado}[sys.argv[1]]()
