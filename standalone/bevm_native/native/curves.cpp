// Calls evmone's BN254 library. Gas, padding and length rules are in curves.blood.
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <evmone_precompiles/bn254.hpp>
#include <exception>
#include <utility>
#include <vector>

namespace bn = evmone::crypto::bn254;

namespace
{
constexpr int32_t INVALID = -1, HOST_ERROR = -3;

std::span<const uint8_t, 64> point(const uint8_t* in) { return std::span<const uint8_t, 64>{in, 64}; }

std::optional<bn::AffinePoint> g1(const uint8_t* in)
{
    const auto p = bn::AffinePoint::from_bytes(point(in));
    return p && bn::validate(*p) ? p : std::nullopt;
}

// EIP-197 puts the imaginary part first.
std::optional<bn::Fq2> fq2(const uint8_t* in)
{
    const auto im = bn::Fq::from_bytes(point(in).first<32>());
    const auto re = bn::Fq::from_bytes(point(in).last<32>());
    if (!im || !re)
        return std::nullopt;
    return bn::Fq2({*re, *im});
}

int32_t store(const bn::AffinePoint& p, uint8_t* out)
{
    p.to_bytes(std::span<uint8_t, 64>{out, 64});
    return 64;
}

int32_t pairing(const uint8_t* in, size_t len, uint8_t* out)
{
    std::vector<std::pair<bn::AffinePoint, bn::ExtPoint>> pairs;
    pairs.reserve(len / 192);
    for (size_t at = 0; at < len; at += 192)
    {
        const auto p = g1(in + at);
        const auto x = fq2(in + at + 64), y = fq2(in + at + 128);
        if (!p || !x || !y)
            return INVALID;
        pairs.emplace_back(*p, bn::ExtPoint{*x, *y});
    }
    // Checks that each second point is on the curve and in its subgroup.
    const auto one = bn::pairing_check(pairs);
    if (!one)
        return INVALID;
    std::memset(out, 0, 32);
    out[31] = *one;
    return 32;
}
}  // namespace

// Ends the process after an uncaught exception. The one in libstdc++ also prints its type, which takes GCC's demangler
// and its licence terms into the archive.
void __gnu_cxx::__verbose_terminate_handler()
{
    std::abort();
}

// Returns the output length, -1 for an invalid point or -3 for a host error.
// `in` holds exactly 128 bytes for 6, 96 for 7 and whole pairs of 192 for 8. `out` has room for 64.
extern "C" int32_t bevm_curves_run(uint32_t address, const uint8_t* in, size_t len, uint8_t* out, size_t room) noexcept
{
    if (room < 64)
        return HOST_ERROR;
    try
    {
        if (address == 6 && len == 128)
        {
            const auto p = g1(in), q = g1(in + 64);
            return p && q ? store(evmone::crypto::ecc::add_affine(*p, *q), out) : INVALID;
        }
        if (address == 7 && len == 96)
        {
            const auto p = g1(in);
            return p ? store(bn::mul(*p, intx::be::unsafe::load<intx::uint256>(in + 64)), out) : INVALID;
        }
        if (address == 8 && len % 192 == 0)
            return pairing(in, len, out);
    }
    catch (const std::exception&)
    {
    }
    return HOST_ERROR;
}
