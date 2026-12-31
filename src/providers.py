"""
providers.py — Gestor de Proveedores IA Multi-Plataforma
Soporte: LM Studio, OpenAI, Anthropic, OpenAI-compatible (Ollama, Groq, Mistral, Together...)
"""
import json
import uuid
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)

PROVIDERS_FILE = Path(__file__).parent.parent / "providers.json"

SYSTEM_PROMPT_DIRECTOR = (
    "Eres un Director de Escena y Doblaje teatral experto en español. "
    "Analiza el siguiente texto de audiolibro y clasifica cada fragmento indicando quién habla "
    "y su intención/emoción dramática en este formato exacto:\n"
    "[Personaje (Emoción)]: Diálogo\n"
    "[Narrador]: Prosa narrativa\n"
    "Las emociones permitidas son exactamente: Ira, Susurro, Miedo, Tristeza, Alegría, Pensamiento, Neutro. "
    "Si no hay emoción clara, usa Neutro. "
    "Devuelve SOLO las líneas formateadas, sin comentarios, sin explicaciones, sin texto adicional."
)

# Plantillas de proveedores predefinidos
PROVIDER_TEMPLATES = {
    "lmstudio": {
        "nombre": "LM Studio (Local)",
        "tipo": "lmstudio",
        "host": "http://192.168.1.52:1234",
        "api_key": "",
        "modelos_cache": [],
        "activo": True,
    },
    "openai": {
        "nombre": "OpenAI",
        "tipo": "openai",
        "host": "https://api.openai.com/v1",
        "api_key": "",
        "modelos_cache": ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "gpt-3.5-turbo"],
        "activo": True,
    },
    "anthropic": {
        "nombre": "Anthropic Claude",
        "tipo": "anthropic",
        "host": "https://api.anthropic.com",
        "api_key": "",
        "modelos_cache": [
            "claude-opus-4-5",
            "claude-sonnet-4-5",
            "claude-haiku-3-5",
            "claude-3-opus-20240229",
        ],
        "activo": True,
    },
    "custom_openai": {
        "nombre": "API Custom (OpenAI-compatible)",
        "tipo": "custom_openai",
        "host": "http://localhost:11434/v1",
        "api_key": "",
        "modelos_cache": [],
        "activo": True,
    },
}


def _proveedores_por_defecto() -> List[Dict[str, Any]]:
    """Devuelve la lista inicial con LM Studio como único proveedor."""
    return [
        {
            "id": "lmstudio_local",
            **PROVIDER_TEMPLATES["lmstudio"],
        }
    ]


