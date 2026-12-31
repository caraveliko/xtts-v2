# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — Módulos del Sistema
Logger unificado y definición de directorios.
"""

import os
import sys
import logging
import logging.handlers
from pathlib import Path

# --- PATCH DE COMPATIBILIDAD TRANSFORMERS 5.x / COQUI TTS ---
# Coqui TTS (stream_generator.py) importa BeamSearchScorer, ConstrainedBeamSearchScorer
# y otros símbolos que fueron eliminados del API pública en transformers >= 4.41.
# Este patch los inyecta como stubs antes de que Coqui TTS intente importarlos.
try:
    import transformers

    def _make_stub(name):
        """Crea una clase stub que acepta cualquier argumento."""
        def __init__(self, *args, **kwargs):
            pass
        return type(name, (), {"__init__": __init__})

    _SYMBOLS_NEEDED_BY_COQUI = [
        "BeamSearchScorer",
        "ConstrainedBeamSearchScorer",
        "DisjunctiveConstraint",
        "PhrasalConstraint",
    ]

    for _sym in _SYMBOLS_NEEDED_BY_COQUI:
        if not hasattr(transformers, _sym):
            # Intentar importar desde submódulos internos primero
            _found = False
            for _mod_path in [
                f"transformers.generation.beam_search",
                f"transformers.generation",
                f"transformers.generation.utils",
            ]:
                try:
                    import importlib as _il
                    _m = _il.import_module(_mod_path)
                    if hasattr(_m, _sym):
                        setattr(transformers, _sym, getattr(_m, _sym))
                        _found = True
                        break
                except Exception:
                    pass
            if not _found:
                # No está en ningún submódulo → crear stub para que el import no rompa
                setattr(transformers, _sym, _make_stub(_sym))

    # Parchear también transformers.generation.utils para SampleOutput y GenerateOutput
    # que stream_generator.py importa directamente desde ese submódulo
    _UTILS_SYMBOLS = ["SampleOutput", "GenerateOutput"]
    try:
        import importlib as _il
        _gen_utils = _il.import_module("transformers.generation.utils")
        for _sym in _UTILS_SYMBOLS:
            if not hasattr(_gen_utils, _sym):
                # Buscar nombres alternativos en transformers 5.x
                _alt_names = {
                    "SampleOutput": ["SampleDecoderOnlyOutput", "GenerateDecoderOnlyOutput"],
                    "GenerateOutput": ["GenerateDecoderOnlyOutput", "GenerateEncoderDecoderOutput"],
                }
                _found = False
                for _alt in _alt_names.get(_sym, []):
                    if hasattr(_gen_utils, _alt):
                        setattr(_gen_utils, _sym, getattr(_gen_utils, _alt))
                        _found = True
                        break
                if not _found:
                    setattr(_gen_utils, _sym, _make_stub(_sym))
    except Exception:
        pass

except Exception:
    pass


try:
    import types
    import unidic_lite
    unidic_mock = types.ModuleType("unidic")
    dicdir_val = getattr(unidic_lite, "DICDIR", None) or getattr(unidic_lite, "dicdir", "")
    setattr(unidic_mock, "DICDIR", dicdir_val)
    setattr(unidic_mock, "dicdir", dicdir_val)
    sys.modules["unidic"] = unidic_mock
except Exception:
    pass

# --- CONFIGURACIÓN DE ENTORNOS ---
PORT = int(os.getenv("PORT", "5002"))
HOST = os.getenv("HOST", "0.0.0.0")
WP_HOST = os.getenv("WP_HOST", "wordpress.lan")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# --- RUTAS DE DIRECTORIOS ---
BASE_DIR = Path(__file__).resolve().parent.parent
PRESETS_DIR = BASE_DIR / "presets"
TEMP_DIR = BASE_DIR / "temp_chunks"
JINGLES_DIR = BASE_DIR / "jingles"
MODELOS_DIR = BASE_DIR / "modelos_entrenados"
TRAINING_UPLOADS_DIR = BASE_DIR / "training_uploads"
TRAINING_DATASET_DIR = BASE_DIR / "training_dataset"

PRESETS_DIR.mkdir(parents=True, exist_ok=True)
TEMP_DIR.mkdir(parents=True, exist_ok=True)
JINGLES_DIR.mkdir(parents=True, exist_ok=True)
MODELOS_DIR.mkdir(parents=True, exist_ok=True)
TRAINING_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
TRAINING_DATASET_DIR.mkdir(parents=True, exist_ok=True)
(BASE_DIR / "static").mkdir(parents=True, exist_ok=True)

# --- CONFIGURACIÓN DE LOGGING ---
class ColorFormatter(logging.Formatter):
    GREY = "\x1b[38;20m"
    GREEN = "\x1b[32;20m"
    YELLOW = "\x1b[33;20m"
    RED = "\x1b[31;20m"
    BOLD_RED = "\x1b[31;1m"
    RESET = "\x1b[0m"
    
    FORMAT = "[%(asctime)s] [%(levelname)s] [%(filename)s:%(lineno)d] - %(message)s"
    FORMATS = {
        logging.DEBUG: GREY + FORMAT + RESET,
        logging.INFO: GREEN + FORMAT + RESET,
        logging.WARNING: YELLOW + FORMAT + RESET,
        logging.ERROR: RED + FORMAT + RESET,
        logging.CRITICAL: BOLD_RED + FORMAT + RESET
    }

    def format(self, record):
        log_fmt = self.FORMATS.get(record.levelno)
        formatter = logging.Formatter(log_fmt)
        return formatter.format(record)

logs_dir = BASE_DIR / "logs"
logs_dir.mkdir(parents=True, exist_ok=True)

logger = logging.getLogger("XTTS_Studio")
log_level_numeric = getattr(logging, LOG_LEVEL.upper(), logging.INFO)
logger.setLevel(log_level_numeric)

if not logger.handlers:
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(ColorFormatter())
    logger.addHandler(console_handler)

    file_handler = logging.handlers.RotatingFileHandler(
        filename=str(logs_dir / "app.log"),
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8"
    )
    file_fmt = logging.Formatter("[%(asctime)s] [%(levelname)s] [%(filename)s:%(lineno)d] - %(message)s")
    file_handler.setFormatter(file_fmt)
    logger.addHandler(file_handler)
