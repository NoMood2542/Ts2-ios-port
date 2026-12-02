#ifndef VOID_IOS_SYS_SYSTEM_PROPERTIES_H
#define VOID_IOS_SYS_SYSTEM_PROPERTIES_H

/*
 * Android system properties are optional debug/configuration toggles in the
 * upstream renderer. iOS builds use the app's own settings bridge instead.
 * Returning "not present" preserves the upstream default behavior.
 */
#define PROP_VALUE_MAX 92

static inline int __system_property_get(const char *name, char *value)
{
    (void)name;
    if (value) value[0] = '\0';
    return 0;
}

#endif
