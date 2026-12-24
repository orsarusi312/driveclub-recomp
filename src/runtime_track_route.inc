/* SPDX-License-Identifier: GPL-2.0-or-later
 * Included before runtime_telemetry.inc in Windows diagnostics builds only.
 * Select one producer for the entire process. Never mix epochs from two hooks. */
static void track_probe_step(uintptr_t state, uintptr_t vehicle);
enum { TRACK_OFF, TRACK_FFB, TRACK_PLAYER };
static int track_source;
static bool track_crest;
static struct {
    unsigned ffb_calls, ffb_caller, ffb_active, player_calls, player_zero, stage[7];
    unsigned no_state, no_setup, no_drive, ready, busy;
} track_counts;

#define TRACK_COUNT(field) ((void)__atomic_fetch_add(&track_counts.field,1u,__ATOMIC_RELAXED))
static int track_route(const char *enable, const char *source) {
    if (!enable || strcmp(enable,"1")) return TRACK_OFF;
    if (!source || !strcmp(source,"ffb")) return TRACK_FFB;
    if (!strcmp(source,"player")) return TRACK_PLAYER;
    return TRACK_OFF;
}
static void track_init_once(void) {
    const char *enable=BB_DIAGNOSTIC_ENV("BB_TRACK_PROBE");
    track_source=track_route(enable,BB_DIAGNOSTIC_ENV("BB_TRACK_PROBE_SOURCE"));
    if (track_source) {
        const char *crest=BB_DIAGNOSTIC_ENV("BB_TRACK_PROBE_CREST");
        track_crest=track_source==TRACK_PLAYER && crest && !strcmp(crest,"1");
        if (track_crest) printf("TrackProbePath: crest_interval_ms=40 outer_interval_ms=500\n");
        printf("TrackProbePath: source=%s schema=1\n",track_source==TRACK_PLAYER ? "player" : "ffb");
        printf("TrackProbe: enabled schema=1 interval_ms=500 max_samples=600 read_only=1 normals=unavailable\n");
    } else if (enable && !strcmp(enable,"1")) printf("TrackProbePath: invalid-source\n");
}
static bool track_wants_player(void) {
    static pthread_once_t once=PTHREAD_ONCE_INIT;
    pthread_once(&once,track_init_once);
    return track_source==TRACK_PLAYER;
}

/* Count before filtering, but never dereference an unrecognized caller's frame. */
static void track_ffb_sample(uintptr_t state, uintptr_t sim) {
    if (track_source==TRACK_FFB) track_probe_step(state,sim);
}
static void track_ffb_event(bool caller, bool active) {
    if (!track_source) return;
    TRACK_COUNT(ffb_calls);
    if (caller) {
        TRACK_COUNT(ffb_caller);
        if (active) TRACK_COUNT(ffb_active);
    }
}
static void track_player_entry(int index) {
    if (track_source!=TRACK_PLAYER) return;
    TRACK_COUNT(player_calls);
    if (!index) TRACK_COUNT(player_zero);
}
/* Called synchronously for local player zero. State and drivetrain belong to
 * this invocation, including on release. No polling of the tele_car cache. */
static void track_player_sample(unsigned stage, uintptr_t state, uintptr_t setup, uintptr_t drive) {
    if (track_source!=TRACK_PLAYER) return;
    if (stage<=6) TRACK_COUNT(stage[stage]);
    if (stage==6) {
        if (!state) TRACK_COUNT(no_state);
        else if (!setup) TRACK_COUNT(no_setup);
        else if (!drive) TRACK_COUNT(no_drive);
        else {
            TRACK_COUNT(ready);
            track_probe_step(state,drive);
            return;
        }
    }
    track_probe_step(0,0);
}

/* Two cumulative snapshots. The benchmark exits via _exit, bypassing atexit.
 * Independent atomic counters can straddle an in-flight callback. */
void runtime_track_probe_report(const char *phase) {
    track_wants_player();
    if (!track_source) return;
#define TRACK_GET(field) __atomic_load_n(&track_counts.field,__ATOMIC_RELAXED)
    printf("TrackProbePath: phase=%s ffb_calls=%u ffb_caller=%u ffb_active=%u player_calls=%u player_zero=%u"
           " no_manager=%u no_slot=%u no_controller=%u no_driver=%u not_driving=%u no_interface=%u found=%u"
           " no_state=%u no_setup=%u no_drive=%u ready=%u busy=%u\n",
           phase,TRACK_GET(ffb_calls),TRACK_GET(ffb_caller),TRACK_GET(ffb_active),
           TRACK_GET(player_calls),TRACK_GET(player_zero),TRACK_GET(stage[0]),TRACK_GET(stage[1]),
           TRACK_GET(stage[2]),TRACK_GET(stage[3]),TRACK_GET(stage[4]),TRACK_GET(stage[5]),TRACK_GET(stage[6]),
           TRACK_GET(no_state),TRACK_GET(no_setup),TRACK_GET(no_drive),TRACK_GET(ready),TRACK_GET(busy));
#undef TRACK_GET
}
