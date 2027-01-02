import os, sys, json, re, time, html, hashlib, unicodedata, datetime
from urllib.parse import urlparse, parse_qs
import requests
import feedparser
import trafilatura
from PIL import Image, ImageDraw, ImageFont, ImageOps
import redes
try:
    import imagenia
except Exception as ex:
    print('No se pudo cargar imagenia.py:', ex)
    imagenia = None
try:
    import redaccion
except Exception as ex:
    print('No se pudo cargar redaccion.py:', ex)
    redaccion = None
import manual
try:
    import redaccion
except Exception as ex:
    print('No se pudo cargar redaccion.py:', ex)
    redaccion = None
ESTADO = 'state.json'
CHAT = os.environ.get('TELEGRAM_CHAT_ID', '')
TG = 'https://api.telegram.org/bot' + os.environ.get('TELEGRAM_TOKEN', '')
MODELO = os.environ.get('GROQ_MODEL') or 'openai/gpt-oss-120b'
FRANJAS = {
    'manana': {'palpala': 5, 'jujuy': 5},
    'tarde': {'palpala': 5, 'jujuy': 0},
    'noche': {'palpala': 5, 'jujuy': 0},
}
HORA_TARDE = 12
HORA_NOCHE = 17
LIMITES_FUENTE = {'palpala': 5, 'jujuy': 5}
UMBRAL_PARECIDO = 0.55
DIAS_CONSERVAR = 180
LEMA = 'La actualidad en la palma de tu mano'
WHATSAPP = False
NL = chr(10)
USO_FONDOS = {}
PARASITAS = set('de la el los las un una unos unas y e o u en a al del por con para que se su sus lo le les es son fue ser sera ya mas como sobre entre este esta estos estas ese esa hay tras desde hasta sin muy'.split())

DUENO, REPO = os.environ.get('GITHUB_REPOSITORY', 'usuario/repo').split('/')
SITIO = 'https://' + DUENO + '.github.io'
if REPO.lower() != DUENO.lower() + '.github.io':
    SITIO += '/' + REPO

SECCIONES = ['sociedad', 'politica', 'policiales', 'deportes', 'cultura', 'economia']
NOMBRES = {
    'sociedad': 'Sociedad', 'politica': 'Política', 'policiales': 'Policiales',
    'deportes': 'Deportes', 'cultura': 'Cultura', 'economia': 'Economía',
    'resumen': 'Resumen del día',
}
COLORES = {
    'sociedad': '#0F2A43', 'politica': '#3B1F5C', 'policiales': '#6E1423',
    'deportes': '#0B5D3B', 'cultura': '#7A4A0A', 'economia': '#1B4F72',
    'resumen': '#0F2A43',
}
DIAS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto',
         'septiembre', 'octubre', 'noviembre', 'diciembre']
ROJO = '#D7263D'
INTENSIDAD = 0.62
FUENTES = [
    '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
]

REGLA_PALPALA = '- El cuerpo tiene de 3 a 5 párrafos cortos, separados por una línea en blanco.'
REGLA_JUJUY = ('- Es una noticia de Jujuy que no menciona a Palpalá: escribí una nota breve, de 2 a 3 párrafos cortos '
               'separados por una línea en blanco. Aclará en el primer párrafo en qué lugar de Jujuy ocurre. '
               'No la presentes como noticia de Palpalá.')

