/* PhoneAgent fork: latest decoded frame in a memory-mapped file.
 *
 * Layout, little-endian:
 *   0   char magic[8]     "PAFRM001"
 *   8   uint32 width
 *   12  uint32 height
 *   16  uint32 stride
 *   20  uint32 format     1 = BGR
 *   24  uint64 frame
 *   32  uint64 time_ns
 *   40  uint32 bytes
 *   44  uint32 seq        even when the frame is stable
 *   64  pixels
 */
#include "frame_sink.h"

#include <gst/app/gstappsink.h>
#include <gst/video/video.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <windows.h>
#else
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

#define HEADER_SIZE 64
#define MAX_W 4096
#define MAX_H 4096
#define MAP_SIZE (HEADER_SIZE + (MAX_W * MAX_H * 3))

static char g_path[1024];
static unsigned char *g_map;
static uint64_t g_frame;
static volatile int g_run;
static GThread *g_thread;
static GstElement *g_sink;

#ifdef _WIN32
static HANDLE g_file = INVALID_HANDLE_VALUE;
static HANDLE g_mapping;
#else
static int g_fd = -1;
#endif

static void write_u32(unsigned char *p, uint32_t v) {
    p[0] = (unsigned char)(v);
    p[1] = (unsigned char)(v >> 8);
    p[2] = (unsigned char)(v >> 16);
    p[3] = (unsigned char)(v >> 24);
}

static void write_u64(unsigned char *p, uint64_t v) {
    write_u32(p, (uint32_t)v);
    write_u32(p + 4, (uint32_t)(v >> 32));
}

int frame_sink_enabled(void) {
    const char *path = getenv("PHONEAGENT_FRAMES");
    return path && path[0];
}

const char *frame_sink_path(void) {
    return g_path;
}

static int map_file(const char *path) {
    if (g_map) {
        return 1;
    }
    snprintf(g_path, sizeof(g_path), "%s", path);
#ifdef _WIN32
    g_file = CreateFileA(path, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                         NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (g_file == INVALID_HANDLE_VALUE) {
        return 0;
    }
    {
        LARGE_INTEGER size;
        size.QuadPart = MAP_SIZE;
        if (!SetFilePointerEx(g_file, size, NULL, FILE_BEGIN) || !SetEndOfFile(g_file)) {
            return 0;
        }
    }
    g_mapping = CreateFileMappingA(g_file, NULL, PAGE_READWRITE, 0, MAP_SIZE, NULL);
    if (!g_mapping) {
        return 0;
    }
    g_map = (unsigned char *)MapViewOfFile(g_mapping, FILE_MAP_ALL_ACCESS, 0, 0, MAP_SIZE);
    return g_map != NULL;
#else
    g_fd = open(path, O_RDWR | O_CREAT, 0644);
    if (g_fd < 0) {
        return 0;
    }
    if (ftruncate(g_fd, MAP_SIZE) != 0) {
        return 0;
    }
    g_map = mmap(NULL, MAP_SIZE, PROT_READ | PROT_WRITE, MAP_SHARED, g_fd, 0);
    return g_map != MAP_FAILED;
#endif
}

static void write_frame(const unsigned char *src, int width, int height, int stride) {
    uint32_t seq;
    int y;
    int row_bytes;
    unsigned char *dst;
    if (!g_map || width <= 0 || height <= 0 || width > MAX_W || height > MAX_H) {
        return;
    }
    row_bytes = width * 3;
    seq = (uint32_t)g_map[44] | ((uint32_t)g_map[45] << 8) | ((uint32_t)g_map[46] << 16) | ((uint32_t)g_map[47] << 24);
    write_u32(g_map + 44, seq + 1);
    memcpy(g_map, "PAFRM001", 8);
    write_u32(g_map + 8, (uint32_t)width);
    write_u32(g_map + 12, (uint32_t)height);
    write_u32(g_map + 16, (uint32_t)row_bytes);
    write_u32(g_map + 20, 1);
    g_frame += 1;
    write_u64(g_map + 24, g_frame);
    write_u64(g_map + 32, (uint64_t)g_get_monotonic_time() * 1000);
    write_u32(g_map + 40, (uint32_t)(row_bytes * height));
    dst = g_map + HEADER_SIZE;
    for (y = 0; y < height; y++) {
        memcpy(dst + y * row_bytes, src + y * stride, (size_t)row_bytes);
    }
    write_u32(g_map + 44, seq + 2);
}

static gpointer pull_frames(gpointer data) {
    (void)data;
    while (g_run && g_sink) {
        GstSample *sample = gst_app_sink_try_pull_sample(GST_APP_SINK(g_sink), 100 * GST_MSECOND);
        GstCaps *caps;
        GstVideoInfo info;
        GstBuffer *buffer;
        GstMapInfo map;
        if (!sample) {
            continue;
        }
        caps = gst_sample_get_caps(sample);
        buffer = gst_sample_get_buffer(sample);
        if (caps && buffer && gst_video_info_from_caps(&info, caps) &&
            gst_buffer_map(buffer, &map, GST_MAP_READ)) {
            write_frame(map.data, info.width, info.height, info.stride[0]);
            gst_buffer_unmap(buffer, &map);
        }
        gst_sample_unref(sample);
    }
    return NULL;
}

void frame_sink_attach(GstElement *pipeline) {
    const char *path = getenv("PHONEAGENT_FRAMES");
    GstElement *sink;
    if (!path || !path[0] || !pipeline) {
        return;
    }
    if (!map_file(path)) {
        fprintf(stderr, "PhoneAgent frame buffer could not be created at %s\n", path);
        return;
    }
    sink = gst_bin_get_by_name(GST_BIN(pipeline), "phoneagent_frames");
    if (!sink) {
        return;
    }
    if (g_sink) {
        gst_object_unref(g_sink);
    }
    g_sink = sink;
    if (!g_thread) {
        g_run = 1;
        g_thread = g_thread_new("phoneagent-frames", pull_frames, NULL);
    }
}

void frame_sink_detach(void) {
    g_run = 0;
    if (g_thread) {
        g_thread_join(g_thread);
        g_thread = NULL;
    }
    if (g_sink) {
        gst_object_unref(g_sink);
        g_sink = NULL;
    }
}
