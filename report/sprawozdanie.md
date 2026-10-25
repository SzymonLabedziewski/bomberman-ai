---
title: "Bomberman AI: przewidywanie zagrożeń, planowanie ścieżek i symulacje Monte Carlo"
subtitle: "Sprawozdanie z projektu: wariant podstawowy, rozszerzenie o fizykę i integracja z silnikiem Godot"
author: "[imię i nazwisko 1], [imię i nazwisko 2], [imię i nazwisko 3]"
date: "Październik 2026"
lang: pl
fontsize: 10pt
papersize: a4
geometry: margin=2cm
mainfont: DejaVu Serif
sansfont: DejaVu Sans
monofont: DejaVu Sans Mono
colorlinks: true
header-includes:
  - \usepackage{fvextra}
  - \DefineVerbatimEnvironment{Highlighting}{Verbatim}{breaklines,commandchars=\\\{\},fontsize=\footnotesize}
  - \setlength{\textfloatsep}{8pt plus 2pt minus 2pt}
---

# 1. Zadanie, cel i założenia

Tematem projektu jest Bomberman na małej siatce, w którym dwa boty grają przeciwko sobie, mając jeden rodzaj bomby.
Kluczowym problemem jest **przewidywanie, które pola i kiedy staną się niebezpieczne**: bomba wybucha z opóźnieniem,
wybuchy odpalają inne bomby, a po dodaniu fizyki bomby i gracze przesuwają się w czasie. Zgodnie z tematem:

- Bot A (**Planner**) planuje bezpieczne ścieżki z uwzględnieniem czasu wybuchów;
- Bot B (**MonteCarlo**) wybiera akcje na podstawie krótkich symulacji dalszej gry;
- porównujemy je ze sobą i z botami bazowymi (**Random**, **RandomSafe**) według odsetka zwycięstw,
  liczby ruchów samobójczych i skuteczności ucieczki z zagrożonego obszaru.

Zrealizowaliśmy też dwa rozszerzenia: **fizykę** (kopanie i ślizg bomb z tarciem, zderzenia z restytucją
i zachowaniem pędu, odrzut po wybuchu, ruchome przeszkody), którą oba boty muszą przewidywać, oraz **integrację
z silnikiem Godot 4** (gra na żywo, także człowiek kontra bot, nakładki pokazujące przewidywania AI, powtórki,
ekran wyników i turniej na żywo).

Założenia projektowe:

1. **Jedno źródło prawdy.** Zasady i fizyka są w jednej deterministycznej funkcji `step(state, actions, cfg)`
   w Pythonie. Tej samej funkcji używają gra, predykcja zagrożeń, symulacje Bota B i eksperymenty,
   więc fizyka automatycznie trafia do przewidywań AI, a Godot nie może „rozjechać się” z modelem.
2. **Powtarzalność.** Każda losowość pochodzi z `random.Random(seed)`, seedy eksperymentów są zapisane
   w `configs/experiments/`, a cały zestaw wyników tworzy jedno polecenie `python -m bomberman reproduce`.
3. **Prostota.** Rdzeń korzysta tylko z biblioteki standardowej Pythona 3.12; zależności (`websockets`, `pandas`,
   `matplotlib`, `pytest`) mają przypięte wersje. Godot w wersji Standard to jeden plik wykonywalny.

Zasady gry (dokładny opis w `docs/zasady.md`): plansza 9×9 ze ścianami na brzegu, filarami na polach o parzystych
współrzędnych i skrzyniami losowanymi symetrycznie (40%). Gracze startują w przeciwległych narożnikach i w każdym
ticku jednocześnie wybierają jedną z akcji `STAY, UP, DOWN, LEFT, RIGHT, BOMB`. Każdy ma jedną bombę naraz;
zapalnik trwa 5 ticków, wybuch ma kształt krzyża o promieniu 2, niszczy pierwszą skrzynię na linii i odpala
trafione bomby. Gdy ginie jeden gracz, wygrywa drugi; śmierć obu w tym samym ticku albo 200 ticków to remis.

