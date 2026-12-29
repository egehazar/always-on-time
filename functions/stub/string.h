/* This compiler comes without a C library; none of these is called. */
#include <stddef.h>
void *memcpy(void *, const void *, size_t); void *memset(void *, int, size_t); void *memmove(void *, const void *, size_t);
