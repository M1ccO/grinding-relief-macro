# FreeCADin yhden painalluksen Grinding Relief -työkalun toteutustutkimus

## Johdon tiivistelmä

Tällainen työkalu on **selvästi toteuttamiskelpoinen FreeCADissa Pythonilla**, ja paras toteutuspolku on tehdä siitä **oma GUI-komento**, joka rekisteröidään `FreeCADGui.addCommand`-rajapinnalla, avaa **Task Panel / QDialog** -pohjaisen parametrisen käyttöliittymän, lukee valitun pyörähdyssymmetrisen olkaedge-reunan geometrian, muodostaa standardi- tai custom-profiilin ja luo lopulta joko **natiivin PartDesign Groove** -piirteen tai varavaihtoehtona **Part::Cut / shape.cut** -boolean-leikkauksen. FreeCADin dokumentaatio tukee tämän arkkitehtuurin kaikki perusosat: komennot, Scripted/FeaturePython-objektit, Part-kappaleiden boolean-operaatiot, Sketcher-skriptauksen, Spreadsheet-parametrisoinnin sekä Qt/PySide-pohjaiset dialogit. citeturn33search1turn25view0turn25view2turn13search0turn14search0turn19search0turn22search4turn34search15

Suosittelen käytännössä kahta toteutustasoa. **MVP-vaiheessa** kannattaa tehdä työkalu komennoksi, joka toimii vain **pyöreille ulkopuolisille akseleille** ja tekee ensin **boolean-cutterin**, koska se on API:n kannalta suoraviivaisin, helppo esikatsella läpinäkyvänä apukappaleena ja vähemmän herkkä PartDesignin profiili- sekä akseliasetusten pienille versiokohtaisille eroille. Kun geometrian tunnistus, standardipresetit ja käyttöliittymä ovat vakaat, voidaan lisätä toinen tulostuspolku, joka rakentaa **Spreadsheet + Sketch + PartDesign::Groove** -ketjun samaan Bodyyn, jolloin lopputulos näkyy puhtaana PartDesign-puuna kuten Chamfer/Fillet. citeturn19search3turn30search0turn18search6turn41view1turn41view0

Standardien osalta on tärkeää erottaa **normitiedon lähde** ja **oletuspresettien käytännön koodaus**. Nykyinen **DIN 509:2022** on aktiivinen, mutta sen täydellinen taulukosisältö ei ole avoimesti saatavilla; avoin **ISO 18388:2016** antaa relief-tyypeille E/F/G/H vastaavat mitoitustaulukot, ja julkinen **IS 3428:2009** kertoo eksplisiittisesti perustuneensa DIN 509:2006 -versioon ja sisältää samankaltaisen taulukkorakenteen. Käytännön ohjelmointia varten on siis perusteltua ottaa ensimmäiseen versioon **ISO 18388 / DIN 509:2006 -johdetut presetit** ja merkitä UI:ssa selvästi, että käyttäjä voi vaihtaa ne custom-arvoihin. citeturn8search10turn8search18turn9view0turn10view0

Teknisesti ratkaisevin osa ei ole itse leikkaus vaan **valitun circular shoulder edge** -reunan tulkinta luotettavasti. FreeCADissa tähän sopii yhdistelmä `Gui.Selection.getSelectionEx()`, valitun `Edge`-aliobjektin `Curve`-tyypin tarkistus (`Part.Circle`), objektin globaalin sijainnin huomiointi sekä viereisten pintojen haku `shape.ancestorsOfType(edge, Part.Face)` -kutsulla. Tämä antaa keskuksen, säteen, akselin ja viereiset kasvot, joista voidaan päätellä, onko kyseessä **shaft shoulder**, **bore shoulder** vai ambivalentti STEP-topologia, jolloin UI:n “Auto / Left / Right / Inside / Outside” -ylikirjoitus on pakollinen. citeturn6view0turn35search0turn4search1

## Suositeltu arkkitehtuuri ja FreeCAD-API

Käytännöllisin kokonaisuus on mallintaa työkalu **kolmeen kerrokseen**. Ensimmäinen kerros on **GUI-komento**, joka näkyy yhtenä työkalupainikkeena ja vastaa valinnan validoinnista, dialogin avaamisesta ja hyväksy/hylkää-elinkaaresta. Toinen kerros on **parametrimalli**, joko kevyt Python-dataclass tai mieluummin `Part::FeaturePython`-pohjainen controller-objekti, johon tallennetaan `TargetEdge`, presetti, mitat, tuotantotapa ja preview-tila. Kolmas kerros on **generatori**, joka muodostaa joko PartDesign-piirteet tai boolean-cutterin. FreeCADin Scripted Objects- ja FeaturePython-dokumentaatio tukee juuri tällaista rakennetta: objektiin lisätään `App::Property...`-ominaisuuksia, ja geometria tuotetaan `execute()`-hookissa, kun taas GUI-näkymä erotetaan view provideriin. Jos objektin halutaan näkyvän 3D-näkymässä, pohjaksi tulee ottaa `Part::FeaturePython`, ei pelkkä `App::FeaturePython`. citeturn25view0turn25view1turn25view2

FreeCAD-komennon rekisteröinti tehdään Pythonissa tyypillisesti komentaluokalla, jolla on `GetResources()`, `Activated()` ja `IsActive()`, ja lopuksi `FreeCADGui.addCommand(...)`. Tämä on juuri oikea tapa saada “Chamfer/Fillet-tyylinen” yksipainikkeinen toiminto. Jos työkalusta tehdään myöhemmin oma ulkoinen workbench tai addon, FreeCADin dokumentaatio suosittelee `Init.py`/`InitGui.py`-rakennetta; ulkoiset workbenchit ovat Python-pohjaisia ja jaettavissa Addon Managerin kautta. citeturn33search1turn33search2turn21search0turn21search7

