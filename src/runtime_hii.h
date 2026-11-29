#ifndef UMAF_RUNTIME_HII_H
#define UMAF_RUNTIME_HII_H

#include <efi.h>

typedef EFI_STATUS (EFIAPI *RT_PACKAGE_NOTIFY)(UINT8, const EFI_GUID *, const void *, EFI_HANDLE, UINTN);
typedef EFI_STATUS (EFIAPI *RT_GET_STRING)(const void *, const CHAR8 *, EFI_HANDLE, UINT16, CHAR16 *, UINTN *, void **);

typedef struct {
    void *NewPackageList;
    void *RemovePackageList;
    void *UpdatePackageList;
    EFI_STATUS (EFIAPI *ListPackageLists)(const void *, UINT8, const EFI_GUID *, UINTN *, EFI_HANDLE *);
    void *ExportPackageLists;
    EFI_STATUS (EFIAPI *RegisterPackageNotify)(const void *, UINT8, const EFI_GUID *, RT_PACKAGE_NOTIFY, UINTN, EFI_HANDLE *);
    EFI_STATUS (EFIAPI *UnregisterPackageNotify)(const void *, EFI_HANDLE);
} RT_DATABASE;

typedef struct {
    void *NewString;
    RT_GET_STRING GetString;
    EFI_STATUS (EFIAPI *SetString)(const void *, EFI_HANDLE, UINT16, const CHAR8 *, const CHAR16 *, const void *);
    EFI_STATUS (EFIAPI *GetLanguages)(const void *, EFI_HANDLE, CHAR8 *, UINTN *);
    void *GetSecondaryLanguages;
} RT_STRING;

typedef struct {
    UINT16 Id;
    const CHAR16 *Source;
    const CHAR16 *Translation;
} RT_TRANSLATION;

#include "runtime_strings.h"

typedef struct RT_PENDING {
    EFI_HANDLE Handle;
    struct RT_PENDING *Next;
} RT_PENDING;

typedef struct RT_CHANGE {
    EFI_HANDLE Handle;
    const RT_TRANSLATION *Entry;
    struct RT_CHANGE *Next;
    CHAR8 Language[1];
} RT_CHANGE;

static EFI_BOOT_SERVICES *gRuntimeBs;
static RT_DATABASE *gRuntimeDb;
static RT_STRING *gRuntimeString;
static EFI_EVENT gRuntimeEvent;
static EFI_HANDLE gRuntimeNotify[2];
static RT_PENDING *gRuntimePending;
static RT_CHANGE *gRuntimeChanges;
static CHAR16 *gRuntimeRestoreText;
static UINTN gRuntimeRestoreBytes;
static BOOLEAN gRuntimeBusy;
static UINTN gRuntimeChanged;
static UINTN gRuntimeFailures;
static RT_GET_STRING gRuntimeOriginalGetString;
static CHAR16 *gRuntimeReadText;
static BOOLEAN gRuntimeReadBusy;

static BOOLEAN RuntimeTextEqual(const CHAR16 *a, const CHAR16 *b)
{
    while (*a && *a == *b) { a++; b++; }
    return *a == *b;
}

static EFI_STATUS RuntimeRawGetString(const void *self, const CHAR8 *language, EFI_HANDLE handle,
                                      UINT16 id, CHAR16 *text, UINTN *size, void **font)
{
    RT_GET_STRING read = gRuntimeOriginalGetString ? gRuntimeOriginalGetString : gRuntimeString->GetString;
    return read(self, language, handle, id, text, size, font);
}

static CHAR16 RuntimeSourceUnit(const CHAR16 **source)
{
    CHAR16 unit = *(*source)++;
    if (unit == '\r') {
        if (**source == '\n') (*source)++;
        return '\n';
    }
    return unit;
}

static INTN RuntimeCompareSource(const CHAR16 *a, const CHAR16 *b)
{
    for (;;) {
        CHAR16 first = RuntimeSourceUnit(&a), second = RuntimeSourceUnit(&b);
        if (first != second) return first < second ? -1 : 1;
        if (!first) return 0;
    }
}

static const RT_TRANSLATION *RuntimeLookupText(UINT16 id, const CHAR16 *source)
{
    if (id <= RUNTIME_MAX_STRING_ID) {
        for (UINTN index = gRuntimeOffsets[id]; index < gRuntimeOffsets[id + 1]; index++) {
            if (RuntimeTextEqual(source, gRuntimeTranslations[index].Source))
                return &gRuntimeTranslations[index];
        }
    }
    UINTN first = 0, last = RUNTIME_SOURCE_COUNT;
    while (first < last) {
        UINTN middle = first + (last - first) / 2;
        const RT_TRANSLATION *entry = &gRuntimeTranslations[gRuntimeSourceIndex[middle]];
        INTN compared = RuntimeCompareSource(source, entry->Source);
        if (!compared) return entry;
        if (compared < 0) last = middle;
        else first = middle + 1;
    }
    return 0;
}