# 2. Model fizyczny

Ciała dynamiczne to bomby (masa 1) i ślizgający się gracze (masa 2); ruchome przeszkody mają zadany ruch
(nieskończona masa). Pozycje i prędkości są ciągłe (jednostka: pole, tick), a ruch odbywa się wzdłuż jednej osi,
bo korytarze mają szerokość jednego pola. Bomba wybucha tam, gdzie akurat leży, więc **strefa zagrożenia
przesuwa się w czasie**, co jest głównym utrudnieniem dla AI.

**Kopnięcie.** Gracz wchodzący na pole z nieruchomą bombą nadaje jej prędkość $v_k = 1{,}5$ w kierunku ruchu.

**Tarcie** to stałe opóźnienie $\mu = 0{,}15$. W czasie $\Delta t$ przy prędkości $v$ ciało przebywa
$$ s = v\,\Delta t - \tfrac{1}{2}\mu\,\Delta t^2,\quad v' = v - \mu\,\Delta t \qquad\text{albo}\qquad
s = \frac{v^2}{2\mu},\ v' = 0 \ \text{ gdy } v \le \mu\,\Delta t. $$
Wzory są dokładne, więc droga hamowania $v_0^2/(2\mu)$ (dla kopnięcia 7,5 pola) nie zależy od podziału na ticki.

**Zderzenia** są rozwiązywane w dokładnym czasie kontaktu $t_c = (v - \sqrt{v^2 - 2\mu d})/\mu$,
po czym pozostała część ticku jest symulowana dalej (najwyżej 4 zderzenia na tick):

- ściana lub skrzynia: $v' = -e_w v$ ($e_w = 0{,}5$ dla bomb, $0$ dla graczy);
- dwa ciała dynamiczne (pęd zachowany zawsze, energia przy $e = 1$):
  $$ v_1' = \frac{m_1 v_1 + m_2 v_2 - m_2 e (v_1 - v_2)}{m_1 + m_2},\qquad
     v_2' = \frac{m_1 v_1 + m_2 v_2 + m_1 e (v_1 - v_2)}{m_1 + m_2}; $$
- ruchoma przeszkoda o prędkości $u$: $v' = (1+e)u - e v$; stojący gracz zatrzymuje bombę („kotwica”).

**Odrzut.** Ciała na liniach wybuchu tuż poza zasięgiem ognia ($R < d \le R_k = 4$) dostają impuls
$J = J_0 (1 - d/(R_k+1))$, $J_0 = 4$, czyli $\Delta v = J/m$: bomby lecą dwa razy szybciej niż gracze.
Ściany, skrzynie i przeszkody zasłaniają przed falą. Gracz w ślizgu jest ogłuszony, więc może zostać wepchnięty
w ogień innej bomby.

**Ruchome przeszkody** jadą z prędkością 0,5 pola/tick po dwóch oczyszczonych wierszach, zawracają przed ścianą,
skrzynią, graczem i drugą przeszkodą, blokują ruch i ogień oraz popychają bomby.

Rdzeń integratora (fragment `engine/physics.py`): ciało porusza się do najbliższego kontaktu, rozwiązuje zderzenie
i kontynuuje ruch w pozostałym czasie ticku.

```python
def _advance(state, body, cfg, events):
    mu, t_left, hits = cfg.physics.friction, 1.0, 0
    while t_left > EPS and (body.vx or body.vy):
        axis = 0 if body.vx else 1
        v = _along(body, axis); s = 1 if v > 0 else -1; speed = abs(v)
        dist, end_speed = travel(speed, t_left, mu)       # droga bez przeszkód
        contact, hit = _scan(state, body, axis, s, dist)  # pierwszy kontakt na drodze
        if hit is None or contact >= dist - EPS:
            _shift(body, axis, s * dist); _set_axis(body, axis, s * end_speed)
            return
        tc = time_to(max(contact, 0.0), speed, mu)        # dokładny czas kontaktu
        _shift(body, axis, s * contact)
        t_left -= tc
        if not _collide(state, body, axis, s * max(0.0, speed - mu * tc), hit, cfg, events):
            ...                                           # ciała się nie zbliżają
        hits += 1
        if hits >= MAX_HITS:
            return
```

