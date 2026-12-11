# Első lépések: Ticket SLA Pipeline

**Cél:** lásd, hogyan lesz sok nyers sorból ellenőrzött adat és értelmezhető riport. Ez nem egy Excel-dashboard újracsomagolva: a feldolgozást Python és SQL végzi.

## 1. Nézd meg a kész futás eredményét

Telefonról is kicsomagolhatod a ZIP-et. Nyisd meg az `example_output/quality.json` fájlt. Ellenőrizd a számokat: 100 000 beolvasott = 99 800 betöltött + 40 hibás + 160 duplikált sor. Az `sla_by_queue.csv` az összesített riport. Keresd meg benne a Network / P1 sort és az `open_breaches` oszlopot.

## 2. Futtasd le számítógépen

A kicsomagolt `ticket-sla-pipeline` mappában nyiss terminált:

```text
python pipeline.py demo --rows 100000 --out proba
python -m unittest discover -s tests -v
```

Ha Windows alatt a `python` nem működik, próbáld `py -3`-mal; Macen vagy Linuxon `python3`-mal. Új futásnál adj másik kimeneti mappanevet, például `proba2`.

## 3. Ellenőrizd a P4 szabályt

A P4 prioritás célideje 48 óra, vagyis 2880 perc. Nyitott jegynél 2303 perc még rendben van, 2304-től figyelmeztetés jelenik meg. Pontosan 2880 perc még nem túllépés; 2881 perc már igen. Az automatizált teszt külön ellenőrzi a nyitott és lezárt jegyek határeseteit, és azt is, hogy az SQL-riportban szerepel a P4.

Nyisd meg a `sql/schema.sql` fájlt és keresd meg a `CASE priority` részt. A célidőből és az eltelt percekből ez a nézet számolja ki a jegy állapotát. A `sql/report.sql` már ezt az állapotot összesíti.

## 4. Próbáld ki a munkaidős SLA-t

```text
python pipeline.py run --input examples/business_hours.csv --out munkaidos-proba --clock business --as-of 2026-03-30T10:00:00+02:00
```

Alapbeállítás: hétfőtől péntekig 09:00–17:00, budapesti idő szerint. Az éjszakák és hétvégék nem, a hétköznapra eső munkaszüneti napok viszont beleszámítanak. A nyitott jegyeket a megadott időpontig, a lezártakat a zárásig méri. A bemeneti időpontokban add meg az UTC-eltolást (például `+02:00` vagy `Z`); nyitott jegynél a zárás mező maradjon üres. Más időzónát a `--timezone` kapcsolóval választhatsz. Windows alatt a budapesti időzónához szükség lehet a `tzdata` csomagra.

A mintában péntek 16:30 és hétfő 09:30 között **60 munkaidős perc** telik el: 30 pénteken és 30 hétfőn. Ez éppen belefér a P1 célidejébe; hétfő 09:31-kor zárva már túllépés. Nézd meg az [összesítést](example_business_output/sla_by_queue.csv) és az [óramód beállításait](example_business_output/sla_clock.json). A P4 cél ebben a módban hat teljes, nyolcórás műszak.

**Interjúra:** mondd el, miért külön számoljuk a nyitott túllépéseket és a lezárt jegyek SLA-arányát. A program fiktív adatokon fut, és AI segítségével készült; a bemutatón azt emeld ki, amit magad is lefuttattál és ellenőriztél.

## Eszkalációs lista

Az [élő demóban](https://kiza120.github.io/Ticket-sla-pipeline/dashboard/#escalation) válaszd a **Business hours → Network → P1** szűrést. A BH-03 jegynek 12 munkaidei perce maradt. Csak nyitott, veszélyben lévő vagy túllépett jegyek kerülnek ide. Először a prioritás számít, azon belül pedig a határidő: a legrégebben lejárt jegy előrébb kerül. A nulla perc nem túllépés. Ez a mintafutás pillanatképe, nem élő visszaszámlálás. A teljes lista a saját futás `escalation_queue.csv` fájljában van.

## Saját CSV és célidők a v1.0-ban

A [dashboardon](https://kiza120.github.io/Ticket-sla-pipeline/dashboard/) töltsd be a fiktív minta CSV-t, vagy válassz saját, eltelt perceket tartalmazó CSV-t. A fájlt helyben a böngésző dolgozza fel, nem küldi szerverre. A P1–P4 célidőt és a figyelmeztetési százalékot átírhatod; a beépített minták eredménye változatlan. Az időbélyeges, munkaidő szerinti feldolgozás a Python-parancssorban érhető el. A `--rules examples/custom_sla_rules.json` opcióval ott is saját szabályokat használhatsz.
