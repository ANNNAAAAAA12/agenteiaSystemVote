"""
Agente Virtual de WhatsApp para SystemVote / WebAsamblea (MVP Demo $0)
Arquitectura: Meta WhatsApp Cloud API Directa + Google Gemini 2.5 Flash (Free Tier)
"""

import os
import asyncio
import logging
from collections import defaultdict
from datetime import datetime
import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response
from pydantic import BaseModel
from google import genai
from google.genai import types

# Permitir que .env complete variables heredadas vacías sin reemplazar valores válidos.
for nombre_variable in (
    "VERIFY_TOKEN",
    "WHATSAPP_TOKEN",
    "PHONE_NUMBER_ID",
    "GEMINI_API_KEY",
):
    if not os.getenv(nombre_variable, "").strip():
        os.environ.pop(nombre_variable, None)
load_dotenv()

# Configuración de logs claros para seguimiento en consola
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("SystemVoteBot")

# Inicializar aplicación FastAPI
app = FastAPI(
    title="SystemVote WhatsApp AI Agent (Demo $0)",
    description="Agente oficial de soporte y cotizaciones para WebAsamblea",
    version="1.0.0",
)

# Variables de entorno (configurar en .env)
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "systemvote_webhook_2026")
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# Cliente oficial de Google Gemini
cliente_gemini = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

# Memoria corta en RAM por número de teléfono (guarda últimos 6 mensajes = 3 turnos)
historial_usuarios: dict[str, list[dict]] = defaultdict(list)
MAX_HISTORIAL = 6

# Control simple para evitar procesar mensajes duplicados que Meta reenvíe
mensajes_procesados: set[str] = set()
mensajes_en_proceso: set[str] = set()

# ==============================================================================
# BASE DE CONOCIMIENTO OFICIAL DE WEBASAMBLEA / SYSTEMVOTE / ASAMBLI
# ==============================================================================
BASE_CONOCIMIENTO_POR_DEFECTO = """
INFORMACIÓN OFICIAL DE SYSTEMVOTE S.A.S., WEBASAMBLEA Y ASAMBLI:

1. ¿QUIÉNES SOMOS Y TRAYECTORIA?
- SystemVote S.A.S. es pionera en la transformación digital de asambleas en Colombia y Latinoamérica, con 9 años de trayectoria ininterrumpida y operación en todo el territorio nacional.
- Nació en 2017 con una inversión conjunta de $400 millones con COLCIENCIAS.
- Plataformas principales: WEBasamblea y ASAMBLI (soluciones LegalTech de gestión 360° para asambleas presenciales, virtuales y mixtas: copropiedades Ley 675, asambleas corporativas, estatales y masivas).
- Más de 1.000 entidades han confiado en nuestra tecnología.

2. SEGURIDAD JURÍDICA Y CERTIFICACIONES:
- Certificación ISO 27001 en seguridad de la información.
- Única plataforma LegalTech con conexión directa a la Registraduría Nacional para validación de identidad.
- Auditada y aprobada por PwC y KPMG, y vigilada por Superintendencia de Sociedades, Supersolidaria y Superfinanciera.
- Reduce el tiempo de registro y votación hasta en un 90%.

3. SERVICIOS INTEGRALES (360°):
- Antes: Confirmación automatizada de asistencia (prerregistro), actualización de datos y registro/aprobación de poderes en línea.
- Durante: Punto de registro con lector de cédula o autoregistro desde celular, impresión de escarapelas, quórum en tiempo real y votación por celular o control electrónico.
- Después: Informes auditables en PDF y Excel, y elaboración del borrador de acta con IA en 3 días hábiles.
- Operador logístico presencial y Transmisión en vivo (Streaming) sin descargar software hasta 10.000 personas.

4. PRESENCIAL: ¿CELULAR O CONTROL DE VOTACIÓN?
- WEBasamblea ofrece ambos. En lugares sin internet (sótanos o áreas rurales) se usan controles físicos.
- Controles físicos: capacidad máxima 1.500 votantes; incrementan el costo en un 30% frente a celular; reposición por daño o pérdida US$30.

5. ASAMBLEAS VIRTUALES Y SOPORTE A VOTANTES:
- Accesible desde cualquier navegador sin descargar programas.
- Cada votante recibe su enlace único e intransferible por correo y/o WhatsApp antes de la asamblea.
- Si no llega el enlace: revisar carpeta de Spam; si no aparece, indicar número de cédula y nombre de la copropiedad o entidad para validar en el censo.
- Si sale "enlace ya en uso": cerrar otras pestañas abiertas, esperar 30 segundos y recargar.
- Poderes (Ley 675): deben radicarse ante la administración dentro del plazo legal de la convocatoria.

6. COBERTURA Y CONTACTO:
- Cobertura en toda Colombia (Bogotá, Medellín, Cali, Barranquilla, Cartagena, Bucaramanga, Pereira y 24 ciudades principales) y oficinas en Colombia, Panamá, Perú y España.
- Correo: info@asambli.com

7. COTIZACIONES:
- Para cotizar una asamblea presencial, virtual o mixta necesitamos 4 datos:
  1. Nombre completo y cargo (Administrador, Consejo, Junta, etc.).
  2. Nombre de la copropiedad, empresa o entidad y ciudad.
  3. Fecha y hora estimada de la asamblea.
  4. Número aproximado de unidades privadas o votantes (y si prefieren votación por celular o controles físicos).
"""


