"""Horario escrito en texto normal en la web oficial («De martes a jueves de 13:00 a 16:00…»).

Lee solo lo que no deja dudas: seis o siete días de la semana seguidos, con horas completas, y un único
horario en toda la página. Ante cocina/barra/terraza por separado, varios locales o datos a medias, nada.
Devuelve {0..6: [(abre, cierra)]} o None.
"""
import html, re, unicodedata

_D = {'lunes': 0, 'martes': 1, 'miercoles': 2, 'jueves': 3, 'viernes': 4, 'sabados': 5, 'sabado': 5, 'domingos': 6, 'domingo': 6,
      'monday': 0, 'tuesday': 1, 'wednesday': 2, 'thursday': 3, 'friday': 4, 'saturday': 5, 'sunday': 6,
      'lun': 0, 'mar': 1, 'mie': 2, 'jue': 3, 'vie': 4, 'sab': 5, 'dom': 6, 'mon': 0, 'tue': 1, 'wed': 2, 'thu': 3, 'fri': 4, 'sat': 5, 'sun': 6}
_L = {'l': 0, 'm': 1, 'x': 2, 'j': 3, 'v': 4, 's': 5, 'd': 6}
_N = '(?:' + '|'.join(sorted(_D, key=len, reverse=True)) + r')\b\.?'
_A = r'\s*(?:-|a|al|to|hasta)\s*(?:el\s+)?'
_Y = r'\s*(?:,|y|e|&|and|/)\s*'
_U = rf'(?:{_N}(?:{_A}{_N})?)'
DIA = rf'(?P<dia>\b{_U}(?:{_Y}{_U})*(?:{_Y}(?:festivos|visperas(?: de festivos?)?))*|\b[lmxjvsd]\s?-\s?[lmxjvsd]\b|\btodos los dias(?: de la semana)?\b|\bevery ?day\b|\b(?:open )?daily\b)'
_H = r'(\d{1,2})(?:[:.h](\d{2}))?\s*(am|pm|a\.m\.?|p\.m\.?)?\s*(?:h(?:oras|rs|s)?\b\.?)?'
HORA = rf'(?P<hora>(?<![\d:.,+/]){_H}\s*(?:-|a|to|hasta)\s*(?:las\s+)?{_H}(?![\d:/€]))'
CERRADO = r'(?P<cerrado>\b(?:cerrados?|closed|descanso)\b)'
TOK = re.compile('|'.join((DIA, HORA, CERRADO)))
OTRO = re.compile(r'cocina|kitchen|brunch|desayuno|breakfast|delivery|domicilio|take ?away|recoger|telefon|atencion|oficina|barra|terraza|parking|recepcion|check|happy|menu|navidad|verano|agosto|invierno|temporada|cierre|close\b|ultim|last|piscina|spa\b|€|gratis|evento|concierto|clase')
VARIOS = re.compile(r'nuestros (?:locales|restaurantes)|elige (?:tu|un) (?:local|restaurante)|todos los (?:locales|restaurantes)|our (?:locations|restaurants)|encuentra tu (?:local|restaurante)')


def visible(pagina):
    t = re.sub(r'(?is)<!--.*?-->|<(script|style|noscript|svg|template)\b.*?</\1>', ' ', pagina)
    t = html.unescape(re.sub(r'(?s)<[^>]+>', ' ', t))
    t = ''.join(c for c in unicodedata.normalize('NFD', t) if not unicodedata.combining(c))
    t = re.sub('[\u2010-\u2015\u2212~]', '-', t).lower()
    return re.sub(r'\s+', ' ', t)


def _dias(t):
    t = t.replace('.', '')
    if re.search(r'todos los dias|daily|every ?day', t):
        return list(range(7))
    m = re.fullmatch(r'([lmxjvsd])\s?-\s?([lmxjvsd])', t)
    if m:
        a, b = _L[m[1]], _L[m[2]]
        return [(a + k) % 7 for k in range((b - a) % 7 + 1)]
    out = []
    for m in re.finditer(rf'({_N})(?:{_A}({_N}))?', t):
        a = _D[m[1]]; b = _D[m[2]] if m[2] else a
        out += [(a + k) % 7 for k in range((b - a) % 7 + 1)]
    return out


def _hora(h, m, ap):
    h, m = int(h), int(m or 0)
    if ap:
        if h > 12: return None
        h = h % 12 + (12 if ap[0] == 'p' else 0)
    return None if h > 24 or m > 59 else h * 60 + m


