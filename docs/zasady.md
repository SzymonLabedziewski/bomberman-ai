# Zasady gry i model fizyczny

Ten dokument opisuje zasady klasycznego silnika (`bomberman/engine/`) oraz różnice silnika realtime.
W razie rozbieżności kod silnika jest źródłem prawdy; aktualizuj dokument po zmianie reguł.

Wszystkie parametry są w `configs/default.json` (wartości domyślne podane w nawiasach).

## 1. Plansza

- Wymiary W×H są nieparzyste z zakresu od 7×7 do 15×15 (domyślnie 9×9). Domyślnie wymuszane jest `bomb_radius < bomb_timer` (`enforce_safe_bomb_limit = true`). Współrzędne: `x` to kolumna, `y` to wiersz, `(0, 0)` to lewy górny róg.
  W kodzie pole to indeks `y * W + x`.
- Na brzegach są ściany, a na polach o parzystym `x` i parzystym `y` stoją stałe filary.
- Skrzynie są losowane z seeda z prawdopodobieństwem `box_density` (0,4), **symetrycznie względem środka planszy**
  (obrót o 180°). Żaden narożnik nie jest więc uprzywilejowany.
- Spawny w rogach (kolejność A–D): `(1, 1)`, `(W-2, H-2)`, `(W-2, 1)`, `(1, H-2)`.
  Dla N graczy (2–4) bierze się pierwsze N pozycji. Pola startowe i ich ortogonalni sąsiedzi są zawsze wolne.
- Gdy włączone są ruchome przeszkody, wiersze ich torów są oczyszczone ze skrzyń (także na mapach własnych z ręcznie ustawionymi `+`): dla wysokości 7 jest to 1 tor (wiersz 3), a dla `H >= 9` dwa symetryczne nieparzyste tory (dla 9×9 wiersze 3 i 5).

## 2. Ticki i akcje

- Gra toczy się w tickach. W każdym ticku wszyscy gracze **jednocześnie** wybierają jedną akcję:
  `STAY`, `UP`, `DOWN`, `LEFT`, `RIGHT`, `BOMB` (enum `Action` zawiera też akcje realtime `THROW` i `BOMB_*`, które silnik klasyczny ignoruje).
- Konflikty równoczesnego położenia bomby na tym samym polu oraz równoczesnego kopnięcia tej samej bomby rozstrzyga deterministyczna rotacja priorytetu `state.tick % N`.
- Ruch przesuwa gracza o jedno pole, jeśli pole docelowe nie zawiera ściany, skrzyni, ruchomej przeszkody
  ani bomby, której gracz nie może kopnąć. Żywi gracze nie blokują sobie nawzajem ruchu.
- Gracze mogą wejść na to samo pole, pozostać na nim, minąć się i zamienić miejscami w jednym ticku.
  Każdy nadal wykonuje własną akcję; zajęcie pola przez innego gracza samo w sobie nie ogranicza ruchu ani postawienia bomby.
- `BOMB` kładzie bombę na polu gracza, jeśli gracz ma wolną bombę (`max_bombs` = 1) i na tym polu nie ma bomby.
- Gracz może zejść z pola z bombą, ale nie może na nie wrócić. Przy włączonym kopaniu próba wejścia
  na pole z nieruchomą bombą kopie ją (rozdział 6).
- Gracz ogłuszony odrzutem (w ślizgu) nie wykonuje akcji, dopóki się nie zatrzyma.

## 3. Bomby, ogień i reakcje łańcuchowe

- Bomba położona w ticku `t` ma zapalnik `bomb_timer` (5) i wybucha w ticku `t + 5`.
  Gracz, który ją położył, ma więc 5 ruchów na ucieczkę.
- Wybuch ma kształt krzyża o promieniu `bomb_radius` (2), liczonego od pola, na którym bomba **aktualnie** leży
  (przy fizyce bomba mogła się przesunąć).
