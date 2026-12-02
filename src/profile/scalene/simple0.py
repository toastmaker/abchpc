#!/usr/bin/env python

from line_profiler import profile
import numpy as np

@profile
def main():
    x = np.array(range(10**5))
    y = np.array(np.random.uniform(0, 100, size=(10**6)))

main()
