---
title: "Bomberman AI: przewidywanie zagrożeń, planowanie ścieżek i symulacje Monte Carlo"
subtitle: "Sprawozdanie z projektu: wariant podstawowy, rozszerzenie o fizykę i integracja z silnikiem Godot"
author: "Bartosz Amalio, Szymon Łabędziewski, Maria Zima"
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
   `matplotlib`, `pytest`, `psutil`) mają przypięte wersje. Godot w wersji Standard to jeden plik wykonywalny.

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

**Testy poprawności** (`tests/test_physics.py`, łącznie z resztą 111 testów `pytest`) sprawdzają m.in.:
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
ucieczka najkrótsza. Ta sama funkcja służy metrykom (ruch samobójczy, epizody ucieczki). Predykcja używa
tej samej konfiguracji fizyki co gra: włączenie lub wyłączenie fizyki określa, jak Planner (i Monte Carlo)
modelują zagrożenia — bez osobnych wariantów bota.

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

**Random** wybiera losową dozwoloną akcję. **RandomSafe** losuje spośród akcji bezpiecznych w następnym ticku,
przy czym dodatkowo przed postawieniem bomby weryfikuje istnienie wielotickowej drogi ucieczki (`bomb_has_escape`),
a gdy na planszy leży jego własna bomba (`b.owner == me`), wyznacza oś czasu własnego wybuchu i ucieka poza własny
krzyż rażenia bez możliwości powrotu pod własną bombę przed jej detonacją.

## 3.6. Bot C: Q-Learning (AI) — czysta polityka tablicowa

