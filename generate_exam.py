from __future__ import annotations

import json
import os
import random
import sys
from datetime import date
from pathlib import Path
from typing import Any

from openai import APIError, AuthenticationError, OpenAI, RateLimitError

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "data" / "exams.json"
REFERENCE_FILE = ROOT / "reference" / "rtve_topics.txt"

MODEL = os.getenv("OPENAI_MODEL", "gpt-5-mini")
FORCE_CREATE = os.getenv("FORCE_CREATE", "false").lower() in {"1", "true", "yes"}
TODAY = date.today().isoformat()
MAX_ATTEMPTS = 3

OFFICIAL_STYLE_EXAMPLES = """
EJEMPLOS REALES DEL ESTILO DE REDACCIÓN Y DISTRACTORES DEL TRIBUNAL DE RTVE (EMYPA):

Ejemplo 1 (Fórmulas y distractores casi idénticos):
Enunciado: "La construcción de la señal de luminancia en la Rec. UIT-R BT.709 es:"
Opciones:
- "Y = 0,2126 R + 0,7152 G + 0,0722 B." (Correcta)
- "Y = 0,2627 R + 0,6780 G + 0,0593 B." (Distractor real: coeficientes de BT.2020)
- "Y = 0,2990 R + 0,5870 G + 0,1140 B." (Distractor real: coeficientes de BT.601)
- "Y = 0,2637 R + 0,6790 G + 0,0573 B." (Distractor numérico cercano)

Ejemplo 2 (Operativa exacta de Avid Media Composer con opciones simétricas):
Enunciado: "Desde la herramienta AUDIO MIXER de Avid Media Composer fijamos el panorama (L/M/R) y el nivel de audio deseado. ¿Se pueden aplicar los cambios hechos en esa posición a toda la pista de audio o a un tramo concreto de la pista?"
Opciones:
- "El panorama se aplica a toda la pista de audio. El nivel de audio, en cambio, solo se aplica en el tramo de esa posición concreta de la pista."
- "Se pueden modificar tanto el panorama como el nivel de audio, pero sin posibilidad de enviar esos cambios de forma global; debe hacerse tramo a tramo."
- "Sí, el panorama se aplica con SET PAN GLOBAL o con SET PAN IN/OUT y el nivel de audio con SET LEVEL GLOBAL o con SET LEVEL IN/OUT." (Correcta)
- "Sí para el panorama con SET PAN GLOBAL o con SET PAN IN/OUT, pero para el nivel de audio no existen estas opciones."

Ejemplo 3 (Detalle operativo fino de interfaz/atajos):
Enunciado: "En Avid Media Composer, ¿se puede añadir un nuevo efecto a un clip de la secuencia que ya tiene aplicado otro efecto sin sustituirlo?"
Opciones:
- "Sí, manteniendo pulsada la tecla Control al arrastrar el nuevo efecto."
- "Sí, manteniendo pulsada la tecla Shift al arrastrar el nuevo efecto."
- "Sí, manteniendo pulsadas a la vez las teclas Control + Shift al arrastrar el nuevo efecto."
- "Sí, manteniendo pulsada la tecla Alt al arrastrar el nuevo efecto." (Correcta)

Ejemplo 4 (Operación real de servidores EVS):
Enunciado: "La numeración de los clips guardados en un servidor EVS LSM XT se establece según la siguiente jerarquía:"
Opciones:
- "El primer número corresponde a banco, el segundo a clip, el tercero a página y la letra al ángulo de cámara o entrada."
- "El primer número corresponde a clip, el segundo a banco, el tercero a página y la letra al ángulo de cámara o entrada."
- "El primer número corresponde a página, el segundo a clip, el tercero a banco y la letra al ángulo de cámara o entrada."
- "El primer número corresponde a página, el segundo a banco, el tercero a clip y la letra al ángulo de cámara o entrada." (Correcta)

Ejemplo 5 (Convenio Colectivo / Normativa CRTVE con matiz literal):
Enunciado: "¿Cómo será el descanso entre jornadas en el horario a turnos definido en el artículo 50 del III Convenio Colectivo de la Corporación RTVE?"
Opciones:
- "El descanso mínimo entre jornadas será de 12 horas. Salvo casos excepcionales, se retrasará la entrada al trabajo el siguiente día laborable para quienes no hayan observado tal descanso, manteniéndose el horario de salida." (Correcta)
- "El descanso mínimo será de 12 horas, excepto los festivos en que podrá reducirse a 8 horas."
- "El descanso mínimo será de 12 horas, retrasándose tanto la entrada al trabajo como el horario de salida del siguiente día laborable."
- "El descanso mínimo será de 12 horas y en ningún caso podrá modificarse la hora de entrada del día siguiente."
""".strip()


