// 注入点阵字体，并在 UMAF 运行期间补齐控制台宽度和动态 HII 汉化。
#include <efi.h>
#include <efiprot.h>
#include <efifs.h>
#include "runtime_hii.h"
#include "runtime_console.h"

typedef struct { EFI_GUID PackageListGuid; UINT32 PackageLength; } MY_LIST_HDR;
typedef struct {
    EFI_STATUS(EFIAPI *NewPackageList)(void *This, MY_LIST_HDR *PackageList,
                                       EFI_HANDLE DriverHandle, void **HiiHandle);
    EFI_STATUS(EFIAPI *RemovePackageList)(void *This, EFI_HANDLE HiiHandle);
    void *UpdatePackageList;
    EFI_STATUS(EFIAPI *ListPackageLists)(const void *This, UINT8 PackageType, const EFI_GUID *PackageGuid,
                                         UINTN *HandleBufferLength, EFI_HANDLE *Handle);
    void *Rest[6];
} MY_DB;

static EFI_GUID gDBGuid      = {0xef9fc172,0xa1b2,0x4693,{0xb3,0x27,0x6d,0x32,0xfc,0x41,0x60,0x42}};
static EFI_GUID gLoadedGuid  = {0x5b1b31a1,0x9562,0x11d2,{0x8e,0x3f,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static EFI_GUID gFsGuid      = {0x964e5b22,0x6459,0x11d2,{0x8e,0x39,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static EFI_GUID gInfoGuid    = {0x09576e92,0x6d3f,0x11d2,{0x8e,0x39,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static EFI_GUID gOursGuid    = {0x9c31a7d4,0x5e82,0x4b06,{0x87,0x1d,0x63,0x2f,0x94,0x0a,0xc8,0x51}};

extern const unsigned char g_simple_font_pkg[];
extern const unsigned int g_simple_font_pkg_len;

#define EFI_HII_PACKAGE_SIMPLE_FONTS 0x07

EFI_STATUS efi_main(EFI_HANDLE image, EFI_SYSTEM_TABLE *st)
{
    EFI_BOOT_SERVICES *bs = st->BootServices;
    MY_DB *db = 0;
    EFI_STATUS s = bs->LocateProtocol(&gDBGuid, 0, (void **)&db);
    if (EFI_ERROR(s)) return 1;

    // Remove every package list that carries a simple-font package.
    EFI_HANDLE *fontLists = 0;
    UINTN fontBufferLength = 0;
    s = db->ListPackageLists(db, EFI_HII_PACKAGE_SIMPLE_FONTS, 0, &fontBufferLength, 0);
    if (s == EFI_BUFFER_TOO_SMALL) {
        if (fontBufferLength == 0 || fontBufferLength % sizeof(*fontLists) != 0) return EFI_DEVICE_ERROR;
        s = bs->AllocatePool(EfiBootServicesData, fontBufferLength, (void **)&fontLists);
        if (EFI_ERROR(s)) return s;
        s = db->ListPackageLists(db, EFI_HII_PACKAGE_SIMPLE_FONTS, 0, &fontBufferLength, fontLists);
        if (EFI_ERROR(s) && s != EFI_NOT_FOUND) {
            bs->FreePool(fontLists);
            return s;
        }
        if (s != EFI_NOT_FOUND) {
            UINTN fontCount = fontBufferLength / sizeof(*fontLists);
            for (UINTN i = 0; i < fontCount; i++) {
                s = db->RemovePackageList(db, fontLists[i]);
                if (EFI_ERROR(s) && s != EFI_NOT_FOUND) {
                    bs->FreePool(fontLists);
                    return s;
                }
            }
        }
        bs->FreePool(fontLists);
    } else if (s != EFI_NOT_FOUND) {
        return EFI_ERROR(s) ? s : EFI_DEVICE_ERROR;
    }

    // Install our ASCII + CJK cell font.
    UINTN listLen = sizeof(MY_LIST_HDR) + g_simple_font_pkg_len + 4;
    MY_LIST_HDR *list = 0;
    s = bs->AllocatePool(EfiBootServicesData, listLen, (void **)&list);
    if (EFI_ERROR(s)) return s;
    bs->CopyMem(list, &gOursGuid, sizeof(EFI_GUID));
    list->PackageLength = (UINT32)listLen;
    UINT8 *p = (UINT8 *)list + sizeof(MY_LIST_HDR);
    bs->CopyMem(p, (void *)g_simple_font_pkg, g_simple_font_pkg_len);
    p += g_simple_font_pkg_len;
    UINT32 end = 4 | (0xDFu << 24);
    bs->CopyMem(p, &end, 4);
    void *h = 0;
    s = db->NewPackageList(db, list, 0, &h);
    // NewPackageList copies the package data into the HII database.
    bs->FreePool(list);
    if (EFI_ERROR(s)) return s;

    EFI_LOADED_IMAGE_PROTOCOL *li = 0;
    if (EFI_ERROR(bs->HandleProtocol(image, &gLoadedGuid, (void **)&li))) return 1;
    EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *fs = 0;
    if (EFI_ERROR(bs->HandleProtocol(li->DeviceHandle, &gFsGuid, (void **)&fs))) return 1;
    EFI_FILE_PROTOCOL *root = 0;
    if (EFI_ERROR(fs->OpenVolume(fs, &root))) return 1;
    EFI_FILE_PROTOCOL *file = 0;
    // BootCore.efi 必须位于 FAT 根目录，不能放在 EFI\Boot\ 下。
    if (EFI_ERROR(root->Open(root, &file, L"BootCore.efi", EFI_FILE_MODE_READ, 0))) return 1;
    UINT8 info[512];
    UINTN infoSize = sizeof(info);
    if (EFI_ERROR(file->GetInfo(file, &gInfoGuid, &infoSize, info))) return 1;
    UINTN size = ((EFI_FILE_INFO *)info)->FileSize;
    void *buf = 0;
    if (EFI_ERROR(bs->AllocatePool(EfiBootServicesData, size, &buf))) return 1;
    if (EFI_ERROR(file->Read(file, &size, buf))) return 1;
    EFI_HANDLE core = 0;
    if (EFI_ERROR(bs->LoadImage(FALSE, image, 0, buf, size, &core))) return 1;
    s = RuntimeConsoleStart(bs, st->ConOut);
    if (EFI_ERROR(s)) {
        bs->UnloadImage(core);
        return s;
    }
    s = RuntimeHiiStart(bs);
    if (EFI_ERROR(s)) {
        RuntimeConsoleStop();
        bs->UnloadImage(core);
        return s;
    }
    s = bs->StartImage(core, 0, 0);
    RuntimeHiiStop();
    RuntimeConsoleStop();
    return s;
}
