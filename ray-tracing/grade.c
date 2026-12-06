/* Per-level colour script (stream "grade"), included from post.c.
   With grade_levels = 1 every level listed in wumrt_grades.ini gets its own grade on top of the
   global one (tone_contrast, saturation, grade_warm, grade_auto ...): lift (added in the
   shadows), gamma (midtones), gain (multiplies) per channel, and a saturation factor.
   The level is recognised by the terrain textures it draws: wumrt.c reports every landscape
   draw's texture hash (post_note_terrain); the level whose listed textures were seen most in the
   last 2 s wins. Unknown terrain blends back to no level grade; menus (no terrain) keep the last
   one (the file is read again when it changes). A level grade fades out at night (grade_auto) unless it says `night 1`. The grade blends over ~2 s (grade_speed per frame). New terrain hashes go to the log as
   "grade: terrain HASH" so a level's textures are easy to list.

   level_looks = 1 (round 15, track C; default 0 = all of the above, unchanged) reads wumrt_levels.ini
   instead: every level listed with ALL the terrain textures it draws, recognised by overlap (Dice:
   2 x shared / (seen + listed), so a level whose textures are a subset of another's, High Stakes in
   Grave Danger, still wins on its own and does not take the other's grade), plus [light NAME] blocks
   for the game's lighting presets, matched by its sun colour: `night` overrides grade_auto's guess
   (the grey-blue overcast preset is a day, not a night), sun_gain / ambient_gain scale the light the
   tracer gets, and a grade of their own (with `contrast`) goes on top of the level's. keep_blue (top of
   the file) keeps bluish pixels (sea, sky) as they were before the level and light grades, keep_grey
   near-neutral ones that are not dark (overcast sky and sea, clouds, stone). The set of
   terrain textures in view goes to the log ("looks: terrain set") so lists can be completed. */

#define GR_MAX 40
#define GR_HASHES 64
static struct {
    char name[48];
    u32 hash[GR_HASHES], seen[GR_HASHES], nhash;
    float v[15];                    /* lift rgb, gamma rgb, gain rgb, saturation; level_looks: contrast, grey_tint rgb, foliage */
    float gain[6];                  /* level_looks: sun_gain rgb, ambient_gain rgb (the tracer's light) */
    int night;                      /* 1: also at night; 0 (default): fades out as grade_auto sees night */
    int m2;                         /* level_looks 2: the block has 2.keys (its stronger look) */
    float v1[15], gain1[6];         /* level_looks 2: the same without the 2.keys (as at 1) */
    float m2sun[3]; int m2only;     /* "2.sun R G B": its 2.look only while the game's sun is that colour */
    int fgreen;                     /* "3.foliage_green 1": foliage boost on green hues only (2b) */
} GR[GR_MAX];
#define LK_MAX 16
#ifndef LK_FADE_MS
#define LK_FADE_MS 1000.0f          /* level_looks: a latched level's grade comes in over this (ms) */
#endif
static struct {                     /* level_looks: a lighting preset of the game */
    char name[48];
    float sun[3], night;            /* the sun colour it matches; night 0..1 instead of grade_auto's (-1: keep) */
    float v[15], gain[6];           /* its grade (as a level's); sun_gain rgb, ambient_gain rgb */
    int m2;
    float v1[15], gain1[6];         /* without the 2.keys */
    int fgreen;
    float skyf;                     /* "sky_floor F": its shade never below F x the game's ambient (-1: unset) */
} LK[LK_MAX];
static u32 n_lk;
static int lk_on, lk_mode = -1, lk_light = -1;  /* level_looks; the mode of the file loaded; the preset matched */
static float lk_margin = 0.1f;    /* level_margin: best and second-best level closer than this = ambiguous */
static float lk_keep_blue, lk_keep_grey, lk_g[6] = { 1, 1, 1, 1, 1, 1 }, gr_con = 1;  /* keep_blue, keep_grey; blended light gains, contrast */
static float gr_x[4] = { 1, 1, 1, 1 };  /* blended grey_tint rgb, foliage (level_looks 2) */
static float lk_sun[3];             /* the game's sun colour this frame (grade_light) */
/* level_looks: one level per level load (looks_level). A load = terrain again after 3 s or 60 frames without. */
static unsigned long lk_term_ms;    /* GetTickCount of the last terrain draw */
static int lk_latched, lk_cand = -1, lk_snap = 1;  /* latched for this load; the sure level not yet latched; jump, no blend */
static unsigned long lk_cand_ms, lk_latch_ms;      /* since when the sure level holds; when it latched (fade in) */
static u32 lk_since, lk_said;       /* the frame the textures of this load count from; reasons logged this load */
static u32 n_gr;
static int gr_on, gr_loaded;
static float gr_speed = 0.04f;
static int gr_cur = -1;             /* the level recognised now, -1 none */
static float gr_v[10] = { 0, 0, 0, 1, 1, 1, 1, 1, 1, 1 };     /* blended values in use */
static u32 gr_frame, gr_terrain_seen, gr_load_frame;
static struct { u32 hash, seen; } gr_recent[64];   /* for the log of new terrain textures */