def load_data() -> dict[str, Any]:
    if not DATA_FILE.exists():
        raise FileNotFoundError(f"No existe {DATA_FILE}")
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    if not isinstance(data.get("exams"), list):
        raise ValueError("data/exams.json no contiene una lista 'exams'.")
    return data


def validate_generated(exam: dict[str, Any]) -> None:
    questions = exam.get("questions")
    if not isinstance(questions, list) or len(questions) != 20:
        raise ValueError("El modelo no generó exactamente 20 preguntas.")

    seen_prompts: set[str] = set()
    categories: set[str] = set()

    for number, question in enumerate(questions, start=1):
        prompt = str(question.get("prompt", "")).strip()
        options = question.get("options")
        correct = question.get("correctIndex")
        explanation = str(question.get("explanation", "")).strip()
        category = str(question.get("category", "")).strip()

        if not prompt or prompt.casefold() in seen_prompts:
            raise ValueError(f"Pregunta {number} vacía o duplicada.")
        seen_prompts.add(prompt.casefold())

        if not isinstance(options, list) or len(options) != 4:
            raise ValueError(f"La pregunta {number} no tiene cuatro opciones.")

        clean_options = [str(option).strip() for option in options]
        if any(not opt for opt in clean_options):
            raise ValueError(f"La pregunta {number} tiene una opción vacía.")
        if len({opt.casefold() for opt in clean_options}) != 4:
            raise ValueError(f"La pregunta {number} contiene opciones repetidas.")

        # Evitar el vicio típico de IA donde la opción correcta duplica en longitud a los distractores
        lengths = [len(opt) for opt in clean_options]
        if not isinstance(correct, int) or correct not in range(4):
            raise ValueError(f"Índice de respuesta inválido en la pregunta {number}.")
        other_avg = (sum(lengths) - lengths[correct]) / 3
        if other_avg > 15 and lengths[correct] > other_avg * 2.4:
            raise ValueError(
                f"La pregunta {number} delata la respuesta correcta por longitud excesiva frente a los distractores."
            )

        if not explanation or len(explanation) < 35 or not category:
            raise ValueError(f"Explicación demasiado breve o falta categoría en la pregunta {number}.")
        categories.add(category.casefold())

    if len(categories) < 5:
        raise ValueError("El examen tiene poca variedad de categorías temáticas.")


def rotate_options(exam: dict[str, Any], seed: int) -> None:
    """Distribuye las letras correctas de forma pseudoaleatoria reproducible."""
    rng = random.Random(seed)
    for question in exam["questions"]:
        options = list(question["options"])
        correct_text = options[question["correctIndex"]]
        rng.shuffle(options)
        question["options"] = options
        question["correctIndex"] = options.index(correct_text)


