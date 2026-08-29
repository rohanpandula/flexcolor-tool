#include <windows.h>
#include <tlhelp32.h>
#include <stdio.h>
#include <string.h>

int main(int argc, char **argv) {
    const DWORD rvas[] = {0x99BD4D, 0x99AC06, 0x99B4A0};
    const DWORD value = 1;
    HANDLE snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    PROCESSENTRY32 entry = {0};
    int processes = 0;
    int writes = 0;
    int workers = 0;
    BOOL launch_worker = argc > 1 && _stricmp(argv[1], "worker") == 0;

    if (snapshot == INVALID_HANDLE_VALUE) {
        return 2;
    }
    entry.dwSize = sizeof(entry);
    if (Process32First(snapshot, &entry)) {
        do {
            if (_stricmp(entry.szExeFile, "FlexColor.exe") != 0) {
                continue;
            }
            processes++;
            DWORD module_base = 0;
            HANDLE modules = CreateToolhelp32Snapshot(
                TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32,
                entry.th32ProcessID
            );
            MODULEENTRY32 module = {0};
            module.dwSize = sizeof(module);
            if (modules != INVALID_HANDLE_VALUE && Module32First(modules, &module)) {
                do {
                    if (_stricmp(module.szModule, "FlexColor.dll") == 0) {
                        module_base = (DWORD)(ULONG_PTR)module.modBaseAddr;
                        break;
                    }
                } while (Module32Next(modules, &module));
            }
            if (modules != INVALID_HANDLE_VALUE) {
                CloseHandle(modules);
            }
            printf("pid=%lu base=%08lx\n", entry.th32ProcessID, module_base);
            if (module_base == 0) {
                continue;
            }
            HANDLE process = OpenProcess(
                PROCESS_QUERY_INFORMATION | PROCESS_VM_OPERATION | PROCESS_VM_WRITE |
                    PROCESS_VM_READ | PROCESS_CREATE_THREAD,
                FALSE,
                entry.th32ProcessID
            );
            if (process == NULL) {
                continue;
            }
            if (launch_worker) {
                LPVOID manager = NULL;
                SIZE_T read = 0;
                if (ReadProcessMemory(
                        process, (LPCVOID)(ULONG_PTR)(module_base + 0xAEB1B8),
                        &manager, sizeof(manager), &read) && manager != NULL) {
                    HANDLE thread = CreateRemoteThread(
                        process, NULL, 0,
                        (LPTHREAD_START_ROUTINE)(ULONG_PTR)(module_base + 0xAEB1D4),
                        manager, 0, NULL
                    );
                    if (thread != NULL) {
                        workers++;
                        CloseHandle(thread);
                    }
                }
                CloseHandle(process);
                continue;
            }
            for (size_t i = 0; i < sizeof(rvas) / sizeof(rvas[0]); i++) {
                SIZE_T written = 0;
                if (WriteProcessMemory(
                        process, (LPVOID)(ULONG_PTR)(module_base + rvas[i]), &value,
                        sizeof(value), &written) && written == sizeof(value)) {
                    writes++;
                }
            }
            CloseHandle(process);
        } while (Process32Next(snapshot, &entry));
    }
    CloseHandle(snapshot);
    printf("processes=%d writes=%d workers=%d\n", processes, writes, workers);
    return launch_worker ? (workers > 0 ? 0 : 1) : (writes > 0 ? 0 : 1);
}
