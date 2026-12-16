"""Galería de fotos reales de cada sitio, sacadas de SU PROPIA web oficial.

Para cada sitio con web (no redes sociales) lee la portada y reúne las imágenes grandes que publica
el propio local: la imagen de vista previa (og:image), las del JSON-LD y las <img> de la página.
Descarta logos, iconos, banderas, medios de pago, imágenes pequeñas o muy alargadas y duplicados.
Guarda hasta 6 por sitio en fotos.json ({"nombre": {"f": [urls], "w": web, "d": fecha}}).
La app las enseña al pulsar la foto, con el enlace a la web de origen y a Google Maps para ver más.
Sin Google, sin claves, sin coste. Requiere Pillow (pip install pillow).
"""
import json, re, sys, io, html, datetime, pathlib, urllib.request, urllib.parse, concurrent.futures
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ubicar import load_data  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SALIDA = ROOT / 'fotos.json'
UA = 'Mozilla/5.0 (compatible; MeRentaMazoBot/1.0; +https://merentamazo.com)'
SOCIAL = re.compile(r'instagram\.com|facebook\.com|fb\.com|tiktok\.com|linktr\.ee|google\.|goo\.gl|privateaser|thefork|eltenedor|tripadvisor|wa\.me|whatsapp|wixsite\.com/?$', re.I)
MALA = re.compile(r'logo|favicon|icon|sprite|placeholder|default|avatar|flag|bandera|payment|visa|mastercard|paypal|badge|sello|award-?logo|'
                  r'tripadvisor|google|whatsapp|instagram|facebook|tiktok|twitter|youtube|loader|spinner|pixel|blank|transparent|qr|'
                  r'mapa|map[-_]|captcha|cookie|arrow|flecha|boton|button|bg-pattern|pattern|texture', re.I)
MAX_FOTOS, MAX_CAND = 6, 16


def bajar(url, limite, html_only=False, timeout=15):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html,image/*,*/*', 'Accept-Language': 'es-ES,es;q=0.9'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        ct = r.headers.get('Content-Type') or ''
        if html_only and 'html' not in ct:
            return None, ct
        return r.read(limite), ct


def mejor_de_srcset(srcset):
    mejor, ancho = None, -1
    for parte in srcset.split(','):
        p = parte.strip().split()
        if not p:
            continue
        w = 0
        if len(p) > 1 and p[1].endswith('w'):
            try:
                w = int(p[1][:-1])
            except ValueError:
                w = 0
        if w >= ancho:
            mejor, ancho = p[0], w
    return mejor


def candidatas(pagina, base):
    out = []
    def add(u):
        if not u:
            return
        u = html.unescape(u.strip().strip('"\''))
        if u.startswith('data:'):
            return
        u = urllib.parse.urljoin(base, u)
        if not u.startswith('https://'):
            return
        ruta = urllib.parse.urlparse(u).path.lower()
        if ruta.endswith(('.svg', '.gif', '.ico')) or MALA.search(ruta):
            return
        if u not in out:
            out.append(u)
    for m in re.finditer(r'<meta[^>]+(?:property|name)=["\'](?:og:image(?::secure_url)?|twitter:image)["\'][^>]*>', pagina, re.I):
        c = re.search(r'content=["\']([^"\']+)', m.group(0), re.I)
        if c:
            add(c.group(1))
    for bloque in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', pagina, re.S | re.I):
        for u in re.findall(r'"image"\s*:\s*(?:\[\s*)?"([^"]+)"', bloque):
            add(u)
    for tag in re.findall(r'<img\b[^>]*>', pagina, re.I):
        if re.search(r'\b(?:width|height)=["\']?([1-9]\d?)["\'\s>]', tag):  # declarada de menos de 100 px
            continue
        src = None
        ss = re.search(r'\b(?:data-srcset|srcset)=["\']([^"\']+)', tag, re.I)
        if ss:
            src = mejor_de_srcset(ss.group(1))
        if not src:
            s = re.search(r'\b(?:data-lazy-src|data-src|data-original|src)=["\']([^"\']+)', tag, re.I)
            src = s.group(1) if s else None
        alt = re.search(r'\balt=["\']([^"\']*)', tag, re.I)
        if alt and MALA.search(alt.group(1)):
            continue
        add(src)
    for u in re.findall(r'background-image\s*:\s*url\(([^)]+)\)', pagina, re.I):
        add(u)
    return out[:MAX_CAND]


def huella(im):
    g = im.convert('L').resize((8, 8))
    px = list(g.getdata())
    media = sum(px) / 64
    return sum(1 << i for i, p in enumerate(px) if p > media)


def valida(url):
    try:
        datos, ct = bajar(url, 4_000_000, timeout=12)
        if ct and not ct.startswith('image'):
            return None
        im = Image.open(io.BytesIO(datos))
        im.load()
        w, h = im.size
        if w < 640 or h < 360 or not (0.55 <= w / h <= 2.4):
            return None
        if im.mode in ('RGBA', 'LA', 'P'):  # PNG con transparencia: casi siempre logos o gráficos
            rgba = im.convert('RGBA')
            alfa = rgba.getchannel('A').getextrema()
            if alfa[0] < 250:
                return None
        rgb = im.convert('RGB').resize((32, 32))
        colores = len(set(rgb.getdata()))
        if colores < 120:  # imágenes planas: textos, carteles, gráficos
            return None
        return huella(im)
    except Exception:
        return None


def galeria(d):
    web = d['web'] if d['web'].startswith('http') else 'https://' + d['web']
    try:
        datos, _ = bajar(web, 1_500_000, html_only=True)
        if not datos:
            return d, None
        pagina = datos.decode('utf-8', 'replace')
    except Exception:
        return d, None
    fotos, huellas = [], []
    for u in candidatas(pagina, web):
        hu = valida(u)
        if hu is None:
            continue
        if any(bin(hu ^ x).count('1') <= 6 for x in huellas):
            continue  # la misma foto en otro tamaño
        fotos.append(u)
        huellas.append(hu)
        if len(fotos) >= MAX_FOTOS:
            break
    return d, fotos


def main():
    _, _, data = load_data()
    previo = json.loads(SALIDA.read_text(encoding='utf-8')) if SALIDA.exists() else {}
    vivos = [d for d in data if d.get('web') and not SOCIAL.search(d['web']) and not d.get('webCaida')
             and d.get('e') != 'Cerrado definitivamente']
    hoy = datetime.date.today().isoformat()
    salida, con = {}, 0
    with concurrent.futures.ThreadPoolExecutor(10) as ex:
        for d, fotos in ex.map(galeria, vivos):
            if fotos:
                salida[d['n']] = {'f': fotos, 'w': d['web'], 'd': hoy}
                con += 1
            elif d['n'] in previo and fotos is None:
                salida[d['n']] = previo[d['n']]  # la web no respondió hoy: se conserva lo anterior
    SALIDA.write_text(json.dumps(salida, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    total = sum(len(v['f']) for v in salida.values())
    print(f'{len(vivos)} webs revisadas · {con} sitios con galería · {total} fotos · {len(salida)} sitios en fotos.json')


if __name__ == '__main__':
    main()
