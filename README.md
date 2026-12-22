# AsegurIA — Asistente Conversacional para Seguros Horizonte

**AsegurIA** es un asistente conversacional desarrollado con **LangGraph**, **LangChain**, **MCP (Model Context Protocol)**, **ChromaDB** y **Google Gemini** para la aseguradora ficticia *Seguros Horizonte*. Resuelve dudas sobre coberturas y exclusiones mediante RAG, consulta pólizas y siniestros reales, guía la apertura de nuevos siniestros a través de tools expuestas por un servidor **FastMCP**, aplica reglas de negocio con *human-in-the-loop* (`interrupt`) y mantiene memoria persistente entre turnos con SQLite.

El repositorio incluye además el **Agente de Riesgo de Seguros Horizonte** (`src/riesgo/`), construido con **Google ADK** siguiendo un flujo *spec-driven* con **OpenSpec**, que evalúa de forma 100 % determinista si un siniestro es sospechoso de posible fraude y puede utilizarse tanto integrado en el **Orquestador** por A2A (`:8003`) como de forma independiente en ADK Web.

---

## Arquitectura del grafo

```mermaid
flowchart LR
    START((START)) --> orquestador["Orquestador (ADK / A2A :8000)"]
    orquestador -->|"AsegurIA (A2A :8002)"| router["router AsegurIA (Agente ReAct)"]
    orquestador -->|"Perito (A2A :8001)"| perito["PeritoAgent (ADK / A2A :8001)"]
    orquestador -->|"Riesgo (A2A :8003)"| riesgo["RiesgoAgent (ADK / A2A :8003)"]
    riesgo -. "Tool local (REGLAS, UMBRAL = 50)" .-> tool_riesgo["evaluar_riesgo (JSON riesgo + histórico + nuevos)"]
    riesgo --> END((END))
    perito -. "MCP (HTTP :8011)" .-> mcp_perito["Servidor FastMCP Perito (5 tools)"]
    perito --> END
    router -. "MCP (HTTP :8010)" .-> mcp_aseguria["Servidor FastMCP AsegurIA (4 tools)"]
    router -->|dentro_dominio| reglas["reglas_negocio"]
    router -->|fuera_dominio| respuesta["respuesta"]
    reglas -->|requires_human = True| hitl["intervencion_humana (interrupt)"]
    reglas -->|requires_human = False| respuesta
    hitl --> respuesta
    respuesta --> guardrails["guardrails_salida"]
    guardrails --> END
```

---

## Estructura del proyecto

