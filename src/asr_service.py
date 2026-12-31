# -*- coding: utf-8 -*-
"""
VibeVoice-ASR Service — Coqui XTTS v2 Studio Pro
Módulo de Speech-to-Text usando microsoft/VibeVoice-ASR-HF.
Características:
  - Carga lazy (se inicializa solo cuando se usa, no al arrancar el servidor)
  - Caché de resultados por hash SHA256 del audio
  - Transcripción estructurada: speaker + timestamps + texto
  - Verificación de fidelidad TTS (comparación texto original vs transcrito)
  - Cuantización configurable: fp16 (default para 16GB VRAM), int8, int4
  - Liberación de memoria bajo demanda
"""

import os
import hashlib
import json
import difflib
import re
import tempfile
from pathlib import Path
from typing import Optional, List, Dict, Any

import torch
import soundfile as sf
import numpy as np

from src import logger, BASE_DIR

# ── Configuración por variables de entorno ────────────────────────────────────
ASR_MODEL_ID   = os.getenv("ASR_MODEL_ID", "microsoft/VibeVoice-ASR-HF")
ASR_QUANTIZE   = os.getenv("ASR_QUANTIZE", "fp16")   # "fp16" | "int8" | "int4"
ASR_DEVICE     = os.getenv("ASR_DEVICE", "auto")      # "auto" | "cuda" | "cpu"
ASR_CACHE_DIR  = BASE_DIR / "temp_chunks" / "asr_cache"
ASR_CACHE_DIR.mkdir(parents=True, exist_ok=True)

# ── Constantes ────────────────────────────────────────────────────────────────
MAX_AUDIO_SECONDS = 3600  # 60 minutos máximo por procesamiento
TARGET_SAMPLE_RATE = 24000  # VibeVoice requiere 24kHz
SPEAKER_COLORS = [
    "#22d3ee", "#a78bfa", "#fb923c", "#4ade80",
    "#f472b6", "#facc15", "#38bdf8", "#f87171"
]


