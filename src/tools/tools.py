from typing import Annotated, Literal #import para que la llm pueda inferir el tipo de dato de la variable producto en la función consulta_documentacion
import json
import pathlib
import sys

SRC_DIR = pathlib.Path(__file__).resolve().parents[1]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ingest import get_vectorstore
from datetime import date, datetime
from pydantic import Field


DB_DIR = pathlib.Path(__file__).resolve().parents[2] / "data" / "db"
SINIESTROS_HISTORICO = "siniestros_historico.json"
SINIESTROS_NUEVOS = "siniestros_nuevos.json"
PERITACIONES = "peritacion.json"

# Helper para no repetir código: abre un JSON y devuelve la lista
def _cargar_json(nombre_fichero: str) -> list[dict]:
    """Abre un JSON y devuelve la lista de registros (lista vacía si el fichero no existe)"""

    ruta = DB_DIR / nombre_fichero
    if not ruta.exists():
        return []
    with open(ruta, "r", encoding="utf-8") as f:
        return json.load(f)

# Helper para persistir una lista de registros en un JSON
def _guardar_json(nombre_fichero: str, registros: list[dict]) -> None:
    """Guarda la lista de registros en un JSON (escritura atómica con fichero temporal)"""

    ruta = DB_DIR / nombre_fichero
    tmp = ruta.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(registros, f, ensure_ascii=False, indent=2)
    tmp.replace(ruta)

# Helper para generar identificadores correlativos por año (ej. S-2026-0001, PER-2026-0001)
def _siguiente_id(registros: list[dict], campo: str, prefijo: str) -> str:
    base = f"{prefijo}-{date.today().year}-"
    usados = [
        int(r[campo][len(base):])
        for r in registros
        if str(r.get(campo, "")).startswith(base) and r[campo][len(base):].isdigit()
    ]
    return f"{base}{max(usados, default=0) + 1:04d}"

def _todos_los_siniestros() -> list[dict]:
    """Histórico + siniestros nuevos abiertos desde el asistente"""
    return _cargar_json(SINIESTROS_HISTORICO) + _cargar_json(SINIESTROS_NUEVOS)

# Helper genérico de búsqueda
def _buscar(registros: list[dict], campo: str, valor: str) -> dict | None:
    for registro in registros:
        if registro.get(campo) == valor:
            return registro
    return None

def _buscar_poliza(numero_poliza: str) -> dict | None:
    polizas = _cargar_json("polizas_clientes.json")
    return _buscar(polizas, "numero_poliza", numero_poliza.strip().upper())


def consultar_poliza(numero_poliza: str) -> dict:
    """Consulta la información de una póliza por su número."""

    # si viene vacío → respuesta controlada de error
    if not numero_poliza or not numero_poliza.strip():
        return {"success": False, "message": "Número de póliza no proporcionado"}

    poliza = _buscar_poliza(numero_poliza)

    # si no está → respuesta controlada "no encontrada"
    if not poliza:
        return {"success": False, "message": "Póliza no encontrada"}

    # si está → respuesta de éxito con los datos reales
    return {"success": True, "data": poliza}

def consultar_siniestro(numero_siniestro: str) -> dict:
    """Consulta la información de un siniestro por su número (histórico o abierto recientemente)."""
    
    numero_siniestro = (numero_siniestro or "").strip().upper()
    
    if not numero_siniestro:
        return {"success": False, "message": "Número de siniestro no proporcionado"}
    
    siniestro = _buscar(_todos_los_siniestros(), "numero_siniestro", numero_siniestro)
    
    if not siniestro:
        return {"success": False, "message": "Siniestro no encontrado"}

    return {"success": True, "data": siniestro}


# Tool para consultar documentación oficial de Seguros Horizonte (condiciones generales y FAQs) del paso 4. Usa RAG (retrieval-augmented generation) con Chroma y embeddings de Gemini.
def consulta_documentacion(
    query: str, producto: Literal["auto", "hogar", "salud"] | None = None
) -> list[dict]:

    """Busca en la documentación oficial de Seguros Horizonte (condiciones generales y FAQs).

    Úsala para dudas sobre coberturas, exclusiones, carencias, franquicias, plazos o trámites.
    NO la uses para consultar datos de una póliza o de un siniestro concretos
    (para eso usa consultar_poliza o consultar_siniestro).

    Args:
        query: Términos clave con lo esencial de la duda (ej. "rotura de lunas",
            "cirugía estética", "daños por agua"), no la frase literal del cliente.
        producto: Opcional. Limita la búsqueda a "auto", "hogar" o "salud".
            Si se omite (None), busca en toda la documentación (incluidas FAQs).
    """
    vectorstore = get_vectorstore()
    # filtro para limitar la búsqueda a un producto concreto, si se proporciona
    filtro = {"producto": producto} if producto else None
    # realiza la búsqueda de los 3 chunks más relevantes según el query y el filtro
    vectores = vectorstore.similarity_search(query, k=3, filter=filtro)

    resultados = []
    for vector in vectores:
        resultados.append({
            "documento": vector.metadata.get("documento"),
            "fuente": vector.metadata.get("fuente"),
            "producto": vector.metadata.get("producto"),
            "seccion": vector.metadata.get("seccion"),
            "contenido": vector.page_content,
        })

    return resultados