```text
.
├── data/
│   ├── capturas/           # Capturas de Langfuse (traza, sesión, dataset y comparación A/B)
│   ├── db/                 # polizas_clientes.json, siniestros_historico.json, siniestros_nuevos.json, peritacion.json, agendas.json y siniestros_riesgo.json (solo lectura)
│   └── docs/               # Condiciones generales (auto, hogar, salud), FAQs y documentación de casos de uso
├── evals/
│   ├── golden_set_aseguria.json  # Golden set de 12 casos (RAG, MCP, apertura de siniestros y negativos)
│   ├── subir_dataset.py          # Script para subir el golden set a Langfuse ('aseguria-golden')
│   └── experimento_ab.py         # Experimento A/B con evaluador determinista, LLM-as-judge y tasa de acierto
├── openspec/               # Especificaciones y changes de OpenSpec (config.yaml, specs/, changes/)
├── chroma_db/              # Índice vectorial persistente de ChromaDB (generado)
├── checkpoints.db          # Memoria conversacional persistente en SQLite (generado)
├── src/
│   ├── ingest.py           # Ingesta RAG en ChromaDB
│   ├── llm.py              # Configuración del modelo de Gemini (con truststore)
│   ├── state.py            # Esquema del estado del grafo (AgentState)
│   ├── graph.py            # Definición y compilación del grafo LangGraph
│   ├── chat.py             # Chatbot interactivo por consola
│   ├── orquestador/
│   │   ├── orquestador.py  # Agente Orquestador (Google ADK / A2A :8000) que deriva a AsegurIA, Perito o Riesgo
│   │   └── agent.py        # Punto de entrada de root_agent para Google ADK
│   ├── aseguria/
│   │   └── aseguria.py     # Adaptador ADK / A2A (:8002) que expone el grafo LangGraph de AsegurIA
│   ├── perito/
│   │   └── perito.py       # Agente Perito (Google ADK / A2A :8001) conectado al servidor MCP del Perito
│   ├── riesgo/
│   │   ├── __init__.py     # Registro del paquete para el cargador de Google ADK Web
│   │   ├── agent.py        # Punto de entrada de root_agent para Google ADK Web
│   │   ├── reglas.py       # Constantes deterministas (REGLAS, UMBRAL = 50) y tool evaluar_riesgo
│   │   └── riesgo.py       # Definición de RiesgoAgent (Google ADK) y servidor A2A (:8003)
│   ├── tools/
│   │   └── tools.py        # Funciones puras de AsegurIA (pólizas, siniestros, RAG) y del Perito (peritaciones)
│   ├── mcp_server/
│   │   └── mcp_server.py   # Servidores FastMCP por HTTP: AsegurIA (:8010) y Perito (:8011)
│   ├── mcp_client/
│   │   └── mcp_client.py   # Cliente MCP (MultiServerMCPClient) y fachada del agente ReAct
│   └── nodes/
│       ├── router.py       # Clasificación estructurada y coordinación con el cliente MCP
│       ├── guardrails.py   # Reglas de negocio + intervención humana (interrupt)
│       └── respuesta.py    # Generación de respuesta final + guardrails de salida
├── tests/
│   ├── test_tools.py           # Tests unitarios de las tools
│   ├── test_casos_uso.py       # Validación end-to-end de las 7 historias de usuario de AsegurIA
│   ├── test_riesgo_reglas.py   # Tests unitarios del motor determinista del Agente de Riesgo
│   └── test_riesgo_agente.py   # Validación end-to-end de las 7 historias de usuario del Agente de Riesgo
├── .env.example            # Plantilla de variables de entorno sin claves reales
├── pytest.ini              # Configuración de pytest
├── README.md               # Documentación del proyecto y guía de uso
└── requirements.txt
```

---

## Instalación y uso

### 1. Requisitos previos
- **Python 3.11+**
- **Node.js** *(opcional, necesario únicamente para MCP Inspector o la CLI de OpenSpec)*
- Clave de API de Google Gemini y credenciales de **Langfuse Cloud** (región EU) en un fichero `.env` en la raíz del proyecto (puedes partir de la plantilla `.env.example`; opcionalmente se puede sobrescribir el modelo con `GEMINI_MODEL`, por defecto `gemini-3.5-flash-lite`):
  ```env
  GEMINI_API_KEY=tu_clave_aqui
  # GEMINI_MODEL=gemini-3.5-flash-lite

  # Observabilidad y evaluación con Langfuse Cloud (EU)
  LANGFUSE_PUBLIC_KEY=pk-lf-...
  LANGFUSE_SECRET_KEY=sk-lf-...
  LANGFUSE_BASE_URL=https://cloud.langfuse.com
  ```

### 2. Entorno e instalación
```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 3. Ingesta de la documentación (RAG)
```powershell
.venv\Scripts\python.exe src\ingest.py
```

### 4. Levantar los servidores MCP
Las tools se sirven por **HTTP** desde dos servidores FastMCP independientes, uno por terminal. **Deben estar levantados antes de ejecutar el chatbot, los tests end-to-end o los agentes.** Ejecuta cada comando en una terminal distinta desde la raíz del proyecto y déjala abierta:

**Terminal 1: tools de AsegurIA** (`http://127.0.0.1:8010/mcp`)
```powershell
.venv\Scripts\python.exe src\mcp_server\mcp_server.py
```

**Terminal 2: tools del Perito** (`http://127.0.0.1:8011/mcp`)
```powershell
.venv\Scripts\python.exe src\mcp_server\mcp_server.py perito
```

| Servidor | Puerto | URL | Tools |
|---|---|---|---|
| AsegurIA | 8010 | `http://127.0.0.1:8010/mcp` | `consulta_documentacion`, `consultar_poliza`, `consultar_siniestro`, `abrir_siniestro` |
| Perito | 8011 | `http://127.0.0.1:8011/mcp` | `asignar_perito`, `analizar_fotos`, `valorar_dano`, `emitir_informe`, `consultar_peritacion` |