**Testy poprawności** (`tests/test_physics.py`, łącznie z resztą 91 testów `pytest`) sprawdzają m.in.:
drogę hamowania zgodną ze wzorem niezależnie od podziału czasu, zachowanie pędu i energii przy zderzeniu
gracza z bombą, „kołyskę Newtona” (przy równych masach ciała wymieniają się prędkościami), odbicie od ściany
w dokładnym czasie kontaktu, zależność odrzutu od masy i odległości oraz zasłanianie przez skrzynie, popychanie
bomb przez przeszkody, zgodność przewidywanego ślizgu z silnikiem, a także w 12 losowych grach z pełną fizyką
niezmienniki (nic nie przenika przez ściany, ciała nie nachodzą na siebie) i determinizm.

# 3. Metody sztucznej inteligencji

## 3.1. Predykcja zagrożeń

Funkcja `predict(state, H, cfg)` przewija kopię stanu o $H = 10$ ticków (zapalnik + czas ognia + 4) tą samą
funkcją `step()`, zakładając „pasywną przyszłość”: gracze stoją i nie kładą nowych bomb. Wynikiem jest oś czasu:
dla każdego ticku zbiór pól w ogniu, pól zajętych (bomby, przeszkody), pozycje graczy i pola objęte odrzutem
z kierunkiem i impulsem. Reakcje łańcuchowe, ślizg, odbicia i przeszkody trafiają do predykcji **bez osobnego kodu**.

Pasywna przyszłość bywa zbyt optymistyczna, dlatego dodaliśmy trzy poprawki, każdą wymuszoną przez przegrane
gry obserwowane w powtórkach:

- bot planujący własny ruch usuwa siebie z symulacji (`absent=me`), bo stojąc w miejscu „zatrzymałby” lecącą
  bombę albo zawrócił przeszkodę, a przecież będzie uciekał;
- przy ruchomych przeszkodach ogień liczymy tak, jakby przeszkody nie osłaniały (osłona jest niepewna,
  bo przeszkoda może zawrócić);
- `with_kick_threats` dokłada ogień bomb, które przeciwnik **zdąży kopnąć**: dla każdej nieruchomej bomby
  i każdego pola, z którego da się ją kopnąć, symuluje kopnięcie w najwcześniejszym ticku, w którym przeciwnik
  może tam dojść (BFS po planszy), i sumuje ogień ze wszystkich scenariuszy (predykcja pesymistyczna).

## 3.2. Ucieczka: BFS w grafie czasoprzestrzennym

`escape_path` szuka najkrótszej (w tickach) drogi do pola, w którym do końca horyzontu nie grozi już ogień
ani odrzut. Węzłami są pary (pole, tick), krawędziami ruch w 4 kierunkach albo czekanie. Wejście w strefę odrzutu
oznacza wymuszony ślizg: zamiast jednego kroku dokładamy pola, które gracz przejedzie (`slide_cells`), i odrzucamy
taki ruch, jeśli ślizg kończy się w ogniu.

```python
while queue:
    c, t = queue.popleft()
    cur, nxt, fire = timeline[t], timeline[t + 1], flames_at[t + 1]
    for n in (c, c - w, c + w, c - 1, c + 1):          # czekanie albo ruch
        if n != c and (cur.grid[n] != EMPTY or n in cur.occupied or n == cur.players[other]):
            continue
        if n in fire:                                   # pole płonie w chwili t+1
            continue
        segment, node = [n], (n, t + 1)
        if knock_cfg and n in nxt.knocks:               # odrzut: wymuszony ślizg
            slide = physics.slide_cells(n, nxt.knocks[n], knock_cfg, nxt, w)
            ...                                         # odrzuć, jeśli ślizg kończy się w ogniu
        if node in parent:
            continue
        parent[node] = ((c, t), segment)
        if node[1] >= last or node[1] >= last_danger.get(node[0], 0):
            return _reconstruct(parent, node, src)      # pole już bezpieczne do końca
        queue.append(node)
```

