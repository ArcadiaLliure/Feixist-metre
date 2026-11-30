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
