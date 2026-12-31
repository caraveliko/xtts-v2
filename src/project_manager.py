# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — Project & Library Manager Module
Persistencia de proyectos DAW, empaquetado ZIP y gestión de biblioteca física (presets y jingles).
"""

import os
import glob
import json
import shutil
import zipfile
from typing import List, Dict, Any, Tuple, Optional
from src import logger, PRESETS_DIR, JINGLES_DIR, TEMP_DIR, BASE_DIR
from src.audio_processor import preprocesar_audio

# --- DIRECTORIO DE PROYECTOS ---
PROYECTOS_DIR = BASE_DIR / "proyectos"
PROYECTOS_DIR.mkdir(parents=True, exist_ok=True)

def listar_presets() -> List[str]:
    """Retorna una lista ordenada de nombres de archivo de voz (presets) guardados."""
    archivos = glob.glob(str(PRESETS_DIR / "*.wav"))
    presets = [os.path.basename(f) for f in archivos]
    return sorted(presets)

def listar_jingles() -> List[str]:
    """Retorna una lista ordenada de nombres de archivo de jingles (música de fondo)."""
    archivos = glob.glob(str(JINGLES_DIR / "*.*"))
    jingles = [os.path.basename(f) for f in archivos]
    return sorted(jingles)

def limpiar_directorios_temporales() -> None:
    """Elimina de forma recursiva los fragmentos de audio temporales generados en el servidor."""
    try:
        chunks = glob.glob(str(TEMP_DIR / "*.*"))
        for chunk in chunks:
            if os.path.exists(chunk):
                os.remove(chunk)
        logger.info("Fragmentos temporales limpiados con éxito.")
    except Exception as e:
        logger.error(f"Error limpiando directorio temporal: {e}")

def guardar_nuevo_preset(nombre: str, lista_archivos: List[str]) -> Tuple[Optional[str], str]:
    """Procesa y une múltiples clips de voz para guardar un nuevo preset consolidado a la biblioteca."""
    if not nombre:
        return None, "Error: Debes ingresar un nombre para la voz."
    if not lista_archivos:
        return None, "Error: Sube al menos un archivo de audio."
        
    nombre_limpio = "".join(c for c in nombre.replace(" ", "_") if c.isalnum() or c in ("_", "-"))
    dest_path = os.path.join(PRESETS_DIR, f"{nombre_limpio}.wav")
    
    try:
        from pydub import AudioSegment
        clips_procesados = []
        for file_path in lista_archivos:
            clip = preprocesar_audio(file_path)
            if clip:
                clips_procesados.append(clip)
                
        if not clips_procesados:
            return None, "Error: Ninguna muestra pudo ser procesada."
            
        silencio_corto = AudioSegment.silent(duration=100)
        audio_final = clips_procesados[0]
        for clip in clips_procesados[1:]:
            audio_final = audio_final + silencio_corto + clip
            
        if len(audio_final) > 14000:
            audio_final = audio_final[:14000]
            
        audio_final = audio_final.set_channels(1)
        audio_final.export(dest_path, format="wav")
        
        return dest_path, f"Voz '{nombre}' procesada y guardada con éxito a partir de {len(clips_procesados)} muestra(s)."
    except Exception as e:
        logger.error(f"Error al guardar nuevo preset '{nombre}': {e}")
        return None, f"Error al preprocesar y guardar la voz: {str(e)}"

def guardar_nuevo_jingle(archivo_path: str) -> Tuple[Optional[str], str]:
    """Copia físicamente un archivo de música de fondo a la biblioteca de jingles."""
    if not archivo_path or not os.path.exists(archivo_path):
        return None, "Error: Sube un archivo de audio WAV o MP3."
    try:
        filename = os.path.basename(archivo_path)
        dest_path = os.path.join(JINGLES_DIR, filename)
        shutil.copy(archivo_path, dest_path)
        return dest_path, f"Jingle '{filename}' guardado con éxito."
    except Exception as e:
        logger.error(f"Error al guardar jingle '{archivo_path}': {e}")
        return None, f"Error al guardar el jingle: {str(e)}"

def eliminar_preset(nombre_preset: str) -> Tuple[Optional[str], str]:
    """Elimina permanentemente un preset de voz de la biblioteca de forma segura."""
    if not nombre_preset or nombre_preset == "Ninguno":
        return None, "Error: Selecciona una voz válida para eliminar."
        
    nombre_seguro = os.path.basename(nombre_preset)
    ruta_archivo = os.path.join(PRESETS_DIR, nombre_seguro)
    try:
        if os.path.exists(ruta_archivo) and os.path.abspath(ruta_archivo).startswith(str(PRESETS_DIR)):
            os.remove(ruta_archivo)
            return None, f"Voz '{nombre_seguro}' eliminada con éxito."
        return None, "Error: El archivo de voz seleccionado no existe."
    except Exception as e:
        logger.error(f"Error eliminando preset '{nombre_seguro}': {e}")
        return None, f"Error al eliminar la voz: {str(e)}"

# --- LÓGICA DE PROYECTOS DAW ---

def guardar_proyecto(nombre: str, bloques: List[Dict[str, Any]], texto_original: str) -> Tuple[bool, str]:
    """Persiste en un archivo JSON el estado de los bloques y el texto del DAW."""
    if not nombre:
        return False, "Error: El nombre del proyecto está vacío."
    try:
        nombre_limpio = "".join(c for c in os.path.basename(nombre).replace(" ", "_") if c.isalnum() or c in ("_", "-"))
        path_proyecto = PROYECTOS_DIR / f"{nombre_limpio}.json"
        
        datos = {
            "nombre": nombre,
            "texto_original": texto_original,
            "bloques": bloques
        }
        
        with open(path_proyecto, "w", encoding="utf-8") as f:
            json.dump(datos, f, indent=4, ensure_ascii=False)
            
        return True, f"Proyecto '{nombre}' guardado exitosamente."
    except Exception as e:
        logger.error(f"Error guardando proyecto '{nombre}': {e}")
        return False, f"Error al guardar el proyecto: {str(e)}"

def listar_proyectos() -> List[str]:
    """Retorna la lista de proyectos DAW guardados."""
    archivos = glob.glob(str(PROYECTOS_DIR / "*.json"))
    proyectos = [os.path.basename(f).replace(".json", "") for f in archivos]
    return sorted(proyectos)

def cargar_proyecto(nombre: str) -> Optional[Dict[str, Any]]:
    """Carga y retorna el JSON estructurado de un proyecto DAW."""
    try:
        nombre_seguro = os.path.basename(nombre)
        nombre_limpio = "".join(c for c in nombre_seguro.replace(" ", "_") if c.isalnum() or c in ("_", "-"))
        path_proyecto = PROYECTOS_DIR / f"{nombre_limpio}.json"
        
        if not path_proyecto.exists() or not os.path.abspath(path_proyecto).startswith(str(PROYECTOS_DIR)):
            return None
            
        with open(path_proyecto, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"Error cargando proyecto '{nombre}': {e}")
        return None

def compilar_bloques_a_zip(bloques: List[Dict[str, Any]], output_zip_path: str) -> bool:
    """Comprime todos los bloques de audio sintetizados existentes en un único archivo ZIP para su descarga."""
    try:
        with zipfile.ZipFile(output_zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for idx, bloque in enumerate(bloques):
                audio_path = bloque.get("audio_path")
                if audio_path and os.path.exists(audio_path):
                    # Formatear nombre del fragmento en el ZIP
                    texto_resumen = "".join(c for c in bloque["texto"][:15].replace(" ", "_") if c.isalnum() or c == "_")
                    filename_in_zip = f"bloque_{idx:03d}_{bloque['personaje_tag']}_{texto_resumen}.wav"
                    zipf.write(audio_path, arcname=filename_in_zip)
        return True
    except Exception as e:
        logger.error(f"Error compilando ZIP de audiolibro: {e}")
        return False
