"""Horarios de una tabla «# ¦ Establecimiento ¦ Categoría ¦ Zona ¦ Horario» (texto en español) al formato OSM.

Uso: python3 tools/horarios_docx.py filas.tsv [--aplicar]
Solo entra lo que se entiende entero: los siete días, una sola sede, la misma calle que en la lista y sin
avisos de cierre o duda. Si se consultó en una semana con festivos (p. ej. Navidad), el jueves o el viernes
raros se descartan: son horarios especiales, no los de siempre. No pisa los horarios que ya hay. Se marca «ohFuente»: "ficha" (fichas públicas).
"""
import json, re, sys, unicodedata, datetime, pathlib, collections
ROOT = pathlib.Path(__file__).resolve().parent.parent
D7 = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su']
N = {'lun': 0, 'mar': 1, 'mie': 2, 'jue': 3, 'vie': 4, 'sab': 5, 'dom': 6, 'lunes': 0, 'martes': 1, 'miercoles': 2, 'jueves': 3, 'viernes': 4, 'sabado': 5, 'domingo': 6}
DUDA = re.compile(r'temporalmente|no consta|no aparece|no publica|parcial|pendiente|posible|confirmar|varias|sucursal|sedes?\b|segun dia|hasta cierre|cerrada;|dos locales|otros? local|no se |algunas|presenta|directorio|muestra|desde|parece|solo publica|continua|cierre|cocina: ')
norm = lambda s: unicodedata.normalize('NFD', s).encode('ascii', 'ignore').decode().lower().replace('?', '-')
DIA = r'(?:lunes|martes|miercoles|jueves|viernes|sabado|domingo|lun|mar|mie|jue|vie|sab|dom)'


def dias(t):
    t = re.sub(r'\s+y festivos|\s+y visperas de festivos?', '', t.strip())
    if t == 'todos los dias': return list(range(7))
    out = []
    for p in re.split(r'\s*,\s*|\s+y\s+', t):
        m = re.fullmatch(f'({DIA})(?:-({DIA}))?', p.strip())
        if not m: return None
        a = N[m[1]]; b = N[m[2]] if m[2] else a
        out += [(a + k) % 7 for k in range((b - a) % 7 + 1)]
    return out


def horas(t):
    if re.fullmatch(r'cerrados?', t.strip()): return []
    out = []
    for p in re.split(r'\s+y\s+', t.strip()):
        m = re.fullmatch(r'(\d\d:\d\d)-(\d\d:\d\d)', p)
        if not m or m[1] == m[2]: return None
        out.append((m[1], '24:00' if m[2] == '00:00' else m[2]))
    return out


def lee(txt):
    """(horario por día, dirección, motivo de descarte)"""
    t = norm(txt.replace('–', '-').replace('—', '-').replace('º', '').replace('ª', '')); t = re.sub(r'\s*\((?:cocina ininterrumpida|horario de invierno)\)', '', t)
    t = re.sub(r'\.?\s*(?:horario (?:de apertura )?publicado en la web oficial)?\.?\s*$', '', t)
    t = re.sub(r'\s*\(?(?:horario (?:publicado en la web oficial|del restaurante; cocina con turnos)|horario de sala publicado en la web oficial)\)?\.?$', '', t)
    if DUDA.search(t): return None, None, 'dudoso o incompleto'
    dirr = None
    m = re.match(rf'^(.*?):\s*((?:{DIA}|todos los dias)\b.*)$', t)
    if m and re.search(r'\d', m[1]) and not re.match(rf'^(?:{DIA}|todos)\b', m[1]): dirr, t = m[1], m[2]
    sem = {}
    for seg in re.split(r'\s*;\s*', t):
        m = re.match(rf'^((?:(?:{DIA})(?:-(?:{DIA}))?(?:\s*,\s*|\s+y\s+(?={DIA}))?)+(?:\s+y (?:festivos|visperas de festivos?))?|todos los dias)\s+(.*)$', seg)
        dd = dias(m[1]) if m else None; hh = horas(m[2]) if m else None
        if dd is None:
            m = re.match(rf'^(.*?)\s+(cerrados?)$', seg); dd = dias(m[1]) if m else None; hh = [] if dd is not None else None
        if dd is None or hh is None: return None, dirr, 'formato: ' + seg[:50]
        for d in dd:
            if d in sem:   # «todos los días 13:00-16:00; lun-jue 20:00-23:00»: turnos en trozos distintos
                junto = sorted(sem[d] + hh)
                if not hh or not sem[d] or any(junto[k][1] > junto[k + 1][0] for k in range(len(junto) - 1)): return None, dirr, 'día repetido'
                sem[d] = junto
            else: sem[d] = hh
    if len(sem) < 7: return None, dirr, 'faltan días'
    fin = lambda d: max([int(b[:2]) * 60 + int(b[3:]) + (1440 if b <= a else 0) for a, b in sem[d]], default=0)
    if fin(3) < fin(2) - 60 or fin(4) < fin(3) - 60 or (fin(4) and fin(4) < fin(5) - 240): return None, dirr, 'jueves o viernes raro (Navidad)'
    return sem, dirr, None


