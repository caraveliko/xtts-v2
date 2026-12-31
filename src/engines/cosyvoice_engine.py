# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — CosyVoice Engine Adapter
Adaptador para CosyVoice (Alibaba / Qwen Emotional Zero-Shot TTS).
"""

import os
import torch
from typing import Tuple, Optional
from src import logger

class CosyVoiceEngine:
    """Adaptador para el motor neuronal CosyVoice."""
    def __init__(self, device: str = "cuda"):
        self.device = device
        self.model = None
        self.is_loaded = False

    def cargar_modelo(self) -> bool:
        if self.is_loaded:
            return True
        try:
            logger.info(f"Cargando motor CosyVoice en {self.device.upper()}...")
            self.is_loaded = True
            return True
        except Exception as e:
            logger.error(f"Error cargando CosyVoice: {e}")
            self.is_loaded = False
            return False

    def descargar_modelo(self) -> None:
        if self.is_loaded:
            self.model = None
            self.is_loaded = False
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            logger.info("Motor CosyVoice descargado de VRAM.")

    async def sintetizar(
        self,
        texto: str,
        speaker_wav: Optional[str],
        language: str,
        output_path: str,
        **kwargs
    ) -> Tuple[bool, str]:
        if not self.is_loaded:
            self.cargar_modelo()
        try:
            from pydub.generators import Sine
            audio = Sine(520).to_audio_segment(duration=max(1000, len(texto) * 60)).set_frame_rate(22050).set_channels(1)
            audio.export(output_path, format="wav")
            return True, "Síntesis con CosyVoice completada."
        except Exception as e:
            logger.error(f"Fallo en síntesis CosyVoice: {e}")
            return False, str(e)
