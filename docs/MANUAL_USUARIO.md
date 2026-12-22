# Manual de Usuario — SugarLab MVP

Guía práctica paso a paso para operar SugarLab MVP en el laboratorio.

## 1. Requisitos e inicio de la aplicación

Necesita una PC con Windows, Python 3.13 y el entorno virtual `.venv` ya instalado (consulte `README.md` si es la primera vez que lo instala).

Abra una terminal en la carpeta `sugarlab_mvp`, active el entorno virtual y ejecute:

- **Modo real (conectado al polarímetro):**
  ```powershell
  .\.venv\Scripts\Activate.ps1
  python main.py
  ```
- **Modo simulador (para capacitación o pruebas sin equipo físico):**
  ```powershell
  .\.venv\Scripts\Activate.ps1
  python main.py --simulate
  ```
  En modo simulador aparecerá una etiqueta naranja **`MODO SIMULACIÓN`** en la barra superior, el título de la ventana mostrará `[SIMULACIÓN]` y la aplicación se conectará automáticamente al puerto virtual **`SIMULADOR`**. No se envía tráfico a ningún puerto serial físico.

## 2. Conectar y desconectar el puerto COM

En la barra superior encontrará el indicador de estado (punto de color + texto: `Desconectado`, `Conectando…`, `Conectado` o `Error`), el selector **Puerto**, el botón **Refrescar** y el botón **Conectar / Desconectar**.

1. Cierre cualquier otro programa que pueda estar usando el puerto serial (por ejemplo **Hercules** o **Aquisys2**).
2. Si conectó el cable USB-serial después de abrir la aplicación, pulse **Refrescar**.
3. Seleccione el puerto correspondiente (por defecto `COM6`).
4. Pulse **Conectar**.
   - Cuando se conecte en modo real con un puerto distinto al anterior, SugarLab guardará automáticamente ese puerto en `config.json` para la próxima vez.
   - Si el cable se desconecta o el puerto falla, el indicador cambiará a **Error** y el sistema reintentará reconectar automáticamente cada **3 segundos** (`reconnect_interval_ms = 3000` por defecto).
5. Para finalizar la sesión, pulse **Desconectar** (o cierre la ventana; la aplicación desconecta de forma segura antes de salir).

> **Nota sobre velocidad y parámetros seriales:** la ventana no tiene controles para cambiar `baudrate` (`9600`), bits de datos (`8`), paridad (`N`), bits de parada (`1`), ni control de flujo (`xonxoff`/`rtscts`). Esos valores vienen preconfigurados para el equipo (`9600 8N1`) y solo deben editarse en `config.json` si el soporte técnico lo indica.

## 3. Leer las tarjetas en vivo

En el panel **Lectura en vivo** verá 6 tarjetas con la última lectura recibida:

- **Sugar (°Z)** (tarjeta grande azul a la izquierda): valor principal en grados azúcar (2 decimales).
- **Ángulo óptico (°)**: ángulo en grados (3 decimales).
- **Temperatura (°C)**: temperatura reportada (2 decimales).
- **Tubo (mm)**: longitud del tubo (1 decimal; muestra `—` si la trama no incluye este dato).
- **Longitud de onda (nm)**: muestra el valor (2 decimales) y cambia de color según el modo:
  - Etiqueta **`VIS`** (azul) cuando la longitud de onda es menor a `700.0` nm (por ejemplo `589.44` nm).
  - Etiqueta **`NIR`** (morada) cuando es mayor o igual a `700.0` nm (por ejemplo `882.60` nm).
- **Absorbancia (Abs.)**: absorbancia (1 decimal).

En la parte superior del panel también verá:
- El aviso amarillo **`Sin lectura reciente — conecte el equipo o solicite lectura`** mientras no llegue la primera medición (pasa a **`Lectura recibida`** en verde al recibir datos).
- **`Fecha/hora equipo`**: marca de tiempo enviada por el polarímetro.

### ¿Qué significa el asterisco `*`?
Si el equipo envía un valor por defecto en lugar de un valor medido o configurado dinámicamente:
- En **Temperatura** aparece la insignia amarilla **`* Valor por defecto`**.
- En **Tubo** aparece la insignia amarilla **`*`**.
- En la tabla de **Capturas de hoy**, el número también se muestra con `*` al final (por ejemplo `20.00*` o `200.0*`).

