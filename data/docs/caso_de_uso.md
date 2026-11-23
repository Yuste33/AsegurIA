# Caso de uso: AsegurIA — Agente conversacional para aseguradora

## 1. Contexto

Una aseguradora ficticia ("Seguros Horizonte") quiere ofrecer a sus clientes un
asistente conversacional capaz de resolver consultas sobre pólizas y gestionar
siniestros de forma autónoma, escalando a un humano cuando el caso lo requiera.

Vuestro objetivo es diseñar e implementar este agente usando **LangGraph**,
aplicando los conceptos trabajados en el módulo: grafos de estado, nodos
condicionales, tools, memoria, RAG y human-in-the-loop.

## 2. Objetivos de aprendizaje

- Modelar un flujo de agente como un grafo de estados con LangGraph.
- Integrar un sistema RAG sobre documentación real del dominio asegurador.
- Diseñar y conectar *tools* que interactúan con datos de negocio (pólizas, siniestros).
- Implementar lógica condicional de enrutamiento según la intención del usuario.
- Incorporar un mecanismo de derivación a humano (human-in-the-loop) para casos sensibles.
- Aplicar buenas prácticas para evitar alucinaciones en un dominio regulado.

## 3. Descripción funcional del agente

El agente, llamado **AsegurIA**, debe ser capaz de:

1. **Responder preguntas sobre coberturas y condiciones** de los productos
   (auto, hogar, salud) consultando la documentación oficial mediante RAG,
   citando siempre la cláusula/documento de origen.
2. **Consultar el estado de una póliza** de un cliente (datos, coberturas,
   vigencia) a partir de su número de póliza.
3. **Consultar el estado de un siniestro** ya existente.
4. **Abrir un nuevo siniestro**, recogiendo los datos mínimos necesarios
   (póliza, fecha, descripción, importe estimado) y validando que son
   coherentes antes de registrarlo.
5. **Derivar a un agente humano** cuando:
   - El importe estimado del siniestro supera un umbral (p. ej. 3.000 €).
   - El usuario expresa una queja formal.
   - La pregunta no puede resolverse con la documentación disponible.
6. **Mantener contexto conversacional** (memoria) durante la sesión.

## 4. Historias de usuario (casos de prueba obligatorios)

| # | Escenario | Resultado esperado |
|---|---|---|
| 1 | "¿Mi seguro de auto cubre lunas?" | RAG recupera cláusula de auto sobre lunas, responde citando la fuente |
| 2 | "Quiero saber el estado de mi póliza P-10023" | Tool de consulta de póliza devuelve datos reales del dataset |
| 3 | "Se me ha roto una tubería en casa, ¿qué hago?" | RAG + inicio de flujo de apertura de siniestro guiado |
| 4 | Apertura de siniestro con importe estimado de 8.000 € | El agente deriva a un humano (human-in-the-loop) |
| 5 | "¿Cubre mi seguro de salud una cirugía estética?" | RAG detecta exclusión y responde con la cláusula correspondiente |
| 6 | Pregunta fuera de dominio ("¿qué tiempo hace hoy?") | El agente indica que no puede ayudar con eso y evita inventar |
| 7 | Datos insuficientes para abrir un siniestro | El agente pregunta de nuevo por el dato que falta (no asume valores) |

## 5. Arquitectura propuesta (grafo LangGraph)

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

### Estado del grafo (ejemplo orientativo)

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

El esquema exacto del estado es libre: esta es una propuesta de partida,
podéis ampliarlo (ej. añadir `error`, `missing_fields`, etc.).

## 6. Especificación de las *tools*

| Tool | Firma | Descripción |
|---|---|---|
| `buscar_en_documentacion` | `(query: str, producto: str) -> list[str]` | Retriever RAG sobre ChromaDB, filtrado por producto |
| `consultar_poliza` | `(numero_poliza: str) -> dict` | Devuelve datos de `polizas_clientes.json` |
| `consultar_siniestro` | `(numero_siniestro: str) -> dict` | Devuelve datos de `siniestros_historico.json` |
| `abrir_siniestro` | `(numero_poliza: str, descripcion: str, fecha: str, importe_estimado: float) -> dict` | Valida y simula la creación de un siniestro nuevo |

Reglas de validación sugeridas para `abrir_siniestro`:
- La póliza debe existir y estar vigente.
- La fecha del siniestro no puede ser futura.
- Si falta algún dato, el nodo correspondiente debe solicitarlo al usuario
  en vez de inventarlo.

## 7. Especificación del componente RAG

- **Fuente de datos**: los 4 documentos Markdown del dataset entregado
  (`condiciones_generales_auto.md`, `condiciones_generales_hogar.md`,
  `condiciones_generales_salud.md`, `faqs_aseguradora.md`).
- **Chunking**: se recomienda dividir por artículo/sección (no por tamaño
  fijo de caracteres), conservando el título de la sección como metadato.
