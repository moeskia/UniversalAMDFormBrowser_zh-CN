// QEMU-only protocol integration probe; debugcon at port 0xE9 reports the result.
// Generate probe_hii_package.h with tests/make_runtime_hii_fixture.py before compiling.
#include "runtime_hii.h"
#include "probe_hii_package.h"

typedef EFI_STATUS (EFIAPI *PROBE_NEW)(const void *, const void *, EFI_HANDLE, EFI_HANDLE *);
typedef EFI_STATUS (EFIAPI *PROBE_UPDATE)(const void *, EFI_HANDLE, const void *);
typedef EFI_STATUS (EFIAPI *PROBE_REMOVE)(const void *, EFI_HANDLE);
typedef EFI_STATUS (EFIAPI *PROBE_NEW_STRING)(const void *, EFI_HANDLE, UINT16 *, const CHAR8 *, const CHAR16 *, const CHAR16 *, const void *);

static void ProbeReport(const char *text)
{
    while (*text) { __asm__ volatile ("outb %0, $0xe9" : : "a"(*text++)); }
}

static UINTN ProbeLength(const CHAR16 *text)
{
    UINTN size = 0;
    while (text[size]) size++;
    return size;
}

static void ProbeU32(UINT8 *p, UINT32 value)
{
    for (UINTN index = 0; index < 4; index++) p[index] = (UINT8)(value >> (index * 8));
}

static UINTN ProbeString(UINT8 *p, const CHAR16 *text)
{
    UINTN size = (ProbeLength(text) + 1) * 2;
    p[0] = 0x14;
    gRuntimeBs->CopyMem(p + 1, (void *)text, size);
    return size + 1;
}

static UINT8 *ProbePackage(UINT32 seed, const CHAR16 *source, UINT16 id)
{
    const CHAR16 *help = L"Press <Enter> to add/remove RAM disks.";
    UINTN packageSize = 52 + 1 + (ProbeLength(L"English") + 1) * 2 + 1 +
                        (ProbeLength(source) + 1) * 2 + 1 + (ProbeLength(help) + 1) * 2 + 1 + (id > 2 ? 3 : 0);
    UINTN size = 20 + packageSize + 4;
    UINT8 *buffer = 0;
    if (EFI_ERROR(gRuntimeBs->AllocatePool(EfiBootServicesData, size, (void **)&buffer))) return 0;
    gRuntimeBs->SetMem(buffer, size, 0);
    ProbeU32(buffer, seed);
    ProbeU32(buffer + 16, (UINT32)size);
    UINT8 *package = buffer + 20;
    ProbeU32(package, (UINT32)packageSize | 0x04000000);
    ProbeU32(package + 4, 52);
    ProbeU32(package + 8, 52);
    package[44] = 1;
    gRuntimeBs->CopyMem(package + 46, "en-US", 6);
    UINTN offset = 52;
    offset += ProbeString(package + offset, L"English");
    if (id > 2) {
        package[offset++] = 0x21;
        package[offset++] = (UINT8)(id - 2);
        package[offset++] = (UINT8)((id - 2) >> 8);
    }
    offset += ProbeString(package + offset, source);
    offset += ProbeString(package + offset, help);
    package[offset] = 0;
    ProbeU32(buffer + 20 + packageSize, 0xDF000004);
    return buffer;
}

static BOOLEAN ProbeTranslated(EFI_HANDLE handle, const CHAR16 *original)
{
    CHAR16 actual[256];
    UINTN size = sizeof(actual);
    if (EFI_ERROR(gRuntimeString->GetString(gRuntimeString, (const CHAR8 *)"en-US", handle, 2, actual, &size, 0))) return FALSE;
    for (UINTN index = gRuntimeOffsets[2]; index < gRuntimeOffsets[3]; index++) {
        if (RuntimeTextEqual(gRuntimeTranslations[index].Source, original))
            return RuntimeTextEqual(actual, gRuntimeTranslations[index].Translation);
    }
    return RuntimeTextEqual(actual, original);
}

static BOOLEAN ProbeText(EFI_HANDLE handle, UINT16 id, const CHAR16 *expected)
{
    CHAR16 actual[256];
    UINTN size = sizeof(actual);
    EFI_STATUS status = gRuntimeString->GetString(gRuntimeString, (const CHAR8 *)"en-US", handle, id, actual, &size, 0);
    return !EFI_ERROR(status) && RuntimeTextEqual(actual, expected);
}

static BOOLEAN ProbeExactRead(EFI_HANDLE handle, UINT16 id, const CHAR16 *expected)
{
    UINTN size = 0, expectedSize = (ProbeLength(expected) + 1) * sizeof(CHAR16);
    EFI_STATUS status = gRuntimeString->GetString(gRuntimeString, (const CHAR8 *)"en-US", handle, id, 0, &size, 0);
    if (status != EFI_BUFFER_TOO_SMALL || size != expectedSize) return FALSE;
    CHAR16 *actual = 0;
    if (EFI_ERROR(gRuntimeBs->AllocatePool(EfiBootServicesData, size, (void **)&actual))) return FALSE;
    status = gRuntimeString->GetString(gRuntimeString, (const CHAR8 *)"en-US", handle, id, actual, &size, 0);
    BOOLEAN matched = !EFI_ERROR(status) && size == expectedSize && RuntimeTextEqual(actual, expected);
    gRuntimeBs->FreePool(actual);
    return matched;
}

