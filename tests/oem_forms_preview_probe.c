#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <efi.h>

#define OEM_FORMS_PREVIEW_TEST_DATA
static const UINT8 gCBSForms[]={6,0,0,2,0x29,2}, gCBSStrings[]={6,0,0,4,0,0};
static const UINT8 gPBSForms[]={6,0,0,2,0x29,2}, gPBSStrings[]={6,0,0,4,1,0};
static const UINT8 gCBSMemory[16]={1,2,3}, gPBSMemory[8]={4,5,6};
#include "../src/oem_forms_preview.c"

static EFI_BOOT_SERVICES services;
static OEM_DATABASE database;
static OEM_ROUTING routing;
static UINTN allocations, frees, installs, removes, uninstalls, blocks, failInstall;
static EFI_STATUS allocationStatus, packageStatus, removeStatus, accessStatus, pathStatus, blockStatus;
static UINT8 packageCopy[256];
static UINTN packageSize;
static const CHAR16 *expectedRequest, *directRequest;
static const OEM_MODULE *expectedModule;
static const EFI_HANDLE driverHandle=(EFI_HANDLE)(UINTN)0x1234, hiiHandle=(EFI_HANDLE)(UINTN)0x5678;
static char removalOrder[32];
static UINTN orderLength;

static int SameText(const CHAR16 *left, const CHAR16 *right)
{
    while (*left && *left==*right) { left++; right++; }
    return *left==*right;
}

static EFI_STATUS EFIAPI Allocate(EFI_MEMORY_TYPE type, UINTN size, void **buffer)
{
    assert(type==EfiBootServicesData);
    if (EFI_ERROR(allocationStatus)) return allocationStatus;
    UINTN *base=malloc(16+size+16);
    assert(base);
    base[0]=size;
    base[1]=(UINTN)0x12345678;
    *buffer=(UINT8 *)base+16;
    memset((UINT8 *)*buffer+size,0xa5,16);
    allocations++;
    return EFI_SUCCESS;
}

static EFI_STATUS EFIAPI Free(void *buffer)
{
    UINTN *base=(UINTN *)((UINT8 *)buffer-16);
    assert(base[1]==(UINTN)0x12345678);
    for (UINTN i=0;i<16;i++) assert(((UINT8 *)buffer)[base[0]+i]==0xa5);
    free(base);
    frees++;
    return EFI_SUCCESS;
}

static void EFIAPI Copy(void *to, void *from, UINTN size) { memcpy(to,from,size); }

static EFI_STATUS EFIAPI Install(EFI_HANDLE *handle, EFI_GUID *guid, EFI_INTERFACE_TYPE type, void *interface)
{
    assert(type==EFI_NATIVE_INTERFACE && interface);
    assert(!memcmp(guid,&gOemPathGuid,sizeof(*guid)) || !memcmp(guid,&gOemAccessGuid,sizeof(*guid)));
    installs++;
    if (installs==failInstall) return EFI_DEVICE_ERROR;
    if (!*handle) *handle=driverHandle;
    assert(*handle==driverHandle);
    return EFI_SUCCESS;
}

static EFI_STATUS EFIAPI Uninstall(EFI_HANDLE handle, EFI_GUID *guid, void *interface)
{
    assert(handle==driverHandle && interface);
    uninstalls++;
    BOOLEAN access=!memcmp(guid,&gOemAccessGuid,sizeof(*guid));
    assert(access || !memcmp(guid,&gOemPathGuid,sizeof(*guid)));
    removalOrder[orderLength++]=access ? 'A' : 'P';
    return access ? accessStatus : pathStatus;
}

static EFI_STATUS EFIAPI NewPackage(void *self, const OEM_LIST_HEADER *list, EFI_HANDLE driver, EFI_HANDLE *hii)
{
    assert(self==&database && driver==driverHandle && list && hii);
    packageSize=list->Length;
    assert(packageSize<=sizeof(packageCopy));
    memcpy(packageCopy,list,packageSize);
    if (EFI_ERROR(packageStatus)) return packageStatus;
    *hii=hiiHandle;
    return EFI_SUCCESS;
}

static EFI_STATUS EFIAPI RemovePackage(void *self, EFI_HANDLE hii)
{
    assert(self==&database && hii==hiiHandle);
    removes++;
    removalOrder[orderLength++]='H';
    return removeStatus;
}