- Promień ognia w danym kierunku:
  - zatrzymuje się na ścianie i na ruchomej przeszkodzie (tych pól nie podpala);
  - zatrzymuje się na skrzyni (podpala ją, skrzynia znika na końcu ticku);
  - zatrzymuje się na innej bombie (podpala ją; ta bomba wybucha w tym samym ticku, czyli reakcja łańcuchowa).
- Ogień trwa `flame_duration` (1) tick: pola z ogniem są widoczne w stanie po ticku wybuchu
  i gasną na początku kolejnego ticku. Bomba, która znajdzie się w aktywnym ogniu, wybucha.
- Gracz, którego pole jest w ogniu na końcu ticku, ginie.

## 4. Koniec gry

- Tryb FFA: wygrywa ostatni żywy gracz (`winner` = jego id).
- Gdy nie ma żywych albo minie `max_ticks` (200) ticków (w realtime: `match_seconds`), jest remis (`winner = -1`).
- Klasyczny silnik obsługuje rozgrywki turowe; live Godot obsługuje 2–4 graczy (max 2 ludzi).
- Konfiguracja wymaga `max_bombs >= 1` i `max_ticks >= 1`; domyślnie `max_bombs = 1`, `max_ticks = 200`.

## 5. Kolejność obliczeń w `step()`

1. Wygaszenie ognia z poprzednich ticków.
2. Akcje: najpierw kładzenie bomb, potem ruchy i kopnięcia. Ruchy nie są anulowane przez obecność ani intencję ruchu innego gracza.
3. Fizyka: ruchome przeszkody, bomby w ruchu (w kolejności `id`), ślizgający się gracze.
4. Zapalniki maleją o 1 (z wyjątkiem bomb położonych w tym ticku), wybuchy z reakcjami łańcuchowymi.
5. Śmierć graczy stojących w ogniu (martwym graczom zerowana jest prędkość `vx = vy = 0`).
6. Odrzut od wybuchów dla żywych graczy i bomb (skrzynie trafione w tym ticku jeszcze osłaniają przed falą; ruch zaczyna się w następnym ticku), następnie usunięcie zniszczonych skrzyń.
7. `tick += 1` i sprawdzenie końca gry. Po ustawieniu `done = True` wynik (`winner`) pozostaje zamrożony; pętla meczu kończy rozgrywkę, podczas gdy `step()` nadal może przewijać fizykę świata (m.in. w predykcji zagrożeń `predict(..., absent=me)`).

`step()` jest deterministyczny: ten sam stan i te same akcje zawsze dają ten sam wynik.

## 6. Model fizyczny (rozszerzenie)

Każdy element ma osobną flagę w `physics`: `kick`, `knockback`, `moving_obstacles`.
Gdy wszystkie flagi globalne oraz indywidualne nadpisania na obiektach `Player` (`can_kick`, `knockback_vulnerability`) są wyłączone, gra jest dokładnie wariantem podstawowym.

### 6.1. Ciała i jednostki

- Jednostka długości to jedno pole, jednostka czasu to jeden tick, prędkość to pola/tick.
- Ciała dynamiczne: bomby (`mass_bomb` = 1) i gracze w ślizgu (`mass_player` = 2).
  Gracze nie są przeszkodami dla siebie ani dla ruchu bomb; mogą się pokrywać z innym graczem lub bombą.
- Ruchome przeszkody to ciała kinematyczne: mają zadany ruch, nie reagują na zderzenia
  (zachowują się jak ciało o nieskończonej masie), a jedynie zmieniają kierunek po kontakcie.
- Pozycje i prędkości są ciągłe (liczby zmiennoprzecinkowe). Ruch odbywa się zawsze wzdłuż jednej osi
  (korytarze labiryntu mają szerokość jednego pola). Gdy ciało dostanie prędkość w obu osiach,
  zostaje składowa o większej wartości.
- Ciało zajmuje pole, nad którym leży jego środek. Przy liczeniu kontaktu ciało jest kwadratem
  o boku 1: kontakt z przeszkodą stojącą w polu `c + 1` następuje, gdy środek ciała dojdzie do środka pola `c`.
  Ruchoma przeszkoda w położeniu połówkowym zajmuje oba pola, nad którymi stoi.