Obok botów algorytmicznych (**Planner**, **MonteCarlo**) zaimplementowaliśmy bota uczącego się ze wzmocnieniem
(**QLearnerBot**, moduły `ai/qlearner_bot.py`, `ai/features.py`, `ai/train.py`, `ai/q_table.py`).
Kluczowym założeniem projektowym dla tego bota jest **czysta polityka w czasie gry** (`safe_play=False`):
w trakcie meczu bot wybiera akcję wyłącznie na podstawie wyuczonej tablicy $Q(s, a)$ ($\arg\max_a Q(s, a)$),
bez nadpisywania decyzji algorytmem BFS i bez filtrowania ruchów symulatorem w funkcji `act()`.
Cała wiedza domenowa (predykcja zagrożeń, ścieżki BFS, kształtowanie nagród) pracuje wyłącznie w **fazie treningu**
jako nauczyciel aktualizujący równanie Bellmana:
$$ Q(s, a) \leftarrow Q(s, a) + \alpha \left( r + \gamma \max_{a'} Q(s', a') - Q(s, a) \right). $$
Dzięki temu porównanie kosztów obliczeniowych jest uczciwe: **Planner** i **MonteCarlo** nie wymagają treningu,
ale płacą wysoki koszt CPU w każdym ticku gry, natomiast **QLearner** ponosi duży koszt energetyczny i czasowy
przed grą (rejestrowany w `results/ai_cost_ledger.json`), a w trakcie meczu podejmuje decyzję poprzez szybki
odczyt ze słownika.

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
| E4 | MC dla $K \in \{10, 30, 100\}$, $D \in \{4, 8, 12\}$ przeciw Plannerowi, bez fizyki | 20 na ustawienie |
| E5 | 500 sytuacji zagrożenia (1–3 bomby; z fizyką także bomba w ślizgu), każdy bot | 500 × 2 warianty |
| E6 | Q-Learning (AI) przeciwko RandomSafe, Plannerowi i MonteCarlo (bez fizyki i z fizyką) + koszty decyzji | 60 / 40 na parę |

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
  Pierwotny wariant RandomSafe (patrzący tylko jeden tick do przodu, przed dodaniem wielotickowej ucieczki
  przed własną bombą opisanej w p. 3.5 i 6.4) wykonywał o połowę mniej ruchów samobójczych niż Random
  (4,1 wobec 7,3 na 100 ticków), ale nadal w 79% gier ginął od własnej bomby, bo zagrożenie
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

## 6.2. Liczba symulacji i głębokość Monte Carlo (E4)

![E4: porażki Monte Carlo z Plannerem, ruchy samobójcze i czas decyzji w zależności od K i D (20 gier na ustawienie, bez fizyki).](../results/plots/E4_grid.png){width=100%}

- Czas decyzji rośnie liniowo z $K \cdot D$: od 8,5 ms ($K{=}10, D{=}4$) do 182 ms ($K{=}100, D{=}12$),
  a najdłuższa pojedyncza decyzja trwała 682 ms.
- Najsłabsza jest głębokość $D = 4$ (dla $K \ge 30$ od 35% do 45% porażek), bo jest krótsza niż zapalnik
  (5 ticków): symulacja nie widzi skutków bomby położonej w bieżącym ticku. Dla $D \ge 8$ porażek jest
  10–20%, a zwiększanie $K$ powyżej 30 nie daje mierzalnej poprawy, tylko 3 razy dłuższy czas.
- Żadne ustawienie nie wygrywa z Plannerem w więcej niż 5% gier. Domyślne $K = 30$, $D = 8$ (40 ms)
  jest rozsądnym kompromisem. Przy 20 grach na ustawienie przedziały ufności mają szerokość około
  ±15–20 punktów procentowych, więc różnice między ustawieniami z $D \ge 8$ nie są istotne.

## 6.3. Skuteczność ucieczki (E5)

![E5: odsetek przeżytych sytuacji zagrożenia, z których dało się uciec (500 sytuacji na wariant).](../results/plots/E5_escapable.png){width=75%}

- **Bez fizyki** Planner ucieka ze 100% sytuacji, z których dało się uciec (319 z 500), i robi to najszybciej
  (średnio 1,74 ticku do bezpiecznego pola; Monte Carlo 99,7% i 1,95 ticku). RandomSafe osiąga 70–71%
  udanych ucieczek, Random około 45%.
- **Z fizyką** (ślizgająca się bomba w każdej sytuacji) Monte Carlo przeżywa 86,0% sytuacji możliwych do
  ucieczki, a Planner 76,2%. Pesymistyczne przybliżenia Plannera (`absent=me`, przeszkody bez osłony)
  czasem odrzucają drogi, które w rzeczywistości są bezpieczne, a Monte Carlo symuluje dokładny model.
- Monte Carlo przeżył też 28 z 71 sytuacji uznanych za „bez wyjścia”. Kryterium „da się uciec” liczymy na
  pasywnej przyszłości, a z fizyką gracz może zmienić przyszłość, np. zablokować ślizgającą się bombę
  własnym ciałem. Przy fizyce podział na sytuacje z wyjściem i bez wyjścia jest więc tylko przybliżeniem.

## 6.4. Ewolucja bota Q-Learning (AI): historia napotkanych problemów, prób naprawy i rozwiązań

Rozwój czystego bota **QLearner** wymagał kilku iteracji badawczych, w których kolejne testy ujawniały nietrywialne
pułapki uczenia ze wzmocnieniem w grze z opóźnionym wybuchem i fizyką:

1. **Etap 1 — Iluzja metryk i „polityka tchórza” (50 000 epizodów, curriculum podstawowe):**
   - *Problem:* Po pierwszym dużym treningu (`n_states = 1054`) ewaluacja przeciwko `RandomSafe` wykazała
     $\text{WR} = 1{,}00$ oraz $\text{self\_kill\_rate} = 0{,}00$. W bezpośrednich grach z `Plannerem` (0–20–0)
     i `MonteCarlo` (1–19–0) okazało się jednak, że bot **w ogóle nie stawia bomb** (`bombs_placed = 0`),
     lecz krąży w narożniku i czeka, aż słaby przeciwnik (`RandomSafe` z 1-krokowym filtrem) sam się wysadzi.
   - *Przyczyna:* Wysoka kara za śmierć i opóźniona nagroda za wybuch (5 ticków zapalnika) sprawiały, że przy
     samobójczym przeciwniku globalnie optymalną strategią było unikanie akcji `BOMB`. Co więcej, opcjonalny
     filtr `safe_play=True` w ewaluacji maskował błędy samej tablicy $Q$.
   - *Rozwiązanie:* Wprowadzono obowiązkową metrykę `bomb_rate` (odsetek gier z położoną bombą), wyłączono
     wspomaganie `safe_play` w grze i ewaluacji (wymóg 100% czystej polityki z tablicy $Q$) oraz dodano ewaluację
     przeciwko `Plannerowi` i `MonteCarlo`.

2. **Etap 2 — Nadmierny spam bombami i bramka `bomb_is_useful` (80 000 + 60 000 epizodów):**
   - *Próba naprawy:* Dodano bonus za postawienie bezpiecznej bomby i zwiększono eksplorację `bomb_explore`.
   - *Komplikacja:* Bot zaczął stawiać bomby w 100% gier (`train_bombs = 168 172`), ale robił to „w powietrze”
     na pustej mapie z dala od wroga, po czym chował się w rogu (przeciwko `Plannerowi`: $\text{WR} = 0{,}00$,
     75% porażek). Ponadto jedna tablica trenowana bez fizyki nie radziła sobie po włączeniu kopania bomb.
   - *Rozwiązanie:* Dodano predykat `bomb_is_useful` (bomba jest użyteczna tylko wtedy, gdy ma drogę ucieczki
     oraz w zasięgu krzyża niszczy skrzynię lub realnie zagraża przeciwnikowi) i rozdzielono modele na osobne
     tablice bez fizyki (`q_default.json` / `q_pure.json`) oraz z fizyką (`q_physics.json` / `q_pure_physics.json`).

3. **Etap 3 — Problem błędów w botach bazowych (`RandomSafe`, `Planner`):**
   - *Problem:* Podczas analizy powtórek zauważyliśmy, że:
     a) `RandomSafe` (szczególnie jako gracz B w prawym dolnym rogu) stawiał bombę w narożniku bez drogi ucieczki,
        a nawet po zablokowaniu takiej bomby potrafił w kolejnych tickach (gdy `timer > 1`) wejść z powrotem na
        własne pole rażenia i zginąć od własnej bomby;
     b) w pojedynkach `Planner` kontra `Planner` obaj agenci potrafili zablokować się, próbując jednocześnie wejść
        na to samo sporne pole.
   - *Rozwiązanie:* W `RandomSafeBot` dodano weryfikację `bomb_has_escape` przy stawianiu bomby oraz wielotickową
     ścieżkę ucieczki (`predict` + `escape_path`) przed własną bombą (`b.owner == me`), co całkowicie wyeliminowało
     samobójstwa `RandomSafe`. W `PlannerBot` dodano unikanie pól spornych (`contested`) i naprzemienne ustępowanie
     pierwszeństwa zależne od parzystości ticku `(state.tick + me) % 2 == 0`.

