"""V0: expensive helper calls, powers, divisions, and array copies."""

from line_profiler import profile

import argparse
import numpy as np


def initial_field(n):
    """Gaussian hot spot, fixed zero-temperature boundaries."""
    yy, xx = np.mgrid[0:n, 0:n]
    x = (xx - (n - 1) / 2) / (n - 1)
    y = (yy - (n - 1) / 2) / (n - 1)
    T = np.exp(-((x / 0.12)**2 + (y / 0.12)**2))
    T[0, :] = T[-1, :] = 0.0
    T[:, 0] = T[:, -1] = 0.0
    return T


def second_derivative(a, b, c, dx):
    return (a - 2.0 * b + c) / dx**2

@profile
def solve(T, D, dx, dt, steps):
    n, m = T.shape
    dy = dx
    for _ in range(steps):
        out = T.copy()
        for i in range(1, n - 1):
            for j in range(1, m - 1):
                d2x = second_derivative(T[i-1,j], T[i,j], T[i+1,j], dx)
                d2y = second_derivative(T[i,j-1], T[i,j], T[i,j+1], dy)
                out[i,j] = T[i,j] + D * dt * (d2x + d2y)
        T = out
    return T


def save_png(T, filename, simulation_time):
    """Save the final temperature field without requiring a display."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6, 5), layout="constrained")
    im = ax.imshow(T, origin="lower", extent=(0, 1, 0, 1),
                   cmap="inferno", vmin=0.0, vmax=1.0,
                   interpolation="nearest")
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.set_title(f"Heat diffusion: t = {simulation_time:.6g}")
    fig.colorbar(im, ax=ax, label="Temperature excess")
    fig.savefig(filename, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=128, help="N for an N x N grid")
    parser.add_argument("--steps", type=int, default=30, help="number of time steps")
    parser.add_argument("--D", type=float, default=1.0, help="diffusion coefficient")
    parser.add_argument("--dt", type=float, default=1e-6, help="time step")
    parser.add_argument("--png", metavar="FILE",
                        help="save final temperature field as PNG (optional)")
    args = parser.parse_args()
    dx = 1.0 / (args.n - 1)  # physical domain [0, 1]
    if args.n < 3 or args.steps < 0 or args.D <= 0 or args.dt <= 0:
        parser.error("require n >= 3, steps >= 0, D > 0, dt > 0")
    if args.D * args.dt / dx**2 > 0.25:
        parser.error("unstable explicit scheme: require D*dt/dx**2 <= 0.25")
    T = initial_field(args.n)
    result = solve(T, args.D, dx, args.dt, args.steps)
    print(f"n={args.n}, steps={args.steps}, sum={result.sum():.12g}, "
          f"center={result[args.n // 2, args.n // 2]:.12g}")

    if args.png is not None:
        save_png(result, args.png, args.steps * args.dt)


if __name__ == "__main__":
    main()