### 6.2. Kopnięcie

Gracz wchodzący na pole z nieruchomą bombą kopie ją: bomba dostaje prędkość `kick_speed` (1,5)
w kierunku ruchu gracza i rusza jeszcze w tym samym ticku. Gracz zostaje na swoim polu.
Obecność drugiego gracza na polu bomby nie blokuje kopnięcia.

### 6.3. Ślizg z tarciem

Tarcie kinetyczne daje stałe opóźnienie `friction` (μ = 0,15). W czasie `dt` przy prędkości początkowej `v`:

- jeśli `v / μ <= dt`, ciało zatrzymuje się po drodze `s = v² / (2μ)`;
- w przeciwnym razie przebywa `s = v·dt − μ·dt²/2` i ma prędkość `v − μ·dt`.

Wzory są dokładne dla stałego opóźnienia, więc całkowita droga hamowania wynosi `v0² / (2μ)` niezależnie
od podziału na ticki. Po zatrzymaniu ciało wyrównuje się do środka pola, nad którym leży.

### 6.4. Zderzenia (współczynnik restytucji `e`)

Gdy ciało dojdzie do punktu kontaktu w trakcie ticku, liczony jest dokładny czas dojścia,
rozwiązywane jest zderzenie, a pozostały czas ticku jest symulowany dalej (najwyżej 4 zderzenia na tick).

- Ściana lub skrzynia: `v' = −e_w · v` (`restitution_wall` = 0,5 dla bomb; gracze się nie odbijają, `e = 0`).
- Gracz i bomba nie rozstrzygają zderzenia między sobą. Ruchome przeszkody nadal traktują gracza jako obiekt kolizyjny.
- Dwie bomby poruszające się w tej samej osi o masach `m1`, `m2` i prędkościach `v1`, `v2` (`restitution_body` = 1):
  - `v1' = (m1·v1 + m2·v2 − m2·e·(v1 − v2)) / (m1 + m2)`
  - `v2' = (m1·v1 + m2·v2 + m1·e·(v1 − v2)) / (m1 + m2)`
  - pęd jest zachowany zawsze, a energia kinetyczna przy `e = 1`
    (dla równych mas bomby wymieniają się prędkościami, jak w kołysce Newtona).
  - przy zderzeniu prostopadłym (T-bone) z bombą będącą w ruchu w drugiej osi bomba uderzająca odbija się w swojej osi (`v1' = −e·v1`), zachowując ruch jednoosiowy obu ciał i energię przy `e = 1`.
- Ruchoma przeszkoda o prędkości `u` (składowa wzdłuż osi ruchu ciała): `v' = (1 + e)·u − e·v`,
  gdzie `e = restitution_wall` dla bomb i `e = 0` dla graczy. Przeszkoda popycha bombę i jedzie dalej.
  Jeśli bomba nie ma dokąd się przesunąć, przeszkoda zawraca.
- Zderzenia są rozwiązywane sekwencyjnie w kolejności `id`. Uderzone ciało rusza w swojej kolejce
  (w tym samym albo w następnym ticku).
- Zderzenie zachodzi tylko wtedy, gdy ciała się zbliżają. Jeśli ciało dogoniło szybsze ciało,
  które jeszcze nie wykonało ruchu w tym ticku, czeka w punkcie kontaktu do końca ticku (tarcie dalej działa).
- Ciało wolniejsze niż 0,001 pola/tick uznajemy za zatrzymane.

### 6.5. Odrzut po wybuchu

- Fala uderzeniowa biegnie wzdłuż czterech kierunków krzyża, ale tylko w tych kierunkach, w których
  ogień dotarł na pełny promień (nie zatrzymał się na ścianie, skrzyni, przeszkodzie ani bombie).
- Ciała (bomby i żywi gracze) w odległości `d` od środka wybuchu, gdzie `bomb_radius < d <= knock_range` (4),
  dostają impuls skierowany od wybuchu: `J = knock_impulse · (1 − d / (knock_range + 1))` (`knock_impulse` = 4),
  czyli zmianę prędkości `Δv = J / m`. Lżejsze bomby lecą więc dwa razy szybciej niż gracze.