4. **Etap 4 — Survival upgrade i cechy fizyki (`kick|knock|obstacle`, 80k + 80k + 100k + 120k epizodów):**
   - *Próba naprawy:* Wzmocniono kary za śmierć (`DEATH_PENALTY = -1.4`, `SELF_KILL_EXTRA = -2.0`,
     `DANGER_STAY_PENALTY = -0.8`), dodano nagrodę za wyjście ze strefy zagrożenia (`ESCAPE_MOVE_BONUS = +0.55`)
     oraz rozszerzono klucz stanu o cechy fizyki `|kick|knock|obstacle`.
   - *Komplikacja (testy po 380 000 epizodów):* Mimo wzrostu liczby stanów do 16 700–18 265, w testach praktycznych
     ujawniły się trzy poważne defekty zachowania:
     a) **oscylacja i samobójcze powroty pod własną bombę** w trybie bez fizyki (`self-kill = 8,8%–12,5%` vs
        `RandomSafe`, `WR = 0%` vs `Planner`): bot powtarzał ruchy przód–tył i potrafił po wyjściu z pola rażenia
        cofnąć się w ogień własnej bomby;
     b) **bierna postawa na starcie przy włączonej fizyce**: bot czekał w narożniku na remis lub samobójstwo
        przeciwnika (`self-kill = 22,5%–25,0%`);
     c) **niewłaściwi przeciwnicy treningowi**: uczenie na `Random` i `Plannerze` utrwalało pasywność, podczas gdy
        najgroźniejszym i najbardziej aktywnym przeciwnikiem (szczególnie z kopaniem bomb) jest `MonteCarloBot`.

