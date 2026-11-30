# ImportaCR

Sistema de gestión de importaciones para Costa Rica. Calcula la obligación tributaria aduanera según el
*Instructivo de cálculo de la obligación tributaria* de la Dirección General de Aduanas (2023), clasifica
mercancías con la Lista de Costa Rica del CAFTA-DR y reúne en un solo expediente la ruta logística, los
permisos, los riesgos y el costo puesto en bodega.

Prototipo desarrollado como propuesta de investigación del curso Procesos de Importaciones,
Universidad San Marcos.

---

## Publicar la aplicación (sin instalar nada)

Todo se hace desde el navegador. Toma unos 20 minutos la primera vez.
Los nombres de algunos botones pueden variar un poco si GitHub o Streamlit actualizan sus páginas.

### Paso 1. Crear una cuenta en GitHub

1. Entre a **https://github.com** y haga clic en **Sign up**.
2. Use su correo, cree una contraseña y un nombre de usuario (por ejemplo, `johanna-ramirez`).
3. Confirme el correo con el código que le envían.

### Paso 2. Crear el repositorio (la carpeta donde vivirá el código)

1. Ya dentro de GitHub, haga clic en el botón **+** (arriba a la derecha) y luego en **New repository**.
2. En **Repository name** escriba `importacr`.
3. Deje marcada la opción **Public**.
4. **No** marque "Add a README file".
5. Haga clic en **Create repository**.

### Paso 3. Subir los archivos

1. Descomprima en su computadora el archivo `importacr.zip`. Obtendrá una carpeta `importacr`.
2. En la página del repositorio recién creado, haga clic en el enlace **uploading an existing file**.
3. Abra la carpeta `importacr` de su computadora, seleccione **todo su contenido**
   (los archivos `.py`, `requirements.txt`, `README.md` y la carpeta `data`) y arrástrelo a la ventana de GitHub.
4. Espere a que terminen de cargar y haga clic en **Commit changes**.
5. Revise que en el repositorio aparezcan: `app.py`, `motor.py`, `arancel.py`, `catalogo.py`, `casos.py`,
   `validacion.py`, `requirements.txt`, `README.md` y la carpeta `data` (con `cafta_cr.json` adentro).

### Paso 4. Agregar los colores de la aplicación

La carpeta `.streamlit` suele estar oculta en Windows y Mac, por eso se crea directamente en GitHub:

1. En el repositorio, haga clic en **Add file** → **Create new file**.
2. En el nombre del archivo escriba exactamente: `.streamlit/config.toml`
3. Pegue este contenido:

```toml
[theme]
base = "light"
primaryColor = "#1f7fb5"
backgroundColor = "#ffffff"
secondaryBackgroundColor = "#f1f6fb"
textColor = "#10223a"
font = "sans serif"

[browser]
gatherUsageStats = false
```

4. Haga clic en **Commit changes** (dos veces, si se lo pide).

### Paso 5. Publicar en Streamlit Community Cloud

1. Entre a **https://share.streamlit.io** y elija **Continue with GitHub**. Autorice el acceso.
2. Haga clic en **Create app** y luego en **Deploy a public app from GitHub**.
3. Complete:
   - **Repository:** `su-usuario/importacr`
   - **Branch:** `main`
   - **Main file path:** `app.py`
   - **App URL:** escriba un nombre corto, por ejemplo `importacr` (si está ocupado, pruebe `importacr-cr`).
4. Haga clic en **Deploy**. La primera vez tarda dos o tres minutos.
5. Cuando cargue, copie el enlace del navegador (por ejemplo `https://importacr.streamlit.app`).
   **Ese es el enlace que se envía al profesor.** No necesita cuenta ni instalar nada.

### Paso 6. Conectar el tipo de cambio del BCCR

La aplicación toma el tipo de cambio de referencia de venta (indicador 318) directamente del Banco Central de
Costa Rica: lo consulta al abrirse, al crear un expediente y cada vez que se cambia la fecha del tipo de cambio.
Usa la API del Sistema de Divulgación de Datos Económicos (SDDE), que reemplazó al servicio web anterior del BCCR.
Es gratuita, pero pide un token personal:

