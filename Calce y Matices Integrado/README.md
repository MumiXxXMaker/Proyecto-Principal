# Calce + Matices

Aplicación web local que integra el análisis de color de Matices con las
recomendaciones de calce y el catálogo de Calce.

## Navegación

La app abre en **Home**, que presenta el escaparate con un banner, categorías,
productos destacados y una breve descripción de la experiencia. **Tu Calce**
conserva la guía para foto, medidas y recomendaciones de calce.

## Flujo integrado

1. Toma una foto con la cámara del dispositivo, selecciona una imagen o
   arrástrala al área de foto. Al avanzar, la aplicación analiza sus tonos en el
   navegador y muestra una paleta recomendada con una explicación orientativa.
   Para usar el **Probador** tras
   ir al catálogo, la foto se restaura desde el almacenamiento temporal de este
   navegador, donde se conserva por hasta una hora y se elimina al quitarla.
   En el selector **Datos Guardados**, elige un registro para reutilizarlo y ver
   su foto, medidas y colores recomendados.
   En **Resumen** puedes asignar un nombre y elegir si guardar el diagnóstico
   en tu cuenta para volver a usarlo.
2. Ingresa busto, cintura y cadera, y elige tu preferencia de calce y las
   prendas que quieres explorar. Las recomendaciones se calculan con tus
   medidas y el calce elegido.
3. Continúa al catálogo para buscar, filtrar por tipo, ordenar y comparar
   prendas. Las tarjetas y la comparación muestran el calce estimado y las
   medidas referenciales disponibles. Para usar **Añadir al carrito**, inicia
   sesión; si no lo has hecho, el botón te lleva a **Iniciar sesión** sin agregar
   la prenda. El símbolo del carrito solo aparece con la sesión iniciada.
   En **Home**, la sección **Recomendaciones de conjuntos** muestra ideas de
   una prenda superior y otra inferior, basadas en las categorías del catálogo;
   no representan una combinación verificada de color o estilo. Para probar
   prendas, selecciónalas desde las tarjetas del **Catálogo**.
   También puedes indicar la cantidad y talla que llevarás; estos campos no
   aparecen para Vestua, donde se conserva la talla publicada y se agrega una
   sola unidad. **Confirmar Pago** abre un checkout de demostración para ingresar
   una dirección y seleccionar una tarjeta guardada. En **Mi Perfil → Dirección**
   puedes guardar, editar y eliminar varias direcciones privadas de tu cuenta y
   reutilizarlas en el checkout. Las direcciones escritas solo durante el checkout
   no se guardan automáticamente. Al confirmar el pedido de demostración, aparece
   un mensaje centrado durante tres segundos y luego la app vuelve a **Home**;
   se vacía el carrito, pero no se crean órdenes reales ni se procesan pagos.
   Cada compra debe completarse directamente en la tienda de origen.
   Usa el corazón en la esquina inferior izquierda de una prenda para guardarla
   en **Favoritos**; encontrarás esa lista en el menú de usuario. Los favoritos
   se conservan en el almacenamiento local de este navegador.
   Sus tarjetas usan el mismo formato del Catálogo, con opciones de talla y
   acceso directo al carrito.

   El filtro **Tipo de prenda** agrupa las prendas superiores e inferiores y los
   vestidos. Omite las opciones **Ropa interior**, **Ropa de playa** y **Ropa**;
   esas prendas siguen apareciendo al elegir **Todos los tipos**. Cada opción
   aplica el mismo criterio de coincidencia por palabras que el buscador.

La paleta es una orientación visual; no filtra prendas por color, porque el
catálogo no contiene datos de color verificados por producto. Las estimaciones
de calce son orientativas y usan las referencias disponibles, no medidas físicas
verificadas de cada publicación.

## Preparación y ejecución

Se requiere Python 3.9 o posterior. Instala las dependencias y ejecuta la app:

```bash
python3 -m pip install -r requirements.txt
python3 app.py
```

Abre <http://127.0.0.1:4173/>. También puedes iniciar con `npm start` después
de instalar las dependencias de Python. Para detener el servidor, presiona
`Ctrl+C` en la terminal.

La interfaz aplica una escala visual global de 150%. Esta escala se combina con
el zoom del navegador; por ejemplo, al 75% el tamaño efectivo equivale al 112,5%.
El fondo claro cubre también el lienzo HTML para evitar franjas negras fuera del
contenido al ampliar o reducir la ventana.

El acceso a la cámara requiere permiso del navegador y un contexto seguro:
usa `localhost` en este equipo o sirve la aplicación mediante HTTPS.

## API de probador virtual con RapidAPI