def build_prompt(exam_id: str, reference: str, recent_questions: list[str]) -> str:
    recent_text = "\n".join(f"- {q}" for q in recent_questions[-160:])
    return f"""
Actúa como miembro técnico del Tribunal Calificador de las oposiciones de RTVE para la ocupación tipo "Edición, Montaje y Procesos Audiovisuales" (EMYPA).
Genera el {exam_id} (simulacro oficial de 20 preguntas).

ESTRUCTURA OBLIGATORIA DEL EXAMEN (20 PREGUNTAS EN TOTAL):
Respeta estrictamente esta distribución por bloques reales de convocatoria de RTVE:
- 4 preguntas de Señal de Vídeo, Colorimetría, UHD/HDR, Normas ITU/SMPTE y Medida.
- 4 preguntas de Operación específica en Avid Media Composer e Interplay/MediaCentral (menús exactos, comportamiento de funciones, modos trim, audio mixer, efectos, atajos por defecto, gestión MXF/relink).
- 3 preguntas de Servidores EVS (LSM Legacy/XT3/XT-VIA e IPDirector: jerarquía de clips, modos PGM/PRV, playlists, timelines, T-Bar, redes SDTI).
- 2 preguntas de Códecs, Contenedores MXF (OP1a vs OP-Atom), AAF, DCP y operación/soportes XDCAM Sony.
- 2 preguntas de Postproducción y Composición en Adobe After Effects y Photoshop (capas, precomponer, keyframes, máscaras, efectos, plugins o formatos gráficos).
- 2 preguntas de Teoría del Montaje, Continuidad (raccord, eje, corte en movimiento) y Lenguaje Audiovisual.
- 1 pregunta de Sonido Digital, Redes (LAN/WAN, RTP/SIP) o Almacenamiento (RAID, LTO).
- 2 preguntas de Normativa CRTVE: III Convenio Colectivo de CRTVE, Ley 13/2022 General de Comunicación Audiovisual, Constitución art. 20 o Igualdad/Violencia de género en RTVE.

REGLAS DE ORO DE ESTILO Y REDACCIÓN (CRÍTICO):
1. Imita con total fidelidad el estilo del examen oficial de RTVE: preguntas directas, concretas, operativas y sin introducciones artificiales.
2. Incluye entre 2 y 4 preguntas formuladas en sentido inverso o de excepción (por ejemplo: "¿Cuál de los siguientes formatos NO...?", "Señale la afirmación INCORRECTA respecto a...").
3. PROHIBIDO crear distractores ridículos, genéricos o de relleno. Las 4 opciones deben tener una longitud y estructura sintáctica muy similar (opciones simétricas o espejadas).
4. Construye los 3 distractores usando trampas reales de oposición:
   - Confundir normas hermanas (ITU-R BT.601 vs BT.709 vs BT.2020; SMPTE 274M vs 296M; MXF OP1a vs OP-Atom).
   - Invertir el orden de procesos técnicos (ANTES vs DESPUÉS; entrada vs salida; global vs In/Out).
   - Cambiar un único modificador de teclado o parámetro numérico (Alt vs Ctrl vs Shift; 8 bits vs 10 bits; 12 horas vs 8 horas).
5. La respuesta correcta debe ser 100% indiscutible según manuales oficiales de Avid, EVS, Adobe, recomendaciones ITU/EBU y legislación española vigente. No inventes números de menús ni artículos legales de los que no estés completamente seguro.
6. No copies literalmente las preguntas de los ejemplos ni repitas las preguntas recientes listadas abajo, aunque puedes evaluar la misma herramienta desde otro ángulo operativo.
7. En "explanation", justifica con precisión técnica por qué la opción correcta es verdadera y aclara brevemente el matiz que invalida los distractores principales.
8. Usa categorías cortas y limpias: "Señal y Color", "Avid Media Composer", "EVS e IPDirector", "Códecs y XDCAM", "After Effects y Grafismo", "Montaje y Lenguaje", "Audio, Redes y RAID", "Legislación y Convenio RTVE".

{OFFICIAL_STYLE_EXAMPLES}

TEMARIO OFICIAL DE REFERENCIA:
{reference}

PREGUNTAS YA PUBLICADAS RECIENTEMENTE (NO REPETIR):
{recent_text or "No hay preguntas anteriores."}
""".strip()


def main() -> int:
    if not os.getenv("OPENAI_API_KEY"):
        print("ERROR: falta el secreto OPENAI_API_KEY.", file=sys.stderr)
        return 2

    data = load_data()
    existing: list[dict[str, Any]] = data["exams"]

    if not FORCE_CREATE and any(exam.get("date") == TODAY for exam in existing):
        print(f"Ya existe un examen con fecha {TODAY}; no se crea un duplicado.")
        return 0

    next_number = max(
        [int(exam["id"]) for exam in existing if str(exam.get("id", "")).isdigit()] or [0]
    ) + 1
    exam_id = f"{next_number:03d}"

    recent_questions: list[str] = []
    for exam in existing[:8]:
        recent_questions.extend(
            str(question.get("prompt", "")) for question in exam.get("questions", [])
        )

    reference = REFERENCE_FILE.read_text(encoding="utf-8")

    schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "level": {"type": "string"},
            "timeMinutes": {"type": "integer", "minimum": 25, "maximum": 35},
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
                        "category": {"type": "string"},
                    },
                    "required": [
                        "prompt",
                        "options",
                        "correctIndex",
                        "explanation",
                        "category",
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
            response = client.responses.create(
                model=MODEL,
                input=prompt,
                store=False,
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "rtve_daily_exam",
                        "strict": True,
                        "schema": schema,
                    }
                },
            )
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
            print(f"Intento {attempt}/{MAX_ATTEMPTS} descartado en validación: {exc}", file=sys.stderr)

    if generated is None:
        raise RuntimeError(f"No se pudo generar un examen válido tras {MAX_ATTEMPTS} intentos: {last_error}")

    rotate_options(generated, seed=next_number)

    exam = {
        "id": exam_id,
        "title": f"Examen {exam_id}",
        "date": TODAY,
        **generated,
    }

    data["exams"] = [exam] + existing
    data["updatedAt"] = TODAY
    DATA_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        f"Creado {exam['title']} con {len(exam['questions'])} preguntas "
        f"usando {MODEL}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
