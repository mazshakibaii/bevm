// Recover the keys of the records of cases.py on stdin.
//   recover check   prints one line for each record: 1 and the key, or the refusal
//   recover N       one untimed pass, then N timed ones. Every record must have a key, and the last pass is checked after the timer
// With -DARCHIVE the function comes from libbevm_native.a. Otherwise it is the same code as in crypto.cpp.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

int32_t bevm_recover(const uint8_t* digest, size_t digest_len, const uint8_t* compact, size_t compact_len, uint8_t parity,
    uint8_t* out, size_t out_len);

#ifndef ARCHIVE
#include <secp256k1_recovery.h>
enum { DONE = 1, INVALID = 0, FAULT = -1 };
int32_t bevm_recover(const uint8_t* digest, size_t digest_len, const uint8_t* compact, size_t compact_len, uint8_t parity,
    uint8_t* out, size_t out_len) {
    if (digest_len != 32 || compact_len != 64 || out_len != 64) return FAULT;
    if (parity > 1) return INVALID;
    const secp256k1_context* ctx = secp256k1_context_static;
    secp256k1_ecdsa_recoverable_signature sig;
    secp256k1_pubkey key;
    if (!secp256k1_ecdsa_recoverable_signature_parse_compact(ctx, &sig, compact, parity)) return INVALID;
    if (!secp256k1_ecdsa_recover(ctx, &key, &sig, digest)) return INVALID;
    uint8_t full[65];
    size_t size = sizeof full;
    if (!secp256k1_ec_pubkey_serialize(ctx, full, &size, &key, SECP256K1_EC_UNCOMPRESSED) || size != 65) return FAULT;
    memcpy(out, full + 1, 64);
    return DONE;
}
#endif

enum { RECORD = 162, MOST = 1024 };
static uint8_t in[RECORD * MOST + 1], out[64 * MOST];

static int32_t one(size_t i) {
    const uint8_t* r = in + RECORD * i;
    return bevm_recover(r, 32, r + 32, 64, r[96], out + 64 * i, 64);
}

__attribute__((noinline)) static int pass(size_t count) {
    int done = 0;
    for (size_t i = 0; i < count; i++) done += one(i) == 1;
    return done;
}

static uint64_t now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000000u + (uint64_t)t.tv_nsec;
}

int main(int argc, char** argv) {
    const size_t size = fread(in, 1, sizeof in, stdin), count = size / RECORD;
    if (argc != 2 || !size || size % RECORD || count > MOST) return 2;
    if (!strcmp(argv[1], "check")) {
        for (size_t i = 0; i < count; i++) {
            const int32_t answer = one(i);
            printf("%d ", answer);
            for (int k = 0; answer == 1 && k < 64; k++) printf("%02x", out[64 * i + k]);
            puts("");
        }
        return 0;
    }
    const long passes = atol(argv[1]);
    if (passes < 1 || pass(count) != (int)count) return 1;
    int bad = 0;
    const uint64_t start = now();
    for (long n = 0; n < passes; n++) bad |= pass(count) != (int)count;
    const uint64_t end = now();
    for (size_t i = 0; i < count; i++) bad |= memcmp(out + 64 * i, in + RECORD * i + 98, 64) != 0;
    if (bad) return 1;
    printf("{\"elapsedNs\":%llu,\"iterations\":%ld,\"signatures\":%zu}\n", (unsigned long long)(end - start), passes, count);
    return 0;
}