Alla oleva taulukko kokoaa tärkeimmät rajapinnat ja luokat, joita työkalu tarvitsee.

| Osa-alue | Käytettävät API:t / luokat | Käyttö tarkoituksessa |
|---|---|---|
| Valinta | `FreeCADGui.Selection.getSelectionEx()`, `Selection.addObserver()` | Lue valittu edge, seuraa valintaa, päivitä preview |
| Ydin-geometry | `Part.Edge`, `Part.Circle`, `TopoShape.ancestorsOfType`, `Part.Face`, boolean `cut()` | Circular edge -tunnistus, viereiset pinnat, leikkaus |
| Parametrinen 2D-profiili | `Sketcher::SketchObject`, `sketch.addGeometry`, `Sketcher.Constraint`, `renameConstraint`, `setExpression` | Groove-profiilin luonnos, constraintit, Spreadsheet-linkit |
| Parametrilähde | `Spreadsheet::Sheet`, `set`, `setAlias`, expressions `<<Sheet>>.Alias` | DIN/custom-mittojen keskitetty hallinta |
| PartDesign-lopputulos | `PartDesign::Body`, `PartDesign::Groove`, `Axis`, `Base`, `ReferenceAxis`, `Angle`, `Midplane`, `Reversed` | Natiivi subtractive groove samaan Bodyyn |
| Boolean-varapolku | `Part::Feature`, `Part::Cut`, `shape.cut(tool)` | Yksinkertainen ja robusti fallback |
| GUI | `PySide` / `PySide2` / `PySide6`, `QDialog`, `QFormLayout`, `QStackedWidget`, `QLabel` | Parametridialogi, dynaaminen kenttien näyttö, preview-kuva |
| Draft | `Draft.make_wire`, `Draft.make_label` | Valinnan/mittojen visuaaliset apuobjektit, ei pakollinen ytimessä |

Taulukon valinnat perustuvat FreeCADin Part- ja Sketcher-skriptaukseen, Expressions/Spreadsheet-dokumentaatioon, Scripted Objects -malliin, Qt for Python -widgetteihin sekä virallisiin komentoesimerkkeihin. citeturn19search0turn13search0turn14search0turn36search0turn38view0turn25view2turn34search3turn34search1turn34search2turn20search1

Versiomatriisina kannattaa testata vähintään **FreeCAD 0.19.x** ja **0.20.x**, koska käyttäjä ei määritellyt versiota. FreeCAD 0.19 siirtyi käytännössä Python 3 / Qt5 -maailmaan, eikä Python2/Qt4-addoneita tueta enää siitä eteenpäin; 0.20 toi lisää Sketcher/Spreadsheet-parannuksia. Käytännön toteutuksessa tämän pitäisi näkyä niin, että UI-koodissa käytetään FreeCADin `PySide`-wrapperia aina kun mahdollista ja property-nimiin tehdään pieniä fallbackeja. citeturn11search6turn13search11turn11search10turn12search0

Seuraava kaavio kuvaa suositeltua objektirakennetta, jos työkalu halutaan aidosti parametriseksi ja uudelleenlaskettavaksi:

```mermaid
classDiagram
    class PartBody {
      Tip
      Group
    }

    class ReliefFeature {
      TargetEdge : App::PropertyLinkSub
      Preset : App::PropertyEnumeration
      ReliefType : App::PropertyEnumeration
      BuildMode : App::PropertyEnumeration
      Radius_r : App::PropertyLength
      Depth_t1 : App::PropertyLength
      Depth_t2 : App::PropertyLength
      Width_f : App::PropertyLength
      Width_g : App::PropertyLength
      SideMode : App::PropertyEnumeration
      execute()
      onChanged()
    }

    class Spreadsheet {
      aliases: r,t1,t2,f,g,z0
    }

    class Sketch {
      geometry
      constraints
      expressions
    }

    class Groove {
      Profile
      Axis
      Base
      Angle
      Midplane
      Reversed
    }

    class Cutter {
      Shape
      Transparency
    }

    class BooleanCut {
      Base
      Tool
    }

    PartBody --> ReliefFeature
    ReliefFeature --> Spreadsheet
    ReliefFeature --> Sketch
    ReliefFeature --> Groove
    ReliefFeature --> Cutter
    ReliefFeature --> BooleanCut
```

Tämä rakenne sopii hyvin FreeCADin yleiseen App-vs-GUI-erotteluun, Property-pohjaiseen serialisointiin ja PartDesign Body -sisäiseen feature-ketjuun. citeturn25view2turn30search0turn26view0

## Valitun reunan tunnistus ja olkapään suunnan päättely

Valinnan lukeminen kannattaa tehdä **aina** `Gui.Selection.getSelectionEx()`-kutsulla, ei pelkällä `getSelection()`-listalla, koska relief-työkalu tarvitsee nimenomaan **aliobjektin**: valitun `Edge`n, sen nimen (`Edge7` tms.), objektireferenssin ja mahdollisesti valitun pisteen (`PickedPoints`). FreeCADin omat makrot käyttävät tätä rakennetta sekä ympyräreunan mittaamiseen että valinta-observereihin. Pyöreän reunan tunnistus tehdään tarkistamalla, että valitun aliobjektin `ShapeType` on `Edge` ja että `type(edge.Curve) == Part.Circle`; sama logiikka näkyy virallisessa MeasureCircle-makrossa. citeturn6view0turn22search7turn20search0

Koska valittu edge voi kuulua Bodyyn tai Partiin, globaali sijoitus pitää ottaa huomioon. MeasureCircle-makro tekee tämän hakemalla parent GeoFeatureGroupin globaalin placementin ja kertomalla sillä aliobjektin placementin, minkä jälkeen käyrältä voi lukea säteen ja keskuksen. Tämä on hyvä malli myös relief-työkalulle: ensin kopio edge, sitten siirrä se globaaliin koordinaatistoon, vasta sen jälkeen lue `Radius`, `Center`/`Location` ja `Axis`. citeturn6view0

