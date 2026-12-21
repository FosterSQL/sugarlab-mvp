# Pruebas y Auditoría QA — SugarLab MVP

Este documento registra la verificación automatizada, la auditoría funcional contra el alcance del MVP, el checklist de pruebas manuales con el equipo real (usando Hercules como referencia) y los hallazgos QA detectados sobre el código fuente actual.

- **Fecha de auditoría y ejecución:** `2026-12-19`
- **Entorno:** Windows (`win32`), Python `3.13.3`, `pytest 9.2.0`, `pluggy 1.7.0`
- **Intérprete usado:** `sugarlab_mvp\.venv\Scripts\python.exe`

---

## 1. Cómo ejecutar la suite automatizada

Desde la carpeta `sugarlab_mvp`:

```powershell
Set-Location '.\sugarlab_mvp'
.\.venv\Scripts\python.exe -m pytest -v
```

O desde la raíz del repositorio (`SugarProject`):

```powershell
sugarlab_mvp\.venv\Scripts\python.exe -m pytest sugarlab_mvp\tests -v
```

### Configuración de pruebas

- **`pytest.ini`**:
  - `pythonpath = .` (permite importar `sugarlab` sin instalación editable).
  - `testpaths = tests`.
- **`tests/conftest.py`**:
  - Define `QT_QPA_PLATFORM=offscreen` mediante `os.environ.setdefault(...)` para ejecutar pruebas de PySide6 sin entorno gráfico real (CI / headless).
  - En `pytest_configure(config)`, inicializa una única instancia de `QApplication([])` si no existe ninguna. Esto evita que `test_device.py` cree primero un `QCoreApplication` que impediría luego instanciar `QWidget`/`QMainWindow` en `test_ui_smoke.py` dentro del mismo proceso.

---

## 2. Cobertura real por archivo de pruebas

Conteo real obtenido con `pytest --collect-only -q` (`63` pruebas en total):

