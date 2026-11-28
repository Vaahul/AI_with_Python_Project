# Benchmark summary

Scrambles per depth: 5.  Time budget per run: 5 s (timed-out runs count as the full budget in the time column).

Columns: **solved** = share of runs that returned a valid solution; **time** = median wall-clock ms; **states** = median successor states generated; **stored** = median peak number of states held in memory; **len** = median solution length; **opt** = share of solved runs proven shortest; **extra moves** = median (solution length minus the optimal length from A* on the same scramble), over solved runs.

## Scramble length 2

| algorithm | solved | time (ms) | states | stored | len | opt | extra moves |
|---|---:|---:|---:|---:|---:|---:|---:|
| Breadth-first search | 100% | 0.6 | 129 | 112 | 2 | 100% | +0 |
| Iterative deepening DFS | 100% | 0.4 | 118 | 2 | 2 | 100% | +0 |
| A* search | 100% | 0.4 | 90 | 79 | 2 | 100% | +0 |
| Greedy best-first | 100% | 0.2 | 29 | 27 | 2 | 0% | +0 |
| Hill climbing (restarts) | 100% | 4.1 | 1,062 | 1 | 2 | 0% | +0 |
| Two-phase IDA* (Kociemba, reference) | 100% | 0.1 | 4 | 0 | 2 | 100% | +0 |

## Scramble length 4

| algorithm | solved | time (ms) | states | stored | len | opt | extra moves |
|---|---:|---:|---:|---:|---:|---:|---:|
| Breadth-first search | 100% | 72.3 | 14,824 | 11,006 | 4 | 100% | +0 |
| Iterative deepening DFS | 100% | 34.6 | 11,892 | 4 | 4 | 100% | +0 |
| A* search | 100% | 0.9 | 162 | 139 | 4 | 100% | +0 |
| Greedy best-first | 100% | 0.4 | 72 | 63 | 4 | 0% | +0 |
| Hill climbing (restarts) | 80% | 22.5 | 4,419 | 1 | 4 | 0% | +0 |
| Two-phase IDA* (Kociemba, reference) | 100% | 0.1 | 14 | 0 | 4 | 100% | +0 |

## Scramble length 6

| algorithm | solved | time (ms) | states | stored | len | opt | extra moves |
|---|---:|---:|---:|---:|---:|---:|---:|
| Breadth-first search | 20% | 5,113.6 | 1,299,456 | 959,618 | 6 | 100% | +0 |
| Iterative deepening DFS | 20% | 5,000.6 | 1,698,304 | 6 | 6 | 100% | +0 |
| A* search | 100% | 0.9 | 126 | 109 | 6 | 100% | +0 |
| Greedy best-first | 80% | 0.6 | 115 | 98 | 6 | 0% | +0 |
| Hill climbing (restarts) | 100% | 3.6 | 879 | 1 | 6 | 0% | +0 |
| Two-phase IDA* (Kociemba, reference) | 100% | 0.4 | 212 | 0 | 6 | 100% | +0 |

## Scramble length 8

| algorithm | solved | time (ms) | states | stored | len | opt | extra moves |
|---|---:|---:|---:|---:|---:|---:|---:|
| Breadth-first search | 0% | 5,113.0 | 1,394,176 | 1,029,440 | - | - | - |
| Iterative deepening DFS | 0% | 5,001.3 | 1,735,168 | 6 | - | - | - |
| A* search | 80% | 87.7 | 18,468 | 14,316 | 8 | 100% | +0 |
| Greedy best-first | 40% | 5,227.6 | 946,688 | 686,502 | 8 | 0% | +0 |
| Hill climbing (restarts) | 20% | 69.7 | 17,400 | 1 | 8 | 0% | +0 |
| Two-phase IDA* (Kociemba, reference) | 100% | 2.8 | 1,100 | 0 | 8 | 100% | +0 |

## Scramble length 10

| algorithm | solved | time (ms) | states | stored | len | opt | extra moves |
|---|---:|---:|---:|---:|---:|---:|---:|
| Breadth-first search | 0% | 5,112.8 | 1,363,456 | 1,006,774 | - | - | - |
| Iterative deepening DFS | 0% | 5,001.3 | 1,699,840 | 6 | - | - | - |
| A* search | 100% | 317.7 | 53,118 | 40,883 | 10 | 100% | +0 |
| Greedy best-first | 20% | 5,286.8 | 979,456 | 710,492 | 10 | 0% | +0 |
| Hill climbing (restarts) | 0% | 49.8 | 11,940 | 1 | - | - | - |
| Two-phase IDA* (Kociemba, reference) | 100% | 16.0 | 10,143 | 0 | 10 | 100% | +0 |

## Scramble length 12

| algorithm | solved | time (ms) | states | stored | len | opt | extra moves |
|---|---:|---:|---:|---:|---:|---:|---:|
| Breadth-first search | 0% | 5,112.1 | 1,391,616 | 1,027,543 | - | - | - |
| Iterative deepening DFS | 0% | 5,001.0 | 1,675,776 | 6 | - | - | - |
| A* search | 0% | 5,284.4 | 781,824 | 606,511 | - | - | - |
| Greedy best-first | 0% | 5,241.2 | 990,208 | 718,093 | - | - | - |
| Hill climbing (restarts) | 0% | 44.7 | 10,695 | 1 | - | - | - |
| Two-phase IDA* (Kociemba, reference) | 100% | 822.8 | 374,050 | 0 | 12 | 100% | - |
