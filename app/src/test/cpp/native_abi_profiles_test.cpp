#include "../../main/cpp/native_abi_profiles.h"
#include "../../main/cpp/zip_directory.h"

#include <array>

using namespace actiongrid::abi;

constexpr ElfFingerprint observed(KnownFingerprint value) {
    return {value.first, value.second, true};
}

static_assert(launcherAbiProfileForFingerprint(observed(kLegacy7748LauncherFingerprint))
        == LauncherAbiProfile::kLegacy7748);
static_assert(batchMoveOperation(LauncherAbiProfile::kLegacy7748) == 855U);
static_assert(batchMoveOperation(LauncherAbiProfile::kLegacy7722) == 854U);
static_assert(batchMoveOperation(LauncherAbiProfile::kCurrent8584) == 858U);
static_assert(batchMoveOperation(LauncherAbiProfile::kUnknown) == 0U);
static_assert(batchMoveOperation(LauncherAbiProfile::kCurrent8565) == 0U);
static_assert(singleMoveOperation(LauncherAbiProfile::kCurrent8565) == 833U);
static_assert(singleMoveOperation(LauncherAbiProfile::kCurrent8584) == 834U);
static_assert(singleMoveOperation(LauncherAbiProfile::kUnknown) == 0U);
static_assert(insertItemOperation(LauncherAbiProfile::kCurrent8584) == 830U);
static_assert(deleteItemOperation(LauncherAbiProfile::kCurrent8584) == 821U);
static_assert(supportsFolderTransactions(LauncherAbiProfile::kCurrent8584));
static_assert(!supportsFolderTransactions(LauncherAbiProfile::kCurrent8565));
static_assert(launcherAbiProfileForFingerprint(observed(kCurrent8593LauncherFingerprint))
        == LauncherAbiProfile::kCurrent8593);
static_assert(launcherAbiProfileForFingerprint({kCurrent8593LauncherFingerprint.first,
        kCurrent8593LauncherFingerprint.second ^ 1, true}) == LauncherAbiProfile::kUnknown);
static_assert(launcherAbiProfileForFingerprint({kCurrent8593LauncherFingerprint.first,
        kCurrent8593LauncherFingerprint.second, false}) == LauncherAbiProfile::kUnknown);
static_assert(singleMoveOperation(LauncherAbiProfile::kCurrent8593) == 834U);
static_assert(batchMoveOperation(LauncherAbiProfile::kCurrent8593) == 858U);
static_assert(insertItemOperation(LauncherAbiProfile::kCurrent8593) == 830U);
static_assert(deleteItemOperation(LauncherAbiProfile::kCurrent8593) == 821U);
static_assert(supportsFolderTransactions(LauncherAbiProfile::kCurrent8593));
static_assert(recentFreeformOperation(LauncherAbiProfile::kCurrent8593) == 1026U);
static_assert(recentSplitOperation(LauncherAbiProfile::kCurrent8593) == 792U);
static_assert(launcherAbiProfileForFingerprint(observed(kCurrent9239LauncherFingerprint))
        == LauncherAbiProfile::kCurrent9239);
static_assert(launcherAbiProfileForFingerprint({kCurrent9239LauncherFingerprint.first ^ 1,
        kCurrent9239LauncherFingerprint.second, true}) == LauncherAbiProfile::kUnknown);
static_assert(launcherAbiProfileForFingerprint({kCurrent9239LauncherFingerprint.first,
        kCurrent9239LauncherFingerprint.second ^ 1, true}) == LauncherAbiProfile::kUnknown);
static_assert(launcherAbiProfileForFingerprint({kCurrent9239LauncherFingerprint.first,
        kCurrent9239LauncherFingerprint.second, false}) == LauncherAbiProfile::kUnknown);
static_assert(singleMoveOperation(LauncherAbiProfile::kCurrent9239) == 840U);
static_assert(batchMoveOperation(LauncherAbiProfile::kCurrent9239) == 864U);
static_assert(insertItemOperation(LauncherAbiProfile::kCurrent9239) == 836U);
static_assert(deleteItemOperation(LauncherAbiProfile::kCurrent9239) == 827U);
static_assert(supportsFolderTransactions(LauncherAbiProfile::kCurrent9239));
static_assert(recentFreeformOperation(LauncherAbiProfile::kCurrent9239) == 1033U);
static_assert(recentSplitOperation(LauncherAbiProfile::kCurrent9239) == 798U);
constexpr auto launcher9259 = launcherAbiProfileForFingerprint(
        {0xdf4f541a964839e6ULL, 0xcc68ba6ee00ca80eULL, true});
