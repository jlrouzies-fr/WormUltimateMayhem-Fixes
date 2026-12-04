/*
 * Living light and the traces of action (part of wumrt_core.dll).
 *
 *   motes      drifting pollen in the air on day levels: chunky soft balls that glint where the
 *              sun reaches them (a traced shadow ray per mote) and almost vanish in shade;
 *   leaves     a few leaves tumbling down through the light (day);
 *   fireflies  slow wandering green-yellow lights that blink on night levels;
 *   scorch     charred, irregular marks left on the ground where explosions went off;
 *   embers     glowing spots in a fresh scorch mark that flicker and die down.
 *
 * Particles carry no state: their positions are a hash of their number and the time, wrapped
 * into a box anchored in the world around the point the camera looks at (so they stay put
 * when the camera moves and the box follows it, without popping: they fade at the box's faces).
 * The LIFE_PASS kernel (wumrt_trace.comp, dispatched from rt_core.c's trace() with the
 * tracer's buffers bound) places them and traces the motes' and leaves' sun shadow rays into
 * a buffer; wumrt_life.comp (from post.c's run_post, after atmos.c, before bloom and the tone
 * curve) draws scorch decals + embers on the scene texture, then splats the particles with a
 * depth test against the traced mask. Explosions come from fx.c (a new effect light brighter
 * than 400, the "BOOM"), so scorch marks and embers need fx = 1.
 *
 * Settings (wumrt.ini; every one 0 = off in code):
 *   motes, fireflies, leaves, scorch, embers         0/1 each
 *   motes_count (160), motes_size (2.4), motes_bright (1)        world units: a worm is ~25 tall
 *   fireflies_count (48), fireflies_size (1.6), fireflies_bright (1)
 *   leaves_count (60), leaves_size (6)          big enough to read as leaves at 480x270
 *   life_box (260)          width of the box around the view's focus the particles live in
 *   scorch_strength (0.8), scorch_time (300 s to fade), scorch_size (1)
 *   embers_time (6 s), embers_bright (1)
 *   scorch_smoke            0/1: chunky smouldering wisps rising from fresh scorch marks (smoke
 *                           stream; wumrt_life.comp PASS 3, its own program: a failure there
 *                           leaves the rest on); scorch_smoke_time (8 s of smouldering),
 *                           scorch_smoke_size (1), scorch_smoke_alpha (0.55),
 *                           scorch_smoke_loop (1 = the wisps start again when they end: to judge
 *                           them on a paused view, with scorch_test)
 *   life_log                1 = log counts and GPU time every 300 frames
 */
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "rt.h"
#include "post.h"
#include "fx.h"
#include "life.h"

#define GL_RGBA16F 0x881A
#define GL_READ_ONLY 0x88B8
#define GL_READ_WRITE 0x88BA
#define GL_TEXTURE0 0x84C0
#define GL_ACTIVE_TEXTURE 0x84E0
#define GL_SHADER_IMAGE_ACCESS_BARRIER_BIT 0x20
#define GL_TEXTURE_FETCH_BARRIER_BIT 0x8
#define GL_SHADER_STORAGE_BARRIER_BIT 0x2000
#define GL_SHADER_STORAGE_BUFFER 0x90D2
#define GL_DYNAMIC_DRAW 0x88E8
#define LF_TIMESTAMP 0x8E28
#define LF_QUERY_RESULT 0x8866
#define LF_QUERY_RESULT_AVAILABLE 0x8867
#define LF_UNIT 25              /* texture unit for the mask sampler (atmos uses 24, post 12..) */
#define MAX_PART 512            /* particles in all (8 work groups of 64) */
#define MAX_SCORCH 32

static struct {
    int motes, fireflies, leaves, scorch, embers, log;
    float motes_count, motes_size, motes_bright;
    float ff_count, ff_size, ff_bright;
    float leaves_count, leaves_size;
    float box;
    float scorch_strength, scorch_time, scorch_size;
    float embers_time, embers_bright;
    float scorch_test;          /* >0: a test mark of this radius where the view looks (placed once) */
    float night;                /* life_night: -1 measured (default), 0 force day, 1 force night */
    int smoke, smoke_loop;      /* scorch_smoke (smoke stream) */
    float smoke_time, smoke_size, smoke_alpha;
    int hold;                   /* hold_drift (set by wumrt.c): the life clock stands still */
} S;
#define WISP_LIFE 4.0f          /* seconds a wisp puff rises and fades (LIFE in wumrt_life.comp PASS 3) */

static void defaults(void)
{
    memset(&S, 0, sizeof S);
    S.motes_count = 160; S.motes_size = 1.5f; S.motes_bright = 1;
    S.ff_count = 48; S.ff_size = 1.6f; S.ff_bright = 1;
    S.leaves_count = 24; S.leaves_size = 3.0f;      /* textures r15: a few, a third of the old size */
    S.box = 260;
    S.scorch_strength = 0.8f; S.scorch_time = 300; S.scorch_size = 1;
    S.embers_time = 6; S.embers_bright = 1;
    S.night = -1;
    S.smoke_time = 8; S.smoke_size = 1; S.smoke_alpha = 0.55f;
}