def _franja(txt):
    m = re.fullmatch(HORA, txt)
    g = m.groups()[1:]
    if not (g[1] or g[4] or g[2] or g[5] or re.search(r'\d\s*h', txt)):
        return None   # «10-12» puede ser cualquier cosa
    a, c = _hora(*g[:3]), _hora(*g[3:])
    if a is None or c is None: return None
    a %= 1440; c = c if c == 1440 else c % 1440
    dur = (c - a) % 1440
    if a < 6 * 60 or not 60 <= dur <= 18 * 60: return None
    f = lambda x: f'{x // 60:02d}:{x % 60:02d}'
    return f(a), '24:00' if c in (0, 1440) else f(c)


def _grupo(toks):
    """Tokens seguidos → horario por día; None si algo no cuadra."""
    sem, dd, lleno = {}, None, True
    for tipo, txt in toks:
        if tipo == 'dia':
            if not lleno and dd: return None
            dd, lleno = _dias(txt), False
            if any(d in sem for d in dd): return None
        else:
            if not dd: return None
            v = [] if tipo == 'cerrado' else _franja(txt)
            if v is None: return None
            for d in dd:
                if not v:
                    if sem.get(d): return None
                    sem[d] = []
                else:
                    if d in sem and (not sem[d] or v[0] < sem[d][-1][1]): return None
                    sem.setdefault(d, []).append(v)
            lleno = True
    return sem if lleno else None


def horarios(pagina):
    """Lista de horarios distintos encontrados; None dentro de la lista = había uno dudoso."""
    t = visible(pagina)
    if VARIOS.search(t): return [None]
    grupos, act, fin = [], [], None
    for m in TOK.finditer(t):
        hueco = t[fin:m.start()] if fin is not None else ''
        if fin is None or len(hueco) > 28:
            act = []; grupos.append([t[max(0, m.start() - 45):m.start()], act])
        elif OTRO.search(hueco):
            act.append(('mal', ''))
        act.append((m.lastgroup if m.lastgroup in ('dia', 'hora', 'cerrado') else next(k for k in ('dia', 'hora', 'cerrado') if m.group(k)), m[0].strip()))
        fin = m.end()
    out = []
    for antes, g in grupos:
        dias = {d for k, x in g if k == 'dia' for d in _dias(x)}
        if len(dias) < 4 or not any(k == 'hora' for k, _ in g): continue
        sem = None if OTRO.search(antes) or any(k == 'mal' for k, _ in g) else _grupo(g)
        if sem is not None and (len(sem) < 6 or not sum(map(bool, sem.values())) >= 3): sem = None
        if sem not in out: out.append(sem)
    return out


def enlaces(pagina, base):
    """Páginas de la misma web donde suele estar el horario."""
    from urllib.parse import urljoin, urlsplit
    host = urlsplit(base).netloc.replace('www.', ''); out = []
    for h, x in re.findall(r'(?is)<a\b[^>]*href=["\']([^"\'#]+)[^>]*>(.*?)</a>', pagina):
        if re.search(r'horario|contact|reserv|ubicacion|localizacion|donde-?estamos|visit|hours|encuentranos', (h + ' ' + visible(x)), re.I):
            try: u = urljoin(base, html.unescape(h).strip()); p = urlsplit(u)
            except ValueError: continue
            if p.scheme in ('http', 'https') and p.netloc.replace('www.', '') == host and u != base and u not in out and not re.search(r'\.(pdf|jpe?g|png)$', p.path, re.I): out.append(u)
    return out[:4]


if __name__ == '__main__':   # comprobaciones
    T = [('<p>Horario</p><p>De martes a jueves de 13:00 a 16:00 y de 20:00 a 23:30</p><p>Viernes y sábado: 13:00 – 02:00h</p><p>Domingo 13:00-17:00</p><p>Lunes cerrado</p>', 7),
         ('Lunes a domingo: 12:00 - 00:00', 7), ('L-V 9:00-18:00 S-D 10:00-20:00', 7), ('Martes a domingo 13:00 a 16:00', 6),
         ('Monday - Thursday 1pm - 12am Friday to Sunday 1:00 pm - 2:00 am', 7), ('Todos los días de 13h a 24h', 7),
         ('Lunes a viernes 9:00 a 14:00', None), ('Horario de cocina: lunes a domingo 13:00-16:00', None), ('Atención telefónica de lunes a domingo 10:00-20:00', None),
         ('Todos los días 13-16', None), ('Nuestros locales Lunes a domingo 13:00-16:00', None), ('Lunes a domingo 13:00-cierre', None),
         ('Lunes a jueves 13:00-16:00 cocina 20:00-23:00 viernes a domingo 13:00-23:00', None), ('Lunes a domingo 13:00-16:00 lunes 20:00-23:00', None)]
    for t, n in T:
        r = horarios(t); v = r[0] if len(r) == 1 else None
        assert (len(v) if v else None) == n, (t, r)
        print('ok', v)