PROMPT = '''Sos redactor de La Mancha Digital, un diario digital de Palpalá, Jujuy, Argentina.
Escribí una nota con tus propias palabras a partir de los datos de abajo.

REGLAS:
- Usá solo hechos que estén en los datos. No inventes nombres, cifras, cargos ni citas.
- No copies frases ni la estructura de la fuente. Redactá con tus palabras y mencioná la fuente (según ...).
- Tono claro, cercano y neutral, en español rioplatense, sin sensacionalismo.
- Si es un hecho policial: no identifiques a menores ni a víctimas, y usá presunto o según la policía. Nunca afirmes culpabilidad.
- Si algo es dudoso o falta un dato clave, anotalo en verificar.
- El titulo tiene como máximo 90 caracteres. La bajada es una sola - El titulo tiene como máximo 90 caracteres y menciona el lugar (Palpalá, Jujuy u otra localidad) dentro de los primeros 60 caracteres. Si la nota es de servicio (cortes, obras, clima, tránsito, trámites, eventos) y afecta a la gente hoy o en los próximos días, escribilo con tono de utilidad y urgencia real, por ejemplo: Atención vecinos de Palpalá: dónde se trasladan las paradas desde hoy. Nunca inventes urgencia ni exageres. Si no hay nada urgente, usá un titulo claro y concreto.
- El titulo nombra el tema concreto de la nota: el objeto, el servicio o la actividad principal (por ejemplo colectivo, bache, feria, vacunación, corte de luz), y no frases genéricas. En Deportes incluí siempre el deporte o la actividad (por ejemplo fútbol, básquet, vóley, running, ciclismo, hockey, rugby, pelota paleta, natación, box), salvo que ya sea obvio por el nombre del club o de la competencia.
- La bajada es una sola oración.
- copy_facebook: 2 o 3 oraciones que resuman la nota. Sin inventar datos y con 2 emojis como máximo.
- gancho: un titular corto y atractivo para Facebook, de máximo 90 caracteres, que despierte curiosidad sin engañar, exagerar ni inventar datos. Sin mayúsculas sostenidas y con un signo de exclamación como máximo.
- copy_instagram: 2 a 4 líneas cortas, con un par de emojis y sin enlaces.
- hashtags: de 5 a 8, cada uno empieza con # (por ejemplo #Palpalá #Jujuy #LaManchaDigital).
{regla_cuerpo}

DATOS:
Título: {titulo}
Fuente: {fuente}
Texto: {texto}

Respondé SOLO con un JSON con estas claves: titulo, bajada, cuerpo, seccion, copy_facebook, copy_instagram, hashtags (lista), verificar (lista de textos).
La clave seccion debe ser exactamente una de estas: sociedad, politica, policiales, deportes, cultura, economia.
'''


def cargar():
    if os.path.exists(ESTADO):
        with open(ESTADO, encoding='utf-8') as f:
            return json.load(f)
    return {'vistos': [], 'pendientes': {}, 'offset': 0}


def guardar(e):
    e['vistos'] = e['vistos'][-2000:]
    e['titulos'] = e.get('titulos', [])[-400:]
    with open(ESTADO, 'w', encoding='utf-8') as f:
        json.dump(e, f, ensure_ascii=False, indent=1)


def limpiar(t):
    return html.unescape(re.sub(r'<[^>]+>', '', t or '')).strip()


def link_real(link):
    q = parse_qs(urlparse(link).query)
    return q['url'][0] if 'url' in q else link


def slug(t):
    t = unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode()
    t = re.sub(r'[^a-zA-Z0-9]+', '-', t).strip('-').lower()
    return t[:60].strip('-') or 'nota'


def alcance_de(texto):
    t = texto.lower()
    if 'palpal' in t:
        return 'palpala'
    if 'jujuy' in t or 'jujeñ' in t:
        return 'jujuy'
    return ''


def tokens(titulo):
    t = unicodedata.normalize('NFKD', titulo.lower()).encode('ascii', 'ignore').decode()
    palabras = re.findall(r'[a-z0-9]+', t)
    return set(p for p in palabras if len(p) > 2 and p not in PARASITAS)


def parecidos(a, b):
    comunes = len(a & b)
    if comunes < 3:
        return False
    return comunes / len(a | b) >= UMBRAL_PARECIDO


def dominio(link):
    return urlparse(link).netloc.lower().replace('www.', '')


def clave_url(link):
    p = urlparse(link)
    return (p.netloc.lower().replace('www.', '') + p.path).rstrip('/')


def franja_actual():
    zona = datetime.timezone(datetime.timedelta(hours=-3))
    hora = datetime.datetime.now(zona).hour
    if hora < HORA_TARDE:
        return 'manana'
    if hora < HORA_NOCHE:
        return 'tarde'
    return 'noche'