Pelkkä ympyräreuna ei riitä, vaan pitää löytää myös **vieressä olevat pinnat**. Tähän sopii `shape.ancestorsOfType(edge, Part.Face)`, joka palauttaa kaikki Face-aliobjektit, joilla kyseinen reuna on rajapintana. Relief-työkalussa näistä etsitään yleensä yksi pyörähdyspinta ja yksi olkapääpinta. Kun ne löytyvät, voidaan päätellä seuraavat asiat: mikä on nimellissäde, onko kyseessä shaft vai bore, kummalle puolelle akselia relief jatkuu ja kumpi suunta pitkin akselia on “olkapäästä poispäin”. citeturn35search0turn4search1

**Paras automaattialgoritmi** ulkopuoliselle akselelle on tämä:  
valitse circular edge → hae viereiset Face-objektit → luokittele niistä yksi “pääsylinteriksi” ja yksi “olkapääksi” → projektioi sylinteripinnan edustava piste tai center of mass reunan keskuksen akseliprojektiolle → aksiaalinen suunnan merkki saadaan siitä, onko tämä arvo suurempi vai pienempi kuin reunan keskuksen projektio. Radiaalinen leikkuusuunta on ulkoakselilla **sisäänpäin säteeseen** ja sisäreiällä **ulospäin reiän pintaa kohti**. Käytännössä tämä kannattaa silti paketoida käyttäjälle valintana `SideMode = Auto / PositiveAxis / NegativeAxis`, koska STEP-tuonti ja ohutseinäiset muodot voivat tehdä face-luokittelusta epävarmaa. Standardikin huomauttaa, ettei nimellisdia-alueiden käyttö sellaisenaan päde lyhyille olkapäille tai ohutseinäisille kappaleille. citeturn9view0

Turvallinen fallback-järjestys on seuraava. Jos adjacent face -luokittelu onnistuu varmasti, käytä automatiikkaa. Jos viereiset pinnat ovat epäselviä, mutta valittu reuna on validi ympyrä, laske relief-suunta oletuksena sen sylinteripinnan center-of-mass-projektion mukaan. Jos tämäkin jää ambivalentiksi, näytä dialogissa `Auto`-oletus mutta avaa samalla preview, jotta käyttäjä näkee leikkauksen suunnan. Jos preview ei osu oikealle puolelle, käyttäjä vaihtaa `Left/Right`- tai `Inside/Outside`-vaihtoehdon. Tämä on paljon käytännöllisempi kuin yrittää ratkaista kaikki topologiset poikkeustapaukset täysin automaattisesti. Ajatus sopii FreeCADin task-panel-tyyppiseen työnkulkuun, jossa käyttäjä säätää parametreja ennen hyväksyntää. citeturn18search6turn22search8

Tässä kohtaa kannattaa myös varautua FreeCADin tunnettuun **topological naming** -ongelmaan. Jos relief sidotaan tarkasti tiettyyn `EdgeN`-aliobjektiin ja upstream-malli muuttuu, edge-linkki voi rikkoutua samalla tavalla kuin fillet/chamfer-tyyppiset referenssit joskus rikkoutuvat muokkauksen jälkeen. Siksi controller-objektiin kannattaa tallentaa sekä `PropertyLinkSub` että lisäksi geometrinen “fingerprint” kuten säde, keskipisteen akseliprojektio ja mahdollisesti viereisten face-tyyppien tunnus. Kun linkki ei enää ratkea, työkalu voi yrittää etsiä uudelleen samanlaisen circular edgen. citeturn26view0turn4search11

## Parametrinen profiili, DIN-presetit ja Groove-vs-Boolean-valinta

Relief-profiilin muodostuksessa kannattaa erottaa **käyttäjän näkyvät parametrit** ja **sisäiset rakenneparametrit**. Käyttäjän kannalta riittää, että kaikki standardi- ja custom-vaihtoehdot käyttävät samoja kenttänimiä, vaikka osa niistä piilotetaan tyypin mukaan. Suosittelen seuraavia virallisia property-nimiä ja yksiköitä controller-objektiin ja Spreadsheetiin: `ReliefType` (Enum), `PresetId` (String/Enum), `TargetMode` (Enum: `ExternalShaft`, `InternalBore`), `ShoulderOffsetZ` (Length), `Radius_r` (Length), `Depth_t1` (Length), `Depth_t2` (Length), `Width_f` (Length), `Width_g` (Length), `CustomAngle` (Angle), `SideMode` (Enum), `BuildMode` (Enum: `PartDesignGroove`, `BooleanCut`), `UseSpreadsheet` (Bool), `PreviewEnabled` (Bool). Spreadsheet-pohjainen parametriohjaus on FreeCADin suositeltu tapa tehdä dokumentin laajuisia muuttujia, ja expressions-järjestelmä tukee sekä alias-viittauksia että nimettyjä sketch-constraintteja. citeturn36search0turn14search0turn38view0

Din-/ISO-presetit kannattaa ensimmäisessä versiossa mallintaa **avoimista taulukoista johdetuilla riveillä**, ei yrittää koodata koko maksimaalista standardia yhdellä kertaa. Avoin ISO 18388 määrittelee relief-tyypit E/F/G/H, niiden käyttötarkoitukset ja mitat `r`, `t1`, `t2`, `f`, `g`; sen mukaan tyyppiä G käytetään pienemmän sisäkulman tilanteisiin ja H:ta suuremman kulman tilanteisiin. Julkinen IS 3428 vahvistaa, että sen 2009-versio on johdettu DIN 509:2006:sta ja että tyypit E/F/G/H vastaavat DIN-linjaa. Nykyinen DIN 509:2022 on aktiivinen, mutta avoimissa preview-lähteissä koko taulukko ei ole näkyvillä. Tästä syystä avoimen lähdekoodin FreeCAD-työkalussa on perusteltua ilmoittaa presetit muodossa **“ISO 18388 / DIN 509 -johdettu”**. citeturn9view0turn10view0turn8search10turn8search18