static void set4(GLuint prog, const char *name, float a, float b, float c, float d);
#include <sys/stat.h>
static long gr_mtime;               /* wumrt_grades.ini is read again when it changes */
static const char *gr_file(void) { return lk_on ? "wumrt_levels.ini" : "wumrt_grades.ini"; }

static void grade_load(void)
{
    FILE *f = fopen(gr_file(), "r");
    char line[1024];
    struct stat st;
    float *bv = 0, *bv1 = 0, *bg = 0, *bg1 = 0;  /* the block being read (level or light): its values, as at 1; gains */
    int in_light = 0, i;
    char was[48] = "";              /* level_looks: the level recognised before, kept through a reload */
    if (lk_on && lk_mode >= 1 && gr_cur >= 0 && gr_cur < (int)n_gr) strcpy(was, GR[gr_cur].name);
    gr_loaded = 1;
    lk_mode = lk_on;
    gr_load_frame = gr_frame;
    gr_mtime = stat(gr_file(), &st) ? 0 : (long)st.st_mtime;
    n_gr = 0;
    n_lk = 0; lk_keep_blue = 0; lk_keep_grey = 0; lk_margin = 0.1f;
    gr_cur = -1;
    lk_cand = -1; lk_since = gr_frame;  /* level_looks before its latch: the textures count again from here */
    if (!f) { rt_log("grade: no %s", gr_file()); lk_light = -1; return; }
    while (fgets(line, sizeof line, f)) {
        char *s = line, *h = strchr(line, '#'), key[16];
        float a, b, c;
        int n, k, pfx = 0;          /* pfx: a 2.key in mode 2 (not written to the values as at 1) */
        if (h) *h = 0;
        while (*s == ' ' || *s == '\t') s++;
        if (*s == '[') {
            char *e = strchr(s, ']');
            if (!e) continue;
            *e = 0;
            if (lk_on && !strncmp(s + 1, "light ", 6)) {      /* level_looks: a lighting preset */
                bv = 0; in_light = 1;
                if (n_lk >= LK_MAX) continue;
                memset(&LK[n_lk], 0, sizeof LK[0]);
                strncpy(LK[n_lk].name, s + 7, sizeof LK[0].name - 1);
                LK[n_lk].night = -1; LK[n_lk].skyf = -1;
                for (i = 3; i < 15; i++) LK[n_lk].v[i] = LK[n_lk].v1[i] = 1;
                for (i = 0; i < 6; i++) LK[n_lk].gain[i] = LK[n_lk].gain1[i] = 1;
                bv1 = LK[n_lk].v1; bg = LK[n_lk].gain; bg1 = LK[n_lk].gain1;
                bv = LK[n_lk++].v;
                continue;
            }
            bv = 0; in_light = 0;
            if (n_gr >= GR_MAX) continue;
            memset(&GR[n_gr], 0, sizeof GR[0]);
            strncpy(GR[n_gr].name, s + 1, sizeof GR[0].name - 1);
            for (i = 3; i < 15; i++) GR[n_gr].v[i] = GR[n_gr].v1[i] = 1;
            for (i = 0; i < 6; i++) GR[n_gr].gain[i] = GR[n_gr].gain1[i] = 1;
            bv1 = GR[n_gr].v1; bg = GR[n_gr].gain; bg1 = GR[n_gr].gain1;
            bv = GR[n_gr++].v;
            continue;
        }
        if (sscanf(s, "%15s%n", key, &n) != 1) continue;
        s += n;
        if (lk_on && key[0] >= '1' && key[0] <= '9' && key[1] == '.') {   /* level_looks: "2.gain" only in mode 2 */
            int p = key[0] - '0';
            if (p != lk_on && !(p >= 2 && p <= lk_on)) continue;    /* 2.keys count at 3 too: 2b = 2 + its 3.keys */
            memmove(key, key + 2, strlen(key + 2) + 1);
            pfx = lk_on >= 2;
            if (bv && pfx) { if (in_light) LK[n_lk - 1].m2 = 1; else GR[n_gr - 1].m2 = 1; }
        }
        if (!bv) {                  /* before the first block: settings of the whole file (level_looks) */
            if (lk_on && !in_light && !n_gr && !strcmp(key, "keep_blue")) lk_keep_blue = (float)atof(s);
            if (lk_on && !in_light && !n_gr && !strcmp(key, "keep_grey")) lk_keep_grey = (float)atof(s);
            if (lk_on && !in_light && !n_gr && !strcmp(key, "level_margin")) lk_margin = (float)atof(s);
            continue;
        }
        if (lk_on && (!strcmp(key, "sun_gain") || !strcmp(key, "ambient_gain"))) {
            int o = key[0] == 'a' ? 3 : 0;
            n = sscanf(s, " %f %f %f", &a, &b, &c);
            if (n == 1) b = c = a;
            if (n == 1 || n == 3) {
                bg[o] = a; bg[o + 1] = b; bg[o + 2] = c;
                if (!pfx) { bg1[o] = a; bg1[o + 1] = b; bg1[o + 2] = c; }
            }
            continue;
        }
        if (!strcmp(key, "foliage_green")) {
            if (in_light) LK[n_lk - 1].fgreen = atoi(s) != 0; else GR[n_gr - 1].fgreen = atoi(s) != 0;
            continue;
        }
        if (in_light) {
            if (!strcmp(key, "sun")) { sscanf(s, " %f %f %f", &LK[n_lk - 1].sun[0], &LK[n_lk - 1].sun[1], &LK[n_lk - 1].sun[2]); continue; }
            if (!strcmp(key, "night")) { LK[n_lk - 1].night = (float)atof(s); continue; }
            if (!strcmp(key, "sky_floor")) { LK[n_lk - 1].skyf = (float)atof(s); continue; }
        } else {
            if (!strcmp(key, "night")) { GR[n_gr - 1].night = atoi(s) != 0; continue; }
            if (!strcmp(key, "sun")) {      /* only as 2.sun: the level's 2.look only under that sun */
                if (pfx && sscanf(s, " %f %f %f", &GR[n_gr - 1].m2sun[0], &GR[n_gr - 1].m2sun[1], &GR[n_gr - 1].m2sun[2]) == 3) GR[n_gr - 1].m2only = 1;
                continue;
            }
            if (!strcmp(key, "textures")) {
                u32 x;
                while (GR[n_gr - 1].nhash < GR_HASHES && sscanf(s, " %8x%n", &x, &n) == 1) {
                    GR[n_gr - 1].hash[GR[n_gr - 1].nhash++] = x;
                    s += n;
                }
                continue;
            }
        }
        k = !strcmp(key, "lift") ? 0 : !strcmp(key, "gamma") ? 3 : !strcmp(key, "gain") ? 6 : !strcmp(key, "saturation") ? 9 :
            lk_on && !strcmp(key, "contrast") ? 10 : lk_on && !strcmp(key, "grey_tint") ? 11 : lk_on && !strcmp(key, "foliage") ? 14 : -1;
        if (k < 0) continue;
        n = sscanf(s, " %f %f %f", &a, &b, &c);
        if (k == 9 || k == 10 || k == 14) { if (n >= 1) { bv[k] = a; if (!pfx) bv1[k] = a; } continue; }
        if (n == 1) b = c = a;                              /* one value: all three channels */
        if (n == 1 || n == 3) {
            bv[k] = a; bv[k + 1] = b; bv[k + 2] = c;
            if (!pfx) { bv1[k] = a; bv1[k + 1] = b; bv1[k + 2] = c; }
        }
    }
    fclose(f);
    rt_log("grade: %u level grades read from %s", n_gr, gr_file());
    if (lk_light >= (int)n_lk || !lk_on) lk_light = -1;
    if (lk_on) {
        for (i = 0; was[0] && i < (int)n_gr; i++) if (!strcmp(GR[i].name, was)) gr_cur = i;
        if (gr_cur < 0) lk_latched = 0;  /* the latched level is kept through a reload; gone from the file: chosen again */
        rt_log("looks: %u light presets, keep_blue %.2f, keep_grey %.2f", n_lk, lk_keep_blue, lk_keep_grey);
    }
}

