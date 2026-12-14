# DM32 Hotspot Web

Interfaz web en español para configurar y operar un hotspot con el Baofeng DM-32UV, firmware OpenDMR y MMDVMHost. Permite ajustar la estación y los parámetros del módem, administrar el archivo INI de MMDVMHost, elegir cómo conectar el radio y revisar el estado y los registros.

La aplicación no instala ni compila el firmware, no modifica el codeplug y no reemplaza MMDVMHost ni sus gateways. El programa controla el host que el usuario ya tiene instalado, o puede comunicarse directamente con el radio mediante Web Serial en un navegador compatible.

## Funciones

- Panel de estado para el host, radio, red y datos de estación.
- Conexión directa al DM-32UV por USB mediante Web Serial: consulta la versión del módem, configura frecuencia simplex, potencia RF y Color Code, selecciona DMR y mantiene activa la sesión.
- Alternativa de operación local: enumera puertos serie sin abrirlos, comprueba disponibilidad y permisos, y permite iniciar, detener o reiniciar un MMDVMHost instalado.
- Formularios para callsign, DMR ID, frecuencia, parámetros UART y niveles del módem.
- Configuración de DMR y secciones de D-Star, System Fusion/YSF, M17, P25 y NXDN. Configurar estos protocolos no instala sus gateways ni garantiza que estén disponibles en la instalación.
- Editor de `MMDVMHost.ini` con importación, descarga y validación de campos administrados.
- Perfiles de configuración locales, con opción para importar y exportar JSON.
- Diagnóstico del ejecutable, INI, puerto serie, permisos y conflictos de puerto.
- Registros en vivo cuando se usa el servidor local; filtros, búsqueda y exportación a TXT o CSV.
- Búsqueda de maestros BrandMeister y posibilidad de agregar servidores manualmente. La lista dinámica necesita Internet.
- Consulta y caché local de la base `user.csv` de RadioID para identificar usuarios en los registros. La primera descarga necesita Internet.
- Interfaz adaptable con tema claro u oscuro y traducciones al español, inglés, portugués, alemán, francés e italiano.
- Modo de simulación para explorar la interfaz y probar la gestión de configuración sin abrir un puerto ni iniciar MMDVMHost.

## Requisitos

- Python 3.10 o posterior para ejecutar el servidor local.
- MMDVMHost instalado para usar las funciones de inicio, detención y registros del proceso. La aplicación no lo incluye.
- Cable USB de programación del DM-32UV, controlador USB-serial correspondiente y permisos del sistema para acceder al puerto.
- Para conexión directa desde el navegador: Chrome, Edge u Opera con Web Serial y un origen seguro, como `localhost` o un sitio HTTPS. Firefox y Safari no ofrecen la API Web Serial que usa esta interfaz.
- Linux, macOS o Windows. Los nombres de puerto suelen ser `/dev/ttyUSB…` o `/dev/ttyACM…` en Linux, `/dev/cu.…` en macOS y `COM…` en Windows.

El servidor y la interfaz usan Python estándar; `pyserial` es una dependencia opcional que ayuda a descubrir puertos. Si no está disponible, el servidor intenta enumerarlos con las funciones del sistema.

## Instalación y ejecución local

### Linux y macOS

Desde una terminal, entra en la carpeta del proyecto y ejecuta:

```sh
./install.sh
./run.sh
```

Abre <http://127.0.0.1:8765>. El servidor escucha solo en el equipo local. Para cerrarlo, pulsa `Ctrl+C` en la terminal.

Si el sistema no permite ejecutar los scripts, puedes iniciar directamente el servidor:

```sh
python3 -m pip install --user -r requirements.txt
python3 backend/app.py
```

### Windows

Abre una ventana de Símbolo del sistema en la carpeta del proyecto y ejecuta:

```bat
install.bat
run.bat
```

Abre <http://127.0.0.1:8765>. También puedes usar PowerShell con:

```powershell
py -m pip install --user -r requirements.txt
py backend\app.py
```

Para detener el servidor, pulsa `Ctrl+C` en la ventana donde está ejecutándose.

## Primer inicio y configuración

1. En el DM-32UV, selecciona **General options → Hotspot → MMDVM** y conecta el cable USB de programación.
2. En **Radio / USB**, busca el puerto serie. En la conexión directa por navegador, pulsa **Conectar cable (Web Serial)** y selecciona el dispositivo en el diálogo del navegador.
3. En **Estación y módem**, introduce tu callsign y DMR ID, configura la ruta absoluta del ejecutable MMDVMHost (para el modo local) y la ruta del INI si quieres usar una ubicación propia.
4. En **Protocolos y Red**, configura la frecuencia simplex, el Color Code y los parámetros que correspondan a tu MMDVMHost y gateway. En este modo de hotspot, RX y TX usan la misma frecuencia.
5. Guarda los cambios y revisa **Diagnóstico**. Para la conexión directa, pulsa **Conectar Hotspot al radio**. Para el modo local, confirma el inicio de MMDVMHost en **Inicio**.
6. Para terminar, pulsa **Detener**. En conexión directa, esto cierra la conexión Web Serial; en el modo local, detiene el proceso de MMDVMHost que inició la aplicación.