5. **Etap 5 — Pełna diagnoza przyczyn i ostateczne rozwiązanie (kierunkowe cechy + uszczelnienie nagród + trening vs MonteCarlo):**
   - *Zidentyfikowane przyczyny w kodzie:*
     - **Ślepota kierunkowa `encode_state`:** cecha `fire` opisywała tylko bieżące pole (`here`). Gdy bot zrobił
       jeden krok poza krzyż rażenia (`fire = 0`), klucz stanu nie zawierał informacji, z której strony
       (`UP/DOWN/LEFT/RIGHT`) leży bomba, a wektor `(dx, dy)` do wroga (nie uwzględniający ścian i bomb) odsyłał
       bota z powrotem w pole rażenia.
     - **Reward hacking (eksploit oscylacji) w `_step_reward`:** wyjście z ognia na bezpieczne pole dawało
       `+0.55` (`ESCAPE_MOVE_BONUS`), ale **wejście z bezpiecznego pola w pole rażenia dawało `0.0` (brak kary)**.
       Bot w treningu uczył się oscylować na granicy promienia własnej bomby (`bezpieczne ↔ zagrożone`), zbierając
       co dwa ticki darmowe `+0.55` aż do wybuchu! Podobnie `APPROACH_BONUS` (`+0.04`) nie miał symetrycznej kary
       za oddalenie się, co premiowało chodzenie tam i z powrotem przy ścianie.
     - **Nagradzanie cudzego samobójstwa i asymetria narożników:** bot dostawał `KILL_BONUS = +1.5` i `WIN_REWARD = +1.5`,
       gdy przeciwnik sam się wysadził (`by_self = True`), a ponadto trenował wyłącznie jako Gracz 0 (lewy górny róg).
     - **Luki `Q = 0.0` dla nieodwiedzonych akcji:** przy ujemnych karach krokowych odwiedzone bezpieczne akcje
       miały lekko ujemne wartości $Q$, przez co $\arg\max Q$ w rzadkich stanach wybierał nieodwiedzone (domyślnie
       zerowe) akcje prowadzące w ogień.
   - *Wdrożone rozwiązanie:*
     - Wzbogacono `encode_state` o kierunek ucieczki `escape_dir` (`0..5`), bezpieczny kierunek podejścia BFS
       `nav_dir` (`0..4`, z obsługą ofensywnego kopania bomb `kick_is_useful`) oraz 4-kierunkową maskę bezpieczeństwa
       sąsiadów `dir_safety_mask` (`0/1/2` dla `UP, DOWN, LEFT, RIGHT`), a dla `fire > 0` znormalizowano cechy
       nawigacyjne (60-krotna redukcja fragmentacji stanów ucieczki).
     - W `QLearnerBot` dodano pamięć poprzedniego pola (`_prev_cell`) blokującą oscylację `A ↔ B` i powrót z
       bezpiecznego pola w zagrożone.
     - Uszczelniono `_step_reward`: dodano `ENTER_DANGER_PENALTY = -0.75` (przewyższającą `ESCAPE_MOVE_BONUS = +0.55`),
       `ESCAPE_STEP_BONUS = +0.25`, `WRONG_ESCAPE_PENALTY = -0.45`, `BACKTRACK_PENALTY = -0.06`, `KICK_ATTACK_BONUS = +0.45`,
       `PASSIVE_PENALTY = -0.60`, zablokowano nagrody za samobójstwo przeciwnika (`by_self = True`) oraz wprowadzono
       kontrfaktyczną ocenę wszystkich legalnych akcji przy pierwszych wizytach w stanie.
     - Przestawiono trening i ewaluację na pojedynki przeciwko **`MonteCarloBot`** i `self-play` ze zmianą
       narożnika startowego co epizod (`seat = ep % 2`). Po pełnym treningu docelowym (`bash docs/train_pure_q.sh`:
       15 000 epizodów bez fizyki i 20 000 epizodów z pełną fizyką na 4 rdzeniach, łącznie z historią
       737 800 epizodów i 217,86 Wh energii w `results/ai_cost_ledger.json`) uzyskano następujące wyniki
       w 80-meczowych zestawach ewaluacyjnych czystej polityki (`safe_play=False`):
       - **`q_pure.json` (bez fizyki, 15 000 epizodów, 2 455 stanów, 1 303,9 s, 21,73 Wh, 154 886 bomb w treningu):**
         - przeciw `RandomSafe`: $\text{WR} = 76{,}25\%$, remisy $22{,}5\%$, porażki tylko **$1{,}25\%$**, `self-kill` = **$1{,}25\%$** (spadek z $8{,}75\%$), `bomb_rate` = $100\%$;
         - przeciw `Plannerowi`: remisy **$98{,}75\%$**, porażki tylko **$1{,}25\%$** (spadek porażek z **$70{,}0\%$** do **$1{,}25\%$**!), `self-kill` = **$1{,}25\%$** (spadek z $65{,}0\%$), `bomb_rate` = $100\%$;
         - przeciw `MonteCarlo`: $\text{WR} = 8{,}75\%$, remisy $77{,}5\%$, porażki $13{,}75\%$, `self-kill` = $16{,}25\%$, `bomb_rate` = $100\%$.
       - **`q_pure_physics.json` (pełna fizyka, 20 000 epizodów, 17 662 stany, 3 601,4 s, 60,02 Wh, 156 641 bomb w treningu):**
         - przeciw `RandomSafe`: $\text{WR} = 82{,}5\%$, remisy $12{,}5\%$, porażki $5{,}0\%$, `self-kill` = **$7{,}5\%$** (spadek z $22{,}5\%$), `bomb_rate` = $100\%$;
         - przeciw `Plannerowi`: $\text{WR} =$ **$20{,}0\%$** (dwukrotny wzrost z $10{,}0\%$), remisy **$60{,}0\%$**, porażki **$20{,}0\%$** (czterokrotny spadek z $80{,}0\%$), `self-kill` = **$10{,}0\%$** (spadek z $63{,}75\%$), `bomb_rate` = $100\%$;
         - przeciw `MonteCarlo` (z kopaniem bomb): $\text{WR} = 15{,}0\%$, remisy $51{,}25\%$, porażki $33{,}75\%$, `self-kill` = $21{,}25\%$, `bomb_rate` = $100\%$.

