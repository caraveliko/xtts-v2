# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — Motores de Síntesis Vocal
Módulos adaptadores para XTTS v2, F5-TTS y ChatTTS.
"""

from typing import Protocol, Tuple, Optional

class BaseTTSEngine(Protocol):
    """Protocolo base para todos los motores de inferencia TTS."""
    def cargar_modelo() -> bool:
        ...
    def descargar_modelo() -> None:
        ...
    async def sintetizar(
        self,
        texto: str,
        speaker_wav: Optional[str],
        language: str,
        output_path: str,
        **kwargs
    ) -> Tuple[bool, str]:
        ...
