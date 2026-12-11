# Calce + Matices

Aplicación web para orientar la elección de prendas: combina análisis visual
de color, recomendaciones de calce según medidas y un catálogo con productos
de Vestua, Tricot y Paris. Incluye un probador virtual opcional.

**Vista previa:** [Abrir Calce Wardrobe](https://calcewardrobe1.onrender.com/).
El servicio gratuito de Render puede tardar en reactivarse después de un período
sin uso.

[![CodeQL](https://github.com/MumiXxXMaker/Proyecto-Principal/actions/workflows/codeql.yml/badge.svg)](https://github.com/MumiXxXMaker/Proyecto-Principal/actions/workflows/codeql.yml)
[![Auditoría de dependencias](https://github.com/MumiXxXMaker/Proyecto-Principal/actions/workflows/dependency-audit.yml/badge.svg)](https://github.com/MumiXxXMaker/Proyecto-Principal/actions/workflows/dependency-audit.yml)

## Tabla de contenidos

- [Descripción y funciones](#descripción-y-funciones)
- [Instalación y requisitos](#instalación-y-requisitos)
- [Aplicación Android](#aplicación-android)
- [Uso](#uso)
- [Copias de seguridad](#copias-de-seguridad)
- [Tecnologías](#tecnologías)
- [Despliegue](#despliegue)
- [Estructura del repositorio](#estructura-del-repositorio)
- [Contribución y soporte](#contribución-y-soporte)
- [Licencia](#licencia)
- [Autores y agradecimientos](#autores-y-agradecimientos)

## Descripción y funciones

La aplicación ofrece una experiencia local y web para explorar cómo combinar
color, medidas corporales y prendas:

- Analiza los tonos de una foto en el navegador y presenta una paleta orientativa.
- Estima tallas y calce a partir de busto/pecho, cintura y cadera.
- Permite buscar, filtrar, ordenar y comparar productos de un catálogo con
  instantáneas de Vestua, Tricot y Paris.
- Incluye **Probador**, con selección de prendas de catálogo y una sección
  **Mis Prendas** para guardar prendas propias y crear conjuntos.
- Puede sincronizar perfiles, fotos, prendas y conjuntos con Supabase cuando se
  configura la autenticación.

Las sugerencias de color y calce son estimaciones, no medidas verificadas ni
garantías de ajuste. Para disponibilidad, talla y compra, confirma la ficha de
la tienda de origen.

## Instalación y requisitos

Se requiere Python 3.9 o posterior. Desde la raíz del repositorio:

```bash
cd "Calce Wardrobe"
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Abre <http://127.0.0.1:4173/>. Para detener el servidor, usa `Ctrl+C`.
También puedes iniciar con `npm start` desde `Calce Wardrobe` después
de instalar las dependencias Python.

La cámara requiere permiso del navegador y un contexto seguro: usa `localhost`
en este equipo o publica la aplicación con HTTPS.

## Aplicación Android

La app `com.calcewardrobe.app` tiene interfaz Android nativa: no es una PWA ni
un WebView que cargue el sitio. El catálogo y la tabla de tallas se incluyen
como datos dentro del APK; iniciar sesión y generar pruebas virtuales usan los
servicios HTTPS existentes, por lo que esas funciones requieren conexión. Los
cambios de HTML/CSS/JavaScript del sitio no modifican las pantallas del APK.
Esta primera versión nativa incluye catálogo, medidas/tallas orientativas,
análisis local de color, cuenta básica y prueba virtual de una prenda. Los
perfiles y fotos guardados/sincronizados, Mi guardarropa, conjuntos, favoritos,
comparación y administración de perfil/checkout todavía se mantienen en el
sitio y no están migrados a Android.
La autenticación nativa aún no integra el desafío hCaptcha; si Supabase lo exige
para una operación, ese flujo necesitará completar esa migración antes de usarlo.
La app requiere Android 7.0 (API 24) o posterior. El proyecto fija Gradle 8.13
mediante el wrapper `android/gradlew`; para compilaciones locales usa JDK 17 y
Android SDK Platform 36. `android/local.properties` es una configuración local
ignorada por Git.
Las compilaciones release usan R8 para reducir y ofuscar el código. La firma de
release permite verificar que una actualización procede de quien controla la
keystore privada: Android no acepta una actualización con otra firma. Esto no
cifra el APK ni impide crear copias modificadas con otra firma; protege la
identidad de las versiones oficiales.

Para compilar e instalar una versión de depuración localmente:

```bash
cd android
./gradlew :app:assembleDebug
```

El APK queda en `android/app/build/outputs/apk/debug/app-debug.apk`.

Para generar la primera versión, crea una keystore de lanzamiento **fuera del
repositorio** y respáldala en un lugar seguro. Nunca la compartas por chat ni
la subas a Git:

```bash
mkdir -p "$HOME/.calcewardrobe/android"
keytool -genkeypair -v \
  -keystore "$HOME/.calcewardrobe/android/calcewardrobe-release.jks" \
  -alias calcewardrobe -keyalg RSA -keysize 2048 -validity 10000
base64 < "$HOME/.calcewardrobe/android/calcewardrobe-release.jks" \
  | tr -d '\n' > "$HOME/.calcewardrobe/android/keystore.base64"
```

En GitHub, abre **Settings → Secrets and variables → Actions** y crea los
secrets `ANDROID_KEYSTORE_BASE64` (contenido del archivo `keystore.base64`),
`ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS` y `ANDROID_KEY_PASSWORD`.
El archivo base64 contiene la keystore codificada, no cifrada: trátalo como un
secreto y no lo compartas.
Guarda también una copia protegida de la keystore y sus contraseñas: sin la
misma clave no se podrán publicar actualizaciones compatibles del APK.

También puedes guardar esos cuatro secrets en **Settings → Environments →
production**. El workflow usa ese Environment; si un secret existe tanto allí
como a nivel de repositorio, se usará el del Environment. Si prefieres usar
solo secrets del repositorio, no necesitas crear el Environment.

Al publicar cambios en `android/` dentro de
`deploy/calce-matices-publica`, **Build and release Android APK** compila y
firma la app y publica el APK como un activo de GitHub Releases. Los cambios
solo del sitio no ejecutan este workflow ni reemplazan el APK. También puedes
iniciarlo manualmente desde **Actions**, seleccionando esa rama. El workflow
requiere los cuatro secrets de firma y permisos de escritura del token de
Actions; no copia el binario ni credenciales al directorio del sitio web. La
web enlaza al activo publicado más reciente:
<https://github.com/MumiXxXMaker/Proyecto-Principal/releases/latest/download/CalceWardrobe.apk>.

### Variables de entorno

Para configurar servicios opcionales, copia
[`Calce Wardrobe/.env.example`](./Calce%20Wardrobe/.env.example)
como `.env` dentro de `Calce Wardrobe`. Las variables principales
son:

| Variable | Uso |
| --- | --- |
| `SUPABASE_URL` | URL del proyecto Supabase. |
| `SUPABASE_PUBLISHABLE_KEY` | Autenticación y acceso desde el navegador. |
| `SUPABASE_CAPTCHA_SITE_KEY` | Clave pública de hCaptcha para proteger autenticación; opcional localmente. |
| `SUPABASE_SERVICE_ROLE_KEY` | Secreto exclusivo del servidor para operaciones privadas de imágenes. |
| `RAPIDAPI_KEY` | Proveedor base del Probador virtual. |
| `DATATOBIZ_RAPIDAPI_KEY` | Proveedor opcional para una prenda superior. |
| `RAPIDAPI_DIFFUSION_KEY`, `RAPIDAPI_REFINER_KEY` | Proveedores RapidAPI opcionales. |
| `RAPIDAPI_VTON4_KEY`, `RAPIDAPI_CLOTHING_TRYON_KEY` | Proveedores adicionales del Probador. |
| `CLAMAV_HOST`, `CLAMAV_PORT`, `CLAMAV_REQUIRED` | Servicio antivirus para imágenes; es obligatorio en Render. |

Las claves RapidAPI requieren una suscripción con el proveedor. No publiques
`.env` ni incluyas `SUPABASE_SERVICE_ROLE_KEY` o claves RapidAPI en el
JavaScript del navegador, Git o capturas de pantalla. Sin configurar Supabase,
la aplicación puede ejecutarse localmente, pero no estarán disponibles las
funciones que requieren cuenta o almacenamiento privado.

## Uso

1. En **Tu Calce**, toma o elige una foto y avanza para ver el análisis de color.
2. Ingresa las medidas y preferencias para consultar recomendaciones orientativas.
3. En **Catálogo**, busca, filtra y compara prendas; abre la ficha de la tienda
   de origen para confirmar disponibilidad y completar una compra.
4. En **Probador**, selecciona productos del catálogo o, en **Mis Prendas**,
   carga prendas propias y crea conjuntos. Al iniciar sesión, las prendas
   locales se sincronizan con esa cuenta; sin sesión, permanecen en el
   almacenamiento de este navegador. El probador virtual requiere configurar
   al menos un proveedor compatible.

Para actualizar la instantánea pública del catálogo, desde la raíz ejecuta:

```bash
python3 "Calce Wardrobe/scripts/importar_catalogo_mujer.py"
```

Para correr las pruebas:

```bash
python3 -m unittest discover -s "Calce Wardrobe/tests" -v
```

### Privacidad del Probador

El procesamiento de prueba virtual envía imágenes al proveedor seleccionado,
como RapidAPI. Revisa y configura las credenciales del servidor antes de usarlo;
no uses esta función si no aceptas ese envío. Las fotos y los perfiles guardados
en Supabase están sujetos a la autenticación y las políticas RLS del proyecto.
Si hCaptcha está activado, la verificación también se comunica con hCaptcha.

### Seguridad en producción

El servidor incluye una política CSP y cabeceras contra encuadre y MIME
sniffing; HSTS se envía en Render, no durante el desarrollo local. La
configuración de [`render.yaml`](./render.yaml) requiere ClamAV para aceptar
imágenes privadas. Configura `CLAMAV_HOST` con la dirección privada de un
servicio ClamAV accesible desde Render. Mientras no esté disponible, la app
rechazará esas cargas en lugar de omitir el análisis.

La configuración en [`supabase/config.toml`](./supabase/config.toml) aplica al
Supabase local: exige contraseñas de 12 caracteres con letras mayúsculas,
minúsculas y números, confirmación de correo y reautenticación para cambiar
contraseñas. El Supabase alojado se configura por separado en su panel:
replica estos controles y permite solo las URL HTTPS de redirección necesarias.
La app admite hCaptcha para iniciar sesión, crear cuentas, reenviar la
confirmación y solicitar recuperación. Para activarlo, configura el dominio en
hCaptcha (incluye `calcewardrobe1.onrender.com`; para pruebas locales usa
un hostname permitido por hCaptcha, por ejemplo mediante un túnel HTTPS), añade
la **Sitekey pública** como `SUPABASE_CAPTCHA_SITE_KEY` en Render y configura
el proveedor hCaptcha con la **Secret key** en
**Supabase → Authentication → Bot and Abuse Protection**. La clave secreta
solo va en Supabase; nunca la guardes en el repositorio ni en variables que se
envíen al navegador. Si se activa en Supabase, configura ambas claves antes de
probar los flujos.

## Tecnologías

- **Backend:** Python 3 y servidor HTTP de la biblioteca estándar.
- **Interfaz:** HTML, CSS y JavaScript del navegador.
- **Datos y archivos:** Supabase Auth, Postgres y Storage, de forma opcional.
- **Catálogo y medidas:** archivos JSON y Excel, leídos con `openpyxl`.
- **Imágenes:** Pillow y `pillow-avif-plugin`.
- **Probador virtual:** proveedores RapidAPI configurables.
- **Publicación:** Render, mediante [`render.yaml`](./render.yaml).

## Despliegue

El archivo [`render.yaml`](./render.yaml) define un servicio web gratuito en
Render. Al crear o sincronizar el Blueprint, configura los secretos y variables
de entorno que necesite tu instancia. Agrega el dominio HTTPS de la app a las
URL de redirección permitidas en Supabase para habilitar confirmación de correo
y recuperación de contraseña. Para el sitio publicado, configura `Site URL` en
`https://calcewardrobe1.onrender.com/` y permite esa URL raíz en
**Authentication → URL Configuration → Redirect URLs**. Para desarrollo local,
permite `http://127.0.0.1:4173/`. Al confirmar el correo en el mismo navegador,
la app recupera la sesión y vuelve a la vista solicitada.

Para configurar el esquema de base de datos, ejecuta
[`supabase/schema.sql`](./Calce%20Wardrobe/supabase/schema.sql)
en el editor SQL de Supabase. La guía de autenticación y respaldos está
incluida en la configuración de los workflows de
[`.github/workflows/`](./.github/workflows/). Consulta la siguiente sección
para activar el respaldo cifrado de Supabase.

## Copias de seguridad

### Base de datos

Verifica el plan en el panel de Supabase. Supabase ofrece respaldos diarios
gestionados en los planes Pro, Team y Enterprise. En Free, programa
exportaciones periódicas con la
[CLI de Supabase (`db dump`)](https://supabase.com/docs/reference/cli/supabase-db-dump).
Consulta la [guía oficial de respaldos](https://supabase.com/docs/guides/platform/backups).

Este repositorio ya incluye el workflow
[`.github/workflows/supabase-backup.yml`](./.github/workflows/supabase-backup.yml):
se ejecuta diariamente a las 04:20 UTC y también se puede iniciar manualmente
desde GitHub Actions. Exporta roles, esquema y datos con la CLI. El volcado no
incluye los esquemas administrados `auth` ni `storage`; no es un respaldo de
usuarios de Auth, MFA o configuración del proyecto.

### Archivos de Supabase Storage

Los respaldos de la base de datos no contienen los archivos de Storage. El
workflow copia por separado los objetos del bucket `user-profile-photos` usando
la [compatibilidad S3 de Supabase Storage](https://supabase.com/docs/guides/storage/s3/compatibility)
y los incluye en el archivo de respaldo cifrado.

### Activar la automatización

Configura en **Settings → Secrets and variables → Actions** del repositorio:

**GitHub Secrets**

- `SUPABASE_DB_URL`: cadena de conexión de la base de datos.
- `SUPABASE_STORAGE_S3_ACCESS_KEY_ID` y `SUPABASE_STORAGE_S3_SECRET_ACCESS_KEY`:
  credenciales S3 de Supabase Storage.
- `BACKUP_S3_ACCESS_KEY_ID` y `BACKUP_S3_SECRET_ACCESS_KEY`: credenciales del
  destino externo.
- `BACKUP_ENCRYPTION_PASSPHRASE`: frase de cifrado GPG. Guárdala también de
  forma segura fuera de GitHub; sin ella no podrás descifrar los archivos.

**GitHub Variables**

- `SUPABASE_STORAGE_S3_ENDPOINT` y `SUPABASE_STORAGE_S3_REGION`.
- `BACKUP_S3_BUCKET` y `BACKUP_S3_REGION`.
- `BACKUP_S3_ENDPOINT` (opcional; omítela si el destino es AWS S3).

Usa un bucket privado de otra cuenta o proveedor como destino. El workflow cifra
cada archivo con GPG/AES-256 y guarda una copia diaria bajo
`calce-matices/daily/` y otra mensual bajo `calce-matices/monthly/` el primer
día de cada mes. Después de configurar las credenciales, ejecuta **Encrypted
Supabase backup** manualmente en Actions y confirma que finalice correctamente
y que el archivo llegue al bucket externo. El workflow no configura por sí
mismo la retención del proveedor: activa versionado y reglas de ciclo de vida
en ese bucket (por ejemplo, 30 días para diarios y 365 para mensuales).

Prueba periódicamente la descarga, el descifrado y la restauración en un
proyecto Supabase de prueba, nunca directamente en producción. La restauración
debe contemplar por separado los datos exportados y los objetos del bucket; los
usuarios, MFA y ajustes administrados de Supabase no están incluidos en estos
volcados.

### Mis Prendas

Sin iniciar sesión, las imágenes de **Mis Prendas** quedan solo en IndexedDB
del navegador y no se incluyen en estos respaldos; pueden perderse al borrar
los datos del navegador o cambiar de dispositivo. Al iniciar sesión, la app
sincroniza las prendas con la cuenta: guarda sus datos en
`user_saved_garments` y sus imágenes en el bucket `user-profile-photos`.
Así quedan disponibles al usar la misma cuenta en otros dispositivos y entran
en el respaldo diario de Storage descrito arriba.

## Estructura del repositorio

```text
.
├── .github/workflows/        # CodeQL, auditoría de dependencias y respaldos
├── render.yaml               # Despliegue de Render
├── supabase/                 # Configuración general de Supabase
└── Calce Wardrobe/
    ├── app.py                # Punto de entrada
    ├── medidas/              # Medidas y tallas
    ├── metricas/             # Estimaciones de calce
    ├── prendas/              # Modelo y catálogos
    ├── data/                 # Catálogos, imágenes y tablas de referencia
    ├── scripts/              # Importación de catálogos
    ├── supabase/             # Esquema de la aplicación
    ├── tests/                # Pruebas automatizadas
    └── web/                  # Servidor, interfaz, estilos y recursos
```

## Contribución y soporte

Para reportar un error o proponer una mejora, abre un
[issue en GitHub](https://github.com/MumiXxXMaker/Proyecto-Principal/issues)
con los pasos para reproducirlo, el resultado esperado y el observado. No
incluyas credenciales, fotos privadas ni datos personales en el reporte.

Antes de enviar un pull request, describe el cambio, mantén el alcance acotado y
ejecuta las pruebas pertinentes. No hay una guía de contribución ni un canal de
soporte alternativo publicados actualmente.

## Licencia

El código fuente y la documentación originales están bajo licencia propietaria
con todos los derechos reservados. No se concede permiso de uso, copia,
modificación o redistribución sin autorización escrita, salvo donde lo permita
la ley aplicable. Consulta [`LICENSE`](./LICENSE). Las dependencias y los
recursos de terceros conservan sus propios términos; por ejemplo,
[`OFL-Rye.txt`](./Calce%20Wardrobe/web/assets/OFL-Rye.txt).

## Autores y agradecimientos

Repositorio mantenido por [MumiXxXMaker](https://github.com/MumiXxXMaker).
Agradecimientos a las comunidades y servicios de Python, Supabase, RapidAPI y
Render, y a los catálogos de origen enlazados en la aplicación.