Seuraava presettitaulukko on käyttökelpoinen ensimmäiseen julkaisuun. Arvot on valittu suoraan avoimesta ISO-taulukosta ja ovat käytännössä sellaisia “yleisiä” kokoja, joita voi tarjota oletuksina ilman että koko normitaulukko pakotetaan käyttöliittymään. citeturn9view0

| Presetti | Käyttö | `r` mm | `t1` mm | `t2` mm | `f` mm | `g` mm | Huomio |
|---|---|---:|---:|---:|---:|---:|---|
| `DIN_E_R0_8x0_3` | yleinen akselirelief | 0.8 | 0.3 | – | 2.5 | – | ISO-taulukko: d > 18 … 80 |
| `DIN_E_R1_6x0_3` | suurempi akseli | 1.6 | 0.3 | – | 4.0 | – | ISO-taulukko: d > 50 … 80 |
| `DIN_F_R0_8x0_3` | sekä lieriö- että tasopinta jälkikoneistetaan | 0.8 | 0.3 | 0.2 | 2.5 | 2.3 | hyvä “täysi” olkapäärecess |
| `DIN_F_R1_6x0_3` | suurempi F-tyyppi | 1.6 | 0.3 | 0.2 | 4.0 | 3.1 | suuremmille olakkeille |
| `DIN_G_R0_4x0_2` | pieni kulma, kevyt kuormitus | 0.4 | 0.2 | 0.2 | 0.9 | 1.1 | G vain kevyemmille kuormille |
| `DIN_H_R0_8x0_3` | suurempi kulma | 0.8 | 0.3 | 0.05 | 2.0 | 1.1 | hyvä pieni H-oletus |
| `DIN_H_R1_2x0_3` | suurempi H | 1.2 | 0.3 | 0.05 | 2.4 | 1.5 | alternatiivinen H-oletus |
| `CUSTOM_165DEG` | käyttäjän kuvallinen relief | 1.2 | 0.3 | käyttäjä | 4.0 | käyttäjä | kulma kenttänä näkyviin |

Kun ReliefType vaihtuu, profiiligeneraattori muodostaa 2D-poikkileikkauksen joko **sketchinä** tai suoraan `Part.Face`-muotona. FreeCADin Part-moduuli tukee sekä perusgeometriaa että revolve/boolean-operaatioita, ja Sketcher taas tukee ohjelmallisesti geometrian sekä constraintien lisäämistä. Paras käytäntö on käyttää **Sketcher + Expressions + Spreadsheet** -ketjua silloin, kun tavoite on partdesign-puuhun jäävä muokattava feature; boolean-polulla voidaan generoida sama profiili suoremmin Part-shapena, jos tarkoitus on vain luoda leikkaava työkalu nopeasti ja vakaasti. citeturn13search0turn19search0turn14search0turn29search13

**Groove vs Boolean** kannattaa nähdä kahtena eri tuotteistuspolkuna, ei toisiaan poissulkevina valintoina. Alla oleva vertailu on käytännössä tärkein arkkitehtuuripäätös koko projektissa. PartDesign-piirteet on tarkoitettu tapahtumaan Bodyn sisällä peräkkäisinä feature-steppeinä, kun taas Part-puolen cut-operaatiot ovat yleisempiä CSG-boolean-ratkaisuja. citeturn30search0turn19search3turn19search0

| Ominaisuus | PartDesign Groove | Boolean cutter |
|---|---|---|
| Paikka mallipuussa | Natiivisti Bodyn feature-ketjussa | Usein erillinen Cutter + Cut |
| Muokattavuus | Erittäin hyvä, jos sketch ja spreadsheet rakennetaan siististi | Hyvä, mutta puu voi olla raskaampi |
| UI-vastaavuus Chamfer/Fillet-työkaluihin | Paras | Keskinkertainen |
| API-herkkyys | Vaakatasossa enemmän versiovivahteita profiili-/akseliasetuksissa | Usein yksinkertaisempi ja robustimpi |
| Previewn toteutus | Vaikeampi, jos halutaan näyttää lopullinen feature ennen hyväksyntää | Erittäin helppo ghost-cutterilla |
| Bores/shafts ensimmäisessä MVP:ssä | Mahdollinen mutta työläämpi | Helpoin |
| Topologinen vakaus | Hyvä, jos feature pysyy samassa Body-kontekstissa | Riippuu siitä, miten Base/Tool sidotaan |
| Koodin monimutkaisuus | Korkeampi | Matalampi |
| Suositus | Tavoitetila v2+ | Suositeltu MVP-polku |

Käytännön suositus on siis: **MVP1 = BooleanCut**, **MVP2 = Groove optionaaliseksi**, **MVP3 = Groove ensisijaiseksi, Boolean fallbackiksi**. Näin ensimmäinen versio saadaan nopeasti oikeaksi, mutta pitkän aikavälin käyttökokemus pysyy PartDesign-ystävällisenä. citeturn19search3turn30search0turn18search6

## Käyttöliittymä, dynaaminen logiikka ja preview

FreeCADin omat käyttöliittymäesimerkit sekä Qt for Python -dokumentaatio tukevat hyvin rakennetta, jossa dialogi tehdään `.ui`-tiedostona tai puhtaana Python/Qt-koodina, ja kentät asetellaan `QFormLayout`- tai `QGridLayout`-rakenteeseen. `QStackedWidget` sopii hyvin tilanteisiin, joissa ReliefType vaihtaa näkyvää sisältöä tyypin E/F/G/H/Custom mukaan. Kuvallista standardipreviewta varten `QLabel` + `QPixmap` on suora ratkaisu. FreeCADin nykyinen käyttölogiikka suosii task panel -tyyppistä käyttöä perinteisen toolbar mode -mallin sijaan. citeturn22search4turn22search1turn34search3turn34search1turn34search2turn22search8