def leer_fuentes(e):
    vistos = set(e['vistos'])
    previos = [set(s.split()) for s in e.get('titulos', [])]
    candidatos = []
    with open('fuentes.txt', encoding='utf-8') as f:
        urls = [l.strip() for l in f if l.strip() and not l.startswith('#')]
    for url in urls:
        cuenta = {'palpala': 0, 'jujuy': 0}
        for ent in feedparser.parse(url).entries:
            titulo = limpiar(ent.get('title'))
            resumen_txt = limpiar(ent.get('summary'))
            alc = alcance_de(titulo + ' ' + resumen_txt)
            if not alc:
                continue
            link = link_real(ent.get('link', ''))
            clave = clave_url(link)
            ident = ent.get('id') or link
            if ident in vistos or 'url:' + clave in vistos:
                continue
            tk = tokens(titulo)
            if any(parecidos(tk, p) for p in previos):
                continue
            if cuenta[alc] >= LIMITES_FUENTE[alc]:
                continue
            cuenta[alc] += 1
            candidatos.append({
                'id': ident,
                'titulo': titulo,
                'resumen': resumen_txt,
                'link': link,
                'alcance': alc,
                'clave': clave,
                'tokens': tk,
            })
    grupos = []
    for it in candidatos:
        for g in grupos:
            if it['clave'] == g[0]['clave'] or parecidos(it['tokens'], g[0]['tokens']):
                g.append(it)
                break
        else:
            grupos.append([it])
    elegidos = []
    for g in grupos:
        rep = max(g, key=lambda x: len(x['resumen']))
        rep['medios'] = len(set(dominio(x['link']) for x in g))
        elegidos.append(rep)
    elegidos.sort(key=lambda x: (0 if x['alcance'] == 'palpala' else 1, -x['medios']))
    print('Candidatas nuevas:', len(candidatos), '| historias distintas:', len(elegidos))
    return elegidos


def texto_fuente(it):
    try:
        bruto = trafilatura.fetch_url(it['link'])
        t = trafilatura.extract(bruto) if bruto else None
        if t:
            return t[:5000]
    except Exception as ex:
        print('No se pudo leer la nota original:', ex)
    return it['resumen']


def redactar(it):
    regla = REGLA_PALPALA if it['alcance'] == 'palpala' else REGLA_JUJUY
    prompt = PROMPT.format(titulo=it['titulo'], fuente=it['link'], texto=texto_fuente(it), regla_cuerpo=regla)
    datos = {
        'model': MODELO,
        'messages': [{'role': 'user', 'content': prompt}],
        'response_format': {'type': 'json_object'},
    }
    cab = {'Authorization': 'Bearer ' + os.environ['GROQ_API_KEY']}
    for intento in range(3):
        r = requests.post('https://api.groq.com/openai/v1/chat/completions',
                          headers=cab, json=datos, timeout=90)
        if r.status_code == 429:
            time.sleep(30)
            continue
        break
    if not r.ok:
        print('Respuesta de Groq:', r.status_code, r.text[:500], '| Modelo usado:', MODELO)
    r.raise_for_status()
    return json.loads(r.json()['choices'][0]['message']['content'])


def tg(metodo, **datos):
    if not WHATSAPP and metodo == 'sendMessage' and 'canal de WhatsApp' in str(datos.get('text', '')):
        return {}
    r = requests.post(f'{TG}/{metodo}', json=datos, timeout=30)
    if not r.ok:
        print('Respuesta de Telegram:', r.status_code, r.text[:300])
    r.raise_for_status()
    return r.json()['result']


def mensaje_whatsapp(titulo, bajada, url, tipo):
    return NL.join([
        '📲 Para tu canal de WhatsApp (copiá y pegá):', '',
        tipo + ' ' + titulo, '', bajada, '',
        '👉 Leé la nota completa: ' + url,
    ])