- Falę zatrzymują ściany, skrzynie i ruchome przeszkody.
- Gracz, który dostał prędkość, jest ogłuszony (nie wykonuje akcji) aż do zatrzymania.
  Może zostać wepchnięty w ogień innej bomby albo wypchnięty ze strefy zagrożenia.

### 6.6. Ruchome przeszkody

- Przeszkody (1 dla `H = 7`, 2 dla `H >= 9`; dla 9×9 start w `(4, 3)` w prawo i w `(4, 5)` w lewo) jeżdżą po oczyszczonych wierszach ze stałą prędkością `obstacle_speed` (0,5). Jeśli popchnięta bomba nadal nie opuszcza toru w danym ticku, przeszkoda wstrzymuje ruch lub zawraca, aby zachować rozłączność pól.
- Zawracają po kontakcie ze ścianą, skrzynią, graczem lub drugą przeszkodą.
- Blokują ruch graczy i ogień, zasłaniają przed falą uderzeniową i popychają bomby.

### 6.7. Dlaczego fizyka jest liczona w Pythonie

Boty przewidują zagrożenia, przewijając kopię stanu do przodu tą samą funkcją `step()`.
Ślizgające się bomby, odbicia i ruchome przeszkody automatycznie trafiają więc do predykcji,
a gra, boty i eksperymenty korzystają z jednej, deterministycznej implementacji.
Fizyka wbudowana w Godota nie pozwala na tanie skopiowanie świata i przewinięcie go do przodu.

## 7. Dwa silniki: dyskretny i czasu rzeczywistego

- **Dyskretny** (`bomberman/engine`, `step()`): jedna akcja na tick. Służy do eksperymentów, testów
  i botów kratkowych (tryb `--engine=classic` w Godocie). Gracze nie blokują sobie nawzajem pól.
- **Czasu rzeczywistego** (`bomberman/realtime`): stały krok 60 Hz, ruch ciągły. To domyślny tryb gry na żywo.

## 8. Silnik czasu rzeczywistego

### 8.1. Ruch ciągły

- Jednostki to pola i sekundy. Środek pola `(i, j)` ma współrzędne `(i, j)`, pole gracza to `int(x + 0.5)`.
- Gracz ma kwadratowy hitbox 0,8 pola. Kolizje liczone są osobno na każdej osi, więc gracz ślizga się po ścianach.
- Wsuwanie w róg: gdy gracz trzyma kierunek i mija róg o mniej niż 0,4 pola, silnik przesuwa go
  w bok o tyle, ile trzeba, żeby wszedł w korytarz.
- Wejście to zbiór trzymanych klawiszy (stos od najstarszego). Wygrywa najnowszy kierunek, a gdy jest zablokowany,
  gracz idzie najnowszym możliwym. Po puszczeniu najnowszego wraca poprzedni.
- Prośby o bombę i rzut są buforowane 0,15 s, więc naciśnięcie chwilę przed końcem ruchu nie przepada.
- Bazowa prędkość to 4 pola/s, a zwłoka bomby 1,5 s (5 ticków logicznych po 0,3 s), ogień trwa 0,3 s
  (jeden tick logiczny, tak jak w trybie klasycznym), a mecz kończy się remisem po 180 s.
  Wszystko jest w `configs/realtime.json`.
- Stan jest deterministyczny: te same wejścia i ten sam seed dają tę samą grę.

### 8.2. Bomby

- Żywy gracz zachodzący na bombę w chwili jej postawienia może z niej zejść, ale nie może na nią wrócić.
  Silnik zapisuje wszystkich żywych graczy nachodzących bombę, nie tylko jej właściciela.
- Kopnięcie (nagroda `kick`) nadaje bombie 6 pól/s, a ślizg i odbicia korzystają z tej samej funkcji
  `travel()` co w silniku dyskretnym (tarcie 6 pól/s², restytucja ściany 0,5).