static EFI_STATUS EFIAPI RuntimeReadGetString(const void *self, const CHAR8 *language, EFI_HANDLE handle,
                                              UINT16 id, CHAR16 *text, UINTN *size, void **font)
{
    RT_GET_STRING read = gRuntimeOriginalGetString;
    if (!read) return EFI_NOT_STARTED;
    if (gRuntimeReadBusy || !gRuntimeReadText || !self || !language || !handle || !id || !size || (!text && *size))
        return read(self, language, handle, id, text, size, font);
    gRuntimeReadBusy = TRUE;
    UINTN sourceSize = RUNTIME_SOURCE_BYTES;
    void *sourceFont = 0;
    EFI_STATUS status = read(self, language, handle, id, gRuntimeReadText, &sourceSize, 0);
    if (EFI_ERROR(status) && status != EFI_BUFFER_TOO_SMALL) {
        if (sourceFont) gRuntimeBs->FreePool(sourceFont);
        gRuntimeReadBusy = FALSE;
        return status;
    }
    if (status != EFI_SUCCESS || sourceSize < sizeof(CHAR16) || sourceSize > RUNTIME_SOURCE_BYTES ||
        sourceSize % sizeof(CHAR16) || gRuntimeReadText[sourceSize / sizeof(CHAR16) - 1]) goto original;
    const RT_TRANSLATION *entry = RuntimeLookupText(id, gRuntimeReadText);
    if (!entry) goto original;
    UINTN length = 0;
    while (entry->Translation[length]) length++;
    UINTN required = (length + 1) * sizeof(CHAR16);
    if (*size < required) {
        *size = required;
        if (sourceFont) gRuntimeBs->FreePool(sourceFont);
        gRuntimeReadBusy = FALSE;
        return EFI_BUFFER_TOO_SMALL;
    }
    if (font) {
        sourceSize = RUNTIME_SOURCE_BYTES;
        status = read(self, language, handle, id, gRuntimeReadText, &sourceSize, &sourceFont);
        if (EFI_ERROR(status) && status != EFI_BUFFER_TOO_SMALL) {
            if (sourceFont) gRuntimeBs->FreePool(sourceFont);
            gRuntimeReadBusy = FALSE;
            return status;
        }
        if (status != EFI_SUCCESS || sourceSize < sizeof(CHAR16) || sourceSize > RUNTIME_SOURCE_BYTES ||
            sourceSize % sizeof(CHAR16) || gRuntimeReadText[sourceSize / sizeof(CHAR16) - 1] ||
            RuntimeLookupText(id, gRuntimeReadText) != entry) goto original;
    }
    gRuntimeBs->CopyMem(text, (void *)entry->Translation, required);
    *size = required;
    if (font) *font = sourceFont;
    gRuntimeReadBusy = FALSE;
    return EFI_SUCCESS;
original:
    if (sourceFont) gRuntimeBs->FreePool(sourceFont);
    status = read(self, language, handle, id, text, size, font);
    gRuntimeReadBusy = FALSE;
    return status;
}

static RT_CHANGE *RuntimeFindChange(EFI_HANDLE handle, UINT16 id, const CHAR8 *language)
{
    for (RT_CHANGE *change = gRuntimeChanges; change; change = change->Next) {
        if (change->Handle != handle || change->Entry->Id != id) continue;
        UINTN index = 0;
        while (language[index] && language[index] == change->Language[index]) index++;
        if (language[index] == change->Language[index]) return change;
    }
    return 0;
}

