
#define TSF_IMPLEMENTATION
#include "../third_party/tinysoundfont/tsf.h"

#include <cstdint>
#include <cstring>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

namespace
{
using Bytes = std::vector<unsigned char>;

void u16(Bytes& out, std::uint16_t value)
{
    out.push_back(static_cast<unsigned char>(value));
    out.push_back(static_cast<unsigned char>(value >> 8));
}

void u32(Bytes& out, std::uint32_t value)
{
    for (int i = 0; i != 4; ++i) out.push_back(static_cast<unsigned char>(value >> (i * 8)));
}

void text(Bytes& out, const char* value, std::size_t width)
{
    const auto length = std::strlen(value);
    for (std::size_t i = 0; i != width; ++i)
        out.push_back(i < length ? static_cast<unsigned char>(value[i]) : 0);
}

void append(Bytes& into, const Bytes& part)
{
    into.insert(into.end(), part.begin(), part.end());
}

void chunk(Bytes& out, const char* id, const Bytes& payload)
{
    append(out, Bytes(id, id + 4));
    u32(out, static_cast<std::uint32_t>(payload.size()));
    append(out, payload);
    if (payload.size() & 1u) out.push_back(0);
}

void list(Bytes& out, const char* type, const Bytes& children)
{
    Bytes payload(type, type + 4);
    append(payload, children);
    chunk(out, "LIST", payload);
}

Bytes valid_sf2()
{
    Bytes info, sdta, pdta, payload, out;
    Bytes phdr, pbag(0), pmod(10), pgen, inst, ibag(0), imod(10), igen, shdr, samples;

    text(phdr, "AuditPreset", 20); u16(phdr, 0); u16(phdr, 0); u16(phdr, 0);
    u32(phdr, 0); u32(phdr, 0); u32(phdr, 0);
    text(phdr, "EOP", 20); u16(phdr, 0); u16(phdr, 0); u16(phdr, 1);
    u32(phdr, 0); u32(phdr, 0); u32(phdr, 0);
    u16(pbag, 0); u16(pbag, 0); u16(pbag, 1); u16(pbag, 0);
    u16(pgen, 41); u16(pgen, 0); u16(pgen, 0); u16(pgen, 0);
    text(inst, "AuditInstrument", 20); u16(inst, 0);
    text(inst, "EOI", 20); u16(inst, 1);
    u16(ibag, 0); u16(ibag, 0); u16(ibag, 1); u16(ibag, 0);
    u16(igen, 53); u16(igen, 0); u16(igen, 0); u16(igen, 0);
    text(shdr, "AuditSample", 20); u32(shdr, 0); u32(shdr, 4); u32(shdr, 0); u32(shdr, 4);
    u32(shdr, 44100); shdr.push_back(60); shdr.push_back(0); u16(shdr, 0); u16(shdr, 1);
    text(shdr, "EOS", 20); u32(shdr, 0); u32(shdr, 0); u32(shdr, 0); u32(shdr, 0);
    u32(shdr, 0); shdr.push_back(0); shdr.push_back(0); u16(shdr, 0); u16(shdr, 0);

    u16(samples, 0); u16(samples, 1000); u16(samples, static_cast<std::uint16_t>(-1000)); u16(samples, 0);
    chunk(sdta, "smpl", samples);
    chunk(pdta, "phdr", phdr); chunk(pdta, "pbag", pbag); chunk(pdta, "pmod", pmod);
    chunk(pdta, "pgen", pgen); chunk(pdta, "inst", inst); chunk(pdta, "ibag", ibag);
    chunk(pdta, "imod", imod); chunk(pdta, "igen", igen); chunk(pdta, "shdr", shdr);
    list(payload, "sdta", sdta); list(payload, "pdta", pdta);
    append(out, Bytes("RIFF", "RIFF" + 4)); u32(out, static_cast<std::uint32_t>(payload.size() + 4));
    append(out, Bytes("sfbk", "sfbk" + 4)); append(out, payload);
    return out;
}

std::size_t find_chunk(const Bytes& data, const char* id)
{
    for (std::size_t i = 0; i + 4 <= data.size(); ++i)
        if (std::memcmp(data.data() + i, id, 4) == 0) return i;
    return data.size();
}

void set_u16(Bytes& data, std::size_t offset, std::uint16_t value)
{
    data[offset] = static_cast<unsigned char>(value);
    data[offset + 1] = static_cast<unsigned char>(value >> 8);
}

void set_u32(Bytes& data, std::size_t offset, std::uint32_t value)
{
    for (int i = 0; i != 4; ++i) data[offset + i] = static_cast<unsigned char>(value >> (i * 8));
}

bool rejected(const Bytes& data)
{
    tsf* font = tsf_load_memory(data.data(), static_cast<int>(data.size()));
    if (!font) return true;
    tsf_close(font);
    return false;
}

bool check(bool condition, const char* name)
{
    if (!condition) std::cerr << "FAILED: " << name << '\n';
    return condition;
}

bool load_trusted(const char* path)
{
    tsf* font = tsf_load_filename(path);
    if (!font)
    {
        std::cerr << "FAILED to load trusted bundled SF2: " << path << '\n';
        return false;
    }
    const bool valid = tsf_get_presetcount(font) > 0;
    tsf_close(font);
    return valid;
}
}

