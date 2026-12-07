# Wallpaper Studio — Especificació funcional i tècnica

**Versió:** 1.0 · **Data:** 2026-12-06 · **Estat:** proposta per implementar i validar en Windows 11

## 1. Objectiu i abast

Crear una aplicació local per revisar i millorar fotografies, paisatges, captures de videojocs, art abstracte i il·lustracions no explícites adequades. Ha de permetre comparar mètodes de redimensionament i restauració, exportar fons de pantalla i conservar els originals. L'eina no es planteja com una manera d'eludir restriccions de generació o edició de contingut, ni per processar representacions sexualitzades de menors o personatges originalment menors. Utilitzar únicament imatges pròpies o autoritzades i apropiades per a aquest ús.

La prioritat és la fidelitat visual, no el nombre de píxels ni l'agudesa aparent. No prometre que una ampliació sigui resolució nativa, que recuperi informació perduda o que una reconstrucció neuronal sigui una representació fidel de detalls desconeguts.

## 2. Requisits funcionals

- Windows 11, ús local, interfície en català (amb possibilitat de traducció posterior).
- Importació d'imatges des d'una carpeta escollida explícitament. Inventari de noms, format, dimensions, relació d'aspecte i estat. Selecció i revisió manual de les imatges aptes abans de processar un lot. No activar processament automàtic de directoris no revisats ni accedir a biblioteques personals sense permís.
- Entrada: PNG, JPEG i WebP estàtics. Informar de formats no compatibles, fitxers corruptes, imatges animades i errors de lectura. Altres formats són opcionals.
- Preset principal: QHD 2560 × 1440, 16:9. Secundaris: 1920 × 1080 i 3840 × 2160. Permetre mida personalitzada només amb límits raonables.
- Respectar la composició i evitar deformacions. Per a imatges que no encaixin exactament, mostrar opcions explícites de retall o marges, amb previsualització. No retallar ni afegir marges silenciosament. No utilitzar extensió generativa del llenç.
- Comparador abans/després amb zoom sincronitzat i vista de la imatge completa. Previsualització del retall. Etiquetar clarament el motor aplicat, la resolució, el temps i si s'ha reconstruït informació amb IA.
- Conservació dels originals, sense sobreescriptura ni eliminació automàtica. Carpeta de sortida escollida. Avís si la destinació coincideix amb l'origen.
- Detecció de duplicats exactes mitjançant hash del fitxer; suggerir-los sense eliminar-los. Els duplicats perceptuals, si es desenvolupen, només són candidats a revisió humana.
- Cua de fitxers aprovats per l'usuari, progrés, cancel·lació i tractament d'errors independent per element.
- Exportació PNG per defecte. Validar dimensions, integritat de descodificació i mode de color després de desar. Si ja té la mida objectiu, evitar un reescalat innecessari.
- Informe local amb estat, dimensions inicials i finals, motor i paràmetres, temps, advertiments i ruta relativa. No incloure miniatures ni informació personal innecessària en els logs.

## 3. Proposta de motors

### Fase A — Referència clàssica

Utilitzar Pillow i comparar Lanczos i bicúbic. La implementació ha de treballar a partir de l'original, mantenir la relació d'aspecte i evitar redimensionaments acumulatius. Respectar orientació EXIF, transparència i perfils ICC. Definir explícitament la política de conversió de color; no limitar-se a etiquetar com a sRGB píxels que encara estan en un altre espai de color.

La referència inicial ha de ser una conversió sense filtres addicionals. Una correcció de nitidesa moderada només s'ha d'oferir quan es demostri útil en la comparació; evitar halos, contorns dobles i soroll reforçat. El tractament de soroll és opcional i desactivat per defecte.

### Fase B — Avaluació de superresolució local

Avaluar Real-ESRGAN en fotografies i paisatges autoritzats i adequats. Verificar primer la documentació original, la llicència del codi i dels pesos, la compatibilitat de versions i la integritat dels fitxers descarregats. No prometre compatibilitat amb una GPU no identificada. Considerar alternatives locals si el manteniment, la qualitat o les dependències ho justifiquen.

Les sortides neuronals poden inventar textura o modificar detalls; mostrar-les com a versions reconstruïdes, no com a restauracions exactes. No utilitzar generació de contingut, restauració facial generativa ni modificació semàntica de persones. No entrenar ni ajustar models amb fitxers personals.

### Fase C — Rendiment i maquinari