static EFI_STATUS EFIAPI Block(const void *self, const CHAR16 *request, const UINT8 *memory, UINTN size,
                               CHAR16 **results, CHAR16 **progress)
{
    assert(self==&routing && SameText(request,expectedRequest));
    assert(memory==expectedModule->Memory && size==expectedModule->MemorySize);
    if (directRequest) assert(request==directRequest);
    blocks++;
    *progress=(CHAR16 *)request+5;
    if (EFI_ERROR(blockStatus)) return blockStatus;
    assert(Allocate(EfiBootServicesData,12,(void **)results)==EFI_SUCCESS);
    memcpy(*results,L"VALUE",12);
    return EFI_SUCCESS;
}

static void Reset(OEM_MODULE *module)
{
    assert(allocations==frees);
    memset(module,0,sizeof(*module));
    memset(&services,0,sizeof(services));
    memset(&database,0,sizeof(database));
    memset(&routing,0,sizeof(routing));
    memset(removalOrder,0,sizeof(removalOrder));
    installs=removes=uninstalls=blocks=failInstall=orderLength=0;
    allocationStatus=packageStatus=removeStatus=accessStatus=pathStatus=blockStatus=EFI_SUCCESS;
    expectedRequest=directRequest=0;
    expectedModule=module;
    services.AllocatePool=Allocate; services.FreePool=Free; services.CopyMem=Copy;
    services.InstallProtocolInterface=Install; services.UninstallProtocolInterface=Uninstall;
    database.NewPackageList=NewPackage; database.RemovePackageList=RemovePackage;
    routing.BlockToConfig=Block;
    gOemBs=&services; gOemDb=&database; gOemRouting=&routing;
    EFI_GUID store={0x12345678,0xabcd,0xef01,{2,3,4,5,6,7,8,9}};
    EFI_GUID list={0x11223344,0x5566,0x7788,{0x99,0xaa,0xbb,0xcc,0xdd,0xee,0xff,0x10}};
    module->VarstoreGuid=store; module->ListGuid=list; module->Name=L"Ab"; module->MemorySize=16;
    for (UINTN i=0;i<module->MemorySize;i++) module->Memory[i]=(UINT8)(i^0xa5);
}

static EFI_STATUS Register(OEM_MODULE *module)
{
    return OemRegister(module,gCBSForms,sizeof(gCBSForms),gCBSStrings,sizeof(gCBSStrings));
}

static void TestPackages(void)
{
    OEM_MODULE module;
    Reset(&module);
    assert(Register(&module)==EFI_SUCCESS);
    assert(module.Driver==driverHandle && module.Hii==hiiHandle);
    assert(module.PathInstalled && module.AccessInstalled && installs==2);
    assert(sizeof(OEM_LIST_HEADER)==20 && sizeof(OEM_VENDOR_PATH)==24);
    assert(packageSize==20+sizeof(gCBSForms)+sizeof(gCBSStrings)+4);
    assert(!memcmp(packageCopy,&module.ListGuid,16));
    assert(!memcmp(packageCopy+20,gCBSForms,sizeof(gCBSForms)));
    assert(!memcmp(packageCopy+20+sizeof(gCBSForms),gCBSStrings,sizeof(gCBSStrings)));
    const UINT8 endPackage[]={4,0,0,0xdf};
    assert(!memcmp(packageCopy+packageSize-4,endPackage,4));
    assert(SameText(module.Header,L"GUID=78563412cdab01ef0203040506070809&NAME=00410062&PATH=04031400443322116655887799aabbccddeeff107fff0400"));
    assert(allocations==frees);
    assert(OemUnregister(&module)==EFI_SUCCESS);
    assert(!module.Driver && !module.Hii && !module.PathInstalled && !module.AccessInstalled);
    assert(!strcmp(removalOrder,"HAP"));
    assert(OemUnregister(&module)==EFI_SUCCESS && removes==1 && uninstalls==2);
}

