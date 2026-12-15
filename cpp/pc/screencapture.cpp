// DSH Remote native helper: fast screenshot capture + monitor enumeration.
// Build: see build.ps1. Uses GDI BitBlt for capture and GDI+ for scaling/encoding.
#include <windows.h>
#include <gdiplus.h>
#include <stdio.h>
#include <stdlib.h>
#include <string>
#include <vector>

using namespace Gdiplus;

struct MonitorInfo {
    RECT rc;
    bool primary;
    std::wstring name;
};

static BOOL CALLBACK EnumProc(HMONITOR h, HDC, LPRECT, LPARAM lp) {
    std::vector<MonitorInfo>* out = reinterpret_cast<std::vector<MonitorInfo>*>(lp);
    MONITORINFOEXW mi;
    ZeroMemory(&mi, sizeof(mi));
    mi.cbSize = sizeof(mi);
    if (GetMonitorInfoW(h, &mi)) {
        MonitorInfo m;
        m.rc = mi.rcMonitor;
        m.primary = (mi.dwFlags & MONITORINFOF_PRIMARY) != 0;
        m.name = mi.szDevice;
        out->push_back(m);
    }
    return TRUE;
}

static bool GetEncoderClsid(const WCHAR* mime, CLSID* clsid) {
    UINT num = 0, size = 0;
    if (GetImageEncodersSize(&num, &size) != Ok || size == 0) return false;
    std::vector<BYTE> buf(size);
    ImageCodecInfo* codecs = reinterpret_cast<ImageCodecInfo*>(&buf[0]);
    if (GetImageEncoders(num, size, codecs) != Ok) return false;
    for (UINT i = 0; i < num; ++i) {
        if (wcscmp(codecs[i].MimeType, mime) == 0) {
            *clsid = codecs[i].Clsid;
            return true;
        }
    }
    return false;
}

static std::string Utf8(const std::wstring& s) {
    if (s.empty()) return std::string();
    int n = WideCharToMultiByte(CP_UTF8, 0, s.c_str(), (int)s.size(), nullptr, 0, nullptr, nullptr);
    std::string out(n, '\0');
    WideCharToMultiByte(CP_UTF8, 0, s.c_str(), (int)s.size(), &out[0], n, nullptr, nullptr);
    return out;
}

static std::string JsonEscape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 8);
    for (unsigned char c : s) {
        if (c == '\\') out += "\\\\";
        else if (c == '"') out += "\\\"";
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20) {
            char buf[8];
            sprintf(buf, "\\u%04x", (unsigned)c);
            out += buf;
        } else out += (char)c;
    }
    return out;
}

static int PrintScreens() {
    std::vector<MonitorInfo> mons;
    EnumDisplayMonitors(nullptr, nullptr, EnumProc, reinterpret_cast<LPARAM>(&mons));
    std::string js = "[";
    for (size_t i = 0; i < mons.size(); ++i) {
        const MonitorInfo& m = mons[i];
        if (i) js += ",";
        char buf[256];
        sprintf(buf, "{\"index\":%d,\"name\":\"%s\",\"width\":%d,\"height\":%d,\"x\":%d,\"y\":%d,\"primary\":%s}",
                (int)i, JsonEscape(Utf8(m.name)).c_str(),
                (int)(m.rc.right - m.rc.left), (int)(m.rc.bottom - m.rc.top),
                (int)m.rc.left, (int)m.rc.top, m.primary ? "true" : "false");
        js += buf;
    }
    js += "]";
    fwrite(js.data(), 1, js.size(), stdout);
    return 0;
}

static int Capture(const std::wstring& outPath, int monitor, double maxw, const std::wstring& fmt) {
    std::vector<MonitorInfo> mons;
    EnumDisplayMonitors(nullptr, nullptr, EnumProc, reinterpret_cast<LPARAM>(&mons));

    RECT rc;
    if (monitor >= 0 && monitor < (int)mons.size()) {
        rc = mons[monitor].rc;
    } else {
        rc.left = GetSystemMetrics(SM_XVIRTUALSCREEN);
        rc.top = GetSystemMetrics(SM_YVIRTUALSCREEN);
        rc.right = rc.left + GetSystemMetrics(SM_CXVIRTUALSCREEN);
        rc.bottom = rc.top + GetSystemMetrics(SM_CYVIRTUALSCREEN);
    }
    int sw = rc.right - rc.left;
    int sh = rc.bottom - rc.top;
    if (sw <= 0 || sh <= 0) return 2;

    double scale = 1.0;
    if (maxw > 0 && maxw < sw) scale = maxw / (double)sw;
    int w = (int)(sw * scale);
    int h = (int)(sh * scale);
    if (w < 1) w = 1;
    if (h < 1) h = 1;

    HDC sdc = GetDC(nullptr);
    if (!sdc) return 3;
    HDC mdc = CreateCompatibleDC(sdc);
    HBITMAP hb = CreateCompatibleBitmap(sdc, sw, sh);
    if (!mdc || !hb) {
        if (hb) DeleteObject(hb);
        if (mdc) DeleteDC(mdc);
        ReleaseDC(nullptr, sdc);
        return 4;
    }
    HGDIOBJ old = SelectObject(mdc, hb);
    BOOL ok = BitBlt(mdc, 0, 0, sw, sh, sdc, rc.left, rc.top, SRCCOPY | CAPTUREBLT);
    SelectObject(mdc, old);
    ReleaseDC(nullptr, sdc);
    DeleteDC(mdc);
    if (!ok) {
        DeleteObject(hb);
        return 5;
    }

    int result = 0;
    {
        Bitmap full(hb, nullptr);
        Bitmap small(w, h, PixelFormat32bppARGB);
        if (full.GetLastStatus() != Ok || small.GetLastStatus() != Ok) {
            result = 6;
        } else {
            {
                Graphics g(&small);
                g.SetInterpolationMode(InterpolationModeHighQualityBilinear);
                g.DrawImage(&full, 0, 0, w, h);
            }
            bool png = (fmt == L"png");
            CLSID clsid;
            if (!GetEncoderClsid(png ? L"image/png" : L"image/jpeg", &clsid)) {
                result = 7;
            } else {
                EncoderParameters ep;
                ep.Count = 1;
                ULONG quality = 95;
                ep.Parameter[0].Guid = EncoderQuality;
                ep.Parameter[0].Type = EncoderParameterValueTypeLong;
                ep.Parameter[0].NumberOfValues = 1;
                ep.Parameter[0].Value = &quality;
                Status st = small.Save(outPath.c_str(), &clsid, png ? nullptr : &ep);
                result = (st == Ok) ? 0 : 8;
            }
        }
    }
    DeleteObject(hb);
    return result;
}

int wmain(int argc, wchar_t** argv) {
    if (argc >= 2 && wcscmp(argv[1], L"screens") == 0) return PrintScreens();
    if (argc >= 6 && wcscmp(argv[1], L"screen") == 0) {
        GdiplusStartupInput input;
        ULONG_PTR token = 0;
        if (GdiplusStartup(&token, &input, nullptr) != Ok) return 9;
        int rc = Capture(argv[2], _wtoi(argv[3]), _wtof(argv[4]), argv[5]);
        GdiplusShutdown(token);
        return rc;
    }
    fwprintf(stderr, L"usage: dshnative screen <out> <monitor> <maxw> <jpeg|png> | dshnative screens\n");
    return 1;
}
