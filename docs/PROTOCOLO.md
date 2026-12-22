# Protocolo Serial — SugarLab MVP

Este documento recoge los parámetros de comunicación serial, los formatos de trama soportados por `sugarlab/protocol.py`, las normalizaciones aplicadas, los comandos hacia el polarímetro y los puntos pendientes de confirmación en laboratorio.

## 1. Parámetros seriales reales

Los parámetros se leen desde `config.json` (modelo `AppConfig` en `sugarlab/config.py`) y se aplican en `SerialTransport` (`sugarlab/transport.py`):

| Parámetro (`config.json`) | Valor por defecto | Descripción |
| --- | --- | --- |
| `port` | `"COM6"` | Puerto serial COM del equipo en Windows. |
| `baudrate` | `9600` | Velocidad en baudios (`9600 8N1`). |
| `bytesize` | `8` | Bits de datos. |
| `parity` | `"N"` | Paridad (`N` = ninguna). |
| `stopbits` | `1` | Bits de parada. |
| `xonxoff` | `false` | Control de flujo por software (XON/XOFF). |
| `rtscts` | `false` | Control de flujo por hardware (RTS/CTS). |
| `line_ending` | `""` | Terminador añadido al enviar comandos (`""`, `"\r"`, `"\r\n"`, etc.). |
| `poll_interval_ms` | `1000` | Intervalo de *polling* cuando `cmd_read` efectivo no es `None`. |
| `reconnect_interval_ms` | `3000` | Espera entre reintentos de reconexión automática. |

Comportamiento de *timeouts* y decodificación en `SerialTransport`:
- Al abrir (`SerialTransport.open()`): `timeout=0.5` s y `write_timeout=1.0` s.
- En cada lectura (`SerialTransport.readline(timeout=...)`): actualiza dinámicamente `ser.timeout` si difiere del valor solicitado por `_DeviceWorker` (`0.02`–`0.1` s con *polling*, `0.05` s en escucha pasiva).
- Decodificación: `utf-8` con `errors="replace"` y eliminación de `\r\n` finales (`rstrip("\r\n")`).
- Terminador de escritura: `_DeviceWorker._send_command()` concatena `f"{cmd}{self._line_ending}"` y codifica en `utf-8`.

## 2. Formatos de trama implementados en `sugarlab/protocol.py`

La función principal `parse_line(raw: str) -> ParsedLine` **nunca lanza excepciones**: si `raw` es `None`, no es `str`, está vacío o no coincide con ninguna regla, devuelve `UnknownLine`. En todos los casos conserva `raw` sin los caracteres `\r\n` finales.

Formatos reconocidos en orden de evaluación:

1. **Lectura separada por punto y coma (`;`) → `Reading`**
   - Ejemplo básico:
     ```text
     11.12.2026 15:59;   0.00;   0.000;  23.53; 200.0;589.44;  0.0;
     ```
   - Ejemplo con asteriscos, cero negativo y campos pegados:
     ```text
     11.12.2026 16:00;  -0.00;  -0.002;  20.00*; 200.0*;589.44;-0.3;
     ```
   - Regla: divide por `;`, recorta espacios en cada token, elimina tokens vacíos al inicio y al final (tolera `;` finales), y exige exactamente **7 tokens** (fecha/hora + 6 campos). Permite el campo de tubo vacío (`""` → `tube_mm=None`, `tube_is_default=False`).

2. **Lectura separada por espacios → `Reading`**
   - Ejemplo:
     ```text
     11.12.2026 15:59    0.00    0.000   23.53  200.0 589.44   0.0
     ```
   - Regla: solo se intenta si la línea no contiene `;`. Coincide con un prefijo de fecha/hora seguido de exactamente **6 tokens** separados por espacios. **No** admite tubo vacío en este formato.

3. **Confirmación de longitud de onda aislada → `WavelengthEvent`**
   - Ejemplos: `"589.44"`, `"882.60"`, `"  589.44  \r\n"`.
   - Regla: número decimal positivo opcionalmente terminado en `;` (sin `;` internos), comprendido en el rango `200.0 <= valor <= 2000.0` nm.

