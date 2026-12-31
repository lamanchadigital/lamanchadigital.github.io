import os, io, sys, json, base64
import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

NL = chr(10)
USAR_IA = True
SECCIONES_SIN_IA = ('policiales', 'politica', 'resumen', 'clima')
INTENSIDAD_IA = 0.5
PASOS = 6
MODELO_CF = '@cf/black-forest-labs/flux-1-schnell'
MODELO_GROQ = os.environ.get('GROQ_MODEL') or 'openai/gpt-oss-120b'
ROJO = '#D7263D'
COLORES = {
    'sociedad': '#0F2A43', 'politica': '#3B1F5C', 'policiales': '#6E1423',
    'deportes': '#0B5D3B', 'cultura': '#7A4A0A', 'economia': '#1B4F72',
}
NOMBRES = {
    'sociedad': 'Sociedad', 'politica': 'Política', 'policiales': 'Policiales',
    'deportes': 'Deportes', 'cultura': 'Cultura', 'economia': 'Economía',
}
FUENTES = [
    '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
]

PEDIDO = '''Sos director de arte de un diario digital de Palpalá, Jujuy, Argentina. Escribí un prompt EN INGLÉS, de máximo 60 palabras, para generar una ilustración editorial que acompañe esta noticia.

Reglas obligatorias:
- Estilo: flat vector editorial illustration, colores planos, composición panorámica con el elemento principal centrado.
- Mostrá objetos, paisajes o símbolos relacionados con el tema (por ejemplo cerros de Jujuy, calles, edificios genéricos, herramientas, el clima, una cancha).
- Sin personas ni rostros, sin banderas, sin logos, sin marcas, sin armas, sin sangre y sin texto ni letras en la imagen.
- No representes personas reales, hechos puntuales ni víctimas. La imagen es simbólica.

Título de la noticia: {titulo}

Respondé SOLO con un JSON con la clave prompt.'''


def fuente(tam):
    for ruta in FUENTES:
        if os.path.exists(ruta):
            return ImageFont.truetype(ruta, tam)
    return ImageFont.load_default(tam)


def disponible(seccion):
    if not USAR_IA or seccion in SECCIONES_SIN_IA:
        return False
    return bool(os.environ.get('CLOUDFLARE_ACCOUNT_ID') and os.environ.get('CLOUDFLARE_API_TOKEN')
                and os.environ.get('GROQ_API_KEY'))


def armar_prompt(titulo):
    cab = {'Authorization': 'Bearer ' + os.environ['GROQ_API_KEY']}
    datos = {
        'model': MODELO_GROQ,
        'messages': [{'role': 'user', 'content': PEDIDO.format(titulo=titulo)}],
        'response_format': {'type': 'json_object'},
    }
    r = requests.post('https://api.groq.com/openai/v1/chat/completions', headers=cab, json=datos, timeout=60)
    r.raise_for_status()
    p = str(json.loads(r.json()['choices'][0]['message']['content']).get('prompt', '')).strip()
    if not p:
        raise Exception('la IA no devolvió un prompt de imagen')
    return p[:600] + ', flat vector editorial illustration, no text, no letters, no people, wide panoramic composition'


def generar_imagen(prompt):
    url = ('https://api.cloudflare.com/client/v4/accounts/' + os.environ['CLOUDFLARE_ACCOUNT_ID']
           + '/ai/run/' + MODELO_CF)
    cab = {'Authorization': 'Bearer ' + os.environ['CLOUDFLARE_API_TOKEN']}
    r = requests.post(url, headers=cab, json={'prompt': prompt, 'steps': PASOS}, timeout=180)
    if not r.ok:
        raise Exception('Cloudflare ' + str(r.status_code) + ': ' + r.text[:300])
    if r.headers.get('content-type', '').startswith('image/'):
        datos = r.content
    else:
        datos = base64.b64decode(r.json()['result']['image'])
    return Image.open(io.BytesIO(datos)).convert('RGB')


def crear_placa(titulo, seccion, ruta):
    ancho, alto = 1200, 675
    prompt = armar_prompt(titulo)
    print('Prompt de imagen:', prompt)
    ilustracion = generar_imagen(prompt)
    color = COLORES.get(seccion, '#0F2A43')
    img = ImageOps.fit(ilustracion, (ancho, alto))
    img = Image.blend(img, Image.new('RGB', (ancho, alto), color), INTENSIDAD_IA)
    img = Image.blend(img, Image.new('RGB', (ancho, alto), '#000000'), 0.2)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 28, alto], fill=ROJO)
    d.rectangle([0, alto - 100, ancho, alto], fill='#0A1B2C')
    etiqueta = NOMBRES.get(seccion, 'Sociedad').upper()
    f_et = fuente(30)
    w_et = d.textlength(etiqueta, font=f_et)
    d.rectangle([70, 55, 70 + w_et + 36, 110], fill=ROJO)
    d.text((88, 62), etiqueta, font=f_et, fill='white')
    leyenda = 'ILUSTRACIÓN GENERADA CON IA'
    f_ley = fuente(20)
    d.text((ancho - 70 - d.textlength(leyenda, font=f_ley), 72), leyenda, font=f_ley, fill='#EEF2F6')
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
    os.makedirs(os.path.dirname(ruta) or '.', exist_ok=True)
    img.save(ruta, quality=88)


def enviar_prueba(ruta, titulo):
    token = os.environ.get('TELEGRAM_TOKEN', '')
    chat = os.environ.get('TELEGRAM_CHAT_ID', '')
    with open(ruta, 'rb') as f:
        r = requests.post('https://api.telegram.org/bot' + token + '/sendPhoto',
                          data={'chat_id': chat, 'caption': 'PRUEBA de imagen con IA: ' + titulo[:200]},
                          files={'photo': f}, timeout=60)
    r.raise_for_status()


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'prueba':
        titulo = os.environ.get('TITULO_PRUEBA') or 'Vecinos de Palpalá limpian el río tras las lluvias'
        crear_placa(titulo, 'sociedad', '/tmp/prueba-ia.jpg')
        enviar_prueba('/tmp/prueba-ia.jpg', titulo)
        print('Prueba enviada a Telegram.')