static int test_replace = 1;    /* settings were (re)read: scorch_test places its mark again */

int life_setting(const char *name, float v)
{
    static int started;
    if (!started) { defaults(); started = 1; }
    if (!name) { defaults(); test_replace = 1; return 1; }
#define F(key, field) if (!strcmp(name, key)) { field = v; return 1; }
#define I(key, field) if (!strcmp(name, key)) { field = (int)v; return 1; }
    I("motes", S.motes) I("fireflies", S.fireflies) I("leaves", S.leaves) I("scorch", S.scorch) I("embers", S.embers)
    I("life_log", S.log) I("life_hold", S.hold)
    F("motes_count", S.motes_count) F("motes_size", S.motes_size) F("motes_bright", S.motes_bright)
    F("fireflies_count", S.ff_count) F("fireflies_size", S.ff_size) F("fireflies_bright", S.ff_bright)
    F("leaves_count", S.leaves_count) F("leaves_size", S.leaves_size)
    F("life_box", S.box)
    F("scorch_strength", S.scorch_strength) F("scorch_time", S.scorch_time) F("scorch_size", S.scorch_size)
    F("embers_time", S.embers_time) F("embers_bright", S.embers_bright)
    F("scorch_test", S.scorch_test)
    F("life_night", S.night)
    I("scorch_smoke", S.smoke) I("scorch_smoke_loop", S.smoke_loop)
    F("scorch_smoke_time", S.smoke_time) F("scorch_smoke_size", S.smoke_size) F("scorch_smoke_alpha", S.smoke_alpha)
#undef F
#undef I
    return 0;
}

/* ---- explosions -> scorch marks ------------------------------------------------------ */
static struct { float pos[3], radius, born, seed; int used; } scorch[MAX_SCORCH];
static u32 scorch_next;

static float now_s(void)
{
    static DWORD t0;
    static float held = -1;
    DWORD t = GetTickCount();
    float v;
    if (!t0) t0 = t;
    v = (float)((t - t0) % 3600000u) / 1000.0f;
    /* hold_drift (textures r15): particles, ember flicker and mark ages stand still, so the off and
       on shots of a review pair show the same moment */
    if (S.hold) { if (held < 0) held = v; return held; }
    held = -1;
    return v;
}

static int test_slot = -1;      /* the scorch_test mark's slot */

void life_note_explosion(const float *pos, float radius, float power)
{
    int i;
    float r = radius * 0.45f;
    if (power < 0) {                /* the test mark: its own slot, no merging with real ones */
        r = radius;
        if (r < 5) r = 5;
        if (r > 60) r = 60;
        i = test_slot >= 0 ? test_slot : (int)(scorch_next++ % MAX_SCORCH);
        test_slot = i;
        memcpy(scorch[i].pos, pos, 12);
        scorch[i].radius = r;
        scorch[i].born = now_s();
        scorch[i].seed = 0.37f;
        scorch[i].used = 1;
        return;
    }
    if (r < 14) r = 14;
    if (r > 40) r = 40;
    for (i = 0; i < MAX_SCORCH; i++)       /* the same blast seen again (a paused frame, a settings reload) */
        if (scorch[i].used) {
            float d2 = 0;
            int k;
            for (k = 0; k < 3; k++) d2 += (pos[k] - scorch[i].pos[k]) * (pos[k] - scorch[i].pos[k]);
            if (d2 < scorch[i].radius * scorch[i].radius * 0.25f) { if (r > scorch[i].radius) scorch[i].radius = r; return; }
        }
    i = (int)(scorch_next++ % MAX_SCORCH);
    if (i == test_slot) test_slot = -1;
    memcpy(scorch[i].pos, pos, 12);
    scorch[i].radius = r;
    scorch[i].born = now_s();
    scorch[i].seed = (float)((scorch_next * 2654435761u) % 1000u) / 1000.0f;
    scorch[i].used = 1;
    if (S.log) rt_log("life: scorch %u at %.1f %.1f %.1f r %.1f", scorch_next, pos[0], pos[1], pos[2], r);
}

