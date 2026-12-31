#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — GPT Fine-Tuning Tool
Ajuste fino de alta fidelidad para acento castellano optimizado para GPU.
"""

import os
import sys
import json
import time
import shutil
from pathlib import Path
from typing import Dict, Any

import torch
from trainer import Trainer, TrainerArgs
from trainer.callbacks import TrainerCallback
from TTS.config.shared_configs import BaseDatasetConfig
from TTS.tts.configs.xtts_config import XttsConfig
from TTS.tts.models.xtts import Xtts

# Importar logger central
from src import logger

class WebTelemetryCallback(TrainerCallback):
    """Callback para volcar métricas y progreso en vivo a training_progress.json"""
    def __init__(self, progress_file_path: str, total_epochs: int):
        super().__init__()
        self.progress_file_path = Path(progress_file_path)
        self.total_epochs = total_epochs
        self.start_time = time.time()
        self._write_state(0, 0, 0.0, "Inicializando...")

    def _write_state(self, epoch: int, step: int, loss: float, status: str) -> None:
        elapsed = time.time() - self.start_time
        if epoch > 0:
            avg_epoch_time = elapsed / epoch
            remaining = avg_epoch_time * (self.total_epochs - epoch)
        else:
            remaining = 0.0
            
        percentage = min(100, int((epoch / self.total_epochs) * 100)) if self.total_epochs > 0 else 0
        if status == "completado":
            percentage = 100
            
        state = {
            "estado": status,
            "epoca_actual": epoch,
            "total_epocas": self.total_epochs,
            "iteracion": step,
            "loss": round(loss, 4),
            "porcentaje": percentage,
            "tiempo_transcurrido_seg": int(elapsed),
            "tiempo_restante_seg": int(remaining),
            "mensaje": f"Época {epoch}/{self.total_epochs} — Iteración {step} — Pérdida: {loss:.4f}" if status == "entrenando" else "Entrenamiento finalizado."
        }
        with open(self.progress_file_path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=4, ensure_ascii=False)

    def on_epoch_end(self, trainer, epoch: int, epoch_loss: float) -> None:
        logger.info(f"-> Fin de Época {epoch} — Pérdida media: {epoch_loss:.4f}")
        self._write_state(epoch, trainer.total_steps_done, epoch_loss, "entrenando")

    def on_train_end(self, trainer) -> None:
        logger.info("-> Entrenamiento finalizado de forma limpia.")
        self._write_state(self.total_epochs, trainer.total_steps_done, 0.0, "completado")

def iniciar_entrenamiento(dataset_dir: str, output_dir: str, epochs: int = 10, batch_size: int = 2, lr: float = 1e-5) -> bool:
    """Configura e inicia el bucle de ajuste fino (Fine-Tuning) GPT para XTTS v2."""
    dataset_path = Path(dataset_dir)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    progress_file = Path("training_progress.json")
    
    base_model_dir = Path("/home/caraveliko/.local/share/tts/tts_models--multilingual--multi-dataset--xtts_v2")
    config_path = base_model_dir / "config.json"
    
    if not config_path.exists():
        logger.error(f"No se encontró la configuración del modelo base en {config_path}")
        return False
        
    logger.info("Preparando configuraciones del modelo...")
    config = XttsConfig()
    config.load_json(str(config_path))
    
    dataset_config = BaseDatasetConfig(
        formatter="ljspeech",
        dataset_name="spanish_spain_dataset",
        path=str(dataset_path),
        meta_file_train="metadata.csv",
        language="es"
    )
    config.datasets = [dataset_config]
    
    config.epochs = epochs
    config.batch_size = batch_size
    config.lr = lr
    config.save_step = 10000
    config.print_step = 10
    config.val_split_size = 0
    
    custom_config_path = output_path / "config.json"
    config.save_json(str(custom_config_path))
    
    logger.info("Inicializando modelo XTTS v2 para entrenamiento...")
    model = Xtts.init_from_config(config)
    
    logger.info("Cargando pesos preentrenados...")
    model.load_checkpoint(
        config,
        checkpoint_path=str(base_model_dir / "model.pth"),
        vocab_path=str(base_model_dir / "vocab.json"),
        speaker_file_path=str(base_model_dir / "speakers_xtts.pth")
    )
    
    logger.info("Congelando capas del decodificador de audio y vocoder...")
    for name, param in model.named_parameters():
        if "gpt" not in name:
            param.requires_grad = False
            
    telemetry_callback = WebTelemetryCallback(str(progress_file), epochs)
    
    logger.info("Configurando argumentos de PyTorch Trainer...")
    trainer_args = TrainerArgs(
        restore_path=None,
        skip_train_epoch=False,
        start_with_epoch=1,
        output_path=str(output_path),
        device="cuda" if torch.cuda.is_available() else "cpu",
        use_ddp=False,
        mixed_precision=True
    )
    
    trainer = Trainer(
        trainer_args,
        config,
        output_path=str(output_path),
        model=model,
        callbacks=[telemetry_callback]
    )
    
    logger.info("🚦 ¡Arrancando el bucle de entrenamiento neural!")
    trainer.fit()
    
    logger.info("Guardando pesos ajustados del GPT de forma optimizada...")
    gpt_weights_path = output_path / "custom_gpt.pth"
    torch.save(model.gpt.state_dict(), str(gpt_weights_path))
    
    shutil.copy(str(base_model_dir / "vocab.json"), str(output_path / "vocab.json"))
    shutil.copy(str(base_model_dir / "speakers_xtts.pth"), str(output_path / "speakers_xtts.pth"))
    
    logger.info("=========================================")
    logger.info("✓ ENTRENAMIENTO FINALIZADO CON ÉXITO")
    logger.info(f"Pesos del GPT guardados en: {gpt_weights_path}")
    logger.info("=========================================")
    return True

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Entrenador de XTTS v2 GPT")
    parser.add_argument("--dataset_dir", type=str, required=True, help="Carpeta del dataset en formato LJSpeech")
    parser.add_argument("--output_dir", type=str, required=True, help="Carpeta para guardar el modelo final")
    parser.add_argument("--epochs", type=int, default=10, help="Épocas")
    parser.add_argument("--batch_size", type=int, default=2, help="Lote")
    parser.add_argument("--lr", type=float, default=1e-5, help="Learning rate")
    
    args = parser.parse_args()
    
    progress_file = Path("training_progress.json")
    if progress_file.exists():
        os.remove(progress_file)
        
    try:
        iniciar_entrenamiento(args.dataset_dir, args.output_dir, args.epochs, args.batch_size, args.lr)
    except Exception as e:
        logger.error(f"Error fatal durante el entrenamiento: {e}")
        error_state = {
            "estado": "error",
            "mensaje": f"Error fatal: {str(e)}",
            "porcentaje": 0
        }
        with open(progress_file, "w", encoding="utf-8") as f:
            json.dump(error_state, f, indent=4)
        sys.exit(1)
