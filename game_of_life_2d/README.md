
# Conway's Game of Life — 2D Simulator

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Pygame](https://img.shields.io/badge/Pygame-008000?style=for-the-badge)
![Mathematics](https://img.shields.io/badge/Mathematics-000000?style=for-the-badge)

## Overview

An interactive two-dimensional simulator of Conway's
Game of Life, implemented in Python using Pygame.

The simulator explores the evolution of cellular automata
on an unbounded two-dimensional discrete lattice, combining
mathematical modeling, computational simulation and
interactive scientific visualization.

## Simulation Preview

<p align="center">
  <img src="https://raw.githubusercontent.com/profmiguelfrei-pixel/cellular-automata-simulator/main/game_of_life_2d/game_of_life_2d.gif"
       width="800"
       alt="Conway's Game of Life 2D Simulation">
</p>
<p align="center">
  <em>Evolution with a periodic orbit.</em>
</p>

## Mathematical Background

Conway's Game of Life is a two-dimensional cellular
automaton defined on the integer lattice Z², with the
binary alphabet {0, 1}.

Each cell interacts with its eight nearest neighbors,
forming the Moore neighborhood.

The evolution is governed by the B3/S23 rule:

- Birth: a dead cell becomes alive if it has exactly
  three living neighbors.
- Survival: a living cell remains alive if it has two
  or three living neighbors.
- Death: in all other cases, the cell becomes or
  remains dead.

All cells are updated simultaneously at each generation.

## Computational Implementation

Instead of using a fixed-size matrix, the simulator
represents living cells through a Python set of coordinate
pairs.

This sparse representation allows the simulation of
finite-support configurations on an unbounded lattice.

The next generation is computed by counting the living
neighbors of each relevant cell.

## Features

- Unbounded two-dimensional grid.
- Interactive graphical user interface.
- Manual creation and editing of configurations.
- Adjustable simulation speed (1–60 TPS).
- Pause and resume controls.
- Camera movement.
- Zoom controls.
- Real-time population counter.
- Save and load configurations using JSON.
- Resizable application window.

## Installation

Install the required dependency:

    python -m pip install pygame

Alternatively:

    python -m pip install -r requirements.txt

## Usage

From this simulator's directory, execute:

    python game_of_life_2d.py

## Controls

| Control | Action |
|---------|--------|
| Left mouse button | Toggle or draw cells |
| Right mouse button | Erase cells |
| Middle mouse button | Move the camera |
| Mouse wheel | Zoom in or out |
| INICIAR | Start simulation |
| PAUSAR | Pause simulation |
| LIMPAR | Clear the configuration |
| SALVAR | Save a configuration |
| CARREGAR | Load a configuration |
| Speed slider | Adjust generations per second |

The graphical interface is currently written in Portuguese.

## Mathematical Applications

- Cellular Automata
- Discrete Dynamical Systems
- Mathematical Modeling
- Emergent Behavior
- Scientific Computing
- Mathematics Education

## Technologies

- Python
- Pygame
- JSON

## Author

**Miguel Freitas da Silva**

MSc Student in Mathematics  
Federal University of Viçosa (UFV), Brazil

Research area: Dynamical Systems.

[ORCID](https://orcid.org/0009-0001-9475-3411)