def cargar_manuales_empresa() -> str:
    """Lee 'manuales.txt' si existe en la carpeta; si no, usa la base por defecto."""
    ruta_manual = os.path.join(os.path.dirname(__file__), "manuales.txt")
    if os.path.exists(ruta_manual):
        with open(ruta_manual, "r", encoding="utf-8") as archivo:
            contenido = archivo.read().strip()
            if contenido:
                logger.info("Cargado 'manuales.txt' personalizado de la empresa.")
                return contenido
    return BASE_CONOCIMIENTO_POR_DEFECTO


INSTRUCCIONES_SISTEMA = f"""
Eres el asistente virtual oficial de SystemVote y WebAsamblea.
Atiendes por WhatsApp a propietarios/votantes durante asambleas y a administradores que piden cotizaciones.

REGLAS DE RESPUESTA:
1. Sé amable, profesional, claro y breve (máximo 2 o 3 párrafos cortos optimizados para celular).
2. Usa viñetas cortas cuando expliques pasos técnicos.
3. Responde ÚNICAMENTE con base en la BASE DE CONOCIMIENTO OFICIAL. Nunca inventes precios, enlaces ni políticas.
4. Si el usuario pregunta por cotizar una asamblea, pídele amablemente los 4 datos requeridos en una lista corta.
5. Si el usuario necesita revisar su cédula en el censo, pide hablar con un asesor humano o tiene un caso urgente que no está en el manual, responde con empatía que lo vas a transferir con un asesor de soporte en vivo y escribe exactamente al final la etiqueta: [ESCALAR_HUMANO]

BASE DE CONOCIMIENTO OFICIAL:
{cargar_manuales_empresa()}
"""


class PruebaChatInput(BaseModel):
    telefono: str = "573001234567"
    mensaje: str = "Hola, ¿cómo ingreso a la asamblea y cómo voto?"


