# Koncepcja projektu Bomberman AI

## Cel

Projekt jest środowiskiem Bombermana do uruchamiania, obserwowania i porównywania agentów podejmujących decyzje na różne sposoby. Python definiuje zasady, symuluje grę, uruchamia agentów i zapisuje wyniki. Godot daje interfejs do gry i prezentuje stany otrzymane od serwera.

Podstawowym kryterium projektu jest rozdzielenie sposobu podejmowania decyzji przez pięć botów. Wspólne reguły gry nie mają faworyzować jednego rodzaju agenta. Wyniki należy porównywać przy tych samych ustawieniach i na tym samym protokole.

## Docelowe role botów

| Bot | Docelowa rola | Granica odpowiedzialności |
|---|---|---|
| Random | Losowy punkt odniesienia. | Losuje spośród akcji legalnych bez taktycznej oceny stanu. |
| RandomSafe | Randomowy bot, który swobodnie losuje ruchy, bomby i zachowanie przy ulepszeniach, ale rozumie prostą zasadę ucieczki. | Gdy stoi w polu rażenia bomby albo własnej właśnie postawionej bomby, losuje ruch poza zagrożenie. Nie przewiduje czasu wybuchu, nie planuje trasy ani ataku. |
| Planner | Deterministyczny agent algorytmiczny. | Analizuje sytuację, zagrożenia i dostępne ulepszenia; potrafi poczekać, zdobyć przewagę lub zaatakować. Unika bezcelowego pościgu, kręcenia się i niszczenia wartościowego celu bombą bez uzasadnienia. |
| Monte Carlo | Agent oparty na adaptacyjnej liczbie losowych symulacji. | Modeluje mechanikę i umiejętności graczy w rolloutach; dobiera liczbę przypadków i głębokość do liczby graczy, mapy i stanu meczu. Dąży do wygranej: ocenia wartość ulepszeń przez własną przewagę i odebranie ich przeciwnikom, ale uwzględnia ryzyko, pozycję i możliwość lepszego ataku. W realtime rozrzedza predykcje i pilnuje budżetu CPU, zamiast liczyć identyczne prognozy w każdej klatce. Nie dzieli logiki z Plannerem ani nie używa jego tras. |
| Pure AI | Jeden wdrożony model wybrany jako najlepszy z treningów. | Sieć wybiera bez maski legalności i ograniczeń sterownika. Uczy się skutków akcji w symulatorze; runtime nie zawiera taktyki Plannera, Monte Carlo ani wyszukiwania. |

Implementacja rozdziela te role. RandomSafe ma prostą, losową reakcję ucieczki oraz losowe użycie rzutu. Monte Carlo dostosowuje liczbę rolloutów i głębokość do kosztu stanu, a w realtime liczy najwyżej ograniczony budżet na decyzję. Pure AI dostaje surowe fakty i wybiera spośród wszystkich wyjść sieci.

Monte Carlo ma działać płynnie w grze 60 Hz na typowym dwurdzeniowym laptopie klasy Intel Core i5/i7 bez niepotrzebnego obciążania i nagrzewania urządzenia. Docelowy limit obliczeń trzeba wyznaczyć pomiarem na reprezentatywnych procesorach. Adaptacja może wymieniać szerokość próbkowania na głębokość symulacji zależnie od sytuacji i pozostałego budżetu.

## Informacja dostępna agentom

Agenci widzą liczbę graczy, rozmiar i układ planszy, położenia graczy, rodzaj przeciwnika, zebrane umiejętności, bomby, promienie rażenia, podłoże i ustawienia dostępnych ulepszeń. Nie znają architektury ani logiki decyzji przeciwnika. Zawartość skrzyń nie jest ujawniana przed ich zniszczeniem.

Planner i Monte Carlo pracują na stanie gry przekazanym przez silnik i mogą analizować reguły symulacji. Pure AI dostaje 25 kanałów przestrzennych 15×15 oraz 92 skalary, w tym liczbę graczy, stałe miejsce i kategorię każdego przeciwnika. Nie dostaje maski legalności ani pól sygnalizujących możliwość postawienia lub rzutu bomby. Starsze wagi v10a/v10b mają mniej wejść i były trenowane z maską, więc zgodność kodu nie oznacza, że te wagi nauczyły się korzystać z nowych cech.

## Reguły kontaktu graczy

Gracze nie blokują sobie ruchu. Mogą dzielić pole, minąć się, zamienić pozycjami i postawić bombę na polu, na którym jest inny gracz, jeśli nie ma tam już bomby i dostępny jest limit bomb. Ściany, skrzynie, ruchome przeszkody w klasycznym silniku i bomby nadal ograniczają ruch według mechaniki gry. Ogień i wybuchy nadal mogą zranić każdego gracza zajmującego trafione pole.

Reguła ta jest wspólna dla ruchu graczy, Planner, Monte Carlo i Pure AI: algorytm nie powinien uznawać obecności żywego gracza za przeszkodę ruchu. Random i RandomSafe korzystają z tych samych legalnych akcji silnika.

## Dwa tryby symulacji

- **Classic:** stan kratkowy i jedna akcja na tick. Służy do testów, botów kratkowych i eksperymentów.
- **Realtime:** silnik 60 Hz, ruch ciągły, podłoża i ulepszenia. Planner i Monte Carlo są przekładane przez `BotDriver`; Pure AI ma odrębny sterownik.

Godot wysyła wejście lub ustawienia meczu do serwera Pythona i renderuje stan zwrotny. Nie duplikuje logiki gry.

## Rozwój i ocena

Zmiany silnika, agentów i modelu należy oceniać osobno. Wynik benchmarku opisuje tylko konkretny kod, konfigurację, skład przeciwników i protokół. Historyczne pliki w `results/` oraz starszy [audyt v6](../Audyt%20Techniczny%20Bomberman%20AI.md) nie stanowią aktualnej oceny.

Trening Pure AI ma używać self-play oraz sparingów z RandomSafe, Plannerem i Monte Carlo. Nie wymaga sparingów z człowiekiem; rozgrywka z człowiekiem jest trybem użytkowym. Random nie jest wymaganym sparingpartnerem. Kandydat Pure AI nie staje się aktywną polityką tylko dlatego, że trening się zakończył. Szczegółowy ranking kandydatów i pełny protokół benchmarku zostaną ustalone na późniejszym etapie. Bieg v10b ukończony przy 25 mln kroków nie przeszedł bramki i został wznowiony z v10a, a więc nie spełnia wymogu treningu od podstaw.

Szczegóły implementacji botów i nieuzgodnione wybory są opisane w [docs/decyzje_projektowe.md](decyzje_projektowe.md). Mechanikę opisuje [docs/zasady.md](zasady.md), a komunikację klienta z serwerem [docs/protokol.md](protokol.md).