El inicio puede habilitar transmisión RF. Comprueba frecuencia, Color Code, niveles y normativa aplicable antes de confirmar.

## Dos modos de conexión

### Con el servidor local y MMDVMHost

El backend de Python ofrece la interfaz y servicios locales en `127.0.0.1:8765`. Puede guardar el INI, comprobar el puerto y administrar el proceso de MMDVMHost indicado en la configuración. El puerto serie lo abre MMDVMHost; la aplicación no lo abre en paralelo. Cierra CPS u otros programas que estén usando el puerto antes de iniciar el host.

En Linux, si no tienes permiso de acceso al dispositivo, agrega tu usuario al grupo que corresponda (`dialout` en Ubuntu/Debian/Fedora o `uucp` en Arch) y vuelve a iniciar sesión. En macOS, revisa los permisos y el controlador USB-serial. En Windows, localiza el número COM en el Administrador de dispositivos.

### Directamente desde la interfaz con Web Serial

La interfaz puede abrir el puerto desde Chrome, Edge u Opera y enviar al módem las tramas de versión, frecuencia, configuración y modo DMR. La autorización del puerto se concede en el diálogo del navegador. No hace falta MMDVMHost para esta conexión directa, aunque el editor de configuración y otros datos pueden seguir siendo útiles.

Si visitas la página estática publicada en GitHub Pages, podrás usar las funciones que funcionan en el navegador, incluida la conexión Web Serial en un navegador compatible. GitHub Pages solo aloja los archivos estáticos: no ejecuta el backend Python, no inicia MMDVMHost y no proporciona registros del proceso. Para esas funciones, ejecuta el servidor local y abre la dirección `127.0.0.1`.

### Simulación

```sh
./run.sh --simulate
# Windows: run.bat --simulate
```

También puedes iniciar `python3 backend/app.py --simulate`. La simulación del backend permite probar la interfaz, la configuración y los perfiles; no abre el puerto serie ni ejecuta MMDVMHost. Se indica claramente en el panel.

## Crear paquetes web y offline

El script de compilación genera una página para hosting estático, un HTML único y un ZIP con la aplicación:

```sh
python3 build.py
```

El resultado queda en `dist/`:

- `dist/web/`: archivos para hosting estático o GitHub Pages.
- `dist/offline/dm32-hotspot-web-offline.html`: página que se puede guardar y abrir sin el backend.
- `dist/dm32-hotspot-web-offline-pack.zip`: paquete con los archivos de la aplicación para instalación local.

La compilación ejecuta las pruebas automatizadas antes de crear los paquetes. La página offline conserva ajustes en el almacenamiento del navegador. Para funciones que dependen de Python, ejecuta el servidor local en vez de abrir el HTML directamente.

## Configuración, perfiles y datos guardados

Por defecto, los datos de la aplicación se guardan en:

