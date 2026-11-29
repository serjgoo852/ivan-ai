#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <dxgi1_2.h>
#include <wrl/client.h>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <string>

using Microsoft::WRL::ComPtr;

static std::string utf8(const wchar_t* value) {
    if (!value) return {};
    const int needed = WideCharToMultiByte(CP_UTF8, 0, value, -1, nullptr, 0, nullptr, nullptr);
    if (needed <= 1) return {};
    std::string out(static_cast<size_t>(needed), '\0');
    WideCharToMultiByte(CP_UTF8, 0, value, -1, out.data(), needed, nullptr, nullptr);
    out.resize(static_cast<size_t>(needed - 1));
    return out;
}

static std::string json_escape(const std::string& value) {
    std::string out;
    for (unsigned char ch : value) {
        switch (ch) {
        case '"': out += "\\\""; break;
        case '\\': out += "\\\\"; break;
        case '\n': out += "\\n"; break;
        case '\r': out += "\\r"; break;
        case '\t': out += "\\t"; break;
        default: if (ch >= 0x20) out += static_cast<char>(ch);
        }
    }
    return out;
}

int wmain() {
    ComPtr<IDXGIFactory1> factory;
    HRESULT hr = CreateDXGIFactory1(IID_PPV_ARGS(&factory));
    if (FAILED(hr)) {
        std::cerr << "CreateDXGIFactory1 failed: " << std::hex << hr << "\n";
        return 2;
    }

    std::cout << "{\"adapters\":[";
    bool first = true;
    for (UINT index = 0;; ++index) {
        ComPtr<IDXGIAdapter1> adapter;
        hr = factory->EnumAdapters1(index, &adapter);
        if (hr == DXGI_ERROR_NOT_FOUND) break;
        if (FAILED(hr)) {
            std::cerr << "EnumAdapters1 failed: " << std::hex << hr << "\n";
            return 3;
        }
        DXGI_ADAPTER_DESC1 desc{};
        if (FAILED(adapter->GetDesc1(&desc))) continue;

        if (!first) std::cout << ",";
        first = false;
        const bool software = (desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE) != 0;
        std::cout << "{"
                  << "\"name\":\"" << json_escape(utf8(desc.Description)) << "\","
                  << "\"vendor_id\":" << desc.VendorId << ","
                  << "\"device_id\":" << desc.DeviceId << ","
                  << "\"dedicated_video_memory_bytes\":" << desc.DedicatedVideoMemory << ","
                  << "\"dedicated_system_memory_bytes\":" << desc.DedicatedSystemMemory << ","
                  << "\"shared_system_memory_bytes\":" << desc.SharedSystemMemory << ","
                  << "\"software\":" << (software ? "true" : "false")
                  << "}";
    }
    std::cout << "]}\n";
    return 0;
}
