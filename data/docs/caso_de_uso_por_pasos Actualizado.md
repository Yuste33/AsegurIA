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
pieza). El router es un **agente ReAct** que decide qué tools usar y puede
llamarlas en bucle; el resto del grafo es fijo:

```
┌──────────────── Nodo: Router (agente ReAct) ────────────────┐
│  ┌─────────────────┐  llamada   ┌────────────────────────┐  │
│  │       LLM       │ ─────────▶ │ Tools                  │  │
│  │ decide qué tool │            │ consulta_documentacion │  │
│  │      usar       │ ◀───────── │ consultar_poliza       │  │
│  └─────────────────┘ resultado  │ consultar_siniestro    │  │
│                                 │ abrir_siniestro        │  │
│                                 └────────────────────────┘  │
└──────────────────────────────┬──────────────────────────────┘
                               ▼
                     ¿Dentro del dominio?
                  no │                 │ sí
                     │                 ▼
                     │   ┌───────────────────────────┐  requires_human  ┌──────────────────────┐
                     │   │ Nodo: Reglas de negocio   │ ───────────────▶ │ interrupt →          │
                     │   │ (importe > 3.000 €, queja)│                  │ intervención humana  │
                     │   └─────────────┬─────────────┘                  └──────────┬───────────┘
                     │                 │ sin humano                                │
                     ▼                 ▼                                           │
                   ┌────────────────────────────┐ ◀────────────────────────────────┘
                   │  Nodo: Generar respuesta   │
                   └──────────────┬─────────────┘
                                  ▼
                   ┌────────────────────────────┐
                   │  Nodo: Guardrails          │
                   └──────────────┬─────────────┘
                                  ▼
                           Respuesta final
```

El bucle LLM ↔ tools vive dentro del router; fuera de él, el recorrido lo
deciden dos condiciones: si la consulta es del dominio y si requiere
intervención humana.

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

## Paso 4 — Tool de RAG sobre la documentación

**Objetivo**: poder buscar en la documentación del seguro desde el agente,
devolviendo fragmentos con su origen para que la respuesta final pueda
citarlo.

La búsqueda es una **tool del agente**, no un nodo del grafo. La respuesta y
la cita de la fuente las redacta más adelante el nodo de respuesta (Paso 8).

Tool a implementar:

| Tool | Firma | Descripción |
|---|---|---|
| `consulta_documentacion` | `(query: str, producto: str \| None = None) -> list` | Retriever RAG sobre ChromaDB, filtrado por producto |

Qué construir:
- La tool en `src/tools/tools.py` como tool de LangChain (por ejemplo, con
  `@tool`). Su descripción debe indicar al LLM cuándo usarla (dudas sobre
  coberturas, exclusiones, carencias, franquicias, plazos o trámites) y
  cuándo no (datos de una póliza o un siniestro concretos).
- El LLM redacta la consulta con lo esencial de la duda, no con la frase
  literal del cliente. Así mejora la recuperación: con *"¿Mi seguro de auto
  cubre lunas?"*, la búsqueda literal no encuentra la cláusula de lunas.
- `producto` se limita a `auto`, `hogar` o `salud` y es opcional. Sin
  producto se busca en toda la documentación; con producto, solo en sus
  fragmentos.
- Cada fragmento devuelto incluye su origen (documento y sección, a partir de
  los metadatos de ChromaDB del Paso 3).

**Criterio de aceptación**: con las historias de usuario 1 y 5, el agente
llama a la tool con una consulta y un producto adecuados, y entre los
fragmentos recuperados están la cláusula de rotura de lunas (auto) y la
exclusión de cirugía estética (salud), con su documento y sección.

---

## Paso 5 — Router (agente ReAct)

**Objetivo**: que un agente decida qué tools necesita cada consulta y las
ejecute, y que el grafo sepa si la consulta es del dominio del seguro.

El router es un **agente ReAct** (por ejemplo, con `create_agent` de
LangChain) que puede llamar a las tools en bucle. Las antiguas ramas del
grafo (RAG, consulta de póliza o siniestro, apertura de siniestro) pasan a
ser tools del agente: ya no hay nodos que las envuelvan.

Qué construir:
- **Tools del agente**: `consulta_documentacion` (Paso 4),
  `consultar_poliza` y `consultar_siniestro` (Paso 2) y, desde el Paso 6,
  `abrir_siniestro`.