def enviar_borrador(nid, nota, fuente, alcance='palpala', medios=1):
    ver = nota.get('verificar') or []
    if isinstance(ver, list):
        ver = '; '.join(map(str, ver))
    et = nota.get('hashtags') or []
    if isinstance(et, list):
        et = ' '.join(map(str, et))
    sec = str(nota.get('seccion', '')).lower().strip()
    donde = 'Palpalá' if alcance == 'palpala' else 'Jujuy (la nota no menciona Palpalá)'
    if medios == 1:
        cobertura = 'la publica 1 medio'
    else:
        cobertura = 'la publican ' + str(medios) + ' medios'
    texto = NL.join([
        '📰 ' + nota['titulo'], '', nota['bajada'], '', nota['cuerpo'], '',
        '📘 Facebook: ' + str(nota.get('gancho') or nota['titulo']),
        '📸 Instagram: ' + str(nota.get('copy_instagram') or nota['bajada']) + ' ' + str(et),
        '',
        '📍 Alcance: ' + donde,
        '📊 Cobertura: ' + cobertura,
        '🏷️ Sección: ' + NOMBRES.get(sec, 'Sociedad'),
        '🔗 Fuente: ' + fuente,
        '⚠️ Verificar: ' + (ver or 'nada en particular'),
    ])
    botones = [[
        {'text': '✅ Aprobar', 'callback_data': 'ok:' + nid},
        {'text': '❌ Rechazar', 'callback_data': 'no:' + nid},
    ]]
    tg('sendMessage', chat_id=CHAT, text=texto[:4000],
       disable_web_page_preview=True, reply_markup={'inline_keyboard': botones})


def fuente(tam):
    for ruta in FUENTES:
        if os.path.exists(ruta):
            return ImageFont.truetype(ruta, tam)
    return ImageFont.load_default(tam)


def fotos_de(nombre):
    carpeta = 'assets/fondos/' + nombre
    if not os.path.isdir(carpeta):
        return []
    return [carpeta + '/' + f for f in sorted(os.listdir(carpeta))
            if f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))]


def elegir_fondo(seccion, titulo):
    candidatas = fotos_de(seccion) or fotos_de('general')
    if not candidatas:
        return None, 0
    menor = min(USO_FONDOS.get(c, 0) for c in candidatas)
    libres = [c for c in candidatas if USO_FONDOS.get(c, 0) == menor]
    n = int(hashlib.md5(titulo.encode()).hexdigest(), 16) % len(libres)
    elegida = libres[n]
    vez = USO_FONDOS.get(elegida, 0)
    USO_FONDOS[elegida] = vez + 1
    return elegida, vez


def crear_placa(titulo, seccion, ruta):
    ancho, alto = 1200, 675
    color = COLORES.get(seccion, '#0F2A43')
    img = None
    fondo, vez = elegir_fondo(seccion, titulo)
    if fondo:
        try:
            foto = ImageOps.exif_transpose(Image.open(fondo)).convert('RGB')
            if vez % 2 == 1:
                foto = ImageOps.mirror(foto)
            zoom = 1 + 0.15 * (vez % 3)
            if zoom > 1:
                w, h = foto.size
                cw, ch = int(w / zoom), int(h / zoom)
                x0 = int((w - cw) * (0.3 if vez % 2 == 0 else 0.7))
                y0 = int((h - ch) * 0.5)
                foto = foto.crop((x0, y0, x0 + cw, y0 + ch))
            foto = ImageOps.fit(foto, (ancho, alto))
            img = Image.blend(foto, Image.new('RGB', (ancho, alto), color), INTENSIDAD)
        except Exception as ex:
            print('No se pudo usar el fondo:', fondo, ex)
            fondo = None
    if img is None:
        img = Image.new('RGB', (ancho, alto), color)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 28, alto], fill=ROJO)
    d.rectangle([0, alto - 100, ancho, alto], fill='#0A1B2C')
    etiqueta = NOMBRES.get(seccion, 'Sociedad').upper()
    f_et = fuente(30)
    w_et = d.textlength(etiqueta, font=f_et)
    d.rectangle([70, 55, 70 + w_et + 36, 110], fill=ROJO)
    d.text((88, 62), etiqueta, font=f_et, fill='white')
    if fondo:
        ilus = 'IMAGEN ILUSTRATIVA'
        f_ilus = fuente(20)
        d.text((ancho - 70 - d.textlength(ilus, font=f_ilus), 72), ilus,
               font=f_ilus, fill='#DDE3EA')
    f_tit = fuente(58)
    lineas, linea = [], ''
    for palabra in titulo.split():
        prueba = (linea + ' ' + palabra).strip()
        if d.textlength(prueba, font=f_tit) <= ancho - 150:
            linea = prueba
        else:
            if linea:
                lineas.append(linea)
            linea = palabra
    if linea:
        lineas.append(linea)
    if len(lineas) > 5:
        lineas = lineas[:5]
        lineas[-1] = lineas[-1] + '...'
    y = 150
    for texto in lineas:
        d.text((70, y), texto, font=f_tit, fill='white')
        y += 75
    d.text((70, alto - 68), 'LA MANCHA DIGITAL', font=fuente(34), fill='white')
    lugar = 'Palpalá, Jujuy'
    f_lugar = fuente(28)
    d.text((ancho - 70 - d.textlength(lugar, font=f_lugar), alto - 64),
           lugar, font=f_lugar, fill='#B8C4D0')
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    img.save(ruta, quality=88)