class VibeASRService:
    """
    Servicio singleton para transcripción con VibeVoice-ASR-HF.
    Instanciar una sola vez y reutilizar.
    """

    def __init__(self):
        self._modelo = None
        self._procesador = None
        self._device = None
        self._cargado = False
        self._cargando = False
        self._bytes_usados_gpu: int = 0

    # ── Propiedades de estado ─────────────────────────────────────────────────

    @property
    def esta_cargado(self) -> bool:
        return self._cargado

    @property
    def esta_cargando(self) -> bool:
        return self._cargando

    def obtener_estado(self) -> Dict[str, Any]:
        """Devuelve el estado actual del servicio ASR."""
        vram_mb = 0
        if self._cargado and torch.cuda.is_available():
            vram_mb = torch.cuda.memory_allocated() // (1024 * 1024)

        return {
            "cargado": self._cargado,
            "cargando": self._cargando,
            "modelo_id": ASR_MODEL_ID,
            "cuantizacion": ASR_QUANTIZE,
            "dispositivo": str(self._device) if self._device else None,
            "vram_usada_mb": vram_mb,
        }

    # ── Inicialización del modelo ─────────────────────────────────────────────

    def _inicializar(self):
        """Carga el modelo y el procesador desde HuggingFace Hub."""
        if self._cargado or self._cargando:
            return

        self._cargando = True
        logger.info(f"[ASR] Iniciando carga de {ASR_MODEL_ID} (cuantización={ASR_QUANTIZE})...")

        try:
            try:
                from transformers import VibeVoiceAsrForConditionalGeneration as ASRModelClass
            except ImportError:
                from transformers import AutoModel as ASRModelClass
            from transformers import AutoProcessor

            # Determinar dispositivo
            if ASR_DEVICE == "auto":
                device = "cuda" if torch.cuda.is_available() else "cpu"
            else:
                device = ASR_DEVICE
            self._device = device

            # Configurar kwargs según cuantización
            model_kwargs: Dict[str, Any] = {
                "trust_remote_code": True,
            }

            if ASR_QUANTIZE == "int8":
                from transformers import BitsAndBytesConfig
                model_kwargs["quantization_config"] = BitsAndBytesConfig(load_in_8bit=True)
                model_kwargs["device_map"] = "auto"
            elif ASR_QUANTIZE == "int4":
                from transformers import BitsAndBytesConfig
                model_kwargs["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True)
                model_kwargs["device_map"] = "auto"
            else:
                # fp16 — óptimo para RTX 4060 Ti 16GB
                model_kwargs["torch_dtype"] = torch.float16
                model_kwargs["device_map"] = "auto"

            logger.info(f"[ASR] Cargando procesador...")
            self._procesador = AutoProcessor.from_pretrained(
                ASR_MODEL_ID,
                trust_remote_code=True
            )

            logger.info(f"[ASR] Cargando modelo VibeVoice-ASR...")
            
            # Intentar cargar con la configuración deseada, con fallback automático si ocurre OOM
            intentos = [
                ("gpu_fp16", model_kwargs),
            ]
            if ASR_QUANTIZE == "fp16":
                # Si pidieron fp16, los fallbacks en GPU son int8 e int4
                try:
                    from transformers import BitsAndBytesConfig
                    kw_int8 = {"trust_remote_code": True, "quantization_config": BitsAndBytesConfig(load_in_8bit=True), "device_map": "auto"}
                    kw_int4 = {"trust_remote_code": True, "quantization_config": BitsAndBytesConfig(load_in_4bit=True), "device_map": "auto"}
                    intentos.append(("gpu_int8", kw_int8))
                    intentos.append(("gpu_int4", kw_int4))
                except Exception:
                    pass
            # Último fallback: CPU float32/fp16
            intentos.append(("cpu", {"trust_remote_code": True, "torch_dtype": torch.float32}))

            modelo_cargado = False
            ultimo_error = None

            for modo, kwargs_modo in intentos:
                try:
                    logger.info(f"[ASR] Intentando cargar en modo {modo}...")
                    self._modelo = ASRModelClass.from_pretrained(
                        ASR_MODEL_ID,
                        **kwargs_modo
                    )
                    if modo == "cpu" and hasattr(self._modelo, "to"):
                        self._modelo = self._modelo.to("cpu")
                    if hasattr(self._modelo, "eval"):
                        self._modelo.eval()
                    
                    self._device = "cpu" if modo == "cpu" else device
                    modelo_cargado = True
                    logger.info(f"[ASR] ✅ Carga exitosa en modo {modo}.")
                    break
                except (torch.OutOfMemoryError, RuntimeError) as err:
                    ultimo_error = err
                    logger.warning(f"[ASR] ⚠️ Modo {modo} falló (OOM / GPU busy): {err}. Intentando siguiente fallback...")
                    if torch.cuda.is_available():
                        torch.cuda.empty_cache()

            if not modelo_cargado:
                raise ultimo_error or RuntimeError("Fallaron todos los intentos de carga del modelo ASR.")

            self._cargado = True
            self._cargando = False

            if torch.cuda.is_available() and self._device != "cpu":
                vram_mb = torch.cuda.memory_allocated() // (1024 * 1024)
                logger.info(f"[ASR] ✅ Modelo VibeVoice-ASR listo en GPU. VRAM usada: {vram_mb} MB")
            else:
                logger.info(f"[ASR] ✅ Modelo VibeVoice-ASR listo en CPU.")

        except Exception as e:
            self._cargando = False
            self._cargado = False
            logger.error(f"[ASR] ❌ Error al cargar el modelo: {e}")
            raise RuntimeError(f"No se pudo cargar el modelo VibeVoice-ASR: {e}")

    # ── Utilidades de audio ───────────────────────────────────────────────────

    @staticmethod
    def _hash_audio(ruta: str) -> str:
        """Calcula el hash SHA256 de un fichero de audio para la caché."""
        sha256 = hashlib.sha256()
        with open(ruta, "rb") as f:
            for bloque in iter(lambda: f.read(65536), b""):
                sha256.update(bloque)
        return sha256.hexdigest()[:16]

    @staticmethod
    def _cargar_audio_como_array(ruta: str) -> np.ndarray:
        """Carga audio y lo convierte a mono 16kHz como array float32."""
        audio, sr = sf.read(ruta, dtype="float32", always_2d=False)

        # Convertir a mono si es estéreo
        if audio.ndim == 2:
            audio = audio.mean(axis=1)

        # Resamplear a 16kHz si es necesario
        if sr != TARGET_SAMPLE_RATE:
            try:
                import librosa
                audio = librosa.resample(audio, orig_sr=sr, target_sr=TARGET_SAMPLE_RATE)
            except ImportError:
                # Resample manual básico con numpy
                factor = TARGET_SAMPLE_RATE / sr
                nuevo_len = int(len(audio) * factor)
                indices = np.linspace(0, len(audio) - 1, nuevo_len)
                audio = np.interp(indices, np.arange(len(audio)), audio)

        # Truncar si excede el máximo
        max_muestras = MAX_AUDIO_SECONDS * TARGET_SAMPLE_RATE
        if len(audio) > max_muestras:
            logger.warning(f"[ASR] Audio truncado a {MAX_AUDIO_SECONDS}s (era {len(audio)/TARGET_SAMPLE_RATE:.1f}s)")
            audio = audio[:max_muestras]

        return audio

    # ── Caché ─────────────────────────────────────────────────────────────────

    def _buscar_en_cache(self, hash_audio: str, hotwords: Optional[str]) -> Optional[Dict]:
        clave = f"{hash_audio}_{hashlib.md5((hotwords or '').encode()).hexdigest()[:8]}"
        archivo = ASR_CACHE_DIR / f"{clave}.json"
        if archivo.exists():
            try:
                with open(archivo, "r", encoding="utf-8") as f:
                    datos = json.load(f)
                logger.info(f"[ASR] 💾 Resultado cargado desde caché ({clave})")
                return datos
            except Exception:
                pass
        return None

    def _guardar_en_cache(self, hash_audio: str, hotwords: Optional[str], datos: Dict):
        clave = f"{hash_audio}_{hashlib.md5((hotwords or '').encode()).hexdigest()[:8]}"
        archivo = ASR_CACHE_DIR / f"{clave}.json"
        try:
            with open(archivo, "w", encoding="utf-8") as f:
                json.dump(datos, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning(f"[ASR] No se pudo guardar en caché: {e}")

    # ── Transcripción principal ───────────────────────────────────────────────

    def transcribir_audio(
        self,
        ruta_audio: str,
        hotwords: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Transcribe un fichero de audio y devuelve resultado estructurado.

        Args:
            ruta_audio: Ruta al fichero WAV/MP3/FLAC/OGG.
            hotwords: Términos clave para guiar el reconocimiento (p.ej. "María, Carlos, IA").

        Returns:
            {
                "segmentos": [{"speaker": str, "start": float, "end": float, "text": str}],
                "texto_completo": str,
                "num_hablantes": int,
                "duracion_s": float,
                "desde_cache": bool
            }
        """
        if not os.path.exists(ruta_audio):
            raise FileNotFoundError(f"Audio no encontrado: {ruta_audio}")

        # Verificar caché
        hash_audio = self._hash_audio(ruta_audio)
        cached = self._buscar_en_cache(hash_audio, hotwords)
        if cached:
            cached["desde_cache"] = True
            return cached

        # Inicializar modelo (lazy)
        if not self._cargado:
            self._inicializar()

        logger.info(f"[ASR] Transcribiendo: {Path(ruta_audio).name}")

        # Cargar y preprocesar audio
        audio = self._cargar_audio_como_array(ruta_audio)
        duracion_s = len(audio) / TARGET_SAMPLE_RATE

        # Construir plantilla de chat requerida por VibeVoice-ASR
        conversation = [
            {
                "role": "user",
                "content": [
                    {"type": "audio"},
                ]
            }
        ]
        text_prompt = self._procesador.apply_chat_template(conversation, add_generation_prompt=True)
        if hotwords:
            text_prompt += f"\nHotwords: {hotwords}"

        # Preparar inputs con el procesador
        inputs = self._procesador(
            text=text_prompt,
            audio=audio,
            sampling_rate=TARGET_SAMPLE_RATE,
            return_tensors="pt"
        )

        # Mover inputs al dispositivo (y castear float32 a float16 si el modelo usa float16)
        target_dtype = getattr(self._modelo, "dtype", torch.float16)
        device_target = "cuda" if ("cuda" in str(self._device) or (hasattr(self._modelo, "device") and "cuda" in str(self._modelo.device))) else "cpu"

        inputs_moved = {}
        for k, v in inputs.items():
            if hasattr(v, "to"):
                if device_target == "cuda":
                    if hasattr(v, "dtype") and v.dtype == torch.float32 and target_dtype == torch.float16:
                        inputs_moved[k] = v.to("cuda", dtype=torch.float16)
                    else:
                        inputs_moved[k] = v.to("cuda")
                else:
                    inputs_moved[k] = v.to("cpu")
            else:
                inputs_moved[k] = v
        inputs = inputs_moved

        # Inferencia
        logger.info(f"[ASR] Procesando {duracion_s:.1f}s de audio...")
        with torch.no_grad():
            outputs = self._modelo.generate(
                **inputs,
                max_new_tokens=8192,
            )

        # Decodificar únicamente los tokens generados por el modelo (omitir los tokens del prompt inicial)
        input_len = inputs["input_ids"].shape[1] if "input_ids" in inputs else 0
        if input_len > 0 and outputs.shape[1] > input_len:
            generated_tokens = outputs[:, input_len:]
        else:
            generated_tokens = outputs

        texto_crudo = self._procesador.batch_decode(generated_tokens, skip_special_tokens=False)[0]
        logger.info(f"[ASR] Salida cruda generada (primeros 200 chars): {texto_crudo[:200]}")

        # Parsear la salida estructurada de VibeVoice-ASR
        segmentos = self._parsear_salida_vibevoice(texto_crudo)

        # Texto completo sin etiquetas
        texto_completo = " ".join(s["text"] for s in segmentos if s.get("text"))

        # Hablantes únicos
        hablantes = list(dict.fromkeys(s["speaker"] for s in segmentos if s.get("speaker")))

        resultado = {
            "segmentos": segmentos,
            "texto_completo": texto_completo.strip(),
            "num_hablantes": len(hablantes),
            "hablantes": hablantes,
            "duracion_s": round(duracion_s, 2),
            "modelo": ASR_MODEL_ID,
            "desde_cache": False,
        }

        # Guardar en caché
        self._guardar_en_cache(hash_audio, hotwords, resultado)

        logger.info(f"[ASR] ✅ Transcripción completada: {len(segmentos)} segmentos, {len(hablantes)} hablante(s)")
        return resultado

    @staticmethod
    def _parsear_salida_vibevoice(texto_crudo: str) -> List[Dict[str, Any]]:
        """
        Parsea la salida estructurada del modelo VibeVoice-ASR.
        VibeVoice-ASR genera una lista JSON con campos: Start/start, End/end, Speaker ID/speaker, Content/text.
        """
        segmentos = []

        # 1. Intentar extraer JSON de la respuesta del assistant
        json_match = re.search(r'\[\s*\{.*\}\s*\]', texto_crudo, re.DOTALL)
        if json_match:
            try:
                items = json.loads(json_match.group(0))
                if isinstance(items, list):
                    for item in items:
                        if isinstance(item, dict):
                            start = float(item.get("Start", item.get("start", item.get("start_time", 0.0))))
                            end = float(item.get("End", item.get("end", item.get("end_time", 0.0))))
                            speaker = str(item.get("Speaker ID", item.get("Speaker", item.get("speaker", "Speaker_1"))))
                            content = str(item.get("Content", item.get("content", item.get("text", "")))).strip()

                            if content:
                                me_spk = re.sub(r'[<>|]', '', speaker).strip()
                                me_spk = me_spk if ("speaker" in me_spk.lower() or "hablante" in me_spk.lower()) else f"Speaker_{me_spk}"
                                segmentos.append({
                                    "speaker": me_spk,
                                    "start": round(start, 2),
                                    "end": round(end, 2),
                                    "text": content,
                                })
                    if segmentos:
                        return segmentos
            except Exception:
                pass

        # 2. Fallback a regex si el modelo emite tokens especiales
        patron_speaker = re.compile(
            r'<\|([^|]+)\|>\s*(?:<\|(\d+(?:\.\d+)?)\|>\s*<\|(\d+(?:\.\d+)?)\|>)?\s*([^<]*)',
            re.DOTALL
        )

        matches = list(patron_speaker.finditer(texto_crudo))
        if matches:
            for m in matches:
                tag = m.group(1)
                inicio = float(m.group(2)) if m.group(2) else 0.0
                fin = float(m.group(3)) if m.group(3) else 0.0
                texto = m.group(4).strip()

                if tag in ("begin_of_transcript", "end_of_transcript", "no_speech",
                           "no_timestamps", "timestamp", "im_start", "im_end"):
                    continue
                if not texto:
                    continue

                speaker = tag if "speaker" in tag.lower() else f"Speaker_{tag}"
                speaker = re.sub(r'[<>|]', '', speaker).strip()

                segmentos.append({
                    "speaker": speaker,
                    "start": round(inicio, 2),
                    "end": round(fin, 2),
                    "text": texto,
                })
        else:
            # 3. Fallback final: extraer todo el texto tras assistant
            texto_limpio = texto_crudo
            if "<|im_start|>assistant" in texto_crudo:
                texto_limpio = texto_crudo.split("<|im_start|>assistant")[-1]
            texto_limpio = re.sub(r'<\|[^|]+\|>', '', texto_limpio).strip()
            if texto_limpio:
                segmentos.append({
                    "speaker": "Speaker_1",
                    "start": 0.0,
                    "end": 0.0,
                    "text": texto_limpio,
                })

        return segmentos

    # ── Verificación de fidelidad TTS ─────────────────────────────────────────

    def verificar_fidelidad(
        self,
        texto_original: str,
        ruta_audio: str,
        hotwords: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Transcribe el audio generado por TTS y compara con el texto original.

        Returns:
            {
                "score": float (0.0-1.0),
                "texto_original": str,
                "texto_transcrito": str,
                "diferencias": [{"tipo": "igual"|"insercion"|"borrado"|"reemplazo", "texto": str}],
                "palabras_originales": int,
                "palabras_transcritas": int,
                "wer": float  (Word Error Rate, menor es mejor)
            }
        """
        # Obtener transcripción
        resultado_asr = self.transcribir_audio(ruta_audio, hotwords)
        texto_transcrito = resultado_asr["texto_completo"]

        # Normalizar textos para comparación
        orig_norm = self._normalizar_para_comparacion(texto_original)
        trans_norm = self._normalizar_para_comparacion(texto_transcrito)

        # Calcular similitud a nivel de caracteres
        score = difflib.SequenceMatcher(None, orig_norm, trans_norm).ratio()

        # Calcular WER (Word Error Rate)
        palabras_orig = orig_norm.split()
        palabras_trans = trans_norm.split()
        wer = self._calcular_wer(palabras_orig, palabras_trans)

        # Generar diff legible
        opcodes = difflib.SequenceMatcher(
            None, orig_norm.split(), trans_norm.split()
        ).get_opcodes()

        diferencias = []
        for tag, i1, i2, j1, j2 in opcodes:
            if tag == "equal":
                diferencias.append({
                    "tipo": "igual",
                    "texto": " ".join(palabras_orig[i1:i2])
                })
            elif tag == "insert":
                diferencias.append({
                    "tipo": "insercion",
                    "texto": " ".join(palabras_trans[j1:j2])
                })
            elif tag == "delete":
                diferencias.append({
                    "tipo": "borrado",
                    "texto": " ".join(palabras_orig[i1:i2])
                })
            elif tag == "replace":
                diferencias.append({
                    "tipo": "reemplazo",
                    "original": " ".join(palabras_orig[i1:i2]),
                    "transcrito": " ".join(palabras_trans[j1:j2])
                })

        return {
            "score": round(score, 4),
            "texto_original": texto_original,
            "texto_transcrito": texto_transcrito,
            "diferencias": diferencias,
            "palabras_originales": len(palabras_orig),
            "palabras_transcritas": len(palabras_trans),
            "wer": round(wer, 4),
            "calidad": "excelente" if score > 0.95 else "buena" if score > 0.85 else "aceptable" if score > 0.70 else "baja",
        }

    @staticmethod
    def _normalizar_para_comparacion(texto: str) -> str:
        """Normaliza texto para comparación: minúsculas, sin puntuación extra."""
        texto = texto.lower().strip()
        texto = re.sub(r'[^\w\s]', '', texto)
        texto = re.sub(r'\s+', ' ', texto)
        return texto

    @staticmethod
    def _calcular_wer(ref: List[str], hyp: List[str]) -> float:
        """Calcula el Word Error Rate usando programación dinámica."""
        if not ref:
            return 0.0 if not hyp else 1.0
        n, m = len(ref), len(hyp)
        d = [[0] * (m + 1) for _ in range(n + 1)]
        for i in range(n + 1):
            d[i][0] = i
        for j in range(m + 1):
            d[0][j] = j
        for i in range(1, n + 1):
            for j in range(1, m + 1):
                if ref[i - 1] == hyp[j - 1]:
                    d[i][j] = d[i - 1][j - 1]
                else:
                    d[i][j] = 1 + min(d[i - 1][j], d[i][j - 1], d[i - 1][j - 1])
        return d[n][m] / n

    # ── Gestión de memoria ────────────────────────────────────────────────────

    def liberar_memoria(self):
        """Libera el modelo de la VRAM/RAM."""
        if self._modelo is not None:
            del self._modelo
            self._modelo = None
        if self._procesador is not None:
            del self._procesador
            self._procesador = None
        self._cargado = False
        self._cargando = False
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        logger.info("[ASR] 🗑️ Modelo liberado de memoria.")


# ── Instancia global singleton ────────────────────────────────────────────────
asr_service = VibeASRService()
