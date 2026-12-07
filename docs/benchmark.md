# Benchmark de qualitat — Wallpaper Studio

## 1. Configuració

| Element | Valor |
|---|---|
| PC | Ryzen 5 5600X, 32 GB RAM, RTX 3070 8 GB (controlador 591.86), Windows 11 Pro build 26300 |
| Programari | Python 3.14.4, Pillow 13.0.0, numpy 2.5.5 |
| Motors provats | `original` (veí més proper: només com a línia base d'inspecció, no s'exporta), `bicubic`, `lanczos`, `lanczos+nitidesa` (màscara de desenfocament amb els valors per defecte de l'app: radi 1,0, 40 %, llindar 3) |
| Motors neuronals | **cap** (vegeu §6) |

Totes les mesures s'han fet amb la CPU. Pillow no fa servir la GPU.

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
6. Revisió visual: fulls de retalls 1:1 de les mateixes zones (`bench/out/retalls_x2_*.png`; columnes: referència, original, bicúbic, Lanczos, Lanczos+nitidesa).

Per reproduir-ho:

```powershell
.\.venv\Scripts\python.exe bench\run_benchmark.py
.\.venv\Scripts\python.exe bench\summarize.py
```

## 4. Resultats mesurats

Dades generades el 2026-12-07 10:13 · Windows-11-10.0.26300-SP0 · Python 3.14.4 · Pillow 13.0.0 · 5 repeticions per mesura de temps (mediana).

### Mitjanes per degradació i variant

| Degradació | Variant | PSNR mitjà (dB) | SSIM mitjà | Sobreoscil·lació mitjana | Temps mitjà (ms) |
|---|---|---:|---:|---:|---:|
| x2 | original | 33.75 | 0.9092 | 0.0000 | 3.9 |
| x2 | bicubic | 32.30 | 0.9068 | 0.0052 | 33.2 |
| x2 | lanczos | 32.37 | 0.9077 | 0.0168 | 42.8 |
| x2 | lanczos+nitidesa | 32.72 | 0.9152 | 0.0322 | 147.8 |
| x4 | original | 30.41 | 0.7889 | 0.0119 | 4.0 |
| x4 | bicubic | 28.58 | 0.7828 | 0.0265 | 27.8 |
| x4 | lanczos | 28.62 | 0.7782 | 0.0332 | 34.7 |
| x4 | lanczos+nitidesa | 28.68 | 0.7805 | 0.0333 | 140.6 |
| x2_jpeg80 | original | 28.75 | 0.8730 | 0.0373 | 4.3 |
| x2_jpeg80 | bicubic | 28.83 | 0.8735 | 0.0278 | 31.5 |
| x2_jpeg80 | lanczos | 28.89 | 0.8739 | 0.0473 | 39.0 |
| x2_jpeg80 | lanczos+nitidesa | 29.11 | 0.8814 | 0.0552 | 142.9 |

### Detall ×2 (1280×720 → 2560×1440)

| Imatge | Variant | PSNR | SSIM | Sobreoscil·lació | ms |
|---|---|---:|---:|---:|---:|
| linies_zone_plate | original | 13.78 | 0.7638 | 0.0000 | 3.8 |
| linies_zone_plate | bicubic | 14.79 | 0.7840 | 0.0000 | 30.8 |
| linies_zone_plate | lanczos | 15.21 | 0.8086 | 0.0000 | 39.3 |
| linies_zone_plate | lanczos+nitidesa | 15.60 | 0.8390 | 0.0004 | 148.0 |
| vores_estrella | original | 22.64 | 0.9482 | 0.0000 | 3.6 |
| vores_estrella | bicubic | 24.04 | 0.9551 | 0.0000 | 30.5 |
| vores_estrella | lanczos | 24.35 | 0.9486 | 0.0210 | 38.7 |
| vores_estrella | lanczos+nitidesa | 24.99 | 0.9550 | 0.0210 | 140.4 |
| degradats_ombres | original | 64.40 | 0.9999 | 0.0000 | 3.8 |
| degradats_ombres | bicubic | 47.34 | 0.9993 | 0.0012 | 30.6 |
| degradats_ombres | lanczos | 46.43 | 0.9989 | 0.0029 | 38.7 |
| degradats_ombres | lanczos+nitidesa | 46.79 | 0.9988 | 0.0032 | 138.1 |
| quadricula_text | original | 19.30 | 0.6655 | 0.0000 | 3.7 |
| quadricula_text | bicubic | 19.24 | 0.6202 | 0.0334 | 30.5 |
| quadricula_text | lanczos | 19.18 | 0.6104 | 0.0884 | 41.2 |
| quadricula_text | lanczos+nitidesa | 19.23 | 0.6251 | 0.1933 | 144.0 |
| colors_saturats | original | 32.73 | 0.9916 | 0.0000 | 3.8 |
| colors_saturats | bicubic | 33.59 | 0.9923 | 0.0005 | 30.8 |
| colors_saturats | lanczos | 33.79 | 0.9916 | 0.0025 | 44.0 |
| colors_saturats | lanczos+nitidesa | 34.62 | 0.9927 | 0.0039 | 147.2 |
| paisatge_procedural | original | 44.18 | 0.9980 | 0.0000 | 4.5 |
| paisatge_procedural | bicubic | 45.40 | 0.9983 | 0.0003 | 33.2 |
| paisatge_procedural | lanczos | 45.49 | 0.9983 | 0.0007 | 40.0 |
| paisatge_procedural | lanczos+nitidesa | 45.63 | 0.9983 | 0.0012 | 144.3 |
| transparencia_rgba | original | 39.19 | 0.9974 | 0.0000 | 4.2 |
| transparencia_rgba | bicubic | 41.69 | 0.9981 | 0.0009 | 45.8 |
| transparencia_rgba | lanczos | 42.17 | 0.9978 | 0.0021 | 57.8 |
| transparencia_rgba | lanczos+nitidesa | 42.21 | 0.9975 | 0.0024 | 172.8 |

### Memòria addicional pic per redimensionament (procés separat)

| Motor | 1280×720 → QHD (MB) | 1920×1080 → UHD (MB) |
|---|---:|---:|
| original | 14.1 | 31.7 |
| bicubic | 21.3 | 47.8 |
| lanczos | 21.4 | 47.9 |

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

## 6. Motor neuronal: estat i proposta

**Estat: no avaluat. No s'ha descarregat cap pes ni cap binari.** La documentació oficial s'ha consultat (vegeu més avall), però qualsevol prova requereix la teva autorització per a les descàrregues. Fins aleshores, el mètode clàssic és el predeterminat, d'acord amb l'especificació.

### Fonts oficials consultades (2026-12-07)

| Tema | Fet verificat | Font |
|---|---|---|
| Real-ESRGAN, codi | BSD-3-Clause; últim *push* 2024-08-06; última *release* v0.3.0 (2022-09-20) | https://github.com/xinntao/Real-ESRGAN |
| Real-ESRGAN, pesos | `RealESRGAN_x4plus.pth` (67,0 MB), `RealESRGAN_x2plus.pth` (67,1 MB), `realesr-general-x4v3.pth` (4,9 MB) com a *assets* de les *releases*. **No es publica cap SHA-256.** La llicència dels pesos no s'indica explícitament | API de *releases* del repositori; `docs/model_zoo.md` |
| Paquets PyPI `realesrgan` 0.3.0 / `basicsr` 1.4.2 | Sense actualitzacions des de 2022; incompatibles amb torchvision recent (`functional_tensor` eliminat); `basicsr` té el CVE-2024-27763 sense versió corregida | pypi.org; issue #859 del repositori |
| realesrgan-ncnn-vulkan | Binari CLI de 2022 (zip de 45,5 MB), sense SHA-256 publicat, llicència ambigua (MIT segons el README, NOASSERTION segons GitHub) | https://github.com/xinntao/Real-ESRGAN-ncnn-vulkan |
| ONNX Runtime DirectML | «Sustained engineering»: continua tenint suport, però les funcions noves van a Windows ML | https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html |
| ONNX Runtime a Windows | Windows ML és la via recomanada (Windows 11 24H2+) | https://onnxruntime.ai/docs/get-started/with-windows.html |
| onnxruntime-gpu 1.32.0 | CUDA 13 + cuDNN 9 amb els extres `[cuda,cudnn]` (DLL via pip, sense instal·lació global); suport per a cp314 | metadades de PyPI |
| Windows ML (Python) | Paquet `onnxruntime-windowsml` (rodes cp314); l'EP NVIDIA TensorRT-RTX es descarrega sota demanda (RTX 30xx+). Microsoft Learn diu «Python 3.10–3.13», en conflicte amb PyPI | https://learn.microsoft.com/windows/ai/new-windows-ml/ |
| spandrel 0.4.2 | MIT, mantingut; necessita torch; no declara suport per a 3.14 | https://github.com/chaiNNer-org/spandrel |

### Proposta (pendent d'autorització)

1. **Conversió controlada a ONNX**, en un entorn temporal separat (`.venv-export`, amb torch per a CPU, ~130 MB de baixada): definició pròpia de l'arquitectura (RRDBNet / SRVGGNet, BSD-3), càrrega amb `torch.load(weights_only=True)` (no executa codi arbitrari dels `.pth`) i exportació a ONNX. Després s'esborra l'entorn temporal.
2. **Pesos**: `realesr-general-x4v3.pth` (4,9 MB, model petit) i `RealESRGAN_x4plus.pth` (67 MB), baixats de les URL oficials de les *releases*. En no haver-hi suma de verificació oficial, se'n registrarà el SHA-256 en baixar-los (*trust on first use*) a `models/MANIFEST.json`, amb l'origen i la data.
3. **Inferència**: primer amb `onnxruntime` per a CPU (17 MB), com a referència, i després amb la GPU via `onnxruntime-windowsml`, mesurant si l'EP de NVIDIA o DirectML aporten un benefici real. No s'instal·larà CUDA. `onnxruntime-gpu` amb cuDNN (DLL de centenars de MB) només s'estudiaria si Windows ML no funciona.
4. **Pipeline**: inferència ×4 per tessel·les amb solapament i cancel·lació entre tessel·les, i després **un sol** redimensionament Lanczos a la mida final. És inevitablement un segon remostreig, i quedarà declarat a l'informe.
5. **Benchmark**: els mateixos casos i zones que §4, i a més memòria de GPU, latència i estabilitat. Si no supera el clàssic de manera convincent (a la revisió visual, no només en PSNR), el motor quedarà com a opcional i no predeterminat.

Riscos coneguts: llicència dels pesos no explícita, cap suma de verificació oficial, codi original sense manteniment, i possible invenció de textura (es mostrarà sempre com a «reconstrucció estimada»).
