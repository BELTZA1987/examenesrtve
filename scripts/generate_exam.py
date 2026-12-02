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
    "constituye una",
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

3. Pregunta negativa directa (SIN usar nunca la palabra 'excepción'):
   Enunciado: "Respecto a la gestión de bases de datos de medios en carpetas Avid MediaFiles/MXF, señala la opción incorrecta:"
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
   Enunciado: "Según el artículo 49 del III Convenio Colectivo de CRTVE, tener asignada la modalidad Opción 1 del complemento de disponibilidad implica respecto a la planificación publicada:"
   - "No permite modificar ni el horario ni la jornada una vez publicada la cartela."
   - "Permite modificar el horario asignado, pero en ningún caso la jornada."
   - "Permite modificar la jornada, manteniendo fijo el horario de entrada."
   - "Permite realizar modificaciones tanto de horario como de jornada dentro de los límites del convenio." (Correcta)
""".strip()


def load_data() -> dict[str, Any]:
    if not DATA_FILE.exists():
        raise FileNotFoundError(f"No existe {DATA_FILE}")
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    if not isinstance(data.get("exams"), list):
        raise ValueError("data/exams.json no contiene una lista 'exams'.")
    return data


def load_reference() -> str:
    if REFERENCE_FILE.exists():
        return REFERENCE_FILE.read_text(encoding="utf-8").strip()
    return "Temario oficial de RTVE para Edición, Montaje y Procesos Audiovisuales (EMYPA)."


def validate_generated(exam: dict[str, Any]) -> None:
    questions = exam.get("questions")
    if not isinstance(questions, list) or len(questions) != 20:
        raise ValueError("El modelo no generó exactamente 20 preguntas.")

    seen_prompts: set[str] = set()
    categories: set[str] = set()
    generic_count = 0

    for number, question in enumerate(questions, start=1):
        prompt = str(question.get("prompt", "")).strip()
        options = question.get("options")
        correct = question.get("correctIndex")
        explanation = str(question.get("explanation", "")).strip()
        category = str(question.get("category", "")).strip()

        if not prompt or prompt.casefold() in seen_prompts:
            raise ValueError(f"Pregunta {number} vacía o duplicada.")
        seen_prompts.add(prompt.casefold())

        low_prompt = prompt.casefold()
        if any(low_prompt.startswith(prefix) for prefix in BANNED_GENERIC_STARTS):
            generic_count += 1

        if any(banned in low_prompt for banned in BANNED_EXCEPTION_PHRASES):
            raise ValueError(
                f"Pregunta {number} usa giros prohibidos ('excepción/excepto/salvo/constituye una'). "
                "Debe formularse con 'Señala la opción incorrecta'."
            )

        if not isinstance(options, list) or len(options) != 4:
            raise ValueError(f"La pregunta {number} no tiene cuatro opciones.")

        clean_options = [str(option).strip() for option in options]
        if any(not opt for opt in clean_options):
            raise ValueError(f"La pregunta {number} tiene una opción vacía.")
        if len({opt.casefold() for opt in clean_options}) != 4:
            raise ValueError(f"La pregunta {number} contiene opciones repetidas.")

        if not isinstance(correct, int) or correct not in range(4):
            raise ValueError(f"Índice de respuesta inválido en la pregunta {number}.")

        lengths = [len(opt) for opt in clean_options]
        other_avg = (sum(lengths) - lengths[correct]) / 3
        if other_avg > 12 and lengths[correct] > other_avg * 1.75:
            raise ValueError(
                f"Pregunta {number} descartada: la opción correcta es demasiado larga ({lengths[correct]} car.) "
                f"comparada con la media de distractores ({other_avg:.0f} car.)."
            )

        if not explanation or len(explanation) < 50 or not category:
            raise ValueError(f"Explicación insuficiente o falta categoría en la pregunta {number}.")
        categories.add(category.casefold())

    if generic_count > 1:
        raise ValueError(
            f"Examen demasiado básico: contiene {generic_count} preguntas de definición genérica ('¿Qué es...?')."
        )

    if len(categories) < 6:
        raise ValueError("El examen tiene poca variedad de bloques temáticos.")


def rotate_options(exam: dict[str, Any], seed: int) -> None:
    """Baraja las opciones y actualiza correctIndex para repartir A/B/C/D."""
    rng = random.Random(seed)
    for question in exam["questions"]:
        options = list(question["options"])
        correct_text = options[question["correctIndex"]]
        rng.shuffle(options)
        question["options"] = options
        question["correctIndex"] = options.index(correct_text)
        question.pop("trapDesign", None)


def build_prompt(exam_id: str, reference: str, recent_questions: list[str]) -> str:
    recent_text = "\n".join(f"- {q}" for q in recent_questions[-160:])
    return f"""
