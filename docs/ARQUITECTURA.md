# Arquitectura de SugarLab MVP

Este documento describe la arquitectura real implementada en SugarLab MVP (`v0.1.3`), basada en Python 3.13, PySide6, `pyserial` y `pytest`.

## 1. Arquitectura por capas

El proyecto separa la interfaz gráfica, la coordinación de E/S serial, el transporte físico o simulado, el parser del protocolo, el almacenamiento en disco y la configuración persistente, comunicándose mediante modelos compartidos definidos en `sugarlab/models.py`.

| Capa | Módulo(s) | Responsabilidad principal |
| --- | --- | --- |
| Entrada | `main.py` | Parseo del argumento `--simulate`, creación de `QApplication`, carga de `config.json`, resolución relativa de `save_dir` con respaldo a `./Mediciones`, instanciación de `MeasurementStore`, `DeviceController` y `MainWindow`, y conexión automática a `"SIMULADOR"` cuando se pasa `--simulate`. |
| UI (Presentación) | `sugarlab/ui/main_window.py`, `sugarlab/ui/widgets.py` | Ventana principal de alto contraste, tarjetas KPI en vivo, captura rápida con atajos de teclado, tabla diaria de solo lectura, selector de carpeta de guardado y panel colapsable de log crudo. |
| Coordinación / Device | `sugarlab/device.py` | `DeviceController` (en el hilo de UI) gestiona el ciclo de vida de un `QThread` dedicado que ejecuta `_DeviceWorker` para polling, lectura continua, envío de comandos y reconexión automática. |
| Transporte / Simulador | `sugarlab/transport.py`, `sugarlab/simulator.py` | Implementaciones concretas de la clase abstracta `Transport`: `SerialTransport` (puerto serial real vía `pyserial` + `list_ports()`) y `SimulatorTransport` (polarímetro simulado *thread-safe* en memoria). |
| Protocolo | `sugarlab/protocol.py` | Parser puro `parse_line(raw: str) -> ParsedLine` sin excepciones; transforma tramas crudas en `Reading`, `WavelengthEvent`, `StatsLine` o `UnknownLine`. |
| Almacenamiento | `sugarlab/storage.py` | `MeasurementStore` y `compute_sha256(reading)`: persistencia diaria *append-only* en CSV (`mediciones_YYYY-MM-DD.csv`) y bitácora cruda (`raw_YYYY-MM-DD.log`), protegida con `threading.Lock`. |
| Configuración | `sugarlab/config.py` | `AppConfig`: carga y guardado JSON UTF-8 en `config.json` con defaults portables (`save_dir = "Mediciones"`, comandos `x`/`n`/`p`/`0`), `resolve_save_dir()`, `format_save_dir_for_config()` y tolerancia a claves desconocidas o faltantes. |
| Modelos y contratos | `sugarlab/models.py` | Dataclasses inmutables (`Reading`, `WavelengthEvent`, `StatsLine`, `UnknownLine`, `CapturedMeasurement`), enum `ConnectionState` y ABC `Transport`. |

## 2. Diagrama de arquitectura

```mermaid
flowchart TD
    Main["main.py (Entrada CLI / --simulate)"]
    Config["sugarlab/config.py (AppConfig / config.json)"]
    UI["sugarlab/ui/main_window.py (MainWindow)"]
    Widgets["sugarlab/ui/widgets.py (LiveReadingPanel, RawLogPanel)"]
    Controller["sugarlab/device.py (DeviceController - Hilo UI)"]
    Worker["sugarlab/device.py (_DeviceWorker - QThread)"]
    Protocol["sugarlab/protocol.py (parse_line)"]
    Serial["sugarlab/transport.py (SerialTransport / list_ports)"]
    Sim["sugarlab/simulator.py (SimulatorTransport)"]
    Store["sugarlab/storage.py (MeasurementStore / SHA-256)"]
    Models["sugarlab/models.py (Reading, Transport, ConnectionState)"]
    CSV["mediciones_YYYY-MM-DD.csv (utf-8-sig al crear, utf-8 al anexar)"]
    LOG["raw_YYYY-MM-DD.log (utf-8)"]

    Main --> Config
    Main --> Store
    Main --> Controller
    Main --> UI
    UI --> Widgets
    UI -->|"slots: connect_device, disconnect_device, request_reading, request_plain_print, set_polling, toggle_wavelength, send_reset"| Controller
    Controller -->|"señales: state_changed, reading_received, wavelength_changed, raw_line, error"| UI
    UI -->|"save, load_today, log_raw, set_save_dir"| Store
    Store --> CSV
    Store --> LOG
    Controller -->|"moveToThread + enqueue_command + stop"| Worker
    Worker -->|"parse_line(line)"| Protocol
    Worker -->|"modo real"| Serial
    Worker -->|"modo --simulate"| Sim
    Protocol -.-> Models
    Serial -.-> Models
    Sim -.-> Models
    Store -.-> Models
    Controller -.-> Models
```