int post_wants_terrain(void) { return S.on && (gr_on || lk_on); }

/* level_looks: a new level load. The last level's textures are forgotten, no level until one is sure
   again (looks_level), and the grade jumps to the light preset's instead of blending from the last level's. */
static void looks_new_load(unsigned long now)
{
    u32 i;
    if (lk_term_ms) rt_log("looks: new level load (terrain again after %.1f s): the light preset only until one level is sure for 2 s",
                           (float)(now - lk_term_ms) * 0.001f);
    else rt_log("looks: first terrain: the light preset only until one level is sure for 2 s");
    memset(gr_recent, 0, sizeof gr_recent);
    for (i = 0; i < n_gr; i++) memset(GR[i].seen, 0, sizeof GR[i].seen);
    lk_latched = 0; lk_cand = -1; lk_said = 0; lk_since = gr_frame; lk_snap = 1;
    gr_cur = -1;
}

void post_note_terrain(u32 hash)
{
    u32 i, j, old = 0;
    if (!hash) return;
    if (lk_on) {
        unsigned long now = GetTickCount();
        if (!lk_term_ms || now - lk_term_ms > 3000 || gr_frame - gr_terrain_seen > 60) looks_new_load(now);
        lk_term_ms = now;
    }
    gr_terrain_seen = gr_frame;
    for (i = 0; i < n_gr; i++)
        for (j = 0; j < GR[i].nhash; j++)
            if (GR[i].hash[j] == hash) GR[i].seen[j] = gr_frame + 1;
    for (i = 0; i < 64; i++) {
        if (gr_recent[i].hash == hash) {
            if (gr_frame - gr_recent[i].seen > 300) rt_log("grade: terrain %08x", hash);
            gr_recent[i].seen = gr_frame;
            return;
        }
        if (gr_recent[i].seen < gr_recent[old].seen) old = i;
    }
    gr_recent[old].hash = hash; gr_recent[old].seen = gr_frame;
    rt_log("grade: terrain %08x", hash);
}