Graf ma najwyżej $40 \cdot 11$ węzłów (pola poza ścianami i filarami × ticki), więc BFS jest bardzo tani, a ponieważ jest
**zupełny** w tym grafie, znajduje ucieczkę zawsze, gdy istnieje w modelu pasywnej przyszłości, i jest to
ucieczka najkrótsza. Ta sama funkcja służy metrykom (ruch samobójczy, epizody ucieczki). Wariant `static`
(do eksperymentu E3) traktuje każde pole, które kiedykolwiek zapłonie, jako groźne przez cały horyzont,
czyli usuwa z planowania wymiar czasu.

## 3.3. Bot A: Planner

W każdym ticku Planner:

1. Liczy predykcję (z poprawkami z p. 3.1). Jeśli jego pole będzie w ogniu, idzie ścieżką ucieczki;
   najpierw szuka takiej, która omija pola sporne (przeciwnik może tam stanąć wcześniej), potem dowolnej.
   Gdy ucieczki nie ma, wybiera drogę, na której przeżyje najdłużej.
2. Ocenia ataki: położenie bomby i (z fizyką) kopnięcia sąsiednich bomb. Dla każdego kandydata symuluje
   stan po akcji i dopuszcza atak tylko wtedy, gdy sam ma pewną ucieczkę, także gdy przeciwnik w tym samym
   ticku położy bombę albo kopnie bombę, do której zdąży dojść. Ocena: pułapka (przeciwnik zagrożony i bez
   ucieczki) 100 pkt, zagrożenie przeciwnika $10 + 20\,(1 - |A|/20)$ pkt, gdzie $|A|$ to liczba bezpiecznych pól,
   do których przeciwnik zdąży dojść, a na końcu liczba niszczonych skrzyń.
3. W pozostałych przypadkach podchodzi do pól, z których bomba dosięgnie przeciwnika (albo do skrzyń),
   wybierając tylko ruchy, po których nadal istnieje ucieczka, także po kontrbombie przeciwnika.

Flagi `prediction="static"` i `prediction="nophysics"` (predykcja liczona bez fizyki, choć gra ją ma)
tworzą warianty do porównań w E3 i E5.

## 3.4. Bot B: Monte Carlo

Dla każdej dozwolonej akcji bot rozgrywa $K$ symulacji o głębokości $D$ ticków (domyślnie $K = 30$, $D = 8$).
W pierwszym ticku wykonuje badaną akcję, potem obaj gracze grają szybką losową polityką (unikają pól bomb
bliskich wybuchu, bombę kładą z prawdopodobieństwem 0,1). Wynik: $+1$ za śmierć przeciwnika, $-1$ za własną,
$0$ gdy giną obaj, a gdy gra trwa: mała ocena heurystyczna (zagrożenie, ruchliwość, odległość). Wszystkie akcje
są oceniane na tych samych ziarnach losowych (*common random numbers*), co zmniejsza wariancję porównań.

```python
seeds = [self.rng.getrandbits(32) for _ in range(self.rollouts)]
for a in legal:
    values[a] = sum(self._rollout(state, me, a, random.Random(s)) for s in seeds) / self.rollouts
best = max(values.values())
action = self.rng.choice([a for a in legal if values[a] >= best - 1e-9])

def _rollout(self, state, me, first, rng):
    sim = state.clone()
    actions = [Action.STAY, Action.STAY]
    actions[me], actions[1 - me] = first, self._policy(sim, 1 - me, rng, _hot_cells(sim, cfg))
    step(sim, actions, cfg, record=False)                # ta sama funkcja co w grze
    for _ in range(self.depth - 1):
        if sim.done: break
        hot = _hot_cells(sim, cfg)
        actions = [self._policy(sim, 0, rng, hot), self._policy(sim, 1, rng, hot)]
        step(sim, actions, cfg, record=False)
    return self._evaluate(sim, me)
```