4. **Línea estadística o fila sin fecha → `StatsLine`**
   - Ejemplos con etiqueta:
     ```text
     0.00   0.000 23.51        0.0               min
     ```
     Etiquetas reconocidas (insensibles a mayúsculas/minúsculas): `min`, `max`, `mean`, `stdv` (`_STATS_LABELS`).
   - Ejemplo sin fecha y sin etiqueta:
     ```text
     0.00   0.000 23.51 200.0  0.0        589.44
     ```
   - Regla: divide por `;` (descartando vacíos) si contiene `;`, o por espacios en caso contrario. Exige al menos **2 tokens**. Si el último token (en minúsculas) está en `_STATS_LABELS`, lo guarda en `label` y parsea los anteriores como flotantes; de lo contrario `label=None` y parsea todos los tokens.

5. **Línea desconocida o informativa → `UnknownLine`**
   - Ejemplos: `"Serial port COM6 closed"`, `""`, `"   "`, `"### basura ###"`, `"nan"`, `"inf"`, `"12345"`, `"min"`, `";;;;"`, filas con campos numéricos inválidos o asterisco suelto `"*"`.

### Formatos de marca de tiempo admitidos
Según `_TIMESTAMP_PATTERN` en `sugarlab/protocol.py`:
- `DD.MM.YYYY HH:MM` y `DD.MM.YYYY HH:MM:SS`
- `DD/MM/YYYY HH:MM` y `DD/MM/YYYY HH:MM:SS`
- `YYYY-MM-DD HH:MM`, `YYYY-MM-DD HH:MM:SS`, `YYYY-MM-DDTHH:MM`, `YYYY-MM-DDTHH:MM:SS`

## 3. Tabla de columnas de una trama `Reading`

| Índice (0-based) | Campo en `Reading` | Tipo | Unidad | Significado / notas |
| --- | --- | --- | --- | --- |
| `0` | `device_timestamp` | `str` | — | Fecha y hora reportada por el polarímetro (p. ej. `"11.12.2026 15:59"`). |
| `1` | `sugar_z` | `float` | °Z | Grados azúcar. Normalizado `-0.0 → 0.0`. |
| `2` | `angle_deg` | `float` | ° | Ángulo óptico. Normalizado `-0.0 → 0.0`. |
| `3` | `temp_c` | `float` | °C | Temperatura. Admite `*` (`temp_is_default: bool`). |
| `4` | `tube_mm` | `Optional[float]` | mm | Longitud del tubo. Admite `*` (`tube_is_default: bool`). En formato `;` puede venir vacío (`None`). |
| `5` | `wavelength_nm` | `float` | nm | Longitud de onda (p. ej. `589.44` VIS o `882.60` NIR). |
| `6` | `absorbance` | `float` | Abs. | Absorbancia. |

Además, `Reading` almacena `raw: str` (trama original sin `\r\n`) y `received_at: datetime` (marca de tiempo local de recepción en el PC).

### Nota sobre `StatsLine` en tiempo de ejecución
`DeviceController._handle_line()` emite `raw_line` para **todas** las líneas (por lo que las `StatsLine` y `UnknownLine` se muestran en `RawLogPanel` y se guardan en `raw_YYYY-MM-DD.log`), pero solo dispara señales tipadas para `Reading` (`reading_received`) y `WavelengthEvent` (`wavelength_changed`).

## 4. Significado y manejo del asterisco (`*`)

En la salida del polarímetro, un asterisco final en temperatura (`20.00*`) o longitud de tubo (`200.0*`) indica que el equipo reportó un **valor por defecto** en lugar de una lectura medida/configurada dinámicamente.

- **Parser (`_parse_flagged_float`):** detecta `text.endswith("*")`, establece `is_default = True`, recorta el `*` y espacios restantes, y convierte el número restante. Un asterisco solo (`"*"`) no es válido y produce `UnknownLine`.
- **Modelo (`Reading`):** expone `temp_is_default: bool` y `tube_is_default: bool`. En `StatsLine`, `_parse_flagged_float` tolera asteriscos en los tokens, pero solo conserva el valor numérico en `StatsLine.values`.
- **Interfaz (`LiveReadingPanel` y tabla):**
  - En la tarjeta de **Temperatura**, si `temp_is_default` es `True`, se muestra la insignia amarilla `"* Valor por defecto"`.
  - En la tarjeta de **Tubo**, si `tube_is_default` es `True`, se muestra la insignia amarilla `"*"`.
  - En la tabla `"Capturas de hoy"`, ambos valores añaden `*` al final del número cuando el flag es `True` (p. ej. `20.00*`, `200.0*`).
- **CSV (`MeasurementStore`):** guarda las columnas explícitas `temp_is_default` y `tube_is_default` (`True`/`False`) además de la trama cruda `raw`.

