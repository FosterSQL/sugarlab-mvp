# Contratos de SugarLab MVP

Este documento es la fuente de verdad compartida entre todos los agentes del proyecto. Cualquier cambio a `sugarlab/models.py` o a estos contratos debe solicitarse al Orquestador (L0).

## 1. Modelos de datos (`sugarlab/models.py`)

### `Reading` (inmutable)
- `device_timestamp: str` — p. ej. `"11.12.2026 15:59"`
- `sugar_z: float` — Grados azúcar (°Z). Normalizar `-0.00` a `0.0` (evitar signo negativo en cero en UI).
- `angle_deg: float` — Ángulo óptico (°).
- `temp_c: float` — Temperatura (°C).
- `temp_is_default: bool` — `True` si venía con asterisco (`20.00*`).
- `tube_mm: Optional[float]` — Longitud del tubo (mm).
- `tube_is_default: bool` — `True` si venía con asterisco (`200.0*`).
- `wavelength_nm: float` — Longitud de onda (nm), p. ej. `589.44` o `882.60`.
- `absorbance: float` — Absorbancia (Abs.).
- `raw: str` — Trama cruda original (sin `\r\n` finales).
- `received_at: datetime` — Fecha/hora local de recepción en PC.

### Otros tipos de `ParsedLine`
- `WavelengthEvent(wavelength_nm: float, raw: str)`
- `StatsLine(label: Optional[str], values: list[float], raw: str)`
- `UnknownLine(raw: str)`
- `ParsedLine = Reading | WavelengthEvent | StatsLine | UnknownLine`

### `ConnectionState` (Enum)
- `DISCONNECTED`, `CONNECTING`, `CONNECTED`, `ERROR`

### `CapturedMeasurement` (inmutable)
- `id: str` — Formato `YYYYMMDD_HHMMSS_ffffff`
- `reading: Reading`
- `title: str`
- `description: str`
- `saved_at: datetime`
- `sha256: str` — Hash SHA-256 hex (en minúsculas) de `reading.raw` + campos principales.

### `Transport` (ABC)
- `open() -> None`
- `close() -> None`
- `is_open: bool` (property)
- `write(data: bytes) -> None`
- `readline(timeout: float = 0.5) -> Optional[str]`

## 2. Configuración (`sugarlab/config.py`)

`AppConfig` (dataclass) persistida en `config.json`:
- `port: str = "COM6"`
- `baudrate: int = 9600`
- `bytesize: int = 8`
- `parity: str = "N"`
- `stopbits: int = 1`
- `xonxoff: bool = False`
- `rtscts: bool = False`
- `save_dir: str = "Mediciones"` (ruta relativa respecto a la raíz del proyecto; resuelta con `resolve_save_dir(base_dir)`)
- `cmd_wavelength: str = "x"` (confirmado; reemplaza la deducción previa `"1"`)
- `cmd_read: Optional[str] = "n"` (confirmado: imprime con delimitador; el equipo también admite `"a"`; se usa en `F6` y en polling)
- `cmd_print_plain: Optional[str] = "p"` (confirmado: imprime sin delimitador; se usa en `F7`)
- `cmd_reset: Optional[str] = "0"` (confirmado en el programa original; solo se envía tras confirmación `Yes` en la UI; si se cambia a `None` no envía nada y avisa)
- `line_ending: str = ""` (configurable: `""`, `"\r"`, `"\r\n"`)
- `poll_enabled: bool = True` (activa/pausa polling automático desde UI)
- `poll_interval_ms: int = 1000`
- `reconnect_interval_ms: int = 3000`

Métodos: `AppConfig.load(path)` (crea archivo con defaults si no existe) y `config.save(path)`.

## 3. Parser (`sugarlab/protocol.py`)

Función principal: `parse_line(raw: str) -> ParsedLine` (nunca lanza excepciones).