El **Probador** usa la foto seleccionada en **Tu Calce**. También puedes elegir
un registro desde el selector **Datos Guardados** del Probador para cargar su
foto, medidas y paleta sin volver a Inicio. Solo las cuentas con sesión iniciada
pueden generar una prueba. La
El selector permite elegir **Automático**, **Try on Clothes Pro**, **DataToBiz**,
**Try-On Diffusion**, **Try on Clothes Refiner**, **Virtual Try On 4** o
**Clothing Try-On API**. Automático prueba de arriba hacia abajo los proveedores
configurados que sean compatibles con las prendas, y continúa con el siguiente
si uno falla. Try-On Diffusion funciona con una sola prenda y envía los archivos
al endpoint `/try-on-file`. DataToBiz admite solo una prenda superior individual.
Al elegir un proveedor directo, no se intenta otro proveedor.

**Probador** tiene dos pestañas. **Tienda** conserva el flujo de prendas
seleccionadas en **Catálogo**, que aparecen en el listado
sin casillas ni botón de confirmación. Al pasar el puntero o el foco por una
prenda, se muestra su imagen de referencia. El total del listado aparece abajo
a la derecha. **Ir a Carrito** se habilita cuando hay prendas en el Probador y
abre la ventana **¿Qué desea llevar?** con las prendas seleccionadas inicialmente,
junto con la talla y cantidad indicadas en **Catálogo**. Cada prenda muestra
su cantidad en el cuadro **Cantidad a llevar**; puedes ajustar allí la cantidad
de París y desmarcar las prendas que quieras dejar fuera. Al seleccionar
una prenda de París para el Probador desde **Catálogo**, aparece una ventana
para elegir la talla que se usará en la prueba.
Al pulsar **Confirmar**, las prendas marcadas se agregan al carrito y se pregunta
si deseas ir a pagar: **Sí** abre el carrito y **No** vuelve al catálogo. Se
requiere una sesión iniciada para agregar prendas al carrito.
Después de confirmar, las casillas de selección del **Catálogo** para el
Probador se desmarcan; las prendas agregadas permanecen en el carrito.
Las categorías que los proveedores no admiten se muestran por separado y no
pueden seleccionarse para generar una prueba virtual.
Usa **Guardar conjunto** para nombrar la selección actual y asignarla a una
carpeta. En **Mis conjuntos** puedes crear carpetas, filtrar por ellas, volver
a cargar conjuntos o eliminarlos. Con sesión iniciada, los conjuntos y carpetas
se guardan en Supabase para tu cuenta y se asocian al perfil de **Tu Calce**
seleccionado. Los conjuntos antiguos de este navegador no se importan; sus datos
permanecen en el almacenamiento local y no se muestran en la biblioteca de la
cuenta.

En **Mis Prendas**, toma una foto de una prenda propia o elígela de tu galería,
indica si es superior, inferior o vestido y usa **Guardar en Mis Prendas** para
archivarla en tu cuenta. Al guardarla, la vista previa se limpia para que puedas
cargar otra imagen. Con sesión iniciada, la biblioteca se sincroniza con tu
cuenta y sus fotos se guardan en el bucket privado de Supabase; la biblioteca
local que ya existía se migra a la cuenta en el próximo inicio de sesión. Sin
sesión, las prendas nuevas permanecen en este navegador. Las prendas quedan
agrupadas por categoría y puedes probarlas con **↻** o retirarlas con **-**.
Si una prenda forma parte de conjuntos guardados, se conserva su copia para que
los conjuntos sigan disponibles. En **Mis prendas guardadas**, enfoca o pasa el
cursor sobre el nombre de una prenda para ver su imagen.
En **Crear conjunto**, selecciona varias prendas guardadas desde los grupos
**Prenda Superior**, **Prenda Inferior** y **Prenda Completa**; enfoca o pasa el
cursor por una opción para ver su imagen. Puedes crear una carpeta nueva desde la opción
**+ Crear carpeta** del selector **Carpeta**. El botón **Probar esta prenda**
carga una prenda guardada para probarla individualmente con la misma foto
personal seleccionada en **Tu Calce**. Cambiar la foto temporal de **Tienda**
no modifica la foto utilizada en **Mis Prendas**. Esta opción requiere iniciar
sesión y configurar
`RAPIDAPI_KEY`; la imagen personal y la de la prenda se envían a Try on Clothes
Pro para generar el resultado.

Clothes Refiner es una etapa de mejora, no un generador independiente: primero
solicita una imagen preliminar a Try on Clothes Pro y después la envía junto con
la foto, el género elegido y las prendas a
`/portrait/enhance/try-on-clothes-refiner`. Por eso consume solicitudes de ambas
APIs y no funcionará si Try on Clothes Pro no tiene cuota o suscripción activa.

