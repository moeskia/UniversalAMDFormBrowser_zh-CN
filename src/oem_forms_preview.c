#include <efi.h>
#include <stddef.h>
#ifndef OEM_FORMS_PREVIEW_TEST_DATA
#include "oem_forms_data.h"
#endif

typedef struct { EFI_GUID Guid; UINT32 Length; } OEM_LIST_HEADER;
typedef struct {
    EFI_STATUS (EFIAPI *NewPackageList)(void *, const OEM_LIST_HEADER *, EFI_HANDLE, EFI_HANDLE *);
    EFI_STATUS (EFIAPI *RemovePackageList)(void *, EFI_HANDLE);
} OEM_DATABASE;
typedef struct OEM_ACCESS OEM_ACCESS;
struct OEM_ACCESS {
    EFI_STATUS (EFIAPI *ExtractConfig)(const OEM_ACCESS *, const CHAR16 *, CHAR16 **, CHAR16 **);
    EFI_STATUS (EFIAPI *RouteConfig)(const OEM_ACCESS *, const CHAR16 *, CHAR16 **);
    EFI_STATUS (EFIAPI *Callback)(const OEM_ACCESS *, UINTN, UINT16, UINT8, void *, UINTN *);
};
typedef struct {
    void *ExtractConfig, *ExportConfig, *RouteConfig;
    EFI_STATUS (EFIAPI *BlockToConfig)(const void *, const CHAR16 *, const UINT8 *, UINTN, CHAR16 **, CHAR16 **);
    void *ConfigToBlock, *GetAltConfig;
} OEM_ROUTING;
typedef struct { UINTN LeftColumn, RightColumn, TopRow, BottomRow; } OEM_SCREEN;
typedef struct {
    EFI_STATUS (EFIAPI *SendForm)(const void *, EFI_HANDLE *, UINTN, const EFI_GUID *, UINT16, const OEM_SCREEN *, UINTN *);
    void *BrowserCallback;
} OEM_BROWSER;
typedef struct { EFI_DEVICE_PATH Header; EFI_GUID Guid; EFI_DEVICE_PATH End; } OEM_VENDOR_PATH;
typedef struct {
    OEM_ACCESS Access;
    OEM_VENDOR_PATH Path;
    EFI_HANDLE Driver, Hii;
    BOOLEAN PathInstalled, AccessInstalled;
    EFI_GUID ListGuid, FormsetGuid, VarstoreGuid;
    const CHAR16 *Name;
    UINT8 Memory[1725];
    UINTN MemorySize, Extracts, RejectedWrites;
    CHAR16 Header[256];
} OEM_MODULE;