> [!NOTE]
> El puerto **8001** queda reservado para el agente A2A del perito (`src/perito/perito.py`). Si al arrancar aparece `address already in use`, otro proceso ocupa el puerto (por ejemplo, `langgraph dev` usa el 2024 por defecto); ciérralo o cambia `PUERTO_ASEGURIA` / `PUERTO_PERITO` en `mcp_server.py` y `URL_ASEGURIA` / `URL_PERITO` en `mcp_client.py`.

### 5. Ejecutar el chatbot interactivo
Con los dos servidores MCP levantados, en una tercera terminal:
```powershell
# Sesión por defecto ("chat-consola-1")
.venv\Scripts\python.exe src\chat.py

# O indicando un identificador de sesión para retomar conversaciones
.venv\Scripts\python.exe src\chat.py mi-sesion
```

### 6. Ejecutar el sistema multiagente (A2A + ADK Web)
Con los dos servidores MCP levantados, arranca cada agente A2A en su propia terminal:

**Terminal 3: agente Perito** (`http://127.0.0.1:8001`)
```powershell
.venv\Scripts\python.exe src\perito\perito.py
```

**Terminal 4: agente AsegurIA** (`http://127.0.0.1:8002`, envuelve el grafo LangGraph)
```powershell
.venv\Scripts\python.exe src\aseguria\aseguria.py
```

**Terminal 5: agente de Riesgo** (`http://127.0.0.1:8003`, evaluación determinista de siniestros)
```powershell
.venv\Scripts\python.exe src\riesgo\riesgo.py
```

**Terminal 6: Orquestador en ADK Web** (`http://127.0.0.1:8080`, selecciona `orquestador` en el desplegable)
```powershell
$env:NO_PROXY = "localhost,127.0.0.1"; .venv\Scripts\adk.exe web --port 8080 src
```

**Alternativa a ADK Web: interfaz de Seguros Horizonte** (`http://127.0.0.1:8090`)
```powershell
.venv\Scripts\python.exe ui\server.py
```
`ui/server.py` sirve `ui/index.html` y, en el mismo origen, la API REST de ADK con el Orquestador. Muestra a qué agente se deriva cada consulta, las herramientas que ejecuta, los botones de aprobar/rechazar cuando AsegurIA pide revisión humana, el historial de conversaciones y el estado de los servicios (puertos 8001–8003, 8010 y 8011).

Como alternativa a ADK Web, el Orquestador se puede publicar también como servidor A2A en el puerto 8000:
```powershell
.venv\Scripts\python.exe src\orquestador\orquestador.py
```

| Agente | Puerto | Agent card |
|---|---|---|
| Orquestador | 8000 | `http://127.0.0.1:8000/.well-known/agent-card.json` |
| Perito | 8001 | `http://127.0.0.1:8001/.well-known/agent-card.json` |
| AsegurIA | 8002 | `http://127.0.0.1:8002/.well-known/agent-card.json` |
| Riesgo | 8003 | `http://127.0.0.1:8003/.well-known/agent-card.json` |

> [!NOTE]
> El grafo de AsegurIA no cambia: el adaptador `src/aseguria/aseguria.py` solo recibe el mensaje por A2A, invoca `graph.invoke` usando el `session.id` como `thread_id` y devuelve el último mensaje. Si el grafo se pausa en `intervencion_humana`, responde con `aprobar` o `rechazar` seguido de un comentario para reanudarlo.

### 6 bis. Ejecutar todo con contenedores (Podman / Docker Compose)
Alternativa a los pasos 3–6: una sola imagen para todos los servicios, que comparten red como en un pod, por lo que las URLs `127.0.0.1:<puerto>` del código siguen siendo válidas. Se publican la interfaz de Seguros Horizonte en `http://localhost:8090` y ADK Web (depuración) en `http://localhost:8080`.

Requisitos: `.env` relleno a partir de `.env.example` (formato `CLAVE=valor`, sin `export`) y, si hay proxy corporativo, sus certificados `.crt` (PEM) en `certs/`.

