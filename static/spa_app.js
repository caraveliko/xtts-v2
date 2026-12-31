/* ===== LÓGICA DE INTERACCIÓN SPA: ESTACIÓN DE TRABAJO DAW PREMIUM ===== */

// FUNCIONES GLOBALES EN WINDOW PARA EVENTOS INLINE HTML
window.aplicarPresetRitmo = function(tipo) {
    const ritmoPresets = {
        fluido:    { coma: 50,  punto: 120, pregunta: 150, parrafo: 250 },
        narracion: { coma: 80,  punto: 200, pregunta: 220, parrafo: 450 },
        dramatico: { coma: 120, punto: 350, pregunta: 300, parrafo: 700 },
        podcast:   { coma: 60,  punto: 160, pregunta: 180, parrafo: 300 }
    };

    const key = (tipo || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    const config = ritmoPresets[key] || ritmoPresets.fluido;

    const faders = {
        "sil-coma": config.coma,
        "sil-punto": config.punto,
        "sil-pregunta": config.pregunta,
        "sil-parrafo": config.parrafo
    };

    for (const [id, val] of Object.entries(faders)) {
        const el = document.getElementById(id);
        const valLabel = document.getElementById(`val-${id}`);
        if (el) {
            el.value = val;
            if (valLabel) {
                valLabel.innerText = `${val} ms`;
            }
            el.dispatchEvent(new Event("input", { bubbles: true }));
        }
    }

    // Iluminación LED activa en los botones de preset
    document.querySelectorAll(".btn-rhythm-preset").forEach(btn => {
        const btnPreset = (btn.getAttribute("data-preset") || btn.innerText).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
        if (btnPreset.includes(key) || key.includes(btnPreset)) {
            btn.classList.add("active");
            btn.style.boxShadow = "0 0 14px var(--accent-cyan)";
            btn.style.borderColor = "var(--accent-cyan)";
        } else {
            btn.classList.remove("active");
            btn.style.boxShadow = "none";
            btn.style.borderColor = "";
        }
    });
};

document.addEventListener("DOMContentLoaded", () => {
    
    // --- ESTADO GLOBAL DE LA APP ---
    const AppState = {
        presets: [],
        jingles: [],
        wpPosts: [],
        audioContext: null,
        analyser: null,
        dataArray: null,
        source: null,
        animationFrameId: null,
        isPlaying: false,
        sequencerBlocks: [] // Bloques del audiolibro cargados en el sequencer
    };

    // Elementos Globales de Audio y Cinta DAW
    const globalAudio = document.getElementById("global-audio");
    const playBtn = document.getElementById("audio-play-btn");
    const pauseBtn = document.getElementById("audio-pause-btn");
    const stopBtn = document.getElementById("audio-stop-btn");
    const seekSlider = document.getElementById("audio-seek");
    const durationLabel = document.getElementById("audio-duration");
    const tapeTimer = document.getElementById("tape-timer");
    const tapeStatus = document.getElementById("tape-status");
    const reelL = document.getElementById("reel-l");
    const reelR = document.getElementById("reel-r");
    const canvas = document.getElementById("visualizer-canvas");
    const canvasCtx = canvas.getContext("2d");

    // Ajustar resolución del Canvas
    function resizeCanvas() {
        canvas.width = canvas.parentElement.clientWidth;
        canvas.height = canvas.parentElement.clientHeight;
    }
    resizeCanvas();
    window.addEventListener("resize", resizeCanvas);

    // --- 1. HUD: LECTURA EN TIEMPO REAL DE HARDWARE (RTX 4060 Ti & CPU) ---
    function updateHardwareHud() {
        fetch("/api/stats")
            .then(res => res.json())
            .then(data => {
                if (data.error) return;
                
                // Actualizar CPU
                document.getElementById("val-cpu").innerText = `${data.cpu_usage.toFixed(1)}%`;
                const badgeCpu = document.getElementById("badge-cpu");
                badgeCpu.innerText = `🔥 ${data.cpu_temp}`;
                badgeCpu.style.color = getTempColor(data.cpu_temp_val);
                badgeCpu.style.borderColor = getTempColor(data.cpu_temp_val) + "33";
                document.getElementById("bar-cpu").style.width = `${data.cpu_usage}%`;

                // Actualizar RAM
                document.getElementById("val-ram").innerText = `${data.ram_usage.toFixed(1)}%`;
                document.getElementById("bar-ram").style.width = `${data.ram_usage}%`;

                // Actualizar VRAM (RTX 4060 Ti)
                document.getElementById("val-vram").innerText = `${data.vram_used} / ${data.vram_total} MB (${data.vram_percent.toFixed(1)}%)`;
                const badgeVram = document.getElementById("badge-vram");
                badgeVram.innerText = `🔥 ${data.gpu_temp}`;
                badgeVram.style.color = getTempColor(data.gpu_temp_val);
                badgeVram.style.borderColor = getTempColor(data.gpu_temp_val) + "33";
                document.getElementById("bar-vram").style.width = `${data.vram_percent}%`;

                // Actualizar TOPS (IA)
                document.getElementById("val-tops").innerText = `${data.tops.toFixed(1)} TOPS`;
                document.getElementById("bar-tops").style.width = `${data.tops_percent}%`;
            })
            .catch(err => console.error("Error actualizando HUD:", err));
    }

    function getTempColor(temp) {
        if (temp > 75) return "#f43f5e"; // Rojo neón
        if (temp > 55) return "#f97316"; // Naranja LED
        return "#22d3ee"; // Cian neón
    }

    // Actualizar HUD cada 5 segundos para reducir carga innecesaria de red
    updateHardwareHud();
    setInterval(updateHardwareHud, 5000);

    // --- 1.1 CONSOLA VIRTUAL: POLLING A COLOR DESDE ARCHIVO DE LOGS FISICO ---
    function updateStudioVirtualConsoles() {
        fetch("/api/stream-logs")
            .then(res => res.json())
            .then(data => {
                if (data.lines && data.lines.length > 0) {
                    const consoles = [
                        document.getElementById("console-clonacion"),
                        document.getElementById("console-audiolibro"),
                        document.getElementById("console-podcast"),
                        document.getElementById("console-mezclador"),
                        document.getElementById("console-doblaje"),
                        document.getElementById("console-laboratorio")
                    ];

                    consoles.forEach(con => {
                        if (!con) return;
                        
                        const placeholder = con.querySelector(".text-muted");
                        if (placeholder && placeholder.innerText.includes("Esperando")) {
                            con.innerHTML = "";
                        }

                        let htmlContent = "";
                        data.lines.forEach(line => {
                            let className = "text-muted";
                            if (line.includes("[DEBUG]")) className = "text-muted";
                            else if (line.includes("[INFO]")) {
                                if (line.includes("DAW") || line.includes("Compilación")) className = "text-success";
                                else className = "text-cyan";
                            }
                            else if (line.includes("[WARNING]")) className = "text-pink";
                            else if (line.includes("[ERROR]") || line.includes("[CRITICAL]")) className = "text-pink";

                            const cleanMsg = line.replace(/^\[.*?\]\s*\[.*?\]\s*\[.*?\]\s*-\s*/, "> ");
                            htmlContent += `<span class="console-line ${className}">${escapeHtml(cleanMsg)}</span>`;
                        });

                        con.innerHTML = htmlContent;
                        con.scrollTop = con.scrollHeight;
                    });
                }
            })
            .catch(err => console.error("Error cargando log stream:", err));
    }

    function escapeHtml(text) {
        return text
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }

    // Iniciar feed de logs cada 5 segundos de forma limpia
    updateStudioVirtualConsoles();
    setInterval(updateStudioVirtualConsoles, 5000);


    // --- 2. TABS: NAVEGACIÓN FLUIDA SIN PARPADEOS ---
    const tabButtons = document.querySelectorAll(".tab-btn");
    const tabContents = document.querySelectorAll(".tab-content");

    tabButtons.forEach(btn => {
        btn.addEventListener("click", () => {
            const targetTab = btn.getAttribute("data-tab");
            
            tabButtons.forEach(b => b.classList.remove("active"));
            tabContents.forEach(c => c.classList.remove("active"));
            
            btn.classList.add("active");
            document.getElementById(targetTab).classList.add("active");
        });
    });


    // --- 3. AUDIO WEB API: ESPECTRÓGRAFO ANALIZADOR EN TIEMPO REAL ---
    function initAudioContext() {
        if (AppState.audioContext) return;

        const AudioContext = window.AudioContext || window.webkitAudioContext;
        AppState.audioContext = new AudioContext();
        AppState.analyser = AppState.audioContext.createAnalyser();
        AppState.analyser.fftSize = 256;

        AppState.source = AppState.audioContext.createMediaElementSource(globalAudio);
        AppState.source.connect(AppState.analyser);
        AppState.analyser.connect(AppState.audioContext.destination);

        const bufferLength = AppState.analyser.frequencyBinCount;
        AppState.dataArray = new Uint8Array(bufferLength);
    }

    function drawVisualizer() {
        AppState.animationFrameId = requestAnimationFrame(drawVisualizer);
        if (!AppState.analyser || !AppState.dataArray) return;

        AppState.analyser.getByteFrequencyData(AppState.dataArray);

        const width = canvas.width;
        const height = canvas.height;

        canvasCtx.fillStyle = "#04060b";
        canvasCtx.fillRect(0, 0, width, height);

        // Pintar cuadrícula DAW de fondo (sutil e integrada)
        canvasCtx.strokeStyle = "rgba(99, 102, 241, 0.03)";
        canvasCtx.lineWidth = 1;
        for (let i = 0; i < width; i += 32) {
            canvasCtx.beginPath();
            canvasCtx.moveTo(i, 0);
            canvasCtx.lineTo(i, height);
            canvasCtx.stroke();
        }
        for (let i = 0; i < height; i += 16) {
            canvasCtx.beginPath();
            canvasCtx.moveTo(0, i);
            canvasCtx.lineTo(width, i);
            canvasCtx.stroke();
        }

        const barWidth = (width / AppState.dataArray.length) * 1.3;
        let barHeight;
        let x = 0;

        for (let i = 0; i < AppState.dataArray.length; i++) {
            barHeight = (AppState.dataArray[i] / 255) * height * 0.85;

            // Crear gradiente elegante esmeralda/índigo para las barras
            const grad = canvasCtx.createLinearGradient(0, height, 0, height - barHeight);
            grad.addColorStop(0, "rgba(16, 185, 129, 0.1)");    // Esmeralda translúcido base
            grad.addColorStop(0.5, "rgba(16, 185, 129, 0.75)"); // Esmeralda sólido medio
            grad.addColorStop(0.9, "rgba(99, 102, 241, 0.85)");  // Índigo punta
            grad.addColorStop(1, "rgba(255, 255, 255, 0.95)");  // Blanco pico

            canvasCtx.fillStyle = grad;
            canvasCtx.fillRect(x, height - barHeight, barWidth - 1.5, barHeight);

            // Reflejo LED de pico sutil
            if (barHeight > 4) {
                canvasCtx.fillStyle = "rgba(255, 255, 255, 0.55)";
                canvasCtx.fillRect(x, height - barHeight - 1.5, barWidth - 1.5, 1.5);
            }

            x += barWidth;
        }

        // Actualizar VU meters estéreo L/R en vivo en la cabecera
        const vuL = document.getElementById("vu-meter-l");
        const vuR = document.getElementById("vu-meter-r");
        if (vuL && vuR && AppState.dataArray.length > 0) {
            const avgL = AppState.dataArray.slice(0, Math.floor(AppState.dataArray.length / 2)).reduce((a, b) => a + b, 0) / (AppState.dataArray.length / 2);
            const avgR = AppState.dataArray.slice(Math.floor(AppState.dataArray.length / 2)).reduce((a, b) => a + b, 0) / (AppState.dataArray.length / 2);
            const pctL = Math.min(100, Math.max(10, (avgL / 255) * 140));
            const pctR = Math.min(100, Math.max(10, (avgR / 255) * 140));
            vuL.style.width = `${pctL}%`;
            vuR.style.width = `${pctR}%`;
        }
    }


    // --- 4. REPRODUCTOR MASTER DE AUDIO & TAPE ANIMATIONS ---
    const downloadBtn = document.getElementById("audio-download-btn");
    let currentLoadedAudioPath = "";
    let currentLoadedAudioLabel = "";

    function loadAudioInMaster(path, label = "STUDIO MASTER DAW") {
        initAudioContext();
        globalAudio.src = path;
        globalAudio.load();
        
        tapeStatus.innerText = label.toUpperCase();
        currentLoadedAudioPath = path;
        currentLoadedAudioLabel = label;
        
        // Habilitar controles
        playBtn.disabled = false;
        pauseBtn.disabled = false;
        stopBtn.disabled = false;
        seekSlider.disabled = false;
        if (downloadBtn) {
            downloadBtn.disabled = false;
        }
        
        // Iniciar reproducción
        playAudio();
    }

    function playAudio() {
        if (AppState.audioContext && AppState.audioContext.state === "suspended") {
            AppState.audioContext.resume();
        }
        globalAudio.play();
        AppState.isPlaying = true;
        
        if (reelL) reelL.classList.add("spinning");
        if (reelR) reelR.classList.add("spinning");
        
        if (!AppState.animationFrameId) {
            drawVisualizer();
        }
    }

    function pauseAudio() {
        globalAudio.pause();
        AppState.isPlaying = false;
        if (reelL) reelL.classList.remove("spinning");
        if (reelR) reelR.classList.remove("spinning");
    }

    function stopAudio() {
        globalAudio.pause();
        globalAudio.currentTime = 0;
        AppState.isPlaying = false;
        if (reelL) reelL.classList.remove("spinning");
        if (reelR) reelR.classList.remove("spinning");
        updateTimeline();
    }

    playBtn.addEventListener("click", playAudio);
    pauseBtn.addEventListener("click", pauseAudio);
    stopBtn.addEventListener("click", stopAudio);

    if (downloadBtn) {
        downloadBtn.addEventListener("click", () => {
            if (!currentLoadedAudioPath) return;

            // Si es un archivo ZIP (capítulos empaquetados), descargarlo directamente
            if (currentLoadedAudioPath.endsWith(".zip")) {
                const a = document.createElement("a");
                a.href = currentLoadedAudioPath;
                a.download = `${currentLoadedAudioLabel.toLowerCase().replace(/[^a-z0-9]+/g, "_")}.zip`;
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
                return;
            }

            const formatSelect = document.getElementById("audio-download-format");
            const selectedFormat = formatSelect ? formatSelect.value : "wav";

            downloadBtn.innerText = "⏳ Transcodificando...";
            downloadBtn.disabled = true;

            const formData = new FormData();
            formData.append("audio_path", currentLoadedAudioPath);
            formData.append("formato", selectedFormat);

            fetch("/api/convertir-audio", {
                method: "POST",
                body: formData
            })
            .then(res => {
                if (!res.ok) throw new Error("Error en la transcodificación de audio");
                return res.blob();
            })
            .then(blob => {
                downloadBtn.innerText = "📥 Descargar";
                downloadBtn.disabled = false;

                const url = URL.createObjectURL(blob);
                const a = document.createElement("a");
                a.href = url;
                const safeLabel = currentLoadedAudioLabel.toLowerCase().replace(/[^a-z0-9]+/g, "_");
                a.download = `${safeLabel || "audio_sintetizado"}.${selectedFormat}`;
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
                URL.revokeObjectURL(url);
            })
            .catch(err => {
                downloadBtn.innerText = "❌ Error FMT";
                downloadBtn.disabled = false;
                console.error("Error al descargar en formato:", err);
                // Intento fallback de descargar archivo original directo
                const a = document.createElement("a");
                a.href = currentLoadedAudioPath;
                a.download = `${currentLoadedAudioLabel.toLowerCase().replace(/[^a-z0-9]+/g, "_")}.wav`;
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
            });
        });
    }

    globalAudio.addEventListener("timeupdate", updateTimeline);
    globalAudio.addEventListener("ended", () => {
        stopAudio();
    });

    seekSlider.addEventListener("input", () => {
        const seekTo = globalAudio.duration * (seekSlider.value / 100);
        globalAudio.currentTime = seekTo;
    });

    function updateTimeline() {
        const curTime = globalAudio.currentTime;
        const duration = globalAudio.duration || 0;
        
        if (duration > 0) {
            seekSlider.value = (curTime / duration) * 100;
        } else {
            seekSlider.value = 0;
        }

        // Formatear timer de la Cinta (Counter)
        const min = Math.floor(curTime / 60);
        const sec = Math.floor(curTime % 60);
        const ms = Math.floor((curTime % 1) * 100);
        tapeTimer.innerText = `${min.toString().padStart(2, "0")}:${sec.toString().padStart(2, "0")}.${ms.toString().padStart(2, "0")}`;

        // Formatear Timer de duración
        const durMin = Math.floor(duration / 60);
        const durSec = Math.floor(duration % 60);
        durationLabel.innerText = `${min.toString().padStart(2, "0")}:${sec.toString().padStart(2, "0")} / ${durMin.toString().padStart(2, "0")}:${durSec.toString().padStart(2, "0")}`;
    }


    // --- 5. CARGA INICIAL DE PRESETS Y JINGLES ---
    function loadInitialModels() {
        fetch("/api/entrenamiento/modelos")
            .then(res => res.json())
            .then(data => {
                if (data.success) {
                    const dropdowns = document.querySelectorAll(".dropdown-modelos");
                    dropdowns.forEach(dd => {
                        const currentValue = dd.value;
                        dd.innerHTML = "";
                        
                        const optBase = document.createElement("option");
                        optBase.value = "base";
                        optBase.innerText = "Base XTTS v2 (Original Coqui)";
                        dd.appendChild(optBase);

                        data.models.forEach(model => {
                            const opt = document.createElement("option");
                            opt.value = model;
                            opt.innerText = `Personalizado: ${model} 🇪🇸`;
                            dd.appendChild(opt);
                        });
                        
                        if (currentValue && [...dd.options].some(o => o.value === currentValue)) {
                            dd.value = currentValue;
                        }
                    });
                }
            })
            .catch(err => console.error("Error cargando modelos:", err));
    }

    function loadInitialLibrary() {
        // Cargar Presets
        fetch("/api/presets")
            .then(res => res.json())
            .then(data => {
                const presets = Array.isArray(data) ? data : (data.presets || []);
                AppState.presets = presets;
                updateDropdowns(".dropdown-presets", presets, true);
                // Cargar listados de eliminar en Biblioteca
                updateDropdowns("#lib-presets-eliminar", presets, false);
            })
            .catch(err => console.error("Error cargando presets:", err));

        // Cargar Jingles
        fetch("/api/jingles")
            .then(res => res.json())
            .then(data => {
                const jingles = Array.isArray(data) ? data : (data.jingles || []);
                AppState.jingles = jingles;
                updateDropdowns(".dropdown-jingles", jingles, true);
            })
            .catch(err => console.error("Error cargando jingles:", err));

        // Cargar Modelos neuronales en caliente
        loadInitialModels();
    }

    function updateDropdowns(selector, rawList, addNinguno = false) {
        const list = Array.isArray(rawList) ? rawList : (rawList?.presets || rawList?.jingles || []);
        const dropdowns = document.querySelectorAll(selector);
        dropdowns.forEach(dd => {
            const currentValue = dd.value;
            dd.innerHTML = "";
            
            if (addNinguno) {
                const opt = document.createElement("option");
                opt.value = "Ninguno";
                opt.innerText = "Ninguno";
                dd.appendChild(opt);
            }

            list.forEach(item => {
                const opt = document.createElement("option");
                opt.value = item;
                opt.innerText = item.replace(".wav", "").replace(".mp3", "").replace(/_/g, " ");
                dd.appendChild(opt);
            });

            if (currentValue && list.includes(currentValue)) {
                dd.value = currentValue;
            }
        });
    }

    loadInitialLibrary();


    // --- 6. ASIGNACIONES DE SLIDERS (FADERS) INTERACTIVOS ---
    const faders = document.querySelectorAll(".daw-fader");
    faders.forEach(fader => {
        fader.addEventListener("input", () => {
            const idVal = "val-" + fader.id;
            const indicator = document.getElementById(idVal);
            if (!indicator) return;

            if (fader.id.includes("speed")) {
                indicator.innerText = `${parseFloat(fader.value).toFixed(1)}x`;
            } else if (fader.id.includes("temp") || fader.id.includes("penalty") || fader.id.includes("topp") || fader.id.includes("length-penalty")) {
                indicator.innerText = parseFloat(fader.value).toFixed(2);
            } else if (fader.id.includes("topk")) {
                indicator.innerText = parseInt(fader.value);
            } else if (fader.id.includes("ducking") || fader.id.includes("music-vol")) {
                indicator.innerText = `${fader.value} dB`;
            } else if (fader.id.includes("peso")) {
                indicator.innerText = `Peso: ${fader.value}%`;
            } else if (fader.id.includes("pitch")) {
                indicator.innerText = `${parseFloat(fader.value).toFixed(1)} Semitonos`;
            } else if (fader.id.includes("limit")) {
                indicator.innerText = `${fader.value} seg`;
            } else if (fader.id.includes("silence") || fader.id.startsWith("sil-")) {
                indicator.innerText = `${fader.value} ms`;
            }
        });
    });

    // --- 6.2 PRESETS DE SÍNTESIS VOCAL Y RESTAURACIÓN EN CALIENTE ---
    const presetsSintesis = {
        defecto: {
            temp: 0.65,
            penalty: 2.0,
            topp: 0.8,
            topk: 50,
            "length-penalty": 1.0,
            speed: 1.0
        },
        narracion: {
            temp: 0.45,
            penalty: 5.0,
            topp: 0.5,
            topk: 56,
            "length-penalty": 1.4,
            speed: 1.0
        },
        teatral: {
            temp: 0.85,
            penalty: 1.5,
            topp: 0.9,
            topk: 30,
            "length-penalty": 0.8,
            speed: 1.0
        },
        agil: {
            temp: 0.55,
            penalty: 3.0,
            topp: 0.7,
            topk: 60,
            "length-penalty": 1.2,
            speed: 1.15
        },
        segura: {
            temp: 0.35,
            penalty: 6.0,
            topp: 0.4,
            topk: 70,
            "length-penalty": 1.5,
            speed: 0.95
        }
    };

    const presetSelect = document.getElementById("sintesis-preset-select");
    const btnResetFaders = document.getElementById("btn-reset-faders");

    function aplicarPreset(presetKey) {
        const config = presetsSintesis[presetKey];
        if (!config) return;

        const mappings = {
            "clon-temp": config.temp,
            "clon-penalty": config.penalty,
            "clon-topp": config.topp,
            "clon-topk": config.topk,
            "clon-length-penalty": config["length-penalty"],
            "clon-speed": config.speed
        };

        for (const [id, value] of Object.entries(mappings)) {
            const el = document.getElementById(id);
            if (el) {
                el.value = value;
                // Disparar evento input para actualizar indicación en caliente
                el.dispatchEvent(new Event("input"));
            }
        }
    }

    if (presetSelect) {
        presetSelect.addEventListener("change", () => {
            const val = presetSelect.value;
            aplicarPreset(val);
        });
    }

    if (btnResetFaders) {
        btnResetFaders.addEventListener("click", () => {
            if (presetSelect) {
                presetSelect.value = "defecto";
            }
            aplicarPreset("defecto");
        });
    }

    // --- PRESETS DE RITMO Y PAUSAS POR PUNTUACIÓN ---
    // Event listener de respaldar clics en cualquier botón de ritmo
    document.addEventListener("click", (e) => {
        const btn = e.target.closest(".btn-rhythm-preset");
        if (btn) {
            const p = btn.getAttribute("data-preset") || btn.innerText;
            window.aplicarPresetRitmo(p);
        }
    });

    // Event listener de respaldar clics en cualquier botón de ritmo
    document.addEventListener("click", (e) => {
        const btn = e.target.closest(".btn-rhythm-preset");
        if (btn) {
            const p = btn.getAttribute("data-preset") || btn.innerText;
            window.aplicarPresetRitmo(p);
        }
    });

    // --- CONTADOR Y ESTIMACIÓN DE TIEMPO DE LOCUCIÓN EN TIEMPO REAL ---
    const clonTextarea = document.getElementById("clon-texto");
    const metaWords = document.getElementById("text-meta-words");
    const metaChars = document.getElementById("text-meta-chars");
    const metaTime = document.getElementById("text-meta-time");
    const btnFormatText = document.getElementById("btn-format-text");

    function updateTextMeta() {
        if (!clonTextarea) return;
        const text = clonTextarea.value || "";
        const charCount = text.length;
        const words = text.trim() ? text.trim().split(/\s+/).length : 0;
        // Estimación locución en español ~2.5 palabras/segundo
        const estimatedSeconds = Math.ceil(words / 2.5);

        if (metaChars) metaChars.innerText = `🔤 ${charCount} car.`;
        if (metaWords) metaWords.innerText = `📝 ${words} palabras`;
        if (metaTime) metaTime.innerText = `⏱️ ~${estimatedSeconds}s`;
    }

    if (clonTextarea) {
        clonTextarea.addEventListener("input", updateTextMeta);
    }

    if (btnFormatText && clonTextarea) {
        btnFormatText.addEventListener("click", () => {
            let txt = clonTextarea.value || "";
            txt = txt.replace(/\s+/g, " ").replace(/\n\s*\n/g, "\n\n").strip ? txt.trim() : txt;
            clonTextarea.value = txt.trim();
            updateTextMeta();
        });
    }


    // --- 7. TABS 1: SUBIDAS Y CLONACIÓN RÁPIDA ---
    const clonFile = document.getElementById("clon-file");
    const clonFileLabel = document.getElementById("clon-file-label");
    const btnRecordMic = document.getElementById("btn-record-mic");
    const clonMicLabel = document.getElementById("clon-mic-label");
    let micBlob = null;
    let mediaRecorder = null;
    let micStream = null;

    const clonPreset = document.getElementById("clon-preset");
    const consoleClon = document.getElementById("console-clonacion");

    if (clonPreset) {
        clonPreset.addEventListener("change", () => {
            if (clonPreset.value !== "Ninguno") {
                clonFile.value = "";
                clonFileLabel.innerText = "Ningún archivo cargado";
                clonFileLabel.style.color = "";
                micBlob = null;
                clonMicLabel.innerText = "Inactivo";
                clonMicLabel.style.color = "";
                consoleClon.innerHTML = `<span class="console-line text-cyan">> Voz guardada seleccionada: ${clonPreset.value.replace(".wav", "").replace(/_/g, " ")}. Listo para sintetizar.</span>`;
            }
        });
    }

    clonFile.addEventListener("change", () => {
        if (clonFile.files.length > 0) {
            clonFileLabel.innerText = clonFile.files[0].name;
            clonFileLabel.style.color = "var(--neon-cyan)";
            if (clonPreset) clonPreset.value = "Ninguno";
            micBlob = null;
            clonMicLabel.innerText = "Inactivo";
            clonMicLabel.style.color = "";
        } else {
            clonFileLabel.innerText = "Ningún archivo cargado";
            clonFileLabel.style.color = "";
        }
    });

    btnRecordMic.addEventListener("click", () => {
        if (mediaRecorder && mediaRecorder.state === "recording") {
            // Detener grabación
            mediaRecorder.stop();
            micStream.getTracks().forEach(track => track.stop());
            btnRecordMic.innerText = "🎤 Grabar Voz";
            btnRecordMic.classList.remove("btn-stop-proc");
            clonMicLabel.innerText = "Grabación finalizada";
            clonMicLabel.style.color = "var(--neon-cyan)";
        } else {
            // Iniciar grabación
            navigator.mediaDevices.getUserMedia({ audio: true })
                .then(stream => {
                    micStream = stream;
                    const chunks = [];
                    mediaRecorder = new MediaRecorder(stream);
                    mediaRecorder.ondataavailable = e => chunks.push(e.data);
                    mediaRecorder.onstop = () => {
                        micBlob = new Blob(chunks, { type: "audio/wav" });
                        if (clonPreset) clonPreset.value = "Ninguno";
                        clonFile.value = "";
                        clonFileLabel.innerText = "Ningún archivo cargado";
                        clonFileLabel.style.color = "";
                    };
                    mediaRecorder.start();
                    btnRecordMic.innerText = "🛑 Detener";
                    btnRecordMic.classList.add("btn-stop-proc");
                    clonMicLabel.innerText = "Grabando micrófono...";
                    clonMicLabel.style.color = "var(--neon-pink)";
                })
                .catch(err => {
                    console.error("Acceso mic denegado:", err);
                    clonMicLabel.innerText = "Error micrófono";
                });
        }
    });

    const formClonacion = document.getElementById("form-clonacion");
    const outputClon = document.getElementById("output-clonacion");

    formClonacion.addEventListener("submit", e => {
        e.preventDefault();
        
        const texto = document.getElementById("clon-texto").value;
        const preset = document.getElementById("clon-preset").value;
        const idioma = document.getElementById("clon-idioma").value;
        const speed = document.getElementById("clon-speed").value;
        const temp = document.getElementById("clon-temp").value;
        const penalty = document.getElementById("clon-penalty").value;
        const topp = document.getElementById("clon-topp").value;
        const topk = document.getElementById("clon-topk").value;
        const lengthPenalty = document.getElementById("clon-length-penalty").value;
        const modelo = document.getElementById("clon-modelo").value;
        const motor = document.getElementById("clon-motor")?.value ?? "xtts";

        // Consola virtual
        consoleClon.innerHTML = `<span class="console-line text-cyan">> Iniciando síntesis con Motor [${motor.toUpperCase()}]...</span>`;
        consoleClon.innerHTML += `<span class="console-line text-muted">> Parámetros: Temp=${temp}, RepPenalty=${penalty}, Velocidad=${speed}, Modelo=${modelo}</span>`;
        
        const formData = new FormData();
        formData.append("motor", motor);
        formData.append("motor_seleccionado", motor);
        formData.append("texto", texto);
        formData.append("text", texto);
        formData.append("preset_ref", preset);
        formData.append("preset_seleccionado", preset);
        formData.append("idioma", idioma);
        formData.append("speed", speed);
        formData.append("temperature", temp);
        formData.append("temp", temp);
        formData.append("repetition_penalty", penalty);
        formData.append("rep_pen", penalty);
        formData.append("top_p", topp);
        formData.append("top_k", topk);
        formData.append("length_penalty", lengthPenalty);
        formData.append("modelo_seleccionado", modelo);

        // Pausas por puntuación
        formData.append("sil_coma",     document.getElementById("sil-coma")?.value     ?? 80);
        formData.append("sil_punto",    document.getElementById("sil-punto")?.value    ?? 200);
        formData.append("sil_parrafo",  document.getElementById("sil-parrafo")?.value  ?? 450);
        formData.append("sil_pregunta", document.getElementById("sil-pregunta")?.value ?? 200);

        consoleClon.innerHTML += `<span class="console-line text-muted">> Pausas: coma=${document.getElementById('sil-coma')?.value}ms | punto=${document.getElementById('sil-punto')?.value}ms | párrafo=${document.getElementById('sil-parrafo')?.value}ms | ?=${document.getElementById('sil-pregunta')?.value}ms</span>`;

        if (clonFile.files.length > 0) {
            formData.append("audio_ref", clonFile.files[0]);
            formData.append("audio_subido", clonFile.files[0]);
            consoleClon.innerHTML += `<span class="console-line text-violet">> Cargando archivo de referencia: ${clonFile.files[0].name}...</span>`;
        }
        if (micBlob) {
            formData.append("audio_ref", micBlob, "mic_ref.wav");
            formData.append("audio_mic", micBlob, "mic_ref.wav");
            consoleClon.innerHTML += `<span class="console-line text-violet">> Cargando captura de micrófono...</span>`;
        }

        consoleClon.innerHTML += `<span class="console-line text-pink">> Conectando con el motor de inferencia neuronal...</span>`;
        outputClon.style.display = "none";

        // Referencias de Barra de Progreso Premium
        const progressContainer = document.getElementById("clon-progress-container");
        const progressFill = document.getElementById("clon-progress-fill");
        const progressStatus = document.getElementById("clon-progress-status");
        const progressPercent = document.getElementById("clon-progress-percent");

        // Inicializar barra de progreso al 5%
        progressContainer.style.display = "block";
        progressFill.style.width = "5%";
        progressPercent.innerText = "5%";
        progressStatus.innerText = "> Inicializando motor de clonación...";

        let lastMessage = "";

        // Iniciar Polling de Progreso a 400ms para reportar el avance en tiempo real
        const progressInterval = setInterval(() => {
            fetch("/api/clonacion/progreso")
            .then(res => res.json())
            .then(data => {
                if (data.estado !== "inactivo") {
                    progressFill.style.width = `${data.porcentaje}%`;
                    progressPercent.innerText = `${data.porcentaje}%`;
                    progressStatus.innerText = `> ${data.mensaje}`;

                    // Añadir líneas de log detalladas en consola virtual al cambiar de mensaje
                    if (data.mensaje && data.mensaje !== lastMessage) {
                        lastMessage = data.mensaje;
                        consoleClon.innerHTML += `<span class="console-line text-muted">> [${data.porcentaje}%] ${data.mensaje}</span>`;
                        consoleClon.scrollTop = consoleClon.scrollHeight;
                    }
                }
            })
            .catch(err => console.error("Error en polling de progreso:", err));
        }, 400);

        fetch("/api/clonar-rapido", {
            method: "POST",
            body: formData
        })
        .then(res => {
            clearInterval(progressInterval); // Limpiar interval inmediatamente al terminar la petición
            if (!res.ok) {
                return res.json().then(err => { throw new Error(err.error || "Error de síntesis"); });
            }
            return res.blob();
        })
        .then(blob => {
            const url = URL.createObjectURL(blob);
            
            // Finalizar barra de progreso al 100%
            progressFill.style.width = "100%";
            progressPercent.innerText = "100%";
            progressStatus.innerText = "> ¡Proceso completado con éxito!";
            
            consoleClon.innerHTML += `<span class="console-line text-success">✓ Locución generada con éxito!</span>`;
            consoleClon.innerHTML += `<span class="console-line text-cyan">> Masterización finalizada. Cargando reproductor...</span>`;
            
            outputClon.style.display = "block";
            
            // Visualizador interactivo de forma de onda con WaveSurfer.js
            const wavesurferContainer = document.getElementById("clon-wavesurfer-container");
            if (wavesurferContainer && typeof WaveSurfer !== "undefined") {
                wavesurferContainer.innerHTML = "";
                try {
                    const wavesurfer = WaveSurfer.create({
                        container: '#clon-wavesurfer-container',
                        waveColor: '#6366f1',
                        progressColor: '#10b981',
                        cursorColor: '#22d3ee',
                        height: 75,
                        barWidth: 2,
                        barGap: 3,
                        barRadius: 2
                    });
                    wavesurfer.load(url);
                } catch (eWs) {
                    console.warn("WaveSurfer fallback:", eWs);
                }
            }

            // Descarga multiformato (MP3 320k, AAC, FLAC, OGG, WAV)
            const btnDownloadMulti = document.getElementById("btn-download-multiformat");
            if (btnDownloadMulti) {
                btnDownloadMulti.onclick = () => {
                    const fmt = document.getElementById("select-export-format")?.value || "mp3";
                    window.open(`/api/rapido/descargar?formato=${fmt}`, "_blank");
                };
            }

            const loadBtn = document.getElementById("btn-load-clon-master");
            
            // Desenlazar antiguos eventos
            const newLoadBtn = loadBtn.cloneNode(true);
            loadBtn.parentNode.replaceChild(newLoadBtn, loadBtn);
            
            newLoadBtn.addEventListener("click", () => {
                loadAudioInMaster(url, "Clonación Neural Masterizada");
            });

            // Lógica asíncrona de guardado de preset en biblioteca
            const btnSavePreset = document.getElementById("btn-save-clon-preset");
            const inputGroupPreset = document.getElementById("save-preset-input-group");
            const inputNewName = document.getElementById("new-preset-name");
            const btnConfirmSave = document.getElementById("btn-confirm-save-preset");

            // Ocultar input y limpiar
            inputGroupPreset.style.display = "none";
            inputNewName.value = "";

            btnSavePreset.onclick = () => {
                if (inputGroupPreset.style.display === "none") {
                    inputGroupPreset.style.display = "block";
                    inputNewName.focus();
                } else {
                    inputGroupPreset.style.display = "none";
                }
            };

            btnConfirmSave.onclick = () => {
                const nombreVoz = inputNewName.value.trim();
                if (!nombreVoz) {
                    consoleClon.innerHTML += `<span class="console-line text-pink">⚠️ Error: Especifica un nombre para la voz.</span>`;
                    return;
                }

                consoleClon.innerHTML += `<span class="console-line text-cyan">> Guardando voz '${nombreVoz}' en biblioteca de presets...</span>`;
                
                const saveFormData = new FormData();
                saveFormData.append("nombre", nombreVoz);

                fetch("/api/guardar-voz-clonada", {
                    method: "POST",
                    body: saveFormData
                })
                .then(r => {
                    if (!r.ok) {
                        return r.json().then(e => { throw new Error(e.error || "Error al registrar la voz"); });
                    }
                    return r.json();
                })
                .then(data => {
                    consoleClon.innerHTML += `<span class="console-line text-success">✓ ${data.message}</span>`;
                    
                    // Actualizar todos los dropdowns de la app al vuelo
                    AppState.presets = data.presets;
                    updateDropdowns(".dropdown-presets", data.presets, true);
                    updateDropdowns("#lib-presets-eliminar", data.presets, false);
                    
                    // Ocultar controles y limpiar
                    inputGroupPreset.style.display = "none";
                    inputNewName.value = "";
                })
                .catch(err => {
                    consoleClon.innerHTML += `<span class="console-line text-pink">❌ Error: ${err.message}</span>`;
                });
            };
        })
        .catch(err => {
            clearInterval(progressInterval); // Detener polling en caso de error fatal
            progressFill.style.width = "0%";
            progressPercent.innerText = "0%";
            progressStatus.innerText = "> Proceso interrumpido debido a un error";
            consoleClon.innerHTML += `<span class="console-line text-pink">❌ Error fatal: ${err.message}</span>`;
        });
    });

    // --- BOTÓN DE PREESCUCHA STREAMING EN TIEMPO REAL (<500ms) ---
    const btnClonStream = document.getElementById("btn-clon-stream");
    if (btnClonStream) {
        btnClonStream.addEventListener("click", () => {
            const texto = document.getElementById("clon-texto").value.trim();
            if (!texto) {
                consoleClon.innerHTML += `<span class="console-line text-pink">⚠️ Introduce un texto para iniciar el streaming.</span>`;
                return;
            }

            const preset = document.getElementById("clon-preset")?.value || "Ninguno";
            const idioma = document.getElementById("clon-idioma")?.value || "es";
            const speed = document.getElementById("clon-speed")?.value || 1.0;
            const temp = document.getElementById("clon-temp")?.value || 0.75;
            const motor = document.getElementById("clon-motor")?.value || "xtts";

            consoleClon.innerHTML = `<span class="console-line text-cyan">> ⚡ Iniciando Streaming en GPU (<500ms) con motor [${motor.toUpperCase()}]...</span>`;
            consoleClon.innerHTML += `<span class="console-line text-muted">> Transmitiendo trozos de audio en vivo al reproductor maestro...</span>`;

            btnClonStream.innerText = "⏳ Conectando...";
            btnClonStream.disabled = true;

            const streamUrl = `/api/tts/stream?texto=${encodeURIComponent(texto)}&preset_ref=${encodeURIComponent(preset)}&idioma=${encodeURIComponent(idioma)}&speed=${speed}&temperature=${temp}&motor=${motor}&t=${Date.now()}`;

            // Cargar streaming en la consola principal de audio
            loadAudioInMaster(streamUrl, "Streaming en Tiempo Real (<500ms)");

            setTimeout(() => {
                btnClonStream.innerText = "⚡ Preescucha Streaming";
                btnClonStream.disabled = false;
            }, 1200);
        });
    }

    // --- 8. TABS 2: AUDIOLIBROS & SECUENCIADOR DAW POR BLOQUES ---
    const wpHostInput = document.getElementById("wp-host-input");
    const btnWpFetch = document.getElementById("btn-wp-fetch");
    const wpPostsSelect = document.getElementById("wp-posts-select");
    const textLibro = document.getElementById("libro-texto");
    const btnAutoDramatizar = document.getElementById("btn-auto-dramatizar");
    const btnDramatizarLm = document.getElementById("btn-dramatizar-lmstudio");
    const castingStudioPanel = document.getElementById("casting-studio-panel");
    const castingCardsGrid = document.getElementById("casting-cards-grid");
    const castingTotalChars = document.getElementById("casting-total-characters");
    const btnAnalizar = document.getElementById("btn-analizar-bloques");
    const sequencerBlocksDiv = document.getElementById("sequencer-blocks");
    const sequencerActions = document.querySelector(".daw-sequencer-actions");
    const detectedCharactersBar = document.getElementById("detected-characters-bar");
    const charactersBadgesList = document.getElementById("characters-badges-list");

    // --- SELECTORES DEL PANEL DIRECTOR IA ---
    const iaProviderSelect = document.getElementById("ia-provider-select");
    const iaModelSelect = document.getElementById("ia-model-select");
    const iaStatusBadge = document.getElementById("ia-provider-status-badge");
    const btnIaRefreshModels = document.getElementById("btn-ia-refresh-models");
    const btnIaOpenEditor = document.getElementById("btn-ia-open-editor");

    // --- ESTADO LOCAL DE PROVEEDORES ---
    AppState.iaProviders = [];
    AppState.iaTemplates = {};
    AppState.activeProviderId = null;

    // =====================================================================
    // SISTEMA MULTI-PROVEEDOR IA
    // =====================================================================

    const TIPO_HINTS = {
        lmstudio: "🖥️ <strong>LM Studio / Local</strong>: Servidor OpenAI-compatible corriendo en tu red. No necesita API Key. Ej: <code>http://192.168.1.52:1234</code>",
        openai: "🌐 <strong>OpenAI</strong>: Usa <code>https://api.openai.com/v1</code> como host. Necesita API Key (<code>sk-...</code>). Modelos: gpt-4o, gpt-4o-mini, o1...",
        anthropic: "🟠 <strong>Anthropic Claude</strong>: Usa <code>https://api.anthropic.com</code> como host. Necesita API Key. Modelos: claude-opus-4-5, claude-sonnet-4-5...",
        custom_openai: "⚙️ <strong>Custom OpenAI-compatible</strong>: Ollama (<code>http://localhost:11434/v1</code>), Groq (<code>https://api.groq.com/openai/v1</code>), Mistral, Together, etc. API Key según servicio.",
    };

    async function loadProviders() {
        try {
            const res = await fetch("/api/ia/proveedores");
            if (!res.ok) throw new Error();
            const data = await res.json();
            AppState.iaProviders = data.proveedores || [];
        } catch { AppState.iaProviders = []; }

        // Cargar plantillas
        try {
            const res2 = await fetch("/api/ia/templates");
            if (res2.ok) {
                const d = await res2.json();
                AppState.iaTemplates = d.templates || {};
            }
        } catch {}

        renderProviderSelector();
    }

    function renderProviderSelector() {
        if (!iaProviderSelect) return;
        iaProviderSelect.innerHTML = "";
        AppState.iaProviders.forEach(p => {
            const opt = document.createElement("option");
            opt.value = p.id;
            opt.innerText = p.nombre;
            if (p.id === AppState.activeProviderId) opt.selected = true;
            iaProviderSelect.appendChild(opt);
        });

        if (!AppState.activeProviderId && AppState.iaProviders.length > 0) {
            AppState.activeProviderId = AppState.iaProviders[0].id;
            iaProviderSelect.value = AppState.activeProviderId;
        }

        // Cargar modelos del proveedor activo
        if (AppState.activeProviderId) {
            const prov = AppState.iaProviders.find(p => p.id === AppState.activeProviderId);
            if (prov) populateModelSelect(prov.modelos_cache || []);
        }
    }

    function populateModelSelect(modelos, recomendado = "") {
        if (!iaModelSelect) return;
        iaModelSelect.innerHTML = "";
        if (!modelos || modelos.length === 0) {
            const opt = document.createElement("option");
            opt.value = "";
            opt.innerText = "Sin modelos (refresca o configura)";
            iaModelSelect.appendChild(opt);
            return;
        }
        modelos.forEach(m => {
            const opt = document.createElement("option");
            opt.value = m;
            opt.innerText = m;
            if (m === recomendado) opt.selected = true;
            iaModelSelect.appendChild(opt);
        });
    }

    async function refreshProviderModels(providerId) {
        if (!providerId) return;
        if (iaStatusBadge) {
            iaStatusBadge.className = "badge-status badge-offline";
            iaStatusBadge.innerText = "⏳ Conectando...";
        }
        if (btnIaRefreshModels) { btnIaRefreshModels.innerText = "⏳..."; btnIaRefreshModels.disabled = true; }

        try {
            const res = await fetch(`/api/ia/proveedores/${providerId}/modelos`);
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();

            // Actualizar cache local
            const prov = AppState.iaProviders.find(p => p.id === providerId);
            if (prov) prov.modelos_cache = data.modelos || [];

            populateModelSelect(data.modelos || [], data.modelo_recomendado || "");

            if (iaStatusBadge) {
                if (data.conectado) {
                    iaStatusBadge.className = "badge-status badge-online";
                    iaStatusBadge.innerText = `🟢 ${data.modelos.length} modelos`;
                } else {
                    iaStatusBadge.className = "badge-status badge-offline";
                    iaStatusBadge.innerText = "⚠️ Sin conexión";
                }
            }
        } catch (e) {
            if (iaStatusBadge) {
                iaStatusBadge.className = "badge-status badge-offline";
                iaStatusBadge.innerText = "🔴 Error";
            }
        } finally {
            if (btnIaRefreshModels) { btnIaRefreshModels.innerText = "🔄 Modelos"; btnIaRefreshModels.disabled = false; }
        }
    }

    if (iaProviderSelect) {
        iaProviderSelect.addEventListener("change", () => {
            AppState.activeProviderId = iaProviderSelect.value;
            const prov = AppState.iaProviders.find(p => p.id === AppState.activeProviderId);
            if (prov) {
                populateModelSelect(prov.modelos_cache || []);
                // Auto-refresh si no hay modelos en cache
                if (!prov.modelos_cache || prov.modelos_cache.length === 0) {
                    refreshProviderModels(AppState.activeProviderId);
                } else {
                    if (iaStatusBadge) {
                        iaStatusBadge.className = "badge-status badge-online";
                        iaStatusBadge.innerText = `💾 ${prov.modelos_cache.length} mod (cache)`;
                    }
                }
            }
        });
    }

    if (btnIaRefreshModels) {
        btnIaRefreshModels.addEventListener("click", () => {
            refreshProviderModels(AppState.activeProviderId);
        });
    }

    // =====================================================================
    // EDITOR DE PROVEEDORES IA (MODAL)
    // =====================================================================

    const iaModal = document.getElementById("ia-providers-modal");
    const iaProvidersList = document.getElementById("ia-providers-list");
    const iaFormTitle = document.getElementById("ia-form-title");
    const iaFormId = document.getElementById("ia-form-id");
    const iaFormNombre = document.getElementById("ia-form-nombre");
    const iaFormTipo = document.getElementById("ia-form-tipo");
    const iaFormHost = document.getElementById("ia-form-host");
    const iaFormApiKey = document.getElementById("ia-form-apikey");
    const iaTipoHint = document.getElementById("ia-tipo-hint");
    const iaTemplatesBar = document.getElementById("ia-templates-bar");

    function openProvidersEditor() {
        if (!iaModal) return;
        iaModal.style.display = "flex";
        renderProvidersEditorList();
        renderTemplatesBar();
        resetProviderForm();
    }

    function closeProvidersEditor() {
        if (iaModal) iaModal.style.display = "none";
    }

    function resetProviderForm(prov = null) {
        if (!iaFormId) return;
        iaFormId.value = prov ? prov.id : "";
        if (iaFormTitle) iaFormTitle.innerText = prov ? `✏️ Editando: ${prov.nombre}` : "➕ Añadir Proveedor";
        if (iaFormNombre) iaFormNombre.value = prov ? prov.nombre : "";
        if (iaFormTipo) iaFormTipo.value = prov ? prov.tipo : "lmstudio";
        if (iaFormHost) iaFormHost.value = prov ? prov.host : "";
        if (iaFormApiKey) iaFormApiKey.value = prov ? (prov.api_key || "") : "";
        updateTipoHint();
    }

    function updateTipoHint() {
        if (!iaTipoHint || !iaFormTipo) return;
        const tipo = iaFormTipo.value;
        iaTipoHint.innerHTML = TIPO_HINTS[tipo] || "Configura el endpoint y API Key según tu proveedor.";

        // Autorellenar host si está vacío
        if (iaFormHost && !iaFormHost.value && AppState.iaTemplates[tipo]) {
            iaFormHost.value = AppState.iaTemplates[tipo].host || "";
        }
    }

    function renderProvidersEditorList() {
        if (!iaProvidersList) return;
        iaProvidersList.innerHTML = "";
        if (!AppState.iaProviders || AppState.iaProviders.length === 0) {
            iaProvidersList.innerHTML = `<div style="color:var(--text-muted); font-size:12px; text-align:center; padding:12px;">No hay proveedores configurados. Añade uno abajo.</div>`;
            return;
        }

        AppState.iaProviders.forEach(p => {
            const tipoIcons = { lmstudio: "🖥️", openai: "🌐", anthropic: "🟠", custom_openai: "⚙️" };
            const icon = tipoIcons[p.tipo] || "🤖";
            const hasKey = p.api_key && p.api_key.length > 0;
            
            const row = document.createElement("div");
            row.style.cssText = "display:flex; align-items:center; justify-content:space-between; background:rgba(255,255,255,0.03); border:1px solid rgba(255,255,255,0.07); border-radius:8px; padding:10px 14px; gap:10px;";
            row.innerHTML = `
                <div style="display:flex; align-items:center; gap:10px; flex:1; min-width:0;">
                    <span style="font-size:18px;">${icon}</span>
                    <div style="min-width:0;">
                        <div style="font-weight:700; font-size:13px; color:#fff; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${p.nombre}</div>
                        <div style="font-size:10.5px; color:var(--text-muted); font-family:var(--font-mono);">${p.host}</div>
                    </div>
                </div>
                <div style="display:flex; align-items:center; gap:6px; flex-shrink:0;">
                    ${hasKey ? '<span style="font-size:10px; background:rgba(16,185,129,0.15); color:#34d399; border:1px solid rgba(16,185,129,0.3); padding:2px 7px; border-radius:12px; font-weight:700;">🔑 Con clave</span>' : '<span style="font-size:10px; color:var(--text-muted); background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.08); padding:2px 7px; border-radius:12px;">Sin clave</span>'}
                    <button data-edit="${p.id}" class="btn-mini-refresh" style="color:#c084fc; border-color:rgba(167,139,250,0.3);">✏️</button>
                    <button data-del="${p.id}" class="btn-mini-refresh" style="color:#f87171; border-color:rgba(239,68,68,0.3);">🗑️</button>
                </div>
            `;

            row.querySelector(`[data-edit="${p.id}"]`).addEventListener("click", () => {
                resetProviderForm(p);
            });
            row.querySelector(`[data-del="${p.id}"]`).addEventListener("click", async () => {
                if (!confirm(`¿Eliminar el proveedor "${p.nombre}"?`)) return;
                await fetch(`/api/ia/proveedores/${p.id}`, { method: "DELETE" });
                await loadProviders();
                renderProvidersEditorList();
            });

            iaProvidersList.appendChild(row);
        });
    }

    function renderTemplatesBar() {
        if (!iaTemplatesBar) return;
        iaTemplatesBar.innerHTML = "";
        const tipoLabels = {
            lmstudio: "🖥️ LM Studio",
            openai: "🌐 OpenAI",
            anthropic: "🟠 Anthropic",
            custom_openai: "⚙️ Custom API",
        };
        Object.entries(tipoLabels).forEach(([tipo, label]) => {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "btn-mini-refresh";
            btn.innerText = label;
            btn.style.cssText = "padding:5px 12px; font-size:11.5px;";
            btn.addEventListener("click", () => {
                const tpl = AppState.iaTemplates[tipo] || {};
                if (iaFormTipo) iaFormTipo.value = tipo;
                if (iaFormNombre) iaFormNombre.value = tpl.nombre || label;
                if (iaFormHost) iaFormHost.value = tpl.host || "";
                if (iaFormApiKey) iaFormApiKey.value = "";
                updateTipoHint();
            });
            iaTemplatesBar.appendChild(btn);
        });
    }

    if (iaFormTipo) iaFormTipo.addEventListener("change", updateTipoHint);

    if (btnIaOpenEditor) btnIaOpenEditor.addEventListener("click", openProvidersEditor);
    if (document.getElementById("btn-cerrar-ia-modal")) {
        document.getElementById("btn-cerrar-ia-modal").addEventListener("click", closeProvidersEditor);
    }
    if (iaModal) {
        iaModal.addEventListener("click", (e) => {
            if (e.target === iaModal) closeProvidersEditor();
        });
    }

    if (document.getElementById("btn-ia-form-cancelar")) {
        document.getElementById("btn-ia-form-cancelar").addEventListener("click", () => resetProviderForm());
    }

    if (document.getElementById("btn-ia-form-guardar")) {
        document.getElementById("btn-ia-form-guardar").addEventListener("click", async () => {
            const id = iaFormId ? iaFormId.value.trim() : "";
            const payload = {
                nombre: iaFormNombre ? iaFormNombre.value.trim() : "",
                tipo: iaFormTipo ? iaFormTipo.value : "custom_openai",
                host: iaFormHost ? iaFormHost.value.trim() : "",
                api_key: iaFormApiKey ? iaFormApiKey.value.trim() : "",
            };

            if (!payload.nombre || !payload.host) {
                alert("El nombre y el host son obligatorios.");
                return;
            }

            try {
                if (id) {
                    await fetch(`/api/ia/proveedores/${id}`, {
                        method: "PUT",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify(payload),
                    });
                } else {
                    await fetch("/api/ia/proveedores", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify(payload),
                    });
                }
                await loadProviders();
                renderProvidersEditorList();
                resetProviderForm();

                const consoleLibro = document.getElementById("console-audiolibro");
                if (consoleLibro) {
                    consoleLibro.innerHTML += `<span class="console-line text-emerald">✓ Proveedor '${payload.nombre}' ${id ? "actualizado" : "creado"} con éxito.</span>`;
                }
            } catch (e) {
                alert(`Error al guardar el proveedor: ${e.message}`);
            }
        });
    }

    // Inicializar proveedores al cargar la página
    setTimeout(() => {
        loadProviders().then(() => {
            if (AppState.activeProviderId) {
                refreshProviderModels(AppState.activeProviderId);
            }
        });
    }, 1000);

    // =====================================================================
    // DRAMATIZACIÓN (NLP LOCAL + DIRECTOR IA)
    // =====================================================================

    function renderCastingStudio(castingData) {
        if (!castingStudioPanel || !castingCardsGrid) return;
        if (!castingData || castingData.length === 0) {
            castingStudioPanel.style.display = "none";
            return;
        }

        castingStudioPanel.style.display = "block";
        castingCardsGrid.innerHTML = "";
        if (castingTotalChars) castingTotalChars.innerText = `${castingData.length} Personajes`;

        castingData.forEach(c => {
            const card = document.createElement("div");
            card.className = "casting-card";
            
            let genClass = "neut";
            if (c.genero === "femenino") genClass = "fem";
            else if (c.genero === "masculino") genClass = "masc";
            else if (c.genero === "narrador") genClass = "narr";

            const charId = c.nombre.replace(/[^a-zA-Z0-9_]/g, '_');
            
            card.innerHTML = `
                <div class="casting-card-header">
                    <div class="casting-name-wrap">
                        <span style="font-size:16px;">${c.icono_genero || "🎭"}</span>
                        <span>${c.nombre}</span>
                    </div>
                    <span class="badge-gender ${genClass}">${c.arquetipo || c.genero}</span>
                </div>
                <div>
                    <select id="casting-select-${charId}" title="Asignar voz maestra para ${c.nombre}"></select>
                </div>
            `;
            castingCardsGrid.appendChild(card);

            const sel = card.querySelector("select");
            AppState.presets.forEach(preset => {
                const opt = document.createElement("option");
                opt.value = preset;
                opt.innerText = preset.replace(".wav", "").replace(/_/g, " ");
                sel.appendChild(opt);
            });

            if (AppState.presets.includes(c.voz)) {
                sel.value = c.voz;
            } else if (AppState.presets.length > 0) {
                sel.value = AppState.presets[0];
            }

            sel.addEventListener("change", () => {
                const newVoice = sel.value;
                c.voz = newVoice;
                if (AppState.mapaVoces) AppState.mapaVoces[c.nombre] = newVoice;

                let afectados = 0;
                if (AppState.sequencerBlocks) {
                    AppState.sequencerBlocks.forEach(bl => {
                        if (bl.personaje_tag === c.nombre) {
                            bl.voz = newVoice;
                            bl.audio_path_real = "";
                            afectados++;
                            const trackSelect = document.getElementById(`track-voice-${bl.id}`);
                            if (trackSelect) trackSelect.value = newVoice;
                            const trackBtn = document.getElementById(`track-play-btn-${bl.id}`);
                            if (trackBtn) { trackBtn.classList.remove("rendered"); trackBtn.innerText = "⚡ Re-Render"; }
                            const trackDiv = document.getElementById(`track-block-${bl.id}`);
                            if (trackDiv) trackDiv.classList.remove("track-rendered");
                        }
                    });
                }

                const consoleLibro = document.getElementById("console-audiolibro");
                if (consoleLibro) {
                    consoleLibro.innerHTML += `<span class="console-line text-cyan">🎭 Casting sincronizado: <strong>${c.nombre}</strong> ➔ <em>${newVoice.replace('.wav','')}</em> (${afectados} pistas).</span>`;
                    consoleLibro.scrollTop = consoleLibro.scrollHeight;
                }
            });
        });
    }

    function renderCharacterBadges(personajes, mapaVoces) {
        if (!detectedCharactersBar || !charactersBadgesList) return;
        if (!personajes || personajes.length === 0) {
            detectedCharactersBar.style.display = "none";
            return;
        }

        detectedCharactersBar.style.display = "block";
        charactersBadgesList.innerHTML = "";

        personajes.forEach(p => {
            const vozAsignada = mapaVoces && mapaVoces[p] ? mapaVoces[p] : "Auto";
            const badge = document.createElement("span");
            badge.style.cssText = "display:inline-flex; align-items:center; gap:6px; background:rgba(15,23,42,0.9); border:1px solid rgba(99,102,241,0.35); padding:4px 9px; border-radius:6px; font-size:11px; color:#e0e7ff;";
            const isNarrador = p.toLowerCase() === "narrador";
            const icon = isNarrador ? "🎙️" : "👤";
            const colorVoz = isNarrador ? "#38bdf8" : "#34d399";
            badge.innerHTML = `<strong>${icon} ${p}</strong> <span style="color:${colorVoz}; font-family:var(--font-mono, monospace); font-size:10px;">➔ ${vozAsignada.replace('.wav','')}</span>`;
            charactersBadgesList.appendChild(badge);
        });
    }

    async function ejecutarAutoDramatizacion(texto, conIA = false) {
        if (!texto || !texto.trim()) return;

        const consoleLibro = document.getElementById("console-audiolibro");
        const prov = conIA ? AppState.iaProviders.find(p => p.id === AppState.activeProviderId) : null;
        const provNombre = prov ? prov.nombre : "NLP Local";

        if (consoleLibro) {
            consoleLibro.style.display = "block";
            const modeText = conIA ? `🤖 Director IA (${provNombre})` : "🪄 Motor NLP Teatral";
            consoleLibro.innerHTML = `<span class="console-line text-cyan">> Iniciando ${modeText}...</span>`;
        }

        const activeBtn = conIA ? btnDramatizarLm : btnAutoDramatizar;
        if (activeBtn) { activeBtn.innerText = "⏳ Procesando..."; activeBtn.disabled = true; }

        let endpoint, payload;
        if (conIA) {
            endpoint = "/api/ia/dramatizar";
            payload = {
                texto,
                provider_id: AppState.activeProviderId || "lmstudio_local",
                modelo: iaModelSelect ? iaModelSelect.value : "",
            };
        } else {
            endpoint = "/api/audiolibro/dramatizar";
            payload = { texto };
        }

        try {
            const res = await fetch(endpoint, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();

            if (activeBtn) {
                activeBtn.innerText = conIA ? "🎭 Director IA" : "🪄 NLP Local";
                activeBtn.disabled = false;
            }

            if (data.texto_formateado) textLibro.value = data.texto_formateado;
            AppState.mapaVoces = data.mapa_voces || {};
            AppState.castingData = data.casting || [];

            renderCharacterBadges(data.personajes, data.mapa_voces);
            renderCastingStudio(data.casting || []);

            if (consoleLibro) {
                const modoBadge = data.modo === "ia_director"
                    ? `🤖 ${data.proveedor_nombre || provNombre} · ${data.modelo_utilizado || ""}`
                    : "🪄 NLP Local";
                consoleLibro.innerHTML += `<span class="console-line text-emerald">✓ [${modoBadge}] ${data.personajes.length} personajes detectados.</span>`;
                consoleLibro.innerHTML += `<span class="console-line text-violet">> ${data.bloques ? data.bloques.length : 0} bloques con micro-faders de emoción cargados en el DAW.</span>`;
                consoleLibro.scrollTop = consoleLibro.scrollHeight;
            }

            if (data.bloques && data.bloques.length > 0) {
                AppState.sequencerBlocks = data.bloques;
                renderSequencerTimeline(data.bloques);
            }
        } catch (err) {
            if (activeBtn) {
                activeBtn.innerText = conIA ? "🎭 Director IA" : "🪄 NLP Local";
                activeBtn.disabled = false;
            }
            if (consoleLibro) {
                consoleLibro.innerHTML += `<span class="console-line text-pink">❌ Error al dramatizar: ${err.message}</span>`;
            }
            console.error("Error al dramatizar:", err);
        }
    }

    if (btnAutoDramatizar) {
        btnAutoDramatizar.addEventListener("click", () => ejecutarAutoDramatizacion(textLibro.value, false));
    }
    if (btnDramatizarLm) {
        btnDramatizarLm.addEventListener("click", () => ejecutarAutoDramatizacion(textLibro.value, true));
    }

    if (btnWpFetch) {
        btnWpFetch.addEventListener("click", () => {
            const host = wpHostInput ? wpHostInput.value.trim() : "wordpress.lan";
            btnWpFetch.innerText = "🔄 Conectando...";
            btnWpFetch.disabled = true;

            fetch(`/api/wordpress/posts?host=${encodeURIComponent(host)}`)
                .then(res => res.json())
                .then(posts => {
                    btnWpFetch.innerText = "🔄 Historias";
                    btnWpFetch.disabled = false;
                    wpPostsSelect.innerHTML = `<option value="">Selecciona una historia...</option>`;
                    AppState.wpPosts = posts;
                    
                    if (posts.length === 0 || (posts.length === 1 && posts[0].id === -1)) {
                        wpPostsSelect.innerHTML = `<option value="">⚠️ ${posts[0]?.title || 'No se encontraron posts'}</option>`;
                        return;
                    }

                    posts.forEach(post => {
                        const opt = document.createElement("option");
                        opt.value = post.id;
                        opt.innerText = post.title;
                        wpPostsSelect.appendChild(opt);
                    });
                    wpPostsSelect.disabled = false;
                })
                .catch(err => {
                    btnWpFetch.innerText = "🔄 Historias";
                    btnWpFetch.disabled = false;
                    console.error("Error WordPress:", err);
                });
        });
    }

    if (wpPostsSelect) {
        wpPostsSelect.addEventListener("change", () => {
            const id = wpPostsSelect.value;
            if (!id) return;

            const host = wpHostInput ? wpHostInput.value.trim() : "wordpress.lan";
            textLibro.value = "Descargando historia de WordPress...";

            const consoleLibro = document.getElementById("console-audiolibro");
            if (consoleLibro) {
                consoleLibro.style.display = "block";
                consoleLibro.innerHTML = `<span class="console-line text-cyan">> Descargando historia #${id} desde ${host}...</span>`;
            }

            fetch(`/api/wordpress/post/${id}?host=${encodeURIComponent(host)}`)
                .then(res => {
                    if (!res.ok) throw new Error(`Fallo HTTP ${res.status}`);
                    return res.json();
                })
                .then(data => {
                    const textoHistoria = data.texto || data.text || "";
                    textLibro.value = textoHistoria;
                    if (consoleLibro) {
                        consoleLibro.innerHTML += `<span class="console-line text-emerald">✓ Historia '${data.title || "Post"}' descargada con éxito (${textoHistoria.length} caracteres).</span>`;
                    }
                    // Auto-dramatizar con Director IA / NLP
                    ejecutarAutoDramatizacion(textoHistoria, false);
                })
                .catch(err => {
                    textLibro.value = "Error al descargar post de WordPress.";
                    if (consoleLibro) {
                        consoleLibro.innerHTML += `<span class="console-line text-pink">❌ Error al descargar post: ${err.message}</span>`;
                    }
                    console.error(err);
                });
        });
    }

    if (btnAnalizar) {
        btnAnalizar.addEventListener("click", () => {
            const texto = textLibro.value;
            if (!texto) return;

            // Referencias de HUD de Progreso de Audiolibro
            const consoleLibro = document.getElementById("console-audiolibro");
            const progressContainer = document.getElementById("libro-progress-container");
            const progressFill = document.getElementById("libro-progress-fill");
            const progressStatus = document.getElementById("libro-progress-status");
            const progressPercent = document.getElementById("libro-progress-percent");

            // Mostrar HUD y dar feedback inmediato para evitar interfaces mudas
            if (consoleLibro) consoleLibro.style.display = "block";
            if (progressContainer) progressContainer.style.display = "block";
            if (progressFill) progressFill.style.width = "25%";
            if (progressPercent) progressPercent.innerText = "25%";
            if (progressStatus) progressStatus.innerText = "> Analizando estructura de texto y buscando personajes...";

            if (consoleLibro) {
                consoleLibro.innerHTML = `<span class="console-line text-cyan">> Iniciando analizador gramatical de diálogos y narración...</span>`;
                consoleLibro.innerHTML += `<span class="console-line text-violet">> Escaneando ${texto.split('\n').filter(l => l.trim()).length} líneas de texto de audiolibro...</span>`;
            }

            btnAnalizar.innerText = "🔍 Analizando...";

            fetch("/api/audiolibro/analizar", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ texto: texto })
            })
            .then(async res => {
                if (!res.ok) {
                    const errDetail = await res.text().catch(() => "");
                    throw new Error(`Error en servidor (${res.status}): ${errDetail || res.statusText}`);
                }
                return res.json();
            })
            .then(data => {
                btnAnalizar.innerText = "🔍 Cargar Secuenciador DAW";
                
                if (data.error) {
                    if (consoleLibro) {
                        consoleLibro.innerHTML += `<span class="console-line text-pink">❌ Error en servidor: ${data.error}</span>`;
                        consoleLibro.scrollTop = consoleLibro.scrollHeight;
                    }
                    return;
                }

                if (progressFill) progressFill.style.width = "100%";
                if (progressPercent) progressPercent.innerText = "100%";
                if (progressStatus) progressStatus.innerText = "> Análisis completado. Desplegando pistas DAW...";

                AppState.mapaVoces = data.mapa_voces || {};
                AppState.castingData = data.casting || [];

                if (data.personajes) {
                    renderCharacterBadges(data.personajes, data.mapa_voces);
                    renderCastingStudio(data.casting || []);
                }

                if (consoleLibro) {
                    consoleLibro.innerHTML += `<span class="console-line text-success">✓ Estructura de texto analizada de forma exitosa!</span>`;
                    consoleLibro.innerHTML += `<span class="console-line text-emerald">> Se detectaron y segmentaron ${data.bloques ? data.bloques.length : (data.blocks ? data.blocks.length : 0)} bloques lógicos. Cargando secuenciador...</span>`;
                    consoleLibro.scrollTop = consoleLibro.scrollHeight;
                }

                const bloques = data.bloques || data.blocks || [];
                AppState.sequencerBlocks = bloques;
                renderSequencerTimeline(bloques);
            })
            .catch(err => {
                btnAnalizar.innerText = "🔍 Cargar Secuenciador DAW";
                if (progressFill) progressFill.style.width = "0%";
                if (progressPercent) progressPercent.innerText = "0%";
                if (progressStatus) progressStatus.innerText = "> Error en el análisis de texto";
                if (consoleLibro) {
                    consoleLibro.innerHTML += `<span class="console-line text-pink">❌ Error fatal: ${err.message}</span>`;
                    consoleLibro.scrollTop = consoleLibro.scrollHeight;
                }
                console.error(err);
            });
        });
    }

    function renderSequencerTimeline(blocks) {
        sequencerBlocksDiv.innerHTML = "";
        const batchMixerStrip = document.querySelector(".batch-mixer-strip");
        
        if (blocks.length === 0) {
            sequencerBlocksDiv.innerHTML = `<div class="empty-state"><span>No se cargó ningún bloque</span></div>`;
            sequencerActions.style.display = "none";
            if (batchMixerStrip) batchMixerStrip.style.display = "none";
            return;
        }

        sequencerActions.style.display = "flex";
        const btnDawGuardarProyecto = document.getElementById("btn-daw-guardar-proyecto");
        if (btnDawGuardarProyecto) btnDawGuardarProyecto.style.display = "inline-block";
        if (batchMixerStrip) {
            batchMixerStrip.style.display = "flex";
            const batchVoiceSelect = document.getElementById("batch-voice-select");
            if (batchVoiceSelect) {
                batchVoiceSelect.innerHTML = "";
                AppState.presets.forEach(preset => {
                    const opt = document.createElement("option");
                    opt.value = preset;
                    opt.innerText = preset.replace(".wav", "").replace(/_/g, " ");
                    batchVoiceSelect.appendChild(opt);
                });
            }
        }
        
        blocks.forEach((bl, idx) => {
            // Valores por defecto de prosodia si no existen
            if (bl.speed === undefined) bl.speed = 1.0;
            if (bl.temperature === undefined) bl.temperature = 0.75;
            if (bl.pause_after === undefined) bl.pause_after = 200;

            // Comprobar si es diálogo o narración
            const esNarrador = (bl.personaje_tag === "Narrador") || !(bl.texto.trim().startsWith("—") || bl.texto.trim().startsWith("-"));
            const trackClass = esNarrador ? "daw-track" : "daw-track character-track";
            const tagLabel = bl.personaje_tag ? `🎭 ${bl.personaje_tag.toUpperCase()}` : (esNarrador ? "🗣️ NARRADOR" : "🎭 DIÁLOGO");
            
            let badgeEmocionHtml = "";
            if (bl.emocion && bl.emocion !== "Neutro") {
                const emoClass = bl.emocion.toLowerCase();
                badgeEmocionHtml = `<span class="badge-emotion ${emoClass}">${bl.emocion_icono || "🎭"} ${bl.emocion}</span>`;
            }

            const trackDiv = document.createElement("div");
            trackDiv.className = trackClass + (bl.audio_path_real ? " track-rendered" : "");
            trackDiv.id = `track-block-${bl.id}`;

            trackDiv.innerHTML = `
                <div class="track-info">
                    <div class="track-meta">
                        <span class="track-number">Pista ${bl.id + 1}</span>
                        <span class="track-voice-tag">${tagLabel}</span>
                        ${badgeEmocionHtml}
                        <select class="track-select-voice" id="track-voice-${bl.id}" title="Voz asignada a este bloque"></select>
                    </div>
                    <textarea class="track-text-input" id="track-text-${bl.id}" rows="2" style="resize:vertical; min-height:48px;">${bl.texto}</textarea>
                </div>
                <div class="track-controls">
                    <div class="track-faders-container">
                        <!-- Micro-fader Velocidad -->
                        <div class="track-faders-group" title="Velocidad de locución">
                            <label>⚡ Vel</label>
                            <input type="range" class="track-micro-fader" id="track-speed-${bl.id}" min="0.5" max="1.8" value="${bl.speed}" step="0.05">
                            <span style="font-size:10.5px; font-family:var(--font-mono); color:var(--accent-cyan);" id="track-speed-val-${bl.id}">${Number(bl.speed).toFixed(2)}x</span>
                        </div>
                        <!-- Micro-fader Temperatura / Expresividad -->
                        <div class="track-faders-group" title="Temperatura / Expresividad dramática">
                            <label>🌡️ Temp</label>
                            <input type="range" class="track-micro-fader" id="track-temp-${bl.id}" min="0.1" max="1.0" value="${bl.temperature}" step="0.05">
                            <span style="font-size:10.5px; font-family:var(--font-mono); color:#a78bfa;" id="track-temp-val-${bl.id}">${Number(bl.temperature).toFixed(2)}</span>
                        </div>
                        <!-- Micro-fader Pausa Posterior -->
                        <div class="track-faders-group" title="Silencio posterior tras esta frase (ms)">
                            <label>⏱️ Pausa</label>
                            <input type="range" class="track-micro-fader" id="track-pause-${bl.id}" min="0" max="1000" value="${bl.pause_after}" step="25">
                            <span style="font-size:10.5px; font-family:var(--font-mono); color:var(--accent-emerald);" id="track-pause-val-${bl.id}">${bl.pause_after}ms</span>
                        </div>
                    </div>
                    <div style="display:flex; gap:8px; align-items:center;">
                        <button class="track-btn ${bl.audio_path_real ? 'rendered' : ''}" id="track-play-btn-${bl.id}">
                            ${bl.audio_path_real ? '▶ Preescucha' : '⚡ Render Bloque'}
                        </button>
                    </div>
                </div>
            `;

            sequencerBlocksDiv.appendChild(trackDiv);

            // Poblar dropdown de voces en este track
            const ddVoice = document.getElementById(`track-voice-${bl.id}`);
            AppState.presets.forEach(preset => {
                const opt = document.createElement("option");
                opt.value = preset;
                opt.innerText = preset.replace(".wav", "").replace(/_/g, " ");
                ddVoice.appendChild(opt);
            });
            // Auto-seleccionar la voz pre-calculada
            if (AppState.presets.includes(bl.voz)) {
                ddVoice.value = bl.voz;
            } else if (AppState.presets.length > 0) {
                ddVoice.value = AppState.presets[0];
            }

            // Manejador del Slider Velocidad
            const speedSlider = document.getElementById(`track-speed-${bl.id}`);
            const speedVal = document.getElementById(`track-speed-val-${bl.id}`);
            speedSlider.addEventListener("input", () => {
                const s = parseFloat(speedSlider.value);
                speedVal.innerText = `${s.toFixed(2)}x`;
                bl.speed = s;
            });

            // Manejador del Slider Temperatura
            const tempSlider = document.getElementById(`track-temp-${bl.id}`);
            const tempVal = document.getElementById(`track-temp-val-${bl.id}`);
            tempSlider.addEventListener("input", () => {
                const t = parseFloat(tempSlider.value);
                tempVal.innerText = t.toFixed(2);
                bl.temperature = t;
            });

            // Manejador del Slider Pausa
            const pauseSlider = document.getElementById(`track-pause-${bl.id}`);
            const pauseVal = document.getElementById(`track-pause-val-${bl.id}`);
            pauseSlider.addEventListener("input", () => {
                const p = parseInt(pauseSlider.value);
                pauseVal.innerText = `${p}ms`;
                bl.pause_after = p;
            });

            // Manejador de entrada de texto
            const textIn = document.getElementById(`track-text-${bl.id}`);
            textIn.addEventListener("input", () => {
                bl.texto = textIn.value;
                // Si se edita el texto, marcar que necesita re-render
                bl.audio_path_real = "";
                const btn = document.getElementById(`track-play-btn-${bl.id}`);
                if (btn) {
                    btn.classList.remove("rendered");
                    btn.innerText = "⚡ Re-Render";
                }
                trackDiv.classList.remove("track-rendered");
            });

            // Manejador del Dropdown de voz
            ddVoice.addEventListener("change", () => {
                bl.voz = ddVoice.value;
                bl.audio_path_real = "";
                const btn = document.getElementById(`track-play-btn-${bl.id}`);
                if (btn) {
                    btn.classList.remove("rendered");
                    btn.innerText = "⚡ Re-Render";
                }
                trackDiv.classList.remove("track-rendered");
            });

            // Manejador de renderizado y preescucha del bloque individual
            const renderBlockBtn = document.getElementById(`track-play-btn-${bl.id}`);
            renderBlockBtn.addEventListener("click", () => {
                // Si ya está renderizado y no se ha modificado, reproducir directamente
                if (bl.audio_path_real && bl.audio_path) {
                    loadAudioInMaster(bl.audio_path, `Pista ${bl.id + 1} (${bl.personaje_tag || 'Audiolibro'})`);
                    return;
                }

                renderBlockBtn.innerText = "⏳ Generando...";
                renderBlockBtn.disabled = true;

                const payload = {
                    texto: bl.texto,
                    voz: bl.voz,
                    speed: bl.speed,
                    temperature: bl.temperature,
                    pause_after: bl.pause_after,
                    idioma: document.getElementById("libro-idioma").value,
                    block_id: bl.id
                };

                fetch("/api/audiolibro/generar-bloque", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload)
                })
                .then(res => {
                    if (!res.ok) throw new Error("Error sintetizando bloque");
                    return res.json();
                })
                .then(data => {
                    renderBlockBtn.disabled = false;
                    renderBlockBtn.innerText = "▶ Preescucha";
                    renderBlockBtn.classList.add("rendered");
                    trackDiv.classList.add("track-rendered");

                    bl.audio_path = data.audio_path;
                    bl.audio_path_real = data.audio_path_real;

                    // Cargar y reproducir en la consola principal
                    loadAudioInMaster(data.audio_path, `Pista ${bl.id + 1} (${bl.personaje_tag || 'Audiolibro'})`);
                })
                .catch(err => {
                    renderBlockBtn.innerText = "❌ Error";
                    renderBlockBtn.disabled = false;
                    console.error("Error al renderizar bloque:", err);
                });
            });
        });
    }

    // =========================================================================
    // --- GESTIÓN DE SESIONES Y PROYECTOS DAW ---
    // =========================================================================
    const btnDawGuardarProyecto = document.getElementById("btn-daw-guardar-proyecto");
    const btnDawCargarProyecto = document.getElementById("btn-daw-cargar-proyecto");
    const labelCurrentProjectName = document.getElementById("daw-current-project-name");
    const dawProyectosModal = document.getElementById("daw-proyectos-modal");
    const btnCerrarProyectosModal = document.getElementById("btn-cerrar-proyectos-modal");
    const proyectosModalLista = document.getElementById("proyectos-modal-lista");

    let currentProjectName = "";

    if (btnDawGuardarProyecto) {
        btnDawGuardarProyecto.addEventListener("click", () => {
            const defaultName = currentProjectName || "mi_audiolibro";
            const nombre = prompt("Introduce el nombre para el proyecto DAW:", defaultName);
            if (!nombre) return;

            AppState.sequencerBlocks.forEach(bl => {
                const textEl = document.getElementById(`track-text-${bl.id}`);
                const speedEl = document.getElementById(`track-speed-${bl.id}`);
                const voiceEl = document.getElementById(`track-voice-${bl.id}`);
                
                if (textEl) bl.texto = textEl.value;
                if (speedEl) bl.speed = parseFloat(speedEl.value);
                if (voiceEl) bl.voz = voiceEl.value;
            });

            const data = {
                nombre_proyecto: nombre,
                bloques: AppState.sequencerBlocks
            };

            const formData = new FormData();
            formData.append("nombre", nombre);
            formData.append("proyecto_json", JSON.stringify(data));

            fetch("/api/proyectos/guardar", {
                method: "POST",
                body: formData
            })
            .then(res => res.json())
            .then(res => {
                if (res.error) throw new Error(res.error);
                alert(res.message);
                currentProjectName = nombre;
                if (labelCurrentProjectName) {
                    labelCurrentProjectName.innerText = nombre;
                    labelCurrentProjectName.style.color = "var(--accent-emerald)";
                }
            })
            .catch(err => {
                console.error(err);
                alert("Error al guardar proyecto: " + err.message);
            });
        });
    }

    if (btnDawCargarProyecto) {
        btnDawCargarProyecto.addEventListener("click", () => {
            if (dawProyectosModal) {
                dawProyectosModal.style.display = "flex";
                cargarListaProyectos();
            }
        });
    }

    if (btnCerrarProyectosModal) {
        btnCerrarProyectosModal.addEventListener("click", () => {
            if (dawProyectosModal) dawProyectosModal.style.display = "none";
        });
    }

    if (dawProyectosModal) {
        dawProyectosModal.addEventListener("click", (e) => {
            if (e.target === dawProyectosModal) {
                dawProyectosModal.style.display = "none";
            }
        });
    }

    function cargarListaProyectos() {
        if (!proyectosModalLista) return;
        proyectosModalLista.innerHTML = `<div style="color:var(--text-muted); text-align:center; padding:20px;">🔍 Buscando proyectos locales...</div>`;

        fetch("/api/proyectos/listar")
        .then(res => res.json())
        .then(data => {
            proyectosModalLista.innerHTML = "";
            const proyectos = data.proyectos || [];

            if (proyectos.length === 0) {
                proyectosModalLista.innerHTML = `<div style="color:var(--text-muted); text-align:center; padding:20px;">📂 No hay proyectos guardados en el servidor local.</div>`;
                return;
            }

            proyectos.forEach(p => {
                const item = document.createElement("div");
                item.className = "daw-sub-panel";
                item.style.background = "#131930";
                item.style.border = "1px solid #222842";
                item.style.borderRadius = "8px";
                item.style.padding = "12px";
                item.style.display = "flex";
                item.style.justifyContent = "space-between";
                item.style.alignItems = "center";
                item.style.cursor = "pointer";
                item.style.transition = "border-color 0.2s, transform 0.1s";
                item.style.marginBottom = "10px";

                item.innerHTML = `
                    <div style="display:flex; flex-direction:column; gap:4px; text-align:left;">
                        <strong style="color:#fff; font-size:13px;">${p.nombre}</strong>
                        <span style="font-size:11px; color:var(--text-muted);">${p.fecha} | ${p.bloques_count} pistas DAW</span>
                    </div>
                    <button type="button" class="btn-secundario" style="margin-top:0; padding:6px 12px; font-size:10px; border-radius:4px; font-weight:600;">📂 Cargar</button>
                `;

                item.addEventListener("mouseenter", () => {
                    item.style.borderColor = "var(--accent-indigo)";
                    item.style.transform = "translateY(-1px)";
                });
                item.addEventListener("mouseleave", () => {
                    item.style.borderColor = "#222842";
                    item.style.transform = "translateY(0)";
                });

                item.addEventListener("click", () => {
                    cargarProyectoEspecifico(p.nombre_safe);
                });

                proyectosModalLista.appendChild(item);
            });
        })
        .catch(err => {
            console.error(err);
            proyectosModalLista.innerHTML = `<div style="color:var(--text-pink); text-align:center; padding:20px;">❌ Error al listar proyectos: ${err.message}</div>`;
        });
    }

    function cargarProyectoEspecifico(nombreSafe) {
        fetch(`/api/proyectos/cargar/${nombreSafe}`)
        .then(res => res.json())
        .then(data => {
            if (data.error) throw new Error(data.error);

            AppState.sequencerBlocks = data.bloques || [];
            currentProjectName = data.nombre_proyecto || nombreSafe;

            if (labelCurrentProjectName) {
                labelCurrentProjectName.innerText = currentProjectName;
                labelCurrentProjectName.style.color = "var(--accent-emerald)";
            }

            renderSequencerTimeline(AppState.sequencerBlocks);
            
            if (dawProyectosModal) dawProyectosModal.style.display = "none";
            
            const consoleLibro = document.getElementById("console-audiolibro");
            if (consoleLibro) {
                consoleLibro.style.display = "block";
                consoleLibro.innerHTML += `<span class="console-line text-emerald">> Proyecto '${currentProjectName}' cargado con éxito en el secuenciador DAW.</span>`;
            }
        })
        .catch(err => {
            console.error(err);
            alert("Error al cargar el proyecto: " + err.message);
        });
    }

    // Fusionar y masterizar el audiolibro completo
    const btnMasterizarLibro = document.getElementById("btn-masterizar-audiolibro");
    const btnCompilarZip = document.getElementById("btn-compilar-capitulos-zip");
    const btnCancelarCompilacion = document.getElementById("btn-cancelar-compilacion");
    const statusSequencer = document.getElementById("status-sequencer");

    if (btnCancelarCompilacion) {
        btnCancelarCompilacion.addEventListener("click", () => {
            if (!confirm("¿Estás seguro de que deseas cancelar la compilación actual? Esto interrumpirá de forma segura el procesamiento en la GPU.")) return;
            
            btnCancelarCompilacion.disabled = true;
            btnCancelarCompilacion.innerText = "🛑 Deteniendo...";
            
            fetch("/api/audiolibro/cancelar", { method: "POST" })
            .then(res => res.json())
            .then(data => {
                console.log("Compilación cancelada en backend:", data);
            })
            .catch(err => console.error("Error al enviar solicitud de cancelación:", err));
        });
    }

    function iniciarCompilacion(endpoint, esZip = false) {
        if (!AppState.sequencerBlocks || AppState.sequencerBlocks.length === 0) {
            alert("No hay bloques en el secuenciador para compilar. Carga o auto-dramatiza una historia primero.");
            return;
        }

        btnMasterizarLibro.disabled = true;
        if (btnCompilarZip) btnCompilarZip.disabled = true;
        
        btnMasterizarLibro.innerText = esZip ? "💾 Compilar Single WAV" : "📀 Procesando Master...";
        if (btnCompilarZip) btnCompilarZip.innerText = esZip ? "📦 Compilando Capítulos..." : "📦 Compilar Capítulos (ZIP)";

        if (btnCancelarCompilacion) {
            btnCancelarCompilacion.style.display = "inline-block";
            btnCancelarCompilacion.disabled = false;
            btnCancelarCompilacion.innerText = "🛑 Cancelar";
        }
        statusSequencer.innerText = esZip ? "COMPILANDO CAPÍTULOS" : "FUSIONANDO CANALES";
        statusSequencer.classList.add("ready");

        const idioma = document.getElementById("libro-idioma")?.value || "es";
        const silencePuntoSeguido = document.getElementById("silence-punto-seguido")?.value || 200;
        const silencePuntoAparte = document.getElementById("silence-punto-aparte")?.value || 350;
        const silenceParrafo = document.getElementById("silence-parrafo")?.value || 450;
        const silenceLocutor = document.getElementById("silence-locutor")?.value || 80;

        // Referencias de HUD de Progreso de Audiolibro
        const consoleLibro = document.getElementById("console-audiolibro");
        const progressContainer = document.getElementById("libro-progress-container");
        const progressFill = document.getElementById("libro-progress-fill");
        const progressStatus = document.getElementById("libro-progress-status");
        const progressPercent = document.getElementById("libro-progress-percent");

        // Mostrar HUD
        if (consoleLibro) consoleLibro.style.display = "block";
        if (progressContainer) progressContainer.style.display = "block";
        if (progressFill) progressFill.style.width = "5%";
        if (progressPercent) progressPercent.innerText = "5%";
        if (progressStatus) progressStatus.innerText = "> Inicializando compilador de audiolibros...";

        if (consoleLibro) {
            consoleLibro.innerHTML = `<span class="console-line text-cyan">> Iniciando compilador DAW (${AppState.sequencerBlocks.length} bloques)...</span>`;
            consoleLibro.innerHTML += `<span class="console-line text-muted">> Silencios: Punto=${silencePuntoSeguido}ms, Párrafo=${silenceParrafo}ms, Locutor=${silenceLocutor}ms</span>`;
        }

        const payload = {
            nombre_proyecto: currentProjectName || "Audiolibro_Master",
            bloques: AppState.sequencerBlocks,
            idioma: idioma,
            sil_punto: parseInt(silencePuntoSeguido) || 200,
            sil_parrafo: parseInt(silenceParrafo) || 450,
            sil_coma: parseInt(silenceLocutor) || 80
        };

        if (esZip) {
            // Empaquetar pistas en ZIP
            fetch("/api/audiolibro/compilar-zip", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ bloques: AppState.sequencerBlocks })
            })
            .then(async res => {
                if (!res.ok) {
                    const errDetail = await res.text().catch(() => "");
                    throw new Error(`Error en empaquetado ZIP (${res.status}): ${errDetail}`);
                }
                return res.json();
            })
            .then(data => {
                btnMasterizarLibro.disabled = false;
                if (btnCompilarZip) btnCompilarZip.disabled = false;
                btnMasterizarLibro.innerText = "💾 Compilar Single WAV";
                if (btnCompilarZip) btnCompilarZip.innerText = "📦 Compilar Capítulos (ZIP)";
                if (btnCancelarCompilacion) btnCancelarCompilacion.style.display = "none";

                statusSequencer.innerText = "COMPILACIÓN EXITOSA";
                if (progressFill) progressFill.style.width = "100%";
                if (progressPercent) progressPercent.innerText = "100%";
                if (progressStatus) progressStatus.innerText = "> ¡Capítulos empaquetados en ZIP con éxito!";

                if (consoleLibro) {
                    consoleLibro.innerHTML += `<span class="console-line text-success">✓ ¡Capítulos empaquetados con éxito! Descargando...</span>`;
                    consoleLibro.scrollTop = consoleLibro.scrollHeight;
                }

                // Descargar archivo ZIP
                const a = document.createElement("a");
                a.href = data.download_url || "/api/descargar/zip";
                a.download = currentProjectName ? `${currentProjectName.replace(/ /g, "_")}_capitulos.zip` : "audiolibro_capitulos.zip";
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
            })
            .catch(err => {
                btnMasterizarLibro.disabled = false;
                if (btnCompilarZip) btnCompilarZip.disabled = false;
                btnMasterizarLibro.innerText = "💾 Compilar Single WAV";
                if (btnCompilarZip) btnCompilarZip.innerText = "📦 Compilar Capítulos (ZIP)";
                if (btnCancelarCompilacion) btnCancelarCompilacion.style.display = "none";

                if (consoleLibro) {
                    consoleLibro.innerHTML += `<span class="console-line text-pink">❌ Error en empaquetado ZIP: ${err.message}</span>`;
                    consoleLibro.scrollTop = consoleLibro.scrollHeight;
                }
            });
            return;
        }

        // Caso Single WAV Masterizado: Iniciar tarea asíncrona y polling
        let lastMessage = "";
        let finalizado = false;

        const progressInterval = setInterval(() => {
            if (finalizado) return;

            fetch("/api/audiolibro/progreso")
            .then(res => res.json())
            .then(data => {
                if (data.estado === "procesando" || data.estado === "iniciado") {
                    if (progressFill) progressFill.style.width = `${data.porcentaje}%`;
                    if (progressPercent) progressPercent.innerText = `${data.porcentaje}%`;
                    if (progressStatus) progressStatus.innerText = `> ${data.mensaje}`;

                    if (data.mensaje && data.mensaje !== lastMessage) {
                        lastMessage = data.mensaje;
                        if (consoleLibro) {
                            consoleLibro.innerHTML += `<span class="console-line text-muted">> [${data.porcentaje}%] ${data.mensaje}</span>`;
                            consoleLibro.scrollTop = consoleLibro.scrollHeight;
                        }
                    }
                } else if (data.estado === "completado") {
                    finalizado = true;
                    clearInterval(progressInterval);

                    btnMasterizarLibro.disabled = false;
                    if (btnCompilarZip) btnCompilarZip.disabled = false;
                    btnMasterizarLibro.innerText = "💾 Compilar Single WAV";
                    if (btnCompilarZip) btnCompilarZip.innerText = "📦 Compilar Capítulos (ZIP)";
                    if (btnCancelarCompilacion) btnCancelarCompilacion.style.display = "none";

                    statusSequencer.innerText = "COMPILACIÓN EXITOSA";
                    if (progressFill) progressFill.style.width = "100%";
                    if (progressPercent) progressPercent.innerText = "100%";
                    if (progressStatus) progressStatus.innerText = "> ¡Audiolibro masterizado con éxito!";

                    if (consoleLibro) {
                        consoleLibro.innerHTML += `<span class="console-line text-success">✓ ¡Audiolibro masterizado EBU R128 con éxito! Cargando en consola...</span>`;
                        consoleLibro.scrollTop = consoleLibro.scrollHeight;
                    }

                    // Cargar audio en el reproductor maestro
                    loadAudioInMaster(`/api/descargar/audiolibro?t=${Date.now()}`, "Audiolibro Master Compilado");
                } else if (data.estado === "error") {
                    finalizado = true;
                    clearInterval(progressInterval);

                    btnMasterizarLibro.disabled = false;
                    if (btnCompilarZip) btnCompilarZip.disabled = false;
                    btnMasterizarLibro.innerText = "💾 Compilar Single WAV";
                    if (btnCompilarZip) btnCompilarZip.innerText = "📦 Compilar Capítulos (ZIP)";
                    if (btnCancelarCompilacion) btnCancelarCompilacion.style.display = "none";

                    statusSequencer.innerText = "ERROR MASTER";
                    statusSequencer.classList.remove("ready");
                    if (progressFill) progressFill.style.width = "0%";
                    if (progressPercent) progressPercent.innerText = "0%";
                    if (progressStatus) progressStatus.innerText = "> Error en la compilación";

                    if (consoleLibro) {
                        consoleLibro.innerHTML += `<span class="console-line text-pink">❌ ${data.mensaje}</span>`;
                        consoleLibro.scrollTop = consoleLibro.scrollHeight;
                    }
                } else if (data.estado === "cancelado") {
                    finalizado = true;
                    clearInterval(progressInterval);

                    btnMasterizarLibro.disabled = false;
                    if (btnCompilarZip) btnCompilarZip.disabled = false;
                    btnMasterizarLibro.innerText = "💾 Compilar Single WAV";
                    if (btnCompilarZip) btnCompilarZip.innerText = "📦 Compilar Capítulos (ZIP)";
                    if (btnCancelarCompilacion) btnCancelarCompilacion.style.display = "none";

                    statusSequencer.innerText = "COMPILACIÓN CANCELADA";
                    if (progressFill) progressFill.style.width = "0%";
                    if (progressPercent) progressPercent.innerText = "0%";
                    if (progressStatus) progressStatus.innerText = "> Compilación cancelada.";

                    if (consoleLibro) {
                        consoleLibro.innerHTML += `<span class="console-line text-pink">> Compilación detenida de forma inmediata y recursos liberados.</span>`;
                        consoleLibro.scrollTop = consoleLibro.scrollHeight;
                    }
                }
            })
            .catch(err => console.error("Error en polling de progreso de audiolibro:", err));
        }, 500);

        fetch("/api/audiolibro/compilar", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        })
        .then(async res => {
            if (!res.ok) {
                const errDetail = await res.text().catch(() => "");
                throw new Error(`Error en servidor (${res.status}): ${errDetail || res.statusText}`);
            }
            return res.json();
        })
        .catch(err => {
            clearInterval(progressInterval);
            btnMasterizarLibro.disabled = false;
            if (btnCompilarZip) btnCompilarZip.disabled = false;
            btnMasterizarLibro.innerText = "💾 Compilar Single WAV";
            if (btnCompilarZip) btnCompilarZip.innerText = "📦 Compilar Capítulos (ZIP)";
            if (btnCancelarCompilacion) btnCancelarCompilacion.style.display = "none";

            statusSequencer.innerText = "ERROR MASTER";
            statusSequencer.classList.remove("ready");
            if (progressFill) progressFill.style.width = "0%";
            if (progressPercent) progressPercent.innerText = "0%";
            if (progressStatus) progressStatus.innerText = "> Error de conexión con el servidor";

            if (consoleLibro) {
                consoleLibro.innerHTML += `<span class="console-line text-pink">❌ ${err.message}</span>`;
                consoleLibro.scrollTop = consoleLibro.scrollHeight;
            }
        });
    }

    if (btnMasterizarLibro) {
        btnMasterizarLibro.addEventListener("click", () => {
            iniciarCompilacion("/api/audiolibro/compilar", false);
        });
    }

    if (btnCompilarZip) {
        btnCompilarZip.addEventListener("click", () => {
            iniciarCompilacion("/api/audiolibro/compilar-zip", true);
        });
    }    // --- BATCH MIXER UTILITIES LOGIC ---
    const btnApplyBatchVoice = document.getElementById("btn-apply-batch-voice");
    const btnApplyNarratorVoice = document.getElementById("btn-apply-narrator-voice");
    const btnApplyDialogVoice = document.getElementById("btn-apply-dialog-voice");
    const btnApplyBatchSpeed = document.getElementById("btn-apply-batch-speed");
    
    if (btnApplyBatchVoice) {
        btnApplyBatchVoice.addEventListener("click", () => {
            const voice = document.getElementById("batch-voice-select").value;
            if (!voice || voice === "Ninguno") return;
            
            AppState.sequencerBlocks.forEach(bl => {
                bl.voz = voice;
                const selectEl = document.getElementById(`track-voice-${bl.id}`);
                if (selectEl) selectEl.value = voice;
            });
            const consoleLibro = document.getElementById("console-audiolibro");
            if (consoleLibro) {
                consoleLibro.style.display = "block";
                consoleLibro.innerHTML += `<span class="console-line text-cyan">> Lote: Aplicada voz '${voice.replace(".wav", "").replace(/_/g, " ")}' a TODOS los bloques.</span>`;
                consoleLibro.scrollTop = consoleLibro.scrollHeight;
            }
        });
    }
    
    if (btnApplyNarratorVoice) {
        btnApplyNarratorVoice.addEventListener("click", () => {
            const voice = document.getElementById("batch-voice-select").value;
            if (!voice || voice === "Ninguno") return;
            
            let count = 0;
            AppState.sequencerBlocks.forEach(bl => {
                if (bl.personaje_tag === "Narrador") {
                    bl.voz = voice;
                    const selectEl = document.getElementById(`track-voice-${bl.id}`);
                    if (selectEl) selectEl.value = voice;
                    count++;
                }
            });
            const consoleLibro = document.getElementById("console-audiolibro");
            if (consoleLibro) {
                consoleLibro.style.display = "block";
                consoleLibro.innerHTML += `<span class="console-line text-cyan">> Lote: Aplicada voz '${voice.replace(".wav", "").replace(/_/g, " ")}' a ${count} bloques de NARRADOR.</span>`;
                consoleLibro.scrollTop = consoleLibro.scrollHeight;
            }
        });
    }
    
    if (btnApplyDialogVoice) {
        btnApplyDialogVoice.addEventListener("click", () => {
            const voice = document.getElementById("batch-voice-select").value;
            if (!voice || voice === "Ninguno") return;
            
            let count = 0;
            AppState.sequencerBlocks.forEach(bl => {
                if (bl.personaje_tag !== "Narrador") {
                    bl.voz = voice;
                    const selectEl = document.getElementById(`track-voice-${bl.id}`);
                    if (selectEl) selectEl.value = voice;
                    count++;
                }
            });
            const consoleLibro = document.getElementById("console-audiolibro");
            if (consoleLibro) {
                consoleLibro.style.display = "block";
                consoleLibro.innerHTML += `<span class="console-line text-cyan">> Lote: Aplicada voz '${voice.replace(".wav", "").replace(/_/g, " ")}' a ${count} bloques de DIÁLOGOS.</span>`;
                consoleLibro.scrollTop = consoleLibro.scrollHeight;
            }
        });
    }
    
    if (btnApplyBatchSpeed) {
        btnApplyBatchSpeed.addEventListener("click", () => {
            const speed = parseFloat(document.getElementById("batch-speed-slider").value);
            
            AppState.sequencerBlocks.forEach(bl => {
                bl.speed = speed;
                const sliderEl = document.getElementById(`track-speed-${bl.id}`);
                const valEl = document.getElementById(`track-speed-val-${bl.id}`);
                if (sliderEl) sliderEl.value = speed;
                if (valEl) valEl.innerText = `${speed.toFixed(1)}x`;
            });
            const consoleLibro = document.getElementById("console-audiolibro");
            if (consoleLibro) {
                consoleLibro.style.display = "block";
                consoleLibro.innerHTML += `<span class="console-line text-cyan">> Lote: Aplicada velocidad global de ${speed.toFixed(1)}x a TODOS los bloques.</span>`;
                consoleLibro.scrollTop = consoleLibro.scrollHeight;
            }
        });
    }


    // --- 9. TABS 3: PODCASTS GENERATOR ---
    const formPodcast = document.getElementById("form-podcast");
    const consolePod = document.getElementById("console-podcast");
    const outputPod = document.getElementById("output-podcast");

    formPodcast.addEventListener("submit", e => {
        e.preventDefault();

        const texto = document.getElementById("pod-texto").value;
        const host = document.getElementById("pod-host").value;
        const guest = document.getElementById("pod-guest").value;
        const intro = document.getElementById("pod-intro").value;
        const outro = document.getElementById("pod-outro").value;
        const idioma = document.getElementById("pod-idioma").value;

        consolePod.innerHTML = `<span class="console-line text-cyan">> Iniciando grabador de podcast de estudio...</span>`;
        consolePod.innerHTML += `<span class="console-line text-muted">> Presentador: ${host} | Invitado: ${guest}</span>`;
        consolePod.innerHTML += `<span class="console-line text-violet">> Cargando Jingles: Intro=${intro} | Outro=${outro}...</span>`;
        consolePod.innerHTML += `<span class="console-line text-pink">> Compilando diálogos y acoplando pistas...</span>`;
        outputPod.style.display = "none";

        const formData = new FormData();
        formData.append("text", texto);
        formData.append("host_voice", host);
        formData.append("guest_voice", guest);
        formData.append("intro_jingle", intro);
        formData.append("outro_jingle", outro);
        formData.append("idioma", idioma);

        fetch("/api/podcast", {
            method: "POST",
            body: formData
        })
        .then(res => {
            if (!res.ok) throw new Error("Error en la compilación del podcast");
            return res.blob();
        })
        .then(blob => {
            consolePod.innerHTML += `<span class="console-line text-success">✓ Podcast generado con Jingles de forma exitosa!</span>`;
            outputPod.style.display = "block";
            const url = URL.createObjectURL(blob);
            
            const loadBtn = document.getElementById("btn-load-podcast-master");
            const newLoadBtn = loadBtn.cloneNode(true);
            loadBtn.parentNode.replaceChild(newLoadBtn, loadBtn);
            
            newLoadBtn.addEventListener("click", () => {
                loadAudioInMaster(url, "Podcast Masterizado");
            });
        })
        .catch(err => {
            consolePod.innerHTML += `<span class="console-line text-pink">❌ Error en renderizado: ${err.message}</span>`;
        });
    });


    // --- 10. TABS 4: MEZCLADOR MULTIPISTA (AUDIO DUCKING) ---
    const mixAudioVoz = document.getElementById("mix-audio-voz");
    const mixVozLabel = document.getElementById("mix-voz-label");
    const mixAudioMusica = document.getElementById("mix-audio-musica");
    const mixMusicaLabel = document.getElementById("mix-musica-label");
    const formMezclador = document.getElementById("form-mezclador");
    const consoleMix = document.getElementById("console-mezclador");
    const outputMix = document.getElementById("output-mezclador");

    mixAudioVoz.addEventListener("change", () => {
        if (mixAudioVoz.files.length > 0) {
            mixVozLabel.innerText = mixAudioVoz.files[0].name;
            mixVozLabel.style.color = "var(--neon-cyan)";
        }
    });

    mixAudioMusica.addEventListener("change", () => {
        if (mixAudioMusica.files.length > 0) {
            mixMusicaLabel.innerText = mixAudioMusica.files[0].name;
            mixMusicaLabel.style.color = "var(--neon-cyan)";
        }
    });

    formMezclador.addEventListener("submit", e => {
        e.preventDefault();

        const ducking = document.getElementById("mix-ducking").value;
        const volume = document.getElementById("mix-music-vol").value;

        consoleMix.innerHTML = `<span class="console-line text-cyan">> Iniciando atenuador multipista analógico...</span>`;
        consoleMix.innerHTML += `<span class="console-line text-muted">> Ducking DB: ${ducking} dB | Vol Música: ${volume} dB</span>`;
        consoleMix.innerHTML += `<span class="console-line text-pink">> Mezclando y aplicando atenuación automática en tiempo de habla...</span>`;
        outputMix.style.display = "none";

        const formData = new FormData();
        formData.append("audio_voz", mixAudioVoz.files[0]);
        formData.append("audio_musica", mixAudioMusica.files[0]);
        formData.append("ducking_db", ducking);
        formData.append("musica_vol", volume);

        fetch("/api/mezclar", {
            method: "POST",
            body: formData
        })
        .then(res => {
            if (!res.ok) throw new Error("Error en el mezclador multipista");
            return res.blob();
        })
        .then(blob => {
            consoleMix.innerHTML += `<span class="console-line text-success">✓ Mezcla multipista masterizada y atenuada con éxito!</span>`;
            outputMix.style.display = "block";
            const url = URL.createObjectURL(blob);
            
            const loadBtn = document.getElementById("btn-load-mezcla-master");
            const newLoadBtn = loadBtn.cloneNode(true);
            loadBtn.parentNode.replaceChild(newLoadBtn, loadBtn);
            
            newLoadBtn.addEventListener("click", () => {
                loadAudioInMaster(url, "Mezcla Multipista Master");
            });
        })
        .catch(err => {
            consoleMix.innerHTML += `<span class="console-line text-pink">❌ Error en mezcla: ${err.message}</span>`;
        });
    });


    // --- 11. TABS 5: DOBLAJE TRANSLINGÜE ---
    const dobAudioOrigen = document.getElementById("dob-audio-origen");
    const dobOrigenLabel = document.getElementById("dob-origen-label");
    const formDoblaje = document.getElementById("form-doblaje");
    const consoleDob = document.getElementById("console-doblaje");
    const outputDob = document.getElementById("output-doblaje");

    dobAudioOrigen.addEventListener("change", () => {
        if (dobAudioOrigen.files.length > 0) {
            dobOrigenLabel.innerText = dobAudioOrigen.files[0].name;
            dobOrigenLabel.style.color = "var(--neon-cyan)";
        }
    });

    formDoblaje.addEventListener("submit", e => {
        e.preventDefault();

        const texto = document.getElementById("dob-texto").value;
        const idioma = document.getElementById("dob-idioma").value;

        consoleDob.innerHTML = `<span class="console-line text-cyan">> Iniciando doblador translingüe neural...</span>`;
        consoleDob.innerHTML += `<span class="console-line text-muted">> Idioma destino: ${idioma}</span>`;
        consoleDob.innerHTML += `<span class="console-line text-pink">> Clonando y sintetizando voz original en idioma extranjero...</span>`;
        outputDob.style.display = "none";

        const formData = new FormData();
        formData.append("texto", texto);
        formData.append("audio_origen", dobAudioOrigen.files[0]);
        formData.append("idioma_destino", idioma);

        fetch("/api/doblaje", {
            method: "POST",
            body: formData
        })
        .then(res => {
            if (!res.ok) throw new Error("Error en el procesador de doblaje");
            return res.blob();
        })
        .then(blob => {
            consoleDob.innerHTML += `<span class="console-line text-success">✓ Doblaje completado y masterizado!</span>`;
            outputDob.style.display = "block";
            const url = URL.createObjectURL(blob);
            
            const loadBtn = document.getElementById("btn-load-doblaje-master");
            const newLoadBtn = loadBtn.cloneNode(true);
            loadBtn.parentNode.replaceChild(newLoadBtn, loadBtn);
            
            newLoadBtn.addEventListener("click", () => {
                loadAudioInMaster(url, "Doblaje Neural");
            });
        })
        .catch(err => {
            consoleDob.innerHTML += `<span class="console-line text-pink">❌ Error en doblaje: ${err.message}</span>`;
        });
    });


    // --- 12. TABS 6: PURIFICADOR DE AUDIO CLINIC (Mantenido con comprobaciones seguras) ---
    const restAudio = document.getElementById("rest-audio");
    const restAudioLabel = document.getElementById("rest-audio-label");
    const formRestauracion = document.getElementById("form-restauracion");
    const consoleRest = document.getElementById("console-restauracion");
    const outputRest = document.getElementById("output-restauracion");
    let cleanedAudioBlob = null;

    if (restAudio && restAudioLabel && formRestauracion) {
        restAudio.addEventListener("change", () => {
            if (restAudio.files.length > 0) {
                restAudioLabel.innerText = restAudio.files[0].name;
                restAudioLabel.style.color = "var(--neon-cyan)";
            }
        });

        formRestauracion.addEventListener("submit", e => {
            e.preventDefault();

            const noise = document.getElementById("rest-noise").checked;
            const norm = document.getElementById("rest-norm").checked;
            const trim = document.getElementById("rest-trim").checked;
            const limit = document.getElementById("rest-limit").value;

            consoleRest.innerHTML = `<span class="console-line text-cyan">> Iniciando purificador clínico espectral...</span>`;
            consoleRest.innerHTML += `<span class="console-line text-muted">> Ajustes: Reducir Ruido=${noise} | Normalizar=${norm} | Recortar Silencios=${trim}</span>`;
            consoleRest.innerHTML += `<span class="console-line text-pink">> Purificando y ecualizando pista deteriorada...</span>`;
            outputRest.style.display = "none";

            const formData = new FormData();
            formData.append("audio_entrada", restAudio.files[0]);
            formData.append("proc_noise", noise);
            formData.append("proc_norm", norm);
            formData.append("proc_trim", trim);
            formData.append("proc_limit_duration", limit);

            fetch("/api/restaurar", {
                method: "POST",
                body: formData
            })
            .then(res => {
                if (!res.ok) throw new Error("Error en el procesador de restauración");
                return res.blob();
            })
            .then(blob => {
                cleanedAudioBlob = blob;
                consoleRest.innerHTML += `<span class="console-line text-success">✓ Pista restaurada y purificada de ruidos de forma clínica!</span>`;
                outputRest.style.display = "block";
                const url = URL.createObjectURL(blob);
                
                const loadBtn = document.getElementById("btn-load-restaurado-master");
                const newLoadBtn = loadBtn.cloneNode(true);
                loadBtn.parentNode.replaceChild(newLoadBtn, loadBtn);
                
                newLoadBtn.addEventListener("click", () => {
                    loadAudioInMaster(url, "Pista Restaurada");
                });
            })
            .catch(err => {
                consoleRest.innerHTML += `<span class="console-line text-pink">❌ Error en purificación: ${err.message}</span>`;
            });
        });

        // Guardar preset purificado en el Laboratorio Clínico
        const btnRestGuardar = document.getElementById("btn-rest-guardar");
        if (btnRestGuardar) {
            btnRestGuardar.addEventListener("click", () => {
                const nombre = document.getElementById("rest-preset-nombre").value;
                if (!nombre || !cleanedAudioBlob) return;

                btnRestGuardar.innerText = "Guardando...";
                const formData = new FormData();
                formData.append("nombre", nombre);
                formData.append("audios", cleanedAudioBlob, "cleaned.wav");

                fetch("/api/guardar-preset", {
                    method: "POST",
                    body: formData
                })
                .then(res => res.json())
                .then(data => {
                    btnRestGuardar.innerText = "💾 Guardar Preset";
                    if (data.error) {
                        consoleRest.innerHTML += `<span class="console-line text-pink">❌ Error guardando: ${data.error}</span>`;
                        return;
                    }
                    consoleRest.innerHTML += `<span class="console-line text-success">✓ Voz '${nombre}' guardada en tu biblioteca clínica!</span>`;
                    loadInitialLibrary(); // Recargar dropdowns
                })
                .catch(err => {
                    btnRestGuardar.innerText = "💾 Guardar Preset";
                    console.error(err);
                });
            });
        }
    }


    // --- 13. TABS 7: LABORATORIO DE HIBRIDACIÓN DE VOCES ---
    const btnHibridar = document.getElementById("btn-hibridar-fusionar");
    const consoleLab = document.getElementById("console-laboratorio");
    const outputLab = document.getElementById("output-laboratorio");

    btnHibridar.addEventListener("click", () => {
        const nombre = document.getElementById("lab-nombre").value;
        const vozA = document.getElementById("lab-voz-a").value;
        const vozB = document.getElementById("lab-voz-b").value;
        const vozC = document.getElementById("lab-voz-c").value;
        
        const pesoA = document.getElementById("lab-peso-a").value;
        const pesoB = document.getElementById("lab-peso-b").value;
        const pesoC = document.getElementById("lab-peso-c").value;

        const metodo = document.getElementById("lab-metodo").value;
        const pitch = document.getElementById("lab-pitch").value;
        const noise = document.getElementById("lab-noise").checked;
        const norm = document.getElementById("lab-norm").checked;

        if (!nombre) return;

        consoleLab.innerHTML = `<span class="console-line text-cyan">> Iniciando proceso de hibridación en el Laboratorio Neural...</span>`;
        consoleLab.innerHTML += `<span class="console-line text-muted">> Voz A (${pesoA}%) | Voz B (${pesoB}%) | Voz C (${pesoC}%)</span>`;
        consoleLab.innerHTML += `<span class="console-line text-violet">> Algoritmo de mezcla: ${metodo} | Pitch=${pitch} semitonos...</span>`;
        consoleLab.innerHTML += `<span class="console-line text-pink">> Fusionando y modelando matriz neural de voz...</span>`;
        outputLab.style.display = "none";

        const formData = new FormData();
        formData.append("nombre_nuevo", nombre);
        formData.append("voz_a_nombre", vozA);
        formData.append("voz_b_nombre", vozB);
        formData.append("voz_c_nombre", vozC);
        formData.append("peso_a", pesoA);
        formData.append("peso_b", pesoB);
        formData.append("peso_c", pesoC);
        formData.append("metodo", metodo);
        formData.append("ajustar_pitch", pitch);
        formData.append("aplicar_noise_post", noise);
        formData.append("aplicar_norm_post", norm);

        // Añadir opcionalmente archivos locales cargados al vuelo
        const audioA = document.getElementById("lab-audio-a");
        if (audioA.files.length > 0) {
            formData.append("audio_a_subido", audioA.files[0]);
            consoleLab.innerHTML += `<span class="console-line text-violet">> Cargando archivo local Voz A: ${audioA.files[0].name}...</span>`;
        }

        const audioB = document.getElementById("lab-audio-b");
        if (audioB.files.length > 0) {
            formData.append("audio_b_subido", audioB.files[0]);
            consoleLab.innerHTML += `<span class="console-line text-violet">> Cargando archivo local Voz B: ${audioB.files[0].name}...</span>`;
        }

        const audioC = document.getElementById("lab-audio-c");
        if (audioC.files.length > 0) {
            formData.append("audio_c_subido", audioC.files[0]);
            consoleLab.innerHTML += `<span class="console-line text-violet">> Cargando archivo local Voz C: ${audioC.files[0].name}...</span>`;
        }

        fetch("/api/hibridar", {
            method: "POST",
            body: formData
        })
        .then(res => res.json())
        .then(data => {
            if (data.error) {
                consoleLab.innerHTML += `<span class="console-line text-pink">❌ Error de fusión: ${data.error}</span>`;
                return;
            }
            consoleLab.innerHTML += `<span class="console-line text-success">✓ ${data.message}</span>`;
            consoleLab.innerHTML += `<span class="console-line text-cyan">> Matriz guardada de forma segura en presets de biblioteca.</span>`;
            
            outputLab.style.display = "block";
            loadInitialLibrary(); // Recargar dropdowns
        })
        .catch(err => {
            consoleLab.innerHTML += `<span class="console-line text-pink">❌ Error fatal: ${err.message}</span>`;
        });
    });


    // --- 14. TABS 8: BIBLIOTECA (GESTIÓN) ---
    // Guardar nuevo preset manual
    const formLibPreset = document.getElementById("form-biblioteca-preset");
    const libPresetLabel = document.getElementById("lib-preset-label");

    document.getElementById("lib-preset-audios").addEventListener("change", e => {
        const files = e.target.files;
        if (files.length > 0) {
            libPresetLabel.innerText = `${files.length} archivo(s) seleccionado(s)`;
            libPresetLabel.style.color = "var(--neon-cyan)";
        }
    });

    formLibPreset.addEventListener("submit", e => {
        e.preventDefault();

        const nombre = document.getElementById("lib-preset-nombre").value;
        const files = document.getElementById("lib-preset-audios").files;

        if (!nombre || files.length === 0) return;

        const formData = new FormData();
        formData.append("nombre", nombre);
        for (let i = 0; i < files.length; i++) {
            formData.append("audios", files[i]);
        }

        fetch("/api/guardar-preset", {
            method: "POST",
            body: formData
        })
        .then(res => res.json())
        .then(data => {
            if (data.error) {
                alert("Error: " + data.error);
                return;
            }
            alert("Voz de preset registrada de forma exitosa!");
            formLibPreset.reset();
            libPresetLabel.innerText = "Ninguna muestra seleccionada";
            libPresetLabel.style.color = "";
            loadInitialLibrary();
        })
        .catch(err => console.error(err));
    });

    // Eliminar Preset
    const btnEliminarPreset = document.getElementById("btn-eliminar-preset");
    btnEliminarPreset.addEventListener("click", () => {
        const nombre = document.getElementById("lib-presets-eliminar").value;
        if (!nombre || nombre === "Ninguno") return;

        if (!confirm(`¿Estás seguro de eliminar la voz '${nombre}' permanentemente de la biblioteca?`)) return;

        const formData = new FormData();
        formData.append("nombre", nombre);

        fetch("/api/eliminar-preset", {
            method: "POST",
            body: formData
        })
        .then(res => res.json())
        .then(data => {
            if (data.error) {
                alert("Error: " + data.error);
                return;
            }
            alert(`Voz '${nombre}' eliminada con éxito de la biblioteca.`);
            loadInitialLibrary();
        })
        .catch(err => console.error(err));
    });

    // Guardar nuevo jingle
    const formLibJingle = document.getElementById("form-biblioteca-jingle");
    const libJingleLabel = document.getElementById("lib-jingle-label");

    document.getElementById("lib-jingle-file").addEventListener("change", e => {
        const files = e.target.files;
        if (files.length > 0) {
            libJingleLabel.innerText = files[0].name;
            libJingleLabel.style.color = "var(--neon-cyan)";
        }
    });

    formLibJingle.addEventListener("submit", e => {
        e.preventDefault();

        const file = document.getElementById("lib-jingle-file").files[0];
        if (!file) return;

        const formData = new FormData();
        formData.append("archivo", file);

        fetch("/api/guardar-jingle", {
            method: "POST",
            body: formData
        })
        .then(res => res.json())
        .then(data => {
            if (data.error) {
                alert("Error: " + data.error);
                return;
            }
            alert("Jingle de cortinilla guardado correctamente!");
            formLibJingle.reset();
            libJingleLabel.innerText = "Ningún archivo cargado";
            libJingleLabel.style.color = "";
            loadInitialLibrary();
        })
        .catch(err => console.error(err));
    });

    // --- 16. COPIAR ENDPOINT DE LA API DESDE EL FOOTER ---
    const apiUrlText = document.getElementById("api-url-text");
    if (apiUrlText && window.location.origin && window.location.origin.startsWith("http")) {
        apiUrlText.innerText = window.location.origin;
    }

    const btnCopyApi = document.getElementById("btn-copy-api-url");
    const btnCopyText = document.getElementById("btn-copy-text");
    if (btnCopyApi) {
        btnCopyApi.addEventListener("click", () => {
            const urlToCopy = apiUrlText ? apiUrlText.innerText : window.location.origin;
            
            navigator.clipboard.writeText(urlToCopy)
                .then(() => {
                    if (btnCopyText) btnCopyText.innerText = "¡Copiado!";
                    btnCopyApi.style.background = "rgba(16, 185, 129, 0.35)";
                    btnCopyApi.style.borderColor = "var(--accent-emerald, #10b981)";
                    btnCopyApi.style.color = "#6ee7b7";
                    
                    setTimeout(() => {
                        if (btnCopyText) btnCopyText.innerText = "Copiar";
                        btnCopyApi.style.background = "";
                        btnCopyApi.style.borderColor = "";
                        btnCopyApi.style.color = "";
                    }, 2000);
                })
                .catch(err => {
                    console.error("Error al copiar API:", err);
                });
        });
    }

    // =========================================================================
    // --- 17. SUITE DE FINE-TUNING Y ENTRENAMIENTO NEURAL (ACENTO ESPAÑA) ---
    // =========================================================================
    
    const ftFilesInput = document.getElementById("ft-dataset-files");
    const ftFilesLabel = document.getElementById("ft-dataset-label");
    const formFtDataset = document.getElementById("form-ft-dataset");
    const btnPrepDataset = document.getElementById("btn-preparar-dataset");
    const ftPrepProgressContainer = document.getElementById("ft-prep-progress-container");
    const ftPrepProgressMsg = document.getElementById("ft-prep-progress-msg");
    const ftPrepProgressBar = document.getElementById("ft-prep-progress-bar");
    const ftPrepProgressPct = document.getElementById("ft-prep-progress-pct");
    const ftMetadataContainer = document.getElementById("ft-metadata-container");
    const btnGuardarTranscripciones = document.getElementById("btn-guardar-transcripciones");
    
    const formFtEntrenar = document.getElementById("form-ft-entrenar");
    const btnIniciarEntrenamiento = document.getElementById("btn-iniciar-entrenamiento");
    const btnCancelarEntrenamiento = document.getElementById("btn-cancelar-entrenamiento");
    const ftTrainTelemetry = document.getElementById("ft-train-telemetry");
    const ftTrainMsg = document.getElementById("ft-train-msg");
    const ftTrainBar = document.getElementById("ft-train-bar");
    const ftTrainPct = document.getElementById("ft-train-pct");
    const ftTelemetryLoss = document.getElementById("ft-telemetry-loss");
    const ftTelemetryElapsed = document.getElementById("ft-telemetry-elapsed");
    const ftTelemetryRemaining = document.getElementById("ft-telemetry-remaining");
    
    const canvasLoss = document.getElementById("canvas-loss-graph");
    let lossHistory = [];
    let pollingDatasetInterval = null;
    let pollingTrainInterval = null;

    if (ftFilesInput && ftFilesLabel) {
        ftFilesInput.addEventListener("change", () => {
            const count = ftFilesInput.files.length;
            ftFilesLabel.innerText = count > 0 ? `${count} archivos seleccionados` : "Ningún audio cargado";
            ftFilesLabel.style.color = "var(--accent-emerald)";
        });
    }

    // --- A. PREPARACIÓN Y SEGMENTACIÓN DEL DATASET ---
    if (formFtDataset) {
        formFtDataset.addEventListener("submit", (e) => {
            e.preventDefault();
            
            const files = ftFilesInput.files;
            if (files.length === 0) {
                alert("Por favor, selecciona al menos un archivo de audio para entrenar.");
                return;
            }

            btnPrepDataset.disabled = true;
            btnPrepDataset.innerText = "⚡ Subiendo archivos...";
            ftPrepProgressContainer.style.display = "block";
            ftPrepProgressPct.innerText = "0%";
            ftPrepProgressBar.style.width = "0%";
            ftPrepProgressMsg.innerText = "Subiendo audios de referencia al servidor...";

            const formData = new FormData();
            for (let i = 0; i < files.length; i++) {
                formData.append("archivos", files[i]);
            }

            fetch("/api/entrenamiento/subir", {
                method: "POST",
                body: formData
            })
            .then(res => res.json())
            .then(data => {
                if (data.error) throw new Error(data.error);
                
                btnPrepDataset.innerText = "⚙️ Procesando y Transcribiendo...";
                ftPrepProgressPct.innerText = "10%";
                ftPrepProgressBar.style.width = "10%";
                ftPrepProgressMsg.innerText = "Iniciando segmentador por silencios y Whisper local...";
                
                const prepData = new FormData();
                prepData.append("whisper_model", document.getElementById("ft-whisper-model").value);
                
                return fetch("/api/entrenamiento/preparar", {
                    method: "POST",
                    body: prepData
                });
            })
            .then(res => res.json())
            .then(data => {
                if (data.error) throw new Error(data.error);
                startDatasetPrepPolling();
            })
            .catch(err => {
                console.error(err);
                alert("Error en la preparación: " + err.message);
                resetDatasetPrepUI();
            });
        });
    }

    function startDatasetPrepPolling() {
        if (pollingDatasetInterval) clearInterval(pollingDatasetInterval);
        
        pollingDatasetInterval = setInterval(() => {
            fetch("/api/entrenamiento/preparar-estado")
            .then(res => res.json())
            .then(data => {
                const status = data.status;
                ftPrepProgressPct.innerText = `${status.porcentaje}%`;
                ftPrepProgressBar.style.width = `${status.porcentaje}%`;
                ftPrepProgressMsg.innerText = status.mensaje;
                
                if (status.estado === "completado") {
                    clearInterval(pollingDatasetInterval);
                    pollingDatasetInterval = null;
                    btnPrepDataset.disabled = false;
                    btnPrepDataset.innerText = "⚙️ Generar Dataset & Transcribir";
                    renderClips(data.clips);
                } else if (status.estado === "error") {
                    clearInterval(pollingDatasetInterval);
                    pollingDatasetInterval = null;
                    alert("Error durante la segmentación: " + status.mensaje);
                    resetDatasetPrepUI();
                }
            })
            .catch(err => {
                console.error("Error consultando estado de dataset:", err);
                clearInterval(pollingDatasetInterval);
            });
        }, 1000);
    }

    function resetDatasetPrepUI() {
        btnPrepDataset.disabled = false;
        btnPrepDataset.innerText = "⚙️ Generar Dataset & Transcribir";
        ftPrepProgressContainer.style.display = "none";
    }

    function renderClips(clips) {
        ftMetadataContainer.innerHTML = "";
        
        if (!clips || clips.length === 0) {
            ftMetadataContainer.innerHTML = `<p style="color:#64748b; text-align:center; margin-top:50px;">El dataset se generó pero está vacío. Sube audios con mayor contenido de voz.</p>`;
            btnGuardarTranscripciones.style.display = "none";
            return;
        }

        clips.forEach(clip => {
            const card = document.createElement("div");
            card.className = "daw-sub-panel";
            card.style.background = "#131930";
            card.style.border = "1px solid #222842";
            card.style.borderRadius = "4px";
            card.style.padding = "10px";
            card.style.marginBottom = "10px";
            card.style.display = "flex";
            card.style.flexDirection = "column";
            card.style.gap = "8px";
            
            const header = document.createElement("div");
            header.style.display = "flex";
            header.style.justifyContent = "space-between";
            header.style.alignItems = "center";
            
            const title = document.createElement("span");
            title.innerText = clip.filename;
            title.style.fontSize = "12px";
            title.style.color = "#64748b";
            
            const btnPlay = document.createElement("button");
            btnPlay.type = "button";
            btnPlay.innerText = "▶️ Reproducir";
            btnPlay.className = "btn-midi-reset";
            btnPlay.style.padding = "4px 8px";
            btnPlay.style.fontSize = "11px";
            btnPlay.style.borderRadius = "3px";
            
            btnPlay.addEventListener("click", () => {
                const audio = new Audio(`/training_dataset/wavs/${clip.filename}`);
                audio.play().catch(e => console.error("Error reproduciendo fragmento:", e));
            });
            
            header.appendChild(title);
            header.appendChild(btnPlay);
            
            const textarea = document.createElement("textarea");
            textarea.className = "ft-clip-text";
            textarea.setAttribute("data-filename", clip.filename);
            textarea.value = clip.text;
            textarea.style.background = "#090b14";
            textarea.style.color = "#ffffff";
            textarea.style.border = "1px solid #222842";
            textarea.style.borderRadius = "3px";
            textarea.style.padding = "6px";
            textarea.style.fontSize = "12px";
            textarea.style.resize = "vertical";
            textarea.style.minHeight = "40px";
            textarea.style.width = "100%";
            textarea.style.boxSizing = "border-box";
            
            card.appendChild(header);
            card.appendChild(textarea);
            ftMetadataContainer.appendChild(card);
        });
        
        btnGuardarTranscripciones.style.display = "block";
    }

    // --- B. GUARDAR TRANSCRIPCIONES EDITADAS ---
    if (btnGuardarTranscripciones) {
        btnGuardarTranscripciones.addEventListener("click", () => {
            const textareas = document.querySelectorAll(".ft-clip-text");
            const data = {};
            
            textareas.forEach(ta => {
                const filename = ta.getAttribute("data-filename");
                data[filename] = ta.value.trim();
            });

            btnGuardarTranscripciones.disabled = true;
            btnGuardarTranscripciones.innerText = "💾 Guardando textos...";

            fetch("/api/entrenamiento/guardar-transcripciones", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(data)
            })
            .then(res => res.json())
            .then(data => {
                if (data.error) throw new Error(data.error);
                alert("¡Transcripciones guardadas con éxito!");
            })
            .catch(err => {
                console.error(err);
                alert("Error al guardar: " + err.message);
            })
            .finally(() => {
                btnGuardarTranscripciones.disabled = false;
                btnGuardarTranscripciones.innerText = "💾 Guardar Textos Corregidos";
            });
        });
    }

    // --- C. BUCLE DE ENTRENAMIENTO NEURAL ---
    if (formFtEntrenar) {
        formFtEntrenar.addEventListener("submit", (e) => {
            e.preventDefault();
            
            const modelName = document.getElementById("ft-model-name").value.trim().replace(/\s+/g, "_");
            if (!modelName) {
                alert("Por favor, introduce un nombre válido para el modelo.");
                return;
            }

            const epochs = document.getElementById("ft-epochs").value;
            const batchSize = document.getElementById("ft-batch-size").value;
            const lr = document.getElementById("ft-lr").value;

            btnIniciarEntrenamiento.disabled = true;
            btnIniciarEntrenamiento.innerText = "🚀 Inicializando...";
            btnCancelarEntrenamiento.style.display = "inline-block";
            ftTrainTelemetry.style.display = "block";
            
            lossHistory = [];
            drawLossGraph();

            const ftData = new FormData();
            ftData.append("nombre_modelo", modelName);
            ftData.append("epochs", epochs);
            ftData.append("batch_size", batchSize);
            ftData.append("lr", lr);

            fetch("/api/entrenamiento/iniciar", {
                method: "POST",
                body: ftData
            })
            .then(res => res.json())
            .then(data => {
                if (data.error) throw new Error(data.error);
                startTrainingPolling();
            })
            .catch(err => {
                console.error(err);
                alert("Error al iniciar entrenamiento: " + err.message);
                resetTrainingUI();
            });
        });
    }

    if (btnCancelarEntrenamiento) {
        btnCancelarEntrenamiento.addEventListener("click", () => {
            if (!confirm("¿Estás seguro de que deseas cancelar el entrenamiento activo? Esto terminará el proceso en la GPU de forma inmediata.")) return;
            
            fetch("/api/entrenamiento/cancelar", { method: "POST" })
            .then(res => res.json())
            .then(data => {
                alert(data.message);
                resetTrainingUI();
            })
            .catch(err => console.error(err));
        });
    }

    function startTrainingPolling() {
        if (pollingTrainInterval) clearInterval(pollingTrainInterval);
        
        pollingTrainInterval = setInterval(() => {
            fetch("/api/entrenamiento/estado")
            .then(res => res.json())
            .then(data => {
                ftTrainPct.innerText = `${data.porcentaje}%`;
                ftTrainBar.style.width = `${data.porcentaje}%`;
                ftTrainMsg.innerText = data.mensaje;
                
                ftTelemetryLoss.innerText = data.loss.toFixed(4);
                ftTelemetryElapsed.innerText = formatDurationSec(data.tiempo_transcurrido_seg);
                ftTelemetryRemaining.innerText = data.tiempo_restante_seg > 0 ? formatDurationSec(data.tiempo_restante_seg) : "calculando...";
                
                if (data.loss > 0 && (lossHistory.length === 0 || lossHistory[lossHistory.length - 1] !== data.loss)) {
                    lossHistory.push(data.loss);
                    drawLossGraph();
                }

                if (data.estado === "completado") {
                    clearInterval(pollingTrainInterval);
                    pollingTrainInterval = null;
                    alert("¡Entrenamiento finalizado con éxito! Tu modelo de acento de España ha sido guardado y ya está listo para usarse.");
                    resetTrainingUI();
                    loadInitialModels();
                } else if (data.estado === "error") {
                    clearInterval(pollingTrainInterval);
                    pollingTrainInterval = null;
                    alert("Error durante el entrenamiento: " + data.mensaje);
                    resetTrainingUI();
                } else if (data.estado === "cancelado") {
                    clearInterval(pollingTrainInterval);
                    pollingTrainInterval = null;
                    resetTrainingUI();
                }
            })
            .catch(err => {
                console.error("Error consultando estado de entrenamiento:", err);
            });
        }, 1000);
    }

    function resetTrainingUI() {
        btnIniciarEntrenamiento.disabled = false;
        btnIniciarEntrenamiento.innerText = "🚦 Iniciar Entrenamiento Neural";
        btnCancelarEntrenamiento.style.display = "none";
        ftTrainTelemetry.style.display = "none";
        if (pollingTrainInterval) {
            clearInterval(pollingTrainInterval);
            pollingTrainInterval = null;
        }
    }

    function formatDurationSec(seconds) {
        if (!seconds) return "0s";
        const m = Math.floor(seconds / 60);
        const s = seconds % 60;
        return m > 0 ? `${m}m ${s}s` : `${s}s`;
    }

    function drawLossGraph() {
        if (!canvasLoss) return;
        const ctx = canvasLoss.getContext("2d");
        
        const rect = canvasLoss.getBoundingClientRect();
        canvasLoss.width = rect.width;
        canvasLoss.height = rect.height;
        
        const width = canvasLoss.width;
        const height = canvasLoss.height;
        
        ctx.fillStyle = "#04060f";
        ctx.fillRect(0, 0, width, height);
        
        ctx.strokeStyle = "rgba(99, 102, 241, 0.05)";
        ctx.lineWidth = 1;
        const gridCols = 10;
        const gridRows = 6;
        
        for (let i = 1; i < gridCols; i++) {
            const x = (width / gridCols) * i;
            ctx.beginPath();
            ctx.moveTo(x, 0);
            ctx.lineTo(x, height);
            ctx.stroke();
        }
        for (let i = 1; i < gridRows; i++) {
            const y = (height / gridRows) * i;
            ctx.beginPath();
            ctx.moveTo(0, y);
            ctx.lineTo(width, y);
            ctx.stroke();
        }

        if (lossHistory.length === 0) {
            ctx.fillStyle = "#64748b";
            ctx.font = "12px sans-serif";
            ctx.textAlign = "center";
            ctx.fillText("Esperando métricas de pérdida del entrenamiento...", width / 2, height / 2);
            return;
        }

        const paddingLeft = 40;
        const paddingRight = 20;
        const paddingTop = 20;
        const paddingBottom = 30;
        
        const graphWidth = width - paddingLeft - paddingRight;
        const graphHeight = height - paddingTop - paddingBottom;
        
        const maxLoss = Math.max(...lossHistory) * 1.1 || 1.0;
        const minLoss = Math.min(...lossHistory) * 0.9 || 0.0;
        const lossRange = maxLoss - minLoss || 1.0;
        
        ctx.strokeStyle = "rgba(255, 255, 255, 0.15)";
        ctx.beginPath();
        ctx.moveTo(paddingLeft, paddingTop);
        ctx.lineTo(paddingLeft, height - paddingBottom);
        ctx.lineTo(width - paddingRight, height - paddingBottom);
        ctx.stroke();
        
        ctx.fillStyle = "#64748b";
        ctx.font = "10px sans-serif";
        ctx.textAlign = "right";
        ctx.textBaseline = "middle";
        
        ctx.fillText(maxLoss.toFixed(2), paddingLeft - 5, paddingTop);
        ctx.fillText(((maxLoss + minLoss) / 2).toFixed(2), paddingLeft - 5, paddingTop + graphHeight / 2);
        ctx.fillText(minLoss.toFixed(2), paddingLeft - 5, height - paddingBottom);
        
        ctx.textAlign = "center";
        ctx.textBaseline = "top";
        ctx.fillText("Iteración/Época", paddingLeft + graphWidth / 2, height - paddingBottom + 8);
        
        ctx.strokeStyle = "#10b981";
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        
        lossHistory.forEach((loss, idx) => {
            const x = paddingLeft + (idx / (lossHistory.length - 1 || 1)) * graphWidth;
            const y = paddingTop + graphHeight - ((loss - minLoss) / lossRange) * graphHeight;
            
            if (idx === 0) {
                ctx.moveTo(x, y);
            } else {
                ctx.lineTo(x, y);
            }
        });
        ctx.stroke();
        
        ctx.fillStyle = "rgba(16, 185, 129, 0.08)";
        ctx.beginPath();
        lossHistory.forEach((loss, idx) => {
            const x = paddingLeft + (idx / (lossHistory.length - 1 || 1)) * graphWidth;
            const y = paddingTop + graphHeight - ((loss - minLoss) / lossRange) * graphHeight;
            if (idx === 0) {
                ctx.moveTo(x, height - paddingBottom);
                ctx.lineTo(x, y);
            } else {
                ctx.lineTo(x, y);
            }
        });
        ctx.lineTo(paddingLeft + graphWidth, height - paddingBottom);
        ctx.closePath();
        ctx.fill();

        const lastIdx = lossHistory.length - 1;
        const lastLoss = lossHistory[lastIdx];
        const lastX = paddingLeft + graphWidth;
        const lastY = paddingTop + graphHeight - ((lastLoss - minLoss) / lossRange) * graphHeight;
        
        ctx.fillStyle = "#6366f1";
        ctx.beginPath();
        ctx.arc(lastX, lastY, 5, 0, Math.PI * 2);
        ctx.fill();
        
        ctx.fillStyle = "#ffffff";
        ctx.font = "bold 11px sans-serif";
        ctx.textAlign = "left";
        ctx.fillText(` ${lastLoss.toFixed(4)}`, lastX - 35, lastY - 12);
    }

    window.addEventListener("resize", drawLossGraph);
    drawLossGraph();

});
