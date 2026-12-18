# Transcripción y minutas de reuniones (Windows)

Graba reuniones y llamadas en **Windows 10/11**, las transcribe en local en **inglés y español**
(también mezclados), toma capturas de pantalla con OCR y genera con Claude una **versión anotada**
y una **minuta formal** con decisiones y acuerdos.

- **Transcripción local**, sin nube: Parakeet o Whisper en tu equipo. El audio no sale de tu máquina.
- **Audio de la llamada**: con audífonos también graba lo que dicen los demás.
- **Detección de llamadas**: un icono junto al reloj pregunta "¿Grabar?" cuando Teams, Zoom, Meet… toman el micrófono.
- **Capturas** con atajo, por área o por ventana, y **escenas automáticas** cuando cambia la pantalla.
- **Hablantes** separados automáticamente (diarización).
- **Versión anotada, minuta y chat** sobre la reunión, con Claude Code.

## Instalación (una vez)

Requisitos: Windows 10/11, Python 3.10+ (probado con 3.13) y unos 5 GB libres (torch CPU y modelos).
Opcional: [ffmpeg](https://www.gyan.dev/ffmpeg/builds/) en el PATH para guardar el audio en MP3
(sin él se guarda en WAV), y [Claude Code](https://claude.com/claude-code) (`claude`) con sesión
iniciada para la versión anotada, la minuta y el chat.

```bat
setup.bat
```

Crea `.venv\` e instala todo (torch en versión CPU). La primera grabación descarga los modelos:
Parakeet (~640 MB), Silero VAD y EasyOCR; Whisper (~1.6 GB) solo si lo eliges.

## Uso

**Interfaz web** (recomendado):

```bat
webui.bat
```

Abre **http://127.0.0.1:8766** (guárdalo en favoritos). Solo si ese puerto estuviera ocupado usa el
siguiente libre; la dirección real siempre está en `.webui\server.json` y en la consola. En PowerShell, desde la carpeta, escribe `.\webui.bat`.
Elige el idioma, el área de captura (pantalla completa, un área o una ventana; la ventana se
captura aunque esté tapada por otras) y pulsa **Grabar**. El resto de ajustes está en **▸ Opciones**.
La interfaz está en español; el botón **ES** junto al tema la cambia a inglés.

**Consola**:

```bat
record.bat miproyecto                     :: auto (inglés/español), 180 min máx.
record.bat miproyecto 60 --lang es        :: solo español, se detiene a los 60 min
record.bat miproyecto --speakers 2        :: con diarización (2 hablantes)
record.bat miproyecto --save-audio --system-audio
```

Durante la grabación:
- `Ctrl+Shift+S`: captura de pantalla (con OCR)
- `Ctrl+Shift+W`: captura el texto seleccionado (simula Ctrl+C y lee el portapapeles)
- `Ctrl+C`: detener (en consola)

Los atajos son globales: mientras graba, `Ctrl+Shift+S` / `Ctrl+Shift+W` no llegan a otras apps
(por ejemplo, Ctrl+Shift+W ya no cierra la ventana del navegador). Si otra app ya los tiene
registrados, se indica en el log.

## Grabación automática de llamadas

`callwatch.bat` deja un **icono junto al reloj** que vigila el micrófono. Cuando Teams, Zoom,
Webex, Slack, Meet en el navegador u otra app de llamadas toma el micrófono:

1. **Al empezar la llamada**, aparece un aviso con sonido abajo a la derecha **del monitor donde
   está el ratón**: "Llamada detectada en Teams — ¿Grabar?". Si no respondes en 2 minutos, no
   graba, pero mientras dure la llamada puedes empezar con clic derecho en el icono →
   **Grabar esta llamada**.
2. **Al terminar** (la app suelta el micrófono durante 15 s), detiene la grabación y pregunta si
   quieres **versión final + minuta**, **solo la final** o **nada**. Cuando están listas, te avisa.

Desde el menú del icono (clic derecho) se configura:
- **Al empezar una llamada:** preguntar (por defecto), grabar automáticamente o no hacer nada.
- **Al terminar la llamada:** preguntar, final + minuta, solo final o nada.
- **Iniciar con Windows:** añade el vigilante al inicio de sesión.
- **Reabrir si se cierra (cada 5 min):** una tarea programada de Windows lo vuelve a abrir si se
  cerró (por ejemplo, si Windows lo cerró por no responder). Si ya está abierto, no hace nada.
  También: `.venv\Scripts\python call_watcher.py --watchdog on|off`.
- También: abrir la interfaz, detener la grabación y salir.

Si el vigilante se reabre en medio de una llamada que estaba grabando, retoma esa grabación y la
detiene al colgar. Además mantiene **siempre encendido el servidor web**: si deja de responder, lo
arranca de nuevo, así http://127.0.0.1:8766 siempre contesta. Los errores inesperados quedan en
`.webui\call_watcher.log`.

El icono se pone **rojo** mientras graba. Las grabaciones van al último proyecto usado en la
interfaz; para fijar uno, pon `"project": "nombre"` en `.webui\call_watcher.json`. En ese mismo
archivo están los tiempos y la lista de apps que cuentan como llamada.

Para ver qué apps están usando el micrófono en este momento:
`.venv\Scripts\python call_watcher.py --status`.

**Cómo detecta las llamadas:** pregunta al motor de audio de Windows qué programas están capturando
de algún micrófono en ese momento. Solo cuentan las apps de la lista, así que el propio grabador o un
dictado no disparan nada. (Antes leía el registro del icono de micrófono de la barra de tareas, pero
las compilaciones de Windows de octubre de 2026 dejaron de actualizarlo y una llamada de Zoom pasó
inadvertida; el registro se sigue leyendo como respaldo en versiones anteriores.)

> Avisa siempre a los participantes de que la reunión se graba. El modo automático graba sin
> preguntar: úsalo solo donde tengas consentimiento.

## Audio de la llamada con audífonos

Con audífonos, las voces de los demás van directo a tus oídos y el micrófono no las oye. Con el
interruptor **Audio de la llamada** (activado por defecto) se graba, mezclado con tu micrófono,
también **lo que suena en el equipo**, es decir, lo que dicen los demás.

- Por defecto se graban **todas las salidas** a la vez (audífonos, bocinas, monitor), así la
  llamada se capta suene por donde suene.
- En ⚙ Configuración → *Audio* puedes fijar un **micrófono** concreto (por defecto, el de Windows)
  y una **salida** concreta.
- Con *Audio de la llamada* también se graba cualquier otro sonido del equipo (un video,
  notificaciones) mientras grabas.
- En consola: `record.bat proyecto --system-audio [--mic-device "nombre"] [--output-device "nombre"]`.

Usa PyAudioWPatch (WASAPI loopback).

## Motores de reconocimiento

Se eligen en **Opciones → Motor** o con `--engine` en consola:

| Motor | Idiomas | Notas |
|---|---|---|
| `parakeet` (por defecto en la interfaz) | Detecta el idioma él mismo (25 idiomas europeos, incluidos inglés y español). Con **ES** o **EN** fijo, ver abajo | Muy rápido en CPU, con puntuación. No admite *hotwords*: usa `--vocab-correct` para aplicar a la salida las correcciones de tus notas |
| `whisper` | Inglés/español detectado en cada frase, o fijo con `--lang en/es` | Admite *hotwords* (los términos de tus notas ayudan al reconocimiento). Mucho más lento en CPU |

```bat
record.bat miproyecto --engine parakeet --vocab-file projects\miproyecto\notes.md --vocab-correct
```

**Idioma fijo con Parakeet.** Parakeet no acepta un idioma y, con audio ruidoso o con eco, a veces
contesta en inglés aunque se hable español. Si eliges **ES** o **EN** (o `--lang es/en`), cada frase
se revisa: si salió claramente en el otro idioma, se vuelve a transcribir con Whisper en el idioma
elegido. Whisper se carga en segundo plano al empezar (la primera vez descarga ~1.6 GB) y es unas
2–3 veces más lento que el tiempo real en CPU, así que solo se usa para esas frases. En **Auto** no se
revisa nada.

**Audio sin pausas.** Una frase se manda a transcribir tras una pausa de *Pausa entre frases*. Si el
audio no se detiene (un podcast o un video con *Audio de la llamada*, o gente hablando encima), se
corta igual: en la primera pausa corta después de 15 s, o en el momento con menos voz al llegar a
25 s (`SOFT_CHUNK_SEC` / `MAX_CHUNK_SEC` en `main.py`). Así el texto sigue apareciendo en vivo.

> Sin audífonos, el micrófono también capta las bocinas y eso se mezcla con el audio del sistema,
> con un pequeño desfase (eco). Empeora mucho el reconocimiento: usa audífonos o desactiva
> *Audio de la llamada* si la llamada suena por las bocinas.

Para comparar motores sobre una grabación propia (velocidad, memoria y, si das un texto de
referencia corregido a mano, la tasa de error WER/CER):

```bat
.venv\Scripts\python bench_asr.py projects\miproyecto\recording_XXXX.wav --dur 300
```

## Versión anotada

Botón **Anotar**: Claude convierte la transcripción y las capturas en un documento HTML completo.
Conserva todo lo dicho, identifica a los hablantes por su nombre, agrupa por temas, marca lo
NUEVO / CONFIRMA / ACTUALIZA frente a lo que ya se sabía y coloca las capturas en su momento.
Cada pulsación crea una versión (v1, v2…): *Actualizar con lo nuevo*, *Rehacer completa* o
*Versión final* (al detener la grabación; también se copia a `docs\`).

## Minutas

Pestaña **Minuta**: genera la minuta formal de la reunión con Claude, en el idioma de la reunión.
Incluye:
- datos de la reunión y asistentes con su rol;
- objetivo y temas tratados;
- **decisiones**;
- **acuerdos y tareas** con responsable, fecha compromiso y estado;
- riesgos, temas abiertos y próximos pasos.

Cada punto cita el minuto `[HH:MM:SS]` en que se dijo.

- Usa la versión anotada si existe, porque ahí los hablantes ya tienen nombre. Si no existe, usa la
  transcripción, sin las líneas ocultas. También tiene en cuenta las notas del proyecto.
- No inventa datos: lo que no se dijo queda como "Por definir", y distingue una decisión de una
  simple propuesta.
- Cada pulsación crea una versión nueva (m1, m2…) en `sessions\<sesión>\minutes\`, con copia en
  `projects\<proyecto>\docs\`.
- Desde consola: `.venv\Scripts\python minutes.py <proyecto> latest`.

## Resumen y hechos

Cada sesión tiene dos pestañas más, junto a **Minuta**:

- **Resumen**: una página con lo acordado, lo que se discutió, lo nuevo e importante, quién dijo qué, los siguientes pasos y las preguntas abiertas.
- **Hechos**: una tarjeta por cada cosa que se dijo (una decisión, un requisito, un número, un acuerdo…), con quién lo dijo, a qué hora, en qué contexto, la cita textual y etiquetas como `#type/decision` o `#topic/presupuesto`. Se filtran por persona, por etiqueta o con el buscador. Al final está la tabla de pendientes.

Se generan **solos** después de la versión final (primero el resumen, luego los hechos), y también a mano desde su pestaña. Se pueden editar. Si la reunión cambia después (texto nuevo o una versión anotada nueva), aparecen como *desactualizado*.

Cuestan dos llamadas más a Claude por reunión: en una llamada de 1 hora, unos 15 s y $0.06 el resumen, y unos 2 min y $0.23 los hechos. Se apagan en **Configuración → IA → Resumen y hechos**.

Los archivos quedan en `projects/<proyecto>/sessions/<sesión>/summary.md` y `facts.md`. Los hechos serán la base del índice para preguntar a todas las reuniones del proyecto (fase 2 del backlog). La idea viene de *knowledge & facts* del proyecto original, sin su reorganización de proyectos en carpetas.

## Nombre de las grabaciones

Cada grabación nueva toma el **nombre de la reunión**: el título de la ventana de Teams, Zoom, Webex o Meet (por ejemplo, *Seguimiento Hyatt*). Si la ventana no tiene título útil, queda solo con la fecha. Lo puedes cambiar con **Renombrar**, y un nombre que tú pusiste nunca se reemplaza.

Arriba y en la lista de sesiones se ve siempre el nombre seguido de la fecha y la hora: *Seguimiento Hyatt · 18 dic · 12:01*.

## Corregir un nombre o término

Si el reconocimiento escuchó mal un nombre (por ejemplo «Hayat» en vez de «Hyatt»), usa el botón **Corregir** (arriba). Escribe lo que dice y lo que debe decir, y elige todo el proyecto o solo la sesión abierta.

- **Buscar** muestra cuántas veces aparece y en qué archivos, sin cambiar nada.
- **Reemplazar** lo cambia en todo lo ya escrito:
  - transcripciones, versiones anotadas y minutas;
  - resumen, hechos y chat;
  - estado del proyecto y vault;
  - las palabras guardadas para continuar la grabación.
- Reemplaza solo palabras completas y respeta las mayúsculas (*Hayat → Hyatt*, *HAYAT → HYATT*). Deja fuera las sesiones que estén en uso.
- Con **Recordarlo para las próximas llamadas**, la corrección se guarda en **Notas** (`"Hayat" → "Hyatt"`). Así la usan las próximas transcripciones, la versión anotada y Preguntar.
- La memoria del proyecto se actualiza sola.

## Estado del proyecto y briefing

El botón **Estado del proyecto** (arriba) tiene dos vistas.

- **Estado del proyecto:** un documento vivo con las decisiones vigentes, los acuerdos abiertos (quién, qué, para cuándo), los riesgos, las preguntas abiertas, los próximos pasos y lo que se cerró hace poco. Cada punto dice de qué reunión y de qué fecha viene.
  - Se actualiza solo cuando quedan listos el resumen y los hechos de una llamada: unos 20 segundos y unos centavos. Se apaga con el ajuste `auto_state`.
  - Se puede editar a mano o **rehacer con todas las reuniones**.
  - Vive en `projects/<proyecto>/memory/estado.md`.
- **Briefing:** lo que conviene tener en mente antes de una llamada. Aparece al instante, sin Claude.
  - Muestra el estado en corto (acuerdos y preguntas abiertas, riesgos) y la última reunión.
  - También muestra lo que la memoria del proyecto tiene sobre el título de la ventana de la reunión (Teams, Zoom, Webex o Meet).
  - Los avisos del vigilante (*Llamada detectada* y *Grabando*) tienen el botón **Briefing**, que abre la app en esa vista. Si lo pulsas antes de decidir, el aviso de grabar vuelve a aparecer.

## Memoria del proyecto (preguntar a todas tus reuniones)

Los hechos y el resumen de cada llamada entran a un **índice local** del proyecto (`projects/<proyecto>/memory/`). El índice busca por significado, en español o en inglés: una pregunta en español encuentra lo que se dijo en inglés.

- **Preguntar** responde también sobre **todo el proyecto**. Por ejemplo, «¿qué acordamos sobre el presupuesto en todas las reuniones?» trae lo que se dijo en cada llamada, citando la reunión, la fecha y el minuto.
- **La versión anotada** recibe lo que dijeron las **llamadas anteriores** sobre los mismos temas. Así, los avisos 🆕 NUEVO / ✅ CONFIRMA / 🔄 ACTUALIZA dicen de qué reunión y de qué fecha viene lo que ya se sabía.

El modelo es *intfloat/multilingual-e5-small*. Corre en tu equipo con la CPU, se descarga una sola vez (~470 MB) y el texto no sale de tu computadora. El índice se actualiza solo cuando se generan los hechos, o al buscar si algo cambió: una sesión movida, borrada o editada.

Solo entran las llamadas desde el **18 dic 2026** (ajuste `memory_since`): las grabaciones anteriores son una fase cerrada.

Para probarlo desde la terminal:

```powershell
.venv\Scripts\python.exe memindex.py <proyecto> "¿qué se dijo sobre …?"
```

## Vault de reuniones (memoria)

Una carpeta **privada** donde la app va guardando lo que se habló, para que cada reunión nueva se lea
contra las anteriores. Se activa en ⚙ Configuración → *IA* → **Vault de reuniones** (por ejemplo
`C:\Users\<tú>\meetings-vault`); vacío = desactivado.

```
meetings-vault\
  _index.md                      todos los proyectos, últimas reuniones primero
  <proyecto>\
    _index.md                    reuniones del proyecto: decisiones y acuerdos abiertos
    Glosario.md                  términos y correcciones (lo editas tú)
    Reuniones\2026-10-19_1713_<título>.md
```

- **Cada minuta terminada se archiva** como nota Markdown con frontmatter YAML (fecha, asistentes,
  decisiones, acuerdos con responsable, fecha y estado). La conversión desde el HTML es directa, sin
  otra llamada a la IA. Una minuta nueva de la misma sesión reemplaza la nota anterior.
- El vault es un repositorio **git local** (sin remoto): cada minuta queda en un commit. Contiene
  datos de clientes; no lo subas a un repositorio público.
- **Glosario** (`Glosario.md`, se crea solo): líneas `- Término` o `- Término — qué es`, y
  correcciones `- "se oyó" → "debe ser"`. El reconocimiento lo lee en cada grabación (Whisper los
  usa como pistas; con Parakeet se aplican las correcciones al texto), y la versión anotada y la
  minuta lo toman como la forma correcta de escribir nombres y siglas.
- Si el proyecto no tiene **carpeta de conocimiento** propia, *Anotar*, *Minuta* y *Preguntar*
  trabajan en la carpeta del proyecto dentro del vault: pueden leer las reuniones anteriores y citarlas
  en los avisos NEW / CONFIRMS / UPDATES.

## Escenas automáticas

En vez de pulsar `Ctrl+Shift+S`, la pantalla se captura cada segundo y solo se guardan los momentos
que muestran algo nuevo. Se activa con **Escenas automáticas** antes de grabar, con el botón
**Auto** durante la grabación o con `--auto-frames 1` en consola.

- **Nivel 0 (píxeles):** solo cuenta una imagen cuando la pantalla se ha quedado quieta después de
  un cambio, así que las transiciones, el scroll o alguien tecleando no generan capturas. Detecta
  cuando se **vuelve** a una diapositiva anterior y cuando una diapositiva **se actualiza**.
- **Nivel 1 (CLIP):** clasifica cada escena (diapositiva, diagrama, código, web, documento…),
  descarta las caras de la webcam y junta las que son casi iguales. La primera vez descarga el
  modelo (~600 MB).
- **Detectar video** (en el menú de captura): si capturas una ventana entera de Teams o del
  navegador, encuentra el reproductor y recorta las escenas a él. El recorte también se puede
  ajustar a mano con el ratón sobre la vista previa.
- Pestaña **Escenas**: **Elegir** se queda con las N escenas de las que más se habló (frases como
  "como pueden ver" o "en esta diapositiva", y el tiempo en pantalla). Las visibles entran en la
  versión anotada como capturas.
- **Ocultar**: cada línea, captura o escena tiene un ojo para ocultarla; lo oculto no entra en la
  versión anotada. Otro botón oculta también todas las parecidas, con opción de deshacer.

Las escenas se guardan en `projects\<proyecto>\frames\<sesión>\`.

### Solo lo que se comparte en la llamada

Por defecto las escenas automáticas no miran toda la pantalla: buscan la ventana de la reunión
(Teams, Zoom, Webex, o Google Meet en el navegador), en cualquier monitor, y guardan solo el
recuadro de lo que alguien está compartiendo. Si nadie comparte, no se captura nada. Se cambia en
**Configuración → Grabación → Las escenas capturan**.

- Si no está claro cuál es la ventana de la reunión, no captura. Tampoco si está minimizada, o si
  la pestaña de la reunión no está al frente en el navegador.
- Cuando compartes tú, tu pantalla no aparece en la ventana de la llamada, así que no se captura.
- Es una detección visual (`call_window.py`): puede no reconocer una portada con una sola línea de
  texto, o código oscuro sobre un fondo casi del mismo color.
- El **texto de cada escena** se lee en tu equipo con el OCR de Windows (`scene_ocr.py`,
  `ocr_windows.ps1`), y es lo que usa la versión anotada. Las imágenes no salen del equipo; ese
  texto sí se envía a Claude al generar la versión anotada.
- Al terminar la grabación se **eligen solas las 10 mejores**; el resto queda oculto y se recupera
  con el ojo. Lo que ocultaste a mano sigue oculto.

## Banco de voces (quién es quién)

Tomado del proyecto original (versión 1.8) y adaptado. Cada proyecto guarda las voces que escucha
(`projects\<proyecto>\voices\`), y un banco **personal** guarda la tuya y la de la gente que ves en
todos los proyectos (`.webui\personal-voices\`). Todo se calcula en tu equipo; no cuesta nada.

- Al **terminar una grabación** (con *Hablantes* encendido) cada "Hablante N" se compara con las voces
  conocidas: las seguras se nombran solas, las dudosas aparecen como *Nombre?*. Si el banco
  reconoce a dos personas dentro de un mismo hablante, lo separa.
- Barra **¿Quién habló?** sobre la transcripción: clic en un hablante para decir quién es (una
  persona conocida, *Persona nueva…*, *Soy yo*, *Es la misma persona que…* o *No sé quién es*). Basta
  nombrar una voz una vez: las demás reuniones donde habló reciben el nombre, y las siguientes
  llamadas ya la reconocen. *Aceptar todos los nombres* confirma las sugerencias.
- **Voces del proyecto**: renombrar, unir, separar, borrar, pasar al banco personal, escuchar (si hay
  clip), y *Aprender de reuniones anteriores* (recorre las sesiones grabadas; omite las que quedaron
  partidas en más de 12 hablantes, de antes de las mejoras de diarización).
- La transcripción guarda los números (`[Speaker N]`); los nombres se muestran en pantalla, en la
  descarga de la transcripción (solo los seguros o confirmados) y en la versión anotada, que los recibe
  en su instrucción.
- Clips de voz: al grabar se guardan ~8 s por hablante en `sessions\<sesión>\voice_clips\`.
- Configuración → Grabación → *Banco de voces*: encender/apagar y si aprende de cada reunión.
- Consola: `.venv\Scripts\python voices.py list --bank projects\<proyecto>\voices`.

## Otras funciones

- **Pausar el micrófono** (botón *Pausa* / *Reanudar*) sin detener la grabación.
- **Continuar una sesión anterior**: se elige la sesión y se pulsa *Grabar*; lo nuevo se añade a la
  misma transcripción y la diarización se recalcula sobre todo.
- **Hablantes en modo *Detectar***: solo se agrupan los fragmentos de voz de al menos 1.5 s (los más
  cortos dan una "huella" poco fiable y se asignan al hablante más parecido). Un "hablante" con
  menos de 4 s de voz se une al más cercano, y los cambios de hablante de una o dos palabras entre
  dos turnos de la misma persona se corrigen. Para rehacerlo sobre una sesión ya grabada:
  `.venv\Scripts\python rediarize.py <proyecto> [--speakers N]` (escribe el resultado en `transcripts\rediarized\`, sin tocar la transcripción).
- **Notas del proyecto** (pestaña *Notas*): contexto y correcciones "se oyó → debe ser" que usan la
  versión anotada, la minuta, el chat y el reconocimiento en vivo.
- **Preguntar**: chat sobre la reunión mientras sigue la grabación.

## Ajustes útiles (en `main.py`)

| Parámetro | Valor | Nota |
|---|---|---|
| `MODEL_SIZE` | `large-v3-turbo` | Modelo de Whisper; en equipos lentos prueba `medium` o `small` |
| `DEVICE` / `COMPUTE_TYPE` | `cpu` / `int8` | Con GPU NVIDIA y CUDA: `cuda` / `float16` |
| `LANG_CONFIDENT` | `0.75` | Cuánta seguridad hace falta para cambiar de idioma en una frase (Whisper) |
| `OCR_LANGS` | `["es", "en"]` | Idiomas del OCR |

## Archivos

| Archivo | Para qué |
|---|---|
| `main.py` | Grabador: audio, detección de voz, transcripción, capturas, OCR, diarización |
| `audio_sources.py` | Micrófono + audio del sistema (WASAPI loopback) |
| `asr_engines.py` | Motores Parakeet / Whisper |
| `screenshot_helper.py` | Atajos globales, capturas por pantalla/área/ventana, escenas automáticas |
| `server.py` | Interfaz web (FastAPI + WebSocket) |
| `call_watcher.py` | Detección de llamadas e icono junto al reloj |
| `beautify.py` | Versión anotada con Claude Code |
| `minutes.py`, `minutes_api.py` | Minutas |
| `vault.py` | Vault de reuniones: archivar minutas, índices, glosario |
| `autoframes.py`, `frames_l1.py`, `video_detect.py`, `select_frames.py`, `similar.py` | Escenas automáticas |
| `call_window.py`, `scene_ocr.py`, `ocr_windows.ps1` | Pantalla compartida en la llamada y texto de cada escena |
| `speaker_id.py`, `rediarize.py` | Diarización y re-diarización |
| `voicebank.py`, `voiceid.py`, `voices.py`, `voices_api.py`, `web/voices.js` | Banco de voces: nombrar a los hablantes por su voz |
| `insights.py`, `insights_api.py`, `web/insights.js` | Resumen y hechos de cada sesión |
| `memindex.py` | Índice local de la memoria del proyecto (Preguntar y versión anotada) |
| `project_state.py`, `state_api.py`, `web/projectstate.js` | Estado del proyecto y briefing antes de la llamada |
| `corrections_api.py`, `web/corrections.js` | Corregir un nombre o término en todo lo ya escrito del proyecto |
| `web/` | Interfaz (HTML/CSS/JS sin compilación; `i18n.js` traduce al español) |
| `setup.bat`, `webui.bat`, `record.bat`, `callwatch.bat` | Instalar y lanzar |

<!-- upstream -->
## Traer las mejoras del proyecto original

Esta copia tiene el repositorio original como remoto `upstream` **solo de lectura** (el push está
deshabilitado). El trabajo propio vive en la rama `windows`.

```bat
git fetch upstream
git log --oneline windows..upstream/master      :: ¿qué hay nuevo?
git merge upstream/master                       :: integrarlo
```

Al integrar, revisa sobre todo:
- Cambios del helper de capturas original: hay que replicarlos en `screenshot_helper.py`.
  Los archivos para otras plataformas se descartan.
- Cosas específicas del ruso: idiomas, OCR, prompts.
<!-- /upstream -->

## Notas

- La captura de pantalla completa toma el monitor **principal**; para otro monitor usa "área" o "ventana".
- Las ventanas minimizadas no se pueden capturar: se hace captura de pantalla completa y se avisa en el log.
- Las coordenadas son píxeles físicos (el helper es DPI-aware), así que funciona con escalado 125 %/150 %.
- El modelo de diarización de SpeechBrain se copia en vez de enlazarse (los enlaces simbólicos
  en Windows necesitan permisos de administrador).

## Créditos

Basado en [raliev/audiotranscripts](https://github.com/raliev/audiotranscripts), adaptado y ampliado
para Windows en inglés y español.