```powershell
podman compose build
podman compose run --rm ingest     # solo la primera vez: crea el índice ChromaDB en el volumen "chroma"
podman compose up -d               # MCP (8010, 8011), Perito, AsegurIA, Riesgo, ADK Web e interfaz
podman compose ps                  # todos deben aparecer como "healthy"
podman compose run --rm chat       # opcional: chatbot de consola
podman compose down                # parar (añade -v para borrar los volúmenes chroma y estado)
```

Los JSON de `data/db` se montan desde el host; `checkpoints.db`, las sesiones y los artefactos de ADK Web se guardan en el volumen `estado`.

### 7. Ejecutar los tests
```powershell
# Tests del Agente de Riesgo (independientes; no requieren servidores MCP)
.venv\Scripts\python.exe -m pytest tests/test_riesgo_reglas.py tests/test_riesgo_agente.py -v

# Suite completa del proyecto (requiere los servidores MCP del paso 4 levantados)
.venv\Scripts\python.exe -m pytest -v
```

### 8. Inspeccionar las tools con MCP Inspector (opcional)
Requiere **Node.js** (para disponer de `npx`) y tener levantados los servidores MCP del paso 4. El inspector no arranca los servidores: solo se conecta a ellos por URL. En otra terminal:
```powershell
$env:NO_PROXY = "localhost,127.0.0.1"; npx @modelcontextprotocol/inspector
```

Se abrirá el navegador con la URL del inspector (incluye `?MCP_INSPECTOR_TOKEN=...`; no la escribas a mano). Después:
1. Pulsa **Add Servers** y añade un servidor con **Transport** `streamable-http` y la **URL** de la tabla anterior (`http://127.0.0.1:8010/mcp` o `http://127.0.0.1:8011/mcp`).
2. Activa el interruptor de la tarjeta para conectar y consulta la pestaña **Tools**.

El inspector solo mantiene una conexión activa a la vez; para cambiar de servidor, desactiva uno y activa el otro. Esto no afecta a los agentes, que se conectan a ambos simultáneamente.

> [!TIP]
> Si aparece `PORT IS IN USE` o `Unauthorized` al añadir un servidor, hay un inspector antiguo abierto. Ciérralo y vuelve a lanzar el comando:
> ```powershell
> Get-NetTCPConnection -State Listen -LocalPort 6274,6277 -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
> ```

### 9. Ejecutar solo el Agente de Riesgo en Web (modo independiente)
Además de usarlo a través del **Orquestador** (paso 6), puedes abrir el **Agente de Riesgo** (`src/riesgo/`) directamente en ADK Web sin levantar los servidores MCP ni los demás agentes:

1. **Arranca ADK Web** en una terminal desde la raíz del proyecto:
   ```powershell
   $env:NO_PROXY = "localhost,127.0.0.1"; .venv\Scripts\adk.exe web --port 8080 src
   ```
2. **Ábrelo en el navegador:**
   - Entra en `http://127.0.0.1:8080`.
   - En el desplegable **Select an agent** (arriba a la izquierda), selecciona **`riesgo`**.
3. **Prueba consultas en el chat** (ejemplos de las 7 historias de usuario):
   - `¿Es sospechoso el siniestro S-9004?` *(SÍ, 90 puntos: R1 + R2 + R3)*
   - `¿Es sospechoso el S-9102?` *(NO, 0 puntos)*
   - `¿El S-9201 es sospechoso?` *(NO, 30 puntos: R2)*
   - `¿Es sospechoso el S-9302?` *(SÍ, 50 puntos: R2 + R3)*
   - `¿Es sospechoso el S-5003?` *(Histórico — NO, 30 puntos: R2)*
   - `¿Es sospechoso el S-2026-0001?` *(Siniestro nuevo abierto en AsegurIA — NO, 0 puntos)*
   - `¿Es sospechoso el S-0000?` *(No existe)*
   - `¿Este siniestro es fraude?` y en el siguiente mensaje `S-9004` *(Pide el número y evalúa)*
   - `¿Qué tiempo hará mañana?` *(Rechazo fuera de dominio)*

**Alternativa — exponer como servidor A2A en el puerto `8003`:**
```powershell
.venv\Scripts\python.exe src\riesgo\riesgo.py
```
Agent card disponible en `http://127.0.0.1:8003/.well-known/agent-card.json`.

---

## Desarrollo paso a paso

