#pragma once

#include <cstdint>

namespace actiongrid::abi {

enum class LauncherAbiProfile : uint8_t {
    kUnknown,
    kLegacy7653,
    kLegacy7722,
    kLegacy7748,
    kCurrent8565,
    kCurrent8584,
    kCurrent8593,
    kCurrent9239,
    kCurrent9259,
    kCurrent803311,
    kCurrent8031029,
    kCurrent8031383,
};

struct ElfFingerprint {
    uint64_t first = 0;
    uint64_t second = 0;
    bool valid = false;
};

struct KnownFingerprint {
    uint64_t first;
    uint64_t second;
};

// PT_NOTE/.comment are excluded. Build IDs and Dart-only updates are not ABI gates.
constexpr KnownFingerprint kSystemPrivateFingerprint{
        0x5b7a19c56d7704c7ULL, 0xf5c729612d74d0deULL};
constexpr KnownFingerprint kSystem402PrivateFingerprint{
        0xfdec3724a5b7f9d5ULL, 0xa5b845a0ae960840ULL};
constexpr KnownFingerprint kSystem402AidlFingerprint{
        0xdf5bb792ca6058d4ULL, 0xa2ed6905b88822bdULL};
constexpr KnownFingerprint kSystem402UiFingerprint{
        0xe8e43e1723c00c89ULL, 0xf6e0829bf3011c58ULL};
constexpr KnownFingerprint kSystem408PrivateFingerprint{
        0x1596eb368380005cULL, 0xdf0c6df9f5699a45ULL};
constexpr KnownFingerprint kSystem408AidlFingerprint{
        0xc984eb488e22d70dULL, 0xc8f9b74623951a78ULL};
constexpr KnownFingerprint kLegacyAidlFingerprint{
        0xd884584d8d3d6fb8ULL, 0xcd7b61ccbcf2dab1ULL};
constexpr KnownFingerprint kCurrentAidlFingerprint{
        0xdaf46dda4c2b40d4ULL, 0xceb378cc00132dc9ULL};
constexpr KnownFingerprint kLegacyUiFingerprint{
        0x06ad928995604d98ULL, 0xe150a44005597071ULL};
constexpr KnownFingerprint kCurrentUiFingerprint{
        0x0447f0269df2c72fULL, 0x98e52e43a1f1887aULL};
constexpr KnownFingerprint kPublicFingerprint{
        0xe3cc5ece19a86f19ULL, 0x68095ade224bb05bULL};
constexpr KnownFingerprint kLegacy7653LauncherFingerprint{
        0x0676d70c1d6227d6ULL, 0xe899ab4db826315eULL};
constexpr KnownFingerprint kLegacy7722LauncherFingerprint{
        0x6aafec65d595b957ULL, 0xd78ecbfd33f5b7afULL};
constexpr KnownFingerprint kLegacy7748LauncherFingerprint{
        0x6018f13c7a9d6274ULL, 0xd0b4054c1d248904ULL};
constexpr KnownFingerprint kLegacy7748FlutterFingerprint{
        0xbf47eb419843a27cULL, 0x13d458eb64bb5168ULL};
constexpr KnownFingerprint kCurrent8565LauncherFingerprint{
        0xd43e8de27a633a7eULL, 0x770a572f4b6ddfc6ULL};
constexpr KnownFingerprint kCurrent8584LauncherFingerprint{
        0x903dbb518fbc909bULL, 0xd492dab28e9324a7ULL};
constexpr KnownFingerprint kCurrent8593LauncherFingerprint{
        0xcbeed432e2b66754ULL, 0x857131b8c64b7be4ULL};
constexpr KnownFingerprint kCurrent9239LauncherFingerprint{
        0x19ea17777ae33aeaULL, 0x537555cbb005ab82ULL};
constexpr KnownFingerprint kCurrent9259LauncherFingerprint{
        0xdf4f541a964839e6ULL, 0xcc68ba6ee00ca80eULL};
constexpr KnownFingerprint kCurrent803311LauncherFingerprint{
        0xc78c1baf8f3f8553ULL, 0xa7f731a99d8d7e53ULL};
constexpr KnownFingerprint kCurrent8031029LauncherFingerprint{
        0x6a48d851705ba141ULL, 0x97fb02e131f55179ULL};
constexpr KnownFingerprint kCurrent8031383LauncherFingerprint{
        0x6b539d6293e1b0b6ULL, 0x7f38d775606a784aULL};

constexpr bool fingerprintMatches(const ElfFingerprint &actual, KnownFingerprint expected) {
    return actual.valid && actual.first == expected.first && actual.second == expected.second;
}

constexpr LauncherAbiProfile launcherAbiProfileForFingerprint(const ElfFingerprint &launcher) {
    if (fingerprintMatches(launcher, kLegacy7653LauncherFingerprint)) {
        return LauncherAbiProfile::kLegacy7653;
    }
    if (fingerprintMatches(launcher, kLegacy7722LauncherFingerprint)) {
        return LauncherAbiProfile::kLegacy7722;
    }
    if (fingerprintMatches(launcher, kLegacy7748LauncherFingerprint)) {
        return LauncherAbiProfile::kLegacy7748;
    }
    if (fingerprintMatches(launcher, kCurrent8565LauncherFingerprint)) {
        return LauncherAbiProfile::kCurrent8565;
    }
    if (fingerprintMatches(launcher, kCurrent8584LauncherFingerprint)) {
        return LauncherAbiProfile::kCurrent8584;
    }
    if (fingerprintMatches(launcher, kCurrent8593LauncherFingerprint)) {
        return LauncherAbiProfile::kCurrent8593;
    }
    if (fingerprintMatches(launcher, kCurrent9239LauncherFingerprint)) {
        return LauncherAbiProfile::kCurrent9239;
    }
    if (fingerprintMatches(launcher, kCurrent9259LauncherFingerprint)) {
        return LauncherAbiProfile::kCurrent9259;
    }
    if (fingerprintMatches(launcher, kCurrent803311LauncherFingerprint)) {
        return LauncherAbiProfile::kCurrent803311;
    }
    if (fingerprintMatches(launcher, kCurrent8031029LauncherFingerprint)) {
        return LauncherAbiProfile::kCurrent8031029;
    }
    if (fingerprintMatches(launcher, kCurrent8031383LauncherFingerprint)) {
        return LauncherAbiProfile::kCurrent8031383;
    }
    return LauncherAbiProfile::kUnknown;
}

constexpr bool isLegacyLauncherProfile(LauncherAbiProfile profile) {
    return profile == LauncherAbiProfile::kLegacy7653
            || profile == LauncherAbiProfile::kLegacy7722
            || profile == LauncherAbiProfile::kLegacy7748;
}

// Home 9239+ announces workspace/Recents transitions; only verified older profiles need fallback.
constexpr bool needsSurfaceTransitionAnnouncement(LauncherAbiProfile profile) {
    return isLegacyLauncherProfile(profile)
            || profile == LauncherAbiProfile::kCurrent8565
            || profile == LauncherAbiProfile::kCurrent8584
            || profile == LauncherAbiProfile::kCurrent8593;
}

// Only verified older launchers need item-count speech. New Home builds speak for themselves.
constexpr bool needsPageAnnouncement(LauncherAbiProfile profile) {
    return isLegacyLauncherProfile(profile)
            || profile == LauncherAbiProfile::kCurrent8565
            || profile == LauncherAbiProfile::kCurrent8584
            || profile == LauncherAbiProfile::kCurrent8593
            || profile == LauncherAbiProfile::kCurrent9239
            || profile == LauncherAbiProfile::kCurrent9259
            || profile == LauncherAbiProfile::kCurrent803311;
}

// Home 1383 and newer handle click sounds themselves, including asynchronous clicks.
constexpr bool needsClickSoundFallback(LauncherAbiProfile profile) {
    return profile == LauncherAbiProfile::kLegacy7748
            || profile == LauncherAbiProfile::kCurrent8565
            || profile == LauncherAbiProfile::kCurrent8584
            || profile == LauncherAbiProfile::kCurrent8593
            || profile == LauncherAbiProfile::kCurrent9239
            || profile == LauncherAbiProfile::kCurrent9259
            || profile == LauncherAbiProfile::kCurrent803311
            || profile == LauncherAbiProfile::kCurrent8031029;
}

constexpr bool isLauncher803(LauncherAbiProfile profile) {
    return profile == LauncherAbiProfile::kCurrent803311
            || profile == LauncherAbiProfile::kCurrent8031029
            || profile == LauncherAbiProfile::kCurrent8031383;
}

constexpr bool knownSystemAbi(const ElfFingerprint &privateFingerprint,
        const ElfFingerprint &aidl, const ElfFingerprint &ui) {
    return (fingerprintMatches(privateFingerprint, kSystemPrivateFingerprint)
            && ((fingerprintMatches(aidl, kLegacyAidlFingerprint)
                    && fingerprintMatches(ui, kLegacyUiFingerprint))
                || (fingerprintMatches(aidl, kCurrentAidlFingerprint)
                    && fingerprintMatches(ui, kCurrentUiFingerprint))))
            || (fingerprintMatches(privateFingerprint, kSystem402PrivateFingerprint)
                    && fingerprintMatches(aidl, kSystem402AidlFingerprint)
                    && fingerprintMatches(ui, kSystem402UiFingerprint))
            || (fingerprintMatches(privateFingerprint, kSystem408PrivateFingerprint)
                    && fingerprintMatches(aidl, kSystem408AidlFingerprint)
                    && fingerprintMatches(ui, kCurrentUiFingerprint));
}

constexpr bool launcherMatchesSystemAbi(LauncherAbiProfile profile,
        const ElfFingerprint &privateFingerprint,
        const ElfFingerprint &aidl, const ElfFingerprint &ui) {
    if (!knownSystemAbi(privateFingerprint, aidl, ui)) return false;
    if (profile == LauncherAbiProfile::kCurrent9259) {
        return fingerprintMatches(aidl, kSystem402AidlFingerprint);
    }
    if (isLauncher803(profile)) {
        return fingerprintMatches(aidl, kSystem408AidlFingerprint);
    }
    if (profile == LauncherAbiProfile::kCurrent8565
            || profile == LauncherAbiProfile::kCurrent8593
            || profile == LauncherAbiProfile::kCurrent9239) {
        return fingerprintMatches(aidl, kCurrentAidlFingerprint);
    }
    if (profile == LauncherAbiProfile::kCurrent8584) {
        // The supplied 8584 launcher is shipped on devices whose loaded
        // accessibility pair is still the legacy HyperOS 4 AIDL/UI build.
        // Its private ABI and public Rust symbols are the verified pair above,
        // so accept that exact legacy pair as well as the current one.
        return fingerprintMatches(aidl, kCurrentAidlFingerprint)
                || (fingerprintMatches(aidl, kLegacyAidlFingerprint)
                    && fingerprintMatches(ui, kLegacyUiFingerprint));
    }
    return isLegacyLauncherProfile(profile) && fingerprintMatches(aidl, kLegacyAidlFingerprint);
}

constexpr bool uses9239Operations(LauncherAbiProfile profile) {
    return profile == LauncherAbiProfile::kCurrent9239 || profile == LauncherAbiProfile::kCurrent9259;
}

constexpr uint32_t batchMoveOperation(LauncherAbiProfile profile) {
    if (profile == LauncherAbiProfile::kCurrent803311) return 875U;
    if (profile == LauncherAbiProfile::kCurrent8031029) return 876U;
    if (profile == LauncherAbiProfile::kCurrent8031383) return 898U;
    if (uses9239Operations(profile)) return 864U;
    if (profile == LauncherAbiProfile::kLegacy7748) return 855U;
    if (profile == LauncherAbiProfile::kCurrent8584
            || profile == LauncherAbiProfile::kCurrent8593) return 858U;
    if (profile == LauncherAbiProfile::kLegacy7653
            || profile == LauncherAbiProfile::kLegacy7722) return 854U;
    return 0U;
}

constexpr uint32_t singleMoveOperation(LauncherAbiProfile profile) {
    if (profile == LauncherAbiProfile::kCurrent8031383) return 871U;
    if (isLauncher803(profile)) return 851U;
    if (uses9239Operations(profile)) return 840U;
    if (profile == LauncherAbiProfile::kCurrent8565) return 833U;
    if (profile == LauncherAbiProfile::kCurrent8584
            || profile == LauncherAbiProfile::kCurrent8593) return 834U;
    return 0U;
}

constexpr uint32_t insertItemOperation(LauncherAbiProfile profile) {
    if (profile == LauncherAbiProfile::kCurrent8031383) return 867U;
    if (isLauncher803(profile)) return 847U;
    if (uses9239Operations(profile)) return 836U;
    if (profile == LauncherAbiProfile::kLegacy7748) return 827U;
    if (profile == LauncherAbiProfile::kCurrent8584
            || profile == LauncherAbiProfile::kCurrent8593) return 830U;
    return 0U;
}

constexpr uint32_t deleteItemOperation(LauncherAbiProfile profile) {
    if (profile == LauncherAbiProfile::kCurrent8031383) return 858U;
    if (isLauncher803(profile)) return 838U;
    if (uses9239Operations(profile)) return 827U;
    if (profile == LauncherAbiProfile::kLegacy7748) return 818U;
    if (profile == LauncherAbiProfile::kCurrent8584
            || profile == LauncherAbiProfile::kCurrent8593) return 821U;
    return 0U;
}

constexpr bool supportsFolderTransactions(LauncherAbiProfile profile) {
    return profile == LauncherAbiProfile::kLegacy7748
            || profile == LauncherAbiProfile::kCurrent8584
            || profile == LauncherAbiProfile::kCurrent8593
            || uses9239Operations(profile)
            || isLauncher803(profile);
}

constexpr uint32_t recentFreeformOperation(LauncherAbiProfile profile) {
    if (profile == LauncherAbiProfile::kCurrent803311) return 1054U;
    if (profile == LauncherAbiProfile::kCurrent8031029) return 1056U;
    if (profile == LauncherAbiProfile::kCurrent8031383) return 1080U;
    if (uses9239Operations(profile)) return 1033U;
    return profile == LauncherAbiProfile::kCurrent8593 ? 1026U : 0U;
}

constexpr uint32_t recentSplitOperation(LauncherAbiProfile profile) {
    if (profile == LauncherAbiProfile::kCurrent8031383) return 829U;
    if (isLauncher803(profile)) return 809U;
    if (uses9239Operations(profile)) return 798U;
    return profile == LauncherAbiProfile::kCurrent8593 ? 792U : 0U;
}

constexpr bool workspaceContainer(int64_t container) {
    return container == -100 || container == -101;
}

} // namespace actiongrid::abi