## 3. Flujo de hilos y cierre seguro

La UI nunca ejecuta operaciones bloqueantes de E/S serial directamente:

1. **Hilo principal (Qt UI):** ejecuta `MainWindow`, `LiveReadingPanel`, `RawLogPanel` y `DeviceController`.
2. **Hilo dedicado (`QThread`):** al invocar `DeviceController.connect_device(port)`, primero llama a `disconnect_device()` para limpiar sesiones previas, crea un `QThread` y un `_DeviceWorker`, mueve el worker al hilo (`worker.moveToThread(thread)`) y conecta las señales del worker hacia las señales públicas de `DeviceController`:
   - `worker.state_changed` → `DeviceController.state_changed(object, str)` → `MainWindow._on_state_changed`
   - `worker.reading_received` → `DeviceController.reading_received(object)` → `MainWindow._on_reading_received`
   - `worker.wavelength_changed` → `DeviceController.wavelength_changed(float)` → `MainWindow._on_wavelength_changed`
   - `worker.raw_line` → `DeviceController.raw_line(str)` → `MainWindow._on_raw_line`
   - `worker.error` → `DeviceController.error(str)` → `MainWindow._on_controller_error`
   - `worker.finished` → `thread.quit`
   - `thread.started` → `worker.run`
3. **Cola de comandos *thread-safe*:** `request_reading()`, `request_plain_print()`, `toggle_wavelength()` y `send_reset()` invocan `_worker.enqueue_command(cmd)`, que inserta el comando en `queue.Queue[str]` (`self._cmd_queue`) y activa `self._wake_event.set()`. `set_polling(enabled)` actualiza `_poll_event` en caliente.
4. **Bucle de lectura, polling y reconexión (`_DeviceWorker.run`):**
   - Mientras `_stop_event` no esté activo, abre el transporte (`_create_transport()` + `transport.open()`).
   - Si falla la apertura con `TransportError` o `OSError`, emite `ConnectionState.ERROR` y `error(str)`, espera `reconnect_interval_ms` (por defecto `3000` ms) mediante `_stop_event.wait(...)` y reintenta.
   - Una vez abierto, emite `ConnectionState.CONNECTED` y entra al bucle interno:
     - Vacía los comandos pendientes en `_cmd_queue` y los envía codificados en UTF-8 con `config.line_ending`.
     - Si `_cmd_read` efectivo no es `None`, realiza *polling* inmediato al conectar y luego cada `poll_interval_ms` (por defecto `1000` ms).
     - Lee líneas con `transport.readline(timeout=read_timeout)`: `read_timeout` se ajusta entre `0.02` y `0.1` s cuando hay *polling*, o `0.05` s en escucha pasiva (`_cmd_read is None`).
     - Cada línea recibida pasa a `_handle_line(line)`: emite siempre `raw_line(line)`, llama a `parse_line(line)`, y emite `reading_received(parsed)` para `Reading` o `wavelength_changed(parsed.wavelength_nm)` para `WavelengthEvent`. Las instancias `StatsLine` y `UnknownLine` no tienen señal propia, aunque sí quedan registradas vía `raw_line`.
   - Nota de implementación: aunque `_wake_event` se crea, limpia y activa al encolar comandos o detener el worker, el bucle no hace `wait()` sobre `_wake_event`; la respuesta rápida depende del timeout corto de `readline()` (20–100 ms o 50 ms).
   - Si la conexión cae en plena sesión (`TransportError` o `OSError`), cierra el transporte, emite `ConnectionState.ERROR` y `error(str)`, espera `reconnect_interval_ms` y vuelve a intentar conectar.
   - Al salir del bloque `finally`, cierra el transporte actual, emite `ConnectionState.DISCONNECTED` (`"Desconectado."`), emite `finished()` y solicita `current_thread.quit()`.