Monte Carlo nie wymaga ręcznie pisanych reguł ucieczki ani modelu przeciwnika: niepewność co do ruchów
przeciwnika jest uśredniana w symulacjach, a fizyka działa w nich automatycznie, bo symulacje używają `step()`.
Ceną jest koszt: $6 \cdot K \cdot D$ wywołań `step()` na decyzję.

## 3.5. Boty bazowe

**Random** wybiera losową dozwoloną akcję. **RandomSafe** losuje spośród akcji, po których nie stanie
w ogniu w następnym ticku (patrzy jeden tick do przodu).

# 4. Architektura i integracja z silnikiem Godot

![Architektura: Python liczy całą logikę, Godot wyświetla stan i przesyła wejście gracza.](rysunki/architektura.png){width=70%}

Pakiet `bomberman` składa się z modułów `engine/` (stan, plansza z seeda, `step()`, fizyka, zapis JSON,
podgląd ASCII), `ai/` (predykcja i BFS, boty), `experiments/` (zadania, równoległe uruchamianie
przez `multiprocessing`, metryki, scenariusze, analiza) oraz `server.py`. Serwer (asyncio + `websockets`,
`127.0.0.1:8765`) prowadzi grę na żywo z regulowaną liczbą ticków na sekundę i kolejką wejścia gracza, wysyła
co tick stan w JSON (plansza, gracze, bomby z prędkościami, ogień, zdarzenia fizyki oraz dane dla nakładek AI),
udostępnia `summary.json` i uruchamia turnieje z raportowaniem postępu.

Godot (GDScript) nie liczy żadnej logiki gry, tylko ją pokazuje i pozwala nią sterować:

- menu z wyborem graczy (człowiek albo dowolny bot), ziarna, prędkości i każdego elementu fizyki osobno;
- scena gry: płynna animacja ruchu, ślizgu i odrzutu (interpolacja ciągłych pozycji), smugi za lecącymi
  bombami, cząsteczki przy wybuchach, kopnięciach i zderzeniach, pauza, praca krok po kroku i zmiana prędkości;
- nakładki AI: mapa „za ile ticków to pole zapłonie” oraz zaplanowane ścieżki Plannera; panel z trybem
  każdego bota (ucieczka, atak, podchodzenie) i ocenami akcji Monte Carlo;
- odtwarzanie powtórek (także do tyłu) bez serwera;
- ekran wyników z wykresami z `summary.json` (słupki z przedziałami ufności) i turniejem na żywo.

![Powtórka w Godocie (Planner kontra Monte Carlo, fizyka włączona, tick 34). Monte Carlo (B) właśnie kopnął bombę, która ślizga się w górę (smuga); liczby na polach to ticki do ognia, a linia to zaplanowana ucieczka Plannera (A). Panel pokazuje tryby botów i oceny akcji Monte Carlo.](rysunki/godot_gra.png){width=72%}

# 5. Eksperymenty i metryki

Metryki (moduł `experiments/metrics.py`):

- **odsetek zwycięstw, remisów i porażek** z 95% przedziałem ufności Wilsona; w połowie gier boty zamieniają się
  narożnikami (plansze są symetryczne, więc żaden narożnik nie jest uprzywilejowany);
- **ruch samobójczy**: akcja, po której `escape_path` nie znajduje ucieczki, choć przed nią ucieczka istniała
  (sprawdzane kontrfaktycznie przy stojącym przeciwniku); podajemy liczbę na 100 ticków oraz odsetek gier
  zakończonych śmiercią od własnej bomby;
- **skuteczność ucieczki**: epizod zaczyna się, gdy pole gracza wejdzie w przewidywaną strefę wybuchu, a kończy,
  gdy z niej wyjdzie (sukces) albo gracz zginie; liczymy osobno epizody, z których dało się uciec, oraz średni
  czas dojścia do bezpiecznego pola;