static BOOLEAN ProbeRawText(EFI_HANDLE handle, UINT16 id, const CHAR16 *expected)
{
    CHAR16 actual[256];
    UINTN size = sizeof(actual);
    EFI_STATUS status = RuntimeRawGetString(gRuntimeString, (const CHAR8 *)"en-US", handle, id, actual, &size, 0);
    return !EFI_ERROR(status) && RuntimeTextEqual(actual, expected);
}

EFI_STATUS efi_main(EFI_HANDLE image, EFI_SYSTEM_TABLE *st)
{
    (void)image;
    EFI_GUID guid = {0xef9fc172,0xa1b2,0x4693,{0xb3,0x27,0x6d,0x32,0xfc,0x41,0x60,0x42}};
    RT_DATABASE *database = 0;
    EFI_HANDLE early = 0, late = 0, unknown = 0, rebuilt = 0, high = 0;
    const CHAR16 *ram = L"RAM \xfff1\x78c1\x76d8\x914d\x7f6e\xfff0";
    const CHAR16 *help = L"\xfff1\x6309\xfff0 <Enter> \xfff1\x6dfb\x52a0\x6216\x79fb\x9664\xfff0 RAM \xfff1\x78c1\x76d8\x3002\xfff0";
    gRuntimeBs = st->BootServices;
    if (EFI_ERROR(gRuntimeBs->LocateProtocol(&guid, 0, (void **)&database))) goto fail;
    PROBE_NEW add = (PROBE_NEW)database->NewPackageList;
    PROBE_UPDATE update = (PROBE_UPDATE)database->UpdatePackageList;
    PROBE_REMOVE remove = (PROBE_REMOVE)database->RemovePackageList;
    UINT8 *package = ProbePackage(0x29390001, L"RAM Disk Configuration", 2);
    if (!package) goto fail;
    EFI_STATUS status = add(database, package, 0, &early);
    gRuntimeBs->FreePool(package);
    if (EFI_ERROR(status)) goto fail;
    if (EFI_ERROR(RuntimeHiiStart(gRuntimeBs))) goto fail;
    if (!ProbeTranslated(early, L"RAM Disk Configuration")) goto fail;
    ProbeReport("RUNTIME EARLY PASS\n");
    package = ProbePackage(0x29390002, L"RAM Disk Configuration", 2);
    if (!package) goto fail;
    status = add(database, package, 0, &late);
    gRuntimeBs->FreePool(package);
    if (EFI_ERROR(status) || !ProbeTranslated(late, L"RAM Disk Configuration")) goto fail;
    ProbeReport("RUNTIME NEW_PACK PASS\n");
    package = ProbePackage(0x29390002, L"RAM Disk Configuration", 2);
    if (!package) goto fail;
    status = update(database, late, package);
    gRuntimeBs->FreePool(package);
    if (EFI_ERROR(status) || !ProbeTranslated(late, L"RAM Disk Configuration")) goto fail;
    ProbeReport("RUNTIME ADD_PACK PASS\n");
    UINTN backups = 0;
    for (RT_CHANGE *change = gRuntimeChanges; change; change = change->Next) {
        if (change->Handle == late && change->Entry->Id == 2) backups++;
    }
    if (backups != 1) goto fail;
    ProbeReport("RUNTIME BACKUP DEDUP PASS\n");
    package = ProbePackage(0x29390003, L"KEEP UNKNOWN SOURCE", 2);
    if (!package) goto fail;
    status = add(database, package, 0, &unknown);
    gRuntimeBs->FreePool(package);
    if (EFI_ERROR(status) || !ProbeTranslated(unknown, L"KEEP UNKNOWN SOURCE")) goto fail;
    ProbeReport("RUNTIME UNKNOWN SOURCE PASS\n");
    package = ProbePackage(0x29390005, L"RAM Disk Configuration", 60000);
    if (!package) goto fail;
    status = add(database, package, 0, &high);
    gRuntimeBs->FreePool(package);
    if (EFI_ERROR(status) || !ProbeExactRead(high, 60000, ram) || !ProbeExactRead(high, 60001, help) ||
        !ProbeRawText(high, 60000, L"RAM Disk Configuration")) goto fail;
    ProbeReport("RUNTIME HIGH ID EXACT SIZE PASS\n");
    UINTN fixtureSize = 20 + sizeof(gProbeRebuiltPackage) + 4;
    if (EFI_ERROR(gRuntimeBs->AllocatePool(EfiBootServicesData, fixtureSize, (void **)&package))) goto fail;
    gRuntimeBs->SetMem(package, fixtureSize, 0);
    ProbeU32(package, 0x29390004);
    ProbeU32(package + 16, (UINT32)fixtureSize);
    gRuntimeBs->CopyMem(package + 20, (void *)gProbeRebuiltPackage, sizeof(gProbeRebuiltPackage));
    ProbeU32(package + 20 + sizeof(gProbeRebuiltPackage), 0xDF000004);
    status = add(database, package, 0, &rebuilt);
    gRuntimeBs->FreePool(package);
    if (EFI_ERROR(status)) goto fail;
    UINT16 newId = 0;
    PROBE_NEW_STRING newString = (PROBE_NEW_STRING)gRuntimeString->NewString;
    status = newString(gRuntimeString, rebuilt, &newId, (const CHAR8 *)"en-US", 0, L"NEW STRING VISIBLE", 0);
    if (EFI_ERROR(status) || newId != 3) goto fail;
    CHAR16 dynamic[64];
    UINTN dynamicSize = sizeof(dynamic);
    status = gRuntimeString->GetString(gRuntimeString, (const CHAR8 *)"en-US", rebuilt, newId, dynamic, &dynamicSize, 0);
    if (EFI_ERROR(status) || !RuntimeTextEqual(dynamic, L"NEW STRING VISIBLE")) goto fail;
    ProbeReport("RUNTIME REBUILT NEW_STRING PASS\n");
    status = gRuntimeString->SetString(gRuntimeString, rebuilt, newId, (const CHAR8 *)"en-US", L"UPDATED STRING VISIBLE", 0);
    if (EFI_ERROR(status)) goto fail;
    dynamicSize = sizeof(dynamic);
    status = gRuntimeString->GetString(gRuntimeString, (const CHAR8 *)"en-US", rebuilt, newId, dynamic, &dynamicSize, 0);
    if (EFI_ERROR(status) || !RuntimeTextEqual(dynamic, L"UPDATED STRING VISIBLE")) goto fail;
    ProbeReport("RUNTIME REBUILT SET_STRING PASS\n");
    UINT16 liveId = 0;
    status = newString(gRuntimeString, rebuilt, &liveId, (const CHAR8 *)"en-US", 0, L"RAM Disk Configuration", 0);
    if (EFI_ERROR(status) || liveId != 4 || !ProbeExactRead(rebuilt, liveId, ram) ||
        !ProbeRawText(rebuilt, liveId, L"RAM Disk Configuration")) goto fail;
    ProbeReport("RUNTIME LIVE NEW_STRING TRANSLATION PASS\n");
    status = gRuntimeString->SetString(gRuntimeString, rebuilt, liveId, (const CHAR8 *)"en-US",
                                         L"Press <Enter> to add/remove RAM disks.", 0);
    if (EFI_ERROR(status) || !ProbeExactRead(rebuilt, liveId, help) ||
        !ProbeRawText(rebuilt, liveId, L"Press <Enter> to add/remove RAM disks.")) goto fail;
    ProbeReport("RUNTIME LIVE SET_STRING TRANSLATION PASS\n");
    status = gRuntimeString->SetString(gRuntimeString, early, 2, (const CHAR8 *)"en-US", L"EXTERNAL UPDATE", 0);
    if (EFI_ERROR(status)) goto fail;
    if (EFI_ERROR(remove(database, unknown))) goto fail;
    unknown = 0;
    if (EFI_ERROR(RuntimeHiiStop())) goto fail;
    if (!ProbeText(late, 2, L"RAM Disk Configuration") ||
        !ProbeText(late, 3, L"Press <Enter> to add/remove RAM disks.") ||
        !ProbeText(high, 60000, L"RAM Disk Configuration") ||
        !ProbeText(rebuilt, liveId, L"Press <Enter> to add/remove RAM disks.")) goto fail;
    ProbeReport("RUNTIME RESTORE ORIGINAL PASS\n");
    if (!ProbeText(early, 2, L"EXTERNAL UPDATE") ||
        !ProbeText(rebuilt, newId, L"UPDATED STRING VISIBLE")) goto fail;
    ProbeReport("RUNTIME KEEP EXTERNAL UPDATE PASS\n");
    if (gRuntimeChanges || gRuntimePending || gRuntimeRestoreText || gRuntimeRestoreBytes ||
        gRuntimeNotify[0] || gRuntimeNotify[1] || gRuntimeEvent ||
        gRuntimeReadText || gRuntimeOriginalGetString || gRuntimeReadBusy) goto fail;
    ProbeReport("RUNTIME RESTORE CLEANUP PASS\n");
    if (EFI_ERROR(RuntimeHiiStart(gRuntimeBs)) || !ProbeTranslated(late, L"RAM Disk Configuration")) goto fail;
    if (EFI_ERROR(RuntimeHiiStop())) goto fail;
    if (!ProbeText(late, 2, L"RAM Disk Configuration")) goto fail;
    ProbeReport("RUNTIME RESTART PASS\n");
    remove(database, early);
    remove(database, late);
    remove(database, rebuilt);
    remove(database, high);
    ProbeReport("RUNTIME ALL PASS\n");
    for (;;) __asm__ volatile ("hlt");
fail:
    ProbeReport("RUNTIME FAIL\n");
    RuntimeHiiStop();
    for (;;) __asm__ volatile ("hlt");
}
