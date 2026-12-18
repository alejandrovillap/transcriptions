# Backlog

Actualizado: 2026-12-18. Plan de fondo: strawman «Reuniones con memoria» (privado):
https://claude.ai/artifact/NRbBAqBNPwE5cVe6112mEU

Estados: **[ ]** pendiente · **[~]** en curso · **[x]** hecho.

## Decisiones tomadas

| Fecha | Decisión |
|---|---|
| 2026-10-21 | Las reuniones van en un **vault privado aparte** (`C:\Users\villa\meetings-vault`) con su propio índice. El KB personal `alejandrovillap/kwnowledgebase` es **público** y nunca recibe minutas. |
| 2026-10-21 | Embeddings **locales** (CPU) para el índice de reuniones: el texto de clientes no sale del equipo. |
| 2026-10-21 | Las llamadas a Claude van por la **CLI `claude -p`** (suscripción), no por API key. |
| 2026-10-21 | Ideas elegidas del strawman: A, B, C, E, F y G. Estacionadas: D, H, I, J y K. |
| 2026-12-18 | **PRIMO es fase cerrada**: borrón y cuenta nueva. No se generan resumen, hechos ni índice de sus grabaciones; la memoria del proyecto empieza con las llamadas desde hoy. |

## Roadmap

### Fase 1 · que la memoria exista (hecha)
- [x] **A** · Cada minuta terminada se archiva como nota del vault, con índices y commit git (`vault.py`, aa038c1).
- [x] **F** · `Glosario.md` por proyecto alimenta el reconocimiento, la versión anotada y la minuta (aa038c1).
- [x] Anotar, Minuta y Preguntar trabajan en la carpeta del proyecto en el vault si no hay otra configurada.

### Fase 2 · un índice, dos usos (hecha)
- [x] Revisado el «conocimiento del proyecto» del autor (2026-12-18): hechos por sesión con etiquetas, resumen y una carpeta de conocimiento que el Beautify lee completa (hasta 120 K caracteres, sin búsqueda). No tiene «preguntar a todas las reuniones». Se adopta lo útil sin su reorganización de proyectos en carpetas.
- [x] **Paso 1 · Resumen y hechos por sesión** (2026-12-18, `insights.py`): pestañas Resumen y Hechos, solos tras la versión final. 1 h de llamada ≈ $0.29 en total.
- [x] **Paso 2 · Índice local** (2026-12-18, `memindex.py`): un registro por hecho y por sección del resumen de cada sesión, con *multilingual-e5-small* en la CPU. Se actualiza solo y cruza idiomas (pregunta en español, hechos en inglés).
- [x] ~~Índice de las notas del vault~~: reemplazado por el índice de hechos y resúmenes, que son más precisos y ya traen persona, hora y etiquetas. El glosario sigue yendo completo en cada prompt.
- [x] **B** (2026-12-18) · La generación directa recibe hasta 30 hechos de reuniones **anteriores** relacionados con la transcripción (se buscan con 12 fragmentos de ella), y los avisos citan reunión y fecha. Antes: los avisos NEW / CONFIRMS / UPDATES buscan en ese índice y citan la reunión y la fecha en «Prior view». Desde 46b5352, Anotar usa por defecto la **generación directa** (sin herramientas): ya no lee el vault por su cuenta y solo recibe el glosario y las 2 minutas más recientes de `docs/`. B tiene que meter en su prompt los fragmentos que devuelva el índice (solo el modo agente sigue usando grep en el vault).
- [x] **E** (2026-12-18) · «Pregúntale a todas tus reuniones»: cada pregunta de Preguntar lleva los 12 registros más parecidos de todo el proyecto, y la respuesta cita la reunión, la fecha y el minuto. Probado: 28 s, sin herramientas.

### Fase 3 · que trabaje por ti (hecha)
- [x] **G** (2026-12-18, `project_state.py`) · `memory/estado.md` por proyecto, con decisiones vigentes, acuerdos abiertos, riesgos, preguntas abiertas, próximos pasos y lo cerrado recientemente.
  - Se actualiza solo cuando quedan listos el resumen y los hechos de una llamada (ajuste `auto_state`), sobre la versión anterior: unos 20 s y $0.04.
  - Se puede editar a mano o rehacer con todas las reuniones.
  - Sale de los resúmenes y hechos, no de la minuta, para que funcione aunque no se haga minuta.
