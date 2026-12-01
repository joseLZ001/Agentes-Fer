# ENTREGABLE HT09: Integración de Agentes con Fuentes de Datos Externas (Supabase PostgreSQL + Vercel)

**Proyecto:** Asistente Empresarial Ferreyros (`fer-agentes`)  
**Agentes en Microsoft Foundry:** `Fer-Catalogo` (`agente1`, con búsqueda de archivos + `FunctionTool`) y `Fer-Desarrollo` (`agente2`, intacto con su documentación técnica)  
**Base de Datos:** PostgreSQL en Supabase (`Agentes-Fer`) vía Transaction Pooler (puerto `6543`, `sslmode=require`)  
**Plataforma de Despliegue:** Vercel (`@vercel/python` + `@vercel/static`)

---

## 1. Problemática Empresarial y Justificación Técnica

### Por qué un catálogo PDF estático no es suficiente
En la versión inicial (HT08), `Fer-Catalogo` únicamente consultaba un archivo vectorial (`file_search` sobre `vs_huDmRUNPtwW1prCYnr2Pd7xS`), útil para describir especificaciones generales y aplicaciones de maquinaria Caterpillar. Sin embargo, en un entorno comercial real:
- El **stock disponible** cambia minuto a minuto por ventas, alquileres o traslados entre sucursales (Lima, Arequipa, Trujillo, Cajamarca, Cusco).
- Los **precios referenciales**, **modalidades comerciales** (`Venta`, `Alquiler`, `Venta / Alquiler`), **estados** (`Disponible`, `En tránsito`, `Agotado`) y **tiempos de entrega** requieren lectura directa de una base de datos transaccional.
- Reindexar un PDF o modificar el *System Prompt* cada vez que cambia una unidad en inventario es inviable operativa y técnicamente.

### Justificación de la arquitectura elegida
Se implementó **Function Calling (`FunctionTool`) sobre la Responses API de Microsoft Foundry (`azure-ai-projects` `2.11.0`)** conectado a **Supabase PostgreSQL Serverless**, frente a otras alternativas:
- **Vs. RAG / Vector Store periódico:** El índice vectorial tiene latencia de reindexación y no garantiza precisión numérica exacta por sucursal/precio; SQL sobre `vw_stock_disponible` responde con exactitud en milisegundos.
- **Vs. OpenAPI Tool directo desde Foundry hacia localhost:** El agente en la nube no puede alcanzar servidores locales sin exponer un túnel público; al ejecutar la función desde el backend en **Vercel** usando credenciales seguras (`DATABASE_URL` en variables de entorno), el flujo funciona tanto en local como en producción Serverless sin exponer la base de datos ni credenciales en el frontend.
- Además, se generó la especificación equivalente en [`docs/openapi_inventario_ferreyros.json`](docs/openapi_inventario_ferreyros.json) y la ruta de solo lectura `GET /api/inventario` por si se desea registrar también como herramienta OpenAPI en el portal de Microsoft Foundry.

---

## 2. Diagrama de Arquitectura

```mermaid
flowchart LR
    U["Usuario / Navegador"] -->|"HTTPS · HTML/JS (sin credenciales)"| FE["Frontend Estático (Vercel CDN)"]
    FE -->|"POST /api/chat (agent, message, previous_response_id)"| BE["Backend FastAPI (Vercel Python Serverless)"]
    BE -->|"Responses API + previous_response_id"| MF["Microsoft Foundry: Fer-Catalogo v6"]
    MF -->|"file_search"| VS["Vector Store Catálogo PDF"]
    MF -->|"function_call: consultar_inventario_ferreyros(args)"| BE
    BE -->|"SELECT parametrizado (%s) · SSL (puerto 6543)"| SB[("Supabase PostgreSQL: vw_stock_disponible")]
    SB -->|"Filas reales / sin_resultados / error_conexion"| BE
    BE -->|"function_call_output (JSON)"| MF
    MF -->|"Respuesta final en lenguaje natural + response.id"| BE
    BE -->|"JSON: reply, previous_response_id, used_tools"| FE
```

> `Fer-Desarrollo` (`agente2`) permanece completamente aislado: no tiene acceso a `consultar_inventario_ferreyros` y conserva su propio historial y `previous_response_id` independientes.

---

## 3. Base de Datos Implementada (`Supabase: Agentes-Fer`)

El script completo de estructura y carga inicial se documentó en [`database/schema_y_seed.sql`](database/schema_y_seed.sql):

1. **Tabla `sucursales` (5 sedes):**
   - `id_sucursal`, `nombre`, `ciudad` (`Lima`, `Arequipa`, `Trujillo`, `Cajamarca`, `Cusco`), `region`, `direccion`, `telefono_contacto`.
2. **Tabla `inventario_maquinaria` (40 registros iniciales):**
   - `id_inventario`, `modelo_cat`, `tipo_equipo`, `sector` (`Minería`, `Construcción`, `Agrícola`, `Energía`, `Marino`), `id_sucursal` (FK), `unidades_disponibles`, `modalidad_comercial`, `precio_referencial_usd`, `tiempo_entrega_dias`, `estado_stock`, `ultima_actualizacion`.
3. **Trigger `trg_inventario_fecha` + función `fn_actualizar_fecha()`:**
   - Se dispara `BEFORE UPDATE` sobre `inventario_maquinaria` para actualizar automáticamente `ultima_actualizacion := now()`.
