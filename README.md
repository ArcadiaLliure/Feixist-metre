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
python -m feixistometre.import_rtve
```
També es pot iniciar des de la barra lateral de Streamlit. El procés valida els 947 municipis, el recompte de vots i la cobertura de l'escrutini abans de generar el CSV. No crea dades inventades ni desa conjunts parcials. Els resultats oficials definitius poden diferir. L'importador encara necessita una prova d'integració amb la web en directe.

Fonts: [Ministeri de l'Interior, dades obertes](https://infoelectoral.interior.gob.es/es/elecciones-celebradas/datos-abiertos/); [RTVE, resultats provisionals](https://resultados-elecciones.rtve.es/generales/2026/congreso/catalunya/); cartografia i catàleg municipal: [ICGC / Generalitat, Dades Obertes](https://analisi.transparenciacatalunya.cat/). Consulteu les condicions de reutilització de la font abans de redistribuir-ne el conjunt de dades. El CSV de Castella i Lleó aportat inicialment no s'inclou.

## Indicadors
Feixistòmetre: VOX + FO + PP + SALF, selecció editorial configurable. Catalanòmetre: pestanya preparada, sense candidatures preassignades. Es poden explorar totes les candidatures i exportar els resultats. Els percentatges comarcals ponderen pels vots vàlids; les comarques incompletes no es pinten. L'indicador descriu vots agregats, no persones. La clau INE permet unir en el futur altres fonts estadístiques territorials, sense inferir causalitat individual.

## Proves
```bash
python -m unittest discover -s tests
```