- dodatkowo: czas decyzji w ms, liczba kopnięć i odsetek śmierci z udziałem fizyki (odrzut, ślizg bomby).

Eksperymenty (stałe seedy, gry rozgrywane równolegle na 4 procesach):

| | Opis | Liczba gier |
|:--|:--------------------------------------------------|:----------------|
| E1 | każdy z każdym (Random, RandomSafe, Planner, MonteCarlo $K{=}30, D{=}8$), bez fizyki | 200 na parę (100 dla Planner–MC) |
| E2 | jak E1, z pełną fizyką | jak E1 |
| E3 | Planner: predykcja pełna, bez czasu, bez fizyki; przeciw MC, z fizyką | 40 na wariant |
| E4 | MC dla $K \in \{10, 30, 100\}$, $D \in \{4, 8, 12\}$ przeciw Plannerowi, bez fizyki | 20 na ustawienie |
| E5 | 500 sytuacji zagrożenia (1–3 bomby; z fizyką także bomba w ślizgu), każdy bot | 500 × 2 warianty |

W E5 bot stoi w zasięgu bomb z losowymi zapalnikami, przeciwnik nic nie robi, a nowe bomby są zablokowane, więc
mierzymy samą ucieczkę. Sytuację uznajemy za możliwą do ucieczki, jeśli `escape_path` znajduje drogę na pełnym
modelu (sytuacje bez wyjścia są losowo przerzedzane, żeby obie grupy miały podobną liczebność).

Wszystkie wyniki odtwarza polecenie `python -m bomberman reproduce` (25 minut na 4 wątkach procesora
Intel Core i7-6600U). Czasy decyzji zmierzono przy 4 równoległych procesach, więc w pojedynczej grze są niższe.

# 6. Wyniki i ich interpretacja

## 6.1. Turnieje bez fizyki i z fizyką (E1, E2)

![Odsetek zwycięstw każdego bota we wszystkich jego grach (95% CI Wilsona).](../results/plots/E1_E2_winrate.png){width=58%}

Metryki botów we wszystkich grach; w każdej komórce wartość bez fizyki (E1) / z fizyką (E2):

| Bot | Wygrane | Samobójcze na 100 t. | Udane ucieczki | Decyzja [ms] | Kopnięcia na grę |
|:--|:--|:--|:--|:--|:--|
| Random | 11,7% / 11,2% | 7,26 / 6,97 | 52,2% / 49,9% | 0,01 / 0,02 | – / 0,91 |
| RandomSafe | 19,5% / 21,0% | 4,06 / 4,25 | 70,9% / 68,3% | 0,09 / 0,24 | – / 1,34 |
| Planner | 84,6% / 80,0% | 0,00 / 0,11 | 100% / 98,8% | 0,43 / 1,90 | – / 0,19 |
| MonteCarlo | 80,0% / 88,0% | 0,04 / 0,23 | 99,9% / 99,2% | 32,2 / 76,0 | – / 1,82 |

Bezpośrednie pojedynki Planner kontra MonteCarlo (100 gier, z perspektywy Plannera):
bez fizyki **23% wygranych, 77% remisów, 0% porażek**; z fizyką **9% wygranych, 50% remisów, 41% porażek**.

Interpretacja:

- Oba boty AI wygrywają z botami bazowymi prawie zawsze (100% bez fizyki, co najmniej 97% z fizyką).
  RandomSafe, który patrzy tylko jeden tick do przodu, wykonuje o połowę mniej ruchów samobójczych niż Random
  (4,1 wobec 7,3 na 100 ticków), ale nadal w 79% gier ginie od własnej bomby, bo zagrożenie
  trzeba przewidywać na kilka ticków.
