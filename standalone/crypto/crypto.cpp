// Adapters from flat byte strings to libsecp256k1, OpenSSL's libcrypto and evmone's BLAKE2b. No EVM rules and no gas.
// Each returns 1 when done or valid, 0 when the libraries reject the values and -1 when the host failed.
#include "blake2b.hpp"

#include <cstring>
#include <openssl/bn.h>
#include <openssl/ec.h>
#include <openssl/ecdsa.h>
#include <openssl/err.h>
#include <openssl/obj_mac.h>
#include <openssl/ripemd.h>
#include <openssl/sha.h>
#include <secp256k1_recovery.h>

namespace {
constexpr int32_t DONE = 1, INVALID = 0, FAULT = -1;

/// Without this libcrypto reads the machine's openssl.cnf.
bool ready() { return OPENSSL_init_crypto(OPENSSL_INIT_NO_LOAD_CONFIG, nullptr) == 1; }

struct Num {
    BIGNUM* n;
    Num() : n(BN_new()) {}
    Num(const uint8_t* p, size_t len) : n(BN_bin2bn(p, static_cast<int>(len), nullptr)) {}
    ~Num() { BN_free(n); }
    Num(const Num&) = delete;
};

/// Whether libcrypto refused the values: a key off the curve, or a signature whose point is infinity, for which
/// ECDSA_do_verify returns its error code. Any other first error, such as no memory, is a fault.
int32_t refused() {
    const unsigned long e = ERR_peek_error();
    if (ERR_GET_LIB(e) != ERR_LIB_EC) return FAULT;
    switch (ERR_GET_REASON(e)) {
    case EC_R_POINT_IS_NOT_ON_CURVE:
    case EC_R_COORDINATES_OUT_OF_RANGE:
    case EC_R_POINT_AT_INFINITY: return INVALID;
    default: return FAULT;
    }
}

/// `in` is digest, r, s, x and y, 32 bytes each.
int32_t p256(const uint8_t* in, EC_KEY* key, ECDSA_SIG* sig) {
    const Num x(in + 96, 32), y(in + 128, 32);
    BIGNUM* r = BN_bin2bn(in + 32, 32, nullptr);
    BIGNUM* s = BN_bin2bn(in + 64, 32, nullptr);
    if (!key || !sig || !x.n || !y.n || !r || !s || ECDSA_SIG_set0(sig, r, s) != 1) {
        BN_free(r);
        BN_free(s);
        return FAULT;
    }
    if (EC_KEY_set_public_key_affine_coordinates(key, x.n, y.n) != 1) return refused();
    const int answer = ECDSA_do_verify(in, 32, sig, key);
    return answer < 0 ? refused() : answer;
}
}  // namespace

extern "C" {

int32_t bevm_crypto_sha256(const uint8_t* in, size_t len, uint8_t* out, size_t out_len) {
    SHA256_CTX c;
    if (out_len != 32 || !ready()) return FAULT;
    return SHA256_Init(&c) == 1 && SHA256_Update(&c, in, len) == 1 && SHA256_Final(out, &c) == 1 ? DONE : FAULT;
}

int32_t bevm_crypto_ripemd160(const uint8_t* in, size_t len, uint8_t* out, size_t out_len) {
    RIPEMD160_CTX c;
    if (out_len != 20 || !ready()) return FAULT;
    return RIPEMD160_Init(&c) == 1 && RIPEMD160_Update(&c, in, len) == 1 && RIPEMD160_Final(out, &c) == 1 ? DONE : FAULT;
}

/// base ** exp % mod in as many bytes as `mod`, which is not zero.
int32_t bevm_crypto_modexp(const uint8_t* base, size_t base_len, const uint8_t* exp, size_t exp_len, const uint8_t* mod,
    size_t mod_len, uint8_t* out, size_t out_len) {
    constexpr size_t MOST = 1024;
    if (base_len > MOST || exp_len > MOST || mod_len > MOST || out_len != mod_len || !ready()) return FAULT;
    const Num b(base, base_len), e(exp, exp_len), m(mod, mod_len), r;
    BN_CTX* ctx = BN_CTX_new();
    const bool ok = ctx && b.n && e.n && m.n && r.n && BN_mod_exp(r.n, b.n, e.n, m.n, ctx) == 1 &&
        BN_bn2binpad(r.n, out, static_cast<int>(out_len)) >= 0;
    BN_CTX_free(ctx);
    ERR_clear_error();
    return ok ? DONE : FAULT;
}

/// EIP-152's 213 bytes. The flag is 0 or 1.
int32_t bevm_crypto_blake2f(const uint8_t* in, size_t len, uint8_t* out, size_t out_len) {
    static_assert(__BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__);
    if (len != 213 || out_len != 64) return FAULT;
    uint32_t rounds;
    uint64_t h[8], m[16], t[2];
    std::memcpy(&rounds, in, 4);
    std::memcpy(h, in + 4, 64);
    std::memcpy(m, in + 68, 128);
    std::memcpy(t, in + 196, 16);
    evmone::crypto::blake2b_compress(__builtin_bswap32(rounds), h, m, t, in[212] == 1);
    std::memcpy(out, h, 64);
    return DONE;
}

int32_t bevm_crypto_p256(const uint8_t* in, size_t len) {
    if (len != 160 || !ready()) return FAULT;
    ERR_clear_error();
    EC_KEY* key = EC_KEY_new_by_curve_name(NID_X9_62_prime256v1);
    ECDSA_SIG* sig = ECDSA_SIG_new();
    const int32_t answer = p256(in, key, sig);
    ECDSA_SIG_free(sig);
    EC_KEY_free(key);
    ERR_clear_error();
    return answer;
}

/// The public key's x and y. `compact` is r and s. A high s is valid here.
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
    std::memcpy(out, full + 1, 64);
    return DONE;
}
}
