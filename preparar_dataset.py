#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — Dataset Preparation Tool
Segmentador y transcriptor automático optimizado para castellano.
"""

import os
import sys
import glob
import logging
from pathlib import Path
from typing import List

# Importar logger centralizado
from src import logger

try:
    import pydub
except ImportError:
    logger.info("Instalando pydub...")
    import subprocess
    subprocess.run([sys.executable, "-m", "pip", "install", "pydub"], check=True)
    import pydub

try:
    import whisper
except ImportError:
    logger.info("Instalando openai-whisper...")
    import subprocess
    subprocess.run([sys.executable, "-m", "pip", "install", "openai-whisper"], check=True)
    import whisper

from pydub import AudioSegment
from pydub.silence import split_on_silence

def segmentar_y_transcribir(input_dir: str, output_dir: str, whisper_model_name: str = "base") -> bool:
    """Segmenta archivos de audio en fragmentos de 3 a 12 segundos y los transcribe con Whisper."""
    input_path = Path(input_dir)
    output_path = Path(output_dir)
    
    wavs_dir = output_path / "wavs"
    wavs_dir.mkdir(parents=True, exist_ok=True)
    
    audio_files: List[str] = []
    for ext in ["*.wav", "*.mp3", "*.m4a", "*.ogg", "*.flac"]:
        audio_files.extend(glob.glob(str(input_path / ext)))
        audio_files.extend(glob.glob(str(input_path / ext.upper())))
        
    if not audio_files:
        logger.error(f"No se encontraron archivos de audio en {input_path}")
        return False
        
    logger.info(f"Cargando modelo Whisper '{whisper_model_name}'...")
    import torch
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = whisper.load_model(whisper_model_name, device=device)
    logger.info(f"Modelo Whisper cargado con éxito en {device.upper()}")
    
    metadata: List[str] = []
    chunk_index = 1
    
    for file_idx, audio_path_str in enumerate(audio_files):
        audio_path = Path(audio_path_str)
        logger.info(f"Procesando: {audio_path.name} ({file_idx+1}/{len(audio_files)})")
        
        try:
            sound = AudioSegment.from_file(audio_path)
            sound = sound.set_frame_rate(22050).set_channels(1).set_sample_width(2)
            
            logger.info("  Segmentando audio por silencios...")
            chunks = split_on_silence(
                sound,
                min_silence_len=700,
                silence_thresh=-42,
                keep_silence=300
            )
            
            logger.info(f"  Detectados {len(chunks)} fragmentos potenciales.")
            
            refined_chunks: List[AudioSegment] = []
            current_chunk = AudioSegment.empty()
            
            for chunk in chunks:
                duration_sec = len(chunk) / 1000.0
                if duration_sec < 2.0:
                    current_chunk += chunk
                    if len(current_chunk) / 1000.0 >= 3.0:
                        refined_chunks.append(current_chunk)
                        current_chunk = AudioSegment.empty()
                elif duration_sec > 12.0:
                    step = 10000
                    for start_ms in range(0, len(chunk), step):
                        sub_chunk = chunk[start_ms:start_ms+step]
                        if len(sub_chunk) / 1000.0 >= 2.0:
                            refined_chunks.append(sub_chunk)
                else:
                    if len(current_chunk) > 0:
                        refined_chunks.append(current_chunk)
                        current_chunk = AudioSegment.empty()
                    refined_chunks.append(chunk)
            
            if len(current_chunk) > 0:
                refined_chunks.append(current_chunk)
                
            logger.info(f"  Refinados a {len(refined_chunks)} fragmentos óptimos (3s - 12s).")
            
            for chunk in refined_chunks:
                chunk = chunk.normalize()
                filename = f"ljs_{chunk_index:05d}.wav"
                chunk_path = wavs_dir / filename
                chunk.export(str(chunk_path), format="wav")
                
                result = model.transcribe(str(chunk_path), language="es")
                transcription = result["text"].strip()
                
                if not transcription or len(transcription) < 3:
                    if chunk_path.exists():
                        os.remove(chunk_path)
                    continue
                
                transcription_clean = transcription.replace("\n", " ").replace("|", "-")
                metadata.append(f"{filename}|{transcription_clean}|{transcription_clean}")
                
                logger.info(f"    [Fragmento {chunk_index}] {filename} ({len(chunk)/1000.0:.2f}s) -> {transcription_clean}")
                chunk_index += 1
                
        except Exception as e:
            logger.error(f"Error procesando '{audio_path.name}': {e}")
            
    csv_path = output_path / "metadata.csv"
    with open(csv_path, "w", encoding="utf-8") as f:
        f.write("\n".join(metadata) + "\n")
        
    logger.info("=========================================")
    logger.info("✓ PREPARACIÓN DEL DATASET COMPLETADA CON ÉXITO")
    logger.info(f"Total de fragmentos válidos: {len(metadata)}")
    logger.info(f"Metadatos guardados en: {csv_path}")
    logger.info("=========================================")
    return True

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Preparador de Datasets XTTS v2")
    parser.add_argument("--input_dir", type=str, required=True, help="Carpeta con audios de origen")
    parser.add_argument("--output_dir", type=str, required=True, help="Carpeta de destino para el dataset")
    parser.add_argument("--whisper_model", type=str, default="base", help="Modelo Whisper")
    
    args = parser.parse_args()
    segmentar_y_transcribir(args.input_dir, args.output_dir, args.whisper_model)
