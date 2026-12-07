# Guia d'ús de Wallpaper Studio

Aquesta guia explica, pas a pas, com convertir les teves imatges en fons de pantalla i com netejar fotos duplicades. Per als detalls tècnics, vegeu [decisions.md](decisions.md) i [benchmark.md](benchmark.md).

> Totes les captures d'aquesta guia s'han fet amb imatges sintètiques generades per l'app mateixa (`tools/screenshots.py`).

## Índex

1. [Abans de començar](#1-abans-de-començar)
2. [Biblioteca: tria i aprova les imatges](#2-biblioteca-tria-i-aprova-les-imatges)
3. [Comparador: quin motor faig servir?](#3-comparador-quin-motor-faig-servir)
4. [Cua i resultats: genera els fons](#4-cua-i-resultats-genera-els-fons)
5. [Configuració](#5-configuració)
6. [Duplicats: neteja fotos repetides](#6-duplicats-neteja-fotos-repetides)
7. [Preguntes freqüents](#7-preguntes-freqüents)

## 1. Abans de començar

- **Els originals no es toquen mai** en preparar fons: l'app llegeix les imatges i escriu PNG nous en una altra carpeta.
- Organitza-ho en dues carpetes, per exemple `C:\Fons\originals` (les imatges que vols convertir) i `C:\Fons\sortida` (on es desaran els fons). La de sortida ha de ser diferent de la d'origen.
- Formats d'entrada: PNG, JPEG i WebP estàtics, fins a 120 MP. Sortida: PNG.
- La mida per defecte és **QHD 2560 × 1440**. La pots canviar a Configuració.

Obre l'app amb doble clic a `WallpaperStudio.bat`, o des de PowerShell:

```powershell
.\.venv\Scripts\python.exe -m wallpaper_studio
```

## 2. Biblioteca: tria i aprova les imatges

![Biblioteca](img/1-biblioteca.png)

1. **Tria la carpeta d'origen…** i prem **Inventaria**. Marca «Inclou les subcarpetes» si cal.
2. La llista mostra cada imatge amb el format, les dimensions, la proporció i l'estat. Està ordenada en tres grups:
   - **Coincideix**: ja té la proporció de la pantalla (16:9). No cal decidir res.
   - **Cal decidir**: té una altra proporció. Has de triar Retall o Marges.
   - **No aptes**: malmeses, animades o massa grans. No es poden processar.
3. Selecciona files (Maj + clic per a un grup sencer) i:
   - **Espai** aprova o desaprova les seleccionades.
   - **C** = Retall: omple tota la pantalla i talla el que sobra. La zona enfosquida de la previsualització és la que es descarta. Mou els controls **Posició horitzontal/vertical** per triar què es queda.
   - **M** = Marges: la imatge sencera, amb franges del color triat a Configuració.

**Retall o Marges?** Si la proporció és semblant i el que t'interessa no toca les vores, Retall. Si la diferència és gran (una foto vertical o quadrada) o no vols perdre res, Marges. Si la diferència és d'1 o 2 píxels, és igual: no es veurà.

## 3. Comparador: quin motor faig servir?

![Comparador](img/2-comparador.png)

Dues vistes de la mateixa imatge a la mida final, amb un motor diferent a cada una. El zoom i el desplaçament estan sincronitzats.

- **F** ajusta a la finestra (reduït: no serveix per jutjar la nitidesa).
- **1** = 100 % real (1 píxel de la imatge = 1 píxel de la pantalla). **2 / 4 / 8** amplien més.
- Arrossega per moure't: les dues vistes es mouen alhora.

| Motor | Quan |
|---|---|
| **Lanczos** | Opció per defecte. Fotos, paisatges, il·lustracions. |
| **Bicúbic** | Captures amb text o interfície: fa menys halos. |
| **Real-ESRGAN general x4v3 · GPU** | Opcional i experimental. Il·lustracions amb línies netes que cal ampliar. «Inventa» detall: a la captura de dalt, la vora és més nítida però hi apareix un halo taronja. |
| **… per ampliar · Lanczos per reduir** | Mode mixt per a lots amb mides barrejades: neuronal només on cal ampliar. |
| **Original (píxels sense interpolar)** | Només per comparar. No s'exporta. |

Deixa la casella **nitidesa** desactivada: gairebé duplica els halos.

Les diferències només es veuen a **100 % o més**. Si no hi veus una millora clara, queda't amb Lanczos.

## 4. Cua i resultats: genera els fons

![Cua i resultats](img/3-cua.png)

1. **Tria la carpeta de sortida…**
2. Tria el **motor** del lot.
3. **Inicia el lot…** i confirma. El pots cancel·lar en qualsevol moment: el que no s'ha fet queda «pendent».
4. Cada fitxer es diu `<nom>_<amplada>x<alçada>_<motor>.png`. Si ja existeix, s'hi afegeix `_2`, `_3`…: no se sobreescriu mai res.
5. A la carpeta de sortida queda un informe `informe-….csv` (s'obre amb Excel) i `.json`, amb el motor, la composició, el temps i els errors de cada imatge.

**Si alguna falla:** en acabar, les completades es desmarquen a la Biblioteca i les fallides continuen aprovades. Canvia el motor si cal i torna a prémer «Inicia el lot…»: només es processen les que falten.

> El motor neuronal només amplia: si una imatge s'ha de reduir, dona error. Fes servir el mode mixt o Lanczos.

## 5. Configuració

- **Mida de sortida**: QHD (2560 × 1440), Full HD, 4K o personalitzada (de 320 × 240 a 7680 × 4320).
- **Motor per defecte**.
- **Color**: «Convertir a sRGB» (recomanat) o conservar el perfil original.
- **Color dels marges**.
- **Nitidesa**: desactivada per defecte.

Es desa a `%LOCALAPPDATA%\WallpaperStudio\config.json`. No s'hi guarda cap ruta.

## 6. Duplicats: neteja fotos repetides

![Duplicats](img/4-duplicats.png)

Busca la mateixa foto encara que tingui una altra mida, format o compressió (per exemple, l'original i la que es va enviar per missatge).

1. **Tria la carpeta…** i **Cerca duplicats**.
2. Cada grup té una **millor còpia** (més resolució; si empaten, la més antiga) i les altres fotos. La columna «Semblança» explica la relació:
   - **còpia exacta de …**: els mateixos bytes. Es marca sola.
   - **mateixa foto que … (altra mida o compressió)**: es marca sola.
   - **semblant: … altre color o brillantor (edició?)** o **retall o contingut diferent**: **no es marca mai sola**. Mira-te-la a la dreta i decideix tu.
3. A la dreta veus la que **es conserva** i la **seleccionada**.
4. **Envia les marcades a la paperera…** i confirma.

Proteccions:

- Van a la **Paperera de reciclatge**: les pots recuperar mentre no la buidis.
- De cada grup se'n conserva **com a mínim una**. L'app no et deixa marcar-les totes.
- Just abans d'eliminar-ne cada una, es comprova que no hagi canviat i que la que es conserva continuï existint.
- En unitats de xarxa o USB no hi ha paperera: l'app no hi elimina res.
- Només analitza PNG, JPEG i WebP. Les fotos HEIC o RAW s'ignoren i es compten.

Consell: la primera vegada, prova-ho amb una còpia d'una carpeta petita.

## 7. Preguntes freqüents

**Per què l'app diu «Cal decidir» si la imatge ja es veu bé com a fons a Windows?**
Perquè Windows retalla pel centre automàticament (mode «Rellenar»). L'app t'obliga a triar-ho explícitament per no tallar res sense que ho sàpigues. Si el centre et va bé, tria Retall.

**La mida de sortida vol dir que tindré més detall?**
No. Ampliar una imatge no recupera informació: Lanczos interpola i el motor neuronal fa una reconstrucció estimada. Per això l'app avisa amb «la mida de sortida no implica resolució nativa».

**El motor neuronal surt com a «no disponible».**
És opcional. Cal instal·lar-lo (vegeu el [README](../README.md#motor-neuronal-opcional-real-esrgan-local)) i el projecte ha d'estar en una ruta curta, per exemple `C:\WallpaperStudio`. Passant el ratolí per sobre de l'opció veuràs el motiu exacte.

**S'envia alguna imatge a internet?**
No. Tot es processa a l'ordinador. Només es connecta a internet si tu executes la instal·lació de dependències o la descàrrega opcional dels models.

**Com ho desinstal·lo?**
Esborra la carpeta del projecte i `%LOCALAPPDATA%\WallpaperStudio`. No s'instal·la res més enlloc (vegeu el [README](../README.md#desinstal·lació)).