Eres el Presidente del Tribunal Técnico de Oposiciones de CRTVE redactando el cuadernillo oficial para la ocupación tipo "Edición, Montaje y Procesos Audiovisuales" (EMYPA).

Tu tarea es redactar el {exam_id} (20 preguntas de dificultad ALTA / OPOSICIÓN REAL).

DIAGNÓSTICO DE LO QUE ESTÁ TERMINANTEMENTE PROHIBIDO (ESTILO IA GENÉRICO):
- PROHIBIDO hacer preguntas introductorias o de glosario básico ("¿Qué es MXF?", "¿Para qué sirve el genlock?", "¿Qué ventaja ofrece RAID 1?", "¿Qué es 0 dBFS?", "¿Qué diferencia intraframe de Long GOP?").
- PROHIBIDO redactar tres opciones falsas absurdas o de relleno y una opción correcta larga llena de matices ("con relativa independencia", "principalmente", "suele representar").
- PROHIBIDO usar las palabras "excepción", "excepto", "salvo" o "constituye una excepción" en el enunciado.
- Cuando quieras que el opositor marque la afirmación falsa (entre 2 y 4 preguntas por examen), exprésalo ÚNICAMENTE con la fórmula directa:
  * "Respecto a [tema técnico], señala la opción incorrecta:"
  * "Sobre [tema técnico], señala la opción incorrecta:"
- Combina esas preguntas con enunciados completivos acabados en dos puntos ("En un servidor EVS XT3, al pulsar TAKE en modo PGM+PRV:") y preguntas operativas directas de sala de edición/control.