static EFI_BOOT_SERVICES *gOemBs;
static OEM_DATABASE *gOemDb;
static OEM_ROUTING *gOemRouting;
static EFI_GUID gOemDbGuid = {0xef9fc172,0xa1b2,0x4693,{0xb3,0x27,0x6d,0x32,0xfc,0x41,0x60,0x42}};
static EFI_GUID gOemRoutingGuid = {0x587e72d7,0xcc50,0x4f79,{0x82,0x09,0xca,0x29,0x1f,0xc1,0xa1,0x0f}};
static EFI_GUID gOemBrowserGuid = {0xb9d4c360,0xbcfb,0x4f9b,{0x92,0x98,0x53,0xc1,0x36,0x98,0x22,0x58}};
static EFI_GUID gOemAccessGuid = {0x330d4706,0xf2a0,0x4e4f,{0xa3,0x69,0xb6,0x6f,0xa8,0xd5,0x43,0x85}};
static EFI_GUID gOemPathGuid = {0x09576e91,0x6d3f,0x11d2,{0x8e,0x39,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static OEM_MODULE gOemModules[2];

static void OemLog(const char *text, UINTN value)
{
    const char digits[] = "0123456789ABCDEF";
    while (*text) { __asm__ volatile ("outb %0, $0xe9" : : "a"(*text++)); }
    for (UINTN shift=sizeof(value)*2; shift--;) {
        char ch=digits[(value>>(shift*4))&15];
        __asm__ volatile ("outb %0, $0xe9" : : "a"(ch));
    }
    __asm__ volatile ("outb %0, $0xe9" : : "a"((char)10));
}

static UINTN OemTextLength(const CHAR16 *text)
{
    UINTN length=0;
    while (text[length]) length++;
    return length;
}

static CHAR16 *OemAppend(CHAR16 *out, const CHAR16 *text)
{
    while (*text) *out++=*text++;
    *out=0;
    return out;
}

static CHAR16 *OemHex(CHAR16 *out, UINTN value, UINTN digits)
{
    const CHAR16 hex[]=L"0123456789abcdef";
    for (UINTN i=digits;i--;) *out++=hex[(value>>(i*4))&15];
    *out=0;
    return out;
}

static CHAR16 OemLower(CHAR16 ch) { return ch>='A' && ch<='Z' ? ch+'a'-'A' : ch; }

static BOOLEAN OemMatchesHeader(const CHAR16 *request, const CHAR16 *header)
{
    while (*header) if (OemLower(*request++)!=OemLower(*header++)) return FALSE;
    return !*request || *request=='&';
}

static BOOLEAN OemHasOffset(const CHAR16 *text)
{
    const CHAR16 *key=L"&OFFSET=";
    for (;*text;text++) {
        UINTN i=0;
        while (key[i] && OemLower(text[i])==OemLower(key[i])) i++;
        if (!key[i]) return TRUE;
    }
    return FALSE;
}

static void OemMakeHeader(OEM_MODULE *module)
{
    CHAR16 *out=OemAppend(module->Header,L"GUID=");
    for (UINTN i=0;i<16;i++) out=OemHex(out,((UINT8 *)&module->VarstoreGuid)[i],2);
    out=OemAppend(out,L"&NAME=");
    for (const CHAR16 *name=module->Name;*name;name++) out=OemHex(out,*name,4);
    out=OemAppend(out,L"&PATH=");
    for (UINTN i=0;i<sizeof(module->Path);i++) out=OemHex(out,((UINT8 *)&module->Path)[i],2);
}

static EFI_STATUS EFIAPI OemExtract(const OEM_ACCESS *access, const CHAR16 *request, CHAR16 **progress, CHAR16 **results)
{
    if (!access || !progress || !results) return EFI_INVALID_PARAMETER;
    OEM_MODULE *module=(OEM_MODULE *)((UINT8 *)access - offsetof(OEM_MODULE,Access));
    *results=0;
    *progress=(CHAR16 *)request;
    if (request && !OemMatchesHeader(request,module->Header)) return EFI_NOT_FOUND;
    module->Extracts++;
    if (request && OemHasOffset(request))
        return gOemRouting->BlockToConfig(gOemRouting,request,module->Memory,module->MemorySize,results,progress);
    CHAR16 full[512];
    const CHAR16 *base=request ? request : module->Header;
    if (OemTextLength(base)>450) return EFI_BAD_BUFFER_SIZE;
    CHAR16 *out=OemAppend(full,base);
    out=OemAppend(out,L"&OFFSET=0&WIDTH=");
    OemHex(out,module->MemorySize,16);
    CHAR16 *localProgress=0;
    EFI_STATUS status=gOemRouting->BlockToConfig(gOemRouting,full,module->Memory,module->MemorySize,results,&localProgress);
    *progress=request ? (CHAR16 *)request + (EFI_ERROR(status) ? 0 : OemTextLength(request)) : 0;
    return status;
}

static EFI_STATUS EFIAPI OemRoute(const OEM_ACCESS *access, const CHAR16 *configuration, CHAR16 **progress)
{
    if (!access || !configuration || !progress) return EFI_INVALID_PARAMETER;
    OEM_MODULE *module=(OEM_MODULE *)((UINT8 *)access - offsetof(OEM_MODULE,Access));
    *progress=(CHAR16 *)configuration;
    module->RejectedWrites++;
    return EFI_ACCESS_DENIED;
}

static EFI_STATUS EFIAPI OemCallback(const OEM_ACCESS *access, UINTN action, UINT16 question, UINT8 type, void *value, UINTN *request)
{
    (void)access; (void)action; (void)question; (void)type; (void)value;
    if (request) *request=0;
    return EFI_UNSUPPORTED;
}

static EFI_STATUS OemRegister(OEM_MODULE *module, const UINT8 *forms, UINTN formsSize, const UINT8 *strings, UINTN stringsSize)
{
    module->Access.ExtractConfig=OemExtract;
    module->Access.RouteConfig=OemRoute;
    module->Access.Callback=OemCallback;
    module->Path.Header.Type=4;
    module->Path.Header.SubType=3;
    module->Path.Header.Length[0]=20;
    module->Path.Guid=module->ListGuid;
    module->Path.End.Type=0x7f;
    module->Path.End.SubType=0xff;
    module->Path.End.Length[0]=4;
    EFI_STATUS status=gOemBs->InstallProtocolInterface(&module->Driver,&gOemPathGuid,EFI_NATIVE_INTERFACE,&module->Path);
    if (EFI_ERROR(status)) return status;
    module->PathInstalled=TRUE;
    status=gOemBs->InstallProtocolInterface(&module->Driver,&gOemAccessGuid,EFI_NATIVE_INTERFACE,&module->Access);
    if (EFI_ERROR(status)) return status;
    module->AccessInstalled=TRUE;
    OemMakeHeader(module);
    UINTN size=sizeof(OEM_LIST_HEADER)+formsSize+stringsSize+4;
    OEM_LIST_HEADER *list=0;
    status=gOemBs->AllocatePool(EfiBootServicesData,size,(void **)&list);
    if (EFI_ERROR(status)) return status;
    list->Guid=module->ListGuid;
    list->Length=(UINT32)size;
    UINT8 *cursor=(UINT8 *)list+sizeof(*list);
    gOemBs->CopyMem(cursor,(void *)forms,formsSize);
    cursor+=formsSize;
    gOemBs->CopyMem(cursor,(void *)strings,stringsSize);
    cursor+=stringsSize;
    UINT32 end=0xdf000004;
    gOemBs->CopyMem(cursor,&end,4);
    status=gOemDb->NewPackageList(gOemDb,list,module->Driver,&module->Hii);
    gOemBs->FreePool(list);
    return status;
}

static EFI_STATUS OemUnregister(OEM_MODULE *module)
{
    EFI_STATUS result=EFI_SUCCESS, status;
    if (module->Hii) {
        status=gOemDb->RemovePackageList(gOemDb,module->Hii);
        if (!EFI_ERROR(status) || status==EFI_NOT_FOUND) module->Hii=0;
        else result=status;
    }
    if (module->AccessInstalled) {
        status=gOemBs->UninstallProtocolInterface(module->Driver,&gOemAccessGuid,&module->Access);
        if (!EFI_ERROR(status) || status==EFI_NOT_FOUND) module->AccessInstalled=FALSE;
        else if (!EFI_ERROR(result)) result=status;
    }
    if (!module->Hii && !module->AccessInstalled && module->PathInstalled) {
        status=gOemBs->UninstallProtocolInterface(module->Driver,&gOemPathGuid,&module->Path);
        if (!EFI_ERROR(status) || status==EFI_NOT_FOUND) module->PathInstalled=FALSE;
        else if (!EFI_ERROR(result)) result=status;
    }
    if (!module->Hii && !module->AccessInstalled && !module->PathInstalled) module->Driver=0;
    return result;
}

static EFI_STATUS OemPrepareConsole(EFI_SYSTEM_TABLE *st)
{
    SIMPLE_TEXT_OUTPUT_INTERFACE *output=st->ConOut;
    if (!output || !output->Mode) return EFI_UNSUPPORTED;
    UINTN best=0,area=0;
    for (INT32 mode=0;mode<output->Mode->MaxMode;mode++) {
        UINTN columns=0,rows=0;
        EFI_STATUS status=output->QueryMode(output,(UINTN)mode,&columns,&rows);
        if (!EFI_ERROR(status) && columns*rows>area) {
            best=(UINTN)mode;
            area=columns*rows;
        }
    }
    if (!area) return EFI_UNSUPPORTED;
    EFI_STATUS status=output->SetMode(output,best);
    if (EFI_ERROR(status)) return status;
    return output->ClearScreen(output);
}

EFI_STATUS efi_main(EFI_HANDLE image, EFI_SYSTEM_TABLE *st)
{
    (void)image;
    gOemBs=st->BootServices;
    OemLog("ORIGINAL_IFR_SIMULATED_MEMORY_READ_ONLY=",1);
    EFI_STATUS status=OemPrepareConsole(st);
    if (EFI_ERROR(status)) return status;
    status=gOemBs->LocateProtocol(&gOemDbGuid,0,(void **)&gOemDb);
    if (EFI_ERROR(status)) return status;
    status=gOemBs->LocateProtocol(&gOemRoutingGuid,0,(void **)&gOemRouting);
    if (EFI_ERROR(status)) return status;
    OEM_BROWSER *browser=0;
    status=gOemBs->LocateProtocol(&gOemBrowserGuid,0,(void **)&browser);
    if (EFI_ERROR(status)) return status;
    EFI_GUID formsets[2]={{0xb04535e3,0x3004,0x4946,{0x9e,0xb7,0x14,0x94,0x28,0x98,0x30,0x53}},
                          {0xb863b959,0x0ec6,0x4033,{0x99,0xc1,0x8f,0xd8,0x9f,0x04,0x02,0x22}}};
    EFI_GUID stores[2]={{0x3a997502,0x647a,0x4c82,{0x99,0x8e,0x52,0xef,0x94,0x86,0xa2,0x47}},
                        {0xa339d746,0xf678,0x49b3,{0x9f,0xc7,0x54,0xce,0x0f,0x9d,0xf2,0x26}}};
    for (UINTN i=0;i<2;i++) {
        OEM_MODULE *module=&gOemModules[i];
        EFI_GUID listGuid={0x76b1c362,0x5a75,0x498f,{0xa9,0xea,0x1b,0x86,0x55,0x42,0x26,(UINT8)i}};
        module->ListGuid=listGuid; module->FormsetGuid=formsets[i]; module->VarstoreGuid=stores[i];
        module->Name=i ? L"AMD_PBS_SETUP" : L"AmdSetup";
        module->MemorySize=i ? sizeof(gPBSMemory) : sizeof(gCBSMemory);
        if (module->MemorySize>sizeof(module->Memory)) { status=EFI_BAD_BUFFER_SIZE; break; }
        gOemBs->CopyMem(module->Memory,(void *)(i ? gPBSMemory : gCBSMemory),module->MemorySize);
        status=OemRegister(module,i ? gPBSForms : gCBSForms,i ? sizeof(gPBSForms) : sizeof(gCBSForms),
                           i ? gPBSStrings : gCBSStrings,i ? sizeof(gPBSStrings) : sizeof(gCBSStrings));
        OemLog(i ? "REGISTER_PBS=" : "REGISTER_CBS=",status);
        if (EFI_ERROR(status)) break;
    }
    if (!EFI_ERROR(status)) {
        for (UINTN i=0;i<2;i++) {
            OEM_MODULE *module=&gOemModules[i];
            UINTN request=0;
            OemLog(i ? "SEND_FORM_PBS_SIMULATED=" : "SEND_FORM_CBS_SIMULATED=",1);
            status=browser->SendForm(browser,&module->Hii,1,&module->FormsetGuid,i ? 11 : 0x7000,0,&request);
            OemLog(i ? "SEND_FORM_PBS_STATUS=" : "SEND_FORM_CBS_STATUS=",status);
            OemLog("EXTRACTS=",module->Extracts);
            OemLog("REJECTED_WRITES=",module->RejectedWrites);
            if (EFI_ERROR(status)) break;
        }
    }
    BOOLEAN retained=FALSE;
    for (UINTN i=0;i<2;i++) {
        EFI_STATUS cleanup=OemUnregister(&gOemModules[i]);
        if (!EFI_ERROR(status) && EFI_ERROR(cleanup)) status=cleanup;
        if (gOemModules[i].Driver) retained=TRUE;
    }
    OemLog("FINAL_STATUS=",status);
    // Returning an EFI application unloads its code; keep failed protocol removals valid until the VM is stopped.
    if (retained) {
        OemLog("CLEANUP_FAILED_IMAGE_RETAINED=",1);
        for (;;) gOemBs->Stall(1000000);
    }
    return status;
}