1. Entre al sitio de Indicadores Económicos del BCCR (**https://sdd.bccr.fi.cr**) y regístrese con su correo.
2. Inicie sesión, vaya a **Mi perfil** y genere un **token**. Cópielo completo.
3. En **https://share.streamlit.io**, junto a su aplicación, haga clic en los tres puntos **⋮** → **Settings** → **Secrets**.
4. Pegue lo siguiente, reemplazando el texto entre comillas por su token, y haga clic en **Save**:

```toml
[bccr]
token = "EL_TOKEN_GENERADO_EN_MI_PERFIL"
```

**Importante:** el token es una contraseña personal. Va solo en *Secrets* de Streamlit; nunca lo suba a GitHub,
porque el repositorio es público. Si antes había guardado `nombre` y `correo`, ya no hacen falta.

Si el BCCR rechaza el token (vencido o mal copiado), la aplicación lo indica. Si el servicio no responde, también
lo avisa y permite escribir el tipo de cambio manualmente. Para probar el token en una computadora:
`BCCR_TOKEN=su_token python bccr.py`.

### Cambios posteriores

Si edita un archivo en GitHub (ícono del lápiz → **Commit changes**), la aplicación se actualiza sola en uno o dos minutos.

### Si algo falla

- **"Error installing requirements"**: revise que `requirements.txt` esté en la raíz del repositorio, no dentro de otra carpeta.
- **"FileNotFoundError: data/cafta_cr.json"**: la carpeta `data` no se subió. Repita el paso 3 con esa carpeta.
- **La aplicación "se duerme"**: si nadie la usa por varios días, Streamlit la suspende. Al abrirla aparece un botón
  para reactivarla; tarda menos de un minuto. Conviene abrirla el día antes de la entrega.

---

## Estructura del proyecto

| Archivo | Contenido |
|---|---|
| `app.py` | Interfaz: expedientes, liquidación, clasificación, logística, permisos, riesgos, costos, colaboración y fuentes |
| `motor.py` | Cálculo de la obligación tributaria (instructivo DGA 2023) y desgravación del CAFTA-DR (Anexo 3.3) |
| `arancel.py` | Búsqueda en la Lista de Costa Rica y reglas especiales de las Notas Generales |
| `catalogo.py` | Tipos de mercancía, países y tratados, aduanas, etapas, riesgos, tramos del impuesto específico sobre bebidas alcohólicas y referencias |
| `intercambio.py` | Intercambio entre las partes: contactos, responsable y estado de cada documento, guía de documentos del importador, correos ya redactados, expediente en archivo (.json) y paquete en Excel para el agente aduanero |
| `repositorio.py` | Repositorio de documentos: identifica cada archivo subido (por nombre y por el texto del PDF, en español o inglés), lo marca como Recibido y arma el .zip para el agente aduanero |
| `bccr.py` | Consulta del tipo de cambio de referencia al servicio web del BCCR |
| `casos.py` | Expedientes de demostración y creación de expedientes nuevos |
| `validacion.py` | Pruebas del motor contra los ejemplos oficiales del instructivo y de los tramos del impuesto específico |
| `data/cafta_cr.json` | 7 534 líneas de la Lista de Costa Rica (código SAC, descripción, tasa base y categoría) |

## Validación

El motor reproduce los ejemplos oficiales del instructivo de la DGA (2023): whisky (sección M) y ron con
trato preferencial (sección N). Esas pruebas conservan la tarifa de ¢4,80 por ml del ejemplo oficial; los
expedientes usan la tarifa vigente del impuesto específico sobre bebidas alcohólicas.

## Impuesto específico sobre bebidas alcohólicas (Ley 7972)

Tarifas vigentes desde el 1 de noviembre de 2026 (resolución MH-DGH-RES-0060-2026, ajuste de −0,47 % por IPC):

| Grado alcohólico | ¢ por ml de alcohol absoluto |
|---|---|
| Hasta 15 % | 3,67 |
| Más de 15 % y hasta 30 % | 4,37 |
| Más de 30 % | 5,13 |

La Dirección General de Hacienda actualiza estos montos cada trimestre. Cuando salga una resolución nueva,
basta con cambiar `ESPECIFICO_ALCOHOL` en `catalogo.py` (número, fecha, vigencia y tramos) y los valores
esperados en `validacion.py`. La app avisa cuando ya pasó un trimestre desde la última resolución registrada.

## Tarifas de cada inciso

Las tarifas vigentes de cada inciso se confirman en el arancel integrado
del TICA: https://ticaconsultas.hacienda.go.cr/tica/hdbaranc.aspx

## Ejecutar en una computadora (opcional)

```bash
pip install -r requirements.txt
streamlit run app.py
```
