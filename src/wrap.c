// 为 UMAF 会话安装字体与汉化，退出时恢复调用固件。
#include <efi.h>
#include <efiprot.h>
#include <efifs.h>
#include "runtime_hii.h"
#include "runtime_console.h"
#include "runtime_font.h"

static EFI_GUID gLoadedGuid = {0x5b1b31a1,0x9562,0x11d2,{0x8e,0x3f,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static EFI_GUID gFsGuid = {0x964e5b22,0x6459,0x11d2,{0x8e,0x39,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static EFI_GUID gInfoGuid = {0x09576e92,0x6d3f,0x11d2,{0x8e,0x39,0x00,0xa0,0xc9,0x69,0x72,0x3b}};

EFI_STATUS efi_main(EFI_HANDLE image, EFI_SYSTEM_TABLE *st)
{
    EFI_BOOT_SERVICES *bs = st->BootServices;
    EFI_LOADED_IMAGE_PROTOCOL *loaded = 0;
    EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *fs = 0;
    EFI_FILE_PROTOCOL *root = 0, *file = 0, *marker = 0;
    EFI_HANDLE core = 0;
    void *buffer = 0;
    BOOLEAN preview = FALSE, ranCore = FALSE;
    BOOLEAN fontStarted = FALSE, consoleStarted = FALSE, hiiStarted = FALSE;
    EFI_STATUS status = bs->HandleProtocol(image, &gLoadedGuid, (void **)&loaded);
    if (EFI_ERROR(status)) goto cleanup;
    status = bs->HandleProtocol(loaded->DeviceHandle, &gFsGuid, (void **)&fs);
    if (EFI_ERROR(status)) goto cleanup;
    status = fs->OpenVolume(fs, &root);
    if (EFI_ERROR(status)) goto cleanup;
    if (!EFI_ERROR(root->Open(root, &marker, L"UMAF_PREVIEW", EFI_FILE_MODE_READ, 0))) {
        preview = TRUE;
        marker->Close(marker);
    }
    status = root->Open(root, &file, L"BootCore.efi", EFI_FILE_MODE_READ, 0);
    if (EFI_ERROR(status)) goto cleanup;
    UINT8 info[512];
    UINTN infoSize = sizeof(info);
    status = file->GetInfo(file, &gInfoGuid, &infoSize, info);
    if (EFI_ERROR(status)) goto cleanup;
    UINTN size = ((EFI_FILE_INFO *)info)->FileSize;
    if (!size) { status = EFI_LOAD_ERROR; goto cleanup; }
    status = bs->AllocatePool(EfiBootServicesData, size, &buffer);
    if (EFI_ERROR(status)) goto cleanup;
    UINTN readSize = size;
    status = file->Read(file, &readSize, buffer);
    if (EFI_ERROR(status)) goto cleanup;
    if (readSize != size) { status = EFI_LOAD_ERROR; goto cleanup; }
    status = bs->LoadImage(FALSE, image, 0, buffer, size, &core);
    if (EFI_ERROR(status)) goto cleanup;
    bs->FreePool(buffer);
    buffer = 0;
    file->Close(file);
    file = 0;
    root->Close(root);
    root = 0;

    status = RuntimeFontStart(bs, g_simple_font_pkg, g_simple_font_pkg_len);
    if (EFI_ERROR(status)) goto cleanup;
    fontStarted = TRUE;
    status = RuntimeConsoleStart(bs, st->ConOut);
    if (EFI_ERROR(status)) goto cleanup;
    consoleStarted = TRUE;
    status = RuntimeHiiStart(bs);
    if (EFI_ERROR(status)) goto cleanup;
    hiiStarted = TRUE;
    status = bs->StartImage(core, 0, 0);
    ranCore = !EFI_ERROR(status);

cleanup:
    if (hiiStarted) {
        EFI_STATUS restored = RuntimeHiiStop();
        if (!EFI_ERROR(status) && EFI_ERROR(restored)) status = restored;
    }
    if (consoleStarted) RuntimeConsoleStop();
    if (fontStarted) {
        EFI_STATUS restored = RuntimeFontStop();
        if (!EFI_ERROR(status) && EFI_ERROR(restored)) status = restored;
    }
    if (buffer) bs->FreePool(buffer);
    if (file) file->Close(file);
    if (root) root->Close(root);
    if (core) bs->UnloadImage(core);
    // 该标记只由预览脚本写入临时 FAT，正式 U 盘不携带。
    if (preview && ranCore && !EFI_ERROR(status))
        st->RuntimeServices->ResetSystem(EfiResetShutdown, EFI_SUCCESS, 0, 0);
    return status;
}