# Tool para abrir un siniestro y que pida al usuario los datos que falten

def abrir_siniestro(
    numero_poliza: Annotated[str | None, Field(description='Número de póliza del cliente (ej. "P-10023").')] = None,
    descripcion: Annotated[str | None, Field(description='Descripción breve del daño o incidente ocurrido (ej. "rotura de tubería", "colisión frontal"). Rellénala siempre que el cliente cuente qué ha pasado.')] = None,
    fecha: Annotated[str | None, Field(description='Fecha exacta del siniestro en formato AAAA-MM-DD (no futura). Solo rellénala si el cliente dio una fecha concreta; NUNCA asumas "hoy".')] = None,
    importe_estimado: Annotated[float | None, Field(description='Importe estimado del daño en euros (mayor que 0).')] = None,
) -> dict:
    """Valida y prepara un borrador de siniestro nuevo (no lo registra definitivamente).

    Llama a esta tool en cuanto el cliente quiera abrir o declarar un siniestro,
    pasando únicamente los datos que el cliente ya haya proporcionado (sin inventar
    ninguno y dejando en None los que falten). Llámala una sola vez por turno; si
    devuelve missing_fields, no vuelvas a llamarla (el nodo de respuesta pedirá los
    datos faltantes al cliente en el siguiente turno).

    Args:
        numero_poliza: Número de póliza del cliente (ej. "P-10023").
        descripcion: Descripción breve de lo ocurrido.
        fecha: Fecha exacta del siniestro en formato AAAA-MM-DD (no futura).
            Solo rellénala si el cliente dio una fecha concreta; NUNCA asumas
            "hoy" ni inventes una fecha si no la dijo (déjala en None).
        importe_estimado: Importe estimado del daño en euros (mayor que 0).
    """
    faltan: list[str] = []
    if not numero_poliza or not numero_poliza.strip():
        faltan.append("numero_poliza")
    if not descripcion or not descripcion.strip():
        faltan.append("descripcion")
    if not fecha or not fecha.strip():
        faltan.append("fecha")
    if importe_estimado is None:
        faltan.append("importe_estimado")

    if faltan:
        return {
            "success": False,
            "missing_fields": faltan,
            "message": f"Faltan datos obligatorios: {', '.join(faltan)}",
        }

    errores: list[str] = []

    poliza = _buscar_poliza(numero_poliza)
    if not poliza:
        errores.append("Póliza no encontrada")
    elif poliza.get("estado") != "vigente":
        errores.append("La póliza no está vigente")

    try:
        fecha_dt = datetime.strptime(fecha.strip(), "%Y-%m-%d").date()
        if fecha_dt > date.today():
            errores.append("La fecha del siniestro no puede ser futura")
    except ValueError:
        errores.append("La fecha debe tener formato AAAA-MM-DD")

    if importe_estimado <= 0:
        errores.append("El importe estimado debe ser mayor que 0")

    if errores:
        return {
            "success": False,
            "errors": errores,
            "message": "; ".join(errores),
        }

    return {
        "success": True,
        "status": "pendiente_revision",
        "data": {
            "numero_poliza": poliza["numero_poliza"],
            "producto": poliza["producto"],
            "descripcion": descripcion.strip(),
            "fecha": fecha.strip(),
            "importe_estimado": float(importe_estimado),
        },
    }

