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

**Interjúra:** mondd el, miért külön számoljuk a nyitott túllépéseket és a lezárt jegyek SLA-arányát. A program fiktív adatokon fut, és AI segítségével készült; a bemutatón azt emeld ki, amit magad is lefuttattál és ellenőriztél.
