# Plan de Orquestación Jerárquica de Agentes — SugarLab MVP

## Estructura jerárquica

```text
L0 Orquestador (Integración, contratos, verificación final)
├── L1 Líder Núcleo
│   ├── L2 Worker Parser (protocol.py + test_protocol.py)
│   ├── L2 Worker Transporte/Simulador/Device (transport.py, simulator.py, device.py + tests)
│   └── L2 Worker Almacenamiento/Config (config.py, storage.py + test_storage.py)
├── L1 Líder UI
│   └── (ui/widgets.py, ui/main_window.py, main.py + test_ui_smoke.py)
└── L1 Líder QA y Documentación
    ├── L2 Tester (revisión de pruebas, brechas, checklist de alcance)
    └── L2 Redactor Técnico (ARQUITECTURA, PROTOCOLO, MANUAL_USUARIO, PRUEBAS, README)
```

## Reglas de coordinación
- Todos operan en el mismo workspace (`inherit`) con **propiedad exclusiva de archivos**.
- Ningún agente modifica `sugarlab/models.py` ni archivos ajenos; cualquier cambio de contrato se solicita al Orquestador (L0).
- Idioma: **español** para UI y documentación; **inglés** para código e identificadores.
- Cada subagente reporta a su padre: archivos creados/modificados, comandos de verificación corridos y salida resumida, y problemas abiertos.

## Fases de ejecución
1. **Fase 0 — Preparación (L0):** venv, dependencias (`PySide6`, `pyserial`, `pytest`), `models.py`, `docs/CONTRATOS.md`, `docs/PLAN_AGENTES.md`.
2. **Fase 1 — Construcción en paralelo (L1 Núcleo + L1 UI):** implementación desacoplada contra `models.py` y pruebas unitarias/smoke.
3. **Fase 2 — Integración (L0):** integración de `main.py` ↔ `DeviceController` ↔ `MeasurementStore`, suite `pytest` completa y arranque de simulador.
4. **Fase 3 — QA y Documentación (L1 QA/Docs):** documentación técnica/usuario, revisión de brechas contra alcance del MVP.
5. **Fase 4 — Cierre (L0):** verificación final, `CHANGELOG.md` v0.1.0 y reporte al usuario.
