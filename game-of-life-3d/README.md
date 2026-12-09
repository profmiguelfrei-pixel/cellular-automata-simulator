# Game of Life — 3D Simulator

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Pygame](https://img.shields.io/badge/Pygame-008000?style=for-the-badge)
![NumPy](https://img.shields.io/badge/NumPy-013243?style=for-the-badge&logo=numpy&logoColor=white)
![Mathematics](https://img.shields.io/badge/Mathematics-8A2BE2?style=for-the-badge)
![Cellular Automata](https://img.shields.io/badge/Cellular_Automata-000000?style=for-the-badge)

An interactive three-dimensional cellular automaton simulator implemented in Python, designed to explore discrete dynamical systems, emergent complexity, and pattern evolution on an unbounded integer lattice.

## Overview

Unlike the traditional two-dimensional Conway's Game of Life, this simulator operates on the three-dimensional lattice $\mathbb{Z}^3$ using the **B4/S45** evolution rule and a three-dimensional Moore neighborhood consisting of 26 neighboring cells.

The simulation uses a sparse representation of active cells, allowing configurations to evolve without predefined spatial boundaries.

## Simulation Preview

<p align="center">
  <img src="./game-of-life-3d.gif"
       alt="Spatiotemporal evolution with periodic orbit."
       width="80%">
</p>
<p align="center">
  <em>Evolution with a periodic orbit.</em>
</p>

## Mathematical Framework

The configuration space is defined by

$$
\mathcal{X}=\{0,1\}^{\mathbb{Z}^3}.
$$

Each configuration assigns a binary state to every position in the lattice:

- $0$: dead cell.
- $1$: living cell.

The neighborhood is given by

$$
\mathcal{N}=\{-1,0,1\}^3\setminus\{(0,0,0)\}.
$$

For every configuration $x\in\mathcal{X}$ and every position $u\in\mathbb{Z}^3$, the number of living neighbors is

$$
N_x(u)=\sum_{v\in\mathcal{N}}x_{u+v}.
$$

The global evolution function

$$
F:\mathcal{X}\longrightarrow\mathcal{X}
$$

is determined by the B4/S45 local rule:

$$
[F(x)]_u=
\begin{cases}
1, & N_x(u)=4,\\
1, & N_x(u)=5 \text{ and } x_u=1,\\
0, & \text{otherwise}.
\end{cases}
$$

The computational implementation operates on configurations with finite support, storing only living cells.

## Features

- Unbounded three-dimensional integer lattice.
- B4/S45 cellular automaton evolution rule.
- Interactive 3D visualization.
- Perspective projection and camera rotation.
- Sparse cell representation.
- Manual configuration editing.
- Random configuration generation.
- Adjustable simulation speed.
- Interactive zoom.
- Population and coordinate monitoring.
- Saving and loading configurations using JSON.
- Navigation through three-dimensional space.

## Controls

| Control | Action |
|---|---|
| `A` / `D` | Move along the X-axis |
| `W` / `S` | Move along the Y-axis |
| `Q` / `E` | Move along the Z-axis |
| `Space` | Toggle the selected cell |
| Mouse drag | Rotate the camera |
| Mouse wheel | Zoom in or out |
| Start / Pause | Control simulation evolution |
| Clear | Remove all living cells |
| Random | Generate a random configuration |
| Save | Save the current configuration |
| Load | Load a saved configuration |
| Origin | Return to the position (0, 0, 0) |
| Speed slider | Adjust evolution speed |

## Computational Implementation

The simulator uses:

- **Python** — computational logic and simulation.
- **Pygame** — graphical interface and event handling.
- **NumPy** — rotation matrices and geometric transformations.
- **JSON** — configuration persistence.

Three-dimensional visualization is implemented through rotation matrices, perspective projection, depth sorting, and backface culling.

## Requirements

- Python 3
- Pygame
- NumPy

Install the required dependencies:

```bash
pip install pygame numpy
```

Run the simulator:

```bash
python game_of_life_3d.py
```

## Research Context

This project is part of a broader collection of computational experiments involving:

- Cellular Automata
- Dynamical Systems
- Symbolic Dynamics
- Discrete Mathematics
- Scientific Computing
- Emergent Complexity
- Computational Visualization

## Author

**Miguel Freitas da Silva**

MSc Student in Mathematics — Universidade Federal de Viçosa (UFV).

Research interests: Dynamical Systems, Symbolic Dynamics, Cellular Automata, Quantum Cellular Automata, and Scientific Computing.

[GitHub Profile](https://github.com/profmiguelfrei-pixel)
