# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — Text Processor Module
Normalización gramatical, traducción de números, y análisis de diálogos narrativos.
"""

import re
import html
import unicodedata
from typing import List, Dict, Any, Tuple, Optional
from src import logger, PRESETS_DIR

# --- EXPRESIONES REGULARES PRECOMPILADAS ---
REG_HTML_TAGS = re.compile(r'<[^>]+>')
REG_SHORTCODES = re.compile(r'\[[^\]]+\]')
REG_ELIPSIS = re.compile(r'\.{3,}')
REG_MULTIPLE_SPACES = re.compile(r'\s+')
REG_NUMEROS = re.compile(r'\b\d+\b')
REG_PAUSAS_FRAG = re.compile(r'(?<=[.?;!])\s+')
REG_TEATRO = re.compile(r'^([A-ZÁÉÍÓÚÑa-záéíóúñ\s_]+):\s*(.*)')
REG_ETIQUETA_EXPLICITA = re.compile(r'^\[([A-ZÁÉÍÓÚÑa-záéíóúñ\s_\(\)\.,-]+)\]:\s*(.*)')
REG_GUION_INCISO = re.compile(r'[—–\-]')
REG_VERBOS_HABLA = re.compile(
    r'\b(?:dijo|preguntó|respondió|exclamó|murmuró|añadió|comentó|susurró|gritó|interrumpió|sonrió|continuó|repuso|bramó|inquirió|advirtió)\b',
    re.IGNORECASE
)
REG_VERBO_PERSONAJE = re.compile(
    r'(?:—|–|-|\b)(?i:dijo|preguntó|respondió|exclamó|murmuró|añadió|comentó|susurró|gritó|interrumpió|sonrió|continuó|repuso|bramó|inquirió|advirtió)\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)?)'
)
REG_PERSONAJE_VERBO = re.compile(
    r'([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)?)\s+(?i:dijo|preguntó|respondió|exclamó|murmuró|añadió|comentó|susurró|gritó|interrumpió|sonrió|continuó|repuso|bramó|inquirió|advirtió)\s*[:—–\-]'
)
REG_NOVELA_DIALOGO = re.compile(r'[—–\-]\s*(?i:dijo|preguntó|respondió|exclamó|murmuró|añadió|susurró|gritó)\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)')

# --- DICCIONARIOS DE ABREVIATURAS Y SÍMBOLOS EN ESPAÑOL ---
ABREVIATURAS = {
    re.compile(r'\bDr\b\.', re.IGNORECASE): 'Doctor',
    re.compile(r'\bDra\b\.', re.IGNORECASE): 'Doctora',
    re.compile(r'\bSr\b\.', re.IGNORECASE): 'Señor',
    re.compile(r'\bSra\b\.', re.IGNORECASE): 'Señora',
    re.compile(r'\bSrta\b\.', re.IGNORECASE): 'Señorita',
    re.compile(r'\bD\b\.', re.IGNORECASE): 'Don',
    re.compile(r'\bDª\b\.', re.IGNORECASE): 'Doña',
    re.compile(r'\bej\b\.', re.IGNORECASE): 'ejemplo',
    re.compile(r'\betc\b\.', re.IGNORECASE): 'etcétera',
    re.compile(r'\bvol\b\.', re.IGNORECASE): 'volumen',
    re.compile(r'\bpág\b\.', re.IGNORECASE): 'página',
    re.compile(r'\bpágs\b\.', re.IGNORECASE): 'páginas',
    re.compile(r'\bEE\.UU\b\.', re.IGNORECASE): 'Estados Unidos',
    re.compile(r'\bEEUU\b', re.IGNORECASE): 'Estados Unidos',
}

SIMBOLOS = {
    re.compile(r'€'): ' euros',
    re.compile(r'\$'): ' dólares',
    re.compile(r'%'): ' por ciento',
}

def numero_a_letras(n: int) -> str:
    """Convierte de forma recursiva cualquier número entero menor a 1.000.000 a letras en español."""
    if n == 0:
        return "cero"
    
    unidades = [
        "", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", 
        "diez", "once", "doce", "trece", "catorce", "quince", "dieciséis", "diecisiete", "dieciocho", "diecinueve", "veinte"
    ]
    decenas = ["", "", "", "treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta", "noventa"]
    centenas = ["", "ciento", "doscientos", "trescientos", "cuatrocientos", "quinientos", "seiscientos", "setecientos", "ochocientos", "novecientos"]
    
    if n <= 20:
        return unidades[n]
    elif n < 30:
        if n == 21:
            return "veintiuno"
        elif n == 22:
            return "veintidós"
        elif n == 23:
            return "veintitrés"
        elif n == 24:
            return "veinticuatro"
        elif n == 25:
            return "veinticinco"
        return f"veinti{unidades[n - 20]}"
    elif n < 100:
        u = n % 10
        d = n // 10
        if u == 0:
            return decenas[d]
        return f"{decenas[d]} y {unidades[u]}"
    elif n < 1000:
        if n == 100:
            return "cien"
        c = n // 100
        resto = n % 100
        if resto == 0:
            return centenas[c]
        return f"{centenas[c]} {numero_a_letras(resto)}"
    elif n < 1000000:
        miles = n // 1000
        resto = n % 1000
        if miles == 1:
            miles_str = "mil"
        else:
            letras_miles = numero_a_letras(miles)
            if letras_miles.endswith("uno"):
                letras_miles = letras_miles[:-3] + "un"
            miles_str = f"{letras_miles} mil"
        
        if resto == 0:
            return miles_str
        return f"{miles_str} {numero_a_letras(resto)}"
    return str(n)

def normalizar_texto_es(texto: str) -> str:
    """Normaliza unicode, traduce abreviaturas, símbolos y números en español."""
    if not texto:
        return ""
    
    texto = unicodedata.normalize('NFC', texto)
    
    # Aplicar abreviaturas y símbolos
    for reg, reemplazo in ABREVIATURAS.items():
        texto = reg.sub(reemplazo, texto)
    for reg, reemplazo in SIMBOLOS.items():
        texto = reg.sub(reemplazo, texto)
    
    # Traducir números
    def match_numero(match: re.Match) -> str:
        num_str = match.group(0)
        try:
            val = int(num_str)
            if val < 1000000:
                return numero_a_letras(val)
        except ValueError:
            pass
        return num_str

    # Limpieza anti-artefactos: Reemplazar comillas raras, guiones múltiples y símbolos antinaturales
    texto = re.sub(r'[“”«»"]', '', texto)
    texto = re.sub(r'[\-_]{2,}', '—', texto)
    texto = REG_NUMEROS.sub(match_numero, texto)
    texto = REG_ELIPSIS.sub('.', texto)
    texto = re.sub(r'[\(\)]', ',', texto)  # Convertir paréntesis en comas de pausa suave
    texto = REG_MULTIPLE_SPACES.sub(' ', texto)
    
    return texto.strip()

def segmentar_oraciones(texto: str, max_chars: int = 300) -> List[str]:
    """Divide el texto en fragmentos con un límite de caracteres, respetando signos de puntuación."""
    partes = REG_PAUSAS_FRAG.split(texto.strip())
    oraciones = []
    
    buffer = ""
    for parte in partes:
        if len(buffer) + len(parte) + 1 <= max_chars:
            buffer = f"{buffer} {parte}".strip()
        else:
            if buffer:
                oraciones.append(buffer)
            if len(parte) > max_chars:
                subpartes = re.split(r'(?<=[,])\s+', parte)
                sub_buffer = ""
                for sp in subpartes:
                    if len(sub_buffer) + len(sp) + 1 <= max_chars:
                        sub_buffer = f"{sub_buffer} {sp}".strip()
                    else:
                        if sub_buffer:
                            oraciones.append(sub_buffer)
                        sub_buffer = sp
                if sub_buffer:
                    oraciones.append(sub_buffer)
                buffer = ""
            else:
                buffer = parte
    if buffer:
        oraciones.append(buffer)
    return oraciones

def segmentar_con_pausas(texto: str, max_chars: int = 300) -> List[Tuple[str, str]]:
    """
    Segmenta el texto y asocia a cada fragmento el tipo de pausa que requiere.
    Tipos de pausa: 'inicio', 'parrafo', 'punto', 'coma', 'maximo'.
    """
    if not texto:
        return []

    resultado: List[Tuple[str, str]] = []
    parrafos_raw = re.split(r'\n\s*\n|\n', texto.strip())
    parrafos = [p.strip() for p in parrafos_raw if p.strip()]

    for p_idx, parrafo in enumerate(parrafos):
        tipo_parrafo = 'parrafo' if p_idx > 0 else 'inicio'

        tokens = re.split(r'([.?!])\s+', parrafo)
        oraciones_raw: List[Tuple[str, str]] = []
        i = 0
        while i < len(tokens):
            texto_tok = tokens[i]
            sep = tokens[i + 1] if i + 1 < len(tokens) else None
            if sep in ('.', '?', '!'):
                oraciones_raw.append((texto_tok + sep, 'punto'))
                i += 2
            else:
                oraciones_raw.append((texto_tok, 'punto' if texto_tok.rstrip().endswith(('.', '?', '!')) else 'coma'))
                i += 1

        fragmentos_parrafo: List[Tuple[str, str]] = []
        for oracion, sep_type in oraciones_raw:
            if len(oracion) <= max_chars:
                fragmentos_parrafo.append((oracion, sep_type))
            else:
                sub_tokens = re.split(r'([,;:])\s+', oracion)
                buffer = ""
                for tok in sub_tokens:
                    if len(buffer) + len(tok) + 1 <= max_chars:
                        buffer = (buffer + " " + tok).strip()
                    else:
                        if buffer:
                            fragmentos_parrafo.append((buffer, 'coma'))
                        buffer = tok
                if buffer:
                    fragmentos_parrafo.append((buffer, sep_type))

        for f_idx, (frag, sep_type) in enumerate(fragmentos_parrafo):
            if f_idx == 0 and p_idx == 0:
                tipo_antes = 'inicio'
            elif f_idx == 0:
                tipo_antes = tipo_parrafo
            else:
                tipo_antes = fragmentos_parrafo[f_idx - 1][1]
            resultado.append((frag.strip(), tipo_antes))

    return resultado

STOP_WORDS_ES = {
    "con", "de", "del", "el", "la", "los", "las", "un", "una", "unos", "unas", 
    "en", "por", "para", "y", "o", "que", "al", "él", "ella", "ellos", "ellas", 
    "su", "sus", "mi", "mis", "tu", "tus", "muy", "tan", "más", "menos", "como", "sobre"
}

def limpiar_nombre_personaje(nom: str) -> str:
    if not nom:
        return ""
    nom = re.sub(r'\(.*?\)', '', nom).strip()
    tokens = nom.split()
    tokens_filtrados = []
    for t in tokens:
        # Si encuentra un token en minúscula o stop word, cortar
        if t.lower() in STOP_WORDS_ES or not t[0].isupper():
            break
        tokens_filtrados.append(t)
    return " ".join(tokens_filtrados)

def analizar_personajes(texto: str) -> List[str]:
    """Escanea el guion teatral, novela o post e identifica todos los personajes y voces."""
    if not texto:
        return ["Narrador"]
        
    personajes = set()
    lineas = texto.strip().split('\n')
    
    # 1. Escaneo por nombres propios conocidos y sustantivos de rol
    palabras_texto = re.findall(r"\b[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+\b", texto)
    for p in palabras_texto:
        p_low = p.lower()
        if p_low in NOMBRES_FEMENINOS_COMUNES or p_low in NOMBRES_MASCULINOS_COMUNES:
            personajes.add(p.capitalize())

    for linea in lineas:
        linea = linea.strip()
        if not linea:
            continue
            
        match_exp = REG_ETIQUETA_EXPLICITA.match(linea)
        if match_exp:
            tag = limpiar_nombre_personaje(match_exp.group(1))
            if tag:
                personajes.add(tag)
            continue

        match_teatro = REG_TEATRO.match(linea)
        if match_teatro:
            tag = limpiar_nombre_personaje(match_teatro.group(1))
            if tag and len(tag) <= 30:
                personajes.add(tag)
            continue
            
        # Buscar en incisos de habla "dijo María", "preguntó Juan", "susurró el herrero"
        for m in REG_VERBO_PERSONAJE.finditer(linea):
            nom = limpiar_nombre_personaje(m.group(1))
            if nom and len(nom) > 1:
                personajes.add(nom)
                
        # Buscar "María dijo:"
        for m in REG_PERSONAJE_VERBO.finditer(linea):
            nom = limpiar_nombre_personaje(m.group(1))
            if nom and len(nom) > 1:
                personajes.add(nom)

    resultado = [p for p in personajes if p.lower() != "narrador"]
    resultado.sort()
    resultado.insert(0, "Narrador")
    return resultado

# --- PERFILADO DE GÉNERO, ARQUETIPOS Y EMOCIONES TEATRALES ---

NOMBRES_FEMENINOS_COMUNES = {
    "maría", "maria", "elena", "laura", "carmen", "marguerite", "cécile", "cecile",
    "ana", "anna", "isabel", "isabella", "clara", "lucía", "lucia", "sofía", "sofia",
    "marta", "rosa", "teresa", "sara", "sarah", "eva", "victoria", "beatriz", "reina",
    "princesa", "señora", "dama", "madre", "niña", "abuela", "anciana", "condesa",
    "bruja", "muchacha", "criada", "monja", "hechicera", "doctora", "profesora"
}

NOMBRES_MASCULINOS_COMUNES = {
    "juan", "carlos", "pedro", "miguel", "aldric", "hugues", "luis", "david", "josé",
    "jose", "manuel", "antonio", "francisco", "javier", "alejandro", "fernando", "diego",
    "sergio", "alberto", "ángel", "angel", "rey", "príncipe", "principe", "señor",
    "caballero", "padre", "niño", "abuelo", "anciano", "conde", "mago", "muchacho",
    "criado", "monje", "capitán", "capitan", "sacerdote", "sacristán", "sacristan",
    "herrero", "soldado", "doctor", "profesor", "guardia", "tabernero"
}

def clasificar_genero_y_arquetipo(nombre: str, contexto: str = "") -> Dict[str, str]:
    """
    Clasifica el género y rol arquetípico de un personaje a partir de su nombre y concordancias en español.
    """
    nom_lower = nombre.lower().strip()
    if nom_lower == "narrador":
        return {"genero": "narrador", "icono_genero": "🗣️", "arquetipo": "Narrador"}
        
    # Coincidencia directa por diccionario
    for fem in NOMBRES_FEMENINOS_COMUNES:
        if fem in nom_lower:
            return {"genero": "femenino", "icono_genero": "♀️", "arquetipo": "Femenino"}
            
    for masc in NOMBRES_MASCULINOS_COMUNES:
        if masc in nom_lower:
            return {"genero": "masculino", "icono_genero": "♂️", "arquetipo": "Masculino"}
            
    # Análisis morfológico en español
    if nom_lower.endswith(('a', 'iz', 'triz', 'ina', 'esa', 'isa')):
        return {"genero": "femenino", "icono_genero": "♀️", "arquetipo": "Femenino"}
        
    if nom_lower.endswith(('o', 'or', 'on', 'ón', 'el', 'er', 'an', 'án', 'us')):
        return {"genero": "masculino", "icono_genero": "♂️", "arquetipo": "Masculino"}
        
    return {"genero": "neutro", "icono_genero": "🎭", "arquetipo": "Personaje"}

def clasificar_emocion_y_prosodia(texto: str, emocion_tag: str = "") -> Dict[str, Any]:
    """
    Evalúa la emoción teatral de una frase y asigna los micro-faders de prosodia recomendados.
    """
    emocion_eval = (emocion_tag or "").lower().strip()
    
    # 1. Ira / Confrontación / Gritos
    if "ira" in emocion_eval or "enojad" in emocion_eval or "furia" in emocion_eval or "grit" in emocion_eval or \
       re.search(r'\b(?:maldit[oa]|estúpid[oa]|basta|cállate|callate|odio|jamás|jamas|¡¡|fuera)\b', texto, re.IGNORECASE) or \
       (texto.count('!') >= 2 and texto.isupper()):
        return {
            "emocion": "Ira",
            "icono": "😠",
            "speed": 1.12,
            "temperature": 0.85,
            "pause_after": 100
        }
        
    # 2. Susurro / Intimidad / Secreto
    if "susurr" in emocion_eval or "secret" in emocion_eval or "murmur" in emocion_eval or \
       re.search(r'\b(?:susurr|murmur|silencio|calla|secreto|despacio|nadie nos oiga|chist)\b', texto, re.IGNORECASE):
        return {
            "emocion": "Susurro",
            "icono": "🤫",
            "speed": 0.90,
            "temperature": 0.55,
            "pause_after": 250
        }
        
    # 3. Miedo / Tensión dramática
    if "miedo" in emocion_eval or "terror" in emocion_eval or "tensi" in emocion_eval or \
       re.search(r'\b(?:miedo|terror|tembl|pánico|panico|peligro|monstruo|sombra|cuidado|huye|huir)\b', texto, re.IGNORECASE):
        return {
            "emocion": "Miedo",
            "icono": "😨",
            "speed": 0.95,
            "temperature": 0.80,
            "pause_after": 150
        }
        
    # 4. Tristeza / Melancolía / Duelo
    if "triste" in emocion_eval or "llor" in emocion_eval or "pena" in emocion_eval or \
       re.search(r'\b(?:llor|lágrimas|lagrimas|tristeza|pena|dolor|solloz|perdimos|adiós|adios|muerte)\b', texto, re.IGNORECASE):
        return {
            "emocion": "Tristeza",
            "icono": "😢",
            "speed": 0.88,
            "temperature": 0.65,
            "pause_after": 400
        }
        
    # 5. Pensamiento Interior
    if "pensamiento" in emocion_eval or "interior" in emocion_eval or \
       (texto.startswith('*') and texto.endswith('*')) or \
       re.search(r'\b(?:pensó|penso|reflexionó|se dijo|para sus adentros)\b', texto, re.IGNORECASE):
        return {
            "emocion": "Pensamiento",
            "icono": "💭",
            "speed": 0.92,
            "temperature": 0.60,
            "pause_after": 200
        }
        
    # 6. Alegría / Entusiasmo
    if "alegr" in emocion_eval or "feliz" in emocion_eval or "risa" in emocion_eval or \
       re.search(r'\b(?:sonrió|sonrio|rió|rio|alegre|feliz|maravillos[oa]|victoria|genial|fantástico)\b', texto, re.IGNORECASE):
        return {
            "emocion": "Alegría",
            "icono": "😄",
            "speed": 1.08,
            "temperature": 0.78,
            "pause_after": 180
        }
        
    # 7. Neutro / Narración estándar
    return {
        "emocion": "Neutro",
        "icono": "🗣️",
        "speed": 1.00,
        "temperature": 0.70,
        "pause_after": 250
    }

def asignar_reparto_inteligente(
    personajes: List[str], 
    presets: List[str]
) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """
    Clasifica los presets disponibles por banco de género y genera una asignación coherente
    y consistente para todos los personajes de la historia.
    """
    mapa_voces: Dict[str, str] = {}
    casting_metadata: List[Dict[str, Any]] = []
    
    if not presets:
        for p in personajes:
            mapa_voces[p] = "Ninguno"
            perfil = clasificar_genero_y_arquetipo(p)
            casting_metadata.append({
                "nombre": p,
                "genero": perfil["genero"],
                "icono_genero": perfil["icono_genero"],
                "arquetipo": perfil["arquetipo"],
                "voz": "Ninguno"
            })
        return mapa_voces, casting_metadata

    # Clasificar el catálogo de presets en bancos
    banco_femenino = []
    banco_masculino = []
    banco_narrador = []
    
    palabras_fem = {"elvira", "ximena", "karen", "linda", "sonia", "fiamma", "christina", "nessi", "betty", "mujer", "female", "girl"}
    palabras_masc = {"locutor", "latam", "pablo", "hombre", "speechelo", "male", "boy", "man"}
    
    for pr in presets:
        pr_low = pr.lower()
        if any(w in pr_low for w in palabras_fem):
            banco_femenino.append(pr)
        elif any(w in pr_low for w in palabras_masc):
            banco_masculino.append(pr)
        else:
            banco_narrador.append(pr)
            
    # Asignar narrador prioritario
    voz_narrador = None
    for cand in ["Betty_Hibrida_ESwav.wav", "Locutor_Test_E2E.wav", "LATAM_Profesional.wav", "Elvira_Espana_ES.wav"]:
        if cand in presets:
            voz_narrador = cand
            break
    if not voz_narrador:
        voz_narrador = presets[0]

    idx_fem = 0
    idx_masc = 0
    idx_rot = 0

    for pers in personajes:
        if pers.lower() == "narrador":
            mapa_voces[pers] = voz_narrador
            casting_metadata.append({
                "nombre": "Narrador",
                "genero": "narrador",
                "icono_genero": "🗣️",
                "arquetipo": "Narrador",
                "voz": voz_narrador
            })
            continue

        perfil = clasificar_genero_y_arquetipo(pers)
        genero = perfil["genero"]
        
        # Búsqueda por coincidencia explícita de nombre en presets
        voz_asignada = None
        for pr in presets:
            if pers.lower() in pr.lower():
                voz_asignada = pr
                break
                
        if not voz_asignada:
            if genero == "femenino" and banco_femenino:
                voz_asignada = banco_femenino[idx_fem % len(banco_femenino)]
                idx_fem += 1
            elif genero == "masculino" and banco_masculino:
                voz_asignada = banco_masculino[idx_masc % len(banco_masculino)]
                idx_masc += 1
            else:
                voz_asignada = presets[idx_rot % len(presets)]
                idx_rot += 1
                
        mapa_voces[pers] = voz_asignada
        casting_metadata.append({
            "nombre": pers,
            "genero": genero,
            "icono_genero": perfil["icono_genero"],
            "arquetipo": perfil["arquetipo"],
            "voz": voz_asignada
        })
        
    return mapa_voces, casting_metadata

def dramatizar_historia_completa(texto_raw: str, presets: List[str]) -> Dict[str, Any]:
    """
    Analiza un texto narrativo o post de WordPress, descubre automáticamente narrador y personajes,
    asigna voces coherentes por género/arquetipo y estructura el manuscrito en bloques DAW.
    """
    if not texto_raw:
        return {"texto_formateado": "", "personajes": ["Narrador"], "mapa_voces": {}, "casting": [], "bloques": []}

    # Limpieza HTML y decodificación de entidades
    texto_limpio = html.unescape(texto_raw)
    texto_limpio = re.sub(r'<!--.*?-->', '', texto_limpio, flags=re.DOTALL)
    texto_limpio = REG_HTML_TAGS.sub('', texto_limpio)
    
    lineas = [l.strip() for l in texto_limpio.split('\n') if l.strip()]
    personajes = analizar_personajes(texto_limpio)
    
    # Asignación de reparto inteligente con perfilado
    mapa_voces, casting = asignar_reparto_inteligente(personajes, presets)

    # Estructuración dramática línea por línea
    lineas_dramatizadas = []
    personajes_dialogo = [p for p in personajes if p != "Narrador"]
    indice_dialogo = 0

    for linea in lineas:
        m_exp = REG_ETIQUETA_EXPLICITA.match(linea) or REG_TEATRO.match(linea)
        if m_exp:
            tag = m_exp.group(1).strip()
            contenido = m_exp.group(2).strip()
            lineas_dramatizadas.append(f"[{tag}]: {contenido}")
            continue

        # Diálogo con raya (—, –, -)
        if linea.startswith('—') or linea.startswith('–') or linea.startswith('-') or ' —' in linea or ' –' in linea:
            empezaba_con_guion = linea.startswith('—') or linea.startswith('–') or linea.startswith('-')
            partes = [p.strip() for p in re.split(r'[—–\-]', linea) if p.strip()]
            
            quien = None
            for p in partes:
                m_vp = REG_VERBO_PERSONAJE.search(p)
                if m_vp:
                    nom_cand = limpiar_nombre_personaje(m_vp.group(1))
                    if nom_cand in personajes_dialogo:
                        quien = nom_cand
                        break
                    
            if not quien:
                if personajes_dialogo:
                    quien = personajes_dialogo[indice_dialogo % len(personajes_dialogo)]
                    indice_dialogo += 1
                else:
                    quien = "Personaje"

            for idx_p, p in enumerate(partes):
                if idx_p == 0 and not empezaba_con_guion:
                    lineas_dramatizadas.append(f"[Narrador]: {p}")
                elif REG_VERBOS_HABLA.search(p):
                    lineas_dramatizadas.append(f"[Narrador]: {p}")
                else:
                    emo_info = clasificar_emocion_y_prosodia(p)
                    tag_emo = f" ({emo_info['emocion']})" if emo_info['emocion'] != "Neutro" else ""
                    lineas_dramatizadas.append(f"[{quien}{tag_emo}]: {p}")
            continue

        # Comillas de diálogo «...», "...", “...”
        comillas_match = list(re.finditer(r'[«“"”](.*?)[»”"”]', linea))
        if comillas_match:
            cursor = 0
            for cm in comillas_match:
                antes = linea[cursor:cm.start()].strip()
                if antes:
                    lineas_dramatizadas.append(f"[Narrador]: {antes}")
                
                dialogo_txt = cm.group(1).strip()
                if personajes_dialogo:
                    quien = personajes_dialogo[indice_dialogo % len(personajes_dialogo)]
                    indice_dialogo += 1
                else:
                    quien = "Personaje"
                    
                emo_info = clasificar_emocion_y_prosodia(dialogo_txt)
                tag_emo = f" ({emo_info['emocion']})" if emo_info['emocion'] != "Neutro" else ""
                lineas_dramatizadas.append(f"[{quien}{tag_emo}]: {dialogo_txt}")
                cursor = cm.end()
                
            resto = linea[cursor:].strip()
            if resto:
                lineas_dramatizadas.append(f"[Narrador]: {resto}")
            continue

        # Párrafo narrativo
        lineas_dramatizadas.append(f"[Narrador]: {linea}")

    texto_formateado = "\n".join(lineas_dramatizadas)
    bloques = parsear_texto_a_bloques(texto_formateado, presets, mapa_voces)

    return {
        "texto_formateado": texto_formateado,
        "personajes": personajes,
        "mapa_voces": mapa_voces,
        "casting": casting,
        "bloques": bloques
    }

def parsear_texto_a_bloques(
    texto: str, 
    presets: List[str], 
    mapa_voces: Optional[Dict[str, str]] = None
) -> List[Dict[str, Any]]:
    """
    Parsea un manuscrito dramático a bloques adaptados para el secuenciador DAW.
    Asocia a cada bloque de diálogo/narración el personaje correspondiente, emoción y micro-faders.
    """
    if not texto:
        return []
        
    logger.info(f"Procesando texto dramático ({len(texto)} caracteres)...")
    
    texto_limpio = REG_HTML_TAGS.sub('', texto)
    lineas = [l.strip() for l in texto_limpio.split('\n') if l.strip()]
    bloques = []
    
    presets_nombres = [p.replace(".wav", "").lower() for p in presets]
    
    def buscar_voz_automatica(nombre_personaje: str) -> str:
        if mapa_voces and nombre_personaje in mapa_voces:
            return mapa_voces[nombre_personaje]
            
        nombre_clean = nombre_personaje.lower().replace("_", " ").strip()
        for idx, preset_name in enumerate(presets_nombres):
            if nombre_clean in preset_name or preset_name in nombre_clean:
                return presets[idx]
        return presets[0] if presets else "Ninguno"

    block_id = 0
    
    for linea in lineas:
        match_exp = REG_ETIQUETA_EXPLICITA.match(linea)
        match_teatro = REG_TEATRO.match(linea) if not match_exp else None
        
        match_target = match_exp or match_teatro
        if match_target:
            personaje_raw = match_target.group(1).strip()
            texto_bloque = match_target.group(2).strip()
            
            # Extraer emoción de la etiqueta si existe: ej [Marguerite (Miedo)]
            m_emo = re.search(r'\((.*?)\)', personaje_raw)
            emocion_etiqueta = m_emo.group(1).strip() if m_emo else ""
            personaje_puro = re.sub(r'\(.*?\)', '', personaje_raw).strip() or "Narrador"
            
            prosodia = clasificar_emocion_y_prosodia(texto_bloque, emocion_etiqueta)
            if personaje_puro.lower() == "narrador":
                prosodia["temperature"] = 0.70
                prosodia["speed"] = 1.00
                prosodia["pause_after"] = 250

            if texto_bloque:
                texto_normalizado = normalizar_texto_es(texto_bloque)
                oraciones_sub = segmentar_oraciones(texto_normalizado, max_chars=280)
                for oracion in oraciones_sub:
                    bloques.append({
                        "id": block_id,
                        "texto": oracion,
                        "voz": buscar_voz_automatica(personaje_puro),
                        "personaje_tag": personaje_puro,
                        "emocion": prosodia["emocion"],
                        "emocion_icono": prosodia["icono"],
                        "speed": prosodia["speed"],
                        "temperature": prosodia["temperature"],
                        "pause_after": prosodia["pause_after"],
                        "audio_path": "",
                        "audio_path_real": ""
                    })
                    block_id += 1
            continue

        if linea.startswith('—') or linea.startswith('–') or linea.startswith('-') or ' —' in linea or ' –' in linea:
            partes_linea = [p.strip() for p in REG_GUION_INCISO.split(linea) if p.strip()]
            personaje_detectado = "Diálogo"
            
            for parte in partes_linea:
                match_inciso = REG_VERBOS_HABLA.search(parte)
                if match_inciso:
                    tokens_sig = parte[match_inciso.end():].strip().split()
                    if tokens_sig and tokens_sig[0][0].isupper():
                        personaje_detectado = tokens_sig[0]
            
            for parte in partes_linea:
                es_inciso = REG_VERBOS_HABLA.search(parte) is not None
                if es_inciso:
                    texto_normalizado = normalizar_texto_es(parte)
                    bloques.append({
                        "id": block_id,
                        "texto": texto_normalizado,
                        "voz": buscar_voz_automatica("Narrador"),
                        "personaje_tag": "Narrador",
                        "emocion": "Neutro",
                        "emocion_icono": "🗣️",
                        "speed": 1.0,
                        "temperature": 0.70,
                        "pause_after": 200,
                        "audio_path": "",
                        "audio_path_real": ""
                    })
                    block_id += 1
                else:
                    texto_normalizado = normalizar_texto_es(parte)
                    prosodia = clasificar_emocion_y_prosodia(texto_normalizado)
                    oraciones_sub = segmentar_oraciones(texto_normalizado, max_chars=280)
                    for oracion in oraciones_sub:
                        bloques.append({
                            "id": block_id,
                            "texto": oracion,
                            "voz": buscar_voz_automatica(personaje_detectado),
                            "personaje_tag": personaje_detectado,
                            "emocion": prosodia["emocion"],
                            "emocion_icono": prosodia["icono"],
                            "speed": prosodia["speed"],
                            "temperature": prosodia["temperature"],
                            "pause_after": prosodia["pause_after"],
                            "audio_path": "",
                            "audio_path_real": ""
                        })
                        block_id += 1
            continue

        texto_normalizado = normalizar_texto_es(linea)
        oraciones_sub = segmentar_oraciones(texto_normalizado, max_chars=280)
        for oracion in oraciones_sub:
            bloques.append({
                "id": block_id,
                "texto": oracion,
                "voz": buscar_voz_automatica("Narrador"),
                "personaje_tag": "Narrador",
                "emocion": "Neutro",
                "emocion_icono": "🗣️",
                "speed": 1.0,
                "temperature": 0.70,
                "pause_after": 250,
                "audio_path": "",
                "audio_path_real": ""
            })
            block_id += 1
            
    logger.info(f"Análisis completado: {len(bloques)} bloques DAW generados con parámetros de prosodia.")
    return bloques