def cargar_proveedores() -> List[Dict[str, Any]]:
    """Carga los proveedores desde providers.json. Si no existe, lo crea con el default."""
    if not PROVIDERS_FILE.exists():
        proveedores = _proveedores_por_defecto()
        guardar_proveedores(proveedores)
        return proveedores
    try:
        with open(PROVIDERS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                # Asegurar que todos tienen id
                for p in data:
                    if "id" not in p:
                        p["id"] = str(uuid.uuid4())[:8]
                    if "modelos_cache" not in p:
                        p["modelos_cache"] = []
                return data
    except Exception as e:
        logger.warning(f"Error al cargar providers.json: {e}. Usando defaults.")
    return _proveedores_por_defecto()


def guardar_proveedores(proveedores: List[Dict[str, Any]]) -> None:
    """Persiste la lista de proveedores en providers.json."""
    try:
        with open(PROVIDERS_FILE, "w", encoding="utf-8") as f:
            json.dump(proveedores, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"Error al guardar providers.json: {e}")


def crear_proveedor(datos: Dict[str, Any]) -> Dict[str, Any]:
    """Crea un nuevo proveedor y lo persiste."""
    proveedores = cargar_proveedores()
    nuevo = {
        "id": str(uuid.uuid4())[:8],
        "nombre": datos.get("nombre", "Nuevo Proveedor"),
        "tipo": datos.get("tipo", "custom_openai"),
        "host": datos.get("host", "").strip().rstrip("/"),
        "api_key": datos.get("api_key", ""),
        "modelos_cache": datos.get("modelos_cache", []),
        "activo": datos.get("activo", True),
    }
    proveedores.append(nuevo)
    guardar_proveedores(proveedores)
    return nuevo


def actualizar_proveedor(provider_id: str, datos: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Actualiza un proveedor existente."""
    proveedores = cargar_proveedores()
    for p in proveedores:
        if p["id"] == provider_id:
            campos_permitidos = ["nombre", "tipo", "host", "api_key", "activo", "modelos_cache"]
            for campo in campos_permitidos:
                if campo in datos:
                    val = datos[campo]
                    if campo == "host" and isinstance(val, str):
                        val = val.strip().rstrip("/")
                    p[campo] = val
            guardar_proveedores(proveedores)
            return p
    return None


def eliminar_proveedor(provider_id: str) -> bool:
    """Elimina un proveedor por su ID."""
    proveedores = cargar_proveedores()
    nuevos = [p for p in proveedores if p["id"] != provider_id]
    if len(nuevos) == len(proveedores):
        return False
    guardar_proveedores(nuevos)
    return True


async def obtener_modelos_proveedor(proveedor: Dict[str, Any]) -> Dict[str, Any]:
    """
    Consulta la lista de modelos disponibles para un proveedor dado.
    Devuelve dict con conectado, modelos y modelo_recomendado.
    """
    tipo = proveedor.get("tipo", "lmstudio")
    host = proveedor.get("host", "").rstrip("/")
    api_key = proveedor.get("api_key", "")

    headers = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    # Anthropic no tiene un endpoint /v1/models estándar — usamos cache o lista conocida
    if tipo == "anthropic":
        modelos_conocidos = proveedor.get("modelos_cache") or [
            "claude-opus-4-5",
            "claude-sonnet-4-5",
            "claude-haiku-3-5",
            "claude-3-opus-20240229",
            "claude-3-sonnet-20240229",
        ]
        # Verificar conectividad básica
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                test_headers = {
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                }
                # Petición mínima para verificar la key
                r = await client.post(
                    f"{host}/v1/messages",
                    headers=test_headers,
                    json={
                        "model": modelos_conocidos[0],
                        "max_tokens": 1,
                        "messages": [{"role": "user", "content": "test"}],
                    },
                )
                conectado = r.status_code in (200, 400, 529)  # 400 = bad req pero key ok
        except Exception:
            conectado = bool(api_key)  # Si tiene key asumimos configurado aunque sin red
        return {
            "conectado": conectado,
            "modelos": modelos_conocidos,
            "modelo_recomendado": modelos_conocidos[0],
        }

    # OpenAI y OpenAI-compatible (LM Studio, Ollama, Groq, Mistral, etc.)
    endpoint = f"{host}/v1/models" if not host.endswith("/v1") else f"{host}/models"
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            r = await client.get(endpoint, headers=headers)
            if r.status_code == 200:
                data = r.json()
                modelos = []
                for m in data.get("data", []):
                    mid = m.get("id") or m.get("name") or ""
                    if mid:
                        modelos.append(mid)
                # Ordenar: primero los más capaces (heurístico por nombre)
                modelos.sort(key=lambda x: (
                    0 if any(k in x.lower() for k in ["gpt-4o", "gemma-4", "llama-3"]) else 1,
                    x
                ))
                recomendado = modelos[0] if modelos else ""
                return {"conectado": True, "modelos": modelos, "modelo_recomendado": recomendado}
    except Exception as e:
        logger.debug(f"Fallo al obtener modelos de {host}: {e}")

    modelos_cache = proveedor.get("modelos_cache", [])
    return {
        "conectado": False,
        "modelos": modelos_cache,
        "modelo_recomendado": modelos_cache[0] if modelos_cache else "",
    }


async def dramatizar_con_proveedor(
    proveedor: Dict[str, Any],
    modelo: str,
    texto: str,
    temperatura: float = 0.15,
    max_tokens: int = 4096,
) -> Optional[str]:
    """
    Envía el texto al proveedor indicado y devuelve el guion dramatizado.
    Devuelve None si falla (el llamador debe hacer fallback al NLP local).
    """
    tipo = proveedor.get("tipo", "lmstudio")
    host = proveedor.get("host", "").rstrip("/")
    api_key = proveedor.get("api_key", "")

    if tipo == "anthropic":
        return await _dramatizar_anthropic(host, api_key, modelo, texto, temperatura, max_tokens)
    else:
        # LM Studio, OpenAI, custom_openai — todos hablan OpenAI-compat
        return await _dramatizar_openai_compat(host, api_key, modelo, texto, temperatura, max_tokens)


async def _dramatizar_openai_compat(
    host: str,
    api_key: str,
    modelo: str,
    texto: str,
    temperatura: float,
    max_tokens: int,
) -> Optional[str]:
    endpoint = f"{host}/v1/chat/completions" if not host.endswith("/v1") else f"{host}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            r = await client.post(
                endpoint,
                headers=headers,
                json={
                    "model": modelo,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT_DIRECTOR},
                        {"role": "user", "content": texto},
                    ],
                    "temperature": temperatura,
                    "max_tokens": max_tokens,
                },
            )
            if r.status_code == 200:
                guion = r.json().get("choices", [{}])[0].get("message", {}).get("content", "").strip()
                return guion if guion else None
            else:
                logger.warning(f"Proveedor {host} respondió {r.status_code}: {r.text[:200]}")
    except Exception as e:
        logger.warning(f"Error en _dramatizar_openai_compat ({host}): {e}")
    return None


async def _dramatizar_anthropic(
    host: str,
    api_key: str,
    modelo: str,
    texto: str,
    temperatura: float,
    max_tokens: int,
) -> Optional[str]:
    endpoint = f"{host}/v1/messages"
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            r = await client.post(
                endpoint,
                headers=headers,
                json={
                    "model": modelo,
                    "max_tokens": max_tokens,
                    "system": SYSTEM_PROMPT_DIRECTOR,
                    "messages": [{"role": "user", "content": texto}],
                    "temperature": temperatura,
                },
            )
            if r.status_code == 200:
                content = r.json().get("content", [])
                texto_resp = "".join(c.get("text", "") for c in content if c.get("type") == "text").strip()
                return texto_resp if texto_resp else None
            else:
                logger.warning(f"Anthropic respondió {r.status_code}: {r.text[:200]}")
    except Exception as e:
        logger.warning(f"Error en _dramatizar_anthropic: {e}")
    return None