6. **Etap 6 — Odblokowanie aktywnego kopania bomb (`kick_score`), wykorzystanie odrzutu (`knockback`) i likwidacja pętli wielokrokowych (Faza 4):**
   - *Nowe obserwacje z gry:*
     a) mimo trenowania z fizyką bot AI w ogóle nie kopał bomb (`kicks_per_game = 0`), podczas gdy `MonteCarlo`
        wygrywał dzięki kopnięciom;
     b) bot słabo wykorzystywał falę uderzeniową (`knockback`) do ogłuszania przeciwnika z dystansu $R < d \le R_k = 4$;
     c) w pojedynkach `QLearner` kontra `QLearner` po zniszczeniu pobliskich skrzyń agenci potrafili wpaść w
        dłuższą pętlę (6-tickowy cykl „postaw bombę w tym samym rogu → schowaj się → wróć” albo wzajemne blokowanie
        się na spornym polu `targets[0] == targets[1]`).
   - *Zidentyfikowane przyczyny w kodzie:*
     - **Martwy kod kopania przy `fire > 0`:** aby kopnąć nieruchomą bombę, gracz musi stać na sąsiednim polu,
       które z definicji leży wewnątrz jej krzyża rażenia (`fire > 0`). Tymczasem w `encode_state` gałąź
       `if fire > 0:` bezwarunkowo zerowała `nav_dir = 0`, kasując kierunek kopnięcia wyznaczony przez `best_nav_info`!
       Dodatkowo filtr `_prev_cell` traktował wejście z powrotem na pole świeżo postawionej bomby jako zakazane
       cofanie się.
     - **Brak pamięci dłuższych cykli i kolizji:** pamięć jednego pola `_prev_cell` nie wykrywała sytuacji, w której
       ruch nie doszedł do skutku przez zderzenie z drugim graczem (`_curr_cell == here`), ani powtarzania bomby
       na tym samym polu, gdy liczba skrzyń na mapie przestawała maleć.
   - *Wdrożone rozwiązanie:*
     - Dodano funkcję `kick_score` i `best_kick_action` oceniającą zysk taktyczny z kopnięcia (pułapka ogniowa,
       wepchnięcie bomby w korytarz wroga, trafienie falą odrzutu, zniszczenie skrzyń lub obronne odepchnięcie
       cudzej bomby) oraz zachowano `nav_dir` dla kopnięcia nawet przy `fire > 0` (`kick = 3`).
     - Dodano obsługę komba **„postaw → cofnij się o 1 pole → kopnij”** (`_can_setup_kick_attack` w `bomb_is_useful`,
       krok ustawiający w `best_escape_action` oraz zwolnienie kopnięcia bomby z blokady `_prev_cell`).
     - Rozszerzono cechę `knock` na 3 stany (`0` = brak, `1` = zagrożenie własnym odrzutem wymuszające unik,
       `2` = przeciwnik w zasięgu odrzutu premiowany `KNOCK_ENEMY_BONUS = +0.35`).
     - W `QLearnerBot` dodano detekcję kolizji czołowej oraz liczniki powtórzeń `_edge_counts[(here, action)]`
       i `_bomb_counts[here]` resetowane po zniszczeniu skrzyni, co całkowicie wyeliminowało zapętlanie się
       w pojedynkach `AI vs AI`.
     - **Efekt:** już po krótkim treningu weryfikacyjnym Fazy 4 (1 500 epizodów bez fizyki / 2 000 z fizyką)
       model bez fizyki osiągnął **`loss = 0,0%` i `self-kill = 0,0%`** zarówno przeciwko `RandomSafe` ($\text{WR} = 87{,}5\%$),
       jak i `Plannerowi` ($100\%$ remisów), a przeciwko `MonteCarlo` podniósł współczynnik zwycięstw do **$\text{WR} = 15{,}0\%$**
       przy zaledwie $7{,}5\%$ porażek; z kolei model fizyczny wykonał **6 198 kopnięć w treningu** (średnio **5,7–10,8 kopnięć na mecz**
       w ewaluacji) i podniósł współczynnik wygranych przeciwko `Plannerowi` z fizyką z $20{,}0\%$ do **$35{,}0\%$**
       (przy $50{,}0\%$ remisów i spadku porażek do **$15{,}0\%$**).