Configura `RAPIDAPI_KEY` y `DATATOBIZ_RAPIDAPI_KEY` en el `.env` local o como
variables de entorno. Try-On Diffusion y Clothes Refiner usan
`RAPIDAPI_DIFFUSION_KEY` y `RAPIDAPI_REFINER_KEY` respectivamente; si no se
definen, usan `RAPIDAPI_KEY`. Cada API requiere una suscripción activa en
RapidAPI. Copia `.env.example` como punto de partida y agrega las claves
necesarias como secretos en Render. La clave que usa el servidor web se
configura por separado de la conexión MCP de VS Code.

Virtual Try On 4 está disponible como proveedor independiente en el Probador.
Configura `RAPIDAPI_VTON4_KEY` para su clave (o reutiliza `RAPIDAPI_KEY` si
corresponde); procesa una prenda por solicitud mediante `POST /tryon`.

En modo **Automático**, si Try on Clothes Pro falla, la app intenta DataToBiz
una vez para una prenda superior individual e informa el error de cada API si
ambas fallan. No se hacen reintentos automáticos adicionales. Try-On Diffusion
admite una sola prenda por solicitud y no combina prendas.

La API requiere imágenes y procesa la solicitud de forma asíncrona. Las prendas
se separan en superiores, inferiores y vestidos. Una prenda superior se envía
como `top_garment`; una inferior se envía como `bottom_garment`. Puedes elegir
una de cada tipo para generar ambas en una sola imagen. Si eliges solo una
prenda inferior, como el proveedor también exige `top_garment`, se usa un
recorte central de la parte superior de la foto como referencia. El proveedor
puede modificar esa zona, así que el resultado no garantiza que la parte
superior quede idéntica. Para vestidos no se envía una prenda inferior. Las
fotos y las imágenes de las prendas se normalizan a JPEG (máximo 2048 píxeles y
5 MB) y se comparten directamente con RapidAPI; no se guardan en Supabase
Storage para esta operación. No uses el Probador si no aceptas ese envío. La
foto original se optimiza también en el navegador a un máximo de 1024 píxeles
para reducir la transferencia y el tiempo de procesamiento.

El archivo [`vton_api.py`](./vton_api.py) pertenece a la implementación anterior
con Modal y ya no es utilizado por la aplicación web.

## Publicar gratis en Render

El archivo [`../render.yaml`](../render.yaml) configura un servicio web
gratuito con un subdominio HTTPS de `onrender.com`. Sube este repositorio a
GitHub y, en Render, selecciona **New → Blueprint** y conecta el repositorio.
Render leerá la configuración y solicitará `SUPABASE_PUBLISHABLE_KEY`,
`SUPABASE_SERVICE_ROLE_KEY`, `RAPIDAPI_KEY` y las claves RapidAPI opcionales que
quieras habilitar. La clave secreta de servidor solo se configura como variable
secreta; nunca la pongas en JavaScript, GitHub ni en el navegador.
No guardes claves RapidAPI en el repositorio.

La página será pública, pero las medidas, paletas y fotos de las cuentas siguen
protegidas por la autenticación y RLS de Supabase. Después del primer despliegue,
agrega `https://<subdominio>.onrender.com/**` a **Supabase → Authentication →
URL Configuration → Redirect URLs** para permitir confirmaciones e inicios de
sesión desde el dominio publicado.

El plan gratuito puede suspender el servicio tras un período sin actividad y
demorar su reactivación. Los datos persistentes de perfiles y fotos permanecen
en Supabase, no en el disco temporal de Render.

## Conexión con Supabase

La app permite crear cuentas con nombre y apellido, iniciar sesión y editar en
**Datos de Cuenta** el nombre, apellido, teléfono y medidas. En **Mi Perfil**,
Datos de Cuenta, Forma de Pago y Dirección aparecen en pestañas separadas; el menú
de usuario abre directamente cada sección. Las direcciones se guardan en la tabla
`user_addresses` de Supabase y RLS limita la lectura y modificación a su propietario.
Al registrar una cuenta, la app envía un enlace de confirmación por correo;
también permite reenviarlo. Al abrir el enlace, Supabase confirma la cuenta y
redirige a la app. Después del registro, el formulario vuelve a **Iniciar sesión**;
el inicio de sesión sigue usando correo y contraseña.
**¿Olvidaste tu contraseña?** abre un formulario para solicitar el enlace por
correo. Al abrirlo, escribe el correo de la cuenta, la nueva contraseña y su
confirmación; tras guardarla, vuelve a **Iniciar sesión**.
Las medidas guardadas en el perfil
se sincronizan con Tu Calce. El teléfono se guarda como `+56 9 XXXX XXXX`.
Las fotos con nombre y sus medidas y paletas se guardan en `user_calce_photos`;
puedes volver a seleccionarlas desde el inicio de **Tu Calce**.
**Forma de Pago** permite añadir y eliminar tarjetas de demostración, detectar su
marca y elegir una predeterminada. El formulario da formato al número de 16
dígitos y al vencimiento `MM/AA`; no ingreses datos reales. El número completo,
vencimiento y CVV no se envían ni se guardan y se descartan al cerrar el formulario.
El checkout muestra las tarjetas guardadas por marca, últimos cuatro dígitos y
nombre. En el almacenamiento local de este navegador, separado por cuenta, solo se
conservan esos datos y cuál tarjeta es la predeterminada; no se sincronizan con
Supabase ni procesan pagos. Las direcciones se guardan solo desde **Mi Perfil →
Dirección**; los datos introducidos únicamente en el checkout no se guardan.
La compra real se completa directamente en la tienda de cada prenda. En
**Resumen**, el botón **Guardar** abre un cuadro para nombrar y conservar una
foto con medidas y paleta, que podrás volver a seleccionar en Tu Calce. Los
archivos se guardan en un bucket privado de Supabase Storage; el servidor
verifica la sesión, el formato real y la resolución, los vuelve a codificar
como JPEG y elimina metadatos. Se admiten imágenes JPEG, PNG, WebP, GIF o AVIF
de hasta 10 MB. Sin sesión, Tu Calce y el Probador ocultan su contenido,
solicitan iniciar sesión y conservan el destino solicitado.