- **System prompt** con reglas contra las alucinaciones: no inventar datos,
  pedir al cliente los que falten y no ocultar los errores de las tools.
- **Salida estructurada** con dos campos: `intent` (dentro o fuera del
  dominio, según el tema del mensaje) y `product_type` (`auto`, `hogar`,
  `salud` o vacío).
- **Casos límite de la clasificación**: un mensaje que mezcla seguros con
  otro tema, un saludo o una consulta a la que le falta un dato cuentan como
  dentro del dominio.
- **Red de seguridad en código**: si el agente ha ejecutado alguna tool, la
  consulta es siempre dentro del dominio. Así un siniestro de importe alto
  nunca se salta las reglas de negocio aunque el LLM se equivoque al
  clasificar.
- **Salida del nodo**: `intent`, `product_type` y un campo propio con los
  resultados de las tools (nombre de la tool → su salida). Ese campo no
  tiene reducer y se sustituye en cada turno, para que no queden datos de
  turnos anteriores. Los resultados se copian tal cual, sin pasar por el LLM.
- **El router no escribe al cliente**: no añade mensajes al historial. El
  historial (`messages`) solo guarda mensajes del cliente y del asistente,
  con el reducer `add_messages`.
- **Grafo**: una arista condicional según `intent`. Dentro del dominio va al
  nodo de reglas de negocio; fuera, directo al nodo de respuesta.

**Criterio de aceptación**: con la historia 2, el estado contiene los datos
reales de la póliza P-10023 devueltos por la tool; con la 6, la consulta
queda fuera del dominio y no se ejecuta ninguna tool. Una batería de frases
de prueba (mensajes mixtos, saludos y consultas incompletas) obtiene la
clasificación esperada, registrada en los logs.

---

## Paso 6 — Apertura de siniestro

**Objetivo**: permitir abrir un siniestro nuevo, pidiendo los datos que
falten en vez de asumirlos.

No hay nodo propio: `abrir_siniestro` es una **tool del agente**, y la
decisión de qué dato falta la toma el **código**, no el LLM.

Tool a implementar:

| Tool | Firma | Descripción |
|---|---|---|
| `abrir_siniestro` | `(numero_poliza: str, descripcion: str, fecha: str, importe_estimado: float) -> dict` | Valida y prepara un siniestro nuevo |

Recogida de datos:
- El agente llama a la tool en cuanto el cliente quiere declarar un daño, pasando solo los datos que el cliente
  ha dado y sin inventar los demás.
- La tool devuelve la lista de datos que faltan, y el nodo de respuesta
  pregunta exactamente por ellos (historia 7).
- Cada mensaje del cliente es un turno nuevo del grafo, así que no hace
  falta ningún bucle. El agente recibe el historial completo para recordar
  lo que ya se aportó.
- El *system prompt* recoge esta excepción a su regla general de "pedir antes
  los datos que falten", para que no contradiga la descripción de la tool.

Validaciones (en código):
1. Si falta algún dato, devuelve un error con la lista de los que faltan y no
   valida nada más.
2. La póliza debe existir y estar vigente. La búsqueda se comparte con
   `consultar_poliza` mediante una función auxiliar interna.
3. La fecha (la de cuando ocurrió el siniestro, en formato AAAA-MM-DD) debe
   ser válida y no futura.
4. El importe estimado, en euros, debe ser mayor que cero.
5. Los errores de los puntos 2 a 4 se acumulan y se devuelven juntos, para
   que el cliente los corrija de una vez.

**La tool no registra el siniestro.** Si todo es válido, devuelve un borrador
pendiente de revisión, con el producto de la póliza, que queda en el estado
(por ejemplo, en `claim_data`). El registro definitivo se hace tras el nodo
de reglas de negocio y, si corresponde, la intervención humana del Paso 7.
Así un siniestro de 8.000 € nunca se confirma solo (historia 4).

**Criterio de aceptación**: la historia 3 funciona (el agente consulta la
documentación sobre daños por agua y empieza a recoger los datos) y la
historia 7 también: si falta un dato, el agente pregunta por él en el
siguiente turno, en vez de abrir el siniestro con huecos o valores
inventados.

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