static void RuntimeTranslateHandle(EFI_HANDLE handle)
{
    UINTN languageSize = 0;
    EFI_STATUS status = gRuntimeString->GetLanguages(gRuntimeString, handle, 0, &languageSize);
    if (status != EFI_BUFFER_TOO_SMALL || languageSize == 0) return;
    CHAR8 *languages = 0;
    CHAR16 *source = 0;
    status = gRuntimeBs->AllocatePool(EfiBootServicesData, languageSize + 1, (void **)&languages);
    if (EFI_ERROR(status)) { gRuntimeFailures++; return; }
    languages[languageSize] = 0;
    status = gRuntimeString->GetLanguages(gRuntimeString, handle, languages, &languageSize);
    if (EFI_ERROR(status)) { gRuntimeBs->FreePool(languages); return; }
    status = gRuntimeBs->AllocatePool(EfiBootServicesData, RUNTIME_SOURCE_BYTES, (void **)&source);
    if (EFI_ERROR(status)) {
        gRuntimeBs->FreePool(languages);
        gRuntimeFailures++;
        return;
    }
    CHAR8 *language = languages;
    while (*language) {
        CHAR8 *end = language;
        while (*end && *end != ';') end++;
        CHAR8 separator = *end;
        *end = 0;
        for (UINTN id = 1; id <= RUNTIME_MAX_STRING_ID; id++) {
            UINTN first = gRuntimeOffsets[id], last = gRuntimeOffsets[id + 1];
            if (first == last) continue;
            UINTN sourceSize = RUNTIME_SOURCE_BYTES;
            status = RuntimeRawGetString(gRuntimeString, language, handle, (UINT16)id, source, &sourceSize, 0);
            if (EFI_ERROR(status)) continue;
            for (UINTN index = first; index < last; index++) {
                const RT_TRANSLATION *entry = &gRuntimeTranslations[index];
                if (!RuntimeTextEqual(source, entry->Source)) continue;
                RT_CHANGE *change = RuntimeFindChange(handle, (UINT16)id, language);
                BOOLEAN isNew = change == 0;
                if (isNew) {
                    UINTN length = (UINTN)(end - language);
                    status = gRuntimeBs->AllocatePool(EfiBootServicesData, sizeof(*change) + length, (void **)&change);
                    if (EFI_ERROR(status)) { gRuntimeFailures++; break; }
                    change->Handle = handle;
                    for (UINTN byte = 0; byte <= length; byte++) change->Language[byte] = language[byte];
                }
                status = gRuntimeString->SetString(gRuntimeString, handle, (UINT16)id, language, entry->Translation, 0);
                if (EFI_ERROR(status)) {
                    gRuntimeFailures++;
                    if (isNew) gRuntimeBs->FreePool(change);
                } else {
                    // Exact-source matching makes the immutable mapping our original-text backup.
                    change->Entry = entry;
                    if (isNew) { change->Next = gRuntimeChanges; gRuntimeChanges = change; }
                    gRuntimeChanged++;
                }
                break;
            }
        }
        if (!separator) break;
        language = end + 1;
    }
    gRuntimeBs->FreePool(source);
    gRuntimeBs->FreePool(languages);
}

static void EFIAPI RuntimeProcessPending(EFI_EVENT event, void *context)
{
    (void)event;
    (void)context;
    if (gRuntimeBusy) return;
    gRuntimeBusy = TRUE;
    while (gRuntimePending) {
        RT_PENDING *pending = gRuntimePending;
        gRuntimePending = pending->Next;
        RuntimeTranslateHandle(pending->Handle);
        gRuntimeBs->FreePool(pending);
    }
    gRuntimeBusy = FALSE;
}

static EFI_STATUS EFIAPI RuntimePackageAdded(UINT8 type, const EFI_GUID *guid, const void *package, EFI_HANDLE handle, UINTN notifyType)
{
    (void)type;
    (void)guid;
    (void)package;
    (void)notifyType;
    for (RT_PENDING *item = gRuntimePending; item; item = item->Next) {
        if (item->Handle == handle) return EFI_SUCCESS;
    }
    RT_PENDING *pending = 0;
    EFI_STATUS status = gRuntimeBs->AllocatePool(EfiBootServicesData, sizeof(*pending), (void **)&pending);
    if (EFI_ERROR(status)) { gRuntimeFailures++; return EFI_SUCCESS; }
    pending->Handle = handle;
    pending->Next = gRuntimePending;
    gRuntimePending = pending;
    // Database notifications run under the HII lock; SetString must run after it is released.
    gRuntimeBs->SignalEvent(gRuntimeEvent);
    return EFI_SUCCESS;
}

static EFI_STATUS RuntimeHiiStop(void)
{
    EFI_STATUS result = EFI_SUCCESS;
    if (gRuntimeOriginalGetString && gRuntimeString->GetString == RuntimeReadGetString)
        gRuntimeString->GetString = gRuntimeOriginalGetString;
    for (UINTN index = 0; index < 2; index++) {
        if (gRuntimeNotify[index]) {
            gRuntimeDb->UnregisterPackageNotify(gRuntimeDb, gRuntimeNotify[index]);
            gRuntimeNotify[index] = 0;
        }
    }
    if (gRuntimeEvent) {
        gRuntimeBs->CloseEvent(gRuntimeEvent);
        gRuntimeEvent = 0;
    }
    while (gRuntimePending) {
        RT_PENDING *pending = gRuntimePending;
        gRuntimePending = pending->Next;
        gRuntimeBs->FreePool(pending);
    }
    while (gRuntimeChanges) {
        RT_CHANGE *change = gRuntimeChanges;
        gRuntimeChanges = change->Next;
        UINTN size = gRuntimeRestoreBytes;
        EFI_STATUS status = RuntimeRawGetString(gRuntimeString, change->Language, change->Handle,
                                                change->Entry->Id, gRuntimeRestoreText, &size, 0);
        // Keep third-party updates and ignore strings or languages removed during the session.
        if (status == EFI_NOT_FOUND || status == EFI_INVALID_LANGUAGE || status == EFI_BUFFER_TOO_SMALL)
            status = EFI_SUCCESS;
        else if (!EFI_ERROR(status) && RuntimeTextEqual(gRuntimeRestoreText, change->Entry->Translation)) {
            status = gRuntimeString->SetString(gRuntimeString, change->Handle, change->Entry->Id,
                                               change->Language, change->Entry->Source, 0);
        }
        if (EFI_ERROR(status)) {
            gRuntimeFailures++;
            if (!EFI_ERROR(result)) result = status;
        }
        gRuntimeBs->FreePool(change);
    }
    if (gRuntimeRestoreText) {
        gRuntimeBs->FreePool(gRuntimeRestoreText);
        gRuntimeRestoreText = 0;
    }
    gRuntimeRestoreBytes = 0;
    if (gRuntimeReadText) {
        gRuntimeBs->FreePool(gRuntimeReadText);
        gRuntimeReadText = 0;
    }
    gRuntimeOriginalGetString = 0;
    gRuntimeReadBusy = FALSE;
    return result;
}

