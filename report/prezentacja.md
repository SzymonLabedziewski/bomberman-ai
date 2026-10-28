---
title: "Bomberman AI"
subtitle: "Przewidywanie zagrożeń, planowanie ścieżek, Monte Carlo i Q-Learning; fizyka i Godot 4"
author: "Bartosz Amalio, Szymon Łabędziewski, Maria Zima"
date: "Październik 2026"
lang: pl
theme: Madrid
colortheme: default
aspectratio: 169
mainfont: DejaVu Sans
monofont: DejaVu Sans Mono
fontsize: 10pt
---

# Zadanie

- Bomberman na siatce 9×9, dwa boty, jeden rodzaj bomby (zapalnik 5 ticków, krzyż o promieniu 2, reakcje łańcuchowe).
- Kluczowy problem: **które pola i kiedy staną się niebezpieczne**.
- **Planner** (Bot A): bezpieczne ścieżki z uwzględnieniem czasu wybuchów.
- **MonteCarlo** (Bot B): akcja wybierana na podstawie krótkich symulacji dalszej gry.
- **Q-Learning (AI)** (Bot C): czysta polityka tablicowa uczona ze wzmocnieniem (RL).
- Metryki: zwycięstwa, ruchy samobójcze, skuteczność ucieczki, koszty decyzji; boty bazowe Random i RandomSafe.
- Rozszerzenia: **fizyka** (kopanie, ślizg z tarciem, zderzenia, odrzut, ruchome przeszkody) i **silnik Godot 4**.

::: notes
Osoba 1. Około 1 minuty. Podkreślić, że oba rozszerzenia omawiamy i pokazujemy w demo.
:::

# Architektura: jedno źródło prawdy

![](rysunki/architektura.png){height=62%}

- Jedna deterministyczna funkcja `step()` w Pythonie: gra, predykcja botów, symulacje Monte Carlo, eksperymenty.
- Godot tylko rysuje stan i wysyła wejście gracza (WebSocket, JSON), więc nie może się rozjechać z modelem.

::: notes
Osoba 3. Dlaczego nie fizyka Godota: AI musi tanio skopiować świat i przewinąć go do przodu.
:::

# Model fizyczny

- Ciągłe pozycje i prędkości, ruch wzdłuż osi korytarza; bomba wybucha **tam, gdzie akurat leży**.
- Tarcie: $s = v\,\Delta t - \frac{1}{2}\mu\,\Delta t^2$, droga hamowania $v_0^2 / (2\mu)$ niezależnie od podziału na ticki.
- Zderzenia w dokładnym czasie kontaktu; ściana $v' = -e_w v$; dwa ciała:
  $v_1' = \frac{m_1 v_1 + m_2 v_2 - m_2 e (v_1 - v_2)}{m_1 + m_2}$ (pęd zachowany, przy $e = 1$ także energia).
- Odrzut: $J = J_0 (1 - d/(R_k + 1))$, $\Delta v = J/m$; ogłuszony gracz może wpaść w ogień.
- Ruchome przeszkody blokują ruch i ogień, popychają bomby: $v' = (1+e)u - e v$.
- 111 testów `pytest`: wzory, pęd i energia, kołyska Newtona, odbicia, determinizm, niezmienniki w losowych grach.

::: notes
Osoba 1. Około 1,5 minuty.
:::

# Predykcja i ucieczka

- `predict`: kopia stanu przewijana o 10 ticków funkcją `step()` przy „pasywnej przyszłości”;
  reakcje łańcuchowe, ślizg i odbicia trafiają do predykcji **bez osobnego kodu**.
- Poprawki wymuszone przez przegrane gry: bot usuwa siebie z symulacji, przeszkody nie osłaniają,
  ogień bomb, które przeciwnik zdąży kopnąć (`with_kick_threats`).
- `escape_path`: BFS po stanach (pole, tick); wejście w strefę odrzutu to wymuszony ślizg.
  Zupełny i najkrótszy, a graf ma najwyżej 40 × 11 węzłów.
- **Planner**: ucieczka, potem atak tylko z pewną drogą ucieczki (pułapka > zagrożenie > skrzynie),
  potem podchodzenie ruchami, po których nadal jest ucieczka.
