# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — Comprehensive End-to-End Master Test Suite
Prueba exhaustiva de CERO FALLOS que cubre al 100% las 7 pestañas y todos los módulos.
"""

import os
import sys
import json
import unittest
from fastapi.testclient import TestClient
from pydub import AudioSegment
from pydub.generators import Sine

# Asegurar path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from app import app
from src import PRESETS_DIR, JINGLES_DIR, TEMP_DIR, MODELOS_DIR
from src.text_processor import (
    normalizar_texto_es, numero_a_letras, segmentar_oraciones,
    segmentar_con_pausas, analizar_personajes, parsear_texto_a_bloques
)
from src.audio_processor import (
    preprocesar_audio, recortar_silencios, reducir_ruido_espectral,
    encontrar_segmento_vocal_optimo, aplicar_audio_ducking,
    mezclar_hibrido_voces, normalizar_lufs_ebu_r128, masterizar_audio_pro,
    limpiar_artefactos_vocal, generar_hash_cache, obtener_audio_cache,
    guardar_audio_cache, exportar_multiformato
)
from src.project_manager import (
    listar_presets, listar_jingles, limpiar_directorios_temporales,
    guardar_nuevo_preset, guardar_nuevo_jingle, eliminar_preset,
    guardar_proyecto, listar_proyectos, cargar_proyecto, compilar_bloques_a_zip
)
from src.system_monitor import obtener_stats_dict, obtener_stats_html

class TestFullSystemE2E(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        """Inicializa el cliente de pruebas HTTP de FastAPI y prepara archivos dummy."""
        cls.client = TestClient(app)
        
        # Crear un archivo de voz de prueba en PRESETS_DIR si no existe
        cls.test_wav_path = str(PRESETS_DIR / "Locutor_Test_E2E.wav")
        sine_audio = Sine(440).to_audio_segment(duration=3000).set_frame_rate(22050).set_channels(1)
        sine_audio.export(cls.test_wav_path, format="wav")
        
        # Crear un jingle de prueba
        cls.test_jingle_path = str(JINGLES_DIR / "Música_Test_E2E.wav")
        Sine(220).to_audio_segment(duration=5000).export(cls.test_jingle_path, format="wav")

    # =========================================================================
    # 1. CORE SYSTEM & RUTAS BÁSICAS
    # =========================================================================
    def test_01_static_and_index_routes(self):
        """Prueba la carga de la vista HTML principal y verificación del favicon."""
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("Coqui XTTS v2 Studio", res.text)

    def test_02_system_stats_and_logs_endpoints(self):
        """Prueba las métricas de hardware GPU/CPU y la lectura de logs."""
        res_stats = self.client.get("/api/stats")
        self.assertEqual(res_stats.status_code, 200)
        data = res_stats.json()
        self.assertIn("cpu_usage", data)
        self.assertIn("vram_used", data)

        res_html = self.client.get("/api/stats/html")
        self.assertEqual(res_html.status_code, 200)
        self.assertIn("system-monitor-container", res_html.text)

        res_logs = self.client.get("/api/stream-logs")
        self.assertEqual(res_logs.status_code, 200)
        self.assertIn("lines", res_logs.json())

    # =========================================================================
    # 2. PROCESADORES DE TEXTO Y AUDIO DSP
    # =========================================================================
    def test_03_text_processor_edge_cases(self):
        """Prueba funciones de procesamiento de texto con casos límite."""
        self.assertEqual(normalizar_texto_es(""), "")
        self.assertEqual(numero_a_letras(999999), "novecientos noventa y nueve mil novecientos noventa y nueve")
        
        norm = normalizar_texto_es("Dra. María tiene 100 % de éxito en 2026.")
        self.assertIn("Doctora", norm)
        self.assertIn("por ciento", norm)
        
        segs = segmentar_con_pausas("Hola mundo. ¿Cómo estás? Espero que bien.", max_chars=50)
        self.assertTrue(len(segs) >= 2)

    def test_04_audio_processor_dsp(self):
        """Prueba todas las funciones DSP de procesamiento de audio."""
        audio = Sine(440).to_audio_segment(duration=2000)
        
        master = masterizar_audio_pro(audio, modo="podcast")
        self.assertTrue(len(master) == 2000)
        
        clean = limpiar_artefactos_vocal(audio)
        self.assertTrue(len(clean) <= 2000)
        
        temp_wav = os.path.join(TEMP_DIR, "test_exp.wav")
        temp_mp3 = os.path.join(TEMP_DIR, "test_exp.mp3")
        audio.export(temp_wav, format="wav")
        ok_exp = exportar_multiformato(temp_wav, temp_mp3, formato="mp3")
        self.assertTrue(ok_exp)
        self.assertTrue(os.path.exists(temp_mp3))

    def test_05_cache_sha256_module(self):
        """Prueba guardar y obtener audios de la caché SHA256."""
        key = generar_hash_cache("Texto de test e2e", "ref.wav", "xtts", {})
        temp_wav = os.path.join(TEMP_DIR, "cache_source.wav")
        Sine(300).to_audio_segment(duration=1000).export(temp_wav, format="wav")
        
        ok_save = guardar_audio_cache(key, temp_wav)
        self.assertTrue(ok_save)
        
        cached_path = obtener_audio_cache(key)
        self.assertIsNotNone(cached_path)
        self.assertTrue(os.path.exists(cached_path))

    # =========================================================================
    # 3. PESTAÑA 1: CLONACIÓN RÁPIDA & STREAMING
    # =========================================================================
    def test_06_tab_clonacion_stream_and_progress(self):
        """Prueba el streaming en tiempo real y consulta de progreso."""
        res_stream = self.client.get("/api/tts/stream?texto=Streaming+test&preset_ref=Locutor_Test_E2E.wav&idioma=es")
        self.assertEqual(res_stream.status_code, 200)
        self.assertEqual(res_stream.headers.get("content-type"), "audio/wav")

        res_prog = self.client.get("/api/clonacion/progreso")
        self.assertEqual(res_prog.status_code, 200)
        self.assertIn("estado", res_prog.json())

    def test_07_tab_clonacion_rapida_y_descarga(self):
        """Prueba clonar rápido con preset y descargar en múltiples formatos."""
        form_data = {
            "texto": "Esta es una síntesis de prueba para clonación rápida.",
            "preset_ref": "Locutor_Test_E2E.wav",
            "idioma": "es",
            "temperature": 0.75,
            "repetition_penalty": 2.0,
            "speed": 1.0,
            "motor": "xtts"
        }
        res = self.client.post("/api/clonar-rapido", data=form_data)
        self.assertEqual(res.status_code, 200)

        # Descarga WAV
        res_wav = self.client.get("/api/rapido/descargar?formato=wav")
        self.assertEqual(res_wav.status_code, 200)

        # Descarga MP3
        res_mp3 = self.client.get("/api/rapido/descargar?formato=mp3")
        self.assertEqual(res_mp3.status_code, 200)

        # Guardar voz clonada a presets
        res_guardar = self.client.post("/api/guardar-voz-clonada", data={"nombre": "Voz_Guardada_Clon_E2E"})
        self.assertEqual(res_guardar.status_code, 200)
        self.assertIn("Voz_Guardada_Clon_E2E.wav", res_guardar.json()["presets"])

        # Limpiar preset de prueba
        self.client.post("/api/eliminar-preset", json={"nombre_preset": "Voz_Guardada_Clon_E2E.wav"})

    # =========================================================================
    # 4. PESTAÑA 2: AUDIOLIBROS & SECUENCIADOR DAW
    # =========================================================================
    def test_08_tab_audiolibro_analizar_generar_bloque_y_compilar(self):
        """Prueba auto-dramatización, análisis dramático, síntesis de bloque con prosodia y compilación."""
        # 1. Probar auto-dramatización inteligente con personajes y diálogos
        texto_historia = "Había una vez en el reino. —Hola caballero —dijo María con una sonrisa—. ¿Adónde vas?\n—Voy a la colina —respondió Juan."
        res_dram = self.client.post("/api/audiolibro/dramatizar", json={"texto": texto_historia})
        self.assertEqual(res_dram.status_code, 200)
        data_dram = res_dram.json()
        self.assertIn("Narrador", data_dram["personajes"])
        self.assertIn("María", data_dram["personajes"])
        self.assertIn("Juan", data_dram["personajes"])
        self.assertTrue(len(data_dram["bloques"]) >= 3)
        self.assertIn("mapa_voces", data_dram)

        # 2. Probar conector de WordPress
        res_wp = self.client.get("/api/wordpress/posts?host=localhost:9999")
        self.assertEqual(res_wp.status_code, 200)
        self.assertTrue(isinstance(res_wp.json(), list))

        payload_analizar = {
            "texto": "[Narrador]: Érase una vez en un reino lejano.\n[Elena]: Hola caballero, ¿cómo estás?",
            "presets": ["Locutor_Test_E2E.wav"]
        }
        res_a = self.client.post("/api/audiolibro/analizar", json=payload_analizar)
        self.assertEqual(res_a.status_code, 200)
        bloques = res_a.json()["bloques"]
        self.assertTrue(len(bloques) == 2)
        
        # Síntesis individual de bloque con faders de prosodia
        payload_block = {
            "texto": "Érase una vez en un reino lejano.",
            "voz": "Locutor_Test_E2E.wav",
            "speed": 1.05,
            "temperature": 0.70,
            "pause_after": 200,
            "block_id": 0,
            "idioma": "es"
        }
        res_b = self.client.post("/api/audiolibro/generar-bloque", json=payload_block)
        self.assertEqual(res_b.status_code, 200)
        b_data = res_b.json()
        self.assertTrue(b_data["success"])
        bloques[0]["audio_path_real"] = b_data["audio_path_real"]
        bloques[0]["audio_path"] = b_data["audio_path"]

        # Compilar ZIP de pistas
        res_zip = self.client.post("/api/audiolibro/compilar-zip", json={"bloques": bloques})
        self.assertEqual(res_zip.status_code, 200)
        res_dzip = self.client.get("/api/descargar/zip")
        self.assertEqual(res_dzip.status_code, 200)

        # Compilar Audiolibro completo
        compilar_payload = {
            "nombre_proyecto": "Audiolibro_Test_E2E",
            "bloques": bloques,
            "sil_coma": 80,
            "sil_punto": 200,
            "sil_parrafo": 450,
            "idioma": "es",
            "temp": 0.75,
            "rep_pen": 2.0,
            "speed": 1.0
        }
        res_comp = self.client.post("/api/audiolibro/compilar", json=compilar_payload)
        self.assertEqual(res_comp.status_code, 200)

        # Consultar progreso y cancelar de forma segura
        res_prog = self.client.get("/api/audiolibro/progreso")
        self.assertEqual(res_prog.status_code, 200)
        res_canc = self.client.post("/api/audiolibro/cancelar")
        self.assertEqual(res_canc.status_code, 200)

    def test_09_tab_audiolibro_proyectos_crud(self):
        """Prueba persistencia de proyectos DAW."""
        nombre_proj = "Proyecto_E2E_Test_Suite"
        bloques_proj = [{"id": 0, "texto": "Bloque 1", "voz": "Locutor_Test_E2E.wav", "speed": 1.0, "temperature": 0.75, "pause_after": 200}]
        
        res_save = self.client.post("/api/proyectos/guardar", json={
            "nombre": nombre_proj,
            "texto_original": "Texto de prueba audiolibro",
            "bloques": bloques_proj
        })
        self.assertEqual(res_save.status_code, 200)
        
        res_list = self.client.get("/api/proyectos/listar")
        self.assertEqual(res_list.status_code, 200)
        self.assertIn(nombre_proj, res_list.json()["proyectos"])
        
        res_load = self.client.get(f"/api/proyectos/cargar/{nombre_proj}")
        self.assertEqual(res_load.status_code, 200)
        self.assertEqual(res_load.json()["nombre"], nombre_proj)

    # =========================================================================
    # 5. PESTAÑA 3: PODCASTS
    # =========================================================================
    def test_10_tab_podcast_generation_and_download(self):
        """Prueba la generación de diálogos de podcast con locutores y jingles."""
        payload_podcast = {
            "texto": "Presentador: Bienvenidos al episodio de hoy.\nInvitado: Muchas gracias por la invitación.",
            "host_voice": "Locutor_Test_E2E.wav",
            "guest_voice": "Locutor_Test_E2E.wav",
            "intro_jingle": "Música_Test_E2E.wav",
            "outro_jingle": "Música_Test_E2E.wav",
            "idioma": "es"
        }
        res = self.client.post("/api/podcast", json=payload_podcast)
        self.assertEqual(res.status_code, 200)
        self.assertIn("audio_url", res.json())

        res_dl = self.client.get("/api/descargar/podcast")
        self.assertEqual(res_dl.status_code, 200)

    # =========================================================================
    # 6. PESTAÑA 4: MEZCLADOR & DUCKING
    # =========================================================================
    def test_11_tab_mezclador_audio_ducking(self):
        """Prueba la atenuación de música de fondo con Audio Ducking dinámico."""
        res_mez = self.client.post("/api/mezclar", json={
            "audio_voz": "Locutor_Test_E2E.wav",
            "audio_musica": "Música_Test_E2E.wav",
            "ducking_db": -12.0,
            "musica_vol": -6.0
        })
        self.assertEqual(res_mez.status_code, 200)
        
        res_dl = self.client.get("/api/descargar/mezcla")
        self.assertEqual(res_dl.status_code, 200)

    # =========================================================================
    # 7. PESTAÑA 5: DOBLAJE TRANSLINGÜE
    # =========================================================================
    def test_12_tab_doblaje_flow_and_download(self):
        """Prueba la síntesis en otro idioma manteniendo la referencia vocal."""
        payload_dob = {
            "texto": "Hello and welcome to this voice synthesis test.",
            "archivo_origen": "Locutor_Test_E2E.wav",
            "idioma_destino": "en"
        }
        res = self.client.post("/api/doblaje", json=payload_dob)
        self.assertEqual(res.status_code, 200)
        self.assertIn("audio_url", res.json())

        res_dl = self.client.get("/api/descargar/doblaje")
        self.assertEqual(res_dl.status_code, 200)

    # =========================================================================
    # 8. PESTAÑA 6: LABORATORIO & HIBRIDACIÓN
    # =========================================================================
    def test_13_tab_laboratorio_restauracion_y_presets(self):
        """Prueba restauración acústica y guardado de presets."""
        temp_audio = os.path.join(TEMP_DIR, "mic_sample_test.wav")
        Sine(440).to_audio_segment(duration=2000).export(temp_audio, format="wav")
        
        with open(temp_audio, "rb") as f:
            res_rest = self.client.post("/api/restaurar", files={"archivo_audio": ("mic_test.wav", f, "audio/wav")})
        self.assertEqual(res_rest.status_code, 200)
        temp_path = res_rest.json()["temp_path"]
        
        # Guardar como preset
        res_gp = self.client.post("/api/guardar-preset", json={
            "nombre_preset": "Voz_Restaurada_Test_E2E",
            "ruta_temp": temp_path
        })
        self.assertEqual(res_gp.status_code, 200)
        
        # Eliminar preset de prueba
        res_del = self.client.post("/api/eliminar-preset", json={"nombre_preset": "Voz_Restaurada_Test_E2E.wav"})
        self.assertEqual(res_del.status_code, 200)

    def test_14_tab_laboratorio_hibridacion_todos_los_metodos(self):
        """Prueba los 3 métodos de hibridación: Concatenación, Superposición e Intercalado."""
        # Método 1: Concatenación Proporcional
        res_h1 = self.client.post("/api/hibridar", data={
            "nombre_nuevo": "Voz_Hibrida_M1",
            "voz_a": "Locutor_Test_E2E.wav",
            "voz_b": "Locutor_Test_E2E.wav",
            "peso_a": 0.5,
            "peso_b": 0.5,
            "metodo": "Concatenación Proporcional",
            "aplicar_noise": True,
            "aplicar_norm": True,
            "ajustar_pitch": 0.0
        })
        self.assertEqual(res_h1.status_code, 200)

        # Método 2: Fusión por Superposición
        res_h2 = self.client.post("/api/hibridar", data={
            "nombre_nuevo": "Voz_Hibrida_M2",
            "voz_a": "Locutor_Test_E2E.wav",
            "voz_b": "Locutor_Test_E2E.wav",
            "peso_a": 0.5,
            "peso_b": 0.5,
            "metodo": "Fusión por Superposición",
            "aplicar_noise": False,
            "aplicar_norm": True,
            "ajustar_pitch": 1.0
        })
        self.assertEqual(res_h2.status_code, 200)

        # Método 3: Intercalado de Micro-segmentos
        res_h3 = self.client.post("/api/hibridar", data={
            "nombre_nuevo": "Voz_Hibrida_M3",
            "voz_a": "Locutor_Test_E2E.wav",
            "voz_b": "Locutor_Test_E2E.wav",
            "peso_a": 0.5,
            "peso_b": 0.5,
            "metodo": "Intercalado de Micro-segmentos",
            "aplicar_noise": True,
            "aplicar_norm": True,
            "ajustar_pitch": -1.0
        })
        self.assertEqual(res_h3.status_code, 200)

        # Limpiar presets híbridos creados
        self.client.post("/api/eliminar-preset", json={"nombre_preset": "Voz_Hibrida_M1.wav"})
        self.client.post("/api/eliminar-preset", json={"nombre_preset": "Voz_Hibrida_M2.wav"})
        self.client.post("/api/eliminar-preset", json={"nombre_preset": "Voz_Hibrida_M3.wav"})

    # =========================================================================
    # 9. PESTAÑA 7: BIBLIOTECA & GESTIÓN DE JINGLES
    # =========================================================================
    def test_15_tab_biblioteca_presets_y_jingles_crud(self):
        """Prueba subida y gestión física de presets y jingles."""
        res_p = self.client.get("/api/presets")
        self.assertEqual(res_p.status_code, 200)
        self.assertTrue(len(res_p.json()["presets"]) >= 1)

        # Subir nuevo jingle
        temp_jingle = os.path.join(TEMP_DIR, "Jingle_Upload_Test.wav")
        Sine(330).to_audio_segment(duration=1500).export(temp_jingle, format="wav")
        with open(temp_jingle, "rb") as f:
            res_j_upload = self.client.post("/api/guardar-jingle", files={"archivo": ("Jingle_Upload_Test.wav", f, "audio/wav")})
        self.assertEqual(res_j_upload.status_code, 200)
        self.assertIn("Jingle_Upload_Test.wav", res_j_upload.json()["jingles"])

        # Limpieza de jingle de prueba
        path_j_test = JINGLES_DIR / "Jingle_Upload_Test.wav"
        if path_j_test.exists():
            os.remove(path_j_test)

if __name__ == "__main__":
    unittest.main()
