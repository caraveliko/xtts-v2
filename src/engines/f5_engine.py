# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — Adaptador para F5-TTS
Motor de inferencia ultrarrápido basado en Flow Matching.
"""

import os
import torch
import asyncio
from typing import Optional, Tuple
from src import logger

class F5TTSEngine:
    def __init__(self, device: str = "cuda"):
        self.device = device if torch.cuda.is_available() else "cpu"
        self.model = None

    def cargar_modelo(self) -> bool:
        """Inicializa e instancia la API de F5-TTS en la GPU."""
        if self.model is not None:
            return True
            
        logger.info(f"Cargando motor F5-TTS en {self.device.upper()}...")
        try:
            from f5_tts.api import F5TTS
            self.model = F5TTS(device=self.device)
            logger.info("✓ Motor F5-TTS cargado correctamente.")
            return True
        except Exception as e:
            logger.error(f"Error cargando motor F5-TTS: {e}")
            return False

    def descargar_modelo(self) -> None:
        """Libera la memoria asignada a F5-TTS."""
        if self.model is not None:
            logger.info("Descargando motor F5-TTS de la VRAM...")
            del self.model
            self.model = None
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

    async def sintetizar(
        self,
        texto: str,
        speaker_wav: Optional[str],
        language: str,
        output_path: str,
        speed: float = 1.0,
        ref_text: str = "",
        **kwargs
    ) -> Tuple[bool, str]:
        if self.model is None:
            if not self.cargar_modelo():
                return False, "No se pudo cargar el motor F5-TTS. Verifique la instalación."
                
        try:
            loop = asyncio.get_running_loop()
            
            def _infer_f5():
                with torch.inference_mode():
                    self.model.infer(
                        ref_file=speaker_wav if (speaker_wav and os.path.exists(speaker_wav)) else None,
                        ref_text=ref_text,
                        gen_text=texto,
                        file_wave_container=output_path,
                        speed=speed
                    )
            
            await loop.run_in_executor(None, _infer_f5)
            return True, "Síntesis F5-TTS completada."
        except Exception as e:
            logger.error(f"Error durante la inferencia F5-TTS: {e}")
            return False, str(e)