# No es una tool: la llama el grafo cuando el borrador supera las reglas de negocio
def registrar_siniestro(claim_data: dict) -> dict:
    """Guarda definitivamente un siniestro validado en siniestros_nuevos.json.

    Asigna un número correlativo (S-AAAA-NNNN) y lo deja en estado "abierto",
    pendiente de asignar perito. Si ya existe un siniestro idéntico (misma póliza,
    fecha, descripción e importe), lo devuelve sin duplicarlo.
    """
    nuevos = _cargar_json(SINIESTROS_NUEVOS)
    clave = (
        claim_data.get("numero_poliza"),
        claim_data.get("fecha"),
        claim_data.get("descripcion"),
        float(claim_data.get("importe_estimado") or 0),
    )
    for existente in nuevos:
        if (
            existente.get("numero_poliza"),
            existente.get("fecha"),
            existente.get("descripcion"),
            float(existente.get("importe_estimado") or 0),
        ) == clave:
            return existente

    siniestro = {
        "numero_siniestro": _siguiente_id(_todos_los_siniestros(), "numero_siniestro", "S"),
        "numero_poliza": claim_data.get("numero_poliza"),
        "producto": claim_data.get("producto"),
        "fecha": claim_data.get("fecha"),
        "descripcion": claim_data.get("descripcion"),
        "importe_estimado": float(claim_data.get("importe_estimado") or 0),
        "importe_pagado": None,
        "estado": "abierto",
        "fecha_apertura": date.today().isoformat(),
    }
    nuevos.append(siniestro)
    _guardar_json(SINIESTROS_NUEVOS, nuevos)
    return siniestro

def asignar_perito(
    numero_siniestro: Annotated[str | None, Field(description='Número del siniestro al que asignar el perito (ej. "S-5002" o "S-2026-0001").')] = None,
    dia: Annotated[
        Literal["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"] | None,
        Field(description="Opcional. Día de la semana en que el cliente prefiere la visita del perito."),
    ] = None,
) -> dict:
    """Asigna un perito a un siniestro y registra la peritación en estado "pendiente_visita".

    Busca el siniestro (histórico o abierto recientemente), elige un perito de la
    especialidad del producto consultando la agenda y guarda la nueva peritación.
    Si se indica un día, solo se asignan peritos con disponibilidad ese día; si no,
    se elige el perito de la especialidad con más horas disponibles a la semana.
    Si el siniestro ya tiene una peritación en curso, no asigna otra.

    Args:
        numero_siniestro: Número del siniestro (ej. "S-5002" o "S-2026-0001").
        dia: Opcional. Día de la semana preferido para la visita (sin tildes).
    """
    if not numero_siniestro or not numero_siniestro.strip():
        return {"success": False, "message": "Número de siniestro no proporcionado"}

    numero_siniestro = numero_siniestro.strip().upper()
    siniestro = _buscar(_todos_los_siniestros(), "numero_siniestro", numero_siniestro)
    if not siniestro:
        return {"success": False, "message": "Siniestro no encontrado"}

    peritaciones = _cargar_json(PERITACIONES)
    en_curso = [
        p for p in peritaciones
        if p.get("numero_siniestro") == numero_siniestro and p.get("estado") != "informe_emitido"
    ]
    if en_curso:
        return {
            "success": False,
            "message": f"El siniestro ya tiene una peritación en curso ({en_curso[0]['id_peritacion']})",
            "peritacion": en_curso[0],
        }

    # El histórico no guarda el producto: se obtiene de la póliza
    producto = siniestro.get("producto")
    if not producto:
        poliza = _buscar_poliza(siniestro.get("numero_poliza") or "")
        producto = poliza.get("producto") if poliza else None
    if not producto:
        return {"success": False, "message": "No se pudo determinar el producto del siniestro"}

    agendas = _cargar_json("agendas.json")
    candidatos = [p for p in agendas if p.get("especialidad") == producto]
    if not candidatos:
        return {"success": False, "message": f"No hay peritos de {producto} en la agenda"}

    if dia:
        dia = dia.strip().lower()
        candidatos = [p for p in candidatos if p.get("horario", {}).get(dia)]
        if not candidatos:
            return {
                "success": False,
                "message": f"No hay peritos de {producto} disponibles el {dia}",
            }

    # Se prioriza el perito con más horas disponibles a la semana
    perito = max(candidatos, key=_horas_semanales)

    peritacion = {
        "id_peritacion": _siguiente_id(peritaciones, "id_peritacion", "PER"),
        "numero_siniestro": numero_siniestro,
        "id_perito": perito["id_perito"],
        "estado": "pendiente_visita",
        "fecha_asignacion": date.today().isoformat(),
        "fecha_visita": None,
        "fotos": [],
        "danios_observados": None,
        "elementos_danados": [],
        "gravedad": None,
        "importe_valorado": None,
        "informe": None,
        "notas": f"Visita preferente el {dia}" if dia else None,
    }
    peritaciones.append(peritacion)
    _guardar_json(PERITACIONES, peritaciones)

    return {
        "success": True,
        "id_peritacion": peritacion["id_peritacion"],
        "numero_siniestro": numero_siniestro,
        "perito": {
            "id_perito": perito["id_perito"],
            "nombre": perito["nombre"],
            "telefono": perito["telefono"],
            "email": perito["email"],
            "especialidad": perito["especialidad"],
            "horario": {dia: perito["horario"][dia]} if dia else perito["horario"],
        },
    }