/* ---- GL -------------------------------------------------------------------------------- */
static struct {
    void (APIENTRY *UseProgram)(GLuint);
    GLint (APIENTRY *GetUniformLocation)(GLuint, const char *);
    void (APIENTRY *Uniform1i)(GLint, GLint);
    void (APIENTRY *Uniform3f)(GLint, float, float, float);
    void (APIENTRY *Uniform4f)(GLint, float, float, float, float);
    void (APIENTRY *UniformMatrix4fv)(GLint, GLsizei, GLboolean, const float *);
    void (APIENTRY *DispatchCompute)(GLuint, GLuint, GLuint);
    void (APIENTRY *MemoryBarrier)(GLbitfield);
    void (APIENTRY *BindImageTexture)(GLuint, GLuint, GLint, GLboolean, GLint, GLenum, GLenum);
    void (APIENTRY *ActiveTexture)(GLenum);
    void (APIENTRY *DeleteProgram)(GLuint);
    void (APIENTRY *GenBuffers)(GLsizei, GLuint *);
    void (APIENTRY *BindBuffer)(GLenum, GLuint);
    void (APIENTRY *BufferData)(GLenum, ptrdiff_t, const void *, GLenum);
    void (APIENTRY *BindBufferBase)(GLenum, GLuint, GLuint);
    void (APIENTRY *GenQueries)(GLsizei, GLuint *);
    void (APIENTRY *QueryCounter)(GLuint, GLenum);
    void (APIENTRY *GetQueryObjectuiv)(GLuint, GLenum, GLuint *);
    void (APIENTRY *GetQueryObjectui64v)(GLuint, GLenum, unsigned long long *);
} G;
static int g_state;
static struct {
    HGLRC ctx;
    GLuint tprog, for_main;     /* LIFE_PASS variant of the tracer, and the tracer program it was made for */
    GLuint prog[4][2];          /* wumrt_life.comp [pass 1 decals, pass 2 splats, pass 0 night, pass 4 pick][rgba16f, rgba8] */
    GLuint pbuf, sbuf;          /* particles, scorch marks */
    GLuint day;                 /* 1x1 RGBA32F: measured night (PASS 0) */
    GLuint pick;                /* 1x1 RGBA32F: surface under the test mark's view point (PASS 4) */
    int failed, tfailed;
    u32 frame_area, frame_id, placed_frame;     /* the largest camera traced this frame = the main view */
    int nmotes, nff, nleaves, night_known; float night;
    GLuint q[4][2]; int q_pending[4], q_next, q_made;
    double gpu_ms; u32 gpu_n, runs, frames, scorch_drawn;
    int fail_why; u32 night_runs, part_runs;      /* for the log: why nothing ran (1 programs, 2 no mask/camera) */
    GLuint wprog[2]; int wfailed, wlogged;     /* scorch_smoke: PASS 3 [rgba16f, rgba8] */
} X;
static u32 frame_counter;

static int init(void)
{
    static const char *names[] = { "glUseProgram", "glGetUniformLocation", "glUniform1i", "glUniform3f", "glUniform4f",
        "glUniformMatrix4fv", "glDispatchCompute", "glMemoryBarrier", "glBindImageTexture", "glActiveTexture", "glDeleteProgram",
        "glGenBuffers", "glBindBuffer", "glBufferData", "glBindBufferBase",
        "glGenQueries", "glQueryCounter", "glGetQueryObjectuiv", "glGetQueryObjectui64v" };
    PROC *slot = (PROC *)&G;
    int i;
    HGLRC ctx = wglGetCurrentContext();
    if (g_state < 0) return 0;
    if (!g_state) {
        for (i = 0; i < (int)(sizeof names / sizeof names[0]); i++)
            if (!(slot[i] = rt_real_proc(names[i]))) { g_state = -1; rt_log("life: %s missing; off", names[i]); return 0; }
        g_state = 1;
    }
    if (X.ctx != ctx) { memset(&X, 0, sizeof X); X.ctx = ctx; }
    if (!X.pbuf) {
        static const float zero[MAX_PART * 12];
        G.GenBuffers(1, &X.pbuf);
        G.BindBuffer(GL_SHADER_STORAGE_BUFFER, X.pbuf);
        G.BufferData(GL_SHADER_STORAGE_BUFFER, sizeof zero, zero, GL_DYNAMIC_DRAW);
        G.GenBuffers(1, &X.sbuf);
        G.BindBuffer(GL_SHADER_STORAGE_BUFFER, X.sbuf);
        G.BufferData(GL_SHADER_STORAGE_BUFFER, MAX_SCORCH * 32, zero, GL_DYNAMIC_DRAW);
        G.BindBuffer(GL_SHADER_STORAGE_BUFFER, 0);
    }
    if (!X.q_made) { G.GenQueries(8, &X.q[0][0]); X.q_made = 1; }
    if (!X.day) {
        GLint prev = 0;
        static const float zero4[4] = { 0, 0, 0, 0 };
        void (APIENTRY *TexStorage2D)(GLenum, GLsizei, GLenum, GLsizei, GLsizei) =
            (void (APIENTRY *)(GLenum, GLsizei, GLenum, GLsizei, GLsizei))rt_real_proc("glTexStorage2D");
        if (!TexStorage2D) return 0;
        glGetIntegerv(GL_TEXTURE_BINDING_2D, &prev);
        glGenTextures(1, &X.day);
        glBindTexture(GL_TEXTURE_2D, X.day);
        TexStorage2D(GL_TEXTURE_2D, 1, 0x8814 /* RGBA32F */, 1, 1);
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 1, 1, GL_RGBA, GL_FLOAT, zero4);
        glGenTextures(1, &X.pick);
        glBindTexture(GL_TEXTURE_2D, X.pick);
        TexStorage2D(GL_TEXTURE_2D, 1, 0x8814, 1, 1);
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 1, 1, GL_RGBA, GL_FLOAT, zero4);
        glBindTexture(GL_TEXTURE_2D, (GLuint)prev);
    }
    return 1;
}

