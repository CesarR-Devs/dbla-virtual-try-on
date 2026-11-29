# DBLA Virtual Try-On para Windows

## Instalar

1. Descarga `dbla-studio-windows.zip` desde [Versiones de DBLA](https://github.com/CesarR-Devs/dbla-virtual-try-on/releases/latest) con la cuenta de GitHub que tiene acceso.
2. En el Explorador de Windows, haz clic derecho en el ZIP y selecciona **Extraer todo**.
3. Abre la carpeta extraída y haz doble clic en **Instalar-DBLA.cmd**. El instalador prepara Python y las dependencias, crea un acceso directo en el Escritorio y abre DBLA.

Por defecto, la instalación nueva crea **Entrada** y **Salida** en **Documentos → DBLA Studio**. Puedes cambiar ambas en **Ajustes → Carpetas de trabajo**. Por ejemplo, un vestido de `Entrada/Set 01/15` se guarda en `Salida/Set 01/15` al aprobarlo. Las series y referencias se guardan en sus subcarpetas respectivas dentro de Salida, con la misma estructura de set y vestido.

## Actualizar

Pulsa **Ajustes → Actualizar DBLA**. Si hay una versión nueva, la app comprueba la suma del paquete de GitHub, lo instala y abre la ventana nueva. En una computadora nueva, el repositorio privado requiere iniciar sesión una vez en GitHub CLI con `gh auth login` y usar una cuenta con acceso.

## Publicar una versión

Actualiza `VERSION` y la versión de `pyproject.toml`. Crea el ZIP con `python tools/package_release.py dbla-studio-windows.zip` y publícalo como archivo adjunto en una release con el tag correspondiente, por ejemplo `v0.2.1`.