_crear_placa_clasica = crear_placa


def crear_placa(titulo, seccion, ruta):
    if imagenia and imagenia.disponible(seccion):
        try:
            imagenia.crear_placa(titulo, seccion, ruta)
            return
        except Exception as ex:
            print('La imagen con IA falló, se usa la placa clásica:', ex)
    _crear_placa_clasica(titulo, seccion, ruta)


def publicar_sitio(nota, fuente_url):
    zona = datetime.timezone(datetime.timedelta(hours=-3))
    ahora = datetime.datetime.now(zona)
    fecha = ahora.strftime('%Y-%m-%d')
    corto = slug(nota['titulo']) + '-' + hashlib.md5(fuente_url.encode()).hexdigest()[:4]
    seccion = str(nota.get('seccion', '')).lower().strip()
    if seccion not in SECCIONES:
        seccion = 'sociedad'
    imagen = ''
    try:
        ruta_img = 'assets/placas/' + fecha + '-' + corto + '.jpg'
        crear_placa(nota['titulo'], seccion, ruta_img)
        imagen = '/' + ruta_img
    except Exception as ex:
        print('No se pudo crear la imagen:', ex)
    bajada = nota['bajada'].strip()
    lineas = [
        '---',
        'layout: post',
        'title: ' + json.dumps(nota['titulo'], ensure_ascii=False),
        'bajada: ' + json.dumps(bajada, ensure_ascii=False),
        'description: ' + json.dumps(bajada, ensure_ascii=False),
        'seccion: ' + seccion,
        'seccion_nombre: ' + NOMBRES[seccion],
        'date: ' + ahora.strftime('%Y-%m-%d %H:%M:%S') + ' -0300',
    ]
    if imagen:
        lineas.append('image: ' + imagen)
    lineas += ['---', '']
    for p in nota['cuerpo'].splitlines():
        if p.strip():
            lineas += [p.strip(), '']
    lineas.append('*Fuente: [' + urlparse(fuente_url).netloc + '](' + fuente_url + ')*')
    os.makedirs('_posts', exist_ok=True)
    with open('_posts/' + fecha + '-' + corto + '.md', 'w', encoding='utf-8') as f:
        f.write(NL.join(lineas) + NL)
    return SITIO + ahora.strftime('/%Y/%m/%d/') + corto + '.html', imagen


def leer_cabecera(ruta):
    with open(ruta, encoding='utf-8') as f:
        lineas = f.read().splitlines()
    datos = {}
    if not lineas or lineas[0].strip() != '---':
        return datos
    for linea in lineas[1:]:
        if linea.strip() == '---':
            break
        if ':' not in linea:
            continue
        clave, valor = linea.split(':', 1)
        valor = valor.strip()
        if valor.startswith(chr(34)):
            try:
                valor = json.loads(valor)
            except Exception:
                pass
        datos[clave.strip()] = valor
    return datos


