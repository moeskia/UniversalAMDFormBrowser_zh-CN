// QEMU protocol replay of private, unmodified BIOS packages; debugcon port 0xE9.
// Generate firmware_hii_fixture.h with make_firmware_hii_fixture.py before compiling.
#include "runtime_hii.h"
#include "firmware_hii_fixture.h"

typedef EFI_STATUS (EFIAPI *FIRMWARE_ADD)(const void *, const void *, EFI_HANDLE, EFI_HANDLE *);
typedef EFI_STATUS (EFIAPI *FIRMWARE_REMOVE)(const void *, EFI_HANDLE);

static EFI_HANDLE gFirmwareHandles[FIRMWARE_PACKAGES];
static UINTN gProbePackage, gProbeId;
static EFI_STATUS gProbeStatus;

static void ProbeReport(const char *text)
{
    while (*text) { __asm__ volatile ("outb %0, $0xe9" : : "a"(*text++)); }
}

static void ProbeNumber(UINTN value)
{
    char buffer[24];
    UINTN length = 0;
    do { buffer[length++] = (char)('0' + value % 10); value /= 10; } while (value);
    while (length) { char digit[2] = {buffer[--length], 0}; ProbeReport(digit); }
}

static void ProbeCount(const char *label, UINTN value)
{
    ProbeReport(label);
    ProbeNumber(value);
    ProbeReport("\n");
}

static UINTN ProbeBytes(const CHAR16 *text)
{
    UINTN length = 0;
    while (text[length]) length++;
    return (length + 1) * sizeof(CHAR16);
}

static BOOLEAN ProbeEqual(const CHAR16 *first, const CHAR16 *second)
{
    while (*first && *first == *second) { first++; second++; }
    return *first == *second;
}

static void ProbeU32(UINT8 *destination, UINT32 value)
{
    for (UINTN index = 0; index < 4; index++) destination[index] = (UINT8)(value >> (index * 8));
}

static EFI_STATUS ProbeRegister(FIRMWARE_ADD add, RT_DATABASE *database, UINTN index)
{
    const FIRMWARE_PACKAGE *fixture = &gFirmwarePackages[index];
    UINTN size = 20 + fixture->RawSize + 4;
    UINT8 *list = 0;
    EFI_STATUS status = gRuntimeBs->AllocatePool(EfiBootServicesData, size, (void **)&list);
    if (EFI_ERROR(status)) return status;
    gRuntimeBs->SetMem(list, size, 0);
    // Each package gets its own synthetic list GUID; the original package stays byte-identical.
    ProbeU32(list, 0x2939F000 + (UINT32)index);
    ProbeU32(list + 4, 0x4693A1B2);
    ProbeU32(list + 8, 0x327D9CB3);
    ProbeU32(list + 12, 0x426041FC);
    ProbeU32(list + 16, (UINT32)size);
    gRuntimeBs->CopyMem(list + 20, (void *)fixture->Raw, fixture->RawSize);
    ProbeU32(list + 20 + fixture->RawSize, 0xDF000004);
    status = add(database, list, 0, &gFirmwareHandles[index]);
    gRuntimeBs->FreePool(list);
    return status;
}

static BOOLEAN ProbeText(EFI_HANDLE handle, const FIRMWARE_STRING *item, BOOLEAN translated)
{
    const CHAR16 *expected = translated ? item->Expected : item->Original;
    UINTN size = 0;
    gProbeId = item->Id;
    gProbeStatus = gRuntimeString->GetString(gRuntimeString, (const CHAR8 *)"en-US",
                                            handle, item->Id, 0, &size, 0);
    if (gProbeStatus != EFI_BUFFER_TOO_SMALL || size != ProbeBytes(expected)) return FALSE;
    CHAR16 *actual = 0;
    gProbeStatus = gRuntimeBs->AllocatePool(EfiBootServicesData, size, (void **)&actual);
    if (EFI_ERROR(gProbeStatus)) return FALSE;
    UINTN capacity = size;
    gProbeStatus = gRuntimeString->GetString(gRuntimeString, (const CHAR8 *)"en-US",
                                            handle, item->Id, actual, &capacity, 0);
    BOOLEAN equal = !EFI_ERROR(gProbeStatus) && capacity == size && ProbeEqual(actual, expected);
    gRuntimeBs->FreePool(actual);
    return equal;
}

static BOOLEAN ProbeAll(BOOLEAN translated, UINTN *changed, UINTN *newlines)
{
    *changed = *newlines = 0;
    for (gProbePackage = 0; gProbePackage < FIRMWARE_PACKAGES; gProbePackage++) {
        const FIRMWARE_PACKAGE *package = &gFirmwarePackages[gProbePackage];
        for (UINTN index = 0; index < package->StringCount; index++) {
            const FIRMWARE_STRING *item = &package->Strings[index];
            if (!ProbeText(gFirmwareHandles[gProbePackage], item, translated)) return FALSE;
            if (!ProbeEqual(item->Original, item->Expected)) (*changed)++;
            if (item->NewlineChanged) (*newlines)++;
        }
    }
    return TRUE;
}

