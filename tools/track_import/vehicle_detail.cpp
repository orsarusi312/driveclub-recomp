// SPDX-License-Identifier: GPL-2.0-or-later
// Apply the launcher's own-car setting only in a newly created experiment folder.
#include "../../launcher/graphics.h"
#include <cstdio>
#include <cwchar>
#include <filesystem>

int wmain(int argc, wchar_t** argv) {
    if (argc != 4) return 2;
    const std::filesystem::path out(argv[3]);
    std::error_code ec;
    if (!out.is_absolute() || out.filename() != "graphics" ||
        !std::filesystem::create_directory(out, ec)) {
        std::fputs("Expected a fresh absolute graphics directory\n", stderr);
        return 1;
    }
    GraphicsChoice settings;
    settings.own_car = true;
    bool active = false;
    const auto error = BuildGraphics(argv[1], argv[2], argv[3], settings, active);
    if (!error.empty() || !active) {
        std::fwprintf(stderr, L"Full detail failed: %ls\n", error.c_str());
        return 1;
    }
    return 0;
}