Durante el desarrollo he seguido los 10 pasos del caso de uso, resolviendo cada pieza de forma incremental:

### Paso 1 — Estado inicial y grafo mínimo
Creación del esquema de estado `AgentState` en `src/state.py` y un primer grafo mínimo compilable en `src/graph.py` para validar el flujo básico sin complicaciones.

### Paso 2 — Tools de consulta de negocio (`consultar_poliza` y `consultar_siniestro`)
Implementación de ambas tools en `src/tools/tools.py` apoyadas en **funciones auxiliares internas (*helpers*)** (`_cargar_json`, `_buscar` y `_buscar_poliza`) para evitar duplicar código. En lugar de lanzar excepciones cuando el usuario introduce un identificador vacío o inexistente, las tools devuelven **respuestas controladas** (`{"success": False, "message": ...}`).

### Paso 3 — Ingesta RAG en ChromaDB
Implementación de `src/ingest.py` con LangChain (`TextLoader` y `MarkdownHeaderTextSplitter`) para leer los 4 documentos Markdown del dominio, dividirlos por cabeceras (`#`, `##`, `###`) conservando título de documento, artículo y subsección, asignar los metadatos obligatorios (`producto` y `seccion`) y persistir los embeddings (`gemini-embedding-001`) en disco con `chromadb.PersistentClient` (`chroma_db/`).

### Paso 4 — Tool de consulta de documentación (`consulta_documentacion`)
Creación de la tool RAG en `src/tools/tools.py`, que realiza una **búsqueda semántica directa sobre ChromaDB** recuperando los **3 chunks más relevantes** (`k=3`), con filtro opcional por producto (`auto`, `hogar` o `salud`) y devolviendo cada fragmento con su documento y sección de origen. Su docstring indica al LLM cuándo usarla, cuándo no y cómo resumir la consulta.

### Paso 5 — Nodo Router (agente ReAct)
Creación de `src/nodes/router.py` con el `SYSTEM_PROMPT` y salida estructurada (`ToolStrategy(Clasificacion)`) para determinar si la consulta está `dentro_dominio` o `fuera_dominio` y a qué `product_type` pertenece (`auto`, `hogar`, `salud` o `ninguno`). La invocación del agente ReAct y la conexión con las tools se delegan en el cliente MCP (`src/mcp_client/mcp_client.py`). Los resultados de las tools se copian directamente al estado (`tool_results`) sin pasar por el LLM, y si se ejecutó alguna tool se fuerza `dentro_dominio` como red de seguridad.

### Paso 6 — Apertura de siniestro (`abrir_siniestro`)
Implementación de la tool `abrir_siniestro` reutilizando `_buscar_poliza`. Recibe `numero_poliza`, `descripcion`, `fecha` (`AAAA-MM-DD`) e `importe_estimado` (todos opcionales para que el LLM nunca los invente). Las validaciones se hacen en código: primero comprueba si faltan datos (`missing_fields`); si están todos, valida póliza vigente, fecha válida no futura e importe mayor que 0 acumulando los errores. Si todo es correcto, genera un borrador en estado `pendiente_revision` (`claim_data`) sin confirmarlo definitivamente hasta pasar las reglas de negocio.

Cuando el borrador supera las reglas de negocio (directamente si no requiere revisión, o tras la aprobación del agente humano), el grafo llama a `registrar_siniestro`, que lo guarda en `data/db/siniestros_nuevos.json` con un número correlativo `S-AAAA-NNNN` y estado `abierto` (sin duplicar siniestros idénticos). Los siniestros rechazados por el agente humano no se guardan. A partir de ahí, `consultar_siniestro` los encuentra igual que los del histórico y el Perito puede asignarles un perito con `asignar_perito(numero_siniestro, dia)`, que crea la peritación en `peritacion.json` en estado `pendiente_visita` (si ya hay una peritación en curso, no asigna otra).

### Paso 7 — Reglas de negocio y Human-in-the-loop
Implementación en `src/nodes/guardrails.py` de dos nodos:
- **`reglas_negocio`**: evalúa si el caso requiere revisión humana cuando se cumple alguna de las 3 reglas: **importe estimado superior a 3.000 €**, **queja formal o petición de hablar con una persona** (mediante los helpers `_es_queja_o_peticion_humano` y `_extraer_texto_ultimo_mensaje`), o **consulta RAG sin resultados**.
- **`intervencion_humana`**: pausa la ejecución del grafo con `interrupt(...)` de LangGraph mostrando el contexto al agente humano, y reanuda el flujo cuando recibe su decisión (`Command(resume=...)`).