Casos obligatorios:
1. `"11.12.2026 15:59;   0.00;   0.000;  23.53; 200.0;589.44;  0.0;"` → `Reading(temp_c=23.53, temp_is_default=False, tube_mm=200.0, tube_is_default=False, wavelength_nm=589.44, absorbance=0.0)`
2. `"11.12.2026 16:00;  -0.00;  -0.002;  20.00*; 200.0*;589.44;  0.0;"` → `Reading(sugar_z=0.0, angle_deg=-0.002, temp_c=20.0, temp_is_default=True, tube_mm=200.0, tube_is_default=True)`
3. `"11.12.2026 15:59    0.00    0.000   23.53  200.0 589.44   0.0"` → `Reading` equivalente.
4. `"589.44"` y `"882.60"` solos → `WavelengthEvent`.
5. `"0.00   0.000 23.51        0.0               min"` (y `max`, `mean`, `stdv`) → `StatsLine(label=...)`.
6. `"0.00   0.000 23.51 200.0  0.0        589.44"` (sin fecha) → `StatsLine(label=None, ...)`.
7. `"Serial port COM6 closed"`, `""`, basura → `UnknownLine`.
8. Tolerar `;` final / tokens vacíos, `\r\n`, y campos pegados como `;589.44;-0.3;`.

## 4. Controlador (`sugarlab/device.py`)

`DeviceController(QObject)` ejecutando la lectura serial en un `QThread`:
- Constructor: `DeviceController(config: AppConfig, transport_factory: Optional[Callable[[str], Transport]] = None, simulate: bool = False, parent=None)`
- Señales:
  - `state_changed(ConnectionState, str)`
  - `reading_received(Reading)`
  - `wavelength_changed(float)`
  - `raw_line(str)`
  - `error(str)`
- Slots / métodos públicos:
  - `connect_device(port: str) -> None`
  - `disconnect_device() -> None`
  - `request_reading() -> None` (encola `cmd_read` o emite `error` si es `None`)
  - `request_plain_print() -> None` (encola `cmd_print_plain` o emite `error` si es `None`)
  - `set_polling(enabled: bool) -> None` (activa/pausa polling en caliente)
  - `toggle_wavelength() -> None`
  - `send_reset() -> bool` (devuelve `False` y emite `error` claro si `cmd_reset` no está configurado en modo real)
- Auto-reconexión cada `reconnect_interval_ms` (default 3000 ms) si el puerto cae mientras el usuario no haya pulsado Desconectar.
- Polling cada `poll_interval_ms` cuando `poll_enabled` es `True` y `cmd_read` está configurado.

## 5. Almacenamiento (`sugarlab/storage.py`)

`MeasurementStore(save_dir: Path | str)`:
- Crea la carpeta `save_dir` si no existe.
- Propiedad/método para cambiar la carpeta (`set_save_dir(path)`).
- `save(reading: Reading, title: str, description: str) -> CapturedMeasurement`
  - Append-only en `mediciones_YYYY-MM-DD.csv` (UTF-8 con BOM `utf-8-sig`, separador `;`).
  - Columnas: `id;saved_at;device_timestamp;sugar_z;angle_deg;temp_c;temp_is_default;tube_mm;tube_is_default;wavelength_nm;absorbance;title;description;raw;sha256`
  - Calcula `sha256` determinista sobre `raw` + campos principales de la lectura.
- `log_raw(line: str) -> None`
  - Append-only en `raw_YYYY-MM-DD.log` (UTF-8).
- `load_today() -> list[CapturedMeasurement]`
  - Lee las capturas del día actual desde `mediciones_YYYY-MM-DD.csv`.

## 6. Propiedad exclusiva de archivos

- **Orquestador (L0)**: `requirements.txt`, `sugarlab/__init__.py`, `sugarlab/models.py`, `sugarlab/ui/__init__.py`, `docs/CONTRATOS.md`, `docs/PLAN_AGENTES.md`, integración final.
- **Líder Núcleo (L1)**: `sugarlab/config.py`, `sugarlab/protocol.py`, `sugarlab/transport.py`, `sugarlab/simulator.py`, `sugarlab/device.py`, `sugarlab/storage.py`, `tests/test_protocol.py`, `tests/test_storage.py`, `tests/test_simulator.py`, `tests/test_device.py`.
- **Líder UI (L1)**: `sugarlab/ui/widgets.py`, `sugarlab/ui/main_window.py`, `main.py`, `tests/test_ui_smoke.py`.
- **Líder QA y Docs (L1)**: `docs/ARQUITECTURA.md`, `docs/PROTOCOLO.md`, `docs/MANUAL_USUARIO.md`, `docs/PRUEBAS.md`, `README.md`, `CHANGELOG.md`.