- Rzut (nagroda `throw`, klawisz E albo Shift): po pierwszym zebraniu przerzuca o 1 pole (ląduje w odległości 2 pól),
  a po drugim i kolejnych zebraniach przerzuca o 2 pola (ląduje na 3. polu od gracza). Bomba leci 0,35 s nad ścianami
  i skrzyniami, z odnowieniem 0,4 s. Jeśli docelowe pole jest zajęte, ląduje na pierwszym wolnym polu bliżej gracza.
- W trybie czasu rzeczywistego nie ma odrzutu po wybuchu ani ruchomych przeszkód.

### 8.3. Podłoża

| Podłoże | Efekt |
|---|---|
| trawa | ruch natychmiastowy, bomby ślizgają się normalnie |
| lód | gracz przyspiesza 14 pól/s², hamuje 7 pól/s², a przy zmianie kierunku aktywne hamowanie wynosi 26 pól/s²; bomby ślizgają się ok. 3 razy dłużej (tarcie ×0,3) |
| piasek | prędkość gracza ×0,7 (rozpęd 30 pól/s², hamowanie 40 pól/s², aktywne hamowanie przy zmianie kierunku 50 pól/s²), bomby ślizgają się 2 razy krócej, kopnięcie ×0,75 |

Presety: `grass`, `ice`, `sand`, `mixed` (losowe plamy lodu i piasku, symetryczne względem środka, strefy startowe
zostają trawą). Własne podłoże można namalować w edytorze mapy w menu. Nowe podłoże to jeden wpis w `TERRAINS`
(`bomberman/realtime/terrain.py`).

### 8.4. Nagrody

Zniszczona skrzynia może zostawić nagrodę (szansa `powerup_rate`, losowanie z seeda gry). Nagroda jest chroniona
przed ogniem, który ją odsłonił, a późniejszy ogień ją niszczy. Podniesienie następuje przez wejście na pole.

| Klucz | Efekt | Limit |
|---|---|---|
| `bomb_up` | +1 jednoczesna bomba | 6 |
| `fire_up` | +1 promień wybuchu | 6 |
| `speed_up` | +0,6 pola/s | 6,4 pola/s |
| `kick` | kopanie bomb | – |
| `throw` | rzut bombą (poziom 1: zasięg 2; poziom 2: zasięg 3) | 2 |

Nowa nagroda to wpis w `POWERUPS` (`bomberman/realtime/items.py`) i jej nazwa w `POWERUP_KEYS`.
Jeśli pula nagród zawiera `fire_up`, gracze zaczynają z promieniem 1; w przeciwnym razie wybrany promień startowy
jest ograniczony do 1 albo 2. W raportach eksperymentów `bomb_radius` oznacza promień efektywny, a
`configured_bomb_radius` zachowuje wartość wybraną w siatce eksperymentu.

### 8.5. Boty w czasie rzeczywistym

Boty (`planner`, `montecarlo`, `randomsafe`, `random`) nadal podejmują decyzje kratkowe. Adapter `BotDriver`
robi z silnika zachowawczy snapshot dyskretny (czas do wybuchu zaokrąglony w dół, ogień w górę z zapasem 0,2 s),
liczy decyzję w osobnym wątku i steruje ruchem do pola docelowego (`Control.stop_at`), więc nie blokuje pętli 60 Hz.
Gdy nagrody są włączone, adapter może prowadzić bota po najbliższą bezpieczną nagrodę (BFS do 8 pól), chyba że bot obsługuje nagrody samodzielnie.
Pure AI działa przez osobny sterownik. Sieć dostaje obserwację bez maski legalności i bez pól mówiących, czy BOMB/THROW są w tej chwili dozwolone. Każde z 11 wyjść może zostać wybrane; skutki nieudanego ruchu lub akcji rozstrzyga silnik, a trening uczy się z wyniku.
Gracze nie blokują sobie ruchu w realtime ani w silniku klasycznym. Mogą dzielić pole, przejść przez siebie i postawić bombę na polu zajmowanym przez gracza; przeszkodami są teren, bomby i mechaniczne przeszkody właściwe dla danego trybu. Śmierć gracza nie zostawia blokującego pola.