### Paso 8 — Respuesta final, guardrails de salida y chatbot
Implementación en `src/nodes/respuesta.py` de dos nodos finales:
- **`respuesta`**: unifica todo el contexto acumulado del turno (`tool_results`, `claim_data`, `missing_fields`, `error`, `human_decision`) para redactar una respuesta coherente al cliente citando las fuentes cuando se usó RAG (o devolviendo un mensaje fijo controlado en `fuera_dominio` sin llamar al LLM). Separa las reglas de negocio comunes (`REGLAS_BASE`) del formato de salida configurable mediante `config["configurable"]["prompt_version"]` o `PROMPT_VERSION`: **Variante A** (por defecto, estructura fija en *Resumen*, *Detalle* y *Siguiente paso*) y **Variante B** (respuesta breve y natural en texto corrido, sin apartados).
- **`guardrails_salida`**: revisa la respuesta generada antes de entregarla para garantizar el mensaje controlado fuera de dominio, añadir la cita de fuente si el LLM la omitiera tras un RAG y bloquear referencias `P-xxxx`/`S-xxxx` no verificadas.

Además, se creó `src/chat.py`, un bucle interactivo por consola que permite conversar con AsegurIA de forma continua, manteniendo la sesión y gestionando las pausas de revisión humana (`interrupt` / `Command(resume=...)`) hasta que el usuario escribe `salir`.

### Paso 9 — Memoria conversacional persistente
Integración de `SqliteSaver` (`langgraph-checkpoint-sqlite`) en `src/graph.py` guardando los checkpoints en `checkpoints.db` por `thread_id`. Así el agente recuerda turnos anteriores (incluso tras reiniciar el proceso) y permite completar una apertura de siniestro repartida en varios mensajes sin volver a pedir datos ya aportados.

### Paso 10 — Validación end-to-end
Creación de `tests/test_casos_uso.py` con pruebas automatizadas para las **7 historias de usuario** completas, junto con `tests/test_tools.py` para las pruebas unitarias de las tools.

---

## Arquitectura MCP (cliente y servidor desacoplados)

Las tools del asistente están desacopladas del grafo de LangGraph mediante **Model Context Protocol (MCP)**:

- **Definición de tools (`src/tools/tools.py`)**: funciones Python puras (sin acoplamiento a LangChain), lo que permite probarlas directamente en `tests/test_tools.py` y registrarlas de forma limpia en el servidor MCP.
- **Servidores MCP (`src/mcp_server/mcp_server.py`)**: dos servidores **FastMCP** expuestos por transporte HTTP (*streamable HTTP*), uno por proceso: `"AsegurIA tools"` en el puerto 8010 (`consulta_documentacion`, `consultar_poliza`, `consultar_siniestro`, `abrir_siniestro`) y `"Perito tools"` en el puerto 8011 (`asignar_perito`, `analizar_fotos`, `valorar_dano`, `emitir_informe`, `consultar_peritacion`). Se elige cuál levantar con el argumento `perito`.
- **Cliente MCP (`src/mcp_client/mcp_client.py`)**: encapsula `MultiServerMCPClient` (`langchain-mcp-adapters`), gestiona la conexión por HTTP y la caché de las tools de cada servidor (`_get_tools_mcp` para AsegurIA y `_get_tools_perito` para el Perito), instancia el agente ReAct por turno con `checkpointer=False` (para no heredar el `SqliteSaver` síncrono del grafo principal), normaliza las respuestas MCP en `extraer_resultado_tool` (incluyendo `structured_content` de FastMCP) y ofrece la fachada síncrona `invocar_agente_mcp` consumida por `src/nodes/router.py`.

---

## Agente de Riesgo y especificaciones OpenSpec

El **Agente de Riesgo** (`src/riesgo/`) se ha diseñado siguiendo el flujo *spec-driven* de **OpenSpec** (propuesta, especificaciones, diseño y tareas validadas antes de escribir código) y se integra en el **Orquestador** por A2A (`:8003`) sin alterar la lógica interna de AsegurIA ni del Perito.