5. **Comandos efectivos según modo:** en `AppConfig` los comandos confirmados son `cmd_wavelength="x"`, `cmd_read="n"`, `cmd_print_plain="p"` y `cmd_reset="0"`, con `poll_enabled=True`. Si un administrador configura explícitamente `cmd_read=None`, `cmd_print_plain=None` o `cmd_reset=None`, en modo simulador (`simulate=True`) se sustituyen por `"n"`, `"p"` y `"0"`, mientras que en modo real se mantienen en `None` y emiten error claro sin escribir bytes.
6. **Cierre seguro:** `MainWindow.closeEvent()` llama a `self._controller.disconnect_device()`. Este método activa `worker.stop()` (marca `_stop_event`, `_wake_event` y cierra el transporte actual para desbloquear E/S), llama a `thread.quit()`, espera hasta 5000 ms (`thread.wait(5000)`) y programa `deleteLater()` tanto en `worker` como en `thread`.

## 4. Propiedad y responsabilidad de cada módulo en `sugarlab/`

- `sugarlab/__init__.py`: declara `__version__ = "0.1.0"`.
- `sugarlab/models.py`: contratos compartidos (`Reading`, `WavelengthEvent`, `StatsLine`, `UnknownLine`, `ParsedLine`, `ConnectionState`, `CapturedMeasurement`, `Transport`).
- `sugarlab/config.py`: dataclass `AppConfig` con `load(path)` (crea el JSON con defaults si no existe, valida que el contenido sea un objeto `dict` y filtra solo campos válidos) y `save(path)`.
- `sugarlab/protocol.py`: parser defensivo de líneas del polarímetro (`parse_line`).
- `sugarlab/transport.py`: `TransportError(OSError)`, `SerialTransport` (lectura/escritura serial con `threading.Lock`, `timeout=0.5`, `write_timeout=1.0` al abrir y ajuste dinámico de `ser.timeout` en `readline`), y `list_ports()`.
- `sugarlab/simulator.py`: `SimulatorTransport` con constantes `WAVELENGTH_YELLOW_NM = 589.44`, `WAVELENGTH_NIR_NM = 882.60`, `ANGLE_PER_SUGAR_Z = 0.3462`, `DEFAULT_TUBE_MM = 200.0`, y método auxiliar `inject_line(line)` para pruebas.
- `sugarlab/device.py`: `_DeviceWorker` y `DeviceController`.
- `sugarlab/storage.py`: `CSV_COLUMNS`, `compute_sha256(reading)` y `MeasurementStore` (`save`, `log_raw`, `load_today`, `set_save_dir`, propiedad `save_dir`).
- `sugarlab/ui/__init__.py`: paquete UI.
- `sugarlab/ui/widgets.py`: hoja de estilos `APP_STYLESHEET`, utilidades `normalize_zero`, `format_reading_value`, `is_nir_wavelength`, y widgets `ConnectionStatusIndicator`, `SimulationBadge`, `MetricCard`, `LiveReadingPanel` y `RawLogPanel`.
- `sugarlab/ui/main_window.py`: ventana principal `MainWindow`, constante `SIMULATOR_PORT_NAME = "SIMULADOR"` y encabezados de tabla `TABLE_HEADERS`.

## 5. Decisiones técnicas clave

### Guardado diario *append-only*
`MeasurementStore` protege el acceso a archivos con un `threading.Lock` y escribe dos archivos diarios dentro de `save_dir`:
- `mediciones_YYYY-MM-DD.csv`: solo se agregan filas nuevas al final (`save()`). La tabla de la UI (`captures_table`) está configurada en solo lectura (`NoEditTriggers`).
- `raw_YYYY-MM-DD.log`: cada trama emitida por `raw_line` se anexa en texto plano UTF-8 (`log_raw()`). Limpiar el panel visual `RawLogPanel` no borra el archivo en disco.

### Codificación `utf-8-sig` para Excel
- Al crear un `mediciones_YYYY-MM-DD.csv` nuevo o vacío (`not exists` o `st_size == 0`), `MeasurementStore.save()` abre el archivo con `encoding="utf-8-sig"`, `delimiter=";"` y `lineterminator="\n"`, escribiendo el BOM UTF-8 una sola vez junto con la fila de encabezados `CSV_COLUMNS`.
- Al anexar mediciones posteriores al mismo archivo, abre con `encoding="utf-8"` para evitar insertar un segundo BOM intermedio.
- Al leer con `load_today()`, abre con `encoding="utf-8-sig"`.
- `raw_YYYY-MM-DD.log` usa `encoding="utf-8"` (sin BOM).

