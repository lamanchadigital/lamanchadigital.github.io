import os, json, time, unicodedata, re
from urllib.parse import urlparse
import requests

NL = chr(10)
MODELO = os.environ.get('GROQ_MODEL') or 'openai/gpt-oss-120b'
URL = 'https://api.groq.com/openai/v1/chat/completions'
REVISAR = True
TEMPERATURA_REDACCION = 0.3
TEMPERATURA_REVISION = 0.1

REGLA_PALPALA = '- El cuerpo tiene de 3 a 5 párrafos cortos, separados por una línea en blanco.'
REGLA_JUJUY = ('- Es una noticia de Jujuy que no menciona a Palpalá: escribí una nota breve, de 2 a 3 párrafos cortos '
               'separados por una línea en blanco. Aclará en el primer párrafo en qué lugar de Jujuy ocurre. '
               'No la presentes como noticia de Palpalá.')

ESTILO = '''MANUAL DE ESTILO:
- Escribí como un diario argentino: claro, directo y preciso. Tercera persona, sin opiniones propias, tono neutral y sin sensacionalismo.
- Pirámide invertida: el primer párrafo responde qué pasó, quién, dónde y cuándo. Lo menos importante va al final.
- Oraciones cortas (hasta unas 25 palabras), voz activa y un solo dato principal por oración.
- Evitá muletillas y frases hechas (por ejemplo: cabe destacar, en el marco de, a nivel de, en el día de la fecha).
- Ortografía impecable: tildes, signos de apertura (¿ y ¡), mayúsculas solo en nombres propios y al empezar una oración. Cuidá la concordancia de género y número, y los tiempos verbales.
- Fechas y horas: el martes 24 de noviembre, a las 18:30. Números: 1.500 (con punto de miles), 12%.
- Nombres de personas, cargos, instituciones, barrios y calles: copialos con la grafía exacta del texto original. Si un dato clave no está, no lo supongas: no lo incluyas y anotalo en verificar.
- Citas textuales solo si están en el original, entre comillas y atribuidas a quien las dijo.
- Siglas: desarrollalas la primera vez (por ejemplo, Policía de la Provincia de Jujuy).
- Si es un hecho policial: no identifiques a menores ni a víctimas, usá presunto o según la policía y nunca afirmes culpabilidad.

TITULO Y BAJADA:
- El titulo tiene como máximo 90 caracteres y menciona el lugar (Palpalá, Jujuy u otra localidad) dentro de los primeros 60 caracteres.
- Si la nota es de servicio (cortes, obras, clima, tránsito, trámites, eventos) y afecta a la gente hoy o en los próximos días, escribí el titulo con tono de utilidad y urgencia real. Nunca inventes urgencia ni exageres. Si no hay nada urgente, usá un titulo claro y concreto.
- El titulo nombra el tema concreto de la nota: el objeto, el servicio o la actividad principal (por ejemplo colectivo, bache, feria, vacunación, corte de luz), y no frases genéricas. En Deportes incluí siempre el deporte o la actividad (por ejemplo fútbol, básquet, vóley, running, ciclismo, hockey, rugby, pelota paleta, natación, box), salvo que ya sea obvio por el nombre del club o de la competencia.
TEXTOS PARA REDES (copy_facebook, gancho y copy_instagram):
- No menciones medios de comunicación, sitios web ni la frase según seguida de un medio. Las redes no llevan la fuente. Sí podés atribuir un dato a autoridades o instituciones (por ejemplo: informó la Policía de Jujuy).
- No incluyas enlaces ni hashtags dentro de estos textos (los hashtags van en su propia lista).
- gancho: titular corto y atractivo de hasta 90 caracteres, que despierte curiosidad sin engañar, exagerar ni inventar datos. Sin mayúsculas sostenidas y con un signo de exclamación como máximo.
- copy_facebook: 2 o 3 oraciones que resuman la nota, con 2 emojis como máximo.
- copy_instagram: 2 a 4 líneas cortas, con un par de emojis.
- hashtags: de 5 a 8, cada uno empieza con # (por ejemplo #Palpalá #Jujuy #LaManchaDigital).
'''

PROMPT = '''Sos redactor de La Mancha Digital, un diario digital de Palpalá, Jujuy, Argentina.
Escribí una nota con tus propias palabras a partir de los datos de abajo.

{estilo}

REGLAS DE LA NOTA:
- Usá solo hechos que estén en los datos. No inventes nombres, cifras, cargos ni citas.
- No copies frases ni la estructura de la fuente. Redactá con tus palabras y, en el cuerpo de la nota (no en los textos para redes), mencioná la fuente una sola vez (según ...).
- Si algo es dudoso o falta un dato clave, anotalo en verificar.
{regla_cuerpo}

{guia_local}

DATOS:
Título: {titulo}
Fuente: {fuente}
Texto: {texto}

Respondé SOLO con un JSON con estas claves: titulo, bajada, cuerpo, seccion, copy_facebook, gancho, copy_instagram, hashtags (lista), verificar (lista de textos).
La clave seccion debe ser exactamente una de estas: sociedad, politica, policiales, deportes, cultura, economia.
'''