- **Bez fizyki Planner nie przegrał z Monte Carlo ani razu**, nie wykonał żadnego ruchu samobójczego i uciekł
  ze 100% sytuacji, z których dało się uciec. Wynika to z zupełności BFS: bez fizyki predykcja jest dokładna
  dla istniejących bomb, a nowe bomby przeciwnika obsługuje sprawdzenie kontrbomby. Dużo remisów oznacza,
  że oba boty są bezpieczne i gra kończy się limitem 200 ticków.
- **Z fizyką przewaga przechodzi na Monte Carlo** (88% wobec 80% wygranych ogółem, 41% wobec 9% w pojedynkach).
  Monte Carlo kopie bomby prawie 10 razy częściej (1,82 wobec 0,19 na grę): kopnięcia, odbicia i odrzut pojawiają
  się w jego symulacjach automatycznie, a Planner ocenia tylko kopnięcia sąsiednich bomb i broni się
  pesymistyczną predykcją, co czyni go bardziej pasywnym.
- Fizyka realnie zmienia grę: w E2 od 55% do 73% śmierci każdego bota miało związek z fizyką (odrzut albo
  przesunięta bomba). Koszt decyzji rośnie: Plannera z 0,4 do 1,9 ms (scenariusze kopnięć), Monte Carlo
  z 32 do 76 ms, czyli 40 razy więcej niż Planner.

## 6.2. Znaczenie predykcji (E3)

![E3: Planner z pełną predykcją, bez uwzględniania czasu i z predykcją bez fizyki przeciw Monte Carlo (40 gier na wariant, gra z fizyką).](../results/plots/E3_variants.png){width=50%}

Pełna predykcja daje najmniej porażek (40%, CI 26–55%), predykcja bez czasu 67,5% (CI 52–80%),
a predykcja bez fizyki 82,5% (CI 68–91%). Przedziały dla wariantu pełnego i wariantu bez fizyki są rozłączne.
Planner, który nie przewiduje fizyki, w 57,5% gier ginie od **własnej** bomby: nie przewiduje, że bomba
zostanie kopnięta, odbije się albo odleci po odrzucie, więc ucieka w pole, w które bomba właśnie wjeżdża.
Wariant bez czasu traktuje całe przyszłe krzyże wybuchów jako groźne od razu, więc często nie widzi
bezpiecznej drogi przez pola, które zapłoną dopiero później, i czeka w miejscu (90,8% udanych ucieczek
wobec 98,8%). Obie składowe predykcji, czas i fizyka, są więc potrzebne.

## 6.3. Liczba symulacji i głębokość Monte Carlo (E4)

![E4: porażki Monte Carlo z Plannerem, ruchy samobójcze i czas decyzji w zależności od K i D (20 gier na ustawienie, bez fizyki).](../results/plots/E4_grid.png){width=100%}

- Czas decyzji rośnie liniowo z $K \cdot D$: od 8,5 ms ($K{=}10, D{=}4$) do 182 ms ($K{=}100, D{=}12$),
  a najdłuższa pojedyncza decyzja trwała 682 ms.
- Najsłabsza jest głębokość $D = 4$ (dla $K \ge 30$ od 35% do 45% porażek), bo jest krótsza niż zapalnik
  (5 ticków): symulacja nie widzi skutków bomby położonej w bieżącym ticku. Dla $D \ge 8$ porażek jest
  10–20%, a zwiększanie $K$ powyżej 30 nie daje mierzalnej poprawy, tylko 3 razy dłuższy czas.
- Żadne ustawienie nie wygrywa z Plannerem w więcej niż 5% gier. Domyślne $K = 30$, $D = 8$ (40 ms)
  jest rozsądnym kompromisem. Przy 20 grach na ustawienie przedziały ufności mają szerokość około
  ±15–20 punktów procentowych, więc różnice między ustawieniami z $D \ge 8$ nie są istotne.

## 6.4. Skuteczność ucieczki (E5)

![E5: odsetek przeżytych sytuacji zagrożenia, z których dało się uciec (500 sytuacji na wariant).](../results/plots/E5_escapable.png){width=75%}