EXIGENCIA DE NIVEL TÉCNICO REAL RTVE (CADA PREGUNTA DEBE EXIGIR ESTUDIO PROFUNDO):
Evalúa detalles exactos como los del cuadernillo oficial de RTVE:
- Señal, Color y Medida (4 preguntas): Fórmulas exactas de luminancia (BT.601 / BT.709 / BT.2020), leyes de Grassmann, colores no espectrales (púrpura/magenta), Luma constante CL vs NCL, niveles digitales legales en 8 y 10 bits (16-235 y 64-940, valores reservados 0-3 y 1020-1023 para sincronismo TRS), tasas exactas SDI (SMPTE 259M / 292M / 424M Nivel A y B / ST 2082 / ST 2110-20,-30,-40 y PTP ST 2059), normas SMPTE 274M vs 296M, curvas PQ (ST 2084) vs HLG (ARIB STD-B67), medida en nits, jitter en diagrama de ojo, PAL entrelazado y modulación QAM.
- Avid Media Composer + Interplay / MediaCentral (4 preguntas): Nombres literales de botones, herramientas y menús en inglés tal como aparecen en Avid (Audio Mixer: SET LEVEL/PAN GLOBAL vs IN/OUT; Command Palette -> Active Palette; Audio Tool -> Create Tone Media; Dupe Detection; Dynamic Relink en Interplay; Interplay Capture y recurrencias; vistas de Bin Text/Frame/Script; modos de keyframe Spline/Shelf/Linear/Bezier; modificador Alt al anidar efectos; sufijo (Grp); barra verde en timeline; bases msmFMID.pmr y msmMMOB.mdb; rodillos de Trim amarillos vs rojos; las 3 señales de un efecto Key).
- EVS LSM Legacy / XT3 / XT-VIA e IPDirector (3 preguntas): Jerarquía exacta Página-Banco-Clip-Cámara, funciones Aux Clip, Split Audio, Gang en IPDirector, comportamiento de TAKE en PGM+PRV, parpadeo de clips offline en LCD, requisitos de canales para Timeline, rangos de T-Bar, acceso VGA VDR (Shift+F...), conflictos de maestro en red SDTI XNet.
- Códecs, MXF y Equipos XDCAM / Cine Digital (2 preguntas): MXF OP1a vs OP-Atom, XDCAM HD422 50i (50 Mbps MPEG-2 4:2:2, 8 canales PCM 24 bits), operación y capacidades de discos Sony Professional Disc (PFD-23A, PFD-50DLA, PFD-100TLA, PFD-128QLW) y menús de equipos PDW-HD1500/F1600, perfiles DNxHD/DNxHR (LB, SQ, HQ, HQX, 444), DCP con JPEG 2000 en espacio CIE XYZ.
- Adobe After Effects y Photoshop (2 preguntas): Precomponer, tipos exactos de capas (forma, ajuste, texto, sólido, objeto nulo, cámara, luz), interpolación de fotogramas clave (Easy Ease / reloj de arena / F9 / lineal / mantener), Recortar trazados, Gradación (lineal y radial), máscaras de capa no destructivas, formatos gráficos vs audio (DPX, EXR, TGA, PNG, BMP vs OGG) y plugins reales (Mocha, Saber, Sapphire).
- Teoría del Montaje y Lenguaje Audiovisual (2 preguntas): Secuencia dramática vs mecánica, montaje alternado vs paralelo (tiempo ficcional y condensación/dilatación), tipos de montaje de Eisenstein, efecto Kuleshov, MacGuffin en Hitchcock, regla de seis de Walter Murch, Match Cut vs Jump Cut, corte en movimiento, raccord, eje de 180º y regla de los 30º, plano holandés/aberrante, sonido diegético en campo y fuera de campo.
- Audio Broadcast, Redes IP y Almacenamiento (1 pregunta): EBU R128 (-23.0 LUFS, -1 dBTP, LRA), filtros shelving vs paso banda/notch, Audio Ducking, armónicos y timbre, RTP vs SIP en audiocódecs IP, router LAN-WAN vs switch, niveles RAID (0, 1, 5, 6, 10) y cintas LTO / LTFS.
- III Convenio Colectivo de CRTVE, Ley 13/2022 e Igualdad (2 preguntas): Artículos concretos del III Convenio CRTVE (descanso en jornada continuada, 2 años para traslado voluntario, art. 49 plus disponibilidad Opción 1, art. 50 descanso mínimo de 12 h entre turnos retrasando entrada pero manteniendo salida, nocturnidad, conciliación para toda la plantilla), art. 20 CE, Ley 13/2022 (periodicidad anual del informe de representación de mujeres, accesibilidad) y criterios de tratamiento informativo de violencia contra las mujeres en RTVE.

INSTRUCCIÓN DE DISEÑO INTERNO (`trapDesign`):
En cada pregunta rellena primero `trapDesign` indicando qué confusión técnica exacta vas a tender entre la opción correcta y las 3 falsas (cifras hermanas, inversión de orden ANTES/DESPUÉS, permutación de parámetros o nombres reales de otros menús). Después redacta las 4 opciones con idéntico tono seco, técnico y longitud casi igual.

{OFFICIAL_RTVE_PATTERNS}

TEMARIO DE APOYO:
{reference}