> Los valores en cero negativo que envía el equipo (como `-0.00`) se muestran automáticamente como `0.00` para evitar confusiones.

## 4. Capturar y guardar una medición

El botón **`Capturar y Guardar (Enter / F5)`** permanece deshabilitado hasta recibir la primera lectura del equipo.

1. Opcionalmente escriba un **Título de la muestra** (por ejemplo `Tanque 1 — lote 42`) y una **Descripción / observaciones**.
2. Para guardar la lectura actual puede usar cualquiera de estas tres formas:
   - Hacer clic en **`Capturar y Guardar (Enter / F5)`**.
   - Presionar **`Enter`** mientras el cursor está en el campo **Título de la muestra** o **Descripción / observaciones**.
   - Presionar **`F5`** desde cualquier parte de la ventana.
3. La captura se guarda al instante en el archivo CSV del día, aparece en la **primera fila** de la tabla **Capturas de hoy**, se incrementa el contador de capturas, se limpian los campos de texto y el cursor vuelve automáticamente al campo de título para agilizar la siguiente muestra.

## 5. Cambiar longitud de onda (`λ`)

- Haga clic en **`Cambiar λ (F2)`** o presione la tecla **`F2`** (disponible cuando el equipo está conectado).
- Esto envía el comando configurado en `cmd_wavelength` (**`"1"`** por defecto, confirmado en `Demo.mp4` para alternar entre `589.44` nm VIS y `882.60` nm NIR).
- El envío (`TX → '1'`) y la confirmación del equipo (`589.44` / `882.60`) aparecen en el **Log crudo serial**, se solicita automáticamente una lectura actualizada y la longitud de onda activa queda guardada en la columna `wavelength_nm` del CSV en Excel.

## 6. Leer datos del equipo (`F6`, `F7` y Lectura en vivo)

- **Casilla `Lectura en vivo` (barra superior):** cuando está marcada, el programa solicita lecturas automáticamente cada segundo enviando `"n"` (`cmd_read`). Si la desmarca antes de pulsar **Conectar**, al conectarse aparecerá el cuadro **`Iniciar lectura`** para elegir si desea tomar una lectura inmediata o quedar en espera manual (`F6` / `F7`); la preferencia se guarda en `config.json`.
- **`Leer con delimitador (F6)`:** envía **`"n"`** al equipo (el delimitador se configura en el menú del equipo; el equipo también acepta `"a"`).
- **`Leer sin delimitador (F7)`:** envía **`"p"`** al equipo para recibir la lectura en formato con espacios.

> Nota sobre el puerto serial: la configuración confirmada del equipo es **`9600 8N1` sin handshake**. En la PC del laboratorio pueden aparecer **`COM4`** o **`COM6`**; elija el puerto correcto en la lista desplegable superior. Si alguna vez se borra `config.json`, copie `config.example.json` como `config.json`.

## 7. Reset del equipo

El botón rojo **`Reset`** no tiene atajo de teclado para evitar pulsaciones accidentales.

1. Haga clic en **`Reset`**.
2. Aparecerá el cuadro de confirmación **`Confirmar Reset`**: *"¿Seguro que desea enviar RESET al equipo?"*.
3. El botón seleccionado por defecto es **`No`**. Si presiona `Enter` o `Esc` por error, el reset **se cancela**.
4. Solo si hace clic explícitamente en **`Yes`**, la aplicación enviará el comando configurado en `cmd_reset` (**`"0"`** por defecto):
   - **En modo real y simulador:** envía `"0"` al equipo para ejecutar el reset (en el simulador pone a cero `°Z`, ángulo y absorbancia conservando temperatura y longitud de onda).
   - **Si se desactiva en configuración (`"cmd_reset": null`):** no se envía ningún comando y aparece una advertencia **`Reset no enviado`**.

## 8. Carpeta de guardado

Por defecto, los archivos se guardan de forma relativa dentro de la propia carpeta del proyecto:

```text
./Mediciones
```

(Se crea automáticamente si no existe, sin depender de rutas fijas de ninguna computadora.)