static_assert(launcher9259 == LauncherAbiProfile::kCurrent9259);
static_assert(launcherAbiProfileForFingerprint(
        {0xdf4f541a964839e6ULL, 0xcc68ba6ee00ca80fULL, true}) == LauncherAbiProfile::kUnknown);
static_assert(singleMoveOperation(launcher9259) == 840 && batchMoveOperation(launcher9259) == 864);
static_assert(insertItemOperation(launcher9259) == 836 && deleteItemOperation(launcher9259) == 827);
static_assert(supportsFolderTransactions(launcher9259) && !needsSurfaceTransitionAnnouncement(launcher9259));
static_assert(recentFreeformOperation(launcher9259) == 1033 && recentSplitOperation(launcher9259) == 798);
static_assert(launcherAbiProfileForFingerprint(observed(kCurrent803311LauncherFingerprint))
        == LauncherAbiProfile::kCurrent803311);
static_assert(launcherAbiProfileForFingerprint({kCurrent803311LauncherFingerprint.first ^ 1,
        kCurrent803311LauncherFingerprint.second, true}) == LauncherAbiProfile::kUnknown);
static_assert(launcherAbiProfileForFingerprint({kCurrent803311LauncherFingerprint.first,
        kCurrent803311LauncherFingerprint.second ^ 1, true}) == LauncherAbiProfile::kUnknown);
static_assert(launcherAbiProfileForFingerprint({kCurrent803311LauncherFingerprint.first,
        kCurrent803311LauncherFingerprint.second, false}) == LauncherAbiProfile::kUnknown);
static_assert(singleMoveOperation(LauncherAbiProfile::kCurrent803311) == 851U);
static_assert(batchMoveOperation(LauncherAbiProfile::kCurrent803311) == 875U);
static_assert(insertItemOperation(LauncherAbiProfile::kCurrent803311) == 847U);
static_assert(deleteItemOperation(LauncherAbiProfile::kCurrent803311) == 838U);
static_assert(supportsFolderTransactions(LauncherAbiProfile::kCurrent803311));
static_assert(recentFreeformOperation(LauncherAbiProfile::kCurrent803311) == 1054U);
static_assert(recentSplitOperation(LauncherAbiProfile::kCurrent803311) == 809U);
static_assert(!needsSurfaceTransitionAnnouncement(LauncherAbiProfile::kCurrent803311));
constexpr auto launcher1029 = launcherAbiProfileForFingerprint(
        {0x6a48d851705ba141ULL, 0x97fb02e131f55179ULL, true});
static_assert(launcher1029 == LauncherAbiProfile::kCurrent8031029);
static_assert(launcherAbiProfileForFingerprint({kCurrent8031029LauncherFingerprint.first ^ 1,
        kCurrent8031029LauncherFingerprint.second, true}) == LauncherAbiProfile::kUnknown);
static_assert(singleMoveOperation(launcher1029) == 851 && batchMoveOperation(launcher1029) == 876);
static_assert(insertItemOperation(launcher1029) == 847 && deleteItemOperation(launcher1029) == 838);
static_assert(supportsFolderTransactions(launcher1029) && !needsSurfaceTransitionAnnouncement(launcher1029));
static_assert(recentFreeformOperation(launcher1029) == 1056 && recentSplitOperation(launcher1029) == 809);
static_assert(!needsPageAnnouncement(launcher1029) && !needsPageAnnouncement(LauncherAbiProfile::kUnknown));
static_assert(needsPageAnnouncement(launcher9259) && needsPageAnnouncement(LauncherAbiProfile::kCurrent803311));
constexpr auto launcher1383 = launcherAbiProfileForFingerprint(
        {0x6b539d6293e1b0b6ULL, 0x7f38d775606a784aULL, true});
static_assert(launcher1383 == LauncherAbiProfile::kCurrent8031383);
static_assert(launcherAbiProfileForFingerprint({kCurrent8031383LauncherFingerprint.first,
        kCurrent8031383LauncherFingerprint.second ^ 1, true}) == LauncherAbiProfile::kUnknown);