## 5. Normalización numérica (`-0.00 → 0.00`)

- **En `sugarlab/protocol.py` (`_normalize_zero` / `_parse_float`):**
  - Solo acepta números que cumplan `_FLOAT_RE` (rechaza cadenas vacías o texto) y sean finitos (`math.isfinite`, rechazando `nan` e `inf`).
  - Convierte `-0.0` a `0.0` para todos los campos numéricos (`sugar_z`, `angle_deg`, `temp_c`, `tube_mm`, `wavelength_nm`, `absorbance`, y valores en `WavelengthEvent`/`StatsLine`).
- **En `sugarlab/ui/widgets.py` (`normalize_zero` / `format_reading_value`):**
  - Antes de formatear en tarjetas o tabla, redondea al número de decimales mostrados y, si el resultado redondeado o textual equivale a `0.0`, fuerza la salida positiva (p. ej. `-0.001` con 2 decimales se muestra como `"0.00"`).

## 6. Comandos hacia el equipo

| Clave en `config.json` | Valor por defecto (real) | Valor en modo `--simulate` (si es `null`) | Estado |
| --- | --- | --- | --- |
| `cmd_wavelength` | `"1"` | `"1"` | **Confirmado en `Demo.mp4`** (atajo `F2`; cambia longitud de onda y responde `589.44` / `882.60`, disparando una lectura fresca para actualizar tarjetas y Excel). |
| `cmd_read` | `"n"` | `"n"` | **Confirmado** (`n` o `a` imprimen lectura **con delimitador**, elegido en el menú del equipo). |
| `cmd_print_plain` | `"p"` | `"p"` | **Confirmado** (imprime lectura **sin delimitador**, formato con espacios). |
| `cmd_reset` | `"0"` | `"0"` | **Confirmado** (hace RESET en el equipo; requiere confirmación explícita `Yes` en la UI). |

> **Parámetros seriales confirmados** en la utilidad S+H **P346 Dump**: **`9600` baudios, `8` bits, paridad `none`, `1` bit de parada** (`9600 8N1`). La herramienta *Finde COM-Schnittstellen* de S+H detectó **`COM4 Ok`** y **`COM6 Ok`** (seleccionable en la barra superior de la app según la PC). Se incluye `config.example.json` como respaldo del perfil.

### Comportamiento del código
- **`cmd_read = "n"` y `poll_enabled`:**
  - Con la casilla **Lectura en vivo** activa (`poll_enabled = true`), `DeviceController` envía `"n"` cada `poll_interval_ms` (1000 ms por defecto). Puede pausarse en caliente desde la UI.
  - Pulsar **Leer con delimitador (`F6`)** envía `"n"` manualmente. Si `cmd_read` se configura manualmente en `null`, emite error `"Configure cmd_read en config.json."` sin enviar bytes.
- **`cmd_print_plain = "p"`:**
  - Pulsar **Leer sin delimitador (`F7`)** envía `"p"` manualmente. Si es `null`, emite error `"Configure cmd_print_plain en config.json."`.
- **`cmd_reset = "0"`:**
  - El botón **Reset** (sin atajo de teclado) exige confirmación explícita (`No` por defecto). Solo si el operador elige `Yes`, `DeviceController.send_reset()` envía `"0"`.
  - Si un administrador deshabilita el reset poniendo `"cmd_reset": null` en `config.json`, `send_reset()` **no envía ningún byte**, emite `error("Configure cmd_reset en config.json antes de usar Reset.")` y devuelve `False`, mostrando la advertencia `"Reset no enviado"`.
- **Modo simulador (`--simulate`):**
  - `SimulatorTransport` responde a `"n"` y `"a"` con formato delimitado (`;`), a `"p"` con formato espacios, a `"x"` alternando `589.44 ↔ 882.60` y a `"0"` poniendo valores a `0.0`.

## 7. Pendientes de protocolo en laboratorio

1. **Captura y validación de trama con `ATR-P` / `Brix`:** aún no se dispone de tramas reales del refractómetro/módulo `ATR-P` o columnas de `Brix` en el parser actual.
2. **Confirmar `line_ending`:** validar en el equipo físico si `x`, `n`, `a`, `p`, `0` requieren `""`, `"\r"` o `"\r\n"`.
3. **Confirmar si se requiere tratamiento especial para `StatsLine`:** actualmente se registran en el log crudo (`raw_YYYY-MM-DD.log` y `RawLogPanel`), pero no se muestran en tabla ni tarjetas separadas.
