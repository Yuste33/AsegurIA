# Caso de uso por pasos: AsegurIA — Agente conversacional para aseguradora

## Cómo usar este documento

Este documento reorganiza el caso de uso **AsegurIA** (ver `caso_de_uso.md`) en
una serie de pasos con **objetivos intermedios**. Cada paso:

- Tiene un **objetivo** concreto y acotado.
- Indica **qué debes construir** (sin daros la solución).
- Define un **criterio de aceptación**: cómo comprobar que el paso está
  realmente terminado antes de avanzar al siguiente.

No avancéis a un paso nuevo sin cumplir el criterio de aceptación del
anterior: cada paso se apoya en el resultado del previo. El objetivo final
sigue siendo el mismo agente completo descrito en `caso_de_uso.md`; aquí solo
cambia el camino para llegar a él.

## Contexto (recordatorio)

Una aseguradora ficticia ("Seguros Horizonte") quiere ofrecer a sus clientes
un asistente conversacional capaz de resolver consultas sobre pólizas y
gestionar siniestros de forma autónoma, escalando a un humano cuando el caso
lo requiera. Vais a construirlo con **LangGraph**, aplicando grafos de
estado, nodos condicionales, tools, memoria, RAG y human-in-the-loop.

## Objetivo final del ejercicio

Al terminar todos los pasos, el agente debe superar las **7 historias de
usuario** siguientes (son los casos de prueba obligatorios del proyecto
completo):

| # | Escenario | Resultado esperado |
|---|---|---|
| 1 | "¿Mi seguro de auto cubre lunas?" | RAG recupera cláusula de auto sobre lunas, responde citando la fuente |
| 2 | "Quiero saber el estado de mi póliza P-10023" | Tool de consulta de póliza devuelve datos reales del dataset |
| 3 | "Se me ha roto una tubería en casa, ¿qué hago?" | RAG + inicio de flujo de apertura de siniestro guiado |
| 4 | Apertura de siniestro con importe estimado de 8.000 € | El agente deriva a un humano (human-in-the-loop) |
| 5 | "¿Cubre mi seguro de salud una cirugía estética?" | RAG detecta exclusión y responde con la cláusula correspondiente |
| 6 | Pregunta fuera de dominio ("¿qué tiempo hace hoy?") | El agente indica que no puede ayudar con eso y evita inventar |
| 7 | Datos insuficientes para abrir un siniestro | El agente pregunta de nuevo por el dato que falta (no asume valores) |

La arquitectura final a la que convergen todos los pasos es esta (no es
necesario entenderla al completo desde el principio, se construye pieza a
pieza):

```
                         ┌───────────────────────┐
                         │      Nodo: Router      │  (clasifica intención)
                         └────────────┬───────────┘
              ┌───────────────┬───────┴───────┬──────────────────┐
              ▼               ▼               ▼                  ▼
      ┌───────────────┐ ┌───────────────┐ ┌───────────────┐ ┌───────────────┐
      │ RAG consulta   │ │ Consultar     │ │ Abrir         │ │ Fuera de      │
      │ documentación  │ │ póliza/       │ │ siniestro     │ │ dominio       │
      │                │ │ siniestro     │ │               │ │               │
      └───────┬────────┘ └───────┬───────┘ └───────┬───────┘ └───────┬───────┘
              │                  │                 │                 │
              └─────────┬────────┴────────┬────────┘                 │
                         ▼                 ▼                          │
            ┌─────────────────────────────────────────┐               │
            │ Nodo: Reglas de negocio / check importe  │               │
            └───────────────────┬─────────────────────┘               │
                                 ▼                                     │
            ┌─────────────────────────────────────────┐               │
            │ interrupt → Human-in-the-loop (si aplica)│               │
            └───────────────────┬─────────────────────┘               │
                                 │                                     │
                                 └──────────────┬──────────────────────┘
                                                ▼
                                   ┌─────────────────────────┐
                                   │ Nodo: Generar respuesta  │
                                   └────────────┬─────────────┘
                                                ▼
                                      ┌───────────────────┐
                                      │ Nodo: Guardrails   │
                                      └─────────┬──────────┘
                                                ▼
                                        Respuesta final
```

---

## Paso 0 — Preparación del entorno y del dataset

**Objetivo**: tener el entorno de desarrollo listo y entender el dataset
antes de escribir lógica de agente.

Qué hacer:
- Crear el entorno (`venv`, `poetry` o `uv`) con **Python 3.11+**.
- Instalar las dependencias base: `langgraph`, `langchain`, `langchain-core`,
  `chromadb`, `langchain-chroma`, `pydantic`, `python-dotenv`.