- [x] **C** (2026-12-18) · Briefing antes de la llamada, al instante y sin Claude.
  - Los avisos del vigilante («Llamada detectada», «Grabando») tienen el botón **Briefing**.
  - Muestra el estado (G) en corto, la última reunión y lo que la memoria del proyecto tiene sobre el título de la ventana de la reunión.

### Otras plataformas (siguiente gran bloque)
- [ ] **L · Versión para Mac**, por si cambias a MacBook.
  - El proyecto del autor nació en Mac, así que la base (grabación, Parakeet, Beautify) ya corre ahí.
  - Hay que portar lo propio de esta versión. Ya está separado en módulos (`*_api.py`, `web/*.js`), pero varias piezas usan APIs de Windows y en Mac necesitan su equivalente:
    - el vigilante de llamadas, el ícono de la bandeja y los avisos (`call_watcher.py`);
    - el audio del sistema por WASAPI (`audio_sources.py`);
    - las capturas de la ventana de la reunión (`screenshot_helper.py`, `call_window.py`);
    - la tarea programada.
  - En Mac el audio del sistema requiere un dispositivo virtual (por ejemplo BlackHole) o ScreenCaptureKit.
  - **Riesgo:** dos sistemas que mantener. Conviene un repositorio con las dos plataformas, sin duplicar lo común.
- [ ] **M · Grabar desde el teléfono Android** y que todo quede conectado.
  - Una app sencilla, o una PWA, que grabe la reunión presencial o la llamada en altavoz y suba el audio.
  - El equipo lo transcribe al llegar y lo agrega al proyecto, con resumen, hechos, estado y memoria, igual que una llamada.
  - **Decisión previa: dónde vive "la nube".** Hoy todo es local y el texto no sale de tu equipo. Las opciones son:
    - **OneDrive o Google Drive:** una carpeta "bandeja de entrada" que el equipo vigila. Es lo más simple, pero sube audio de reuniones a la nube.
    - **Tu propio servidor**, accesible por VPN o Tailscale: el audio no sale de tus equipos.
    - **Un servicio en la nube** que también transcriba. Es lo más cómodo y lo más expuesto.
  - Depende también de la decisión del **respaldo del vault** (abajo): conviene resolver ambas con la misma nube.
  - Grabar llamadas de celular desde Android está muy limitado por el sistema. Lo realista es grabar reuniones presenciales o llamadas en altavoz.

### Estacionado
- **D** · Tablero de acuerdos que se actualiza solo.
- **H** · Notas a mano del Boox dentro de la sesión.
- **I** · Diagramas de las capturas a Mermaid.
- **J** · Personas y temas enlazados (grafo).
- **K** · Minutas en el feed RSS para e-ink.

## Open items

### Por validar con una reunión real
- [~] Llamada real de punta a punta. **Validado 2026-10-26** con la reunión de PMI (86 min, iniciada a mano): grabación, versión anotada, minuta (6 decisiones, 14 acuerdos) y nota en el vault sin avisos. **Falta**: que el vigilante detecte la llamada sola (ver «Zoom no detectado» abajo).
- [~] Diarización con varias personas reales. **2026-12-18**: llamada de 1 h con 2 personas separada bien (hablantes por fuente de audio + banco de voces). Falta una reunión de 3 o más. Los umbrales (`MERGE_CENTROID_DIST` 0.45, `MIN_SPEAKER_SEC` 4 s) se calibraron solo con 2 sesiones: una de 3 voces y una de 1.
- [ ] Glosario durante una grabación en vivo con Parakeet (con audio sintético sí funciona).
- [ ] **Nombre automático** de la grabación con el título de la ventana de la reunión (Teams / Zoom / Webex / Meet). Probado solo con títulos de ejemplo.
- [ ] Botón **Briefing** en los avisos del vigilante (*Llamada detectada*, *Grabando*).
- [ ] **Versión anotada con memoria (B)**: necesita una segunda llamada con hechos en el mismo proyecto para ver los avisos que citan reuniones anteriores.
- [ ] **Estado del proyecto automático**: que se actualice solo al terminar los hechos de la siguiente llamada.

