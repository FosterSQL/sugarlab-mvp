# SugarLab MVP

Aplicación de escritorio en Python 3.13 + PySide6 para capturar, visualizar y almacenar lecturas del polarímetro vía puerto serial RS-232/COM, diseñada para operación diaria ágil en laboratorio con registro diario *append-only* y trazabilidad con SHA-256.

## Alcance del MVP

**Incluido (`v0.1.5`):**
- Conexión serial configurable (`9600 8N1` por defecto, confirmado en software Schmidt + Haensch P346; puertos detectados `COM4`/`COM6`) con buffer de líneas completas, reconexión automática y modo simulador (`--simulate`).
- Parser defensivo para tramas separadas por `;`, espacios, eventos de longitud de onda (`589.44` / `882.60` nm) y líneas estadísticas (`min`, `max`, `mean`, `stdv`) o sin fecha.
- Interfaz PySide6 en español (tema `Fusion` compatible con Windows 11 Modo Oscuro) con tarjetas en vivo, detección de valores por defecto (`*`), normalización de `-0.00 → 0.00`, casilla **Lectura en vivo** (con prompt **`Iniciar lectura`** al conectar en modo manual), y captura rápida (`Enter` en campos de texto / `F5`).
- Comandos del equipo: **Cambiar λ (`F2`, envía `'1'`)** con refresco automático de lectura y registro en serial/Excel (`wavelength_nm`), **Leer con delimitador (`F6`, envía `'n'`; el equipo también admite `'a'`)**, **Leer sin delimitador (`F7`, envía `'p'`)** y **Reset (envía `'0'`, con diálogo de confirmación obligatorio `No` por defecto)**.
- Persistencia diaria *append-only* en `mediciones_YYYY-MM-DD.csv` (codificación `utf-8-sig` al crear, separador `,` compatible con Excel en México/LatAm/US y autodetección de `;`) con hash SHA-256 por captura y log crudo diario `raw_YYYY-MM-DD.log` (UTF-8).
- Suite automatizada de **85 pruebas** con `pytest` (incluyendo pruebas *smoke* de UI en modo `offscreen`).

**Fuera de alcance en este MVP:**
- Impresión directa.
- Ethernet / comunicación de red.
- Base de datos empresarial.
- Generación directa de archivos `.xlsx` (Excel nativo).
- Fórmulas de pago al cañero.

## Requisitos

- Windows (el botón **Abrir carpeta** usa `os.startfile`).
- Python 3.13.
- Dependencias listadas en `requirements.txt`:
  - `PySide6>=6.6`
  - `pyserial>=3.5`
  - `pytest>=8.0`

## Instalación

Desde la carpeta `sugarlab_mvp`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Ejecución

- **Modo real (polarímetro conectado por puerto COM):**
  ```powershell
  python main.py
  ```
- **Modo simulador (sin equipo físico; conecta automáticamente a `SIMULADOR`):**
  ```powershell
  python main.py --simulate
  ```

## Configuración y carpeta de guardado

- **Archivo de configuración:** `config.json` en la raíz de `sugarlab_mvp/` ya viene incluido con el perfil real del equipo (y `config.example.json` sirve como copia de respaldo si necesitas restaurarlo). Define puerto (`COM6`, o `COM4` según la PC), parámetros seriales (`9600 8N1` sin handshake), intervalos de *polling*/reconexión, terminador de línea y comandos:
  - `cmd_wavelength`: `"1"` (atajo `F2`; cambia λ entre `589.44` y `882.60` nm y solicita una lectura fresca para registrar la nueva onda).
  - `cmd_read`: `"n"` (confirmado; imprime con delimitador; el equipo también admite `"a"`).
  - `cmd_print_plain`: `"p"` (confirmado; imprime sin delimitador).
  - `poll_enabled`: `true` (activa/desactiva desde la casilla **Lectura en vivo**).
  - `cmd_reset`: `"0"` (confirmado; solo se envía tras confirmar `Sí` en el diálogo de seguridad).
- **Carpeta de guardado por defecto:** `Mediciones` (ruta relativa dentro de la carpeta del proyecto; se crea automáticamente al iniciar y puede cambiarse desde la UI con **Carpeta de guardado…**, persistiendo ruta relativa cuando está dentro del proyecto).

## Estructura del proyecto

```text
sugarlab_mvp/
├── main.py                  # Punto de entrada CLI (--simulate)
├── config.json              # Perfil real del equipo (serial, comandos y carpeta)
├── config.example.json      # Copia de respaldo del perfil del equipo
├── pytest.ini               # Configuración de pytest (pythonpath = ., testpaths = tests)
├── requirements.txt         # Dependencias Python
├── CHANGELOG.md             # Registro de cambios
├── README.md                # Este archivo
├── docs/
│   ├── ARQUITECTURA.md      # Capas, hilos, decisiones técnicas y alcance
│   ├── PROTOCOLO.md         # Tramas, columnas, *, normalización y pendientes
│   ├── MANUAL_USUARIO.md    # Guía paso a paso para el laboratorista
│   ├── PRUEBAS.md           # Estrategia y resultados de pruebas
│   ├── CONTRATOS.md         # Contratos compartidos entre módulos
│   └── PLAN_AGENTES.md      # Plan de orquestación del proyecto
├── sugarlab/
│   ├── __init__.py          # Versión (__version__ = "0.1.0")
│   ├── models.py            # Dataclasses inmutables, enum y Transport ABC
│   ├── config.py            # AppConfig (carga/guardado JSON)
│   ├── protocol.py          # Parser defensivo parse_line()
│   ├── transport.py         # SerialTransport y list_ports()
│   ├── simulator.py         # SimulatorTransport (thread-safe)
│   ├── device.py            # DeviceController y _DeviceWorker (QThread)
│   ├── storage.py           # MeasurementStore (CSV + raw log + SHA-256)
│   └── ui/
│       ├── __init__.py
│       ├── widgets.py       # Tarjetas KPI, indicador, badge simulación, log crudo
│       └── main_window.py   # Ventana principal PySide6 y atajos
└── tests/
    ├── conftest.py          # Configura QT_QPA_PLATFORM=offscreen y QApplication
    ├── test_protocol.py
    ├── test_simulator.py
    ├── test_storage.py
    ├── test_device.py
    └── test_ui_smoke.py
```

## Documentación

- **[Documentación Técnica Completa (Word .docx — Estándar IEEE/ISO)](docs/Documentacion_Tecnica_SugarLab_MVP.docx)**
- [Arquitectura](docs/ARQUITECTURA.md)
- [Protocolo serial](docs/PROTOCOLO.md)
- [Manual de usuario](docs/MANUAL_USUARIO.md)
- [Pruebas](docs/PRUEBAS.md)
- [Contratos](docs/CONTRATOS.md)
- [Changelog](CHANGELOG.md)

## Pruebas

Desde la carpeta `sugarlab_mvp` (con `.venv` activo):

```powershell
pytest
```

La suite recolecta **85 pruebas** (`test_device.py`, `test_protocol.py`, `test_simulator.py`, `test_storage.py`, `test_transport.py` y `test_ui_smoke.py`) y configura automáticamente `QT_QPA_PLATFORM=offscreen` en `tests/conftest.py`.