1. En el panel SQL de Supabase, ejecuta [`supabase/schema.sql`](./supabase/schema.sql).
   El esquema actualiza las tablas de perfiles y direcciones, crea tablas para
   fotos de Tu Calce, conjuntos, carpetas y prendas, sincroniza el correo desde
   Auth y limita mediante RLS el acceso a cada registro. También elimina las
   políticas que permitían subir o reemplazar fotos directamente desde el
   navegador; las nuevas subidas se validan primero en el servidor. Si ya
   ejecutaste una versión anterior, vuelve a ejecutar el archivo completo.
   En **Storage → Policies**, confirma que para `user-profile-photos` no quede
   ninguna política adicional que conceda `INSERT` o `UPDATE` a `authenticated`;
   elimina las políticas antiguas equivalentes si tienen otro nombre.
2. En la configuración API del proyecto, copia la **publishable key** (o la
   antigua clave `anon`) para el navegador. Configura además la clave secreta
   de servidor (`sb_secret_...` o la antigua `service_role`) únicamente en el
   entorno del servidor, como `SUPABASE_SERVICE_ROLE_KEY`.
3. Copia `.env.example` como `.env` en la raíz del proyecto y pega allí la
   publishable key y, solo para desarrollo local, la clave `service_role`.
   `.env` se excluye de Git. En producción, configura ambas variables en Render;
   las variables del entorno tienen prioridad sobre `.env`.

   ```bash
   cp .env.example .env
   # Edita .env y agrega la publishable key del proyecto
   python3 app.py
   ```

   La URL del proyecto ya está configurada como
   `https://twhszjxhmimqlzthlbgy.supabase.co`; se puede cambiar mediante
   `SUPABASE_URL`.
4. En el paso **Medidas**, crea una cuenta o inicia sesión. Si Supabase requiere
   confirmar el correo, revisa el mensaje de confirmación antes de iniciar
   sesión. En el inicio de sesión, **Recuérdame** conserva la sesión entre
   visitas; si lo dejas desmarcado, la sesión termina al cerrar la pestaña.
   En **Resumen**, usa **Guardar** para nombrar y conservar la foto,
   sus medidas y su paleta. Inicia sesión para que la biblioteca actual de
   **Mis Prendas** se copie a tu cuenta. Los conjuntos antiguos de este navegador
   no se importan ni aparecen en la biblioteca de la cuenta; sus datos permanecen
   en el almacenamiento local. En **Mi Perfil**, usa las pestañas
   **Datos de Cuenta** y **Forma de Pago**. La
   primera guarda tus datos y medidas; la segunda administra métodos de
   demostración local en el navegador, disponibles en el checkout de prueba,
   que no procesa cargos.
5. Si la confirmación por correo está activada, establece la URL de producción
   `https://calcewardrobe-8os6.onrender.com` como **Site URL** y agrega tanto
   `https://calcewardrobe-8os6.onrender.com/**` como la URL local
   `http://127.0.0.1:4173/**` a **Authentication → URL Configuration → Redirect
   URLs** en Supabase.

### Confirmación por enlace y entrega del correo

Para exigir que la persona confirme su correo al registrarse, configura en Supabase:

1. En **Authentication → Sign In / Providers → Email**, activa **Confirm email**
2. En **Authentication → Email Templates → Confirm signup**, incluye
   `{{ .ConfirmationURL }}` como enlace para confirmar la cuenta. La app redirige
   a la URL proporcionada en `emailRedirectTo` y procesa la sesión de Supabase;
   la persona no necesita ingresar un código.
