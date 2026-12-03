#!/usr/bin/env python3
"""Patch upstream S2TC cache freshness to fingerprint the complete package set."""
from pathlib import Path

ROOT = Path("upstream")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)


def main() -> None:
    converter_path = ROOT / "android/texconv/s2texconv.cpp"
    header_path = ROOT / "android/texconv/s2tc.h"
    api_path = ROOT / "android/texconv/s2texconv.h"
    if not converter_path.is_file() or not header_path.is_file() or not api_path.is_file():
        raise SystemExit("Pinned upstream texture converter sources are missing")

    converter = converter_path.read_text(encoding="utf-8")
    old_signature = """uint64_t packages_signature(const Source &source)
{
    const char *probe = texture_probe(source);
    PackageFile file(source, join(source.game, probe));
    uint64_t crc = file.file.fd < 0 && file.entry ? file.entry->crc : 0;
    return s2tc_xxh64(probe, strlen(probe), file.size ^ (crc << 32));
}"""
    new_signature = """uint64_t packages_signature(const Source &source, const std::vector<std::string> &files)
{
    /* Fingerprint every package considered by the converter. The old
       single-probe signature missed changed/additional EP packages and could
       incorrectly accept a stale cache. Metadata avoids reading package bytes
       during a warm-cache check. */
    static const char tag[] = "S2TC-PACKAGE-SET-V2";
    uint64_t signature = s2tc_xxh64(tag, sizeof tag - 1, 0x533254435041434Bull);
    const uint64_t count = static_cast<uint64_t>(files.size());
    signature = s2tc_xxh64(&count, sizeof count, signature);

    size_t root_length = source.game.size();
    while (root_length && source.game[root_length - 1] == '/') --root_length;
    for (const std::string &path : files) {
        size_t relative_at = root_length < path.size() ? root_length : path.size();
        while (relative_at < path.size() && path[relative_at] == '/') ++relative_at;
        const std::string relative = path.substr(relative_at);
        signature = s2tc_xxh64(relative.data(), relative.size(), signature);

        PackageFile file(source, path);
        uint64_t metadata[7] = {};
        metadata[0] = file.valid ? 1u : 0u;
        metadata[1] = file.size;
        if (file.file.fd >= 0) {
            struct stat st{};
            if (fstat(file.file.fd, &st) == 0) {
                metadata[2] = static_cast<uint64_t>(st.st_dev);
                metadata[3] = static_cast<uint64_t>(st.st_ino);
#if defined(__APPLE__)
                metadata[4] = static_cast<uint64_t>(st.st_mtimespec.tv_sec) * 1000000000ull
                    + static_cast<uint64_t>(st.st_mtimespec.tv_nsec);
                metadata[5] = static_cast<uint64_t>(st.st_ctimespec.tv_sec) * 1000000000ull
                    + static_cast<uint64_t>(st.st_ctimespec.tv_nsec);
#else
                metadata[4] = static_cast<uint64_t>(st.st_mtim.tv_sec) * 1000000000ull
                    + static_cast<uint64_t>(st.st_mtim.tv_nsec);
                metadata[5] = static_cast<uint64_t>(st.st_ctim.tv_sec) * 1000000000ull
                    + static_cast<uint64_t>(st.st_ctim.tv_nsec);
#endif
            }
        } else if (file.entry) {
            metadata[6] = file.entry->crc;
        }
        signature = s2tc_xxh64(metadata, sizeof metadata, signature);
    }
    return signature ? signature : 1ull;
}"""
    converter = replace_once(converter, old_signature, new_signature,
                             "fingerprint the complete game package set")
    converter = replace_once(converter,
        "uint64_t signature = packages_signature(source);",
        "uint64_t signature = packages_signature(source, files);",
        "reuse conversion package inventory for cache signature")
    converter = replace_once(converter,
        """    begin(S2TEXCONV_SCANNING);
    *out = s2texconv_status{};""",
        """    begin(S2TEXCONV_SCANNING);
    cancelled = false;
    *out = s2texconv_status{};""",
        "reset converter cancellation before cache scan")
    converter = replace_once(converter,
        """        if (h.signature == packages_signature(source)) {""",
        """        std::vector<std::string> files = game_packages(source);
        if (cancelled) return fail("Package inventory was cancelled during cache validation");
        const uint64_t current_signature = packages_signature(source, files);
        if (h.signature == current_signature) {""",
        "validate warm cache against every game package")

    converter = replace_once(converter,
        """    const std::string &game = source.game;
    begin(S2TEXCONV_SCANNING);
    cancelled = false;
    *out = s2texconv_status{};
    PackageIndex p;
    std::string why;
    const char *probe = texture_probe(source);
    if (!read_index(source, join(game, probe), p, why))
        return fail("Cannot read %s: %s", probe, why.c_str());
    for (const Entry &e : p.textures) out->textures += e.type == TYPE_TXTR;
    out->bytes = p.bytes;
    s2tc_header h;""",
        """    /* iOS needs cache validity, not the launcher's texture-count statistics.
       Avoid parsing the large probe-package index during cache checks. */
    begin(S2TEXCONV_SCANNING);
    cancelled = false;
    *out = s2texconv_status{};
    s2tc_header h;""",
        "skip the unnecessary probe package index parse during iOS cache validation")

    converter = replace_once(converter,
        """/* shortcut: sample this texture bank for availability and freshness; conversion alone scans all packages. */
const char *probe_package = "Base/TSData/Res/Sims3D/Objects06.package";

const char *texture_probe(const Source &source)
{
    PackageFile legacy(source, join(source.game, probe_package));
    return legacy.valid ? probe_package : "TSData/Res/3D/Objects06.package";
}

""",
        "",
        "remove the iOS-only probe package index helper")

    header = header_path.read_text(encoding="utf-8")
    header = replace_once(header, "#define S2TC_VERSION 1u", "#define S2TC_VERSION 2u",
                          "invalidate caches made with a single-package signature")
    header = replace_once(header,
        "uint64_t signature;                           /* of the game's package files (sizes, names) */",
        "uint64_t signature;                           /* fingerprint of every game package */",
        "document full package-set signature")
    api = api_path.read_text(encoding="utf-8")
    api = replace_once(api,
        "int stale;                        /* a conversion exists but the sampled package changed since */",
        "int stale;                        /* a conversion exists but the package-set signature changed */",
        "document full package-set cache validation")

    converter_path.write_text(converter, encoding="utf-8", newline="\n")
    header_path.write_text(header, encoding="utf-8", newline="\n")
    api_path.write_text(api, encoding="utf-8", newline="\n")
    print("PASS: S2TC v2 fingerprints every game package; cache checks skip probe-index parsing")


if __name__ == "__main__":
    main()
