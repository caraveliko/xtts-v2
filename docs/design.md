# Especificación de Diseño: Coqui XTTS v2 Studio (Audiolibros Multi-Personaje)

**Fecha:** 2026-05-28  
**Autor:** Antigravity AI  
**Estado:** Propuesto (Pendiente de Aprobación Final)

---

## 1. Visión General del Proyecto
El objetivo de este proyecto es dotar a la instalación local de **Coqui XTTS v2** de una suite web interactiva de nivel profesional utilizando **Gradio**. La suite estará optimizada para la GPU **NVIDIA GeForce RTX 4060 Ti (16 GB VRAM)** y se centrará en un flujo de trabajo avanzado para la **creación de audiolibros dinámicos con múltiples personajes** y voces clonadas de manera completamente automatizada.

---

## 2. Requisitos del Sistema y Hardware
*   **Aceleración CUDA:** Ejecución nativa de PyTorch con CUDA 12.1 en precisión FP16.
*   **VRAM Límite:** Mantener la huella de memoria por debajo de los 6-8 GB de VRAM para dejar margen libre en la RTX 4060 Ti de 16 GB.
*   **Persistencia:** Almacenamiento local de voces clonadas en una biblioteca reutilizable.

---

## 3. Arquitectura del Software

### Pestaña 1: Estudio de Clonación Rápida
*   Entrada de texto simple y muestra de audio de referencia.
*   Perillas avanzadas de control de generación:
    *   `Temperatura` (Rango: 0.1 - 1.0, Defecto: 0.65)
    *   `Repetition Penalty` (Rango: 1.0 - 10.0, Defecto: 2.0)
    *   `Speed` (Rango: 0.5 - 2.0, Defecto: 1.0)
*   Historial interactivo en la parte inferior para reproducir y descargar audios generados previamente.

### Pestaña 2: Audiolibros Multi-Personaje (Pestaña Principal)
*   **Entrada:** Caja de texto para capítulos e idioma de salida.
*   **Analizador de Diálogos:**
    *   Escaneará el texto mediante expresiones regulares buscando guiones de diálogo (`—`), comillas (`"`) o nombres con dos puntos (`Pedro:`).
    *   Listará dinámicamente los personajes identificados en la interfaz de usuario.
*   **Mapeador de Voces:**
    *   Permite asociar a cada personaje una voz de la biblioteca o subir un archivo `.wav` individual de referencia.
*   **Procesador por Lotes:**
    *   Dividirá las oraciones de forma inteligente (máximo 250 caracteres por segmento) para evitar distorsiones de audio.
    *   Generará los archivos secuencialmente usando el modelo en la GPU.
    *   Concatenará los segmentos finales usando `pydub` insertando silencios de 200 ms entre oraciones y 500 ms en los cambios de locutor.

### Pestaña 3: Biblioteca de Voces
*   Permite subir y guardar muestras de voz permanentemente en `~/Documentos/Proyectos/xtts-v2/presets/` con un nombre asignado por el usuario.
*   Los presets se cargarán dinámicamente en los desplegables de las demás pestañas.

---

## 4. Flujo de Datos del Procesamiento de Audiolibros

```mermaid
graph TD
    A[Pegar Capítulo de Texto] --> B[Analizar Diálogos e Identificar Personajes]
    B --> C[Asignar Muestras de Voz a Personajes y Narrador]
    C --> D[Segmentar Texto por Oraciones < 250 car.]
    D --> E[Procesar Secuencialmente en GPU RTX 4060 Ti con XTTS v2]
    E --> F[Concatenar Fragmentos de Audio con PyDub]
    F --> G[Generar Archivo de Audio MP3/WAV Completo]
    G --> H[Mostrar en la WebUI para Reproducción y Descarga]
```

---

## 5. Plan de Pruebas y Robustez
1.  **Validación de Parser:** Probar la segmentación de un texto con múltiples formatos de diálogos para certificar que todos los personajes se extraen correctamente.
2.  **Validación de GPU:** Controlar que la memoria VRAM no aumente tras múltiples llamadas secuenciales de clonación.
3.  **Validación de Audio:** Verificar que la concatenación no produzca chasquidos ni saltos bruscos en el sonido.
