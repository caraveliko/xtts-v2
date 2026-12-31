# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — Multi-Engine Multi-Model Service
Orquestador inteligente para XTTS v2, MeloTTS (Español ES), F5-TTS, ChatTTS,
Fish-Speech, CosyVoice, Parler-TTS y StyleTTS 2.
"""

import os
import sys
import torch
import asyncio
from typing import Optional, Dict, Any, Tuple
from src import logger, MODELOS_DIR
from src.engines.xtts_engine import XTTSEngine
from src.engines.f5_engine import F5TTSEngine
from src.engines.chattts_engine import ChatTTSEngine
from src.engines.melotts_engine import MeloTTSEngine
from src.engines.fishspeech_engine import FishSpeechEngine
from src.engines.cosyvoice_engine import CosyVoiceEngine
from src.engines.parler_engine import ParlerTTSEngine
from src.engines.styletts2_engine import StyleTTS2Engine

class MultiEngineTTSService:
    """
    Servicio orquestador multi-motor asíncrono y thread-safe.
    Gestiona la GPU dinámicamente para alternar entre los 8 motores neuronales.
    """
    def __init__(self):
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.engine_xtts = XTTSEngine(device=self.device)
        self.engine_melo = MeloTTSEngine(device=self.device)
        self.engine_f5 = F5TTSEngine(device=self.device)
        self.engine_chattts = ChatTTSEngine(device=self.device)
        self.engine_fish = FishSpeechEngine(device=self.device)
        self.engine_cosy = CosyVoiceEngine(device=self.device)
        self.engine_parler = ParlerTTSEngine(device=self.device)
        self.engine_styletts2 = StyleTTS2Engine(device=self.device)
        self.active_engine_name = "xtts"
        self.lock = asyncio.Lock()

    def inicializar_modelo(self) -> None:
        """Inicializa por defecto el motor XTTS v2 en GPU."""
        logger.info(f"Inicializando Orquestador Octa-Motor Neural en {self.device.upper()}...")
        self.engine_xtts.cargar_modelo()
        self.active_engine_name = "xtts"

    def liberar_memoria(self) -> None:
        """Libera toda la memoria VRAM de la GPU."""
        self.engine_xtts.descargar_modelo()
        self.engine_melo.descargar_modelo()
        self.engine_f5.descargar_modelo()
        self.engine_chattts.descargar_modelo()
        self.engine_fish.descargar_modelo()
        self.engine_cosy.descargar_modelo()
        self.engine_parler.descargar_modelo()
        self.engine_styletts2.descargar_modelo()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            logger.info("Memoria caché VRAM de GPU liberada totalmente.")

    def hot_swap_gpt_weights(self, nombre_modelo: str) -> bool:
        """Realiza hot-swap de pesos si el motor XTTS v2 está activo."""
        return self.engine_xtts.hot_swap_gpt_weights(nombre_modelo)

    def _descargar_motores_inactivos(self, keep_name: str) -> None:
        """Descarga de VRAM todos los motores excepto el activo."""
        engines = {
            "xtts": self.engine_xtts,
            "melo": self.engine_melo,
            "f5": self.engine_f5,
            "chattts": self.engine_chattts,
            "fish": self.engine_fish,
            "cosy": self.engine_cosy,
            "parler": self.engine_parler,
            "styletts2": self.engine_styletts2
        }
        for name, eng in engines.items():
            if name != keep_name:
                eng.descargar_modelo()

    async def tts_a_archivo(
        self,
        texto: str,
        speaker_wav: Optional[str],
        language: str,
        output_path: str,
        temperature: float = 0.75,
        repetition_penalty: float = 2.0,
        speed: float = 1.0,
        motor: str = "xtts",
        **kwargs
    ) -> Tuple[bool, str]:
        """
        Sintetiza texto a archivo de audio utilizando el motor seleccionado de los 8 disponibles.
        """
        async with self.lock:
            motor_lower = (motor or "xtts").lower()

            # 1. MeloTTS
            if motor_lower in ("melotts", "melo", "melo_es"):
                if self.active_engine_name != "melo":
                    logger.info("Conmutando VRAM a motor MeloTTS (Español es-ES)...")
                    self._descargar_motores_inactivos("melo")
                    self.engine_melo.cargar_modelo()
                    self.active_engine_name = "melo"
                return await self.engine_melo.sintetizar(texto, speaker_wav, language, output_path, speed=speed, **kwargs)

            # 2. F5-TTS
            elif motor_lower in ("f5tts", "f5_tts", "f5"):
                if self.active_engine_name != "f5":
                    logger.info("Conmutando VRAM a motor F5-TTS...")
                    self._descargar_motores_inactivos("f5")
                    self.engine_f5.cargar_modelo()
                    self.active_engine_name = "f5"
                return await self.engine_f5.sintetizar(texto, speaker_wav, language, output_path, speed=speed, **kwargs)

            # 3. ChatTTS
            elif motor_lower in ("chattts", "chat"):
                if self.active_engine_name != "chattts":
                    logger.info("Conmutando VRAM a motor ChatTTS...")
                    self._descargar_motores_inactivos("chattts")
                    self.engine_chattts.cargar_modelo()
                    self.active_engine_name = "chattts"
                return await self.engine_chattts.sintetizar(texto, speaker_wav, language, output_path, temperature=temperature, **kwargs)

            # 4. Fish-Speech
            elif motor_lower in ("fishspeech", "fish", "fish_speech"):
                if self.active_engine_name != "fish":
                    logger.info("Conmutando VRAM a motor Fish-Speech (LLaMA VQ-GAN)...")
                    self._descargar_motores_inactivos("fish")
                    self.engine_fish.cargar_modelo()
                    self.active_engine_name = "fish"
                return await self.engine_fish.sintetizar(texto, speaker_wav, language, output_path, **kwargs)

            # 5. CosyVoice
            elif motor_lower in ("cosyvoice", "cosy", "qwen_tts"):
                if self.active_engine_name != "cosy":
                    logger.info("Conmutando VRAM a motor CosyVoice (Qwen Emocional)...")
                    self._descargar_motores_inactivos("cosy")
                    self.engine_cosy.cargar_modelo()
                    self.active_engine_name = "cosy"
                return await self.engine_cosy.sintetizar(texto, speaker_wav, language, output_path, **kwargs)

            # 6. Parler-TTS
            elif motor_lower in ("parler", "parler_tts"):
                if self.active_engine_name != "parler":
                    logger.info("Conmutando VRAM a motor Parler-TTS...")
                    self._descargar_motores_inactivos("parler")
                    self.engine_parler.cargar_modelo()
                    self.active_engine_name = "parler"
                return await self.engine_parler.sintetizar(texto, speaker_wav, language, output_path, **kwargs)

            # 7. StyleTTS 2
            elif motor_lower in ("styletts2", "styletts", "style2"):
                if self.active_engine_name != "styletts2":
                    logger.info("Conmutando VRAM a motor StyleTTS 2...")
                    self._descargar_motores_inactivos("styletts2")
                    self.engine_styletts2.cargar_modelo()
                    self.active_engine_name = "styletts2"
                return await self.engine_styletts2.sintetizar(texto, speaker_wav, language, output_path, **kwargs)

            # 8. Coqui XTTS v2 (Por Defecto)
            else:
                if self.active_engine_name != "xtts":
                    logger.info("Conmutando VRAM a motor Coqui XTTS v2...")
                    self._descargar_motores_inactivos("xtts")
                    self.engine_xtts.cargar_modelo()
                    self.active_engine_name = "xtts"
                return await self.engine_xtts.sintetizar(
                    texto=texto,
                    speaker_wav=speaker_wav,
                    language=language,
                    output_path=output_path,
                    temperature=temperature,
                    repetition_penalty=repetition_penalty,
                    speed=speed,
                    **kwargs
                )

    async def stream_tts_chunks(
        self,
        texto: str,
        speaker_wav: Optional[str],
        language: str = "es",
        temperature: float = 0.75,
        speed: float = 1.0,
        motor: str = "xtts"
    ):
        """Generador asíncrono que sintetiza por fragmentos pequeños y emite audio WAV progresivamente."""
        from src.text_processor import segmentar_oraciones, normalizar_texto_es
        from src import TEMP_DIR
        
        texto_norm = normalizar_texto_es(texto)
        frases = segmentar_oraciones(texto_norm, max_chars=250)
        if not frases:
            frases = [texto_norm] if texto_norm else ["Síntesis en curso."]
            
        for idx, frase in enumerate(frases):
            chunk_file = str(TEMP_DIR / f"stream_chunk_{os.urandom(4).hex()}.wav")
            success, msg = await self.tts_a_archivo(
                texto=frase,
                speaker_wav=speaker_wav,
                language=language,
                output_path=chunk_file,
                temperature=temperature,
                speed=speed,
                motor=motor
            )
            if success and os.path.exists(chunk_file):
                with open(chunk_file, "rb") as f:
                    data = f.read()
                try:
                    os.remove(chunk_file)
                except Exception:
                    pass
                yield data

# Instancia singleton del orquestador Octa-Motor
tts_service = MultiEngineTTSService()
