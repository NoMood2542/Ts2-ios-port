#!/usr/bin/env python3
"""Verify iOS game-language selection matches Android's original 21-language ABI."""
from pathlib import Path
import re

root = Path("upstream")
preferences = (root / "android/app/src/org/sims2/port/GamePreferences.java").read_text(encoding="utf-8")
native = (root / "android/host/sims2_shims.c").read_text(encoding="utf-8")
ios = Path("ios/App/RootViewController.m").read_text(encoding="utf-8")


def require(ok: bool, message: str) -> None:
    if not ok:
        raise SystemExit("FAIL: " + message)


java_match = re.search(r'CODES\\s*=\\s*\\{([^}]*)\\}', preferences, re.S)
native_match = re.search(r'game_languages\\[\\]\\s*=\\s*\\{(.*?)\\};', native, re.S)
require(java_match is not None, "Android GamePreferences.CODES was not found")
require(native_match is not None, "native game_languages table was not found")

android_codes = re.findall(r'"([a-z]+)"', java_match.group(1))
native_codes = re.findall(r'\\{"([a-z]+)",\\s*\\d+\\}', native_match.group(1))
ios_codes = re.findall(r'@\\{"code":\\s*@"([a-z]+)"', ios)
ios_game_codes = [code for code in ios_codes if code != "system"]

require(len(android_codes) == 21, f"Android language table changed unexpectedly: {len(android_codes)} codes")
require(android_codes == native_codes, "Android preference and native Steam-language tables diverge")
require(ios_game_codes == android_codes,
        "iOS language selector does not preserve the exact Android language order/codes")
require('stringForKey:@"game_language"' in ios and 'forKey:@"game_language"' in ios,
        "iOS selected language is not persisted")

system_map_start = ios.find("static NSString *S2SystemGameLanguage(void)")
system_map_end = ios.find("@interface RootViewController", system_map_start)
require(system_map_start >= 0 and system_map_end > system_map_start,
        "iOS system-locale mapping function is missing")
system_map = ios[system_map_start:system_map_end]
for token in ('@"pt"', '@"zh"', '@"nb"', '@"nn"', '@"no"', '@"th"', '@"hu"'):
    require(token in system_map, "iOS system-locale mapping is missing " + token)

launch_start = ios.find('setenv("S2_STEAM_LANGUAGE"')
launch_end = ios.find('self.engineRunning = YES;', launch_start)
require(launch_start >= 0 and launch_end > launch_start,
        "game language environment is not set before engine startup")
launch_env = ios[launch_start:launch_end]
for token in ('"S2_LANGUAGE"', '"S2_SYSTEM_LANGUAGE"', '"PORT_OPTION_GAME_LANGUAGE"'):
    require(token in launch_env, "missing engine language environment variable " + token)

print("PASS: all 21 iOS game-language choices match Android GamePreferences and native language IDs")
print("PASS: system locale mapping and persisted selection feed the original s2_language_init resolver")