- Linux: `~/.config/dm32-hotspot-web/`
- macOS: `~/Library/Application Support/dm32-hotspot-web/`
- Windows: `%APPDATA%\dm32-hotspot-web\`

Si defines `XDG_CONFIG_HOME`, se usa `${XDG_CONFIG_HOME}/dm32-hotspot-web` en cualquier sistema. El archivo INI predeterminado es `MMDVMHost.ini` dentro de esa carpeta. Puedes cambiar la ubicación del ejecutable y del INI desde **Estación y módem**. También se pueden definir `DM32_MMDVMHOST` y `DM32_MMDVM_CONFIG` como variables de entorno.

Antes de reemplazar un INI existente, el servidor crea una copia con sufijo `.bak-AAAAmmdd-HHMMSS`. Al guardar se conservan las secciones y claves que la aplicación no administra (por ejemplo `[MQTT]` o claves extra dentro de secciones conocidas); los comentarios y el orden original no se conservan. Los perfiles y ajustes locales se conservan al cerrar la aplicación. En modo navegador/estático, los datos se guardan en el almacenamiento del navegador de ese equipo y perfil; exporta tus perfiles JSON para conservarlos o moverlos.

La contraseña de BrandMeister que se escriba en el formulario se guarda en el almacenamiento local del navegador; al usar el backend, también se conserva en la configuración local de la aplicación. El campo aparece enmascarado. Sin embargo, el backend de esta versión no escribe una clave `Password` en el INI que genera: el parser de MMDVMHost revisado no reconoce de forma compatible esa opción para `[DMR Network]`. Por lo tanto, la presencia del campo no configura por sí sola la autenticación de BrandMeister. Consulta [el análisis técnico](docs/ANALISIS_TECNICO.md) y configura DMRGateway u otro componente compatible según su propia documentación.

## Límites y notas de compatibilidad

- La aplicación configura MMDVMHost y puede enviar comandos básicos al módem por Web Serial. No programa el firmware ni el codeplug, y no controla CPS.
- La conexión directa por Web Serial pone el módem en modo DMR. El firmware OpenDMR del DM-32UV solo implementa hotspot MMDVM en DMR: su comando `SET_MODE` rechaza YSF, P25, NXDN, D-Star y M17. Esos modos funcionan en el radio por aire, pero no a través del hotspot; para usarlos con MMDVMHost hace falta un módem que los soporte.
- En modo hotspot el DM-32UV trabaja en simplex y solo sobre el timeslot 2. Deja **Slot 1 desactivado** y **Slot 2 activado** en la red DMR.
- El firmware rechaza las bandas de satélites **145.8–146.0 MHz** y **435–438 MHz** (responde NAK a `SET_FREQ`), lo que puede impedir que MMDVMHost arranque. Usa por ejemplo **438.800 MHz** o **433.500 MHz**.
- La interfaz incluye un desplegable con **10 frecuencias UHF** ya verificadas contra el firmware: 430.100, 430.500, 431.000, 432.000, 433.100, 433.900, 434.100, 434.500, 438.100 y 438.800 MHz.
- Probado contra un DM-32UV con firmware **OpenGD77_HS v0.1.18** (protocolo MMDVM 1); OpenDMR implementa el mismo protocolo y configuración de hotspot.
- La aplicación no certifica una matriz de versiones de MMDVMHost o firmware. Revisa el diagnóstico y los registros con tu instalación concreta.
- La detección del puerto no basta para afirmar que existe comunicación con el radio. El panel y el diagnóstico distinguen entre dispositivo detectado, proceso iniciado y comunicación comprobada.
- La búsqueda de servidores BrandMeister y la descarga/actualización de `user.csv` necesitan Internet. La interfaz puede usar datos almacenados en caché cuando la red no está disponible.
- La conexión a BrandMeister requiere una configuración de red/gateway compatible. En particular, este administrador no configura una contraseña en una clave INI que el parser revisado no admite.
- El proceso se inicia solo después de una acción explícita. Si ya hay otro MMDVMHost activo o el puerto está ocupado, la aplicación bloquea el inicio para evitar que dos programas intenten usarlo a la vez.

## Solución de problemas

| Problema | Qué revisar |
| --- | --- |
| No aparece el puerto | Conecta el cable de programación, comprueba el controlador USB-serial y pulsa **Buscar puertos**. En Web Serial, autoriza el dispositivo en el navegador. |
| Web Serial no está disponible | Usa Chrome, Edge u Opera en `localhost` o en una página HTTPS. |
| Permiso denegado en Linux | Agrega el usuario a `dialout` o `uucp`, según la distribución, y vuelve a iniciar sesión. |
| Puerto ocupado | Cierra CPS, otra instancia de MMDVMHost o cualquier programa que tenga abierto el mismo puerto. |
| MMDVMHost no arranca | Comprueba que la ruta al ejecutable y la ruta del INI sean absolutas, que el INI pase la validación y que el dispositivo exista y tenga permisos. Revisa **Registros** y **Diagnóstico**. |
| No conecta a la red DMR | Revisa gateway, host, puertos y log de MMDVMHost. La aplicación no puede confirmar la red con el host detenido y no reemplaza la configuración de DMRGateway. |
| GitHub Pages no muestra estado del host | Es el comportamiento esperado: Pages sirve la interfaz estática. Inicia el backend local para administrar MMDVMHost y ver sus eventos en vivo. |

## Desarrollo y comprobaciones

Ejecutar la suite unitaria:

```sh
python3 -m unittest discover -s tests -v
```

Las pruebas cubren validación del INI, frecuencia simplex, Color Code, preservación de mayúsculas, copias de seguridad, secciones multiprotocolo y ocultamiento de contraseñas en los registros. No requieren un radio ni transmiten RF.

Versión del backend:

```sh
python3 backend/app.py --version
```

## Estructura del repositorio

```text
backend/app.py          Servidor local, API, configuración, diagnóstico y control de MMDVMHost
frontend/index.html     Interfaz web autocontenida, Web Serial y modo estático/offline
docs/ANALISIS_TECNICO.md Compatibilidad revisada, protocolo y limitaciones
tests/test_app.py       Pruebas unitarias del backend y del INI
install.sh              Instalación en Linux y macOS
install.bat             Instalación en Windows
run.sh                  Inicio en Linux y macOS
run.bat                 Inicio en Windows
build.py                Generador de paquetes web y offline
requirements.txt        Dependencias Python
```
