"""Horarios sacados de la web oficial de cada sitio (datos estructurados schema.org).

Muchas webs de restaurantes publican su horario en JSON-LD («openingHours» u
«openingHoursSpecification») o en microdatos (itemprop="openingHours"). Este script lo lee
y lo guarda en formato OSM en el campo «oh», con «ohFuente»: "web" y la fecha. Si no está
estructurado, prueba con el texto de la página y de «contacto» o «reservas» (horarios_texto.py),
solo en sitios sin horario y cuando no deja dudas. Con --ver enseña lo que haría sin guardar nada.

No toca los horarios que vienen de OpenStreetMap (horarios.py), salvo que se le pase --todo.
Sin Google, sin claves, sin coste.
"""
import collections, json, re, sys, html, datetime, pathlib, concurrent.futures, urllib.request, ssl

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ubicar import load_data  # noqa: E402
import horarios_texto  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
UA = 'Mozilla/5.0 (compatible; MeRentaMazoBot/1.0; +https://merentamazo.com)'
SALTAR = re.compile(r'instagram\.com|facebook\.com|fb\.com|tiktok\.com|linktr\.ee|google\.|goo\.gl|privateaser|thefork|eltenedor|tripadvisor|wa\.me|whatsapp', re.I)
DIAS = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su']
NOMBRE = {'monday': 0, 'tuesday': 1, 'wednesday': 2, 'thursday': 3, 'friday': 4, 'saturday': 5, 'sunday': 6,
          'lunes': 0, 'martes': 1, 'miercoles': 2, 'miércoles': 2, 'jueves': 3, 'viernes': 4, 'sabado': 5, 'sábado': 5, 'domingo': 6,
          'mo': 0, 'tu': 1, 'we': 2, 'th': 3, 'fr': 4, 'sa': 5, 'su': 6}
REGLA = re.compile(r'^(?:(?:Mo|Tu|We|Th|Fr|Sa|Su)(?:-(?:Mo|Tu|We|Th|Fr|Sa|Su))?(?:,(?:Mo|Tu|We|Th|Fr|Sa|Su)(?:-(?:Mo|Tu|We|Th|Fr|Sa|Su))?)* )?'
                   r'(?:off|\d{2}:\d{2}-\d{2}:\d{2}(?:,\d{2}:\d{2}-\d{2}:\d{2})*)$')