static EFI_STATUS RuntimeHiiStart(EFI_BOOT_SERVICES *bs)
{
    if (gRuntimeOriginalGetString) return EFI_ALREADY_STARTED;
    EFI_GUID databaseGuid = {0xef9fc172,0xa1b2,0x4693,{0xb3,0x27,0x6d,0x32,0xfc,0x41,0x60,0x42}};
    EFI_GUID stringGuid = {0x0fd96974,0x23aa,0x4cdc,{0xb9,0xcb,0x98,0xd1,0x77,0x50,0x32,0x2a}};
    gRuntimeBs = bs;
    EFI_STATUS status = bs->LocateProtocol(&databaseGuid, 0, (void **)&gRuntimeDb);
    if (EFI_ERROR(status)) return status;
    status = bs->LocateProtocol(&stringGuid, 0, (void **)&gRuntimeString);
    if (EFI_ERROR(status)) return status;
    // Reserve the restore scratch buffer before changing any firmware strings.
    for (UINTN index = 0; index < sizeof(gRuntimeTranslations) / sizeof(*gRuntimeTranslations); index++) {
        UINTN length = 0;
        while (gRuntimeTranslations[index].Translation[length]) length++;
        UINTN bytes = (length + 1) * sizeof(CHAR16);
        if (bytes > gRuntimeRestoreBytes) gRuntimeRestoreBytes = bytes;
    }
    status = bs->AllocatePool(EfiBootServicesData, gRuntimeRestoreBytes, (void **)&gRuntimeRestoreText);
    if (EFI_ERROR(status)) { gRuntimeRestoreBytes = 0; return status; }
    status = bs->AllocatePool(EfiBootServicesData, RUNTIME_SOURCE_BYTES, (void **)&gRuntimeReadText);
    if (EFI_ERROR(status)) { RuntimeHiiStop(); return status; }
    status = bs->CreateEvent(EVT_NOTIFY_SIGNAL, TPL_CALLBACK, RuntimeProcessPending, 0, &gRuntimeEvent);
    if (EFI_ERROR(status)) { RuntimeHiiStop(); return status; }
    status = gRuntimeDb->RegisterPackageNotify(gRuntimeDb, 0x04, 0, RuntimePackageAdded, 0x01, &gRuntimeNotify[0]);
    if (EFI_ERROR(status)) { RuntimeHiiStop(); return status; }
    status = gRuntimeDb->RegisterPackageNotify(gRuntimeDb, 0x04, 0, RuntimePackageAdded, 0x08, &gRuntimeNotify[1]);
    if (EFI_ERROR(status)) { RuntimeHiiStop(); return status; }
    UINTN handleSize = 0;
    EFI_HANDLE *handles = 0;
    status = gRuntimeDb->ListPackageLists(gRuntimeDb, 0x04, 0, &handleSize, 0);
    if (status == EFI_BUFFER_TOO_SMALL) {
        status = bs->AllocatePool(EfiBootServicesData, handleSize, (void **)&handles);
        if (!EFI_ERROR(status)) {
            status = gRuntimeDb->ListPackageLists(gRuntimeDb, 0x04, 0, &handleSize, handles);
            if (!EFI_ERROR(status)) {
                for (UINTN index = 0; index < handleSize / sizeof(*handles); index++) RuntimeTranslateHandle(handles[index]);
            }
            bs->FreePool(handles);
        }
    }
    if (status == EFI_NOT_FOUND) status = EFI_SUCCESS;
    if (EFI_ERROR(status)) RuntimeHiiStop();
    else {
        gRuntimeOriginalGetString = gRuntimeString->GetString;
        gRuntimeString->GetString = RuntimeReadGetString;
    }
    return status;
}

#endif