### Bugs y riesgos conocidos
- [x] **Zoom no detectado** (2026-10-28): Windows (compilación 26300) dejó de actualizar el registro `ConsentStore\microphone` el 12 oct y movió ese historial a una base de datos que solo lee un administrador, así que el vigilante no veía ninguna llamada. Ahora pregunta al motor de audio (WASAPI, con `pycaw`) qué procesos capturan del micrófono; probado en vivo con una llamada de Zoom. El registro queda como respaldo. **Falta** ver al vigilante detectar sola una llamada nueva.
- [x] **Arranque lento de la grabación** (2026-10-26): en frío tardaba hasta 2–3 min sin avance visible. La comprobación previa ahora corre al arrancar el servidor y queda guardada (0.09 s al pulsar Grabar); los modelos cargan sin consultar Hugging Face si ya están descargados; Silero VAD carga de su copia local; el respaldo de Whisper se carga cuando ya se está escuchando; la interfaz muestra cada paso traducido. En caliente: 24 s del clic a «escuchando». **Falta** medir un arranque en frío (tras reiniciar el equipo).
- [x] **Minuta al detener desde la interfaz** (2026-12-18): el aviso de «Grabación terminada» ofrece «Final + minuta» (botón principal), «Solo versión final» y «Ahora no». La minuta espera en el servidor a que termine la versión final (`minutes/after-final`); si la final falla, avisa y no la escribe.
- [x] **Grabar continúa la sesión seleccionada** (2026-12-18): con una sesión anterior elegida, Grabar pregunta «Nueva sesión» (por defecto, con Enter), «Continuar esa sesión» o «Cancelar». El vigilante siempre crea una sesión nueva.
- [x] **Llamada en el proyecto equivocado** (2026-12-18): Mover una sesión a otro proyecto se lleva también sus voces y conserva los nombres. La grabación automática usa el último proyecto elegido en la interfaz.
- [x] **Respaldo de Whisper lento al empezar** (2026-10-23): una frase espera a Whisper como máximo 20 s (`LANG_FALLBACK_WAIT_SEC`); si aún no cargó, se queda con lo que reconoció Parakeet y se avisa una vez. Sigue pendiente: en CPU, Whisper va unas 2 veces más lento que el tiempo real cuando sí rehace una frase.
- [x] **Claude hereda el entorno** (2026-10-23): `claude_cli.py` quita las variables de la sesión anfitriona cuando corre anidado (`CLAUDECODE=1`). Se probó lanzando el vigilante desde una sesión de Claude Code: Preguntar respondió normal. Nota: el 401 del 19 oct venía sobre todo de la credencial vencida de la CLI; esto es una defensa, y los scripts de arranque «limpio» ya no hacen falta.
- [x] **Login de la CLI aparte** (2026-10-23): un 401 ahora se muestra en español con el remedio («ejecuta claude auth login»), en la interfaz y en los avisos del vigilante. La causa no tiene arreglo en código: la sesión de escritorio no renueva la de `claude`.
- [ ] **Eco sin audífonos** · aceptado: el micrófono capta las bocinas y se mezcla con el audio del sistema. No hay cancelación de eco; solo está documentado.
- [x] **Minuta que se sale de la plantilla** (2026-10-23): si el archivado no reconoce decisiones, acuerdos o título, o no encuentra asistentes, decisiones ni acuerdos, lo avisa en el manifest de la minuta (`vault_warning`), en el frontmatter (`parse_warning`) y al inicio de la nota.
- [ ] **Interjecciones cortas** · aceptado: el suavizado de turnos reasigna turnos de 1–2 palabras («Sí, claro») entre dos turnos de la misma persona. Revisarlo si molesta en reuniones reales.
- [x] **Corte forzado del VAD** · no era un bug (2026-10-23): pasados 15 s, el corte suave se dispara en la primera ventana de silencio, así que el corte duro siempre cae en voz y no queda silencio pendiente. Se probó con un caso dirigido.

### Interfaz
- [x] Textos sin traducir (2026-12-18): «1 session», «New project…» / «New session», «Speaking · …», «recording · sent after a … pause», «Transcript saved to …», las fechas de las sesiones («Dec 15» → «15 dic») y el detalle de la lista («3 lines · speakers»).

### Decisiones pendientes
- [ ] **Respaldo del vault**: hoy es un git local sin remoto, y si el disco falla se pierde todo. Opciones: un remoto privado, una copia cifrada o OneDrive (que sube los datos a la nube).
- [x] **Modelo de embeddings** (2026-12-18): `intfloat/multilingual-e5-small` (384 dimensiones, ~470 MB, CPU, transformers + torch ya instalados).