static_assert(singleMoveOperation(launcher1383) == 871 && batchMoveOperation(launcher1383) == 898);
static_assert(insertItemOperation(launcher1383) == 867 && deleteItemOperation(launcher1383) == 858);
static_assert(recentFreeformOperation(launcher1383) == 1080 && recentSplitOperation(launcher1383) == 829);
static_assert(supportsFolderTransactions(launcher1383) && !needsSurfaceTransitionAnnouncement(launcher1383));
static_assert(!needsPageAnnouncement(launcher1383) && !needsClickSoundFallback(launcher1383));
static_assert(needsClickSoundFallback(launcher1029) && needsClickSoundFallback(LauncherAbiProfile::kLegacy7748));
static_assert(!needsClickSoundFallback(LauncherAbiProfile::kUnknown));
static_assert([] {
    for (auto profile : {LauncherAbiProfile::kUnknown, LauncherAbiProfile::kLegacy7653,
            LauncherAbiProfile::kLegacy7722, LauncherAbiProfile::kLegacy7748,
            LauncherAbiProfile::kCurrent8565, LauncherAbiProfile::kCurrent8584}) {
        if (recentFreeformOperation(profile) != 0 || recentSplitOperation(profile) != 0) return false;
    }
    return true;
}());
static_assert(launcherAbiProfileForFingerprint({}) == LauncherAbiProfile::kUnknown);
static_assert(launcherAbiProfileForFingerprint({kLegacy7748LauncherFingerprint.first,
        kLegacy7748LauncherFingerprint.second, false}) == LauncherAbiProfile::kUnknown);
static_assert(launcherAbiProfileForFingerprint({kLegacy7748LauncherFingerprint.first ^ 1,
        kLegacy7748LauncherFingerprint.second, true}) == LauncherAbiProfile::kUnknown);

constexpr auto privateAbi = observed(kSystemPrivateFingerprint);
constexpr auto legacyAidl = observed(kLegacyAidlFingerprint);
constexpr auto legacyUi = observed(kLegacyUiFingerprint);
constexpr auto currentAidl = observed(kCurrentAidlFingerprint);
constexpr auto currentUi = observed(kCurrentUiFingerprint);
constexpr auto system408Private = observed(kSystem408PrivateFingerprint);
constexpr auto system408Aidl = observed(kSystem408AidlFingerprint);
constexpr ElfFingerprint system402Private{0xfdec3724a5b7f9d5ULL, 0xa5b845a0ae960840ULL, true};
constexpr ElfFingerprint system402Aidl{0xdf5bb792ca6058d4ULL, 0xa2ed6905b88822bdULL, true};
constexpr ElfFingerprint system402Ui{0xe8e43e1723c00c89ULL, 0xf6e0829bf3011c58ULL, true};
static_assert(launcherMatchesSystemAbi(launcher9259, system402Private, system402Aidl, system402Ui));
static_assert(!launcherMatchesSystemAbi(LauncherAbiProfile::kCurrent9239, system402Private, system402Aidl, system402Ui));
static_assert(!launcherMatchesSystemAbi(launcher9259, privateAbi, currentAidl, currentUi));
static_assert(!knownSystemAbi(privateAbi, system402Aidl, system402Ui));
static_assert(!knownSystemAbi(system402Private, currentAidl, system402Ui));
static_assert(!knownSystemAbi(system402Private, system402Aidl, currentUi));
static_assert(knownSystemAbi(system408Private, system408Aidl, currentUi));
static_assert(!knownSystemAbi(privateAbi, system408Aidl, currentUi));
static_assert(!knownSystemAbi(system408Private, currentAidl, currentUi));
static_assert(!knownSystemAbi(system408Private, system408Aidl, legacyUi));
static_assert(launcherMatchesSystemAbi(launcher1029, system408Private, system408Aidl, currentUi));
static_assert(launcherMatchesSystemAbi(launcher1383, system408Private, system408Aidl, currentUi));
static_assert(!launcherMatchesSystemAbi(launcher1383, privateAbi, currentAidl, currentUi));
static_assert(!launcherMatchesSystemAbi(launcher1383, system408Private, currentAidl, currentUi));
static_assert(!launcherMatchesSystemAbi(launcher1029, privateAbi, currentAidl, currentUi));
static_assert(!launcherMatchesSystemAbi(launcher1029, system408Private, currentAidl, currentUi));
static_assert(launcherMatchesSystemAbi(LauncherAbiProfile::kCurrent803311,
        system408Private, system408Aidl, currentUi));
static_assert(!launcherMatchesSystemAbi(LauncherAbiProfile::kUnknown,
        system408Private, system408Aidl, currentUi));