static void set4(GLuint p, const char *n, float a, float b, float c, float d)
{
    GLint l = G.GetUniformLocation(p, n);
    if (l >= 0) G.Uniform4f(l, a, b, c, d);
}
static void set3(GLuint p, const char *n, const float *v)
{
    GLint l = G.GetUniformLocation(p, n);
    if (l >= 0) G.Uniform3f(l, v[0], v[1], v[2]);
}

/* night 0..1 from the sun's colour (dim or bluish = night), as post.c's mood grade */
static float night_from(const float *col)
{
    float l = 0.2126f * col[0] + 0.7152f * col[1] + 0.0722f * col[2], blue = col[2] - col[0];
    float dim = l < 0.2f ? 1.0f : l > 0.4f ? 0.0f : (0.4f - l) / 0.2f;
    float bl = blue <= 0 ? 0.0f : blue > 0.1f ? 1.0f : blue / 0.1f;
    return dim > bl ? dim : bl;
}

/* ---- particles: placed and sun-tested inside the trace -------------------------------- */
void life_trace(const struct fx_view *v)
{
    float dir[3], focus[3], len = 0, cd, night, t;
    int k, nm, nf, nl;
    if (!(S.motes || S.fireflies || S.leaves) || !v || !v->main_prog) return;
    if (!init()) return;
    if (X.frame_id != v->frame) { X.frame_id = v->frame; X.frame_area = 0; }
    if (v->w * v->h < X.frame_area) return;            /* a smaller camera (picture in picture) */
    X.frame_area = v->w * v->h;
    if (X.for_main != v->main_prog || !X.tprog) {
        char defs[256];
        if (X.tprog) G.DeleteProgram(X.tprog);
        _snprintf(defs, sizeof defs, "#define LIFE_PASS 1\n%s", v->defines ? v->defines : "");
        defs[sizeof defs - 1] = 0;
        X.tprog = rt_compile_compute("wumrt_trace.comp", defs);
        X.for_main = v->main_prog;
        if (!X.tprog) { if (!X.tfailed) rt_log("life: LIFE_PASS kernel failed to compile; particles off"); X.tfailed = 1; return; }
        X.tfailed = 0;
        rt_log("life: particle kernel ready");
    }
    for (k = 0; k < 3; k++) { dir[k] = v->base[k] + v->dx[k] * v->w * 0.5f + v->dy[k] * v->h * 0.5f - v->eye[k]; len += dir[k] * dir[k]; }
    len = (float)sqrt(len);
    if (len < 1e-6f) return;
    cd = rt_center_distance();
    if (cd <= 1 || cd > 450) cd = 160;
    for (k = 0; k < 3; k++) focus[k] = v->eye[k] + dir[k] / len * cd;
    night = night_from(v->sun_col);
    X.night = night; X.night_known = 1;
    /* all placed; the splat pass shows motes and leaves by day, fireflies at night, from the
       sky's measured brightness (PASS 0) and this sun-colour hint */
    nm = S.motes ? (int)S.motes_count : 0;
    nl = S.leaves ? (int)S.leaves_count : 0;
    nf = S.fireflies ? (int)S.ff_count : 0;
    if (nm < 0) nm = 0;
    if (nl < 0) nl = 0;
    if (nf < 0) nf = 0;
    if (nm > MAX_PART) nm = MAX_PART;
    if (nf > MAX_PART - nm) nf = MAX_PART - nm;
    if (nl > MAX_PART - nm - nf) nl = MAX_PART - nm - nf;
    X.nmotes = nm; X.nff = nf; X.nleaves = nl;
    t = now_s();
    G.UseProgram(X.tprog);
    { GLint l = G.GetUniformLocation(X.tprog, "uCounts"); if (l >= 0) G.Uniform1i(l, (GLint)v->tlas_count); }
    set3(X.tprog, "uSun", v->sun);
    set3(X.tprog, "uSunCol", v->sun_col);
    set4(X.tprog, "uLife", (float)nm, (float)nf, t, night);
    set4(X.tprog, "uLife2", focus[0], focus[1], focus[2], S.box > 40 ? S.box : 40);
    set4(X.tprog, "uLife3", S.motes_size, S.ff_size, S.motes_bright, S.ff_bright);
    set4(X.tprog, "uLife4", (float)nl, S.leaves_size, 0, 0);
    G.BindBufferBase(GL_SHADER_STORAGE_BUFFER, 9, X.pbuf);
    G.MemoryBarrier(GL_SHADER_IMAGE_ACCESS_BARRIER_BIT | GL_SHADER_STORAGE_BARRIER_BIT);
    G.DispatchCompute(MAX_PART / 64, 1, 1);
    G.MemoryBarrier(GL_SHADER_STORAGE_BARRIER_BIT);
    X.placed_frame = frame_counter;
}