3. Para evitar depender del SMTP de pruebas de Supabase, configura un proveedor
   SMTP propio en **Authentication → SMTP Settings**. Verifica primero un
   dominio que controles y usa como remitente una dirección de ese dominio.
   Guarda host, puerto, usuario y contraseña SMTP únicamente en el panel de
   Supabase; nunca en el JavaScript, `.env.example` ni Git.
4. En el DNS del dominio, publica los registros SPF y DKIM que indique el
   proveedor. Si ya existe un registro SPF, edítalo para incluir el nuevo
   proveedor en vez de crear un segundo SPF. Añade también DMARC (puedes empezar
   con `p=none`, revisar los reportes y endurecer la política cuando esté todo
   alineado). Espera la propagación DNS y confirma la verificación del dominio
   en el proveedor antes de enviar a clientes.
5. Prueba el registro, la apertura del enlace y el reenvío con buzones de Gmail
   y Outlook, y revisa
   tanto los registros del proveedor SMTP como la carpeta de spam. Envía el
   enlace solo al destinatario que lo solicita y respeta los límites de envío
   del proveedor/Supabase.

Esto mejora la autenticación del remitente y la reputación, pero ningún cambio
puede garantizar que todos los proveedores entreguen siempre el mensaje en la
bandeja principal: los filtros del destinatario y la reputación del dominio
también influyen. La app muestra errores de envío y permite solicitar otro
enlace; no inicia un inicio de sesión sin verificarlo cuando **Confirm email**
está activado. El SMTP de prueba de Supabase tiene restricciones de envío y no
está pensado para correos a usuarios públicos.