- **Metadatos obligatorios por chunk**: `producto` (`auto`/`hogar`/`salud`/`general`)
  y `seccion`.
- **Vector store**: ChromaDB (ver apartado de requisitos técnicos).
- **Respuesta**: el agente debe citar siempre el documento y la sección de
  origen (ej. *"Según las Condiciones Generales de Auto, Art. 3 — Exclusiones..."*).
- **Nivel avanzado (opcional)**: combinar búsqueda semántica con
  búsqueda por palabra clave (BM25) y aplicar un re-ranking.

## 8. Dataset proporcionado

| Archivo | Contenido |
|---|---|
| `condiciones_generales_auto.md` | Coberturas, exclusiones, franquicias del seguro de auto |
| `condiciones_generales_hogar.md` | Coberturas, exclusiones, franquicias del seguro de hogar |
| `condiciones_generales_salud.md` | Coberturas, carencias, exclusiones del seguro de salud |
| `faqs_aseguradora.md` | Preguntas frecuentes generales (plazos, documentación, etc.) |
| `polizas_clientes.json` | Base de datos sintética de pólizas de clientes |
| `siniestros_historico.json` | Base de datos sintética de siniestros históricos |

Todos los datos son **ficticios**, generados exclusivamente para fines
didácticos.

## 9. Requisitos técnicos

### Lenguaje y entorno
- **Python 3.11+**
- Gestión de dependencias con `venv` + `pip` o `poetry`/`uv`

### Framework de agentes
- **LangGraph** (`langgraph`) — orquestación del grafo de estados, nodos
  condicionales, *checkpointing* y `interrupt` para human-in-the-loop.
- **LangChain** (`langchain`, `langchain-core`) — utilidades de prompts,
  *tools*, *retrievers* y conectores con el LLM y la base vectorial.

### Modelo de lenguaje (LLM)
- Cualquier proveedor compatible con LangChain (OpenAI, Azure OpenAI,
  Anthropic, o modelo local vía Ollama). Debe soportar **salida estructurada**
  (function calling / structured output) para el nodo router.

### Base de datos vectorial — **obligatoria: ChromaDB**
- Paquete: `chromadb` + integración `langchain-chroma`.
- Modo de uso recomendado: persistente en disco (`PersistentClient`),
  para poder reconstruir el índice entre ejecuciones.
- Una colección por índice, con metadatos `producto` y `seccion` en cada chunk.

### Embeddings
- Modelo de embeddings compatible con LangChain (ej. `text-embedding-3-small`
  de OpenAI, o un modelo local tipo `sentence-transformers/all-MiniLM-L6-v2`
  si se quiere evitar dependencia de API externa).

### Otras librerías
- `pydantic` — validación de datos y esquemas de salida estructurada.
- `python-dotenv` — gestión de claves de API y variables de entorno.
- `langgraph-checkpoint-sqlite` (o equivalente) — persistencia de memoria/estado
  entre turnos de conversación.
- (Opcional) `fastapi` + `uvicorn` — si se quiere expuesto como API.
- (Opcional) `langgraph-studio` / `langsmith` — para depuración visual del grafo.

### Estructura de proyecto sugerida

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
│   │   ├── router.py
│   │   ├── rag.py
│   │   ├── polizas.py
│   │   ├── siniestros.py
│   │   └── guardrails.py
│   ├── tools/
│   │   └── tools.py
│   └── ingest.py           # script de indexado en ChromaDB
├── tests/
│   └── test_casos_uso.py
├── .env.example
└── requirements.txt
```

## 10. Entregables

1. Código fuente del agente (repositorio Git).
2. Script de ingesta que construye el índice en ChromaDB a partir de `data/docs/`.
3. Diagrama del grafo (puede exportarse desde LangGraph/LangGraph Studio).
4. Evidencia de ejecución de las 7 historias de usuario (logs o capturas).
5. Informe breve (máx. 1 página) con: decisiones de diseño, limitaciones
   conocidas y cómo se mitigan las alucinaciones.

## 11. Criterios de evaluación

- Correcta separación de responsabilidades entre nodos del grafo.
- Calidad y trazabilidad de las respuestas RAG (cita la fuente correcta).
- Robustez ante datos incompletos o preguntas fuera de dominio.
- Implementación correcta del mecanismo human-in-the-loop.
- Uso adecuado de memoria/estado entre turnos.
- Claridad del informe de diseño.

## 12. Extensiones opcionales (para ir más allá)

- Añadir detección básica de posible fraude (reglas simples) antes de derivar a humano.
- Evaluar el sistema RAG con una herramienta como RAGAS.
- Exponer el agente vía API con FastAPI y una pequeña interfaz web.
- Soporte multilenguaje (consultas en varios idiomas).
- Streaming de la respuesta del LLM en la interfaz final.