/* Living light and the traces of action (life.c): sunlit drifting motes, falling leaves,
   fireflies at night, scorch marks and embers where explosions went off. */
#ifndef LIFE_H
#define LIFE_H
#include "rt.h"

struct fx_view;
int life_setting(const char *name, float v);    /* 1 if the setting is ours; name NULL: defaults */
/* From rt_core.c's trace(), after the main trace of a camera (tracer buffers still bound):
   places this frame's particles and traces their sun shadow rays (LIFE_PASS kernel). */
void life_trace(const struct fx_view *v);
/* From post.c's run_post (after atmos.c): scorch decals + embers, then the particle splats. */
void life_apply(GLuint scene, u32 w, u32 h, int rgba8);
/* From fx.c: a new bright effect light (an explosion) at pos with the cluster's radius. */
void life_note_explosion(const float *pos, float radius, float power);
void life_frame_end(void);
/* From rt_core.c: a new match started (terrain drawn again after menus/loading): scorch marks are cleared. */
void life_new_match(void);
void life_forget(void);                         /* GL context gone / reload */

#endif