Suosittelen seuraavaa käyttöliittymää:

| Alue | Sisältö |
|---|---|
| Yläbanneri | Luetun selectionin tiedot: objekti, edge-nimi, säde, akseli, inside/outside-arvaus |
| Standardi | `ReliefType`, `PresetId`, `TargetMode`, `BuildMode` |
| Mitat | `Radius_r`, `Depth_t1`, `Depth_t2`, `Width_f`, `Width_g`, `ShoulderOffsetZ`, `CustomAngle` |
| Suunta | `SideMode`, `ReverseDirection`, `MirrorForBore` |
| Parametrisointi | `UseSpreadsheet`, `SpreadsheetLabel`, `CreateControllerObject` |
| Preview | `PreviewEnabled`, `PreviewTransparency`, `HighlightSelectedEdge` |
| Kuvallinen apu | oikean reunan `QLabel`, jossa preset-kuva tai generoitava SVG/png |
| Painikkeet | `Apply`, `OK`, `Cancel`, `Reattach`, `Reset to Preset` |

Dynaaminen kenttälogiikka kannattaa toteuttaa näin. Jos `ReliefType == E`, näytetään vain `Radius_r`, `Depth_t1`, `Width_f`. Jos `ReliefType == F`, näytetään lisäksi `Depth_t2` ja `Width_g`. Jos `ReliefType == G` tai `H`, näytetään `r`, `t1`, `t2`, `f`, `g`, mutta geometria voidaan pitää normiperusteisena ilman erillistä kulmakenttää. Jos `ReliefType == Custom`, näytetään kaikki mitat sekä `CustomAngle`; presetin reset-toiminto piilotetaan. Jos `UseSpreadsheet == False`, spreadsheet-kentät piilotetaan. Tämä on käyttöliittymän kannalta paljon selkeämpi kuin pelkkä widgettien enable/disable-sade. citeturn34search1turn34search16turn34search2

Preview kannattaa toteuttaa kahdessa tasossa. **Ensimmäinen ja helpoin taso** on luoda dokumenttiin väliaikainen `Part::Feature`-objekti nimellä esimerkiksi `_ReliefPreviewCutter`, asettaa sille `Shape`, `Transparency`, `Selectable=False` ja tarvittaessa kirkas viivaväri. Kun käyttäjä muuttaa kenttää, preview-shape lasketaan uudestaan. **Toinen taso** on käyttää Coin/Pivy-scenegraphia overlay-viivoihin tai highlightiin, mutta sitä ei kannata ottaa ensimmäiseen versioon, ellei todella tarvita erittäin sulavaa interaktiivista päivitystä. FreeCADin koodiesimerkit sisältävät sekä dokumenttiobjektien view-parametrien käsittelyä että scenegraph-solmujen lisäämistä suoraan näkymään. citeturn4search0turn20search0turn25view1

Valitun reunan korostus kannattaa pitää yksinkertaisena. Työkalu voi hyväksynnän jälkeen palauttaa selectionin ennalleen, mutta dialogin aikana on hyödyllistä kutsua `Gui.Selection.clearSelection()` ja `Gui.Selection.addSelection(...)` valittuun edgeen aina preview-päivityksen yhteydessä, jotta käyttäjä näkee, mitä reunan viitettä ollaan käyttämässä. Jos preview lähetetään booleankappaleena dokumenttiin, sillä kannattaa olla oma ViewProvider ja tarvittaessa `Group` tai piilotettu `App::DocumentObjectGroup`, jotta puu ei roskaannu. citeturn22search7turn25view1

Kuvallinen preset-preview kannattaa tehdä heti v1:ssä, mutta **2D-kuvana**, ei 3D-dynamiikkana. `QLabel.setPixmap()` riittää, ja se on täysin hyväksyttävä käyttöliittymätapa silloin, kun DIN E/F/G/H erot halutaan näyttää käyttäjälle nopeasti. Dynaaminen 3D-preview lisätään rinnalle, ei kuvan tilalle. Käytännöllinen ratkaisu on pitää pienet SVG/PNG-kuvat addonin `Resources/icons/relief/`-kansiossa ja vaihtaa `pixmap` presetin mukaan. citeturn34search2turn34search5

## Koodirungot ja valmiit minimiesimerkit

Seuraavat esimerkit on tarkoitettu **suoraan FreeCADin Python-konsoliin tai makroon** lähtökohdaksi. Ne on kirjoitettu siten, että ne nojaavat dokumentoituihin FreeCADin Part-, Sketcher-, Spreadsheet- ja PartDesign-rajapintoihin, mutta niissä on tarkoituksella lisätty muutama versiokohtainen fallback, koska 0.19/0.20-jakson ympärillä property-nimissä voi esiintyä pieniä eroja. citeturn13search0turn14search0turn29search13turn30search0turn41view1

### Valitun pyöreän reunan luku ja akselin laskenta

Tämä on suora lähtökohta selection validatorille. Se lukee yhden valitun edge-alielementin, tarkistaa että kyseessä on ympyrä, huomioi parentin globaalin placementin ja palauttaa myös viereiset Face-objektit.