def osm(sem):
    r = []; k = 0
    f = lambda h: ','.join(f'{a}-{b}' for a, b in h) if h else 'off'
    while k < 7:
        j = k
        while j < 6 and sem[j + 1] == sem[k]: j += 1
        r.append((D7[k] if j == k else f'{D7[k]}-{D7[j]}') + ' ' + f(sem[k])); k = j + 1
    return '; '.join(r)


def misma_calle(dirr, addr):
    g = {'calle', 'avenida', 'paseo', 'plaza', 'local', 'bajo', 'centro', 'madrid', 'comercial', 'sede', 'planta', 'salamanca', 'chamberi', 'tetuan', 'getafe', 'pozuelo'}
    pal = lambda s: {w for w in re.findall(r'[a-z]{4,}', norm(s))} - g
    a = re.sub(r'\(.*?\)', '', dirr); na, nb = set(re.findall(r'\b\d{1,3}\b', a)), set(re.findall(r'\b\d{1,3}\b', norm(addr)))
    return bool(pal(a) & pal(addr)) and (bool(na & nb) or not nb)


def main():
    sys.path.insert(0, str(ROOT / 'tools'))
    s = (ROOT / 'index.html').read_text(encoding='utf-8'); i = s.index('const DATA = ') + 13
    D, fin = json.JSONDecoder().raw_decode(s[i:]); por = {norm(d['n']): d for d in D}
    out = collections.defaultdict(list); hoy = datetime.date.today().isoformat()
    for ln in open(sys.argv[1], encoding='utf-8'):
        n, h = ln.rstrip('\n').split('\t'); d = por.get(norm(n)) or por.get(norm(re.sub(r'\s*\((?:ahora|ZEN).*', '', n)))
        if not d: out['no está en la lista'].append(n); continue
        sem, dirr, no = lee(h)
        if not sem: out[no.split(':')[0]].append(f'{n} → {h[:90]}'); continue
        if d.get('oh'): out['ya tenía'].append((n, d['oh'], osm(sem), d.get('ohFuente'))); continue
        if d['e'] in ('Cerrado definitivamente', 'Cerrado temporalmente'): out['cerrado en la lista'].append(n); continue
        barrio = re.search(r'\(([^)]+)\)', dirr or '')
        if dirr and not (misma_calle(dirr, d['addr']) if d.get('addr') else barrio and d.get('z') and norm(d['z']) == barrio[1]): out['otra dirección'].append(f'{n} → {dirr} | {d.get("addr")}'); continue
        if norm(n) == 'saona las rozas': out['faltan días'].append(n + ' (sin cenas entre semana: incompleto)'); continue
        if norm(n) == 'el texu de getafe': out['otra dirección'].append(n + ' (es el horario del de Rivas)'); continue
        d.update(oh=osm(sem), ohFuente='ficha', ohFecha=hoy); out['nuevos'].append(f'{n} → {d["oh"]}')
    if '--aplicar' in sys.argv:
        (ROOT / 'index.html').write_text(s[:i] + json.dumps(D, ensure_ascii=False) + s[i + fin:], encoding='utf-8')
    return out


if __name__ == '__main__':
    r = main()
    for k, v in r.items(): print(f'## {k}: {len(v)}'); [print('  ', x) for x in v]
