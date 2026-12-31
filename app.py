# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — FastAPI API & Web Entrypoint
Punto de entrada de alta producción para clonación de voz y secuenciador DAW.
"""

import os
import re
import html
import json
import glob
import shutil
import asyncio
import tempfile
import requests
import httpx
import subprocess
import warnings
from typing import List, Dict, Any, Optional, Union
from pydantic import BaseModel, Field
from contextlib import asynccontextmanager
from pydub import AudioSegment

warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=UserWarning)

from fastapi import FastAPI, Form, File, UploadFile, HTTPException, BackgroundTasks, Body, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse

# Importaciones de submódulos modulares
from src import (
    logger, BASE_DIR, TEMP_DIR, PRESETS_DIR, JINGLES_DIR, 
    MODELOS_DIR, TRAINING_DATASET_DIR, TRAINING_UPLOADS_DIR, WP_HOST
)
from src.tts_service import tts_service
from src.audio_processor import (
    preprocesar_audio, recortar_silencios, aplicar_audio_ducking, 
    mezclar_hibrido_voces, encontrar_segmento_vocal_optimo,
    masterizar_audio_pro, normalizar_lufs_ebu_r128,
    generar_hash_cache, obtener_audio_cache, guardar_audio_cache,
    exportar_multiformato
)
from src.text_processor import (
    normalizar_texto_es, segmentar_oraciones, segmentar_con_pausas, 
    analizar_personajes, parsear_texto_a_bloques, dramatizar_historia_completa,
    asignar_reparto_inteligente, clasificar_genero_y_arquetipo, clasificar_emocion_y_prosodia,
    REG_TEATRO, REG_ETIQUETA_EXPLICITA
)
from src.system_monitor import obtener_stats_dict, obtener_stats_html
from src.project_manager import (
    listar_presets, listar_jingles, limpiar_directorios_temporales,
    guardar_nuevo_preset, guardar_nuevo_jingle, eliminar_preset,
    guardar_proyecto, listar_proyectos, cargar_proyecto, compilar_bloques_a_zip
)
from src.providers import (
    cargar_proveedores, guardar_proveedores, crear_proveedor,
    actualizar_proveedor, eliminar_proveedor as eliminar_proveedor_ia,
    obtener_modelos_proveedor, dramatizar_con_proveedor,
    PROVIDER_TEMPLATES
)
from src.asr_service import asr_service

# --- ESTADOS GLOBALES DE PROGRESO DE LARGA DURACIÓN ---
PROGRESO_CLONACION = {"estado": "inactivo", "porcentaje": 0, "mensaje": "Esperando inicio..."}
PROGRESO_AUDIOLIBRO = {"estado": "inactivo", "porcentaje": 0, "mensaje": "Esperando inicio..."}
CANCELAR_AUDIOLIBRO = False
PROCESO_ENTRENAMIENTO: Optional[subprocess.Popen] = None

# --- MODELOS PYDANTIC ---
class TTSBody(BaseModel):
    texto: str
    preset_ref: str = "Ninguno"
    idioma: str = "es"
    temperature: float = 0.75
    repetition_penalty: float = 2.0
    speed: float = 1.0

class HibridarBody(BaseModel):
    nombre_nuevo: str
    voz_a: str = "Ninguno"
    voz_b: str = "Ninguno"
    voz_c: str = "Ninguno"
    peso_a: float = 1.0
    peso_b: float = 1.0
    peso_c: float = 0.0
    metodo: str = "Concatenación Proporcional"
    aplicar_noise: bool = True
    aplicar_norm: bool = True
    ajustar_pitch: float = 0.0

class MezclarBody(BaseModel):
    audio_voz: str
    audio_musica: str
    ducking_db: float = -12.0
    musica_vol: float = -18.0

class DoblajeBody(BaseModel):
    texto: str
    archivo_origen: str
    idioma_destino: str = "en"

class RestaurarGuardarBody(BaseModel):
    nombre_preset: str
    ruta_temp: str

class ProyectoBody(BaseModel):
    nombre: str
    texto_original: str
    bloques: List[Dict[str, Any]]

class CompilarBody(BaseModel):
    nombre_proyecto: str
    bloques: List[Dict[str, Any]]
    sil_coma: int = 80
    sil_punto: int = 200
    sil_parrafo: int = 450
    idioma: str = "es"
    temp: float = 0.75
    rep_pen: float = 2.0
    speed: float = 1.0

class PodcastBody(BaseModel):
    texto: str
    host_voice: str
    guest_voice: str
    intro_jingle: str = "Ninguno"
    outro_jingle: str = "Ninguno"
    idioma: str = "es"

class EntrenarPrepararBody(BaseModel):
    whisper_model: str = "base"

class EntrenarIniciarBody(BaseModel):
    nombre_modelo: str
    epochs: int = 10
    batch_size: int = 2
    lr: float = 0.00001

# --- CICLO DE VIDA (LIFESPAN) DE FASTAPI ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Al arrancar el servidor
    tts_service.inicializar_modelo()
    yield
    # Al apagar el servidor
    logger.info("Apagando servidor. Ejecutando tareas de limpieza...")
    limpiar_directorios_temporales()
    tts_service.liberar_memoria()
    asr_service.liberar_memoria()

app = FastAPI(
    title="Coqui XTTS v2 Studio Pro API",
    description="Backend refactorizado y modularizado de alto rendimiento para clonación de voz y secuenciador DAW",
    version="3.0.0",
    lifespan=lifespan
)

# Servir archivos estáticos del frontend
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
app.mount("/training_dataset", StaticFiles(directory=str(TRAINING_DATASET_DIR)), name="training_dataset")

WP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 CoquiXTTSStudio/2.4"
}

# --- CONECTOR WORDPRESS UNIVERSAL ASÍNCRONO (HTTPS / HTTP) ---
async def obtener_historias_wordpress(host_override: Optional[str] = None) -> List[tuple]:
    host = (host_override or WP_HOST).strip()
    if not host:
        host = "wordpress.lan"
        
    # Preparar URLs priorizando HTTPS primero
    if host.startswith("http://") or host.startswith("https://"):
        urls_to_try = [f"{host.rstrip('/')}/wp-json/wp/v2/posts?per_page=20"]
    else:
        urls_to_try = [
            f"https://{host}/wp-json/wp/v2/posts?per_page=20",
            f"http://{host}/wp-json/wp/v2/posts?per_page=20"
        ]
        
    for url in urls_to_try:
        try:
            async with httpx.AsyncClient(verify=False, timeout=8.0, follow_redirects=True) as client:
                res = await client.get(url, headers=WP_HEADERS)
                if res.status_code == 200:
                    posts = res.json()
                    if isinstance(posts, list) and len(posts) > 0:
                        return [(html.unescape(p.get("title", {}).get("rendered", "Sin Título")), p.get("id", -1)) for p in posts if p.get("id") is not None]
                else:
                    logger.warning(f"WordPress respondió {res.status_code} en {url}")
        except Exception as e:
            logger.error(f"Intento de conexión a {url} falló: {type(e).__name__}: {e}")
            continue
            
    return [("⚠️ No se pudo conectar con WordPress (comprueba el host o la red)", -1)]

async def obtener_texto_post_wordpress(post_id: int, host_override: Optional[str] = None) -> Dict[str, Any]:
    if post_id == -1:
        return {"texto": "Error al conectar.", "text": "Error al conectar.", "title": "Error"}
        
    host = (host_override or WP_HOST).strip()
    if not host:
        host = "wordpress.lan"
        
    if host.startswith("http://") or host.startswith("https://"):
        urls_to_try = [f"{host.rstrip('/')}/wp-json/wp/v2/posts/{post_id}"]
    else:
        urls_to_try = [
            f"https://{host}/wp-json/wp/v2/posts/{post_id}",
            f"http://{host}/wp-json/wp/v2/posts/{post_id}"
        ]
        
    for url in urls_to_try:
        try:
            async with httpx.AsyncClient(verify=False, timeout=10.0, follow_redirects=True) as client:
                res = await client.get(url, headers=WP_HEADERS)
                if res.status_code == 200:
                    post = res.json()
                    title = html.unescape(post.get("title", {}).get("rendered", "Sin Título"))
                    html_content = post.get("content", {}).get("rendered", "")
                    
                    # Decodificar HTML y limpiar bloques de Gutenberg
                    texto_limpio = html.unescape(html_content)
                    texto_limpio = re.sub(r'<!--.*?-->', '', texto_limpio, flags=re.DOTALL)
                    texto_limpio = texto_limpio.replace("<p>", "").replace("</p>", "\n\n").replace("<br />", "\n").replace("<br>", "\n")
                    texto_limpio = re.sub(r'<[^>]+>', '', texto_limpio)
                    texto_limpio = re.sub(r'\n{3,}', '\n\n', texto_limpio).strip()
                    
                    return {"texto": texto_limpio, "text": texto_limpio, "title": title, "id": post_id}
        except Exception as e:
            logger.error(f"Error al descargar post {post_id} desde {url}: {e}")
            continue
            
    return {"texto": "Error al descargar la historia de WordPress.", "text": "Error al descargar la historia de WordPress.", "title": "Error", "id": post_id}

# --- ENDPOINTS CORE API ---

@app.get("/", response_class=HTMLResponse)
async def read_index():
    index_path = BASE_DIR / "index.html"
    if index_path.exists():
        return index_path.read_text(encoding="utf-8")
    return """
    <div style="background:#0b0f19; color:#f1f5f9; font-family:'Outfit',sans-serif; text-align:center; padding:100px; height:100vh;">
        <h1 style="color:#22d3ee; font-size:36px;">🎙️ Coqui XTTS v2 Studio Pro SPA</h1>
        <p style="color:#a78bfa; font-size:18px;">index.html no encontrado en la raíz.</p>
    </div>
    """

@app.get("/api/stats")
async def api_stats():
    return obtener_stats_dict()

@app.get("/api/stats/html", response_class=HTMLResponse)
async def api_stats_html():
    return obtener_stats_html()

@app.get("/api/presets")
async def api_presets():
    return {"presets": listar_presets()}

@app.get("/api/stream-logs")
async def api_stream_logs():
    log_file = BASE_DIR / "logs" / "app.log"
    lines = []
    if log_file.exists():
        try:
            with open(log_file, "r", encoding="utf-8", errors="ignore") as f:
                all_lines = f.readlines()
                lines = [line.strip() for line in all_lines[-30:] if line.strip()]
        except Exception:
            lines = []
    return {"lines": lines}

@app.get("/api/jingles")
async def api_jingles():
    return {"jingles": listar_jingles()}

@app.get("/api/wordpress/posts")
async def api_wp_posts(host: Optional[str] = None):
    posts = await obtener_historias_wordpress(host)
    return [{"title": p[0], "id": p[1]} for p in posts]

@app.get("/api/wordpress/post/{post_id}")
async def api_wp_post_content(post_id: int, host: Optional[str] = None):
    data = await obtener_texto_post_wordpress(post_id, host)
    return data

# =============================================================================
# SISTEMA MULTI-PROVEEDOR IA — CRUD DE PROVEEDORES + DRAMATIZACIÓN UNIFICADA
# =============================================================================

@app.get("/api/ia/proveedores")
async def api_ia_listar_proveedores():
    """Lista todos los proveedores IA configurados."""
    return {"proveedores": cargar_proveedores()}

@app.post("/api/ia/proveedores")
async def api_ia_crear_proveedor(request: Request):
    datos = await request.json()
    nuevo = crear_proveedor(datos)
    return {"proveedor": nuevo, "mensaje": f"Proveedor '{nuevo['nombre']}' creado con éxito."}

@app.put("/api/ia/proveedores/{provider_id}")
async def api_ia_actualizar_proveedor(provider_id: str, request: Request):
    datos = await request.json()
    actualizado = actualizar_proveedor(provider_id, datos)
    if not actualizado:
        raise HTTPException(status_code=404, detail=f"Proveedor '{provider_id}' no encontrado.")
    return {"proveedor": actualizado, "mensaje": f"Proveedor '{actualizado['nombre']}' actualizado."}

@app.delete("/api/ia/proveedores/{provider_id}")
async def api_ia_eliminar_proveedor(provider_id: str):
    exito = eliminar_proveedor_ia(provider_id)
    if not exito:
        raise HTTPException(status_code=404, detail=f"Proveedor '{provider_id}' no encontrado.")
    return {"mensaje": f"Proveedor '{provider_id}' eliminado con éxito."}

@app.get("/api/ia/proveedores/{provider_id}/modelos")
async def api_ia_modelos_proveedor(provider_id: str):
    """Refresca la lista de modelos de un proveedor y actualiza el cache."""
    proveedores = cargar_proveedores()
    prov = next((p for p in proveedores if p["id"] == provider_id), None)
    if not prov:
        raise HTTPException(status_code=404, detail=f"Proveedor '{provider_id}' no encontrado.")
    
    resultado = await obtener_modelos_proveedor(prov)
    
    # Guardar en cache para uso offline
    if resultado["modelos"]:
        actualizar_proveedor(provider_id, {"modelos_cache": resultado["modelos"]})
    
    return {
        "provider_id": provider_id,
        "nombre": prov["nombre"],
        **resultado,
        "mensaje": (
            f"✓ {len(resultado['modelos'])} modelos disponibles en {prov['nombre']}"
            if resultado["conectado"]
            else f"⚠️ Sin conexión con {prov['nombre']} (mostrando cache)"
        ),
    }

@app.get("/api/ia/templates")
async def api_ia_templates():
    """Devuelve las plantillas de proveedores predefinidos para la UI del editor."""
    return {"templates": PROVIDER_TEMPLATES}

@app.post("/api/ia/dramatizar")
async def api_ia_dramatizar(request: Request):
    """
    Endpoint unificado de dramatización con cualquier proveedor IA.
    Soporta LM Studio, OpenAI, Anthropic, y APIs custom OpenAI-compatible.
    Si el proveedor falla, hace fallback transparente al motor NLP local.
    """
    data = await request.json()
    texto_in = data.get("texto") or data.get("text") or ""
    provider_id = data.get("provider_id") or "lmstudio_local"
    modelo = data.get("modelo") or ""
    temperatura = float(data.get("temperatura", 0.15))

    presets = listar_presets()

    # Buscar el proveedor por ID
    proveedores = cargar_proveedores()
    prov = next((p for p in proveedores if p["id"] == provider_id), None)

    guion_llm = None
    modo = "nlp_local"
    modelo_usado = ""

    if prov:
        # Selección automática de modelo si no se especifica
        if not modelo:
            modelo = (prov.get("modelos_cache") or [""])[0]
        
        logger.info(f"Director IA: proveedor={prov['nombre']} modelo={modelo}")
        guion_llm = await dramatizar_con_proveedor(prov, modelo, texto_in, temperatura)
        modelo_usado = modelo

    if guion_llm and ("[" in guion_llm and "]:" in guion_llm):
        personajes = analizar_personajes(guion_llm)
        mapa_voces, casting = asignar_reparto_inteligente(personajes, presets)
        bloques = parsear_texto_a_bloques(guion_llm, presets, mapa_voces)
        modo = "ia_director"
        return {
            "modo": modo,
            "provider_id": provider_id,
            "proveedor_nombre": prov["nombre"] if prov else "Desconocido",
            "modelo_utilizado": modelo_usado,
            "texto_formateado": guion_llm,
            "personajes": personajes,
            "mapa_voces": mapa_voces,
            "casting": casting,
            "bloques": bloques,
            "mensaje": f"✓ Dramatizado por Director IA ({prov['nombre']} · {modelo_usado}).",
        }

    # Fallback al motor NLP local
    resultado = dramatizar_historia_completa(texto_in, presets)
    resultado["modo"] = "nlp_local"
    resultado["provider_id"] = provider_id
    resultado["modelo_utilizado"] = ""
    resultado["mensaje"] = "✓ Dramatizado con Motor NLP Local (proveedor IA no disponible o sin respuesta válida)."
    return resultado


# --- ENDPOINTS LEGACY (alias compatibilidad hacia atrás) ---
@app.get("/api/lmstudio/modelos")
async def api_lmstudio_modelos(host: Optional[str] = None):
    lm_host = (host or "http://192.168.1.52:1234").strip().rstrip('/')
    if not lm_host.startswith("http://") and not lm_host.startswith("https://"):
        lm_host = f"http://{lm_host}"
        
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            res = await client.get(f"{lm_host}/v1/models")
            if res.status_code == 200:
                data = res.json()
                modelos = [m.get("id") for m in data.get("data", []) if m.get("id")]
                rec = "google/gemma-4-e4b" if "google/gemma-4-e4b" in modelos else (modelos[0] if modelos else "")
                return {
                    "conectado": True, 
                    "host": lm_host, 
                    "modelos": modelos, 
                    "modelo_recomendado": rec,
                    "mensaje": f"Conectado a LM Studio ({len(modelos)} modelos disponibles)"
                }
    except Exception as e:
        logger.debug(f"Fallo al conectar con LM Studio en {lm_host}: {e}")
        
    return {
        "conectado": False, 
        "host": lm_host, 
        "modelos": [], 
        "modelo_recomendado": "",
        "mensaje": f"No se pudo conectar con LM Studio en {lm_host} (comprueba que el servidor esté activo)"
    }

@app.post("/api/lmstudio/dramatizar")
async def api_lmstudio_dramatizar(request: Request):
    data = {}
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            data = await request.json()
        except Exception:
            data = {}
    else:
        try:
            form = await request.form()
            data = dict(form)
        except Exception:
            data = {}
            
    texto_in = data.get("texto") or data.get("text") or ""
    lm_host = (data.get("host") or "http://192.168.1.52:1234").strip().rstrip('/')
    if not lm_host.startswith("http://") and not lm_host.startswith("https://"):
        lm_host = f"http://{lm_host}"
    modelo = data.get("modelo") or "google/gemma-4-e4b"
    
    presets = listar_presets()
    
    # Intentar dramatización con LM Studio (Director de Escena IA)
    guion_llm = None
    try:
        system_prompt = (
            "Eres un Director de Escena y Doblaje teatral experto en español. "
            "Analiza el siguiente texto de audiolibro y clasifica cada fragmento indicando quién habla y su intención/emoción dramática en este formato exacto:\n"
            "[Personaje (Emoción)]: Diálogo\n"
            "[Narrador]: Prosa\n"
            "Las emociones permitidas son: Ira, Susurro, Miedo, Tristeza, Alegría, Pensamiento, Neutro. "
            "Si no hay emoción marcada, usa Neutro. Devuelve SOLO las líneas formateadas sin comentarios adicionales."
        )
        
        async with httpx.AsyncClient(timeout=45.0) as client:
            res = await client.post(
                f"{lm_host}/v1/chat/completions",
                json={
                    "model": modelo,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": texto_in}
                    ],
                    "temperature": 0.15,
                    "max_tokens": 4096
                }
            )
            if res.status_code == 200:
                resp_json = res.json()
                guion_llm = resp_json.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
    except Exception as e_llm:
        logger.warning(f"Aviso: LM Studio no respondió ({e_llm}). Conmutando al motor NLP local...")

    if guion_llm and ("[" in guion_llm and "]:" in guion_llm):
        personajes = analizar_personajes(guion_llm)
        mapa_voces, casting = asignar_reparto_inteligente(personajes, presets)
        bloques = parsear_texto_a_bloques(guion_llm, presets, mapa_voces)
        return {
            "modo": "lm_studio",
            "modelo_utilizado": modelo,
            "texto_formateado": guion_llm,
            "personajes": personajes,
            "mapa_voces": mapa_voces,
            "casting": casting,
            "bloques": bloques,
            "mensaje": f"✓ Auto-dramatización completada con éxito por el Director IA ({modelo})."
        }
        
    # Fallback automático y transparente al Motor Heurístico / NLP Local
    resultado = dramatizar_historia_completa(texto_in, presets)
    resultado["modo"] = "nlp_local"
    resultado["mensaje"] = "✓ Auto-dramatización completada con éxito mediante el Motor NLP Local."
    return resultado

@app.post("/api/audiolibro/hibridar-personaje")
async def api_audiolibro_hibridar_personaje(request: Request):
    data = await request.json()
    personaje = data.get("personaje", "Secundario")
    preset_a = data.get("preset_a")
    preset_b = data.get("preset_b")
    ratio = float(data.get("ratio", 0.5))
    
    presets = listar_presets()
    if not preset_a or not preset_b:
        if len(presets) >= 2:
            preset_a, preset_b = presets[0], presets[1]
        else:
            raise HTTPException(status_code=400, detail="Se requieren al menos 2 presets para hibridar.")
            
    nom_hibrido = f"Hibrido_{re.sub(r'[^a-zA-Z0-9_]', '', personaje)}.wav"
    path_salida = PRESETS_DIR / nom_hibrido
    
    path_a = str(PRESETS_DIR / preset_a)
    path_b = str(PRESETS_DIR / preset_b)
    
    exito = mezclar_hibrido_voces(path_a, path_b, str(path_salida), ratio=ratio)
    if not exito:
        raise HTTPException(status_code=500, detail="Fallo al generar voz híbrida para el personaje.")
        
    return {
        "mensaje": f"Voz híbrida generada para {personaje}",
        "nuevo_preset": nom_hibrido,
        "presets_actualizados": listar_presets()
    }

@app.post("/api/audiolibro/dramatizar")
async def api_audiolibro_dramatizar(request: Request):
    data = {}
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            data = await request.json()
        except Exception:
            data = {}
    else:
        try:
            form = await request.form()
            data = dict(form)
        except Exception:
            data = {}
            
    texto_in = data.get("texto") or data.get("text") or ""
    presets = listar_presets()
    resultado = dramatizar_historia_completa(texto_in, presets)
    return resultado

@app.post("/api/tts")
async def api_tts(body: TTSBody):
    if not body.texto:
        raise HTTPException(status_code=400, detail="El texto está vacío.")
        
    ruta_ref = PRESETS_DIR / body.preset_ref
    if not ruta_ref.exists() or body.preset_ref == "Ninguno":
        presets = listar_presets()
        if not presets:
            raise HTTPException(status_code=400, detail="Debe subir una voz de referencia primero.")
        ruta_ref = PRESETS_DIR / presets[0]

    output_path = BASE_DIR / "output_api.wav"
    success, msg = await tts_service.tts_a_archivo(
        texto=body.texto,
        speaker_wav=str(ruta_ref),
        language=body.idioma,
        output_path=str(output_path),
        temperature=body.temperature,
        repetition_penalty=body.repetition_penalty,
        speed=body.speed
    )
    
    if not success:
        raise HTTPException(status_code=500, detail=f"Síntesis falló: {msg}")
        
    return FileResponse(path=str(output_path), media_type="audio/wav", filename="sintesis.wav")

@app.get("/api/clonacion/progreso")
async def api_clonacion_progreso():
    return PROGRESO_CLONACION

@app.post("/api/clonar-rapido")
async def api_clonar_rapido(
    background_tasks: BackgroundTasks,
    texto: Optional[str] = Form(None),
    text: Optional[str] = Form(None),
    idioma: str = Form("es"),
    temperature: Optional[float] = Form(None),
    temp: Optional[float] = Form(None),
    repetition_penalty: Optional[float] = Form(None),
    rep_pen: Optional[float] = Form(None),
    speed: float = Form(1.0),
    audio_ref: Optional[UploadFile] = File(None),
    audio_subido: Optional[UploadFile] = File(None),
    audio_mic: Optional[UploadFile] = File(None),
    preset_ref: Optional[str] = Form(None),
    preset_seleccionado: Optional[str] = Form(None),
    motor: Optional[str] = Form("xtts"),
    motor_seleccionado: Optional[str] = Form("xtts")
):
    global PROGRESO_CLONACION
    PROGRESO_CLONACION = {"estado": "inicializando", "porcentaje": 10, "mensaje": "Procesando audio de referencia..."}
    
    texto_final = texto if texto is not None else text
    if not texto_final:
        PROGRESO_CLONACION = {"estado": "error", "porcentaje": 0, "mensaje": "El texto es requerido."}
        raise HTTPException(status_code=422, detail="El campo de texto es requerido.")

    temp_final = temperature if temperature is not None else (temp if temp is not None else 0.75)
    rep_pen_final = repetition_penalty if repetition_penalty is not None else (rep_pen if rep_pen is not None else 2.0)
    preset_final = preset_ref if (preset_ref and preset_ref != "Ninguno") else (preset_seleccionado if (preset_seleccionado and preset_seleccionado != "Ninguno") else "Ninguno")
    motor_final = motor if (motor and motor != "xtts") else (motor_seleccionado or "xtts")

    path_ref_in = None
    temp_ref_path = None
    
    ref_file = audio_ref or audio_subido or audio_mic
    
    if ref_file and ref_file.filename:
        temp_ref_path = TEMP_DIR / "temp_clon_upload.wav"
        with open(temp_ref_path, "wb") as f:
            f.write(await ref_file.read())
        path_ref_in = str(temp_ref_path)
        
    ruta_ref = None
    if path_ref_in:
        ruta_ref = str(BASE_DIR / "rapido_ref_clean.wav")
        audio_prep = preprocesar_audio(path_ref_in)
        if audio_prep:
            if len(audio_prep) > 12000:
                audio_prep = audio_prep[:12000]
            audio_prep.export(ruta_ref, format="wav")
        else:
            PROGRESO_CLONACION = {"estado": "error", "porcentaje": 0, "mensaje": "Error preprocesando audio de referencia."}
            raise HTTPException(status_code=400, detail="No se pudo procesar la referencia.")
    elif preset_final and preset_final != "Ninguno":
        ruta_ref = str(PRESETS_DIR / preset_final)
        
    if not ruta_ref or not os.path.exists(ruta_ref):
        PROGRESO_CLONACION = {"estado": "error", "porcentaje": 0, "mensaje": "No hay referencia válida."}
        raise HTTPException(status_code=400, detail="Debe subir muestra o seleccionar preset.")

    PROGRESO_CLONACION = {"estado": "sintetizando", "porcentaje": 50, "mensaje": f"Ejecutando inferencia en GPU ({motor_final.upper()})..."}
    
    output_path = str(BASE_DIR / "output_rapido.wav")
    
    # ⚡ COMPROBACIÓN DE CACHÉ INTELECTUAL SHA256
    params_cache = {"temp": temp_final, "rep_pen": rep_pen_final, "speed": speed, "idioma": idioma}
    hash_key = generar_hash_cache(texto_final, ruta_ref, motor_final, params_cache)
    audio_cached = obtener_audio_cache(hash_key)
    
    if audio_cached:
        shutil.copy(audio_cached, output_path)
        PROGRESO_CLONACION = {"estado": "completado", "porcentaje": 100, "mensaje": "⚡ Recuperado de Caché (0ms)."}
    else:
        success, msg = await tts_service.tts_a_archivo(
            texto=texto_final,
            speaker_wav=ruta_ref,
            language=idioma,
            output_path=output_path,
            temperature=temp_final,
            repetition_penalty=rep_pen_final,
            speed=speed,
            motor=motor_final
        )
        
        if not success:
            PROGRESO_CLONACION = {"estado": "error", "porcentaje": 0, "mensaje": f"Inferencia falló: {msg}"}
            raise HTTPException(status_code=500, detail=msg)
            
        # 🎚️ MASTERIZADO PROFESIONAL EBU R128 (-14 LUFS)
        try:
            audio_obj = AudioSegment.from_wav(output_path)
            audio_mastered = masterizar_audio_pro(audio_obj, modo="podcast")
            audio_mastered.export(output_path, format="wav")
        except Exception as e_master:
            logger.warning(f"Aviso en masterizado EBU R128: {e_master}")
            
        guardar_audio_cache(hash_key, output_path)

    # Limpieza temporal asíncrona
    if temp_ref_path and temp_ref_path.exists():
        try:
            os.remove(temp_ref_path)
        except Exception:
            pass

    PROGRESO_CLONACION = {"estado": "completado", "porcentaje": 100, "mensaje": "Síntesis máster completada con éxito."}
    return FileResponse(path=str(output_path), media_type="audio/wav", filename="clonacion_rapida.wav")

@app.get("/api/tts/stream")
@app.post("/api/tts/stream")
async def api_tts_stream(
    texto: Optional[str] = None,
    text: Optional[str] = None,
    idioma: str = "es",
    motor: str = "xtts",
    preset_ref: str = "Ninguno",
    temperature: float = 0.75,
    speed: float = 1.0
):
    """Transmite audio sintetizado en tiempo real por fragmentos mediante HTTP Streaming."""
    texto_final = texto or text or ""
    if not texto_final:
        raise HTTPException(status_code=400, detail="El parámetro de texto es requerido.")
        
    ruta_ref = PRESETS_DIR / preset_ref if (preset_ref and preset_ref != "Ninguno") else None
    if not ruta_ref or not ruta_ref.exists():
        presets = listar_presets()
        ruta_ref = (PRESETS_DIR / presets[0]) if presets else None

    async def audio_stream_generator():
        async for chunk_bytes in tts_service.stream_tts_chunks(
            texto=texto_final,
            speaker_wav=str(ruta_ref) if ruta_ref else None,
            language=idioma,
            temperature=temperature,
            speed=speed,
            motor=motor
        ):
            yield chunk_bytes

    return StreamingResponse(
        audio_stream_generator(),
        media_type="audio/wav",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )

@app.get("/api/rapido/descargar")
async def descargar_rapido(formato: str = "wav"):
    path = BASE_DIR / "output_rapido.wav"
    if path.exists():
        formato_lower = formato.lower()
        if formato_lower != "wav":
            out_formatted = BASE_DIR / f"output_rapido.{formato_lower}"
            exportar_multiformato(str(path), str(out_formatted), formato=formato_lower)
            media_types = {
                "mp3": "audio/mpeg",
                "aac": "audio/aac",
                "m4a": "audio/mp4",
                "flac": "audio/flac",
                "ogg": "audio/ogg"
            }
            m_type = media_types.get(formato_lower, "audio/wav")
            return FileResponse(path=str(out_formatted), media_type=m_type, filename=f"clonacion_rapida.{formato_lower}")
        return FileResponse(path=str(path), media_type="audio/wav", filename="clonacion_rapida.wav")
    raise HTTPException(status_code=404, detail="Audio no generado.")

@app.post("/api/hibridar")
async def api_hibridar(
    nombre_nuevo: str = Form(...),
    voz_a: str = Form("Ninguno"),
    voz_b: str = Form("Ninguno"),
    voz_c: str = Form("Ninguno"),
    peso_a: float = Form(1.0),
    peso_b: float = Form(1.0),
    peso_c: float = Form(0.0),
    metodo: str = Form("Concatenación Proporcional"),
    aplicar_noise: bool = Form(True),
    aplicar_norm: bool = Form(True),
    ajustar_pitch: float = Form(0.0),
    audio_a_file: Optional[UploadFile] = File(None),
    audio_b_file: Optional[UploadFile] = File(None),
    audio_c_file: Optional[UploadFile] = File(None)
):
    # Guardar temporales si se subieron archivos
    path_a = str(PRESETS_DIR / voz_a) if voz_a != "Ninguno" else None
    path_b = str(PRESETS_DIR / voz_b) if voz_b != "Ninguno" else None
    path_c = str(PRESETS_DIR / voz_c) if voz_c != "Ninguno" else None
    
    temp_files = []
    if audio_a_file and audio_a_file.filename:
        pa = TEMP_DIR / "temp_hib_a.wav"
        with open(pa, "wb") as f:
            f.write(await audio_a_file.read())
        path_a = str(pa)
        temp_files.append(pa)
    if audio_b_file and audio_b_file.filename:
        pb = TEMP_DIR / "temp_hib_b.wav"
        with open(pb, "wb") as f:
            f.write(await audio_b_file.read())
        path_b = str(pb)
        temp_files.append(pb)
    if audio_c_file and audio_c_file.filename:
        pc = TEMP_DIR / "temp_hib_c.wav"
        with open(pc, "wb") as f:
            f.write(await audio_c_file.read())
        path_c = str(pc)
        temp_files.append(pc)

    if not path_a or not path_b:
        raise HTTPException(status_code=400, detail="Se requieren las muestras A y B.")
        
    dest_path, msg = mezclar_hibrido_voces(
        nombre_nuevo=nombre_nuevo,
        ruta_a=path_a, ruta_b=path_b, ruta_c=path_c,
        peso_a=peso_a, peso_b=peso_b, peso_c=peso_c,
        metodo=metodo, aplicar_noise_post=aplicar_noise,
        aplicar_norm_post=aplicar_norm, ajustar_pitch=ajustar_pitch
    )
    
    # Limpiar temporales
    for f in temp_files:
        if f.exists():
            os.remove(f)
            
    if not dest_path:
        raise HTTPException(status_code=500, detail=msg)
        
    return {"mensaje": msg, "presets": listar_presets()}

@app.post("/api/mezclar")
async def api_mezclar(body: MezclarBody):
    path_v = str(PRESETS_DIR / body.audio_voz) if (PRESETS_DIR / body.audio_voz).exists() else str(BASE_DIR / body.audio_voz)
    path_m = str(JINGLES_DIR / body.audio_musica) if (JINGLES_DIR / body.audio_musica).exists() else str(BASE_DIR / body.audio_musica)
    
    dest, msg = aplicar_audio_ducking(path_v, path_m, body.ducking_db, body.musica_vol)
    if not dest:
        raise HTTPException(status_code=500, detail=msg)
    return {"mensaje": msg, "audio_url": "/api/descargar/mezcla"}

@app.get("/api/descargar/mezcla")
async def descargar_mezcla():
    path = BASE_DIR / "output_daw_mezcla.wav"
    if path.exists():
        return FileResponse(path=str(path), media_type="audio/wav", filename="mezcla_daw.wav")
    path_alt = PRESETS_DIR / "output_daw_mezcla.wav"
    if path_alt.exists():
        return FileResponse(path=str(path_alt), media_type="audio/wav", filename="mezcla_daw.wav")
    raise HTTPException(status_code=404, detail="Mezcla no disponible.")

@app.post("/api/doblaje")
async def api_doblaje(body: DoblajeBody):
    path_ref = str(PRESETS_DIR / body.archivo_origen) if (PRESETS_DIR / body.archivo_origen).exists() else str(BASE_DIR / body.archivo_origen)
    if not os.path.exists(path_ref):
        raise HTTPException(status_code=400, detail="Muestra de origen no encontrada.")
        
    ref_limpia = str(TEMP_DIR / "doblaje_ref_clean.wav")
    audio_prep = preprocesar_audio(path_ref)
    if not audio_prep:
        raise HTTPException(status_code=500, detail="Error de preprocesamiento de origen.")
        
    if len(audio_prep) > 12000:
        audio_prep = audio_prep[:12000]
    audio_prep.export(ref_limpia, format="wav")
    
    oraciones = segmentar_oraciones(body.texto)
    clips = []
    
    # Síntesis secuencial por oraciones
    for idx, oracion in enumerate(oraciones):
        temp_file = str(TEMP_DIR / f"dob_{idx}.wav")
        success, msg = await tts_service.tts_a_archivo(
            texto=oracion,
            speaker_wav=ref_limpia,
            language=body.idioma_destino,
            output_path=temp_file
        )
        if success:
            clips.append(AudioSegment.from_wav(temp_file))
            
    if not clips:
        raise HTTPException(status_code=500, detail="Síntesis de doblaje falló.")
        
    audio_final = clips[0]
    silencio = AudioSegment.silent(duration=250)
    for clip in clips[1:]:
        audio_final = audio_final + silencio + clip
        
    output_path = str(BASE_DIR / "output_doblaje.wav")
    audio_final.export(output_path, format="wav")
    
    return {"mensaje": "Doblaje finalizado con éxito.", "audio_url": "/api/descargar/doblaje"}

@app.get("/api/descargar/doblaje")
async def descargar_doblaje():
    path = BASE_DIR / "output_doblaje.wav"
    if path.exists():
        return FileResponse(path=str(path), media_type="audio/wav", filename="doblaje.wav")
    raise HTTPException(status_code=404, detail="Audio de doblaje no disponible.")

# --- LABORATORIO RESTAURACIÓN ---
@app.post("/api/restaurar")
async def api_restaurar(
    aplicar_noise: bool = Form(True),
    aplicar_norm: bool = Form(True),
    aplicar_trim: bool = Form(True),
    max_segundos: int = Form(10),
    archivo_audio: UploadFile = File(...)
):
    temp_upload = TEMP_DIR / "temp_restore_upload.wav"
    with open(temp_upload, "wb") as f:
        f.write(await archivo_audio.read())
        
    audio_limpio = preprocesar_audio(str(temp_upload), aplicar_noise, aplicar_norm, aplicar_trim)
    if temp_upload.exists():
        os.remove(temp_upload)
        
    if not audio_limpio:
        raise HTTPException(status_code=400, detail="No se pudo procesar el audio.")
        
    max_ms = max_segundos * 1000
    if len(audio_limpio) > max_ms:
        audio_limpio = audio_limpio[:max_ms]
        
    output_temp = str(TEMP_DIR / "output_restaurado_temp.wav")
    audio_limpio.export(output_temp, format="wav")
    
    return {"mensaje": "Audio restaurado con éxito.", "temp_path": output_temp}

@app.post("/api/guardar-voz-clonada")
async def api_guardar_voz_clonada(nombre: str = Form(...)):
    path_rapido = BASE_DIR / "output_rapido.wav"
    if not path_rapido.exists():
        raise HTTPException(status_code=400, detail="No se ha sintetizado ningún audio de clonación aún.")
    
    nombre_limpio = "".join(c for c in nombre.replace(" ", "_") if c.isalnum() or c in ("_", "-"))
    dest_path = PRESETS_DIR / f"{nombre_limpio}.wav"
    shutil.copy(path_rapido, dest_path)
    return {"mensaje": f"Voz '{nombre}' guardada con éxito en la biblioteca.", "presets": listar_presets()}

@app.post("/api/guardar-preset")
async def api_guardar_preset(body: RestaurarGuardarBody):
    nombre_limpio = "".join(c for c in body.nombre_preset.replace(" ", "_") if c.isalnum() or c in ("_", "-"))
    dest_path = PRESETS_DIR / f"{nombre_limpio}.wav"
    
    if not os.path.exists(body.ruta_temp):
        raise HTTPException(status_code=400, detail="Muestra temporal no disponible.")
        
    shutil.copy(body.ruta_temp, str(dest_path))
    return {"mensaje": f"Voz '{body.nombre_preset}' guardada exitosamente en la biblioteca."}

@app.post("/api/eliminar-preset")
async def api_eliminar_preset(body: Dict[str, str]):
    preset = body.get("nombre_preset")
    if not preset:
        raise HTTPException(status_code=400, detail="Preset no provisto.")
    _, msg = eliminar_preset(preset)
    return {"mensaje": msg, "presets": listar_presets()}

@app.post("/api/guardar-jingle")
async def api_guardar_jingle(archivo: UploadFile = File(...)):
    pa = TEMP_DIR / archivo.filename
    with open(pa, "wb") as f:
        f.write(await archivo.read())
    _, msg = guardar_nuevo_jingle(str(pa))
    if pa.exists():
        os.remove(pa)
    return {"mensaje": msg, "jingles": listar_jingles()}

# --- INTERACTIVIDAD AUDIOLIBRO ---

@app.post("/api/audiolibro/analizar")
async def api_audiolibro_analizar(request: Request):
    data = {}
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            data = await request.json()
        except Exception:
            data = {}
    else:
        try:
            form = await request.form()
            data = dict(form)
        except Exception:
            data = {}
            
    texto_in = data.get("texto") or data.get("text") or ""
    presets = listar_presets()
    bloques = parsear_texto_a_bloques(texto_in, presets)
    personajes = analizar_personajes(texto_in)
    return {"bloques": bloques, "blocks": bloques, "personajes": personajes}

@app.post("/api/audiolibro/generar-bloque")
async def api_audiolibro_generar_bloque(request: Request):
    data = {}
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            data = await request.json()
        except Exception:
            data = {}
    else:
        try:
            form = await request.form()
            data = dict(form)
        except Exception:
            data = {}

    texto_final = data.get("texto") or data.get("text") or ""
    voz_final = data.get("voz") or data.get("preset_nombre") or "Ninguno"
    idioma_final = data.get("idioma") or "es"
    temp_final = float(data.get("temperature") or data.get("temp") or 0.75)
    rep_pen_final = float(data.get("repetition_penalty") or data.get("rep_pen") or 2.0)
    speed_final = float(data.get("speed") or 1.0)
    block_id_final = int(data.get("block_id") if data.get("block_id") is not None else 0)
    custom_model = data.get("modelo_personalizado") or ""
    
    if not texto_final:
        raise HTTPException(status_code=400, detail="El texto está vacío.")
        
    ruta_voz = PRESETS_DIR / voz_final if voz_final != "Ninguno" else None
    if not ruta_voz or not ruta_voz.exists():
        presets = listar_presets()
        if not presets:
            raise HTTPException(status_code=400, detail="Debe haber voces guardadas en la biblioteca.")
        ruta_voz = PRESETS_DIR / presets[0]
        
    temp_file = str(TEMP_DIR / f"interactive_block_{block_id_final}.wav")
    
    # Intercambio de GPT si es necesario (Hot-Swap)
    if custom_model:
        tts_service.hot_swap_gpt_weights(custom_model)
    
    success, msg = await tts_service.tts_a_archivo(
        texto=texto_final,
        speaker_wav=str(ruta_voz),
        language=idioma_final,
        output_path=temp_file,
        temperature=temp_final,
        repetition_penalty=rep_pen_final,
        speed=speed_final
    )
    
    if not success:
        raise HTTPException(status_code=500, detail=msg)
        
    # Aplicar recorte de silencios VAD
    clip_raw = AudioSegment.from_wav(temp_file)
    clip_limpio = recortar_silencios(clip_raw)
    clip_limpio.export(temp_file, format="wav")
    
    timestamp = int(os.path.getmtime(temp_file))
    return {
        "success": True,
        "audio_path": f"/static/temp_chunks/interactive_block_{block_id_final}.wav?t={timestamp}",
        "audio_path_real": temp_file,
        "block_id": block_id_final,
        "duration_ms": len(clip_limpio)
    }

@app.get("/api/audiolibro/progreso")
async def api_audiolibro_progreso():
    return PROGRESO_AUDIOLIBRO

@app.post("/api/audiolibro/cancelar")
async def api_audiolibro_cancelar():
    global CANCELAR_AUDIOLIBRO
    CANCELAR_AUDIOLIBRO = True
    return {"mensaje": "Cancelación solicitada..."}

# Compilador DAW interactivo asíncrono
async def tarea_compilar_audiolibro(body: CompilarBody):
    global PROGRESO_AUDIOLIBRO, CANCELAR_AUDIOLIBRO
    CANCELAR_AUDIOLIBRO = False
    
    total = len(body.bloques)
    clips = []
    pausas = []
    
    PROGRESO_AUDIOLIBRO = {"estado": "procesando", "porcentaje": 10, "mensaje": f"Compilando secuenciador: 0/{total} bloques..."}
    
    mapa_silencio = {
        'inicio': 0,
        'coma': int(body.sil_coma),
        'punto': int(body.sil_punto),
        'parrafo': int(body.sil_parrafo),
        'maximo': int(body.sil_coma),
    }

    try:
        for idx, bloque in enumerate(body.bloques):
            if CANCELAR_AUDIOLIBRO:
                PROGRESO_AUDIOLIBRO = {"estado": "cancelado", "porcentaje": 0, "mensaje": "Proceso cancelado por el usuario."}
                return
                
            PROGRESO_AUDIOLIBRO = {"estado": "procesando", "porcentaje": int((idx / total) * 90), "mensaje": f"Procesando bloque {idx+1}/{total}..."}
            
            # Si el bloque ya fue generado e interactuado, usar el cache directo
            path_real = bloque.get("audio_path_real")
            if path_real and os.path.exists(path_real):
                clip = AudioSegment.from_wav(path_real)
            else:
                # Si no, sintetizar en el momento con sus parámetros específicos de prosodia
                preset = bloque.get("voz", "Ninguno")
                ruta_ref = PRESETS_DIR / preset if preset != "Ninguno" else None
                if not ruta_ref or not ruta_ref.exists():
                    presets = listar_presets()
                    ruta_ref = PRESETS_DIR / presets[0] if presets else None
                    
                b_id = bloque.get("id", idx)
                temp_file = str(TEMP_DIR / f"interactive_block_{b_id}.wav")
                
                b_temp = float(bloque.get("temperature", body.temp))
                b_rep_pen = float(bloque.get("repetition_penalty", body.rep_pen))
                b_speed = float(bloque.get("speed", body.speed))
                
                success, msg = await tts_service.tts_a_archivo(
                    texto=bloque["texto"],
                    speaker_wav=str(ruta_ref),
                    language=body.idioma,
                    output_path=temp_file,
                    temperature=b_temp,
                    repetition_penalty=b_rep_pen,
                    speed=b_speed
                )
                if not success:
                    raise Exception(f"Fallo al procesar bloque {idx}: {msg}")
                clip = recortar_silencios(AudioSegment.from_wav(temp_file))
                
            clips.append(clip)
            
            # Pausa personalizada o inferida por puntuación
            pausa_custom = bloque.get("pause_after")
            if pausa_custom is not None and int(pausa_custom) >= 0:
                pausas.append(int(pausa_custom))
            else:
                tipo_pausa = 'punto'
                if idx > 0:
                    oraciones_sep = segmentar_con_pausas(body.bloques[idx - 1]["texto"] + " " + bloque["texto"])
                    if len(oraciones_sep) > 1:
                        tipo_pausa = oraciones_sep[1][1]
                pausas.append(mapa_silencio.get(tipo_pausa, int(body.sil_punto)))
            
        if not clips:
            raise Exception("No se generó ningún segmento.")
            
        audio_final = clips[0]
        for i in range(1, len(clips)):
            ms = pausas[i - 1] if i - 1 < len(pausas) else int(body.sil_punto)
            audio_final = audio_final + AudioSegment.silent(duration=ms) + clips[i]
            
        # Masterizado EBU R128 para audiolibros (-16 LUFS)
        try:
            audio_final = masterizar_audio_pro(audio_final, modo="audiolibro")
        except Exception as e_master:
            logger.warning(f"Aviso masterizando audiolibro: {e_master}")
            
        output_file = str(BASE_DIR / "output_wordpress_audiolibro.wav")
        audio_final.export(output_file, format="wav")
        
        PROGRESO_AUDIOLIBRO = {"estado": "completado", "porcentaje": 100, "mensaje": "Audiolibro masterizado EBU R128 con éxito."}
    except Exception as e:
        logger.error(f"Fallo en compilador DAW de audiolibro: {e}")
        PROGRESO_AUDIOLIBRO = {"estado": "error", "porcentaje": 0, "mensaje": f"Fallo crítico: {str(e)}"}

@app.post("/api/audiolibro/compilar")
async def api_audiolibro_compilar(request: Request, background_tasks: BackgroundTasks):
    data = {}
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            data = await request.json()
        except Exception:
            data = {}
    else:
        try:
            form = await request.form()
            data = dict(form)
        except Exception:
            data = {}
            
    bloques = data.get("bloques") or data.get("blocks")
    if not bloques and "blocks_json" in data:
        try:
            bloques = json.loads(data["blocks_json"])
        except Exception:
            bloques = []
            
    if not bloques or not isinstance(bloques, list):
        raise HTTPException(status_code=400, detail="No se proporcionaron bloques válidos para compilar.")
        
    nombre_proyecto = data.get("nombre_proyecto") or "Audiolibro_DAW"
    idioma = data.get("idioma") or "es"
    sil_coma = int(data.get("sil_coma") or data.get("silence_locutor") or 80)
    sil_punto = int(data.get("sil_punto") or data.get("silence_punto_seguido") or 200)
    sil_parrafo = int(data.get("sil_parrafo") or data.get("silence_parrafo") or 450)
    temp = float(data.get("temp") or 0.75)
    rep_pen = float(data.get("rep_pen") or 2.0)
    speed = float(data.get("speed") or 1.0)
    
    comp_obj = CompilarBody(
        nombre_proyecto=nombre_proyecto,
        bloques=bloques,
        sil_coma=sil_coma,
        sil_punto=sil_punto,
        sil_parrafo=sil_parrafo,
        idioma=idioma,
        temp=temp,
        rep_pen=rep_pen,
        speed=speed
    )
    
    background_tasks.add_task(tarea_compilar_audiolibro, comp_obj)
    return {"mensaje": "Bucle de renderizado asíncrono arrancado en GPU.", "download_url": "/api/descargar/audiolibro"}

@app.get("/api/descargar/audiolibro")
async def descargar_audiolibro():
    path = BASE_DIR / "output_wordpress_audiolibro.wav"
    if path.exists():
        return FileResponse(path=str(path), media_type="audio/wav", filename="audiolibro_daw.wav")
    raise HTTPException(status_code=404, detail="Audiolibro no compilado.")

@app.post("/api/audiolibro/compilar-zip")
async def api_audiolibro_compilar_zip(request: Request):
    data = {}
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            data = await request.json()
        except Exception:
            data = {}
    else:
        try:
            form = await request.form()
            data = dict(form)
        except Exception:
            data = {}
            
    bloques = data.get("bloques") or data.get("blocks")
    if not bloques and "blocks_json" in data:
        try:
            bloques = json.loads(data["blocks_json"])
        except Exception:
            bloques = []
            
    if not bloques or not isinstance(bloques, list):
        raise HTTPException(status_code=400, detail="No hay bloques DAW.")
        
    zip_path = str(BASE_DIR / "bloques_audiolibro.zip")
    success = compilar_bloques_a_zip(bloques, zip_path)
    if not success:
        raise HTTPException(status_code=500, detail="Fallo empaquetando archivos.")
    return {"mensaje": "Bloques empaquetados.", "download_url": "/api/descargar/zip"}

@app.get("/api/descargar/zip")
async def descargar_zip():
    path = BASE_DIR / "bloques_audiolibro.zip"
    if path.exists():
        return FileResponse(path=str(path), media_type="application/zip", filename="bloques_wav.zip")
    raise HTTPException(status_code=404, detail="ZIP no generado.")

# --- PROYECTOS ---
@app.post("/api/proyectos/guardar")
async def api_proyectos_guardar(body: ProyectoBody):
    success, msg = guardar_proyecto(body.nombre, body.bloques, body.texto_original)
    if not success:
        raise HTTPException(status_code=500, detail=msg)
    return {"mensaje": msg}

@app.get("/api/proyectos/listar")
async def api_proyectos_listar():
    return {"proyectos": listar_proyectos()}

@app.get("/api/proyectos/cargar/{nombre}")
async def api_proyectos_cargar(nombre: str):
    proyecto = cargar_proyecto(nombre)
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    return proyecto

# --- GENERADOR DE PODCASTS ---
@app.post("/api/podcast")
async def api_podcast(body: PodcastBody):
    lineas = body.texto.strip().split('\n')
    clips = []
    
    try:
        audio_intro = None
        if body.intro_jingle != "Ninguno":
            path_i = JINGLES_DIR / body.intro_jingle
            if path_i.exists():
                audio_intro = AudioSegment.from_file(str(path_i)).fade_out(1000)
                
        audio_outro = None
        if body.outro_jingle != "Ninguno":
            path_o = JINGLES_DIR / body.outro_jingle
            if path_o.exists():
                audio_outro = AudioSegment.from_file(str(path_o)).fade_in(1000)
                
        for idx, linea in enumerate(lineas):
            linea = linea.strip()
            if not linea:
                continue
                
            locutor = "Presentador"
            texto_sint = linea
            
            match = REG_TEATRO.match(linea)
            if match:
                loc = match.group(1).strip().lower()
                if "invitad" in loc or "guest" in loc:
                    locutor = "Invitado"
                texto_sint = match.group(2).strip()
            elif idx % 2 != 0:
                locutor = "Invitado"
                
            preset = body.host_voice if locutor == "Presentador" else body.guest_voice
            ruta_v = PRESETS_DIR / preset
            
            if not ruta_v.exists():
                presets = listar_presets()
                ruta_v = PRESETS_DIR / presets[0]
                
            sub_frases = segmentar_oraciones(texto_sint)
            for s_idx, frase in enumerate(sub_frases):
                t_file = str(TEMP_DIR / f"podcast_{idx}_{s_idx}.wav")
                success, msg = await tts_service.tts_a_archivo(
                    texto=frase,
                    speaker_wav=str(ruta_v),
                    language=body.idioma,
                    output_path=t_file
                )
                if success:
                    clips.append(AudioSegment.from_wav(t_file))
                    
        if not clips:
            raise Exception("No se generó diálogo.")
            
        conversacion = clips[0]
        sil_conversacion = AudioSegment.silent(duration=400)
        for clip in clips[1:]:
            conversacion = conversacion + sil_conversacion + clip
            
        audio_final = conversacion
        if audio_intro:
            audio_final = audio_intro + AudioSegment.silent(duration=500) + audio_final
        if audio_outro:
            audio_final = audio_final + AudioSegment.silent(duration=500) + audio_outro
            
        out_path = str(BASE_DIR / "output_podcast.wav")
        try:
            audio_final = masterizar_audio_pro(audio_final, modo="podcast")
        except Exception as e_m:
            logger.warning(f"Error masterizando podcast: {e_m}")
            
        audio_final.export(out_path, format="wav")
        
        return {"mensaje": "Podcast masterizado EBU R128 con éxito.", "audio_url": "/api/descargar/podcast"}
    except Exception as e:
        logger.error(f"Fallo en generación de podcast: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/descargar/podcast")
async def descargar_podcast():
    path = BASE_DIR / "output_podcast.wav"
    if path.exists():
        return FileResponse(path=str(path), media_type="audio/wav", filename="podcast.wav")
    raise HTTPException(status_code=404, detail="Podcast no disponible.")

# --- ENTRENAMIENTO Y CHECKS ---
@app.get("/api/entrenamiento/modelos")
async def api_entrenamiento_modelos():
    modelos = [os.path.basename(d) for d in glob.glob(str(MODELOS_DIR / "*")) if os.path.isdir(d)]
    return {"modelos": sorted(modelos)}

@app.post("/api/entrenamiento/subir")
async def api_entrenamiento_subir(archivos: List[UploadFile] = File(...)):
    try:
        shutil.rmtree(TRAINING_UPLOADS_DIR, ignore_errors=True)
        TRAINING_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        
        for arch in archivos:
            pa = TRAINING_UPLOADS_DIR / arch.filename
            with open(pa, "wb") as f:
                f.write(await arch.read())
        return {"mensaje": f"Recibidos {len(archivos)} audios de entrenamiento."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fallo al guardar: {e}")

@app.post("/api/entrenamiento/preparar")
async def api_entrenamiento_preparar(body: EntrenarPrepararBody):
    global PROCESO_ENTRENAMIENTO
    if PROCESO_ENTRENAMIENTO and PROCESO_ENTRENAMIENTO.poll() is None:
        raise HTTPException(status_code=400, detail="Ya hay un entrenamiento o dataset en preparación.")
        
    cmd = [
        "python3", "preparar_dataset.py",
        "--input_dir", str(TRAINING_UPLOADS_DIR),
        "--output_dir", str(TRAINING_DATASET_DIR),
        "--whisper_model", body.whisper_model
    ]
    try:
        PROCESO_ENTRENAMIENTO = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"mensaje": "Preparación automática del dataset clínico arrancada en GPU."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/entrenamiento/preparar-estado")
async def api_entrenamiento_preparar_estado():
    if not PROCESO_ENTRENAMIENTO:
        return {"estado": "inactivo"}
    ret = PROCESO_ENTRENAMIENTO.poll()
    if ret is None:
        return {"estado": "procesando"}
    elif ret == 0:
        csv_path = TRAINING_DATASET_DIR / "metadata.csv"
        if csv_path.exists():
            transcripciones = []
            with open(csv_path, "r", encoding="utf-8") as f:
                for line in f.readlines():
                    parts = line.strip().split("|")
                    if len(parts) >= 2:
                        transcripciones.append({"wav": parts[0], "texto": parts[1]})
            return {"estado": "completado", "transcripciones": transcripciones}
        return {"estado": "error", "mensaje": "Metadata.csv no encontrada."}
    else:
        return {"estado": "error", "mensaje": f"Proceso falló con código {ret}."}

@app.post("/api/entrenamiento/guardar-transcripciones")
async def api_entrenamiento_guardar_transcripciones(body: List[Dict[str, str]]):
    csv_path = TRAINING_DATASET_DIR / "metadata.csv"
    try:
        metadata = []
        for item in body:
            wav = item.get("wav")
            texto = item.get("texto", "").replace("\n", " ").replace("|", "-").strip()
            if wav and texto:
                metadata.append(f"{wav}|{texto}|{texto}")
        with open(csv_path, "w", encoding="utf-8") as f:
            f.write("\n".join(metadata) + "\n")
        return {"mensaje": "Transcripciones clínicas del dataset actualizadas con éxito."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/entrenamiento/iniciar")
async def api_entrenamiento_iniciar(body: EntrenarIniciarBody):
    global PROCESO_ENTRENAMIENTO
    if PROCESO_ENTRENAMIENTO and PROCESO_ENTRENAMIENTO.poll() is None:
        raise HTTPException(status_code=400, detail="Ya hay un entrenamiento o dataset en preparación activo.")
        
    prog_file = BASE_DIR / "training_progress.json"
    if prog_file.exists():
        os.remove(prog_file)
        
    out_dir = MODELOS_DIR / body.nombre_modelo
    out_dir.mkdir(parents=True, exist_ok=True)
    
    cmd = [
        "python3", "entrenar_xtts.py",
        "--dataset_dir", str(TRAINING_DATASET_DIR),
        "--output_dir", str(out_dir),
        "--epochs", str(body.epochs),
        "--batch_size", str(body.batch_size),
        "--lr", str(body.lr)
    ]
    try:
        PROCESO_ENTRENAMIENTO = subprocess.Popen(cmd)
        return {"mensaje": f"Bucle de Fine-Tuning neural '{body.nombre_modelo}' arrancado."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/entrenamiento/estado")
async def api_entrenamiento_estado():
    prog_file = BASE_DIR / "training_progress.json"
    if not prog_file.exists():
        if PROCESO_ENTRENAMIENTO and PROCESO_ENTRENAMIENTO.poll() is None:
            return {"estado": "entrenando", "mensaje": "Entrenador iniciado, esperando primer feedback...", "porcentaje": 0}
        return {"estado": "inactivo"}
        
    try:
        with open(prog_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"estado": "entrenando", "mensaje": "Leyendo telemetría...", "porcentaje": 0}

@app.post("/api/entrenamiento/cancelar")
async def api_entrenamiento_cancelar():
    global PROCESO_ENTRENAMIENTO
    if PROCESO_ENTRENAMIENTO and PROCESO_ENTRENAMIENTO.poll() is None:
        PROCESO_ENTRENAMIENTO.terminate()
        PROCESO_ENTRENAMIENTO.wait()
        PROCESO_ENTRENAMIENTO = None
        
        # Guardar estado de progreso
        prog_file = BASE_DIR / "training_progress.json"
        with open(prog_file, "w", encoding="utf-8") as f:
            import json
            json.dump({"estado": "cancelado", "mensaje": "Entrenamiento cancelado por el usuario.", "porcentaje": 0}, f)
            
        return {"mensaje": "Entrenamiento cancelado con éxito."}
    return {"mensaje": "No hay ningún entrenamiento activo."}

# =============================================================================
# VibeVoice-ASR — ENDPOINTS DE TRANSCRIPCIÓN Y VERIFICACIÓN TTS
# =============================================================================

@app.get("/api/asr/estado")
async def api_asr_estado():
    """
    Devuelve el estado actual del servicio ASR (cargado, dispositivo, VRAM usada).
    """
    return asr_service.obtener_estado()


@app.post("/api/asr/liberar")
async def api_asr_liberar():
    """
    Libera el modelo ASR de la memoria VRAM/RAM bajo demanda.
    """
    asr_service.liberar_memoria()
    return {"mensaje": "Modelo ASR liberado de memoria correctamente."}


@app.post("/api/asr/transcribir")
async def api_asr_transcribir(
    audio: UploadFile = File(...),
    hotwords: Optional[str] = Form(None),
    background_tasks: BackgroundTasks = BackgroundTasks()
):
    """
    Transcribe un fichero de audio usando VibeVoice-ASR-HF.
    Devuelve segmentos estructurados: speaker + timestamps + texto.

    - **audio**: Fichero WAV, MP3, FLAC u OGG.
    - **hotwords**: Términos clave para guiar el reconocimiento (opcional).
    """
    # Guardar audio subido en temporal
    sufijo = Path(audio.filename).suffix if audio.filename else ".wav"
    with tempfile.NamedTemporaryFile(delete=False, suffix=sufijo, dir=str(TEMP_DIR)) as tmp:
        contenido = await audio.read()
        tmp.write(contenido)
        ruta_tmp = tmp.name

    try:
        resultado = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: asr_service.transcribir_audio(ruta_tmp, hotwords)
        )
        return resultado
    except Exception as e:
        logger.error(f"[ASR] Error en /api/asr/transcribir: {e}")
        raise HTTPException(status_code=500, detail=f"Error de transcripción: {str(e)}")
    finally:
        try:
            os.unlink(ruta_tmp)
        except Exception:
            pass


@app.post("/api/asr/verificar-tts")
async def api_asr_verificar_tts(
    audio: UploadFile = File(...),
    texto_original: str = Form(...),
    hotwords: Optional[str] = Form(None),
):
    """
    Verifica la fidelidad de un audio TTS comparándolo con el texto original.
    Devuelve un score de similitud (0–1), WER y diferencias destacadas.

    - **audio**: Fichero de audio generado por TTS (WAV, MP3, etc.).
    - **texto_original**: El texto fuente que se usó para generar el TTS.
    - **hotwords**: Términos clave opcionales para mejorar el reconocimiento.
    """
    sufijo = Path(audio.filename).suffix if audio.filename else ".wav"
    with tempfile.NamedTemporaryFile(delete=False, suffix=sufijo, dir=str(TEMP_DIR)) as tmp:
        contenido = await audio.read()
        tmp.write(contenido)
        ruta_tmp = tmp.name

    try:
        resultado = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: asr_service.verificar_fidelidad(texto_original, ruta_tmp, hotwords)
        )
        return resultado
    except Exception as e:
        logger.error(f"[ASR] Error en /api/asr/verificar-tts: {e}")
        raise HTTPException(status_code=500, detail=f"Error de verificación: {str(e)}")
    finally:
        try:
            os.unlink(ruta_tmp)
        except Exception:
            pass


if __name__ == "__main__":
    import uvicorn
    from src import PORT, HOST
    logger.info(f"🚀 Iniciando servidor de producción de Uvicorn en http://{HOST}:{PORT}...")
    uvicorn.run("app:app", host=HOST, port=PORT, reload=False)