/* ---- on the scene texture -------------------------------------------------------------- */
static int programs(void)
{
    static const char *defs[4][2] = { { "#define PASS 1\n", "#define PASS 1\n#define OUT_RGBA8 1\n" },
                                      { "#define PASS 2\n", "#define PASS 2\n#define OUT_RGBA8 1\n" },
                                      { "#define PASS 0\n", "#define PASS 0\n#define OUT_RGBA8 1\n" },
                                      { "#define PASS 4\n", "#define PASS 4\n#define OUT_RGBA8 1\n" } };
    int a, b;
    if (X.failed) return 0;
    if (X.prog[0][0]) return 1;
    for (a = 0; a < 4; a++)
        for (b = 0; b < 2; b++)
            if (!(X.prog[a][b] = rt_compile_compute("wumrt_life.comp", defs[a][b]))) {
                rt_log("life: wumrt_life.comp failed to compile; off until reload");
                X.failed = 1;
                return 0;
            }
    rt_log("life: programs ready");
    return 1;
}

/* scorch_smoke (smoke stream): PASS 3 is compiled on its own, so a failure there leaves the rest on */
static GLuint wisp_program(int rgba8)
{
    static const char *defs[2] = { "#define PASS 3\n", "#define PASS 3\n#define OUT_RGBA8 1\n" };
    if (X.wfailed) return 0;
    if (!X.wprog[rgba8] && !(X.wprog[rgba8] = rt_compile_compute("wumrt_life.comp", defs[rgba8]))) {
        rt_log("life: scorch_smoke pass failed to compile; wisps off until reload");
        X.wfailed = 1;
        return 0;
    }
    return X.wprog[rgba8];
}