def bajar(url):
    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html,*/*', 'Accept-Language': 'es-ES,es;q=0.9'})
    with urllib.request.urlopen(req, timeout=15, context=ctx) as r:
        if 'html' not in (r.headers.get('Content-Type') or 'text/html'):
            return ''
        return r.read(1_500_000).decode('utf-8', 'replace')


def hhmm(t):
    m = re.match(r'^\s*(\d{1,2}):(\d{2})', str(t or ''))
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    if h > 24 or mi > 59:
        return None
    return f'{h:02d}:{mi:02d}'


def objetos(j):
    """Recorre el JSON-LD (listas, @graph, anidados) y devuelve todos los diccionarios."""
    pila = [j]
    while pila:
        x = pila.pop()
        if isinstance(x, list):
            pila.extend(x)
        elif isinstance(x, dict):
            yield x
            pila.extend(v for v in x.values() if isinstance(v, (list, dict)))


def _rango(a, c):
    if a is None or c is None:
        return None
    if c in ('00:00', '23:59'):
        c = '24:00'
    if a == c or (a == '00:00' and c == '24:00'):
        return None  # «abre y cierra a la misma hora» o 24 h: suele ser un valor por defecto, no un horario real
    return (a, c)


def construir(por_dia):
    """por_dia: {0..6: [(abre, cierra), …]} → texto OSM. Devuelve None si parece un horario de relleno."""
    por_dia = {k: sorted(set(v)) for k, v in por_dia.items() if v}
    # «00:00-01:00» el sábado = la continuación del viernes: se une al cierre del día anterior
    for k in list(por_dia):
        prev = (k + 6) % 7
        for (a, c) in list(por_dia[k]):
            if a == '00:00' and c <= '07:00':
                por_dia[k].remove((a, c))
                if por_dia.get(prev):
                    ult = por_dia[prev][-1]
                    if ult[1] == '24:00':
                        por_dia[prev][-1] = (ult[0], c)
        if not por_dia[k]:
            del por_dia[k]
    if not por_dia:
        return None
    if any(v[j][1] > v[j + 1][0] or v[j][1] <= v[j][0] for v in por_dia.values() for j in range(len(v) - 1)):
        return None  # franjas que se pisan («18:00-01:00, 18:00-02:30»): la web se contradice
    franjas = {k: ','.join(f'{a}-{c}' for a, c in v) for k, v in por_dia.items()}
    if len(franjas) == 7 and set(franjas.values()) == {'09:00-17:00'}:
        return None  # horario por defecto de plugins de WordPress
    reglas, k = [], 0
    while k < 7:
        if k not in franjas:
            k += 1
            continue
        fin = k
        while fin + 1 < 7 and franjas.get(fin + 1) == franjas[k]:
            fin += 1
        dias = DIAS[k] if fin == k else f'{DIAS[k]}-{DIAS[fin]}'
        reglas.append(f'{dias} {franjas[k]}')
        k = fin + 1
    cerrados = [DIAS[k] for k in range(7) if k not in franjas]
    if cerrados and len(franjas) >= 3:
        reglas.append(','.join(cerrados) + ' off')
    elif cerrados:
        return None  # con menos de 3 días publicados lo más probable es que el horario esté incompleto
    return '; '.join(reglas)


def de_especificacion(specs):
    por_dia = {}
    if isinstance(specs, dict):
        specs = [specs]
    for s in specs or []:
        if not isinstance(s, dict):
            continue
        if s.get('validFrom') or s.get('validThrough'):
            continue  # horarios especiales de fechas concretas: no son el horario habitual
        dias = s.get('dayOfWeek')
        dias = dias if isinstance(dias, list) else [dias]
        r = _rango(hhmm(s.get('opens')), hhmm(s.get('closes')))
        for d in dias:
            clave = str(d or '').rstrip('/').split('/')[-1].strip().lower()
            if clave in NOMBRE and r:
                por_dia.setdefault(NOMBRE[clave], []).append(r)
    return construir(por_dia)


def _dias(spec):
    out = []
    for parte in spec.split(','):
        m = re.match(r'^(Mo|Tu|We|Th|Fr|Sa|Su)(?:-(Mo|Tu|We|Th|Fr|Sa|Su))?$', parte)
        if not m:
            return None
        a = DIAS.index(m.group(1)); b = DIAS.index(m.group(2)) if m.group(2) else a
        k = a
        while True:
            out.append(k)
            if k == b:
                break
            k = (k + 1) % 7
    return out


def de_texto(oh):
    """«openingHours» de schema.org (Mo-Fr 10:00-20:00). En schema.org cada entrada SUMA, no sustituye."""
    if isinstance(oh, str):
        oh = re.split(r'\s*;\s*', oh)
    if not isinstance(oh, list):
        return None
    por_dia = {}
    for r in oh:
        r = re.sub(r'\s+', ' ', str(r)).strip()
        r = re.sub(r'\s*-\s*', '-', r)
        r = re.sub(r'(?<=\d),\s*', ',', r)
        r = re.sub(r'(?<=[a-z]),\s*(?=[A-Z])', ',', r)
        if not r:
            continue
        if not REGLA.match(r):
            return None
        partes = r.split(' ', 1)
        if len(partes) == 1:
            if not re.match(r'^\d', partes[0]):
                return None  # «Mo-Su» sin horas
            dias, horas = list(range(7)), partes[0]
        else:
            dias, horas = _dias(partes[0]), partes[1]
        if dias is None:
            return None
        for k in dias:
            por_dia.setdefault(k, [])
        if horas == 'off':
            continue
        for h in horas.split(','):
            a, c = h.split('-')
            rg = _rango(hhmm(a), hhmm(c))
            if rg:
                for k in dias:
                    por_dia[k].append(rg)
    return construir(por_dia)


TIPOS = re.compile(r'Restaurant|LocalBusiness|FoodEstablishment|BarOrPub|CafeOrCoffeeShop|NightClub|Bakery|IceCreamShop|'
                   r'Winery|Brewery|EntertainmentBusiness|TouristAttraction|Museum|Hotel|Store|Organization|Place', re.I)


def horario_de(pagina):
    candidatos = []
    for bloque in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', pagina, re.S | re.I):
        try:
            j = json.loads(html.unescape(bloque.strip()))
        except Exception:
            try:
                j = json.loads(bloque.strip(), strict=False)
            except Exception:
                continue
        for o in objetos(j):
            t = o.get('@type')
            t = ' '.join(t) if isinstance(t, list) else str(t or '')
            if not TIPOS.search(t) and 'openingHoursSpecification' not in o and 'openingHours' not in o:
                continue
            oh = None
            if o.get('openingHoursSpecification'):
                oh = de_especificacion(o['openingHoursSpecification'])
            if not oh and o.get('openingHours'):
                oh = de_texto(o['openingHours'])
            if oh:
                candidatos.append(oh)
    if not candidatos:
        micro = re.findall(r'itemprop=["\']openingHours["\'][^>]*content=["\']([^"\']+)["\']', pagina, re.I)
        micro += re.findall(r'content=["\']([^"\']+)["\'][^>]*itemprop=["\']openingHours["\']', pagina, re.I)
        if micro:
            oh = de_texto(micro)
            if oh:
                candidatos.append(oh)
    distintos = set(candidatos)
    # Si la página lista varios locales con horarios distintos (cadenas), no se sabe cuál es: se descarta
    return candidatos[0] if len(distintos) == 1 else None


def de_la_web(d, texto):
    p = bajar(d['web'])
    oh = horario_de(p)
    if oh or not texto:
        return oh
    vistos = horarios_texto.horarios(p)
    for u in horarios_texto.enlaces(p, d['web']):
        try:
            q = bajar(u)
        except Exception:
            continue
        oh = horario_de(q)
        if oh:
            return oh
        vistos += [h for h in horarios_texto.horarios(q) if h not in vistos]
    return construir(vistos[0]) if len(vistos) == 1 and vistos[0] else None


def procesar(d):
    try:
        return d, de_la_web(d, d.get('_texto')), None
    except Exception as ex:
        return d, None, str(ex)[:80]


def main():
    todo = '--todo' in sys.argv
    lines, i, data = load_data()
    objetivo = [d for d in data if d.get('web') and not SALTAR.search(d['web']) and d.get('e') != 'Cerrado definitivamente'
                and (todo or not d.get('oh') or d.get('ohFuente') in ('web', 'ficha'))]
    print(f'{len(objetivo)} webs por revisar')
    dominio = lambda d: re.sub(r'^https?://(www\.)?|[/?#].*$', '', d.get('web') or '').lower()
    veces = collections.Counter(dominio(d) for d in data if d.get('web'))
    for d in objetivo:   # el texto libre, solo sin horario o si ya salió de la web, y nunca en webs de varios locales
        d['_texto'] = (not d.get('oh') or d.get('ohFuente') == 'web') and veces[dominio(d)] == 1
    nuevos = cambiados = fallos = quitados = 0
    hoy = datetime.date.today().isoformat()
    with concurrent.futures.ThreadPoolExecutor(12) as ex:
        for d, oh, err in ex.map(procesar, objetivo):
            if err:
                fallos += 1
                continue
            if not oh:
                if d.get('ohFuente') == 'web':  # la web ya no da un horario fiable: se quita el que pusimos
                    for k in ('oh', 'ohFuente', 'ohFecha', 'hours'):
                        d.pop(k, None)
                    quitados += 1
                continue
            if not d.get('oh'):
                nuevos += 1
            elif d['oh'] != oh:
                cambiados += 1
            else:
                d['ohFecha'] = hoy
                continue
            print(f'  {d["n"]}: {oh}   ← {d.get("oh") or "sin horario"} · {d["web"][:80]}')
            d['oh'] = oh
            d['ohFuente'] = 'web'
            d['ohFecha'] = hoy
            d.pop('hours', None)
    for d in objetivo:
        d.pop('_texto', None)
    if '--ver' in sys.argv:
        print(f'{nuevos} nuevos · {cambiados} cambiados · {quitados} se quitarían · {fallos} sin respuesta (no se ha guardado nada)')
        return
    lines[i] = 'const DATA = ' + json.dumps(data, ensure_ascii=False) + ';'
    (ROOT / 'index.html').write_text('\n'.join(lines), encoding='utf-8')
    total = sum(1 for d in data if d.get('oh'))
    print(f'{nuevos} horarios nuevos desde la web · {cambiados} actualizados · {quitados} quitados · {fallos} webs sin respuesta · {total} sitios con horario')


if __name__ == '__main__':
    main()