/* ---- level_looks (round 15, track C) ---------------------------------------------------- */
/* The lighting preset whose sun colour this is (-1 none): presets repeat across levels. */
static int looks_near(const float *a, const float *b)
{
    return fabsf(a[0] - b[0]) + fabsf(a[1] - b[1]) + fabsf(a[2] - b[2]) < 0.06f;
}

static int looks_match(const float *col)
{
    int i, best = -1;
    float bd = 0.06f;
    for (i = 0; i < (int)n_lk; i++) {
        float d = fabsf(col[0] - LK[i].sun[0]) + fabsf(col[1] - LK[i].sun[1]) + fabsf(col[2] - LK[i].sun[2]);
        if (d < bd) { bd = d; best = i; }
    }
    return best;
}

/* post.c, once a frame with the game's sun colour: grade_auto's night (dim or bluish sun), or the
   matching preset's own night. */
static float grade_light(const float *col, float night)
{
    int m;
    if (!lk_on) return night;
    if (!gr_loaded || lk_mode != lk_on) grade_load();
    memcpy(lk_sun, col, sizeof lk_sun);
    m = looks_match(col);
    if (m != lk_light) {
        rt_log("looks: light %s (sun %.2f %.2f %.2f; grade_auto night %.2f%s)", m >= 0 ? LK[m].name : "(no preset)",
               col[0], col[1], col[2], night, m >= 0 && LK[m].night >= 0 ? ", overridden by the preset" : "");
        lk_light = m;
    }
    return m >= 0 && LK[m].night >= 0 ? LK[m].night : night;
}

/* rt_core.c: the game's sun and ambient colours as the tracer will use them (the preset's gains). */
int post_light_look(float *sun, float *amb)
{
    int k;
    if (!S.on || !lk_on) return 0;
    for (k = 0; k < 3; k++) { sun[k] *= lk_g[k]; amb[k] *= lk_g[3 + k]; }
    return 1;
}