Inventariar la GPU, VRAM, RAM, CPU, sistema i controladors del PC sense recollir identificadors personals. Avaluar CPU com a referència i acceleració compatible si existeix. ONNX Runtime / Windows ML o el backend suportat pel motor seleccionat poden ser candidats; no incorporar-los si no aporten un benefici mesurat. DirectML continua disponible, però cal revisar la documentació vigent sobre el seu estat de manteniment.

No imposar una instal·lació CUDA, Vulkan o Python global. Prioritzar entorns aïllats i components opcionals. Si l'acceleració falla, oferir una alternativa clàssica i informar del motiu.

## 4. Qualitat visual

Fer servir un conjunt de proves propi i adequat: patrons sintètics de línies, gradients i quadrícules; paisatges, objectes, arquitectura, textures i captures de videojocs autoritzades. Incloure vores diagonals, branques, tipografia, ombres, transparències i colors saturats. Per comparar fidelitat, partir també de referències d'alta resolució i generar còpies degradades de manera controlada.

Comparar els motors a la mateixa mida de sortida i amb les mateixes zones de retall. Revisar a zoom del 100% i a pantalla completa. Puntuar nitidesa, conservació de textura, halos, soroll, bandes en gradients, fidelitat cromàtica, artefactes i temps. Mètriques com PSNR i SSIM són auxiliars quan existeix referència; no equivalen a qualitat perceptiva ni justifiquen elegir automàticament IA. Mantenir el resultat clàssic com a referència i deixar la selecció a l'usuari.

## 5. Arquitectura i interfície

Proposta inicial: Python compatible amb les dependències verificades, Pillow, PySide6 o una GUI equivalent justificada, pytest. Separar presentació, inventari i metadades, motors, gestió de tasques, exportació i configuració. Definir contractes dels motors amb resultats i errors comuns. Mantenir el backend neuronal opcional i separat del nucli.

Pantalles: biblioteca i selecció; comparador; cua i resultats; configuració. Tema fosc amb suport DPI alt, teclat, textos llegibles, disseny adaptable. No afegir serveis residents, sincronització al núvol, telemetria ni processos d'inici automàtic.

## 6. Robustesa i privadesa

- Processar localment. Només permetre connexions explícites per instal·lar dependències o obtenir models oficials verificats; no enviar imatges a serveis externs.
- Mostrar la mida estimada dels components opcionals i demanar autorització abans d'instal·lar-los.
- No seguir enllaços simbòlics o junctions fora de la carpeta autoritzada. Limitar mida i píxels d'entrada per evitar consum descontrolat de memòria.
- Tractar Unicode, espais, noms repetits, destinacions de només lectura, manca d'espai i cancel·lació.
- Escriure fitxers temporals i validar abans de publicar la sortida. No deixar una exportació parcial amb aparença de resultat correcte.
- No ocultar errors ni reportar èxit sense verificar l'arxiu resultant. No desactivar proteccions del sistema.
- Respectar l'abast de contingut de la secció 1. El lot requereix revisió i selecció explícites.

## 7. Validació i lliurables

Proves unitàries de dimensions, aspecte, orientació, color, transparència, hashes, col·lisions de noms, cancel·lació i errors; proves d'integració amb imatges sintètiques o autoritzades i adequades; proves GUI mínimes i comprovació en Windows. El test de preservació d'originals ha de comprovar els hashes abans i després.

Lliurables: repositori local, README de posada en marxa, entorn reproduïble amb versions fixades, tests, informe de comparativa, GUI executiva i instruccions de desinstal·lació. Un executable portàtil és opcional després de validar la versió de desenvolupament. No incloure claus ni dades personals.

Criteris d'acceptació: cap original modificat, totes les exportacions declarades correctes es poden obrir i tenen les dimensions promeses, l'usuari controla retall i selecció de motor, cancel·lació efectiva, processament local i errors visibles. L'IA només s'ofereix si aporta valor demostrat i s'explica el seu risc de reconstrucció.

## 8. Referències tècniques verificades

- Pillow, ImageOps: https://pillow.readthedocs.io/en/stable/reference/ImageOps.html
- Pillow, Image: https://pillow.readthedocs.io/en/stable/reference/Image.html
- Real-ESRGAN (repositori original): https://github.com/xinntao/Real-ESRGAN
- ONNX Runtime per a Windows: https://onnxruntime.ai/docs/get-started/with-windows.html
- Estat del proveïdor DirectML: https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html

Les versions exactes, llicències i prestacions encara no s'han verificat al PC de destinació; Claude Code les ha de validar abans d'instal·lar i implementar.
