# Wallpaper Studio

Aplicació local per a Windows que converteix les teves imatges en fons de pantalla (QHD 2560 × 1440 per defecte) i neteja fotos duplicades. Compara motors de redimensionament clàssics i neuronals, i exporta PNG sense tocar mai els originals.

![Comparador: Lanczos contra Real-ESRGAN a 200 %](docs/img/2-comparador.png)

- **Biblioteca** amb inventari, retall o marges explícits i previsualització.
- **Comparador** de motors a 100 % real, amb les dues vistes sincronitzades: Lanczos, bicúbic i, opcionalment, Real-ESRGAN a la GPU (DirectML: NVIDIA, AMD o Intel).
- **Lots** amb cancel·lació, informe CSV/JSON i reintent de les imatges que fallen.
- **Duplicats**: troba la mateixa foto en mides o compressions diferents i envia les còpies a la Paperera de reciclatge.
- Processament **100 % local**: sense telemetria, sense núvol, sense serveis residents.
- La mida de sortida no implica resolució nativa ni detall recuperat, i l'app ho diu.

**Documentació:** [guia d'ús amb captures](docs/GUIA.md) · [decisions tècniques](docs/decisions.md) · [benchmark](docs/benchmark.md) · [especificació](docs/especificacio.md)

> **In English:** Wallpaper Studio is a local Windows app (Python + PySide6) that turns your images into wallpapers and finds duplicate photos across sizes and formats. It compares Lanczos/bicubic with an optional Real-ESRGAN engine on the GPU (ONNX Runtime + DirectML), never modifies originals, and sends deleted duplicates to the Recycle Bin. The UI and docs are in Catalan.

## Requisits

- Windows 10/11 x64
- Python 3.14 (provat amb 3.14.4). Amb el *Python install manager* és `py install 3.14`
- ~350 MB de disc per a l'entorn

## Posada en marxa

Baixa el projecte en una **ruta curta** (per exemple `C:\WallpaperStudio`; el motor neuronal no funciona en rutes llargues):

```powershell
git clone https://github.com/bythedandelion/wallpaper-studio.git C:\WallpaperStudio
```

Des de la carpeta del projecte, a PowerShell:

```powershell
py -3.14 -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
```

Això instal·la, només dins de `.venv`, les versions fixades: Pillow 13.0.0, numpy 2.5.5, PySide6-Essentials 6.12.1, pytest 9.2.0 i pytest-qt 4.5.0.

## Obrir l'aplicació

```powershell
.\.venv\Scripts\python.exe -m wallpaper_studio
```

O amb doble clic a `WallpaperStudio.bat`.

## Flux de treball

1. **Biblioteca**: «Tria la carpeta d'origen…» i després «Inventaria». Cada fitxer queda amb el format, les dimensions, la proporció, l'estat (apta / malmesa / animada / format no compatible / massa gran) i els duplicats exactes per hash. No s'esborra res. La llista mostra primer les imatges que ja coincideixen amb la proporció de destinació, després les que necessiten Retall o Marges i, al final, les no aptes. Així pots seleccionar un grup sencer amb Maj + clic.
2. Selecciona files i aprova-les amb **Espai**. Si la proporció no coincideix amb la destinació, tria **Retall (C)** o **Marges (M)**, i ajusta la posició amb els controls lliscants. La previsualització mostra la zona que es descarta o els marges.
3. **Comparador**: dues vistes sincronitzades a la mateixa mida de sortida. Tria un motor a cada vista: «Original (píxels sense interpolar)», Lanczos o Bicúbic, amb nitidesa opcional o sense. Zoom: **F** ajusta a la finestra (reduït, no és al píxel), **1** 100 % real (1 píxel d'imatge = 1 píxel de pantalla, també amb escalat de Windows), **2/4/8**. Arrossega per desplaçar-te: les dues vistes es mouen alhora. Sota cada vista hi ha el motor, la resolució, la durada i si hi ha reconstrucció neuronal.
4. **Cua i resultats**: tria una carpeta de sortida diferent de la d'origen, revisa la cua i prem «Inicia el lot…». Hi ha una confirmació. Pots cancel·lar en qualsevol moment: el que no s'ha processat queda «pendent». A la carpeta de sortida es genera un informe `informe-AAAAMMDD-HHMMSS.json` / `.csv`. En acabar, les imatges completades es desmarquen a la Biblioteca. Les que han donat error o han quedat pendents continuen aprovades: per reprocessar només aquestes, canvia el motor si cal i torna a prémer «Inicia el lot…».
5. **Configuració**: mida (QHD, Full HD, 4K o personalitzada entre 320 × 240 i 7680 × 4320), motor per defecte, política de color, color dels marges i nitidesa (desactivada per defecte).

Noms de sortida: `<nom>_<amplada>x<alçada>_<motor>.png`. Si ja existeix, s'hi afegeix `_2`, `_3`… Mai no se sobreescriu.

## Quin motor faig servir?

Segons el [benchmark](docs/benchmark.md) (conjunt sintètic): **Lanczos** per a fotografies i paisatges; **Bicúbic** per a captures amb text o interfície, perquè fa menys halos. Nitidesa desactivada. Les diferències són petites: compara-ho al comparador amb les teves imatges.

El motor neuronal opcional **no** és el predeterminat. En el benchmark només guanya en vores dures i en fonts JPEG, i en la resta perd fidelitat o altera el color i el to de les línies. Fes-lo servir només després de comparar-lo a 100 % amb Lanczos.

## Motor neuronal opcional (Real-ESRGAN, local)

És opcional: sense aquest motor l'aplicació funciona igual. Les sortides neuronals són **reconstruccions estimades**: poden inventar textura o modificar vores i patrons. Es marquen com a «NEURONAL» a la GUI i a l'informe. Resultats i recomanació: [docs/benchmark.md](docs/benchmark.md) §6.

**Requisit: el projecte ha d'estar en una ruta curta** (per exemple `C:\WallpaperStudio`). Les DLL d'ONNX Runtime no es carreguen si la ruta supera el límit clàssic de Windows (260 caràcters). En aquest cas l'app ho indica i el motor surt com a «no disponible». No cal activar els camins llargs de Windows.

1. Instal·la ONNX Runtime amb DirectML (~26 MB, només dins de `.venv`):

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-neural.lock
```

2. Baixa els pesos oficials (72 MB) i verifica'ls contra `models\MANIFEST.json`:

```powershell
.\.venv\Scripts\python.exe -I tools\fetch_models.py
```

3. Converteix-los a ONNX en un entorn temporal amb torch (~800 MB, que s'esborra en acabar). Fes servir també una ruta curta:

```powershell
py -3.14 -m venv C:\wsx; C:\wsx\Scripts\python.exe -m pip install torch==2.15.0 onnx==1.23.2 onnxscript==0.7.2; C:\wsx\Scripts\python.exe -I tools\export_onnx.py "$PWD\models"; Remove-Item -Recurse -Force C:\wsx
```

La conversió carrega els pesos amb `weights_only=True` i comprova que l'arquitectura coincideixi exactament (`strict=True`). També actualitza els hashes dels `.onnx` al manifest.

Motors resultants: `realesr-general-x4v3` (petit) i `realesrgan-x4plus` (gran), cadascun amb CPU o GPU DirectML. Cada dispositiu és un motor diferent: mai no es canvia de dispositiu sense avisar. A DirectML el fallback a CPU està desactivat. El motor neuronal només s'aplica quan cal ampliar: en una reducció dona error.

Per a lots amb imatges de mides diferents hi ha el **mode mixt** («… per ampliar · Lanczos per reduir»). Fa servir el motor neuronal a les imatges que cal ampliar i Lanczos a les que cal reduir o només retallar. S'ha de triar explícitament. Cada imatge indica el motor que s'hi ha fet servir: al nom del fitxer, a la columna `engine_id` de l'informe i, al comparador, amb «(mode mixt)». Si el motor neuronal no està disponible, el mode mixt tampoc: no passa a Lanczos sense avisar.

Desinstal·lació del motor:

```powershell
.\.venv\Scripts\python.exe -m pip uninstall -y onnxruntime-directml flatbuffers protobuf sympy mpmath
```

```powershell
Get-ChildItem models -Exclude MANIFEST.json | Remove-Item
```

## Duplicats (pestanya 5)

Busca fotos repetides en una carpeta que triïs, encara que tinguin una altra mida, format o compressió.

1. «Tria la carpeta…» i «Cerca duplicats». Per defecte inclou les subcarpetes. Analitza PNG, JPEG i WebP; la resta de formats (HEIC, RAW…) s'ignoren i es compten.
2. Cada grup té la **millor còpia** (més resolució) i les altres fotos. Només es marquen automàticament:
   - les **còpies exactes** (mateixos bytes);
   - la **mateixa foto en una altra mida o compressió**. Al costat s'indica de quina foto és còpia.
3. Les **semblants** (ràfegues, versions editades amb una altra brillantor, color o retall) apareixen al grup però **no es marquen mai soles**. Decideix-ho tu: a la dreta veus la que es conserva i la seleccionada.
4. «Envia les marcades a la paperera…». Hi ha una confirmació, i:
   - Van a la **Paperera de reciclatge**: es poden recuperar mentre no la buidis.
   - De cada grup se'n conserva **com a mínim una**. L'app no et deixa marcar-les totes.
   - Just abans d'eliminar cada foto es comprova que no hagi canviat des de l'anàlisi i que la que es conserva continuï existint.
   - Només funciona en unitats locals: en una unitat de xarxa o USB Windows esborraria definitivament, i l'app ho refusa.

## Proves

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Les proves de GUI s'executen amb la plataforma Qt `offscreen` (sense obrir finestres). Totes les imatges de prova es generen; no se'n fa servir cap de real.

## Benchmark

```powershell
.\.venv\Scripts\python.exe bench\run_benchmark.py
```

```powershell
.\.venv\Scripts\python.exe bench\summarize.py
```

Els resultats i els fulls de retalls es desen a `bench\out\` (no versionat).

## Configuració

Fitxer: `%LOCALAPPDATA%\WallpaperStudio\config.json`. Només hi ha preferències, cap ruta:

```json
{
  "version": 1,
  "settings": {
    "target_key": "qhd",            // qhd | fhd | uhd | custom
    "custom_width": 2560, "custom_height": 1440,
    "engine_id": "lanczos",          // lanczos | bicubic | un motor neuronal instal·lat, p. ex. mixt-realesr-general-x4v3-dml
    "color_policy": "srgb",          // srgb | preserve
    "pad_color": "#000000",
    "sharpen_enabled": false,
    "sharpen_radius": 1.0, "sharpen_percent": 40, "sharpen_threshold": 3,
    "include_subfolders": false
  }
}
```

(Els comentaris són només il·lustratius: el fitxer real és JSON estricte.) Els valors fora de rang es corregeixen en carregar-los, i un fitxer malmès s'ignora amb un avís.

## Límits i memòria

- Entrada: PNG, JPEG i WebP estàtics, fins a 120 MP i 300 MB per fitxer.
- Memòria mesurada del redimensionament: ~21 MB addicionals per a una sortida QHD i ~48 MB per a una 4K. Amb una entrada de 120 MP, la càrrega i la conversió poden arribar a ~1,5–2 GB (estimació no mesurada).
- Sortida: PNG de 8 bits per canal (RGB o RGBA).
- Color: es converteix a sRGB i s'etiqueta sRGB (per defecte), o es conserva el perfil original. Les imatges sense perfil no s'etiqueten. No es copien EXIF ni XMP.

## Desinstal·lació

1. Tanca l'aplicació.
2. Esborra la carpeta del projecte (inclou `.venv`). Si en algun moment s'hi afegeixen models opcionals, seran a `models\` i s'esborren amb la carpeta.
3. Esborra la configuració:

```powershell
Remove-Item -Recurse "$env:LOCALAPPDATA\WallpaperStudio"
```

No s'instal·la res fora d'aquestes dues ubicacions: ni serveis, ni tasques programades, ni entrades d'inici, ni paquets globals.

## Llicència

[MIT](LICENSE).

Components de tercers, que no s'inclouen en aquest repositori: s'instal·len o es baixen a part.
- **Pillow** (MIT-CMU), **numpy** (BSD), **PySide6** (LGPL v3), **ONNX Runtime** (MIT).
- **Pesos de Real-ESRGAN** (opcionals): el codi de Real-ESRGAN és BSD-3-Clause, però la llicència dels pesos no consta explícitament. `tools/fetch_models.py` els baixa de les publicacions oficials del projecte i en verifica el SHA-256.