/* wumrt.c: the matte-painting sky's night 0..1 (its own guess from the sun colour, or the preset's). */
float post_sky_night(const float *col, float night)
{
    int m;
    if (!S.on || !lk_on || !gr_loaded || lk_mode != lk_on) return night;
    m = looks_match(col);
    return m >= 0 && LK[m].night >= 0 ? LK[m].night : night;
}

/* wumrt.c, per lit draw that is not the terrain: the sky floor (share of the game's ambient a shaded
   spot keeps, 0..0.9) - the wumrt.ini setting, or the matching preset's own "sky_floor" when that is
   higher (overcast: the sky is the only light there, and occluded spots under carts and roofs went
   near black). Off at level_looks 0. The terrain gets the wumrt.ini setting only. */
float post_sky_floor(const float *col, float global)
{
    int m;
    float f;
    if (!S.on || !lk_on || !gr_loaded || lk_mode != lk_on) return global;
    m = looks_match(col);
    if (m < 0 || LK[m].skyf <= global) return global;
    f = LK[m].skyf;
    return f > 0.9f ? 0.9f : f;
}

/* Which level, once per level load: the terrain textures drawn since the load against every listed level
   (Dice overlap). A level is sure when its overlap is 0.3 or more, level_margin above the next best, and no
   other level's list still holds every texture seen (all of High Stakes is in Grave Danger: a view of that
   part alone proves nothing) unless 80 % of its own list has been seen. A sure level latches once it has
   held for 2 s, then stays until the next load whatever later views show; until then no level grade, the
   light preset only. Every 3 s the set in view goes to the log when it has changed. */
static void looks_level(void)
{
    static u32 logged[64], n_logged;
    static u32 nseen[GR_MAX];
    u32 i, j, ns = 0, nw = 0, n, set[64], win[64];
    float best = 0, second = 0, d;
    int bi = -1, si = -1, cand = -1, why = 0, cov = -1;
    char r[300];
    if (gr_frame - gr_terrain_seen >= 60) return;           /* no terrain (menus): keep the last level */
    if (gr_frame - gr_load_frame < 3) return;               /* just read again: the seen marks start over */
    for (i = 0; i < 64; i++) {
        if (!gr_recent[i].hash) continue;
        if (gr_recent[i].seen >= lk_since) set[ns++] = gr_recent[i].hash;      /* since the load */
        if (gr_frame - gr_recent[i].seen < 60) win[nw++] = gr_recent[i].hash;  /* in view (2 s) */
    }
    if (!lk_latched && ns) {
        unsigned long now = GetTickCount();
        for (i = 0; i < n_gr; i++) {
            nseen[i] = 0;
            if (!GR[i].nhash) continue;
            for (n = 0, j = 0; j < GR[i].nhash; j++) n += GR[i].seen[j] != 0;
            nseen[i] = n;
            d = 2.0f * (float)n / (float)(ns + GR[i].nhash);
            if (d > best) { second = best; si = bi; best = d; bi = (int)i; } else if (d > second) { second = d; si = (int)i; }
        }
        r[0] = 0;
        if (bi < 0 || best < 0.3f) {
            why = 1;
            sprintf(r, "best overlap %.2f%s%s, under 0.3", best, bi >= 0 ? ", " : "", bi >= 0 ? GR[bi].name : "");
        } else if (si >= 0 && best - second < lk_margin) {
            why = 2;
            sprintf(r, "ambiguous: %.40s %.2f vs %.40s %.2f, level_margin %.2f", GR[bi].name, best, GR[si].name, second, lk_margin);
        } else {
            for (i = 0; i < n_gr; i++) if ((int)i != bi && GR[i].nhash && nseen[i] >= ns) cov = (int)i;
            if (cov >= 0 && (float)nseen[bi] < 0.8f * (float)GR[bi].nhash) {
                why = 3;
                sprintf(r, "%.40s %.2f, but %.40s's list holds all %u textures seen and only %u of its %u are seen",
                        GR[bi].name, best, GR[cov].name, ns, nseen[bi], GR[bi].nhash);
            } else cand = bi;
        }
        if (cand != lk_cand) {
            if (cand >= 0) sprintf(r, "%.40s is ahead now", GR[cand].name);
            if (lk_cand >= 0) rt_log("looks: level %s dropped after %.1f s (%s)", GR[lk_cand].name, (float)(now - lk_cand_ms) * 0.001f, r);
            if (cand >= 0) rt_log("looks: level %s sure (overlap %.2f, next best %s %.2f; %u terrain textures since the load): latches if it holds 2 s",
                                  GR[cand].name, best, si >= 0 ? GR[si].name : "-", second, ns);
            if (lk_cand >= 0) lk_said |= 1u << why;
            lk_cand = cand; lk_cand_ms = now;
        }
        if (cand < 0 && !(lk_said & 1u << why)) {
            lk_said |= 1u << why;
            rt_log("looks: no level yet (%s; %u terrain textures since the load): the light preset only", r, ns);
        }
        if (cand >= 0 && now - lk_cand_ms >= 2000) {
            gr_cur = cand; lk_latched = 1; lk_latch_ms = now;
            rt_log("looks: level %s latched for this load (overlap %.2f, next best %s %.2f, held %.1f s; %u terrain textures since the load): "
                   "its grade fades in over 1 s", GR[cand].name, best, si >= 0 ? GR[si].name : "-", second,
                   (float)(now - lk_cand_ms) * 0.001f, ns);
        }
    }
    if ((gr_frame % 90) == 0 && nw) {
        u32 diff = 0;
        for (i = 0; i < nw; i++) {
            for (j = 0; j < n_logged && logged[j] != win[i]; j++) ;
            diff += j == n_logged;
        }
        diff += n_logged > nw - diff ? n_logged - (nw - diff) : 0;
        if (diff >= 3) {
            char buf[64 * 9 + 1];
            u32 a, b;
            for (a = 1; a < nw; a++)                        /* sorted, so sets compare by eye */
                for (b = a; b > 0 && win[b - 1] > win[b]; b--) { u32 x = win[b]; win[b] = win[b - 1]; win[b - 1] = x; }
            for (a = 0; a < nw; a++) sprintf(buf + 9 * a, " %08x", win[a]);
            buf[9 * nw] = 0;
            rt_log("looks: terrain set (%u, level %s):%s", nw, gr_cur >= 0 ? GR[gr_cur].name : "none", buf);
            memcpy(logged, win, nw * sizeof win[0]);
            n_logged = nw;
        }
    }
}