```python
import math
import FreeCAD as App
import FreeCADGui as Gui
import Part

def get_global_placement(obj):
    try:
        return obj.getParentGeoFeatureGroup().getGlobalPlacement()
    except Exception:
        return App.Placement()

def read_selected_circular_edge():
    sel_ex = Gui.Selection.getSelectionEx()
    if len(sel_ex) != 1:
        raise ValueError("Valitse täsmälleen yksi objekti ja yksi circular edge.")

    sx = sel_ex[0]
    if len(sx.SubObjects) != 1:
        raise ValueError("Valitse täsmälleen yksi aliobjekti.")

    edge = sx.SubObjects[0]
    if edge.ShapeType != "Edge":
        raise ValueError("Valinta ei ole Edge.")

    if type(edge.Curve) != Part.Circle:
        raise ValueError("Valittu edge ei ole ympyrä.")

    # Vie edge globaaliin koordinaatistoon
    placement = get_global_placement(sx.Object)
    edge_g = edge.copy()
    edge_g.Placement = edge_g.Placement.multiply(placement)

    curve = edge_g.Curve
    center = getattr(curve, "Center", getattr(curve, "Location", None))
    axis = curve.Axis
    radius = curve.Radius

    # viereiset pinnat alkuperäisestä shape-rakenteesta
    faces = sx.Object.Shape.ancestorsOfType(edge, Part.Face)

    return {
        "object": sx.Object,
        "subname": sx.SubElementNames[0],
        "edge": edge,
        "center": center,
        "axis": axis,
        "radius": radius,
        "adjacent_faces": faces,
    }

info = read_selected_circular_edge()
print("Objekti:", info["object"].Name)
print("Subelementti:", info["subname"])
print("Keskipiste:", info["center"])
print("Akseli:", info["axis"])
print("Säde:", info["radius"])
print("Viereisten pintojen määrä:", len(info["adjacent_faces"]))
```

### Parametrisen revolved-cutterin luonti 2D-profiilista

Tämä esimerkki tekee yksinkertaisen custom-relief-cutterin `Part.Face(...).revolve(...)`-tekniikalla. Profiili ei väitä olevansa täydellinen DIN-geometria, vaan se on tarkoitettu minimipohjaksi, johon standardityyppien tarkat profiilikonstruktiot voidaan myöhemmin vaihtaa.

```python
import FreeCAD as App
import Part

def make_custom_relief_cutter(
    shaft_radius=10.0,
    shoulder_z=0.0,
    groove_width=4.0,
    groove_depth=0.35,
    flank_angle_deg=15.0,
    revolve_angle_deg=360.0
):
    """
    Profiili rakennetaan XZ-leikkauksena:
    X = säde
    Z = aksiaalinen suunta
    Revoluutio tehdään Z-akselin ympäri.
    """
    z0 = shoulder_z
    z1 = shoulder_z + groove_width

    x_outer = shaft_radius
    x_inner = shaft_radius - groove_depth

    # flanken etenemä
    dz_flank = groove_depth / max(1e-9, math.tan(math.radians(flank_angle_deg)))

    p1 = App.Vector(x_outer, z0, 0)
    p2 = App.Vector(x_inner, z0 + dz_flank, 0)
    p3 = App.Vector(x_inner, z1 - dz_flank, 0)
    p4 = App.Vector(x_outer, z1, 0)

    # sulje profiili riittävän kaukaa ulospäin, jotta cutter on varmasti solidi
    x_far = shaft_radius + 5.0
    p5 = App.Vector(x_far, z1, 0)
    p6 = App.Vector(x_far, z0, 0)

    edges = [
        Part.makeLine(p1, p2),
        Part.makeLine(p2, p3),
        Part.makeLine(p3, p4),
        Part.makeLine(p4, p5),
        Part.makeLine(p5, p6),
        Part.makeLine(p6, p1),
    ]
    wire = Part.Wire(edges)
    face = Part.Face(wire)
    cutter = face.revolve(App.Vector(0, 0, 0), App.Vector(0, 1, 0), revolve_angle_deg)
    # Huom: koska profiili on XZ-tasossa, revoluutio tehdään Y-akselin ympäri.
    return cutter

import math
doc = App.ActiveDocument or App.newDocument("ReliefDoc")
shape = make_custom_relief_cutter()
obj = doc.addObject("Part::Feature", "ReliefCutter")
obj.Shape = shape
doc.recompute()
```

### Boolean-leikkaus dokumenttiobjekteina

Tämä versio jättää leikkauksen puuhun näkyväksi `Part::Cut`-objektina, mikä on hyvä MVP-vaiheessa ja helppo previewttaa ennen hyväksyntää.

```python
import FreeCAD as App
import Part

doc = App.ActiveDocument or App.newDocument("ReliefCutDoc")

# Esimerkkikappale
base = doc.addObject("Part::Cylinder", "BaseShaft")
base.Radius = 10.0
base.Height = 40.0

# Cutter oletetaan jo luoduksi
cutter_shape = make_custom_relief_cutter(
    shaft_radius=10.0,
    shoulder_z=8.0,
    groove_width=4.0,
    groove_depth=0.35,
    flank_angle_deg=15.0,
)

cutter = doc.addObject("Part::Feature", "ReliefCutter")
cutter.Shape = cutter_shape

cut = doc.addObject("Part::Cut", "GrindingRelief")
cut.Base = base
cut.Tool = cutter

# preview-tyylit
cutter.ViewObject.Transparency = 80
base.ViewObject.Visibility = False

doc.recompute()
```

### Spreadsheet + Sketch + PartDesign Groove

Tämä on tarkoituksella rakennettu siten, että se luo **täysin parametrisen annular-grooven** PartDesign-Bodyyn. Se ei vielä tee selection intelligenceä, vaan antaa puhtaan mallin siitä, miten yksi relief leikataan spreadsheet-ohjatulla sketchillä ja Groove-featurellä. Groove-feature käyttää suoraan `Axis`- ja `Base`-propertyjä, jotta `ReferenceAxis`-LinkSub-vivahteita ei tarvitse ratkaista heti.

