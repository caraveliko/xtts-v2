# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — Adaptador para ChatTTS
Motor de inferencia conversacional con risas, pausas e interjecciones.
"""

import os
import torch
import numpy as np
import scipy.io.wavfile as wavfile
import asyncio
from typing import Optional, Tuple
from src import logger

class ChatTTSEngine:
    def __init__(self, device: str = "cuda"):
        self.device = device if torch.cuda.is_available() else "cpu"
        self.chat = None
        self.spk_emb = None

    def cargar_modelo(self) -> bool:
        """Inicializa ChatTTS en la GPU."""
        if self.chat is not None:
            return True
            
        logger.info(f"Cargando motor ChatTTS en {self.device.upper()}...")
        try:
            import ChatTTS
            self.chat = ChatTTS.Chat()
            self.chat.load(compile=False) # Cargar pesos preentrenados
            # Muestra de speaker embedding para consistencia
            self.spk_emb = self.chat.sample_random_speaker()
            logger.info("✓ Motor ChatTTS cargado correctamente.")
            return True
        except Exception as e:
            logger.error(f"Error cargando motor ChatTTS: {e}")
            return False

    def descargar_modelo(self) -> None:
        """Libera la memoria asignada a ChatTTS."""
        if self.chat is not None:
            logger.info("Descargando motor ChatTTS de la VRAM...")
            del self.chat
            del self.spk_emb
            self.chat = None
            self.spk_emb = None
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

    async def sintetizar(
        self,
        texto: str,
        speaker_wav: Optional[str],
        language: str,
        output_path: str,
        temperature: float = 0.3,
        top_P: float = 0.7,
        top_K: int = 20,
        **kwargs
    ) -> Tuple[bool, str]:
        if self.chat is None:
            if not self.cargar_modelo():
                return False, "No se pudo cargar el motor ChatTTS. Verifique la instalación."
                
        try:
            loop = asyncio.get_running_loop()
            
            def _infer():
                with torch.inference_mode():
                    params_infer_code = ChatTTS.Chat.InferCodeParams(
                        spk_emb=self.spk_emb,
                        temperature=temperature,
                        top_P=top_P,
                        top_K=top_K
                    )
                    wavs = self.chat.infer([texto], params_infer_code=params_infer_code)
                    if wavs and len(wavs) > 0:
                        audio_data = (wavs[0][0] * 32767).astype(np.int16)
                        wavfile.write(output_path, 24000, audio_data)
                        return True
                    return False

            exito = await loop.run_in_executor(None, _infer)
            if exito:
                return True, "Síntesis ChatTTS completada."
            return False, "ChatTTS no devolvió datos de audio."
        except Exception as e:
            logger.error(f"Error durante la inferencia ChatTTS: {e}")
            return False, str(e)