void life_apply(GLuint scene, u32 w, u32 h, int rgba8)
{
    float view[16], proj[16], sun[3], scol[3], eye[3], base[3], dx[3], dy[3], bv[3], vp[16], t = now_s();
    float sdata[MAX_SCORCH * 8];
    GLuint mask;
    u32 mw = 0, mh = 0, vw = 0, vh = 0;
    int k, c, j, nsc = 0, parts, wisps = S.smoke && S.smoke_time > 0;
    GLint prev_unit = 0, prev_tex = 0;
    if (!scene || !w || !h) return;
    parts = (S.motes || S.fireflies || S.leaves) && frame_counter - X.placed_frame <= 1u && (X.nmotes + X.nff + X.nleaves) > 0;
    {
        int want_night = S.motes || S.fireflies || S.leaves;   /* keep the night measure fresh even without particles this frame */
        if (!want_night && !(S.scorch || S.embers || S.smoke) && !parts) return;
    }
    if (!init() || !programs()) { X.fail_why = 1; return; }
    mask = rt_post_mask(&mw, &mh, &vw, &vh);
    if (!mask || !mw || !mh || !rt_post_camera(view, proj, sun, scol)) { X.fail_why = 2; return; }
    if (fabsf(proj[0]) < 1e-6f || fabsf(proj[5]) < 1e-6f) return;
    for (k = 0; k < 3; k++) {
        eye[k] = 0;
        for (c = 0; c < 3; c++) eye[k] -= view[12 + c] * view[k * 4 + c];
    }
    bv[0] = (-1.0f + proj[8]) / proj[0]; bv[1] = (-1.0f + proj[9]) / proj[5]; bv[2] = -1.0f;
    for (k = 0; k < 3; k++) {
        base[k] = bv[0] * view[k * 4 + 0] + bv[1] * view[k * 4 + 1] + bv[2] * view[k * 4 + 2];
        dx[k] = 2.0f / proj[0] * view[k * 4 + 0];
        dy[k] = 2.0f / proj[5] * view[k * 4 + 1];
    }
    for (k = 0; k < 4; k++)                     /* row vectors: clip = p * view * proj */
        for (c = 0; c < 4; c++) {
            vp[k * 4 + c] = 0;
            for (j = 0; j < 4; j++) vp[k * 4 + c] += view[k * 4 + j] * proj[j * 4 + c];
        }
    if (S.scorch || S.embers || wisps)
        for (k = 0; k < MAX_SCORCH; k++) {
            float age, dark, ember;
            int smoking;
            if (!scorch[k].used) continue;
            age = t - scorch[k].born;
            if (age < 0) age += 3600.0f;
            dark = S.scorch ? S.scorch_strength * (age < 0.4f ? age / 0.4f : 1.0f) : 0.0f;
            if (S.scorch_time > 0 && age > S.scorch_time * 0.7f) dark *= 1.0f - (age - S.scorch_time * 0.7f) / (S.scorch_time * 0.3f);
            ember = S.embers && S.embers_time > 0 ? S.embers_bright * (float)exp(-age / S.embers_time) : 0.0f;
            smoking = wisps && (S.smoke_loop || age < S.smoke_time + WISP_LIFE);
            if (dark <= 0.01f && ember <= 0.01f && !smoking) { if (dark <= 0 && age > S.scorch_time) scorch[k].used = 0; continue; }
            sdata[nsc * 8 + 0] = scorch[k].pos[0]; sdata[nsc * 8 + 1] = scorch[k].pos[1]; sdata[nsc * 8 + 2] = scorch[k].pos[2];
            sdata[nsc * 8 + 3] = scorch[k].radius * (S.scorch_size > 0 ? S.scorch_size : 1);
            sdata[nsc * 8 + 4] = age; sdata[nsc * 8 + 5] = scorch[k].seed; sdata[nsc * 8 + 6] = ember; sdata[nsc * 8 + 7] = dark;
            nsc++;
        }
    X.scorch_drawn = nsc;
    {
        /* scorch_test: one mark where the view looks, to judge scorch and embers without a blast */
        if (S.scorch_test > 0 && test_replace) {
            float cd = rt_center_distance(), d[3], l = 0, at[3], v[4] = { 0, 0, 0, 0 };
            /* the surface seen beside the pause box (left, a little below the middle): one
               GPU read of the traced mask, read back once, at placement only */
            if (X.pick && X.prog[3][0]) {
                GLint pu = 0, pt = 0;
                GLuint p4 = X.prog[3][0];
                glGetIntegerv(GL_ACTIVE_TEXTURE, &pu);
                G.ActiveTexture(GL_TEXTURE0 + LF_UNIT);
                glGetIntegerv(GL_TEXTURE_BINDING_2D, &pt);
                glBindTexture(GL_TEXTURE_2D, mask);
                G.UseProgram(p4);
                { GLint lc = G.GetUniformLocation(p4, "uMaskTex"); if (lc >= 0) G.Uniform1i(lc, LF_UNIT); }
                set4(p4, "uMask", (float)mw, (float)mh, 0, 0);
                set3(p4, "uEye", eye); set3(p4, "uBase", base); set3(p4, "uDx", dx); set3(p4, "uDy", dy);
                set4(p4, "uPickAt", 0.2f, 0.32f, 0, 0);
                G.BindImageTexture(3, X.pick, 0, GL_FALSE, 0, 0x88B9 /* WRITE_ONLY */, 0x8814);
                G.DispatchCompute(1, 1, 1);
                G.MemoryBarrier(GL_SHADER_IMAGE_ACCESS_BARRIER_BIT | 0x100 /* TEXTURE_UPDATE */);
                G.BindImageTexture(3, 0, 0, GL_FALSE, 0, GL_READ_ONLY, 0x8814);
                glBindTexture(GL_TEXTURE_2D, X.pick);
                glGetTexImage(GL_TEXTURE_2D, 0, GL_RGBA, GL_FLOAT, v);
                glBindTexture(GL_TEXTURE_2D, (GLuint)pt);
                G.ActiveTexture((GLenum)pu);
            }
            if (v[3] > 0.5f) {
                life_note_explosion(v, S.scorch_test, -1.0f);
                test_replace = 0;
                rt_log("life: test scorch r %.0f ON the surface at %.1f %.1f %.1f (left of the pause box); placed again at every settings change",
                       S.scorch_test, v[0], v[1], v[2]);
            }
            for (k = 0; k < 3; k++) { d[k] = base[k] + dx[k] * 0.5f + dy[k] * 0.5f; l += d[k] * d[k]; }
            l = (float)sqrt(l);
            if (test_replace && cd > 1 && cd < 2000 && l > 1e-6f) {
                /* left of the middle (the pause box covers the middle), at the same height */
                float rl = (float)sqrt(dx[0] * dx[0] + dx[2] * dx[2]);
                for (k = 0; k < 3; k++) at[k] = eye[k] + d[k] / l * cd;
                if (rl > 1e-6f) { at[0] -= dx[0] / rl * cd * 0.34f; at[2] -= dx[2] / rl * cd * 0.34f; }
                life_note_explosion(at, S.scorch_test, -1.0f);
                test_replace = 0;
                rt_log("life: test scorch r %.0f at %.1f %.1f %.1f (%.1f ahead, left of the middle); placed again at every settings change",
                       S.scorch_test, at[0], at[1], at[2], cd);
            }
        }
    }
    if (!nsc && !parts && !(S.motes || S.fireflies || S.leaves)) return;

    if (X.q_pending[X.q_next]) {
        GLuint avail = 0;
        G.GetQueryObjectuiv(X.q[X.q_next][1], LF_QUERY_RESULT_AVAILABLE, &avail);
        if (avail) {
            unsigned long long t0 = 0, t1 = 0;
            G.GetQueryObjectui64v(X.q[X.q_next][0], LF_QUERY_RESULT, &t0);
            G.GetQueryObjectui64v(X.q[X.q_next][1], LF_QUERY_RESULT, &t1);
            if (t1 > t0) { X.gpu_ms += (double)(t1 - t0) / 1e6; X.gpu_n++; }
        }
        X.q_pending[X.q_next] = 0;
    }
    G.QueryCounter(X.q[X.q_next][0], LF_TIMESTAMP);

    glGetIntegerv(GL_ACTIVE_TEXTURE, &prev_unit);
    G.ActiveTexture(GL_TEXTURE0 + LF_UNIT);
    glGetIntegerv(GL_TEXTURE_BINDING_2D, &prev_tex);
    glBindTexture(GL_TEXTURE_2D, mask);
    rgba8 = rgba8 ? 1 : 0;
    if (nsc) {
        G.BindBuffer(GL_SHADER_STORAGE_BUFFER, X.sbuf);
        G.BufferData(GL_SHADER_STORAGE_BUFFER, MAX_SCORCH * 32, sdata, GL_DYNAMIC_DRAW);
        G.BindBuffer(GL_SHADER_STORAGE_BUFFER, 0);
        G.BindBufferBase(GL_SHADER_STORAGE_BUFFER, 10, X.sbuf);
    }
    if (nsc && (S.scorch || S.embers)) {
        GLuint p = X.prog[0][rgba8];
        G.UseProgram(p);
        { GLint l = G.GetUniformLocation(p, "uMaskTex"); if (l >= 0) G.Uniform1i(l, LF_UNIT); }
        set4(p, "uSize", (float)w, (float)h, 1.0f / w, 1.0f / h);
        set4(p, "uMask", (float)mw, (float)mh, 0, 0);
        set3(p, "uEye", eye); set3(p, "uBase", base); set3(p, "uDx", dx); set3(p, "uDy", dy);
        set4(p, "uScorch", (float)nsc, 1.0f, 1.0f, t);
        G.BindImageTexture(0, scene, 0, GL_FALSE, 0, GL_READ_WRITE, rgba8 ? GL_RGBA8 : GL_RGBA16F);
        G.DispatchCompute((w + 7) / 8, (h + 7) / 8, 1);
        G.MemoryBarrier(GL_SHADER_IMAGE_ACCESS_BARRIER_BIT | GL_TEXTURE_FETCH_BARRIER_BIT);
    }
    if (S.motes || S.fireflies || S.leaves || (wisps && nsc)) {
        /* how dark it is: measured from the sky this frame (PASS 0), read by the splats */
        GLuint p0 = X.prog[2][rgba8];
        G.UseProgram(p0);
        { GLint l = G.GetUniformLocation(p0, "uMaskTex"); if (l >= 0) G.Uniform1i(l, LF_UNIT); }
        set4(p0, "uSize", (float)w, (float)h, 1.0f / w, 1.0f / h);
        set4(p0, "uMask", (float)mw, (float)mh, 0, 0);
        set4(p0, "uNight", S.night, X.night_known ? X.night : night_from(scol), 0, 0);
        G.BindImageTexture(0, scene, 0, GL_FALSE, 0, GL_READ_ONLY, rgba8 ? GL_RGBA8 : GL_RGBA16F);
        G.BindImageTexture(2, X.day, 0, GL_FALSE, 0, GL_READ_WRITE, 0x8814);
        G.DispatchCompute(1, 1, 1);
        G.MemoryBarrier(GL_SHADER_IMAGE_ACCESS_BARRIER_BIT);
        X.night_runs++;
    }
    if (wisps && nsc) {
        /* scorch_smoke (smoke stream): wisps rising from the fresh marks, one pass per pixel */
        GLuint p = wisp_program(rgba8);
        if (p) {
            G.UseProgram(p);
            { GLint l = G.GetUniformLocation(p, "uMaskTex"); if (l >= 0) G.Uniform1i(l, LF_UNIT); }
            set4(p, "uSize", (float)w, (float)h, 1.0f / w, 1.0f / h);
            set4(p, "uMask", (float)mw, (float)mh, 0, 0);
            set3(p, "uEye", eye); set3(p, "uBase", base); set3(p, "uDx", dx); set3(p, "uDy", dy);
            set4(p, "uScorch", (float)nsc, 0.0f, 0.0f, t);
            set3(p, "uSun", sun); set3(p, "uSunCol", scol);
            set4(p, "uWisp", S.smoke_time, S.smoke_size, S.smoke_alpha, (float)S.smoke_loop);
            G.BindImageTexture(0, scene, 0, GL_FALSE, 0, GL_READ_WRITE, rgba8 ? GL_RGBA8 : GL_RGBA16F);
            G.BindImageTexture(2, X.day, 0, GL_FALSE, 0, GL_READ_WRITE, 0x8814);
            G.DispatchCompute((w + 7) / 8, (h + 7) / 8, 1);
            G.MemoryBarrier(GL_SHADER_IMAGE_ACCESS_BARRIER_BIT | GL_TEXTURE_FETCH_BARRIER_BIT);
            if (!X.wlogged) { rt_log("life: scorch_smoke wisps drawn (%d marks)", nsc); X.wlogged = 1; }
        }
    }
    if (parts) {
        GLuint p = X.prog[1][rgba8];
        G.BindBufferBase(GL_SHADER_STORAGE_BUFFER, 9, X.pbuf);
        G.UseProgram(p);
        { GLint l = G.GetUniformLocation(p, "uMaskTex"); if (l >= 0) G.Uniform1i(l, LF_UNIT); }
        { GLint l = G.GetUniformLocation(p, "uVP"); if (l >= 0) G.UniformMatrix4fv(l, 1, GL_FALSE, vp); }
        set4(p, "uSize", (float)w, (float)h, 1.0f / w, 1.0f / h);
        set4(p, "uMask", (float)mw, (float)mh, 0, 0);
        set3(p, "uEye", eye);
        set4(p, "uProj", proj[5], 31.0f, 0.0f, t);
        G.BindImageTexture(0, scene, 0, GL_FALSE, 0, GL_READ_WRITE, rgba8 ? GL_RGBA8 : GL_RGBA16F);
        G.BindImageTexture(2, X.day, 0, GL_FALSE, 0, GL_READ_WRITE, 0x8814);
        G.DispatchCompute((GLuint)(X.nmotes + X.nff + X.nleaves), 1, 1);
        X.part_runs++;
        G.MemoryBarrier(GL_SHADER_IMAGE_ACCESS_BARRIER_BIT | GL_TEXTURE_FETCH_BARRIER_BIT);
    }
    G.BindImageTexture(2, 0, 0, GL_FALSE, 0, GL_READ_ONLY, 0x8814);
    glBindTexture(GL_TEXTURE_2D, (GLuint)prev_tex);
    G.ActiveTexture((GLenum)prev_unit);
    G.QueryCounter(X.q[X.q_next][1], LF_TIMESTAMP);
    X.q_pending[X.q_next] = 1;
    X.q_next = (X.q_next + 1) & 3;
    X.runs++;
}

