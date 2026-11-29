#ifndef UMAF_RUNTIME_CONSOLE_H
#define UMAF_RUNTIME_CONSOLE_H

#include <efi.h>

extern const unsigned char g_simple_font_pkg[];
extern const unsigned int g_simple_font_pkg_len;

static EFI_BOOT_SERVICES *gConsoleBs;
static SIMPLE_TEXT_OUTPUT_INTERFACE *gConsoleOutput;
static EFI_TEXT_OUTPUT_STRING gConsoleOriginalOutput;
static const UINT8 *gConsoleWideGlyphs;
static UINTN gConsoleWideCount;
static BOOLEAN gConsoleBusy;

static UINT16 RuntimeConsoleU16(const UINT8 *data)
{
    return (UINT16)(data[0] | ((UINT16)data[1] << 8));
}

static BOOLEAN RuntimeConsoleIsWide(CHAR16 character)
{
    UINTN first = 0, last = gConsoleWideCount;
    while (first < last) {
        UINTN middle = first + (last - first) / 2;
        UINT16 codepoint = RuntimeConsoleU16(gConsoleWideGlyphs + middle * 44);
        if (codepoint == character) return TRUE;
        if (codepoint < character) first = middle + 1;
        else last = middle;
    }
    return FALSE;
}

static EFI_STATUS EFIAPI RuntimeConsoleOutputString(SIMPLE_TEXT_OUTPUT_INTERFACE *output, CHAR16 *string)
{
    if (!gConsoleOriginalOutput) return EFI_NOT_STARTED;
    if (output != gConsoleOutput || !string || gConsoleBusy) return gConsoleOriginalOutput(output, string);
    UINTN length = 0;
    BOOLEAN hasWide = FALSE;
    while (string[length]) {
        if (RuntimeConsoleIsWide(string[length])) hasWide = TRUE;
        length++;
    }
    BOOLEAN staleWide = output->Mode && (output->Mode->Attribute & 0x80) != 0;
    if (!length || (!hasWide && !staleWide)) return gConsoleOriginalOutput(output, string);
    if (length > (((UINTN)~0 / sizeof(CHAR16)) - 2) / 2) return EFI_OUT_OF_RESOURCES;
    CHAR16 *encoded = 0;
    EFI_STATUS status = gConsoleBs->AllocatePool(EfiBootServicesData, (length * 2 + 2) * sizeof(CHAR16), (void **)&encoded);
    if (EFI_ERROR(status)) return status;
    UINTN used = 0;
    UINTN width = 0;
    for (UINTN index = 0; index < length; index++) {
        CHAR16 character = string[index];
        if (character == 0xFFF0 || character == 0xFFF1) continue;
        if (character == 0x1B) {
            encoded[used++] = character;
            if (index + 1 < length) {
                character = string[++index];
                encoded[used++] = character;
                if (character == '[') {
                    while (index + 1 < length) {
                        character = string[++index];
                        encoded[used++] = character;
                        if (character >= 0x40 && character <= 0x7E) break;
                    }
                }
            }
            continue;
        }
        if (character >= 0x20 && character != 0x7F) {
            UINTN desired = RuntimeConsoleIsWide(character) ? 2 : 1;
            if (desired != width) {
                encoded[used++] = desired == 2 ? 0xFFF1 : 0xFFF0;
                width = desired;
            }
        }
        encoded[used++] = character;
    }
    if (width == 2) encoded[used++] = 0xFFF0;
    encoded[used] = 0;
    // The legacy browser strips width controls before calling the console multiplexer.
    gConsoleBusy = TRUE;
    status = gConsoleOriginalOutput(output, encoded);
    gConsoleBusy = FALSE;
    gConsoleBs->FreePool(encoded);
    return status;
}

static EFI_STATUS RuntimeConsoleStart(EFI_BOOT_SERVICES *bs, SIMPLE_TEXT_OUTPUT_INTERFACE *output)
{
    if (!bs || !output || !output->OutputString || g_simple_font_pkg_len < 8) return EFI_INVALID_PARAMETER;
    if (gConsoleOutput) return EFI_ALREADY_STARTED;
    UINTN narrowCount = RuntimeConsoleU16(g_simple_font_pkg + 4);
    UINTN wideCount = RuntimeConsoleU16(g_simple_font_pkg + 6);
    UINTN length = g_simple_font_pkg[0] | ((UINTN)g_simple_font_pkg[1] << 8) | ((UINTN)g_simple_font_pkg[2] << 16);
    if (g_simple_font_pkg[3] != 0x07 || length != g_simple_font_pkg_len ||
        8 + narrowCount * 22 + wideCount * 44 != length) return EFI_COMPROMISED_DATA;
    const UINT8 *wideGlyphs = g_simple_font_pkg + 8 + narrowCount * 22;
    for (UINTN index = 1; index < wideCount; index++) {
        if (RuntimeConsoleU16(wideGlyphs + (index - 1) * 44) >= RuntimeConsoleU16(wideGlyphs + index * 44))
            return EFI_COMPROMISED_DATA;
    }
    gConsoleBs = bs;
    gConsoleOutput = output;
    gConsoleWideGlyphs = wideGlyphs;
    gConsoleWideCount = wideCount;
    gConsoleOriginalOutput = output->OutputString;
    output->OutputString = RuntimeConsoleOutputString;
    return EFI_SUCCESS;
}

static void RuntimeConsoleStop(void)
{
    if (gConsoleOutput && gConsoleOutput->OutputString == RuntimeConsoleOutputString)
        gConsoleOutput->OutputString = gConsoleOriginalOutput;
    gConsoleOutput = 0;
    gConsoleOriginalOutput = 0;
    gConsoleWideGlyphs = 0;
    gConsoleWideCount = 0;
    gConsoleBs = 0;
    gConsoleBusy = FALSE;
}

#endif
