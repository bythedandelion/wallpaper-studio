# Benchmark de qualitat — Wallpaper Studio

## 1. Configuració

| Element | Valor |
|---|---|
| PC | Ryzen 5 5600X, 32 GB RAM, RTX 3070 8 GB (controlador 591.86), Windows 11 Pro build 26300 |
| Programari | Python 3.14.4, Pillow 13.0.0, numpy 2.5.5 |
| Motors provats | `original` (veí més proper: només com a línia base d'inspecció, no s'exporta), `bicubic`, `lanczos`, `lanczos+nitidesa` (màscara de desenfocament amb els valors per defecte de l'app: radi 1,0, 40 %, llindar 3) |
| Motors neuronals | `realesr-general-x4v3` (CPU i GPU DirectML) i `realesrgan-x4plus` (GPU DirectML), via ONNX Runtime 1.24.4. `x4plus` amb CPU queda exclòs del benchmark complet: ~110 s per imatge (mesura preliminar sobre una tessel·la) |

Els motors clàssics s'executen a la CPU (Pillow no fa servir la GPU). Els neuronals «-dml» s'executen a la RTX 3070 amb DirectML. El temps neuronal no inclou la creació de la sessió (hi ha un escalfament previ) i és d'una sola execució. La deriva de color és el màxim, entre R, G i B, de la diferència de la mitjana global respecte de la referència.

## 2. Conjunt de proves

Totalment sintètic i reproduïble (`bench/testset.py`, llavors fixes). No conté cap imatge de l'usuari ni de tercers. Referències QHD 2560 × 1440:

| Imatge | Què posa a prova |
|---|---|
| `linies_zone_plate` | línies fines de freqüència creixent: aliasing, moiré |
| `vores_estrella` | vores diagonals a tots els angles |
| `degradats_ombres` | degradats suaus i ombres 0–32 (bandes en OLED) |
| `quadricula_text` | quadrícula d'1 px, tipografia de 12 a 72 px, diagonals fines |
| `colors_saturats` | colors saturats amb vores nítides (ringing cromàtic) |
| `paisatge_procedural` | cel, muntanyes i vegetació amb soroll fractal (textura natural aproximada) |
| `transparencia_rgba` | RGBA amb vores antialiased sobre transparència |

## 3. Procediment

1. Degradació controlada de cada referència: reducció per mitjana de caixa ×1/2 (`x2`) i ×1/4 (`x4`), i ×1/2 + JPEG qualitat 80 (`x2_jpeg80`; no s'aplica a RGBA).
2. Cada motor torna a 2560 × 1440 amb el mateix pla (proporció coincident, sense retall) i les mateixes zones.
3. Mètriques contra la referència: PSNR (RGB), SSIM (luma, finestra gaussiana 11 × 11) i **sobreoscil·lació**: fracció de píxels on la luma surt més de 4 nivells del rang local de la referència (±2 px), un indicador simple de halos. RGBA es compon sobre gris abans de mesurar.
4. Temps: mediana de 5 execucions del redimensionament en memòria (sense E/S).
5. Memòria: increment del pic de *working set* en un procés separat.
6. Revisió visual: fulls de retalls 1:1 de les mateixes zones (`bench/out/retalls_x2_*.png`; una columna per variant, en l'ordre de les taules, precedides de la referència).

Per reproduir-ho:

```powershell
.\.venv\Scripts\python.exe bench\run_benchmark.py
.\.venv\Scripts\python.exe bench\summarize.py
```

## 4. Resultats mesurats

Dades generades el 2026-12-07 11:18 · Windows-11-10.0.26300-SP0 · Python 3.14.4 · Pillow 13.0.0 · 5 repeticions per mesura de temps (mediana).

### Mitjanes per degradació i variant

| Degradació | Variant | PSNR mitjà (dB) | SSIM mitjà | Sobreoscil·lació mitjana | Deriva de color màx. | Temps mitjà (ms) |
|---|---|---:|---:|---:|---:|---:|
| x2 | original | 33.75 | 0.9092 | 0.0000 | 0.13 | 4.2 |
| x2 | bicubic | 32.30 | 0.9068 | 0.0052 | 0.13 | 34.2 |
| x2 | lanczos | 32.37 | 0.9077 | 0.0168 | 0.26 | 43.3 |
| x2 | lanczos+nitidesa | 32.72 | 0.9152 | 0.0322 | 0.54 | 152.9 |
| x2 | realesr-general-x4v3-dml | 31.55 | 0.9231 | 0.1117 | 2.70 | 1133.4 |
| x2 | realesrgan-x4plus-dml | 29.04 | 0.8901 | 0.1629 | 5.15 | 6824.7 |
| x2 | realesr-general-x4v3-cpu | 31.55 | 0.9231 | 0.1117 | 2.70 | 8415.9 |
| x4 | original | 30.41 | 0.7889 | 0.0119 | 0.17 | 3.7 |
| x4 | bicubic | 28.58 | 0.7828 | 0.0265 | 0.22 | 27.7 |
| x4 | lanczos | 28.62 | 0.7782 | 0.0332 | 0.23 | 34.9 |
| x4 | lanczos+nitidesa | 28.68 | 0.7805 | 0.0333 | 0.24 | 137.6 |
| x4 | realesr-general-x4v3-dml | 28.53 | 0.7754 | 0.0466 | 5.91 | 477.7 |
| x4 | realesrgan-x4plus-dml | 26.69 | 0.7338 | 0.1670 | 7.45 | 2180.6 |
| x4 | realesr-general-x4v3-cpu | 28.53 | 0.7754 | 0.0466 | 5.91 | 2051.7 |
| x2_jpeg80 | original | 28.75 | 0.8730 | 0.0373 | 1.49 | 3.6 |
| x2_jpeg80 | bicubic | 28.83 | 0.8735 | 0.0278 | 1.54 | 30.4 |
| x2_jpeg80 | lanczos | 28.89 | 0.8739 | 0.0473 | 1.68 | 38.9 |
| x2_jpeg80 | lanczos+nitidesa | 29.11 | 0.8814 | 0.0552 | 1.75 | 140.5 |
| x2_jpeg80 | realesr-general-x4v3-dml | 29.62 | 0.9096 | 0.1232 | 2.73 | 1042.4 |
| x2_jpeg80 | realesrgan-x4plus-dml | 27.16 | 0.8809 | 0.1827 | 5.08 | 6589.4 |
| x2_jpeg80 | realesr-general-x4v3-cpu | 29.62 | 0.9096 | 0.1232 | 2.73 | 8136.1 |

### Detall ×2 (1280×720 → 2560×1440)

| Imatge | Variant | PSNR | SSIM | Sobreoscil·lació | Deriva de color | ms |
|---|---|---:|---:|---:|---:|---:|
| linies_zone_plate | original | 13.78 | 0.7638 | 0.0000 | 0.13 | 5.1 |
| linies_zone_plate | bicubic | 14.79 | 0.7840 | 0.0000 | 0.13 | 37.2 |
| linies_zone_plate | lanczos | 15.21 | 0.8086 | 0.0000 | 0.13 | 48.9 |
| linies_zone_plate | lanczos+nitidesa | 15.60 | 0.8390 | 0.0004 | 0.31 | 180.5 |
| linies_zone_plate | realesr-general-x4v3-dml | 12.31 | 0.7325 | 0.0221 | 2.70 | 1137.7 |
| linies_zone_plate | realesrgan-x4plus-dml | 12.99 | 0.7078 | 0.0109 | 5.15 | 7123.5 |
| linies_zone_plate | realesr-general-x4v3-cpu | 12.31 | 0.7325 | 0.0221 | 2.70 | 8583.1 |
| vores_estrella | original | 22.64 | 0.9482 | 0.0000 | 0.01 | 3.8 |
| vores_estrella | bicubic | 24.04 | 0.9551 | 0.0000 | 0.01 | 30.7 |
| vores_estrella | lanczos | 24.35 | 0.9486 | 0.0210 | 0.01 | 39.8 |
| vores_estrella | lanczos+nitidesa | 24.99 | 0.9550 | 0.0210 | 0.02 | 148.1 |
| vores_estrella | realesr-general-x4v3-dml | 27.94 | 0.9859 | 0.0000 | 0.23 | 1184.0 |
| vores_estrella | realesrgan-x4plus-dml | 27.61 | 0.9139 | 0.0003 | 0.57 | 7254.0 |
| vores_estrella | realesr-general-x4v3-cpu | 27.94 | 0.9859 | 0.0000 | 0.23 | 8712.8 |
| degradats_ombres | original | 64.40 | 0.9999 | 0.0000 | 0.03 | 5.4 |
| degradats_ombres | bicubic | 47.34 | 0.9993 | 0.0012 | 0.03 | 31.9 |
| degradats_ombres | lanczos | 46.43 | 0.9989 | 0.0029 | 0.03 | 39.4 |
| degradats_ombres | lanczos+nitidesa | 46.79 | 0.9988 | 0.0032 | 0.03 | 143.3 |
| degradats_ombres | realesr-general-x4v3-dml | 41.31 | 0.9471 | 0.0498 | 0.59 | 1077.7 |
| degradats_ombres | realesrgan-x4plus-dml | 35.94 | 0.8980 | 0.2022 | 0.77 | 6756.0 |
| degradats_ombres | realesr-general-x4v3-cpu | 41.31 | 0.9471 | 0.0498 | 0.59 | 8484.6 |
| quadricula_text | original | 19.30 | 0.6655 | 0.0000 | 0.11 | 3.7 |
| quadricula_text | bicubic | 19.24 | 0.6202 | 0.0334 | 0.09 | 32.3 |
| quadricula_text | lanczos | 19.18 | 0.6104 | 0.0884 | 0.26 | 39.8 |
| quadricula_text | lanczos+nitidesa | 19.23 | 0.6251 | 0.1933 | 0.54 | 146.4 |
| quadricula_text | realesr-general-x4v3-dml | 20.22 | 0.8076 | 0.6968 | 2.54 | 1176.1 |
| quadricula_text | realesrgan-x4plus-dml | 20.61 | 0.7886 | 0.7011 | 2.77 | 6746.8 |
| quadricula_text | realesr-general-x4v3-cpu | 20.22 | 0.8076 | 0.6968 | 2.54 | 8245.1 |
| colors_saturats | original | 32.73 | 0.9916 | 0.0000 | 0.00 | 3.8 |
| colors_saturats | bicubic | 33.59 | 0.9923 | 0.0005 | 0.00 | 30.4 |
| colors_saturats | lanczos | 33.79 | 0.9916 | 0.0025 | 0.01 | 39.1 |
| colors_saturats | lanczos+nitidesa | 34.62 | 0.9927 | 0.0039 | 0.01 | 144.1 |
| colors_saturats | realesr-general-x4v3-dml | 34.53 | 0.9958 | 0.0042 | 0.94 | 1103.1 |
| colors_saturats | realesrgan-x4plus-dml | 29.22 | 0.9349 | 0.1819 | 3.03 | 6623.4 |
| colors_saturats | realesr-general-x4v3-cpu | 34.53 | 0.9958 | 0.0042 | 0.94 | 8348.1 |
| paisatge_procedural | original | 44.18 | 0.9980 | 0.0000 | 0.03 | 3.8 |
| paisatge_procedural | bicubic | 45.40 | 0.9983 | 0.0003 | 0.03 | 31.1 |
| paisatge_procedural | lanczos | 45.49 | 0.9983 | 0.0007 | 0.03 | 39.1 |
| paisatge_procedural | lanczos+nitidesa | 45.63 | 0.9983 | 0.0012 | 0.03 | 138.8 |
| paisatge_procedural | realesr-general-x4v3-dml | 42.66 | 0.9970 | 0.0033 | 1.06 | 1169.5 |
| paisatge_procedural | realesrgan-x4plus-dml | 36.36 | 0.9923 | 0.0214 | 3.60 | 6634.6 |
| paisatge_procedural | realesr-general-x4v3-cpu | 42.66 | 0.9970 | 0.0033 | 1.06 | 8203.2 |
| transparencia_rgba | original | 39.19 | 0.9974 | 0.0000 | 0.00 | 3.8 |
| transparencia_rgba | bicubic | 41.69 | 0.9981 | 0.0009 | 0.02 | 45.8 |
| transparencia_rgba | lanczos | 42.17 | 0.9978 | 0.0021 | 0.03 | 57.0 |
| transparencia_rgba | lanczos+nitidesa | 42.21 | 0.9975 | 0.0024 | 0.05 | 169.0 |
| transparencia_rgba | realesr-general-x4v3-dml | 41.89 | 0.9955 | 0.0058 | 0.24 | 1085.9 |
| transparencia_rgba | realesrgan-x4plus-dml | 40.56 | 0.9950 | 0.0227 | 0.42 | 6634.9 |
| transparencia_rgba | realesr-general-x4v3-cpu | 41.89 | 0.9955 | 0.0058 | 0.24 | 8334.7 |

### Memòria addicional pic per redimensionament (procés separat)

| Motor | 1280×720 → QHD (MB) | 1920×1080 → UHD (MB) |
|---|---:|---:|
| original | 15.5 | 33.0 |
| bicubic | 22.7 | 49.2 |
| lanczos | 22.8 | 49.2 |
| realesr-general-x4v3-dml | 363.6 | 500.8 |
| realesrgan-x4plus-dml | 407.4 | 544.2 |
| realesr-general-x4v3-cpu | 314.7 | 458.0 |

### VRAM (procés net, 1280×720 → QHD)

| Motor | Pic de VRAM sobre la base de l'adaptador (MB) |
|---|---:|
| realesr-general-x4v3-dml | 188 |
| realesrgan-x4plus-dml | 2354 |

## 5. Interpretació (limitada a aquestes mostres)

**Verificat amb aquestes dades:**

- **Les diferències entre bicúbic i Lanczos són petites**: com a màxim 0,48 dB de PSNR, llevat dels degradats (−0,91 dB a ×2 i −0,56 dB a ×4, però amb tots dos motors per sobre de 42 dB, fora del que es pot percebre), i com a màxim 0,025 de SSIM. Lanczos té un PSNR una mica més alt a línies fines, estrella, colors saturats, paisatge i transparència. El bicúbic té un SSIM igual o lleugerament millor en la majoria de casos i és millor a degradats i quadrícula/text.
- **Lanczos té una sobreoscil·lació igual o superior a la del bicúbic en tots els casos mesurats** (igual només a la zone plate, on tots dos fan 0).
- A quadrícula/text ×2 la sobreoscil·lació és de 0,088 (Lanczos) enfront de 0,033 (bicúbic). Als retalls es veu com un contorn clar al costat de les línies fosques.
- **La nitidesa addicional** augmenta una mica PSNR i SSIM en algunes imatges, però **dobla la sobreoscil·lació** a quadrícula/text (0,19). És el halo que l'especificació demana evitar. Continua desactivada per defecte.
- **La mitjana global no serveix per triar motor.** El veí més proper («original») surt amb la mitjana de PSNR més alta perquè el degradat horitzontal (64 dB) domina la mitjana. Visualment, en canvi, fa escales en totes les vores. Per això cal mirar el detall per imatge i els retalls.
- **Cap motor clàssic recupera informació**: a ×4, la zone plate (línies fines) queda a ~10 dB amb qualsevol motor. El detall eliminat per la reducció no torna.
- **Rendiment**: 30–45 ms per a 1280 × 720 → QHD i ~48 MB de memòria addicional per a 1920 × 1080 → 4K. El temps de lot el dominen la lectura, la conversió de color, el hash i l'escriptura PNG (0,1–0,15 s per imatge en les proves de la GUI), no el motor.

**Hipòtesis (no verificades):**

- Que aquestes tendències es mantinguin en fotografies reals, captures de jocs i il·lustracions. El conjunt és sintètic: el paisatge procedural només aproxima la textura natural. Cal repetir la comparació amb material autoritzat que triïs tu.
- Que la sobreoscil·lació mesurada es correspongui exactament amb la percepció a 27" QHD OLED. És un indicador, no una mesura perceptiva.

**Recomanació:** **Lanczos per defecte** per a fotografies, paisatges i textures (fidelitat lleugerament superior a les mostres). **Bicúbic** per a captures amb interfície o text petit, o per a art amb línies dures, perquè fa menys halos. Nitidesa: desactivada. La decisió final és teva, al comparador i amb les teves imatges.

## 6. Motor neuronal: resultats

**Estat: avaluat i incorporat com a component opcional. No és el predeterminat.**

### Què s'ha verificat

- **Conversió fidel**: les arquitectures carreguen els pesos oficials amb `strict=True`, i ONNX Runtime (CPU i DirectML) reprodueix la sortida de torch amb un error ≤ 5·10⁻⁶.
- **GPU real**: DirectML executa el model a la RTX 3070, amb el fallback a CPU desactivat. Té el mateix resultat que la CPU (≤ 2 nivells, comprovat en un test).
  - general-x4v3: ~1,1 s per imatge a 1280×720 → QHD (unes 7–8 vegades més ràpid que la CPU), amb 188 MB de VRAM.
  - x4plus: ~6,8 s per imatge, amb 2,35 GB de VRAM.
- **Memòria RAM addicional**: 315–545 MB, enfront de 23–49 MB dels motors clàssics.

### Qualitat comparada amb Lanczos (mateixa mida, mateixes zones)

| Cas | realesr-general-x4v3 | realesrgan-x4plus |
|---|---|---|
| Vores diagonals (estrella) | **millor**: +3,6 dB, SSIM 0,986 enfront de 0,949; vores més netes | millor en PSNR (+3,3 dB), pitjor en SSIM |
| Colors saturats + JPEG | **millor**: +3,4 dB; elimina els artefactes de compressió | pitjor |
| Línies fines (zone plate) | **pitjor**: −2,9 dB; inventa o perd patró | pitjor |
| Degradats i ombres | **pitjor**: −5,1 dB, SSIM 0,947 | pitjor: −10,5 dB, sobreoscil·lació 0,20 |
| Paisatge procedural | pitjor: −2,8 dB | **pitjor**: −9,1 dB i deriva de color de 3,6 nivells (cel més saturat, vegetació més clara) |
| Quadrícula i text | SSIM més alt, però **altera el to**: unes línies gris clar surten gairebé negres (sobreoscil·lació 0,70) | igual que general-x4v3, amb un lleuger tint de color |
| Deriva de color (màx. del conjunt) | 2,7 nivells (×2) / 5,9 (×4) | 5,2 (×2) / 7,5 (×4) |
| Deriva de color dels motors clàssics (referència) | bicúbic/Lanczos ≤ 0,26 nivells sense JPEG (0,54 amb nitidesa); ≤ 1,75 amb JPEG | |

Revisió visual dels fulls de retalls (`bench/out/retalls_x2_*.png`; columnes: referència, original, bicúbic, Lanczos, Lanczos+nitidesa, general-x4v3 GPU, x4plus GPU, general-x4v3 CPU): la tendència coincideix amb les mètriques. Els models produeixen vores més «netes» que la referència i canvien el to i el contrast de detalls fins. A x4plus, a més, es veu un canvi de color clar. Això és precisament la «reconstrucció estimada» de què adverteix l'especificació: més nitidesa aparent, menys fidelitat.

### Conclusió i recomanació

- **El motor neuronal no supera el clàssic de manera convincent** en aquest conjunt: guanya en dos casos concrets i perd o altera el contingut en la resta. **Lanczos continua sent el predeterminat**, i el bicúbic l'alternativa per a text o interfície.
- `realesr-general-x4v3 · GPU DirectML`: opcional i **experimental**, per a fonts petites i comprimides (JPEG) amb vores dures. Sempre s'ha de revisar al comparador, a zoom 100 %, contra Lanczos.
- `realesrgan-x4plus`: **no recomanat**. Canvia el color, és lent i ocupa 2,35 GB de VRAM. Es manté disponible només per comparar.
- Amb CPU, general-x4v3 és usable (~8 s per imatge); x4plus no ho és (~110 s per imatge).

### Limitacions i què no s'ha verificat

- El conjunt és sintètic. Fotografies, captures de jocs i il·lustracions reals poden comportar-se diferent (Real-ESRGAN està entrenat amb fotografia degradada). **Cal repetir-ho amb el material que triïs.**
- La degradació controlada (reducció per caixa, JPEG 80) no és la degradació real de cada imatge: les mètriques amb referència mesuren fidelitat a aquesta degradació concreta.
- La VRAM es mesura a tot l'adaptador amb `nvidia-smi` a 4 Hz, restant-ne la base: és aproximada.
- No provats: Windows ML (EP NVIDIA TensorRT-RTX), CUDA i les variants ×2 dels models.
- La llicència dels pesos no consta explícitament (el codi és BSD-3), i els hashes són *trust on first use* (vegeu `models/MANIFEST.json`).