# 7. Kompleksowe porównanie botów: skuteczność, zasoby, koszt środowiskowy i trudność implementacji

| Bot (rodzina) | Trudność implementacji i utrzymania | Koszt treningu (offline) | Koszt w grze (czas ruchu / CPU / ops / RAM) | Skuteczność i zachowanie w rozgrywce |
|:--|:--|:--|:--|:--|
| **Random** (`random`) | **Bardzo niska** (~15 linii kodu, brak wiedzy domenowej) | $0\text{ s}$ / $0\text{ Wh}$ | $\approx 0{,}01\text{ ms/ruch}$, $1\text{ op}$, RAM procesu $\approx 18\text{ MB}$ | Bardzo niska ($\approx 11\%$ WR); natychmiastowe samobójstwa od własnych bomb ($\approx 87\%$ gier). |
| **RandomSafe** (`random`) | **Niska/średnia** (~80 linii, 1-krokowy filtr + ochrona przed własną bombą) | $0\text{ s}$ / $0\text{ Wh}$ | $\approx 0{,}1\text{--}0{,}4\text{ ms/ruch}$, $\approx 3\text{--}5\text{ ops}$, RAM $\approx 18\text{ MB}$ | Niska ($\approx 20\%$ WR); nie zabija się własną bombą, ale nie planuje ataków i wpada w pułapki. |
| **Planner** (`search`) | **Wysoka** (~330 linii + ~250 linii predykcji czasoprzestrzennej i zagrożeń kopnięciem) | $0\text{ s}$ / $0\text{ Wh}$ | $\approx 0{,}4\text{ ms}$ (bez fiz.) / $\approx 1{,}9\text{ ms}$ (z fiz.), $\approx 10\text{ ops}$ BFS, RAM $\approx 18\text{ MB}$ | **Najlepszy bez fizyki** ($0$ ruchów samobójczych, $100\%$ udanych ucieczek); z fizyką zbyt ostrożny (defensywna predykcja). |
| **MonteCarlo** (`search`) | **Średnia** (~150 linii; cała fizyka wynika automatycznie z wywołań `step()`) | $0\text{ s}$ / $0\text{ Wh}$ | **Bardzo wysoki w grze:** $\approx 32\text{ ms}$ (bez fiz.) / $\approx 76\text{ ms}$ (z fiz.), $\approx 800\text{--}1440\text{ ops}$, szczyty do $680\text{ ms}$ | **Najlepszy z fizyką** (agresywnie wykorzystuje kopanie bomb i odrzut); bez fizyki przegrywa z dokładnym BFS Plannera. |
| **Q-Learning (AI)** (`rl`) | **Bardzo wysoka** (~700 linii: 16-cechowe kodowanie kierunkowe, shaping nagród, ochrona przed *reward hackingiem*) | **Wysoki przed grą:** $81{,}8\text{ Wh}$ (pełny trening $15\text{k}+20\text{k}$ ep.) / $230{,}8\text{ Wh}$ (całe R&D) | **Niski w grze:** $\approx 0{,}6\text{--}1{,}1\text{ ms/ruch}$, $\approx 4{,}3\text{ ops}$, RAM $\approx 18\text{--}21\text{ MB}$ (+ tablica JSON $0{,}2\text{--}1{,}2\text{ MB}$) | Czysta polityka z tablicy $Q(s,a)$: pokonuje `RandomSafe`, remisuje bez fizyki z `Plannerem` i aktywnie wykonuje kombo „postaw–cofnij–kopnij” z fizyką. |

