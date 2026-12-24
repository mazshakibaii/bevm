/* Thin adapter from blst and c-kzg to pairing.blood, which owns gas, lengths, padding and field range. */
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "blst.h"
#include "ckzg.h"

enum { INVALID = -1, HOST = -3 };

/* c-kzg's trusted_setup.txt, embedded by build.sh. */
extern const char bevm_pairing_setup[], bevm_pairing_setup_end[];

/* An Fp is 16 zero bytes, then 48 big endian. A point at infinity is all zeros, as in blst. */
static void g1_read(blst_p1_affine *p, const uint8_t *in) {
    blst_fp_from_bendian(&p->x, in + 16);
    blst_fp_from_bendian(&p->y, in + 80);
}

static void g2_read(blst_p2_affine *p, const uint8_t *in) {
    blst_fp_from_bendian(&p->x.fp[0], in + 16);
    blst_fp_from_bendian(&p->x.fp[1], in + 80);
    blst_fp_from_bendian(&p->y.fp[0], in + 144);
    blst_fp_from_bendian(&p->y.fp[1], in + 208);
}

static int g1_on_curve(const blst_p1_affine *p) { return blst_p1_affine_is_inf(p) || blst_p1_affine_on_curve(p); }
static int g2_on_curve(const blst_p2_affine *p) { return blst_p2_affine_is_inf(p) || blst_p2_affine_on_curve(p); }
static int g1_in_group(const blst_p1_affine *p) { return blst_p1_affine_is_inf(p) || (blst_p1_affine_on_curve(p) && blst_p1_affine_in_g1(p)); }
static int g2_in_group(const blst_p2_affine *p) { return blst_p2_affine_is_inf(p) || (blst_p2_affine_on_curve(p) && blst_p2_affine_in_g2(p)); }

static int32_t g1_write(uint8_t *out, const blst_p1 *p) {
    memset(out, 0, 128);
    if (!blst_p1_is_inf(p)) {
        blst_p1_affine a;
        blst_p1_to_affine(&a, p);
        blst_bendian_from_fp(out + 16, &a.x);
        blst_bendian_from_fp(out + 80, &a.y);
    }
    return 128;
}

static int32_t g2_write(uint8_t *out, const blst_p2 *p) {
    memset(out, 0, 256);
    if (!blst_p2_is_inf(p)) {
        blst_p2_affine a;
        blst_p2_to_affine(&a, p);
        blst_bendian_from_fp(out + 16, &a.x.fp[0]);
        blst_bendian_from_fp(out + 80, &a.x.fp[1]);
        blst_bendian_from_fp(out + 144, &a.y.fp[0]);
        blst_bendian_from_fp(out + 208, &a.y.fp[1]);
    }
    return 256;
}