int main(int argc, char** argv)
{
    bool ok = true;
    const Bytes good = valid_sf2();
    tsf* valid = tsf_load_memory(good.data(), static_cast<int>(good.size()));
    ok &= check(valid != nullptr, "minimal valid SF2 loads");
    if (valid) tsf_close(valid);

    Bytes malformed = good;
    const auto phdr = find_chunk(malformed, "phdr");
    const auto pbag = find_chunk(malformed, "pbag");
    const auto inst = find_chunk(malformed, "inst");
    const auto ibag = find_chunk(malformed, "ibag");
    const auto igen = find_chunk(malformed, "igen");
    const auto shdr = find_chunk(malformed, "shdr");
    ok &= check(phdr < good.size() && pbag < good.size() && inst < good.size() && ibag < good.size() && igen < good.size() && shdr < good.size(), "fixture tables present");

    malformed = good; set_u16(malformed, phdr + 8 + 24, 0xffff); ok &= check(rejected(malformed), "out-of-range preset bag index rejected");
    malformed = good; set_u16(malformed, pbag + 8, 0xffff); ok &= check(rejected(malformed), "out-of-range generator index rejected");
    malformed = good; set_u16(malformed, inst + 8 + 20, 0xffff); ok &= check(rejected(malformed), "out-of-range instrument bag index rejected");
    malformed = good; set_u16(malformed, ibag + 8, 0xffff); ok &= check(rejected(malformed), "out-of-range instrument generator index rejected");
    malformed = good; set_u16(malformed, igen + 8 + 2, 0xffff); ok &= check(rejected(malformed), "invalid cross-table sample reference rejected");
    malformed = good; set_u32(malformed, phdr + 4, 0xffffffffu); ok &= check(rejected(malformed), "oversized record table rejected");
    malformed = good; set_u32(malformed, 4, 0xffffffffu); ok &= check(rejected(malformed), "overflow-sized RIFF rejected");
    malformed = good; malformed.resize(malformed.size() - 3); ok &= check(rejected(malformed), "truncated file rejected");
    malformed = good; set_u32(malformed, phdr + 4, 0); ok &= check(rejected(malformed), "empty required table rejected");
    malformed = good; set_u32(malformed, shdr + 8 + 20 + 4, 0xffffffffu); ok &= check(rejected(malformed), "out-of-file sample boundary rejected");
    malformed = good; set_u16(malformed, pbag + 8 + 4, 0); ok &= check(rejected(malformed), "invalid terminal generator index rejected");
    for (std::size_t length = 0; length < good.size(); ++length)
    {
        if (length > 96 && length + 32 < good.size()) continue;
        Bytes truncated(good.begin(), good.begin() + length);
        ok &= check(rejected(truncated), "truncated prefix rejected");
    }

    if (argc > 1) ok &= check(load_trusted(argv[1]), "bundled upright piano loads");
    if (argc > 2) ok &= check(load_trusted(argv[2]), "bundled GM SoundFont loads");
    if (!ok) return 1;
    std::cout << "TinySoundFont parser security checks passed\n";
    return 0;
}
