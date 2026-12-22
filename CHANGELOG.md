# Registro de cambios (Changelog)

Todos los cambios notables de **SugarLab MVP** se documentan en este archivo siguiendo el formato de [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y versionado semántico.

## [0.1.5] - 2026-12-22

### Añadido y corregido
- **Prompt `"Iniciar lectura"` al conectar en modo manual (`main_window.py`, `widgets.py`):** si el operador desactiva `Lectura en vivo` y pulsa `Conectar`, aparece el cuadro `"Iniciar lectura"` ofreciendo solicitar una lectura inmediata (`Sí`) o quedar en espera manual (`F6`/`F7`), actualizando además el aviso del panel principal.
- **Cambio de longitud de onda con `F2` -> comando `'1'` (`config.py`, `config.json`, `config.example.json`, `simulator.py`, `device.py`):** restaurado `cmd_wavelength = "1"` (tecla verificada en `Demo.mp4` para alternar `589.44` ↔ `882.60 nm`), manteniendo `F2` como atajo de teclado en la UI.
- **Visibilidad en Log serial y sincronización en Excel (`device.py`, `widgets.py`, `main_window.py`):**
  - Nueva señal `command_sent` que registra los comandos enviados (`TX → '1'`, `TX → 'n'`, etc.) en el **Log crudo serial** junto a la respuesta del equipo (`589.44` / `882.60`).
  - Al confirmarse un `WavelengthEvent`, el controlador solicita automáticamente 1 lectura fresca (~0.3 s después) incluso en modo manual para que las tarjetas y la columna `wavelength_nm` del CSV en Excel siempre reflejen la longitud de onda activa.
- **Pruebas:** **85 pruebas verdes** (nuevas pruebas de prompt manual, refresco automático tras cambio de λ en modo manual, señal `command_sent` y registro de `wavelength_nm` en CSV).

## [0.1.4] - 2026-12-22

### Corregido
- **CSV compatible con Excel en México/LatAm/US (`storage.py`, `config.py`, `config.json`, `main.py`):** delimitador por defecto cambiado a **coma (`,`)** (`csv_delimiter = ","`) con BOM UTF-8 (`utf-8-sig`) para separar correctamente las 15 columnas al abrir en Excel; autodetección de `,` o `;` al leer/anexar archivos existentes para mantener compatibilidad hacia atrás.
- **Tramas fragmentadas / primera medición en blanco (`transport.py`, `protocol.py`):** `SerialTransport.readline()` ahora acumula en un buffer persistente y solo entrega líneas completas (`\r\n`, `\n`, o `\r`), evitando cortes tipo `"2"` + `"2.12.2026..."` a 9600 baudios; se limpia el buffer de entrada al abrir (`reset_input_buffer()`) y se ejecuta `flush()` tras cada escritura. `_TIMESTAMP_PATTERN` tolera además día/mes/hora de 1 o 2 dígitos.
- **Cambio de longitud de onda (`x`) durante lectura en vivo (`device.py`, `main_window.py`):** pausa automática del polling (`wavelength_settle_s = 2.5 s`) tras enviar `"x"` (reanudando ~0.3 s después de confirmar el `WavelengthEvent`) y separación mínima de `0.15 s` entre comandos para no pisar el cambio del motor óptico; aviso inmediato en barra de estado al pulsar `F2`.
- **Visibilidad en Windows 11 Modo Oscuro y layout en pantallas 1366×768 (`main.py`, `widgets.py`, `main_window.py`):** estilo `Fusion` forzado, estilos explícitos de alto contraste para `QComboBox QAbstractItemView` (desplegable de puertos), `QCheckBox` (`Lectura en vivo`) y `QMessageBox`; barra superior acotada para evitar recortes horizontales y alturas mínimas fijas en las tarjetas KPI al expandir el log crudo.

### Pruebas
- Añadido `tests/test_transport.py` y pruebas de regresión en `test_storage.py`, `test_protocol.py`, `test_device.py` y `test_ui_smoke.py` (**80 pruebas verdes**).

## [0.1.3] - 2026-12-21

### Cambiado
- **Rutas 100% relativas y portables (`config.py`, `main.py`, `main_window.py`, `config.json`, `config.example.json`):**
  - `save_dir` por defecto cambiado de una ruta local absoluta a la ruta relativa **`"Mediciones"`**, resuelta siempre respecto a la carpeta del proyecto (`AppConfig.resolve_save_dir(base_dir)`).
  - Respaldo automático en `main.py`: si un `config.json` previo tiene una ruta de otra computadora que no se puede crear, cambia automáticamente a `./Mediciones` sin lanzar error.
  - Al elegir una carpeta dentro del proyecto desde la UI, `config.json` guarda la ruta relativa (`format_save_dir_for_config`).
  - Eliminadas todas las rutas personales de documentación y pruebas; añadido `.gitignore` listo para repositorio público.

## [0.1.2] - 2026-12-19

### Cambiado
- **Comando Reset confirmado (`config.py`, `config.json`, `config.example.json`, `simulator.py`, `device.py`, `main_window.py`):**
  - `cmd_reset` actualizado de `null` (y `"Z"` en simulador) a **`"0"`** (confirmado en el programa original).
  - Se mantiene el diálogo obligatorio de confirmación con botón por defecto **`No`** (y sin atajo de teclado) antes de enviar `'0'`.
  - Pruebas y documentación actualizadas (`test_device.py` ahora verifica el envío real de `b"0"` junto a `b"x"`, `b"n"` y `b"p"`, manteniendo la prueba de protección cuando `cmd_reset=None`).

## [0.1.1] - 2026-12-19

### Cambiado
- **Comandos reales confirmados (`config.py`, `config.json`, `config.example.json`, `simulator.py`, `device.py`):**
  - `cmd_wavelength` corregido de `"1"` (deducción previa del video) a **`"x"`**.
  - `cmd_read` actualizado a **`"n"`** (impresión con delimitador; el simulador también acepta `"a"`).
  - Añadido `cmd_print_plain = "p"` (impresión sin delimitador) y `DeviceController.request_plain_print()`.
  - Añadido `poll_enabled = true` y `DeviceController.set_polling(enabled)` para activar/pausar el polling automático en caliente.
  - Añadido `config.example.json` como respaldo del perfil del equipo (`9600 8N1`, puertos detectados `COM4`/`COM6`).
- **Interfaz (`sugarlab/ui/main_window.py`):**
  - Botón **`Leer con delimitador (F6)`** (`'n'`), nuevo botón **`Leer sin delimitador (F7)`** (`'p'`), tooltip de **`Cambiar λ (F2)`** actualizado (`'x'`).
  - Nueva casilla **`Lectura en vivo`** persistida en `config.json`.
  - Botones de control (`F2`, `F6`, `F7`, `Reset`) deshabilitados mientras el estado no sea `CONNECTED`; `request_reading()` ahora emite error claro si `cmd_read` es `null`.
- **Pruebas:** suite actualizada y ampliada de 63 a **66 pruebas** verdes (`test_simulator.py`, `test_device.py`, `test_storage.py`, `test_ui_smoke.py`).

### Pendiente (confirmación en laboratorio)
- Confirmar el comando real `cmd_reset` (sigue en `null`).
- Confirmar terminador de línea (`line_ending`) y captura de tramas `ATR-P` / `Brix`.

## [0.1.0] - 2026-12-19

### Añadido
- **Modelos y contratos (`sugarlab/models.py`):** dataclasses inmutables `Reading`, `WavelengthEvent`, `StatsLine`, `UnknownLine`, `CapturedMeasurement`, enum `ConnectionState` y clase abstracta `Transport`.
- **Configuración (`sugarlab/config.py`, `config.json`):** clase `AppConfig` con carga/guardado JSON UTF-8, creación automática con valores por defecto (`9600 8N1`, `COM6`, carpeta `Mediciones`, `cmd_wavelength = "1"`, `cmd_read = null`, `cmd_reset = null`) y filtrado de claves válidas.
- **Parser del protocolo (`sugarlab/protocol.py`):** `parse_line(raw)` tolerante a fallos para lecturas separadas por `;` o espacios, marcas de tiempo en múltiples formatos, campos pegados, tubo vacío en formato `;`, detección de valores por defecto con `*`, normalización `-0.0 → 0.0`, eventos de longitud de onda (`200.0–2000.0` nm) y líneas estadísticas (`min`, `max`, `mean`, `stdv`) o sin fecha.
- **Transporte serial (`sugarlab/transport.py`):** `SerialTransport` con `pyserial`, `threading.Lock`, `TransportError` en español y función `list_ports()`.
- **Simulador (`sugarlab/simulator.py`):** `SimulatorTransport` *thread-safe* con soporte para comandos configurables (`"1"` alterna `589.44 ↔ 882.60` nm, `"R"` lectura simulada, `"Z"` puesta a cero) y `inject_line()` para pruebas.
- **Controlador en hilo (`sugarlab/device.py`):** `DeviceController` y `_DeviceWorker` ejecutándose en un `QThread` dedicado con señales Qt, *polling* opcional, cola de comandos, auto-reconexión (`reconnect_interval_ms`) y cierre seguro (`disconnect_device()`).
- **Persistencia diaria *append-only* (`sugarlab/storage.py`):** `MeasurementStore` con `mediciones_YYYY-MM-DD.csv` (codificación `utf-8-sig` al crear, `utf-8` al anexar, separador `;`), cálculo determinista de `sha256` (`compute_sha256`) sobre `raw` y campos de lectura, y bitácora diaria `raw_YYYY-MM-DD.log` (UTF-8).
- **Interfaz PySide6 (`sugarlab/ui/main_window.py`, `sugarlab/ui/widgets.py`, `main.py`):**
  - Barra de conexión con selector de puertos, indicador de estado y etiqueta `MODO SIMULACIÓN` (`--simulate`).
  - Panel en vivo con 6 tarjetas KPI (`Sugar (°Z)` destacada, ángulo, temperatura, tubo, longitud de onda con etiquetas `VIS`/`NIR`, absorbancia), insignias `*` para valores por defecto y formateo sin `-0.00`.
  - Captura rápida con botón **`Capturar y Guardar (Enter / F5)`**, **`Cambiar λ (F2)`**, **`Solicitar lectura (F6)`** y **`Reset`** con confirmación obligatoria (`No` por defecto).
  - Barra de carpeta de guardado persistida en `config.json` y botón **Abrir carpeta** (`os.startfile` en Windows).
  - Tabla **Capturas de hoy** en solo lectura (11 columnas con `SHA-256` abreviado y hash completo en *tooltip*) y panel colapsable **Log crudo serial** (últimas 500 líneas).
- **Pruebas automatizadas (`tests/`, `pytest.ini`):** 63 pruebas recolectadas cubriendo protocolo, simulador, almacenamiento/configuración, controlador en hilo y *smoke tests* de UI en modo `offscreen` (`tests/conftest.py`).
- **Documentación:** `README.md`, `docs/ARQUITECTURA.md`, `docs/PROTOCOLO.md`, `docs/MANUAL_USUARIO.md` y este `CHANGELOG.md`.

### Pendiente (confirmación en laboratorio)
- Confirmar el comando real `cmd_read` (actualmente `null` en `config.json`; escucha pasiva en modo real).
- Confirmar el comando real `cmd_reset` (actualmente `null` en `config.json`; no envía bytes y muestra advertencia en modo real).
- Confirmar terminador de línea (`line_ending`) requerido por el equipo físico.
- Capturar y validar tramas reales para **`ATR-P` / `Brix`** (no incluidas todavía en el parser).
- Evaluar verificación automática de hashes SHA-256 al recargar `mediciones_YYYY-MM-DD.csv` (actualmente el hash se calcula y almacena al guardar, pero `load_today()` no lo revalida).