### Reglas deterministas en código (`src/riesgo/reglas.py`)
La decisión la toman exclusivamente constantes y lógica fija en Python (`REGLAS` y `UMBRAL = 50`) a través de la tool única `evaluar_riesgo(numero_siniestro)`, evaluando únicamente siniestros previos de la misma póliza y consultando en modo solo lectura las tres fuentes de datos (`data/db/siniestros_riesgo.json`, `data/db/siniestros_historico.json` y `data/db/siniestros_nuevos.json`). El LLM solo interpreta la consulta y redacta la explicación (hablando siempre de *posible fraude* y *revisión manual*, nunca de fraude confirmado).

| Regla | Condición | Puntos |
|---|---|:---:|
| **R1 — Frecuencia** | 3 o más siniestros de la misma póliza en los 365 días anteriores | 40 |
| **R2 — Importe alto** | El importe declarado supera 3.000 € | 30 |
| **R3 — Repetición** | Otro siniestro del mismo tipo en la misma póliza en los 180 días anteriores | 20 |

*(Sospechoso = **SÍ** con **50 puntos o más**).*

### Ubicación de artefactos y CLI de OpenSpec

| Ruta | Contenido |
|---|---|
| `openspec/config.yaml` | Contexto y reglas de validación de artefactos del proyecto |
| `openspec/changes/add-agente-riesgo/` | Change con `proposal.md`, `design.md`, `tasks.md` y deltas en `specs/` (`evaluacion-riesgo` y `atencion-consultas`) |
| `openspec/changes/archive/` | Histórico de changes archivados tras completar `openspec archive` |
| `openspec/specs/` | Especificaciones principales consolidadas del proyecto (`evaluacion-riesgo` y `atencion-consultas` tras archivar) |

> [!TIP]
> Si utilizas `fnm` para gestionar Node.js en Windows y PowerShell no reconoce el comando `openspec`, inicializa `fnm` en la sesión (o añádelo a tu perfil `$PROFILE`):
> ```powershell
> fnm env --use-on-cd --shell powershell | Out-String | Invoke-Expression
> openspec status --change "add-agente-riesgo"
> openspec validate --all --strict
> ```

---

## Evaluación y observabilidad (Langfuse)

El grafo de **AsegurIA** (`src/graph.py`) está instrumentado con el `CallbackHandler` de `langfuse.langchain`, enviando trazas completas de cada invocación (nodos de LangGraph, llamadas a Gemini con tokens y coste, retriever RAG y tool calls MCP) y agrupando los turnos de una misma conversación usando `thread_id` como `langfuse_session_id`.

### Variables de entorno necesarias

Configura las credenciales de tu proyecto en **Langfuse Cloud (región EU)** dentro de `.env` (sin subirlas al repositorio; la plantilla sin claves está en `.env.example`):

| Variable | Descripción | Ejemplo |
|---|---|---|
| `GEMINI_API_KEY` | Clave de API de Google Gemini (agente y juez LLM) | `AIza...` |
| `LANGFUSE_PUBLIC_KEY` | Clave pública del proyecto en Langfuse | `pk-lf-...` |
| `LANGFUSE_SECRET_KEY` | Clave privada del proyecto en Langfuse | `sk-lf-...` |
| `LANGFUSE_BASE_URL` | Endpoint de Langfuse Cloud (EU) | `https://cloud.langfuse.com` |

Comprobación rápida de conexión antes de ejecutar:
```powershell
.venv\Scripts\python.exe -c "import truststore; truststore.inject_into_ssl(); from dotenv import load_dotenv; load_dotenv(); from langfuse import get_client; print(get_client().auth_check())"
```

### Cómo subir el dataset y lanzar el experimento A/B

1. **Subir el golden set** (`evals/golden_set_aseguria.json`, 12 casos: 5 de coberturas RAG, 3 de consulta MCP, 2 de apertura de siniestros y 2 negativos/guardrail) al dataset `aseguria-golden` en Langfuse:
   ```powershell
   .venv\Scripts\python.exe evals\subir_dataset.py
   ```
