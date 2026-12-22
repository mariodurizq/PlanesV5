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
        for e in (r.json().get('errors', []) if r.text else []):   # el motivo concreto viene en «associatedErrors»
            for ruta2, l in ((e.get('meta') or {}).get('associatedErrors') or {}).items():
                for x in l: print('  ⚠', re.sub(r'/[0-9a-f-]{8,}|/\d{6,}', '/…', ruta2), x.get('code'), x.get('detail'))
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
    print('Precio:', con_precio(a), '· Disponibilidad:', bool(uno(api('GET', f'/v1/apps/{a["id"]}/appAvailabilityV2', ok=False))))
    for r in (api('GET', '/v1/reviewSubmissions', ok=False, **{'filter[app]': a['id']}) or {}).get('data', []): print('Envío:', r['attributes'])
def textos():
    t = open('app/APP_STORE.md', encoding='utf8').read(); f = lambda h: re.search(r'## ' + re.escape(h) + r'.*?```\n(.*?)\n```', t, re.S).group(1).strip()
    d = {'keywords': f('Palabras clave'), 'promotionalText': f('Texto promocional'), 'description': f('Descripción'), 'notas': f('Notas para el revisor')}
    assert len(d['keywords']) <= 100 and len(d['promotionalText']) <= 170 and len(d['description']) <= 4000 and len(d['notas']) <= 4000; return d
def rel(tipo, i): return {'data': {'type': tipo, 'id': i}}
def cambia(tipo, i, at=None, rl=None, ok=True): return api('PATCH', f'/v1/{tipo}/{i}', {'data': {'type': tipo, 'id': i, **({'attributes': at} if at else {}), **({'relationships': rl} if rl else {})}}, ok=ok)
def ficha():
    a = app(); v = version(a); T = textos(); i = [x for x in api('GET', f'/v1/apps/{a["id"]}/appInfos')['data'] if (x['attributes'].get('state') or x['attributes'].get('appStoreState')) == 'PREPARE_FOR_SUBMISSION'][0]
    l = [x for x in api('GET', f'/v1/appInfos/{i["id"]}/appInfoLocalizations')['data'] if x['attributes']['locale'] == 'es-ES'][0]
    cambia('appInfoLocalizations', l['id'], {'subtitle': 'Planes y sitios que rentan', 'privacyPolicyUrl': 'https://merentamazo.com/legal.html#privacidad'}); print('✔ subtítulo y privacidad')
    cambia('appInfos', i['id'], rl={'primaryCategory': rel('appCategories', 'FOOD_AND_DRINK'), 'secondaryCategory': rel('appCategories', 'TRAVEL')}); print('✔ categorías')
    # Edad: es una guía de bares, copas y shishas, así que las referencias a alcohol y tabaco se declaran frecuentes
    e = uno(api('GET', f'/v1/appInfos/{i["id"]}/ageRatingDeclaration')); at = e['attributes']
    nivel = ['alcoholTobaccoOrDrugUseOrReferences', 'contests', 'gamblingSimulated', 'gunsOrOtherWeapons', 'medicalOrTreatmentInformation', 'profanityOrCrudeHumor', 'sexualContentGraphicAndNudity', 'sexualContentOrNudity', 'horrorOrFearThemes', 'matureOrSuggestiveThemes', 'violenceCartoonOrFantasy', 'violenceRealisticProlongedGraphicOrSadistic', 'violenceRealistic']
    si = ['datingAndRelationships', 'advertising', 'gambling', 'healthOrWellnessTopics', 'lootBox', 'messagingAndChat', 'parentalControls', 'ageAssurance', 'unrestrictedWebAccess', 'userGeneratedContent', 'sharedLocation', 'socialMedia', 'socialMediaAgeRestricted']
    cambia('ageRatingDeclarations', e['id'], {k: ('FREQUENT_OR_INTENSE' if k.startswith('alcohol') else 'NONE') if k in nivel else False for k in nivel + si if k in at}, ok=False)
    print('✔ edad; sin contestar:', [k for k, x in uno(api('GET', f'/v1/appInfos/{i["id"]}/ageRatingDeclaration'))['attributes'].items() if x is None])
    cambia('appStoreVersions', v['id'], {'copyright': '2026 Mario', 'releaseType': 'AFTER_APPROVAL'})
    vl = [x for x in api('GET', f'/v1/appStoreVersions/{v["id"]}/appStoreVersionLocalizations')['data'] if x['attributes']['locale'] == 'es-ES'][0]
    cambia('appStoreVersionLocalizations', vl['id'], {'description': T['description'], 'keywords': T['keywords'], 'promotionalText': T['promotionalText'], 'supportUrl': 'https://merentamazo.com/legal.html', 'marketingUrl': 'https://merentamazo.com/'}); print('✔ textos')
    d = uno(api('GET', f'/v1/appStoreVersions/{v["id"]}/appStoreReviewDetail', ok=False)); n = {'notes': T['notas'], 'demoAccountRequired': False}
    if d: cambia('appStoreReviewDetails', d['id'], n, ok=False)
    else: api('POST', '/v1/appStoreReviewDetails', {'data': {'type': 'appStoreReviewDetails', 'attributes': n, 'relationships': {'appStoreVersion': rel('appStoreVersions', v['id'])}}}, ok=False)
    print('✔ notas para el revisor')
    if not uno(api('GET', f'/v1/apps/{a["id"]}/appAvailabilityV2', ok=False)):   # de momento, solo España
        terr = [x['id'] for x in api('GET', '/v1/territories', limit=200)['data']]
        api('POST', '/v2/appAvailabilities', {'data': {'type': 'appAvailabilities', 'attributes': {'availableInNewTerritories': False}, 'relationships': {'app': rel('apps', a['id']), 'territoryAvailabilities': {'data': [{'type': 'territoryAvailabilities', 'id': '${' + t + '}'} for t in terr]}}},
            'included': [{'type': 'territoryAvailabilities', 'id': '${' + t + '}', 'attributes': {'available': t == 'ESP'}, 'relationships': {'territory': rel('territories', t)}} for t in terr]}, ok=False)
    print('✔ disponibilidad')
    capturas(vl['id']); compilacion(a, v)