static void TestExtract(void)
{
    OEM_MODULE module;
    CHAR16 full[512], *progress, *result;
    Reset(&module);
    assert(Register(&module)==EFI_SUCCESS);
    CHAR16 *end=OemAppend(full,module.Header);
    OemAppend(end,L"&OFFSET=0&WIDTH=0000000000000010");
    expectedRequest=full;
    assert(OemExtract(&module.Access,0,&progress,&result)==EFI_SUCCESS);
    assert(!progress && result && SameText(result,L"VALUE"));
    Free(result);
    assert(OemExtract(&module.Access,module.Header,&progress,&result)==EFI_SUCCESS);
    assert(progress==module.Header+OemTextLength(module.Header));
    Free(result);
    blockStatus=EFI_DEVICE_ERROR;
    assert(OemExtract(&module.Access,module.Header,&progress,&result)==EFI_DEVICE_ERROR);
    assert(progress==module.Header && !result);
    assert(OemExtract(&module.Access,0,&progress,&result)==EFI_DEVICE_ERROR && !progress && !result);
    blockStatus=EFI_SUCCESS;
    end=OemAppend(full,module.Header);
    OemAppend(end,L"&OFFSET=2&WIDTH=4");
    directRequest=full;
    assert(OemExtract(&module.Access,full,&progress,&result)==EFI_SUCCESS);
    assert(progress==full+5);
    Free(result);
    blockStatus=EFI_DEVICE_ERROR;
    assert(OemExtract(&module.Access,full,&progress,&result)==EFI_DEVICE_ERROR && progress==full+5 && !result);
    UINTN before=blocks;
    CHAR16 wrong[]=L"GUID=wrong";
    assert(OemExtract(&module.Access,wrong,&progress,&result)==EFI_NOT_FOUND);
    assert(progress==wrong && !result && blocks==before);
    end=OemAppend(full,module.Header);
    *end++='&';
    while (end<full+480) *end++='A';
    *end=0;
    assert(OemExtract(&module.Access,full,&progress,&result)==EFI_BAD_BUFFER_SIZE);
    assert(progress==full && !result && blocks==before);
    assert(OemExtract(0,0,&progress,&result)==EFI_INVALID_PARAMETER);
    assert(OemExtract(&module.Access,0,0,&result)==EFI_INVALID_PARAMETER);
    assert(OemExtract(&module.Access,0,&progress,0)==EFI_INVALID_PARAMETER);
    assert(OemUnregister(&module)==EFI_SUCCESS);
}

static void TestReadOnly(void)
{
    OEM_MODULE module;
    UINT8 memory[1725], value[16];
    CHAR16 configuration[]=L"GUID=any&VALUE=ffff", *progress=0;
    UINTN request=99;
    Reset(&module);
    memcpy(memory,module.Memory,sizeof(memory));
    memset(value,0xa5,sizeof(value));
    assert(OemRoute(&module.Access,configuration,&progress)==EFI_ACCESS_DENIED);
    assert(progress==configuration && module.RejectedWrites==1);
    assert(!memcmp(memory,module.Memory,sizeof(memory)));
    assert(OemRoute(0,configuration,&progress)==EFI_INVALID_PARAMETER);
    assert(OemRoute(&module.Access,0,&progress)==EFI_INVALID_PARAMETER);
    assert(OemRoute(&module.Access,configuration,0)==EFI_INVALID_PARAMETER);
    assert(OemCallback(&module.Access,3,0x7000,0,value,&request)==EFI_UNSUPPORTED && !request);
    for (UINTN i=0;i<sizeof(value);i++) assert(value[i]==0xa5);
    assert(!memcmp(memory,module.Memory,sizeof(memory)));
    assert(OemCallback(0,0,0,0,0,0)==EFI_UNSUPPORTED);
}

static void TestPartialRegistration(void)
{
    OEM_MODULE module;
    for (UINTN failure=1;failure<=4;failure++) {
        Reset(&module);
        if (failure<=2) failInstall=failure;
        if (failure==3) allocationStatus=EFI_OUT_OF_RESOURCES;
        if (failure==4) packageStatus=EFI_DEVICE_ERROR;
        assert(EFI_ERROR(Register(&module)));
        assert(!module.Hii && !removes);
        assert(module.PathInstalled==(failure>1));
        assert(module.AccessInstalled==(failure>2));
        assert(OemUnregister(&module)==EFI_SUCCESS);
        assert(!module.Driver && !module.Hii && !module.PathInstalled && !module.AccessInstalled);
        assert(!strcmp(removalOrder,failure==1 ? "" : failure==2 ? "P" : "AP"));
        assert(allocations==frees);
    }
}