- **Bez fizyki** Planner ucieka ze 100% sytuacji, z których dało się uciec (319 z 500), i robi to najszybciej
  (średnio 1,74 ticku do bezpiecznego pola; Monte Carlo 99,7% i 1,95 ticku). Zgodnie z oczekiwaniami Planner
  z predykcją bez fizyki ma tu identyczne wyniki. Wariant bez czasu (34,8%) jest gorszy nawet od bota Random
  (45,5%), bo zabrania sobie przejścia przez pola, które zapłoną dopiero po jego przejściu.
- **Z fizyką** (ślizgająca się bomba w każdej sytuacji) Monte Carlo przeżywa 86,0% sytuacji możliwych do
  ucieczki, Planner 76,2%, a Planner bez predykcji fizyki 72,3%. Pesymistyczne przybliżenia Plannera
  (`absent=me`, przeszkody bez osłony) czasem odrzucają drogi, które w rzeczywistości są bezpieczne,
  a Monte Carlo symuluje dokładny model.
- Monte Carlo przeżył też 28 z 71 sytuacji uznanych za „bez wyjścia”. Kryterium „da się uciec” liczymy na
  pasywnej przyszłości, a z fizyką gracz może zmienić przyszłość, np. zablokować ślizgającą się bombę
  własnym ciałem. Przy fizyce podział na sytuacje z wyjściem i bez wyjścia jest więc tylko przybliżeniem.

# 7. Wnioski, ograniczenia i kierunki rozwoju

**Wnioski.**

1. W grze bez fizyki planowanie w grafie czasoprzestrzennym jest praktycznie optymalne przy znikomym koszcie:
   Planner w 0,4 ms na decyzję nie wykonał żadnego ruchu samobójczego, uciekł z każdej sytuacji, z której dało
   się uciec, i nie przegrał z Monte Carlo, który potrzebuje 75 razy więcej czasu.
2. Z fizyką przewagę zyskuje Monte Carlo. Symulacje tą samą funkcją `step()` obejmują kopnięcia, odbicia
   i odrzut bez dodatkowego kodu, podczas gdy Planner wymagał kilku ręcznie projektowanych poprawek predykcji
   (każdą wymusiły przegrane gry), które są tylko przybliżeniami.
3. Przewidywanie zagrożeń w czasie jest kluczowe: usunięcie z predykcji czasu albo fizyki zwiększa liczbę
   porażek Plannera z 40% do 67,5% i 82,5% (E3) i wyraźnie obniża skuteczność ucieczki (E5).
4. Decyzja architektoniczna „Python jako jedyne źródło prawdy” się sprawdziła: ta sama deterministyczna
   symulacja służy grze, predykcji, Monte Carlo, metrykom i wizualizacji w Godocie, więc stany nigdy się
   nie rozjechały, a każdą przegraną grę można było odtworzyć klatka po klatce i zdiagnozować.

**Ograniczenia.**

- Planner zakłada „pasywną przyszłość”: nowe bomby przeciwnika przewiduje tylko w bieżącym ticku
  (sprawdzenie kontrbomby), a kopnięcia przeciwnika pesymistycznie, co czyni go ostrożnym i pasywnym.
- Polityka symulacji Monte Carlo jest losowa, więc słabo modeluje dobrego przeciwnika; koszt symulacji
  w Pythonie ogranicza $K$ i $D$.
- Dużo remisów (limit 200 ticków) zmniejsza rozdzielczość porównań; w E3 i E4 próby są małe (40 i 20 gier).
- Przy fizyce kryterium „da się uciec” jest przybliżeniem (p. 6.4); czasy decyzji zależą od obciążenia komputera.

**Kierunki rozwoju.** MCTS/UCT zamiast płaskiego Monte Carlo; hybryda (Planner jako filtr bezpieczeństwa albo
polityka symulacji dla Monte Carlo); uczenie ze wzmocnieniem na tym samym symulatorze; modelowanie bomb
przeciwnika w predykcji; power-upy i większe plansze; przyspieszenie symulacji (PyPy, wektoryzacja).
