# Decisions tècniques — Wallpaper Studio

Data: 2026-12-07. Cada decisió indica què s'ha **verificat** en aquest PC i què és **hipòtesi**.

## 0. Diagnòstic de l'entorn (verificat localment)

| Element | Valor |
|---|---|
| Sistema | Windows 11 Pro, build 26300, x64 |
| CPU | AMD Ryzen 5 5600X, 6 nuclis / 12 fils |
| RAM | 32 GB |
| GPU | NVIDIA GeForce RTX 3070, 8 GB VRAM, controlador 591.86 (el controlador declara CUDA 13.1), compute capability 8.6 |
| Vulkan | `vulkan-1.dll` present (no s'ha executat cap càrrega Vulkan) |
| Pantalla | 2560 × 1440 a 96 ppp lògics (escalat 100 %, devicePixelRatio 1,0) |
| Python | Només 3.14.4 (gestionat pel *Python install manager* 26.4). No hi ha `python` global: l'àlies de la Store no és un intèrpret |
| Disc | ~300 GB lliures a C: |
| Git | 2.55 |

No s'han recollit números de sèrie ni identificadors. La GPU **només s'ha identificat**; cap càrrega de treball s'hi ha executat encara (vegeu §8).

## 1. Ubicació del projecte

No hi havia cap carpeta de projecte oberta: el projecte es crea en una carpeta pròpia, nova i buida, amb un repositori Git local. No s'ha tocat cap altre directori.

## 2. Llenguatge i entorn

- **Python 3.14.4** en un entorn aïllat `.venv` dins del projecte (`py -3.14 -m venv .venv`). Cap paquet global.
- Versions fixades a `requirements.lock` (sortida de `pip freeze`) i a `pyproject.toml`.
- Disposició plana (`wallpaper_studio/` a l'arrel) per poder executar `python -m wallpaper_studio` sense instal·lar el paquet ni descarregar eines de construcció.

| Paquet | Versió | Llicència | Motiu | Verificació |
|---|---|---|---|---|
| Pillow | 13.0.0 (oct. 2026) | MIT-CMU | Descodificació, remostreig, LittleCMS (ICC) | Roda cp314 win_amd64; `littlecms2`, `webp` i `jpg` actius al PC |
| numpy | 2.5.5 | BSD-3 i altres | 16 bits, mètriques | Roda cp314 |
| PySide6-Essentials | 6.12.1 (des. 2026) | LGPL-3.0 / GPL | GUI Qt oficial; roda abi3 (≥ cp310) compatible amb 3.14 | Importa Qt 6.12.1 i s'ha executat amb la plataforma `windows` nativa |
| pytest / pytest-qt | 9.2.0 / 4.5.0 | MIT | Proves | 295 proves: 294 passades, 1 omesa (enllaços simbòlics: requereix el mode desenvolupador) |

Mida instal·lada del `.venv`: ~310 MB. Només s'ha instal·lat `PySide6-Essentials` (no `PySide6` complet amb *Addons*) per reduir la mida: no calen ni WebEngine ni 3D.

**Per què PySide6 i no una alternativa.** És el binding oficial de Qt (LGPL), té suport real d'alta densitat de píxels (devicePixelRatio, necessari per a un 100 % honest), `QGraphicsView` per a zoom i desplaçament sincronitzats, i fils (`QThread`) amb senyals en cua segurs entre fils. Tkinter no gestiona bé el DPI ni el zoom al píxel. Una GUI web (Electron/Tauri) afegiria un segon entorn d'execució. PyInstaller 6.22 (GPL amb excepció) és compatible amb Python < 3.16 i quedaria com a opció d'empaquetament portàtil.

## 3. Arquitectura

```
wallpaper_studio/
  errors.py     errors estructurats (codi estable + missatge en català)
  limits.py     límits d'entrada i presets
  imageio.py    obertura segura, orientació EXIF, política de color
  geometry.py   càlcul pur de retall/marges (sense Pillow)
  engines.py    contracte de motor + Lanczos/Bicúbic (Pillow) + vista «Original»
  pipeline.py   càrrega → pla → motor → nitidesa opcional → llenç
  export.py     temporal → validació → publicació sense sobreescriure
  inventory.py  inventari només de lectura, hash, duplicats, enllaços
  batch.py      lot aprovat, errors per element, cancel·lació
  report.py     informe JSON + CSV
  config.py     preferències locals (sense rutes)
  metrics.py    PSNR/SSIM/sobreoscil·lació (només per al benchmark)
  gui/          PySide6; el nucli no importa mai res de gui/
```

El nucli es prova sense obrir cap finestra. Els motors comparteixen un contracte (`availability()`, `render()`, `params()`, `neural`, `exportable`). Si un motor no està disponible es retorna `ENGINE_UNAVAILABLE`: **mai hi ha canvi de motor silenciós**.

## 4. Geometria i composició

- Un **únic remostreig** per imatge: el retall es passa com a `box` (coordenades decimals) a `Image.resize`, de manera que retallar i escalar és una sola operació. No hi ha redimensionaments encadenats.
- La proporció «coincideix» si la diferència és ≤ 0,5 px a la mida de destinació. Altrament el pla **exigeix** `retall` o `marges` (`NEEDS_COMPOSITION`): mai no es retalla ni s'afegeixen marges per defecte.
- Retall amb posició regulable (ancoratge 0–1 a cada eix). Marges de color pla; **cap extensió generativa**.
- Si la imatge ja té la mida final, o el retall és a escala 1, es copien els píxels (o es fa un retall enter) **sense remostrejar**. Ho comprova un test píxel a píxel.
- Propietat comprovada amb 224 combinacions de mida d’origen i destinació, en retall i en marges: cap dimensió es desvia més de 0,5 px de l'escala uniforme.

## 5. Política de color i metadades

- **Per defecte (`srgb`)**: si la imatge porta un perfil ICC que no és sRGB, es converteixen els píxels a sRGB amb LittleCMS (intenció colorimètrica relativa i compensació del punt negre) i la sortida s'etiqueta sRGB. Si el perfil ja és sRGB, els píxels no es toquen.
- **`preserve`**: no es converteixen els píxels i s'incrusta el mateix perfil original.
- **Sense perfil**: es tracta com a sRGB per mostrar-lo, però la sortida **no s'etiqueta**, perquè no s'afirmi un espai de color que no consta.
- CMYK amb perfil: es converteix a sRGB. CMYK sense perfil: conversió aproximada, amb avís i sense etiqueta.
- 16 bits per canal en escala de grisos: s'escala a 8 bits (Pillow retallaria en lloc d'escalar). La sortida és de 8 bits per canal.
- Orientació EXIF aplicada als píxels. **No es copien EXIF ni XMP** (poden contenir GPS o dades personals). L'únic metadada escrit és el perfil ICC, de manera explícita.
- Verificació: la conversió es contrasta amb un càlcul independent en numpy (matriu + corba) amb un perfil RGB ample construït a mà al test (tolerància ≤ 3 nivells).
- El remostreig es fa sobre valors codificats en sRGB (no en llum lineal), com Pillow. És la pràctica habitual; en reduccions fortes de detalls d'alt contrast pot enfosquir lleugerament les línies fines. **Hipòtesi no mesurada**: queda com a possible millora.
- La vista prèvia de Qt no fa gestió de color: amb la política `preserve`, les vistes es converteixen a sRGB només per mostrar-les. No s'ha avaluat el comportament amb HDR o la gestió automàtica de color de Windows activada.

## 6. Alfa

Pillow remostreja RGBA en alfa premultiplicat (`RGBa`), i així s'eviten vores de color «amagat». Hi ha un test amb píxels transparents verds al costat de vermell opac: no apareix verd a les vores. Els marges són opacs; l'alfa de la imatge es conserva.

## 7. Seguretat i robustesa

- Límits: 120 MP i 300 MB per fitxer. Es comproven a la capçalera, abans de descodificar. El límit de bombes de descompressió de Pillow s'alinea amb aquests valors i continua actiu.
- Inventari: no se segueixen enllaços simbòlics, *junctions* ni altres punts de reanàlisi (`FILE_ATTRIBUTE_REPARSE_POINT`). Hi ha un test real amb `mklink /J`. La carpeta de sortida s'exclou dels inventaris recursius i els fitxers temporals `.ws-tmp-*` s'ignoren.
- Abans de processar, es torna a calcular el SHA-256 de l'original i es compara amb el de l'inventari: si el fitxer ha canviat, l'element falla amb `SOURCE_CHANGED`.
- Exportació: fitxer temporal a la mateixa carpeta → reobertura i validació (format, mida, mode, perfil ICC, `verify()` i descodificació completa) → `os.rename` (a Windows falla si el destí existeix) amb sufixos `_2`, `_3`… Cap sobreescriptura. El temporal s'esborra sempre.
- Destinació igual a l'origen: bloquejada. Destinació dins de l'origen: avís i exclusió.
- Espai lliure: es comprova abans d'escriure (mida bruta + 64 MB de marge).
- Errors per element: un error no atura el lot. Els errors inesperats es registren amb el seu `repr`, no s'amaguen.
- Cancel·lació: es comprova entre etapes. L'element en curs acaba o es descarta i la resta queda «pendent (no processada)». L'estat global és «Cancel·lat», mai «Completat».
- Cap connexió de xarxa, telemetria, servei resident ni arrencada automàtica. L'única activitat de xarxa ha estat la instal·lació autoritzada de paquets de PyPI.

## 8. Motor neuronal (fase B/C)

Estat: **no incorporat**. El nucli i la GUI estan preparats (`engines.register`, indicador `neural`, etiqueta «NEURONAL: reconstrucció estimada» a la GUI i a l'informe), però no s'ha descarregat cap pes ni cap binari. Vegeu `docs/benchmark.md` §6 per a l'estudi i la proposta, que requereix autorització.

## 9. Configuració

`%LOCALAPPDATA%\WallpaperStudio\config.json` (variable `WALLPAPER_STUDIO_CONFIG_DIR` per a proves). Només hi ha preferències (mida, motor, política de color, color dels marges, nitidesa, subcarpetes); cap ruta. Un fitxer malmès no bloqueja l'app: es fan servir els valors per defecte i es mostra un avís. Els valors fora de rang es corregeixen.

## 10. Nitidesa i soroll

La màscara de desenfocament està desactivada per defecte, amb límits estrets (radi 0,3–2, intensitat 0–120 %, llindar 0–10) i no s'aplica a l'alfa. El benchmark mostra que millora poc PSNR i SSIM però duplica la sobreoscil·lació (halos) en text i quadrícules (§ benchmark). Per això continua desactivada per defecte. **No s'ha implementat reducció de soroll**: l'especificació la deixa opcional i cap prova n'ha demostrat la necessitat.