- **Monte Carlo**: dla każdej akcji $K$ symulacji o głębokości $D$ z losową polityką, wspólne ziarna
  dla wszystkich akcji; koszt $6 \cdot K \cdot D$ wywołań `step()`.

::: notes
Osoba 2. Około 2 minut.
:::

# Demo w Godocie

1. Człowiek kontra Planner, nakładka zagrożeń (klawisz 1) i plany (2): liczby na polach to ticki do ognia.
2. Powtórka Planner kontra RandomSafe z fizyką (seed 14): w ticku 32 odrzut wpycha RandomSafe w ogień.
3. Powtórka Planner kontra Monte Carlo z fizyką (seed 3): kopnięta bomba w ticku 34, odrzuty Plannera,
   na końcu Monte Carlo wygrywa dzięki odrzutowi.
4. Ekran wyników: wykresy z `summary.json` i krótki turniej na żywo.

::: notes
Osoba 3. Około 3 minut. Przygotowanie przed prezentacją:
python -m bomberman serve (zostawić otwarty terminal), potem Godot z projektem godot/ (F5).
Punkt 1: menu, gracz A = Człowiek, gracz B = Planner, fizyka włączona, prędkość 4 t/s; strzałki i spacja.
Punkt 2: menu, Powtórka, results/replays/planner_vs_randomsafe_seed14_fizyka.json; strzałką w prawo dojść do ticku 30,
pokazać odrzut w ticku 32 i śmierć w ticku 33.
Punkt 3: results/replays/planner_vs_montecarlo_seed3_fizyka.json; tick 34 (kopnięcie, smuga, oceny MC w panelu),
tick 60 (odrzut Plannera), ticki 187-193 (odrzut i śmierć Plannera).
Punkt 4: Wyniki eksperymentów i turniej; turniej Planner kontra RandomSafe, 10 gier, z fizyką.
Zapas, gdy serwer nie działa: powtórki i ekran wyników działają bez serwera.
:::

# Wyniki: turnieje bez fizyki i z fizyką (E1, E2)

![](../results/plots/E1_E2_winrate.png){height=55%}

- Bez fizyki Planner **nie przegrał z Monte Carlo** (23% wygranych, 77% remisów), 0 ruchów samobójczych, 0,4 ms na decyzję.
- Z fizyką przewaga Monte Carlo: 41% wygranych z Plannerem (9% porażek); kopie 10× częściej.
- 55–73% śmierci z fizyką ma związek z fizyką: rozszerzenie realnie zmienia grę.

# Wyniki: skuteczność ucieczki (E5)

![](../results/plots/E5_escapable.png){width=75%}

- Bez fizyki Planner ucieka ze 100% sytuacji możliwych do ucieczki (najszybciej spośród botów).
- Z fizyką Monte Carlo 86%, Planner 76% — symulacje lepiej radzą sobie ze ślizgiem bomb.

# Wyniki: kompromis jakość / czas Monte Carlo (E4)

![](../results/plots/E4_grid.png){width=100%}

- Czas rośnie liniowo z $K \cdot D$ (8,5 → 182 ms); $D = 4$ jest krótsze niż zapalnik, więc jest najsłabsze.
- Powyżej $K = 30$, $D = 8$ (40 ms) brak mierzalnej poprawy.

# Wnioski

- Bez fizyki BFS w czasie i przestrzeni jest praktycznie optymalny i 75× tańszy od Monte Carlo.
- Z fizyką wygrywa Monte Carlo: symulacje obejmują złożoną dynamikę automatycznie,
  a ręczne poprawki predykcji Plannera są tylko przybliżeniami.
- Włączenie / wyłączenie fizyki wystarczy, by porównać te same algorytmy w dwóch reżimach (E1/E2, E5).
- Ograniczenia: pasywna przyszłość, losowa polityka symulacji, małe próby w E4, wiele remisów.
- Dalej: MCTS/UCT, hybryda Planner + Monte Carlo, głębokie RL (DQN / PPO), power-upy.
- Odtworzenie: `python -m bomberman reproduce` (25 min), instrukcja w README.