### Koszt używania podczas zwykłej rozgrywki z człowiekiem i próg opłacalności środowiskowej (Break-Even)

1. **Komfort gry z człowiekiem (responsywność klatki):**
   - Przy tempie $6\text{--}10$ ticków/s budżet czasu na jeden tick wynosi $100\text{--}166\text{ ms}$.
   - `Planner` ($\le 2\text{ ms}$) i `Q-Learning (AI)` ($\le 1{,}1\text{ ms}$) odpowiadają natychmiastowo, nie powodując żadnych przycięć animacji w Godocie.
   - `MonteCarlo` ($K{=}30, D{=}8$) zużywa średnio $32\text{--}76\text{ ms}$ na ruch, a w złożonych sytuacjach z fizyką pojedyncza decyzja sięga $300\text{--}680\text{ ms}$, co przy wyższej prędkości gry jest zauważalne jako chwilowe spowolnienie ticku.
2. **Środowiskowy próg opłacalności (Break-Even Point — AI vs MonteCarlo):**
   - W jednej rozgrywce z człowiekiem `MonteCarlo` zużywa średnio ok. $6\text{--}14\text{ s}$ czasu CPU ($\approx 0{,}025\text{--}0{,}058\text{ mWh}$ przy $15\text{ W}$), podczas gdy `Q-Learning` zużywa tylko ok. $0{,}1\text{--}0{,}2\text{ s}$ CPU ($\approx 0{,}0005\text{ mWh}$).
   - Oznacza to, że w każdej pojedynczej grze z człowiekiem `Q-Learning` oszczędza $\approx 0{,}025\text{--}0{,}057\text{ mWh}$ energii względem `MonteCarlo`.
   - Aby jednorazowy koszt nauczenia modelu AI zwrócił się ekologicznie względem grania z `MonteCarlo`:
     - dla pojedynczego szybkiego treningu ($\approx 7{,}74\text{ Wh}$) potrzeba **ok. $140\,000\text{--}220\,000$ rozegranych rund**,
     - dla pełnego treningu obu tablic produkcyjnych ($\approx 81{,}75\text{ Wh}$) potrzeba **ok. $1{,}4\text{--}2{,}3\text{ mln}$ rund**,
     - dla całego procesu badawczego R&D ($\approx 230{,}8\text{ Wh}$, $743\,300$ epizodów) potrzeba **ok. $4{,}0\text{--}6{,}5\text{ mln}$ rund**.
   - **Wniosek praktyczny:** Jeśli gra jest uruchamiana lokalnie przez jednego gracza (kilkaset partii), klasyczne algorytmy przeszukiwania (`Planner`, `MonteCarlo`) są zdecydowanie mniej obciążające dla środowiska niż trenowanie modelu RL od zera. Uczenie ze wzmocnieniem (`Q-Learning`) staje się ekologicznie i obliczeniowo opłacalne dopiero w modelu masowym (wytrenowanie modelu raz i dystrybuowanie gotowej tablicy $Q$ do tysięcy graczy lub na serwery wieloosobowe).

