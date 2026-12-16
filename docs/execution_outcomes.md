# P1 : Dataset inspection 

## 1. Overview

- Rows: 401,046
- Columns: 18
- Memory: 418.75 MB

|                      | dtype   |   non_null |   n_unique | example                                                                     |
|:---------------------|:--------|-----------:|-----------:|:----------------------------------------------------------------------------|
| unique_id            | object  |     401046 |     401046 | 10018194-Australia                                                          |
| product_id           | int64   |     401046 |      34932 | 10018194                                                                    |
| product_name         | object  |     401046 |       4289 | ORDNING                                                                     |
| product_type         | object  |     401046 |      32849 | Dish drainer                                                                |
| product_measurements | object  |     401046 |      10675 | 50x27x36 cm                                                                 |
| product_description  | object  |     401046 |     163776 | ORDNING Dish drainer, stainless steel, 50x27x36 cm                          |
| main_category        | object  |     401046 |        314 | kitchenware-tableware                                                       |
| sub_category         | object  |     401046 |       2299 | dishwashing-accessories                                                     |
| product_rating       | object  |     401046 |         41 | 3.3                                                                         |
| product_rating_count | object  |     401046 |       1453 | 140.0                                                                       |
| badge                | object  |     401046 |          3 | none                                                                        |
| online_sellable      | bool    |     401046 |          2 | True                                                                        |
| url                  | object  |     401046 |     401046 | https://www.ikea.com/au/en/p/ordning-dish-drainer-stainless-steel-00179535/ |
| price                | float64 |     401046 |      19343 | 30.0                                                                        |
| currency             | object  |     401046 |         34 | AUD                                                                         |
| discount             | object  |     401046 |         25 | none                                                                        |
| sale_tag             | object  |     401046 |          6 | NONE                                                                        |
| country              | object  |     401046 |         46 | Australia                                                                   |


## 2. Missing values

| column               |   null |   blank/placeholder |   % missing |
|:---------------------|-------:|--------------------:|------------:|
| unique_id            |      0 |                   0 |        0    |
| product_id           |      0 |                   0 |        0    |
| product_name         |      0 |                   0 |        0    |
| product_type         |      0 |                 149 |        0.04 |
| product_measurements |      0 |               99902 |       24.91 |
| product_description  |      0 |                  37 |        0.01 |
| main_category        |      0 |                   0 |        0    |
| sub_category         |      0 |                   0 |        0    |
| product_rating       |      0 |              131960 |       32.9  |
| product_rating_count |      0 |              131960 |       32.9  |
| badge                |      0 |              372043 |       92.77 |
| online_sellable      |      0 |                   0 |        0    |
| url                  |      0 |                   0 |        0    |
| price                |      0 |                   0 |        0    |
| currency             |      0 |                   0 |        0    |
| discount             |      0 |              400918 |       99.97 |
| sale_tag             |      0 |              330134 |       82.32 |
| country              |      0 |                   0 |        0    |


## 3. Duplicates

- Fully identical rows: 0
- Duplicate `unique_id` values: 0 (401046 unique of 401046 non-null)
- Duplicate `product_id` values: 366114 (34932 unique of 401046 non-null)
- Duplicate `url` values: 0 (401046 unique of 401046 non-null)
- Duplicate on ['product_name', 'product_type', 'product_measurements']: 284207

Sample of rows sharing a product_id:

