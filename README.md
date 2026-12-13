# Feixistòmetre
Atles electoral interactiu de Catalunya, en català. Streamlit + Folium.

## Instal·lació
```bash
pip install -r requirements.txt
streamlit run app.py
```
Streamlit Community Cloud: repositori ArcadiaLliure/Feixist-metre, branca main, app.py.

## Dades
El format canònic és CSV llarg: ine (5 dígits), municipality, election, party, votes, census, turnout, blank, null, source_url. Una fila per municipi i candidatura, incloent zeros explícits. No es limita a cap bloc electoral. Els totals municipals es compten una sola vegada. Els fitxers es desen a data/elections/.

Per obtenir els resultats provisionals del Congrés del 29/11/2026:
```bash
python -m feixistometre.import_vilaweb
```
També es pot iniciar des de la barra lateral de Streamlit. El procés valida el recompte de vots i la cobertura de l'escrutini. Es permet provisionalment l'absència exclusiva de la Vansa i Fórnols (INE 25909) quan el seu escrutini no es pot confirmar; es publica un CSV amb 946 de 947 municipis en aquest cas. No es creen dades inventades. La interfície indica els municipis absents i els agregats només cobreixen els municipis disponibles. Els resultats oficials definitius poden diferir.

Fonts: [VilaWeb, resultats municipals](https://www.vilaweb.cat/noticies/resultats-eleccions-espanyoles-2026-municipi/); [Ministeri de l'Interior, dades obertes](https://infoelectoral.interior.gob.es/es/elecciones-celebradas/datos-abiertos/); [RTVE, resultats provisionals](https://resultados-elecciones.rtve.es/generales/2026/congreso/catalunya/); cartografia i catàleg municipal: [ICGC / Generalitat, Dades Obertes](https://analisi.transparenciacatalunya.cat/). Consulteu les condicions de reutilització de la font abans de redistribuir-ne el conjunt de dades. El CSV de Castella i Lleó aportat inicialment no s'inclou.

## Indicadors
Feixistòmetre: VOX + FO + PP + SALF, selecció editorial configurable. Catalanòmetre: pestanya preparada, sense candidatures preassignades. Es poden explorar totes les candidatures i exportar els resultats. Els percentatges comarcals ponderen pels vots vàlids; les comarques incompletes no es pinten. L'indicador descriu vots agregats, no persones. La clau INE permet unir en el futur altres fonts estadístiques territorials, sense inferir causalitat individual.

## Proves
```bash
python -m unittest discover -s tests
```

## Cartografia i arquitectura
El mapa permet alternar entre comarques i municipis (947 polígons), i fer clic en una comarca per explorar-ne els municipis. Els colors es calculen amb el mateix indicador i una escala global per al nivell territorial escollit. Les dades absents es distingeixen dels zeros.

La cartografia municipal prové del [Mapa municipal de Catalunya](https://analisi.transparenciacatalunya.cat/Urbanisme-infraestructures/Mapa-municipal-de-Catalunya/mxiy-fthq) (ICGC / Generalitat). El servei valida la correspondència dels polígons amb el catàleg per codi INE. Es pot proporcionar una còpia del GeoJSON original a `data/municipis.geojson`.

Arquitectura modular (un únic desplegament Streamlit):
- `geography.py`: catàleg i adaptadors de cartografia.
- `elections.py`: normalització i agregacions electorals.
- `map_service.py`: interfície reutilitzable per calcular indicadors i generar GeoJSON temàtic, sense dependències de Streamlit ni Folium.
- `app.py`: adaptador de presentació Streamlit/Folium.

Aquestes fronteres permeten exposar posteriorment els serveis mitjançant una API HTTP i desplegar-los independentment si convé; no hi ha encara cap API Gateway de xarxa ni microserveis desplegats per separat.


### Cercador territorial i scrollytelling

La cerca local (mínim tres caràcters, sense distinció d'accents o majúscules) permet seleccionar un municipi pel codi INE o una comarca pel codi comarcal. El catàleg municipal oficial ja conté la relació N:1 entre municipis i comarques; no es duplica ni es fan unions per nom. Referències: [Mapa municipal de Catalunya, Dades obertes](https://analisi.transparenciacatalunya.cat/Urbanisme-infraestructures/Mapa-municipal-de-Catalunya/mxiy-fthq) i [taula oficial de correspondències d'Idescat](https://www.idescat.cat/codis/?id=50&n=84).

El filtre es manté en els quatre estats del relat; els polígons no seleccionats són blancs i no interactius. Les xifres de comarca es calculen amb la suma dels numeradors dividida per la suma dels denominadors dels municipis amb dades. L'escala cromàtica global no canvia. La creu del mapa se situa sobre el punt més septentrional del perímetre seleccionat i comparteix la mateixa acció de cancel·lació que la del cercador. En cancel·lar es recupera la vista anterior. Les exportacions de Streamlit continuen incloent tot Catalunya.


### Laboratori d'hipòtesis

La pestanya nova creua per codi INE les dades electorals i les proporcions de població per lloc de naixement (Idescat 2025). La mostra és comuna als dos predictors i exclou denominadors nuls i observacions absents. Permet escollir Pearson ordinari o ponderat pel denominador electoral; Spearman i les rectes dels diagrames són sempre no ponderats.

Els dos mapes de Pearson local són comparables (escala fixa −1 a +1). Cada municipi amb dades és el centre d'una finestra adaptativa dels k municipis amb dades més propers, incloent-hi ell mateix; per defecte k=30. La distància és entre centroides sobre una esfera. Una finestra de variància nul·la queda sense resultat. Les finestres se solapen: no són contrastos locals de significació ni efectes causals.

La regressió OLS/WLS utilitza percentatges en punts percentuals i pren com a categoria de referència els nascuts a Catalunya. Es poden afegir controls de log-població, participació i efectes fixos comarcals. El contrast de Wald compara el coeficient de nascuts a la resta d'Espanya amb el de nascuts a l'estranger. La covariància HC3 no corregeix l'autocorrelació espacial: els intervals i p-valors són nominals, exploratoris. No es pot inferir el vot individual ni la causalitat de les associacions municipals. Les dades electorals i demogràfiques no corresponen al mateix any.


### Controls socioeconòmics i diferència de correlacions

El laboratori incorpora una instantània municipal d'[Idescat · El municipi en xifres](https://www.idescat.cat/emex/) mitjançant la seva [API oficial EMEX](https://www.idescat.cat/dev/api/emex/). Es conserva la referència temporal, unitat, font i cobertura de cada indicador a `data/controls/sources.json`. Les variables no tenen necessàriament el mateix any: el coneixement del català és de 2011 (capacitat declarada, no identitat lingüística), l'habitatge de 2021, l'educació i l'IRPF de 2024 i les altres segons la font. Les afiliacions sectorials corresponen a la ubicació del compte de cotització, no al domicili dels treballadors. Es descarten proporcions sectorials amb desviació de la suma superior a 5 punts i indicadors redundants. L'atur registrat per mil habitants no és la taxa d'atur.

L'importador addicional de l'[Atles de distribució de renda de les llars de l'INE](https://ine.es/dyngs/INEbase/es/operacion.htm?c=Estadistica_C&cid=1254736177088&idp=1254735976608&menu=resultados) selecciona dades 2024, només municipis (sense districtes ni seccions) i total de sexes. La font complementària s'incorpora quan la instantània i les metadades existeixen i passen les validacions; no s'imputen valors. Es pot executar `python -m feixistometre.controls` i `python -m feixistometre.ine_controls` per regenerar les instantànies. Cal revisar l'any de referència de cada variable i la disponibilitat de dades abans d'actualitzar un estudi.

El tercer mapa mostra Δr = r(resta d'Espanya) − r(estranger) en escala fixa [−2,+2]. El signe indica quin coeficient és més positiu, no la diferència de magnitud absoluta ni una prova de significació. Els mapes continuen sent correlacions brutes. El model ajustat es compara amb un model brut estimat sobre la mateixa mostra de casos complets. Els intervals HC3 són nominals, i s'afegeix el Moran I descriptiu dels residus (8 veïns) com a diagnòstic espacial, no com a correcció inferencial. Els controls són seleccionables, no s'apliquen tots alhora per evitar col·linearitat i pèrdua de cobertura. S'inclou una anàlisi de sensibilitat a finestres de 15, 30, 50 i 100 municipis.


### Ampliació demogràfica: lloc de naixement per edat i any

El selector **Població de referència** del laboratori manté les candidatures, el denominador electoral, els controls i la finestra espacial de l'anàlisi original. Permet substituir les tres proporcions de lloc de naixement per:

- Total municipal de 2025 (mode original).
- Franges 0–19, 20–39, 40–59 i 60+ de 2025 (població de cada franja com a denominador).
- Total municipal de 2001, 2011 i 2021–2025 (població de cada any com a denominador).

Els mapes, la regressió i els diagnòstics es recalculen amb la composició seleccionada. La categoria de referència de la regressió continua sent els nascuts a Catalunya dins del mateix univers. La mida i la densitat municipals dels controls continuen referides a 2025. S'afegeixen tres controls opcionals d'estructura d'edat amb el grup 0–19 de referència. El desglossament de la resta d'Espanya compara Pearson brut i parcial sobre una mostra comuna a totes les files (amb la ponderació i els controls seleccionats); l'elecció no canvia entre anys. La mostra dels mapes seleccionats pot diferir de la de la taula comparativa.

**Font i reproducció:** [Idescat, CENSPH 535](https://www.idescat.cat/pub/?id=censph&n=535), export original en castellà `censph535mun.csv` (SHA-256: `77b8926ec757ffd50a055f0bd9bdfb9196fc76b309f1d9263598817794f09b2b`). Es compten només els registres de sexe total i concepte població, s'exclou la fila Catalunya i s'agreguen les franges quinquennals completes. Els totals publicats es conserven, no se substitueixen per la suma de categories; s'admet l'arrodoniment independent de la font amb una tolerància de sis persones per cel·la quinquennal agregada. Els fitxers reduïts `data/demography/censph-535-*.csv` conserven les xifres absolutes. No cal descarregar el fitxer original a cada execució:

```bash
python -m feixistometre.birthplace_series censph535mun.csv
python -m unittest discover -s tests
```

Les fonts de 2025 coincideixen en els quatre recomptes totals per als 947 municipis. La Canonja no té dades el 2001 i una franja 0–19 no té residents el 2025; els percentatges corresponents queden absents i no s'imputen com a zeros. Es resol la correspondència de noms amb les normalitzacions ja documentades i les unions electorals es fan per INE. Per als anys històrics s'empra el catàleg municipal actual: els canvis territorials històrics poden limitar la comparabilitat.

**Límits:** la taula no segueix individus o famílies al llarg del temps. Les franges d'edat no equivalen a generacions migratòries. Ni el CSV ni les correlacions permeten identificar el lloc de naixement dels pares o avis (G1/G2) ni el vot individual. El bloc generacional següent és un model sintètic calibrat a escala catalana, no una observació ni una validació genealògica municipal.


### Model generacional G0/G1/G2 (estimació sintètica)

El carrusel agrupa el naixement a la resta d’Espanya i les estimacions d’ascendència al mapa **Resta de l’Estat espanyol o ascendents resta de l’Estat espanyol**. La dada observada de nascuts fora d’Espanya es consulta només al mapa independent de nascuts a l’estranger. Els mapes independents de nascuts a Catalunya i a l’estranger i la diferència de correlacions conserven els càlculs i la mostra anteriors.

El selector no recarrega ni mou el mapa i el carrusel recorda l’etapa i l’opció en la mateixa pestanya. Les estimacions G1+G2 (sense G0) i les dels progenitors només es mostren per al total de 2025. El panell enllaça la font censal i electoral, el calibratge, els càlculs i els límits d’interpretació. Permet comparar **0, exactament 1 o 2 progenitors nascuts a la resta d’Espanya**, només per a residents nascuts a Catalunya. Es manté el denominador de tota la població municipal. El grup 0 pot incloure persones amb avis de la resta d’Espanya. El [CSV central de progenitors](data/demography/parent-counts-2025.csv) reutilitza la probabilitat calibrada per cohort $p$ i l’homogàmia $h$: dos progenitors $hp + (1-h)p^2$, un $2(1-h)p(1-p)$ i zero $h(1-p) + (1-h)(1-p)^2$. Un i dos sumen G1; els tres grups sumen la població nascuda a Catalunya. No són dades observades ni una mesura de nacionalitat.

Al laboratori, el bloc **Pares i avis · model generacional (estimació)** compara quatre indicadors sobre la població total municipal de 2025: G0 (nascuts a la resta d'Espanya, observat); G1 (nascuts a Catalunya amb almenys un progenitor nascut a la resta d'Espanya); G2 (nascuts a Catalunya amb tots dos progenitors nascuts a Catalunya i almenys un avi nascut a la resta d'Espanya); i la suma G0+G1+G2. Els grups no se solapen. G1 admet un altre progenitor nascut a l'estranger; G2 admet altres avis nascuts a l'estranger. No es tracta de nacionalitat, identitat o genealogia personal.

**Calibratge:** [CED, Origen de la població. Catalunya, 1920–2021, p. 16](https://ced.cat/wp-content/uploads/2024/02/PUB_Cat40_CED_web_v3-1.pdf#page=16). Els marges centrals de 2021 són G1 amb algun progenitor de fora (65,8 − 35,9 = 29,9% del total), G1 amb progenitor de la resta d'Espanya (29,9% × 74,2% = 22,1858% del total), i G2 amb algun avi de fora (75 − 65,8 ≈ 9,2% del total). Aquest darrer marge procedeix d'una aproximació del CED, no d'un cens dels avis; no identifica la procedència concreta dels avis. El model distribueix aquest marge entre resta d'Espanya i estranger d'acord amb les proxies. Les xifres són arrodonides a la font.

**Model:** per cada cohort quinquennal de nascuts a Catalunya, es pren la composició de naixement de la cohort presumpta del progenitor/avi a l'any censal disponible més pròxim al naixement del seu descendent (2001–2025, limitat a l'any d'estudi). S'utilitza el punt mig de l'edat (87 anys per a 85+), i s'aplica un salt generacional central de 30 anys. Per cohorts més antigues s'utilitza el primer cens disponible i l'interval obert 85+. Es regularitza la distribució municipal amb 100 pseudorecomptes de la mateixa cohort de Catalunya (incloent una persona per categoria per evitar zeros). A les cel·les absents s'utilitza només el prior regional. És una proxy de població resident, no una observació de qui va tenir fills ni del municipi on vivia la família.

La distribució de naixement del progenitor es transforma mitjançant dos multiplicadors d'odds (resta d'Espanya i estranger respecte de Catalunya) ajustats només als dos marges G1 de 2021. Amb probabilitat marginal p d'una categoria i homogàmia h, la probabilitat que almenys un progenitor pertanyi a la categoria és 1 − [h(1−p) + (1−h)(1−p)^2]. La probabilitat de dos progenitors nascuts a Catalunya és h*p_C + (1−h)*p_C^2. Per a G2 es multiplica aquesta probabilitat per la probabilitat de tenir algun avi de la resta d'Espanya, assumint independència de les dues parelles d'avis condicionada a la proxy. S'ajusta un multiplicador comú per als avis nascuts fora al marge aproximat G2 de 2021. Els paràmetres s'apliquen a 2025 i s'agrega amb la població nascuda a Catalunya de cada edat, conservant els totals publicats. Cap vot participa en el calibratge.

**Sensibilitat:** cinc escenaris deterministes varien el salt (25/30/35), l'homogàmia (0,15/0,30/0,45), el prior (50/100/200) i els marges aproximats G1 i G2. Els mínims/màxims són rangs dels escenaris examinats, **no intervals de confiança**. El calibratge català no valida les estimacions de cada municipi i no permet descartar errors territorials sistemàtics; les inferències locals i les correlacions són exploratòries. La taula de Pearson brut/ajustat usa la mateixa mostra i ponderació en els cinc escenaris; els mapes reusen la finestra local i els controls corrents. El bloc generacional sempre és 2025, encara que el selector superior sigui un altre any o franja. Les regressions del model observat no es modifiquen. La regressió múltiple generacional opcional inclou G0, G1, G2 i nascuts a l'estranger, deixant com a referència la resta de residents; exclou la suma G0+G1+G2. Mostra coeficients descriptius i R² per escenari, sense intervals ni p-valors nominals per als predictors sintètics.

**Reproducció:** amb l'export original CENSPH 535 en castellà (mateix SHA-256 documentat més amunt):

```bash
python -m feixistometre.generations censph535mun.csv
python -m unittest discover -s tests
```

El desplegament llegeix `data/demography/generations-2025.csv` i `generations-2025.json` (paràmetres, marges calibrats i agregats per escenari); no necessita el fitxer original. Les estimacions només utilitzen les estadístiques agregades per edat i lloc de naixement.

### Escenari de vot del grup (simulació, no predicció)

El mapa d’origen del carrusel té una subpestanya d’escenaris per al total actual (2025). Reutilitza les candidatures i l’elecció actives. Sempre calcula sobre **vots vàlids** (inclosos els blancs), encara que el mapa de correlacions utilitzi una altra base. Permet escollir G0, G1+G2, G0+G1+G2 o 0/1/2 progenitors, amb les mateixes definicions demogràfiques que abans. No aplica controls de regressió, ni usa Pearson com si fos una probabilitat.

Amb `y` com a fracció municipal observada de vot al conjunt de candidatures i `p` com a fracció del grup entre els residents (proxy de la fracció entre vots vàlids), s’imposa `y = p·g + (1−p)·r`, on `g` és el suport del grup i `r` el de la resta. El selector fixa una diferència hipotètica `d = g−r` de 0, ±10 o ±20 punts percentuals. La simulació parteix de `g = y + (1−p)·d` i la limita al rang compatible amb els marges: `[max(0,(y−1+p)/p), min(1,y/p)]`. Si s’arriba al límit, la diferència efectiva pot ser menor que la demanada. Amb 0 pp, el mapa reprodueix el resultat municipal dels vots vàlids allà on hi ha grup i dades. Els agregats es ponderen per `p × vots vàlids`, només sobre municipis coberts. El rang **no és un interval de confiança** i no inclou l’error de la proxy ni del model d’ascendència. Si `p=0` o les dades són absents o invàlides, no es pinta el municipi.

El cens demogràfic d’Idescat i el model del CED (a dalt) descriuen residents, no electors ni votants. L’edat, la nacionalitat i la participació fan que aquests universos difereixin. Ni els marges municipals ni la correlació identifiquen les preferències del grup. No es prediu què passaria si canviessin la participació, l’oferta electoral o les preferències. Per estimar el vot real caldria una font independent que creués el grup amb el vot o la intenció de vot. Referència dels límits per marges: [Duncan i Davis (1953), *An Alternative to Ecological Correlation*](https://doi.org/10.2307/2088122).