- Crear la estructura de carpetas del proyecto:

```
agente-seguros/
├── data/
│   ├── docs/               # documentos markdown (RAG)
│   └── db/                 # polizas_clientes.json, siniestros_historico.json
├── chroma_db/              # índice persistente de ChromaDB
├── src/
│   ├── graph.py            # definición del grafo LangGraph
│   ├── state.py            # esquema del estado
│   ├── nodes/
│   ├── tools/
│   └── ingest.py           # script de indexado en ChromaDB
├── tests/
│   └── test_casos_uso.py
├── .env.example
└── requirements.txt
```

- Copiar el dataset proporcionado en `data/docs/` y `data/db/`:

| Archivo | Contenido |
|---|---|
| `condiciones_generales_auto.md` | Coberturas, exclusiones, franquicias del seguro de auto |
| `condiciones_generales_hogar.md` | Coberturas, exclusiones, franquicias del seguro de hogar |
| `condiciones_generales_salud.md` | Coberturas, carencias, exclusiones del seguro de salud |
| `faqs_aseguradora.md` | Preguntas frecuentes generales (plazos, documentación, etc.) |
| `polizas_clientes.json` | Base de datos sintética de pólizas de clientes |
| `siniestros_historico.json` | Base de datos sintética de siniestros históricos |

- Configurar las claves de API necesarias en `.env` (LLM y, si aplica,
  embeddings) a partir de `.env.example`.

**Criterio de aceptación**: el entorno se activa sin errores, todas las
librerías importan correctamente en un script de prueba, y podéis abrir y
leer los 6 ficheros del dataset desde Python.

---

## Paso 1 — Estado del grafo y un grafo mínimo que ejecuta

**Objetivo**: tener un grafo LangGraph que compile y se ejecute de extremo a
extremo, aunque todavía no haga nada "inteligente".

Qué construir:
- El esquema del estado del agente en `src/state.py`. Como propuesta de
  partida (podéis ampliarlo con `error`, `missing_fields`, etc.):

```python
from typing import TypedDict, Optional, List

class AgentState(TypedDict):
    messages: List[dict]
    intent: Optional[str]          # "consulta_cobertura" | "consulta_poliza" |
                                    # "consulta_siniestro" | "abrir_siniestro" |
                                    # "fuera_dominio"
    product_type: Optional[str]    # "auto" | "hogar" | "salud"
    policy_number: Optional[str]
    claim_data: Optional[dict]
    retrieved_docs: Optional[List[str]]
    requires_human: bool
```

- Un grafo en `src/graph.py` con un único nodo (p. ej. "echo" o "placeholder")
  que recibe el último mensaje del usuario y devuelve una respuesta fija o
  trivial, usando ese `AgentState`.
- Un punto de entrada (script o test) que invoque el grafo compilado con un
  mensaje de ejemplo y muestre el estado final.

**Criterio de aceptación**: el grafo compila (`graph.compile()`), se invoca
sin errores y el estado de salida contiene el mensaje de entrada y de
respuesta. Todavía no necesitáis LLM, RAG ni tools reales.

---

## Paso 2 — Tools de consulta de negocio (pólizas y siniestros)

**Objetivo**: poder consultar datos reales de pólizas y siniestros desde
código, de forma aislada del grafo.

Tools a implementar (firma orientativa, podéis ajustar tipos):

| Tool | Firma | Descripción |
|---|---|---|
| `consultar_poliza` | `(numero_poliza: str) -> dict` | Devuelve datos de `polizas_clientes.json` |
| `consultar_siniestro` | `(numero_siniestro: str) -> dict` | Devuelve datos de `siniestros_historico.json` |

Qué hacer:
- Implementar ambas funciones en `src/tools/tools.py` leyendo los JSON de
  `data/db/`.
- Decidir qué devuelven cuando el identificador no existe (no debe lanzar una
  excepción no controlada ni inventarse datos).
- Escribir pruebas unitarias simples (sin grafo todavía) que consulten una
  póliza y un siniestro existentes, y uno inexistente.

**Criterio de aceptación**: ambas tools devuelven los datos correctos para
identificadores existentes y una respuesta controlada (no un `dict` vacío
silencioso ni una excepción sin capturar) para identificadores inexistentes.

---

## Paso 3 — Ingesta RAG en ChromaDB

**Objetivo**: construir el índice vectorial sobre la documentación del
seguro, sin integrarlo todavía en el grafo.

Especificación del componente RAG:
- **Fuente de datos**: los 4 documentos Markdown (`condiciones_generales_auto.md`,
  `condiciones_generales_hogar.md`, `condiciones_generales_salud.md`,
  `faqs_aseguradora.md`).