```python
import FreeCAD as App
import FreeCADGui as Gui
import Sketcher
import Part

doc = App.ActiveDocument or App.newDocument("PDRelief")

# Body + aihio
body = doc.addObject("PartDesign::Body", "Body")

stock = doc.addObject("PartDesign::AdditiveCylinder", "Stock")
body.addObject(stock)
stock.Radius = 20.0
stock.Height = 80.0

# Spreadsheet
ss = doc.addObject("Spreadsheet::Sheet", "ReliefParams")
ss.Label = "ReliefParams"
ss.set("A1", "R0")          ; ss.set("B1", "18 mm") ; ss.setAlias("B1", "R0")
ss.set("A2", "Z0")          ; ss.set("B2", "12 mm") ; ss.setAlias("B2", "Z0")
ss.set("A3", "GrooveDepth") ; ss.set("B3", "0.35 mm") ; ss.setAlias("B3", "GrooveDepth")
ss.set("A4", "GrooveWidth") ; ss.set("B4", "4 mm") ; ss.setAlias("B4", "GrooveWidth")

# Sketch XZ-tasoon (Placementilla)
sk = doc.addObject("Sketcher::SketchObject", "ReliefSketch")
body.addObject(sk)
sk.Placement = App.Placement(
    App.Vector(0, 0, 0),
    App.Rotation(App.Vector(1, 0, 0), -90)
)

# Suorakulmainen groove-profiili X(radial) / Y(axial in local sketch) -koordinaateissa
g0 = sk.addGeometry(Part.LineSegment(App.Vector(18, 12, 0),    App.Vector(20, 12, 0)), False)  # bottom
g1 = sk.addGeometry(Part.LineSegment(App.Vector(20, 12, 0),    App.Vector(20, 16, 0)), False)  # right
g2 = sk.addGeometry(Part.LineSegment(App.Vector(20, 16, 0),    App.Vector(18, 16, 0)), False)  # top
g3 = sk.addGeometry(Part.LineSegment(App.Vector(18, 16, 0),    App.Vector(18, 12, 0)), False)  # left

# Geometriset constraintit
sk.addConstraint(Sketcher.Constraint("Coincident", g0, 2, g1, 1))
sk.addConstraint(Sketcher.Constraint("Coincident", g1, 2, g2, 1))
sk.addConstraint(Sketcher.Constraint("Coincident", g2, 2, g3, 1))
sk.addConstraint(Sketcher.Constraint("Coincident", g3, 2, g0, 1))
sk.addConstraint(Sketcher.Constraint("Horizontal", g0))
sk.addConstraint(Sketcher.Constraint("Vertical", g1))
sk.addConstraint(Sketcher.Constraint("Horizontal", g2))
sk.addConstraint(Sketcher.Constraint("Vertical", g3))

# Dimensiot
c_r0 = sk.addConstraint(Sketcher.Constraint("DistanceX", g0, 1, 18.0))  # vasen alakulma radial
c_z0 = sk.addConstraint(Sketcher.Constraint("DistanceY", g0, 1, 12.0))  # vasen alakulma axial
c_d  = sk.addConstraint(Sketcher.Constraint("DistanceX", g0, 2, g0, 1, 2.0))  # syvyys
c_w  = sk.addConstraint(Sketcher.Constraint("DistanceY", g1, 2, g1, 1, 4.0))  # leveys

sk.renameConstraint(c_r0, "R0")
sk.renameConstraint(c_z0, "Z0")
sk.renameConstraint(c_d, "GrooveDepth")
sk.renameConstraint(c_w, "GrooveWidth")

# Spreadsheet expressions
sk.setExpression("Constraints.R0",          "<<ReliefParams>>.R0")
sk.setExpression("Constraints.Z0",          "<<ReliefParams>>.Z0")
sk.setExpression("Constraints.GrooveDepth", "<<ReliefParams>>.GrooveDepth")
sk.setExpression("Constraints.GrooveWidth", "<<ReliefParams>>.GrooveWidth")

# Groove-feature
gr = doc.addObject("PartDesign::Groove", "GrindingRelief")
body.addObject(gr)

# Versiofallback profiilin liittämiseen
if hasattr(gr, "Profile"):
    gr.Profile = (sk, [])
elif hasattr(gr, "Sketch"):
    gr.Sketch = sk
else:
    raise RuntimeError("Groove-featureltä puuttuu Profile/Sketch property tässä FreeCAD-versiossa.")

gr.Axis = App.Vector(0, 0, 1)
gr.Base = App.Vector(0, 0, 0)
gr.Angle = 360.0
gr.Midplane = False
gr.Reversed = False

body.Tip = gr
doc.recompute()
Gui.SendMsgToActiveView("ViewFit")
```

Yllä olevan koodin idea on tärkeämpi kuin yksittäinen property-nimi: **sketch pidetään eksplisiittisesti spreadsheet-ohjattuna** ja groove-akseli annetaan numeerisesti, jolloin työkalun logiikka ei ole liian vahvasti sidottu sketch-axis-LinkSub-riippuvuuksiin. Jos target-version propertyt poikkeavat, ne löytyvät nopeasti tallentamalla vastaava manuaalisesti tehty ReliefSketch + Groove ja ajamalla esimerkiksi `ObjectsToPython`-makro, joka tuottaa dokumenttiobjekteista Python-koodia ja näyttää myös `setAlias`, `renameConstraint` ja `setExpression` -rakenteen. citeturn38view0turn14search0turn36search0

## Virhetilanteet, testaus ja vaiheittainen kehityssuunnitelma

