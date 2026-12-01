# ENTREGABLE: Implementación del Contexto Conversacional por Agente

**Proyecto:** Asistente Empresarial Ferreyros (`fer-agentes`)  
**Agentes conectados en Microsoft Foundry:** `Fer-Catalogo` (`agente1`) y `Fer-Desarrollo` (`agente2`)  
**Stack detectado:** FastAPI + Uvicorn + `azure-ai-projects` (`2.11.0`) + `openai` (`3.60.0`, Responses API) + HTML/CSS/JavaScript vanilla.

---

## 1. Diagnóstico del Problema

En la implementación original, cada mensaje enviado desde la interfaz web se procesaba como una petición completamente aislada (*stateless*), por tres causas concretas en el código:

1. **Backend sin encadenamiento de respuestas (`main.py`, líneas 25–45 originales):**
   - El esquema `ChatRequest` solo recibía `agent` y `message`, sin ningún campo para identificar un turno previo (`previous_response_id` o `conversation_id`).
   - La llamada al cliente de Microsoft Foundry se ejecutaba como:
     ```python
     client = project.get_openai_client(agent_name=AGENTS[req.agent])
     response = client.responses.create(input=req.message.strip())
     return {"reply": response.output_text or "Sin respuesta"}
     ```
   - Al omitir `previous_response_id` en `client.responses.create(...)` y descartar `response.id` en la respuesta JSON, Microsoft Foundry creaba una ejecución nueva sin historial previo en cada solicitud HTTP.

2. **Frontend sin estado por agente (`static/script.js`, líneas 16–36 originales):**
   - No se almacenaba el historial de mensajes ni ningún identificador de contexto por agente.
   - Al cambiar de agente en el selector `<select id="agent">`, el evento `change` ejecutaba `messages.innerHTML = "";`, borrando la conversación visible sin respaldarla.

3. **Ausencia de reinicio controlado:**
   - No existía un botón ni un flujo de reinicio explícito que limpiara el historial y restableciera el identificador de contexto únicamente para el agente seleccionado.

---

## 2. Mecanismo de Microsoft Foundry Utilizado

Al inspeccionar `pyproject.toml` y el entorno virtual `.venv`, se verificó que el proyecto utiliza:

- **`azure-ai-projects` `2.11.0`** con `AIProjectClient.get_openai_client(agent_name=...)`, el cual devuelve un cliente autenticado del SDK **`openai` `3.60.0`** apuntando al endpoint OpenAI del agente en Microsoft Foundry (`{endpoint}/agents/{agent_name}/endpoint/protocols/openai`).
- **OpenAI Responses API (`client.responses.create(...)`)**: En esta generación de SDK (a diferencia del patrón clásico de `Threads` y `Runs` de `azure-ai-agents`), la continuidad conversacional nativa se gestiona encadenando respuestas mediante el parámetro **`previous_response_id`**.

### Cómo funciona el encadenamiento con `previous_response_id`

1. **Primer turno:** El cliente llama a `client.responses.create(input=mensaje_1)` sin `previous_response_id`. Microsoft Foundry procesa el mensaje con las instrucciones y base de conocimiento propias del agente y devuelve un objeto `Response` con un identificador único `response.id` (por ejemplo, `resp_...`).
2. **Turnos siguientes:** El backend recibe el último `previous_response_id` del agente activo y ejecuta:
   ```python
   client.responses.create(input=mensaje_2, previous_response_id=prev_id)
   ```
   Microsoft Foundry reconstruye automáticamente el historial asociado a esa cadena de respuestas dentro del agente, sin reenviar todo el historial desde el navegador ni alterar el *System Prompt*.
3. **Nuevo identificador por turno:** Cada respuesta genera un nuevo `response.id`, el cual reemplaza al anterior como `previous_response_id` para el siguiente turno.
4. **Reinicio limpio:** Cuando se inicia una nueva conversación, basta con dejar de enviar `previous_response_id` (enviándolo como `null` o usando `reset: true`), de modo que Foundry abre una nueva cadena independiente.

---

## 3. Cambios Realizados Paso a Paso

### 3.1. Modificaciones en el Backend (`main.py`)

1. **Ampliación de modelos Pydantic (`ChatRequest` y `ResetRequest`):**
   - `ChatRequest` ahora acepta `previous_response_id: str | None = None` y `reset: bool = False`.
   - Se añadió `ResetRequest(agent: str, previous_response_id: str | None = None)` para el endpoint de reinicio.

2. **Aislamiento estricto entre agentes (`response_agent_owners`):**
   - Se incorporó el diccionario `response_agent_owners: dict[str, str]` para registrar qué agente (`agente1` o `agente2`) generó cada `response.id`.
   - Si una petición intenta reutilizar un `previous_response_id` que pertenece al otro agente, el backend rechaza la operación con HTTP `400`, garantizando que `Fer-Catalogo` y `Fer-Desarrollo` nunca crucen historiales.

3. **Encadenamiento nativo en `POST /api/chat`:**
   ```python
   prev_id = None if req.reset else (req.previous_response_id.strip() if req.previous_response_id else None)
   ...
   request_kwargs: dict[str, str] = {"input": clean_message}
   if prev_id:
       request_kwargs["previous_response_id"] = prev_id

   response = client.responses.create(**request_kwargs)
   if getattr(response, "id", None):
       response_agent_owners[response.id] = req.agent

   return {
       "reply": response.output_text or "Sin respuesta",
       "previous_response_id": getattr(response, "id", None),
       "agent": req.agent,
   }
   ```