static void TestCleanupRetry(void)
{
    OEM_MODULE module;
    Reset(&module);
    assert(Register(&module)==EFI_SUCCESS);
    removeStatus=EFI_DEVICE_ERROR; accessStatus=EFI_ACCESS_DENIED;
    assert(OemUnregister(&module)==EFI_DEVICE_ERROR);
    assert(module.Hii && module.AccessInstalled && module.PathInstalled && module.Driver);
    assert(!strcmp(removalOrder,"HA"));
    removeStatus=EFI_NOT_FOUND; accessStatus=EFI_NOT_FOUND; pathStatus=EFI_ACCESS_DENIED;
    assert(OemUnregister(&module)==EFI_ACCESS_DENIED);
    assert(!module.Hii && !module.AccessInstalled && module.PathInstalled && module.Driver);
    pathStatus=EFI_NOT_FOUND;
    assert(OemUnregister(&module)==EFI_SUCCESS);
    assert(!module.Driver && !module.PathInstalled);
    assert(!strcmp(removalOrder,"HAHAPP"));
    UINTN oldRemoves=removes, oldUninstalls=uninstalls;
    assert(OemUnregister(&module)==EFI_SUCCESS && removes==oldRemoves && uninstalls==oldUninstalls);
    Reset(&module);
    assert(Register(&module)==EFI_SUCCESS);
    removeStatus=EFI_DEVICE_ERROR;
    assert(OemUnregister(&module)==EFI_DEVICE_ERROR);
    assert(module.Hii && !module.AccessInstalled && module.PathInstalled && module.Driver);
    assert(!strcmp(removalOrder,"HA"));
    removeStatus=EFI_SUCCESS;
    assert(OemUnregister(&module)==EFI_SUCCESS && !module.Driver);
    assert(!strcmp(removalOrder,"HAHP"));
}

static SIMPLE_TEXT_OUTPUT_INTERFACE console;
static UINTN dimensions[5][2], queries, setModes, clears, selectedMode;
static EFI_STATUS queryStatus[5], setModeStatus, clearStatus;

static EFI_STATUS EFIAPI QueryMode(SIMPLE_TEXT_OUTPUT_INTERFACE *self, UINTN mode, UINTN *columns, UINTN *rows)
{
    assert(self==&console && mode<5 && columns && rows);
    queries++;
    *columns=dimensions[mode][0];
    *rows=dimensions[mode][1];
    return queryStatus[mode];
}

static EFI_STATUS EFIAPI SetMode(SIMPLE_TEXT_OUTPUT_INTERFACE *self, UINTN mode)
{
    assert(self==&console);
    setModes++; selectedMode=mode;
    return setModeStatus;
}

static EFI_STATUS EFIAPI ClearScreen(SIMPLE_TEXT_OUTPUT_INTERFACE *self)
{
    assert(self==&console && setModes==1);
    clears++;
    return clearStatus;
}

static void TestPrepareConsole(void)
{
    EFI_SYSTEM_TABLE st={0};
    SIMPLE_TEXT_OUTPUT_MODE mode={0};
    assert(OemPrepareConsole(&st)==EFI_UNSUPPORTED);
    st.ConOut=&console;
    assert(OemPrepareConsole(&st)==EFI_UNSUPPORTED);
    console.Mode=&mode; console.QueryMode=QueryMode; console.SetMode=SetMode; console.ClearScreen=ClearScreen;
    assert(OemPrepareConsole(&st)==EFI_UNSUPPORTED && !queries && !setModes && !clears);
    mode.MaxMode=5;
    for (UINTN i=0;i<5;i++) queryStatus[i]=EFI_DEVICE_ERROR;
    queryStatus[0]=EFI_SUCCESS;
    dimensions[0][1]=25;
    assert(OemPrepareConsole(&st)==EFI_UNSUPPORTED && queries==5 && !setModes && !clears);
    const UINTN sizes[5][2]={{80,25},{200,10},{240,80},{100,40},{125,32}};
    memcpy(dimensions,sizes,sizeof(dimensions));
    for (UINTN i=0;i<5;i++) queryStatus[i]=EFI_SUCCESS;
    queryStatus[2]=EFI_DEVICE_ERROR;
    queries=setModes=clears=0;
    assert(OemPrepareConsole(&st)==EFI_SUCCESS);
    assert(queries==5 && setModes==1 && selectedMode==3 && clears==1);
    queries=setModes=clears=0;
    setModeStatus=EFI_DEVICE_ERROR;
    assert(OemPrepareConsole(&st)==EFI_DEVICE_ERROR);
    assert(queries==5 && setModes==1 && selectedMode==3 && !clears);
    queries=setModes=clears=0;
    setModeStatus=EFI_SUCCESS; clearStatus=EFI_ACCESS_DENIED;
    assert(OemPrepareConsole(&st)==EFI_ACCESS_DENIED);
    assert(queries==5 && setModes==1 && selectedMode==3 && clears==1);
}

int main(void)
{
    TestPackages();
    TestExtract();
    TestReadOnly();
    TestPartialRegistration();
    TestCleanupRetry();
    TestPrepareConsole();
    assert(allocations==frees);
    puts("OEM forms preview: package fidelity, Progress ownership, read-only access, cleanup retries and console modes passed");
    return 0;
}