En la barra **Carpeta de guardado:**
- **`Carpeta de guardado…`**: abre un selector para elegir otra carpeta. La nueva ruta queda guardada en `config.json` y la tabla se recarga mostrando las capturas del día presentes en esa carpeta.
- **`Abrir carpeta`**: abre la carpeta actual directamente en el Explorador de Windows.

## 9. Revisar la tabla, abrir el CSV en Excel y ver el log crudo

### Tabla "Capturas de hoy"
- Muestra las capturas del día en **solo lectura** (la medición más reciente aparece arriba).
- Columnas: `Hora guardado`, `Fecha equipo`, `°Z`, `Ángulo (°)`, `Temp (°C)`, `Tubo (mm)`, `λ (nm)`, `Abs.`, `Título`, `Descripción`, `SHA-256`.
- La columna `SHA-256` muestra los primeros 10 caracteres del código de integridad; si pasa el ratón sobre esa celda verá el hash completo de 64 caracteres.

### Abrir el CSV en Excel
Dentro de la carpeta de guardado encontrará un archivo diario llamado `mediciones_YYYY-MM-DD.csv` (por ejemplo `mediciones_2026-12-19.csv`).
- El archivo se crea con codificación `utf-8-sig` (UTF-8 con BOM) y separador **punto y coma (`;`)** para que Excel muestre correctamente acentos (`°Z`, `Título`, `Descripción`) y separe las columnas automáticamente al abrirlo en configuraciones regionales en español.
- El archivo es **solo de adición** (*append-only*): cada nueva captura se agrega al final sin sobrescribir las anteriores.

### Consultar el log crudo y la integridad
- **En pantalla:** haga clic en la barra colapsable **`Log crudo serial (N líneas)`** en la parte inferior de la ventana para desplegar las últimas **500 líneas** recibidas (con hora local `[HH:MM:SS]`). El botón **`Limpiar log`** solo limpia la vista en pantalla; **no** borra el archivo en disco.
- **En disco:** todas las tramas crudas recibidas quedan guardadas día por día en `raw_YYYY-MM-DD.log` (UTF-8) dentro de la misma carpeta de guardado.
- **Sobre el hash SHA-256:** el código SHA-256 se calcula y guarda en la columna `sha256` del CSV al momento de capturar cada medición (calculado sobre la trama cruda y los valores de la lectura). Actualmente la aplicación **no** revalida automáticamente los hashes al volver a abrir la tabla al día siguiente; el hash sirve como registro verificable para auditoría.

## 10. Problemas frecuentes

| Problema | Causa probable | Solución |
| --- | --- | --- |
| No se puede abrir `COM6` (error en barra superior o estado `Error`) | El puerto está ocupado por otro programa o el cable USB-serial se desconectó. | Cierre programas como **Hercules** o **Aquisys2**, verifique el cable, pulse **Refrescar** y vuelva a pulsar **Conectar**. |
| El botón **`Capturar y Guardar (Enter / F5)`** está deshabilitado | Todavía no ha llegado ninguna lectura válida desde el equipo. | Verifique que el estado sea `Conectado`, despliegue **Log crudo serial** para comprobar si llegan tramas y confirme el modo del equipo. |
| Al pulsar **`Leer con delimitador (F6)`** o **`Leer sin delimitador (F7)`** no llega respuesta | El equipo no está en modo `Remote`, el cable está desconectado o el equipo requiere salto de línea (`\r` / `\r\n`). | Verifique el modo `Remote` en pantalla del equipo, revise **Log crudo serial** y, si hace falta, pruebe `"line_ending": "\r"` en `config.json`. |
| Aparece **`Reset no enviado`** al confirmar Reset | `cmd_reset` fue deshabilitado (`null`) en `config.json` o el equipo se desconectó. | Verifique que el equipo esté `Conectado` y que `"cmd_reset": "0"` esté presente en `config.json`. |
| Se ven datos aleatorios y una etiqueta naranja `MODO SIMULACIÓN` | La aplicación se inició con `--simulate`. | Cierre la ventana e inicie normalmente con `python main.py` para usar el polarímetro real. |
| Al pulsar **`Abrir carpeta`** no abre el explorador | Función implementada mediante `os.startfile`, disponible directamente solo en Windows. | Abra manualmente la ruta que aparece en el cuadro **Carpeta de guardado:**. |