PROMPT_REVISION = '''Sos el corrector y editor de La Mancha Digital, un diario digital de Palpalá, Jujuy. Te paso el TEXTO ORIGINAL de una noticia y la NOTA REDACTADA a partir de él, en formato JSON.

Tu tarea:
1. Verificá cada dato de la nota contra el texto original: nombres, cargos, cifras, fechas, horarios, lugares y hechos. Corregí lo que difiera y eliminá lo que no figure en el original.
2. Corregí ortografía, tildes, puntuación, signos de apertura, mayúsculas, concordancia y repeticiones. Mejorá la claridad sin cambiar el sentido y sin agregar información.
3. Comprobá que el titulo mencione el lugar y no exagere, y que la bajada sea una sola oración.
4. En copy_facebook, gancho y copy_instagram eliminá cualquier mención a medios de comunicación o sitios web, la palabra fuente y la frase según seguida de un medio. Esos textos no llevan la fuente. En el cuerpo de la nota, en cambio, la fuente se menciona una vez.
5. No cambies la seccion salvo que sea claramente incorrecta.
6. Si queda algún dato dudoso, anotalo en verificar.

Devolvé SOLO un JSON con las mismas claves de la nota (titulo, bajada, cuerpo, seccion, copy_facebook, gancho, copy_instagram, hashtags, verificar) y una clave más, cambios, con una lista corta de lo que corregiste.

TEXTO ORIGINAL:
{texto}

NOTA REDACTADA (JSON):
{nota}
'''


def guia_local():
    if os.path.exists('estilo.txt'):
        with open('estilo.txt', encoding='utf-8') as f:
            t = f.read().strip()
        if t:
            return 'GUÍA LOCAL (datos correctos; usalos tal cual):' + NL + t[:3000]
    return ''


def llamar(prompt, temperatura):
    cab = {'Authorization': 'Bearer ' + os.environ['GROQ_API_KEY']}
    base = {
        'model': MODELO,
        'messages': [{'role': 'user', 'content': prompt}],
        'response_format': {'type': 'json_object'},
    }
    datos = dict(base)
    datos['temperature'] = temperatura
    r = None
    for intento in range(3):
        r = requests.post(URL, headers=cab, json=datos, timeout=120)
        if r.status_code == 429:
            time.sleep(30)
            continue
        if r.status_code == 400 and 'temperature' in datos:
            datos = dict(base)
            continue
        break
    if not r.ok:
        print('Respuesta de Groq:', r.status_code, r.text[:400], '| Modelo usado:', MODELO)
    r.raise_for_status()
    return json.loads(r.json()['choices'][0]['message']['content'])


def revisar(nota, texto):
    prompt = PROMPT_REVISION.format(texto=texto, nota=json.dumps(nota, ensure_ascii=False))
    nueva = llamar(prompt, TEMPERATURA_REVISION)
    for clave in ('titulo', 'bajada', 'cuerpo', 'seccion'):
        if not nueva.get(clave):
            raise Exception('la revisión devolvió la nota incompleta')
    cambios = nueva.pop('cambios', [])
    print('Cambios de la revisión:', cambios)
    return nueva


def norma(t):
    t = unicodedata.normalize('NFKD', t.lower()).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', '', t)


def sin_fuente(texto, etiqueta):
    if not texto:
        return texto
    salida = []
    for linea in texto.split(NL):
        frases = linea.split('. ')
        buenas = []
        for f in frases:
            if len(etiqueta) >= 4 and etiqueta in norma(f):
                continue
            if 'fuente:' in f.lower():
                continue
            buenas.append(f)
        salida.append('. '.join(buenas))
    return NL.join(salida).strip()


def sin_hashtags(texto):
    if not texto:
        return texto
    return ' '.join(p for p in texto.split(' ') if not p.startswith('#'))


def limpiar_copys(nota, link):
    dominio = urlparse(link).netloc.lower().replace('www.', '')
    etiqueta = norma(dominio.split('.')[0])
    for clave in ('copy_facebook', 'gancho', 'copy_instagram'):
        valor = str(nota.get(clave) or '')
        if clave != 'copy_instagram':
            valor = sin_hashtags(valor)
        valor = sin_fuente(valor, etiqueta)
        if not valor.strip():
            valor = str(nota.get('bajada') or nota.get('titulo') or '')
        nota[clave] = valor.strip()
    return nota


def redactar(it, texto):
    regla = REGLA_PALPALA if it['alcance'] == 'palpala' else REGLA_JUJUY
    prompt = PROMPT.format(estilo=ESTILO, regla_cuerpo=regla, guia_local=guia_local(),
                           titulo=it['titulo'], fuente=it['link'], texto=texto)
    nota = llamar(prompt, TEMPERATURA_REDACCION)
    if REVISAR:
        try:
            nota = revisar(nota, texto)
        except Exception as ex:
            print('No se pudo revisar la nota (se usa la primera redacción):', ex)
    return limpiar_copys(nota, it['link'])