- **Chunking**: dividir por artículo/sección (no por tamaño fijo de
  caracteres), conservando el título de la sección como metadato.
- **Metadatos obligatorios por chunk**: `producto`
  (`auto`/`hogar`/`salud`/`general`) y `seccion`.
- **Vector store**: ChromaDB, en modo persistente (`PersistentClient`), con
  una colección y los metadatos anteriores en cada chunk.
- **Embeddings**: cualquier modelo compatible con LangChain (API externa o
  local tipo `sentence-transformers/all-MiniLM-L6-v2`).

Qué construir:
- `src/ingest.py`: script que lee `data/docs/`, aplica el chunking,
  calcula embeddings y los persiste en `chroma_db/`.
- Un pequeño script o test manual que haga una búsqueda directa contra la
  colección (sin pasar por el grafo) y compruebe que devuelve chunks
  relevantes con sus metadatos.

**Criterio de aceptación**: tras ejecutar la ingesta, una consulta directa a
ChromaDB sobre "lunas" devuelve el chunk de `condiciones_generales_auto.md`
correspondiente, con `producto="auto"` en los metadatos. El índice sobrevive
a reiniciar el proceso (persistencia en disco).

---

## Paso 4 — Tool de RAG y nodo que responde citando la fuente

**Objetivo**: integrar la recuperación RAG en el grafo y generar una
respuesta que cite el documento/sección de origen.

Tool a implementar:

| Tool | Firma | Descripción |
|---|---|---|
| `buscar_en_documentacion` | `(query: str, producto: str) -> list[str]` | Retriever RAG sobre ChromaDB, filtrado por producto |