static_assert([] {
    for (auto profile : {LauncherAbiProfile::kLegacy7653, LauncherAbiProfile::kLegacy7722,
            LauncherAbiProfile::kLegacy7748, LauncherAbiProfile::kCurrent8565,
            LauncherAbiProfile::kCurrent8584, LauncherAbiProfile::kCurrent8593,
            LauncherAbiProfile::kCurrent9239}) {
        if (launcherMatchesSystemAbi(profile, system408Private, system408Aidl, currentUi)) return false;
    }
    return !launcherMatchesSystemAbi(LauncherAbiProfile::kCurrent803311, privateAbi, currentAidl, currentUi)
            && !launcherMatchesSystemAbi(LauncherAbiProfile::kCurrent803311, privateAbi, legacyAidl, legacyUi);
}());
// An unknown launcher retains basic actions only when the entire system pair is known.
static_assert(knownSystemAbi(privateAbi, legacyAidl, legacyUi));
static_assert(knownSystemAbi(privateAbi, currentAidl, currentUi));
static_assert(!knownSystemAbi({}, legacyAidl, legacyUi));
static_assert(!knownSystemAbi(privateAbi, legacyAidl, currentUi));
static_assert(!launcherMatchesSystemAbi(LauncherAbiProfile::kUnknown,
        privateAbi, legacyAidl, legacyUi));
static_assert(launcherMatchesSystemAbi(LauncherAbiProfile::kLegacy7748,
        privateAbi, legacyAidl, legacyUi));
static_assert(!launcherMatchesSystemAbi(LauncherAbiProfile::kLegacy7748,
        privateAbi, currentAidl, currentUi));
static_assert(launcherMatchesSystemAbi(LauncherAbiProfile::kCurrent8565,
        privateAbi, currentAidl, currentUi));
static_assert(launcherMatchesSystemAbi(LauncherAbiProfile::kCurrent8584,
        privateAbi, currentAidl, currentUi));
static_assert(launcherMatchesSystemAbi(LauncherAbiProfile::kCurrent8584,
        privateAbi, legacyAidl, legacyUi));
static_assert(launcherMatchesSystemAbi(LauncherAbiProfile::kCurrent8593,
        privateAbi, currentAidl, currentUi));
static_assert(!launcherMatchesSystemAbi(LauncherAbiProfile::kCurrent8593,
        privateAbi, legacyAidl, legacyUi));
static_assert(!launcherMatchesSystemAbi(LauncherAbiProfile::kCurrent8593,
        privateAbi, currentAidl, legacyUi));
static_assert(!launcherMatchesSystemAbi(LauncherAbiProfile::kCurrent8593,
        {}, currentAidl, currentUi));
static_assert(launcherMatchesSystemAbi(LauncherAbiProfile::kCurrent9239,
        privateAbi, currentAidl, currentUi));
static_assert(!launcherMatchesSystemAbi(LauncherAbiProfile::kCurrent9239,
        privateAbi, legacyAidl, legacyUi));
static_assert(!launcherMatchesSystemAbi(LauncherAbiProfile::kCurrent9239,
        privateAbi, currentAidl, legacyUi));
static_assert(!launcherMatchesSystemAbi(LauncherAbiProfile::kCurrent9239,
        privateAbi, legacyAidl, currentUi));
static_assert(!launcherMatchesSystemAbi(LauncherAbiProfile::kCurrent9239,
        {}, currentAidl, currentUi));

// Folder child moves require a separate transaction that maintains folder membership.
static_assert(workspaceContainer(-100));
static_assert(workspaceContainer(-101));
static_assert(!workspaceContainer(42));
static_assert(!workspaceContainer(0));
static_assert(!workspaceContainer(-102));

constexpr std::array<uint8_t, 22> emptyZip{0x50, 0x4b, 0x05, 0x06};
static_assert(actiongrid::zip::endRecordOffset(emptyZip.data(), emptyZip.size()) == 0);
static_assert(actiongrid::zip::endRecordOffset(emptyZip.data(), 21) == 21);
constexpr std::array<uint8_t, 24> commentedZip = [] {
    std::array<uint8_t, 24> bytes{0x50, 0x4b, 0x05, 0x06};
    bytes[20] = 2;
    return bytes;
}();
static_assert(actiongrid::zip::endRecordOffset(commentedZip.data(), 24) == 0);
static_assert(actiongrid::zip::endRecordOffset(commentedZip.data(), 23) == 23);
constexpr std::array<uint8_t, 32> missingZipFooter{};
static_assert(actiongrid::zip::endRecordOffset(missingZipFooter.data(), 32) == 32);