def limpiar_antiguas():
    zona = datetime.timezone(datetime.timedelta(hours=-3))
    limite = (datetime.datetime.now(zona) - datetime.timedelta(days=DIAS_CONSERVAR)).strftime('%Y-%m-%d')
    borradas = 0
    if os.path.isdir('_posts'):
        for nombre in sorted(os.listdir('_posts')):
            if not nombre.endswith('.md') or len(nombre) < 11:
                continue
            if not (nombre[:4].isdigit() and nombre[4] == '-' and nombre[7] == '-'):
                continue
            if nombre[:10] >= limite:
                continue
            imagen = str(leer_cabecera('_posts/' + nombre).get('image', ''))
            os.remove('_posts/' + nombre)
            if imagen.startswith('/assets/placas/') and os.path.exists(imagen[1:]):
                os.remove(imagen[1:])
            borradas += 1
    print('Notas de más de', DIAS_CONSERVAR, 'días borradas:', borradas)


def resumen(e):
    limpiar_antiguas()
    zona = datetime.timezone(datetime.timedelta(hours=-3))
    ahora = datetime.datetime.now(zona)
    fecha = ahora.strftime('%Y-%m-%d')
    destino = '_posts/' + fecha + '-resumen-del-dia.md'
    if os.path.exists(destino):
        print('El resumen de hoy ya existe.')
        return
    grupos = {}
    if os.path.isdir('_posts'):
        for nombre in sorted(os.listdir('_posts')):
            if not nombre.startswith(fecha) or not nombre.endswith('.md'):
                continue
            if 'resumen-del-dia' in nombre or 'clima-del-dia' in nombre:
                continue
            d = leer_cabecera('_posts/' + nombre)
            if not d.get('title'):
                continue
            sec = d.get('seccion', 'sociedad')
            if sec not in SECCIONES:
                sec = 'sociedad'
            url = SITIO + ahora.strftime('/%Y/%m/%d/') + nombre[11:-3] + '.html'
            grupos.setdefault(sec, []).append((d['title'], d.get('bajada', ''), url))
    total = sum(len(v) for v in grupos.values())
    if total == 0:
        print('Hoy no se publicaron notas: no se crea el resumen.')
        return
    texto_fecha = DIAS[ahora.weekday()] + ' ' + str(ahora.day) + ' de ' + MESES[ahora.month - 1]
    titulo = 'Resumen del día: noticias de Palpalá, Jujuy y Argentina (' + texto_fecha + ')'
    if total == 1:
        bajada = '1 nota del día sobre Palpalá, Jujuy y Argentina.'
    else:
        bajada = str(total) + ' notas del día sobre Palpalá, Jujuy y Argentina.'
    cuerpo = ['Estas fueron las noticias del día sobre Palpalá, Jujuy y Argentina que publicamos hoy en La Mancha Digital:', '']
    for sec in SECCIONES:
        if sec not in grupos:
            continue
        cuerpo += ['**' + NOMBRES[sec] + '**', '']
        for t, b, u in grupos[sec]:
            t = t.replace('[', '(').replace(']', ')')
            item = '- [' + t + '](' + u + ')'
            if b:
                item += ': ' + b
            cuerpo.append(item)
        cuerpo.append('')
    imagen = ''
    try:
        ruta_img = 'assets/placas/' + fecha + '-resumen-del-dia.jpg'
        crear_placa(titulo, 'resumen', ruta_img)
        imagen = '/' + ruta_img
    except Exception as ex:
        print('No se pudo crear la imagen:', ex)
    cab = [
        '---',
        'layout: post',
        'title: ' + json.dumps(titulo, ensure_ascii=False),
        'bajada: ' + json.dumps(bajada, ensure_ascii=False),
        'description: ' + json.dumps(bajada, ensure_ascii=False),
        'seccion: resumen',
        'seccion_nombre: Resumen del día',
        'date: ' + ahora.strftime('%Y-%m-%d %H:%M:%S') + ' -0300',
    ]
    if imagen:
        cab.append('image: ' + imagen)
    cab += ['---', '']
    with open(destino, 'w', encoding='utf-8') as f:
        f.write(NL.join(cab + cuerpo) + NL)
    url = SITIO + ahora.strftime('/%Y/%m/%d/') + 'resumen-del-dia.html'
    print('Resumen creado con', total, 'notas.')
    try:
        tg('sendMessage', chat_id=CHAT,
           text='📋 Resumen del día publicado. En 1 a 3 minutos estará en: ' + url)
        tg('sendMessage', chat_id=CHAT, text=mensaje_whatsapp(titulo, bajada, url, '📋'))
    except Exception as ex:
        print('No se pudo avisar por Telegram:', ex)