|       | unique_id          |   product_id | product_name   | product_measurements   |    price |
|------:|:-------------------|-------------:|:---------------|:-----------------------|---------:|
| 71296 | 28508-Poland       |        28508 | LEN            | 35x55 cm               |    14.99 |
| 71297 | 28508-Portugal     |        28508 | LEN            | 35x55 cm               |     2.99 |
| 71299 | 28508-Romania      |        28508 | LEN            | 35x55 cm               |    19.9  |
| 71300 | 28508-Saudi_Arabia |        28508 | LEN            | 35x55 cm               |    29.95 |
| 71301 | 28508-Serbia       |        28508 | LEN            | 35x55 cm               |   499    |
| 71270 | 28508-Belgium      |        28508 | LEN            | 35x55 cm               |     4.99 |
| 71271 | 28508-Canada       |        28508 | LEN            | 35x55 cm (14x22 ")     |     4.99 |
| 71272 | 28508-Chile        |        28508 | LEN            | 35x55 cm               |  5990    |
| 71273 | 28508-Colombia     |        28508 | LEN            | 35x55 cm               | 19990    |
| 71274 | 28508-Croatia      |        28508 | LEN            | 35x55 cm               |     3.99 |


## 4. Categories


**main_category**: 314 distinct values. Top 15:

| main_category            |   count |
|:-------------------------|--------:|
| storage-organisation     |   52037 |
| kitchenware-tableware    |   26032 |
| beds-mattresses          |   22423 |
| decoration               |   20214 |
| sofas-armchairs          |   15078 |
| kitchen-appliances       |   14467 |
| storage-furniture        |   14317 |
| lighting                 |   12541 |
| small-storage-organisers |   11176 |
| kitchens                 |   10077 |
| baby-children            |    8737 |
| textiles                 |    8319 |
| outdoor-products         |    7103 |
| tables-chairs            |    6950 |
| tables-desks             |    6643 |

**sub_category**: 2299 distinct values. Top 15:

| sub_category             |   count |
|:-------------------------|--------:|
| storage-solution-systems |   32801 |
| bookcases-shelving-units |   13861 |
| bedding                  |   11402 |
| lamps                    |   10279 |
| kitchen-systems          |    9710 |
| dining-furniture         |    7798 |
| children                 |    6703 |
| desks-computer-desks     |    6353 |
| sofas                    |    5755 |
| beds                     |    5754 |
| plants-flowers           |    5202 |
| kitchens                 |    5159 |
| wardrobes                |    4874 |
| food-storage-organising  |    4582 |
| storage-boxes-baskets    |    4244 |

**product_type**: 32849 distinct values. Top 15:

| product_type                   |   count |
|:-------------------------------|--------:|
| Wardrobe combination           |    8407 |
| Storage combination            |    3063 |
| Cushion cover                  |    2841 |
| Desk                           |    2574 |
| Shelving unit                  |    2526 |
| Chair                          |    2525 |
| Storage combination with boxes |    2190 |
| Plant pot                      |    2095 |
| Duvet cover and pillowcase     |    2065 |
| Pendant lamp                   |    1967 |
| Vase                           |    1952 |
| Door                           |    1946 |
| Frame                          |    1917 |
| Mirror                         |    1846 |
| Artificial potted plant        |    1827 |

**main_category x sub_category (count of sub-categories per main):**

| main_category                                       |   n_sub |
|:----------------------------------------------------|--------:|
| kitchen-appliances                                  |      41 |
| sofas-armchairs                                     |      37 |
| decoration                                          |      32 |
| kitchenware-tableware                               |      32 |
| textiles                                            |      31 |
| storage-organisation                                |      26 |
| kuhinjski-elementi-i-uredaji                        |      26 |
| beds-mattresses                                     |      25 |
| bathroom-products                                   |      25 |
| stolovi-i-stolice                                   |      24 |
| storage-organization                                |      23 |
| storage-furniture                                   |      23 |
| almacenamiento-organizacion                         |      22 |
| bano                                                |      21 |
| tables-chairs                                       |      21 |
| cookware-tableware                                  |      20 |
| vajilla-utensilios-cocina                           |      20 |
| food-beverages                                      |      19 |
| outdoor-products                                    |      19 |
| bathroom-furniture-storage                          |      19 |
| small-storage-organisers                            |      18 |
| chairs                                              |      18 |
| kitchens                                            |      18 |
| articoli-per-la-tavola-e-la-cucina                  |      17 |
| kokkenudstyr-og-borddaekning                        |      17 |
| accesorii-pentru-bucatarie-si-vesela                |      17 |
| kuharski-in-jedilni-pribor                          |      17 |
| konyhai-eszkozok-es-edenyek                         |      17 |
| sve-za-kuhanje                                      |      17 |
| sve-za-kuvanje                                      |      17 |
| kitchen-cabinets-appliances                         |      17 |
| home-textiles                                       |      17 |
| decoracion                                          |      17 |
| varenie-a-stolovanie                                |      17 |
| tables-and-chairs                                   |      16 |
| home-decor                                          |      16 |
| home-improvement                                    |      16 |
| gotowanie-i-zastawa-stolowa                         |      16 |
| arts-de-la-table-vaisselle-et-ustensiles-de-cuisine |      16 |
| camas-colchones                                     |      16 |
| hrana-i-pica                                        |      15 |
| chairs-tables                                       |      15 |
| ulozne-priestory                                    |      15 |
| namjestaj-za-odlaganje                              |      15 |
| tarolas-es-rendszerezes                             |      15 |
| christmas                                           |      15 |
| outdoor-living                                      |      15 |
| storage-home-organization                           |      15 |
| rangement                                           |      15 |
| solutii-depozitare                                  |      15 |
| kokken-og-hvidevarer                                |      15 |
| przechowywanie-i-organizacja                        |      15 |
| prodotti-per-organizzazione-della-casa              |      15 |
| pohistvo-za-shranjevanje-in-organizacijo            |      14 |
| bucatarii-si-electrocasnice                         |      14 |
| konyhabutorok                                       |      14 |
| opbevaring                                          |      14 |
| kuhinja-in-aparati                                  |      14 |
| resenja-za-odlaganje                                |      14 |
| cucine-ed-elettrodomestici                          |      14 |
| sofe-i-fotelje                                      |      14 |
| kuchnie-i-agd-kuchenne                              |      13 |
| cuisine-et-electromenager                           |      13 |
| tables-chaises                                      |      13 |
| chairs-fu002                                        |      13 |
| chairs-stools-benches                               |      13 |
| tables-desks                                        |      13 |
| mesas-sillas                                        |      13 |
| textiles-rugs                                       |      13 |
| accessories                                         |      13 |
| zimski-praznici                                     |      13 |
| bathroom                                            |      13 |
| stoly-stolicky                                      |      13 |
| paturi-si-saltele                                   |      12 |
| kupatilski-proizvodi                                |      12 |
| fuerdoszobai-termekek                               |      12 |
| tavoli-e-sedie                                      |      12 |
| mobili-e-soluzioni-per-bagno                        |      12 |
| kreveti-i-duseci                                    |      12 |
| kopalniski-izdelki                                  |      12 |
| lighting                                            |      12 |
| lits-et-matelas                                     |      12 |
| decorazioni-casa                                    |      12 |
| lozka-i-materace                                    |      12 |
| mize-in-stoli                                       |      12 |
| asztalok-szekek                                     |      12 |
| scaune                                              |      12 |
| senge-og-madrasser                                  |      12 |
| christmas-shop                                      |      12 |
| badevaerelsesmobler-og-tilbehoer                    |      12 |
| sofas-sillones                                      |      12 |
| soft-furnishings-home-textiles                      |      12 |
| stoly-i-krzesla                                     |      12 |
| stole-og-borde                                      |      12 |
| produse-pentru-baie                                 |      12 |
| tekstylia                                           |      11 |
| small-storage-boxes-organizers                      |      11 |
| kupelna                                             |      11 |
| small-storage                                       |      11 |
| salle-de-bain                                       |      11 |
| sillas-mesas                                        |      11 |
| home-electronics                                    |      11 |
| ikea-food                                           |      11 |
| okraski-za-dom-z-nizko-ceno                         |      11 |
| postele-a-matrace                                   |      11 |
| postelje-in-posteljni-vlozki                        |      11 |
| kuchynsky-nabytok-a-spotrebice                      |      11 |
| letti-e-materassi                                   |      11 |
| lazienki                                            |      11 |
| kupaonski-proizvodi                                 |      11 |
| drobne-przechowywanie-i-porzadkowanie               |      11 |
| tessili                                             |      11 |
| agyak-es-matracok                                   |      11 |
| cocina                                              |      11 |
| home-storage-organisers                             |      11 |
| accessoires-de-rangement                            |      11 |
| almacenajes-organizadores-pequenos                  |      10 |
| kreveti-i-madraci                                   |      10 |
| bathroom-storage-accessories                        |      10 |
| cocina-electrodomesticos                            |      10 |
| domaca-elektronika                                  |      10 |
| tekstili                                            |      10 |
| small-storage-and-organisers                        |      10 |
| decoratiuni                                         |      10 |
| laundry-cleaning                                    |      10 |
| epicerie-suedoise-et-restauration                   |      10 |
| tekstiler                                           |      10 |
| tekstil                                             |      10 |
| ukrasi                                              |      10 |
| textilie                                            |      10 |
| dekoracije                                          |      10 |
| kitchen-furniture-and-accessories                   |      10 |
| jedzenie-i-napoje                                   |       9 |
| foods-beverages                                     |       9 |
| tables-chair                                        |       9 |
| kis-tarolok-es-rendszerezok                         |       9 |
| jedlo-a-napoje                                      |       9 |
| textile                                             |       9 |
| textiliak                                           |       9 |
| escritorios-sillas-escritorio                       |       9 |
| hrana-in-pijaca                                     |       9 |
| ikea-food-restaurant                                |       9 |
| piccoli-contenitori-ordine-e-organizzazione         |       9 |
| smaopbevaring                                       |       9 |
| mancare-si-bautura                                  |       9 |
| male-ulozne-priestory                               |       9 |
| storage-containers                                  |       9 |
| tekstilni-izdelki                                   |       9 |
| kucna-elektronika                                   |       9 |
| svensk-madmarked                                    |       9 |
| dekoracje                                           |       9 |
| dekoration                                          |       9 |
| etelek-es-italok                                    |       9 |
| gastronomia-svedese                                 |       9 |
| office-furniture                                    |       9 |
| linge-de-maison-et-textile                          |       9 |
| zofe-in-foteliji                                    |       8 |
| smart-home                                          |       8 |
| canapes-et-fauteuils                                |       8 |
| karacsonyi-unnepek                                  |       8 |
| dekoracie                                           |       8 |
| canapele-si-fotolii                                 |       8 |
| kanapek-es-fotelek                                  |       8 |
| vianoce                                             |       8 |
| divani-e-poltrone                                   |       8 |
| dekoracio                                           |       8 |
| living-room-seating                                 |       8 |
| decoratiuni-produse-de-craciun                      |       8 |
| bozicni-izdelki                                     |       8 |
| sofy-i-fotele                                       |       8 |
| sofaer-og-laenestole                                |       8 |
| pohovky-a-kresla                                    |       8 |
| scrivanie-e-sedie-da-ufficio                        |       7 |
| belysning                                           |       7 |
| oswietlenie                                         |       7 |
| kontormoebler                                       |       7 |
| outdoor                                             |       7 |
| bureaux-chaises-de-bureau                           |       7 |
| izdelki-za-uporabo-na-prostem                       |       7 |
| jardin-terraza-y-balcon                             |       7 |
| gradina                                             |       7 |
| desks-office-chairs                                 |       7 |
| vrtni-proizvodi                                     |       7 |
| desks-desk-chairs                                   |       7 |
| workspace-desks-chairs                              |       7 |
| bastenski-proizvodi                                 |       6 |
| mobilier-et-accessoires-dexterieur                  |       6 |
| electronice-pentru-casa                             |       6 |
| desk-and-desk-chairs                                |       6 |
| iluminacion                                         |       6 |
| radni-stolovi-i-kancelarijske-stolice               |       6 |
| bolji-dom                                           |       6 |
| biurka-i-krzesla                                    |       6 |
| boligforbedring                                     |       6 |
| radni-stolovi-i-stolice                             |       6 |
| pots-plants                                         |       6 |
| lighting-lamps-shades                               |       6 |
| pracovne-stoly-a-stolicky                           |       6 |
| luminaires-et-eclairage                             |       6 |
| asztalok-es-iroasztalok                             |       6 |
| vilagitas                                           |       5 |
| winter-holiday                                      |       5 |
| winter-holidays                                     |       5 |
| udendors                                            |       5 |
| zahrada-a-vyrobky-na-vonkaisie-pouzitie             |       5 |
| jardin-terraza-balcon                               |       5 |
| aparatos-electronicos                               |       5 |
| birouri-scaune-de-lucru                             |       5 |
| majsterkowanie-w-domu                               |       5 |
| navidad                                             |       5 |
| lavanderia-limpieza                                 |       5 |
| ogrod-i-balkon                                      |       5 |
| amenajarea-locuintei                                |       5 |
| personnalisation-et-entretien                       |       5 |
| otthonfejlesztes                                    |       5 |
| mobili-e-accessori-da-esterno                       |       5 |
| svietidla-a-osvetlenie                              |       5 |
| pisalne-mize-in-stoli-za-delo                       |       5 |
| jednoduche-vylepsenia                               |       5 |
| winter-collections                                  |       5 |
| majhno-pohistvo-za-shranjevanje-in-organizatorji    |       4 |
| pet-products                                        |       4 |
| rasveta                                             |       4 |
| pranje-perila-in-ciscenje                           |       4 |
| elektronika-domowa                                  |       4 |
| cuidado-mantencion-hogar                            |       4 |
| winter                                              |       4 |
| illuminazione                                       |       4 |
| corpuri-de-iluminat                                 |       4 |
| izboljsave-doma                                     |       4 |
| haztartasi-elektronika                              |       4 |
| elettronica                                         |       4 |
| elektronik-i-hjemmet                                |       4 |
| svetila                                             |       4 |
| mala-rjesenja-za-odlaganje                          |       4 |
| bricolage                                           |       4 |
| kuelteri-termekek                                   |       4 |
| mala-resenja-za-odlaganje                           |       4 |
| rasvjeta                                            |       4 |
| appareils-electroniques                             |       4 |
| recipiente-organizatoare                            |       4 |
| jul-og-vinter                                       |       3 |
| christmas-collection                                |       3 |
| fueggoenyoek-es-arnyekolok                          |       3 |
| home-smart                                          |       3 |
| winter-holiday-shop                                 |       3 |
| window-treatments                                   |       3 |
| zavese-in-sencila                                   |       3 |
| zavesy-a-rolety                                     |       3 |
| curtains-blinds                                     |       3 |
| cortinas-y-blackout                                 |       3 |
| cortinas                                            |       3 |
| draperii-si-jaluzele                                |       3 |
| drapes-curtains-blinds                              |       3 |
| zavese-i-roletne                                    |       3 |
| zavjese-i-zastori                                   |       3 |
| ikea-home-smart                                     |       3 |
| gardiner-og-rullegardiner                           |       3 |
| firanki-zaslony-i-rolety                            |       3 |
| kolekcja-swiateczna                                 |       3 |
| plants-plant-pots                                   |       3 |
| proizvodi-za-kucne-ljubimce                         |       3 |
| tende-e-accessori                                   |       3 |
| pranie-a-upratovanie                                |       3 |
| pranje-vesa-i-ciscenje                              |       3 |
| pranje-rublja-i-ciscenje                            |       3 |
| christmas-decoration                                |       3 |
| rideaux-tringles-et-stores                          |       3 |
| baby-children                                       |       3 |
| articoli-per-lavanderia-e-pulizia                   |       3 |
| animale-de-companie                                 |       2 |
| baba-es-gyerektermekek                              |       2 |
| baby-kids                                           |       2 |
| baby-og-born                                        |       2 |
| winter-holidays-collection                          |       2 |
| smart-home-e-domotica                               |       2 |
| pranie-i-sprzatanie                                 |       2 |
| pre-domacich-milacikov                              |       2 |
| produkty-dla-zwierzat                               |       2 |
| pet-accesories                                      |       2 |
| pet-accessories                                     |       2 |
| pets                                                |       2 |
| tojvask-og-rengoring                                |       2 |
| plants-planters                                     |       2 |
| natale                                              |       2 |
| ninos-bebes                                         |       2 |
| noel                                                |       2 |
| mosas-es-takaritas                                  |       2 |
| mobili-e-accessori-per-bambini-e-neonati            |       2 |
| mascotas                                            |       2 |
| laundry-cleaning-accessories                        |       2 |
| izdelki-za-hisne-ljubljencke                        |       2 |
| inteligentna-domacnost                              |       2 |
| laundary-cleaning                                   |       2 |
| buanderie                                           |       2 |
| dojencki-in-otroci                                  |       2 |
| detska-izba                                         |       2 |
| dzieci-i-niemowleta                                 |       2 |
| accessori-per-animali                               |       2 |
| udstyr-til-katte-og-hunde                           |       2 |
| bebelusi-si-copii                                   |       2 |
| bebes-ninas-ninos                                   |       2 |
| bebe-et-enfant                                      |       2 |
| christmas-collections                               |       2 |
| bebe-i-djeca                                        |       2 |
| bebe-i-deca                                         |       2 |
| accesorii-pentru-curatenie-si-rufe                  |       2 |
| smarthome                                           |       1 |
| okosotthon                                          |       1 |
| pametni-uredjaji-za-pametni-dom                     |       1 |
| inteligentny-dom                                    |       1 |
| plantes-cache-pots-et-supports                      |       1 |
| cuidado-hogar                                       |       1 |
| doniczki-i-rosliny                                  |       1 |

Sub-categories appearing under more than one main category: 245


## 5. Description length

- Empty/missing: 0 (0.0%)

Character length (non-empty):

|       |    chars |
|:------|---------:|
| count | 401046   |
| mean  |     68.3 |
| std   |     30.3 |
| min   |      4   |
| 5%    |     31   |
| 25%   |     44   |
| 50%   |     62   |
| 75%   |     87   |
| 95%   |    128   |
| max   |    218   |

Word count (non-empty):

|       |    words |
|:------|---------:|
| count | 401046   |
| mean  |      9.9 |
| std   |      4.6 |
| min   |      1   |
| 50%   |      9   |
| 95%   |     19   |
| max   |     38   |

- Descriptions under 20 chars (non-empty): 1829
- Descriptions identical across multiple products: 237270

Samples (shortest / longest):

      product_name product_description
29217      UPPÅKRA                none
29218      UPPÅKRA                none
62044   ÅTERSTÄLLA                none
       product_name                                                                                                                                                                                                         product_description
247746  KLIPPKAKTUS  Un porte-gobelet en plastique transparent KLIPPKAKTUS, conçu pour organiser les canettes et les bouteilles dans un réfrigérateur. Il est ajustable sur les côtés et dispose d’une ouverture frontale pour un accès facile.
363130       UTSÅDD       Miękkie, okrągłe legowisko dla zwierząt o nazwie UTSÅDD w kolorze jasnoszarym. Wykonany z poliestru pochodzącego z recyklingu, ma podniesione krawędzie dla wygody. Idealny dla średniej wielkości zwierząt domowych.

HTML/odd characters in descriptions: 0


## 6. Measurement formats

- Non-empty: 401046 of 401046
- Distinct shapes after masking numbers: 619

| product_measurements           |   count | example                              |
|:-------------------------------|--------:|:-------------------------------------|
| NxN cm                         |  109734 | 280x300 cm                           |
| none                           |   99902 | none                                 |
| NxNxN cm                       |   74813 | 50x27x36 cm                          |
| N cm                           |   51420 | 23 cm                                |
| N l                            |    7327 | 37 l                                 |
| NxN/NxN cm                     |    4991 | 150x200/50x80 cm                     |
| N cl                           |    4415 | 60 cl                                |
| N mm                           |    3549 | 25 mm                                |
| NxN cm (N N/NxN N/N ")         |    2755 | 35x148 cm (13 3/4x58 1/4 ")          |
| N g                            |    2318 | 400 g                                |
| N/NxN cm                       |    2297 | 180/240x100 cm                       |
| NxNxN cm (N N/NxN N/NxN N/N ") |    2262 | 50x27x36 cm (19 5/8x10 5/8x14 1/8 ") |
| N hr                           |    1895 | 30 hr                                |
| N m                            |    1714 | 1.5 m                                |
| NxN cm (NxN ")                 |    1658 | 40x32 cm (16x13 ")                   |

Units found:

| product_measurements   |   count |
|:-----------------------|--------:|
| cm                     |  264655 |
| l                      |   10408 |
| mm                     |    4048 |
| g                      |    2394 |
| m                      |    2325 |
| ml                     |    1285 |
| oz                     |     976 |
| pack                   |     297 |
| kg                     |     116 |
| lb                     |      52 |
| ft                     |      19 |

Contains Ø/diameter: 0 | contains inch mark ("): 20788 | multiple items (comma/semicolon/newline): 0


## 7. Ratings

- Unparseable rating values: 131960
- Rated products: 269086 (67.1%)

|       |     rating |
|:------|-----------:|
| count | 269086     |
| mean  |      4.455 |
| std   |      0.618 |
| min   |      1     |
| 25%   |      4.3   |
| 50%   |      4.6   |
| 75%   |      4.8   |
| max   |      5     |

Rating histogram (0.5 bins):

| product_rating   |   count |
|:-----------------|--------:|
| (-0.001, 0.5]    |       0 |
| (0.5, 1.0]       |    1991 |
| (1.0, 1.5]       |     225 |
| (1.5, 2.0]       |    1741 |
| (2.0, 2.5]       |    1506 |
| (2.5, 3.0]       |    6487 |
| (3.0, 3.5]       |    7838 |
| (3.5, 4.0]       |   26844 |
| (4.0, 4.5]       |   72226 |
| (4.5, 5.0]       |  150228 |
| (5.0, 5.5]       |       0 |

Rating count:

|       |   rating_count |
|:------|---------------:|
| count |       269086   |
| mean  |          181.3 |
| std   |          592.6 |
| min   |            1   |
| 50%   |           18   |
| 90%   |          418   |
| 99%   |         3107   |
| max   |        10058   |

- Rating present, count missing: 0
- Count present, rating missing: 0
- Rating outside 0-5: 0
- Rating count 0 but rating present: 0
- Rated from fewer than 5 reviews: 75054


## 8. Commercial / availability fields


**currency** (34 distinct incl. null):

| currency   |   count |
|:-----------|--------:|
| EUR        |  124436 |
| SEK        |   10722 |
| GBP        |   10052 |
| USD        |    9953 |
| NOK        |    9845 |
| DKK        |    9496 |
| PLN        |    9475 |
| CHF        |    9388 |
| RON        |    9377 |
| AED        |    9242 |

**country** (46 distinct incl. null):

| country     |   count |
|:------------|--------:|
| Sweden      |   10722 |
| Germany     |   10300 |
| Italy       |   10216 |
| Netherlands |   10130 |
| UK          |   10052 |
| USA         |    9953 |
| France      |    9895 |
| Austria     |    9877 |
| Norway      |    9845 |
| Spain       |    9789 |

**badge** (3 distinct incl. null):

| badge           |   count |
|:----------------|--------:|
| none            |  372043 |
| TOP_SELLER      |   22101 |
| LIMITED_EDITION |    6902 |

**sale_tag** (6 distinct incl. null):

| sale_tag              |   count |
|:----------------------|--------:|
| NONE                  |  330134 |
| NEW_PRODUCT           |   44484 |
| NEW_LOWER_PRICE       |    9980 |
| FAMILY_PRICE          |    7117 |
| TIME_RESTRICTED_OFFER |    6831 |
| DISCONTINUED_PRODUCT  |    2500 |

**online_sellable** (2 distinct incl. null):

| online_sellable   |   count |
|:------------------|--------:|
| True              |  371530 |
| False             |   29516 |

**price**: non-numeric/unparseable = 0

|       |            price |
|:------|-----------------:|
| count | 401046           |
| mean  |  14900.4         |
| std   | 127424           |
| min   |      0.1         |
| 5%    |      3           |
| 50%   |    149           |
| 95%   |  34990           |
| max   |      9.99999e+06 |

- price <= 0: 0

**discount** sample of distinct values: ['none', 'Discount 17%', 'Discount 40%', 'Discount 16%', 'Discount 20%', 'Discount 10%', 'Discount 22%', 'Discount 29%', 'Discount 27%', 'Discount 15%']
- Non-null discount: 401046, non-null sale_tag: 401046
- price per currency:

| currency   |   count |    min |    median |              max |
|:-----------|--------:|-------:|----------:|-----------------:|
| AED        |    9242 |   0.95 |    145    |  13885           |
| AUD        |    8447 |   0.5  |     59    |   5405           |
| BHD        |    8003 |   0.1  |     13.5  |   1213.5         |
| CAD        |    7944 |   0.25 |     50    |   6110           |
| CHF        |    9388 |   0.5  |     49.95 |   4019           |
| CLP        |    6903 | 200    |  34990    |      1.88999e+06 |
| COP        |    5181 | 990    | 129990    |      9.99999e+06 |
| CZK        |    9165 |   5    |    850    |  90900           |
| DKK        |    9496 |   3    |    299    |  28400           |
| EGP        |    8959 |  25    |   2799    | 221470           |
| EUR        |  124436 |   0.19 |     39.99 |   4180           |
| GBP        |   10052 |   0.25 |     29    |   3440           |
| HUF        |    8706 |  95    |  13990    |      1.4265e+06  |
| INR        |    6365 |  19    |   1990    | 302500           |
| JOD        |    8643 |   0.25 |     39    |   3035           |
| JPY        |    8485 |  49    |   3999    | 465950           |
| KRW        |    8306 | 500    |  44900    |      4.019e+06   |
| KWD        |    8543 |   0.15 |     13.95 |   1225           |
| MAD        |    8292 |   3.5  |    599    |  51695           |
| MXN        |    7475 |  10    |    900    | 134899           |
| MYR        |    7780 |   1    |    129    |  15074           |
| NOK        |    9845 |   5    |    505    |  42885           |
| NZD        |    6085 |   0.5  |     70    |   6570           |
| OMR        |    7611 |   0.1  |     12.9  |   1474           |
| PHP        |    7418 |  19    |   1850    | 202500           |
| PLN        |    9475 |   1    |    149    |  13994           |
| QAR        |    8837 |   1    |    145    |  14085           |
| RON        |    9377 |   0.9  |    185    |  16850           |
| RSD        |    8901 |  29    |   4499    | 395998           |
| SAR        |    7556 |   1.45 |    169    |  12845           |
| SEK        |   10722 |   5    |    399    |  43470           |
| SGD        |    7624 |   0.5  |     44.95 |   4550           |
| THB        |    7831 |   9    |    990    | 100570           |
| USD        |    9953 |   0.29 |     44.99 |   5095           |

- url sanity: not starting with http: 0


## 9. Inconsistent records

|                                                     |   rows affected |
|:----------------------------------------------------|----------------:|
| leading/trailing whitespace in unique_id            |               0 |
| leading/trailing whitespace in product_name         |               0 |
| leading/trailing whitespace in product_type         |               0 |
| leading/trailing whitespace in product_measurements |               0 |
| leading/trailing whitespace in product_description  |               0 |
| leading/trailing whitespace in main_category        |               0 |
| leading/trailing whitespace in sub_category         |               0 |
| leading/trailing whitespace in product_rating       |               0 |
| leading/trailing whitespace in product_rating_count |               0 |
| leading/trailing whitespace in badge                |               0 |
| leading/trailing whitespace in url                  |               0 |
| leading/trailing whitespace in currency             |               0 |
| leading/trailing whitespace in discount             |               0 |
| leading/trailing whitespace in sale_tag             |               0 |
| leading/trailing whitespace in country              |               0 |
| product_name empty                                  |               0 |
| product_name length < 3                             |              46 |
| product_name not title-cased/UPPER                  |          400997 |
| product_id has non-alphanumeric chars               |               0 |
| product_id leading zeros lost? (numeric dtype)      |               1 |
| missing main_category                               |               0 |
| missing sub_category while main present             |               0 |
| online_sellable False                               |           29516 |
| rating w/o count or count w/o rating                |               0 |


## 10. Random sample (5 rows)

|                      | 97734                                                                     | 98084                                                                        | 274793                                                     | 231430                                                                            | 292883                                                                                |
|:---------------------|:--------------------------------------------------------------------------|:-----------------------------------------------------------------------------|:-----------------------------------------------------------|:----------------------------------------------------------------------------------|:--------------------------------------------------------------------------------------|
| unique_id            | 30548852-Oman                                                             | 30553631-Australia                                                           | 70518688-Kuwait                                            | 60511362-Finland                                                                  | 79443212-Malaysia                                                                     |
| product_id           | 30548852                                                                  | 30553631                                                                     | 70518688                                                   | 60511362                                                                          | 79443212                                                                              |
| product_name         | DVÄRGDUNÖRT                                                               | BEGONIA                                                                      | GULKAVLE                                                   | LÅNESPELARE                                                                       | VISKAFORS                                                                             |
| product_type         | Chair pad                                                                 | Potted plant                                                                 | Pillow, low                                                | Accessories stand                                                                 | 2-seat sofa                                                                           |
| product_measurements | 42/35x42x4 cm                                                             | 12 cm                                                                        | 50x80 cm                                                   | none                                                                              | none                                                                                  |
| product_description  | DVÄRGDUNÖRT Chair pad, grey/white, 42/35x42x4 cm                          | BEGONIA Potted plant, assorted/begonia, 12 cm                                | GULKAVLE Pillow, low, 50x80 cm                             | LÅNESPELARE wooden organiser, natural colour, geometric design, adjustable parts. | VISKAFORS 2-seat sofa, Lejde light beige/birch                                        |
| main_category        | chairs-fu002                                                              | outdoor-living                                                               | beds-mattresses                                            | small-storage-organisers                                                          | sofas-armchairs                                                                       |
| sub_category         | dining-furniture                                                          | outdoor-pots-plants                                                          | bedding                                                    | desk-accessories                                                                  | sofas                                                                                 |
| product_rating       | 5.0                                                                       | 4.8                                                                          | none                                                       | 4.5                                                                               | 4.8                                                                                   |
| product_rating_count | 1.0                                                                       | 18.0                                                                         | none                                                       | 228.0                                                                             | 4.0                                                                                   |
| badge                | none                                                                      | none                                                                         | none                                                       | none                                                                              | none                                                                                  |
| online_sellable      | True                                                                      | False                                                                        | True                                                       | True                                                                              | True                                                                                  |
| url                  | https://www.ikea.com/om/en/p/dvaergdunoert-chair-pad-grey-white-30548852/ | https://www.ikea.com/au/en/p/begonia-potted-plant-assorted-begonia-30553631/ | https://www.ikea.com/kw/en/p/gulkavle-pillow-low-10532946/ | https://www.ikea.com/fi/en/p/lanespelare-accessories-stand-60511362/              | https://www.ikea.com/my/en/p/viskafors-2-seat-sofa-lejde-light-beige-birch-s89443216/ |
| price                | 6.9                                                                       | 10.0                                                                         | 17.95                                                      | 24.99                                                                             | 3795.0                                                                                |
| currency             | OMR                                                                       | AUD                                                                          | KWD                                                        | EUR                                                                               | MYR                                                                                   |
| discount             | none                                                                      | none                                                                         | none                                                       | none                                                                              | none                                                                                  |
| sale_tag             | NONE                                                                      | NONE                                                                         | NONE                                                       | NONE                                                                              | NONE                                                                                  |
| country              | Oman                                                                      | Australia                                                                    | Kuwait                                                     | Finland                                                                           | Malaysia                                                                              |


# P2 : Canonical schema

## `schemas.py` check


| Requirement | Status | Notes |
|---|---|---|
| Product identity | Meets | `ProductRecord.id` is an internal UUID; `source_product_id` is a string. |
| Product listing | Mostly meets | `ProductListingRecord` owns country, currency, price, URL, and listing-specific content. `online_sellable` may indicate availability, but its meaning is narrower/less explicit than general availability. |
| Shop ownership | Meets | `ShopProductAssignment` links `shop_id` to `product_id`; country is not used as shop identity. |
| Descriptions | Mostly meets | `description_en` and `description_original` represent customer-facing English and retained source text, but the schema doesn’t enforce that `description_en` is actually English or present. |
| Optional data | Meets | Ratings, measurements, badges, and discounts are optional; discounts have raw and normalized percentage fields. |
| Flexible attributes | Meets | `ProductRecord.attributes` is a flexible dictionary. |
| Source preservation | Meets | Source IDs and listing `source_raw` are present; `source_raw` is required and cannot be empty. |


# P3 : Database and ingestion

## 1. Implementation summary

- Schema: `core/sql/001_init.sql`, applied and versioned by
  `core/database.py` (`PRAGMA user_version`).
- Import pipeline: `services/catalogue.py`, with source-specific rules isolated
  in `services/ikea_mapper.py`.
- CLI: `scripts/import_catalogue.py`.
- Tests: `82 passed` with `python -m pytest` and plain `pytest`.
- The full import was run twice against `data/database/avero.db` with the
  default chunk size of 20,000 rows.

## 2. Full import results

### Run 1 — initial load

| Metric | Value |
|---|---:|
| `rows_read` | 401,046 |
| `listings_inserted` | 401,046 |
| `listings_updated` | 0 |
| `listings_unchanged` | 0 |
| `products_inserted` | 34,932 |
| `assignments_created` | 34,932 |
| `rejected` | 0 |
| `duration_s` | 153.817 |
| Wall-clock time | 154.793 s |
| Peak process RAM | 222.8 MB |

`listings_inserted + rejected = 401,046`, and `products_inserted = 34,932`.

### Run 2 — idempotency check

| Metric | Value |
|---|---:|
| `rows_read` | 401,046 |
| `listings_inserted` | 0 |
| `listings_updated` | 0 |
| `listings_unchanged` | 401,046 |
| `products_inserted` | 0 |
| `assignments_created` | 0 |
| `rejected` | 0 |
| `duration_s` | 48.015 |
| Wall-clock time | 49.174 s |
| Peak process RAM | 237.7 MB |

Run 2 inserted nothing and updated nothing. Its `listings_unchanged` count
equals run 1's `listings_inserted` count, confirming row-hash idempotency.

## 3. Rejects

- Total rejected rows: **0**
- Top 5 reject reasons: none (the `import_rejects` table is empty).

All 46 source country names mapped successfully, every price parsed as a
positive `Decimal`, and no required column or source row failed validation.

## 4. Database state

| Item | Value |
|---|---:|
| Database file | `data/database/avero.db` |
| Database size | 626.1 MB (656,515,072 bytes) |
| `products` rows | 34,932 |
| `product_listings` rows | 401,046 |
| `shop_products` rows | 34,932 |
| `shops` rows | 1 |
| `import_runs` rows | 2 |
| `import_rejects` rows | 0 |
| `PRAGMA foreign_key_check` | no rows |

`SELECT COUNT(*) FROM shop_products` equals the product count (34,932), so
every imported product is assigned to the demo shop.

## 5. Sample SQL queries and results

### 5.1 Listings per product

```sql
SELECT p.source_product_id, p.source_system, COUNT(*) AS listing_count
FROM products p
JOIN product_listings l ON l.product_id = p.id
GROUP BY p.id
ORDER BY listing_count DESC, p.source_product_id
LIMIT 10;
```

| source_product_id | source_system | listing_count |
|---|---|---:|
| 10018194 | IKEA | 46 |
| 10056770 | IKEA | 46 |
| 10091453 | IKEA | 46 |
| 10101273 | IKEA | 46 |
| 10132788 | IKEA | 46 |
| 10159278 | IKEA | 46 |
| 10185748 | IKEA | 46 |
| 10203573 | IKEA | 46 |
| 10255307 | IKEA | 46 |
| 102975 | IKEA | 46 |

The most widely listed products appear in all 46 markets.

### 5.2 Products per country

```sql
SELECT country,
       COUNT(*) AS listing_count,
       COUNT(DISTINCT product_id) AS product_count
FROM product_listings
GROUP BY country
ORDER BY product_count DESC, country
LIMIT 10;
```

| country | listing_count | product_count |
|---|---:|---:|
| SE | 10,722 | 10,722 |
| DE | 10,300 | 10,300 |
| IT | 10,216 | 10,216 |
| NL | 10,130 | 10,130 |
| GB | 10,052 | 10,052 |
| US | 9,953 | 9,953 |
| FR | 9,895 | 9,895 |
| AT | 9,877 | 9,877 |
| NO | 9,845 | 9,845 |
| ES | 9,789 | 9,789 |

The full query returns 46 country rows. Each country currently has one
listing per product, so `listing_count` equals `product_count`.

### 5.3 One product across three markets

```sql
SELECT p.source_product_id, l.product_name, l.country, l.currency,
       l.price, l.url
FROM products p
JOIN product_listings l ON l.product_id = p.id
WHERE p.source_product_id = '10205421'
ORDER BY l.country;
```

| source_product_id | product_name | country | currency | price | url |
|---|---|---|---|---|---|
| 10205421 | VEDDINGE | CH | CHF | 70.0 | https://www.ikea.com/ch/en/p/veddinge-door-white-10205421/ |
| 10205421 | VEDDINGE | DK | DKK | 500.0 | https://www.ikea.com/dk/da/p/veddinge-lage-hvid-10205421/ |
| 10205421 | VEDDINGE | PL | PLN | 285.0 | https://www.ikea.com/pl/pl/p/veddinge-drzwi-bialy-10205421/ |

This demonstrates the shared-product model: one internal product UUID has three
market-specific listings with independent country, currency, price, and URL.

# P4B spike : Sales loop and vague-query baseline

The S0-S3 sales spike (model client, intent extraction, grounded answers and
session flow) is documented in `docs/sales_spike.md`. On the ten vague queries
in `evaluation/vague_cases.jsonl`, keyword search scored `hit_at_k_rate = 0.40`
with a zero-result rate of `0.00` (see `evaluation/baseline_vague.json`).

Decision rule: embeddings (P4B) are justified if `hit_at_k_rate` is below 0.70
**or** the zero-result rate is above 0.20. The first condition holds, so
embeddings are justified; the zero-result condition does not.

## E0: Search speed fix

Migration `003_fts_prefix.sql` (schema v2 to v3, prefix index `2 3 4`), capped OR
fallback, and name dedupe. Measured on the real DB over 45 cases (the 35-case
retrieval set plus the 10-case vague set): p50 35.8 ms to 12.6 ms, p95 404.6 ms
to 42.6 ms, max 3,099.5 ms to 73.4 ms. Retrieval hit@10 stayed at 0.9706,
retrieval precision@10 moved 0.8299 to 0.8773, vague hit@10 stayed at 0.400, and
constraint violations stayed at 0. (Numbers are from the E0 measurement recorded
for this change; there is no separate `evaluation/` JSON for this run.)

## P4B: Embeddings and hybrid retrieval

Embedding text is built from each product's canonical listing (template `v1`).
The index uses exact NumPy vector search (no FAISS). The benchmark was run on a
Colab T4 over 34,932 products (`evaluation/embedding_benchmark_results.json`).

| Model | Retrieval hit@10 | Vague hit@10 | Retrieval p@10 | Vague p@10 | Encode time |
|---|---:|---:|---:|---:|---:|
| `BAAI/bge-small-en-v1.5` | 1.000 | 1.000 | 0.821 | 0.580 | 46.6 s |
| `sentence-transformers/all-MiniLM-L6-v2` | 0.912 | 0.800 | 0.838 | 0.590 | 26.9 s |
| `intfloat/e5-small-v2` | 0.941 | 0.900 | 0.826 | 0.480 | 51.3 s |

Keyword baseline (same case sets): retrieval hit@10 0.971, precision@10 0.830
(`evaluation/baseline_retrieval.json`); vague hit@10 0.400, precision@10 0.350
(`evaluation/baseline_vague.json`). Chosen model: `BAAI/bge-small-en-v1.5` (no
retrieval hit@10 regression beyond -0.03 vs the keyword baseline, then highest
vague hit@10, then lowest encode time).

Hybrid retrieval was evaluated with the benchmark-suggested
`min_similarity=0.6399` (`evaluation/baseline_hybrid_retrieval.json`,
`evaluation/baseline_hybrid_vague.json`): retrieval hit@10 0.971, precision@10
0.844, p95 193.0 ms; vague hit@10 0.600, precision@10 0.450, p95 128.5 ms; 0
constraint violations on both sets. Compared with the keyword baseline, case
`n03` (`VISKAFORS 2-seat sofa` name query) regressed, while `q21`, `v02`, and
`v09` gained.

The 0.6399 threshold was too strict for production-like use: it came from the
benchmark's OOD/vague probe rule (no clean separation for bge-small) and cut
good vague matches. The threshold sweep (B5 code) is pending; `evaluation/threshold_sweep.json`
does not exist yet, so the operating threshold has not been re-selected from a
sweep.

## P4S: Sales spike findings (manual test M1)

Intent JSON was valid on 15 of 15 messages. Prices and links, rendered from the
database, were always correct. Failures found, and the card that fixes each:

| Finding | Fixed by |
|---|---|
| `a cheaper one` and `only ones I can buy online` lost the topic (the model invented queries by copying prompt examples) | B2 |
| The model invented a `country` value | B2 |
| `best rated` and `buy online` never became filters | B1, B2 |
| `under 10 pounds` returned a £10 item, and a sofa cover was chosen for `sofa` | B1, B3 |
| Reasons contained unsupported claims (`all white` for a pine frame, `cheaper than the other options`) | B3 |
| `thanks` and prompt injection got the generic redirect or a product search | B2 |
| Duplicate product names in results | B4 |
| Currency mismatch: `£100` with the market set to Japan became 100 yen | B2 |
| Colab search latency spikes (up to 3.2 s) | B0 warm-up, to be re-measured |

## Rules added in B1 to B3

- **B1 (price/flag parsing):** strict `under`/`over`/`between` parsing in code
  (`services/price_parse.py`) with a currency-sign guard (a foreign-currency
  amount is not treated as the market budget); deterministic message flags
  (`services/message_parse.py`) for `online only`/`buy online`, `best/top/highest
  rated`, smalltalk, prompt injection, and refinement-only turns.
- **B2 (intent/session flow):** `SalesSession.handle` enforces a fixed handling
  order (empty, flags, injection, smalltalk, refinement without a model call,
  then model intent extraction). Refinements reuse the previous intent; the model
  never supplies prices or the market country, and code overwrites flags/prices.
  A currency mismatch is surfaced as a notice and does not invent a converted
  budget.
- **B3 (grounding/answer safety):** the answer prompt forbids covers/parts unless
  asked, requires an empty choice when nothing fits, and limits reasons to words
  present in the chosen products' text. `reason_is_supported` rejects numbers,
  subjective/comparative claims, and colour/material words not grounded in the
  chosen hit text; ungrounded reasons are dropped and prices/links are rendered
  by code.

## Known limitations

- Replies are in English even when the question is not.
- `best rated` can favour products with few reviews.
- Vague and gift requests may still produce weak matches (and the 0.6399 hybrid
  threshold was too strict; sweep pending).
- Market currency must come from the shop; the UI country selector is a spike
  convenience, not a customer-facing currency control.
- The real catalogue (Excel) is not yet supported; the pipeline imports the IKEA
  CSV shape.

## B0 to B9: hardening batch (agent report)

Reported: 396 non-slow and 3 slow tests passed. All changes were uncommitted at the time of the report. The threshold sweep and the manual M1 retest were not run. Development then moved to the website FAQ chatbot (PRD Revision 1.3).

## C2: FAQ answer module (implemented)

- Added `services/faq.py` (`FaqService`): loads `content/policies.md` + `content/products.md` at startup, strips TODO lines, fails on missing/oversized content (limit 30,000 chars, configurable). Message limit 500 chars.
- Empty/smalltalk/injection return canned FAQ replies with no model call (reuses `services.message_parse.parse_flags`).
- Answers use `ChatModel` with a content-only system prompt and last 3 exchanges. Model failure/empty reply -> fallback with contact line. Replies containing numbers/links not present in content -> fallback.
- Demo content copied to `content/` from owner-supplied `docs/policies.md` and `docs/products.md` without wording changes (kept in docs as supplied).
- Tests: `python -m pytest -m "not slow" -q` -> 421 passed, 3 deselected (includes 17 new FAQ tests). No real model calls.
- Deviation: content was supplied in `docs/` (not `content/`); copied unchanged to `content/` for the module.

## C3: FAQ API app (implemented)

- Added Starlette ASGI app in `main.py` (built from env settings via `create_app()`/`create_app_from_env()`). Fails fast with a clear `RuntimeError` when `MODEL_API_KEY` or `MODEL_ID` is missing; `python main.py` checks before starting uvicorn.
- Endpoints: `GET /` serves `web/index.html` (placeholder), `GET /api/health` -> `{"status":"ok"}`, `POST /api/chat` accepts `{session_id?, message}` and returns `{session_id, reply, route}`. Routes come from `FaqService` (`answer`/`smalltalk`/`injection`/`ask`/`fallback`).
- Sessions: in-memory store, server-generated IDs, TTL + max-session cap (new unknown/expired IDs are replaced). Per-IP rate limit and a global daily model-call limit (only model-consuming requests counted). Message text is not logged.
- Tests: `python -m pytest -m "not slow" -q` -> 434 passed, 3 deselected, 1 warning (includes 13 new API tests using `StubModel`; no real model calls). The warning is an environment deprecation notice from Starlette's test client.
- Deviation: implemented with Starlette (not FastAPI) because the installed `fastapi` package is incompatible with the installed Starlette in this environment; endpoint behavior matches the card. `web/index.html` is a minimal placeholder (C4 builds the widget).

## C4: Chat widget (implemented)

- Added `web/index.html` (placeholder home page + chat mount), `web/chat.js` (self-contained widget, no framework), and `web/chat.css`.
- Widget uses DOM APIs and `textContent` only (no `innerHTML`). Shows loading (`Sending...`/`Thinking...`) and error states; usable on mobile via responsive CSS.
- Notice shown in UI: automated assistant, do not share sensitive details.
- Manual smoke via Starlette `TestClient`: `GET /` serves the page with the chat mount/script, `/static/chat.js` and `/static/chat.css` served. Automated tests unchanged: `python -m pytest -m "not slow" -q` -> 434 passed, 3 deselected, 1 warning.
- Not browser-tested on a real desktop/mobile device in this run (static smoke + responsive CSS only).