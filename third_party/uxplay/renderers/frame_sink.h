/* PhoneAgent fork: write decoded BGR frames into a memory-mapped file. */
#ifndef FRAME_SINK_H
#define FRAME_SINK_H

#include <gst/gst.h>

int frame_sink_enabled(void);
const char *frame_sink_path(void);
void frame_sink_attach(GstElement *pipeline);
void frame_sink_detach(void);

#endif
