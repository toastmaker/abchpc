"""V9: CuPy GPU slicing vectorisation, with two reusable buffers."""
import argparse
import cupy as cp


def initial_field(n):
    """Gaussian hot spot, fixed zero-temperature boundaries."""
    yy, xx = cp.mgrid[0:n, 0:n]
    x = (xx - (n - 1) / 2) / (n - 1)
    y = (yy - (n - 1) / 2) / (n - 1)
    T = cp.exp(-((x / 0.12)**2 + (y / 0.12)**2))
    T[0, :] = T[-1, :] = 0.0
    T[:, 0] = T[:, -1] = 0.0
    return T


def solve(T, D, dx, dt, steps):
    """Vectorised five-point stencil; two reusable buffers."""
    alpha = D * dt / dx**2
    beta = 1.0 - 4.0 * alpha
    out = T.copy()
    for _ in range(steps):
        out[1:-1, 1:-1] = (
            beta * T[1:-1, 1:-1]
            + alpha * (T[:-2, 1:-1] + T[2:, 1:-1]
                       + T[1:-1, :-2] + T[1:-1, 2:])
        )
        T, out = out, T
    return T



def save_png(T, filename, simulation_time):
    """Save the final temperature field without requiring a display."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    T = cp.asnumpy(T)  # Transfer the final grid to the CPU only for plotting.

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
    if args.n < 3 or args.steps < 0 or args.D <= 0 or args.dt <= 0:
        parser.error("require n >= 3, steps >= 0, D > 0, dt > 0")
    dx = 1.0 / (args.n - 1)  # physical domain [0, 1]
    if args.D * args.dt / dx**2 > 0.25:
        parser.error("unstable explicit scheme: require D*dt/dx**2 <= 0.25")
    T = initial_field(args.n)
    result = solve(T, args.D, dx, args.dt, args.steps)
    # Transfer only the two diagnostic scalars to the host.
    total = result.sum().item()
    center = result[args.n // 2, args.n // 2].item()
    print(f"n={args.n}, steps={args.steps}, sum={total:.12g}, "
          f"center={center:.12g}")

    if args.png is not None:
        save_png(result, args.png, args.steps * args.dt)


if __name__ == "__main__":
    main()
