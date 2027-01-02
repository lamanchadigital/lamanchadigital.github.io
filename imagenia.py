import os, io, sys, json, base64
import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

NL = chr(10)
USAR_IA = True
IRONIA = True
SECCIONES_SIN_IA = ('policiales', 'politica', 'resumen', 'clima')
INTENSIDAD_IA = 0.3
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
LEYENDA = 'IMAGEN GENERADA CON IA · NO ES UNA FOTO DEL HECHO'
SUFIJO = (', photorealistic documentary photograph, natural daylight, 35mm lens, shallow depth of field, '
          'highly detailed, wide composition, no people, no text, no letters, no logos')

TONO_IRONICO = ('- Tono: ironía visual suave, ingeniosa y respetuosa. Una escena cotidiana creíble con un detalle '
                'inesperado o exagerado que comenta el tema con humor sutil (por ejemplo, una parada de colectivo '
                'vacía con una telaraña si la nota trata sobre demoras). Nunca te burles de personas, grupos, '
                'víctimas ni autoridades identificables.')
TONO_NEUTRAL = '- Tono: neutral. Una escena cotidiana creíble relacionada con el tema.'

PEDIDO = '''Sos director de arte de un diario digital de Palpalá, Jujuy, Argentina. Tenés que decidir si una noticia admite una imagen generada con IA y, si la admite, escribir el prompt EN INGLÉS (máximo 70 palabras).

PASO 1. Poné apta en false si la noticia trata sobre: muertes, accidentes, violencia, delitos, armas, salud o enfermedades, menores de edad, catástrofes o tragedias, suicidio, discriminación, política partidaria, o cualquier tema en el que una imagen con humor pueda herir, burlarse de alguien o desinformar. En ese caso explicá el motivo en una frase corta y dejá el prompt vacío.

PASO 2. Si es apta, el prompt describe una fotografía realista pero GENÉRICA, inspirada en el lugar de la noticia sin ser el lugar real:
- Ambiente: un pueblo o ciudad al pie de las montañas de la provincia de Jujuy, Argentina: casas bajas, cerros marrones y verdes, vegetación subtropical, cielo luminoso. Adaptalo al tema (una calle, una plaza, una cancha, un río seco, un bache, una parada de colectivo, una feria, etc.).
{tono}
- Prohibido: personas o rostros, lugares o edificios reconocibles, monumentos, banderas, escudos, logos, marcas, patentes, armas, sangre, y cualquier texto o letras en la imagen.

Título de la noticia: {titulo}

Respondé SOLO con un JSON con estas claves: apta (true o false), motivo (texto corto) y prompt (texto en inglés).'''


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
    tono = TONO_IRONICO if IRONIA else TONO_NEUTRAL
    datos = {
        'model': MODELO_GROQ,
        'messages': [{'role': 'user', 'content': PEDIDO.format(titulo=titulo, tono=tono)}],
        'response_format': {'type': 'json_object'},
    }
    r = requests.post('https://api.groq.com/openai/v1/chat/completions', headers=cab, json=datos, timeout=60)
    r.raise_for_status()
    res = json.loads(r.json()['choices'][0]['message']['content'])
    apta = str(res.get('apta', '')).strip().lower() in ('true', 'si', 'sí', 'yes')
    if not apta:
        raise Exception('tema no apto para imagen con IA: ' + str(res.get('motivo', ''))[:200])
    p = str(res.get('prompt', '')).strip()
    if not p:
        raise Exception('la IA no devolvió un prompt de imagen')
    return p[:700] + SUFIJO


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
    capa = Image.new('RGBA', (ancho, alto), (0, 0, 0, 0))
    dc = ImageDraw.Draw(capa)
    dc.rectangle([0, 120, ancho, alto - 100], fill=(0, 0, 0, 105))
    img = Image.alpha_composite(img.convert('RGBA'), capa).convert('RGB')
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 28, alto], fill=ROJO)
    d.rectangle([0, alto - 100, ancho, alto], fill='#0A1B2C')
    etiqueta = NOMBRES.get(seccion, 'Sociedad').upper()
    f_et = fuente(30)
    w_et = d.textlength(etiqueta, font=f_et)
    d.rectangle([70, 55, 70 + w_et + 36, 110], fill=ROJO)
    d.text((88, 62), etiqueta, font=f_et, fill='white')
    f_ley = fuente(21)
    w_ley = d.textlength(LEYENDA, font=f_ley)
    d.rectangle([ancho - 70 - w_ley - 28, 62, ancho - 42, 104], fill='#000000')
    d.text((ancho - 70 - w_ley - 14, 72), LEYENDA, font=f_ley, fill='white')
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


def telegram(metodo, datos, archivos=None):
    token = os.environ.get('TELEGRAM_TOKEN', '')
    r = requests.post('https://api.telegram.org/bot' + token + '/' + metodo,
                      data=datos, files=archivos, timeout=60)
    r.raise_for_status()


def enviar_prueba(ruta, titulo):
    chat = os.environ.get('TELEGRAM_CHAT_ID', '')
    with open(ruta, 'rb') as f:
        telegram('sendPhoto', {'chat_id': chat, 'caption': 'PRUEBA de imagen con IA: ' + titulo[:200]},
                 {'photo': f})


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'prueba':
        titulo = os.environ.get('TITULO_PRUEBA') or 'Vecinos de Palpalá limpian el río tras las lluvias'
        try:
            crear_placa(titulo, 'sociedad', '/tmp/prueba-ia.jpg')
            enviar_prueba('/tmp/prueba-ia.jpg', titulo)
            print('Prueba enviada a Telegram.')
        except Exception as ex:
            print('No se generó la imagen:', ex)
            telegram('sendMessage', {'chat_id': os.environ.get('TELEGRAM_CHAT_ID', ''),
                     'text': 'Para este título NO se generaría imagen con IA (se usaría la placa de siempre). Motivo: ' + str(ex)[:300]})