| Archivo | Pruebas | Qué cubre realmente |
| --- | ---: | --- |
| `tests/conftest.py` | — | Configuración compartida: fuerza `QT_QPA_PLATFORM=offscreen` e inicializa `QApplication` antes de la recolección/ejecución. |
| `tests/test_protocol.py` | 32 | Parser `sugarlab.protocol.parse_line`: lectura con `;` básica, valores por defecto (`*` en temperatura y tubo) y normalización `-0.00 -> 0.0`, lectura separada por espacios, `WavelengthEvent` (3 casos parametrizados: `589.44`, `882.60`, con espacios/`\r\n`), `StatsLine` con etiquetas `min`/`max`/`mean`/`stdv` en minúsculas (4) y mayúsculas (4) más fila sin fecha, `UnknownLine` (12 casos parametrizados: mensajes seriales, vacíos, basura, `nan`, `inf`, números solos, `min` solo, campos inválidos, `;;;;`), campos pegados con `;` y `\r\n`, timestamps con segundos, `*` solo en tubo, tubo vacío en formato `;`, y entradas no `str` (`None`, `int`, `bytes`, `list`) sin lanzar excepciones. |
| `tests/test_storage.py` | 9 | `AppConfig` y `MeasurementStore`: creación de `config.json` con valores por defecto (`COM6`, `9600 8N1`, sin handshake, `cmd_wavelength="1"`, `cmd_read=None`, `cmd_reset=None`), roundtrip de guardado/carga, tolerancia a claves desconocidas y faltantes, determinismo de `compute_sha256` (ignora `received_at` y metadatos, cambia al cambiar datos de lectura), guardado CSV con BOM UTF-8 único preservando acentos/eñes/comillas, comportamiento *append-only* verificando que los bytes previos se conservan intactos, `load_today()` vacío y roundtrip completo (incluye `;` en descripción, `temp_is_default`, `tube_mm=None`), cambio dinámico con `set_save_dir()` y `log_raw()` *append-only* en `raw_YYYY-MM-DD.log` (UTF-8). |
| `tests/test_simulator.py` | 9 | `SimulatorTransport`: ciclo `open`/`close`/`is_open`/reapertura limpia (cierre idempotente), error `TransportError`/`OSError` al escribir cerrado, `readline()` con timeout y cerrado, formato y rangos de respuesta a `b"R\r\n"`, alternancia `589.44` ↔ `882.60` al enviar `b"1"` / `b"1\r"`, puesta a cero de `sugar_z`, `angle_deg` y `absorbance` con `b"Z"`, `inject_line()` limpiando `\r\n`, seguridad multihilo (6 hilos × 15 escrituras = 90 lecturas), e integración de líneas simuladas con `sugarlab.protocol.parse_line`. |
| `tests/test_device.py` | 6 | `DeviceController` con `QCoreApplication` y transporte fake `_RecordingTransport`: conexión/polling y desconexión limpia (doble desconexión segura), alternancia de longitud de onda (`882.60` → `589.44`), `send_reset()` en simulador generando lectura en cero, `send_reset()` en modo real con `cmd_reset=None` devolviendo `False` + emitiendo error con `"cmd_reset"` + verificando que `request_reading()` con `cmd_read=None` no escribe bytes, auto-reconexión tras fallo en `open()`, y auto-reconexión tras caída en mitad de sesión (`TransportError`). |
| `tests/test_ui_smoke.py` | 7 | `MainWindow` en modo `offscreen` con `StubConfig`, `StubController` y `MeasurementStore` real (con fallback `StubMeasurementStore`): arranque con botón Capturar deshabilitado, tabla solo lectura, log crudo contraído y badge de simulación oculto; normalización de `-0.0` y badges `*` / `—` para tubo ausente; captura añadiendo fila a la tabla, limpiando inputs y persistiendo CSV con `sha256` (10 chars en celda + tooltip de 64 chars); cancelación de Reset verificando título `"Confirmar Reset"`, botón por defecto `QMessageBox.No` y 0 llamadas a `send_reset()`; confirmación de Reset con retorno `False` mostrando advertencia sobre `cmd_reset`; botón Cambiar λ y señal `wavelength_changed` alternando `NIR`/`VIS`; modo `--simulate` mostrando `sim_badge`, puerto `SIMULADOR`, escritura en `raw_log_panel` y cambio de carpeta persistiendo `config.json`. |
| **Total** | **63** | **63 passed / 0 failed / 0 skipped / 0 warnings** |

---

## 3. Resultado real de la ejecución de `pytest`

