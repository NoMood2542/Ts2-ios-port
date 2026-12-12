#ifndef NAGORI_WASM_SYSTEM_PROPERTIES_H
#define NAGORI_WASM_SYSTEM_PROPERTIES_H
#include <stddef.h>
static inline int __system_property_get(const char *name, char *value) {
    (void)name;
    if (value) value[0] = '\0';
    return 0;
}
#endif