PREGUNTAS YA USADAS RECIENTEMENTE (PROHIBIDO REPETIR EL MISMO SUPUESTO):
{recent_text or "Ninguna."}
""".strip()


def call_openai(client: OpenAI, prompt: str, schema: dict[str, Any]):
    kwargs: dict[str, Any] = {
        "model": MODEL,
        "input": prompt,
        "store": False,
        "text": {
            "format": {
                "type": "json_schema",
                "name": "rtve_official_style_exam",
                "strict": True,
                "schema": schema,
            }
        },
    }
    if MODEL.startswith(("gpt-5", "o1", "o3", "o4")):
        kwargs["reasoning"] = {"effort": "medium"}

    try:
        return client.responses.create(**kwargs)
    except BadRequestError:
        kwargs.pop("reasoning", None)
        return client.responses.create(**kwargs)


def main() -> int:
    if not os.getenv("OPENAI_API_KEY"):
        print("ERROR: falta el secreto OPENAI_API_KEY.", file=sys.stderr)
        return 2

    data = load_data()
    existing: list[dict[str, Any]] = data["exams"]

    if not FORCE_CREATE and any(exam.get("date") == TODAY for exam in existing):
        print(f"Ya existe un examen con fecha {TODAY}; activa 'force' en GitHub Actions para crear otro hoy.")
        return 0

    next_number = max(
        [int(exam["id"]) for exam in existing if str(exam.get("id", "")).isdigit()] or [0]
    ) + 1
    exam_id = f"{next_number:03d}"

    recent_questions: list[str] = []
    for exam in existing[:10]:
        recent_questions.extend(
            str(question.get("prompt", "")) for question in exam.get("questions", [])
        )

    reference = load_reference()

    schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "level": {"type": "string"},
            "timeMinutes": {"type": "integer", "minimum": 28, "maximum": 35},
            "blocks": {
                "type": "array",
                "minItems": 6,
                "maxItems": 8,
                "items": {"type": "string"},
            },
            "questions": {
                "type": "array",
                "minItems": 20,
                "maxItems": 20,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "category": {"type": "string"},
                        "trapDesign": {"type": "string"},
                        "prompt": {"type": "string"},
                        "options": {
                            "type": "array",
                            "minItems": 4,
                            "maxItems": 4,
                            "items": {"type": "string"},
                        },
                        "correctIndex": {
                            "type": "integer",
                            "minimum": 0,
                            "maximum": 3,
                        },
                        "explanation": {"type": "string"},
                    },
                    "required": [
                        "category",
                        "trapDesign",
                        "prompt",
                        "options",
                        "correctIndex",
                        "explanation",
                    ],
                },
            },
        },
        "required": ["level", "timeMinutes", "blocks", "questions"],
    }

    prompt = build_prompt(f"Examen {exam_id}", reference, recent_questions)
    client = OpenAI()

    generated: dict[str, Any] | None = None
    last_error: Exception | None = None

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = call_openai(client, prompt, schema)
        except AuthenticationError as exc:
            print("ERROR: la clave OPENAI_API_KEY no es válida o no tiene acceso.", file=sys.stderr)
            print(str(exc), file=sys.stderr)
            return 3
        except RateLimitError as exc:
            print("ERROR: falta saldo, cuota o se ha alcanzado un límite de la API.", file=sys.stderr)
            print(str(exc), file=sys.stderr)
            return 4
        except APIError as exc:
            print(f"ERROR de OpenAI API: {exc}", file=sys.stderr)
            return 5

        if response.status not in {None, "completed"}:
            last_error = RuntimeError(f"La respuesta terminó con estado {response.status!r}.")
            continue

        try:
            candidate = json.loads(response.output_text)
            validate_generated(candidate)
            generated = candidate
            break
        except (json.JSONDecodeError, ValueError) as exc:
            last_error = exc
            print(f"Intento {attempt}/{MAX_ATTEMPTS} rechazado por control de calidad: {exc}", file=sys.stderr)

    if generated is None:
        raise RuntimeError(f"No se pudo superar el control de calidad tras {MAX_ATTEMPTS} intentos: {last_error}")

    rotate_options(generated, seed=next_number)

    exam = {
        "id": exam_id,
        "title": f"Examen {exam_id}",
        "date": TODAY,
        "generation": 2,
        **generated,
    }

    data["exams"] = [exam] + existing
    data["updatedAt"] = TODAY
    DATA_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        f"Creado {exam['title']} con {len(exam['questions'])} preguntas de nivel oficial "
        f"usando {MODEL}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