- **Fecha:** `2026-12-19`
- **Comando ejecutado:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest -v
  ```
- **Código de salida:** `0`
- **Resumen exacto:**
  ```text
  ============================= test session starts =============================
  platform win32 -- Python 3.13.3, pytest-9.2.0, pluggy-1.7.0 -- .\.venv\Scripts\python.exe
  cachedir: .pytest_cache
  rootdir: .\sugarlab_mvp
  configfile: pytest.ini
  testpaths: tests
  collecting ... collected 63 items
  ...
  ============================= 63 passed in 1.10s ==============================
  ```
- **Detalle:**
  - `passed`: `63`
  - `failed`: `0`
  - `skipped`: `0`
  - `errors`: `0`
  - `warnings`: `0`

---

## 4. Auditoría contra el alcance del MVP

| Requisito del MVP | Estado | Evidencia en código / configuración |
| --- | --- | --- |
| Medir por serial (`9600 8N1`, configurable) | **Cumple** | `AppConfig` (`sugarlab/config.py`) y `config.json`: `port="COM6"`, `baudrate=9600`, `bytesize=8`, `parity="N"`, `stopbits=1`, `xonxoff=False`, `rtscts=False`. `SerialTransport` (`sugarlab/transport.py`) aplica estos parámetros a `serial.Serial(...)`. (Ver hallazgo menor sobre `dsrdtr` explícito). |
| Ver datos en vivo y tabla del día | **Cumple** | `LiveReadingPanel` (`sugarlab/ui/widgets.py`) muestra `°Z` (card principal), ángulo, temperatura (con badge `*`), tubo (con badge `*` o `—`), longitud de onda (`VIS`/`NIR`) y absorbancia. `MainWindow` (`sugarlab/ui/main_window.py`) muestra `captures_table` en modo `NoEditTriggers`, ordenada con la captura más reciente arriba y recargada con `load_today_measurements()`. |
| Controles básicos: Conectar/Desconectar | **Cumple** | `MainWindow.connect_btn` y `_on_connect_clicked()` conectan/desconectan vía `DeviceController`, actualizando `status_indicator` y bloqueando `port_combo`/`refresh_ports_btn` durante `CONNECTED`/`CONNECTING`. (Ver hallazgo menor en estado `ERROR` durante auto-reconexión). |
| Controles básicos: Cambiar λ (`"x"`) | **Cumple** | `AppConfig.cmd_wavelength = "x"`, `config.json` y `config.example.json` tienen `"cmd_wavelength": "x"`, `MainWindow.wavelength_btn` y atajo `F2`. Habilitado solo en `CONNECTED`. |
| Controles básicos: Leer con/sin delimitador (`"n"`, `"p"`) y Lectura en vivo | **Cumple** | `cmd_read = "n"` (`F6` y polling controlable con casilla **Lectura en vivo**), `cmd_print_plain = "p"` (`F7`). En simulador también acepta `"a"`. Si `cmd_read` o `cmd_print_plain` son `None`, emite `error` explícito sin escribir bytes. |
| Controles básicos: Capturar | **Cumple** | `MainWindow.capture_btn`, `Enter` en `title_edit`/`description_edit` y atajo `F5`. Deshabilitado hasta recibir la primera lectura; limpia `title_edit`/`description_edit` tras guardar y devuelve el foco a `title_edit`. |
| Reset con confirmación obligatoria y botón por defecto `No` | **Cumple** | `MainWindow._on_reset_clicked()` llama `QMessageBox.question(self, "Confirmar Reset", "¿Seguro que desea enviar RESET al equipo?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)`. Sin atajo de teclado. Validado en `test_reset_cancelled_does_not_call_send_reset`. |
| Guardado en carpeta específica (`Mediciones` por defecto, configurable y persistida) | **Cumple** | `AppConfig.save_dir` y `config.json` apuntan a `...\SugarProject\Mediciones`. `MainWindow._on_choose_save_dir()` actualiza `store.set_save_dir()`, `config.save_dir`, ejecuta `_safe_save_config()`, actualiza la barra y recarga la tabla. También existe botón `Abrir carpeta` (Windows `os.startfile`). |
| Modo simulador (`--simulate`) | **Cumple** | `main.py` expone `--simulate` (`argparse`), pasa `simulate=True` a `DeviceController` y `MainWindow`, muestra `SimulationBadge` (`MODO SIMULACIÓN`), selecciona `SIMULADOR` y conecta automáticamente usando `SimulatorTransport` (`"R"`/`"Z"`/`"1"` internos sin tocar el puerto real). |
| Inmutabilidad append-only con hash SHA-256 | **Parcial** | `MeasurementStore.save()` escribe de forma *append-only* en `mediciones_YYYY-MM-DD.csv` (`utf-8-sig` solo en creación, luego `utf-8` modo `"a"`) incluyendo columna `sha256` por fila (`compute_sha256(reading)`), y `log_raw()` escribe *append-only* en `raw_YYYY-MM-DD.log` (`utf-8`). **No** implementa manifiesto ni archivo sidecar SHA-256 separado, ni hash encadenado/del archivo completo, ni verificación automática de integridad al cargar. |
| Comandos confirmados (`"x"`, `"n"`, `"p"`, `"0"`) | **Cumple** | Confirmado en `sugarlab/config.py`, `config.json` y `config.example.json`: `"cmd_wavelength": "x"`, `"cmd_read": "n"`, `"cmd_print_plain": "p"`, `"cmd_reset": "0"`, `"poll_enabled": true`, `"line_ending": ""`. `Reset` mantiene confirmación obligatoria (`No` por defecto) y si `cmd_reset` se pone en `null` no envía bytes. |
| Parser preparado para trama extendida (`ATR-P` / `Brix`) | **Pendiente de laboratorio** | `sugarlab/protocol.py` actualmente parsea exactamente 7 campos (`timestamp; sugar_z; angle_deg; temp_c; tube_mm; wavelength_nm; absorbance;`). Cualquier línea con columnas extra o etiquetas `ATR-P`/`Brix` caerá en `UnknownLine` sin excepción y quedará registrada en `raw_YYYY-MM-DD.log`. |
| Fuera de alcance del MVP (impresión, Ethernet, BD empresarial, Excel directo, fórmulas de pago al cañero) | **Cumple (fuera de alcance)** | No están implementados ni generan deuda en el código fuente revisado. |

---

## 5. Checklist de prueba manual con el equipo real (Hercules como referencia)

Realizar esta validación frente al polarímetro físico antes de liberar la operación diaria. **No ejecutar Hercules y SugarLab simultáneamente sobre el mismo puerto COM**, ya que Windows concede acceso exclusivo.

### Preparación y parámetros seriales

- [ ] Cerrar `Aquisys2` u otros programas que puedan ocupar el puerto serial.
- [ ] Verificar en Administrador de dispositivos el puerto asignado (referencia de laboratorio: **`COM6`**).
- [ ] Abrir **Hercules** (pestaña *Serial*) y configurar:
  - **Port:** `COM6` (o el puerto real detectado)
  - **Baud:** `9600`
  - **Data size:** `8`
  - **Parity:** `None` (`N`)
  - **Stop bits:** `1`
  - **Handshake:** **desactivado** (`RTS/CTS` Off, `DSR/DTR` Off, `XON/XOFF` Off)

### Captura de evidencia de protocolo en Hercules

- [ ] Confirmar recepción de tramas en vivo (anotar si el equipo emite de forma continua/automática o solo bajo petición/botón físico).
- [ ] Registrar el formato exacto de terminador de línea recibido (`\r`, `\n` o `\r\n`).
- [ ] Probar el envío de **`x`** (sin CR/LF primero; si no responde, probar con `\r` y `\r\n`) y verificar que la longitud de onda alterna (`589.44` ↔ `882.60`) y qué línea exacta responde el equipo.
- [ ] Probar **`n`**, **`a`** (lectura con delimitador configurado en menú del equipo) y **`p`** (lectura sin delimitador) y anotar si requieren terminador (`\r` / `\r\n`).
- [ ] Probar **`0`** para reset solo cuando el equipo esté en condiciones seguras de reinicio/puesta a cero y anotar qué responde y si requiere terminador (`\r` / `\r\n`).
- [ ] **Capturar una trama completa con `ATR-P` / `Brix`** (si el equipo la emite): copiar texto exacto, orden de columnas, separadores, unidades y marcadores (`*`). Guardarla para ajustar `sugarlab/protocol.py` si aplica.
- [ ] Verificar si el equipo envía caracteres especiales (`°`, acentos, `ñ`) y su codificación (ASCII / Latin-1 / UTF-8).
- [ ] **Cerrar Hercules** antes de abrir SugarLab MVP.

### Validación funcional en SugarLab MVP

- [ ] Ejecutar SugarLab en modo real (sin `--simulate`):
  ```powershell
  .\.venv\Scripts\python.exe main.py
  ```
- [ ] Confirmar que `MODO SIMULACIÓN` **no** aparece y que `COM6` aparece seleccionado.
- [ ] Pulsar **Conectar** y verificar que el indicador pasa a **Conectado** (verde) y que no aparecen errores de puerto ocupado.
- [ ] Expandir el panel **Log crudo serial** y comprobar que las tramas crudas recibidas coinciden con las observadas en Hercules.
- [ ] Confirmar que las tarjetas en vivo (`°Z`, ángulo, temperatura, tubo, `λ`, absorbancia) muestran los valores correctos, sin `-0.00` y con badge `*` cuando la trama incluye asterisco.
- [ ] Probar **Cambiar λ (`F2`)** y confirmar que envía `"x"` y actualiza el indicador `VIS` (`589.44 nm`) ↔ `NIR` (`882.60 nm`).
- [ ] Probar **Leer con delimitador (`F6`, `"n"`)**, **Leer sin delimitador (`F7`, `"p"`)** y desmarcar/marcar **Lectura en vivo**.
- [ ] Probar **Reset**:
  - [ ] Verificar que aparece el diálogo **`Confirmar Reset`**.
  - [ ] Verificar que el botón enfocado/por defecto es **`No`** (pulsar `Enter` debe cancelar).
  - [ ] Confirmar que al elegir **`No`** no se envía nada al equipo.
  - [ ] Al elegir **`Sí`**, confirmar que envía `"0"` al equipo (y si se deshabilita con `cmd_reset: null`, aparece la advertencia **`Reset no enviado`** sin enviar bytes).
- [ ] Ingresar un título con acentos/eñes (p. ej. `Muestra caña #1 — patrón`) y una descripción con `;` (p. ej. `Lote 10; 20 °C`). Pulsar **Capturar y Guardar** (o `Enter` / `F5`).
- [ ] Verificar que la fila aparece arriba en **Capturas de hoy**, los campos se limpian, el contador sube y el tooltip de la columna `SHA-256` muestra 64 caracteres hexadecimales.
- [ ] Pulsar **Abrir carpeta** y verificar la existencia de `mediciones_YYYY-MM-DD.csv` y `raw_YYYY-MM-DD.log` dentro de `Mediciones`.
- [ ] **Abrir el CSV en Excel** y confirmar:
  - [ ] Que reconoce correctamente acentos, `ñ` y `°` gracias al BOM UTF-8 (`utf-8-sig`).
  - [ ] Que separa bien las 15 columnas (`;`) y no rompe la columna `description` cuando contiene `;`.
  - [ ] *(Nota: Excel puede variar el separador según configuración regional de Windows; validar si abre directo o mediante Datos → Desde texto/CSV con `;`.)*
- [ ] Confirmar que `raw_YYYY-MM-DD.log` contiene las líneas crudas en UTF-8 y que nuevas capturas solo **agregan** bytes al final del CSV sin alterar filas previas.
- [ ] Verificar el hash `sha256` registrado en la fila (determinista sobre `raw` y campos numéricos serializados en JSON compacto por `compute_sha256`).
- [ ] Desconectar físicamente el cable USB-serial y comprobar que la app reporta error sin congelarse; volver a conectarlo y confirmar que intenta auto-reconectar cada `3000 ms`.
- [ ] Pulsar **Desconectar** (o cerrar la ventana) y verificar cierre limpio sin procesos colgados.

---

## 6. Hallazgos QA

No se detectaron bugs críticos que impidan ejecutar o probar el MVP con seguridad. Los siguientes son hallazgos reales (riesgos, brechas menores e inconsistencias) observados al inspeccionar el código y los tests:

### Riesgo / Brecha funcional media

1. **No existe manifiesto ni archivo sidecar SHA-256 separado ni verificación automática de integridad (`sugarlab/storage.py`)**
   - `MeasurementStore.save()` guarda un `sha256` por fila dentro del propio `mediciones_YYYY-MM-DD.csv` y `log_raw()` escribe en `raw_YYYY-MM-DD.log`, pero **no** genera un archivo sidecar/manifiesto independiente ni hash encadenado ni hash global del CSV/log.
   - `compute_sha256(reading)` cubre `raw` y los campos de `Reading`, pero excluye intencionalmente `id`, `saved_at`, `title` y `description` (según `docs/CONTRATOS.md`). Esto implica que alterar `title`/`description` o editar `raw_YYYY-MM-DD.log` fuera de la aplicación no es detectado por el hash de fila actual. Tampoco hay rutina de verificación al ejecutar `load_today()`.

2. **Estado visual confuso durante auto-reconexión en `ConnectionState.ERROR` (`sugarlab/ui/main_window.py`, líneas 407–419)**
   - `_set_connection_controls()` define `is_active = state in (ConnectionState.CONNECTED, ConnectionState.CONNECTING)`. Cuando el puerto falla o se desconecta y `_DeviceWorker` espera `reconnect_interval_ms` (`3000 ms`) en estado `ConnectionState.ERROR`, el botón cambia brevemente a **`Conectar`** y se habilitan `port_combo` y `refresh_ports_btn` aunque el hilo worker siga vivo reintentando la conexión automáticamente. No filtra hilos (al pulsar `Conectar` se llama `disconnect_device()` primero), pero resulta confuso para el operador.

### Brechas menores / UX y mantenimiento

3. **Falta feedback al pulsar `Solicitar lectura (F6)` cuando `cmd_read` es `None` (`sugarlab/device.py`, líneas 294–299; `sugarlab/ui/main_window.py`, líneas 487–488)**
   - En modo real con `cmd_read=None`, `request_reading()` retorna silenciosamente y el botón `request_reading_btn` permanece habilitado sin explicar en barra de estado que no hay comando configurado. Lo mismo ocurre con `wavelength_btn` y `reset_btn` estando desconectado (`reset_btn` sí advierte tras confirmar `Sí`).

4. **`dsrdtr` no se expone ni se fija explícitamente en `AppConfig` / `SerialTransport` (`sugarlab/config.py`, `sugarlab/transport.py`)**
   - `xonxoff=False` y `rtscts=False` están declarados y persistidos en `config.json`. `dsrdtr` queda en `False` solo por valor predeterminado de `pyserial`; no está pasado de forma explícita ni es configurable si un adaptador USB-serial lo requiriera.

5. **Decodificación `utf-8` fija en `SerialTransport.readline()` (`sugarlab/transport.py`, línea 113)**
   - Usa `raw.decode("utf-8", errors="replace").rstrip("\r\n")`. Si el equipo real emitiera bytes en Latin-1/CP1252 (p. ej. `°` o `ñ`), se reemplazarían por el carácter de reemplazo Unicode (`U+FFFD`) tanto en pantalla como en `raw_YYYY-MM-DD.log`. Conviene confirmarlo con la captura de Hercules.

6. **Ruta por defecto `save_dir` acoplada a un usuario Windows específico (`sugarlab/config.py`, línea 22; `config.json`, línea 9)**
   - Resuelto en `v0.1.3`: `save_dir` usa por defecto la ruta relativa `"Mediciones"` (resuelta respecto a la carpeta del proyecto) y `main.py` aplica respaldo automático a `./Mediciones` si un `config.json` antiguo contiene una ruta inaccesible de otra computadora.

7. **Diferencia de formato entre vista en vivo del log y archivo `raw_YYYY-MM-DD.log`**
   - `RawLogPanel.append_line()` (`sugarlab/ui/widgets.py`, línea 761) antepone `[HH:MM:SS] ` y conserva solo las últimas `500` líneas en memoria; `MeasurementStore.log_raw()` (`sugarlab/storage.py`, línea 146) guarda la línea cruda sin timestamp y de forma ilimitada en disco. Es aceptable para el MVP, pero conviene tenerlo presente al comparar capturas.

### Brechas de cobertura de pruebas

8. **Sin pruebas unitarias para `sugarlab/transport.py` ni `main.py`**
   - No existe `tests/test_transport.py` (no se prueba `SerialTransport` ni `list_ports()` con mocks de `serial.Serial`), ni smoke test de `main.py` (`build_arg_parser()` / arranque `--simulate`).

9. **Cobertura parcial en `tests/test_ui_smoke.py`**
   - En `test_simulate_mode_raw_log_and_change_save_dir`, el test valida `window.raw_log_panel.log_view` y `config.save_dir`, pero no comprueba explícitamente que `store.save_dir` haya cambiado ni que la señal `raw_line` haya escrito `raw_YYYY-MM-DD.log` en disco.
   - El stub de respaldo `StubMeasurementStore` (líneas 117–118, solo usado si fallara el import de `MeasurementStore`) calcula un `sha256` distinto al real de `sugarlab.storage.compute_sha256`. En la ejecución normal no interviene porque sí se importa `MeasurementStore` real.
   - No hay test UI específico para `F2`/`F5`/`F6` como `QShortcut` ni para recarga de capturas previas al abrir una nueva instancia de `MainWindow`.
