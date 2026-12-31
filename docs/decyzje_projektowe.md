# Uzgodnione wymagania i decyzje

## Uzgodnione wymagania

- **RandomSafe:** robi losowe rzeczy — chodzi i stawia bomby, losowo zdobywa i wykorzystuje ulepszenia. Ma tylko prostą reakcję: gdy znajdzie się w polu rażenia bomby, w tym swojej, losuje ruch prowadzący poza to zagrożenie. Nie buduje trasy ani ataku.
- **Planner:** jedna deterministyczna implementacja działa na wszystkich obsługiwanych wymiarach, układach mapy, podłożach, umiejętnościach i zestawach przeciwników. Dobiera zachowanie do tych warunków bez osobnych wariantów Plannera.
- **Monte Carlo:** losuje przebiegi zgodne z regułami gry, uwzględnia bieżące umiejętności swoje i przeciwników, dobiera liczbę przypadków oraz głębokość do sytuacji. Jego celem jest wygrana. Zbieranie ulepszeń ma wartość, bo wzmacnia agenta i odbiera zasób przeciwnikom, ale decyzja może zależeć od ryzyka, pozycji, bomb i szansy na eliminację. W realtime nie uruchamia pełnych predykcji w każdej klatce.
- **Pure AI:** jeden agent wdrożeniowy, uczony od losowej inicjalizacji, bez Plannera, algorytmów doradczych, maski legalności i ograniczeń wyboru akcji. Może wybrać każde działanie; nielegalne działanie po prostu nie osiąga skutku w silniku. Model dostaje fakty o mapie, graczach, przeciwnikach i ich umiejętnościach, ale nie architekturę ani sekretną logikę przeciwnika.
- **Wagi Pure AI:** istnieje jedna wybrana polityka używana w meczu. Checkpointy, ligi i backupy są potrzebne do nauki i odzyskiwania. Do aktywnej polityki trafia najlepszy sprawdzony model, nie automatycznie ostatni checkpoint.
- **Informacja:** gracze mogą współdzielić pola. Agenci widzą wymiary, układ planszy, położenie graczy, parametry i zebrane umiejętności, podłoże, promienie bomb i dozwolone ustawienia ulepszeń. Nie znają wewnętrznej architektury przeciwników ani zawartości skrzyń przed ich zniszczeniem.
- **Tożsamość:** obserwacja ma zawierać osobno stabilny numer miejsca gracza i kategorię przeciwnika (`human`, `planner`, `montecarlo`, `random`, `randomsafe`, `pure_ai`). Checkpointy i kopie Pure AI należą do kategorii `pure_ai`; model nie dostaje ich architektury ani wag.
- **Trening Pure AI:** sparingi treningowe obejmują RandomSafe, Planner, Monte Carlo oraz self-play. Random nie jest wymaganym przeciwnikiem treningowym, bo zwykle przegrywa lub sam się eliminuje. Trening nie wymaga gier z człowiekiem; etykieta `human` jest potrzebna w obserwacji podczas gry z człowiekiem, a agent ma reagować na widoczne zachowanie, nie na ukrytą strategię.
- **Wydajność Monte Carlo:** docelowo gra ma działać płynnie przy 60 Hz na typowym laptopie z dwurdzeniowym procesorem klasy Intel Core i5/i7. Monte Carlo ma utrzymywać rozsądne zużycie CPU i ciepło przez ograniczony, adaptacyjny budżet predykcji. Konkretny limit i konfigurację należy ustalić pomiarem na reprezentatywnym sprzęcie; na tym etapie nie przyjmujemy sztywnego procentu CPU.
- **Wybór modelu Pure AI:** ranking najlepszego modelu zostaje odłożony do etapu pełnego benchmarku. Przed tym etapem zostaną ustalone przez użytkownika zestawy przeciwników, scenariusze, metryki i sposób porównania. Aktualna bramka awansu nie stanowi jeszcze ostatecznego rankingu.

## Stan implementacji po uzgodnionych zmianach

- **Random:** losuje legalną akcję bez oceny sytuacji.
- **RandomSafe:** zachowuje losowy ruch, stawianie bomb i zbieranie przez przypadkowe wejście na pole. Rozpoznaje aktualne krzyże bomb i ucieka z nich losowym bezpiecznym ruchem; nie prognozuje czasu wybuchu ani tras. Rzut, gdy jest dostępny, wykonuje losowo.
- **Planner:** pozostaje jednym deterministycznym algorytmem. Silniki nie blokują ruchu przez żywych graczy, a wartość widocznego ulepszenia chroni je przed bombą, chyba że potwierdzony atak daje większą korzyść taktyczną. Koszt bomby ogranicza używanie jej bez wystarczającego zysku.
- **Monte Carlo:** w rolloutach symuluje zniszczenie skrzyń, losowanie dostępnych ulepszeń po zniszczeniu, ich przejęcie i wpływ na umiejętności. Wartość stanu premiuje wynik meczu i przewagę ulepszeń. Budżet liczby symulacji i ich głębokości zależy od planszy, liczby żywych graczy, bomb i umiejętności; w realtime pełne decyzje są dodatkowo rozrzedzone przez `BotDriver`.
- **Pure AI:** trening PPO, inferencja NumPy i sterownik realtime nie używają maski legalności. Sieć wybiera wszystkie 11 wyjść. Błędne lub niedostępne działanie nie jest odfiltrowywane przez AI; jego skutek rozstrzyga silnik. Obserwacja zawiera liczbę graczy, stałe miejsce i kategorię przeciwnika.
- **Trening:** sparingi losują wyłącznie RandomSafe, Planner, Monte Carlo i checkpointy Pure AI; self-play obejmuje dwa kontrolowane miejsca. Random i człowiek nie są sparingpartnerami treningowymi. Konfiguracja wskazuje świeży bieg bez `resume`; wznowienie niezgodnego formatu odrzuca kontrola wymiarów.
- **Wagi:** istniejące v10a/v10b są historyczne i nie były trenowane na formacie bez maski ani na nowych cechach ról. Starsze wagi mogą korzystać ze zgodnego prefiksu obserwacji, ale nie stanowią implementacji wyuczonej na nowych wymaganiach. Zgodny model wymaga nowego treningu od losowych wag. Automatyczny awans jest wyłączony.
- **Pomiar MC:** kod wprowadza ograniczony budżet predykcji, ale nie deklaruje procentowego limitu CPU. Koszt i temperaturę trzeba później zmierzyć na reprezentatywnym laptopie dwurdzeniowym i dostroić.
- Starszy [audyt techniczny](../Audyt%20Techniczny%20Bomberman%20AI.md) opisuje stan v6 i pozostaje materiałem historycznym, nie bieżącą specyfikacją.

## Fakty bazowe

- Classic i realtime nie traktują żywych graczy jako blokad ruchu; bomby i przeszkody mechaniczne nadal obowiązują.
- Obserwacja Pure AI ma 25 kanałów przestrzennych, 92 skalary i 11 wyjść; maska legalności nie jest używana ani przechowywana w treningu.
- `BotDriver` nie uruchamia Plannera/MC w każdej klatce; ma progi czasu i reaguje na zmiany sytuacji. Sama kontrola zmian wykonywana jest w pętli realtime.
- Wyniki historyczne są porównywalne tylko w ramach zgodnego protokołu, konfiguracji i wersji kodu.