Si la recuperación muestra `email rate limit exceeded`, espera antes de volver
a solicitar el enlace. El proveedor de correo integrado de Supabase permite
hasta dos correos por hora para todo el proyecto y limita las solicitudes de
recuperación repetidas para una misma cuenta. Para enviar más correos, configura
un SMTP propio; consulta los [límites de Auth de Supabase](https://supabase.com/docs/guides/auth/rate-limits).

La publishable key se envía al navegador y no es una clave secreta. La clave
`service_role` omite RLS: debe permanecer en el servidor y no debe subirse al
repositorio ni guardarse en GitHub Actions. Las subidas pasan por
`/api/private-image`; si falta la clave del servidor, las nuevas subidas fallan
con un error visible en vez de escribir directamente en Storage. La autenticación
usa Supabase JS desde jsDelivr, por lo que requiere conexión a internet.

## Escáneres y respaldos

### Análisis de código y dependencias

El repositorio incluye:

- Dependabot semanal para `pip`, npm y GitHub Actions, en
  [`.github/dependabot.yml`](../.github/dependabot.yml).
- `pip-audit` en cada push, pull request y semanalmente, en
  [`.github/workflows/dependency-audit.yml`](../.github/workflows/dependency-audit.yml).
- CodeQL para Python y JavaScript/TypeScript en
  [`.github/workflows/codeql.yml`](../.github/workflows/codeql.yml).

En GitHub, abre **Settings → Advanced Security → Code security and analysis** y
activa **Dependency graph**, **Dependabot alerts** y **Dependabot security
updates** (los nombres pueden variar según el plan). Revisa los resultados en
**Security → Code scanning** y **Security → Dependabot**. El import de Supabase
JS desde CDN está fijado a la misma versión del `package-lock.json`; la prueba de
despliegue alerta si dejan de coincidir.

### Revisión y antivirus de fotos

El servidor vuelve a decodificar cada imagen con Pillow, limita tamaño y
resolución y la convierte a JPEG antes de guardar. Para activar ClamAV:

1. Despliega un servicio privado con ClamAV en el mismo proveedor/región de la
   aplicación. En Render, crea un **Private Service** usando la imagen oficial
   `clamav/clamav:stable`, con el puerto interno TCP `3310`; no le asignes un
   dominio público ni abras ese puerto a Internet. Mantén habilitada la
   actualización de firmas (`freshclam`) del contenedor.
2. Copia el nombre de host privado que entrega el proveedor. En las variables
   secretas del servicio web configura `CLAMAV_HOST` con ese host (sin `https://`
   ni `:3310`), `CLAMAV_PORT=3310` y `CLAMAV_REQUIRED=true`.
3. Despliega el servicio web. Con `CLAMAV_REQUIRED=true`, si el antivirus no
   responde, la imagen se rechaza temporalmente; no se guarda sin escanear.
   Si el proveedor no ofrece red privada o el plan no permite un servicio
   privado, no publiques ClamAV en Internet: la validación de formato seguirá
   activa, pero no habrá análisis antivirus real.

ClamAV es una dependencia externa con costo potencial de cómputo; no se ha
creado ni aprovisionado el servicio por ti. Las fotos no se envían a escáneres
públicos.

### Respaldos diarios cifrados fuera de Supabase

El workflow
[`.github/workflows/supabase-backup.yml`](../.github/workflows/supabase-backup.yml)
genera cada día un dump lógico de los datos de la app y copia aparte los objetos
del bucket `user-profile-photos`. Comprime y cifra el archivo con AES-256 antes
de subirlo a un bucket S3 compatible externo. Conserva una copia en `daily/` y,
el primer día de cada mes, otra en `monthly/`. La ejecución diaria está
programada a las 04:20 UTC; puedes ejecutarla manualmente desde **GitHub →
Actions → Encrypted Supabase backup → Run workflow**.

**Límite importante:** `supabase db dump` excluye los esquemas gestionados
`auth` y `storage`. Este workflow guarda los datos de la app y los archivos,
pero no las cuentas/identidades de Auth, MFA ni los ajustes y claves del
proyecto. Las tablas de la app conservan los UUID de usuario, pero, sin restaurar
las cuentas Auth correspondientes, no se podrá iniciar sesión para acceder a
esos datos. Para recuperación completa, combina este respaldo externo con los
respaldos administrados de Supabase (disponibles según el plan) o implementa y
prueba una exportación/restauración de Auth compatible con el proyecto. No
consideres esta exportación externa, por sí sola, un respaldo integral de Auth.
Consulta la [guía oficial de respaldo y restauración de Supabase](https://supabase.com/docs/guides/platform/migrating-within-supabase/backup-restore)
y la [guía S3 de Storage](https://supabase.com/docs/guides/storage/s3/authentication).

Configura primero los valores externos:

1. En **Supabase → Connect**, copia una cadena de conexión PostgreSQL (usa el
   Session Pooler si tu red no permite IPv6) y guárdala como secreto de GitHub
   `SUPABASE_DB_URL`. Incluye la contraseña de la base de datos, no la clave
   `service_role`.
2. En **Supabase → Storage → S3**, genera las credenciales de S3 del proyecto y
   copia el endpoint y la región. Guárdalos como:
   - Secrets: `SUPABASE_STORAGE_S3_ACCESS_KEY_ID`,
     `SUPABASE_STORAGE_S3_SECRET_ACCESS_KEY`.
   - Variables: `SUPABASE_STORAGE_S3_ENDPOINT`,
     `SUPABASE_STORAGE_S3_REGION`.
   Las claves S3 de Supabase tienen acceso amplio a Storage: guárdalas solo en
   GitHub Secrets y rótalas si se exponen.
3. Crea un bucket privado fuera de Supabase, por ejemplo en Cloudflare R2 o AWS
   S3. Crea una credencial limitada a ese bucket, con permiso para subir
   objetos. En R2 usa como endpoint
   `https://<ACCOUNT_ID>.r2.cloudflarestorage.com` y región `auto`; en AWS S3
   puedes dejar vacío el endpoint y usar la región del bucket.
4. Añade estos valores en el repositorio:
   - Secrets: `BACKUP_S3_ACCESS_KEY_ID`,
     `BACKUP_S3_SECRET_ACCESS_KEY`,
     `BACKUP_ENCRYPTION_PASSPHRASE`.
   - Variables: `BACKUP_S3_BUCKET`, `BACKUP_S3_REGION` y, si el proveedor no es
     AWS S3, `BACKUP_S3_ENDPOINT`.
   Genera una frase aleatoria de al menos 32 caracteres con un gestor de
   contraseñas y guárdala como secreto. Consérvala aparte en un lugar seguro:
   sin ella no se pueden descifrar los respaldos. En GitHub, usa **Settings →
   Secrets and variables → Actions**. No escribas las credenciales en archivos
   del repositorio ni en logs.
5. Ejecuta el workflow una vez con **Run workflow** y confirma que termina en
   verde y que los archivos cifrados aparecen en el bucket externo. GitHub no
   conserva esos respaldos; el destino S3 sí.
6. Configura una regla de ciclo de vida en el proveedor externo: elimina objetos
   bajo `calce-matices/daily/` después de 30 días y bajo
   `calce-matices/monthly/` después de 365 días. Ajusta estos plazos a tus
   requisitos legales y de recuperación.

**Prueba de restauración:** descarga un `.tar.gz.gpg` desde el bucket y, en un
equipo seguro, descífralo y extráelo:

```bash
gpg --output backup.tar.gz --decrypt backup.tar.gz.gpg
mkdir restore && tar -xzf backup.tar.gz -C restore
```

Crea un proyecto Supabase de prueba, habilita las extensiones que use la app y
restaura la base de datos con una conexión de ese proyecto:

```bash
psql --single-transaction --variable ON_ERROR_STOP=1 \
  --file restore/database/roles.sql \
  --file restore/database/schema.sql \
  --command 'SET session_replication_role = replica' \
  --file restore/database/data.sql \
  --dbname "$RESTORE_DB_URL"
```

Después de restaurar `public`, aplica desde
[`supabase/schema.sql`](./supabase/schema.sql) únicamente el bloque que crea el
bucket `user-profile-photos` y sus políticas de `storage.objects` (el dump del
CLI omite `storage`; no vuelvas a ejecutar sobre el dump todo el esquema público).
Luego copia `restore/storage/user-profile-photos/` al bucket del proyecto de
prueba con las credenciales S3 de ese proyecto (mantenlas en variables locales,
no en el repositorio):

```bash
aws configure set default.s3.addressing_style path
aws s3 sync restore/storage/user-profile-photos \
  s3://user-profile-photos \
  --endpoint-url "$RESTORE_STORAGE_S3_ENDPOINT" \
  --region "$RESTORE_STORAGE_S3_REGION"
```

Comprueba los datos públicos, fotos, conjuntos y prendas. Como el dump excluye
Auth, esta prueba no recupera las cuentas necesarias para iniciar sesión. Para
validar la recuperación integral de cuentas, restaura además un respaldo
administrado de Supabase o realiza una migración Auth aparte en un proyecto de
prueba. Los respaldos diarios gestionados por Supabase dependen del plan y no
incluyen los archivos de Storage, por eso este workflow los copia por separado.

Al iniciar, la aplicación intenta abrir la URL en Google Chrome. En VS Code,
selecciona **Medidas: ejecutar en Chrome** en el panel **Ejecutar y depurar** y
presiona `F5`. En macOS también puedes abrir `Iniciar Medidas.command` para
abrir el proyecto en VS Code e iniciar la app; Chrome se abrirá al arrancar el
servidor.

## Estructura del proyecto

- `app.py`: punto de entrada; coordina el inicio del servidor local.
- `medidas/`: perfil corporal, lectura de medidas y recomendación según la tabla estándar.
- `prendas/`: modelo de prenda, catálogo y repositorio Excel.
- `metricas/`: cálculo de holguras, puntuación y diagnóstico.
- `web/`: servidor, plantilla HTML, estilos y recursos de interfaz.
- La interfaz usa el isotipo de Calce, una paleta azul/coral/magenta y la
  tipografía Montserrat.
- `data/Matriz_Medidas_Marcas_Vestua.xlsx`: fuente de productos y variables.
- `data/vestua_images.json`: imágenes de referencia y enlaces a Vestua por marca y categoría.
- `data/vestua_catalog.json`: instantánea de publicaciones únicas de Vestua con título, categoría, talla, precio y URL.
- `data/tiendas_mujer.json`: instantánea de prendas con imagen de Tricot y Paris.
- `scripts/importar_catalogo_mujer.py`: actualiza la instantánea pública de productos.
- `data/Tabla_estandar.xlsx`: rangos corporales de referencia usados para estimar tallas.

El catálogo y los factores de calce se cargan desde sus respectivas hojas del
Excel al iniciar la aplicación. Las filas que repiten la misma marca, categoría,
atributos y medidas se cuentan una sola vez, aunque tengan distinta línea o
submarca. La matriz aporta 42 referencias únicas, pero la app solo recomienda
las que tienen una publicación de Vestua enlazada e identificada; actualmente
son 38. El catálogo separado conserva 584 fichas únicas recopiladas el 29 de octubre
de 2026; es una instantánea y no se actualiza automáticamente. La app muestra
solo las publicaciones que tienen una referencia de imagen disponible; el resto
se omite. También se excluye cualquier publicación identificada como calzado.
Desde el catálogo también se puede abrir la colección de mujer de
[Paris](https://www.paris.cl/mujer/) y [Tricot](https://www.tricot.cl/mujer).
La instantánea actual contiene 2.176 fichas con imagen de Tricot (revisadas el
29 de octubre de 2026) y 9.855 de Paris (revisadas el 24 de noviembre de 2026),
recopiladas al recorrer las 331 páginas de la categoría de moda de Paris
(33.079 resultados informados). El importador consulta la API pública de Paris
en lotes de 100 productos y conserva solo fichas con imagen, excluyendo
calzado. Las tallas listadas por sus variantes se muestran en un selector con
una estimación de ajuste por talla basada en las medidas ingresadas y la tabla
estándar; es orientativa, y la disponibilidad de stock debe confirmarse en la
ficha de Paris. Para actualizar los datos públicos, ejecuta
`python3 scripts/importar_catalogo_mujer.py`; el proceso puede tardar varios
minutos debido al volumen de Paris. Al pulsar la imagen de cada tarjeta se abre
la ficha de producto en la tienda de origen.
El catálogo público de Paris no informa el stock por talla. Para marcar
manualmente una talla agotada, añade `out_of_stock_sizes` al producto
correspondiente en `data/tiendas_mujer.json`, por ejemplo `["M"]`; se mostrará
en gris y no se podrá elegir. El importador conserva estas marcas mientras la
talla siga apareciendo entre las variantes del producto.
Las combinaciones sin referencia de medidas no reciben una puntuación de calce.
Los valores de calce provienen de la matriz y son orientativos: no son medidas
verificadas de la publicación enlazada.
El selector de marca comienza en Zara. La marca y el tipo de prenda recomendados
corresponden a una misma referencia elegible: la que obtiene la menor puntuación
al comparar sus medidas con el perfil. Los resultados del carrusel respetan los
filtros seleccionados.
En Tu Calce, un carrusel adicional recomienda prendas con foto y enlace a su ficha
en Paris y Tricot según el calce estimado y el tipo de prenda seleccionado. Las
medidas se calculan con referencias de la matriz; no son medidas físicas
publicadas por las tiendas.
Las pestañas **Todas**, **Arriba** y **Abajo** filtran por todas las prendas,
prendas superiores (poleras, blusas, tops, blazers y vestidos) o inferiores
(pantalones y jeans), respectivamente. El selector de tipo de prenda muestra
solo las categorías disponibles en el catálogo. Las recomendaciones de
La aplicación pide busto/pecho, cintura y cadera. La estimación de talla usa las
tres medidas; la puntuación de calce de las prendas usa
cintura y cadera porque las referencias de Vestua no publican medidas físicas
individuales de busto.
Las medidas de la matriz se repiten entre marcas para cada categoría; por eso,
cuando hay empate, la app muestra todas las marcas con mejor puntuación y no
afirma que una marca ajuste mejor que otra. Estas referencias no sustituyen
medidas verificadas por producto.
En Tu Calce, después de las recomendaciones principales aparece otro carrusel
con las demás prendas cuyo diagnóstico indica calce compatible o cercano;
excluye las opciones ya mostradas en el carrusel principal y requiere medidas
para comparar. La sección **Info** reúne la metodología y los factores de la matriz de calce.
Las tallas se estiman con los rangos de referencia adjuntos, que no se muestran
como tabla en la interfaz; la matriz no contiene
tablas oficiales específicas por marca, por lo que se debe confirmar la guía
oficial antes de comprar. La conversión a tallas de EE. UU. es aproximada.
Las referencias son orientativas y no garantizan el
calce. Las imágenes enlazan a publicaciones de Vestua de la misma marca y
categoría; son referenciales, no necesariamente la misma prenda de la matriz y
pueden cambiar o dejar de estar disponibles. Si no hay una publicación enlazada
para una combinación, esa referencia no se recomienda.
Junto a cada imagen también se muestra la talla indicada en su publicación
en Vestua; puede ser distinta de la prenda del Excel y cambiar si la publicación
se actualiza.
La vista **Home** presenta categorías y productos destacados; **Tu Calce**,
**Catálogo**, **Probador** e **Info** abren secciones independientes. El catálogo
muestra productos con imagen de las instantáneas de Vestua, Tricot y Paris.
Muestra nueve prendas
por página (3 columnas × 3 filas en
pantallas amplias), con búsqueda, filtro por tipo, paginación y orden por precio
o puntuación. Los filtros y el orden consultan el catálogo completo en el
servidor y solo envían las nueve tarjetas de la página actual al navegador. Las
fichas publicadas no
incluyen medidas físicas cintura/cadera por producto: cuando es posible, la
puntuación usa una referencia del mismo tipo y marca, o una referencia promedio
del catálogo, y se identifica como estimación. No se asignan holguras a
publicaciones sin un tipo comparable. Los precios y tallas proceden de la
consulta del catálogo y pueden cambiar. Se pueden seleccionar varias prendas
para comparar diagnóstico, medidas referenciales y precio; cada enlace lleva a
Vestua para confirmar disponibilidad y completar la compra.
Cada tarjeta indica en la esquina superior derecha el diagnóstico estimado de
calce con las medidas de cintura y cadera ingresadas en Tu Calce. Si faltan medidas
o una referencia comparable, se informa en la tarjeta en vez de presentar un
resultado como seguro.

La casilla **Recordar** guarda las medidas en el almacenamiento local del
navegador actual. Al desmarcarla, elimina las medidas guardadas en ese navegador.

El filtro de marca y las recomendaciones identifican de forma orientativa el
origen de molde de las marcas incluidas (europeo/Inditex, europeo/británico o
americano). Esta clasificación es informativa: no cambia la comparación ni la
puntuación, que se calculan con las medidas de cada prenda del catálogo. El
catálogo actual no incluye marcas de molde asiático.

## Pruebas

```bash
python3 -m unittest discover -s tests -v
```
