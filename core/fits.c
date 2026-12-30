/* NSP B, only calculating, no learning: reads the numbers (fits.bin), then per line "count, words, marks" and prints the chance that the step belongs to the program.
   The same sums as nsp_b.py net(); nsp_b.py same compares both.   gcc -O3 -march=native -ffast-math fits.c -lm */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
enum { W = 160, H = 4, D = W / H, F = 4 * W, LAYERS = 4, WORDS = 4096, LONG = 512, NETS = 3 };
struct Layer { float in[3 * W][W], inb[3 * W], out[W][W], outb[W], up[F][W], upb[F], down[W][F], downb[W], n1[W], n1b[W], n2[W], n2b[W]; };
struct Net { float word[WORDS][W], place[LONG][W], mark[6][W]; struct Layer l[LAYERS]; float end[2 * W], endb; };
static struct Net *N; static float x[LONG][W], y[LONG][W], q[LONG][3 * W], at[LONG];
static void norm(const float *a, const float *w, const float *b, float *to) { float m = 0, v = 0; for (int i = 0; i < W; i++) m += a[i]; m /= W; for (int i = 0; i < W; i++) v += (a[i] - m) * (a[i] - m); v = 1 / sqrtf(v / W + 1e-5f); for (int i = 0; i < W; i++) to[i] = (a[i] - m) * v * w[i] + b[i]; }
static float dot(const float *a, const float *b, int n) { float s = 0; for (int i = 0; i < n; i++) s += a[i] * b[i]; return s; }
static float run(const struct Net *t, const int *ids, const int *marks, int n) {
  for (int k = 0; k < n; k++) for (int i = 0; i < W; i++) x[k][i] = t->word[ids[k]][i] + t->mark[marks[k]][i] + t->place[k][i];
  for (int j = 0; j < LAYERS; j++) {
    const struct Layer *l = &t->l[j]; float a[W], b[F];
    for (int k = 0; k < n; k++) { norm(x[k], l->n1, l->n1b, a); for (int i = 0; i < 3 * W; i++) q[k][i] = dot(l->in[i], a, W) + l->inb[i]; }
    for (int k = 0; k < n; k++) {
      memset(a, 0, sizeof a);
      for (int h = 0; h < H; h++) {
        float top = -1e30f, sum = 0; for (int z = 0; z < n; z++) { at[z] = dot(q[k] + h * D, q[z] + W + h * D, D) / sqrtf(D); if (at[z] > top) top = at[z]; }
        for (int z = 0; z < n; z++) sum += at[z] = expf(at[z] - top);
        for (int z = 0; z < n; z++) { float p = at[z] / sum; for (int i = 0; i < D; i++) a[h * D + i] += p * q[z][2 * W + h * D + i]; }
      }
      for (int i = 0; i < W; i++) y[k][i] = x[k][i] + dot(l->out[i], a, W) + l->outb[i];
    }
    for (int k = 0; k < n; k++) {
      norm(y[k], l->n2, l->n2b, a); for (int i = 0; i < F; i++) { float v = dot(l->up[i], a, W) + l->upb[i]; b[i] = .5f * v * (1 + erff(v * .70710678f)); }
      for (int i = 0; i < W; i++) x[k][i] = y[k][i] + dot(l->down[i], b, F) + l->downb[i];
    }
  }
  float e[2 * W]; memcpy(e, x[0], sizeof x[0]); for (int i = 0; i < W; i++) { float s = 0; for (int k = 0; k < n; k++) s += x[k][i]; e[W + i] = s / n; }
  return 1 / (1 + expf(-(dot(t->end, e, 2 * W) + t->endb)));
}
static float half(uint16_t h) { int e = h >> 10 & 31, m = h & 1023; float v = e ? ldexpf(1 + m / 1024.f, e - 15) : ldexpf(m / 1024.f, -14); return h >> 15 ? -v : v; }
int main(int c, char **v) {
  size_t each = sizeof(struct Net) / 4, all = each * NETS; FILE *f = c > 1 ? fopen(v[1], "rb") : NULL; uint16_t *r = malloc(all * 2 + 2); N = malloc(all * 4);
  if (!f || !r || !N || fread(r, 2, all + 1, f) != all) { fputs("the numbers of the network are missing or have another size\n", stderr); return 2; }
  for (size_t i = 0; i < all; i++) ((float *)N)[i] = half(r[i]);
  for (int n; scanf("%d", &n) == 1;) {
    static int ids[LONG], marks[LONG]; if (n < 1 || n > LONG) return 3;
    for (int i = 0; i < n; i++) if (scanf("%d", ids + i) != 1 || ids[i] < 0 || ids[i] >= WORDS) return 3;
    for (int i = 0; i < n; i++) if (scanf("%d", marks + i) != 1 || marks[i] < 0 || marks[i] > 5) return 3;
    float s = 0; for (int t = 0; t < NETS; t++) s += run(N + t, ids, marks, n); printf("%.6f\n", s / NETS); fflush(stdout);
  }
  return 0;
}
