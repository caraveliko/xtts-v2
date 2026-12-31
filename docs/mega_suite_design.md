# Especificación de Diseño: Coqui XTTS v2 Studio Pro (Mega Suite DAW & API)

**Fecha:** 2026-05-28  
**Autor:** Antigravity AI  
**Estado:** Propuesto (Pendiente de Aprobación Final)

---

## 1. Visión General
Esta especificación detalla la evolución definitiva de **Coqui XTTS v2 Studio Pro** en una suite multimedia premium e interactiva. El sistema integrará una estación de trabajo de audio digital (DAW) de inteligencia artificial para audiolibros, podcasts de múltiples locutores con música de fondo, herramientas de traducción translingüe (doblaje de voz) y un servidor API local con streaming por chunks de bajísima latencia para domótica y asistentes de voz.

---

## 2. Arquitectura de Pestañas de la Suite

### Pestaña 1: ⚡ Clonación Rápida
*   Síntesis instantánea individual con controles de `Temperatura`, `Repetition Penalty` y `Speed`.
*   Historial persistente de audios de la sesión.

### Pestaña 2: 📚 Creador de Audiolibros
*   Analizador de texto y detección automática de personajes en diálogos.
*   Mapeador dinámico de locutores y voces.
*   Segmentación a menos de 250 caracteres por bloque para preservar la calidad.

### Pestaña 3: 🎙️ Estudio de Podcasts
*   Generador automático de diálogos alternados para dos locutores (`Presentador` e `Invitado`).
*   Integración de **Jingles musicales** personalizables para el inicio (Intro) y el fin (Outro) del programa.
*   Concatenación secuencial inteligente de jingles y locuciones con desvanecimientos cruzados (*crossfades*).

### Pestaña 4: 🎚️ Mezclador & Editor Multipista (Audio Ducking)
*   Cargador de audiolibros/podcasts generados y de **pistas de música de fondo**.
*   **Algoritmo de Audio Ducking (PyDub):**
    *   Escaneará las partes de voz para reducir la ganancia de la música de fondo de forma dinámica (ej: `-20 dB`).
    *   Aplicará fundidos suaves de 300 ms (*Fade-In* / *Fade-Out*) en las transiciones de voz y silencio.
*   Exportación masterizada del archivo unificado en WAV de alta fidelidad.

### Pestaña 5: 🌐 Traductor Translingüe (Doblaje)
*   Permite tomar una voz de referencia de idioma origen (ej: español) y generar locuciones en idiomas de destino (ej: inglés, francés, japonés) con la misma huella vocal del locutor original.

### Pestaña 6: 📂 Biblioteca de Voces (Preprocesamiento Activo)
*   Soporte para subir múltiples clips por personaje.
*   Preprocesador inteligente: normalización de ganancia, eliminación de silencios (dBFS < -40) y unión en clips WAV maestros optimizados de 12 segundos.
*   **Gestión y Eliminación:** Panel para borrar voces permanentemente de la biblioteca.

---

## 3. Servidor API de Streaming (FastAPI Engine)
La aplicación expondrá endpoints locales para integraciones externas:
*   `POST /api/tts`: Recibe JSON `{text, language, speaker_name}` y devuelve el archivo de audio.
*   `GET /api/stream`: Genera streaming de audio por chunks en tiempo real utilizando la segmentación rápida en la GPU para lograr respuestas iniciales por debajo de los 500 ms (apropiado para Home Assistant y chatbots de voz interactivos).

---

## 4. Flujo de Procesamiento y Datos Completo

```mermaid
graph TD
    A[Biblioteca de Voces: Multi-Muestras] -->|Preprocesar y Guardar| B[Presets WAV Maestros]
    C[Texto del Capítulo / Guion de Podcast] -->|Escanear y Mapear Voces| D[Bloques de Audio en GPU]
    B -->|Muestras de Referencia| D
    D -->|Procesar Secuencialmente| E[Clips de Voz Generados]
    E -->|Mezclador Multipista + Música Ambiente| F[Audio Ducking Automatizado]
    F -->|Exportar Masterizado| G[Archivo WAV/MP3 Final de Alta Fidelidad]
    H[Petición API Externa / Domótica] -->|FastAPI Engine| D
```