def descripcion_clima(c):
    if c == 0:
        return ('☀️', 'despejado')
    if c == 1:
        return ('🌤️', 'mayormente despejado')
    if c == 2:
        return ('⛅', 'parcialmente nublado')
    if c == 3:
        return ('☁️', 'nublado')
    if c in (45, 48):
        return ('🌫️', 'con niebla')
    if 51 <= c <= 57:
        return ('🌦️', 'con llovizna')
    if 61 <= c <= 67:
        return ('🌧️', 'con lluvia')
    if 71 <= c <= 77:
        return ('❄️', 'con nieve')
    if 80 <= c <= 82:
        return ('🌦️', 'con chubascos')
    if c in (85, 86):
        return ('❄️', 'con nevadas')
    if c >= 95:
        return ('⛈️', 'con tormentas')
    return ('🌡️', 'variable')


def clima(e):
    zona = datetime.timezone(datetime.timedelta(hours=-3))
    ahora = datetime.datetime.now(zona)
    r = requests.get('https://api.open-meteo.com/v1/forecast', params={
        'latitude': -24.26,
        'longitude': -65.21,
        'daily': 'weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max',
        'timezone': 'America/Argentina/Jujuy',
        'forecast_days': 1,
    }, timeout=30)
    r.raise_for_status()
    d = r.json()['daily']
    icono, texto = descripcion_clima(d['weather_code'][0])
    minima = round(d['temperature_2m_min'][0])
    maxima = round(d['temperature_2m_max'][0])
    lluvia = d['precipitation_probability_max'][0]
    texto_fecha = DIAS[ahora.weekday()] + ' ' + str(ahora.day) + ' de ' + MESES[ahora.month - 1]
    lineas = [
        icono + ' Buenos días, Palpalá. Así viene el tiempo hoy, ' + texto_fecha + ':',
        '',
        '🌡️ Mínima ' + str(minima) + '° · Máxima ' + str(maxima) + '°',
        'Cielo ' + texto,
    ]
    if lluvia is not None:
        lineas.append('☔ Probabilidad de lluvia: ' + str(lluvia) + '%')
    lineas += ['', '📰 La Mancha Digital · ' + LEMA, '👉 Pronóstico de 7 días: ' + SITIO + '/clima/']
    tg('sendMessage', chat_id=CHAT,
       text='☀️ Clima de la mañana listo. Copiá el mensaje siguiente y pegalo en tu canal de WhatsApp.')
    tg('sendMessage', chat_id=CHAT, text=NL.join(lineas), disable_web_page_preview=True)
    print('Mensaje del clima enviado.')