4. **Endpoint de reinicio (`POST /api/chat/reset`):**
   - Valida el agente, elimina el `previous_response_id` correspondiente del registro en memoria y devuelve `{"status": "ok", "agent": req.agent, "previous_response_id": None}`.

### 3.2. Modificaciones en el Frontend (`static/index.html`, `static/script.js`, `static/style.css`)

1. **Botón en la interfaz (`static/index.html` y `static/style.css`):**
   - Se agregó el botón visible `<button type="button" id="new-chat">Nueva conversación</button>` dentro del encabezado junto al selector de agente.
   - Se estilizó la barra `.controls`, el botón `#new-chat` (con estado `:hover` y `:disabled`) y un mensaje indicador cuando el contenedor `.messages` está vacío.

2. **Estado independiente por agente (`static/script.js`):**
   - Se definió una estructura de estado separada por clave de agente (`agente1` y `agente2`):
     ```javascript
     {
       previousResponseId: null,
       messages: [],
       loading: false,
     }
     ```
   - El estado de mensajes y `previousResponseId` de cada agente se persiste en `sessionStorage` (`fer_agentes_conversations_v1`) para sobrevivir recargas accidentales dentro de la misma pestaña sin mezclar sesiones.

3. **Preservación de historial al cambiar de agente:**
   - El evento `change` de `<select id="agent">` ya no borra las conversaciones; ahora ejecuta `renderMessages(agentSelect.value)` para restaurar en pantalla los mensajes del agente seleccionado y mantener su `previousResponseId` intacto.
   - Si el usuario cambia de agente mientras una petición está en curso, la respuesta se guarda en el `targetAgent` que originó la consulta sin contaminar la vista del otro agente.

---

## 4. Funcionamiento del Botón "Nueva conversación"

Al hacer clic en **"Nueva conversación"** (`#new-chat`):

1. Identifica exclusivamente al agente activo (`targetAgent = agentSelect.value`) y captura su `previousResponseId` actual.
2. Restablece `state.previousResponseId = null` y `state.messages = []` únicamente para ese agente, actualizando `sessionStorage`.
3. Vuelve a renderizar el área de mensajes (`renderMessages(targetAgent)`), dejándola limpia en pantalla y devolviendo el foco al campo de texto.
4. Envía una petición `POST /api/chat/reset` con `{ agent: targetAgent, previous_response_id: prevId }` para limpiar también el registro en el servidor.
5. **El otro agente no se ve afectado**: si `Fer-Desarrollo` tenía una conversación activa mientras reinicias `Fer-Catalogo`, su historial y su `previousResponseId` permanecen intactos al volver a seleccionarlo.

---

## 5. Guía de Pruebas Funcionales

### Preparación
1. Asegúrate de tener sesión iniciada en Azure (`az login`) y el servidor corriendo en `http://127.0.0.1:8000`.
2. Abre `http://127.0.0.1:8000` en el navegador.

### Caso 1: Memoria conversacional en `Fer-Catalogo` (`agente1`)
1. Selecciona **Fer-Catalogo (Catálogo de maquinaria)**.
2. Envía: `Estoy evaluando una excavadora Caterpillar para minería, recuerda que mi código de proyecto es MINA-2026.`
3. Verifica la respuesta del agente.
4. Envía en el siguiente turno: `¿Cuál era mi código de proyecto y para qué aplicación te dije que buscaba equipo?`
5. **Resultado esperado:** El agente recuerda `MINA-2026` y que la aplicación es minería (encadenamiento vía `previous_response_id`).

### Caso 2: Sesiones independientes al cambiar a `Fer-Desarrollo` (`agente2`)
1. Cambia el selector a **Fer-Desarrollo (Documentación técnica)**.
2. **Resultado esperado:** El chat aparece vacío para `Fer-Desarrollo` (sin mostrar el historial de `Fer-Catalogo`).
3. Envía: `¿Sabes cuál es mi código de proyecto MINA?`
4. **Resultado esperado:** `Fer-Desarrollo` **no** debe conocer `MINA-2026`, porque tiene su propio contexto aislado.
5. Envía ahora a `Fer-Desarrollo`: `Mi módulo de trabajo se llama API-TELEMETRIA. Recuérdalo.` y luego pregunta: `¿Cómo se llama mi módulo de trabajo?`
6. **Resultado esperado:** `Fer-Desarrollo` responde `API-TELEMETRIA`.

### Caso 3: Persistencia visual y contextual al alternar entre agentes
1. Regresa el selector a **Fer-Catalogo (Catálogo de maquinaria)**.
2. **Resultado esperado:** Se restauran en pantalla todos los mensajes previos con `Fer-Catalogo`.
3. Envía: `Repite nuevamente mi código de proyecto.`
4. **Resultado esperado:** Sigue recordando `MINA-2026`.
5. Cambia de nuevo a **Fer-Desarrollo (Documentación técnica)** y verifica que su historial con `API-TELEMETRIA` sigue intacto.

### Caso 4: Reinicio limpio con el botón "Nueva conversación"
1. Con **Fer-Catalogo** seleccionado, haz clic en el botón **"Nueva conversación"**.
2. **Resultado esperado:** Se limpia únicamente el panel de mensajes de `Fer-Catalogo`.
3. Envía a **Fer-Catalogo**: `¿Recuerdas cuál era mi código de proyecto?`
4. **Resultado esperado:** El agente indica que no cuenta con un código de proyecto previo en esta nueva conversación.
5. Cambia a **Fer-Desarrollo** y pregunta: `¿Cuál era mi módulo de trabajo?`
6. **Resultado esperado:** `Fer-Desarrollo` **sí** sigue recordando `API-TELEMETRIA`, demostrando que el reinicio solo afectó al agente activo.
