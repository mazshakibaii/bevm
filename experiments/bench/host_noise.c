/* Is the pinned core steady? Neither loop uses memory, so any change comes from the host.
 * narrow: one chain of dependent multiplies, limited by the clock. wide: eight independent chains, limited by how much of
 * the core's issue width this guest gets. Usage: gcc -O2 host_noise.c -o host_noise && taskset -c 3 ./host_noise */
#include <stdint.h>
#include <stdio.h>
#include <time.h>

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e9 + t.tv_nsec;
}

int main(void) {
    uint64_t x = 1, a = 1, b = 2, c = 3, d = 4, e = 5, f = 6, g = 7, h = 8;
    printf("narrow ns/iteration:");
    for (int block = 0; block < 60; block++) {
        double start = now();
        for (long i = 0; i < 50000000; i++) {
            x = x * 6364136223846793005ull + 1;
            __asm__ volatile("" ::"r"(x));
        }
        printf(" %.3f", (now() - start) / 5e7);
    }
    printf("\nwide ns/iteration:");
    for (int block = 0; block < 60; block++) {
        double start = now();
        for (long i = 0; i < 100000000; i++)
            __asm__ volatile("add $1,%0;add $1,%1;add $1,%2;add $1,%3;add $1,%4;add $1,%5;xor $3,%6;xor $3,%7"
                             : "+r"(a), "+r"(b), "+r"(c), "+r"(d), "+r"(e), "+r"(f), "+r"(g), "+r"(h));
        printf(" %.3f", (now() - start) / 1e8);
    }
    puts("");
    return 0;
}