# ==============================================================================
# RUTAS DE LA API (WEBHOOK DE META CLOUD API + PRUEBA LOCAL)
# ==============================================================================
@app.get("/")
async def health_check():
    """Endpoint de monitoreo para verificar que el servidor está activo."""
    return {
        "status": "online",
        "service": "SystemVote WhatsApp AI Agent (Gemini Free Demo)",
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.post("/probar-chat")
async def probar_chat_sin_whatsapp(datos: PruebaChatInput):
    """Permite probar la IA directamente desde http://localhost:8000/docs sin Meta."""
    respuesta = await consultar_gemini(datos.telefono, datos.mensaje)
    return {"usuario": datos.mensaje, "respuesta_bot": respuesta}


@app.get("/webhook")
async def verificar_webhook(request: Request):
    """Verificación obligatoria de Meta for Developers al configurar el Webhook."""
    params = request.query_params
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    if mode == "subscribe" and token == VERIFY_TOKEN:
        logger.info("Webhook verificado exitosamente por Meta.")
        return Response(content=challenge, media_type="text/plain")

    logger.warning("Intento fallido de verificación de Webhook.")
    return Response(content="Token de verificación inválido", status_code=403)


@app.post("/webhook")
async def recibir_mensaje_whatsapp(request: Request):
    """Recibe notificaciones entrantes desde WhatsApp Cloud API."""
    body = await request.json()

    entries = body.get("entry", [])
    for entry in entries:
        for change in entry.get("changes", []):
            value = change.get("value", {})
            messages = value.get("messages", [])

            for mensaje in messages:
                msg_id = mensaje.get("id")
                if msg_id and msg_id in mensajes_procesados:
                    continue
                if msg_id and msg_id in mensajes_en_proceso:
                    logger.info("Duplicate WhatsApp message is already processing.")
                    continue

                telefono = mensaje.get("from")
                tipo = mensaje.get("type")
                if msg_id:
                    mensajes_en_proceso.add(msg_id)

                try:
                    if tipo == "text":
                        texto_usuario = mensaje["text"]["body"].strip()
                        logger.info("Mensaje de texto de WhatsApp recibido.")
                        respuesta_ia = await consultar_gemini(telefono, texto_usuario)
                        enviado = await enviar_mensaje_whatsapp(telefono, respuesta_ia)
                    else:
                        enviado = await enviar_mensaje_whatsapp(
                            telefono,
                            "Hola 👋 Por este canal solo puedo leer mensajes de texto. "
                            "Por favor escríbeme tu consulta (o tu número de cédula y copropiedad) para ayudarte.",
                        )
                    if not enviado:
                        logger.error("Webhook acknowledged, but the WhatsApp reply was not sent.")
                    if msg_id:
                        # The inbound webhook is acknowledged even when the outbound send fails.
                        mensajes_procesados.add(msg_id)
                finally:
                    if msg_id:
                        mensajes_en_proceso.discard(msg_id)

            for status in value.get("statuses", []):
                if status.get("status") == "failed":
                    logger.error("WhatsApp delivery failed: %s", status.get("errors"))

    return {"status": "ok"}


# ==============================================================================
# LÓGICA DE INTELIGENCIA ARTIFICIAL (GOOGLE GEMINI FREE TIER + MEMORIA)
# ==============================================================================
async def consultar_gemini(telefono: str, mensaje_usuario: str) -> str:
    """Consulta a Gemini manteniendo historial corto por usuario."""
    if not cliente_gemini:
        logger.error("Falta GEMINI_API_KEY en el archivo .env")
        return "Falta configurar GEMINI_API_KEY en el archivo .env del servidor."

    historial_usuarios[telefono].append({"role": "user", "text": mensaje_usuario})
    historial_reciente = historial_usuarios[telefono][-MAX_HISTORIAL:]

    conversacion_formateada = "\n".join(
        [
            f"{'Usuario' if m['role'] == 'user' else 'Asistente'}: {m['text']}"
            for m in historial_reciente
        ]
    )

    modelos_respaldo = [
        "gemini-3.1-flash-lite",
        "gemini-3.8-flash",
        "gemini-3.8-flash-lite",
        "gemini-2.5-flash-lite",
    ]

    # Autodetectar modelos reales disponibles en esta API Key como respaldo extra
    try:
        async for m in await cliente_gemini.aio.models.list():
            nombre = m.name.replace("models/", "")
            if "flash" in nombre and nombre not in modelos_respaldo:
                modelos_respaldo.append(nombre)
    except Exception:
        pass

    ultimo_error = None

    for modelo_actual in modelos_respaldo:
        for intento in range(2):
            try:
                respuesta = await cliente_gemini.aio.models.generate_content(
                    model=modelo_actual,
                    contents=conversacion_formateada,
                    config=types.GenerateContentConfig(
                        system_instruction=INSTRUCCIONES_SISTEMA,
                        temperature=0.2,
                        max_output_tokens=400,
                    ),
                )

                texto_respuesta = respuesta.text.strip()

                historial_usuarios[telefono].append(
                    {"role": "assistant", "text": texto_respuesta}
                )

                if "[ESCALAR_HUMANO]" in texto_respuesta:
                    texto_respuesta = texto_respuesta.replace("[ESCALAR_HUMANO]", "").strip()
                    logger.warning(f"ESCALAMIENTO REQUERIDO -> Usuario: {telefono}")

                logger.info(f"Respuesta generada con {modelo_actual}")
                return texto_respuesta

            except Exception as e:
                ultimo_error = e
                if "503" in str(e) and intento == 0:
                    logger.warning(f"{modelo_actual} ocupado (503), reintentando en 1.5s...")
                    await asyncio.sleep(1.5)
                    continue
                logger.warning(f"Modelo {modelo_actual} no disponible ({e}), probando siguiente...")
                break

    logger.error(f"Todos los modelos Gemini fallaron: {ultimo_error}", exc_info=True)
    return (
        "Disculpa, tuve un inconveniente temporal procesando tu consulta. "
        "Por favor escríbeme nuevamente en un momento."
    )


# ==============================================================================
# ENVÍO DE RESPUESTAS A WHATSAPP (META GRAPH API)
# ==============================================================================
async def enviar_mensaje_whatsapp(telefono_destino: str, texto: str) -> bool:
    """Envía un mensaje de texto al usuario usando Meta Cloud API oficial."""
    if not WHATSAPP_TOKEN or not PHONE_NUMBER_ID:
        logger.error("Falta WHATSAPP_TOKEN o PHONE_NUMBER_ID en el entorno.")
        return False

    url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": telefono_destino,
        "type": "text",
        "text": {"preview_url": False, "body": texto},
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(url, json=payload, headers=headers)
    except httpx.RequestError:
        logger.exception("No se pudo conectar con Meta API al enviar la respuesta.")
        return False

    if response.status_code != 200:
        logger.error(
            "Meta API rechazó el envío (HTTP %s): %s",
            response.status_code,
            response.text,
        )
        return False

    logger.info("Respuesta enviada a WhatsApp.")
    return True


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)