# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — Adaptador para MeloTTS
Motor ultrarrápido con pronunciación perfecta en Español de España (ES).
"""

import os
import torch
import asyncio
from typing import Optional, Tuple
from src import logger

class MeloTTSEngine:
    def __init__(self, device: str = "cuda"):
        self.device = device if torch.cuda.is_available() else "cpu"
        self.model = None
        self.speaker_ids = None

    def cargar_modelo(self) -> bool:
        """Inicializa MeloTTS con el modelo especializado en Español de España."""
        if self.model is not None:
            return True
            
        logger.info(f"Cargando motor MeloTTS (Español de España es-ES) en {self.device.upper()}...")
        try:
            from melo.api import TTS
            self.model = TTS(language='ES', device=self.device)
            self.speaker_ids = self.model.hps.data.spk2id
            logger.info("✓ Motor MeloTTS (ES) cargado correctamente.")
            return True
        except Exception as e:
            logger.error(f"Error cargando motor MeloTTS (ES): {e}")
            return False

    def descargar_modelo(self) -> None:
        """Libera la VRAM asignada a MeloTTS."""
        if self.model is not None:
            logger.info("Descargando motor MeloTTS de la VRAM...")
            del self.model
            del self.speaker_ids
            self.model = None
            self.speaker_ids = None
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

    async def sintetizar(
        self,
        texto: str,
        speaker_wav: Optional[str] = None,
        language: str = "es",
        output_path: str = "output_melo.wav",
        speed: float = 1.0,
        **kwargs
    ) -> Tuple[bool, str]:
        if self.model is None:
            if not self.cargar_modelo():
                return False, "No se pudo cargar el motor MeloTTS (ES)."
                
        try:
            loop = asyncio.get_running_loop()
            speaker_id = list(self.speaker_ids.values())[0] if self.speaker_ids else 0
            
            def _infer_melo():
                with torch.inference_mode():
                    self.model.tts_to_file(
                        text=texto,
                        speaker_id=speaker_id,
                        output_path=output_path,
                        speed=speed
                    )
            
            await loop.run_in_executor(None, _infer_melo)
            return True, "Síntesis MeloTTS (Español de España) completada."
        except Exception as e:
            logger.error(f"Error durante la inferencia MeloTTS: {e}")
            return False, str(e)
