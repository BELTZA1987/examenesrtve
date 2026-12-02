from __future__ import annotations

import json
import os
import random
import sys
from datetime import date
from pathlib import Path
from typing import Any

from openai import APIError, AuthenticationError, BadRequestError, OpenAI, RateLimitError

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "data" / "exams.json"
REFERENCE_FILE = ROOT / "reference" / "rtve_topics.txt"

MODEL = os.getenv("OPENAI_MODEL", "gpt-5")
FORCE_CREATE = os.getenv("FORCE_CREATE", "false").lower() in {"1", "true", "yes"}
TODAY = date.today().isoformat()
MAX_ATTEMPTS = 4

BANNED_GENERIC_STARTS = (
    "¿qué es un ",
    "¿qué es una ",
    "¿qué es el ",
    "¿qué es la ",
    "¿para qué sirve ",
    "¿cuál es la principal ventaja",
    "¿cómo se define ",
)

BANNED_EXCEPTION_PHRASES = (
    "excepción",
    "excepcion",
    "excepto",
    "salvo",
)

OFFICIAL_RTVE_PATTERNS = """
PATRONES REALES EXTRAÍDOS DEL EXAMEN OFICIAL DE RTVE (EMYPA) — IMITA ESTA DUREZA Y FORMATO:

1. Procesado de señal con inversión simétrica de términos:
   Enunciado: "¿Cuál es la diferencia entre los sistemas de luma constante (CL) y luminancia no constante (NCL)?"
   - "El sistema CL obtiene la señal Y a partir de RGB DESPUÉS de la corrección gamma, y el NCL lo hace ANTES de la corrección gamma."
   - "El sistema CL obtiene la señal Y a partir de RGB ANTES de la corrección gamma, y el NCL lo hace DESPUÉS de la corrección gamma." (Correcta)
   - "El sistema CL obtiene la señal Y a partir de RGB ANTES del submuestreo espacial, y el NCL lo hace DESPUÉS del submuestreo espacial."
   - "El sistema CL obtiene la señal Y a partir de RGB DESPUÉS de la cuantificación a 10 bits, y el NCL lo hace ANTES de la cuantificación."

2. Comportamiento exacto de interfaz en Avid Media Composer (sin vaguedades):
   Enunciado: "Cuando se ejecuta la función Match Frame sobre un clip en la secuencia de Avid Media Composer, ¿qué sucede con las marcas de entrada y salida previas del clip en el monitor fuente?"
   - "Se conservan tanto el punto de entrada como el de salida originales."
   - "Se eliminan ambos puntos previos y se marca un nuevo punto de entrada en el fotograma coincidente." (Correcta)
   - "Se conserva únicamente el punto de salida original y se actualiza el punto de entrada."
   - "Ambos puntos se transforman automáticamente en marcadores de fotograma."

3. Pregunta negativa directa (SIN usar la palabra 'excepción'):
   Enunciado: "Respecto a la gestión de bases de datos de medios en carpetas Avid MediaFiles/MXF, ¿cuál es la INCORRECTA?"
   - "El archivo msmFMID.pmr indexa rápidamente los medios presentes en esa carpeta numérica."
   - "El archivo msmMMOB.mdb almacena la información maestra de objetos multimedia para reconstruir bins."
   - "Avid permite escribir nuevos medios automáticamente en carpetas con nombres alfanuméricos personalizados sin restricción." (Correcta por ser la afirmación falsa)
   - "Al eliminar los archivos .pmr y .mdb en una carpeta con permisos de escritura, Media Composer los regenera al escanear."

4. Operación real de magnetoscopios y soportes Sony XDCAM en RTVE:
   Enunciado: "En un magnetoscopio Sony PDW-HD1500, ¿qué parámetro debe seleccionarse en el menú 150 (Rec Mode) para cambiar de disco durante una ingesta sin perder material en el intervalo?"
   - "Normal."
   - "C.Rec."
   - "D.Exc." (Correcta)
   - "Continuous."

5. Encapsulado y estándares broadcast exactos:
   Enunciado: "El formato de producción XDCAM HD422 a 50i con 8 canales de audio PCM de 24 bits emplea el patrón operacional MXF:"
   - "MXF OP-Atom."
   - "MXF OP1a." (Correcta)
   - "MXF OP1b."
   - "MXF OP2a."

6. Operación de hardware y pantallas LCD en servidores EVS LSM / XT3:
   Enunciado: "En una Playlist de un servidor EVS operado desde un remoto LSM Legacy, ¿cómo se representan en la pantalla LCD los clips que han dejado de estar disponibles?"
   - "Aparecen parpadeando." (Correcta)
   - "Se muestran con la etiqueta 'N/A' junto al código de tiempo."
   - "Se resaltan con vídeo inverso fijo."
   - "Se ocultan automáticamente de la lista activa."

7. Redes broadcast EVS y arquitectura:
   Enunciado: "¿Qué sucede si dos servidores EVS XT3 se configuran simultáneamente con rol de maestro/servidor dentro de una misma red SDTI XNet?"
   - "El primer equipo encendido asume el control y pasa el segundo a modo cliente."
   - "Ambos servidores reparten el ancho de banda de la red de forma balanceada."
   - "Se genera un conflicto en el bus SDTI y la red deja de operar correctamente." (Correcta)
   - "Cada servidor opera de forma aislada permitiendo solo reproducción local."

8. Operación concreta en Adobe After Effects:
   Enunciado: "En Adobe After Effects, el operador 'Recortar trazados' (Trim Paths) y el efecto 'Gradación' (Gradient Ramp) se caracterizan respectivamente porque:"
   - "Recortar trazados actúa sobre capas de ajuste y Gradación ofrece pendientes lineal y logarítmica."
   - "Recortar trazados actúa sobre capas de formas/texto y Gradación ofrece pendientes lineal y radial." (Correcta)
   - "Recortar trazados actúa sobre máscaras de rotoscopia y Gradación ofrece pendientes lineal y reflejada."
   - "Recortar trazados actúa sobre sólidos 3D y Gradación ofrece pendientes radial y angular."

9. III Convenio Colectivo de CRTVE con precisión literal:
   Enunciado: "Según el artículo 49 del