static void looks_uniforms(GLuint prog, float night)
{
    static const float none[15] = { 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1 };
    float t[15], k, g, sp;
    int ramp = 0;
    const float *gv = 0, *gg = 0, *lv = 0, *lg = 0;
    int i, gm2 = 0, lm2 = 0, lt = lk_light >= 0 && lk_light < (int)n_lk;
    if (gr_loaded && (gr_frame % 30) == 0) {
        struct stat st;
        if (!stat(gr_file(), &st) && (long)st.st_mtime != gr_mtime) gr_loaded = 0;
    }
    if (!gr_loaded || lk_mode != lk_on) grade_load();
    looks_level();
    /* the level's grade fades out at night unless `night 1`; the light preset's grade goes on top */
    k = gr_cur < 0 ? 0.0f : GR[gr_cur].night ? 1.0f : 1.0f - night;
    if (gr_cur >= 0 && lk_latched) {    /* just latched: the level's grade comes in over 1 s (smoothstep), not in one step */
        float r = (float)(GetTickCount() - lk_latch_ms) * (1.0f / LK_FADE_MS);
        if (r < 1.0f) { k *= r * r * (3.0f - 2.0f * r); ramp = 1; }
    }
    /* level_looks 2: a level's own 2.look (under its 2.sun, if it gives one) replaces the preset's 2.look,
       which then counts as at 1, so the two never stack; everything else as at 1 */
    if (gr_cur >= 0) {
        gm2 = lk_on >= 2 && GR[gr_cur].m2 && k > 0 && (!GR[gr_cur].m2only || looks_near(lk_sun, GR[gr_cur].m2sun));
        gv = gm2 ? GR[gr_cur].v : GR[gr_cur].v1; gg = gm2 ? GR[gr_cur].gain : GR[gr_cur].gain1;
    }
    if (lt) {
        lm2 = lk_on >= 2 && LK[lk_light].m2 && !gm2;
        lv = lm2 ? LK[lk_light].v : LK[lk_light].v1; lg = lm2 ? LK[lk_light].gain : LK[lk_light].gain1;
    }
    for (i = 0; i < 15; i++) t[i] = none[i] + ((gv ? gv[i] : none[i]) - none[i]) * k;
    if (lv) {
        for (i = 0; i < 3; i++) t[i] += lv[i];
        for (i = 3; i < 15; i++) t[i] *= lv[i];
    }
    /* a new level load: straight to the light preset's, not from the last level's; during the latch's fade the
       values follow it as it is (the per-frame blend on top would stretch it to ~2.5 s at 30 fps) */
    sp = lk_snap || ramp ? 1.0f : gr_speed;
    lk_snap = 0;
    for (i = 0; i < 10; i++) gr_v[i] += (t[i] - gr_v[i]) * sp;
    gr_con += (t[10] - gr_con) * sp;
    for (i = 0; i < 4; i++) gr_x[i] += (t[11 + i] - gr_x[i]) * sp;
    for (i = 0; i < 6; i++) {           /* the tracer's light: the preset's gains times the level's (faded at night like its grade) */
        g = (lg ? lg[i] : 1.0f) * (gg ? 1.0f + (gg[i] - 1.0f) * k : 1.0f);
        lk_g[i] += (g - lk_g[i]) * sp;
    }
    /* level_looks 2's own path in the shader only where a 2.look is active (night and sunny controls stay as at 1) */
    set4(prog, "uLift", gr_v[0], gr_v[1], gr_v[2], 1);
    set4(prog, "uGamma", gr_v[3], gr_v[4], gr_v[5], 0);
    set4(prog, "uGain", gr_v[6], gr_v[7], gr_v[8], gr_v[9]);
    set4(prog, "uLook", gr_con, lk_keep_blue, lk_keep_grey, gr_x[3]);
    /* .w: 0 = as at 1, 1 = the 2.look's path, 2 = the same with foliage on green hues only (2b) */
    set4(prog, "uLook2", gr_x[0], gr_x[1], gr_x[2], gm2 ? (GR[gr_cur].fgreen ? 2.0f : 1.0f) : lm2 ? (LK[lk_light].fgreen ? 2.0f : 1.0f) : 0.0f);
}