4. **Vista de solo lectura `vw_stock_disponible`:**
   - Consolida `inventario_maquinaria` + `sucursales` y calcula `hay_stock` (`unidades_disponibles > 0`), exponiendo exactamente las 15 columnas consultadas por el backend:
     `id_inventario`, `modelo_cat`, `tipo_equipo`, `sector`, `sucursal`, `ciudad`, `region`, `telefono_contacto`, `unidades_disponibles`, `hay_stock`, `estado_stock`, `modalidad_comercial`, `precio_referencial_usd`, `tiempo_entrega_dias`, `ultima_actualizacion`.

---

## 4. Seguridad y Tolerancia a Fallos

1. **Cero credenciales en cliente y protección de `.env`:**
   - `FOUNDRY_PROJECT_ENDPOINT`, `DATABASE_URL` y las credenciales de Entra ID existen únicamente en variables de entorno del servidor (`os.environ`).
   - `.env`, `.env.local` y `.env.*.local` fueron añadidos a [`.gitignore`](.gitignore) y se creó [`.env.example`](.env.example) como plantilla segura.
2. **Consultas 100% parametrizadas (`db_inventario.py`):**
   - Todos los filtros dinámicos (`modelo`, `ciudad`, `sector`, `modalidad`) usan placeholders `%s` con `ILIKE %s` en `psycopg2`; no existe ninguna concatenación de valores de usuario en el SQL.
3. **Principio de mínimo privilegio (solo lectura):**
   - La función `consultar_inventario_ferreyros` y el endpoint `GET /api/inventario` ejecutan únicamente `SELECT` contra la vista `vw_stock_disponible`. No se expone `INSERT`, `UPDATE` ni `DELETE`.
   - Conexión SSL obligatoria (`sslmode=require`) usando el **Transaction Pooler de Supabase (puerto `6543`)** y cierre garantizado de cursor y conexión en bloque `finally` para evitar fugas de conexiones en Vercel Serverless.
4. **Cero alucinaciones ante fallos o búsquedas vacías:**
   - Si falla la conexión o hay timeout (`psycopg2.Error` / `Exception`), `consultar_inventario_ferreyros` captura el error y retorna `{"status": "error_conexion", "mensaje": "...", "total_resultados": 0, "resultados": []}`.
   - Si la consulta devuelve `0` filas, retorna `{"status": "sin_resultados", "mensaje": "...", "total_resultados": 0, "resultados": []}`.
   - La versión `Fer-Catalogo:6` en Microsoft Foundry está instruida para informar honestamente la indisponibilidad temporal o la ausencia de resultados sin inventar precios, stock ni tiempos de entrega.

---

## 5. Guía de Despliegue en Vercel y Pruebas (Antes y Después)

### 5.1. Configuración en Vercel
El proyecto ya incluye [`vercel.json`](vercel.json), [`requirements.txt`](requirements.txt) y rutas relativas resueltas con `Path(__file__).resolve().parent` en [`main.py`](main.py).

1. Sube el repositorio a GitHub/GitLab/Bitbucket (verificando que `.env` **no** se incluya gracias a `.gitignore`).
2. Importa el proyecto en **Vercel**.
3. En **Project Settings → Environment Variables**, configura:
   - `FOUNDRY_PROJECT_ENDPOINT`
   - `AGENT_1_NAME=Fer-Catalogo`
   - `AGENT_2_NAME=Fer-Desarrollo`
   - `DATABASE_URL=postgresql://postgres.<ref>:<password>@aws-1-us-east-2.pooler.supabase.com:6543/postgres?sslmode=require`
   - Credenciales de Service Principal para `DefaultAzureCredential()` en entorno Serverless:
     - `AZURE_TENANT_ID`
     - `AZURE_CLIENT_ID`
     - `AZURE_CLIENT_SECRET`
4. Ejecuta **Deploy**. La interfaz quedará disponible en `https://<tu-app>.vercel.app/` y las rutas API en `/api/chat`, `/api/chat/reset` y `/api/inventario`.

### 5.2. Prueba de Actualización en Tiempo Real ("Antes y Después") sobre `Caterpillar 320` en Lima

1. **ANTES del `UPDATE`:**
   - En la app web, selecciona **Fer-Catalogo (Catálogo de maquinaria)** y pregunta:
     `¿Tienen stock disponible de Caterpillar 320 en Lima y cuál es su precio referencial?`
   - **Resultado esperado:** El badge muestra **Inventario en tiempo real · Supabase** y el agente reporta **1 unidad disponible**, estado **Disponible**, precio **USD 238,500.00** en **Ferreyros - Sede Industrial (Lima)**.
2. **Ejecutar `UPDATE` en Supabase SQL Editor:**
   ```sql
   UPDATE inventario_maquinaria
   SET unidades_disponibles = 4,
       precio_referencial_usd = 245000.00
   WHERE id_inventario = 1;
   ```
   *(El trigger `trg_inventario_fecha` actualizará `ultima_actualizacion` automáticamente).*
3. **DESPUÉS del `UPDATE`:**
   - En la misma conversación (o tras pulsar **"Nueva conversación"**), vuelve a preguntar:
     `Vuelve a consultar el stock y precio actual del Caterpillar 320 en Lima.`
   - **Resultado esperado:** Sin reiniciar el servidor ni editar el agente, `Fer-Catalogo` invoca nuevamente `consultar_inventario_ferreyros` y responde con **4 unidades disponibles**, **USD 245,000.00** y la nueva marca de tiempo de `ultima_actualizacion`.
4. **Restaurar valor inicial (opcional tras la evidencia):**
   ```sql
   UPDATE inventario_maquinaria
   SET unidades_disponibles = 1,
       precio_referencial_usd = 238500.00
   WHERE id_inventario = 1;
   ```