Virheenkäsittelyn pitää olla tässä työkalussa **yhden tason tiukempi** kuin tavallisessa makrossa, koska käyttäjä odottaa fillet/chamfer-tyyppistä “aina järkevästi käyttäytyvää” toimintoa. Ensimmäiset validoinnit kannattaa tehdä jo `IsActive()`- ja `Activated()`-vaiheessa: aktiivinen dokumentti olemassa, täsmälleen yksi aliobjekti valittuna, aliobjekti on `Edge`, käyrä on `Part.Circle`, edge on mieluiten täysi ympyrä, shape on validi ja valittu objekti elää joko Bodyssä tai ainakin sillä on Shape. Jos leikkaus epäonnistuu myöhemmin, virheilmoituksen tulee kertoa käyttäjälle *miksi* — esimerkiksi “circular edge löytyi, mutta viereisiä pintoja ei voitu luokitella akseli/olka-pariksi”. FreeCAD-makrojen omat virhedialogiesimerkit käyttävät tähän `QMessageBox`-pohjaista mallia. citeturn6view0turn5search2turn19search0

Tärkeimmät edge caset ovat nämä. **Ensiksi**, imported STEP voi antaa pyöreän reunan, jonka viereiset pinnat eivät olekaan “siistit” sylinteri + taso -parit. **Toiseksi**, lyhyet olkapäät ja ohuet seinämät voivat olla standardin käyttöalueen ulkopuolella. **Kolmanneksi**, internal bore -tapaukset kääntävät radiaalisen leikkaussuunnan. **Neljänneksi**, PartDesign Groove voi antaa akseleihin liittyvän varoituksen, jos revoluutioakseli leikkaa profiilin tai jos oletusakseli osuu luonnokseen epäedullisesti; siksi työkalun kannattaa asettaa `Axis` ja `Base` eksplisiittisesti eikä luottaa aina oletus-sketch-akseliin. **Viidenneksi**, topological naming voi rikkoa edge-linkin upstream-muokkauksissa, jolloin pitää olla “Reattach target edge” -toiminto. citeturn9view0turn40search4turn4search11

Testaus kannattaa tehdä käsin ja automatisoidusti. Käsitesteissä pitäisi olla vähintään: ulkoinen akseli yhdellä olkapäällä, sisäinen poraus yhdellä olkapäällä, lyhyt olkapää, importattu STEP-kappale, Body jossa relief luodaan keskelle feature-ketjua, spreadsheet-ohjatun arvon muutos, topologinen muutos upstreamissä, preview hyväksy/Cancel, sekä boolean- ja groove-polkuiden tuottaman massan/tilavuuden vertailu. Automaatiotesteissä riittää aluksi Python-testit, jotka luovat dokumentin, rakentavat muutaman peruskappaleen, ajavat relief-generaattorin eri preseteillä ja tarkistavat, että tulosshape on validi ja tilavuus pienenee. FreeCADin release noteissa mainitut Draft- ja Part-testiskriptit ovat hyvä muistutus siitä, että regressiotestaus kannattaa ottaa mukaan jo varhain. citeturn31search8turn28search12

Suosittelen seuraavaa kolmiportaista etenemistä:

**MVP-vaihe yksi**: vain ulkoiset akselit, vain yksi circular shoulder edge, custom-relief + muutama DIN-johdettu preset, boolean-cutter, läpinäkyvä preview, OK/Cancel.  
**MVP-vaihe kaksi**: Spreadsheet-parametrisointi, PartDesign Sketch + Groove -polku, preset-kuvat, side-override, sisäreiät.  
**MVP-vaihe kolme**: `Part::FeaturePython`-controller, child-objektien automaattinen päivitys `execute()`-hookissa, “reattach edge”, laajempi standarditaulukko, Addon Manager -paketointi. citeturn25view0turn25view1turn25view2turn21search0turn21search5

```mermaid
gantt
    title Grinding Relief -työkalun suositeltu kehitysaikajana
    dateFormat  YYYY-MM-DD
    section MVP yksi
    Selection validator + circular edge reader      :a1, 2026-07-02, 5d
    Custom dialog + preview cutter                  :a2, after a1, 7d
    Boolean cut + OK/Cancel                         :a3, after a2, 5d
    section MVP kaksi
    DIN/ISO presetit E/F/G/H                        :b1, after a3, 5d
    Spreadsheet + Sketch expressions                :b2, after b1, 6d
    PartDesign Groove -polku                        :b3, after b2, 6d
    section MVP kolme
    FeaturePython controller                        :c1, after b3, 7d
    Reattach / topology fallback                    :c2, after c1, 5d
    Addon-paketointi + dokumentointi                :c3, after c2, 4d
```

Jos tästä halutaan tehdä **suoraan agentille annettava toteutustehtävä**, tarkin toimeksianto on tämä: rakenna ensin yksi `FreeCADGui.addCommand`-komento, joka lukee valitun `PropertyLinkSub`-edge-viitteen, muodostaa param-objectin, avaa `QDialog`in, luo `_ReliefPreviewCutter`-objektin, päivittää sen aina widget-signaaleista, ja hyväksyttäessä joko tuottaa `Part::Cut`-ketjun tai `Spreadsheet + Sketch + PartDesign::Groove` -ketjun. Controller-objekti kannattaa ottaa mukaan viimeistään siinä vaiheessa, kun reliefin halutaan oikeasti käyttäytyvän “yhtenä feature-nodena” käyttäjän näkökulmasta. Tämä on täysin linjassa FreeCADin komentomallin, FeaturePython-objektien ja PartDesign-featureiden kanssa. citeturn33search1turn25view2turn30search0turn26view0

Keskeiset esimerkkilähteet, joista toteutuksessa on eniten käytännön hyötyä, ovat **MeasureCircle** pyöreän edgen lukuun, **ObjectsToPython** toimivien Sketch/Spreadsheet-rakenteiden reverse engineeringiin, **EasyAlias** parametrilehtien aliasointiin ja **HighlightDifference** preview-/visualisointikäytäntöihin. Ne ovat kaikki FreeCADin virallisen dokumentaatio- ja makroekosysteemin piirissä tai siitä linkittyviä esimerkkejä. citeturn6view0turn38view0turn36search1turn5search2turn21search3