### Cálculo y estado de verificación SHA-256
`compute_sha256(reading: Reading) -> str` en `sugarlab/storage.py` calcula un SHA-256 hexadecimal en minúsculas sobre un JSON compacto (`ensure_ascii=False, separators=(",", ":")`, codificado en UTF-8) con exactamente estos 10 campos de `Reading`:
- `raw`, `device_timestamp`, `sugar_z`, `angle_deg`, `temp_c`, `temp_is_default`, `tube_mm`, `tube_is_default`, `wavelength_nm`, `absorbance`.

El hash **no** incluye `id`, `saved_at`, `received_at`, `title` ni `description`, por lo que es determinista respecto al contenido óptico/crudo de la lectura. En la tabla de la UI se muestran los primeros 10 caracteres del hash y el valor completo aparece en el *tooltip*.

> **Discrepancia / nota técnica detectada:** aunque la etiqueta informativa del encabezado de la tabla en `sugarlab/ui/main_window.py` indica `"Solo lectura · Integridad verificada con SHA-256"`, actualmente `MeasurementStore.load_today()` **no recalcula ni valida** el hash SHA-256 al cargar el CSV, y tampoco existe un botón o rutina automática de verificación de integridad en la UI. El hash se calcula y almacena correctamente al guardar cada captura para auditoría externa o futura verificación.

### Configuración persistida en `config.json`
`main.py` carga `config.json` desde la raíz del paquete (`Path(__file__).resolve().parent / "config.json"`) y resuelve `save_dir` de forma relativa a dicha raíz (`AppConfig.resolve_save_dir(base_dir)`), con respaldo automático a `./Mediciones` si una ruta previa no es accesible. La UI persiste automáticamente en `config.json` tres cambios realizados por el operador:
- El puerto `port` (al pulsar `Conectar` en modo real con un puerto distinto).
- La carpeta `save_dir` (al cambiarla con `Carpeta de guardado…`, guardándola como ruta relativa si pertenece al proyecto).
- La preferencia `poll_enabled` (al marcar o desmarcar la casilla `Lectura en vivo`).

El resto de los parámetros (`baudrate`, `bytesize`, `parity`, `stopbits`, `xonxoff`, `rtscts`, `cmd_wavelength`, `cmd_read`, `cmd_print_plain`, `cmd_reset`, `line_ending`, `poll_interval_ms`, `reconnect_interval_ms`) se editan directamente en `config.json`.

### Pruebas automatizadas en modo `offscreen`
- `pytest.ini` define únicamente `pythonpath = .` y `testpaths = tests`.
- `tests/conftest.py` establece `os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")` y crea una instancia única de `QApplication([])` en `pytest_configure` antes de que las pruebas de `device.py` creen un `QCoreApplication` (evitando errores al instanciar `QWidget`/`QMainWindow` en el mismo proceso). `tests/test_ui_smoke.py` también aplica `os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")`.

## 6. Alcance del MVP vs. fuera de alcance

### Incluido en SugarLab MVP (`v0.1.3`)
- Comunicación serial RS-232/COM (`9600 8N1`) con auto-reconexión, lectura en vivo controlable y modo simulador (`--simulate`).
- Parser robusto del formato observado del polarímetro (separador `;`, espacios, bloques estadísticos y eventos de longitud de onda).
- Comandos confirmados (`x`, `n`/`a`, `p`, `0`) y rutas 100% relativas (`./Mediciones`).
- Interfaz PySide6 en español orientada a captura rápida (>150 muestras/día según comentario de clase `MainWindow`).
- Persistencia diaria *append-only* en CSV compatible con Excel (`utf-8-sig`, `;`) con SHA-256 por captura y log crudo diario.
- Confirmación obligatoria con `No` por defecto antes de enviar `RESET` (`"0"`).
- Suite automatizada de 66 pruebas con `pytest`.

### Fuera de alcance en este MVP
- Impresión directa de reportes o tickets.
- Comunicación por Ethernet / red.
- Base de datos empresarial (SQL/servidor central).
- Exportación o generación directa de archivos Excel nativos (`.xlsx`).
- Fórmulas de pago al cañero o cálculos de liquidación comercial.
- Verificación automática en pantalla de hashes SHA-256 al recargar el CSV.
- Editor gráfico en la UI para parámetros seriales avanzados o comandos del equipo.