2. **Levantar el servidor MCP de AsegurIA** en una terminal:
   ```powershell
   .venv\Scripts\python.exe src\mcp_server\mcp_server.py
   ```
3. **Ejecutar el experimento A/B** en otra terminal (se ejecuta con `max_concurrency=1` y pausa entre casos para respetar la cuota gratuita de Gemini de 15 peticiones/minuto):
   ```powershell
   # Ejecutar ambas variantes (A y B)
   .venv\Scripts\python.exe evals\experimento_ab.py

   # O lanzar una única variante
   .venv\Scripts\python.exe evals\experimento_ab.py A
   .venv\Scripts\python.exe evals\experimento_ab.py B
   ```

### Resultados del experimento A/B

En `src/nodes/respuesta.py` se mantienen intactas las 7 reglas de negocio (`REGLAS_BASE`) y solo se varía el formato de salida, seleccionable por `config["configurable"]["prompt_version"]` (o la variable `PROMPT_VERSION`, por defecto `"A"`):
- **Variante A**: formato fijo estructurado en **Resumen**, **Detalle** y **Siguiente paso**.
- **Variante B**: respuesta breve y natural en texto corrido, sin apartados.

La evaluación combina tres capas complementarias: un **evaluador determinista** en código (`tool_esperada` + `requires_human`), un **juez LLM** con Gemini (`temperature=0`, salida estructurada frente a `expected_output`) y **revisión humana** en Langfuse sobre casos marcados como fallo por el juez para distinguir fallos reales del agente de falsos negativos del juez.

| Variante | Evaluador determinista (`tool` + `requires_human`) | Evaluador LLM-as-judge (`llm_juez`) | Casos correctos (ambos) | Latencia media | Coste total (12 casos) |
|---|:---:|:---:|:---:|:---:|:---:|
| **Variante A** *(elegida)* | **1.00** (12/12) | **0.83** (10/12) | **83.3 %** | 17.26 s | $0.0293 |
| **Variante B** *(baseline)* | **1.00** (12/12) | **0.58** (7/12) | **58.3 %** | **12.45 s** | **$0.0147** |

> [!IMPORTANT]
> **Variante elegida: Variante A.** Aunque la Variante B reduce la latencia (~28 %) y el coste (~50 %) al generar respuestas más cortas, la Variante A mantiene el 100 % en el evaluador determinista y logra **+25 puntos porcentuales** en el juez LLM (3 mejoras y 0 regresiones), evitando omitir condiciones, franquicias o siguientes pasos críticos en seguros por un coste adicional mínimo (~$0.0012 por consulta). Por ello queda configurada como variante por defecto en `src/nodes/respuesta.py`.

### Capturas en Langfuse

#### 1. Traza completa (nodos del grafo, generations con tokens/coste y tool calls MCP)
![Traza completa de AsegurIA en Langfuse](data/capturas/Captura%20de%20pantalla%202026-12-17%20122023.png)

#### 2. Sesión conversacional agrupada (`thread_id` como `session_id`)
![Sesión chat-consola-1 con múltiples trazas agrupadas](data/capturas/Captura%20de%20pantalla%202026-12-17%20122247.png)

#### 3. Dataset `aseguria-golden` (12 casos con input, expected output y metadatos)
![Dataset aseguria-golden en Langfuse](data/capturas/Captura%20de%20pantalla%202026-12-17%20122326.png)

#### 4. Comparación del experimento A/B (`Variante A` vs `Variante B`)
![Comparación Variante A vs Variante B en Langfuse](data/capturas/Captura%20de%20pantalla%202026-12-17%20122705.png)

#### 5. Resumen de ejecuciones (latencia media, coste total y tasa determinista)
![Resumen de ejecuciones del experimento A/B en Langfuse](data/capturas/Captura%20de%20pantalla%202026-12-17%20123807.png)

### Siguientes pasos (fuera de alcance)
- Instrumentar con tracing los agentes ADK (**Orquestador**, **Perito** y **Riesgo**) usando `GoogleADKInstrumentor` de OpenInference.
- Activar evaluación online sobre trazas reales en producción.
- Configurar un panel de alertas de coste, latencia y calidad en Langfuse.
- Integrar un guardrail en CI (GitHub Actions) que bloquee cambios si cae la puntuación sobre `aseguria-golden`.