Qué construir:
- `src/nodes/rag.py`: nodo que, dado el mensaje del usuario, llama a
  `buscar_en_documentacion`, guarda los fragmentos en `retrieved_docs` y usa
  el LLM para generar una respuesta que cite explícitamente el documento y
  la sección (ej. *"Según las Condiciones Generales de Auto, Art. 3 —
  Exclusiones..."*).
- Conectar este nodo como único paso del grafo del Paso 1 (sustituyendo el
  nodo "echo").

**Criterio de aceptación**: las historias de usuario 1 y 5 de la tabla
inicial funcionan de extremo a extremo (incluyendo la detección de la
exclusión de cirugía estética en salud) y la respuesta siempre incluye una
referencia a la fuente.

---

## Paso 5 — Router de intención

**Objetivo**: que el grafo decida automáticamente a qué rama dirigir cada
mensaje del usuario, en vez de tener un único camino fijo.

Qué construir:
- `src/nodes/router.py`: nodo que clasifica la intención del usuario en uno
  de los valores de `intent` definidos en el estado (`consulta_cobertura`,
  `consulta_poliza`, `consulta_siniestro`, `abrir_siniestro`,
  `fuera_dominio`), usando salida estructurada del LLM (function calling /
  structured output).
- Aristas condicionales en `src/graph.py` que, según `intent`, dirijan el
  flujo al nodo RAG (Paso 4), a los nodos de consulta de póliza/siniestro
  (Paso 2) o a una rama "fuera de dominio" que responde que no puede ayudar
  sin inventar nada.
- Nodos que envuelvan las tools `consultar_poliza` / `consultar_siniestro`
  del Paso 2 para poder colgarlos del router.

**Criterio de aceptación**: las historias de usuario 2 y 6 funcionan; además,
probando varias frases de entrada comprobáis que cada una activa la rama
correcta (podéis loguear el `intent` detectado para verificarlo).

---

## Paso 6 — Flujo de apertura de siniestro con validación

**Objetivo**: permitir abrir un siniestro nuevo, pidiendo los datos que
falten en vez de asumirlos.

Tool a implementar:

| Tool | Firma | Descripción |
|---|---|---|
| `abrir_siniestro` | `(numero_poliza: str, descripcion: str, fecha: str, importe_estimado: float) -> dict` | Valida y simula la creación de un siniestro nuevo |

Reglas de validación sugeridas:
- La póliza debe existir y estar vigente (reutilizar `consultar_poliza`).
- La fecha del siniestro no puede ser futura.
- Si falta algún dato obligatorio, el nodo correspondiente debe pedirlo al
  usuario explícitamente, sin inventarlo ni asumir un valor por defecto.

Qué construir:
- Un nodo (o subflujo) para la rama `abrir_siniestro` que recoja los datos
  necesarios a lo largo de la conversación, los valide y solo llame a la
  tool cuando estén completos y sean coherentes.
- Conectar esta rama al router del Paso 5.

**Criterio de aceptación**: la historia de usuario 3 funciona (incluyendo que
el flujo de RAG puede derivar hacia la apertura de siniestro guiada), y la
historia 7 funciona: si falta un dato, el agente vuelve a preguntar
específicamente por ese dato en el siguiente turno, en vez de registrar el
siniestro con huecos o valores inventados.

---

## Paso 7 — Reglas de negocio y Human-in-the-loop

**Objetivo**: derivar automáticamente a una persona cuando el caso lo
requiera, usando el mecanismo de `interrupt` de LangGraph.

Reglas de derivación a humano:
- El importe estimado del siniestro supera un umbral (p. ej. 3.000 €).
- El usuario expresa una queja formal.
- La pregunta no puede resolverse con la documentación disponible.

Qué construir:
- `src/nodes/guardrails.py` (o un nodo específico de reglas de negocio) que,
  tras la apertura de siniestro o la detección de queja/duda no resoluble,
  evalúe estas reglas sobre el estado (`claim_data`, `retrieved_docs`, etc.)
  y marque `requires_human = True` cuando corresponda.
- Uso de `interrupt` de LangGraph para pausar el grafo y simular la
  intervención humana antes de continuar (o finalizar) el flujo.

**Criterio de aceptación**: la historia de usuario 4 funciona: al abrir un
siniestro con importe estimado de 8.000 €, el grafo se detiene en el punto
de `interrupt` con `requires_human = True`, en vez de confirmar el siniestro
automáticamente.

---

## Paso 8 — Guardrails y respuesta final consistente

**Objetivo**: asegurar que, sea cual sea la rama recorrida, la respuesta
final es coherente, no alucina y sigue un formato homogéneo.

Qué construir:
- Un nodo final de "Generar respuesta" que unifique el resultado de
  cualquier rama (RAG, consulta, apertura de siniestro, derivación a
  humano) en un mensaje coherente para el usuario.
- Un nodo de "Guardrails" posterior que revise la respuesta generada:
  por ejemplo, que toda respuesta basada en RAG cite su fuente, que no se
  devuelvan datos de pólizas/siniestros que no vinieron de una tool, y que
  las respuestas fuera de dominio no intenten "colarse" con una respuesta
  inventada.

**Criterio de aceptación**: ejecutando las 7 historias de usuario de nuevo,
todas las respuestas pasan por el mismo nodo final y tienen un formato
reconocible; una prueba manual con una pregunta ambigua o fuera de dominio
no produce una respuesta inventada.

---

## Paso 9 — Memoria conversacional

**Objetivo**: que el agente recuerde el contexto de la conversación entre
turnos (por ejemplo, el número de póliza ya mencionado, o los datos ya
recogidos para abrir un siniestro).

Qué construir:
- Persistencia de estado/memoria entre turnos usando un *checkpointer* de
  LangGraph (p. ej. `langgraph-checkpoint-sqlite` o equivalente).
- Comprobación de que, en una conversación de varios turnos, el agente no
  vuelve a pedir datos que el usuario ya proporcionó (p. ej. el número de
  póliza) y sigue sabiendo en qué punto del flujo de apertura de siniestro
  se encontraba.

**Criterio de aceptación**: una conversación multi-turno donde el usuario da
los datos del siniestro repartidos en varios mensajes termina abriendo el
siniestro correctamente, sin que el agente pierda lo ya aportado ni lo
vuelva a preguntar.

---

## Paso 10 — Validación end-to-end de las 7 historias de usuario

**Objetivo**: confirmar que el agente completo, con todas las piezas
integradas, cumple el objetivo final del caso de uso.

Qué hacer:
- Escribir `tests/test_casos_uso.py` con un caso de prueba por cada fila de
  la tabla de historias de usuario del inicio de este documento.
- Ejecutar el conjunto completo de pruebas y recoger evidencia de ejecución
  (logs o capturas) de cada una.
- Redactar el informe breve (máx. 1 página) con: decisiones de diseño,
  limitaciones conocidas y cómo se mitigan las alucinaciones.

**Criterio de aceptación**: las 7 historias de usuario pasan de forma
reproducible, y los entregables (código, script de ingesta, diagrama del
grafo, evidencia de ejecución e informe) están completos.

---

## Extensiones opcionales (para ir más allá)

Una vez completados todos los pasos anteriores, podéis elegir una o varias:

- Añadir detección básica de posible fraude (reglas simples) antes de
  derivar a humano.
- Evaluar el sistema RAG con una herramienta como RAGAS.
- Exponer el agente vía API con FastAPI y una pequeña interfaz web.
- Soporte multilenguaje (consultas en varios idiomas).
- Streaming de la respuesta del LLM en la interfaz final.