void life_new_match(void)
{
    int i, n = 0;
    for (i = 0; i < MAX_SCORCH; i++) { n += scorch[i].used; scorch[i].used = 0; }
    test_slot = -1;
    test_replace = 1;
    if (n) rt_log("life: new match: %d scorch marks cleared", n);
}

void life_frame_end(void)
{
    frame_counter++;
    if (!S.log || g_state <= 0 || X.ctx != wglGetCurrentContext()) return;
    if (++X.frames < 300) return;
    {
        float d[4] = { 0, 0, 0, 0 };
        GLint prev = 0;
        if (X.day) {
            glGetIntegerv(GL_TEXTURE_BINDING_2D, &prev);
            glBindTexture(GL_TEXTURE_2D, X.day);
            glGetTexImage(GL_TEXTURE_2D, 0, GL_RGBA, GL_FLOAT, d);
            glBindTexture(GL_TEXTURE_2D, (GLuint)prev);
        }
        rt_log("life: %u runs in %u frames (night measured %u, particles drawn %u, last failure %d); motes %d, leaves %d, fireflies %d; "
               "night %.2f (sky luminance %.3f over %.0f sky samples, scene %.3f, sun hint %.2f, forced %.0f); scorch marks drawn %u; GPU %.3f ms per run (%u timed)",
               X.runs, X.frames, X.night_runs, X.part_runs, X.fail_why, X.nmotes, X.nleaves, X.nff, d[0], d[1], d[2], d[3] - 1.0f, X.night, S.night,
               X.scorch_drawn, X.gpu_n ? X.gpu_ms / X.gpu_n : 0.0, X.gpu_n);
        X.night_runs = X.part_runs = 0; X.fail_why = 0;
    }
    X.frames = X.runs = X.gpu_n = 0; X.gpu_ms = 0;
}

void life_forget(void)
{
    memset(&X, 0, sizeof X);        /* programs and buffers are made again (a reload: the old ones leak, rare) */
}