/* Once a frame, at the tone pass: which level, blend towards its grade, set the uniforms. */
static void grade_uniforms(GLuint prog, float night)
{
    static const float none[10] = { 0, 0, 0, 1, 1, 1, 1, 1, 1, 1 };
    float t[10], k;
    int best = -1, i;
    u32 j, best_n = 0;
    gr_frame++;
    if (lk_on) { looks_uniforms(prog, night); return; }    /* level_looks (round 15) */
    set4(prog, "uLook", 0, 0, 0, 0);
    set4(prog, "uLook2", 0, 0, 0, 0);
    if (gr_loaded && lk_mode != 0) gr_loaded = 0;          /* back from level_looks: wumrt_grades.ini again */
    if (!gr_on) { set4(prog, "uLift", 0, 0, 0, 0); return; }
    if (gr_loaded && (gr_frame % 30) == 0) {
        struct stat st;
        if (!stat("wumrt_grades.ini", &st) && (long)st.st_mtime != gr_mtime) gr_loaded = 0;
    }
    if (!gr_loaded) grade_load();
    if (gr_frame - gr_terrain_seen < 60) {
        for (i = 0; i < (int)n_gr; i++) {
            u32 n = 0;
            for (j = 0; j < GR[i].nhash; j++) n += GR[i].seen[j] && gr_frame + 1 - GR[i].seen[j] < 60;
            if (n > best_n) { best_n = n; best = i; }
        }
        if (best != gr_cur) {
            rt_log("grade: level %s", best >= 0 ? GR[best].name : "(not listed: no level grade)");
            gr_cur = best;
        }
    }
    /* a day grade fades out on a night match of the same level (grade_auto's night 0..1) */
    k = gr_cur < 0 ? 0.0f : GR[gr_cur].night ? 1.0f : 1.0f - night;
    for (i = 0; i < 10; i++) t[i] = none[i] + ((gr_cur >= 0 ? GR[gr_cur].v[i] : none[i]) - none[i]) * k;
    for (i = 0; i < 10; i++) gr_v[i] += (t[i] - gr_v[i]) * gr_speed;
    set4(prog, "uLift", gr_v[0], gr_v[1], gr_v[2], 1);
    set4(prog, "uGamma", gr_v[3], gr_v[4], gr_v[5], 0);
    set4(prog, "uGain", gr_v[6], gr_v[7], gr_v[8], gr_v[9]);
}