def capturas(vl):
    fotos = sorted(glob.glob('capturas/*.png'))
    if not fotos: print('· sin capturas nuevas'); return
    s = [x for x in api('GET', f'/v1/appStoreVersionLocalizations/{vl}/appScreenshotSets')['data'] if x['attributes']['screenshotDisplayType'] == 'APP_IPHONE_67']
    s = s[0] if s else api('POST', '/v1/appScreenshotSets', {'data': {'type': 'appScreenshotSets', 'attributes': {'screenshotDisplayType': 'APP_IPHONE_67'}, 'relationships': {'appStoreVersionLocalization': rel('appStoreVersionLocalizations', vl)}}})['data']
    for x in api('GET', f'/v1/appScreenshotSets/{s["id"]}/appScreenshots')['data']: api('DELETE', f'/v1/appScreenshots/{x["id"]}')
    ids = []
    for f in fotos:
        b = open(f, 'rb').read()
        c = api('POST', '/v1/appScreenshots', {'data': {'type': 'appScreenshots', 'attributes': {'fileName': os.path.basename(f), 'fileSize': len(b)}, 'relationships': {'appScreenshotSet': rel('appScreenshotSets', s['id'])}}})['data']
        for o in c['attributes']['uploadOperations']:
            requests.request(o['method'], o['url'], data=b[o['offset']:o['offset'] + o['length']], headers={h['name']: h['value'] for h in o['requestHeaders']}, timeout=120).raise_for_status()
        cambia('appScreenshots', c['id'], {'uploaded': True, 'sourceFileChecksum': hashlib.md5(b).hexdigest()}); ids.append(c['id'])
    for _ in range(20):
        time.sleep(6); e = [api('GET', f'/v1/appScreenshots/{i}')['data']['attributes']['assetDeliveryState'] for i in ids]
        if all(x['state'] in ('COMPLETE', 'FAILED') for x in e): break
    print('✔ capturas:', [(x['state'], x.get('errors')) for x in e])
def compilacion(a, v):
    b = [x for x in build(a) if x['attributes']['processingState'] == 'VALID']
    MIN = 33   # la 31 y anteriores cerraban solas las fichas del mapa
    b = [x for x in b if int(x['attributes']['version']) >= MIN]
    if not b: print(f'✘ la compilación {MIN} aún se está procesando en Apple')
    if b: api('PATCH', f'/v1/appStoreVersions/{v["id"]}/relationships/build', {'data': {'type': 'builds', 'id': b[0]['id']}}); print('✔ compilación elegida:', b[0]['attributes']['version'])
    return bool(b)