EFI_STATUS efi_main(EFI_HANDLE image, EFI_SYSTEM_TABLE *st)
{
    (void)image;
    EFI_GUID databaseGuid = {0xef9fc172,0xa1b2,0x4693,{0xb3,0x27,0x6d,0x32,0xfc,0x41,0x60,0x42}};
    EFI_GUID stringGuid = {0x0fd96974,0x23aa,0x4cdc,{0xb9,0xcb,0x98,0xd1,0x77,0x50,0x32,0x2a}};
    RT_DATABASE *database = 0;
    FIRMWARE_REMOVE remove = 0;
    const char *stage = "locate protocols";
    BOOLEAN passed = FALSE;
    UINTN changed = 0, newlines = 0;
    gRuntimeBs = st->BootServices;
    gProbeStatus = gRuntimeBs->LocateProtocol(&databaseGuid, 0, (void **)&database);
    if (EFI_ERROR(gProbeStatus)) goto cleanup;
    remove = (FIRMWARE_REMOVE)database->RemovePackageList;
    gProbeStatus = gRuntimeBs->LocateProtocol(&stringGuid, 0, (void **)&gRuntimeString);
    if (EFI_ERROR(gProbeStatus)) goto cleanup;
    stage = "register original package";
    for (gProbePackage = 0; gProbePackage < FIRMWARE_PACKAGES; gProbePackage++) {
        gProbeStatus = ProbeRegister((FIRMWARE_ADD)database->NewPackageList, database, gProbePackage);
        if (EFI_ERROR(gProbeStatus)) goto cleanup;
    }
    ProbeCount("FIRMWARE ORIGINAL PACKAGES ", FIRMWARE_PACKAGES);
    stage = "original baseline";
    if (!ProbeAll(FALSE, &changed, &newlines)) goto cleanup;
    ProbeCount("FIRMWARE ORIGINAL STRINGS PASS ", FIRMWARE_STRINGS);
    stage = "runtime start";
    gProbeStatus = RuntimeHiiStart(gRuntimeBs);
    if (EFI_ERROR(gProbeStatus)) goto cleanup;
    stage = "translated GetString";
    if (!ProbeAll(TRUE, &changed, &newlines) || changed != FIRMWARE_TRANSLATIONS ||
        newlines != FIRMWARE_NEWLINE_TRANSLATIONS) goto cleanup;
    ProbeCount("FIRMWARE TRANSLATIONS PASS ", changed);
    ProbeCount("FIRMWARE CRLF HELP PASS ", newlines);
    ProbeCount("FIRMWARE TWO STEP GET_STRING PASS ", FIRMWARE_STRINGS);
    stage = "runtime stop";
    gProbeStatus = RuntimeHiiStop();
    if (EFI_ERROR(gProbeStatus)) goto cleanup;
    stage = "byte-exact original restore";
    if (!ProbeAll(FALSE, &changed, &newlines)) goto cleanup;
    ProbeCount("FIRMWARE ORIGINAL RESTORE PASS ", FIRMWARE_STRINGS);
    if (gRuntimeChanges || gRuntimePending || gRuntimeRestoreText || gRuntimeRestoreBytes ||
        gRuntimeNotify[0] || gRuntimeNotify[1] || gRuntimeEvent || gRuntimeOriginalGetString ||
        gRuntimeReadText || gRuntimeReadBusy) goto cleanup;
    passed = TRUE;
cleanup:
    RuntimeHiiStop();
    if (!passed) {
        ProbeReport("FIRMWARE FAIL: "); ProbeReport(stage); ProbeReport(" package=");
        ProbeNumber(gProbePackage); ProbeReport(" id="); ProbeNumber(gProbeId);
        ProbeReport(" status="); ProbeNumber(gProbeStatus); ProbeReport("\n");
        if (gProbePackage < FIRMWARE_PACKAGES) {
            ProbeReport(gFirmwarePackages[gProbePackage].Name); ProbeReport("\n");
        }
    }
    if (remove) {
        for (UINTN index = 0; index < FIRMWARE_PACKAGES; index++) {
            if (!gFirmwareHandles[index]) continue;
            gProbeStatus = remove(database, gFirmwareHandles[index]);
            if (EFI_ERROR(gProbeStatus)) passed = FALSE;
            gFirmwareHandles[index] = 0;
        }
    }
    ProbeReport(passed ? "FIRMWARE CLEANUP PASS\nFIRMWARE ALL PASS\n" : "FIRMWARE ALL FAIL\n");
    for (;;) __asm__ volatile ("hlt");
}
