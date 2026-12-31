# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — Adaptador para XTTS v2
Motor de inferencia para Coqui XTTS v2.
"""

import os
import sys
import torch
import asyncio
from typing import Optional, Dict, Any, Tuple
from TTS.api import TTS
from src import logger, MODELOS_DIR

class XTTSEngine:
    def __init__(self, device: str = "cuda"):
        self.tts: Optional[TTS] = None
        self.device = device if torch.cuda.is_available() else "cpu"
        self.original_gpt_state_dict: Optional[Dict[str, Any]] = None

    def cargar_modelo(self) -> bool:
        """Carga el modelo Coqui XTTS v2 en la GPU."""
        if self.tts is not None:
            return True
            
        # Re-verificar disponibilidad real de CUDA
        try:
            cuda_ok = torch.cuda.is_available() and torch.cuda.device_count() > 0
        except Exception:
            cuda_ok = False

        target_device = self.device if cuda_ok else "cpu"
        logger.info(f"Cargando motor XTTS v2 en {target_device.upper()}...")
        try:
            self.tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(target_device)
            self.original_gpt_state_dict = {
                k: v.cpu().clone() 
                for k, v in self.tts.synthesizer.tts_model.gpt.state_dict().items()
            }
            if target_device == "cuda":
                torch.backends.cuda.matmul.allow_tf32 = True
                torch.backends.cudnn.allow_tf32 = True
                torch.backends.cudnn.benchmark = True
                logger.info("✓ Motor XTTS v2 cargado y optimizado para GPU (TF32 + cuDNN).")
            else:
                logger.info("✓ Motor XTTS v2 cargado en modo CPU.")
            self.device = target_device
            return True
        except Exception as e:
            if target_device == "cuda":
                logger.warning(f"⚠️ Error cargando en GPU ({e}). Intentando fallback a CPU...")
                try:
                    self.tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to("cpu")
                    self.original_gpt_state_dict = {
                        k: v.cpu().clone() 
                        for k, v in self.tts.synthesizer.tts_model.gpt.state_dict().items()
                    }
                    self.device = "cpu"
                    logger.info("✓ Motor XTTS v2 cargado con éxito en CPU (fallback).")
                    return True
                except Exception as ex_cpu:
                    logger.error(f"Error cargando motor XTTS v2 en CPU: {ex_cpu}")
                    return False
            logger.error(f"Error cargando motor XTTS v2: {e}")
            return False

    def descargar_modelo(self) -> None:
        """Libera la VRAM asignada a XTTS v2."""
        if self.tts is not None:
            logger.info("Descargando motor XTTS v2 de la VRAM...")
            del self.tts
            del self.original_gpt_state_dict
            self.tts = None
            self.original_gpt_state_dict = None
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

    def hot_swap_gpt_weights(self, nombre_modelo: str) -> bool:
        if self.tts is None or self.tts.synthesizer is None or self.tts.synthesizer.tts_model is None:
            return False
            
        try:
            if nombre_modelo == "base" or not nombre_modelo:
                if self.original_gpt_state_dict is not None:
                    self.tts.synthesizer.tts_model.gpt.load_state_dict(self.original_gpt_state_dict)
                    return True
            else:
                checkpoint_path = MODELOS_DIR / nombre_modelo / "custom_gpt.pth"
                if checkpoint_path.exists():
                    state_dict = torch.load(str(checkpoint_path), map_location=self.device)
                    self.tts.synthesizer.tts_model.gpt.load_state_dict(state_dict)
                    return True
        except Exception as e:
            logger.error(f"Error en Hot-Swap XTTS: {e}")
            
        return False

    async def sintetizar(
        self,
        texto: str,
        speaker_wav: str,
        language: str,
        output_path: str,
        temperature: float = 0.75,
        repetition_penalty: float = 2.0,
        speed: float = 1.0,
        **kwargs
    ) -> Tuple[bool, str]:
        if self.tts is None:
            if not self.cargar_modelo():
                return False, "No se pudo cargar el motor XTTS v2."
                
        try:
            loop = asyncio.get_running_loop()
            
            def _infer_fn():
                with torch.inference_mode():
                    self.tts.tts_to_file(
                        text=texto,
                        speaker_wav=speaker_wav,
                        language=language,
                        file_path=output_path,
                        temperature=float(temperature),
                        repetition_penalty=float(repetition_penalty),
                        speed=float(speed)
                    )
            
            await loop.run_in_executor(None, _infer_fn)
            return True, "Síntesis XTTS v2 completada."
        except Exception as e:
            logger.error(f"Error durante inferencia XTTS v2: {e}")
            return False, str(e)