def con_precio(a):
    r = api('GET', f'/v1/apps/{a["id"]}/appPriceSchedule', ok=False); r = uno(r)
    if not r: return None
    m = api('GET', f'/v1/appPriceSchedules/{r["id"]}/manualPrices', ok=False, include='appPricePoint') or {}
    return [x['attributes'].get('customerPrice') for x in m.get('included', [])] if m.get('data') else None
def precio(a):
    if con_precio(a): print('✔ precio ya puesto:', con_precio(a)); return
    pt = [x for x in api('GET', f'/v1/apps/{a["id"]}/appPricePoints', limit=200, **{'filter[territory]': 'ESP'})['data'] if float(x['attributes']['customerPrice']) == 0]
    if not pt: sys.exit('✘ no encuentro el precio gratis')
    api('POST', '/v1/appPriceSchedules', {'data': {'type': 'appPriceSchedules', 'relationships': {'app': rel('apps', a['id']), 'baseTerritory': rel('territories', 'ESP'), 'manualPrices': {'data': [{'type': 'appPrices', 'id': '${gratis}'}]}}},
        'included': [{'type': 'appPrices', 'id': '${gratis}', 'attributes': {'startDate': None}, 'relationships': {'appPricePoint': rel('appPricePoints', pt[0]['id'])}}]})
    print('✔ precio:', con_precio(a))
def enviar():
    # Envío a revisión: solo a mano y con la confirmación escrita en CONFIRMO. Apple lo rechaza si falta algo de la ficha.
    if os.environ.get('CONFIRMO') != 'ENVIAR': sys.exit('✘ Falta escribir ENVIAR en «confirmo». No se ha enviado nada.')
    a = app(); v = version(a)
    # Usa mapas (OpenStreetMap, CARTO), agenda del Ayuntamiento y fotos con licencia libre; las de los locales no salen en la app
    cambia('apps', a['id'], {'contentRightsDeclaration': 'USES_THIRD_PARTY_CONTENT'}); print('✔ derechos de contenido')
    precio(a)
    if not compilacion(a, v): sys.exit('✘ No se ha enviado nada.')
    r = [x for x in api('GET', '/v1/reviewSubmissions', **{'filter[app]': a['id'], 'filter[platform]': 'IOS'})['data'] if x['attributes']['state'] == 'READY_FOR_REVIEW']
    r = r[0] if r else api('POST', '/v1/reviewSubmissions', {'data': {'type': 'reviewSubmissions', 'attributes': {'platform': 'IOS'}, 'relationships': {'app': rel('apps', a['id'])}}})['data']
    if not api('GET', f'/v1/reviewSubmissions/{r["id"]}/items')['data']:
        api('POST', '/v1/reviewSubmissionItems', {'data': {'type': 'reviewSubmissionItems', 'relationships': {'reviewSubmission': rel('reviewSubmissions', r['id']), 'appStoreVersion': rel('appStoreVersions', v['id'])}}})
    cambia('reviewSubmissions', r['id'], {'submitted': True}); print('✔ enviada a revisión')
def veredicto():
    # Resultado de la revisión y si la app ya se ve en la tienda de España
    a = app(); v = version(a); print('Versión:', v['attributes'].get('appStoreState'), v['attributes'].get('appVersionState'))
    for r in api('GET', '/v1/reviewSubmissions', **{'filter[app]': a['id'], 'filter[platform]': 'IOS'})['data']:
        print('Envío:', r['attributes']['state'], [x['attributes'] for x in api('GET', f'/v1/reviewSubmissions/{r["id"]}/items')['data']])
    r = requests.get('https://itunes.apple.com/lookup', params={'id': a['id'], 'country': 'es'}, timeout=30).json()
    print('Tienda:', [{k: x.get(k) for k in ('trackName', 'sellerName', 'version', 'formattedPrice', 'contentAdvisoryRating', 'trackViewUrl')} for x in r.get('results', [])] or 'aún no aparece')
if __name__ == '__main__': {'estado': estado, 'ficha': ficha, 'enviar': enviar, 'veredicto': veredicto}[sys.argv[1]]()