/* ADD needs points on the curve, MSM and pairing need them in the subgroup. */
#define GROUP(g, P, SIZE)                                                                         \
    static int32_t g##_sum(const uint8_t *in, uint8_t *out) {                                     \
        P##_affine a, b;                                                                          \
        P x, y;                                                                                   \
        g##_read(&a, in);                                                                         \
        g##_read(&b, in + SIZE);                                                                  \
        if (!g##_on_curve(&a) || !g##_on_curve(&b)) return INVALID;                               \
        P##_from_affine(&x, &a);                                                                  \
        P##_from_affine(&y, &b);                                                                  \
        P##_add_or_double(&x, &x, &y);                                                            \
        return g##_write(out, &x);                                                                \
    }                                                                                             \
    static int32_t g##_msm(const uint8_t *in, size_t n, uint8_t *out) {                           \
        int32_t done = HOST;                                                                      \
        size_t used = 0;                                                                          \
        P sum;                                                                                    \
        P##_affine *points = calloc(n, sizeof *points);                                           \
        blst_scalar *scalars = calloc(n, sizeof *scalars);                                        \
        limb_t *scratch = malloc(P##s_mult_pippenger_scratch_sizeof(n));                          \
        if (!points || !scalars || !scratch) goto end;                                            \
        for (size_t i = 0; i < n; i++, in += SIZE + 32) {                                         \
            g##_read(&points[used], in);                                                          \
            if (!g##_in_group(&points[used])) { done = INVALID; goto end; }                       \
            /* Reduces modulo the group order. Skip zero terms. */                                \
            if (blst_scalar_from_be_bytes(&scalars[used], in + SIZE, 32) &&                       \
                !P##_affine_is_inf(&points[used])) used++;                                        \
        }                                                                                         \
        memset(&sum, 0, sizeof sum);                                                              \
        if (used) {                                                                               \
            const P##_affine *ps[2] = {points, NULL};                                             \
            const byte *ss[2] = {scalars[0].b, NULL};                                             \
            P##s_mult_pippenger(&sum, ps, used, ss, 255, scratch);                                \
        }                                                                                         \
        done = g##_write(out, &sum);                                                              \
    end:                                                                                          \
        free(points);                                                                             \
        free(scalars);                                                                            \
        free(scratch);                                                                            \
        return done;                                                                              \
    }

GROUP(g1, blst_p1, 128)
GROUP(g2, blst_p2, 256)

static int32_t pairing(const uint8_t *in, size_t n, uint8_t *out) {
    blst_fp12 product = *blst_fp12_one(), term;
    for (size_t i = 0; i < n; i++, in += 384) {
        blst_p1_affine p;
        blst_p2_affine q;
        g1_read(&p, in);
        g2_read(&q, in + 128);
        if (!g1_in_group(&p) || !g2_in_group(&q)) return INVALID;
        if (blst_p1_affine_is_inf(&p) || blst_p2_affine_is_inf(&q)) continue;
        blst_miller_loop(&term, &q, &p);
        blst_fp12_mul(&product, &product, &term);
    }
    blst_final_exp(&product, &product);
    memset(out, 0, 32);
    out[31] = blst_fp12_is_one(&product);
    return 32;
}

static KZGSettings settings;
static int settings_ready;
static pthread_once_t settings_once = PTHREAD_ONCE_INIT;

static void settings_load(void) {
    FILE *f = fmemopen((void *)bevm_pairing_setup, (size_t)(bevm_pairing_setup_end - bevm_pairing_setup), "r");
    if (!f) return;
    settings_ready = load_trusted_setup_file(&settings, f, 0) == C_KZG_OK;
    fclose(f);
}

/* versioned hash, z, y, commitment, proof. Writes nothing. */
static int32_t kzg(const uint8_t *in) {
    Bytes32 z, y;
    Bytes48 commitment, proof;
    bool ok;
    pthread_once(&settings_once, settings_load);
    if (!settings_ready) return HOST;
    memcpy(z.bytes, in + 32, 32);
    memcpy(y.bytes, in + 64, 32);
    memcpy(commitment.bytes, in + 96, 48);
    memcpy(proof.bytes, in + 144, 48);
    switch (verify_kzg_proof(&ok, &commitment, &z, &y, &proof, &settings)) {
    case C_KZG_OK: return ok ? 0 : INVALID;
    case C_KZG_BADARGS: return INVALID;
    default: return HOST;
    }
}

int32_t bevm_pairing_sha256(const uint8_t *in, size_t len, uint8_t *out, size_t capacity) {
    if (capacity < 32) return HOST;
    blst_sha256(out, in, len);
    return 32;
}

/* The output length, -1 for an invalid point, field element or proof, -3 for a host fault or a caller's mistake.
 * Charges no gas. */
int32_t bevm_pairing_run(uint32_t address, const uint8_t *in, size_t len, uint8_t *out, size_t capacity) {
    if (!in || !out || capacity < 256) return HOST;
    switch (address) {
    case 0x0a: return len == 192 ? kzg(in) : HOST;
    case 0x0b: return len == 256 ? g1_sum(in, out) : HOST;
    case 0x0c: return len && len % 160 == 0 ? g1_msm(in, len / 160, out) : HOST;
    case 0x0d: return len == 512 ? g2_sum(in, out) : HOST;
    case 0x0e: return len && len % 288 == 0 ? g2_msm(in, len / 288, out) : HOST;
    case 0x0f: return len && len % 384 == 0 ? pairing(in, len / 384, out) : HOST;
    case 0x10: {
        blst_fp u;
        blst_p1 p;
        if (len != 64) return HOST;
        blst_fp_from_bendian(&u, in + 16);
        blst_map_to_g1(&p, &u, NULL);
        return g1_write(out, &p);
    }
    case 0x11: {
        blst_fp2 u;
        blst_p2 p;
        if (len != 128) return HOST;
        blst_fp_from_bendian(&u.fp[0], in + 16);
        blst_fp_from_bendian(&u.fp[1], in + 80);
        blst_map_to_g2(&p, &u, NULL);
        return g2_write(out, &p);
    }
    default: return HOST;
    }
}