### Limpieza
- [x] Sesión `20261019_171338.diarized` del proyecto `test`, creada por el `rediarize.py` anterior: se conserva tal cual porque contiene la segunda grabación de prueba (decidido 2026-10-23). El `rediarize.py` actual ya no crea sesiones así.
- [x] Borrar el worktree `C:\Users\villa\tnm-asr` y las ramas ya fusionadas `ui/fluent-look`, `fix/asr-quality` y `feat/meetings-vault` (2026-10-23).
- [x] FastAPI actualizado en el `.venv` a 0.162 (2026-10-23); `pip check` sin conflictos y servidor probado.
- [ ] Modelo Canary 1B (~1 GB) en la caché de Hugging Face (`models--istupakov--canary-1b-v2-onnx`), descargado en una prueba del 19 oct y que la app no usa: se puede borrar.
- [ ] Sacar la llamada de Zoom del 28 oct de la sesión de prueba `test/20261026_221807` (ver «Grabar continúa la sesión seleccionada»).

## Historial

| Fecha | Commit | Qué |
|---|---|---|
| 2026-12-18 | (este) | Backlog: versión para Mac (L) y grabación desde Android con nube (M) |
| 2026-12-18 | 11208ec | Interfaz: textos y fechas en español en los menús de proyectos y sesiones |
| 2026-12-18 | fe17925 | Corregir un nombre o término en todo el proyecto (Hayat → Hyatt); las grabaciones toman el nombre de la reunión y se ven con fecha y hora |
| 2026-12-18 | 72bf08c | Estado del proyecto que se actualiza solo y briefing antes de la llamada (fase 3) |
| 2026-12-18 | 7387a22 | Memoria del proyecto: índice local, Preguntar a todas las reuniones, versión anotada con reuniones anteriores (fase 2) |
| 2026-12-18 | 5862b97 | Resumen y hechos de cada sesión (adaptado de *knowledge & facts* del autor) |
| 2026-12-18 | 87333b0 | Grabar pregunta si continuar la sesión elegida; «Final + minuta» al detener desde la interfaz |
| 2026-12-18 | ae852a4 | Pruebas del banco de voces adaptadas a esta versión (30 pasan) |
| 2026-12-18 | 70419ee | Banco de voces (quién es quién) del autor, adaptado; captura autónoma de la pantalla compartida; mover sesión con sus voces |
| 2026-12-16 | 542374b | Llamadas largas: fuga de memoria del detector de voz, recuperación si el grabador cae |
| 2026-11-03 | c599aa1 | Grabación confiable a media llamada: audio primero, vigilante sin cuelgues, menos hablantes falsos |
| 2026-10-30 | 0b71f2f | Hablantes por fuente de audio; renombrar sesiones y moverlas entre proyectos |
| 2026-10-28 | d990dc4 | El vigilante ve Zoom otra vez (WASAPI); arranque de grabación más rápido y visible |
| 2026-10-23 | 46b5352 | Anotar en una sola generación directa (sin agente), pensamiento acotado a 4000 tokens |
| 2026-10-23 | b97dc04 | Descargas (transcripción, versión anotada con capturas incrustadas, minuta); errores de límite de Claude legibles |
| 2026-10-22 | 950c00a | Vigilante: aviso en el monitor del mouse, 2 min para responder, «Grabar esta llamada» y el servidor siempre arriba |
| 2026-10-21 | c858578 | Este backlog |
| 2026-10-21 | aa038c1 | Vault de reuniones: minuta → nota, glosario, `--vocab-correct` con Parakeet, hotwords completos |
| 2026-10-21 | 64768c2 · 043c09c · 07fa51b | Etiqueta «En vivo» traducida · puerto fijo 8766 · vigilante que sobrevive cuelgues |
| 2026-10-19 | 8ae163e | Revisión: salida de `rediarize.py` a subcarpeta, suavizado lineal |
| 2026-10-19 | 6ac9d14 · 7efebd1 | Reconocimiento: cortes forzados, idioma fijo con Parakeet, hablantes razonables |
| 2026-10-19 | 1d59ab4 | Look Fluent 2 / Microsoft 365 |
