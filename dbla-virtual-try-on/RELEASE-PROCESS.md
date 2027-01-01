# Proceso de Release — DBLA Studio

Cada vez que se suba una nueva versión, se debe seguir este flujo completo:

## 1. Preparar la versión

1. Actualizar `VERSION` (ej: `0.5.5`)
2. Agregar entrada en `CHANGELOG.md` bajo `## [0.X.Y] — fecha`
3. Verificar que todo el código compile y los archivos clave existan

## 2. Commit y push a GitHub

```bash
git add CHANGELOG.md VERSION app/ web/ docs/
git commit -m "feat: 0.X.Y - descripcion de cambios"
git push origin master
```

## 3. Crear tag y push

```bash
git tag v0.X.Y
git push origin v0.X.Y
```

## 4. Crear ZIP de instalación

```bash
python tools/package_release.py "dbla-studio-0.X.Y-windows.zip" --runtime "runtime.zip"
```

## 5. Crear release en GitHub

Copiar el ZIP a nombre corto para el actualizador:

```bash
cp "dbla-studio-0.X.Y-windows.zip" "dbla-studio-windows.zip"
```

Crear release con el asset:

```bash
gh release create v0.X.Y "dbla-studio-windows.zip" \
  --repo "CesarR-Devs/dbla-virtual-try-on" \
  --title "DBLA Studio v0.X.Y" \
  --notes "Notas de la version"
```

Subir también el ZIP con versión en el nombre:

```bash
gh release upload v0.X.Y "dbla-studio-windows.zip" --repo "CesarR-Devs/dbla-virtual-try-on" --clobber
```

Limpiar archivo temporal:

```bash
rm "dbla-studio-windows.zip"
```

## 6. Verificar

- El release aparece en: https://github.com/CesarR-Devs/dbla-virtual-try-on/releases
- El asset `dbla-studio-windows.zip` está adjunto al release
- El actualizador lo encontrará al consultar `releases/latest`

## Reglas importantes

- El actualizador busca el asset llamado exactamente `dbla-studio-windows.zip` (sin número de versión) en el release más reciente.
- El ZIP instalable con nombre versionado (`dbla-studio-0.X.Y-windows.zip`) se queda en el repositorio local para distribución directa.
- Siempre hacer push a GitHub **y** crear el release; no solo uno de los dos.