def buscar(e, franja=''):
    if franja not in FRANJAS:
        franja = franja_actual()
    tope_palpala = FRANJAS[franja]['palpala']
    tope_jujuy = FRANJAS[franja]['jujuy']
    print('Franja:', franja, '| topes: Palpalá', tope_palpala, '· Jujuy', tope_jujuy)
    n_palpala = 0
    n_jujuy = 0
    items = leer_fuentes(e)
    print('Modelo configurado:', MODELO)
    for it in items:
        if n_palpala >= tope_palpala and n_jujuy >= tope_jujuy:
            break
        if it['alcance'] == 'palpala' and n_palpala >= tope_palpala:
            continue
        if it['alcance'] == 'jujuy' and n_jujuy >= tope_jujuy:
            continue
        try:
            nota = redaccion.redactar(it, texto_fuente(it)) if redaccion else redactar(it)
            nid = hashlib.md5(it['id'].encode()).hexdigest()[:10]
            e['pendientes'][nid] = {'nota': nota, 'fuente': it['link']}
            enviar_borrador(nid, nota, it['link'], it['alcance'], it['medios'])
            e['vistos'].append(it['id'])
            e['vistos'].append('url:' + it['clave'])
            e.setdefault('titulos', []).append(' '.join(sorted(it['tokens'])))
            if it['alcance'] == 'palpala':
                n_palpala += 1
            else:
                n_jujuy += 1
        except Exception as ex:
            print('Error con una nota:', ex)
        time.sleep(15)
    print('Borradores enviados: Palpalá', n_palpala, '· Jujuy', n_jujuy)


def aprobar(e):
    ups = tg('getUpdates', offset=e['offset'], timeout=0, allowed_updates=['callback_query', 'message'])
    manual.mensajes(e, ups, tg, CHAT, SITIO, crear_placa)
    for u in ups:
        e['offset'] = u['update_id'] + 1
        if manual.callback(e, u, tg, CHAT, SITIO, crear_placa):
            continue
        cb = u.get('callback_query')
        if not cb or str(cb['from']['id']) != CHAT:
            continue
        try:
            tg('answerCallbackQuery', callback_query_id=cb['id'])
        except Exception:
            pass
        accion, nid = cb['data'].split(':', 1)
        item = e['pendientes'].get(nid)
        if not item:
            tg('sendMessage', chat_id=CHAT, text='Esa nota ya fue procesada.')
            continue
        if accion == 'no':
            del e['pendientes'][nid]
            tg('sendMessage', chat_id=CHAT, text='Nota descartada.')
            continue
        nota = item['nota']
        try:
            url, imagen = publicar_sitio(nota, item['fuente'])
            del e['pendientes'][nid]
            etiquetas = nota.get('hashtags')
            e.setdefault('cola_redes', []).append({
                'titulo': nota['titulo'],
                'url': url,
                'imagen': imagen,
                'copy_facebook': str(nota.get('copy_facebook') or nota['bajada']),
                'copy_instagram': str(nota.get('copy_instagram') or nota['bajada']),
                'hashtags': etiquetas if isinstance(etiquetas, list) else [],
                'hecho': {},
                'intentos': 0,
            })
            tg('sendMessage', chat_id=CHAT,
               text='✅ Aprobada. En 1 a 3 minutos estará en: ' + url)
        except Exception as ex:
            tg('sendMessage', chat_id=CHAT, text='Error al publicar: ' + str(ex)[:300])
            continue
        try:
            tg('sendMessage', chat_id=CHAT,
               text=mensaje_whatsapp(nota['titulo'], nota['bajada'], url, '📰'))
        except Exception as ex:
            print('No se pudo enviar el mensaje para WhatsApp:', ex)


def publicar_en_redes(e):
    redes.procesar(e, tg, SITIO, CHAT)


if __name__ == '__main__':
    estado = cargar()
    USO_FONDOS.update(estado.get('fondos', {}))
    try:
        if sys.argv[1] == 'buscar':
            buscar(estado, sys.argv[2] if len(sys.argv) > 2 else '')
        elif sys.argv[1] == 'aprobar':
            aprobar(estado)
        elif sys.argv[1] == 'redes':
            publicar_en_redes(estado)
        elif sys.argv[1] == 'resumen':
            resumen(estado)
        elif sys.argv[1] == 'clima':
            clima(estado)
        elif sys.argv[1] == 'limpiar':
            limpiar_antiguas()
    finally:
        estado['fondos'] = USO_FONDOS
        guardar(estado)
