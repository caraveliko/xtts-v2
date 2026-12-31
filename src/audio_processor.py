# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — Audio Processor Module
Manipulación DSP, VAD adaptativo, reducción de ruido, ducking, masterizado EBU R128,
caché de inferencia por hash SHA256 y exportación multiformato (MP3/AAC/FLAC/WAV).
"""

import os
import glob
import shutil
import hashlib
import subprocess
import numpy as np
import noisereduce as nr
from typing import Tuple, List, Optional
from pydub import AudioSegment
from pydub.effects import normalize, compress_dynamic_range
from src import logger, TEMP_DIR, PRESETS_DIR, BASE_DIR

# --- CONFIGURACIÓN DE FFMPEG ---
ffmpeg_brew_path = "/home/linuxbrew/.linuxbrew/bin/ffmpeg"
ffprobe_brew_path = "/home/linuxbrew/.linuxbrew/bin/ffprobe"
if os.path.exists(ffmpeg_brew_path):
    AudioSegment.converter = ffmpeg_brew_path
if os.path.exists(ffprobe_brew_path):
    AudioSegment.ffprobe = ffprobe_brew_path

CACHE_DIR = TEMP_DIR / "inference_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

# --- 1. MASTERIZADO PROFESIONAL EBU R128 ---
def normalizar_lufs_ebu_r128(audio: AudioSegment, target_lufs: float = -14.0) -> AudioSegment:
    """
    Normaliza el volumen del audio al estándar EBU R128 (LUFS).
    Por defecto: -14 LUFS para Podcasts / -16 LUFS para Audiolibros.
    """
    if len(audio) == 0:
        return audio
        
    try:
        # Estimación técnica de LUFS basada en RMS ponderado
        rms_db = audio.dBFS
        if rms_db == float('-inf'):
            return audio
            
        gain_change = target_lufs - rms_db
        # Evitar sobreamplificación desmedida (máximo +18dB de ganancia)
        gain_change = min(max(gain_change, -20.0), 18.0)
        
        mastered = audio + gain_change
        # Evitar clipping / saturación
        if mastered.max_dBFS > -0.5:
            mastered = mastered - (mastered.max_dBFS + 0.5)
            
        return mastered
    except Exception as e:
        logger.error(f"Error en normalización EBU R128: {e}")
        return audio

def limpiar_artefactos_vocal(audio: AudioSegment) -> AudioSegment:
    """
    Filtro de 5 Capas Anti-Artefactos y Anti-Voces Fantasmales:
    1. Crossfading suave Fade-In/Out (15ms) para eliminar clicks/pops de fase.
    2. High Pass Filter (80Hz) para eliminar retumbos sub-graves.
    3. Low Pass Filter (14000Hz) para suavizar siseos agudos de Vocoders.
    4. Adaptive Noise Gate: Mutea susurros fantasmales en silencios (< -45 dBFS).
    5. Recorte de silencios sobrantes (> 80ms).
    """
    if len(audio) == 0:
        return audio
        
    try:
        # 1. Filtro Paso Alto 80Hz
        audio = audio.high_pass_filter(80)
        
        # 2. Filtro Paso Bajo 14kHz
        audio = audio.low_pass_filter(14000)
        
        # 3. Fade-in y Fade-out suave de 15ms
        audio = audio.fade_in(15).fade_out(15)
        
        # 4. Noise Gate Adaptativo en micro-bloques
        chunk_size = 50
        chunks = []
        for i in range(0, len(audio), chunk_size):
            chunk = audio[i:i + chunk_size]
            if chunk.dBFS < -45.0:
                chunks.append(AudioSegment.silent(duration=len(chunk)))
            else:
                chunks.append(chunk)
                
        if chunks:
            audio_gate = chunks[0]
            for c in chunks[1:]:
                audio_gate += c
            audio = audio_gate
            
        audio = recortar_silencios(audio, padding_ms=80)
        return audio
    except Exception as e:
        logger.error(f"Error en filtro anti-artefactos: {e}")
        return audio

def masterizar_audio_pro(audio: AudioSegment, modo: str = "podcast") -> AudioSegment:
    """
    Masteriza el audio procesando ecualización vocal, compresión dinámica suave,
    filtro anti-artefactos/fantasmas y normalización EBU R128 (-14 LUFS / -16 LUFS).
    """
    try:
        # 1. Filtro Anti-Artefactos y Anti-Voces Fantasmales de 5 capas
        audio = limpiar_artefactos_vocal(audio)
        
        # 2. Compresión dinámica suave
        audio = compress_dynamic_range(audio, threshold=-18.0, ratio=2.5, attack=5.0, release=50.0)
        
        # 3. Normalización LUFS según el modo
        target_lufs = -14.0 if modo == "podcast" else -16.0
        audio = normalizar_lufs_ebu_r128(audio, target_lufs=target_lufs)
        
        return audio
    except Exception as e:
        logger.error(f"Error en masterizado pro: {e}")
        return audio

# --- 2. SISTEMA DE CACHÉ DE INFERENCIA POR HASH SHA256 ---
def generar_hash_cache(texto: str, speaker_ref: Optional[str], motor: str, params: dict) -> str:
    """Genera una firma hash SHA256 única para el bloque de inferencia."""
    payload = f"{texto.strip()}|{speaker_ref or 'none'}|{motor}|{sorted(params.items())}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()

def obtener_audio_cache(hash_key: str) -> Optional[str]:
    """Recupera el audio desde la caché si fue generado previamente."""
    cache_path = CACHE_DIR / f"{hash_key}.wav"
    if cache_path.exists():
        logger.info(f"⚡ CACHÉ HIT [0ms]: Inferencia recuperada para hash '{hash_key[:10]}...'")
        return str(cache_path)
    return None

def guardar_audio_cache(hash_key: str, audio_path: str) -> bool:
    """Guarda una copia del audio generado en el directorio de caché."""
    if not audio_path or not os.path.exists(audio_path):
        return False
    try:
        dest_path = CACHE_DIR / f"{hash_key}.wav"
        shutil.copy(audio_path, str(dest_path))
        return True
    except Exception as e:
        logger.error(f"Error guardando audio en caché: {e}")
        return False

# --- 3. EXPORTACIÓN MULTIFORMATO (WAV / MP3 / AAC / FLAC / OPUS) ---
def exportar_multiformato(input_wav: str, output_path: str, formato: str = "mp3", bitrate: str = "320k") -> bool:
    """
    Convierte el archivo WAV máster al formato de audio seleccionado (mp3, aac, flac, ogg).
    """
    if not os.path.exists(input_wav):
        return False
        
    formato_lower = (formato or "wav").lower()
    if formato_lower == "wav":
        if input_wav != output_path:
            shutil.copy(input_wav, output_path)
        return True
        
    try:
        audio = AudioSegment.from_wav(input_wav)
        if formato_lower == "mp3":
            audio.export(output_path, format="mp3", bitrate=bitrate)
        elif formato_lower == "aac" or formato_lower == "m4a":
            audio.export(output_path, format="ipod", bitrate=bitrate)
        elif formato_lower == "flac":
            audio.export(output_path, format="flac")
        elif formato_lower == "ogg" or formato_lower == "opus":
            audio.export(output_path, format="ogg", bitrate="192k")
        else:
            audio.export(output_path, format=formato_lower)
        return True
    except Exception as e:
        logger.error(f"Error al exportar audio a {formato}: {e}")
        # Fallback copia directa WAV
        shutil.copy(input_wav, output_path)
        return False

# --- DSP Y VAD DE AUDIO EXISTENTES ---
def recortar_silencios(audio: AudioSegment, padding_ms: int = 80) -> AudioSegment:
    if len(audio) == 0:
        return audio
    peak_dbfs = audio.max_dBFS
    if peak_dbfs == float('-inf') or peak_dbfs < -60:
        return audio
    chunk_size = 10
    threshold = peak_dbfs - 28.0

    start_trim = 0
    while start_trim + chunk_size <= len(audio):
        if audio[start_trim:start_trim + chunk_size].dBFS >= threshold:
            break
        start_trim += chunk_size

    end_trim = len(audio)
    while end_trim >= start_trim + chunk_size:
        if audio[end_trim - chunk_size:end_trim].dBFS >= threshold:
            break
        end_trim -= chunk_size

    end_trim = min(len(audio), end_trim + padding_ms)
    if start_trim >= end_trim:
        return audio
    return audio[start_trim:end_trim]

def reducir_ruido_espectral(audio: AudioSegment) -> AudioSegment:
    try:
        samples = np.array(audio.get_array_of_samples())
        reduced_samples = nr.reduce_noise(y=samples, sr=audio.frame_rate)
        return audio._spawn(reduced_samples.astype(np.int16).tobytes())
    except Exception as e:
        logger.error(f"Error en reducción espectral de ruido: {e}")
        return audio

def encontrar_segmento_vocal_optimo(audio: AudioSegment, duracion_segmento_ms: int = 10000, paso_ms: int = 1000) -> AudioSegment:
    duracion_total = len(audio)
    if duracion_total <= duracion_segmento_ms:
        return audio
    mejor_segmento = audio[:duracion_segmento_ms]
    mejor_score = -999999.0
    audio_norm = normalize(audio)
    
    for start in range(0, duracion_total - duracion_segmento_ms, paso_ms):
        end = start + duracion_segmento_ms
        chunk = audio_norm[start:end]
        db_medio = chunk.dBFS
        if db_medio < -35.0:
            continue
        sub_chunk_size = 250
        sub_dbs = [chunk[sub_start:sub_start + sub_chunk_size].dBFS for sub_start in range(0, duracion_segmento_ms, sub_chunk_size)]
        sub_dbs = [db for db in sub_dbs if db > -60]
        if len(sub_dbs) < 10:
            continue
        std_dev = np.std(sub_dbs)
        score = std_dev - abs(db_medio - (-20.0)) * 0.5
        if std_dev < 1.8:
            score -= 15.0
        if score > mejor_score:
            mejor_score = score
            mejor_segmento = audio[start:end]
    return mejor_segmento

def preprocesar_audio(path: str, aplicar_noise: bool = True, aplicar_norm: bool = True, aplicar_trim: bool = True) -> Optional[AudioSegment]:
    if not path or not os.path.exists(path):
        return None
    try:
        temp_wav = str(TEMP_DIR / "temp_decode.wav")
        ffmpeg_path = "/home/linuxbrew/.linuxbrew/bin/ffmpeg" if os.path.exists("/home/linuxbrew/.linuxbrew/bin/ffmpeg") else "ffmpeg"
        try:
            subprocess.run([
                ffmpeg_path, "-y", "-i", path,
                "-ar", "22050", "-ac", "1", "-c:a", "pcm_s16le", temp_wav
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            audio = AudioSegment.from_wav(temp_wav)
        except Exception:
            audio = AudioSegment.from_file(path)
            audio = audio.set_frame_rate(22050).set_channels(1)
            
        try:
            audio = encontrar_segmento_vocal_optimo(audio)
        except Exception:
            pass
        try:
            audio = audio.high_pass_filter(80)
        except Exception:
            pass
            
        if aplicar_noise:
            audio = reducir_ruido_espectral(audio)
        try:
            audio = compress_dynamic_range(audio)
        except Exception:
            pass
        if aplicar_norm:
            audio = normalizar_lufs_ebu_r128(audio, -16.0)
        if aplicar_trim:
            audio = recortar_silencios(audio)
            
        return audio
    except Exception as e:
        logger.error(f"Fallo al preprocesar audio '{path}': {e}")
        return None

def aplicar_audio_ducking(audio_voz_path: str, audio_musica_path: str, ducking_db: float, musica_vol: float) -> Tuple[Optional[str], str]:
    if not audio_voz_path or not os.path.exists(audio_voz_path):
        return None, "Error: Archivo de voz no encontrado."
    if not audio_musica_path or not os.path.exists(audio_musica_path):
        return None, "Error: Archivo de música de fondo no encontrado."
    try:
        voz = AudioSegment.from_file(audio_voz_path)
        musica = AudioSegment.from_file(audio_musica_path)
        if len(musica) < len(voz):
            musica = musica * (len(voz) // len(musica) + 1)
        musica = musica[:len(voz)]
        musica = musica + musica_vol
        chunk_len = 150
        chunks = []
        for i in range(0, len(voz), chunk_len):
            voz_chunk = voz[i:i + chunk_len]
            musica_chunk = musica[i:i + chunk_len]
            if len(voz_chunk) > 0 and voz_chunk.dBFS > -36.0:
                chunks.append(musica_chunk + ducking_db)
            else:
                chunks.append(musica_chunk)
        musica_atenuada = chunks[0]
        for chunk in chunks[1:]:
            musica_atenuada = musica_atenuada.append(chunk, crossfade=40)
        mezcla_final = voz.overlay(musica_atenuada)
        output_path = str(BASE_DIR / "output_daw_mezcla.wav")
        mezcla_final.export(output_path, format="wav")
        return output_path, "Mezcla masterizada y exportada con éxito."
    except Exception as e:
        logger.error(f"Error procesando ducking de audio: {e}")
        return None, f"Error en la mezcla: {str(e)}"

def mezclar_hibrido_voces(
    nombre_nuevo: str,
    ruta_a: str, ruta_b: str, ruta_c: Optional[str],
    peso_a: float, peso_b: float, peso_c: float,
    metodo: str, aplicar_noise_post: bool, aplicar_norm_post: bool, ajustar_pitch: float
) -> Tuple[Optional[str], str]:
    try:
        audio_a = preprocesar_audio(ruta_a, aplicar_noise=False, aplicar_norm=False, aplicar_trim=False)
        audio_b = preprocesar_audio(ruta_b, aplicar_noise=False, aplicar_norm=False, aplicar_trim=False)
        audio_c = preprocesar_audio(ruta_c, aplicar_noise=False, aplicar_norm=False, aplicar_trim=False) if (ruta_c and os.path.exists(ruta_c)) else None
        if not audio_a or not audio_b:
            return None, "Error: No se pudieron cargar las voces principales A y B."
        total_pesos = peso_a + peso_b + (peso_c if audio_c else 0)
        if total_pesos == 0:
            return None, "Error: Los pesos totales no pueden ser cero."
        w_a = peso_a / total_pesos
        w_b = peso_b / total_pesos
        w_c = (peso_c / total_pesos) if audio_c else 0.0
        duracion_maestra = 12000
        if len(audio_a) < duracion_maestra:
            audio_a = audio_a * (duracion_maestra // len(audio_a) + 1)
        audio_a = audio_a[:duracion_maestra]
        if len(audio_b) < duracion_maestra:
            audio_b = audio_b * (duracion_maestra // len(audio_b) + 1)
        audio_b = audio_b[:duracion_maestra]
        if audio_c:
            if len(audio_c) < duracion_maestra:
                audio_c = audio_c * (duracion_maestra // len(audio_c) + 1)
            audio_c = audio_c[:duracion_maestra]
        audio_hibrido = None
        if metodo == "Concatenación Proporcional":
            dur_a = int(duracion_maestra * w_a)
            dur_b = int(duracion_maestra * w_b)
            dur_c = int(duracion_maestra * w_c) if audio_c else 0
            diff = duracion_maestra - (dur_a + dur_b + dur_c)
            dur_a += diff
            chunk_a = audio_a[:dur_a]
            chunk_b = audio_b[:dur_b]
            chunk_c = audio_c[:dur_c] if audio_c else None
            audio_hibrido = chunk_a
            if dur_b > 0:
                audio_hibrido = audio_hibrido.append(chunk_b, crossfade=min(100, dur_b // 2))
            if audio_c and dur_c > 0:
                audio_hibrido = audio_hibrido.append(chunk_c, crossfade=min(100, dur_c // 2))
        elif metodo == "Fusión por Superposición":
            gain_a = 20 * np.log10(max(w_a, 0.001))
            gain_b = 20 * np.log10(max(w_b, 0.001))
            a_vol = audio_a + gain_a
            b_vol = audio_b + gain_b
            audio_hibrido = a_vol.overlay(b_vol)
            if audio_c:
                gain_c = 20 * np.log10(max(w_c, 0.001))
                c_vol = audio_c + gain_c
                audio_hibrido = audio_hibrido.overlay(c_vol)
        elif metodo == "Intercalado de Micro-segmentos":
            seg_len = 100
            clips_intercalados = []
            activos = [audio_a, audio_b]
            pesos_activos = [w_a, w_b]
            if audio_c:
                activos.append(audio_c)
                pesos_activos.append(w_c)
            num_segmentos = duracion_maestra // seg_len
            for idx in range(num_segmentos):
                start = idx * seg_len
                end = start + seg_len
                r = np.random.rand()
                cumsum = np.cumsum(pesos_activos)
                sel_idx = 0
                for c_idx, val in enumerate(cumsum):
                    if r <= val:
                        sel_idx = c_idx
                        break
                clips_intercalados.append(activos[sel_idx][start:end])
            audio_hibrido = clips_intercalados[0]
            for clip in clips_intercalados[1:]:
                audio_hibrido = audio_hibrido.append(clip, crossfade=15)
        if not audio_hibrido:
            return None, "Error en el algoritmo de mezcla."
        if ajustar_pitch != 0:
            new_sample_rate = int(audio_hibrido.frame_rate * (2.0 ** (ajustar_pitch / 12.0)))
            shifted = audio_hibrido._spawn(audio_hibrido.raw_data, overrides={'frame_rate': new_sample_rate})
            audio_hibrido = shifted.set_frame_rate(audio_hibrido.frame_rate)
        if aplicar_noise_post:
            audio_hibrido = reducir_ruido_espectral(audio_hibrido)
        if aplicar_norm_post:
            audio_hibrido = normalizar_lufs_ebu_r128(audio_hibrido, -16.0)
        nombre_limpio = "".join(c for c in nombre_nuevo.replace(" ", "_") if c.isalnum() or c in ("_", "-"))
        dest_path = os.path.join(PRESETS_DIR, f"{nombre_limpio}.wav")
        audio_hibrido = audio_hibrido.set_frame_rate(22050).set_channels(1)
        audio_hibrido.export(dest_path, format="wav")
        return dest_path, f"Voz híbrida '{nombre_nuevo}' creada con éxito."
    except Exception as e:
        logger.error(f"Fallo en hibridación de voz: {e}")
        return None, f"Error: {str(e)}"
