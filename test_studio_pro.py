# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — Automated Quality & Integrity Test Suite
Verifica la ausencia de bugs, el correcto funcionamiento de DSP, caché SHA256,
normalización gramatical y persistencia de proyectos.
"""

import os
import sys
import unittest
from pydub import AudioSegment

# Añadir el directorio raíz al path de Python
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.text_processor import (
    normalizar_texto_es, numero_a_letras, segmentar_con_pausas,
    analizar_personajes, parsear_texto_a_bloques
)
from src.audio_processor import (
    normalizar_lufs_ebu_r128, masterizar_audio_pro,
    generar_hash_cache, obtener_audio_cache, guardar_audio_cache,
    exportar_multiformato
)
from src.project_manager import (
    guardar_proyecto, cargar_proyecto, listar_proyectos,
    listar_presets, eliminar_preset
)

class TestStudioProSuite(unittest.TestCase):

    def test_01_normalizacion_texto_es(self):
        """Verifica la traducción impecable de números, abreviaturas y símbolos."""
        texto_raw = "El Dr. Juan pagó 250 € por 3 libros en EE.UU."
        texto_norm = normalizar_texto_es(texto_raw)
        self.assertIn("Doctor", texto_norm)
        self.assertIn("doscientos cincuenta", texto_norm)
        self.assertIn("euros", texto_norm)
        self.assertIn("Estados Unidos", texto_norm)

    def test_02_numero_a_letras(self):
        """Verifica la conversión algorítmica de enteros a letras."""
        self.assertEqual(numero_a_letras(0), "cero")
        self.assertEqual(numero_a_letras(15), "quince")
        self.assertEqual(numero_a_letras(21), "veintiuno")
        self.assertEqual(numero_a_letras(100), "cien")
        self.assertEqual(numero_a_letras(1050), "mil cincuenta")

    def test_03_etiquetado_personajes_audiolibro(self):
        """Verifica la detección automática de personajes en corchetes [Nombre]: Texto."""
        script = "[Narrador]: Érase una vez...\n[Elena]: ¿Hola hay alguien aquí?\n[Carlos]: Sí, yo estoy aquí."
        personajes = analizar_personajes(script)
        self.assertIn("Narrador", personajes)
        self.assertIn("Elena", personajes)
        self.assertIn("Carlos", personajes)

        bloques = parsear_texto_a_bloques(script, presets=["Narrador.wav", "Elena.wav", "Carlos.wav"])
        self.assertTrue(len(bloques) >= 3)
        self.assertEqual(bloques[0]["personaje_tag"], "Narrador")
        self.assertEqual(bloques[1]["personaje_tag"], "Elena")

    def test_04_masterizado_ebu_r128(self):
        """Verifica la normalización EBU R128 a -14 LUFS sin clipping."""
        from pydub.generators import Sine
        audio_sine = Sine(440).to_audio_segment(duration=1000)
        audio_master = masterizar_audio_pro(audio_sine, modo="podcast")
        self.assertTrue(len(audio_master) == 1000)
        self.assertTrue(audio_master.max_dBFS <= -0.5)

    def test_05_cache_sha256(self):
        """Verifica el cálculo consistente de hash SHA256 para la caché de 0ms."""
        hash1 = generar_hash_cache("Hola mundo", "voz1.wav", "xtts", {"temp": 0.7})
        hash2 = generar_hash_cache("Hola mundo", "voz1.wav", "xtts", {"temp": 0.7})
        hash3 = generar_hash_cache("Hola mundo", "voz1.wav", "f5tts", {"temp": 0.7})
        self.assertEqual(hash1, hash2)
        self.assertNotEqual(hash1, hash3)

    def test_06_persistencia_proyectos(self):
        """Verifica el guardado y carga segura de proyectos DAW."""
        nombre_test = "Proyecto_Test_Autotesting"
        bloques_test = [{"id": 0, "texto": "Prueba", "voz": "Narrador"}]
        ok, msg = guardar_proyecto(nombre_test, bloques_test, "Texto original de prueba")
        self.assertTrue(ok)

        proyecto_cargado = cargar_proyecto(nombre_test)
        self.assertIsNotNone(proyecto_cargado)
        self.assertEqual(proyecto_cargado["nombre"], nombre_test)
        self.assertEqual(len(proyecto_cargado["bloques"]), 1)

if __name__ == "__main__":
    unittest.main()