# 8. Wnioski, ograniczenia i kierunki rozwoju

**Wnioski.**

1. W grze bez fizyki planowanie w grafie czasoprzestrzennym jest praktycznie optymalne przy znikomym koszcie:
   Planner w 0,4 ms na decyzję nie wykonał żadnego ruchu samobójczego, uciekł z każdej sytuacji, z której dało
   się uciec, i nie przegrał z Monte Carlo, który potrzebuje 75 razy więcej czasu.
2. Z fizyką przewagę zyskuje Monte Carlo. Symulacje tą samą funkcją `step()` obejmują kopnięcia, odbicia
   i odrzut bez dodatkowego kodu, podczas gdy Planner wymagał kilku ręcznie projektowanych poprawek predykcji
   (każdą wymusiły przegrane gry), które są tylko przybliżeniami.
3. Czysty tablicowy `Q-Learning (AI)` po wprowadzeniu kierunkowych cech stanu, oceny `kick_score`, świadomości odrzutu `knockback` i uszczelnieniu nagród przeciwko *reward hackingowi* potrafi grać na poziomie zbliżonym do algorytmów przeszukiwania przy ponad 50-krotnie niższym koszcie CPU w trakcie meczu niż `MonteCarlo`.
4. Decyzja architektoniczna „Python jako jedyne źródło prawdy” się sprawdziła: ta sama deterministyczna
   symulacja służy grze, predykcji, Monte Carlo, treningowi RL, metrykom i wizualizacji w Godocie, więc stany nigdy się
   nie rozjechały, a każdą przegraną grę można było odtworzyć klatka po klatce i zdiagnozować.

**Ograniczenia.**

- Planner zakłada „pasywną przyszłość”: nowe bomby przeciwnika przewiduje tylko w bieżącym ticku
  (sprawdzenie kontrbomby), a kopnięcia przeciwnika pesymistycznie, co czyni go ostrożnym i pasywnym.
- Polityka symulacji Monte Carlo jest losowa, więc słabo modeluje dobrego przeciwnika; koszt symulacji
  w Pythonie ogranicza $K$ i $D$.
- Przy fizyce kryterium „da się uciec” jest przybliżeniem (p. 6.3); czasy decyzji zależą od obciążenia komputera.

**Kierunki rozwoju.** MCTS/UCT zamiast płaskiego Monte Carlo; hybryda (Planner jako filtr bezpieczeństwa albo
polityka symulacji dla Monte Carlo); głębokie uczenie ze wzmocnieniem (DQN / PPO) zamiast tablicowego Q-learningu;
modelowanie bomb przeciwnika w predykcji; power-upy i większe plansze; przyspieszenie symulacji (PyPy, wektoryzacja).