def _horas_semanales(perito: dict) -> float:
    """Suma las horas disponibles de un perito a lo largo de la semana."""
    total = 0.0
    for franjas in perito.get("horario", {}).values():
        for franja in franjas:
            inicio, fin = franja.split("-")
            h_ini = datetime.strptime(inicio, "%H:%M")
            h_fin = datetime.strptime(fin, "%H:%M")
            total += (h_fin - h_ini).seconds / 3600
    return total

def analizar_fotos (fotos: list[str]) -> dict:
    """Analiza fotos de un siniestro y devuelve un dict con la evaluación.

    Args:
        fotos: Lista de URLs o paths de las fotos a analizar.
    """
    if not fotos:
        return {"success": False, "message": "No se proporcionaron fotos para analizar"}

    # Simulación de análisis de fotos (en un caso real, se llamaría a un modelo de visión)
    evaluacion = []
    for i, foto in enumerate(fotos):
        evaluacion.append({
            "foto": foto,
            "evaluacion": f"Foto {i+1}: daño visible, requiere revisión",
        })

    return {"success": True, "evaluacion": evaluacion}

def valorar_dano (descripcion: str, fotos: list[str]) -> dict:
    """Valora el daño de un siniestro según la descripción y las fotos.

    Args:
        descripcion: Descripción breve del daño o incidente.
        fotos: Lista de URLs o paths de las fotos a analizar.
    """
    if not descripcion or not descripcion.strip():
        return {"success": False, "message": "Descripción del daño no proporcionada"}
    if not fotos:
        return {"success": False, "message": "No se proporcionaron fotos para valorar el daño"}

    # Simulación de valoración del daño (en un caso real, se llamaría a un modelo de valoración)
    valoracion = {
        "descripcion": descripcion.strip(),
        "importe_estimado": 1500.0,  # Valor estimado simulado
        "comentario": "Valoración preliminar basada en la descripción y las fotos",
    }

    return {"success": True, "valoracion": valoracion}

def emitir_informe( siniestro: dict, valoracion: dict) -> dict:
    """Emite un informe final del siniestro con la valoración del daño.

    Args:
        siniestro: Diccionario con los datos del siniestro.
        valoracion: Diccionario con la valoración del daño.
    """
    if not siniestro or not valoracion:
        return {"success": False, "message": "Datos insuficientes para emitir el informe"}

    informe = {
        "numero_poliza": siniestro.get("numero_poliza"),
        "producto": siniestro.get("producto"),
        "descripcion": valoracion.get("descripcion"),
        "importe_estimado": valoracion.get("importe_estimado"),
        "comentario": valoracion.get("comentario"),
        "fecha_informe": date.today().isoformat(),
    }

    return {"success": True, "informe": informe}

def consultar_peritacion(
    numero_siniestro: Annotated[str | None, Field(description='Número del siniestro (ej. "S-5002").')] = None,
    id_peritacion: Annotated[str | None, Field(description='Identificador de la peritación (ej. "PER-2024-0031").')] = None,
) -> dict:
    """Consulta el estado de la peritación de un siniestro.

    Busca por número de siniestro o por id de peritación (basta con uno de los dos).
    Devuelve el estado, la fecha de visita, los daños observados, la valoración,
    el informe (si ya se emitió) y los datos de contacto del perito asignado.
    Si un siniestro tiene varias peritaciones, devuelve la más reciente.

    Args:
        numero_siniestro: Número del siniestro (ej. "S-5002").
        id_peritacion: Identificador de la peritación (ej. "PER-2024-0031").
    """
    if not (numero_siniestro and numero_siniestro.strip()) and not (
        id_peritacion and id_peritacion.strip()
    ):
        return {
            "success": False,
            "message": "Indica el número de siniestro o el id de la peritación",
        }

    peritaciones = _cargar_json(PERITACIONES)
    if id_peritacion and id_peritacion.strip():
        encontradas = [
            p for p in peritaciones
            if p.get("id_peritacion") == id_peritacion.strip().upper()
        ]
    else:
        encontradas = [
            p for p in peritaciones
            if p.get("numero_siniestro") == numero_siniestro.strip().upper()
        ]

    if not encontradas:
        return {"success": False, "message": "No hay ninguna peritación para ese siniestro"}

    peritacion = dict(max(encontradas, key=lambda p: p.get("fecha_asignacion", "")))

    # Se añaden los datos de contacto del perito desde la agenda
    perito = _buscar(_cargar_json("agendas.json"), "id_perito", peritacion.get("id_perito"))
    if perito:
        peritacion["perito"] = {
            "nombre": perito["nombre"],
            "telefono": perito["telefono"],
            "email": perito["email"],
        }

    return {"success": True, "peritacion": peritacion}