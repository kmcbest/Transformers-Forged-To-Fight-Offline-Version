// TFTF native inline-hook lib: logs every key the game reads via EB.Dot.*
// Pure static byte-overwrite inline hook (NOT Frida/Gum) installed BEFORE the
// target funcs are first executed -> libnb's lazy translation picks up the
// patched bytes. Logs to logcat tag "TFTFHOOK".
//
// Build (NDK r26): aarch64-linux-android28-clang -shared -O2 -fPIC -o libtftfhook.so hook.c -llog
#include <android/log.h>
#include <stdarg.h>
#include <setjmp.h>
#include <signal.h>
#include <ucontext.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/mman.h>
#include <pthread.h>
#include <link.h>
#include <dlfcn.h>
#include <time.h>
#include "inapk_server.h"
#include "skills/skill_dispatcher.h"
#include "skills/skill_env.h"
#include "autotest.h"
#include <jni.h>
#include <math.h>

// forward decls (used by seg_handler below, defined later)
static void flog(const char* fmt, ...);
static uintptr_t g_base;
// SIGSEGV/SIGBUS guard so a bad read inside a hook can't crash the game.
static __thread sigjmp_buf g_jb;
static __thread volatile int g_prot;
static struct sigaction g_oldsegv, g_oldbus;
static void seg_handler(int sig, siginfo_t* si, void* uc){
    if (g_prot) siglongjmp(g_jb, 1);
    // Real game fault (il2cpp null-check reads offset 0 -> SIGSEGV -> Unity converts to
    // managed NullReferenceException). Log the faulting PC's RVA so we can pinpoint which
    // instruction (hence which null field/callee) throws. Then chain to the game handler.
    if (uc && g_base) {
        ucontext_t* u = (ucontext_t*)uc;
        uintptr_t pc = (uintptr_t)u->uc_mcontext.pc;
        uintptr_t fa = (uintptr_t)(si ? si->si_addr : 0);
        if (pc > g_base && pc - g_base < 0x4000000)
            flog("FAULT sig=%d pc_rva=0x%lx faultaddr=0x%lx", sig, (long)(pc - g_base), (long)fa);
    }
    struct sigaction* o = (sig==SIGBUS)?&g_oldbus:&g_oldsegv;     // chain to game's handler
    if (o->sa_flags & SA_SIGINFO) { if(o->sa_sigaction) o->sa_sigaction(sig,si,uc); }
    else if (o->sa_handler && o->sa_handler!=SIG_DFL && o->sa_handler!=SIG_IGN) o->sa_handler(sig);
    else { signal(sig, SIG_DFL); raise(sig); }
}
#define PROTECT(...) do { g_prot=1; if (sigsetjmp(g_jb,1)==0) { __VA_ARGS__ } g_prot=0; } while(0)
#define LOG(...) do { __android_log_print(ANDROID_LOG_ERROR, "TFTFHOOK", __VA_ARGS__); flog(__VA_ARGS__); } while(0)
static FILE* g_f = NULL;
static int g_f_is_crash_only = 0;
static void flog(const char* fmt, ...){
    char buf[1024];
    va_list ap; va_start(ap, fmt); vsnprintf(buf, sizeof buf, fmt, ap); va_end(ap);
    __android_log_print(ANDROID_LOG_INFO, "TFTFHOOK", "%s", buf);
#ifdef TFTF_AUTOTEST
    if (strstr(buf, "[AUTOTEST]") || strstr(buf, "SIDESWIPE_") ||
        strstr(buf, "SKILL_") || strstr(buf, "APPLY_BUFF") ||
        strstr(buf, "REMOVE_BUFF") || strstr(buf, "HIT_RESULT") ||
        strstr(buf, "FAULT") || strstr(buf, "VIOLATION") ||
        strstr(buf, "EVADE") || strstr(buf, "ROLL_CRIT")) {
        autotest_log_append(buf);
    }
#endif

    int level = tftf_get_log_level();
    if (level == 0) {
        if (g_f) {
            fclose(g_f);
            g_f = NULL;
            g_f_is_crash_only = 0;
        }
        return;
    }

    if (level == 1) {
        // Fatal / crash only: check if this message is a fault or exception
        int is_fatal = (strstr(buf, "FAULT") != NULL) ||
                       (strstr(buf, "sig=") != NULL) ||
                       (strstr(buf, "FATAL") != NULL) ||
                       (strstr(buf, "CRITICAL") != NULL) ||
                       (strstr(buf, "Exception") != NULL) ||
                       (strstr(buf, "ASSERT") != NULL) ||
                       (strstr(buf, "VIOLATION") != NULL) ||
                       (strstr(buf, "Crash") != NULL);
        if (!is_fatal) {
            return;
        }
        if (!g_f || !g_f_is_crash_only) {
            if (g_f) { fclose(g_f); g_f = NULL; }
            const char* dirs[] = {
                "/sdcard/Documents",
                "/storage/emulated/0/Documents",
                "/sdcard/Download",
                "/storage/emulated/0/Download",
                "/sdcard/Android/data/com.kabam.bigrobot/files",
                "/data/data/com.kabam.bigrobot/files",
                NULL
            };
            for (int i = 0; dirs[i]; i++) {
                char logpath[256];
                snprintf(logpath, sizeof(logpath), "%s/tftf_crash.log", dirs[i]);
                g_f = fopen(logpath, "a");
                if (g_f) {
                    g_f_is_crash_only = 1;
                    time_t rawtime = time(NULL);
                    struct tm* ti = localtime(&rawtime);
                    if (ti) {
                        fprintf(g_f, "\n=== TFTF CRASH [%04d-%02d-%02d %02d:%02d:%02d] ===\n",
                                ti->tm_year + 1900, ti->tm_mon + 1, ti->tm_mday,
                                ti->tm_hour, ti->tm_min, ti->tm_sec);
                    } else {
                        fprintf(g_f, "\n=== TFTF CRASH [%ld] ===\n", (long)rawtime);
                    }
                    fflush(g_f);
                    break;
                }
            }
        }
        if (!g_f) return;
        fputs(buf, g_f); fputc('\n', g_f); fflush(g_f);
        return;
    }

    // level == 2: Full verbose logging to timestamped file
    if (g_f && g_f_is_crash_only) {
        fclose(g_f);
        g_f = NULL;
        g_f_is_crash_only = 0;
    }
    if (!g_f) {
        char fname[64];
        time_t rawtime;
        time(&rawtime);
        struct tm* ti = localtime(&rawtime);
        if (ti) {
            snprintf(fname, sizeof(fname), "tftf_%04d%02d%02d_%02d%02d%02d.log",
                     ti->tm_year + 1900, ti->tm_mon + 1, ti->tm_mday,
                     ti->tm_hour, ti->tm_min, ti->tm_sec);
        } else {
            snprintf(fname, sizeof(fname), "tftf_%ld.log", (long)rawtime);
        }

        const char* dirs[] = {
            "/sdcard/Documents",
            "/storage/emulated/0/Documents",
            "/sdcard/Download",
            "/storage/emulated/0/Download",
            "/sdcard/Android/data/com.kabam.bigrobot/files",
            "/data/data/com.kabam.bigrobot/files",
            NULL
        };

        for (int i = 0; dirs[i]; i++) {
            char logpath[256];
            snprintf(logpath, sizeof(logpath), "%s/%s", dirs[i], fname);
            g_f = fopen(logpath, "w");
            if (g_f) {
                g_f_is_crash_only = 0;
                __android_log_print(ANDROID_LOG_ERROR, "TFTFHOOK", "Logging to %s", logpath);
                fprintf(g_f, "LOG FILE OPENED: %s\n", logpath);
                fflush(g_f);
                break;
            }
        }
    }
    if (!g_f) return;
    fputs(buf, g_f); fputc('\n', g_f); fflush(g_f);
}

typedef void* (*fn8)(void*,void*,void*,void*,void*,void*,void*,void*);
typedef void* (*fn1)(void*);
// AIController.Simulate(this, dT, MethodInfo*): dT is passed in s0, so this must
// not use the generic fn8 thunk when calling the relocated original.
typedef void (*fn_ai_simulate)(void*, float, void*);
typedef void* (*strnew_t)(const char*);   // il2cpp_string_new
typedef void* (*arraynew_t)(void*, size_t); // il2cpp_array_new(elementClass, len)
typedef void* (*objnew_t)(void*);          // il2cpp_object_new(klass)

// Validate just enough of an Il2CppObject to make a dispatch decision: object -> klass ->
// klass.name. All three reads are speculative when this is reached from a mismatched native
// delegate, so keep them inside PROTECT rather than relying on a numeric pointer-range test.
static int il2cpp_object_class(void* o, char* out, int cap){
    int ok=0;
    if(!out || cap<2) return 0;
    out[0]=0;
    PROTECT(
        uintptr_t p=(uintptr_t)o;
        if(p>=0x100000 && !(p&7)){
            uintptr_t k=*(uintptr_t*)p;
            if(k>=0x100000 && !(k&7)){
                char* n=*(char**)(k+0x10); int i=0;
                if((uintptr_t)n>=0x100000){
                    for(;i<cap-1;i++){
                        char c=n[i];
                        if(!c) break;
                        if(c<0x20 || c>=0x7f) { i=0; break; }
                        out[i]=c;
                    }
                    out[i]=0;
                    ok=(i>0);
                }
            }
        }
    );
    if(!ok) out[0]=0;
    return ok;
}
static uintptr_t g_base;            // libil2cpp base (set in installer)
static strnew_t g_strnew = NULL;    // il2cpp_string_new (dlsym'd in installer)
static arraynew_t g_arraynew = NULL; // il2cpp_array_new (dlsym'd in installer)
static objnew_t g_objnew = NULL;     // il2cpp_object_new (dlsym'd in installer)
typedef void* (*resolve_icall_t)(const char*);
static resolve_icall_t g_resolve_icall = NULL;
typedef void (*fn_get_mouse_pos)(float*);
static fn_get_mouse_pos s_get_mouse_pos = NULL;
typedef int (*fn_get_screen_dim)();
static fn_get_screen_dim s_get_screen_w = NULL;
static fn_get_screen_dim s_get_screen_h = NULL;
// A shared, empty string[] used to fill blueprint.Tags (List<string> @0xB8) when the
// login parser leaves it null. The offline getLoginData JSON carries no `tags` key
// (confirmed via the ==BP== field-reader log: the ctor reads a/c/cl/e/g/... but never
// tags), so Tags is ALWAYS null. Combat's PlayerAttributes.Init does
// `new HashSet<string>(blueprint.Tags)` and throws ArgumentNullException on the null
// collection -> the "unknown error" dialog right as the FTE intro fight loads. An empty
// string[] is a valid IEnumerable<string>; PlayerAttributes.Init only enumerates Tags
// (into the BlueprintTags HashSet it then uses), so a shared empty array is safe and
// makes the fight load. Created lazily on the il2cpp thread inside the blueprint ctor.
static void* g_empty_tags = NULL;   // cached empty string[] (Il2CppArray*)
#define RVA_GET_TEXPATH 0xC16F14    // TFBCGBlueprintBase.get_TexturePath(this)->string
#define RVA_LOADTEX     0xE910DC    // HeroPortrait.LoadTexture(this,path)
#define RVA_TOGGLEVIS   0xE8FF84    // HeroPortrait.ToggleTextureVisibility(this,bEnabled)
#define RVA_SET_ALPHA   0xE85F70    // HeroPortrait.set_alpha(this, float value)  [value in s0]
typedef void (*fnf)(void*, float);  // arm64: this->x0, float->s0

// (rva, tag, jp) accessors. jp=0: key = arg0 (Il2CppString) [EB.Dot.* slow path].
// jp=1: arg0 = JSONPath* struct, key = *(arg0+0x8) (_SinglePath) [EB.Fast.Dot.*].
static struct { uint32_t rva; const char* tag; int jp; fn8 orig; } H[] = {
    { 0x144F534, "S",  0, 0 },   // 0 EB.Dot.String
    { 0x1451998, "O",  0, 0 },   // 1 EB.Dot.Object
    { 0x1460038, "F",  0, 0 },   // 2 EB.Dot.Find
    { 0x145FEA8, "I",  0, 0 },   // 3 EB.Dot.Integer
    { 0x14620B0, "L",  0, 0 },   // 4 EB.Dot.Long
    { 0x1464720, "fI", 1, 0 },   // 5 EB.Fast.Dot.Integer
    { 0x1451344, "fS", 1, 0 },   // 6 EB.Fast.Dot.String
    { 0x146428C, "fO", 1, 0 },   // 7 EB.Fast.Dot.Object
    { 0x1464A24, "fG", 1, 0 },   // 8 EB.Fast.Dot.Single
    { 0x1464800, "fB", 1, 0 },   // 9 EB.Fast.Dot.Bool
    { 0x1463DFC, "fF", 1, 0 },   // 10 EB.Fast.Dot.Find
    { 0x1464E0C, "fSL",1, 0 },   // 11 EB.Fast.Dot.StringList
    { 0xA62348,  "==HERO==",  2, 0 },   // 12 BCGUserHeroBase.ctor
    { 0xC15708,  "==BP==",    2, 0 },   // 13 BCGBlueprintBase.ctor
    { 0xB030A8,  "==BPtf==",  2, 0 },   // 14 TFBCGBlueprintBase.ctor
    { 0xC175E4,  "==CHAR==",  2, 0 },   // 15 BCGCharacterData.ctor
    { 0xB034E4,  "==CHARtf==",2, 0 },   // 16 TFBCGCharacterData.ctor
    { 0x158C87C, "LOADSCR",   3, 0 },   // 17 WindowManager.ShowLoadingScreen(show=a1,reason=a2)
    { 0xC5F728,  ">>HomeFlow.Enter", 2, 0 }, // 18
    { 0x15E2B90, ">>StartBranch",    2, 0 }, // 19 TutorialManager.StartBranch
    { 0x1361518, ">>DownloadAll",    2, 0 }, // 20 ODRManager.DownloadAllCoroutine
    { 0xFC35E4,  "CONNLIST",  5, 0 }, // 21 Hub.SubSystemConnecting -> dump connecting list (stuck subsystems)
    // FIX: these subsystems never finish connecting offline (XlateManager waits on
    // dead-CDN translations; QuestsManager on quest fetch). Run their Connect, then
    // force state=Connected(2) (offset 0x18) so the Hub stops waiting and the frontend loads.
    { 0x1593888, "fixXlate",  6, 0 }, // 22 EB.Sparx.XlateManager.Connect
    { 0xD64370,  "fixQuestL", 6, 0 }, // 23 Legacy.QuestsManager.Connect
    { 0xD6A1B0,  "fixQuestN", 6, 0 }, // 24 Quests.QuestsManager.Connect
    { 0x15E29B8, "STARTTUT",  7, 0 }, // 25 TutorialManager.StartTutorial(this,tutorialId=a1,cb) -> log tutorialId
    { 0x15E2A9C, "ESBRANCH",  7, 0 }, // 26 TutorialManager.EarlyStartBranch(this,tutorialId=a1,...)
    { 0x15E2C84, "COMPTUT",   7, 0 }, // 27 TutorialManager.CompleteTutorial(this,tutorialId=a1,...)
    { 0xC210D4,  "GETENT",    9, 0 }, // 28 BCGHelper.GetEntities(key,modes) -> log returned hero count
    { 0xC1B364,  "GETBP",     0, 0 }, // 29 BCGHelper.GetBlueprint(blueprintId=a0) -> log id
    { 0xC20C70,  "GBPC",      0, 0 }, // 30 BCGHelper.GetBlueprintForCharacter(characterId=a0,rarity) -> log id
    // ---- roster grid diagnostics (2026-07-14 session 2) ----
    { 0xC5ADE4,  "ASF",      23, 0 }, // 31 HeroesScreen.ApplySortingAndFilter -> _entities + IList ret count
    { 0xC5B0E4,  "GSH",      23, 0 }, // 32 HeroesScreen.GetSortedHeroes -> _entities + List ret count
    { 0x0E8DF9C, "RFD",       2, 0 }, // 33 HeroPortrait.RefreshFromData
    { 0xE7CDF4,  "DSREADY",   2, 0 }, // 34 Grid.onDynamicScrollReady (fires when scrollview ready)
    { 0x0E8002C, "SEI",       2, 0 }, // 35 HeroPortrait.SetEnabledItems
    { 0x165AD44, "IPS",      21, 0 }, // 36 DynamicScrollView.CalculateItemsPerScreen -> int ret
    { 0x165AF78, "CSVD",     22, 0 }, // 37 DynamicScrollView.CacheScrollViewDimensions -> Rect+bool
    { 0x165A01C, "MPS",      21, 0 }, // 38 DynamicScrollView.GetMaxPoolSize -> int ret
    { 0x1659CFC, "CREATEITEM",2, 0 }, // 39 DynamicScrollView.CreateItem (per-item instantiate marker)
    { 0x165960C, "DSVINIT",   2, 0 }, // 40 DynamicScrollView.Initialize (marker)
    { 0xE7C4C4,  "GRIDINIT",  2, 0 }, // 41 Grid.Initialize(prefab,...) (marker)
    { 0xC57578,  "SETSCR",    2, 0 }, // 42 HeroesScreen.SetScreenType(type,force,onReady) marker
    { 0xC584CC,  "OWNS",      8, 0 }, // 43 HeroesScreen.userOwnsBot(this,bp) -> bp + bool ret
    // ---- texture-load diagnostics (2026-07-15 session 3): is the portrait a static
    //      path-texture load (that fails offline) or a live camera render? ----
    { 0xE910DC, "TEXPATH",  30, 0 }, // 44 HeroPortrait.LoadTexture(this,path) -> log path string (a1)
    { 0xC21AC4, "==HEROBASE==",2, 0 }, // 45 BCGHeroBase..ctor(IDictionary) marker (brackets its fast-dot keys; drives the login `heroes` map). Author that map -> mHeroBase resolves -> tiles render.
    { 0xE916B4, "TEXDONE",  31, 0 }, // 46 HeroPortrait.OnHeroTextureLoaded -> did it fire? path set? loaded flag
    { 0xC58598, "SHOWGRID",  2, 0 }, // 47 HeroesScreen.ShowGridContainer (marker)
    { 0xC59EE4, "ANIMNEW",   2, 0 }, // 48 HeroesScreen.AnimateNewEntities (grid reveal tween)
    { 0xC59E90, "INTRODONE", 2, 0 }, // 49 HeroesScreen.OnIntroTransitionComplete (marker)
    { 0x1991FD0,"SETPATH",  30, 0 }, // 50 UITextureRef.set_baseTexturePath(this,value) -> log value (a1)
    { 0x1992610,"UITLOAD",   2, 0 }, // 51 UITextureRef.LoadTexture(paths) (marker)
    { 0x14641FC,"FDS2",     34, 0 }, // 52 EB.Fast.Dot.String(name,altPath,data,def) -> log both JSONPath keys
    // ---- BCGHeroBase ctor field readers (2026-07-15 session 4): the 3 fast-dot
    //      variants the ctor uses that weren't otherwise hooked. jp=1 -> log key at
    //      *(arg0+8). Prefixed "HB " when g_inhb (set by slot 45 bracket). Together
    //      with slots 5/6/8 (fI/fS/fG) these cover ALL BCGHeroBase field key reads.
    { 0x1451394,"hbF",       1, 0 }, // 53 fast-dot float w/ default (BCGHeroBase floats @0x24/0x28/0x2c/0x30/0x38)
    { 0x1464770,"hbI",       1, 0 }, // 54 fast-dot int w/ default (BCGHeroBase ints @0x18/0x1c/0x20)
    { 0x1464ccc,"hbL",       1, 0 }, // 55 fast-dot list reader (BCGHeroBase collections @0x58/0x68/0x78/0x80)
    { 0xDAB16C, "FIXFIGHT",  2, 0 }, // 56 PlayerAttributes.Init -> fill both fighters' blueprint.Tags (combat fix)
    { 0x12A9D94,"FIXHS",     2, 0 }, // 57 HashSet<T>..ctor(collection=a1,comparer=a2) -> null collection => empty array
    // ---- combat-input fix (2026-07-16 session 7): make the FTE light attack land ----
    { 0xD35130, "SETACTFIX", 98, 0 }, // 58 PlayerInput.QueuedAction.SetAction — restore the buffered-input window
    // ---- quest/mission parse discovery (2026-07-16 session 8): make the first story
    //      mission playable. Bracket the quest-list/details/active parsers so every
    //      fast-dot key read inside them is prefixed "QS " (same trick as ==HEROBASE==).
    { 0x12E3214, "==QLIST==",  99, 0 }, // 59 QuestDB.AddQuestSummarys(ArrayList,pveProg,aveProg) — the quest-list result parser
    { 0x10381F0, "==QSET==",   99, 0 }, // 60 Legacy.QuestSet.AddQuestSummarys(IDictionary) — per-set parser
    { 0x12E4110, "==QDET==",   99, 0 }, // 61 QuestDB.AddQuestDetails(IDictionary) — quest-details result parser
    { 0x12E43C0, "==QACT==",   99, 0 }, // 62 QuestDB.AddActiveQuests(IDictionary) — begin-quest/active result parser
    { 0x12E4EC8, "==QBUILD==", 99, 0 }, // 63 QuestDB.BuildActiveQuest(qid,quest,inst,idx,bgs) — per active quest
    { 0x103A0E4, "==QSDET==",  99, 0 }, // 64 Legacy.QuestSet.AddQuestDetails(builder,summary,data) — map/battle parse
    { 0x122C93C, "==QSUM==",   99, 0 }, // 65 Summary.Deserialize(builder,data) — per-mission summary field keys
    { 0x12EF810, "==QMAP==",   99, 0 }, // 66 QuestMap.Deserialize(builder,data) — map tiles/paths/battles field keys
    // ---- story-visibility instrumentation (session 8): the mission summary parses (==QSUM==
    //      fires) but STORY still says "no missions". These log the category the STORY landing
    //      queries + whether my PvE set is counted/returned, to find the availability gate. ----
    { 0x12E30E8, "QVISCNT",  97, 0 }, // 67 QuestDB.GetQuestSetVisibleCount(category) -> log cat arg + ret + AvailableSets count
    { 0x12E3024, "QSETCNT",  97, 0 }, // 68 QuestDB.GetQuestSetCount(category) -> log cat arg + ret
    { 0x12E2E30, "QSETFROM", 97, 0 }, // 69 QuestDB.GetQuestSetFromCategory(category,index) -> log cat + returned set's category
    // ---- story-unlock fix (session 9): make the first story mission playable. ----
    // The STORY set now parses & is visible (category:"Story"), but the mission tile is
    // LOCKED ("Unlock by completing Act 0"). Chain (all disassembled): ActPanel locks when
    // Act.unlocked==false; Act.UpdateProgression sets act.unlocked = OR(chapter.unlocked);
    // Chapter.UpdateProgression sets chapter.unlocked = OR(quest.get_unlocked()); and
    // QuestSummary.get_unlocked() (@0x103A46C) ultimately returns the private _unlocked@0xC0.
    // _unlocked is NEVER set by the quest-list JSON (Summary.Deserialize reads no such key,
    // confirmed via ==QSUM==) — it is only set from per-account quest-PROGRESSION data that a
    // real server sends and the offline server does not. So every quest defaults locked.
    // Rather than reverse-engineer the entire nested, category-keyed progression response and
    // its binary string-literal keys, force the single gate: get_unlocked -> true. Only real
    // quest summaries reach this (the phantom act[0]/chapter[0] hold zero quests), so this
    // unlocks exactly the authored missions. Same targeted-hook approach as the combat fixes.
    { 0x103A46C, "FORCEUNLK", 2, 0 }, // 70 QuestSummary.get_unlocked -> return true (offline unlock)
    // The ActPanel reads Act.unlocked (byte @0x30) DIRECTLY (ActPanel.RefreshMainView @0xC2B584),
    // so forcing QuestSummary.get_unlocked alone is not enough — Act.unlocked must be true. It is
    // written only by Act.UpdateProgression (@0xC2ADC8, unlocked = OR(chapter.unlocked)), called
    // from QuestSet.AddQuestSummarys at login and QuestSet.UpdateProgression. Offline it computes
    // false (no progression data; chapters' quests aren't unlocked at build time). Force it: run
    // the original, then set this.unlocked(@0x30)=1 so the STORY act panel is playable. completed
    // (@0x31) is left as computed (false for the real act -> panel treats it as the "current" act).
    { 0xC2ADC8, "FORCEACT",  2, 0 }, // 71 Act.UpdateProgression -> force this.unlocked=1
    // Forcing Act.unlocked alone left the STORY ACT panel empty + locked (red padlock), so the
    // panel's own lock is the residual gate. QuestSelectPanelBase.get_isLocked (@0xCB2954) =
    // isLevelLocked@0x48 || isJoinRequirementLocked@0x49 || actData==null || act.unlocked@0x30==0
    // || isActivationLocked@0x4a. The offline account has level/CL 0 and no activation/join data,
    // so isLevelLocked / isActivationLocked can still be set. Override the whole gate: return false
    // (not locked) for every QuestSelectPanel (base of both ActPanel and the mission-tile panel),
    // so the STORY act and its mission node render unlocked/tappable. Same targeted-override pattern
    // as FORCEUNLK — only story-select panels reach this getter.
    { 0xCB2954, "FORCELOCK", 2, 0 }, // 72 QuestSelectPanelBase.get_isLocked -> return false
    // DIAGNOSTIC (session 9): ActPanel.RefreshMainView (@0xC2B4E0). The panel now renders unlocked
    // but empty (no mission node). RefreshMainView gates node rendering on: actData.Chapters[]
    // (@0x28) length>=2 AND Chapters[1].Quests[] (Summary[] @0x28) length>=2 (phantom [0] + real).
    // Log the real linked counts so we can see whether the authored chapters/availableQuests link a
    // Summary into Chapters[1].Quests[1], or the data never reaches the act structure.
    { 0x00CB4980, "REFRESH_DISP", 2, 0 }, // 73 QuestSelectPanelBase.RefreshDisplay
    // With the ACT unlocked, tapping it expands to a ChapterPanel that is STILL locked ("Unlock by
    // completing Chapter 0"). ChapterPanel is a plain MonoBehaviour (not a QuestSelectPanelBase, so
    // FORCELOCK doesn't reach it); its OnPanelClicked (@0xD15394) reads Chapter.unlocked (byte @0x30)
    // DIRECTLY at 0xd15470 — if 0 it shows the warning instead of entering the mission. Chapter.unlocked
    // is written only by Chapter.UpdateProgression (@0xD13E78, unlocked = OR(quest.get_unlocked())),
    // which — exactly like Act.UpdateProgression — runs at login BEFORE the quest summaries are linked
    // into Chapters[].Quests[], so it computes unlocked=0 (OR of nothing) / completed=1 (AND of nothing)
    // and nothing recomputes it at story-open. Force it, mirroring FORCEACT: run orig, then set
    // this.unlocked(@0x30)=1 and this.completed(@0x31)=0 so the chapter renders unlocked and its tap
    // enters the mission node instead of the "complete Chapter 0" warning.
    { 0xD13E78, "FORCECHAP", 2, 0 }, // 74 Chapter.UpdateProgression -> force this.unlocked=1
    // DIAGNOSTIC: ChapterPanel.OnPanelClicked (@0xD15394). After FORCECHAP the chapter is unlocked
    // (no warning) but tapping it doesn't transition. OnPanelClicked reads _chapterData@0x88,
    // unlocked@0x30 (skip-lock), then invokes onClick@0x78 (Action<ChapterPanel>) — if onClick is
    // null nothing happens. Log unlocked + whether onClick is wired to see if the tap registers and
    // where the flow stops.
    { 0xD15394, "CHAPCLK",   2, 0 }, // 75 ChapterPanel.OnPanelClicked -> log unlocked + onClick null
    // CHAPCLK proved the STORY ChapterPanel's _chapterData.unlocked is 0 at click time even with
    // FORCECHAP — the panel binds a Chapter instance whose UpdateProgression was never forced (it
    // runs only at login, and only on the login set's chapters, not the story-open panel's). The Act
    // survives this because ActPanel is a QuestSelectPanelBase covered by FORCELOCK; ChapterPanel is
    // a plain MonoBehaviour reading Chapter.unlocked@0x30 directly. Fix at the bind point:
    // ChapterPanel.SetData(this, chapterIndex, chapterData) (@0xD14470) stores _chapterData@0x88 then
    // falls into RefreshDisplay. Force the passed chapterData.unlocked(@0x30)=1 / completed(@0x31)=0
    // BEFORE the original runs, so the panel both renders unlocked and enters the mission on tap.
    { 0xD14470, "FORCECHAPSD", 2, 0 }, // 76 ChapterPanel.SetData -> force chapterData.unlocked=1
    // FIXWRAPMI (sessions 10/roster-scroll): make selecting a bot into the STORY squad not crash. Tapping any
    // bot in the EDIT SQUAD roster hard-SIGSEGVs at libil2cpp 0x152b5ec inside
    // SafeAction.<>c__DisplayClass1_0<object>.<Wrap>b__0(T obj) (entry 0x152B570). That method is
    // generic-shared, so its hidden last arg (x2) is the MethodInfo* it needs to resolve
    // Action<object>::Invoke via RGCTX (ldr [x2,#0x18] @0x152b5ec). The bot-select onClick reaches
    // it through a void-signature delegate Invoke chain (OnDragNotification.Invoke -> EB.Action.Invoke
    // -> here) that does NOT thread the gshared MethodInfo through, so x2 arrives NULL -> null-deref.
    // Every legit invocation of this one <object> instantiation passes the SAME MethodInfo, so cache
    // the first non-null x2 and substitute it whenever x2 is null. The later BOTS-scroll crash at
    // 0x152B5FC (+0x8C from this entry) proved the old a2<0x1000 guard was insufficient: a malformed
    // dispatch can carry a non-null MethodInfo-looking value or bogus obj. The hook learns the exact
    // wrapper `this` from its observed null-MethodInfo dispatch, then validates obj->klass->name under
    // PROTECT only for that wrapper: other SafeAction<object> closures legitimately accept null obj.
    { 0x152B570, "FIXWRAPMI", 2, 0 }, // 77 SafeAction.<Wrap>b__0<object> -> restore null gshared MethodInfo
    // STORY encounter discovery: MapTile.Deserialize calls this factory once for every
    // entry in tile["entities"]. Log the two parsed type strings and the returned runtime
    // class so authored enemy data can be verified without guessing which of boss/tower/bcg
    // selected the BCGEntity constructor.
    { 0xEF28CC, "NEWENTITY", 2, 0 }, // 78 Quests.Builder.NewEntity(baseType,entityType,...)
    // BASEDIAG (session 24): the authored /base/active board BUILDS with zero client errors and
    // pulls the right bundles (primordial_base, base_merged, assets_base) but renders almost
    // entirely BLACK -- panning up shows a lit sky + a curved silhouette, so geometry exists but
    // is unlit and/or the camera is aimed off the map. BaseBoard.OnBaseBoardBuildComplete
    // (@0xA6EB98) is the one point where the whole build is finished and every field is final,
    // so dump it in a single shot rather than guessing: the builder's time-of-day GameObject and
    // resolved _TimeOfDayPath (a null ToD means no lights/skybox -> black terrain), the theme /
    // theme-full names, _ThemeLibrary + _ThemeMaterial (null theme material = terrain with no
    // material), the terrain/gameobject partition and light counts (zero terrain partitions would
    // mean nothing was built at all), and the BaseCameraController's Target/_LookAtTarget/FoV
    // (to see whether the camera is aimed at the authored map centre or at the origin).
    { 0xA6EB98, "BASEDIAG", 2, 0 }, // 79 BaseBoard.OnBaseBoardBuildComplete -> dump build state
    // The base's render settings are applied ONLY here, and OnBaseBoardBuildComplete reaches it
    // through set_IsBase(true) -- which it skips entirely when GetActiveTimeOfDay() returns null
    // (cbz @0xA6EE14). A missing BASEAPPLY line therefore means the base never got its ambient/
    // fog/light settings, which is exactly what an all-black board looks like. Hooked here rather
    // than on set_IsBase itself because that setter is only 20 bytes long -- too small to patch.
    { 0xCF52DC, "BASEAPPLY", 2, 0 }, // 80 BaseRenderSettings.ApplyBaseSettings -> marker
    // BASEAPPLY fires (confirmed live), so the base DOES get its render settings and the
    // "ToD never applied" theory is dead. ApplyBaseSettings turns out to be fog-only, but
    // its base class EBRenderSettingsBase drives a physically-based EXPOSURE (Aperture /
    // ShutterTime / ISO -> GetEV100 -> ApplyExposure -> a global shader property) while the
    // sky rides a separate SkyLuminousScale/SkyClearColor path. Zero/garbage exposure blacks
    // out everything lit and leaves the sky and (unlit) UI text drawing -- which is EXACTLY
    // the symptom. Fog is the other candidate: a black FogColor with a short FogDistEnd
    // would paint identical results, camera being ~398 units from the map centre.
    // ApplyWhenActivated runs once per render-settings activation, so logging the whole
    // field block here yields both the base's numbers AND every other scene's numbers in one
    // run -- a direct diff of a working scene against the black one, no guessing.
    { 0x18C2CA4, "RSACTIVE", 2, 0 }, // 81 EBRenderSettingsBase.ApplyWhenActivated -> dump fields
    // The active EBTimeOfDay ('Day_Base') has a non-null KeyLight, 1 LightObject, a skybox and
    // a 1-entry Lightmaps array, and EBTimeOfDay.Apply is fully null-guarded, so the null
    // MergedLights/LightmapSettings are harmless. But KeyLight is ONLY SetActive(true) from
    // inside Apply (@0x124BFD8), and the merged lightmap is only bound to the global "_lm"
    // shader texture in Apply's tail (@0x124C130) -- and BOTH are gated on enabled==true.
    // If Apply never runs, or runs with enabled=false, the scene has no sun and no lightmap:
    // geometry renders and depth-writes but shades black, exactly the symptom. Log the id and
    // the enabled flag from both the per-ToD Apply and the manager-level Apply that drives it.
    { 0x124BDE8, "TODAPPLY", 2, 0 },  // 82 EBTimeOfDayManager.EBTimeOfDay.Apply(id, enabled)
    { 0x18C5150, "TODMGRAPPLY", 2, 0 }, // 83 EBTimeOfDayManager.Apply(broadcast, applyActive)
    // FIXTERRAIN (session 25). GameboardBuilder.FixTerrain is where the terrain actually gets
    // its material: at @0xB65058-0xB65094 it reads _ThemeMaterial, does
    // GetComponentInChildren<Renderer> on it, takes that renderer's sharedMaterial, and
    // assigns it to the freshly merged "<name>_terrain" GameObject's renderer. Every earlier
    // "theme material" reading was taken off the ThemeMaterial MonoBehaviour itself, which is
    // not a Material -- this is the real one. FixTerrain is shared by the STORY and BASE
    // boards, so one hook logs both and the working board doubles as the control: if story's
    // terrain material resolves a real shader and base's does not, the base theme asset is
    // genuinely broken; if both look identical, the black is not a material problem at all.
    { 0xB64608, "FIXTERRAIN", 2, 0 }, // 84 GameboardBuilder.FixTerrain(GameObject)
    // The base/story terrain materials differ in exactly one meaningful way: the base one is
    // bound to the shader variant 'Hidden/PBR_EB_PLANAR_REFLECTION_ON__...' while the story
    // one uses 'Hidden/PBRTerrain_BASE_EB_EMISSIVE_NO_PULSE'. That variant name is baked into
    // the material, so the base terrain ALWAYS samples the planar-reflection texture --
    // EBPlanarReflectionManager.ReflectionTextureName, set as a global by Render(). If the
    // manager is quality Off (eQUALITY.Off = -1, which is what PerformanceManager picks on a
    // weak GPU) it never renders and never sets that global, leaving the terrain sampling an
    // unset texture. Log the quality that gets chosen and whether Render ever runs.
    { 0x1ABF03C, "PRINIT", 2, 0 },   // 85 EBPlanarReflectionManager.Init
    { 0x1ABFCF0, "PRRENDER", 2, 0 }, // 86 EBPlanarReflectionManager.Render (once-flagged)
    // Setup creates the reflection camera and render targets; LoadPlanarReflectionConfig is
    // the EBSetup handler that fills in the Config (Quality@0x10) beforehand. Result: all four
    // fire, six times each, at Quality=High(1) -- so RemapPlanarReflectionQuality (@0xDA74DC,
    // `tier == 1 ? Off(-1) : High(1)`) is NOT classifying this emulator as the low tier, and
    // "the reflection texture is never produced" is not the explanation for the black terrain.
    { 0x1ABECE4, "PRSETUP", 2, 0 },  // 87 EBPlanarReflectionManager.Setup
    { 0xDA8270,  "PRCONFIG", 2, 0 }, // 88 PerformanceManager.LoadPlanarReflectionConfig(ref Config)
    // BASEBLD (session 28): the base's buildings are authored end-to-end and PARSE clean
    // (catalogue x6 + owned x5 + placements x5 all create Building instances, NEWENTITY
    // confirms), but no building model shows on the board. These four bracket the display
    // side of the chain node-by-node:
    //   AttachNodeController fires once per node object the builder creates -- if BASENODE
    //   never appears, the base board never spawns nodes at all (the story board needed
    //   QuestProgression players before its nodes appeared; the base may have its own gate).
    //   The custom hook also dumps the tile's buildingSocket@0x130 / mission@0x140 /
    //   mission.placement@0x70 / placement.entities@0x20 pointers: bs=0 means the socket
    //   type lookup failed, ent=0 means placements never reached the tile's mission.
    { 0xA6FF98, "BASENODE",   2, 0 }, // 89 BaseBoard.AttachNodeController(nodeObj,mapTile) -> custom dump
    { 0xCF2D30, "NODEREFRESH",2, 0 }, // 90 BaseNodeController.Refresh (marker; runs get_building)
    //   SetBuilding logs the resolved model name (a2): present+correct means the whole data
    //   chain works and only the 3D load/lighting is left.
    { 0xB67944, "SETBLDG",    3, 0 }, // 91 GameboardBuilder.SetBuilding(node=a1,name=a2,cb) -> jp3 logs a2
    { 0xB67AB4, "LOADBLDG",   7, 0 }, // 92 GameboardBuilder.LoadBuildingObject(name=a1,cb) -> jp7 logs a1
    //   ONBLDSET closes the load loop: go=0 means the asset request never produced a
    //   GameObject (LOADBLDG fired but nothing came back -- an asset-resolution failure),
    //   while go!=0 means the model IS instantiated and only rendering keeps it invisible.
    { 0xCF4854, "ONBLDSET",   2, 0 }, // 93 BaseNodeController.OnBuildingSet(buildingId=a1,go=a2) -> custom
    // CAMFRAME (slot 94): BaseCameraController.get__CurrentPosOffset -- override the baked
    // pos-offset so the small authored board frames close. See the CAMFRAME note above.
    { 0x121C634, "CAMFRAME",  2, 0 }, // 94 BaseCameraController.get__CurrentPosOffset(this=a0)
    // BLDGSWAP: SpawnBuilding is the visible-object creation site. The normal path resolves
    // "buildings/prefabs/" + name as a standalone asset and falls back to DefaultRelic, but
    // the real z_bldg_* prefabs are inactive children registered in _BuildingLibrary@0x158.
    { 0xB67CC0, "BLDGSWAP",  2, 0 }, // 95 GameboardBuilder.SpawnBuilding(name=a1,node=a2) -> custom
    // BLDGLEAVE: BaseBoard.LeaveBoard is the base-specific teardown path. The game's normal
    // board-root deactivation does not reach the AssetManager-resident fallback anchors that
    // BLDGACT made visible, so hide the hook-touched objects here before STORY takes its camera.
    { 0xA6F844, "BLDGLEAVE", 2, 0 }, // 96 BaseBoard.LeaveBoard -> hide tracked base objects
    // Base-builder entry diagnostics: marker-only hooks; no method behaviour is changed.
    { 0xA71810, "CARDTAP",    2, 0 }, // 97 BaseBoard.OnCardTapped(this,card)
    { 0xA712FC, "TILEBLDG",   2, 0 }, // 98 BaseBoard.HandleTileBuildingInteraction(this,tile)
    { 0xA70A80, "EDITPOP",    3, 0 }, // 99 BaseBoard.OpenBaseEditBuildingPopup(this,tile,cb)
    { 0x121D450,"POPENTER",  2, 0 }, // 100 BaseEditBuildingPopup.WindowEnter(this,isFirstEntry)
    { 0x1220D40,"NODEPOP",   2, 0 }, // 101 BaseEditNodePopup.WindowEnter(this,isFirstEntry)
    // Workaround: the fixed login tutorial response omits only FTEBaseCrystal completion.
    { 0x14F8578,"FTEBASEFIX",2, 0 }, // 102 TutorialManagerHelper.IsBranchComplete(tutorial,branch)
    // Base-builder card lifecycle diagnostics.  These are deliberately observational:
    // RelicCard.Init is the only writer of its base-node gate (@0x88), while Show/
    // Hide/provider initialization establish whether the card ever becomes clickable.
    { 0xE27978, "RCINIT",    3, 0 }, // 103 RelicCard.Init(this,tile,provider)
    { 0xE27888, "RCSHOW",    2, 0 }, // 104 RelicCard.Show(this,...)
    { 0xE2791C, "RCHIDE",    2, 0 }, // 105 RelicCard.Hide(this,...)
    { 0xE27B78, "RCACTIVE", 2, 0 }, // 106 RelicCard.UpdateActiveGameObject
    { 0xE27A80, "RCCOLLIDER",2, 0 }, // 107 RelicCard.UpdateCollider
    { 0xE27D94, "RCCLICK",   2, 0 }, // 108 RelicCard.OnClick
    { 0xCF3584, "CARDLOAD",  2, 0 }, // 109 BaseNodeController.OnRelicCardLoaded
    { 0xA7223C, "SHOWCARDS", 2, 0 }, // 110 BaseBoard.ShowAllNodeCards
    { 0xA708B0, "HIDECARDS", 2, 0 }, // 111 BaseBoard.HideAllNodeCards
    { 0xE27680, "RCAWAKE",   2, 0 }, // 112 RelicCard.Awake
    { 0x1BF84A4,"UICLICK",   2, 0 }, // 113 UIEventListener.OnClick
    // The card collider and listener are both live, but UICamera's world raycast
    // never returns them on this offline base scene.  ProcessTouch is the narrow
    // real-input seam used for the fallback below (one normal card OnClick per tap).
    { 0x1F82794,"BASETAPFIX",3, 0 }, // 114 UICamera.ProcessTouch
    // Popup-initialization bisect.  These remain marker-only while diagnosing the
    // managed exception after POPENTER; the order matches the coroutine chain.
    { 0xC407D4, "POPINITSM",  1, 0 }, // 115 <DoWindowInitialization>d__11.MoveNext
    { 0x121D670,"POPINIT",    3, 0 }, // 116 BaseEditBuildingPopupPresentation.Init
    { 0x121D7EC,"POPSETPARAM",3, 0 }, // 117 BaseEditBuildingPopupPresentation.SetEnterParams
    { 0x121E540,"POPBUILD",   1, 0 }, // 118 BaseEditBuildingPopupPresentation.BuildPresentation
    { 0x121EBF8,"POPLIST",    2, 0 }, // 119 BaseEditBuildingPopupPresentation.GetBuildingList
    { 0x1220128,"POPFILTER",  3, 0 }, // 120 BaseEditBuildingPopupPresentation.FilterBuildingData
    { 0x121D89C,"POPUPDATE",  2, 0 }, // 121 BaseEditBuildingPopupPresentation.UpdatePresentation
    // TSHIDE is a workaround for BLDGACT/BLDGSWAP cosmetic workarounds not being torn down:
    // BaseBoard.LeaveBoard is never called on the base -> squad-screen path.  TSDOWN (127),
    // TSOUTBG (129), and TSPODD (131) never fire on this build.  TSOUTRO (128) and TSBACK
    // (130) are the working screen-exit restore triggers.  TSPODC (132) fires during squad-
    // screen setup and must therefore remain a log-only marker that never restores.  TSSHOW/
    // TSSHOWW remain gated belt-and-braces fallbacks when the squad screen is not active.
    { 0xF9D614, "TSINIT",     0, 0 }, // 122 TeamSelectPresentation.Init -> marker
    { 0xF9E6DC, "TSPLAT",     0, 0 }, // 123 TeamSelectPresentation.SetupPlatform -> hide residual base objects
    { 0xF9F9A8, "TSINTRO",    0, 0 }, // 124 TeamSelectPresentation.OnIntroTransitionEnd -> hide again
    { 0xA6FAF0, "TSSHOW",     0, 0 }, // 125 BaseBoard.ResumeBoard -> restore TSHIDE objects
    { 0xA6FB54, "TSSHOWW",    0, 0 }, // 126 BaseBoard.OnWindowEntered -> restore TSHIDE objects
    { 0xF97D04, "TSDOWN",     0, 0 }, // 127 TeamSelectPresentation.TearDown -> restore TSHIDE objects
    { 0xF9FFE4, "TSOUTRO",    2, 0 }, // 128 TeamSelectPresentation.OnOutroTransitionBegin -> restore TSHIDE objects
    { 0xFA06D0, "TSOUTBG",    0, 0 }, // 129 TeamSelectPresentation.OnOutroBlurredBackgroundUp -> log-only marker (never fires on this build)
    { 0xF97B10, "TSBACK",     2, 0 }, // 130 TeamSelectPresentation.OnBackClicked -> restore TSHIDE objects
    { 0xF9D200, "TSPODD",     0, 0 }, // 131 TeamSelectPodium.Deactivate -> log-only marker (never fires on this build)
    { 0xF9CFE8, "TSPODC",     0, 0 }, // 132 TeamSelectPodium.Cleanup -> log-only marker (fires during squad-screen setup; must not restore)
    // RSHIDE mirrors TSHIDE for the BOTS roster: HeroesScreen does not cause the cosmetic
    // BLDGACT/BLDGSWAP objects to leave the base board.  RSENTER hides them on roster entry.
    // On this build, opening a bot detail page calls HeroesScreen.WindowExit while the detail
    // camera is live; restoring the recorded set there produces the measured blurred base wall.
    // Leave it hidden through that overlay and restore only on actual home-screen entry; retain
    // the active gate until then so the TSSHOWW fallback cannot restore it underneath the detail.
    { 0xC587B8, "RSENTER",    0, 0 }, // 133 HeroesScreen.WindowEnter -> hide residual base objects
    { 0xC595AC, "RSEXIT",     0, 0 }, // 134 HeroesScreen.WindowExit -> retain the active gate and hidden set through detail
    // ROSTERDRAGFIX (roster-scroll): EditTeamScreenPresentation.OnGridItemClicked(this, gridItem)
    // @0xB210CC is called directly from UIScrollView.OnDragNotification.Invoke (@0x1404E6C) while
    // UIDragScrollView.OnDrag (@0x1BF37E0) / UIScrollView.Drag (@0x1E5F444) handles a swipe. The
    // resulting first picker flick hard-SIGSEGVs at 0xB21178 (+0xAC): the no-argument delegate has
    // supplied a register value rather than the IGridItem expected by this method. Real roster-card
    // taps pass the concrete HeroPortrait IGridItem. Validate object->klass->name under PROTECT and
    // suppress only non-HeroPortrait calls, preserving the normal add-to-squad callback.
    { 0xB210CC, "ROSTERDRAGFIX", 2, 0 }, // 135 EditTeamScreenPresentation.OnGridItemClicked -> reject drag arg
    // ROSTERDRAGCHOKE (roster-scroll fallback): the live BOTS retry proved that a second malformed
    // delegate route reaches EB.Action.Invoke @0x151233c directly from OnDragNotification.Invoke,
    // bypassing FIXWRAPMI @0x152B570. Bracket UIScrollView.Drag @0x1E5F444 and suppress only this
    // notification's Invoke @0x1404E6C. The live retry showed the client invokes the same broken
    // delegate after the Drag frame unwinds, so the choke must suppress this notification itself;
    // the scroll function still runs and real picker card taps never use this no-arg delegate.
    { 0x1E5F444, "ROSTERDRAGCTX",   2, 0 }, // 136 UIScrollView.Drag -> set dynamic drag extent
    { 0x1404E6C, "ROSTERDRAGCHOKE", 2, 0 }, // 137 UIScrollView.OnDragNotification.Invoke -> skip in drag
    // PROPGOACT (alternate-form rendering): PropData.SetActiveInternal @0xEA023C only calls
    // Renderer.set_enabled on PropData._renderers, which has no visible effect in this build.
    // Mirror every prop's requested state onto the renderer GameObjects: weapons and effects,
    // alternate bodies, and the alternate body's own parts. Restricting this to character_model
    // and transformed hid the energy swords and left vehicle form incomplete; the level-3
    // cinematic schedule still controls only those two body props.
    { 0xEA023C, "PROP_ACTIVE", 2, 0 }, // 138 PropData.SetActiveInternal -> observe native prop activation
    { 0x1A8D488, "FIXUP_ENTITY", 2, 0 }, // 139 MatineeActorTrack.FixupEntity -> native track binding
    { 0xDE7CF4, "SP3XNEW", 2, 0 }, // 140 Simulation.RegisterComponents -> clear combat state at combat start
    { 0x117A67C, "PC_XFORM", 2, 0 }, // 141 PlayerController.Transform(bool) -> observe form transforms
    { 0x1174038, "SP3XIN", 2, 0 }, // 142 PlayerCinematicSpecialAttackState.OnEnter
    { 0x1174484, "SP3XOUT", 2, 0 }, // 143 PlayerCinematicSpecialAttackState.OnExit
    // Measured after BOTS -> detail: RSEXIT fires while the detail camera is still drawing, so
    // it must not restore the base geometry.  TransformersHomeScreen.WindowEnter is the actual
    // return-to-base path and is the first safe point to restore precisely the recorded objects.
    { 0xE746B8, "RSHOME",  0, 0 }, // 144 TransformersHomeScreen.WindowEnter -> restore RSHIDE objects
    // SP3BEAT (shipped): the level-3 cinematic issues almost no prop traffic of its own (measured:
    // two requests in 6192 ms, both asking for the robot body), so an interception-only hook cannot
    // alternate the forms. Simulation.FixedUpdate is the combat simulation tick and is the pump
    // that walks the alternation schedule while the cinematic latch is up.
    { 0xDE8750, "SP3BEAT", 2, 0 }, // 145 Simulation.FixedUpdate -> drive the alt/robot beat schedule
    { 0xDB1D30, "AIRANGE", 2, 0 }, // 146 AIController.Simulate -> basic Attack while the AI can shoot at range
    { 0x14F4468, "BOTDUPEDCHECK", 2, 0 }, // 147 BotDuped check/start entry -> return 0 to suppress tutorial
    { 0x1BF0C20, "TUTUIHOOKTOGGLE", 2, 0 }, // 148 TutorialUIHook.ToggleEnabled -> suppress yellow glow
    { 0x1BF0D10, "TUTUIHOOKCLICK", 2, 0 }, // 149 TutorialUIHook.Clicked -> suppress tutorial click crash
    { 0xBE2230,  "CALC_RATING_CB",     0, 0 }, // 150 <CalculateNodeRating>b__0
    { 0xE50A44,  "CALC_RATING_ENTER",  0, 0 }, // 151 BossCard.CalculateNodeRating
    { 0xFEAFA0,  "HUD_PLAYER_INFO_INIT", 2, 0 }, // 152 HudPlayerInfo.Init
    { 0x1174300, "PCSPECIAL",          2, 0 }, // 153 PlayerController.SpecialAttack(int index)
    { 0x1179AF4, "PCACTION",           2, 0 }, // 154 PlayerController.Action(int action)
    { 0x0E34640, "SPEXIT",             2, 0 }, // 155 PlayerSpecialAttackState.OnExit -> reset attack chain on special end (S1/S2)
    { 0x0DADA6C, "ROLL_CRIT",          2, 0 }, // 156 PlayerAttributes.RollForCriticalHit -> force critical hit
    { 0,         "PREFIGHT_HP",        2, 0 }, // 157 PrefightScreenData.GetTeamMemberHealth (disabled: 0x0E3D8CC was actually SetCurrentHero!)
    { 0x10E1E54, "TEAMDATA_IS_KO",     2, 0 }, // 158 TeamData.IsKnockedOut -> bool (1=KO, 0=alive)
    { 0x10E1AE4, "TEAMDATA_GET_HP",    2, 0 }, // 159 TeamData.GetHP -> float residual HP
    { 0x00E3349C,"SIDESTEPENTER",      2, 0 }, // 160 PlayerSidestepState.OnEnter -> reset attack chain on swipe up/down
    { 0xC16688,  "GET_MAP_ASSET_ID",   2, 0 }, // 161 BCGBlueprintBase.get_MapAssetID -> resolve to real portrait resource name
    { 0x127F794, "LOCALIZE",           2, 0 }, // 162 Localization.Get
    { 0x11794A4, "ADDMANA",            2, 0 }, // 163 PlayerController.AddMana -> scale enemy mana gain dynamically
    { 0xC1F2B8,  "GET_TOP_HERO_ID",    2, 0 }, // 164 BCGHelper.GetTopHeroId -> squad leader avatar
    { 0x0117FEC4,"HITREACTENTER",      2, 0 }, // 165 PlayerHitReactState.OnEnter -> reset attack chain on real hit reaction
    { 0x00C2BE04, "ACT_NAME",          2, 0 }, // 166 ActPanel.get_panelDisplayNameText -> return "重生" / "Revived"
    { 0,         "PORTRAIT_GET_HP",    2, 0 }, // 167 HeroPortrait.get_healthPercentage (disabled: 0x0E8F33C was actually get_currentStatus!)
    { 0x1173FA4, "PCGETSPTIER",        2, 0 }, // 168 PlayerController.GetAvailableSpecialTier -> dynamic special tier
    { 0xFF05C8,  "HUDSPBTN",           2, 0 }, // 169 HudSpecialMeter.OnSpecialButtonPressed -> gesture recognition
    { 0x11CFCAC, "QUEST_TEX",          2, 0 }, // 170 SelectQuestTile.SetTexturePath -> custom quest icons
    // ---- native combat state entries (2026-10-15 whitebox reform) ----
    // 0x1173848: PlayerBlockState.OnEnter (arms guard hold timer >= 200ms)
    // 0x0117F614: PlayerDodgeState.OnEnter (real dodge / swipe back, resets chain)
    // Note: 0x117E4AC was formerly hooked as DODGEENTER2 but is actually PlayerDashState.OnEnter (Dash/Forward Swipe)!
    // Removing 0x117E4AC prevents forward dash from falsely triggering dodge resets.
    { 0x1173848, "BLOCKENTER",         2, 0 }, // 171 PlayerBlockState.OnEnter (fires) -> arm the guard-hold timer
    { 0x0117F614,"DODGEENTER",         2, 0 }, // 172 PlayerDodgeState.OnEnter -> real dodge (swipe back) resets chain
    { 0x141CD54, "ONHCCLICK",          2, 0 }, // 173 TransformersTopBarPresentation.OnHardCurrencyClick -> redirect to OnResourceClick
    { 0x0DA0720, "GETDEFTAB",          2, 0 }, // 174 PayoutsModel.GetDefaultTabId -> safe empty tab check
    { 0xF9A7F8,  "TS_GET_TEAM",        2, 0 }, // 175 TeamSelectModel.get_Team -> empty team on entry
    { 0xB16C54,  "ET_INIT_HEROES",     2, 0 }, // 176 EditTeamModel.InitHeroes -> filter to Rodimus
    { 0x0DAD5A4, "GET_DMG_RECV",       2, 0 }, // 177 PlayerAttributes.GetDamageReceived -> picnic quest ranged-only damage
    { 0,         "PFS_ENEMY_HP",       2, 0 }, // 178 PrefightScreenData.GetEnemyNormalizedHealth (disabled: stock function returns 1.0f directly)
    { 0x0DAD558, "CRIT_DMG_MULT",      2, 0 }, // 179 PlayerAttributes.GetCritDamageMultiplier
    { 0x00FEDEA8, "FSPRESS_L",         2, 0 }, // 180 HudScreen.PauseButtonClicked
    { 0x00FF0674, "FSPRESS_R",         2, 0 }, // 181 HudScreen.PlayerSpecialButtonClicked
    { 0x00B6E168, "AWAY_STATE",        2, 0 }, // 182 BaseBuilding.SetAwayTeamState -> force Home (0) to keep shuttle docked
    { 0x00EFA054, "BSPP_INIT",         2, 0 }, // 183 BuildingSelectPopupPresentation.OnGridItemInitialized
    { 0x014F4048, "ISTUTCOMPLETE",     2, 0 }, // 184 TutorialManagerHelper.IsTutorialComplete
    { 0x0095BDD8, "SAFE_GC_SCAN",       2, 0 }, // 185 il2cpp GC scan safe guard (prevents SEGV on 0x1)
    { 0x11785B8, "REG_HIT_RES",        2, 0 }, // 186 PlayerController.RegisterHitResult(HitResultData hitResult)
    { 0x00DAD8E4, "GET_PROJ_SPD",      2, 0 }, // 187 PlayerAttributes.GetProjectileSpeed(float baseSpeed) -> projectile flight speed boost
    { 0x00EEFB44, "APPLY_BUFF",        2, 0 }, // 188 BuffsController.ApplyBuff -> ability gating (Rhinox bleed-on-nullify, Wheeljack final hit, Unstoppable window)
    { 0x00EEE57C, "REMOVE_BUFFS_INT",  2, 0 }, // 189 BuffsController.RemoveBuffsInternal -> track successful buff nullification
    { 0x00DACC74, "GET_EVADE_MELEE",   2, 0 }, // 190 PlayerAttributes.get_EvadeMelee -> probabilistic melee evade
    { 0x00DACCA4, "GET_EVADE_RANGED",  2, 0 }, // 191 PlayerAttributes.get_EvadeRanged -> probabilistic ranged evade
    { 0x00CCF35C, "GET_STAT_MOD",      2, 0 }, // 192 StatModifierController.TestForConditionsAndRoll -> universal dice roll HUD
    { 0x00E3D84C, "PFS_IS_TEAM_DEAD",  2, 0 }, // 193 PrefightScreenData.IsTeamDead -> bool (0=alive, never dead)
    { 0x00DACB84, "GET_UNSTOPPABLE",   2, 0 }, // 194 PlayerAttributes.get_Unstoppable -> unstoppable armor & buff
    { 0x00DACA4C, "GET_POWER_GAIN_RATE", 2, 0 }, // 195 PlayerAttributes.get_PowerGainRate -> power rate boost
    { 0x00DACB04, "GET_REFLECT_PROJ",    2, 0 }, // 196 PlayerAttributes.get_ReflectProjectileModifier -> projectile reflection
    { 0x00DADB68, "GET_ATK_MANA",        2, 0 }, // 197 PlayerAttributes.GetAttackerManaGain
    { 0x00DADCA8, "GET_DEF_MANA",        2, 0 }, // 198 PlayerAttributes.GetDefenderManaGain
    { 0x00B506EC, "FABRIC_PLAY_MUSIC",   2, 0 }, // 199 FabricControl.PlayMusic
    { 0x00B50074, "FABRIC_SET_MUSIC_VOL", 2, 0 }, // 200 FabricControl.set_MusicVolume
    { 0x00B5200C, "FABRIC_PAUSE_MUSIC",  2, 0 }, // 201 FabricControl.PauseMusic
    { 0x00D1DF58, "CHAR_DETAIL_ENTER",   2, 0 }, // 202 CharacterDetailScreen.OnIntroTransitionBegin
    { 0x00D1E0B8, "CHAR_DETAIL_EXIT",    2, 0 }, // 203 CharacterDetailScreen.OnOutroTransitionBegin
    { 0x00B51EA8, "FABRIC_PAUSE_ALL",    2, 0 }, // 204 FabricControl.Pause
    { 0x011F97A8, "PVP_FLOW_ENTER",      2, 0 }, // 205 PVPFlow.Enter
    { 0x011F989C, "PVP_FLOW_RESUME",     2, 0 }, // 206 PVPFlow.Resume
    { 0x00F1DAA4, "RAID_FLOW_ENTER",     2, 0 }, // 207 PVPRaidFlow.Enter
    { 0x00F1DB10, "RAID_FLOW_RESUME",    2, 0 }, // 208 PVPRaidFlow.Resume
    { 0x012E8F34, "QUEST_FLOW_ENTER",    2, 0 }, // 209 QuestFlow.Enter
    { 0x012E900C, "QUEST_FLOW_RESUME",   2, 0 }, // 210 QuestFlow.Resume
    { 0x00C5FC70, "HOME_FLOW_RESUME",    2, 0 }, // 211 HomeFlow.Resume
    { 0x0117E4AC, "DASH_ENTER",          2, 0 }, // 212 PlayerDashState.OnEnter -> track dash start timestamp
    { 0x01040AC8, "GET_SAVE_TEAM_ID",    2, 0 }, // 213 QuestUtils.GetSaveTeamIDForCategory -> return "raid" for raid
    { 0x00C2075C, "CALC_RELATIVE_CONTENDER", 2, 0 }, // 214 BCGHelper.CalculateRelativeContenderData
    { 0x0119E498, "GACHA_DRAG_READY_ENTER", 2, 0 }, // 215 GachaRevealPresentation.DragReadyEnter -> enlarge bounds
    { 0x00DADA04, "GET_DMG_TYPE",           2, 0 }, // 216 PlayerAttributes.GetDamageType(AttackLevel, count, hitIndex, AttackType)
    { 0x01ABF290, "PLANAR_REFLECTION_INIT", 2, 0 }, // 217 EBPlanarReflectionManager.InitQuality -> high-res floor reflection
    { 0x01AC166C, "POSTFX_BLOOM_INIT",      2, 0 }, // 218 EBPostFXBloom.Init -> crisp high-res HDR bloom for sparks
    { 0x01AC7BD0, "POSTFX_PARTICLES_INIT",  2, 0 }, // 219 EBPostFXParticleLowRes.Init -> high-res particle buffer
    { 0x00DA65DC, "PERF_APPLY_ONCE",        2, 0 }, // 220 PerformanceManager.ApplyOnce -> ForceOn gpuParticles/Bloom/Reflections/LOD1800
    { 0x00DA68E4, "PERF_APPLY_SCENE",       2, 0 }, // 221 PerformanceManager.ApplyWhenSceneChanges -> ForceOn gpuParticles/Bloom/Reflections/LOD1800
    { 0x01AD1CC8, "EBRB_SIM_INIT",          2, 0 }, // 222 EBRBParticleSimulation.Init -> scale EBRB sparks & HDR overbright
    { 0x00D712FC, "RB_PARTICLE_EMIT",       3, 0 }, // 223 RBParticleMoveEvent.Emit -> scale EBRB sparks by tier
    { 0x01D38504, "EBLIGHT_ON_ENABLE",      2, 0 }, // 224 EBLight.OnEnable -> scale dynamic local point/spot lights
    { 0x00B3B7F4, "PARTICLE_MOVE_START",    4, 0 }  // 225 ParticleMoveEvent.OnStart -> scale fx_p_hit_* air bursts by tier
};

#define NH (int)(sizeof(H)/sizeof(H[0]))

static void native_play_music_category(const char* cat);
void native_reset_quest_music(void);
void native_on_quest_complete_music(void);


// Set only while inside BCGHeroBase..ctor (slot 45 brackets it). When set, every
// key read is prefixed "HB " so the ctor's exact field keys can be grepped out of
// the flood of general parse keys. Drives authoring login `heroes` BCGHeroBase JSON.
static volatile int g_inhb = 0;
// SP3XFIX (shipped): a 3-bar (level-3) cinematic special must visibly alternate the bot's forms.
// Measured on this build: the character's authored SP3 move does not exist, and the transform
// event of the move that does carry one is gated on a state name that the cinematic special is
// never in, so nothing ever calls PlayerController.Transform during that state. These slots latch
// the controller for the cinematic state, enter alt form after the state's own reset, and let the
// simulation-tick beat schedule alternate alt and robot before restoring robot form on exit. The
// prop swap itself is rendered by slot 138.
static void* g_p0_controller = NULL;
static void* g_p1_controller = NULL;
char g_p0_bot_id[80] = {0};
char g_p1_bot_id[80] = {0};
static volatile uint64_t g_p0_block_enter_ms = 0;
static volatile uint64_t g_p1_block_enter_ms = 0;
static volatile int g_p0_block_reset_done = 0;
static volatile int g_p0_after_heavy = 0;
static volatile int g_p1_after_heavy = 0;
static volatile int g_p0_combo_ended = 0;
static volatile int g_p1_combo_ended = 0;
static volatile uint64_t g_p0_sp_buffer_deadline_ms = 0;
int skill_is_unstoppable(int player_index);
void* hook_154(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7);
void* g_p0_combat_character = NULL;
void* g_p1_combat_character = NULL;
volatile float g_p0_max_hp = 50000.0f;
volatile float g_p1_max_hp = 50000.0f;
volatile float g_p0_last_hp = -1.0f;
volatile float g_p1_last_hp = -1.0f;
// Timestamp of the last P0 attack action (1 / 4 / 32). GATE-04: hook_145 clears the chain once this
// is older than COMBO_IDLE_RESET_MS, because no native combo-window timeout is observable --
// measured on device (2026-09-16): TAP, wait 1s, TAP, wait 1s, TAP produced L1,L2,L3 instead of
// three separate L1s, i.e. waiting in place never ended the chain.
static volatile uint64_t g_p0_last_attack_ms = 0;
#define COMBO_IDLE_RESET_MS 900

extern int tftf_get_start_full_power(void);
extern int tftf_get_combat_debug_overlay(void);
extern int tftf_get_ai_difficulty(void);

// --- AI Tactical Combat System State (Kiting, Defense & Whiff Punish) ---
static volatile uint64_t g_p0_last_shot_ms = 0;
static volatile uint32_t g_p0_last_shot_index = 0;
static volatile uint64_t g_p0_ranged_recovery_ms = 0;
static volatile uint64_t g_p1_last_shot_ms = 0;
static volatile uint32_t g_p1_last_shot_index = 0;
static volatile uint64_t g_p1_ranged_recovery_ms = 0;

static volatile uint64_t g_p1_auto_unblock_ms = 0;
static volatile int g_p1_knockdown_active = 0;
static volatile int g_p1_wakeup_defense_active = 0;
static volatile uint64_t g_p1_wakeup_ms = 0;
static volatile int s_p1_kite_pending_action = 0;
static volatile uint64_t s_p1_kite_pending_time_ms = 0;
static volatile uint64_t s_p1_last_kite_step_ms = 0;
static volatile uint64_t s_p1_last_dash_ms = 0;
static volatile uint64_t s_p1_last_melee_ms = 0;
static volatile uint64_t s_p1_last_sidestep_ms = 0;
static volatile uint64_t s_p1_next_clean_dash_ms = 0;

static volatile uint64_t g_p0_auto_unblock_ms = 0;
static volatile int g_p0_knockdown_active = 0;
static volatile int g_p0_wakeup_defense_active = 0;
static volatile uint64_t g_p0_wakeup_ms = 0;
static volatile int s_p0_kite_pending_action = 0;
static volatile uint64_t s_p0_kite_pending_time_ms = 0;
static volatile uint64_t s_p0_last_kite_step_ms = 0;
static volatile uint64_t s_p0_last_dash_ms = 0;
static volatile uint64_t s_p0_last_melee_ms = 0;
static volatile uint64_t s_p0_last_sidestep_ms = 0;

static volatile uint64_t s_last_direct_hit_ms[2] = {0, 0};
static volatile int g_p0_l4_active = 0;
static volatile int g_p1_l4_active = 0;
static volatile int g_p0_m2_active = 0;
static volatile int g_p1_m2_active = 0;
static volatile uint64_t g_p0_true_dash_enter_ms = 0;
static volatile uint64_t g_p1_true_dash_enter_ms = 0;

// --- AI 5-Hit Combo Commitment System (按步就班打完5连保证最大伤害) ---
static volatile int g_p1_combo_committed = 0;
static volatile int g_p1_combo_hit_count = 0;
static volatile int g_p1_combo_starter_is_medium = 0;
static volatile int g_p1_combo_next_action = 0;
static volatile uint64_t g_p1_combo_next_deadline_ms = 0;
static volatile int g_p1_combo_just_finished = 0;

static volatile int g_p0_combo_committed = 0;
static volatile int g_p0_combo_hit_count = 0;
static volatile int g_p0_combo_starter_is_medium = 0;
static volatile int g_p0_combo_next_action = 0;
static volatile uint64_t g_p0_combo_next_deadline_ms = 0;
static volatile int g_p0_combo_just_finished = 0;

static volatile int g_p1_ai_special_cancel_pending = 0;
static volatile uint64_t g_p1_ai_special_cancel_deadline_ms = 0;
static volatile uint64_t g_p1_last_ai_action_ms = 0;

// Global AI Tactical Enhancements:
// 1. Block-and-Disengage (Whiff Punish)
static volatile int g_p1_disengage_pending = 0;
static volatile int g_p1_disengage_act = 8;
static volatile uint64_t g_p1_disengage_execute_ms = 0;
static volatile int s_p1_block_hit_count = 0;
static volatile int g_p1_force_dodge_after_block = 0;
static volatile int g_p1_force_dodge_action = 8;

// 2. Okizeme Wake-up Pressure
static volatile int g_ai_okizeme_armed = 0;
static volatile uint64_t g_ai_okizeme_start_ms = 0;
static volatile int g_ai_okizeme_strategy = 0;
static volatile int g_ai_okizeme_step = 0;

// 3. Anti-Shoot Special Punish & Evade
static volatile uint64_t g_p1_anti_shoot_last_ms = 0;

// 4. Post-Combo Safe Retreat & Anti-Whiff
static volatile int g_p1_retreat_after_combo = 0;
static volatile uint64_t g_p1_retreat_execute_ms = 0;
static volatile uint64_t g_p0_last_dodge_ms = 0;
static volatile uint64_t g_p0_last_backdash_ms = 0;
static volatile uint64_t g_p1_last_backdash_ms = 0;
static volatile uint64_t g_p1_last_hitreact_ms = 0;

// Player 0 (AutoFight Friendly AI) Tactical Variables - 六道狂乱 (Difficulty 3):
static volatile int g_p0_ai_special_cancel_pending = 0;
static volatile uint64_t g_p0_ai_special_cancel_deadline_ms = 0;
static volatile uint64_t g_p0_last_ai_action_ms = 0;
static volatile int g_p0_disengage_pending = 0;
static volatile int g_p0_disengage_act = 8;
static volatile uint64_t g_p0_disengage_execute_ms = 0;
static volatile int s_p0_block_hit_count = 0;
static volatile int g_p0_force_dodge_after_block = 0;
static volatile int g_p0_force_dodge_action = 8;
static volatile int g_p0_okizeme_armed = 0;
static volatile uint64_t g_p0_okizeme_start_ms = 0;
static volatile int g_p0_okizeme_strategy = 0;
static volatile int g_p0_okizeme_step = 0;
static volatile uint64_t g_p0_anti_shoot_last_ms = 0;
static volatile int g_p0_retreat_after_combo = 0;
static volatile uint64_t g_p0_retreat_execute_ms = 0;
static volatile uint64_t g_p1_last_dodge_ms = 0;
static volatile uint64_t g_p0_last_hitreact_ms = 0;

static inline int tftf_is_autofight_active(void) {
    if (!g_base) return 0;
    return ((int(*)(void*))(g_base + 0xC9CEB0))(NULL);
}
extern int tftf_quest_is_leisure(void);
extern int tftf_pvp_is_active(void);
static uint64_t propgo_now_ms(void);
static int obj_ok(void* p);
static void* g_active_hud_screen = NULL;
static volatile int s_hud_hidden = 0;
static volatile uint64_t s_last_portrait_tap_ms = 0;
static volatile uint64_t s_last_touch_frame_ms = 0;

static int is_portrait_area(float nx, float ny) {
    // Player portrait is top-left: nx ~ 0.00..0.30, ny ~ 0.65..1.00
    return (nx <= 0.30f && ny >= 0.65f);
}

static int on_portrait_press_down(void* hud_screen) {
    if (hud_screen && obj_ok(hud_screen)) g_active_hud_screen = hud_screen;
    if (s_get_mouse_pos && s_get_screen_w && s_get_screen_h) {
        float pos[3] = {0};
        PROTECT({ s_get_mouse_pos(pos); });
        int sw = s_get_screen_w();
        int sh = s_get_screen_h();
        if (sw > 0 && sh > 0) {
            float nx = pos[0] / (float)sw;
            float ny = pos[1] / (float)sh;
            if (is_portrait_area(nx, ny)) {
                uint64_t now = propgo_now_ms();
                if (s_last_touch_frame_ms > 0 && (now - s_last_touch_frame_ms) < 50) {
                    return 1; // Same touch event processed by another hook on this frame
                }
                s_last_touch_frame_ms = now;

                flog("PORTRAIT_PRESS: touch at (%.1f, %.1f) norm=(%.2f, %.2f) delta=%llu ms",
                     pos[0], pos[1], nx, ny, (unsigned long long)(now - s_last_portrait_tap_ms));
                if (s_last_portrait_tap_ms > 0 && (now - s_last_portrait_tap_ms) <= 750 && (now - s_last_portrait_tap_ms) >= 80) {
                    s_hud_hidden = !s_hud_hidden;
                    s_last_portrait_tap_ms = 0;
                    if (g_active_hud_screen && obj_ok(g_active_hud_screen)) {
                        typedef void (*fn_set_visible)(void*, int);
                        fn_set_visible set_vis = (fn_set_visible)(g_base + 0x00FEC11C);
                        set_vis(g_active_hud_screen, !s_hud_hidden);
                        flog("HUD_SCREEN_TOGGLE: Success! Double-tap toggled HUD -> visible=%d (hud=%p)", !s_hud_hidden, g_active_hud_screen);
                    } else {
                        flog("HUD_SCREEN_TOGGLE: g_active_hud_screen is NULL or invalid (%p)!", g_active_hud_screen);
                    }
                } else {
                    s_last_portrait_tap_ms = now;
                }
                return 1; // absorb tap so it doesn't trigger block
            }
        }
    }
    return 0;
}

#define COMBAT_OVERLAY_MAX_LINES 6
#define COMBAT_OVERLAY_LINE_LEN  128

typedef struct {
    char text[COMBAT_OVERLAY_LINE_LEN];
    uint64_t timestamp_ms;
    int is_active;
} CombatOverlayEntry;

static CombatOverlayEntry g_overlay_lines[COMBAT_OVERLAY_MAX_LINES];
static int g_overlay_head = 0;
static pthread_mutex_t g_overlay_lock = PTHREAD_MUTEX_INITIALIZER;

static void combat_overlay_show_hud(const char* text) {
    if (!text || !text[0] || s_hud_hidden || autotest_should_hide_hud()) return;
    if (!g_active_hud_screen) {
        flog("OVERLAY_HUD: g_active_hud_screen is NULL, text='%s'", text);
        return;
    }
    if (g_active_hud_screen && obj_ok(g_active_hud_screen) && g_base && g_strnew) {
        void* announcer = *(void**)((char*)g_active_hud_screen + 0x138);
        if (!announcer || !obj_ok(announcer)) {
            flog("OVERLAY_HUD: _announcer at +0x138 is NULL or invalid: %p (hud=%p)", announcer, g_active_hud_screen);
            return;
        }
        typedef void (*fn_announcement)(void*, void*, float, void*);
        // HudScreen.ShowAnnouncement is at 0x00FED428 (loads _announcer from +0x138 and jumps to HudAnnouncer.Show at 0x00C63AF0)
        fn_announcement show_anno = (fn_announcement)(g_base + 0x00FED428);
        void* str_obj = g_strnew(text);
        if (str_obj) {
            show_anno(g_active_hud_screen, str_obj, 2.5f, NULL);
            flog("OVERLAY_HUD: ShowAnnouncement(0x00FED428) called on hud=%p announcer=%p with '%s'",
                 g_active_hud_screen, announcer, text);
        } else {
            flog("OVERLAY_HUD: g_strnew returned NULL for '%s'", text);
        }
    } else {
        flog("OVERLAY_HUD: hud=%p obj_ok=%d base=%p strnew=%p",
             g_active_hud_screen, obj_ok(g_active_hud_screen), (void*)g_base, (void*)g_strnew);
    }
}

static void combat_overlay_push(const char *fmt, ...) {
    if (!tftf_get_combat_debug_overlay()) return;

    char buf[COMBAT_OVERLAY_LINE_LEN];
    va_list args;
    va_start(args, fmt);
    vsnprintf(buf, sizeof(buf), fmt, args);
    va_end(args);

    pthread_mutex_lock(&g_overlay_lock);
    int idx = g_overlay_head % COMBAT_OVERLAY_MAX_LINES;
    strncpy(g_overlay_lines[idx].text, buf, COMBAT_OVERLAY_LINE_LEN - 1);
    g_overlay_lines[idx].text[COMBAT_OVERLAY_LINE_LEN - 1] = '\0';
    g_overlay_lines[idx].timestamp_ms = propgo_now_ms();
    g_overlay_lines[idx].is_active = 1;
    g_overlay_head++;
    pthread_mutex_unlock(&g_overlay_lock);

    flog("[OVERLAY] %s", buf);
    // Only user-facing announcements (skills, rolls, alerts) should show on in-game HUD banner.
    // Generic buff telemetry (BUFF -> ...) must NOT overwrite HUD announcements!
    if (strncmp(buf, "BUFF ->", 7) != 0) {
        combat_overlay_show_hud(buf);
    }
}

static volatile uint64_t g_combat_sim_clock_ms = 1000;
static volatile int g_p0_power_seeded = 0;
static volatile int g_p0_current_special_index = -1;
static volatile int g_p1_current_special_index = -1;
void process_waiting_attack_events_tick(uint64_t now_ms);
void flush_waiting_attack_events_for_player(int p_idx, const char* reason);
static volatile uint64_t g_ranged_boost_end_ms[2] = {0, 0};
static volatile float g_ranged_damage_bonus[2] = {0.0f, 0.0f};
static volatile float g_ranged_speed_bonus[2] = {0.0f, 0.0f};
#define g_p0_ranged_boost_end_ms g_ranged_boost_end_ms[0]
#define g_p0_ranged_damage_bonus g_ranged_damage_bonus[0]
#define g_p0_ranged_speed_bonus g_ranged_speed_bonus[0]
#define g_p1_ranged_boost_end_ms g_ranged_boost_end_ms[1]
#define g_p1_ranged_damage_bonus g_ranged_damage_bonus[1]
#define g_p1_ranged_speed_bonus g_ranged_speed_bonus[1]
#define g_arcee_ranged_boost_end_ms g_ranged_boost_end_ms[0]
static volatile uint64_t g_enemy_power_leak_end_ms = 0;
static volatile float g_enemy_power_leak_step = 0.0022f;
static volatile uint64_t g_p0_power_lock_end_ms = 0; // P0 is power locked (cannot gain power)
static volatile float g_p0_power_lock_mana = 0.0f;
static volatile uint64_t g_p1_power_lock_end_ms = 0; // P1 is power locked (cannot gain power)
static volatile float g_p1_power_lock_mana = 0.0f;
#define g_enemy_power_lock_end_ms g_p1_power_lock_end_ms
static volatile uint64_t g_special_lock_end_ms[2] = {0, 0}; // 封印全部特殊技截止时间
static volatile uint64_t g_p0_unstoppable_end_ms = 0; // P0 unstoppable (immune to hit reaction/stun)
static volatile uint64_t g_p1_unstoppable_end_ms = 0; // P1 unstoppable (immune to hit reaction/stun)
static volatile int g_p1_buffs_nullified_this_attack = 0;
static volatile int s_current_hit_active = 0;
static volatile int s_current_hit_is_last = 0;
static volatile int s_current_hit_is_heavy = 0;
static volatile int s_current_hit_is_ranged = 0;
static volatile int s_last_hit_flags = 0;
static volatile int s_last_hit_index = 0;
static volatile int s_last_atk_level = 0;
static volatile int s_last_dmg_atk_type[2] = {0, 0};      // AttackType (1=Melee, 2=Ranged) from GetDamageType
static volatile int s_last_dmg_atk_level[2] = {0, 0};
static volatile int s_last_dmg_hit_idx[2] = {-1, -1};
static volatile uint64_t s_last_dmg_type_ms[2] = {0, 0};
static volatile uint64_t s_p0_burn_expire_ms = 0;
static volatile uint64_t s_p1_burn_expire_ms = 0;

// Prowl Melee Buff, Evade, and Good Cop state tracking (symmetric)
static volatile int g_p0_prowl_charging = 0;
static volatile uint64_t g_p0_prowl_charge_start_ms = 0;
static volatile int g_p0_prowl_charge_stacks = 0;
static volatile uint64_t g_p0_prowl_melee_buff_end_ms = 0;
static volatile int g_p0_prowl_melee_buff_stacks = 0;

static volatile int g_p1_prowl_charging = 0;
static volatile uint64_t g_p1_prowl_charge_start_ms = 0;
static volatile int g_p1_prowl_charge_stacks = 0;
static volatile uint64_t g_p1_prowl_melee_buff_end_ms = 0;
static volatile int g_p1_prowl_melee_buff_stacks = 0;

// 通用 StatModifier 指针缓存 (按 player_index + mod_id 动态缓存，取代所有角色硬编码全局变量)
#define MAX_SM_CACHE 128
typedef struct {
    int player_index;
    char mod_id[80];
    void* sm;
} SmCacheEntry;
static SmCacheEntry s_sm_cache[MAX_SM_CACHE];
static int s_sm_cache_count = 0;

static void skill_cache_store_sm(int player_index, const char* mod_id, void* sm) {
    if (!mod_id || !mod_id[0] || !sm || !obj_ok(sm)) return;
    if (player_index < 0 || player_index >= 2) return;
    for (int i = 0; i < s_sm_cache_count; i++) {
        if (s_sm_cache[i].player_index == player_index && strcmp(s_sm_cache[i].mod_id, mod_id) == 0) {
            s_sm_cache[i].sm = sm;
            return;
        }
    }
    if (s_sm_cache_count < MAX_SM_CACHE) {
        s_sm_cache[s_sm_cache_count].player_index = player_index;
        strncpy(s_sm_cache[s_sm_cache_count].mod_id, mod_id, sizeof(s_sm_cache[0].mod_id) - 1);
        s_sm_cache[s_sm_cache_count].mod_id[sizeof(s_sm_cache[0].mod_id) - 1] = '\0';
        s_sm_cache[s_sm_cache_count].sm = sm;
        s_sm_cache_count++;
    }
}

static void* skill_cache_find_sm(int player_index, const char* mod_id) {
    if (!mod_id || !mod_id[0] || player_index < 0 || player_index >= 2) return NULL;
    for (int i = 0; i < s_sm_cache_count; i++) {
        if (s_sm_cache[i].player_index == player_index && strcmp(s_sm_cache[i].mod_id, mod_id) == 0) {
            return obj_ok(s_sm_cache[i].sm) ? s_sm_cache[i].sm : NULL;
        }
    }
    return NULL;
}

int skill_is_burning(int player_index) {
    if (player_index < 0 || player_index >= 2) return 0;
    uint64_t now_ms = propgo_now_ms();
    uint64_t exp = (player_index == 0) ? s_p0_burn_expire_ms : s_p1_burn_expire_ms;
    if (now_ms < exp) return 1;
    return skill_has_buff(player_index, "burn");
}

// BuffsController.ApplyBuff(BuffsController this, BuffsController applicant, StatModifier statModifier, bool updateAttributes, bool useOverrideDuration, float overrideDuration, void* method) @ RVA 0x00EEFB44
typedef void* (*fn_apply_statmod_buff)(void* this_bc, void* applicant_bc, void* statModifier, int32_t updateAttributes, int32_t useOverrideDuration, float overrideDuration, void* method);

static inline int prowl_is_charging(int is_p0) {
    return is_p0 ? g_p0_prowl_charging : g_p1_prowl_charging;
}

#define COMBAT_ASSERT(cond, tag, fmt, ...) \
    do { \
        if (!(cond)) { \
            flog("[COMBAT_RULE_VIOLATION][%s] ASSERT FAILED: " fmt, tag, ##__VA_ARGS__); \
        } \
    } while(0)


static void* g_sp3_xf[4];
static uint64_t g_sp3_xf_since_ms = 0;
static uint64_t propgo_now_ms(void);

static int sp3_xf_any(void) {
    for (int i = 0; i < 4; i++) if (g_sp3_xf[i]) return 1;
    return 0;
}
static int sp3_xf_has(void* pc) {
    if (!pc) return 0;
    for (int i = 0; i < 4; i++) if (g_sp3_xf[i] == pc) return 1;
    return 0;
}
static void sp3_xf_add(void* pc) {
    if (!pc) return;
    if (sp3_xf_has(pc)) return;
    for (int i = 0; i < 4; i++) if (!g_sp3_xf[i]) {
        g_sp3_xf[i] = pc;
        g_sp3_xf_since_ms = propgo_now_ms();
        return;
    }
}
static void sp3_xf_remove(void* pc) {
    if (!pc) return;
    for (int i = 0; i < 4; i++) if (g_sp3_xf[i] == pc) g_sp3_xf[i] = NULL;
    if (!sp3_xf_any()) {
        g_sp3_xf_since_ms = 0;
    }
}
static void sp3_xf_clear(void) {
    for (int i = 0; i < 4; i++) g_sp3_xf[i] = NULL;
    g_sp3_xf_since_ms = 0;
}
// Set while inside any quest parser (slots 59-64 bracket them, jp=99). Keys read inside
// are prefixed "QS " so the quest-list/details field keys can be grepped out.
static volatile int g_inqs = 0;
// The one SafeAction<object> wrapper observed entering through the broken roster-drag delegate.
// It is learned at runtime from its definitive null MethodInfo argument in hook_77.
static void* g_fixwrapmi_bad_this = NULL;
// Per-thread dynamic extent of UIScrollView.Drag. OnDragNotification.Invoke is legitimate in
// other contexts, but the shipped client mis-wires its no-arg drag notification to roster clicks.
static __thread int g_uiscrollview_drag_depth = 0;
// Runtime input fallback, not a data substitute: populated only after RelicCard.Init
// has received a BaseNodeController and a tile with an actual building.
static void* g_base_tap_card = NULL;
static void* g_base_tap_go = NULL;
static volatile int g_base_tap_dispatching = 0;
// LoadBuildingObject receives the authored model id before its failed standalone-asset
// request falls back to DefaultRelic.  SpawnBuilding then receives DefaultRelic, so retain
// the authored ids in call order and use them to pair those fallback anchors with the
// PrefabLibrary children that actually contain the real meshes.
#define BLDG_FIFO_CAP 16
static char g_bldg_fifo[BLDG_FIFO_CAP][96];
static int g_bldg_fifo_head = 0, g_bldg_fifo_count = 0;
#define BLDG_TRACK_CAP 24
static void* g_bldg_tracked[BLDG_TRACK_CAP];
static int g_bldg_tracked_count = 0;
#define BLDG_FORCED_CAP 64
static void* g_bldg_forced[BLDG_FORCED_CAP];
static int g_bldg_forced_count = 0;
#define TS_HIDDEN_CAP (BLDG_TRACK_CAP + BLDG_FORCED_CAP)
static void* g_ts_hidden[TS_HIDDEN_CAP];
static int g_ts_hidden_count = 0;
static int g_ts_screen_active = 0;
static int read_str(void* s, char* buf, int cap);
static int obj_ok(void* p);
static void tshide_hide(int diagnostics);
static void tshide_restore(const char* tag);
static void bldg_track(void* go){
    if (!obj_ok(go)) return;
    for (int i=0;i<g_bldg_tracked_count;i++) if (g_bldg_tracked[i] == go) return;
    if (g_bldg_tracked_count < BLDG_TRACK_CAP) g_bldg_tracked[g_bldg_tracked_count++] = go;
}
static void bldg_force_track(void* go){
    if (!obj_ok(go)) return;
    for (int i=0;i<g_bldg_forced_count;i++) if (g_bldg_forced[i] == go) return;
    if (g_bldg_forced_count < BLDG_FORCED_CAP) g_bldg_forced[g_bldg_forced_count++] = go;
}
static void bldg_fifo_push(const char* name){
    int slot;
    if (!name || strncmp(name, "z_bldg_", 7) != 0) return;
    if (g_bldg_fifo_count == BLDG_FIFO_CAP) {
        g_bldg_fifo_head = (g_bldg_fifo_head + 1) % BLDG_FIFO_CAP;
        g_bldg_fifo_count--;
    }
    slot = (g_bldg_fifo_head + g_bldg_fifo_count) % BLDG_FIFO_CAP;
    snprintf(g_bldg_fifo[slot], sizeof g_bldg_fifo[slot], "%s", name);
    g_bldg_fifo_count++;
}
static int bldg_fifo_pop(char* out, int cap){
    if (!out || cap < 1 || g_bldg_fifo_count < 1) return 0;
    snprintf(out, (size_t)cap, "%s", g_bldg_fifo[g_bldg_fifo_head]);
    g_bldg_fifo_head = (g_bldg_fifo_head + 1) % BLDG_FIFO_CAP;
    g_bldg_fifo_count--;
    return 1;
}
static void log_key(const char* tag, void* s) {
    if (!g_f) return;
    uintptr_t p = (uintptr_t)s;
    if (p < 0x100000 || (p & 7)) return;     // not a plausible 8-aligned heap object (avoids tagged/boxed values like 0x1)
    int32_t len = *(int32_t*)((char*)s + 0x10);
    if (len < 0 || len > 300) return;
    uint16_t* ch = (uint16_t*)((char*)s + 0x14);
    char buf[320]; int i;
    for (i = 0; i < len; i++) buf[i] = (ch[i] < 128) ? (char)ch[i] : '?';
    buf[len] = 0;
    // direct file write (fast path, no logcat per-key)
    if (g_inhb) fputs("HB ", g_f);
    if (g_inqs) fputs("QS ", g_f);
    fputs(tag, g_f); fputc(' ', g_f); fputs(buf, g_f); fputc('\n', g_f);
    static int n = 0; if ((++n & 63) == 0) fflush(g_f);   // flush every 64 keys (survive crash)
}
static void flush_keys(void){ if(g_f) fflush(g_f); }

// one thunk per slot. jp=0: key=arg0 (Il2CppString). jp=1: arg0=JSONPath*, key=*(arg0+8).
// jp=2: a ctor marker, just emit the tag (brackets the field reads that follow).
#define MKHOOK(i) \
  void* hook_##i(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){ \
    PROTECT( \
    if (H[i].jp == 2) flog("%s", H[i].tag); \
    else if (H[i].jp == 3) { char b[64]; void* r=a2; int n=0; \
      if((uintptr_t)r>=0x100000 && !((uintptr_t)r&7)){int32_t l=*(int32_t*)((char*)r+0x10); uint16_t*c=(uint16_t*)((char*)r+0x14); if(l>=0&&l<60){for(;n<l;n++)b[n]=(char)c[n];}} b[n]=0; \
      flog("%s show=%ld reason=%s", H[i].tag, (long)a1, b); } \
    else if (H[i].jp == 4) { char nm[40]; nm[0]=0; uintptr_t s=(uintptr_t)a0; uintptr_t cls=0; \
      if(s>=0x100000 && !(s&7)){ cls=*(uintptr_t*)s; if(cls>=0x100000 && !(cls&7)){ char* p=*(char**)(cls+0x10); \
        if((uintptr_t)p>=0x100000){ int k=0; for(;k<38;k++){ char ch=p[k]; if(ch<=0||ch>=127){break;} nm[k]=ch; } nm[k]=0; } } } \
      flog("%s cls=%lx %s = %ld", H[i].tag, cls, nm, (long)a1); } \
    else if (H[i].jp == 7) log_key(H[i].tag, a1); \
    else { void* k = H[i].jp ? (a0 ? *(void**)((char*)a0 + 8) : 0) : a0; log_key(H[i].tag, k); } \
    ); \
    return H[i].orig(a0,a1,a2,a3,a4,a5,a6,a7); }
MKHOOK(0) MKHOOK(1) MKHOOK(2) MKHOOK(3) MKHOOK(4) MKHOOK(5) MKHOOK(6) MKHOOK(7)
MKHOOK(9) MKHOOK(10) MKHOOK(11) MKHOOK(12) MKHOOK(14) MKHOOK(15) MKHOOK(16)
static volatile int g_in_fight_load = 0;
int tftf_is_in_fight_load(void) {
    return g_in_fight_load;
}

static void* g_saved_raidstart_str = NULL;
static void* g_wm_instance = NULL;

void* hook_17(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    char b[64]; void* r = a2; int n = 0;
    PROTECT({
        g_wm_instance = a0;
        if ((uintptr_t)r >= 0x100000 && !((uintptr_t)r & 7)) {
            int32_t l = *(int32_t*)((char*)r + 0x10);
            uint16_t* c = (uint16_t*)((char*)r + 0x14);
            if (l >= 0 && l < 60) {
                for (; n < l; n++) b[n] = (char)c[n];
            }
        }
        b[n] = 0;
        flog("LOADSCR show=%ld reason=%s", (long)a1, b);
        if (a1) {
            if (strstr(b, "Fight") != NULL || strstr(b, "PVPLOAD") != NULL) {
                g_in_fight_load = 1;
            }
            if (strcmp(b, "RaidStart") == 0) {
                g_saved_raidstart_str = a2;
            }
        } else {
            g_in_fight_load = 0;
            if (strcmp(b, "RaidStart") == 0) {
                g_saved_raidstart_str = NULL;
            }
        }
    });

    void* ret = H[17].orig(a0, a1, a2, a3, a4, a5, a6, a7);

    PROTECT({
        if (!a1 && strcmp(b, "raidflow") == 0 && g_saved_raidstart_str) {
            flog("LOADSCR: auto-dismissing leaked 'RaidStart' (bypassed TeamSelect in raid more)");
            void* saved = g_saved_raidstart_str;
            g_saved_raidstart_str = NULL;
            H[17].orig(a0, (void*)0, saved, a3, a4, a5, a6, a7);
        }
    });

    return ret;
}
MKHOOK(19) MKHOOK(20)
static void* g_active_homeflow = NULL;
void* hook_18(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    flog(">>HomeFlow.Enter this=%p", a0);
    g_active_homeflow = a0;
    if (tftf_get_enable_custom_music()) {
        LOG("[Jukebox] HomeFlow.Enter (hook_18) -> main");
        native_play_music_category("main");
    }
    return H[18].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
MKHOOK(25) MKHOOK(26) MKHOOK(27) MKHOOK(29) MKHOOK(30)
// ---- roster faction badge ---------------------------------------------------
// The BOTS tile's faction badge is NOT a sprite: it is a PRIVATE-USE glyph of the
// UI font, drawn by putting ONE character into the RatingWidget's faction label
// (U+E134 Autobot, U+E135 Decepticon, U+E160 Maximal, U+E161 Predacon).
//
// The previous version asked the client's own lookup (0xC2197C) for that glyph,
// feeding it an int from HeroData.get_Faction (0xE8D8A0). Neither symbol is named
// anywhere in this file and re_notes/dump.cs is not in the tree, so both contracts
// are unverified; and the lookup returns NULL for a key it does not recognise,
// after which `if (icon_str)` skips the write entirely -> the badge stays blank
// with no error at all. So the mapping is done HERE ("if/switch -> PUA char"),
// from the faction string this project authors itself
// (Server/gamedata.py ROSTER -> blueprint `a` / AttributeBaseType @0x70).
static int faction_icon_code(const char* faction, const char* bid) {
    if (!faction || !*faction) return 0;
    if (bid && strstr(bid, "sharkticon")) return 0xE99E; // Sharkticon exclusive icon
    int is_movie = (bid && (strstr(bid, "_cin_") || strstr(bid, "_mv_")));
    if (!strcmp(faction, "autobot"))    return is_movie ? 0xE134 : 0xE132;  // Movie Autobot (0xE134) vs G1 Autobot (0xE132)
    if (!strcmp(faction, "decepticon")) return is_movie ? 0xE135 : 0xE133;  // Movie Decepticon (0xE135) vs G1 Decepticon (0xE133)
    if (!strcmp(faction, "maximal"))    return 0xE160;  // Maximal
    if (!strcmp(faction, "predacon"))   return 0xE161;  // Predacon
    if (!strcmp(faction, "mercenary"))  return 0xE99F;  // Mercenary
    return 0;
}
// UTF-8 bytes of that one glyph (il2cpp_string_new takes a UTF-8 C string).
static const char* faction_icon_glyph(const char* faction, const char* bid) {
    switch (faction_icon_code(faction, bid)) {
        case 0xE132: return "\uE132";   // EE 84 B2 (G1 Autobot)
        case 0xE133: return "\uE133";   // EE 84 B3 (G1 Decepticon)
        case 0xE134: return "\uE134";   // EE 84 B4 (Movie Autobot)
        case 0xE135: return "\uE135";   // EE 84 B5 (Movie Decepticon)
        case 0xE160: return "\uE160";   // EE 85 A0 (Maximal)
        case 0xE161: return "\uE161";   // EE 85 A1 (Predacon)
        case 0xE99E: return "\uE99E";   // EE A6 9E (Sharkticon)
        case 0xE99F: return "\uE99F";   // EE A6 9F (Mercenary)
    }
    return NULL;
}
// Resolve the hero's authored faction string. Primary source is the blueprint's
// AttributeBaseType (@0x70 == the login-data `a` key, authored from ROSTER);
// HeroData.get_Faction (@0xE8D8A0) is kept only as a fallback so that a field move
// on either side cannot silently blank the badge again.
static const char* hero_faction_str(void* hero_data) {
    static char buf[24];
    buf[0] = 0;
    if (!obj_ok(hero_data)) return NULL;
    char hd_cname[64];
    if (!il2cpp_object_class(hero_data, hd_cname, sizeof(hd_cname)) || strstr(hd_cname, "HeroData") == NULL) return NULL;

    void* bp = *(void**)((char*)hero_data + 0x48);
    if (obj_ok(bp)) {
        void* a = *(void**)((char*)bp + 0x70);
        if (read_str(a, buf, sizeof buf) && buf[0]) return buf;
    }
    void* f = ((void*(*)(void*,void*))(g_base + 0xE8D8A0))(hero_data, NULL);
    if (read_str(f, buf, sizeof buf) && buf[0]) return buf;
    return NULL;
}

static void* g_matrix_war_rodimus_hero = NULL;

static void apply_hero_portrait_deco_internal(void* hp) {
    if (!hp || !obj_ok(hp)) return;
    char hp_cname[64];
    if (!il2cpp_object_class(hp, hp_cname, sizeof(hp_cname))) return;
    if (strstr(hp_cname, "Overlay") != NULL) return;
    if (!strstr(hp_cname, "HeroPortrait")) return;

    void (*ngui_set_active)(void*, int, void*) = (void(*)(void*, int, void*))(g_base + 0xDE0D18);
    void (*set_sprite_name)(void*, void*, void*) = (void(*)(void*, void*, void*))(g_base + 0x1E61320);

    // 1. Inspect hero_data (+0xE0)
    void* hero_data = *(void**)((char*)hp + 0xE0);
    if (!hero_data || !obj_ok(hero_data)) return;

    char hd_cname[64];
    if (!il2cpp_object_class(hero_data, hd_cname, sizeof(hd_cname)) || strstr(hd_cname, "HeroData") == NULL) return;

    void* bp = *(void**)((char*)hero_data + 0x48);
    if (!bp || !obj_ok(bp)) {
        void* hb = *(void**)((char*)hero_data + 0x40);
        if (hb && obj_ok(hb)) {
            void* bid = *(void**)((char*)hb + 0x10);
            if (bid && obj_ok(bid)) {
                bp = ((void*(*)(void*, void*))(g_base + 0xC1B364))(bid, NULL);
                if (bp && obj_ok(bp)) *(void**)((char*)hero_data + 0x48) = bp;
            }
        }
    }

    if (tftf_is_matrix_war_active()) {
        char bid_check[80]; bid_check[0] = 0;
        if (bp && obj_ok(bp)) {
            void* bps = *(void**)((char*)bp + 0x10);
            if (obj_ok(bps)) read_str(bps, bid_check, sizeof(bid_check));
        }
        if (strstr(bid_check, "rodimus") == NULL) {
            ngui_set_active(hp, 0, NULL);
            return;
        }
    }

    // Ensure mUserOwned and mValid are set so internal getters treat it as valid/owned
    *(uint8_t*)((char*)hero_data + 0x68) = 1; // mValid
    *(uint8_t*)((char*)hero_data + 0x80) = 1; // mUserOwned

    // Ensure isRendering is 1
    *(uint8_t*)((char*)hp + 0xFA) = 1;

    // 2. Resolve rarity from blueprint (+0x48)
    int rarity = 5;
    if (bp && obj_ok(bp)) {
        int r = *(int*)((char*)bp + 0x64);
        if (r >= 1 && r <= 5) rarity = r;
    }

    // 3. Set rarity frame (HeroPortrait.SetRarityFrame @ 0xE91768)
    void* frame_sprite = *(void**)((char*)hp + 0x240);
    if (frame_sprite && obj_ok(frame_sprite)) {
        void* prefix = *(void**)((char*)hp + 0x20);
        if (prefix && obj_ok(prefix)) {
            ((void(*)(void*, int, void*))(g_base + 0xE91768))(hp, rarity, NULL);
        }
        ngui_set_active(frame_sprite, 1, NULL);
    }

    // 4. Restore alive / KO state (_isKnockedOut at +0x101: 1 = alive, 0 = KO)
    float h_ratio = 1.0f;
    if (!tftf_quest_is_leisure() && !tftf_pvp_is_active()) {
        char h_bid[80]; h_bid[0] = 0;
        if (bp && obj_ok(bp)) {
            void* bps = *(void**)((char*)bp + 0x10);
            if (obj_ok(bps)) read_str(bps, h_bid, sizeof(h_bid));
        }
        if (h_bid[0]) {
            h_ratio = tftf_quest_get_hero_hp_ratio_by_bid(h_bid);
        }
    }

    void* ko_tab = *(void**)((char*)hp + 0x220); // _knockedOutTab
    if (h_ratio <= 0.001f) {
        *(uint8_t*)((char*)hp + 0x112) = 1; // _isClickDisabled = 1
        *(uint8_t*)((char*)hp + 0x113) = 1; // _isDragDisabled = 1
        *(uint8_t*)((char*)hp + 0x101) = 1; // _isKnockedOut = true (1 = knocked out)
        *(float*)((char*)hp + 0x104) = 0.0f; // _healthPercentage
        if (ko_tab && obj_ok(ko_tab)) ngui_set_active(ko_tab, 1, NULL);
    } else {
        *(uint8_t*)((char*)hp + 0x112) = 0; // _isClickDisabled = 0 (CLICKABLE!)
        *(uint8_t*)((char*)hp + 0x113) = 0; // _isDragDisabled = 0 (DRAGGABLE!)
        *(uint8_t*)((char*)hp + 0x101) = 0; // _isKnockedOut = false (0 = alive)
        *(float*)((char*)hp + 0x104) = h_ratio; // _healthPercentage
        if (ko_tab && obj_ok(ko_tab)) ngui_set_active(ko_tab, 0, NULL);
    }

    // 5. Iterate child overlays (_existingOverlays at +0x1D8) and configure stars & badge
    void* widgets_list = *(void**)((char*)hp + 0x1D8);
    if (widgets_list && obj_ok(widgets_list)) {
        int count = *(int*)((char*)widgets_list + 0x18);
        void* items = *(void**)((char*)widgets_list + 0x10);
        if (items && count > 0 && count < 32) {
            for (int i = 0; i < count; i++) {
                void* w = *(void**)((char*)items + 0x20 + i * 8);
                if (!w || !obj_ok(w)) continue;

                char cname[64];
                if (!il2cpp_object_class(w, cname, sizeof(cname))) continue;

                // Never activate KO widget if hero is alive!
                if (strstr(cname, "KOWidget") != NULL || strstr(cname, "KnockedOut") != NULL) {
                    ngui_set_active(w, (h_ratio <= 0.001f) ? 1 : 0, NULL);
                    continue;
                }
                ngui_set_active(w, 1, NULL);

                // If RarityWidget, explicitly activate and configure star UISprites!
                if (strstr(cname, "RarityWidget")) {
                    void* star_str = g_strnew ? g_strnew("Star_white") : NULL;
                    for (int arr_idx = 0; arr_idx < 2; arr_idx++) {
                        void* stars_arr = *(void**)((char*)w + 0x20 + arr_idx * 8);
                        if (stars_arr && obj_ok(stars_arr)) {
                            int n_stars = *(int*)((char*)stars_arr + 0x18);
                            if (n_stars > 0 && n_stars <= 10) {
                                for (int s = 0; s < n_stars; s++) {
                                    void* star_sp = *(void**)((char*)stars_arr + 0x20 + s * 8);
                                    if (star_sp && obj_ok(star_sp)) {
                                        ngui_set_active(star_sp, (s < rarity) ? 1 : 0, NULL);
                                        if (s < rarity && star_str) {
                                            set_sprite_name(star_sp, star_str, NULL);
                                        }
                                    }
                                }
                            }
                        }
                    }
                    // Reposition aligners (+0x40, +0x48)
                    void* aligner1 = *(void**)((char*)w + 0x40);
                    if (aligner1 && obj_ok(aligner1)) {
                        ngui_set_active(aligner1, 1, NULL);
                        ((void(*)(void*, void*))(g_base + 0x1517F60))(aligner1, NULL);
                    }
                    void* aligner2 = *(void**)((char*)w + 0x48);
                    if (aligner2 && obj_ok(aligner2)) {
                        ngui_set_active(aligner2, 1, NULL);
                        ((void(*)(void*, void*))(g_base + 0x1517F60))(aligner2, NULL);
                    }
                }

                // If RatingWidget, activate FactionLabel (+0x30) and paint the faction glyph
                if (strstr(cname, "RatingWidget")) {
                    void* flabel = *(void**)((char*)w + 0x30);
                    if (flabel && obj_ok(flabel)) {
                        ngui_set_active(flabel, 1, NULL);
                        char bid[80]; bid[0] = 0;
                        void* cur_bp = *(void**)((char*)hero_data + 0x48);
                        if (!cur_bp || !obj_ok(cur_bp)) cur_bp = bp;
                        if (cur_bp && obj_ok(cur_bp)) {
                            void* bps = *(void**)((char*)cur_bp + 0x10);
                            if (obj_ok(bps)) read_str(bps, bid, sizeof bid);
                        }
                        const char* faction = hero_faction_str(hero_data);
                        const char* glyph = faction_icon_glyph(faction, bid);
                        if (glyph && g_strnew) {
                            void* icon_str = g_strnew(glyph);
                            if (icon_str) {
                                ((void(*)(void*, void*, void*))(g_base + 0xDE127C))(flabel, icon_str, NULL);
                                flog("RATEWGT %s faction='%s' glyph=U+%04X label=%p written",
                                     bid[0] ? bid : "?", faction ? faction : "<null>",
                                     (unsigned)faction_icon_code(faction, bid), flabel);
                            }
                        }
                    }
                    void* r_align = *(void**)((char*)w + 0x38);
                    if (r_align && obj_ok(r_align)) {
                        ngui_set_active(r_align, 1, NULL);
                        ((void(*)(void*, void*))(g_base + 0xDDE398))(r_align, NULL);
                    }
                }
            }
        }
    }
}

static void apply_hero_portrait_deco(void* hp) {
    if (g_in_fight_load) return;
    static int s_apply_deco_depth = 0;
    if (s_apply_deco_depth > 0) return;
    s_apply_deco_depth = 1;
    PROTECT({
        apply_hero_portrait_deco_internal(hp);
    });
    s_apply_deco_depth = 0;
}

void* hook_33(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    if (!a0 || !obj_ok(a0)) return NULL;

    char cname[64];
    if (!il2cpp_object_class(a0, cname, sizeof(cname)) || strcmp(cname, "HeroPortrait") != 0) {
        return H[33].orig ? H[33].orig(a0,a1,a2,a3,a4,a5,a6,a7) : NULL;
    }

    // Check hero_data (+0xE0)
    void* hero_data = *(void**)((char*)a0 + 0xE0);
    if (!hero_data || !obj_ok(hero_data)) {
        // Empty/unassigned cell: do NOT call orig, as HeroPortrait.RefreshFromData
        // will attempt to dereference _portraitTexture (+0x260) and throw NullReferenceException!
        return NULL;
    }

    // Ensure blueprint (+0x48) is resolved before orig, because RefreshFromData
    // unconditionally dereferences hero_data->blueprint (+0x48) at 0xe8e290 and throws NRE if NULL!
    void* bp = *(void**)((char*)hero_data + 0x48);
    if (!bp || !obj_ok(bp)) {
        void* bid = *(void**)((char*)hero_data + 0x10);
        if (bid && obj_ok(bid)) {
            bp = ((void*(*)(void*, void*))(g_base + 0xC1B364))(bid, NULL);
            if (bp) *(void**)((char*)hero_data + 0x48) = bp;
        }
    }

    // In Matrix War, ensure non-Rodimus cards are hidden and do not crash
    if (tftf_is_matrix_war_active()) {
        char bid[80]; bid[0] = 0;
        void* s10 = *(void**)((char*)hero_data + 0x10);
        if (obj_ok(s10)) read_str(s10, bid, sizeof(bid));
        if (!bid[0] || strstr(bid, "rodimus") == NULL) {
            if (bp && obj_ok(bp)) {
                void* bps = *(void**)((char*)bp + 0x10);
                if (obj_ok(bps)) read_str(bps, bid, sizeof(bid));
            }
        }
        if (strstr(bid, "rodimus") == NULL) {
            void* (*comp_get_go)(void*, void*) = (void*(*)(void*, void*))(g_base + 0x1B4BD28);
            void (*go_set_active)(void*, int, void*) = (void(*)(void*, int, void*))(g_base + 0x1B50CA8);
            void* go = comp_get_go(a0, NULL);
            if (go && obj_ok(go)) go_set_active(go, 0, NULL);
            return NULL;
        }
    }

    void* r = H[33].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    apply_hero_portrait_deco(a0);
    return r;
}

void* hook_35(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[35].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    apply_hero_portrait_deco(a0);
    return r;
}

// marker slots (jp=2): log tag once per call
MKHOOK(34) MKHOOK(39) MKHOOK(40) MKHOOK(41)
MKHOOK(47) MKHOOK(48) MKHOOK(49) MKHOOK(51)
// slots 53/54/55: BCGHeroBase ctor field readers (jp=1 key logging, HB-prefixed via g_inhb)
MKHOOK(54) MKHOOK(55)
MKHOOK(91)
// LOADBLDG (slot 92): log the requested model as before, then queue authored building ids
// so the later DefaultRelic SpawnBuilding fallbacks can be paired FIFO with their real prefab.
void* hook_92(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT({
        char name[96];
        if (read_str(a1, name, sizeof name)) {
            flog("LOADBLDG %s", name);
            bldg_fifo_push(name);
        } else {
            flog("LOADBLDG <null>");
        }
    });
    return H[92].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
// Read the combat game-clock singleton (same chain OnReceive/OnRelease/HasAction/SetAction use):
//   [g_base+0x2c1a928] -> [.] -> [.+0xb8] -> [.] -> float @0x18
static float game_clock(void){
    if(!g_base) return -1.f;
    uintptr_t p = g_base + 0x2c1a928;
    p = *(uintptr_t*)p; if(p<0x100000||(p&7)) return -1.f;
    p = *(uintptr_t*)p; if(p<0x100000||(p&7)) return -1.f;
    p = *(uintptr_t*)(p+0xb8); if(p<0x100000||(p&7)) return -1.f;
    p = *(uintptr_t*)p; if(p<0x100000||(p&7)) return -1.f;
    return *(float*)(p+0x18);
}
#define SETACT_FALLBACK_WINDOW 0.2f  // Mirrors bcg-combat maxQueuedActionTime in Server/gamedata.lbl; keep in step.
// slot 58 FIX: PlayerInput.QueuedAction.SetAction(this=QueuedAction, action) @0xD35130.
// Before maxQueuedActionTime was authored, a tap fully registered offline
// (OnReleaseAttackInput -> SetAction(Attack) ran), but SetAction stored TimeStamp = now + 0:
// the buffered-input window resolved to 0 because its config had not loaded. HasAction()
// (@0xD351F8) returns TimeStamp > now, so TimeStamp == now was NEVER true ->
// PlayerInput.Simulate (@0x1180F88) never consumed the queued action -> ExecuteAction never
// ran -> the queued light attack never landed and the FTE "LIGHT ATTACK / TAP RIGHT" counter
// stayed 0/4 (blocking the whole intro fight tutorial).
// The root cause is now fixed in server data: bcg-combat authors maxQueuedActionTime = 0.2.
// This hook remains only as a safety net if that config has not arrived when combat starts.
// After the original SetAction, retain its usable TimeStamp window unchanged; only a missing
// window is replaced with the matching 0.2s fallback. Simulate then executes the action once
// and ExecuteAction's ClearAction (@0xD35264) resets Action=0/TimeStamp=-1, so it cannot
// re-trigger. This applies to every queued action (attack/block/dash/special, both fighters),
// which is the intended input-buffer semantics.
void* hook_58(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[58].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT({
        uintptr_t q=(uintptr_t)a0;
        float clk=game_clock();
        if(q>=0x100000 && !(q&7) && clk>=0){
            float ts=*(float*)(q+0x14);
            static int diagnostics=0;
            if(ts-clk>0.01f){
                if(diagnostics<4){ diagnostics++; flog("SETACTFIX config window=%.3f (kept)",ts-clk); }
            }else{
                *(float*)(q+0x14)=clk+SETACT_FALLBACK_WINDOW;
                if(diagnostics<4){ diagnostics++; flog("SETACTFIX no config window, fallback=%.3f",(float)SETACT_FALLBACK_WINDOW); }
            }
        }
    });
    return r;
}
// ---- texture-load diagnostics (slots 44,46,48,49,50) ----
// helper: read an Il2CppString at ptr into buf (returns 1 if a plausible string)
static int read_str(void* s, char* buf, int cap){
    buf[0]=0; uintptr_t p=(uintptr_t)s; if(p<0x100000 || (p&7)) return 0;
    int32_t len=*(int32_t*)(p+0x10); if(len<0||len>cap-1) return 0;
    uint16_t* ch=(uint16_t*)(p+0x14); int i; for(i=0;i<len;i++) buf[i]=(ch[i]<128)?(char)ch[i]:'?'; buf[len]=0; return 1;
}
static int read_str_utf8(void* s, char* buf, int cap) {
    if (!buf || cap <= 0) return 0;
    buf[0] = 0;
    uintptr_t p = (uintptr_t)s;
    if (p < 0x100000 || (p & 7)) return 0;
    int32_t len = *(int32_t*)(p + 0x10);
    if (len < 0 || len > 2048) return 0;
    uint16_t* ch = (uint16_t*)(p + 0x14);
    int out = 0;
    for (int i = 0; i < len && out < cap - 4; i++) {
        uint32_t c = ch[i];
        if (c < 0x80) {
            buf[out++] = (char)c;
        } else if (c < 0x800) {
            buf[out++] = (char)(0xC0 | (c >> 6));
            buf[out++] = (char)(0x80 | (c & 0x3F));
        } else {
            buf[out++] = (char)(0xE0 | (c >> 12));
            buf[out++] = (char)(0x80 | ((c >> 6) & 0x3F));
            buf[out++] = (char)(0x80 | (c & 0x3F));
        }
    }
    buf[out] = 0;
    return 1;
}
// slot 8: EB.Fast.Dot.Single(JSONPath name, JSONPath altPath, object data, float def, MethodInfo* method)
typedef float (*fn_fast_dot_single_alt)(void*, void*, void*, float, void*);
float hook_8(void* a0, void* a1, void* a2, float def, void* a4) {
    float def_val = def;
    PROTECT({
        void* k = H[8].jp ? (a0 ? *(void**)((char*)a0 + 8) : 0) : a0;
        log_key(H[8].tag, k);
    });
    fn_fast_dot_single_alt orig = (fn_fast_dot_single_alt)H[8].orig;
    volatile float r = orig(a0, a1, a2, def_val, a4);
    PROTECT({
        void* k = H[8].jp ? (a0 ? *(void**)((char*)a0 + 8) : 0) : a0;
        if (k && obj_ok(k)) {
            char key_str[32];
            if (read_str(k, key_str, sizeof key_str) && strcmp(key_str, "hp") == 0) {
                if (r <= 0.0f) {
                    flog("HOOK_8: auto-reviving 'hp' from %f to 1.0f", r);
                    r = 1.0f;
                }
            }
        }
    });
    return r;
}
// slot 53: EB.Fast.Dot.Single(JSONPath name, object data, float def, MethodInfo* method)
typedef float (*fn_fast_dot_single)(void*, void*, float, void*);
float hook_53(void* a0, void* a1, float def, void* a3) {
    float def_val = def;
    PROTECT({
        void* k = H[53].jp ? (a0 ? *(void**)((char*)a0 + 8) : 0) : a0;
        log_key(H[53].tag, k);
    });
    fn_fast_dot_single orig = (fn_fast_dot_single)H[53].orig;
    volatile float r = orig(a0, a1, def_val, a3);
    PROTECT({
        void* k = H[53].jp ? (a0 ? *(void**)((char*)a0 + 8) : 0) : a0;
        if (k && obj_ok(k)) {
            char key_str[32];
            if (read_str(k, key_str, sizeof key_str) && strcmp(key_str, "hp") == 0) {
                if (r <= 0.0f) {
                    flog("HOOK_53: auto-reviving 'hp' from %f to 1.0f", r);
                    r = 1.0f;
                }
            }
        }
    });
    return r;
}

// slot 44 TEXPATH: HeroPortrait.LoadTexture(this=a0, path=a1) ; slot 50 SETPATH: set_baseTexturePath(this=a0,value=a1)
// both: jp=30 -> log the a1 string.
void* hook_44(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT( char b[300]; if(read_str(a1,b,sizeof b)) flog("TEXPATH %s", b); else flog("TEXPATH <null/empty>"); );
    return H[44].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
void* hook_50(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT({
        char b[300] = {0};
        if (read_str(a1, b, sizeof b)) {
            flog("SETPATH %s", b);
        } else {
            flog("SETPATH <null/empty>");
        }
    });
    return H[50].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
// slot 46 TEXDONE: HeroPortrait.OnHeroTextureLoaded(this=a0) -> the load-complete gate.
// _portraitTexture@0x260 -> UITextureRef._baseTexturePath@0x290 (string) ; _heroTextureLoaded@0x140.
void* hook_46(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT( uintptr_t hp=(uintptr_t)a0; int before=-1; char b[300]; b[0]=0;
        if(hp>=0x100000 && !(hp&7)){ before=*(unsigned char*)(hp+0x140);
            uintptr_t tex=*(uintptr_t*)(hp+0x260);
            if(tex>=0x100000 && !(tex&7)){ void* pth=*(void**)(tex+0x290); if(!read_str(pth,b,sizeof b)) strcpy(b,"<empty>"); } }
        flog("TEXDONE fired loadedWas=%d basePath=%s", before, b); );
    void* r = H[46].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT( uintptr_t hp=(uintptr_t)a0; int after=-1; if(hp>=0x100000 && !(hp&7)) after=*(unsigned char*)(hp+0x140);
        flog("TEXDONE loadedNow=%d", after); );
    apply_hero_portrait_deco(a0);
    return r;
}
// slot 52 FDS2: EB.Fast.Dot.String(name=a0, altPath=a1, data=a2, def=a3). Log both JSONPath keys
// (_SinglePath at [jsonpath+8]). Only log when data resolves to a blueprint-ish read; log a sample.
static int g_fds2=0;
void* hook_52(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT( if((g_fds2++ % 1)==0){ char k1[80]; char k2[80];
        void* p1=(a0?*(void**)((char*)a0+8):0); void* p2=(a1?*(void**)((char*)a1+8):0);
        if(!read_str(p1,k1,sizeof k1)) strcpy(k1,"?"); if(!read_str(p2,k2,sizeof k2)) strcpy(k2,"?");
        flog("%sFDS2 name='%s' alt='%s'", g_inqs?"QS ":"", k1, k2); } );
    return H[52].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
// slots 59-64 (jp=99): quest-parser brackets. Increment/decrement g_inqs (they nest:
// QuestDB.AddQuestSummarys calls QuestSet.AddQuestSummarys) and emit begin/end markers so
// the "QS <tag> <key>" reads in between reveal the exact quest JSON field keys.
#define MKQS(i) \
  void* hook_##i(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){ \
    PROTECT( flog("%s begin", H[i].tag); ); \
    g_inqs++; \
    void* r = H[i].orig(a0,a1,a2,a3,a4,a5,a6,a7); \
    g_inqs--; \
    PROTECT( flog("%s end", H[i].tag); ); \
    return r; }
MKQS(59) MKQS(60) MKQS(61) MKQS(62) MKQS(63) MKQS(64) MKQS(65) MKQS(66)
// slots 67-69 (session 8): story-visibility instrumentation. Log the category argument and
// results of the set-count/lookup queries the STORY landing runs, to locate the availability
// gate that keeps the (correctly-parsed) mission from appearing. read_str/flog defined above.
void* hook_67(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[67].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT( char c[80]; if(!read_str(a1,c,sizeof c)) strcpy(c,"<null>");
        int avail=-1; uintptr_t db=(uintptr_t)a0;
        if(db>=0x100000 && !(db&7)){ uintptr_t lst=*(uintptr_t*)(db+0x10);
            if(lst>=0x100000 && !(lst&7)) avail=*(int*)(lst+0x18); }
        flog("QVISCNT cat='%s' ret=%ld availSets=%d", c, (long)r, avail); );
    return r;
}
void* hook_68(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[68].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT( char c[80]; if(!read_str(a1,c,sizeof c)) strcpy(c,"<null>");
        flog("QSETCNT cat='%s' ret=%ld", c, (long)r); );
    return r;
}
void* hook_69(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[69].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT( char c[80]; if(!read_str(a1,c,sizeof c)) strcpy(c,"<null>");
        char sc[80]; sc[0]=0; uintptr_t s=(uintptr_t)r;
        if(s>=0x100000 && !(s&7)){ void* scat=*(void**)(s+0x28); if(!read_str(scat,sc,sizeof sc)) strcpy(sc,"?"); }
        else strcpy(sc,"<null-set>");
        flog("QSETFROM cat='%s' -> set.cat='%s' (caller=%p)", c, sc, __builtin_return_address(0)); );
    return r;
}
// slot 70 FORCEUNLK: QuestSummary.get_unlocked() @0x103A46C -> force true. Fully replaces the
// original (does NOT call orig): the real fn returns _unlocked@0xC0 which offline is always 0.
// Returning true makes Chapter/Act.UpdateProgression mark the chapter/act unlocked, so the STORY
// mission tile stops showing "Unlock by completing Act 0" and becomes playable. Logs once so the
// unlock can be confirmed in the log, then throttles.
void* hook_70(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    static int n = 0;
    if (n < 3) { PROTECT( flog("FORCEUNLK -> true"); ); n++; }
    return (void*)1;
}
// slot 71 FORCEACT: Act.UpdateProgression @0xC2ADC8. Run original, then force this.unlocked=1
// (byte @0x30) so the STORY ActPanel (which reads the field directly) renders unlocked/playable.
void* hook_71(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[71].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT( uintptr_t act=(uintptr_t)a0;
        if(act>=0x100000 && !(act&7)){
            static int n=0;
            unsigned char bu=*(unsigned char*)(act+0x30);
            unsigned char bc=*(unsigned char*)(act+0x31);
            // The act's chapters have no quests linked when UpdateProgression runs at login, so it
            // computes unlocked=0 (OR of nothing) and completed=1 (AND of nothing). Force unlocked=1
            // AND completed=0 so get_isLocked() is false and get_isCurrent() (unlocked && !completed)
            // is true -> the STORY act renders as the current, playable act (not "completed"/empty).
            *(unsigned char*)(act+0x30) = 1;   // unlocked
            *(unsigned char*)(act+0x31) = 0;   // completed
            if(n<4){ flog("FORCEACT unlocked %d->1 completed %d->0", bu, bc); n++; }
        } );
    return r;
}
// slot 72 FORCELOCK: QuestSelectPanelBase.get_isLocked @0xCB2954 -> force false (not locked).
// Fully replaces the original (does NOT call orig): the real getter ORs several lock bits
// (isLevelLocked/isJoinReq/actData==null/act.unlocked==0/isActivationLocked) that are all set or
// null offline (level/CL 0, no activation data). Returning false makes the STORY act panel and its
// mission node render unlocked/tappable instead of showing the red padlock. Logs a few times.
void* hook_72(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    static int n = 0;
    if (n < 4) { PROTECT( flog("FORCELOCK -> false"); ); n++; }
    return (void*)0;
}
// slot 73 RMV: ActPanel.RefreshMainView(this=a0) diagnostic. Read the act link structure the
// render path gates on: _actIndex@0x228, _actData@0x220 (Act); Act.Chapters[] (@0x28, arr len@0x18,
// elems@0x20); Chapters[1] (@0x28); Chapters[1].Quests[] (Summary[] @0x28, len@0x18); and the real
void* hook_73(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[73].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT({
        uintptr_t p=(uintptr_t)a0;
        if(p>=0x100000 && !(p&7) && g_strnew){
            void* img = *(void**)(p + 0x148);
            if (obj_ok(img)) {
                void (*set_tex_path)(void*, void*, void*) = (void(*)(void*, void*, void*))(g_base + 0x1991FD0);
                set_tex_path(img, g_strnew("questboard/poster_special_act"), NULL);
                static int logged_act_p = 0;
                if (logged_act_p < 5) {
                    flog("REFRESH_DISP: set poster_special_act for panel %p (img=%p)", a0, img);
                    logged_act_p++;
                }
            }
            extern int g_is_chinese_lang;
            void* lbl_name = *(void**)(p + 0x120);
            if (obj_ok(lbl_name)) {
                void (*set_text)(void*, void*, void*) = (void(*)(void*, void*, void*))(g_base + 0xDE127C);
                if (set_text) {
                    set_text(lbl_name, g_strnew(g_is_chinese_lang ? "重生" : "Revived"), NULL);
                    static int logged_name_l = 0;
                    if (logged_name_l < 5) {
                        flog("REFRESH_DISP: set _nameLabel for panel %p to %s", a0, g_is_chinese_lang ? "重生" : "Revived");
                        logged_name_l++;
                    }
                }
            }
        }
    });
    return r;
}
// slot 74 FORCECHAP: Chapter.UpdateProgression @0xD13E78. Mirror of FORCEACT (slot 71). Run the
// original, then force this.unlocked(@0x30)=1 and this.completed(@0x31)=0 so ChapterPanel.OnPanelClicked
// (which reads Chapter.unlocked @0x30 directly) enters the mission instead of showing the "Unlock by
// completing Chapter 0" warning. The chapter's Quests aren't linked when this runs at login, so the
// real computation yields unlocked=0/completed=1; only the authored chapters reach here.
void* hook_74(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[74].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT( uintptr_t ch=(uintptr_t)a0;
        if(ch>=0x100000 && !(ch&7)){
            static int n=0;
            unsigned char bu=*(unsigned char*)(ch+0x30);
            unsigned char bc=*(unsigned char*)(ch+0x31);
            *(unsigned char*)(ch+0x30) = 1;   // unlocked
            *(unsigned char*)(ch+0x31) = 0;   // completed
            if(n<4){ flog("FORCECHAP unlocked %d->1 completed %d->0", bu, bc); n++; }
        } );
    return r;
}
// slot 75 CHAPCLK: ChapterPanel.OnPanelClicked(this=a0, go=a1) diagnostic. Log _chapterData@0x88,
// its unlocked byte@0x30, and whether onClick@0x78 is non-null (the wired transition callback).
void* hook_75(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT( uintptr_t p=(uintptr_t)a0; int unl=-1; int hasClick=-1; uintptr_t cd=0;
        if(p>=0x100000 && !(p&7)){
            cd=*(uintptr_t*)(p+0x88);
            if(cd>=0x100000 && !(cd&7)) unl=*(unsigned char*)(cd+0x30);
            hasClick = (*(uintptr_t*)(p+0x78)!=0)?1:0;
        }
        flog("CHAPCLK chapterData=%p unlocked=%d onClickWired=%d", (void*)cd, unl, hasClick); );
    return H[75].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
// slot 76 FORCECHAPSD: ChapterPanel.SetData(this=a0, chapterIndex=a1, chapterData=a2) @0xD14470.
// Force the bound chapter (a2) unlocked(@0x30)=1 and completed(@0x31)=0 BEFORE the original runs
// (which stores it and refreshes the display) so the STORY chapter panel renders unlocked and its
// OnPanelClicked — which reads Chapter.unlocked@0x30 directly — enters the mission instead of the
// "complete Chapter 0" warning. This targets the exact Chapter instance the panel uses (unlike
// FORCECHAP, which only caught the login UpdateProgression instances).
void* hook_76(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT( uintptr_t cd=(uintptr_t)a2;
        if(cd>=0x100000 && !(cd&7)){
            static int n=0; unsigned char bu=*(unsigned char*)(cd+0x30);
            *(unsigned char*)(cd+0x30)=1;   // unlocked
            *(unsigned char*)(cd+0x31)=0;   // completed
            if(n<4){ flog("FORCECHAPSD chapter=%p unlocked %d->1", (void*)cd, bu); n++; }
            int chapIdx = (int)(intptr_t)a1;
            if (g_strnew && chapIdx >= 1) {
                extern int g_is_chinese_lang;
                const char* chap_title = g_is_chinese_lang ? "塞伯坦挑战" : "Cybertron's Challenge";
                *(void**)(cd + 0x10) = g_strnew(chap_title); // friendlyName
                *(void**)(cd + 0x20) = g_strnew("questboard/poster_karmasix"); // image
            }
        } );
    void* r = H[76].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT(
        int chapIdx = (int)(intptr_t)a1;
        if (g_strnew && chapIdx >= 1 && obj_ok(a0)) {
            void* img = *(void**)((char*)a0 + 0xd8);
            if (obj_ok(img)) {
                void (*set_tex_path)(void*, void*, void*) = (void(*)(void*, void*, void*))(g_base + 0x1991FD0);
                set_tex_path(img, g_strnew("questboard/poster_karmasix"), NULL);
                static int logged_ch_p = 0;
                if (logged_ch_p < 5) {
                    flog("CHAP_PANEL: set poster_karmasix for chapIdx %d (img=%p)", chapIdx, img);
                    logged_ch_p++;
                }
            }
        }
    );
    return r;
}
// slot 77 FIXWRAPMI: SafeAction.<>c__DisplayClass1_0<object>.<Wrap>b__0(this=a0, obj=a1, MethodInfo*=a2)
// @0x152B570. This gshared method needs a2 (its MethodInfo) to resolve Action<object>::Invoke via
// RGCTX. Tapping a bot in the EDIT SQUAD roster reaches it through a mis-signatured delegate-Invoke
// chain (UIScrollView.OnDragNotification.Invoke -> EB.Action.Invoke -> here) that passes NEITHER a
// valid obj arg NOR the hidden gshared MethodInfo (a2 arrives NULL). Restoring a2 alone just pushes
// the crash one frame deeper: cb.Invoke(obj) then runs an isinst type-check on the bogus obj
// (obj.klass.typeHierarchy) and null-derefs inside EditTeamScreenPresentation.OnGridItemInitialized.
// A gshared invocation with a null MethodInfo can never be legitimate, so SKIP it entirely (return
// without calling the body). The real bot-select add path (the grid item's own click handler) is a
// separately-wired, correctly-signatured call that passes a non-null MethodInfo, so it is unaffected
// -- only this spurious drag-notification callback is suppressed. The BOTS crash at 0x152B5FC
// (+0x8C) shows a2's old null-only guard was not enough. Learn that exact wrapper from the broken
// null-a2 dispatch, then validate a1's managed-object class only for it; unrelated SafeAction<object>
// closures empirically receive legitimate null payloads during startup and must still run.
void* hook_77(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    if ((uintptr_t)a2 < 0x1000) {   // null / bogus MethodInfo -> broken gshared call, skip
        g_fixwrapmi_bad_this=a0;
        static int n=0; if(n<8){ n++; flog("FIXWRAPMI skip null-MethodInfo call (this=%p obj=%p)", a0, a1); }
        return NULL;
    }
    char cls[80];
    if(a0==g_fixwrapmi_bad_this && !il2cpp_object_class(a1,cls,sizeof cls)){
        static int n=0; if(n<8){ n++; flog("FIXWRAPMI skip invalid obj (this=%p obj=%p mi=%p)",a0,a1,a2); }
        return NULL;
    }
    return H[77].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
// slot 78 NEWENTITY: Quests.Builder.NewEntity(this=a0, baseType=a1, entityType=a2,
// position in v0, extraData=a3). The generic fn8 prototype cannot name the float registers,
// but the two type strings completely identify which constructor branch is selected. The
// returned object's class name confirms whether the result is Quests.BCGEntity or the base
// EB.Missions.Entity fallback.
void* hook_78(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    char base[80], type[80];
    PROTECT(
        if(!read_str(a1,base,sizeof base)) strcpy(base,"<null>");
        if(!read_str(a2,type,sizeof type)) strcpy(type,"<null>");
        flog("NEWENTITY request base='%s' type='%s'", base, type);
    );
    void* r = H[78].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT(
        char cls[80]; cls[0]=0; uintptr_t p=(uintptr_t)r;
        if(p>=0x100000 && !(p&7)){
            uintptr_t k=*(uintptr_t*)p;
            if(k>=0x100000 && !(k&7)){
                char* n=*(char**)(k+0x10); int i=0;
                if((uintptr_t)n>=0x100000) for(;i<(int)sizeof(cls)-1;i++){
                    char c=n[i]; if(c<=0||c>=127) break; cls[i]=c;
                }
                cls[i]=0;
            }
        }
        flog("NEWENTITY result=%p class='%s'", r, cls[0]?cls:"<unknown>");
    );
    return r;
}
// ---- base-board render diagnostics (slot 79) ----
#define FORCELIGHT 1
#define MATSWAP 0
#define KEYBOOST 0
#define KEYBOOST_VAL 1.0f
// Base-board visibility workarounds: BLDGACT force-activates a building GameObject the
// game itself disables (not a root-cause fix).  SHFIX injects flat-white spherical-harmonic
// ambient because baked lighting supplies none (a cosmetic workaround).  The base terrain's
// material is still a broken baked shader variant and remains black; that is known unfixed.
// SHFIX: 1 = overwrite the BASE reflection probe's spherical harmonics with a flat
// white ambient of SHFIX_VAL and re-Apply. See log_tod_lighting for the derivation.
#define SHFIX 1
// The base's exposure multiplier is ~0.084 (s26), so SHFIX_VAL 3.0 lands at ~0.25 (mid grey)
// -- enough to reveal buildings only where they silhouette against the sky, invisible against
// the black terrain. ~12 lands near white post-exposure; 15 keeps them clearly bright at any
// framing. Only the buildings' PBR material samples this ambient; the terrain variant ignores
// it (s27), so cranking it does not touch the terrain.
#define SHFIX_VAL 0.5f
// METALFIX: 1 = bind an explicit black texture to the terrain material's
// _metallic_tex, which is unassigned despite _METALLIC_TOGGLE being compiled in.
#define METALFIX 0
// LMFIX: 1 = after EBTimeOfDay.Apply runs on a MERGED time-of-day, re-bind the global
// "_lm" shader texture to Texture2D.whiteTexture.
//
// This is the one asymmetry between the two boards that no experiment has touched yet, and
// it is the only one that survives every negative result so far. Apply's tail (@0x124C110,
// disassembled) is a two-way branch on IsMerged:
//   IsMerged=1 (BASE):  if (Lightmaps != null && Lightmaps.Length == 1)
//                           Shader.SetGlobalTexture("_lm", Lightmaps[0]);
//   IsMerged=0 (STORY): t = GetCurrentLightmapType();
//                       if (Lightmaps == null || t >= Lightmaps.Length) return;   <-- taken
//                           Shader.SetGlobalTexture("_lm", Lightmaps[t]);
// The base has isMerged=1 with exactly one loaded lightmap, so it DOES publish a global _lm.
// The story bails and publishes nothing, so its shader samples the untouched default. That is
// the only lighting input the base has and the story does not.
//
// Why that predicts pure black: the terrain is not authored geometry, it is a mesh stitched
// together at runtime by GameboardBuilder from the map partitions ("terrain-stitch", per
// BASEDIAG). A runtime-generated mesh has no baked lightmap UVs, so wherever the merged
// lightmap is sampled it is sampled at meaningless coordinates -- and a lightmap multiplies
// the lit result. That single multiply-by-zero explains every dead end at once: KEYBOOST
// (x6000 direct), SHFIX (flat SH ambient) and METALFIX (diffuse restored) all feed terms
// that are downstream of it, MATSWAP escaped it by swapping to a shader that never samples
// _lm, and the story board renders precisely because it never binds one.
//
// whiteTexture is the neutral element for that multiply, so if the terrain lights up the
// lightmap binding is confirmed as the cause. Gated on IsMerged so only the base is touched.
// Applied AFTER the original: Apply is the only writer of this global in the binary, so the
// last Apply for a given ToD wins and nothing overwrites it afterwards.
//
// RESULT: inert. LMFIX fired 3x (confirmed in the log, whiteTexture bound), terrain still pure
// black. The merged lightmap is not the multiplier, and _lm is now a dead end too. Retired.
#define LMFIX 0
// THEMESWAP: 1 = on the BASE board only, repoint builder._ThemeMaterial@0x188 at the theme
// library's "qb_theme_material" entry (the one the STORY board uses) instead of the
// "qb_theme_material_base" entry it normally gets, before FixTerrain consumes it.
//
// Motivation, from disassembling GameboardBuilder.BuildInternal @0xF8B570. The theme material
// is not resolved from the theme at all -- the key is hardcoded off the board's base-ness at
// @0xF8CDBC:
//     key = (isUsersBase@0x198 || flag@0x1A8) ? "qb_theme_material_base"   // @0xF8CDD0
//                                             : "qb_theme_material";       // @0xF90840
//     _ThemeLibrary@0x148 -> PrefabLibrary.get_Contents() -> Dictionary<string,GameObject>
//     if (!ContainsKey(key)) skip;  go = dict[key];
//     go.GetComponentInChildren<Renderer>().sharedMaterial   (a local, @0xF8CF04)
//     go.GetComponent<ThemeMaterial>() -> _ThemeMaterial@0x188   (@0xF8CF1C-0xF8CF20)
// So "the base picks the wrong entry out of the theme library" is dead as a theory: the base
// deliberately asks for the _base entry and gets it. The entry it gets is the one carrying
// qb_primordial_terrainblend_base and the Hidden/PBR_...EB_COMPOSITE_RMEAO_ variant that has
// now defeated four separate forcing tests.
//
// What is still worth knowing is whether the plain "qb_theme_material" entry -- the one whose
// material (Hidden/PBRTerrain_BASE_EB_EMISSIVE_NO_PULSE, keywordCount=0) demonstrably renders
// on the story board -- is reachable from the BASE board's library. It may not be: the base
// loads its library from themeFull='primordial_base' while the story loads 'primordial', so
// these are two different PrefabLibrary assets. ContainsKey answers that directly, and the
// answer is worth logging even if the swap cannot happen.
//
// The lookup is reproduced exactly as the call site does it, including taking each gshared
// MethodInfo* from the specific GOT slot that call site uses (two derefs):
//   PrefabLibrary.get_Contents 0xE3B4D4 (null mi)
//   Dictionary.ContainsKey     0x1FFD7C8, mi GOT 0x2C38CC0
//   Dictionary.get_Item        0x1FFD490, mi GOT 0x2C24188
//   GameObject.GetComponent<T> 0x11E5734, mi GOT 0x2BCF8B8
//
// RESULT: the swap is impossible, and that is itself the finding.
//   THEMESWAP lib=0x7600ffa50d80 contents=0x7600ffb06300 hasBaseKey=1 hasStoryKey=0
// The base board's library (themeFull='primordial_base') contains ONLY the _base entry. The
// story's working terrain material is not reachable from the base board at all, so there is
// no in-game asset to substitute and no lookup left to correct. Retired.
#define THEMESWAP 0
// KWFIX: 1 = DisableKeyword("EB_PLANAR_REFLECTION_ON") on the live base terrain material.
//
// The last untested difference in the OUTPUT path. Base and story terrain materials differ in
// their shader family, and of the base's eight keywords EB_PLANAR_REFLECTION_ON is the only
// one that is both absent from the story material and about producing colour rather than
// consuming a texture. Earlier sessions exonerated planar reflection by showing the manager
// runs (PRCONFIG/PRSETUP/PRINIT/PRRENDER all fire 6x at Quality=High and _Color3@0x60 is
// non-null afterwards) -- but that only proves the reflection is RENDERED, not that the
// terrain samples it. Neither _planar_reflection_tex nor _reflection_tex exists on the
// material (has=0 for both), so whatever it samples has to arrive as a global, and nothing
// has ever confirmed that global is bound under the name this variant expects. A reflection
// term that resolves to an unbound sampler is a plausible way to zero the shader's output
// while leaving every lighting input we have forced completely irrelevant -- which is exactly
// the pattern of KEYBOOST, SHFIX, METALFIX and LMFIX all landing on nothing.
//
// EB_PLANAR_REFLECTION_ON is a real runtime keyword (shaderKeywords[0]), so it can simply be
// switched off: Material.DisableKeyword @0x1B56C4C. Caveat: the shader is a pre-generated
// Hidden/PBR_ uber variant whose name bakes the whole keyword set in, so dropping a keyword
// may select a variant that was never generated. That failure mode is informative too -- it
// shows up as magenta, which earlier sessions established is what a missing material looks
// like in this build, and magenta would prove the keyword set is live rather than frozen.
//
// RESULT: inert. The keyword set IS live and mutable (keywordCount went 8 -> 7 on both
// partitions, and no magenta), so the variant is not frozen -- but the terrain is unchanged.
// Measured over the board region, pan_lm vs pan_kw: mean 0.423 vs 0.434 / 255, and over the
// terrain silhouette specifically 3 vs 4 pixels above threshold with an identical (57,72,77)
// maximum in BOTH. That is noise. Planar reflection stays exonerated. Retired.
#define KWFIX 0
// TEXFIX: 1 = assign every UNASSIGNED texture slot on the base terrain material an explicit
// neutral texture, each chosen to be the identity for what that map scales.
//
// METALFIX tested this idea but only one quarter of it. The probe output lists FOUR slots that
// the variant compiles in and the material never fills -- _metallic_tex, _roughness_tex,
// _ao_tex and _emissive_tex (all has=1, tex=0x0) -- and METALFIX bound only _metallic_tex.
// Fixing metallic alone cannot show a result if any of the others is independently zeroing the
// output, so a negative METALFIX never actually cleared the theory.
//
// _ao_tex is the one that matters. An unassigned texture samples the shader's declared default,
// and a "black" default for an ambient-occlusion map means AO = 0, i.e. fully occluded. AO
// multiplies the lit result, so it zeroes direct and indirect light alike -- which is precisely
// why KEYBOOST (x6000 direct), SHFIX (flat SH ambient) and LMFIX (white lightmap) could each be
// applied successfully and still change nothing: every one of them feeds a term downstream of
// this multiply. The _AO_NONE keyword argues AO should be disabled, but EB_COMPOSITE_RMEAO is
// compiled into the same variant and the composite path packs AO alongside roughness/metallic,
// so the two can disagree and the composite sampler can win.
//
// Neutral value per slot -- these are NOT interchangeable, and getting metallic backwards is
// what makes a surface black:
//   _ao_tex        <- white   AO = 1, no occlusion
//   _roughness_tex <- white   roughness = 1, fully diffuse (safe; a smooth mirror would need
//                             the specular cubemap the base does not ship)
//   _metallic_tex  <- BLACK   metallic = 0, full diffuse term (white here = pure metal = black)
//   _emissive_tex  <- white   doubles as a positive control: if the shader can emit at all the
//                             terrain glows, proving the variant produces output and isolating
//                             the fault to the lighting path. _EMISSIVE_NONE is compiled in, so
//                             no glow is the expected reading, not a failure.
//
// RESULT: inert. All eight assignments succeeded (logged, both partitions) and the board region
// measured 0.423 mean / 0.56% non-black -- bit-identical to the baseline. AO is not the
// multiplier, and METALFIX's negative result is now properly cleared rather than confounded.
#define TEXFIX 0
// File scope: a braced initialiser's commas would be read as extra arguments to PROTECT(),
// which takes exactly one. Same rule that put V3/COL4 out here.
static const char* const TF_NAME[4] =
    { "_ao_tex", "_roughness_tex", "_metallic_tex", "_emissive_tex" };
// 1 = bind whiteTexture, 0 = bind blackTexture. Only _metallic_tex wants black.
static const int TF_WHITE[4] = { 1, 1, 0, 1 };
// NORMFIX: 1 = DisableKeyword("_NORMAL_TEX") on the live base terrain material, so the shader
// shades with the interpolated VERTEX normal instead of the tangent-space normal map.
//
// This is the one hypothesis that explains all six inert forcing tests without blaming the
// shader. The terrain is not authored geometry -- GameboardBuilder stitches it at runtime from
// the map partitions (both partitions log go='terrain-stitch'). Normal mapping needs per-vertex
// TANGENTS to build the TBN basis, and a procedurally merged mesh very plausibly has none. With
// no tangents the decoded normal degenerates, N.L collapses to zero for every light, and the
// surface renders black no matter what is fed to it -- which is exactly the pattern: KEYBOOST,
// SHFIX, LMFIX, METALFIX, KWFIX and TEXFIX each successfully changed an input that is
// multiplied by a normal-dependent term downstream. It also explains why MATSWAP was the only
// thing that ever produced pixels: EB/Particle/Uber/Base is unlit and never touches the normal.
//
// Dropping the keyword makes the shader skip the normal map entirely and use the vertex normal,
// which a stitched mesh does carry. If the terrain lights up, the fault is the mesh's tangents,
// not the material -- a completely different (and potentially fixable) place to work.
// Precedent that this is safe: KWFIX established that keywords on this material are live and
// mutable (8 -> 7) and that dropping one does not fall through to a missing variant/magenta.
//
// RESULT: inert, run together with TEXFIX. Keyword dropped on both partitions (8 -> 7),
// measured 0.422 mean / 0.56% non-black against a 0.423 / 0.56% baseline. So the surface is
// black even when shaded by the vertex normal with neutral AO/roughness/metallic -- missing
// tangents are not the explanation either, and the mesh is exonerated along with the mesh-side
// fix that would have followed from it.
#define NORMFIX 0
// CAMFRAME (session 28): the base camera's pos-offset is baked on the scene's
// BaseCameraController for large retail bases (~(-60,160,-370) at the default zoom), which
// parks our small authored board (buildings within +/-20 of origin) at the far horizon,
// small and half-occluded. No server key touches it -- overrideZoom is read only by the dead
// Legacy.QuestMap path, never by EB.Missions. get__CurrentPosOffset (@0x121C634, target mode
// 0) returns lerp(near@0xb8, far@0xa0, clamp01(zoom@0x218)); forcing near==far==(CAMX,CAMY,
// CAMZ) yields a fixed close, steeper offset regardless of the player's pinch-zoom. Cosmetic
// framing only, base board only (BaseCameraController is the base's own camera component).
// CAMFRAME retired (0): every attempt to reframe the base camera made the buildings WORSE, and
// the failure was consistent and instructive. The baked far offset (-60,160,-370, fov 40) is the
// ONLY sightline that clears the black terrain hump and shows the buildings silhouetted against
// the SKY at the horizon. Moving the camera closer (posOffset override) dropped the buildings
// into the black-terrain foreground where they are occluded; a telephoto FOV (0x1a0/0x1a4 -> 15)
// magnified the horizon but recentred the frame on the terrain, again occluding them (verified:
// building name-label UI renders at frame centre but the 3D meshes are behind the terrain, center
// region max pixel (58,74,78) = bare sky tint). The terrain-stitch mesh is a solid occluder from
// any lower/closer/narrower angle. So the camera is left at its baked default; the buildings show
// against the sky exactly as the far view frames them, and SHFIX brightness is what makes them
// read. The fov-field poke lives in hook_94 behind this switch for future experiments.
#define CAMFRAME 0
#define CAMFOV 15.0f
// BLDGSWAP: LoadBuildingObject first asks for an authored z_bldg_* asset, fails, and its
// fallback creates a DefaultRelic anchor. hook_92 remembers those authored ids FIFO; here the
// DefaultRelic calls consume them and put the matching PrefabLibrary child under the returned
// anchor, hiding the rock renderer. A later refresh calls SpawnBuilding with the real id but
// still gets no standalone asset: in that NULL-return phase this hook creates, parents and
// returns the library clone itself so OnBuildingSet receives a real GameObject.
#define BLDGSWAP 1
// BLDGSCALE: presentation-only magnification of the swapped-in base-building clones.
// The authored/base-game scale leaves the buildings ~415 world units from the baked
// base camera, i.e. a few pixels tall. This is a COSMETIC framing workaround, not a
// fidelity fix: it makes the base readable at the default framing without moving the
// camera (camera reframing is a closed dead end -- it occludes the buildings behind
// the terrain stitch hump).
#define BLDGSCALE     1
#define BLDGSCALE_VAL 1.35f
// BLDGDIAG records the hierarchy and renderer bounds at Refresh to distinguish an
// inactive/empty/off-frame building from one that is merely too small or dark.
// BLDGACT forces the building plus any inactive ancestors active; BLDGPROBE moves
// the first building roughly 100 units in front of the base camera as a draw probe.
#define BLDGDIAG  1
#define BLDGACT   1
#define BLDGPROBE 0
// BLDGLEAVE undoes the cosmetic force-activation/rescaling workaround when BaseBoard leaves.
// Those objects live under AssetManager rather than the normal board root, so without this
// matching teardown they survive into STORY even though the game correctly hides its own board.
#define BLDGLEAVE 1
// TSHIDE is a workaround for the BLDGACT/BLDGSWAP cosmetic workarounds not being torn down:
// BaseBoard.LeaveBoard is never called on the base -> squad-screen path, leaving their objects
// active for the TeamSelectPresentation world camera to see.
#define TSHIDE 1
// SHADERSWAP is retired: it called Material.set_shader on GameboardBuilder._ThemeMaterial,
// which is a ThemeMaterial MonoBehaviour and not a Material at all (see the correction note
// in hook_79). It could never have worked, and the reading that motivated it was garbage.
// File scope: PROTECT(...) takes one macro argument, so the commas in the member list would
// otherwise be read as extra arguments. A 3-float struct is an AAPCS64 HFA, so Unity's
// Transform.get_position returns it in s0/s1/s2 and a plain C struct return matches.
typedef struct { float x, y, z; } V3;
typedef struct { float cx, cy, cz, ex, ey, ez; } Bounds;
// Same reason, and the same HFA rule: a 4-float struct comes back in s0-s3, matching
// UnityEngine.Color as returned by Material.get_color.
typedef struct { float r, g, b, a; } COL4;
// Texture-property names for the EB PBR shader family. The first pass guessed Unity's
// standard CamelCase names (_MainTex, _BumpMap, ...) and every one of them missed on BOTH the
// black base material and the working story material, which looked like "the probe carries no
// signal". It does -- the API works (Unity itself logs "doesn't have a texture property
// '_MainTex'" for the base material) and EB simply names its properties in lower_snake_case.
// The real names came out of the bundles: `strings primordial_base.assetbundle | grep -oE
// '_[a-z][a-z0-9_]*(tex|map|reflect)[a-z0-9_]*'` yields _base_tex / _normal_tex / _ao_tex /
// _emissive_tex / _base2_tex, and the shader-variant keyword list is spelled the same way.
// File scope because a braced initialiser inside PROTECT(...) parses as extra macro arguments.
static const char* const TEXPROPS[] = {
    "_base_tex", "_base2_tex", "_normal_tex", "_ao_tex", "_emissive_tex",
    "_roughness_tex", "_rmeao_tex", "_composite_rmeao_tex", "_metallic_tex",
    "_lightmap", "_lm", "_planar_reflection_tex", "_reflection_tex"
};
// The base terrain material turned out to be healthy -- _base_tex resolves to a loaded
// 'qb_primordial_ground_moss' with a live native handle -- so a missing asset is not the
// reason it shades black. What is left inside the material is its scalars: the shader keeps
// _METALLIC_TOGGLE and _ROUGHNESS_TEX enabled while _roughness_tex/_metallic_tex are both
// null, and a metallic surface with zero roughness is a mirror that reflects the base board's
// otherwise-empty scene, i.e. black, no matter how good the albedo is. These names come from
// the same bundle-strings sweep as TEXPROPS.
static const char* const FLOATPROPS[] = {
    "_metallic", "_roughness", "_roughness_range", "_reflectance", "_reflectance_range",
    "_ao", "_alpha", "_emissive_intensity", "_intensity"
};
static const char* const COLORPROPS[] = {
    "_color", "_base_color", "_tint", "_base_tint", "_emissive_color", "_col"
};
// Safe field readers: every base-board field we want lives at a fixed offset off a managed
// object, so read them directly (under PROTECT) rather than calling back into il2cpp.
static int obj_ok(void* p){ return (uintptr_t)p >= 0x100000 && (uintptr_t)p < 0x0000800000000000ULL && !((uintptr_t)p & 7); }
static void* fld_p(void* o, int off){ return obj_ok(o) ? *(void**)((uintptr_t)o + off) : NULL; }
static float fld_f(void* o, int off){ return obj_ok(o) ? *(float*)((uintptr_t)o + off) : -999.0f; }
// System.Collections.Generic.List<T>._size lives at 0x18; -1 marks "list itself was null".
static int list_count(void* l){ return obj_ok(l) ? *(int32_t*)((uintptr_t)l + 0x18) : -1; }
// Vector3 fields are 3 packed floats stored inline in the object.
static void fld_v3(void* o, int off, float* v){
    v[0]=v[1]=v[2]=0.0f;
    if (obj_ok(o)) memcpy(v, (void*)((uintptr_t)o + off), 12);
}
// Il2CppObject -> klass -> name. Lets a raw pointer be sanity-checked before its fields are
// believed (a wrong static-field offset yields a plausible-looking but meaningless pointer).
static void obj_class(void* o, char* buf, int cap){
    buf[0]=0;
    if(!obj_ok(o)) { strcpy(buf,"<null>"); return; }
    uintptr_t k=*(uintptr_t*)o;
    if(!obj_ok((void*)k)) { strcpy(buf,"<badklass>"); return; }
    char* n=*(char**)(k+0x10); int i=0;
    if((uintptr_t)n < 0x100000) { strcpy(buf,"<noname>"); return; }
    for(;i<cap-1;i++){ char c=n[i]; if(c<=0||c>=127) break; buf[i]=c; }
    buf[i]=0;
}
// Dump the active EBTimeOfDay's lighting state. This lives in a helper because it has to run
// on BOTH boards: everything the base terrain needs in order not to be black has now been
// verified good on the base side in isolation (key light 2.5 luminous, lightmap loaded,
// material textured, shader compiling, planar reflection producing a target), so the only way
// to make progress is to read the same numbers on the STORY board -- the one that renders --
// and diff them. BASEDIAG is base-only, but FixTerrain runs on both, so call it from there.
// EBTimeOfDayManager._this is reached the same way BASEDIAG does it: the GOT slot holds the
// address of the TypeInfo global, whose value is the Il2CppClass*, static_fields at 0xB8.
// EBTimeOfDay (dump.cs:374242): IsMerged@0x10 Name@0x18 RenderSettings@0x20
// LightmapSettings@0x28 SkyBox@0x30 ReflectionProbe@0x38 KeyLight@0x48 LightObjects@0x50
// MergedLights@0x58 CubeMapRule@0x68 CubeMapIndex@0x6C Lightmaps@0x70.
// EBReflectionProbe (dump.cs:370440): Size@0x18 Textures@0x28 Color@0x30 IEM@0x40 PMREM@0x48
// SH@0x50 IEM8Bit@0x98 PMREM8Bit@0xA0.
static void log_tod_lighting(const char* tag){
    void* todgot   = *(void**)(g_base + 0x2BDB680);
    void* todinst  = fld_p(fld_p(fld_p(todgot, 0x0), 0xb8), 0x0);
    void* todarr   = fld_p(todinst, 0x18);
    void* tod0     = obj_ok(todarr) ? *(void**)((uintptr_t)todarr + 0x20) : NULL;
    void* (*obj_get_name0)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x16A16A0);
    float (*tod_keylight_lum)(void*,void*) = (float(*)(void*,void*))(g_base + 0x124C1D4);
    char todnm[80]; if(!read_str(fld_p(tod0,0x18), todnm, sizeof todnm)) strcpy(todnm,"<null>");
    void* refl  = fld_p(tod0, 0x38);
    void* lmaps = fld_p(tod0, 0x70);
    float rc[3]; fld_v3(refl, 0x30, rc);
    flog("%s TOD name='%s' isMerged=%d keyLightLuminous=%.4f cubeMapRule=%d cubeMapIndex=%d "
         "rs=%p lmSettings=%p skybox=%p mergedLights=%p",
         tag, todnm, obj_ok(tod0) ? *(uint8_t*)((uintptr_t)tod0+0x10) : -1,
         obj_ok(tod0) ? tod_keylight_lum(tod0, NULL) : -999.0f,
         obj_ok(tod0) ? *(int32_t*)((uintptr_t)tod0+0x68) : -999,
         obj_ok(tod0) ? *(int32_t*)((uintptr_t)tod0+0x6C) : -999,
         fld_p(tod0,0x20), fld_p(tod0,0x28), fld_p(tod0,0x30), fld_p(tod0,0x58));
    flog("%s TOD refl=%p size=%d textures=%p texLen=%d color=(%.3f,%.3f,%.3f) "
         "IEM=%p PMREM=%p SH=%p IEM8=%p PMREM8=%p",
         tag, refl,
         obj_ok(refl) ? *(int32_t*)((uintptr_t)refl+0x18) : -999,
         fld_p(refl,0x28),
         obj_ok(fld_p(refl,0x28)) ? (int)*(int32_t*)((uintptr_t)fld_p(refl,0x28)+0x18) : -1,
         rc[0], rc[1], rc[2],
         fld_p(refl,0x40), fld_p(refl,0x48), fld_p(refl,0x50),
         fld_p(refl,0x98), fld_p(refl,0xA0));
    for (int i = 0; obj_ok(lmaps) && i < *(int32_t*)((uintptr_t)lmaps+0x18) && i < 4; i++) {
        void* lmt = *(void**)((uintptr_t)lmaps + 0x20 + 8*i);
        char lmn2[80];
        if(!read_str(obj_ok(lmt)?obj_get_name0(lmt,NULL):NULL, lmn2, sizeof lmn2))
            strcpy(lmn2,"<null>");
        flog("%s TOD lightmap[%d]=%p native=%p '%s'", tag, i, lmt, fld_p(lmt,0x10), lmn2);
    }
    // EB lights are physical: EBLight stores a _UnitIntensity in some eUNIT and the shaders
    // divide the result by a photographic exposure built from the active render settings'
    // Aperture/ShutterTime/ISO. The base key light measures 2.5 against the story's 12000 --
    // 4800x dimmer -- so the question is whether the base's own render settings compensate.
    // If they carry the same exposure as the story's, the base terrain is simply ~4800x
    // underexposed, which is black no matter how correct the material is.
    // EBRenderSettingsBase (dump.cs:374681): Aperture@0x20 ShutterTime@0x24 ISO@0x28
    // DirectionalLightValueShift@0x5C SkyLuminousScale@0xE0 EmissiveOffset@0xF8
    // UseNativeExposure@0xFC.
    void* rs = fld_p(tod0, 0x20);
    char rscls[80]; obj_class(rs, rscls, sizeof rscls);
    float (*rs_get_ev100)(void*,void*) = (float(*)(void*,void*))(g_base + 0x18C27B8);
    flog("%s TOD rs=%p class='%s' aperture=%.4f shutter=%.6f iso=%.1f dirLightShift=%.4f "
         "skyLumScale=%.4f emissiveOffset=%.4f useNativeExposure=%d",
         tag, rs, rscls, fld_f(rs,0x20), fld_f(rs,0x24), fld_f(rs,0x28),
         fld_f(rs,0x5C), fld_f(rs,0xE0), fld_f(rs,0xF8),
         obj_ok(rs) ? *(uint8_t*)((uintptr_t)rs+0xFC) : -1);
    flog("%s TOD ev100=%.4f", tag, obj_ok(rs) ? rs_get_ev100(rs, NULL) : -999.0f);
    // And how the key light itself is authored. GetComponent<EBLight> reuses the exact GOT
    // slot GetKeyLightLuminousIntensity loads at 0x124C258, with the same two dereferences a
    // _TypeInfo needs -- a single deref takes the process down.
    // EBLight (dump.cs:370649): Type@0x18 InputType@0x38 _UnitIntensity@0x80
    // LuminousEfficacy@0x84 _Color@0xD4 IsBaked@0x138.
    void* kl = fld_p(tod0, 0x48);
    void* (*go_getcomp)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x11E5734);
    void* glmi = fld_p(*(void**)(g_base + 0x2BE1320), 0x0);
    void* ebl  = (obj_ok(kl) && obj_ok(glmi)) ? go_getcomp(kl, glmi) : NULL;
    char eblcls[80]; obj_class(ebl, eblcls, sizeof eblcls);
    float klc[3]; fld_v3(ebl, 0xD4, klc);
    flog("%s TOD keyLightGO=%p ebLight=%p class='%s' type=%d inputUnit=%d unitIntensity=%.4f "
         "efficacy=%.4f color=(%.3f,%.3f,%.3f) isBaked=%d",
         tag, kl, ebl, eblcls,
         obj_ok(ebl) ? *(int32_t*)((uintptr_t)ebl+0x18) : -999,
         obj_ok(ebl) ? *(int32_t*)((uintptr_t)ebl+0x38) : -999,
         fld_f(ebl,0x80), fld_f(ebl,0x84), klc[0], klc[1], klc[2],
         obj_ok(ebl) ? *(uint8_t*)((uintptr_t)ebl+0x138) : -1);
    // KEYBOOST experiment. The measured numbers say the base is NOT underexposed: its
    // EV100 is 3.31 against the story's 15.87, i.e. 12.56 stops = 6047x more exposure,
    // which more than cancels the 4800x weaker key light (2.5 vs 12000 luminous). Net
    // post-exposure direct sunlight on the base is 1.26x the story's, so "the base is
    // too dark" cannot be the whole answer -- unless the directional term never reaches
    // the terrain shader at all.
    // That is exactly what this forces. EBLight drives lighting purely through global
    // shader properties (there is no UnityEngine.Light anywhere on it); InternalUpdate
    // @0x1D385E4 pushes _EBDirectionalLightDirection/-LuminanceIntensity, gated at
    // @0x1D38688 by `if (IsBaked && !force) return`. The base key light has IsBaked=0,
    // so LateUpdate re-pushes it EVERY frame -- writing _UnitIntensity@0x80 is therefore
    // picked up on the next frame with no Apply/SetDirty needed.
    // Reading: 12000 under the base's own 6047x exposure is a ~6000x overexposure. If the
    // directional term reaches the terrain the board must saturate to white. If it stays
    // black, direct light is not reaching this material at all and the missing ambient
    // cubemaps (IEM8Bit/PMREM8Bit null, see EBReflectionProbe.Apply @0x18C170C) are the
    // entire story. Deliberately a binary readout, because each run costs ~6 minutes.
    // RESULT: still pure black at ~6000x overexposure. The directional term does not reach
    // the terrain, so KEYBOOST is retired (left at 0) and ambient is the remaining suspect.
#if KEYBOOST
    if (obj_ok(ebl) && tag[3]=='B') {          // FT-BASE only, never FT-STORY
        float before = fld_f(ebl, 0x80);
        *(float*)((uintptr_t)ebl + 0x80) = KEYBOOST_VAL;
        flog("%s KEYBOOST ebLight=%p unitIntensity %.4f -> %.4f", tag, ebl, before,
             fld_f(ebl, 0x80));
    }
#endif
    // SHFIX. The ambient story is finer-grained than "the base has no indirect light".
    // EBReflectionProbe.Apply @0x18C170C has TWO independent ambient sources:
    //   * cubemaps -- IEM/PMREM, overridden by IEM8Bit@0x98/PMREM8Bit@0xA0 when
    //     GetCurrentLightmapType() is Forward(1) or Baked(2). All four are null on the base
    //     (base_merged.assetbundle ships no Cubemap at all, while primordial_merged ships
    //     PBR-IEM-*-8bit / PBR-PMREM-*-8bit), so @0x18C1904 branches to the null path, which
    //     does not merely skip the bind -- it explicitly binds a ZERO ambient.
    //   * spherical harmonics -- SH@0x50, read at @0x18C1BEC and pushed out as the seven
    //     Property__SHAr..SHC globals. This one IS non-null on the base.
    // So the base does have a live ambient path, and the only question left is whether its
    // coefficients carry any energy. Dump them, then (SHFIX) overwrite with a flat white
    // ambient and re-Apply. Unity packs SH so that a constant term C is just SHAr/g/b.w = C
    // with the linear/quadratic bands zero -- the shader evaluates dot(SHAr, float4(N,1)).
    // SHFIX_VAL is not arbitrary: the base's own RenderSettings.SkyLuminousScale is 3.0, and
    // its exposure multiplier is 0.084, so 3.0 lands at ~0.25 post-exposure -- a mid grey,
    // the same order as the story's sky (0.555). EBSphericalHarmonics (dump.cs:369406):
    // SHAr@0x10 SHAg@0x20 SHAb@0x30 SHBr@0x40 SHBg@0x50 SHBb@0x60 SHC@0x70, all Vector4.
    void* sh = fld_p(refl, 0x50);
    if (obj_ok(sh)) {
        static const int SHOFF[7] = { 0x10,0x20,0x30,0x40,0x50,0x60,0x70 };
        static const char* SHNM[7] = { "SHAr","SHAg","SHAb","SHBr","SHBg","SHBb","SHC" };
        for (int i = 0; i < 7; i++)
            flog("%s TOD sh %s=(%.4f,%.4f,%.4f,%.4f)", tag, SHNM[i],
                 fld_f(sh, SHOFF[i]),     fld_f(sh, SHOFF[i]+4),
                 fld_f(sh, SHOFF[i]+8),   fld_f(sh, SHOFF[i]+12));
    }
#if SHFIX
    if (obj_ok(sh) && obj_ok(refl) && tag[3]=='B') {   // FT-BASE only, never FT-STORY
        for (int i = 0x10; i <= 0x70; i += 0x10)       // zero every band first
            for (int j = 0; j < 16; j += 4) *(float*)((uintptr_t)sh + i + j) = 0.0f;
        *(float*)((uintptr_t)sh + 0x10 + 12) = SHFIX_VAL;   // SHAr.w  (red   DC)
        *(float*)((uintptr_t)sh + 0x20 + 12) = SHFIX_VAL;   // SHAg.w  (green DC)
        *(float*)((uintptr_t)sh + 0x30 + 12) = SHFIX_VAL;   // SHAb.w  (blue  DC)
        // Push it. TODAPPLY fires once more for Day_Base after FixTerrain, so this would
        // eventually land anyway, but calling Apply directly removes the ordering guess.
        void (*probe_apply)(void*,void*) = (void(*)(void*,void*))(g_base + 0x18C170C);
        probe_apply(refl, NULL);
        flog("%s SHFIX sh=%p flat ambient DC=%.4f applied", tag, sh, (double)SHFIX_VAL);
    }
#endif
}
static void* g_active_baseboard = NULL;
static volatile int g_baseboard_refresh_frames = 0;

// slot 79 BASEDIAG: BaseBoard.OnBaseBoardBuildComplete(this=a0). Runs after the board is fully
// built, so dump the finished state (see the H-table comment for why each field matters).
void* hook_79(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[79].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT(
        void* bld = fld_p(a0, 0x30);          // BaseBoard._builder
        void* cam = fld_p(a0, 0x68);          // BaseBoard._camera
        char todname[80]; char todpath[200]; char theme[80]; char themefull[80];
        if(!read_str(fld_p(bld,0x38), todname,  sizeof todname))  strcpy(todname,  "<null>");
        if(!read_str(fld_p(bld,0x40), todpath,  sizeof todpath))  strcpy(todpath,  "<null>");
        if(!read_str(fld_p(bld,0x178),theme,    sizeof theme))    strcpy(theme,    "<null>");
        if(!read_str(fld_p(bld,0x180),themefull,sizeof themefull))strcpy(themefull,"<null>");
        flog("==BASEDIAG== board=%p builder=%p root=%p aq=%p state=%d",
             a0, bld, fld_p(a0,0x38), fld_p(a0,0x40),
             obj_ok(a0) ? *(int32_t*)((uintptr_t)a0+0x28) : -1);
        flog("BASEDIAG tod=%p todName='%s' todPath='%s'", fld_p(bld,0x30), todname, todpath);
        flog("BASEDIAG theme='%s' themeFull='%s' themeLib=%p commonLib=%p bldgLib=%p themeMat=%p",
             theme, themefull, fld_p(bld,0x148), fld_p(bld,0x150), fld_p(bld,0x158), fld_p(bld,0x188));
        flog("BASEDIAG terrainParts=%d goParts=%d pathParts=%d lights=%d builderNodes=%d "
             "baseNodes=%d map=%p pathMat=%p isUsersBase=%d",
             list_count(fld_p(bld,0x48)), list_count(fld_p(bld,0x50)), list_count(fld_p(bld,0x58)),
             list_count(fld_p(bld,0x128)), list_count(fld_p(bld,0x130)), list_count(fld_p(bld,0x20)),
             fld_p(bld,0x160), fld_p(bld,0x60),
             obj_ok(bld) ? *(uint8_t*)((uintptr_t)bld+0x198) : -1);
        flog("BASEDIAG boardNodes=%d boardBuildings=%d camera=%p",
             list_count(fld_p(a0,0x58)), list_count(fld_p(a0,0x60)), cam);
        float t[3]; float la[3]; float po[3]; float st[3];
        fld_v3(cam, 0x94,  t);    // BaseCameraController.Target
        fld_v3(cam, 0x204, la);   // _LookAtTarget
        fld_v3(cam, 0xA0,  po);   // PosOffset
        fld_v3(cam, 0x1F8, st);   // _StartingTarget
        // EBTimeOfDayManager._this (static @0x0). OnBaseBoardBuildComplete bails to its tail
        // call the moment get_Instance() returns null (cbz x0 @0xA6EE08), which SKIPS
        // BaseRenderSettings.set_IsBase(true), InitFX and the base ambience -- i.e. the
        // instantiated ToD prefab would never get applied to RenderSettings and everything
        // lit would render black. Read the static directly to settle it.
        // Two derefs: (g_base+slotVA) is a GOT entry holding the ADDRESS of the
        // EBTimeOfDayManager_TypeInfo global, whose value is the Il2CppClass*. That is exactly
        // the `ldr x8,[got]; ldr x9,[x8]; ldr x9,[x9,#0xb8]` pattern the game's own cctors use.
        void* todgot   = *(void**)(g_base + 0x2BDB680);      // EBTimeOfDayManager_TypeInfo GOT
        void* todklass = fld_p(todgot, 0x0);                 // Il2CppClass*
        void* todstat  = fld_p(todklass, 0xb8);              // Il2CppClass.static_fields
        void* todinst  = fld_p(todstat, 0x0);                // EBTimeOfDayManager._this
        // GetActiveTimeOfDay (@0x18C33B0) is literally
        //   TimeOfDays==null || ActiveTimeOfDay>=TimeOfDays.Length ? null : TimeOfDays[i]
        // (length @0x18, data @0x20), and OnBaseBoardBuildComplete SKIPS
        // BaseRenderSettings.IsBase=true when it returns null (cbz @0xA6EE14) -- which would
        // leave the base with no applied render settings, i.e. black. Print the class name too,
        // so a bogus pointer can't be mistaken for a real manager.
        void* todarr = fld_p(todinst, 0x18);
        char todcls[80]; obj_class(todinst, todcls, sizeof todcls);
        flog("BASEDIAG todMgrInstance=%p class='%s' activeToD=%d todArray=%p todArrayLen=%d rsMgr=%p",
             todinst, todcls, obj_ok(todinst) ? *(int32_t*)((uintptr_t)todinst+0x20) : -1,
             todarr, obj_ok(todarr) ? (int)*(int32_t*)((uintptr_t)todarr+0x18) : -1,
             fld_p(todinst, 0x28));
        // The active EBTimeOfDay entry owns everything that LIGHTS the scene: KeyLight (the
        // sun), LightObjects[]/MergedLights, the SkyBox, the baked Lightmaps[] and the
        // reflection probe. Fog and exposure are both ruled out and the terrain silhouettes
        // against the sky, so an absent KeyLight / empty MergedLights is the remaining way to
        // get geometry that renders but shades black. Array data starts at 0x20, length 0x18.
        void* tod0 = obj_ok(todarr) ? *(void**)((uintptr_t)todarr + 0x20) : NULL;
        char todnm[80]; if(!read_str(fld_p(tod0,0x18), todnm, sizeof todnm)) strcpy(todnm,"<null>");
        void* lightObjs = fld_p(tod0, 0x50);
        void* lmaps     = fld_p(tod0, 0x70);
        void* gos       = fld_p(tod0, 0x60);
        flog("BASEDIAG tod0=%p name='%s' isMerged=%d id=%d rs=%p lmSettings=%p skybox=%p refl=%p",
             tod0, todnm, obj_ok(tod0) ? *(uint8_t*)((uintptr_t)tod0+0x10) : -1,
             obj_ok(tod0) ? *(int32_t*)((uintptr_t)tod0+0x78) : -1,
             fld_p(tod0,0x20), fld_p(tod0,0x28), fld_p(tod0,0x30), fld_p(tod0,0x38));
        flog("BASEDIAG tod0 keyLight=%p lightObjs=%p lightObjsLen=%d mergedLights=%p "
             "gameObjs=%p gameObjsLen=%d lightmaps=%p lightmapsLen=%d",
             fld_p(tod0,0x48), lightObjs,
             obj_ok(lightObjs) ? (int)*(int32_t*)((uintptr_t)lightObjs+0x18) : -1,
             fld_p(tod0,0x58), gos,
             obj_ok(gos) ? (int)*(int32_t*)((uintptr_t)gos+0x18) : -1,
             lmaps, obj_ok(lmaps) ? (int)*(int32_t*)((uintptr_t)lmaps+0x18) : -1);
        // Same lighting dump FixTerrain makes on both boards, so the base numbers stay in
        // BASEDIAG where the rest of the base-board state is.
        log_tod_lighting("BASEDIAG");
        // Everything upstream of the actual draw is now ruled out (fog, exposure, ToD Apply,
        // KeyLight, lightmap binding, camera framing as *derived*). So inspect the draw itself:
        // the theme/path material and their shaders, and -- crucially -- the terrain
        // partitions' REAL world positions and active state. The camera framing argument was
        // derived from MapCenter/TileToWorldPos arithmetic and never checked against a live
        // transform; if the terrain is not actually sitting on the origin, the board is simply
        // off-screen and the "silhouette" is something else entirely.
        // Unity accessors resolved from script.json (RVAs, same convention as the H table).
        void* (*obj_get_name)(void*,void*)    = (void*(*)(void*,void*))(g_base + 0x16A16A0);
        void* (*mat_get_shader)(void*,void*)  = (void*(*)(void*,void*))(g_base + 0x1B56338);
        int   (*go_active)(void*,void*)       = (int(*)(void*,void*))(g_base + 0x1B50D38);
        // GameObject.get_transform, NOT Component.get_transform -- GameObject does not derive
        // from Component, and calling the Component accessor on one faults (it did: PROTECT
        // swallowed the rest of this block on the previous run).
        void* (*go_transform)(void*,void*)    = (void*(*)(void*,void*))(g_base + 0x1B50BD8);
        V3 (*tr_get_pos)(void*,void*)         = (V3(*)(void*,void*))(g_base + 0x16B7C04);
        void* (*rend_get_shared_mat)(void*,void*) =
            (void*(*)(void*,void*))(g_base + 0x16ADC78);
        // Session 25 CORRECTION. The previous session read GameboardBuilder@0x188 as a
        // UnityEngine.Material and called Material.get_shader on it; dump.cs:552190 says the
        // field is `private ThemeMaterial _ThemeMaterial` and ThemeMaterial is a MonoBehaviour
        // (dump.cs:420240), NOT a Material. get_shader is an icall that blindly dereferences
        // the m_CachedPtr of whatever it is handed, so it returned garbage -- which is where
        // the bogus 'Hidden/InternalErrorShader' reading came from, and why the SHADERSWAP
        // experiment (Material.set_shader on a MonoBehaviour) always faulted. The whole
        // "base theme shader failed to resolve" lead is void. Only _PathMaterial@0x60 is a
        // real Material, and its 'EB/Particle/Uber/Base' reading was always genuine.
        void* pmat = fld_p(bld, 0x60);
        void* tmat = fld_p(bld, 0x188);
        char tmn[80]; char pmn[80]; char psn[80];
        if(!read_str(obj_ok(tmat)?obj_get_name(tmat,NULL):NULL, tmn, sizeof tmn)) strcpy(tmn,"<null>");
        if(!read_str(obj_ok(pmat)?obj_get_name(pmat,NULL):NULL, pmn, sizeof pmn)) strcpy(pmn,"<null>");
        void* psh = obj_ok(pmat) ? mat_get_shader(pmat,NULL) : NULL;
        if(!read_str(obj_ok(psh)?obj_get_name(psh,NULL):NULL, psn, sizeof psn)) strcpy(psn,"<null>");
        // ThemeMaterial's own fields (dump.cs:420240): LowEndMetallic@0x18 (float),
        // LowResMask@0x20 (Texture2D), MaskValues@0x28 (ArrayHack[]). FixTerrain bakes these
        // into the merged terrain mesh's vertex colours/UV4, so an empty mask is a candidate
        // for "geometry draws and depth-writes but shades black".
        void* lrmask = fld_p(tmat, 0x20);
        void* mvals  = fld_p(tmat, 0x28);
        char lrn[80];
        if(!read_str(obj_ok(lrmask)?obj_get_name(lrmask,NULL):NULL, lrn, sizeof lrn)) strcpy(lrn,"<null>");
        flog("BASEDIAG themeMat='%s'(ThemeMaterial) lowEndMetallic=%.3f lowResMask=%p name='%s' "
             "maskValues=%p len=%d | pathMat='%s' shader='%s'",
             tmn, fld_f(tmat,0x18), lrmask, lrn,
             mvals, obj_ok(mvals) ? (int)*(int32_t*)((uintptr_t)mvals+0x18) : -1, pmn, psn);
        // _TerrainPartitions is List<QuestMapTerrain.Partition> (dump.cs:552150), and
        // QuestMapTerrain.Partition (dump.cs:553956) is a plain class with
        // GameObject GameObject@0x10 / Mesh@0x18 / Renderer MeshRenderer@0x20 /
        // MeshFilter@0x28 -- a SINGLE GameObject, not a List<GameObject> as the previous
        // session assumed. The Renderer at 0x20 is the thing that actually draws the terrain,
        // so read its sharedMaterial + shader directly: that settles what shades the board
        // without any guessing about the theme material.
        // List<T>: _items @0x10 (array, data @0x20), _size @0x18.
        void* tparts = fld_p(bld, 0x48);
        void* titems = fld_p(tparts, 0x10);
        int tn = list_count(tparts);
        for (int i = 0; i < tn && i < 4; i++) {
            void* part = obj_ok(titems) ? *(void**)((uintptr_t)titems + 0x20 + 8*i) : NULL;
            void* go   = fld_p(part, 0x10);
            void* rend = fld_p(part, 0x20);
            char gn[80]; char rmn[80]; char rsn[80];
            if(!read_str(obj_ok(go)?obj_get_name(go,NULL):NULL, gn, sizeof gn)) strcpy(gn,"<null>");
            void* rmat = obj_ok(rend) ? rend_get_shared_mat(rend,NULL) : NULL;
            void* rsh  = obj_ok(rmat) ? mat_get_shader(rmat,NULL) : NULL;
            if(!read_str(obj_ok(rmat)?obj_get_name(rmat,NULL):NULL, rmn, sizeof rmn)) strcpy(rmn,"<null>");
            if(!read_str(obj_ok(rsh)?obj_get_name(rsh,NULL):NULL, rsn, sizeof rsn)) strcpy(rsn,"<null>");
            V3 p; p.x=p.y=p.z=-9999.0f;
            void* tr = obj_ok(go) ? go_transform(go,NULL) : NULL;
            if (obj_ok(tr)) p = tr_get_pos(tr, NULL);
            // MATSWAP (below) proved the terrain draws correctly once it is handed a working
            // material, so camera framing, lighting, fog and exposure are ALL fine and the
            // fault is this material alone. Narrow it down: UnityEngine.Object's native
            // handle m_CachedPtr@0x10 is 0 for a "missing"/unloaded asset (that is what makes
            // Unity's fake-null work), so a zero on the shader means the shader never loaded,
            // while a zero on the main texture means the shader is fine and the textures did
            // not come out of the bundle. renderQueue reads back as garbage when a material
            // has no usable shader, giving a third independent signal.
            int   (*mat_render_queue)(void*,void*) = (int(*)(void*,void*))(g_base + 0x1B56B6C);
            void* (*mat_main_tex)(void*,void*)     = (void*(*)(void*,void*))(g_base + 0x1B565F4);
            void* mtex = obj_ok(rmat) ? mat_main_tex(rmat,NULL) : NULL;
            char mtn[80];
            if(!read_str(obj_ok(mtex)?obj_get_name(mtex,NULL):NULL, mtn, sizeof mtn)) strcpy(mtn,"<null>");
            flog("BASEDIAG terrainPart[%d] go='%s' active=%d pos=(%.2f,%.2f,%.2f) "
                 "rend=%p mat=%p '%s' shader=%p '%s'",
                 i, gn, obj_ok(go) ? go_active(go,NULL) : -1, p.x, p.y, p.z,
                 rend, rmat, rmn, rsh, rsn);
            flog("BASEDIAG terrainPart[%d] matNative=%p shaderNative=%p renderQueue=%d "
                 "mainTex=%p '%s' texNative=%p | pathMatNative=%p pathShaderNative=%p pathQueue=%d",
                 i, fld_p(rmat,0x10), fld_p(rsh,0x10),
                 obj_ok(rmat) ? mat_render_queue(rmat,NULL) : -12345,
                 mtex, mtn, fld_p(mtex,0x10),
                 fld_p(pmat,0x10), fld_p(psh,0x10),
                 obj_ok(pmat) ? mat_render_queue(pmat,NULL) : -12345);
            // MATSWAP experiment. The terrain renderers all carry
            // 'FA1D4FC4668CDA2E014788020357F43D9F88E625 (Instance)', whose Material.get_shader
            // reads back as null -- while the SAME get_shader call on _PathMaterial correctly
            // returns 'EB/Particle/Uber/Base'. So either that material really has no shader
            // (it would draw black) or the reading is another artefact. Settle it by drawing
            // the terrain with the known-good path material instead: if the board stops being
            // black, the terrain material is the fault; if it stays black, materials are not
            // the problem at all and the fault is upstream of the draw.
            // Renderer.set_material (@0x16ADC28) rather than set_sharedMaterial, because
            // FixTerrain itself calls set_material at @0xB65094 -- so that icall is certainly
            // registered in this build, which Material.set_shader turned out not to be.
#if MATSWAP
            if (obj_ok(rend) && obj_ok(pmat)) {
                void (*rend_set_mat)(void*,void*,void*) =
                    (void(*)(void*,void*,void*))(g_base + 0x16ADC28);
                rend_set_mat(rend, pmat, NULL);
                flog("MATSWAP terrainPart[%d] material <- '%s'", i, pmn);
            }
#endif
        }
        // FORCELIGHT experiment. OnBaseBoardBuildComplete runs on the main thread with il2cpp
        // in a normal state, so the game's own GameObject::SetActive can be called directly
        // (address taken from the call at 0x124C020 inside EBTimeOfDay.Apply; x2 = MethodInfo,
        // which that call site passes as null). Force the ToD's KeyLight, LightObjects[] and
        // SkyBox active: if the board lights up, Apply either never ran or ran with
        // enabled=false, and the TODAPPLY log in this same run says which.
#if FORCELIGHT
        if (obj_ok(tod0)) {
            void (*go_setactive)(void*,int,void*) =
                (void (*)(void*,int,void*))(g_base + 0x1B50CA8);
            void* kl = fld_p(tod0, 0x48);
            if (obj_ok(kl)) go_setactive(kl, 1, NULL);
            if (obj_ok(lightObjs)) {
                int n = *(int32_t*)((uintptr_t)lightObjs + 0x18);
                for (int i = 0; i < n && i < 16; i++) {
                    void* lo = *(void**)((uintptr_t)lightObjs + 0x20 + 8*i);
                    if (obj_ok(lo)) go_setactive(lo, 1, NULL);
                }
            }
            flog("FORCELIGHT keyLight=%p lightObjs=%p forced active", kl, lightObjs);
        }
#endif
        flog("BASEDIAG cam target=(%.2f,%.2f,%.2f) lookAt=(%.2f,%.2f,%.2f) "
             "posOffset=(%.2f,%.2f,%.2f) startTarget=(%.2f,%.2f,%.2f) fov=%.2f mode=%d",
             t[0],t[1],t[2], la[0],la[1],la[2], po[0],po[1],po[2], st[0],st[1],st[2],
             obj_ok(cam) ? *(float*)((uintptr_t)cam+0x1A0) : -1.0f,
             obj_ok(cam) ? *(int32_t*)((uintptr_t)cam+0x1E4) : -1);
        void (*reinit_nodes)(void*,void*) = (void(*)(void*,void*))(g_base + 0x00A6F0C4);
        void (*refresh_nodes)(void*,void*) = (void(*)(void*,void*))(g_base + 0x00A6FBD4);
        void (*show_cards)(void*,void*) = (void(*)(void*,void*))(g_base + 0x00A7223C);
        void (*show_paths)(void*,void*) = (void(*)(void*,void*))(g_base + 0x00A72330);
        if (obj_ok(a0)) {
            g_active_baseboard = a0;
            g_baseboard_refresh_frames = 1;
            flog("hook_79: BaseBoard.OnBaseBoardBuildComplete -> triggering immediate + deferred refresh for %p", a0);
            if (g_active_homeflow && obj_ok(g_active_homeflow)) {
                void (*home_show_nodes)(void*,int,void*) = (void(*)(void*,int,void*))(g_base + 0x00C5F9B4);
                home_show_nodes(g_active_homeflow, 1, NULL);
                flog("hook_79: HomeFlow.ShowNodesAndPaths(true) called for homeflow=%p", g_active_homeflow);
            }
            reinit_nodes(a0, NULL);
            refresh_nodes(a0, NULL);
            show_cards(a0, NULL);
            show_paths(a0, NULL);
        }
    );
    return r;
}
// slot 80 BASEAPPLY: BaseRenderSettings.ApplyBaseSettings(this=a0). This runs EVERY FRAME
// (via ApplyEveryFrame), so log the presence marker once and then dump the BaseRenderSettings-
// only fields -- the fog block it lerps between and the camera-height range that drives the
// lerp. A black BaseFogColor, or a Min/MaximumCameraHeight range that doesn't bracket the
// base camera's actual height (y=160), would leave the board fogged to black.
static volatile int g_baseapply_dumped = 0;
// Color is 4 packed floats (rgba) stored inline.
static void fld_col(void* o, int off, float* c){
    c[0]=c[1]=c[2]=c[3]=-999.0f;
    if (obj_ok(o)) memcpy(c, (void*)((uintptr_t)o + off), 16);
}
// FOGFIX experiment. ApplyBaseSettings computes
//   blend = Clamp01((_BaseCameraHeight - MinimumCameraHeight)/(Maximum - Minimum))
//         = (250-0)/(250-0) = 1.0
// then LerpFogSettings UNCONDITIONALLY copies BaseFogColorAmbient into FogColorAmbient
// (@0xCF54A8..0xCF54BC -- not lerped, a straight 16-byte q-register move) and lerps the rest
// of the fog block from the Base*/BaseZoom* pairs. Live values make the applied fog
//   ambient=(0,0,0,0)  color=(0.3,0.3,0.3,0)  distStart=5 distEnd=50  height=-1..20
// i.e. PURE BLACK ambient fog saturating 50 units out, with the camera ~400 units from the
// board. The sky (separate SkyLuminousScale path) and the UI text are unfogged, which is
// precisely what the screenshots show. Overwrite the Base* source fields with the working
// non-base numbers this same object reports via RSACTIVE (distEnd 800, height 0..300, a
// bluish ambient) -- if the board lights up, fog is confirmed as the blackener.
// RESULT: fog is NOT the blackener. With the poke live the log confirmed the applied block
// became distEnd=800 / height 0..300 / bluish ambient and the board stayed exactly as black,
// while the terrain still silhouettes cleanly against the sky along the horizon curve -- so
// geometry renders and depth-writes but shades pure black. That is a LIGHTING failure, not
// fog, exposure, culling or framing. Kept at 0 as documentation of a ruled-out cause.
#define FOGFIX 0
// File scope on purpose: PROTECT(...) is a single-argument macro, so a braced initializer's
// top-level commas would be parsed as extra macro arguments and fail to compile.
static const float g_fogfix_amb[4] = {0.067f,0.169f,0.298f,0.361f}; // RSACTIVE FogColorAmbient
static const float g_fogfix_col[4] = {0.015f,0.042f,0.071f,0.502f}; // RSACTIVE FogColor
void* hook_80(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT(
#if FOGFIX
        if(obj_ok(a0)){
            memcpy((void*)((uintptr_t)a0+0x1BC), g_fogfix_amb, 16);  // BaseFogColorAmbient
            memcpy((void*)((uintptr_t)a0+0x1CC), g_fogfix_col, 16);  // BaseFogColor
            memcpy((void*)((uintptr_t)a0+0x1EC), g_fogfix_col, 16);  // BaseZoomFogColor
            *(float*)((uintptr_t)a0+0x1DC) =   0.0f;  // BaseFogDistStart
            *(float*)((uintptr_t)a0+0x1E0) = 800.0f;  // BaseFogDistEnd
            *(float*)((uintptr_t)a0+0x1E4) =   0.0f;  // BaseFogHeightStart
            *(float*)((uintptr_t)a0+0x1E8) = 300.0f;  // BaseFogHeightEnd
            *(float*)((uintptr_t)a0+0x1FC) =   0.0f;  // BaseZoomFogDistStart
            *(float*)((uintptr_t)a0+0x200) = 800.0f;  // BaseZoomFogDistEnd
            *(float*)((uintptr_t)a0+0x204) =   0.0f;  // BaseZoomFogHeightStart
            *(float*)((uintptr_t)a0+0x208) = 300.0f;  // BaseZoomFogHeightEnd
        }
#endif
        if(!g_baseapply_dumped){
            g_baseapply_dumped = 1;
            float amb[4]; float fog[4]; float zoom[4];
            fld_col(a0, 0x1BC, amb);   // BaseFogColorAmbient
            fld_col(a0, 0x1CC, fog);   // BaseFogColor
            fld_col(a0, 0x1EC, zoom);  // BaseZoomFogColor
            flog("BASEAPPLY this=%p isBase=%d baseCamHeight=%.2f minCamH=%.2f maxCamH=%.2f",
                 a0, obj_ok(a0) ? *(uint8_t*)((uintptr_t)a0+0x218) : -1,
                 fld_f(a0,0x214), fld_f(a0,0x20C), fld_f(a0,0x210));
            flog("BASEAPPLY baseFogAmb=(%.3f,%.3f,%.3f,%.3f) baseFog=(%.3f,%.3f,%.3f,%.3f) "
                 "distStart=%.2f distEnd=%.2f heightStart=%.2f heightEnd=%.2f",
                 amb[0],amb[1],amb[2],amb[3], fog[0],fog[1],fog[2],fog[3],
                 fld_f(a0,0x1DC), fld_f(a0,0x1E0), fld_f(a0,0x1E4), fld_f(a0,0x1E8));
            flog("BASEAPPLY zoomFog=(%.3f,%.3f,%.3f,%.3f) zoomDistStart=%.2f zoomDistEnd=%.2f "
                 "zoomHeightStart=%.2f zoomHeightEnd=%.2f",
                 zoom[0],zoom[1],zoom[2],zoom[3],
                 fld_f(a0,0x1FC), fld_f(a0,0x200), fld_f(a0,0x204), fld_f(a0,0x208));
        }
        if (g_active_baseboard && obj_ok(g_active_baseboard) && g_baseboard_refresh_frames > 0) {
            g_baseboard_refresh_frames++;
            if (g_baseboard_refresh_frames == 25 || g_baseboard_refresh_frames == 50 || g_baseboard_refresh_frames == 80 || g_baseboard_refresh_frames == 120) {
                void (*reinit_nodes)(void*,void*) = (void(*)(void*,void*))(g_base + 0x00A6F0C4);
                void (*refresh_nodes)(void*,void*) = (void(*)(void*,void*))(g_base + 0x00A6FBD4);
                void (*show_cards)(void*,void*) = (void(*)(void*,void*))(g_base + 0x00A7223C);
                void (*show_paths)(void*,void*) = (void(*)(void*,void*))(g_base + 0x00A72330);
                void (*home_show_nodes)(void*,int,void*) = (void(*)(void*,int,void*))(g_base + 0x00C5F9B4);

                flog("hook_80: executing deferred baseboard refresh frame=%d board=%p homeflow=%p",
                     g_baseboard_refresh_frames, g_active_baseboard, g_active_homeflow);

                if (g_active_homeflow && obj_ok(g_active_homeflow)) {
                    home_show_nodes(g_active_homeflow, 1, NULL);
                }
                reinit_nodes(g_active_baseboard, NULL);
                refresh_nodes(g_active_baseboard, NULL);
                show_cards(g_active_baseboard, NULL);
                show_paths(g_active_baseboard, NULL);
            } else if (g_baseboard_refresh_frames > 140) {
                g_baseboard_refresh_frames = 0;
            }
        }
    );
    return H[80].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
// slot 81 RSACTIVE: EBRenderSettingsBase.ApplyWhenActivated(this=a0). Fires once per
// activation for EVERY render-settings object in the game, so one run captures the base's
// numbers next to those of scenes that render correctly. Dumps the exposure triple (the
// prime suspect for "lit geometry is black but the sky isn't"), the live fog block, the sky
// parameters and the directional-light shift, tagged with the concrete subclass name so the
// base's entry can be picked out of the stream.
void* hook_81(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT(
        char cls[80]; obj_class(a0, cls, sizeof cls);
        float amb[4]; float fog[4]; float sky[4];
        fld_col(a0, 0x2C, amb);   // FogColorAmbient
        fld_col(a0, 0x3C, fog);   // FogColor
        fld_col(a0, 0xE4, sky);   // SkyClearColor
        // Exposure: GetEV100 uses Aperture/ShutterTime/ISO. Any of them at 0 makes the
        // EV100 log2() degenerate (inf/NaN), which collapses the global exposure to black.
        flog("RSACTIVE this=%p class='%s' setting=%d aperture=%.4f shutter=%.5f iso=%.2f "
             "nativeExp=%d",
             a0, cls, obj_ok(a0) ? *(int32_t*)((uintptr_t)a0+0x18) : -1,
             fld_f(a0,0x20), fld_f(a0,0x24), fld_f(a0,0x28),
             obj_ok(a0) ? *(uint8_t*)((uintptr_t)a0+0xFC) : -1);
        flog("RSACTIVE fogAmb=(%.3f,%.3f,%.3f,%.3f) fog=(%.3f,%.3f,%.3f,%.3f) "
             "distStart=%.2f distEnd=%.2f heightStart=%.2f heightEnd=%.2f dirLightShift=%.3f",
             amb[0],amb[1],amb[2],amb[3], fog[0],fog[1],fog[2],fog[3],
             fld_f(a0,0x4C), fld_f(a0,0x50), fld_f(a0,0x54), fld_f(a0,0x58), fld_f(a0,0x5C));
        flog("RSACTIVE skyScale=%.4f skyClear=(%.3f,%.3f,%.3f,%.3f) aoInfluence=%.3f "
             "emissiveOffset=%.3f dir2Intensity=%.3f",
             fld_f(a0,0xE0), sky[0],sky[1],sky[2],sky[3],
             fld_f(a0,0xF4), fld_f(a0,0xF8), fld_f(a0,0x70));
    );
    return H[81].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
// slot 82 TODAPPLY: EBTimeOfDayManager.EBTimeOfDay.Apply(this=a0, int id=a1, bool enabled=a2).
// Both int args arrive in the low 32 bits of their registers.
void* hook_82(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT(
        char nm[80]; if(!read_str(fld_p(a0,0x18), nm, sizeof nm)) strcpy(nm,"<null>");
        flog("TODAPPLY this=%p name='%s' id=%d enabled=%d isMerged=%d keyLight=%p lightmaps=%p",
             a0, nm, (int)(uintptr_t)a1 & 0xffffffff, (int)(uintptr_t)a2 & 1,
             obj_ok(a0) ? *(uint8_t*)((uintptr_t)a0+0x10) : -1,
             fld_p(a0,0x48), fld_p(a0,0x70));
    );
    void* r = H[82].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    // LMFIX -- see the toggle block for the derivation. Must run after the original, since
    // the original is what binds the real merged lightmap to the global. Uses the same
    // SetGlobalTexture(string, Texture) overload the call site at @0x124C1AC tail-calls
    // (0x16B0E78, not the 0x16B0EF4 sibling), with a null MethodInfo third argument.
#if LMFIX
    PROTECT(
        if (obj_ok(a0) && *(uint8_t*)((uintptr_t)a0+0x10) == 1 && g_strnew) {
            void* (*tex2d_white)(void*) = (void*(*)(void*))(g_base + 0x16B51C0);
            void  (*sh_set_global_tex)(void*,void*,void*) =
                (void(*)(void*,void*,void*))(g_base + 0x16B0E78);
            void* white = tex2d_white(NULL);
            void* pname = g_strnew("_lm");
            flog("LMFIX merged tod=%p white=%p native=%p prop=%p", a0, white,
                 fld_p(white,0x10), pname);
            if (obj_ok(white) && obj_ok(pname)) {
                sh_set_global_tex(pname, white, NULL);
                flog("LMFIX global _lm <- whiteTexture");
            }
        }
    );
#endif
    return r;
}
// slot 83 TODMGRAPPLY: EBTimeOfDayManager.Apply(this=a0, bool broadcast=a1, bool applyActive=a2).
void* hook_83(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT(
        void* arr = fld_p(a0, 0x18);
        flog("TODMGRAPPLY this=%p broadcast=%d applyActive=%d activeIdx=%d todLen=%d",
             a0, (int)(uintptr_t)a1 & 1, (int)(uintptr_t)a2 & 1,
             obj_ok(a0) ? *(int32_t*)((uintptr_t)a0+0x20) : -1,
             obj_ok(arr) ? (int)*(int32_t*)((uintptr_t)arr+0x18) : -1);
    );
    return H[83].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
// slot 84 FIXTERRAIN: GameboardBuilder.FixTerrain(this=a0, GameObject go=a1). Runs once per
// board build, for BOTH the story board (which renders correctly) and the base board (black),
// so a single run that visits both yields a direct diff of the terrain's real material.
// Reproduces the builder's own lookup at @0xB65058: _ThemeMaterial ->
// GetComponentInChildren<Renderer> -> sharedMaterial -> shader. The generic method is the
// gshared Component.GetComponentInChildren<T> (@0x11D45A4); its MethodInfo* is taken from the
// exact GOT slot the call site uses (0x2C313D0, two derefs, same pattern as a _TypeInfo).
void* hook_84(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT({
        if (obj_ok(a0)) {
            int is_base = *(uint8_t*)((uintptr_t)a0 + 0x198);
            if (!is_base) {
                tshide_hide(0);
            }
        }
    });
    // THEMESWAP -- see the toggle block. Must run BEFORE the original, since the original is
    // what reads _ThemeMaterial@0x188 and pushes its material onto the terrain renderers.
    // Base board only (isUsersBase@0x198); the story board is the control and is left alone.
    // Logs the ContainsKey probe unconditionally so a "not reachable" answer is still recorded.
#if THEMESWAP
    PROTECT(
        if (obj_ok(a0) && *(uint8_t*)((uintptr_t)a0+0x198) && g_strnew) {
            void* (*lib_contents)(void*,void*) = (void*(*)(void*,void*))(g_base + 0xE3B4D4);
            int   (*dict_has)(void*,void*,void*) =
                (int(*)(void*,void*,void*))(g_base + 0x1FFD7C8);
            void* (*dict_get)(void*,void*,void*) =
                (void*(*)(void*,void*,void*))(g_base + 0x1FFD490);
            void* (*go_getcomp)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x11E5734);
            void* mi_has = fld_p(*(void**)(g_base + 0x2C38CC0), 0x0);
            void* mi_get = fld_p(*(void**)(g_base + 0x2C24188), 0x0);
            void* mi_gc  = fld_p(*(void**)(g_base + 0x2BCF8B8), 0x0);
            void* lib    = fld_p(a0, 0x148);
            void* cont   = obj_ok(lib) ? lib_contents(lib, NULL) : NULL;
            void* kbase  = g_strnew("qb_theme_material_base");
            void* kstory = g_strnew("qb_theme_material");
            int hb = (obj_ok(cont) && obj_ok(mi_has)) ? dict_has(cont, kbase,  mi_has) : -1;
            int hs = (obj_ok(cont) && obj_ok(mi_has)) ? dict_has(cont, kstory, mi_has) : -1;
            flog("THEMESWAP lib=%p contents=%p hasBaseKey=%d hasStoryKey=%d mi=%p/%p/%p",
                 lib, cont, hb, hs, mi_has, mi_get, mi_gc);
            if (hs == 1 && obj_ok(mi_get) && obj_ok(mi_gc)) {
                void* go = dict_get(cont, kstory, mi_get);
                void* tm = obj_ok(go) ? go_getcomp(go, mi_gc) : NULL;
                flog("THEMESWAP storyPrefab=%p themeMaterial=%p (was %p)",
                     go, tm, fld_p(a0, 0x188));
                if (obj_ok(tm)) {
                    *(void**)((uintptr_t)a0 + 0x188) = tm;
                    flog("THEMESWAP _ThemeMaterial <- qb_theme_material");
                }
            }
        }
    );
#endif
    void* r = H[84].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT(
        void* (*obj_get_name)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x16A16A0);
        void* (*mat_get_shader)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x1B56338);
        void* (*rend_get_shared_mat)(void*,void*) =
            (void*(*)(void*,void*))(g_base + 0x16ADC78);
        void* (*comp_gic)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x11D45A4);
        void* tmat = fld_p(a0, 0x188);
        char theme[80]; char argn[80];
        if(!read_str(fld_p(a0,0x178), theme, sizeof theme)) strcpy(theme,"<null>");
        if(!read_str(obj_ok(a1)?obj_get_name(a1,NULL):NULL, argn, sizeof argn)) strcpy(argn,"<null>");
        flog("==FIXTERRAIN== builder=%p isUsersBase=%d theme='%s' go='%s' themeMat=%p "
             "lowEndMetallic=%.3f lowResMask=%p maskValues=%p",
             a0, obj_ok(a0) ? *(uint8_t*)((uintptr_t)a0+0x198) : -1, theme, argn, tmat,
             fld_f(tmat,0x18), fld_p(tmat,0x20), fld_p(tmat,0x28));
        // The whole point of running this on both boards: the base board's lighting all looks
        // healthy in isolation, so only the story board's numbers can say which of them is
        // actually abnormal. The base ToD reports IEM/PMREM/IEM8Bit/PMREM8Bit all null with
        // CubeMapIndex=-1 -- if the story ToD reports the same, indirect lighting is not the
        // difference and the shader family is; if the story ToD has real cubemaps, the base
        // terrain is a PBR surface with no indirect term, which is black.
        log_tod_lighting(obj_ok(a0) && *(uint8_t*)((uintptr_t)a0+0x198) ? "FT-BASE" : "FT-STORY");
        // Plain field reads first, generic call LAST: a fault inside PROTECT swallows the rest
        // of the block, and the previous attempt lost everything below this point (it passed a
        // singly-dereferenced GOT entry as the MethodInfo* and took the process down with it).
        // _TerrainPartitions@0x48 -> QuestMapTerrain.Partition { GameObject@0x10, Mesh@0x18,
        // Renderer MeshRenderer@0x20 } -- the renderer that actually draws the terrain, so its
        // sharedMaterial + shader answers the question with no generic call at all.
        void* tparts = fld_p(a0, 0x48);
        void* titems = fld_p(tparts, 0x10);
        int tn = list_count(tparts);
        for (int i = 0; i < tn && i < 3; i++) {
            void* part = obj_ok(titems) ? *(void**)((uintptr_t)titems + 0x20 + 8*i) : NULL;
            void* rend = fld_p(part, 0x20);
            void* rmat = obj_ok(rend) ? rend_get_shared_mat(rend,NULL) : NULL;
            void* rsh  = obj_ok(rmat) ? mat_get_shader(rmat,NULL) : NULL;
            char rmn[80]; char rsn[80];
            if(!read_str(obj_ok(rmat)?obj_get_name(rmat,NULL):NULL, rmn, sizeof rmn)) strcpy(rmn,"<null>");
            // read_str refuses anything longer than its buffer, and shader names are paths
            // ('EB/Terrain/...'), so give this one room and print the raw String* + length too
            // -- the terrain shader's name came back unreadable at 80 chars while the material
            // name on the same object read fine, and it matters whether that means "no name"
            // or just "name too long for the buffer".
            void* rshname = obj_ok(rsh) ? obj_get_name(rsh,NULL) : NULL;
            char rsnbig[300];
            if(!read_str(rshname, rsnbig, sizeof rsnbig)) strcpy(rsnbig,"<unreadable>");
            flog("FIXTERRAIN part[%d] rend=%p mat='%s' shaderNameStr=%p len=%d shader='%s'",
                 i, rend, rmn, rshname,
                 obj_ok(rshname) ? *(int32_t*)((uintptr_t)rshname+0x10) : -1, rsnbig);
            // Same three signals BASEDIAG collects, so the story board (which renders) can be
            // diffed field-for-field against the base board (which does not): the native
            // handles prove the assets actually loaded, and mainTexture/renderQueue say
            // whether the material is properly set up.
            int   (*mat_render_queue)(void*,void*) = (int(*)(void*,void*))(g_base + 0x1B56B6C);
            void* (*mat_main_tex)(void*,void*)     = (void*(*)(void*,void*))(g_base + 0x1B565F4);
            void* mtex = obj_ok(rmat) ? mat_main_tex(rmat,NULL) : NULL;
            char mtn[80];
            if(!read_str(obj_ok(mtex)?obj_get_name(mtex,NULL):NULL, mtn, sizeof mtn)) strcpy(mtn,"<null>");
            flog("FIXTERRAIN part[%d] matNative=%p shaderNative=%p renderQueue=%d "
                 "mainTex=%p '%s' texNative=%p",
                 i, fld_p(rmat,0x10), fld_p(rsh,0x10),
                 obj_ok(rmat) ? mat_render_queue(rmat,NULL) : -12345,
                 mtex, mtn, fld_p(mtex,0x10));
            // METALFIX. The base terrain draws with
            //   Hidden/PBR_EB_PLANAR_REFLECTION_ON__AO_NONE__BASE_TEX__EMISSIVE_NONE_
            //   _METALLIC_TOGGLE__MODE_BASIC__NORMAL_TEX__ROUGHNESS_TEX__EB_COMPOSITE_RMEAO_
            // i.e. the _METALLIC_TOGGLE and _ROUGHNESS_TEX variants are compiled IN, so the
            // shader samples _metallic_tex/_roughness_tex unconditionally -- but the probes
            // say both are unassigned (has=1, tex=0x0), as are _ao_tex and _emissive_tex.
            // The story's terrain material, by contrast, carries a real
            // _roughness_tex=qb_primordial_ground_r_nograss.
            // An unassigned texture property falls back to the shader's declared default, and
            // a "white" default means metallic = 1.0. A fully metallic surface has NO diffuse
            // term, which is exactly why the two lighting experiments changed nothing: KEYBOOST
            // (directional x6000) and SHFIX (flat SH ambient) both feed diffuse, and diffuse is
            // multiplied by (1 - metallic) = 0. All a metal can show is the PMREM specular
            // cubemap -- null on the base. That predicts precisely what we see: geometry that
            // depth-writes and renders pure black regardless of how much light it is given.
            // Binding an explicit black texture forces metallic = 0 and hands the surface its
            // diffuse term back. Texture2D.blackTexture @0x16B51F4 is static, so it takes only
            // the MethodInfo* argument.
#if METALFIX
            if (obj_ok(rmat) && g_strnew) {
                void* (*tex2d_black)(void*)      = (void*(*)(void*))(g_base + 0x16B51F4);
                void  (*mat_set_tex)(void*,void*,void*,void*) =
                    (void(*)(void*,void*,void*,void*))(g_base + 0x1B5682C);
                void* black = tex2d_black(NULL);
                void* pmet  = g_strnew("_metallic_tex");
                if (obj_ok(black) && obj_ok(pmet)) {
                    mat_set_tex(rmat, pmet, black, NULL);
                    flog("FIXTERRAIN part[%d] METALFIX _metallic_tex <- blackTexture=%p "
                         "native=%p", i, black, fld_p(black,0x10));
                } else {
                    flog("FIXTERRAIN part[%d] METALFIX FAILED black=%p prop=%p",
                         i, black, pmet);
                }
            }
#endif
            // KWFIX -- see the toggle block. Operates on rmat, the per-renderer material
            // INSTANCE that FixTerrain just assigned, so the change affects only the terrain.
#if KWFIX
            if (obj_ok(rmat) && g_strnew) {
                void  (*mat_disable_kw)(void*,void*,void*) =
                    (void(*)(void*,void*,void*))(g_base + 0x1B56C4C);
                void* (*mat_get_kws)(void*,void*) =
                    (void*(*)(void*,void*))(g_base + 0x1B56E1C);
                void* kw = g_strnew("EB_PLANAR_REFLECTION_ON");
                if (obj_ok(kw)) {
                    mat_disable_kw(rmat, kw, NULL);
                    void* kws = mat_get_kws(rmat, NULL);
                    flog("FIXTERRAIN part[%d] KWFIX disabled EB_PLANAR_REFLECTION_ON "
                         "keywordCount=%d", i,
                         obj_ok(kws) ? (int)*(int32_t*)((uintptr_t)kws+0x18) : -1);
                } else {
                    flog("FIXTERRAIN part[%d] KWFIX FAILED kw=%p", i, kw);
                }
            }
#endif
            // TEXFIX -- see the toggle block. Table-driven so the per-slot neutral value stays
            // next to its property name; white for the maps that scale light, black for
            // metallic (which scales the diffuse term by 1-metallic and is therefore inverted).
#if TEXFIX
            if (obj_ok(rmat) && g_strnew) {
                void* (*tex2d_white)(void*) = (void*(*)(void*))(g_base + 0x16B51C0);
                void* (*tex2d_black)(void*) = (void*(*)(void*))(g_base + 0x16B51F4);
                void  (*mat_set_tex)(void*,void*,void*,void*) =
                    (void(*)(void*,void*,void*,void*))(g_base + 0x1B5682C);
                void* white = tex2d_white(NULL);
                void* black = tex2d_black(NULL);
                for (int t = 0; t < 4; t++) {
                    void* tex = TF_WHITE[t] ? white : black;
                    void* pn  = g_strnew(TF_NAME[t]);
                    if (obj_ok(tex) && obj_ok(pn)) {
                        mat_set_tex(rmat, pn, tex, NULL);
                        flog("FIXTERRAIN part[%d] TEXFIX %-15s <- %s native=%p",
                             i, TF_NAME[t], TF_WHITE[t] ? "white" : "black", fld_p(tex,0x10));
                    } else {
                        flog("FIXTERRAIN part[%d] TEXFIX %-15s FAILED tex=%p prop=%p",
                             i, TF_NAME[t], tex, pn);
                    }
                }
            }
#endif
            // NORMFIX -- see the toggle block. Runs alongside TEXFIX so the surface has neutral
            // AO/roughness/metallic at the same time: if the vertex normal is the missing piece
            // there is then nothing else left multiplying the result to zero.
#if NORMFIX
            if (obj_ok(rmat) && g_strnew) {
                void  (*mat_disable_kw2)(void*,void*,void*) =
                    (void(*)(void*,void*,void*))(g_base + 0x1B56C4C);
                void* (*mat_get_kws2)(void*,void*) =
                    (void*(*)(void*,void*))(g_base + 0x1B56E1C);
                void* nkw = g_strnew("_NORMAL_TEX");
                if (obj_ok(nkw)) {
                    mat_disable_kw2(rmat, nkw, NULL);
                    void* kws = mat_get_kws2(rmat, NULL);
                    flog("FIXTERRAIN part[%d] NORMFIX disabled _NORMAL_TEX keywordCount=%d",
                         i, obj_ok(kws) ? (int)*(int32_t*)((uintptr_t)kws+0x18) : -1);
                } else {
                    flog("FIXTERRAIN part[%d] NORMFIX FAILED kw=%p", i, nkw);
                }
            }
#endif
        }
        // Now the builder's own lookup: two derefs off the GOT, exactly as @0xB65060-0xB65070
        // (x9 = *(g_base+0x2C313D0); x1 = *x9).
        void* migot = *(void**)(g_base + 0x2C313D0);
        void* mi    = fld_p(migot, 0x0);            // MethodInfo* for GetComponentInChildren<Renderer>
        flog("FIXTERRAIN gicMethodInfo=%p", mi);
        void* trend = (obj_ok(tmat) && obj_ok(mi)) ? comp_gic(tmat, mi) : NULL;
        void* tm    = obj_ok(trend) ? rend_get_shared_mat(trend, NULL) : NULL;
        void* tsh   = obj_ok(tm) ? mat_get_shader(tm, NULL) : NULL;
        char tmn2[80]; char tsn2[80];
        if(!read_str(obj_ok(tm)?obj_get_name(tm,NULL):NULL, tmn2, sizeof tmn2)) strcpy(tmn2,"<null>");
        if(!read_str(obj_ok(tsh)?obj_get_name(tsh,NULL):NULL, tsn2, sizeof tsn2)) strcpy(tsn2,"<null>");
        flog("FIXTERRAIN themeRend=%p appliedMat='%s' shader='%s'", trend, tmn2, tsn2);
        // The control run settled it: the STORY theme hands the terrain
        // 'Hidden/PBRTerrain_BASE_EB_EMISSIVE_NO_PULSE' (a dedicated terrain shader that reads
        // the vertex colours / UV3 / UV4 FixTerrain bakes) and renders, while the BASE theme
        // hands it 'Hidden/PBR_EB_..._BASE_TEX__NORMAL_TEX__ROUGHNESS_TEX...' -- a generic
        // object shader that wants texture maps the terrain material has none of, so it shades
        // black. GetComponentInChildren returns the FIRST match in a depth-first walk and
        // skips inactive objects, so the likeliest explanation is that the base theme prefab
        // has extra children (its bundle carries Animator/AnimationClip/SkinnedMeshRenderer
        // classes the story one does not) and the terrain renderer is no longer first.
        // Enumerate every renderer under the theme material to find out whether a PBRTerrain
        // material is present but simply not the one being picked.
        void* (*comp_get_go)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x1B4BD28);
        void* (*go_gcic)(void*,void*)     = (void*(*)(void*,void*))(g_base + 0x11E5B70);
        int   (*go_active_h)(void*,void*) = (int(*)(void*,void*))(g_base + 0x1B50D38);
        void* tgo = obj_ok(tmat) ? comp_get_go(tmat, NULL) : NULL;
        void* gcicmi = fld_p(*(void**)(g_base + 0x2C33E58), 0x0);  // <Renderer> MethodInfo
        void* rends = (obj_ok(tgo) && obj_ok(gcicmi)) ? go_gcic(tgo, gcicmi) : NULL;
        int rn = obj_ok(rends) ? (int)*(int32_t*)((uintptr_t)rends + 0x18) : -1;
        flog("FIXTERRAIN themeGO=%p rendererCount=%d", tgo, rn);
        for (int k = 0; k < rn && k < 12; k++) {
            void* rr = *(void**)((uintptr_t)rends + 0x20 + 8*k);
            if (!obj_ok(rr)) { flog("FIXTERRAIN  rend[%d]=<null>", k); continue; }
            void* rgo = comp_get_go(rr, NULL);
            void* rm  = rend_get_shared_mat(rr, NULL);
            void* rs  = obj_ok(rm) ? mat_get_shader(rm, NULL) : NULL;
            char gname[80]; char mname[80]; char sname[300];
            if(!read_str(obj_ok(rgo)?obj_get_name(rgo,NULL):NULL, gname, sizeof gname)) strcpy(gname,"<null>");
            if(!read_str(obj_ok(rm)?obj_get_name(rm,NULL):NULL, mname, sizeof mname)) strcpy(mname,"<null>");
            if(!read_str(obj_ok(rs)?obj_get_name(rs,NULL):NULL, sname, sizeof sname)) strcpy(sname,"<null>");
            flog("FIXTERRAIN  rend[%d] go='%s' active=%d mat='%s' shader='%s'",
                 k, gname, obj_ok(rgo) ? go_active_h(rgo,NULL) : -1, mname, sname);
            // Which texture slots does this material actually have, and are any of them
            // filled? HasProperty says the slot exists on the shader; a non-null GetTexture
            // says an asset is bound to it.
            int   (*mat_has_prop)(void*,void*,void*) =
                (int(*)(void*,void*,void*))(g_base + 0x1B56B10);
            void* (*mat_get_tex)(void*,void*,void*) =
                (void*(*)(void*,void*,void*))(g_base + 0x1B56704);
            flog("FIXTERRAIN   probing textures mat=%p strnew=%p", rm, (void*)g_strnew);
            if (obj_ok(rm) && g_strnew) {
                for (unsigned t = 0; t < sizeof(TEXPROPS)/sizeof(TEXPROPS[0]); t++) {
                    void* pn = g_strnew(TEXPROPS[t]);
                    if (!obj_ok(pn)) { flog("FIXTERRAIN   prop %s <strnew failed>", TEXPROPS[t]); continue; }
                    int has = mat_has_prop(rm, pn, NULL) & 1;
                    void* tx = has ? mat_get_tex(rm, pn, NULL) : NULL;
                    char txn[80];
                    if(!read_str(obj_ok(tx)?obj_get_name(tx,NULL):NULL, txn, sizeof txn)) strcpy(txn,"<null>");
                    flog("FIXTERRAIN   prop %-22s has=%d tex=%p native=%p '%s'",
                         TEXPROPS[t], has, tx, fld_p(tx,0x10), txn);
                }
            }
            // The shader variant is baked into the shader NAME here (Hidden/PBR_EB_..._ON__...),
            // which is EB's stripped-variant naming, so the material's runtime keyword list is
            // a separate thing worth seeing: it says which branches the material itself asks
            // for. get_color reads the shader's _Color/_color tint -- a black tint on a
            // BASE_TEX shader would explain a black surface all by itself, with no missing
            // asset involved.
            void* (*mat_keywords)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x1B56E1C);
            COL4 (*mat_get_color)(void*,void*) = (COL4(*)(void*,void*))(g_base + 0x1B563C8);
            if (obj_ok(rm)) {
                COL4 c = mat_get_color(rm, NULL);
                void* kw = mat_keywords(rm, NULL);
                int kn = obj_ok(kw) ? (int)*(int32_t*)((uintptr_t)kw + 0x18) : -1;
                flog("FIXTERRAIN   color=(%.3f,%.3f,%.3f,%.3f) keywordCount=%d",
                     c.r, c.g, c.b, c.a, kn);
                float (*mat_get_float)(void*,void*,void*) =
                    (float(*)(void*,void*,void*))(g_base + 0x1B57610);
                COL4 (*mat_get_colorn)(void*,void*,void*) =
                    (COL4(*)(void*,void*,void*))(g_base + 0x1B564A8);
                for (unsigned t = 0; t < sizeof(FLOATPROPS)/sizeof(FLOATPROPS[0]); t++) {
                    void* pn = g_strnew(FLOATPROPS[t]);
                    if (!obj_ok(pn)) continue;
                    int has = mat_has_prop(rm, pn, NULL) & 1;
                    flog("FIXTERRAIN   f %-20s has=%d val=%.4f", FLOATPROPS[t], has,
                         has ? mat_get_float(rm, pn, NULL) : -999.0f);
                }
                for (unsigned t = 0; t < sizeof(COLORPROPS)/sizeof(COLORPROPS[0]); t++) {
                    void* pn = g_strnew(COLORPROPS[t]);
                    if (!obj_ok(pn)) continue;
                    int has = mat_has_prop(rm, pn, NULL) & 1;
                    COL4 cc; cc.r=cc.g=cc.b=cc.a=-999.0f;
                    if (has) cc = mat_get_colorn(rm, pn, NULL);
                    flog("FIXTERRAIN   c %-20s has=%d val=(%.3f,%.3f,%.3f,%.3f)",
                         COLORPROPS[t], has, cc.r, cc.g, cc.b, cc.a);
                }
                for (int q = 0; q < kn && q < 16; q++) {
                    char kb[160];
                    if(!read_str(*(void**)((uintptr_t)kw + 0x20 + 8*q), kb, sizeof kb))
                        strcpy(kb,"<unreadable>");
                    flog("FIXTERRAIN   keyword[%d] '%s'", q, kb);
                }
            }
        }
    );
    return r;
}
// slot 85 PRINIT: EBPlanarReflectionManager.Init(this=a0). Dump the quality actually chosen
// and the render targets it allocated. Fields: _Config@0x18 (Quality@0x10, ClearMode@0x18,
// UseReplacementShaders@0x30), _ReflectionCamera@0x20, _Color0@0x48, _Depth@0x70,
// _ReflectionTextureProperty@0x40, _setup@0x81, CurrentQuality@0x84.
void* hook_85(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[85].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT(
        void* cfg = fld_p(a0, 0x18);
        flog("PRINIT this=%p currentQuality=%d cfgQuality=%d clearMode=%d replShaders=%d "
             "reflCam=%p color0=%p depth=%p texProp=%d setup=%d paused=%d",
             a0,
             obj_ok(a0)  ? *(int32_t*)((uintptr_t)a0+0x84)  : -999,
             obj_ok(cfg) ? *(int32_t*)((uintptr_t)cfg+0x10) : -999,
             obj_ok(cfg) ? *(int32_t*)((uintptr_t)cfg+0x18) : -999,
             obj_ok(cfg) ? *(uint8_t*)((uintptr_t)cfg+0x30) : -1,
             fld_p(a0,0x20), fld_p(a0,0x48), fld_p(a0,0x70),
             obj_ok(a0) ? *(int32_t*)((uintptr_t)a0+0x40) : -999,
             obj_ok(a0) ? *(uint8_t*)((uintptr_t)a0+0x81) : -1,
             obj_ok(a0) ? *(uint8_t*)((uintptr_t)a0+0x80) : -1);
    );
    return r;
}
// slot 86 PRRENDER: EBPlanarReflectionManager.Render. Runs per frame when reflections are on,
// so log only the first call -- its presence or absence is the whole signal. It DOES fire, at
// quality High: the previous session's "planar reflections never initialise" reading came
// from a build where slots 85/86 were listed in the H table but never added to the
// function-pointer array, so the hooks were simply not installed. What is odd is that _Color0
// reads null on entry while _Depth is non-null, so log the whole render-target set again
// after the original runs -- if Render allocates _Color0 lazily this is a non-issue, and if
// it stays null the terrain is sampling a reflection texture that was never produced.
static volatile int g_prrender_logged = 0;
void* hook_86(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    int first = !g_prrender_logged;
    if (first) {
        g_prrender_logged = 1;
        PROTECT(
            flog("PRRENDER pre  this=%p currentQuality=%d color0=%p paused=%d",
                 a0,
                 obj_ok(a0) ? *(int32_t*)((uintptr_t)a0+0x84) : -999,
                 fld_p(a0,0x48),
                 obj_ok(a0) ? *(uint8_t*)((uintptr_t)a0+0x80) : -1);
        );
    }
    void* r = H[86].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    if (first) {
        PROTECT(
            // _Color0@0x48 _Color1@0x50 _Color2@0x58 _Color3@0x60 _Color3Blit@0x68 _Depth@0x70
            flog("PRRENDER post color0=%p color1=%p color2=%p color3=%p blit=%p depth=%p "
                 "replShader=%p texProp=%d",
                 fld_p(a0,0x48), fld_p(a0,0x50), fld_p(a0,0x58), fld_p(a0,0x60),
                 fld_p(a0,0x68), fld_p(a0,0x70), fld_p(a0,0x78),
                 obj_ok(a0) ? *(int32_t*)((uintptr_t)a0+0x40) : -999);
        );
    }
    return r;
}
// slot 87 PRSETUP: EBPlanarReflectionManager.Setup(this=a0).
void* hook_87(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[87].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT(
        void* cfg = fld_p(a0, 0x18);
        flog("PRSETUP this=%p cfg=%p cfgQuality=%d currentQuality=%d setup=%d reflCam=%p",
             a0, cfg,
             obj_ok(cfg) ? *(int32_t*)((uintptr_t)cfg+0x10) : -999,
             obj_ok(a0)  ? *(int32_t*)((uintptr_t)a0+0x84)  : -999,
             obj_ok(a0)  ? *(uint8_t*)((uintptr_t)a0+0x81)  : -1,
             fld_p(a0,0x20));
    );
    return r;
}
// slot 88 PRCONFIG: PerformanceManager.LoadPlanarReflectionConfig(this=a0, ref Config=a1).
// a1 is a byref, so the Config object is one dereference away (the method itself does
// `ldr x21,[x19]` at 0xDA82F8 before writing Quality at +0x10). The return value in w0 is the
// bool that tells EBSetup whether a config was produced at all.
void* hook_88(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[88].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT(
        void* cfg = obj_ok(a1) ? *(void**)a1 : NULL;
        flog("PRCONFIG ret=%d cfg=%p quality=%d clearMode=%d replShaders=%d clipOffset=%.3f",
             (int)(uintptr_t)r & 1, cfg,
             obj_ok(cfg) ? *(int32_t*)((uintptr_t)cfg+0x10) : -999,
             obj_ok(cfg) ? *(int32_t*)((uintptr_t)cfg+0x18) : -999,
             obj_ok(cfg) ? *(uint8_t*)((uintptr_t)cfg+0x30) : -1,
             fld_f(cfg, 0x2C));
    );
    return r;
}
// slot 45 HEROBASE: BCGHeroBase..ctor(this=a0, IDictionary=a1). Bracket the ctor with
// g_inhb so slots 5/6/8/53/54/55 tag every field key read inside it as "HB <tag> <key>".
// One ==HEROBASE== marker pair per parsed (blueprint,rank) BCGHeroBase entry.
void* hook_45(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT( flog("==HEROBASE== begin"); );
    g_inhb = 1;
    void* r = H[45].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    g_inhb = 0;
    PROTECT( flog("==HEROBASE== end"); );
    return r;
}
// Lazily build the shared empty string[] (an Il2CppArray that is a valid IEnumerable<string>).
// Must be called on the il2cpp/managed thread (both callers below are). String class is read
// off a freshly-made il2cpp string (its Il2CppObject.klass).
static void ensure_empty_tags(void){
    if (g_empty_tags || !g_arraynew || !g_strnew) return;
    void* s = g_strnew("");
    if (s) { void* strclass = *(void**)s; if (strclass) g_empty_tags = g_arraynew(strclass, 0); }
}
// Fill BCGBlueprintBase.Tags (List<string> @0xB8) with the shared empty string[] when null.
static void fix_blueprint_tags(void* bpv){
    uintptr_t bp = (uintptr_t)bpv;
    if (!g_empty_tags || bp < 0x100000 || (bp & 7)) return;
    void** tags = (void**)(bp + 0xB8);
    if (*tags == NULL) *tags = g_empty_tags;
}
// slot 13 ==BP==: BCGBlueprintBase..ctor(this=a0, IDictionary=a1). Run the original ctor,
// then fill the never-parsed Tags field so the login-parsed blueprints carry a non-null Tags
// (helps any path that reads Tags directly). The offline JSON has no `tags` key (confirmed via
// the ==BP== field-reader log), so Tags would otherwise stay null forever.
void* hook_13(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[13].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT({
        ensure_empty_tags();
        fix_blueprint_tags(a0);
        if (a0 && obj_ok(a0)) {
            int32_t* p_rarity = (int32_t*)((char*)a0 + 0x64);
            if (*p_rarity <= 0) *p_rarity = 5;
        }
    });
    return r;
}
#include "bot_info.h"

static int g_last_enemy_pi = 3000;
static float g_last_enemy_hp = 50000.0f;
static float g_last_enemy_atk = 2500.0f;

static void calc_enemy_stats_all(const char* bid, int rank, int level, float* out_hp, float* out_atk, int* out_pi, float* out_crit_chance, float* out_crit_damage) {
    int hp = 42000, atk = 2300, rating = 44300;
    float crit_chance = 0.16f, crit_damage = 1.50f;
    if (bid && *bid) {
        for (int i = 0; i < NUM_ENEMY_STATS; i++) {
            if (strcmp(ENEMY_STATS[i].id, bid) == 0) {
                hp = ENEMY_STATS[i].hp;
                atk = ENEMY_STATS[i].atk;
                rating = ENEMY_STATS[i].rating;
                crit_chance = ENEMY_STATS[i].crit_chance;
                crit_damage = ENEMY_STATS[i].crit_damage;
                break;
            }
        }
    }
    if (out_hp) *out_hp = (float)hp;
    if (out_atk) *out_atk = (float)atk;
    if (out_pi) *out_pi = rating;
    if (out_crit_chance) *out_crit_chance = crit_chance;
    if (out_crit_damage) *out_crit_damage = crit_damage;
}

static int calc_enemy_rating(const char* bid, int rank, int level) {
    float hp_f = 42000.0f, atk_f = 2300.0f;
    int pi = 0;
    calc_enemy_stats_all(bid, rank, level, &hp_f, &atk_f, &pi, NULL, NULL);
    if (g_current_is_10x_challenge) {
        float mult = tftf_get_challenge_hp_multiplier();
        if (mult <= 0.05f) mult = 1.0f;
        float atk_mult = (mult <= 1.5f) ? 0.8f : ((mult >= 9.0f) ? 1.25f : 1.0f);
        hp_f *= mult;
        atk_f *= atk_mult;
        pi = (int)(hp_f + atk_f) / 20;
    }
    return pi;
}

static float g_combat_enemy_mana_gain = 0.5f;
static float g_combat_player_mana_gain = 1.0f;
static float g_combat_player_crit_mult = 0.0f;

static void load_combat_tuning_config(void) {
    // Purge any residual hot-reload files from storage to prevent stale config override
    unlink("/data/data/com.kabam.bigrobot/files/sp3_timings.json");
    unlink("/sdcard/Download/sp3_timings.json");
    unlink("/sdcard/Android/media/com.kabam.bigrobot/sp3_timings.json");
    unlink("/storage/emulated/0/Download/sp3_timings.json");
    unlink("/data/local/tmp/sp3_timings.json");

    // Load from APK in-app Payload @sp3_timings
    size_t payload_len = 0;
    const unsigned char* pdata = tftf_payload_lookup("@sp3_timings", &payload_len);
    if (pdata && payload_len > 10) {
        char* buf = (char*)malloc(payload_len + 1);
        if (buf) {
            memcpy(buf, pdata, payload_len);
            buf[payload_len] = 0;
            const char* p_enemy = strstr(buf, "\"enemy_mana_gain\"");
            if (p_enemy) {
                const char* colon = strchr(p_enemy, ':');
                if (colon) {
                    float val = 0.5f;
                    if (sscanf(colon + 1, "%f", &val) == 1 && val >= 0.0f && val <= 10.0f) {
                        g_combat_enemy_mana_gain = val;
                    }
                }
            }
            const char* p_player = strstr(buf, "\"player_mana_gain\"");
            if (p_player) {
                const char* colon = strchr(p_player, ':');
                if (colon) {
                    float val = 1.0f;
                    if (sscanf(colon + 1, "%f", &val) == 1 && val >= 0.0f && val <= 10.0f) {
                        g_combat_player_mana_gain = val;
                    }
                }
            }
            const char* p_crit = strstr(buf, "\"player_crit_mult\"");
            if (p_crit) {
                const char* colon = strchr(p_crit, ':');
                if (colon) {
                    float val = 1.5f;
                    if (sscanf(colon + 1, "%f", &val) == 1 && val >= 1.0f && val <= 10.0f) {
                        g_combat_player_crit_mult = val;
                    }
                }
            }
            free(buf);
        }
    }

    tftf_reload_user_settings();
    g_combat_enemy_mana_gain = tftf_get_enemy_mana_gain();
}

// slot 56 FIXFIGHT: PlayerAttributes.Init(this=a0, owner=a1, manager=a2, fighterData=a3,
// opponentFighterData=a4). At dac178 it does `new HashSet<string>(this._blueprint.Tags)` and
// throws ArgumentNullException when Tags is null -> "unknown error" as the fight loads. The
// combat FighterData.Blueprint is NOT always the login-parsed instance the slot-13 hook fixed,
// so patch the ACTUAL fighters' blueprints here: fighterData.Blueprint (fd+0x40) and
// opponentFighterData.Blueprint. This is the fix that lets the FTE intro fight start.
static inline int class_beats(int c1, int c2) {
    int a = c1 & 0x3F;
    int b = c2 & 0x3F;
    if (a == 2 && b == 1) return 1;   // tact beats braw
    if (a == 1 && b == 16) return 1;  // braw beats warr
    if (a == 16 && b == 4) return 1;  // warr beats scou
    if (a == 4 && b == 32) return 1;  // scou beats tech
    if (a == 32 && b == 8) return 1;  // tech beats demo
    if (a == 8 && b == 2) return 1;   // demo beats tact
    return 0;
}

void* hook_56(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT({
        ensure_empty_tags();
        uintptr_t fd = (uintptr_t)a3;
        uintptr_t ofd = (uintptr_t)a4;
        void* bp1 = (fd>=0x100000 && !(fd&7)) ? *(void**)(fd + 0x40) : 0;
        void* bp2 = (ofd>=0x100000 && !(ofd&7)) ? *(void**)(ofd + 0x40) : 0;
        void* t1a = (bp1 && ((uintptr_t)bp1>=0x100000) && !((uintptr_t)bp1&7)) ? *(void**)((uintptr_t)bp1+0xB8) : (void*)-1;
        void* t2a = (bp2 && ((uintptr_t)bp2>=0x100000) && !((uintptr_t)bp2&7)) ? *(void**)((uintptr_t)bp2+0xB8) : (void*)-1;
        fix_blueprint_tags(bp1);
        fix_blueprint_tags(bp2);
        if (bp1 && ((uintptr_t)bp1>=0x100000) && !((uintptr_t)bp1&7)) {
            int32_t* r1 = (int32_t*)((char*)bp1 + 0x64);
            if (*r1 <= 0) *r1 = 5;
        }
        if (bp2 && ((uintptr_t)bp2>=0x100000) && !((uintptr_t)bp2&7)) {
            int32_t* r2 = (int32_t*)((char*)bp2 + 0x64);
            if (*r2 <= 0) *r2 = 5;
        }
        void* t1b = (bp1 && ((uintptr_t)bp1>=0x100000) && !((uintptr_t)bp1&7)) ? *(void**)((uintptr_t)bp1+0xB8) : (void*)-1;
        void* t2b = (bp2 && ((uintptr_t)bp2>=0x100000) && !((uintptr_t)bp2&7)) ? *(void**)((uintptr_t)bp2+0xB8) : (void*)-1;
        char id1[80]; char id2[80]; id1[0]=id2[0]=0;
        if(!read_str(fld_p(bp1,0x10),id1,sizeof id1)) strcpy(id1,"<null>");
        if(!read_str(fld_p(bp2,0x10),id2,sizeof id2)) strcpy(id2,"<null>");
        void* at1=fld_p((void*)fd,0x30); void* at2=fld_p((void*)ofd,0x30);
        void* ch1=fld_p((void*)fd,0x38); void* ch2=fld_p((void*)ofd,0x38);
        int player_idx = obj_ok(a1) ? *(int32_t*)((uintptr_t)a1+0xF4) : -1;
        if (fd >= 0x100000 && !(fd & 7)) {
            int32_t *sig1 = (int32_t*)((char*)fd + 0x48);
            if (*sig1 <= 0) *sig1 = (player_idx == 1) ? 20 : 100;
        }
        if (ofd >= 0x100000 && !(ofd & 7)) {
            int32_t *sig2 = (int32_t*)((char*)ofd + 0x48);
            if (*sig2 <= 0) *sig2 = (player_idx == 1) ? 100 : 20;
        }
        if (player_idx == 0 || (player_idx != 1 && g_p0_controller == NULL)) {
            g_p0_controller = a1;
            strncpy(g_p0_bot_id, id1, sizeof(g_p0_bot_id) - 1);
            g_p0_bot_id[sizeof(g_p0_bot_id) - 1] = 0;
            if (id2[0] && strcmp(id2, "<null>") != 0 && !g_p1_bot_id[0]) {
                strncpy(g_p1_bot_id, id2, sizeof(g_p1_bot_id) - 1);
                g_p1_bot_id[sizeof(g_p1_bot_id) - 1] = 0;
            }
        } else if (player_idx == 1) {
            g_p1_controller = a1;
            strncpy(g_p1_bot_id, id1, sizeof(g_p1_bot_id) - 1);
            g_p1_bot_id[sizeof(g_p1_bot_id) - 1] = 0;
        }
        g_enemy_power_leak_end_ms = 0;
        g_p0_power_lock_end_ms = 0;
        g_p0_power_lock_mana = 0.0f;
        g_p1_power_lock_end_ms = 0;
        g_p1_power_lock_mana = 0.0f;
        g_p0_prowl_charging = 0;
        g_p0_prowl_charge_start_ms = 0;
        g_p0_prowl_charge_stacks = 0;
        g_p0_prowl_melee_buff_end_ms = 0;
        g_p0_prowl_melee_buff_stacks = 0;
        g_p1_prowl_charging = 0;
        g_p1_prowl_charge_start_ms = 0;
        g_p1_prowl_charge_stacks = 0;
        g_p1_prowl_melee_buff_end_ms = 0;
        g_p1_prowl_melee_buff_stacks = 0;
        load_combat_tuning_config();
        int32_t cur_hp = (at1 && obj_ok(at1)) ? *(int32_t*)((char*)at1 + 0x2C) : 0;
        if (player_idx == 1 || (player_idx != 0 && cur_hp <= 0)) {
            float hp_f = 50000.0f;
            float atk_f = 2500.0f;
            int pi = 3000;
            float enemy_cc = 0.14f, enemy_cd = 1.50f;
            float player_cc = 0.14f, player_cd = 1.50f;
            calc_enemy_stats_all(id1, 5, 50, &hp_f, &atk_f, &pi, &enemy_cc, &enemy_cd);
            calc_enemy_stats_all(id2, 5, 50, NULL, NULL, NULL, &player_cc, &player_cd);
            if (g_current_is_10x_challenge) {
                float mult = tftf_get_challenge_hp_multiplier();
                if (mult <= 0.05f) mult = 1.0f;
                float atk_mult = (mult <= 1.5f) ? 0.8f : ((mult >= 9.0f) ? 1.25f : 1.0f);
                hp_f *= mult;
                atk_f *= atk_mult;
                pi = (int)(hp_f + atk_f) / 20;
            }
            float enemy_hp_ratio = 1.0f;
            if (!tftf_quest_is_leisure() && !tftf_pvp_is_active() && tftf_quest_has_pending_enemy()) {
                enemy_hp_ratio = tftf_quest_get_pending_enemy_hp_ratio();
                if (enemy_hp_ratio < 0.05f) enemy_hp_ratio = 0.05f;
                if (enemy_hp_ratio > 1.0f) enemy_hp_ratio = 1.0f;
            }
            int32_t hp = (int32_t)hp_f;
            int32_t atk = (int32_t)atk_f;
            g_last_enemy_pi = pi;
            g_last_enemy_hp = hp_f;
            g_last_enemy_atk = atk_f;
            if (at1 && obj_ok(at1)) {
                *(int32_t*)((char*)at1 + 0x28) = 3;     // SpecialAttackCount (3 bars capacity)
                *(int32_t*)((char*)at1 + 0x2C) = hp;    // HPMax
                *(int32_t*)((char*)at1 + 0x30) = hp;    // HPMaxBase
                *(float*)  ((char*)at1 + 0x34) = enemy_hp_ratio;  // HP (normalized)
                *(int32_t*)((char*)at1 + 0x38) = atk;   // Attack
                *(int32_t*)((char*)at1 + 0x3C) = atk;   // AttackBase
                *(float*)  ((char*)at1 + 0x40) = 0.0f;  // Armor
                *(float*)  ((char*)at1 + 0x44) = enemy_cc;  // Enemy CritChance from database
                *(float*)  ((char*)at1 + 0x48) = enemy_cd;  // Enemy CritDamage from database
                *(float*)  ((char*)at1 + 0x50) = 0.5f;  // BlockProficiency
                *(float*)  ((char*)at1 + 0x54) = 1.0f;  // Dynamic enemy mana gain rate (baseline 1.0)
                *(int32_t*)((char*)at1 + 0x58) = 0;     // ManaStart = 0
            }
            if (at2 && obj_ok(at2)) {
                *(int32_t*)((char*)at2 + 0x58) = 0;     // Player ManaStart = 0
                *(float*)  ((char*)at2 + 0x44) = player_cc; // Player CritChance from database
                *(float*)  ((char*)at2 + 0x48) = player_cd; // Player CritDamage from database
                *(float*)  ((char*)at2 + 0x54) = 1.0f; // Dynamic player mana gain rate (baseline 1.0)
            }
            if (ch1 && obj_ok(ch1)) {
                *(int32_t*)((char*)ch1 + 0x28) = 3;     // NumSpecials
                *(int32_t*)((char*)ch1 + 0x2C) = hp;
                *(int32_t*)((char*)ch1 + 0x30) = hp;
                *(float*)  ((char*)ch1 + 0x34) = enemy_hp_ratio;
                *(int32_t*)((char*)ch1 + 0x38) = atk;
                *(int32_t*)((char*)ch1 + 0x3C) = atk;
                *(float*)  ((char*)ch1 + 0x48) = enemy_cd;  // Enemy CritDamage multiplier
                *(float*)  ((char*)ch1 + 0x58) = 1.0f;  // HP multiplier in CharacterData
            }
            if (ch2 && obj_ok(ch2)) {
                *(float*)((char*)ch2 + 0x48) = player_cd;
            }
            LOG("FIXFIGHT_STATS: player=%d bp=%s filled hp=%d (ratio=%.2f) atk=%d pi=%d crit_chance=%.2f crit_damage=%.2f enemy_mana_gain=%.2f challenge_mult=%.1f",
                 player_idx, id1, hp, enemy_hp_ratio, atk, pi, enemy_cc, enemy_cd, g_combat_enemy_mana_gain, tftf_get_challenge_hp_multiplier());
        } else if (player_idx == 0) {
            float player_cc = 0.16f, player_cd = 1.50f;
            float enemy_cc = 0.16f, enemy_cd = 1.50f;
            calc_enemy_stats_all(id1, 5, 50, NULL, NULL, NULL, &player_cc, &player_cd);
            calc_enemy_stats_all(id2, 5, 50, NULL, NULL, NULL, &enemy_cc, &enemy_cd);
            if (at1 && obj_ok(at1)) {
                *(float*)((char*)at1 + 0x44) = player_cc;                 // Player 0 CritChance from database
                *(float*)((char*)at1 + 0x48) = player_cd;                 // Player 0 CritDamage from database
                const char* cur_qid = tftf_quest_get_current_qid();
                int is_fembots = (cur_qid && strcmp(cur_qid, "1.1.6") == 0);
                if (is_fembots) {
                    *(float*)  ((char*)at1 + 0x54) = 0.0f; // ManaGainRate = 0 (攻击/受击不涨气)
                    *(int32_t*)((char*)at1 + 0x58) = 0;    // ManaStart = 0
                    *(int32_t*)((char*)at1 + 0x28) = 0;    // SpecialAttackCount = 0 (大招槽数量归零/锁定)
                    flog("FIXFIGHT: Fembots (1.1.6) disabled player special attacks and mana gain!");
                } else {
                    *(float*)((char*)at1 + 0x54) = 1.0f; // Dynamic player mana gain rate (baseline 1.0)
                }
                if (!tftf_quest_is_leisure() && !tftf_pvp_is_active()) {
                    float hp_ratio = tftf_quest_get_hero_hp_ratio_by_bid(id1);
                    if (hp_ratio > 1.0f) hp_ratio = 1.0f;
                    if (hp_ratio <= 0.0f) hp_ratio = 0.0f;
                    *(float*)((char*)at1 + 0x34) = hp_ratio;
                    if (hp_ratio <= 0.0f) {
                        *(int32_t*)((char*)at1 + 0x2C) = 0;
                    }
                } else {
                    float cur_norm_hp = *(float*)((char*)at1 + 0x34);
                    if (cur_norm_hp <= 0.0f || cur_hp <= 0) {
                        flog("FIXFIGHT: reviving Player 0 HP from %f (max=%d) to 1.0f", cur_norm_hp, cur_hp);
                        *(float*)((char*)at1 + 0x34) = 1.0f;
                        if (cur_hp <= 0) {
                            *(int32_t*)((char*)at1 + 0x2C) = 50000;
                            *(int32_t*)((char*)at1 + 0x30) = 50000;
                        }
                    }
                }
                float bp = *(float*)((char*)at1 + 0x50);
                if (bp <= 0.0f || bp > 1.0f) {
                    *(float*)((char*)at1 + 0x50) = 0.5f;
                }
            }
            if (at2 && obj_ok(at2)) {
                *(float*)((char*)at2 + 0x44) = enemy_cc;                  // Enemy CritChance from database
                *(float*)((char*)at2 + 0x48) = enemy_cd;                  // Enemy CritDamage from database
                *(float*)((char*)at2 + 0x54) = 1.0f; // Enemy mana gain rate (baseline 1.0)
            }
            if (ch1 && obj_ok(ch1)) {
                const char* cur_qid = tftf_quest_get_current_qid();
                int is_fembots = (cur_qid && strcmp(cur_qid, "1.1.6") == 0);
                if (is_fembots) {
                    *(int32_t*)((char*)ch1 + 0x28) = 0; // NumSpecials = 0
                }
                if (!tftf_quest_is_leisure() && !tftf_pvp_is_active()) {
                    float hp_ratio = tftf_quest_get_hero_hp_ratio_by_bid(id1);
                    if (hp_ratio > 1.0f) hp_ratio = 1.0f;
                    if (hp_ratio <= 0.0f) hp_ratio = 0.0f;
                    *(float*)((char*)ch1 + 0x34) = hp_ratio;
                } else {
                    if (*(float*)((char*)ch1 + 0x34) <= 0.0f) {
                        *(float*)((char*)ch1 + 0x34) = 1.0f;
                    }
                }
                *(float*)((char*)ch1 + 0x48) = player_cd;                 // Player CritDamage multiplier
                *(float*)((char*)ch1 + 0x58) = 1.0f;
            }
            if (ch2 && obj_ok(ch2)) {
                *(float*)((char*)ch2 + 0x48) = enemy_cd;
            }
            LOG("FIXFIGHT_STATS: player=0 bp=%s set crit_chance=%.2f crit_damage=%.2f at1=%p at2=%p",
                id1, at1 ? *(float*)((char*)at1 + 0x44) : -1.0f, at1 ? *(float*)((char*)at1 + 0x48) : -1.0f, at1, at2);
        }
        flog("FIXFIGHT player=%d bp1=%s msa=%d attr.specials=%d tags:%p->%p  bp2=%s msa=%d attr.specials=%d tags:%p->%p",
             player_idx, id1, obj_ok(bp1)?*(int32_t*)((uintptr_t)bp1+0xAC):-1,
             obj_ok(at1)?*(int32_t*)((uintptr_t)at1+0x28):-1, t1a,t1b, id2,
             obj_ok(bp2)?*(int32_t*)((uintptr_t)bp2+0xAC):-1, obj_ok(at2)?*(int32_t*)((uintptr_t)at2+0x28):-1,t2a,t2b);
    });
    void* r = H[56].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT({
        if (a0 && obj_ok(a0)) {
            int player_idx = obj_ok(a1) ? *(int32_t*)((uintptr_t)a1+0xF4) : -1;
            const char* cur_bid = (player_idx == 0) ? g_p0_bot_id : g_p1_bot_id;
            float post_cc = 0.14f, post_cd = 1.50f;
            if (cur_bid && cur_bid[0]) {
                calc_enemy_stats_all(cur_bid, 5, 50, NULL, NULL, NULL, &post_cc, &post_cd);
            }
            flog("FIXFIGHT_POST: a0=%p pidx=%d bid=%s cc=%.2f",
                 a0, player_idx, cur_bid ? cur_bid : "unknown", post_cc);
            // Raid nodes attach TowerAttributes (+0x60), whose BlockProficiency gets added onto
            // the defender's base 0.50 in PlayerAttributes.Init. Guard against bogus >=1.00 stacks.
            void* tower_attr = *(void**)((char*)a0 + 0x60);
            void* bp_stat = *(void**)((char*)a0 + 0x108);
            if (tower_attr && obj_ok(tower_attr) && bp_stat && obj_ok(bp_stat)) {
                typedef float (*fn_get_bp_t)(void*, void*);
                float cur_bp = ((fn_get_bp_t)(g_base + 0xDAC90C))(a0, NULL); // get_BlockProficiency
                if (cur_bp >= 0.99f) {
                    ((void(*)(void*, float, float, void*))(g_base + 0xCCD998))(bp_stat, 0.5f, 0.5f, NULL); // InitBaseValues
                    ((void(*)(void*, void*))(g_base + 0xCC48DC))(bp_stat, NULL); // ResetToModifiedBase
                    ((void(*)(void*, void*))(g_base + 0xCC4908))(bp_stat, NULL); // Commit
                    flog("FIXFIGHT_TOWER_BP: pidx=%d tower=%p block_proficiency %.2f -> 0.50", player_idx, tower_attr, cur_bp);
                }
            }
            if (player_idx == 0) {
                const char* cur_qid = tftf_quest_get_current_qid();
                int is_fembots = (cur_qid && strcmp(cur_qid, "1.1.6") == 0);
                if (is_fembots) {
                    typedef void (*fn_set_mana)(void*, float, void*);
                    fn_set_mana set_mana = (fn_set_mana)(g_base + 0xDAC704); // set_Mana
                    set_mana(a0, 0.0f, NULL);
                }
                g_p0_combat_character = a0;
                typedef float (*fn_get_max)(void*, void*);
                fn_get_max get_max = (fn_get_max)(g_base + 0xDAC628); // get_MaxHealth
                float max_val = get_max(a0, NULL);
                if (max_val > 0.0f) g_p0_max_hp = max_val;

                if (!tftf_quest_is_leisure() && !tftf_pvp_is_active()) {
                    float hp_ratio = tftf_quest_get_hero_hp_ratio_by_bid(g_p0_bot_id);
                    if (hp_ratio > 1.0f) hp_ratio = 1.0f;
                    if (hp_ratio <= 0.0f) hp_ratio = 0.0f;
                    typedef void (*fn_set_norm)(void*, float, void*);
                    fn_set_norm set_norm = (fn_set_norm)(g_base + 0xDAC6B0); // set_NormalizedHealth
                    set_norm(a0, hp_ratio, NULL);
                    typedef float (*fn_get_hp)(void*, void*);
                    fn_get_hp get_hp = (fn_get_hp)(g_base + 0xDAC660); // get_Health
                    g_p0_last_hp = get_hp(a0, NULL);
                    flog("FIXFIGHT: Player 0 '%s' combat HP initialized to %.1f / %.1f (ratio=%.2f)",
                         g_p0_bot_id, g_p0_last_hp, g_p0_max_hp, hp_ratio);
                } else {
                    typedef float (*fn_get_hp)(void*, void*);
                    fn_get_hp get_hp = (fn_get_hp)(g_base + 0xDAC660);
                    float cur_hp_val = get_hp(a0, NULL);
                    if (cur_hp_val <= 0.0f) {
                        typedef void (*fn_set_norm)(void*, float, void*);
                        fn_set_norm set_norm = (fn_set_norm)(g_base + 0xDAC6B0);
                        set_norm(a0, 1.0f, NULL);
                        cur_hp_val = get_hp(a0, NULL);
                    }
                    g_p0_last_hp = cur_hp_val;
                }
            } else if (player_idx == 1) {
                g_p1_combat_character = a0;
                typedef float (*fn_get_max)(void*, void*);
                fn_get_max get_max = (fn_get_max)(g_base + 0xDAC628); // get_MaxHealth
                float max_val = get_max(a0, NULL);
                if (max_val > 0.0f) g_p1_max_hp = max_val;

                if (!tftf_quest_is_leisure() && !tftf_pvp_is_active() && tftf_quest_has_pending_enemy()) {
                    float enemy_hp_ratio = tftf_quest_get_pending_enemy_hp_ratio();
                    if (enemy_hp_ratio < 0.05f) enemy_hp_ratio = 0.05f;
                    if (enemy_hp_ratio > 1.0f) enemy_hp_ratio = 1.0f;
                    typedef void (*fn_set_norm)(void*, float, void*);
                    fn_set_norm set_norm = (fn_set_norm)(g_base + 0xDAC6B0); // set_NormalizedHealth
                    set_norm(a0, enemy_hp_ratio, NULL);
                    typedef float (*fn_get_hp)(void*, void*);
                    fn_get_hp get_hp = (fn_get_hp)(g_base + 0xDAC660); // get_Health
                    g_p1_last_hp = get_hp(a0, NULL);
                    flog("FIXFIGHT: Enemy '%s' combat HP initialized to %.1f / %.1f (ratio=%.2f)",
                         g_p1_bot_id, g_p1_last_hp, g_p1_max_hp, enemy_hp_ratio);
                } else {
                    typedef float (*fn_get_hp)(void*, void*);
                    fn_get_hp get_hp = (fn_get_hp)(g_base + 0xDAC660);
                    g_p1_last_hp = get_hp(a0, NULL);
                }
            }

            // Apply asymmetric class advantage penalty in combat if self is disadvantageous
            void* bp_self = (a3 && !((uintptr_t)a3 & 7)) ? *(void**)((char*)a3 + 0x40) : NULL;
            void* bp_opp  = (a4 && !((uintptr_t)a4 & 7)) ? *(void**)((char*)a4 + 0x40) : NULL;
            if (bp_self && bp_opp && obj_ok(bp_self) && obj_ok(bp_opp)) {
                int c_self = *(int32_t*)((char*)bp_self + 0x68);
                int c_opp  = *(int32_t*)((char*)bp_opp + 0x68);
                if (class_beats(c_opp, c_self)) {
                    // Self is disadvantageous: opponent has advantage
                    void* opp_at = (a4 && !((uintptr_t)a4 & 7)) ? *(void**)((char*)a4 + 0x30) : NULL;
                    void* self_at = (a3 && !((uintptr_t)a3 & 7)) ? *(void**)((char*)a3 + 0x30) : NULL;
                    float opp_atk = (opp_at && obj_ok(opp_at)) ? (float)*(int32_t*)((char*)opp_at + 0x38) : 0.0f;
                    float self_base_atk = (self_at && obj_ok(self_at)) ? (float)*(int32_t*)((char*)self_at + 0x3C) : 0.0f;
                    if (self_base_atk <= 0.0f && self_at && obj_ok(self_at)) {
                        self_base_atk = (float)*(int32_t*)((char*)self_at + 0x38);
                    }
                    float self_atk = self_base_atk;
                    if (opp_atk > 0.0f && self_atk > 0.0f) {
                        float penalty = opp_atk * 0.17f;
                        float final_atk = self_atk - penalty;
                        if (final_atk <= 0.0f) {
                            final_atk = self_atk * 0.25f;
                        }
                        void* stat_atk = *(void**)((char*)a0 + 0x78); // _attack (StatAttribute*)
                        if (stat_atk && obj_ok(stat_atk)) {
                            // InitBaseValues(baseValue, modifiedBaseValue) RVA 0xCCD998
                            ((void(*)(void*, float, float))(g_base + 0xCCD998))(stat_atk, self_base_atk, final_atk);
                            LOG("COMBAT_CLASS_PENALTY: player=%d c_self=%d vs c_opp=%d -> self_atk=%.1f opp_atk=%.1f penalty=%.1f final_atk=%.1f",
                                player_idx, c_self, c_opp, self_atk, opp_atk, penalty, final_atk);
                        }
                    }
                }
            }
        }
    });
    return r;
}
// slot 57 FIXHS: HashSet<T>..ctor(this=a0, collection=a1, comparer=a2). The (IEnumerable,
// IEqualityComparer) ctor throws ArgumentNullException when collection is null. Offline, the
// fighters' blueprint.Tags reaches here null (the parser never authors `tags`), killing the
// FTE intro fight. Substitute the shared empty string[] for a null collection -> the HashSet
// is simply built empty (correct, harmless), and the fight loads. Only rewrites null; real
// collections pass through untouched.
static int g_fixhs_logged = 0;
void* hook_57(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    if (a1 == NULL) {
        PROTECT( ensure_empty_tags(); if(!g_fixhs_logged){g_fixhs_logged=1; flog("FIXHS null-collection -> empty (empty=%p)", g_empty_tags);} );
        if (g_empty_tags) a1 = g_empty_tags;
    }
    return H[57].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
// jp=20 list-count return: sz = ((List)r)._size @ r+0x18
#define MKRET_LIST(i) \
  void* hook_##i(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){ \
    void* r = H[i].orig(a0,a1,a2,a3,a4,a5,a6,a7); \
    PROTECT( int sz=-1; if((uintptr_t)r>=0x100000 && !((uintptr_t)r&7)) sz=*(int*)((char*)r+0x18); \
      flog("%s count=%d", H[i].tag, sz); ); \
    return r; }
// jp=21 int return: value in low 32 bits of x0
#define MKRET_INT(i) \
  void* hook_##i(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){ \
    void* r = H[i].orig(a0,a1,a2,a3,a4,a5,a6,a7); \
    PROTECT( flog("%s ret=%d", H[i].tag, (int)(intptr_t)r); ); \
    return r; }
MKRET_INT(36) MKRET_INT(38)
// jp=23: HeroesScreen ASF/GSH -> read _entities (List @ this+0x158, count @ +0x18) + return list count
#define MKENT(i) \
  void* hook_##i(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){ \
    void* r = H[i].orig(a0,a1,a2,a3,a4,a5,a6,a7); \
    PROTECT( int ent=-1; uintptr_t s=(uintptr_t)a0; \
      if(s>=0x100000 && !(s&7)){ uintptr_t el=*(uintptr_t*)(s+0x158); if(el>=0x100000 && !(el&7)) ent=*(int*)(el+0x18); } \
      int sz=-1; if((uintptr_t)r>=0x100000 && !((uintptr_t)r&7)) sz=*(int*)((char*)r+0x18); \
      flog("%s _entities=%d ret=%d", H[i].tag, ent, sz); ); \
    return r; }
MKENT(31) MKENT(32)
// jp=8: userOwnsBot(this=a0, bp=a1) -> log bp string + bool ret
void* hook_42(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    return H[42].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
void* hook_43(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    return (void*)1;
}
// jp=22 CacheScrollViewDimensions: log this->scrollViewArea (Rect @ +0x70) + bool ret + the
// grid's UIPanel state (scrollViewPanel @ this+0x60): mAlpha@0x128, mClipping@0x12c,
// mClipRange@0x130 (Vector4), widgets/drawCalls BetterList counts (@0xb8/@0xc0, size@+0x0c).
void* hook_37(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[37].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT( uintptr_t s=(uintptr_t)a0; float x=0; float y=0; float w=0; float h=0;
        if(s>=0x100000 && !(s&7)){ x=*(float*)(s+0x70); y=*(float*)(s+0x74); w=*(float*)(s+0x78); h=*(float*)(s+0x7C); }
        flog("CSVD ret=%d area x=%.1f y=%.1f w=%.1f h=%.1f", (int)(intptr_t)r, x, y, w, h);
        uintptr_t p = (s>=0x100000 && !(s&7)) ? *(uintptr_t*)(s+0x60) : 0;
        if(p>=0x100000 && !(p&7)){
            float al=*(float*)(p+0x128); int clip=*(int*)(p+0x12c);
            float cx=*(float*)(p+0x130); float cy=*(float*)(p+0x134); float cw=*(float*)(p+0x138); float ch=*(float*)(p+0x13c);
            int nw=-1; uintptr_t wl=*(uintptr_t*)(p+0xb8); if(wl>=0x100000 && !(wl&7)) nw=*(int*)(wl+0x18);
            int nd=-1; uintptr_t dl=*(uintptr_t*)(p+0xc0); if(dl>=0x100000 && !(dl&7)) nd=*(int*)(dl+0x18);
            flog("  PANEL alpha=%.3f clipping=%d clipRange=(%.1f,%.1f,%.1f,%.1f) widgets=%d drawCalls=%d", al, clip, cx,cy,cw,ch, nw, nd);
        } );
    return r;
}
static void rdname(uintptr_t sub, char* nm){ nm[0]=0; if(sub<0x100000||(sub&7))return; uintptr_t cls=*(uintptr_t*)sub;
    if(cls<0x100000||(cls&7))return; char* p=*(char**)(cls+0x10); if((uintptr_t)p<0x100000)return;
    int j=0; for(;j<38;j++){char ch=p[j]; if(ch<=0||ch>=127)break; nm[j]=ch;} nm[j]=0; }
// Hub.SubSystemConnecting: dump the connecting list (list@+0x268, _items@+0x10, _size@+0x18,
// item data @ _items+0x20+8*k). Subsystems still connecting (stuck) remain here.
void* hook_21(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    static int n=0;
    static int s_redeemer_fixed=0;
    PROTECT({
        uintptr_t hub=(uintptr_t)a0;
        if(hub>=0x100000){ uintptr_t list=*(uintptr_t*)(hub+0x268);
            if(list>=0x100000){ int size=*(int*)(list+0x18); uintptr_t items=*(uintptr_t*)(list+0x10);
                if((n % 120)==0 && g_f) flog("== CONNECTING size=%d ==", size);
                if(items>=0x100000 && size>0 && size<80) for(int k=0;k<size;k++){
                    uintptr_t sub=*(uintptr_t*)(items+0x20+k*8);
                    if(sub>=0x100000){
                        int st=*(int*)(sub+0x18);
                        char nm[40];
                        rdname(sub,nm);
                        if(strcmp(nm, "RedeemerManager") == 0 && st == 1) {
                            *(int*)(sub+0x18) = 2;
                            if(!s_redeemer_fixed){ s_redeemer_fixed = 1; flog("  FORCE CONNECTED: %s st 1 -> 2", nm); }
                        } else if((n % 120)==0 && g_f) {
                            flog("  STUCK %s st=%d", nm, st);
                        }
                    }
                } } }
    });
    n++;
    return H[21].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
// jp=6 FIX: run the original Connect, then force this subsystem to Connected(2).
static int g_fixed_x=0,g_fixed_ql=0,g_fixed_qn=0;
#define MKFIX(i,flag) \
  void* hook_##i(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){ \
    void* r = H[i].orig(a0,a1,a2,a3,a4,a5,a6,a7); \
    PROTECT( if((uintptr_t)a0>=0x100000 && !((uintptr_t)a0&7)){ *(int*)((char*)a0+0x18)=2; if(!flag){flag=1; flog("%s -> forced Connected", H[i].tag);} } ); \
    return r; }
MKFIX(22,g_fixed_x) MKFIX(23,g_fixed_ql) MKFIX(24,g_fixed_qn)
// GetEntities(key=a0, modes=a1) -> List. Log the entity-type key + returned list _size@0x18.
void* hook_28(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[28].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT( char k[40]; k[0]=0; uintptr_t s=(uintptr_t)a0;
        if(s>=0x100000 && !(s&7)){ int32_t l=*(int32_t*)(s+0x10); uint16_t*c=(uint16_t*)(s+0x14);
            if(l>=0&&l<38){for(int i=0;i<l;i++)k[i]=(char)c[i];k[l]=0;} }
        int sz=-1; if((uintptr_t)r>=0x100000 && !((uintptr_t)r&7)) sz=*(int*)((char*)r+0x18);
        flog("GETENT key=%s count=%d", k, sz); );
    return r;
}
// BASENODE (slot 89): per-node dump of the building-lookup chain, taken at
// AttachNodeController time (this=a0, nodeObj=a1, mapTile=a2). Reads exactly the
// fields Quests.MapTile.get_building (@0x1094230) reads: buildingSocket@0x130,
// mission@0x140, mission.placement@0x70, placement.entities@0x20 -- plus the
// socket id string so the placements key can be compared by eye.
void* hook_89(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT({
        uintptr_t t=(uintptr_t)a2;
        if(t>=0x100000 && !(t&7)){
            uintptr_t bs=*(uintptr_t*)(t+0x130); uintptr_t mi=*(uintptr_t*)(t+0x140);
            uintptr_t pl=(mi>=0x100000 && !(mi&7))?*(uintptr_t*)(mi+0x70):0;
            uintptr_t en=(pl>=0x100000 && !(pl&7))?*(uintptr_t*)(pl+0x20):0;
            char sid[48]; sid[0]=0;
            if(bs>=0x100000 && !(bs&7)){ uintptr_t s=*(uintptr_t*)(bs+0x20);
                if(s>=0x100000 && !(s&7)){ int32_t l=*(int32_t*)(s+0x10); uint16_t* c=(uint16_t*)(s+0x14);
                    if(l>0&&l<46){ int k=0; for(;k<l;k++) sid[k]=(c[k]<128)?(char)c[k]:'?'; sid[k]=0; } } }
            flog("BASENODE tile=%lx bs=%lx sid=%s mission=%lx placement=%lx entities=%lx",
                 t, bs, sid, mi, pl, en);
        } else flog("BASENODE tile=%lx", t);
    });
    return H[89].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
// Shared GameObject dump for the base-building diagnostics: name, active flags, world
// position, localScale and up to 6 child renderers with their shader names.
static void dump_go(const char* tag, void* go){
    if (!obj_ok(go)) { flog("%s go=<null>", tag); return; }
    int  (*go_active)(void*,void*)   = (int(*)(void*,void*))(g_base + 0x1B50CF8);
    int  (*go_active_h)(void*,void*) = (int(*)(void*,void*))(g_base + 0x1B50D38);
    void* (*go_transform)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x1B50BD8);
    V3   (*tr_get_pos)(void*,void*)  = (V3(*)(void*,void*))(g_base + 0x16B7C04);
    V3   (*tr_get_scale)(void*,void*)= (V3(*)(void*,void*))(g_base + 0x16B841C);
    void* (*obj_get_name)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x16A16A0);
    void* (*comp_get_go)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x1B4BD28);
    void* (*go_gcic)(void*,void*)     = (void*(*)(void*,void*))(g_base + 0x11E5B70);
    void* (*rend_shared_mat)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x16ADC78);
    void* (*mat_get_shader)(void*,void*)  = (void*(*)(void*,void*))(g_base + 0x1B56338);
    char bnm[80];
    if(!read_str(obj_get_name(go,NULL), bnm, sizeof bnm)) strcpy(bnm,"<noname>");
    void* tr = go_transform(go, NULL);
    V3 p; p.x=p.y=p.z=0; V3 sc; sc.x=sc.y=sc.z=0;
    if (obj_ok(tr)) { p = tr_get_pos(tr,NULL); sc = tr_get_scale(tr,NULL); }
    flog("%s go='%s' active=%d/%d pos=(%.1f,%.1f,%.1f) scale=(%.2f,%.2f,%.2f)",
         tag, bnm, go_active(go,NULL), go_active_h(go,NULL), p.x, p.y, p.z, sc.x, sc.y, sc.z);
    void* gcicmi = fld_p(*(void**)(g_base + 0x2C33E58), 0x0);
    void* rends = obj_ok(gcicmi) ? go_gcic(go, gcicmi) : NULL;
    int rn = obj_ok(rends) ? (int)*(int32_t*)((uintptr_t)rends + 0x18) : -1;
    flog("%s  rendererCount=%d", tag, rn);
    for (int k = 0; k < rn && k < 6; k++) {
        void* rr = *(void**)((uintptr_t)rends + 0x20 + 8*k);
        if (!obj_ok(rr)) continue;
        void* rgo = comp_get_go(rr, NULL);
        void* rm  = rend_shared_mat(rr, NULL);
        void* rs  = obj_ok(rm) ? mat_get_shader(rm, NULL) : NULL;
        char gname[80]; char sname[200];
        if(!read_str(obj_ok(rgo)?obj_get_name(rgo,NULL):NULL, gname, sizeof gname)) strcpy(gname,"<null>");
        if(!read_str(obj_ok(rs)?obj_get_name(rs,NULL):NULL, sname, sizeof sname)) strcpy(sname,"<null>");
        flog("%s  rend[%d] go='%s' goActive=%d shader='%s'",
             tag, k, gname, obj_ok(rgo)?go_active_h(rgo,NULL):-1, sname);
    }
}
// NODEREFRESH (slot 90): BaseNodeController.Refresh(this=a0). After the original runs,
// dump the node's _building GameObject (@0x28 on NodeController): active flags, world
// position, localScale (AnimateSetBuilding tweens scale in -- a stuck 0 scale would be
// invisible regardless of lighting), and every child renderer's material+shader. This is
// the ground truth for "the model is instanced -- what does its draw state look like".
void* hook_90(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[90].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    static int dumps = 0;
    static int diag_nodes = 0;
    static int probe_nodes = 0;
    PROTECT({
        void* card = fld_p(a0, 0x50);
        if (obj_ok(card)) {
            void* (*comp_get_go)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x1B4BD28);
            void  (*go_set_active)(void*,int,void*) = (void(*)(void*,int,void*))(g_base + 0x1B50CA8);
            void* cgo = comp_get_go(card, NULL);
            if (obj_ok(cgo)) {
                go_set_active(cgo, 1, NULL);
            }
        }
        void* go = fld_p(a0, 0x28);
        if (obj_ok(go) && dumps < 24) {
            dumps++;
            char bid[64]; bid[0]=0;
            read_str(fld_p(a0,0x30), bid, sizeof bid);
            char tag[96];
            snprintf(tag, sizeof tag, "BLDGO node=%p id=%s", a0, bid);
            dump_go(tag, go);
        }
#if BLDGDIAG || BLDGACT || BLDGPROBE
        if (obj_ok(go) && diag_nodes < 8) {
            diag_nodes++;
            int  (*go_active)(void*,void*) = (int(*)(void*,void*))(g_base + 0x1B50CF8);
            int  (*go_active_h)(void*,void*) = (int(*)(void*,void*))(g_base + 0x1B50D38);
            void (*go_set_active)(void*,int,void*) = (void(*)(void*,int,void*))(g_base + 0x1B50CA8);
            void* (*go_transform)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x1B50BD8);
            void* (*tr_get_parent)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x16AA7D8);
            void  (*tr_set_position)(void*,V3,void*) = (void(*)(void*,V3,void*))(g_base + 0x16B7CB4);
            void  (*tr_set_local_scale)(void*,V3,void*) = (void(*)(void*,V3,void*))(g_base + 0x16B84CC);
            void* (*comp_get_go)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x1B4BD28);
            void* (*go_gcic)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x11E5B70);
            void  (*rend_get_bounds)(void*,Bounds*,void*) = (void(*)(void*,Bounds*,void*))(g_base + 0x16AD7EC);
            void* (*obj_get_name)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x16A16A0);
            void* chain[13];
            int chain_count = 0;
            void* current = go;
            while (obj_ok(current) && chain_count < 13) {
                chain[chain_count++] = current;
                char name[96]; name[0] = 0;
                if (!read_str(obj_get_name(current,NULL), name, sizeof name)) strcpy(name,"<noname>");
#if BLDGDIAG
                flog("BLDGANC level=%d go='%s' active=%d/%d", chain_count - 1, name,
                     go_active(current,NULL), go_active_h(current,NULL));
#endif
                void* tr = go_transform(current,NULL);
                if (!obj_ok(tr)) break;
                void* parent_tr = tr_get_parent(tr,NULL);
                if (!obj_ok(parent_tr)) break;
                current = comp_get_go(parent_tr,NULL);
            }
#if BLDGDIAG
            void* gcicmi = fld_p(*(void**)(g_base + 0x2C33E58), 0x0);
            void* rends = obj_ok(gcicmi) ? go_gcic(go,gcicmi) : NULL;
            int render_count = obj_ok(rends) ? (int)*(int32_t*)((uintptr_t)rends + 0x18) : -1;
            for (int k = 0; k < render_count && k < 6; k++) {
                void* renderer = *(void**)((uintptr_t)rends + 0x20 + 8*k);
                if (!obj_ok(renderer)) continue;
                void* rgo = comp_get_go(renderer,NULL);
                Bounds bounds;
                bounds.cx=bounds.cy=bounds.cz=bounds.ex=bounds.ey=bounds.ez=0.0f;
                rend_get_bounds(renderer,&bounds,NULL);
                char rname[96]; rname[0] = 0;
                if (!read_str(obj_ok(rgo)?obj_get_name(rgo,NULL):NULL,rname,sizeof rname)) strcpy(rname,"<null>");
                flog("BLDGBND rend=%d go='%s' active=%d center=(%.2f,%.2f,%.2f) extents=(%.2f,%.2f,%.2f)",
                     k, rname, obj_ok(rgo)?go_active_h(rgo,NULL):-1, bounds.cx,bounds.cy,bounds.cz,
                     bounds.ex,bounds.ey,bounds.ez);
            }
#endif
#if BLDGACT
            int before = go_active_h(go,NULL);
            int forced = 0;
            if (before == 0) {
                for (int k = chain_count - 1; k >= 0; k--) {
                    if (obj_ok(chain[k]) && go_active(chain[k],NULL) == 0) {
                        go_set_active(chain[k],1,NULL);
                        bldg_force_track(chain[k]);
                        forced++;
                    }
                }
            }
            flog("BLDGACT go=%p before=%d after=%d forced=%d", go, before,
                 go_active_h(go,NULL), forced);
#endif
#if BLDGPROBE
            if (probe_nodes++ == 0) {
                void* tr = go_transform(go,NULL);
                if (obj_ok(tr)) {
                    V3 position; position.x=-38.0f; position.y=124.0f; position.z=-278.0f;
                    V3 scale; scale.x=scale.y=scale.z=20.0f;
                    tr_set_position(tr,position,NULL);
                    tr_set_local_scale(tr,scale,NULL);
                    flog("BLDGPROBE go=%p pos=(-38.0,124.0,-278.0) scale=20.0",go);
                }
            }
#endif
        }
#endif
    });
    return r;
}
void* hook_93(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT({
        char nm[64]; nm[0]=0;
        uintptr_t s=(uintptr_t)a1;
        if(s>=0x100000 && !(s&7)){ int32_t l=*(int32_t*)(s+0x10); uint16_t* c=(uint16_t*)(s+0x14);
            if(l>0&&l<62){ int k=0; for(;k<l;k++) nm[k]=(c[k]<128)?(char)c[k]:'?'; nm[k]=0; } }
        flog("ONBLDSET name=%s go=%lx node=%p", nm, (uintptr_t)a2, a0);
        if ((uintptr_t)a2) dump_go("ONBLDSET", a2);

        // 1. Deactivate old building on this node if different from a2
        void* old_bldg = obj_ok(a0) ? *(void**)((uintptr_t)a0 + 0x28) : NULL;
        if (obj_ok(old_bldg) && old_bldg != a2) {
            void (*go_set_active)(void*,int,void*) = (void(*)(void*,int,void*))(g_base + 0x1B50CA8);
            if (go_set_active) go_set_active(old_bldg, 0, NULL);
            flog("ONBLDSET: deactivated old building %p", old_bldg);
        }

        // 2. Call NodeController.OnBuildingSet directly at g_base + 0xD80B80
        // (Bypasses BaseNodeController.OnBuildingSet which starts crashing AnimateSetBuilding coroutine)
        void (*nc_on_bld_set)(void*,void*,void*,void*) = (void(*)(void*,void*,void*,void*))(g_base + 0xD80B80);
        if (nc_on_bld_set && obj_ok(a0)) {
            nc_on_bld_set(a0, a1, a2, NULL);
            flog("ONBLDSET: invoked NodeController.OnBuildingSet(node=%p, id=%p, go=%p)", a0, a1, a2);
        }
    });

    PROTECT({
        if ((uintptr_t)a2) {
            void (*go_set_active)(void*,int,void*) = (void(*)(void*,int,void*))(g_base + 0x1B50CA8);
            void* (*comp_get_go)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x1B4BD28);
            void* (*go_gcic)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x11E5B70);
            void* (*go_transform)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x1B50BD8);
            void* (*tr_get_parent)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x16AA7D8);
            void  (*tr_set_parent)(void*,void*,int,void*) = (void(*)(void*,void*,int,void*))(g_base + 0x16B877C);
            void  (*tr_set_local_scale)(void*,V3,void*) = (void(*)(void*,V3,void*))(g_base + 0x16B84CC);
            void* ctr = go_transform(a2, NULL);
            if (obj_ok(ctr)) {
                tr_set_parent(ctr, NULL, 1, NULL);
                if (tr_set_local_scale) {
                    V3 sc = { 1.30f, 1.30f, 1.30f };
                    tr_set_local_scale(ctr, sc, NULL);
                }
            }
            go_set_active(a2, 1, NULL);
            bldg_track(a2);
            void* gcicmi = fld_p(*(void**)(g_base + 0x2C33E58), 0x0);
            void* rends = obj_ok(gcicmi) ? go_gcic(a2, gcicmi) : NULL;
            int rn = obj_ok(rends) ? (int)*(int32_t*)((uintptr_t)rends + 0x18) : 0;
            void* (*obj_get_name)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x16A16A0);
            for (int k = 0; k < rn; k++) {
                void* rr = *(void**)((uintptr_t)rends + 0x20 + 8*k);
                if (!obj_ok(rr)) continue;
                void* rgo = comp_get_go(rr, NULL);
                if (obj_ok(rgo)) {
                    char rname[80] = {0};
                    void* name_str = obj_ok(obj_get_name) ? obj_get_name(rgo, NULL) : NULL;
                    if (obj_ok(name_str)) read_str(name_str, rname, sizeof(rname));
                    if (strstr(rname, "reveal") != NULL || strstr(rname, "Reveal") != NULL || strstr(rname, "BlankTerrain") != NULL) {
                        go_set_active(rgo, 0, NULL);
                        continue;
                    }
                    go_set_active(rgo, 1, NULL);
                    void* cur_tr = go_transform(rgo, NULL);
                    while (obj_ok(cur_tr) && cur_tr != ctr) {
                        void* cur_go = comp_get_go(cur_tr, NULL);
                        if (obj_ok(cur_go)) go_set_active(cur_go, 1, NULL);
                        cur_tr = tr_get_parent(cur_tr, NULL);
                    }
                }
            }
            dump_go("ONBLDSET-post", a2);
        }
    });
    return NULL;
}
// BLDGSWAP (slot 95): both the DefaultRelic fallback path and the later real-name refresh
// miss the synthetic standalone path. Use the PrefabLibrary's exact child instead.
void* hook_95(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[95].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    void* replacement = NULL;
#if BLDGSWAP
    PROTECT({
        char requested[96]; char resolved[96];
        int from_fifo=0;
        int have_key=0;
        int had_anchor=obj_ok(r);
        requested[0]=resolved[0]=0;
        if (!read_str(a1, requested, sizeof requested)) strcpy(requested, "<null>");
        void* (*lib_contents)(void*,void*) = (void*(*)(void*,void*))(g_base + 0xE3B4D4);
        int (*dict_has)(void*,void*,void*) = (int(*)(void*,void*,void*))(g_base + 0x1FFD7C8);
        void* (*dict_get)(void*,void*,void*) = (void*(*)(void*,void*,void*))(g_base + 0x1FFD490);
        void* (*obj_instantiate)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x16A1AF8);
        void  (*obj_set_name)(void*,void*,void*) = (void(*)(void*,void*,void*))(g_base + 0x16A1760);
        void* (*go_transform)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x1B50BD8);
        void* (*tr_get_parent)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x16AA7D8);
        void  (*tr_set_parent)(void*,void*,int,void*) = (void(*)(void*,void*,int,void*))(g_base + 0x16B877C);
        void  (*tr_set_local_position)(void*,V3,void*) = (void(*)(void*,V3,void*))(g_base + 0x16B7E0C);
        void  (*tr_set_local_scale)(void*,V3,void*) = (void(*)(void*,V3,void*))(g_base + 0x16B84CC);
        V3    (*tr_get_position)(void*,void*) = (V3(*)(void*,void*))(g_base + 0x16B7C04);
        void  (*tr_set_position)(void*,V3,void*) = (void(*)(void*,V3,void*))(g_base + 0x16B7CB4);
        void  (*go_set_active)(void*,int,void*) = (void(*)(void*,int,void*))(g_base + 0x1B50CA8);
        void* (*comp_get_go)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x1B4BD28);
        void* (*go_gcic)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x11E5B70);
        void* (*obj_get_name)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x16A16A0);
        void* lib = fld_p(a0, 0x158);
        void* cont = obj_ok(lib) ? lib_contents(lib, NULL) : NULL;
        void* mi_has = fld_p(*(void**)(g_base + 0x2C33CC0), 0x0);
        if (!obj_ok(mi_has)) mi_has = fld_p(*(void**)(g_base + 0x2C38CC0), 0x0);
        void* mi_get = fld_p(*(void**)(g_base + 0x2C24188), 0x0);
        void* selected_key=NULL;
        void* prefab=NULL;
        if (obj_ok(cont) && obj_ok(mi_has) && g_strnew) {
            selected_key=g_strnew(requested);
            if (obj_ok(selected_key) && dict_has(cont,selected_key,mi_has)==1) {
                snprintf(resolved,sizeof resolved,"%s",requested);
                have_key=1;
            } else if (strcmp(requested,"DefaultRelic")==0 && bldg_fifo_pop(resolved,sizeof resolved)) {
                from_fifo=1;
                selected_key=g_strnew(resolved);
                have_key=obj_ok(selected_key) && dict_has(cont,selected_key,mi_has)==1;
            }
        }
        flog("BLDGSWAP requested='%s' key='%s' fifo=%d anchor=%p", requested,
             resolved[0]?resolved:"<none>", from_fifo, r);
        if (have_key && obj_ok(mi_get)) prefab=dict_get(cont,selected_key,mi_get);
        if (!have_key || !obj_ok(prefab)) {
            flog("BLDGSWAP outcome=decline key='%s' haveKey=%d prefab=%p", resolved, have_key, prefab);
        } else if (had_anchor) {
            // Capture these before the clone exists so only DefaultRelic renderer objects hide.
            void* gcicmi=fld_p(*(void**)(g_base+0x2C33E58),0x0);
            void* oldrends=obj_ok(gcicmi)?go_gcic(r,gcicmi):NULL;
            int oldcount=obj_ok(oldrends)?*(int32_t*)((uintptr_t)oldrends+0x18):-1;
            void* clone=obj_instantiate(prefab,NULL);
            void* ctr=obj_ok(clone)?go_transform(clone,NULL):NULL;
            void* rtr=go_transform(r,NULL);
            if (obj_ok(clone) && obj_ok(ctr) && obj_ok(rtr)) {
                bldg_track(r);
                bldg_track(clone);
                V3 zero; zero.x=zero.y=zero.z=0.0f;
                tr_set_parent(ctr,rtr,0,NULL);
                tr_set_local_position(ctr,zero,NULL);
                int is_relic = (strncmp(resolved, "rlc", 3) == 0 || strncmp(requested, "rlc", 3) == 0 || strstr(resolved, "relic") != NULL);
                if (is_relic) {
                    V3 scale; scale.x = scale.y = scale.z = 4.0f;
                    tr_set_local_scale(ctr, scale, NULL);
                    flog("BLDGSWAP relic anchor-swap key='%s' official scale 4.0", resolved);
                } else {
#if BLDGSCALE
                    V3 scale; scale.x=scale.y=scale.z=BLDGSCALE_VAL;
                    tr_set_local_scale(ctr,scale,NULL);
                    flog("BLDGSCALE applied key='%s' mult=%.2f",resolved,BLDGSCALE_VAL);
#endif
                }
                go_set_active(clone,1,NULL);
                char clonename[128]; snprintf(clonename,sizeof clonename,"BLDGSWAP-clone:%s",resolved);
                void* managed_name=g_strnew?g_strnew(clonename):NULL;
                if (obj_ok(managed_name)) obj_set_name(clone,managed_name,NULL);
                if (obj_ok(oldrends) && oldcount>=0 && oldcount<=256) for(int i=0;i<oldcount;i++) {
                    void* rr=*(void**)((uintptr_t)oldrends+0x20+8*i);
                    void* rgo=obj_ok(rr)?comp_get_go(rr,NULL):NULL;
                    if(obj_ok(rgo)) go_set_active(rgo,0,NULL);
                }
                void* gcicmi_new = fld_p(*(void**)(g_base + 0x2C33E58), 0x0);
                void* newrends = obj_ok(gcicmi_new) ? go_gcic(clone, gcicmi_new) : NULL;
                int newcount = obj_ok(newrends) ? (int)*(int32_t*)((uintptr_t)newrends + 0x18) : 0;
                for (int k = 0; k < newcount; k++) {
                    void* rr = *(void**)((uintptr_t)newrends + 0x20 + 8*k);
                    if (!obj_ok(rr)) continue;
                    void* rgo = comp_get_go(rr, NULL);
                    if (obj_ok(rgo)) {
                        char rname[80] = {0};
                        void* name_str = obj_ok(obj_get_name) ? obj_get_name(rgo, NULL) : NULL;
                        if (obj_ok(name_str)) read_str(name_str, rname, sizeof(rname));
                        if (strstr(rname, "reveal") != NULL || strstr(rname, "Reveal") != NULL || strstr(rname, "BlankTerrain") != NULL) {
                            go_set_active(rgo, 0, NULL);
                        }
                    }
                }
                flog("BLDGSWAP outcome=anchor-swap key='%s' clone=%p hiddenRenderers=%d",resolved,clone,oldcount);
                dump_go("BLDGSWAP-clone",clone);
            } else flog("BLDGSWAP outcome=anchor-clone-failed key='%s' clone=%p ctr=%p anchorTr=%p",resolved,clone,ctr,rtr);
        } else {
            void* clone=obj_instantiate(prefab,NULL);
            void* ctr=obj_ok(clone)?go_transform(clone,NULL):NULL;
            if (obj_ok(clone)) {
                bldg_track(clone);
                if (obj_ok(a1)) obj_set_name(clone,a1,NULL);
                void* parent_go=fld_p(a0,0xB0);
                void* parent_tr=obj_ok(parent_go)?go_transform(parent_go,NULL):NULL;
                int is_relic = (strncmp(resolved, "rlc", 3) == 0 || strncmp(requested, "rlc", 3) == 0 || strstr(resolved, "relic") != NULL);
                if (obj_ok(ctr) && obj_ok(a2)) {
                    if (is_relic) {
                        tr_set_parent(ctr, a2, 0, NULL);
                        V3 zero; zero.x = zero.y = zero.z = 0.0f;
                        tr_set_local_position(ctr, zero, NULL);
                        V3 scale; scale.x = scale.y = scale.z = 4.0f;
                        tr_set_local_scale(ctr, scale, NULL);
                        flog("BLDGSWAP relic parented to node %p: key='%s'", a2, resolved);
                    } else {
                        if (obj_ok(parent_tr)) tr_set_parent(ctr,parent_tr,1,NULL);
                        else tr_set_parent(ctr, a2, 1, NULL);
                        V3 pos=tr_get_position(a2,NULL);
                        pos.x *= 5.5f;
                        pos.z *= 4.5f;
                        tr_set_position(ctr,pos,NULL);
#if BLDGSCALE
                        V3 scale; scale.x=scale.y=scale.z=BLDGSCALE_VAL;
                        tr_set_local_scale(ctr,scale,NULL);
                        flog("BLDGSCALE applied key='%s' mult=%.2f",resolved,BLDGSCALE_VAL);
#endif
                    }
                }
                go_set_active(clone,1,NULL);
                void* gcicmi = fld_p(*(void**)(g_base + 0x2C33E58), 0x0);
                void* rends = obj_ok(gcicmi) ? go_gcic(clone, gcicmi) : NULL;
                int rn = obj_ok(rends) ? (int)*(int32_t*)((uintptr_t)rends + 0x18) : 0;
                for (int k = 0; k < rn; k++) {
                    void* rr = *(void**)((uintptr_t)rends + 0x20 + 8*k);
                    if (!obj_ok(rr)) continue;
                    void* rgo = comp_get_go(rr, NULL);
                    if (obj_ok(rgo)) {
                        char rname[80] = {0};
                        void* name_str = obj_ok(obj_get_name) ? obj_get_name(rgo, NULL) : NULL;
                        if (obj_ok(name_str)) read_str(name_str, rname, sizeof(rname));
                        if (strstr(rname, "reveal") != NULL || strstr(rname, "Reveal") != NULL || strstr(rname, "BlankTerrain") != NULL) {
                            go_set_active(rgo, 0, NULL);
                            continue;
                        }
                        go_set_active(rgo, 1, NULL);
                        void* cur_tr = go_transform(rgo, NULL);
                        while (obj_ok(cur_tr) && cur_tr != ctr) {
                            void* cur_go = comp_get_go(cur_tr, NULL);
                            if (obj_ok(cur_go)) go_set_active(cur_go, 1, NULL);
                            cur_tr = tr_get_parent(cur_tr, NULL);
                        }
                    }
                }
                replacement=clone;
                flog("BLDGSWAP outcome=return-clone key='%s' clone=%p parent=%p node=%p",resolved,clone,parent_tr,a2);
                dump_go("BLDGSWAP-return",clone);
            } else flog("BLDGSWAP outcome=return-clone-failed key='%s' clone=%p",resolved,clone);
        }
        if (!replacement && !r && g_strnew) {
            flog("BLDGSWAP: fallback to DefaultRelic to prevent crash for '%s'", requested);
            void* def_str = g_strnew("DefaultRelic");
            r = H[95].orig(a0, def_str, a2, a3, a4, a5, a6, a7);
        }
    });
#endif
    return replacement ? replacement : r;
}
// BLDGLEAVE (slot 96): BaseBoard.LeaveBoard (@0x00A6F844).
void* hook_96(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    g_base_tap_card=NULL;
    g_base_tap_go=NULL;
    g_active_baseboard=NULL;
    g_baseboard_refresh_frames=0;
    tshide_hide(0);
    return H[96].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
// Base-builder entry markers (slots 97-101): intentionally log only, then execute originals.
#define MK_BASEMARK(n) \
void* hook_##n(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){ \
    LOG("%s this=%p arg1=%p arg2=%p", H[n].tag, a0, a1, a2); \
    return H[n].orig(a0,a1,a2,a3,a4,a5,a6,a7); \
}
MK_BASEMARK(97) MK_BASEMARK(98) MK_BASEMARK(99) MK_BASEMARK(100) MK_BASEMARK(101)
#undef MK_BASEMARK
// Popup initialization bisect markers (slots 115-120): no behavioural changes.
#define MK_POPMARK(n) \
void* hook_##n(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){ \
    LOG("%s this=%p arg1=%p arg2=%p", H[n].tag, a0, a1, a2); \
    return H[n].orig(a0,a1,a2,a3,a4,a5,a6,a7); \
}
MK_POPMARK(115) MK_POPMARK(116) MK_POPMARK(117) MK_POPMARK(119) MK_POPMARK(120)
#undef MK_POPMARK
// BaseEditBuildingPopupPresentation lifecycle and UI connection:
// In the retail prefab, _sellButtonSCI (@0x88) and occasionally _addButtonSCI (@0x70)
// have null object references, which caused BuildPresentation (@0x121E540) and UpdatePresentation
// (@0x121D89C) to crash with NullReferenceException when accessing SCI.Instance.
// hook_118 populates valid dummy SCIs for missing fields so original BuildPresentation
// can safely run and wire up all button click listeners (Swap, Remove, Close, etc.).
// hook_121 updates the presentation state: toggles _occupiedContainer (@0x18) and
// _unOccupiedContainer (@0x20) based on whether a relic is equipped on the node,
// updates _buildingName (@0x30), and sets up _buildingPortraitSCI (@0xA8) to display the relic portrait.
static void popup_safe_ready(void* onReady) {
    if (onReady) ((void(*)(void*,void*))(g_base + 0xDC8048))(onReady, NULL);
}

void* hook_118(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    LOG("POPBUILD this=%p onReady=%p", a0, a1);
    PROTECT({
        if (obj_ok(a0)) {
            void* swap_sci = *(void**)((char*)a0 + 0x80);
            if (swap_sci && obj_ok(swap_sci)) {
                void* klass = *(void**)swap_sci;
                if (klass) {
                    if (!g_objnew) {
                        g_objnew = (objnew_t)dlsym(RTLD_DEFAULT, "il2cpp_object_new");
                        if (!g_objnew) {
                            void* h = dlopen("libil2cpp.so", RTLD_NOLOAD);
                            if (h) g_objnew = (objnew_t)dlsym(h, "il2cpp_object_new");
                        }
                    }
                    if (g_objnew) {
                        // If _sellButtonSCI is null, supply dummy SCI so BuildPresentation doesn't throw NullReferenceException
                        if (!*(void**)((char*)a0 + 0x88)) {
                            *(void**)((char*)a0 + 0x88) = g_objnew(klass);
                            LOG("POPBUILD populated dummy _sellButtonSCI");
                        }
                        // Ensure _addButtonSCI is also non-null
                        if (!*(void**)((char*)a0 + 0x70)) {
                            *(void**)((char*)a0 + 0x70) = g_objnew(klass);
                            LOG("POPBUILD populated dummy _addButtonSCI");
                        }
                    }
                }
            }
        }
    });

    void* r = NULL;
    PROTECT({
        r = H[118].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    });
    popup_safe_ready(a1);
    return r;
}



void* hook_121(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    LOG("POPUPDATE this=%p onReady=%p", a0, a1);
    PROTECT({
        if (!obj_ok(a0)) {
            popup_safe_ready(a1);
            return NULL;
        }

        void* config = *(void**)((char*)a0 + 0xC0);
        void* building = *(void**)((char*)a0 + 0xC8);

        // If _building is null, attempt recovery from config->mapTile
        if (!building && config && obj_ok(config)) {
            void* tile = *(void**)((char*)config + 0x20); // EditBuildingConfig.mapTile
            if (tile && obj_ok(tile)) {
                building = ((void*(*)(void*, void*))(g_base + 0x1094230))(tile, NULL); // MapTile.get_building
                if (building) {
                    *(void**)((char*)a0 + 0xC8) = building;
                    LOG("POPUPDATE recovered building %p from mapTile %p", building, tile);
                }
            }
        }

        int flag = (building != NULL) ? 1 : 0;
        LOG("POPUPDATE building=%p flag=%d", building, flag);

        void (*safe_set_active)(void*, int, void*) = (void(*)(void*, int, void*))(g_base + 0xDD4258);
        void (*lbl_set_text)(void*, void*, void*) = (void(*)(void*, void*, void*))(g_base + 0x1B60DE0);

        // 1. Toggle containers
        void* occ = *(void**)((char*)a0 + 0x18);
        void* unocc = *(void**)((char*)a0 + 0x20);

        if (occ && obj_ok(occ)) {
            safe_set_active(occ, flag, NULL);
        }
        if (unocc && obj_ok(unocc)) {
            safe_set_active(unocc, !flag, NULL);
        }

        // 2. Hide info button
        void* info_sci = *(void**)((char*)a0 + 0xA0);
        if (info_sci && obj_ok(info_sci)) {
            void* inst = *(void**)((char*)info_sci + 0x20);
            if (inst && obj_ok(inst)) {
                void* (*comp_get_go)(void*, void*) = (void*(*)(void*, void*))(g_base + 0x1B4BD28);
                void* go = comp_get_go(inst, NULL);
                if (go && obj_ok(go)) {
                    safe_set_active(go, 0, NULL);
                }
            }
        }

        // 3. Configure occupied details
        if (flag && obj_ok(building)) {
            // Set building name
            void* name_lbl = *(void**)((char*)a0 + 0x30);
            void* name_str = *(void**)((char*)building + 0x60); // Building.name
            if (name_lbl && obj_ok(name_lbl) && name_str) {
                lbl_set_text(name_lbl, name_str, NULL);
                LOG("POPUPDATE set building name");
            }

            // Clear buff labels
            void* buff_cat = *(void**)((char*)a0 + 0x38);
            void* buff_lbl = *(void**)((char*)a0 + 0x40);
            if (buff_cat && obj_ok(buff_cat) && g_strnew) {
                lbl_set_text(buff_cat, g_strnew(""), NULL);
            }
            if (buff_lbl && obj_ok(buff_lbl) && g_strnew) {
                lbl_set_text(buff_lbl, g_strnew(""), NULL);
            }

            // Update portrait
            void* portrait_sci = *(void**)((char*)a0 + 0xA8);
            if (portrait_sci && obj_ok(portrait_sci)) {
                void* portrait = *(void**)((char*)portrait_sci + 0x20);
                if (!portrait) {
                    void** p_method = (void**)(g_base + 0x2C3A4B0);
                    if (p_method && *p_method) {
                        void* (*get_inst)(void*, void*) = (void*(*)(void*, void*))(g_base + 0x19C8024);
                        portrait = get_inst(portrait_sci, *p_method);
                    }
                }
                if (portrait && obj_ok(portrait)) {
                    *(int*)((char*)portrait + 0x90) = 2; // _portraitVersion = Small (2)
                    *(uint8_t*)((char*)portrait + 0xA0) = 0; // _started = false (prevents GetUserBuffs NullReferenceException)
                    *(uint8_t*)((char*)portrait + 0xA4) = 0; // _showStatusIcon = false

                    // Set building data reference
                    *(void**)((char*)portrait + 0x98) = building;

                    // Load texture directly without calling RefreshFromData (which crashes on relic nodes lacking building buffs)
                    void* img_str = *(void**)((char*)building + 0x70); // Building.imagePath
                    if (img_str && obj_ok(img_str)) {
                        ((void(*)(void*, void*, void*))(g_base + 0xEF87D0))(portrait, img_str, NULL);
                    }
                    LOG("POPUPDATE configured building portrait %p", portrait);
                }
            }
        }
    });
    popup_safe_ready(a1);
    return NULL;
}
// TSHIDE (slots 123-127): BLDGACT and BLDGSWAP are cosmetic base-board workarounds, not a
// root-cause fix.  BaseBoard.LeaveBoard is skipped on the base -> squad-screen navigation path,
// so this workaround hides the residual anchors, clones, and forced ancestors before the squad
// screen creates its 3D stage.  TSDOWN (127), TSOUTBG (129), and TSPODD (131) never fire on
// this build.  TSOUTRO (128) and TSBACK (130) are the working screen-exit triggers that restore
// only objects this hide pass turned off.  TSPODC (132) fires during squad-screen setup, so it
// is log-only and must never restore.  TSSHOW/TSSHOWW are gated fallbacks.  Tracked
// PrefabLibrary source objects already inactive by design stay inactive.  The tracking lists
// deliberately remain populated for later squad-screen visits.
static void tshide_hide(int diagnostics){
#if TSHIDE
    PROTECT({
        void (*go_set_active)(void*,int,void*) =
            (void(*)(void*,int,void*))(g_base + 0x1B50CA8);
        int (*go_active)(void*,void*) =
            (int(*)(void*,void*))(g_base + 0x1B50CF8);
        int (*go_active_h)(void*,void*) =
            (int(*)(void*,void*))(g_base + 0x1B50D38);
        void* (*comp_get_go)(void*,void*) =
            (void*(*)(void*,void*))(g_base + 0x1B4BD28);
        void* (*go_gcic)(void*,void*) =
            (void*(*)(void*,void*))(g_base + 0x11E5B70);
        void (*rend_get_bounds)(void*,Bounds*,void*) =
            (void(*)(void*,Bounds*,void*))(g_base + 0x16AD7EC);
        void* (*obj_get_name)(void*,void*) =
            (void*(*)(void*,void*))(g_base + 0x16A16A0);
        int hidden_tracked=0;
        int hidden_forced=0;
        void* gcicmi = fld_p(*(void**)(g_base + 0x2C33E58), 0x0);
        if (diagnostics) {
            for (int i=0;i<g_bldg_tracked_count;i++) {
                void* go=g_bldg_tracked[i];
                if (!obj_ok(go)) continue;
                char name[96]; name[0]=0;
                if (!read_str(obj_get_name(go,NULL),name,sizeof name)) strcpy(name,"<noname>");
                flog("TSDIAG src=tracked idx=%d go=%p name='%s' active=%d",i,go,name,go_active_h(go,NULL));
                void* rends = obj_ok(gcicmi) ? go_gcic(go,gcicmi) : NULL;
                int render_count = obj_ok(rends) ? (int)*(int32_t*)((uintptr_t)rends + 0x18) : -1;
                for (int k=0;k<render_count && k<4;k++) {
                    void* renderer=*(void**)((uintptr_t)rends + 0x20 + 8*k);
                    if (!obj_ok(renderer)) continue;
                    void* rgo=comp_get_go(renderer,NULL);
                    Bounds bounds;
                    bounds.cx=bounds.cy=bounds.cz=bounds.ex=bounds.ey=bounds.ez=0.0f;
                    rend_get_bounds(renderer,&bounds,NULL);
                    char rname[96]; rname[0]=0;
                    if (!read_str(obj_ok(rgo)?obj_get_name(rgo,NULL):NULL,rname,sizeof rname)) strcpy(rname,"<null>");
                    flog("TSBND src=tracked idx=%d rend=%d go='%s' center=(%.2f,%.2f,%.2f) extents=(%.2f,%.2f,%.2f)",
                         i,k,rname,bounds.cx,bounds.cy,bounds.cz,bounds.ex,bounds.ey,bounds.ez);
                }
            }
            for (int i=0;i<g_bldg_forced_count;i++) {
                void* go=g_bldg_forced[i];
                if (!obj_ok(go)) continue;
                char name[96]; name[0]=0;
                if (!read_str(obj_get_name(go,NULL),name,sizeof name)) strcpy(name,"<noname>");
                flog("TSDIAG src=forced idx=%d go=%p name='%s' active=%d",i,go,name,go_active_h(go,NULL));
                void* rends = obj_ok(gcicmi) ? go_gcic(go,gcicmi) : NULL;
                int render_count = obj_ok(rends) ? (int)*(int32_t*)((uintptr_t)rends + 0x18) : -1;
                for (int k=0;k<render_count && k<4;k++) {
                    void* renderer=*(void**)((uintptr_t)rends + 0x20 + 8*k);
                    if (!obj_ok(renderer)) continue;
                    void* rgo=comp_get_go(renderer,NULL);
                    Bounds bounds;
                    bounds.cx=bounds.cy=bounds.cz=bounds.ex=bounds.ey=bounds.ez=0.0f;
                    rend_get_bounds(renderer,&bounds,NULL);
                    char rname[96]; rname[0]=0;
                    if (!read_str(obj_ok(rgo)?obj_get_name(rgo,NULL):NULL,rname,sizeof rname)) strcpy(rname,"<null>");
                    flog("TSBND src=forced idx=%d rend=%d go='%s' center=(%.2f,%.2f,%.2f) extents=(%.2f,%.2f,%.2f)",
                         i,k,rname,bounds.cx,bounds.cy,bounds.cz,bounds.ex,bounds.ey,bounds.ez);
                }
            }
        }
        for (int i=0;i<g_bldg_tracked_count;i++) {
            void* go=g_bldg_tracked[i];
            if (!obj_ok(go) || go_active(go,NULL) != 1) continue;
            int seen=0;
            for (int k=0;k<g_ts_hidden_count;k++) if (g_ts_hidden[k] == go) { seen=1; break; }
            if (!seen && g_ts_hidden_count < TS_HIDDEN_CAP) g_ts_hidden[g_ts_hidden_count++] = go;
            go_set_active(go,0,NULL);
            hidden_tracked++;
        }
        for (int i=0;i<g_bldg_forced_count;i++) {
            void* go=g_bldg_forced[i];
            if (!obj_ok(go) || go_active(go,NULL) != 1) continue;
            int seen=0;
            for (int k=0;k<g_ts_hidden_count;k++) if (g_ts_hidden[k] == go) { seen=1; break; }
            if (!seen && g_ts_hidden_count < TS_HIDDEN_CAP) g_ts_hidden[g_ts_hidden_count++] = go;
            go_set_active(go,0,NULL);
            hidden_forced++;
        }
        if (diagnostics)
            flog("TSPLAT hiddenTracked=%d hiddenForced=%d recorded=%d trackedCount=%d forcedCount=%d",
                 hidden_tracked,hidden_forced,g_ts_hidden_count,g_bldg_tracked_count,g_bldg_forced_count);
        else
            flog("TSINTRO hiddenTracked=%d hiddenForced=%d recorded=%d",
                 hidden_tracked,hidden_forced,g_ts_hidden_count);
    });
#else
    (void)diagnostics;
#endif
}
static void tshide_restore(const char* tag){
#if TSHIDE
    PROTECT({
        void (*go_set_active)(void*,int,void*) =
            (void(*)(void*,int,void*))(g_base + 0x1B50CA8);
        int restored=0;
        for (int i=0;i<g_ts_hidden_count;i++) {
            void* go=g_ts_hidden[i];
            if (obj_ok(go)) { go_set_active(go,1,NULL); restored++; }
        }
        flog("%s restored=%d recorded=%d",tag,restored,g_ts_hidden_count);
        g_ts_hidden_count=0;
    });
#else
    (void)tag;
#endif
}
static void tshide_screen_exit(const char* tag){
#if TSHIDE
    flog("%s screenExit wasActive=%d recorded=%d",tag,g_ts_screen_active,g_ts_hidden_count);
    g_ts_screen_active=0;
    tshide_restore(tag);
#else
    (void)tag;
#endif
}
void* hook_122(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    LOG("TSINIT this=%p",a0);
    return H[122].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
void* hook_123(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    g_ts_screen_active = 1;
    tshide_hide(1);
    return H[123].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
void* hook_124(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    tshide_hide(0);
    void* r = H[124].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    autotest_on_team_select_intro(a0);
    return r;
}
void* hook_125(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    if (g_ts_screen_active == 0) tshide_restore("TSSHOW");
    else flog("TSSHOW skipped (screen active)");
    return H[125].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
void* hook_126(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    if (g_ts_screen_active == 0) tshide_restore("TSSHOWW");
    else flog("TSSHOWW skipped (screen active)");
    return H[126].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
void* hook_127(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    g_ts_screen_active = 0;
    tshide_restore("TSDOWN");
    return H[127].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
void* hook_128(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    g_matrix_war_rodimus_hero = NULL;
    tshide_screen_exit("TSOUTRO");
    return H[128].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
void* hook_129(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    flog("TSOUTBG marker (log-only: measured never to fire on this build) active=%d recorded=%d",
         g_ts_screen_active,g_ts_hidden_count);
    return H[129].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
void* hook_130(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    tftf_set_matrix_war_active(0);
    g_matrix_war_rodimus_hero = NULL;
    tshide_screen_exit("TSBACK");
    return H[130].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
void* hook_131(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    flog("TSPODD marker (log-only: measured never to fire on this build) active=%d recorded=%d",
         g_ts_screen_active,g_ts_hidden_count);
    return H[131].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
void* hook_132(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    flog("TSPODC marker (log-only: fires during squad-screen SETUP, must not restore) active=%d recorded=%d",
         g_ts_screen_active,g_ts_hidden_count);
    return H[132].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
// RSHIDE (slots 133-134, 144): HeroesScreen (BOTS roster) leaves the BLDGACT/BLDGSWAP cosmetic
// base-building objects alive, so its 3D camera can render them over roster bots.  RSENTER is
// the roster-entry hide pass and emits TSDIAG/TSBND evidence.  Device capture then measured
// HeroesScreen.WindowExit during BOTS -> detail, with RSEXIT restoring all 15 recorded objects
// while the detail camera was active and producing the blurred base-wall occluder.  Keep that
// exact set hidden across the overlay; TransformersHomeScreen.WindowEnter is the measured
// return-to-base restore point.  The shared active gate stays set until that point so TSSHOWW's
// existing fallback cannot restore the objects on the detail transition.
void* hook_133(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    flog("RSENTER this=%p",a0);
    g_ts_screen_active = 1;
    tshide_hide(1);
    return H[133].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
void* hook_134(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    flog("RSEXIT screenExit wasActive=%d recorded=%d (restore and active clear deferred to RSHOME)",
         g_ts_screen_active,g_ts_hidden_count);
    return H[134].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
void* hook_144(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT({
        flog("RSHOME this=%p",a0);
        g_ts_screen_active=0;
        tshide_restore("RSHOME");
    });
    return H[144].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
// slot 135 ROSTERDRAGFIX: EditTeamScreenPresentation.OnGridItemClicked(this=a0, gridItem=a1)
// @0xB210CC. The picker SIGSEGV is the body at 0xB21178 (+0xAC) running after the no-argument
// UIScrollView.OnDragNotification.Invoke (@0x1404E6C) delegate dispatches this one-argument
// callback during UIDragScrollView.OnDrag (@0x1BF37E0) / UIScrollView.Drag (@0x1E5F444). The
// drag value in x1 is not an IGridItem. Genuine roster-card taps supply the concrete HeroPortrait
// implementation, so read object->klass->name with the SIGSEGV guard and call the original only
// for that exact type. The log records both shapes on device, proving this is an argument guard,
// not a blanket suppression that would prevent selecting a bot into the squad.
void* hook_135(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    char cls[80];
    int valid=il2cpp_object_class(a1,cls,sizeof cls);
    if(!valid || strcmp(cls,"HeroPortrait")){
        static int n=0;
        if(n<24){ n++; flog("ROSTERDRAGFIX skip this=%p arg=%p class='%s'",a0,a1,valid?cls:"<invalid>"); }
        return NULL;
    }
    if (tftf_is_matrix_war_active()) {
        char bid[80]; bid[0] = 0;
        PROTECT({
            void* hero_data = *(void**)((char*)a1 + 0xe0);
            if (hero_data && obj_ok(hero_data)) {
                void* s10 = *(void**)((char*)hero_data + 0x10);
                if (obj_ok(s10)) read_str(s10, bid, sizeof(bid));
                if (!bid[0] || strstr(bid, "rodimus") == NULL) {
                    void* bp = *(void**)((char*)hero_data + 0x48);
                    if (obj_ok(bp)) {
                        void* bps = *(void**)((char*)bp + 0x10);
                        if (obj_ok(bps)) read_str(bps, bid, sizeof(bid));
                    }
                }
                if (!bid[0] || strstr(bid, "rodimus") == NULL) {
                    void* uh = *(void**)((char*)hero_data + 0x18);
                    if (obj_ok(uh)) {
                        void* uhs = *(void**)((char*)uh + 0x10);
                        if (obj_ok(uhs)) read_str(uhs, bid, sizeof(bid));
                    }
                }
            }
        });
        if (strstr(bid, "rodimus") == NULL) {
            flog("MATRIX_WAR: hook_135 rejected click on non-Rodimus bot '%s'", bid);
            return NULL;
        }
    }
    static int n=0;
    if(n<8){ n++; flog("ROSTERDRAGFIX pass this=%p arg=%p class='%s'",a0,a1,cls); }
    return H[135].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
// slots 136-137 ROSTERDRAGCHOKE: The first post-fix BOTS retry crashed at 0x151233c in
// EB.Action.Invoke, with 0x1405050 (OnDragNotification.Invoke) and 0x1E5F3F0 (UIScrollView.Drag)
// immediately below it. That path does not enter SafeAction.<Wrap>b__0, so its impossible argument
// cannot be repaired by slot 77. The first dynamic-extent retry logged one suppression but then
// crashed in a second Invoke after the Drag frame had unwound; all calls to this dedicated no-arg
// notification are therefore suppressed. Returning NULL is correct for the void delegate; the Drag
// method continues to update scroll position, and genuine picker card taps use OnGridItemClicked.
void* hook_136(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    g_uiscrollview_drag_depth++;
    void* r=H[136].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    g_uiscrollview_drag_depth--;
    return r;
}
void* hook_137(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    static int n=0;
    if(n<32){ n++; flog("ROSTERDRAGCHOKE skip notification=%p dragDepth=%d",a0,g_uiscrollview_drag_depth); }
    return NULL;
}
// Card-state logger used only for RE.  @0x88 is true exactly when Init receives a
// BaseNodeController provider; @0x48 selects the active-FX branch.  The remaining
// fields are enough to tell whether the card has a tile and a collider component.
static void log_relic_card(const char* tag, void* card){
    PROTECT({
        if (!obj_ok(card)) { LOG("%s card=%p invalid", tag, card); return; }
        void* cardgo=((void*(*)(void*,void*))(g_base+0x1B4BD28))(card,NULL);
        void* collider=*(void**)((uintptr_t)card+0x50);
        void* collidergo=collider ? ((void*(*)(void*,void*))(g_base+0x1B4BD28))(collider,NULL) : NULL;
        void* listener=collidergo ? ((void*(*)(void*,void*))(g_base+0x1BF8C0C))(collidergo,NULL) : NULL;
        int cardactive=cardgo ? ((int(*)(void*,void*))(g_base+0x1B50D38))(cardgo,NULL) : -1;
        int collideractive=collidergo ? ((int(*)(void*,void*))(g_base+0x1B50D38))(collidergo,NULL) : -1;
        int layer=collidergo ? ((int(*)(void*,void*))(g_base+0x1B50C18))(collidergo,NULL) : -1;
        int colenabled=collider ? ((int(*)(void*,void*))(g_base+0x21B5694))(collider,NULL) : -1;
        int trigger=collider ? ((int(*)(void*,void*))(g_base+0x21B5764))(collider,NULL) : -1;
        float* p = (float*)((uintptr_t)card + 0x58);
        LOG("%s card=%p gate88=%u flag48=%u cardgo=%p active=%d comp50=%p colgo=%p active=%d layer=%d colenabled=%d trigger=%d listener=%p onclick=%p tilec0=%p p58=(%.1f,%.1f) s60=(%.1f,%.1f) p68=(%.1f,%.1f) s70=(%.1f,%.1f) p78=(%.1f,%.1f) s80=(%.1f,%.1f)",
            tag, card, *(uint8_t*)((uintptr_t)card+0x88), *(uint8_t*)((uintptr_t)card+0x48),
            cardgo,cardactive,collider,collidergo,collideractive,layer,colenabled,trigger,listener,listener?*(void**)((uintptr_t)listener+0x28):NULL,*(void**)((uintptr_t)card+0xc0),
            p[0],p[1],p[2],p[3],p[4],p[5],p[6],p[7],p[8],p[9],p[10],p[11]);
    });
}
void* hook_103(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    LOG("RCINIT card=%p tile=%p provider=%p", a0, a1, a2);
    void* r=H[103].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT({
        void* building=((void*(*)(void*,void*))(g_base+0x1094230))(a1,NULL);
        if (!g_base_tap_card && building) {
            g_base_tap_card=a0;
            g_base_tap_go=((void*(*)(void*,void*))(g_base+0x1B4BD28))(a0,NULL);
            LOG("BASETAPFIX armed card=%p tile=%p building=%p",g_base_tap_card,a1,building);
        }
    });
    log_relic_card("RCINIT_DONE",a0); return r;
}
#define MK_RELICMARK(n) \
void* hook_##n(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){ \
    log_relic_card(H[n].tag,a0); return H[n].orig(a0,a1,a2,a3,a4,a5,a6,a7); \
}
MK_RELICMARK(104) MK_RELICMARK(105) MK_RELICMARK(106) MK_RELICMARK(107) MK_RELICMARK(108)
#undef MK_RELICMARK
#define MK_CARDMARK(n) \
void* hook_##n(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){ \
    LOG("%s this=%p arg1=%p",H[n].tag,a0,a1); return H[n].orig(a0,a1,a2,a3,a4,a5,a6,a7); \
}
MK_CARDMARK(109)
MK_CARDMARK(111)
#undef MK_CARDMARK

void* hook_110(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    LOG("SHOWCARDS this=%p arg1=%p", a0, a1);
    PROTECT({
        if (obj_ok(a0)) {
            void* nodes = *(void**)((char*)a0 + 0x58);
            if (obj_ok(nodes)) {
                int32_t count = *(int32_t*)((char*)nodes + 0x18);
                void* items = *(void**)((char*)nodes + 0x10);
                if (obj_ok(items) && count > 0 && count < 100) {
                    void* (*comp_get_go)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x1B4BD28);
                    void  (*go_set_active)(void*,int,void*) = (void(*)(void*,int,void*))(g_base + 0x1B50CA8);
                    for (int i = 0; i < count; i++) {
                        void* node = *(void**)((uintptr_t)items + 0x20 + 8 * i);
                        if (!obj_ok(node)) continue;
                        void* card = *(void**)((char*)node + 0x50);
                        if (!obj_ok(card)) continue;
                        // Reset IsVisible so BossCard.Show() will execute transition
                        *(uint8_t*)((char*)card + 0x48) = 0;
                        void* card_go = comp_get_go(card, NULL);
                        if (obj_ok(card_go)) {
                            go_set_active(card_go, 1, NULL);
                        }
                    }
                }
            }
        }
    });

    void* r = H[110].orig(a0, a1, a2, a3, a4, a5, a6, a7);

    PROTECT({
        if (obj_ok(a0)) {
            void* nodes = *(void**)((char*)a0 + 0x58);
            if (obj_ok(nodes)) {
                int32_t count = *(int32_t*)((char*)nodes + 0x18);
                void* items = *(void**)((char*)nodes + 0x10);
                if (obj_ok(items) && count > 0 && count < 100) {
                    void* (*comp_get_go)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x1B4BD28);
                    void  (*go_set_active)(void*,int,void*) = (void(*)(void*,int,void*))(g_base + 0x1B50CA8);

                    for (int i = 0; i < count; i++) {
                        void* node = *(void**)((uintptr_t)items + 0x20 + 8 * i);
                        if (!obj_ok(node)) continue;
                        void* card = *(void**)((char*)node + 0x50);
                        if (!obj_ok(card)) continue;
                        void* card_go = comp_get_go(card, NULL);
                        if (obj_ok(card_go)) {
                            go_set_active(card_go, 1, NULL);
                        }
                    }
                }
            }
        }
    });
    return r;
}
void* hook_112(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    LOG("RCAWAKE card=%p",a0); void* r=H[112].orig(a0,a1,a2,a3,a4,a5,a6,a7); log_relic_card("RCAWAKE_DONE",a0); return r;
}
void* hook_113(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    LOG("UICLICK listener=%p onClick=%p",a0,obj_ok(a0)?*(void**)((uintptr_t)a0+0x28):NULL);
    void* r = NULL;
    PROTECT({
        r = H[113].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    });
    return r;
}
static uint64_t propgo_now_ms(void){
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) return 0;
    return (uint64_t)ts.tv_sec * 1000u + (uint64_t)ts.tv_nsec / 1000000u;
}

typedef struct {
    float x;
    float y;
    float z;
} Vector3_t;

static volatile int g_intended_special_tier = 0;
static volatile uint64_t g_intended_special_time_ms = 0;
static volatile int g_sp_touch_tracking = 0;
static float g_sp_touch_start_x = 0.0f;
static float g_sp_touch_start_y = 0.0f;
static uint64_t g_sp_touch_start_ms = 0;
static volatile int g_sp_btn_pressed_fired = 0;

static inline Vector3_t unity_get_mouse_position(void) {
    typedef Vector3_t (*fn_mouse_pos)(void);
    return ((fn_mouse_pos)(g_base + 0x21BC1D4))();
}

static inline int unity_get_screen_width(void) {
    typedef int (*fn_screen_dim)(void);
    return ((fn_screen_dim)(g_base + 0x16AFBF8))();
}

static inline int unity_get_screen_height(void) {
    typedef int (*fn_screen_dim)(void);
    return ((fn_screen_dim)(g_base + 0x16AFC2C))();
}

static inline int power_meter_can_use_special(void* power_meter, int tier) {
    if (!obj_ok(power_meter)) return 0;
    typedef int (*fn_can_use_sp)(void*, int, void*);
    return ((fn_can_use_sp)(g_base + 0xDACE1C))(power_meter, tier, NULL);
}

int skill_has_buff(int player_index, const char* buff_id_substr);
static int skill_is_special_tier_locked(int pidx, int tier) {
    if (pidx < 0 || pidx >= 2) return 0;
    if (g_special_lock_end_ms[pidx] > 0 && propgo_now_ms() < g_special_lock_end_ms[pidx]) {
        return 1;
    }
    if (tier == 1) return skill_has_buff(pidx, "disable_sp1");
    if (tier == 2) return skill_has_buff(pidx, "disable_sp2");
    if (tier == 3) return skill_has_buff(pidx, "disable_sp3");
    return skill_has_buff(pidx, "disable_sp1") &&
           skill_has_buff(pidx, "disable_sp2") &&
           skill_has_buff(pidx, "disable_sp3");
}

static volatile int g_sp_dispatching_internal = 0;
static inline void trigger_special_action(void* controller) {
    if (!obj_ok(controller)) return;
    g_sp_dispatching_internal = 1;
    void* res = hook_154(controller, (void*)(intptr_t)0x200, NULL, NULL, NULL, NULL, NULL, NULL);
    g_sp_dispatching_internal = 0;
    if ((uintptr_t)res == 0) {
        g_p0_sp_buffer_deadline_ms = propgo_now_ms() + 180;
        flog("SP_GESTURE: special action rejected on release frame -> armed 180ms buffer");
    } else {
        g_p0_sp_buffer_deadline_ms = 0;
    }
}

static inline void ensure_p0_power_rounding(void* pc) {
    if (!obj_ok(pc)) return;
    if (pc != g_p0_controller && *(int32_t*)((uintptr_t)pc + 0xF4) != 0) return;
    void* pm = *(void**)((char*)pc + 0x80);
    if (!obj_ok(pm)) return;
    void* fm = *(void**)((char*)pm + 0x70);
    if (!obj_ok(fm)) return;
    typedef float (*fn_get_cur)(void*, void*);
    typedef void (*fn_set_cur)(void*, float, void*);
    fn_get_cur get_cur = (fn_get_cur)(g_base + 0xE2FF20);
    fn_set_cur set_cur = (fn_set_cur)(g_base + 0xE2FF70);
    float cur = get_cur(fm, NULL);
    if (cur >= 0.32f && cur <= 0.3339f) {
        set_cur(fm, 0.34f, NULL);
        flog("POWER_ROUNDING: cur=%.5f -> boosted to 0.34f (SP1 full green)", cur);
    } else if (cur >= 0.65f && cur <= 0.6675f) {
        set_cur(fm, 0.67f, NULL);
        flog("POWER_ROUNDING: cur=%.5f -> boosted to 0.67f (SP2 full green)", cur);
    } else if (cur >= 0.985f && cur < 1.0f) {
        set_cur(fm, 1.0f, NULL);
        flog("POWER_ROUNDING: cur=%.5f -> boosted to 1.0f (SP3 full red)", cur);
    }
}

void* hook_114(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r=H[114].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    uintptr_t pressed = (uintptr_t)a1 & 1;
    uintptr_t unpressed = (uintptr_t)a2 & 1;

    // ProcessTouch receives `pressed` in w1; dispatch only on that edge, not the
    // matching release/update call for the same Android touch.
    if (pressed) {
        // UICamera.get_isOverUI is static: x0 is its hidden MethodInfo* (NULL).
        // If NGUI handled the touch (including the top navigation), preserve that
        // UI action and do not turn it into a base-card click.
        int over=1;
        int dispatched=0;
        PROTECT({ over=((int(*)(void*))(g_base+0x1F7B2EC))(NULL); });
        if (!over && g_base_tap_card && !g_base_tap_dispatching) {
            g_base_tap_dispatching=1;
            dispatched=1;
            H[108].orig(g_base_tap_card,g_base_tap_go,NULL,NULL,NULL,NULL,NULL,NULL);
            PROTECT({
                void* node=*(void**)((uintptr_t)g_base_tap_card+0x38); // QuestCard._provider
                void* board=node ? *(void**)((uintptr_t)node+0x48) : NULL; // NodeController._provider
                void* tile=*(void**)((uintptr_t)g_base_tap_card+0xC0);
                LOG("BASETAPFIX -> HandleTileBuildingInteraction board=%p tile=%p",board,tile);
                if (board && tile) H[98].orig(board,tile,NULL,NULL,NULL,NULL,NULL,NULL);
            });
            g_base_tap_dispatching=0;
        }
        LOG("BASETAPFIX gate overUI=%d card=%p -> %s",over,g_base_tap_card,
            dispatched ? "dispatch" : "skip");
    }

    // Touch tracking & real-time gesture recognition for Special Attack Button (bottom-left)
    if (obj_ok(g_p0_controller) && tftf_get_enable_swipe_specials()) {
        PROTECT({
            Vector3_t mpos = unity_get_mouse_position();
            int sw = unity_get_screen_width();
            int sh = unity_get_screen_height();
            if (sw <= 0) sw = 1920;
            if (sh <= 0) sh = 1080;

            if (pressed) {
                // Check if touch is within special button bounding box in bottom-left
                // Hexagonal button: IrfanView selection (366, 986; 217x172) on 2712x1220 screen.
                // Left letterbox bar is 184px, so Unity viewport (2461x1220) coords:
                // X: [182, 399] -> [0.074*sw, 0.162*sw]
                // Y: [62, 234] -> [0.051*sh, 0.192*sh] (Unity Y=0 is at bottom)
                // With small finger padding (~10px): X in [0.070*sw, 0.165*sw], Y in [0.045*sh, 0.200*sh]
                if (mpos.x >= 0.070f * (float)sw && mpos.x <= 0.165f * (float)sw &&
                    mpos.y >= 0.045f * (float)sh && mpos.y <= 0.200f * (float)sh) {
                    g_sp_touch_tracking = 1;
                    g_sp_touch_start_x = mpos.x;
                    g_sp_touch_start_y = mpos.y;
                    g_sp_touch_start_ms = propgo_now_ms();
                    g_sp_btn_pressed_fired = 0;
                    flog("SP_TOUCH DOWN at (%.1f, %.1f) [screen %dx%d]", mpos.x, mpos.y, sw, sh);
                } else {
                    g_sp_touch_tracking = 0;
                }
            } else if (g_sp_touch_tracking) {
                uint64_t elapsed = propgo_now_ms() - g_sp_touch_start_ms;
                float dx = mpos.x - g_sp_touch_start_x;
                float dy = mpos.y - g_sp_touch_start_y;

                // Real-time swipe detection while dragging
                if (dx > 35.0f && dx > fabsf(dy)) {
                    flog("SP_GESTURE: SWIPE RIGHT (SP1) dx=%.1f dy=%.1f elapsed=%llu ms",
                         dx, dy, (unsigned long long)elapsed);
                    g_intended_special_tier = 1;
                    g_intended_special_time_ms = propgo_now_ms();
                    g_sp_touch_tracking = 0;
                    trigger_special_action(g_p0_controller);
                } else if (dy > 35.0f && dy > fabsf(dx)) {
                    flog("SP_GESTURE: SWIPE UP (SP2) dx=%.1f dy=%.1f elapsed=%llu ms",
                         dx, dy, (unsigned long long)elapsed);
                    g_intended_special_tier = 2;
                    g_intended_special_time_ms = propgo_now_ms();
                    g_sp_touch_tracking = 0;
                    trigger_special_action(g_p0_controller);
                } else if (unpressed) {
                    // Finger lifted without significant swipe -> TAP (SP3 / highest)
                    flog("SP_GESTURE: TAP RELEASE (MAX SP) dx=%.1f dy=%.1f elapsed=%llu ms",
                         dx, dy, (unsigned long long)elapsed);
                    g_intended_special_tier = 0;
                    g_intended_special_time_ms = propgo_now_ms();
                    g_sp_touch_tracking = 0;
                    trigger_special_action(g_p0_controller);
                } else if (elapsed > 350) {
                    // Held down for >350ms without swipe -> TAP (SP3 / highest)
                    flog("SP_GESTURE: HOLD TIMEOUT (MAX SP) dx=%.1f dy=%.1f elapsed=%llu ms",
                         dx, dy, (unsigned long long)elapsed);
                    g_intended_special_tier = 0;
                    g_intended_special_time_ms = propgo_now_ms();
                    g_sp_touch_tracking = 0;
                    trigger_special_action(g_p0_controller);
                }
            }
        });
    }

    return r;
}
// FTEBASEFIX (slot 102): permit the base-edit branch only; authored tutorial state is
// otherwise unchanged and the original result is retained for every other branch.
void* hook_102(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    char tutorial[32]={0}, branch[48]={0};
    PROTECT({ read_str(a0,tutorial,sizeof tutorial); read_str(a1,branch,sizeof branch); });
    if (!strcmp(tutorial,"FTE")) {
        if (!strcmp(branch,"FTEBaseCrystal")) return (void*)1;
        return H[102].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    }
    return (void*)1;
}
// CAMFRAME (slot 94): a0 is the base's BaseCameraController. get__CurrentPosOffset runs every
// frame from UpdateCamera (right after it applies the FOV), so it is a convenient place to poke
// the controller's FOV range fields (min@0x1a0, max@0x1a4) to a telephoto value -- magnifying
// the distant buildings on the next frame without moving the camera off the sky-framed sightline.
void* hook_94(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
#if CAMFRAME
    PROTECT({
        if (obj_ok(a0)) {
            *(float*)((uintptr_t)a0+0x1a0)=CAMFOV;   // fov range min
            *(float*)((uintptr_t)a0+0x1a4)=CAMFOV;   // fov range max
        }
    });
#endif
    return H[94].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
void* hook_138(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT({
        if (sp3_xf_any() && obj_ok(a0)) {
            char name[64] = {0};
            void* n_str = *(void**)((char*)a0 + 0x10);
            if (n_str && obj_ok(n_str)) read_str(n_str, name, sizeof(name));
            flog("PROP_SET_ACTIVE prop='%s' active=%d", name, (int)(intptr_t)a1);
        }
    });
    return H[138].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}

static int ci_streq(const char* a, const char* b) {
    if (!a || !b) return 0;
    while (*a && *b) {
        char ca = *a++, cb = *b++;
        if (ca >= 'A' && ca <= 'Z') ca += 'a' - 'A';
        if (cb >= 'A' && cb <= 'Z') cb += 'a' - 'A';
        if (ca != cb) return 0;
    }
    if (*b == '\0') {
        if (*a == '\0') return 1;
        if (!strncmp(a, "(Clone)", 7) || !strncmp(a, "(clone)", 7)) return 1;
    }
    return (*a == *b);
}

static int extract_actor_expected_name(const char* fullId, const char* locator_suffix, char* out_name, size_t out_sz) {
    const char* loc = strstr(fullId, locator_suffix);
    if (!loc || loc == fullId) return 0;
    const char* p = loc - 1;
    while (p > fullId && *p != '|') {
        p--;
    }
    const char* start = (*p == '|') ? p + 1 : p;
    size_t len = loc - start;
    if (len == 0 || len >= out_sz) return 0;
    memcpy(out_name, start, len);
    out_name[len] = '\0';
    return 1;
}

static char s_saved_actor0_name[64] = {0};
static void* s_saved_actor0_obj = NULL;
static char s_saved_actor1_name[64] = {0};
static void* s_saved_actor1_obj = NULL;
static void* s_saved_starsaber_sword_mat = NULL;

static int str_replace_first(const char* src, const char* from, const char* to, char* dst, size_t dst_sz) {
    if (!src || !from || !to || !dst || dst_sz == 0) return 0;
    const char* p = strstr(src, from);
    if (!p) return 0;
    size_t prefix_len = p - src;
    size_t from_len = strlen(from);
    size_t to_len = strlen(to);
    size_t suffix_len = strlen(p + from_len);
    if (prefix_len + to_len + suffix_len >= dst_sz) return 0;
    memcpy(dst, src, prefix_len);
    memcpy(dst + prefix_len, to, to_len);
    memcpy(dst + prefix_len + to_len, p + from_len, suffix_len + 1);
    return 1;
}

static void remap_track_for_redeco(void* track, const char* fullId, const char* bot) {
    if (!track || !fullId || !bot || !g_strnew) return;
    char new_fullId[512] = {0};
    int replaced = 0;

    // 1. Lifeline (borrows Arcee)
    if (strstr(bot, "lifeline")) {
        if (str_replace_first(fullId, "arcee_gs_deluxe2014", "lifeline_gs_deluxe2014", new_fullId, sizeof(new_fullId))) {
            replaced = 1;
        }
    }
    // 2. Thrust (borrows Dirge)
    else if (strstr(bot, "thrust")) {
        if (str_replace_first(fullId, "dirge_gs_deluxe2008", "thrust_gs_deluxe2008", new_fullId, sizeof(new_fullId))) {
            replaced = 1;
        }
    }
    // 3. SG Optimus Prime (borrows Nemesis Prime & Optimus Prime)
    else if (strstr(bot, "optimusprime_sg")) {
        char temp[512] = {0};
        const char* cur = fullId;
        if (str_replace_first(cur, "OptimusPrime_GS_V", "NemesisPrime_GS_Voyager2015", temp, sizeof(temp))) {
            cur = temp;
            replaced = 1;
        }
        if (str_replace_first(cur, "nemesisprime_gs_voyager2015", "optimusprime_sg_gs_voyager2015", new_fullId, sizeof(new_fullId))) {
            replaced = 1;
        } else if (replaced) {
            strncpy(new_fullId, temp, sizeof(new_fullId) - 1);
        }
    }
    // 4. Seekers (Hotlink, Acidstorm, Sunstorm, Ionstorm, Novastorm, Bitstream, Ghost Starscream borrow Thundercracker)
    else if (strstr(bot, "hotlink") || strstr(bot, "acidstorm") || strstr(bot, "sunstorm") ||
             strstr(bot, "ionstorm") || strstr(bot, "novastorm") || strstr(bot, "bitstream") ||
             strstr(bot, "starscream_ghost")) {
        if (str_replace_first(fullId, "thundercracker_gs_leader2015", bot, new_fullId, sizeof(new_fullId))) {
            replaced = 1;
        }
    }
    // 5. Star Saber (borrows Jetfire)
    else if (strstr(bot, "starsaber") || (g_p0_bot_id[0] && strstr(g_p0_bot_id, "starsaber"))) {
        char temp[512] = {0};
        const char* cur = fullId;
        if (str_replace_first(cur, "jetfire_gs_leader2014", "starsaber_gs_leader2014", temp, sizeof(temp))) {
            cur = temp;
            replaced = 1;
        }
        if (str_replace_first(cur, "trail_jetfire_gs", "trail_starsaber_gs", new_fullId, sizeof(new_fullId))) {
            replaced = 1;
        } else if (replaced) {
            strncpy(new_fullId, temp, sizeof(new_fullId) - 1);
        }
    }
    // 6. Bug Bite (borrows Cliffjumper S3)
    else if (strstr(bot, "bugbite")) {
        char temp[512] = {0};
        const char* cur = fullId;
        if (str_replace_first(cur, "Cliffjumper_GS_Kabam", "BugBite_GS_Kabam", temp, sizeof(temp))) {
            cur = temp;
            replaced = 1;
        }
        if (str_replace_first(cur, "cha_cliffjumper_gs_kabam_wpns_gun_right 1|gasgun", "cha_bugbite_gs_kabam_wpns_pistol_right|rightgun", new_fullId, sizeof(new_fullId))) {
            cur = new_fullId;
            replaced = 1;
        } else if (str_replace_first(cur, "cha_cliffjumper_gs_kabam_wpns_gun_right 1", "cha_bugbite_gs_kabam_wpns_pistol_right", new_fullId, sizeof(new_fullId))) {
            cur = new_fullId;
            replaced = 1;
        }
        if (str_replace_first(cur, "cha_cliffjumper_gs_kabam_00 1", "cha_bugbite_gs_kabam_00", temp, sizeof(temp))) {
            cur = temp;
            replaced = 1;
        } else if (str_replace_first(cur, "cha_cliffjumper_gs_kabam_00", "cha_bugbite_gs_kabam_00", temp, sizeof(temp))) {
            cur = temp;
            replaced = 1;
        }
        if (str_replace_first(cur, "cha_cliffjumper_gs_kabam_01 1|cha_cliffjumper_gs_kabam_01|transformed", "cha_bugbite_gs_kabam_01|transformed", new_fullId, sizeof(new_fullId))) {
            cur = new_fullId;
            replaced = 1;
        } else if (str_replace_first(cur, "cha_cliffjumper_gs_kabam_01 1", "cha_bugbite_gs_kabam_01", new_fullId, sizeof(new_fullId))) {
            cur = new_fullId;
            replaced = 1;
        } else if (str_replace_first(cur, "cha_cliffjumper_gs_kabam_01", "cha_bugbite_gs_kabam_01", new_fullId, sizeof(new_fullId))) {
            cur = new_fullId;
            replaced = 1;
        }
        if (replaced && cur != new_fullId) {
            strncpy(new_fullId, cur, sizeof(new_fullId) - 1);
        }
    }
    // 7. Sideswipe (borrows Optimus Prime S3)
    else if (strstr(bot, "sideswipe") || (g_p0_bot_id[0] && strstr(g_p0_bot_id, "sideswipe"))) {
        char temp[512] = {0};
        const char* cur = fullId;
        if (str_replace_first(cur, "cha_optimus_cin_tf_00", "cha_barricade_cin_dotm_00", temp, sizeof(temp))) {
            cur = temp;
            replaced = 1;
        }
        if (str_replace_first(cur, "cha_optimusprime_cin_tf_01", "cha_barricade_cin_dotm_01", new_fullId, sizeof(new_fullId))) {
            cur = new_fullId;
            replaced = 1;
        }
        if (replaced && cur != new_fullId) {
            strncpy(new_fullId, cur, sizeof(new_fullId) - 1);
        }
    }

    if (replaced && new_fullId[0]) {
        void* new_f_str = g_strnew(new_fullId);
        if (new_f_str && obj_ok(new_f_str)) {
            *(void**)((char*)track + 0x28) = new_f_str;
            flog("MATINEE_REMAP_TRACK bot='%s': '%s' -> '%s'", bot, fullId, new_fullId);
        }
    }
}

static void sync_actor_name_for_track(void* track) {
    if (!obj_ok(track) || !g_strnew) return;
    void* f_str = *(void**)((char*)track + 0x28); // entityFullId
    if (!f_str || !obj_ok(f_str)) return;
    char fullId[512] = {0};
    if (!read_str(f_str, fullId, sizeof(fullId)) || !fullId[0]) return;

    // Check standalone tracks (e.g. trails, effects) that don't specify Actor0/Actor1 locator
    const char* cur_bot0 = s_saved_actor0_name[0] ? s_saved_actor0_name : g_p0_bot_id;
    if (cur_bot0 && cur_bot0[0] && !strstr(fullId, "|Actor0_locator") && !strstr(fullId, "|Actor1_locator")) {
        remap_track_for_redeco(track, fullId, cur_bot0);
        f_str = *(void**)((char*)track + 0x28);
        if (f_str && obj_ok(f_str)) read_str(f_str, fullId, sizeof(fullId));
    }

    void* mc = *(void**)((char*)track + 0x80); // parentContainer
    if (!mc || !obj_ok(mc)) return;
    void* stage = *(void**)((char*)mc + 0xD0); // CurrentStage
    if (!stage || !obj_ok(stage)) return;
    void* actor_list = *(void**)((char*)stage + 0x48); // actorInfoList
    if (!actor_list || !obj_ok(actor_list)) return;
    void* items = *(void**)((char*)actor_list + 0x10);
    int cnt = *(int32_t*)((char*)actor_list + 0x18);
    if (!items || cnt <= 0) return;

    // Check Actor 0
    if (strstr(fullId, "|Actor0_locator") && cnt > 0) {
        void* info0 = *(void**)((char*)items + 0x20);
        if (info0 && obj_ok(info0)) {
            void* actor0 = *(void**)((char*)info0 + 0x38); // ActorInfo.actor
            if (actor0 && obj_ok(actor0)) {
                // 1. Capture true original bot name on first inspection
                if (s_saved_actor0_obj != actor0) {
                    void* cur_n_str = ((void*(*)(void*,void*))(g_base + 0x16A16A0))(actor0, NULL);
                    char cur_name[64] = {0};
                    if (cur_n_str && obj_ok(cur_n_str)) read_str(cur_n_str, cur_name, sizeof(cur_name));
                    s_saved_actor0_obj = actor0;
                    strncpy(s_saved_actor0_name, cur_name, sizeof(s_saved_actor0_name) - 1);
                    s_saved_actor0_name[sizeof(s_saved_actor0_name) - 1] = '\0';
                }

                // 2. Remap child mesh paths in entityFullId for redeco characters
                const char* real_bot = s_saved_actor0_name[0] ? s_saved_actor0_name : g_p0_bot_id;
                remap_track_for_redeco(track, fullId, real_bot);

                // 3. Re-read entityFullId if remapped
                f_str = *(void**)((char*)track + 0x28);
                if (f_str && obj_ok(f_str)) read_str(f_str, fullId, sizeof(fullId));

                // 4. Align Actor0 root GameObject name to what the track expects
                char exp_name[64] = {0};
                if (extract_actor_expected_name(fullId, "|Actor0_locator", exp_name, sizeof(exp_name))) {
                    void* cur_n_str = ((void*(*)(void*,void*))(g_base + 0x16A16A0))(actor0, NULL);
                    char cur_name[64] = {0};
                    if (cur_n_str && obj_ok(cur_n_str)) read_str(cur_n_str, cur_name, sizeof(cur_name));
                    if (strcmp(cur_name, exp_name) != 0) {
                        void* new_name_str = g_strnew(exp_name);
                        ((void(*)(void*,void*,void*))(g_base + 0x16A1760))(actor0, new_name_str, NULL);
                        flog("MATINEE_ALIAS actor0: '%s' -> '%s' (orig '%s')", cur_name, exp_name, s_saved_actor0_name);
                    }
                }
            }
        }
    }

    // Check Actor 1
    if (strstr(fullId, "|Actor1_locator") && cnt > 1) {
        void* info1 = *(void**)((char*)items + 0x28);
        if (info1 && obj_ok(info1)) {
            void* actor1 = *(void**)((char*)info1 + 0x38); // ActorInfo.actor
            if (actor1 && obj_ok(actor1)) {
                char exp_name[64] = {0};
                if (extract_actor_expected_name(fullId, "|Actor1_locator", exp_name, sizeof(exp_name))) {
                    void* cur_n_str = ((void*(*)(void*,void*))(g_base + 0x16A16A0))(actor1, NULL);
                    char cur_name[64] = {0};
                    if (cur_n_str && obj_ok(cur_n_str)) read_str(cur_n_str, cur_name, sizeof(cur_name));
                    if (strcmp(cur_name, exp_name) != 0 && ci_streq(cur_name, exp_name)) {
                        if (s_saved_actor1_obj != actor1) {
                            s_saved_actor1_obj = actor1;
                            strncpy(s_saved_actor1_name, cur_name, sizeof(s_saved_actor1_name) - 1);
                            s_saved_actor1_name[sizeof(s_saved_actor1_name) - 1] = '\0';
                        }
                        void* new_name_str = g_strnew(exp_name);
                        ((void(*)(void*,void*,void*))(g_base + 0x16A1760))(actor1, new_name_str, NULL);
                        flog("MATINEE_ALIAS actor1: '%s' -> '%s' (orig '%s')", cur_name, exp_name, s_saved_actor1_name);
                    }
                }
            }
        }
    }
}

void* hook_139(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT({
        sync_actor_name_for_track(a0);
    });

    void* r = H[139].orig(a0, a1, a2, a3, a4, a5, a6, a7);

    PROTECT({
        if (obj_ok(a0)) {
            char name[64] = {0};
            char fullId[512] = {0};
            void* n_str = *(void**)((char*)a0 + 0x18); // entityName
            void* f_str = *(void**)((char*)a0 + 0x28); // entityFullId
            if (n_str && obj_ok(n_str)) read_str(n_str, name, sizeof(name));
            if (f_str && obj_ok(f_str)) read_str(f_str, fullId, sizeof(fullId));
            void* entity = *(void**)((char*)a0 + 0x58); // entity GameObject
            void* anim = *(void**)((char*)a0 + 0x68);   // anim
            if (entity) {
                flog("FIXUP_BOUND track=%p name='%s' fullId='%s' entity=%p anim=%p",
                     a0, name, fullId, entity, anim);
            } else {
                flog("FIXUP_UNBOUND track=%p name='%s' fullId='%s'",
                     a0, name, fullId);
            }
        }
    });
    return r;
}
static int s_sim_trace_fight_started = 0;
static int s_sim_trace_fight_ended = 0;
static uint64_t s_sim_trace_fight_start_ms = 0;

void* hook_140(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    // DIAGNOSTIC ONLY -- no behavior change. Per-combat delimiter: every fight re-enters
    // Simulation.RegisterComponents, which resets the entire P0 combo state below, so this line
    // marks "chain state is fresh from here" and lets a raw log be split into test rounds
    // (one quality-gate scenario per fight). Logging only.
    flog("COMBAT_START: Simulation.RegisterComponents -> all P0 combo state cleared");
    tftf_reload_user_settings();
    flog("COMBAT_START: player_invincible=%d, ai_difficulty=%d", tftf_get_player_invincible(), tftf_get_ai_difficulty());
    g_p0_last_backdash_ms = 0;
    g_p1_last_backdash_ms = 0;
    s_saved_actor0_obj = NULL;
    s_saved_actor0_name[0] = 0;
    s_saved_actor1_obj = NULL;
    s_saved_actor1_name[0] = 0;
    sp3_xf_clear();
    if (a2 && obj_ok(a2)) {
        g_p0_controller = a2;
    } else {
        g_p0_controller = NULL;
    }
    if (a3 && obj_ok(a3)) {
        g_p1_controller = a3;
    } else {
        g_p1_controller = NULL;
    }
    autotest_on_combat_start();
    g_intended_special_tier = 0;
    g_sp_touch_tracking = 0;
    g_p0_block_enter_ms = 0;
    g_p1_block_enter_ms = 0;
    memset(s_sm_cache, 0, sizeof(s_sm_cache));
    s_sm_cache_count = 0;
    g_p0_block_reset_done = 0;
    g_p0_after_heavy = 0;
    g_p1_after_heavy = 0;
    g_p0_combo_ended = 0;
    g_p1_combo_ended = 0;
    g_p0_sp_buffer_deadline_ms = 0;
    g_p0_last_attack_ms = 0;
    g_p0_power_seeded = 0;
    g_p0_current_special_index = -1;
    g_ranged_boost_end_ms[0] = g_ranged_boost_end_ms[1] = 0;
    g_ranged_damage_bonus[0] = g_ranged_damage_bonus[1] = 0.0f;
    g_ranged_speed_bonus[0] = g_ranged_speed_bonus[1] = 0.0f;
    g_enemy_power_leak_end_ms = 0;
    g_enemy_power_leak_step = 0.0022f;
    g_p0_power_lock_end_ms = 0;
    g_p0_power_lock_mana = 0.0f;
    g_p1_power_lock_end_ms = 0;
    g_p1_power_lock_mana = 0.0f;
    g_p0_unstoppable_end_ms = 0;
    g_p1_unstoppable_end_ms = 0;
    g_p0_prowl_charging = 0;
    g_p0_prowl_charge_start_ms = 0;
    g_p0_prowl_charge_stacks = 0;
    g_p0_prowl_melee_buff_end_ms = 0;
    g_p0_prowl_melee_buff_stacks = 0;
    g_p1_prowl_charging = 0;
    g_p1_prowl_charge_start_ms = 0;
    g_p1_prowl_charge_stacks = 0;
    g_p1_prowl_melee_buff_end_ms = 0;
    g_p1_prowl_melee_buff_stacks = 0;
    g_p1_buffs_nullified_this_attack = 0;
    s_current_hit_active = 0;
    s_current_hit_is_last = 0;
    extern void reset_attack_end_tracker(void);
    reset_attack_end_tracker();
    s_current_hit_is_heavy = 0;
    s_current_hit_is_ranged = 0;
    s_last_hit_flags = 0;
    s_last_hit_index = 0;
    for (int i = 0; i < 2; i++) {
        s_last_dmg_atk_type[i] = 0;
        s_last_dmg_atk_level[i] = 0;
        s_last_dmg_hit_idx[i] = -1;
        s_last_dmg_type_ms[i] = 0;
    }
    s_p0_burn_expire_ms = 0;
    s_p1_burn_expire_ms = 0;
    g_p0_last_shot_ms = 0;
    g_p0_last_shot_index = 0;
    g_p0_ranged_recovery_ms = 0;
    g_p1_last_shot_ms = 0;
    g_p1_last_shot_index = 0;
    g_p1_ranged_recovery_ms = 0;

    g_p1_auto_unblock_ms = 0;
    g_p1_knockdown_active = 0;
    g_p1_wakeup_defense_active = 0;
    g_p1_wakeup_ms = 0;
    s_p1_kite_pending_action = 0;
    s_p1_kite_pending_time_ms = 0;
    s_p1_last_kite_step_ms = 0;
    s_p1_last_dash_ms = 0;
    s_p1_last_melee_ms = 0;
    s_p1_next_clean_dash_ms = 0;

    g_p0_auto_unblock_ms = 0;
    g_p0_knockdown_active = 0;
    g_p0_wakeup_defense_active = 0;
    g_p0_wakeup_ms = 0;
    s_p0_kite_pending_action = 0;
    s_p0_kite_pending_time_ms = 0;
    s_p0_last_kite_step_ms = 0;
    s_p0_last_dash_ms = 0;
    s_p0_last_melee_ms = 0;
    s_p0_last_sidestep_ms = 0;
    s_p1_last_sidestep_ms = 0;
    s_last_direct_hit_ms[0] = 0;
    s_last_direct_hit_ms[1] = 0;

    g_p1_combo_committed = 0;
    g_p1_combo_hit_count = 0;
    g_p1_combo_starter_is_medium = 0;
    g_p1_combo_next_action = 0;
    g_p1_combo_next_deadline_ms = 0;
    g_p1_combo_just_finished = 0;

    g_p0_combo_committed = 0;
    g_p0_combo_hit_count = 0;
    g_p0_combo_starter_is_medium = 0;
    g_p0_combo_next_action = 0;
    g_p0_combo_next_deadline_ms = 0;
    g_p0_combo_just_finished = 0;

    g_p1_ai_special_cancel_pending = 0;
    g_p1_ai_special_cancel_deadline_ms = 0;
    g_p1_last_ai_action_ms = 0;
    g_p1_disengage_pending = 0;
    g_p1_disengage_act = 8;
    g_p1_disengage_execute_ms = 0;
    s_p1_block_hit_count = 0;
    g_p1_force_dodge_after_block = 0;
    g_p1_force_dodge_action = 8;
    g_ai_okizeme_armed = 0;
    g_ai_okizeme_start_ms = 0;
    g_ai_okizeme_strategy = 0;
    g_ai_okizeme_step = 0;
    g_p1_anti_shoot_last_ms = 0;
    g_p1_retreat_after_combo = 0;
    g_p1_retreat_execute_ms = 0;
    g_p0_last_dodge_ms = 0;
    g_p1_last_hitreact_ms = 0;
    g_p0_ai_special_cancel_pending = 0;
    g_p0_ai_special_cancel_deadline_ms = 0;
    g_p0_last_ai_action_ms = 0;
    g_p0_disengage_pending = 0;
    g_p0_disengage_act = 8;
    g_p0_disengage_execute_ms = 0;
    s_p0_block_hit_count = 0;
    g_p0_force_dodge_after_block = 0;
    g_p0_force_dodge_action = 8;
    g_p0_okizeme_armed = 0;
    g_p0_okizeme_start_ms = 0;
    g_p0_okizeme_strategy = 0;
    g_p0_okizeme_step = 0;
    g_p0_anti_shoot_last_ms = 0;
    g_p0_retreat_after_combo = 0;
    g_p0_retreat_execute_ms = 0;
    g_p1_last_dodge_ms = 0;
    g_p0_last_hitreact_ms = 0;
    g_special_lock_end_ms[0] = 0;
    g_special_lock_end_ms[1] = 0;
    g_combat_sim_clock_ms = 1000;
    s_sim_trace_fight_started = 0;
    s_sim_trace_fight_ended = 0;
    s_sim_trace_fight_start_ms = 0;
    skill_dispatch_fight_reset();
    return H[140].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}
void* hook_141(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    PROTECT({
        flog("PC_TRANSFORM pc=%p alt=%d in_sp3=%d", a0, (int)(intptr_t)a1, sp3_xf_any());
    });
    return H[141].orig(a0,a1,a2,a3,a4,a5,a6,a7);
}

static void set_prop_active_full(void* props_ctrl, const char* name, int active) {
    if (!obj_ok(props_ctrl) || !g_strnew || !name || !name[0]) return;
    void* s = g_strnew(name);
    if (!s) return;

    // 1. Get PropData: PropsController.GetProp(name) @0xEA16C0
    void* prop_data = ((void*(*)(void*, void*, void*))(g_base + 0xEA16C0))(props_ctrl, s, NULL);
    if (!prop_data || !obj_ok(prop_data)) {
        return;
    }

    // 2. Call PropsController.SetActive(this, propName, active, client, method) @0xEA0DB8
    typedef void (*fn_props_set_active)(void*, void*, int, void*, void*);
    ((fn_props_set_active)(g_base + 0xEA0DB8))(props_ctrl, s, active ? 1 : 0, props_ctrl, NULL);

    // 3. Keep PropData._instance GameObject active at all times and toggle visibility solely via
    // PropData.SetActiveInternal (@0xEA023C, _renderers[i].enabled). Calling GameObject.SetActive(go, 0)
    // leaves _instance disabled for subsequent SP2/Heavy move events because native PropsController never
    // re-enables deactivated GameObjects.
    void* go = *(void**)((char*)prop_data + 0x60); // PropData._instance
    if (go && obj_ok(go)) {
        ((void(*)(void*, int, void*))(g_base + 0x1B50CA8))(go, 1, NULL);
    }
    ((void(*)(void*, int, void*))(g_base + 0xEA023C))(prop_data, active ? 1 : 0, NULL);
    flog("SP3_PROP_ACTIVE: prop='%s' active=%d data=%p go=%p", name, active, prop_data, go);
}

static void sp3_update_character_weapons(void* pc, int active) {
    if (!obj_ok(pc)) return;
    void* props_ctrl = *(void**)((char*)pc + 0x90);
    if (!obj_ok(props_ctrl)) return;

    int32_t pidx = *(int32_t*)((uintptr_t)pc + 0xF4);
    const char* bid = (pidx == 0) ? g_p0_bot_id : g_p1_bot_id;

    int is_optimus = 0;
    int is_ironhide = 0;
    int is_lifeline = 0;
    int is_starsaber = 0;

    if (bid && bid[0]) {
        if ((strstr(bid, "optimus") || strstr(bid, "nemesis") || strstr(bid, "ultramagnus")) &&
            strstr(bid, "primal") == NULL && strstr(bid, "cin") == NULL) {
            is_optimus = 1;
        }
        if (strstr(bid, "ironhide") && strstr(bid, "cin") == NULL) {
            is_ironhide = 1;
        }
        if (strstr(bid, "lifeline") && strstr(bid, "cin") == NULL) {
            is_lifeline = 1;
        }
        if (strstr(bid, "starsaber") && strstr(bid, "cin") == NULL) {
            is_starsaber = 1;
        }
    }

    // Fallback: check GameObject name if bot_id is empty or inconclusive
    if (!is_optimus && !is_ironhide && !is_lifeline && !is_starsaber) {
        void* go = ((void*(*)(void*, void*))(g_base + 0x169FF58))(pc, NULL);
        if (go && obj_ok(go)) {
            void* n_str = ((void*(*)(void*, void*))(g_base + 0x16A16A0))(go, NULL);
            char gname[64] = {0};
            if (n_str && obj_ok(n_str)) read_str(n_str, gname, sizeof(gname));
            if ((strstr(gname, "Optimus") || strstr(gname, "optimus") || strstr(gname, "Nemesis") || strstr(gname, "UltraMagnus")) &&
                strstr(gname, "Primal") == NULL && strstr(gname, "primal") == NULL && strstr(gname, "cin") == NULL) {
                is_optimus = 1;
            }
            if ((strstr(gname, "Ironhide") || strstr(gname, "ironhide")) && strstr(gname, "cin") == NULL) {
                is_ironhide = 1;
            }
            if ((strstr(gname, "Lifeline") || strstr(gname, "lifeline")) && strstr(gname, "cin") == NULL) {
                is_lifeline = 1;
            }
            if ((strstr(gname, "StarSaber") || strstr(gname, "starsaber")) && strstr(gname, "cin") == NULL) {
                is_starsaber = 1;
            }
        }
    }

    if (is_optimus) {
        set_prop_active_full(props_ctrl, "axe", active);
    }
    if (is_ironhide) {
        set_prop_active_full(props_ctrl, "gun", active);
    }
    if (is_lifeline) {
        int sword_active = active ? 0 : 1;
        set_prop_active_full(props_ctrl, "swordLeft", sword_active);
        set_prop_active_full(props_ctrl, "swordRight", sword_active);
    }
    if (is_starsaber) {
        int sword_active = active ? 0 : 1;
        set_prop_active_full(props_ctrl, "sword", sword_active);
        flog("SP3_WEAPON_STARSABER: sword -> %d (active=%d)", sword_active, active);
        // Hide/restore Submesh 1 (King's Sword) on character_model via sharedMaterials
        if (g_base && g_strnew) {
            void* s_cm = g_strnew("character_model");
            void* prop_data = ((void*(*)(void*, void*, void*))(g_base + 0xEA16C0))(props_ctrl, s_cm, NULL);
            if (prop_data && obj_ok(prop_data)) {
                void* r_arr = *(void**)((char*)prop_data + 0x70);
                if (r_arr && obj_ok(r_arr)) {
                    int32_t r_len = *(int32_t*)((char*)r_arr + 0x18);
                    if (r_len > 0) {
                        void* robot_renderer = *(void**)((char*)r_arr + 0x20);
                        if (robot_renderer && obj_ok(robot_renderer)) {
                            typedef void* (*fn_get_mats)(void*, void*);
                            typedef void (*fn_set_mats)(void*, void*, void*);
                            fn_get_mats get_mats = (fn_get_mats)(g_base + 0x16ADD08);
                            fn_set_mats set_mats = (fn_set_mats)(g_base + 0x16ADD48);

                            void* mats_arr = get_mats(robot_renderer, NULL);
                            if (mats_arr && obj_ok(mats_arr)) {
                                int32_t mat_cnt = *(int32_t*)((char*)mats_arr + 0x18);
                                void** mat_items = (void**)((char*)mats_arr + 0x20);

                                if (!sword_active) {
                                    // SP3 ENTER: HIDE SWORD (reduce materials to 1)
                                    if (mat_cnt >= 2 && mat_items[1]) {
                                        s_saved_starsaber_sword_mat = mat_items[1];
                                        if (g_arraynew && mat_items[0]) {
                                            void* elem_class = *(void**)mat_items[0];
                                            void* new_arr = g_arraynew(elem_class, 1);
                                            if (new_arr && obj_ok(new_arr)) {
                                                void** new_items = (void**)((char*)new_arr + 0x20);
                                                new_items[0] = mat_items[0];
                                                set_mats(robot_renderer, new_arr, NULL);
                                                flog("SP3_STARSABER_SWORD: Hidden! Saved sword_mat=%p, set mats len=1", s_saved_starsaber_sword_mat);
                                            }
                                        }
                                    }
                                } else {
                                    // SP3 EXIT: RESTORE SWORD (restore materials to 2)
                                    if (mat_cnt == 1 && s_saved_starsaber_sword_mat && g_arraynew && mat_items[0]) {
                                        void* elem_class = *(void**)mat_items[0];
                                        void* new_arr = g_arraynew(elem_class, 2);
                                        if (new_arr && obj_ok(new_arr)) {
                                            void** new_items = (void**)((char*)new_arr + 0x20);
                                            new_items[0] = mat_items[0];
                                            new_items[1] = s_saved_starsaber_sword_mat;
                                            set_mats(robot_renderer, new_arr, NULL);
                                            flog("SP3_STARSABER_SWORD: Restored! Restored sword_mat=%p, set mats len=2", s_saved_starsaber_sword_mat);
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

void autotest_set_intended_special_tier(int tier) {
    g_intended_special_tier = tier;
    g_intended_special_time_ms = propgo_now_ms();
}

void* hook_142(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r = H[142].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT({
        void* pc = fld_p(a0, 0x18);
        if (obj_ok(pc)) {
            int pidx = *(int32_t*)((uintptr_t)pc + 0xF4);
            if (pc == g_p0_controller || pidx == 0) {
                g_intended_special_tier = 0;
                g_p0_current_special_index = 3;
                pidx = 0;
            } else if (pc == g_p1_controller || pidx == 1) {
                g_p1_current_special_index = 3;
                pidx = 1;
            }
            sp3_xf_add(pc);
            sp3_update_character_weapons(pc, 1);
            flog("SP3_ENTER pc=%p pidx=%d tms=%llu", pc, pidx, (unsigned long long)propgo_now_ms());
            if (pidx == 0 || pidx == 1) {
                skill_dispatch_special_state(pidx, 3, 1);
            }
        }
    });
    return r;
}

static void reset_player_attack_chain(void* pc);

void* hook_143(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* pc = fld_p(a0, 0x18);
    sp3_xf_remove(pc);
    void* r = H[143].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    int sp3_exit_pidx = -1;
    PROTECT({
        if (obj_ok(pc)) {
            flog("SP3_EXIT pc=%p tms=%llu", pc, (unsigned long long)propgo_now_ms());
            sp3_update_character_weapons(pc, 0);
            reset_player_attack_chain(pc);

            int32_t pidx = *(int32_t*)((uintptr_t)pc + 0xF4);
            sp3_exit_pidx = pidx;
        }
        if (s_saved_actor0_obj && obj_ok(s_saved_actor0_obj) && s_saved_actor0_name[0] && g_strnew) {
            void* orig_name_str = g_strnew(s_saved_actor0_name);
            ((void(*)(void*,void*,void*))(g_base + 0x16A1760))(s_saved_actor0_obj, orig_name_str, NULL);
            flog("MATINEE_ALIAS_RESTORE actor0 -> '%s'", s_saved_actor0_name);
            s_saved_actor0_obj = NULL;
            s_saved_actor0_name[0] = 0;
        }
        if (s_saved_actor1_obj && obj_ok(s_saved_actor1_obj) && s_saved_actor1_name[0] && g_strnew) {
            void* orig_name_str = g_strnew(s_saved_actor1_name);
            ((void(*)(void*,void*,void*))(g_base + 0x16A1760))(s_saved_actor1_obj, orig_name_str, NULL);
            flog("MATINEE_ALIAS_RESTORE actor1 -> '%s'", s_saved_actor1_name);
            s_saved_actor1_obj = NULL;
            s_saved_actor1_name[0] = 0;
        }
    });
    if (sp3_exit_pidx >= 0 && sp3_exit_pidx < 2) {
        if (sp3_exit_pidx == 0 && g_p0_current_special_index == 3) {
            g_p0_current_special_index = 0;
        } else if (sp3_exit_pidx == 1 && g_p1_current_special_index == 3) {
            g_p1_current_special_index = 0;
        }
        skill_dispatch_special_state(sp3_exit_pidx, 3, 0);
    }
    return r;
}
// SP3 Testing Aid: Automatically keeps Player 0 special power gauge full (3 bars).
// Set TFTF_ENABLE_MAX_POWER_TEST to 0 to disable this testing mod and restore normal power accumulation.
// Set TFTF_ENABLE_MAX_POWER_TEST to 1 to re-enable continuous full special meter (3 bars).
#ifndef TFTF_ENABLE_MAX_POWER_TEST
#define TFTF_ENABLE_MAX_POWER_TEST 0
#endif

static void expire_charge_buffs_count(void* pc, void* bc, const char* match_str, int max_count) {
    if (!bc || !obj_ok(bc) || !match_str || !match_str[0]) return;
    PROTECT({
        // In il2cpp ARM64, BuffsController._buffs is at offset 0x40 (fallback 0x20)
        void* list = *(void**)((char*)bc + 0x40);
        if (!list || !obj_ok(list)) {
            list = *(void**)((char*)bc + 0x20);
        }
        if (list && obj_ok(list)) {
            void* items = *(void**)((char*)list + 0x10); // Array
            int32_t size = *(int32_t*)((char*)list + 0x18);
            if (items && obj_ok(items) && size > 0 && size < 128) {
                typedef void (*fn_pc_remove_buff)(void*, void*, void*);
                typedef void (*fn_bc_stop_buff)(void*, void*, int32_t, void*);
                typedef void (*fn_action_buff_invoke)(void*, void*, void*);

                fn_pc_remove_buff pc_remove = g_base ? (fn_pc_remove_buff)(g_base + 0x0117D8B0) : NULL;
                fn_bc_stop_buff bc_stop = g_base ? (fn_bc_stop_buff)(g_base + 0x00EED3C8) : NULL;
                fn_action_buff_invoke del_inv = g_base ? (fn_action_buff_invoke)(g_base + 0x01539C40) : NULL;
                void* del = *(void**)((char*)bc + 0x20); // BuffRemoved delegate

                int expired = 0;
                for (int i = size - 1; i >= 0; i--) {
                    void* buff = *(void**)((char*)items + 0x20 + i * 8);
                    if (buff && obj_ok(buff)) {
                        void* id_str_obj = *(void**)((char*)buff + 0x28);
                        void* app_str_obj = *(void**)((char*)buff + 0x38);
                        char b_id[64] = {0};
                        char a_id[64] = {0};
                        if (id_str_obj && obj_ok(id_str_obj)) read_str(id_str_obj, b_id, sizeof(b_id));
                        if (app_str_obj && obj_ok(app_str_obj)) read_str(app_str_obj, a_id, sizeof(a_id));

                        if (strstr(b_id, match_str) != NULL || strstr(a_id, match_str) != NULL) {
                            flog("EXPIRE_CHARGE: hiding icon & expiring buff %p (id='%s' app='%s' match='%s', %d/%d)",
                                 buff, b_id, a_id, match_str, expired + 1, max_count);
                            // 1. Notify HUD immediately to remove gray icon
                            if (pc && obj_ok(pc) && pc_remove) {
                                pc_remove(pc, buff, NULL);
                            }
                            if (del && obj_ok(del) && del_inv) {
                                del_inv(del, buff, NULL);
                            }
                            // 2. Stop buff in BuffsController
                            if (bc_stop) {
                                bc_stop(bc, buff, 0, NULL);
                            }
                            // 3. Mark expired and stopped
                            float dur = *(float*)((char*)buff + 0x48);
                            *(float*)((char*)buff + 0x50) = dur + 10.0f;
                            *(uint8_t*)((char*)buff + 0x6c) = 1;

                            expired++;
                            if (max_count > 0 && expired >= max_count) {
                                break;
                            }
                        }
                    }
                }
            }
        }
    });
}

static void expire_charge_buffs(void* pc, void* bc, const char* match_str) {
    expire_charge_buffs_count(pc, bc, match_str, 0);
}

static void expire_prowl_charge_buffs(void* pc, void* bc) {
    expire_charge_buffs(pc, bc, "prowl_melee_charge");
}

static void prowl_start_charge(int is_p0) {
    uint64_t now_ms = propgo_now_ms();
    uint64_t buff_end = is_p0 ? g_p0_prowl_melee_buff_end_ms : g_p1_prowl_melee_buff_end_ms;
    int charging = is_p0 ? g_p0_prowl_charging : g_p1_prowl_charging;
    if (charging || now_ms < buff_end) {
        return;
    }
    const char* who = is_p0 ? "P0" : "P1";
    if (is_p0) {
        g_p0_prowl_charging = 1;
        g_p0_prowl_charge_start_ms = now_ms;
        g_p0_prowl_charge_stacks = 1;
    } else {
        g_p1_prowl_charging = 1;
        g_p1_prowl_charge_start_ms = now_ms;
        g_p1_prowl_charge_stacks = 1;
    }

    int p_idx = is_p0 ? 0 : 1;
    skill_apply_buff_dur(p_idx, "prowl_melee_charge", 6.0f);
    flog("PROWL_CHARGE_START: [%s] applied initial charge buff", who);

    flog("PROWL_CHARGE_START: [%s] started Melee Buff charge (1/10 stacks, 54%% evade)", who);
    combat_overlay_push("[%s] 立即投降！(近战充能: 1/10层, 规避率: 54%%)", who);
}

static void prowl_finish_charge(int is_p0, const char* reason) {
    int charging = is_p0 ? g_p0_prowl_charging : g_p1_prowl_charging;
    if (!charging) return;

    uint64_t now_ms = propgo_now_ms();
    int stacks = is_p0 ? g_p0_prowl_charge_stacks : g_p1_prowl_charge_stacks;
    if (stacks < 1) stacks = 1;
    if (stacks > 10) stacks = 10;

    const char* who = is_p0 ? "P0" : "P1";
    if (is_p0) {
        g_p0_prowl_charging = 0;
        g_p0_prowl_melee_buff_end_ms = now_ms + 6000;
        g_p0_prowl_melee_buff_stacks = stacks;
    } else {
        g_p1_prowl_charging = 0;
        g_p1_prowl_melee_buff_end_ms = now_ms + 6000;
        g_p1_prowl_melee_buff_stacks = stacks;
    }

    void* pc = is_p0 ? g_p0_controller : g_p1_controller;
    void* bc = (pc && obj_ok(pc)) ? *(void**)((char*)pc + 0x88) : NULL;

    // 1. 移除灰色充能 Buff (通过 pc 通知 HUD 移除灰色图标，并在 bc 中彻底 Stop)
    expire_prowl_charge_buffs(pc, bc);

    // 2. 挂载橙色近战增益 (prowl_passive_melee_buff): 持续 6 秒，叠加 stacks 层
    int p_idx = is_p0 ? 0 : 1;
    flog("PROWL_CHARGE_FINISH: who=%s pc=%p bc=%p stacks=%d", who, pc, bc, stacks);
    for (int s = 0; s < stacks; s++) {
        skill_apply_buff_dur(p_idx, "prowl_passive_melee_buff", 6.0f);
    }
    flog("PROWL_CHARGE_FINISH: [%s] applied %d stacks of orange melee buff (6.0s)", who, stacks);

    flog("PROWL_CHARGE_FINISH: [%s] reason='%s' -> activated %d stacks melee buff (+%d%% melee dmg, 6.0s)",
         who, reason, stacks, stacks * 11);
    combat_overlay_push("[%s] 近战增益激活: %d层 (+%d%% 近战伤害, 持续6.0s)", who, stacks, stacks * 11);

    // 3. Signature: 好警察 (Good Cop / ID 2734)
    // 每次近战充能完毕（变橙色图标）时，每层充能获得4%的能量（以满能量槽计算）
    if (pc && obj_ok(pc) && g_base) {
        PROTECT({
            void* pm = *(void**)((char*)pc + 0x80);
            if (pm && obj_ok(pm)) {
                void* res_attr = *(void**)((char*)pm + 0x70);
                if (res_attr && obj_ok(res_attr)) {
                    typedef float (*fn_get_norm_mana)(void*, void*);
                    typedef void (*fn_set_norm_mana)(void*, float, void*);
                    fn_get_norm_mana get_mana = (fn_get_norm_mana)(g_base + 0x00E2FF20);
                    fn_set_norm_mana set_mana = (fn_set_norm_mana)(g_base + 0x00E2FF70);
                    float cur = get_mana(res_attr, NULL);
                    float gain = 0.04f * (float)stacks; // 4% max mana per stack
                    float new_mana = cur + gain;
                    if (new_mana > 1.0f) new_mana = 1.0f;
                    set_mana(res_attr, new_mana, NULL);
                    flog("PROWL_GOOD_COP: [%s] cur=%.2f gain=+%.2f new=%.2f (%d stacks * 4%%)", who, cur, gain, new_mana, stacks);
                    combat_overlay_push("[%s] 好警察: 获得 +%.0f%% 能量 (%d层)", who, gain * 100.0f, stacks);
                }
            }
        });
    }
}

static void give_p0_max_power(void) {
    if (sp3_xf_any()) return; // Don't interfere while casting SP3
    if (!g_p0_controller || !obj_ok(g_p0_controller)) return;
    PROTECT({
        void* pm = *(void**)((char*)g_p0_controller + 0x80);
        if (pm && obj_ok(pm) && g_base) {
            void* res_attr = *(void**)((char*)pm + 0x70);
            if (res_attr && obj_ok(res_attr)) {
                typedef void (*fn_set_norm_mana)(void*, float, void*);
                fn_set_norm_mana set_mana = (fn_set_norm_mana)(g_base + 0x00E2FF70);
                set_mana(res_attr, 1.0f, NULL);
            }
        }
    });
}

/* SP3BEAT (shipped): per simulation tick, drive the one contiguous alternate-form block for an
   active cinematic special and apply the scheduled body when it changes. */

static int is_fight_running(void) {
    if (g_base) {
        // 1. Unity timeScale check: 游戏暂停时 timeScale 必为 0.0f
        typedef float (*fn_get_ts)(void*);
        fn_get_ts get_ts = (fn_get_ts)(g_base + 0x16B6DB8); // UnityEngine.Time.get_timeScale
        if (get_ts && get_ts(NULL) <= 0.0001f) {
            return 0; // Paused via Unity timeScale!
        }

        // 2. BattleArbiter 状态检定: 必须处于 Running 且未处于 Paused
        typedef void* (*fn_get_arbiter)(void);
        fn_get_arbiter get_arbiter = (fn_get_arbiter)(g_base + 0x00CF8E28); // BattleArbiter.get_Instance
        if (get_arbiter) {
            void* arb = get_arbiter();
            if (arb && obj_ok(arb)) {
                typedef bool (*fn_is_paused)(void*, void*);
                fn_is_paused is_paused = (fn_is_paused)(g_base + 0x00CF92C4); // BattleArbiter.get_Paused
                if (is_paused && is_paused(arb, NULL)) {
                    return 0; // Paused via BattleArbiter!
                }
                if (*(uint8_t*)((char*)arb + 0xF8)) {
                    return 0; // Direct BattleArbiter._paused field
                }

                typedef bool (*fn_is_running)(void*, void*);
                fn_is_running is_running = (fn_is_running)(g_base + 0x00CF9218); // BattleArbiter.get_IsRunningFight
                if (is_running) {
                    return is_running(arb, NULL) ? 1 : 0;
                }
            }
        }
        if (g_p0_controller && obj_ok(g_p0_controller)) {
            typedef bool (*fn_input)(void*, void*);
            fn_input get_input = (fn_input)(g_base + 0x01175700); // PlayerController.get_InputEnabled
            if (get_input) {
                return get_input(g_p0_controller, NULL) ? 1 : 0;
            }
        }
    }
    return 0;
}

void* hook_145(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    void* r=H[145].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    PROTECT({

        // 1. Start with 3 full power bars (if enabled in debug settings)
        if (!g_p0_power_seeded && tftf_get_start_full_power()) {
            if (g_p0_controller && obj_ok(g_p0_controller)) {
                give_p0_max_power();
                g_p0_power_seeded = 1;
                flog("START_FULL_POWER: Seeded P0 with 3 full power bars at combat start");
            }
        }

        // 2. Smoothly drain enemy power meter if Power Leak / Burn is active
        if (g_enemy_power_leak_end_ms > 0 && g_p1_controller && obj_ok(g_p1_controller)) {
            if (strstr(g_p1_bot_id, "cheetor") != NULL) {
                g_enemy_power_leak_end_ms = 0; // 黄豹能量守护免疫
            }
            uint64_t now_ms = propgo_now_ms();
            if (now_ms < g_enemy_power_leak_end_ms) {
                void* pm = *(void**)((char*)g_p1_controller + 0x80);
                if (pm && obj_ok(pm) && g_base) {
                    void* res_attr = *(void**)((char*)pm + 0x70);
                    if (res_attr && obj_ok(res_attr)) {
                        typedef float (*fn_get_norm_mana)(void*, void*);
                        typedef void (*fn_set_norm_mana)(void*, float, void*);
                        fn_get_norm_mana get_mana = (fn_get_norm_mana)(g_base + 0x00E2FF20);
                        fn_set_norm_mana set_mana = (fn_set_norm_mana)(g_base + 0x00E2FF70);
                        float cur = get_mana(res_attr, NULL);
                        if (cur > 0.0f) {
                            float drain_step = g_enemy_power_leak_step;
                            float new_cur = cur - drain_step;
                            if (new_cur < 0.0f) new_cur = 0.0f;
                            set_mana(res_attr, new_cur, NULL);
                            if (g_p1_power_lock_end_ms > 0 && new_cur < g_p1_power_lock_mana) {
                                g_p1_power_lock_mana = new_cur;
                            }
                        }
                    }
                }
            } else {
                g_enemy_power_leak_end_ms = 0;
            }
        }

        // 3. Power Lock: prevent locked fighters from gaining any power while locked
        if (g_p1_power_lock_end_ms > 0 && g_p1_controller && obj_ok(g_p1_controller)) {
            uint64_t now_ms = propgo_now_ms();
            void* p1_attr = *(void**)((char*)g_p1_controller + 0x80);
            if (p1_attr && obj_ok(p1_attr) && g_base) {
                if (now_ms < g_p1_power_lock_end_ms) {
                    typedef float (*fn_get_norm_mana)(void*, void*);
                    typedef void (*fn_set_norm_mana)(void*, float, void*);
                    fn_get_norm_mana get_mana = (fn_get_norm_mana)(g_base + 0x00DAC794);
                    fn_set_norm_mana set_mana = (fn_set_norm_mana)(g_base + 0x00DAC7B4);
                    float cur = get_mana(p1_attr, NULL);
                    if (cur > g_p1_power_lock_mana) {
                        set_mana(p1_attr, g_p1_power_lock_mana, NULL);
                    } else if (cur < g_p1_power_lock_mana) {
                        g_p1_power_lock_mana = cur;
                    }
                } else {
                    g_p1_power_lock_end_ms = 0;
                    flog("POWER_LOCK_EXPIRED: P1 (Enemy) power lock expired");
                }
            }
        }
        if (g_p0_power_lock_end_ms > 0 && g_p0_controller && obj_ok(g_p0_controller)) {
            uint64_t now_ms = propgo_now_ms();
            void* p0_attr = *(void**)((char*)g_p0_controller + 0x80);
            if (p0_attr && obj_ok(p0_attr) && g_base) {
                if (now_ms < g_p0_power_lock_end_ms) {
                    typedef float (*fn_get_norm_mana)(void*, void*);
                    typedef void (*fn_set_norm_mana)(void*, float, void*);
                    fn_get_norm_mana get_mana = (fn_get_norm_mana)(g_base + 0x00DAC794);
                    fn_set_norm_mana set_mana = (fn_set_norm_mana)(g_base + 0x00DAC7B4);
                    float cur = get_mana(p0_attr, NULL);
                    if (cur > g_p0_power_lock_mana) {
                        set_mana(p0_attr, g_p0_power_lock_mana, NULL);
                    } else if (cur < g_p0_power_lock_mana) {
                        g_p0_power_lock_mana = cur;
                    }
                } else {
                    g_p0_power_lock_end_ms = 0;
                    flog("POWER_LOCK_EXPIRED: P0 (Player) power lock expired");
                }
            }
        }

        // 4. Prowl Melee Buff charging progression (0.5s = 500ms per stack, up to 10 stacks)
        uint64_t now_ms = propgo_now_ms();
        if (g_p0_prowl_charging) {
            uint64_t elapsed = now_ms - g_p0_prowl_charge_start_ms;
            int new_stacks = 1 + (int)(elapsed / 500);
            if (new_stacks > 10) new_stacks = 10;

            if (new_stacks > g_p0_prowl_charge_stacks) {
                int diff = new_stacks - g_p0_prowl_charge_stacks;
                g_p0_prowl_charge_stacks = new_stacks;
                for (int s = 0; s < diff; s++) {
                    skill_apply_buff_dur(0, "prowl_melee_charge", 6.0f);
                }
                flog("PROWL_CHARGE: P0 stack increased to %d/10", new_stacks);
                combat_overlay_push("[P0] 近战充能: %d/10层 (规避率: 54%%)", new_stacks);
            }
            if (new_stacks >= 10 && elapsed >= 5000) {
                prowl_finish_charge(1, "max 10 stacks reached");
            }
        }
        if (g_p1_prowl_charging) {
            uint64_t elapsed = now_ms - g_p1_prowl_charge_start_ms;
            int new_stacks = 1 + (int)(elapsed / 500);
            if (new_stacks > 10) new_stacks = 10;

            if (new_stacks > g_p1_prowl_charge_stacks) {
                int diff = new_stacks - g_p1_prowl_charge_stacks;
                g_p1_prowl_charge_stacks = new_stacks;
                for (int s = 0; s < diff; s++) {
                    skill_apply_buff_dur(1, "prowl_melee_charge", 6.0f);
                }
                flog("PROWL_CHARGE: P1 stack increased to %d/10", new_stacks);
                combat_overlay_push("[P1] 近战充能: %d/10层 (规避率: 54%%)", new_stacks);
            }
            if (new_stacks >= 10 && elapsed >= 5000) {
                prowl_finish_charge(0, "max 10 stacks reached");
            }
        }

        // GATE-04: an idle gap longer than the combo window ends the chain. Nothing native was
        // observable for this -- waiting in place left l untouched and produced no reset line -- yet
        // the required behaviour is that attacking again after a pause starts at L1/M1.
        if (g_p0_controller && obj_ok(g_p0_controller)) {
            typedef int (*fn_is_attacking)(void*, void*);
            fn_is_attacking is_atk = (fn_is_attacking)(g_base + 0x11752C8);
            if (is_atk && is_atk(g_p0_controller, NULL)) {
                // While P0 is actively attacking or in attack recovery, keep the combo window fresh
                g_p0_last_attack_ms = propgo_now_ms();
            } else if (g_p0_last_attack_ms) {
                uint64_t idle = propgo_now_ms() - g_p0_last_attack_ms;
                if (idle >= COMBO_IDLE_RESET_MS) {
                    g_p0_last_attack_ms = 0;
                    flog("COMBAT_IDLE: %llu ms without an attack (>= %d ms window) -> reset attack chain to L1",
                         (unsigned long long)idle, COMBO_IDLE_RESET_MS);
                    reset_player_attack_chain(g_p0_controller);
                    g_p0_combo_ended = 0;
                    g_p0_after_heavy = 0;
                }
            }
        }
        if (g_p0_block_enter_ms > 0 && !g_p0_block_reset_done && g_p0_controller) {
            uint64_t held = propgo_now_ms() - g_p0_block_enter_ms;
            if (held >= 200) {
                g_p0_block_reset_done = 1;
                flog("BLOCK_HELD: P0 held guard stance for %llu ms >= 200ms -> attack chain reset to L1", (unsigned long long)held);
                reset_player_attack_chain(g_p0_controller);
            }
        }
        if (g_p0_controller && obj_ok(g_p0_controller) &&
            g_p1_controller && obj_ok(g_p1_controller) &&
            g_p0_last_hp > 0.001f && g_p1_last_hp > 0.001f &&
            is_fight_running()) {
            float dt_sec = 0.0f;
            typedef float (*fn_get_dt)(void*);
            fn_get_dt get_dt = (fn_get_dt)(g_base + 0x16B6C08); // UnityEngine.Time.get_deltaTime
            if (get_dt) {
                dt_sec = get_dt(NULL);
            }
            if (dt_sec > 0.0001f) {
                if (dt_sec > 0.1f) dt_sec = 0.1f; // 单帧跃迁最高保护在 100ms
                uint32_t dt_ms = (uint32_t)(dt_sec * 1000.0f);
                if (dt_ms == 0) dt_ms = 1;
                g_combat_sim_clock_ms += dt_ms;
                uint64_t now_ms = propgo_now_ms();
                if (g_p0_sp_buffer_deadline_ms > 0) {
                    if (now_ms <= g_p0_sp_buffer_deadline_ms && obj_ok(g_p0_controller)) {
                        g_sp_dispatching_internal = 1;
                        void* sp_res = hook_154(g_p0_controller, (void*)(intptr_t)0x200, NULL, NULL, NULL, NULL, NULL, NULL);
                        g_sp_dispatching_internal = 0;
                        if ((uintptr_t)sp_res != 0) {
                            g_p0_sp_buffer_deadline_ms = 0;
                            flog("SP_GESTURE: buffered special action fired successfully!");
                        }
                    } else {
                        g_p0_sp_buffer_deadline_ms = 0;
                    }
                }
                skill_dispatch_simulation_tick(now_ms);
                process_waiting_attack_events_tick(now_ms);
            }
        }
        // HP tracking (Hit reactions are natively handled via slot 165 PlayerHitReactState.OnEnter)
        if (g_p0_combat_character && obj_ok(g_p0_combat_character)) {
            typedef float (*fn_get_hp)(void*, void*);
            fn_get_hp get_hp = (fn_get_hp)(g_base + 0xDAC660); // get_Health
            g_p0_last_hp = get_hp(g_p0_combat_character, NULL);
        }
        if (g_p1_combat_character && obj_ok(g_p1_combat_character)) {
            typedef float (*fn_get_hp)(void*, void*);
            fn_get_hp get_hp = (fn_get_hp)(g_base + 0xDAC660); // get_Health
            g_p1_last_hp = get_hp(g_p1_combat_character, NULL);
        }
        if (g_p0_controller && obj_ok(g_p0_controller) && g_p1_controller && obj_ok(g_p1_controller)) {
            if (!s_sim_trace_fight_started && is_fight_running() && g_p0_last_hp > 0.001f && g_p1_last_hp > 0.001f) {
                s_sim_trace_fight_started = 1;
                s_sim_trace_fight_start_ms = propgo_now_ms();
                flog("[SIM_TRACE] FIGHT_START p0=%s p1=%s hp0=%.0f hp1=%.0f tms=%llu",
                     g_p0_bot_id[0] ? g_p0_bot_id : "?",
                     g_p1_bot_id[0] ? g_p1_bot_id : "?",
                     g_p0_last_hp, g_p1_last_hp,
                     (unsigned long long)s_sim_trace_fight_start_ms);
            } else if (s_sim_trace_fight_started && !s_sim_trace_fight_ended &&
                       (g_p0_last_hp <= 0.001f || g_p1_last_hp <= 0.001f)) {
                s_sim_trace_fight_ended = 1;
                uint64_t end_ms = propgo_now_ms();
                uint64_t dur = (end_ms >= s_sim_trace_fight_start_ms) ? (end_ms - s_sim_trace_fight_start_ms) : 0;
                int winner = (g_p1_last_hp <= 0.001f) ? 0 : 1;
                flog("[SIM_TRACE] FIGHT_END winner=P%d hp0=%.0f hp1=%.0f dur_ms=%llu tms=%llu",
                     winner, g_p0_last_hp, g_p1_last_hp,
                     (unsigned long long)dur, (unsigned long long)end_ms);
            }
        }

        // Poll GetMouseButtonDown in hook_145 for resilient portrait double-tap detection (HUD visible or hidden)
        if (g_base) {
            typedef int (*fn_get_mouse_down)(int);
            fn_get_mouse_down get_mouse_down = (fn_get_mouse_down)(g_base + 0x21BBEF8);
            if (get_mouse_down && get_mouse_down(0)) {
                on_portrait_press_down(g_active_hud_screen);
            }
        }
#ifdef TFTF_AUTOTEST
        if (g_p0_controller && obj_ok(g_p0_controller) &&
            *(uint8_t*)((uintptr_t)g_p0_controller + 0x139) == 1) {
            autotest_on_simulate_tick(g_p0_controller, 0);
        }
        if (g_p1_controller && obj_ok(g_p1_controller) &&
            *(uint8_t*)((uintptr_t)g_p1_controller + 0x139) == 1) {
            autotest_on_simulate_tick(g_p1_controller, 1);
        }
#endif
    });
    return r;
}
// AIRANGE (slot 146): the shipped AI behavior tree receives the valid Default/Ranged
// profile data but does not select its basic Attack action at distance. Run normal
// simulation first, then request the same Attack action used by the stock ranged node.
// CanShoot supplies availability and out-of-melee-range gates; TryExecuteAction retains
// normal action-state, hit-stun, recovery, and blocked-action checks. No custom range/cooldown.
static int bot_has_ranged_heavy(const char* bot_id) {
    if (!bot_id || !bot_id[0]) return 0;
    static const char* s_ranged_heavy_bots[] = {
        "barricade",
        "blaster",
        "bludgeon",
        "cliffjumper",
        "galvatron",
        "grimlock",
        "hound",
        "ironhide",
        "jazz",
        "jetfire",
        "megatron",
        "megatronus",
        "mixmaster",
        "necrotronus",
        "plane",
        "rodimus",
        "scorponok",
        "sharkticon",
        "shockwave",
        "starscream",
        "slipstream",
        "soundwave",
        "soundblast",
        "thundercracker",
        "ultramagnus",
        "waspinator",
        "primal",
        "swoop",
        NULL
    };
    for (int i = 0; s_ranged_heavy_bots[i]; i++) {
        if (strstr(bot_id, s_ranged_heavy_bots[i]) != NULL) {
            return 1;
        }
    }
    return 0;
}

void hook_146(void* self, float dT, void* method){
    int frozen = 0;
    int is_p0 = 0;
    PROTECT({
        void* ai_pc = fld_p(self, 0x90);                        // AIController.PlayerController (@0x90)
        if (obj_ok(ai_pc)) {
            int32_t p_idx = *(int32_t*)((uintptr_t)ai_pc + 0xF4);
            if (p_idx == 0) {
                is_p0 = 1;
                // For Player 0, only simulate if AutoFight is currently active!
                int af_active = 0;
                if (g_base) {
                    af_active = ((int(*)(void*))(g_base + 0xC9CEB0))(NULL); // AutoFightManager.get_AutoFightIsActive() (@0xC9CEB0)
                }
                if (!af_active) {
                    // AutoFight is OFF: human manual control, pause AI simulation
                    return;
                }
            } else if (tftf_get_freeze_enemy_ai()) {
                frozen = 1;
            }
        }
    });
    if (frozen) {
        static unsigned frozen_lines = 0;
        if (frozen_lines < 8) { frozen_lines++; flog("ENEMY_AI_FROZEN: skipped AIController.Simulate (marker file present) ai=%p", self); }
        return;
    }
    ((fn_ai_simulate)H[146].orig)(self,dT,method);
    PROTECT({
        void* player = fld_p(self, 0x90);                    // AIController.PlayerController (@0x90)
        if (obj_ok(player) && fld_p(player, 0x10)) {
            int32_t pidx = *(int32_t*)((uintptr_t)player + 0xF4);
            int input_enabled = *(uint8_t*)((uintptr_t)player + 0x139);
            if (pidx == 1 && input_enabled == 1) {
                int ai_diff = tftf_get_ai_difficulty();
                if (ai_diff >= 1) {
                    uint64_t now_ms = propgo_now_ms();

                    // 统一中招硬直判定：非霸体状态下处于 HitStun / Stun 时跳过全部主动 AI 动作注入
                    int is_hit = ((int(*)(void*,void*))(g_base + 0x1173D94))(player, NULL); // get_HitStunned
                    int is_stun = ((int(*)(void*,void*))(g_base + 0x1173E28))(player, NULL); // get_Stunned
                    int p1_unstop = skill_is_unstoppable(1);
                    int in_hitreact = (!p1_unstop) && (is_hit || is_stun);

                    // 3. Auto Unblock Timer (Release guard when incoming bullet/attack window has ended)
                    if (g_p1_auto_unblock_ms > 0 && now_ms >= g_p1_auto_unblock_ms) {
                        int is_blk = ((int(*)(void*,void*))(g_base + 0x11737F8))(player, NULL);
                        if (is_blk) {
                            ((int(*)(void*,int,void*))(g_base + 0x1179AF4))(player, 4, NULL); // ReleaseBlock
                            flog("AI_DEFENSE: P1 released auto-block after shot passed");
                        }
                        g_p1_auto_unblock_ms = 0;
                    }

                    if (!in_hitreact) {
                    // 0. Committed 5-Hit Melee Combo Chain Execution for P1
                    if (g_p1_combo_committed && !g_p1_combo_ended && g_p1_combo_next_action > 0) {
                        if (now_ms <= g_p1_combo_next_deadline_ms) {
                            int can_att = ((int(*)(void*,void*))(g_base + 0x11737B4))(player, NULL); // CanAttack
                            int att_win = ((int(*)(void*,void*))(g_base + 0x1173F94))(player, NULL); // AttackWindow
                            if (can_att || att_win) {
                                int fired = ((int(*)(void*,int,void*))(g_base + 0x1179AF4))(player, g_p1_combo_next_action, NULL);
                                if (fired) {
                                    flog("AI_COMBO: P1 successfully executed combo action %d (hit %d)",
                                         g_p1_combo_next_action, g_p1_combo_hit_count);
                                    g_p1_combo_next_action = 0;
                                }
                            }
                        } else {
                            flog("AI_COMBO: P1 combo action %d timed out (+550ms), dropped commitment", g_p1_combo_next_action);
                            g_p1_combo_committed = 0;
                            g_p1_combo_hit_count = 0;
                            g_p1_combo_next_action = 0;
                        }
                    }

                    // 1. Pending Special Attack Cancel
                    if (g_p1_ai_special_cancel_pending) {
                        if (now_ms <= g_p1_ai_special_cancel_deadline_ms) {
                            int fired = ((int(*)(void*,int,void*))(g_base + 0x1179AF4))(player, 0x200, NULL);
                            if (fired) {
                                g_p1_ai_special_cancel_pending = 0;
                                flog("AI_DIFF: P1 SpecialAttack cancel succeeded on simulate tick!");
                            }
                        } else {
                            g_p1_ai_special_cancel_pending = 0;
                        }
                    }

                    // 2. Post-combo Safe Retreat (Avoid free retaliatory L1 after combo ender)
                    if (g_p1_retreat_after_combo) {
                        if (now_ms >= g_p1_retreat_execute_ms) {
                            int escaped = ((int(*)(void*,int,void*))(g_base + 0x1179AF4))(player, 8, NULL); // Action.Dodge = 8
                            if (escaped) {
                                g_p1_retreat_after_combo = 0;
                                flog("AI_DIFF: P1 post-combo safe retreat Dodge executed!");
                            } else if (now_ms > g_p1_retreat_execute_ms + 350) {
                                g_p1_retreat_after_combo = 0;
                            }
                        }
                    }

                    // 4. Wakeup Defense against Meaty Pressure
                    if (g_p1_knockdown_active) {
                        g_p1_knockdown_active = 0;
                        g_p1_wakeup_defense_active = 1;
                        g_p1_wakeup_ms = now_ms;
                        flog("AI_WAKEUP: P1 stood up / regained input at %llu ms", (unsigned long long)now_ms);
                    }
                    if (g_p1_wakeup_defense_active) {
                        if (now_ms - g_p1_wakeup_ms <= 350) {
                            float dist = ((float(*)(void*,void*))(g_base + 0x1175A28))(player, NULL);
                            if (dist > 0.01f && dist < 3.2f) {
                                int sp = ((int(*)(void*,void*))(g_base + 0x1173FA4))(player, NULL);
                                if (sp >= 1 && (rand() % 100 < 40)) {
                                    ((int(*)(void*,int,void*))(g_base + 0x1179AF4))(player, 0x200, NULL);
                                    flog("AI_WAKEUP: P1 wakeup reversal Special Attack executed!");
                                } else {
                                    // 70% Block, 30% Sidestep
                                    int act = (rand() % 100 < 70) ? 2 : ((rand() % 2 == 0) ? 64 : 128);
                                    ((int(*)(void*,int,void*))(g_base + 0x1179AF4))(player, act, NULL);
                                    if (act == 2) g_p1_auto_unblock_ms = now_ms + 400;
                                    flog("AI_WAKEUP: P1 wakeup safe defense (act=%d) executed! (dist=%.2f)", act, dist);
                                }
                                g_p1_wakeup_defense_active = 0;
                            }
                        } else {
                            g_p1_wakeup_defense_active = 0;
                        }
                    }

                    // 5. Tactical Range Gap-Closing (Clean Dash Initiation, zero M2 fallback):
                    if (now_ms >= s_p1_next_clean_dash_ms) {
                        float dist = ((float(*)(void*,void*))(g_base + 0x1175A28))(player, NULL);
                        int is_att = ((int(*)(void*,void*))(g_base + 0x11752C8))(player, NULL);
                        int is_blk = ((int(*)(void*,void*))(g_base + 0x11737F8))(player, NULL);
                        int is_side = ((int(*)(void*,void*))(g_base + 0x1175590))(player, NULL);
                        int can_act = ((int(*)(void*,void*))(g_base + 0x1175714))(player, NULL);
                        int can_run = ((int(*)(void*,void*))(g_base + 0x1175238))(player, NULL);

                        if (dist >= 3.5f && can_act && can_run && !is_att && !is_blk && !is_side && !in_hitreact &&
                            (now_ms - g_p1_last_hitreact_ms >= 1200) &&
                            !g_p1_knockdown_active && !g_p1_wakeup_defense_active &&
                            !g_p1_combo_committed && !g_p1_ai_special_cancel_pending && !g_p1_retreat_after_combo) {
                            reset_player_attack_chain(player);
                            s_p1_next_clean_dash_ms = now_ms + 1800 + (rand() % 600);
                            ((int(*)(void*,int,void*))(g_base + 0x1179AF4))(player, 32, NULL); // Action.Dash = 32
                            flog("AI_COMBAT: P1 initiated clean range dash (dist=%.2f)", dist);
                        }
                    }

                    // 6. Generic Special-Bait Hook (e.g. Confused): Raises AI SP trigger rate even in neutral on all AI difficulties
                    if (skill_dispatch_ai_special_bait_check(1)) {
                        static uint64_t s_p1_sp_bait_ms = 0;
                        if (now_ms >= s_p1_sp_bait_ms + 650) {
                            s_p1_sp_bait_ms = now_ms;
                            int is_att_b = ((int(*)(void*,void*))(g_base + 0x11752C8))(player, NULL);
                            int is_blk_b = ((int(*)(void*,void*))(g_base + 0x11737F8))(player, NULL);
                            int can_act_b = ((int(*)(void*,void*))(g_base + 0x1175714))(player, NULL);
                            float dist_b = ((float(*)(void*,void*))(g_base + 0x1175A28))(player, NULL);
                            int sp_b = ((int(*)(void*,void*))(g_base + 0x1173FA4))(player, NULL);
                            if (!in_hitreact && !is_att_b && !is_blk_b && can_act_b &&
                                !g_p1_combo_committed && !g_p1_ai_special_cancel_pending &&
                                sp_b >= 1 && dist_b < 35.0f && !skill_is_special_tier_locked(1, sp_b) &&
                                (rand() % 100 < 40)) {
                                int fired_b = ((int(*)(void*,int,void*))(g_base + 0x1179AF4))(player, 0x200, NULL);
                                if (fired_b) {
                                    flog("AI_BAIT: P1 cast SpecialAttack (tier=%d) under Special-Bait/Confused (diff=%d)", sp_b, ai_diff);
                                }
                            }
                        }
                    }
                    } // end !in_hitreact
                }
            } else if (pidx == 0 && input_enabled == 1 && is_p0) {
                // Player 0 (AutoFight Friendly AI) - Upgraded to 六道狂乱 (Difficulty 3)!
                int ai_diff = 3;
                uint64_t now_ms = propgo_now_ms();

                // 0. Committed 5-Hit Melee Combo Chain Execution for P0 (AutoFight)
                if (g_p0_combo_committed && g_p0_combo_next_action > 0) {
                    if (now_ms <= g_p0_combo_next_deadline_ms) {
                        int can_att = ((int(*)(void*,void*))(g_base + 0x11737B4))(player, NULL); // CanAttack
                        int att_win = ((int(*)(void*,void*))(g_base + 0x1173F94))(player, NULL); // AttackWindow
                        if (can_att || att_win) {
                            int fired = ((int(*)(void*,int,void*))(g_base + 0x1179AF4))(player, g_p0_combo_next_action, NULL);
                            if (fired) {
                                flog("AI_COMBO: P0 (AutoFight) successfully executed combo action %d (hit %d)",
                                     g_p0_combo_next_action, g_p0_combo_hit_count);
                                g_p0_combo_next_action = 0;
                            }
                        }
                    } else {
                        g_p0_combo_committed = 0;
                        g_p0_combo_hit_count = 0;
                        g_p0_combo_next_action = 0;
                    }
                }

                // 1. Pending Special Attack Cancel
                if (g_p0_ai_special_cancel_pending) {
                    if (now_ms <= g_p0_ai_special_cancel_deadline_ms) {
                        int fired = ((int(*)(void*,int,void*))(g_base + 0x1179AF4))(player, 0x200, NULL);
                        if (fired) {
                            g_p0_ai_special_cancel_pending = 0;
                            flog("AI_DIFF: P0 (AutoFight) SpecialAttack cancel succeeded on simulate tick!");
                        }
                    } else {
                        g_p0_ai_special_cancel_pending = 0;
                    }
                }

                // 2. Post-combo Safe Retreat (Avoid free retaliatory L1 after combo ender)
                int is_hit = ((int(*)(void*,void*))(g_base + 0x1173D94))(player, NULL); // get_HitStunned
                int is_stun = ((int(*)(void*,void*))(g_base + 0x1173E28))(player, NULL); // get_Stunned
                int in_hitreact = is_hit || is_stun || (now_ms - g_p0_last_hitreact_ms < 400);

                if (g_p0_retreat_after_combo) {
                    if (in_hitreact) {
                        g_p0_retreat_after_combo = 0;
                    } else if (now_ms >= g_p0_retreat_execute_ms) {
                        int escaped = ((int(*)(void*,int,void*))(g_base + 0x1179AF4))(player, 8, NULL); // Action.Dodge = 8
                        if (escaped) {
                            g_p0_retreat_after_combo = 0;
                            flog("AI_DIFF: P0 (AutoFight) post-combo safe retreat Dodge executed!");
                        } else if (now_ms > g_p0_retreat_execute_ms + 350) {
                            g_p0_retreat_after_combo = 0;
                        }
                    }
                }

                // 3. Auto Unblock Timer for P0
                if (g_p0_auto_unblock_ms > 0 && now_ms >= g_p0_auto_unblock_ms) {
                    int is_blk = ((int(*)(void*,void*))(g_base + 0x11737F8))(player, NULL);
                    if (is_blk) {
                        ((int(*)(void*,int,void*))(g_base + 0x1179AF4))(player, 4, NULL); // ReleaseBlock
                        flog("AI_DEFENSE: P0 (AutoFight) released auto-block after shot passed");
                    }
                    g_p0_auto_unblock_ms = 0;
                }

                // 4. Wakeup Defense against Meaty Pressure for P0
                if (g_p0_knockdown_active) {
                    g_p0_knockdown_active = 0;
                    g_p0_wakeup_defense_active = 1;
                    g_p0_wakeup_ms = now_ms;
                    flog("AI_WAKEUP: P0 (AutoFight) stood up / regained input at %llu ms", (unsigned long long)now_ms);
                }
                if (g_p0_wakeup_defense_active) {
                    if (now_ms - g_p0_wakeup_ms <= 350) {
                        float dist = ((float(*)(void*,void*))(g_base + 0x1175A28))(player, NULL);
                        if (dist > 0.01f && dist < 3.2f) {
                            int sp = ((int(*)(void*,void*))(g_base + 0x1173FA4))(player, NULL);
                            if (sp >= 1 && (rand() % 100 < 40)) {
                                ((int(*)(void*,int,void*))(g_base + 0x1179AF4))(player, 0x200, NULL);
                                flog("AI_WAKEUP: P0 (AutoFight) wakeup reversal Special Attack executed!");
                            } else {
                                // 70% Block, 30% Sidestep
                                int act = (rand() % 100 < 70) ? 2 : ((rand() % 2 == 0) ? 64 : 128);
                                ((int(*)(void*,int,void*))(g_base + 0x1179AF4))(player, act, NULL);
                                if (act == 2) g_p0_auto_unblock_ms = now_ms + 400;
                                flog("AI_WAKEUP: P0 (AutoFight) wakeup safe defense (act=%d) executed! (dist=%.2f)", act, dist);
                            }
                            g_p0_wakeup_defense_active = 0;
                        }
                    } else {
                        g_p0_wakeup_defense_active = 0;
                    }
                }

                // 5. 自动战斗原生行为树驱动 (由 H[146].orig 全权负责)
            }
        }
    });
}
void* hook_147(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    flog("BOTDUPEDCHECK suppressed -> return 0");
    return NULL;
}
void* hook_148(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    return NULL;
}
void* hook_149(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7){
    return NULL;
}
void* hook_150(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    int rating = (int)(intptr_t)a2;
    if (rating < 10000) {
        void* card = (a0 && obj_ok(a0)) ? *(void**)((char*)a0 + 0x10) : NULL;
        void* boss = (card && obj_ok(card)) ? *(void**)((char*)card + 0x358) : NULL;
        void* ch = (boss && obj_ok(boss)) ? *(void**)((char*)boss + 0x30) : NULL;
        char ch_str[64] = "";
        if (ch && obj_ok(ch)) {
            int len = *(int*)((char*)ch + 0x10);
            uint16_t* chars = (uint16_t*)((char*)ch + 0x14);
            if (len > 0 && len < 60) {
                for (int i = 0; i < len; i++) ch_str[i] = (char)chars[i];
                ch_str[len] = 0;
            }
        }
        if (boss && obj_ok(boss) && ch_str[0]) {
            int rank = *(int*)((char*)boss + 0x60);
            int level = *(int*)((char*)boss + 0x64);
            rating = calc_enemy_rating(ch_str, rank, level);
            a2 = (void*)(intptr_t)rating;
            LOG("CALC_RATING_CB: fixed rating %s (rank %d lvl %d) -> %d", ch_str, rank, level, rating);
        }
    }
    return H[150].orig(a0, a1, a2, a3, a4, a5, a6, a7);
}
void* hook_151(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* boss = (a0 && obj_ok(a0)) ? *(void**)((char*)a0 + 0x358) : NULL;
    void* ch = (boss && obj_ok(boss)) ? *(void**)((char*)boss + 0x30) : NULL;
    char ch_str[64] = "";
    if (ch && obj_ok(ch)) {
        int len = *(int*)((char*)ch + 0x10);
        uint16_t* chars = (uint16_t*)((char*)ch + 0x14);
        if (len > 0 && len < 60) {
            for (int i = 0; i < len; i++) ch_str[i] = (char)chars[i];
            ch_str[len] = 0;
        }
    }
    int rank = (boss && obj_ok(boss)) ? *(int*)((char*)boss + 0x60) : -1;
    int level = (boss && obj_ok(boss)) ? *(int*)((char*)boss + 0x64) : -1;
    flog("CALCULATE_NODE_RATING: card=%p boss=%p ch='%s' rank=%d lvl=%d",
         a0, boss, ch_str, rank, level);
    void* r = H[151].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    PROTECT({
        if (a0 && obj_ok(a0) && boss && obj_ok(boss) && ch_str[0]) {
            void* aligner = *(void**)((char*)a0 + 0xF8);
            if (aligner && obj_ok(aligner)) {
                void (*safe_set_active)(void*, int, void*) = (void(*)(void*, int, void*))(g_base + 0xDD4258);
                safe_set_active(aligner, 1, NULL);
                flog("HOOK_151: activated aligner %p for card %p (boss=%s)", aligner, a0, ch_str);
            }
            *(uint8_t*)((char*)a0 + 0x48) = 1; // IsVisible = true
        }
    });
    return r;
}
void* hook_152(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (a1 && obj_ok(a1)) {
        int* p_rating = (int*)((char*)a1 + 0x38);
        if (*p_rating <= 0 && g_last_enemy_pi > 0) {
            *p_rating = g_last_enemy_pi;
            LOG("HUD_RATING_OVERRIDE: fixed rating -> %d", g_last_enemy_pi);
        }
        int* p_rarity = (int*)((char*)a1 + 0x3C);
        if (*p_rarity <= 0) {
            *p_rarity = 5;
            LOG("HUD_RARITY_OVERRIDE: fixed rarity -> 5");
        }
    }
    return H[152].orig(a0, a1, a2, a3, a4, a5, a6, a7);
}

static void reset_player_attack_chain(void* pc) {
    if (!obj_ok(pc)) return;
    int32_t p_idx = *(int32_t*)((uintptr_t)pc + 0xF4);
    if (p_idx == 0) {
        g_p0_controller = pc;
        g_p0_last_attack_ms = 0;                 // the idle window restarts from the next attack
        g_p0_l4_active = 0;
        g_p0_m2_active = 0;
        *(uint32_t*)((uintptr_t)pc + 0x1c0) = 0; // _lightAttackIndex = 0
        *(uint32_t*)((uintptr_t)pc + 0x1c4) = 0; // _mediumAttackIndex = 0
        *(uint32_t*)((uintptr_t)pc + 0x1c8) = 0; // _rangedAttackIndex = 0
        flog("RESET_ATTACK_CHAIN on p0 pc=%p (caller=%p)", pc, __builtin_return_address(0));
    } else if (p_idx == 1) {
        g_p1_controller = pc;
        g_p1_l4_active = 0;
        g_p1_m2_active = 0;
        *(uint32_t*)((uintptr_t)pc + 0x1c0) = 0; // _lightAttackIndex = 0
        *(uint32_t*)((uintptr_t)pc + 0x1c4) = 0; // _mediumAttackIndex = 0
        *(uint32_t*)((uintptr_t)pc + 0x1c8) = 0; // _rangedAttackIndex = 0
        flog("RESET_ATTACK_CHAIN on p1 pc=%p (caller=%p)", pc, __builtin_return_address(0));
    }
}

void* hook_153(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7){
    int index = (int)(intptr_t)a1;
    flog("SPECIAL_ATTACK index=%d called on controller=%p (p0=%p, is_p0=%d)",
         index, self, g_p0_controller, (self == g_p0_controller));
    if (self == g_p0_controller || (obj_ok(self) && *(int32_t*)((uintptr_t)self + 0xF4) == 0)) {
        g_intended_special_tier = 0;
        g_p0_current_special_index = index;
        g_p1_buffs_nullified_this_attack = 0;
        reset_player_attack_chain(self);
        g_p0_combo_ended = 0;
        g_p0_after_heavy = 0;
        // 警车释放S技，无论打没打中，立刻打断充能
        if (strstr(g_p0_bot_id, "prowl") != NULL && g_p0_prowl_charging) {
            prowl_finish_charge(1, "special attack start (hook_153)");
        }
        // 1-based index (1=SP1, 2=SP2, 3=SP3)
        int sp_action_p0 = (index == 1) ? 16 : ((index == 2) ? 320 : 64);
        skill_dispatch_attack_start(0, 0x200 + index);
        skill_dispatch_attack_start(0, sp_action_p0);
    } else if (self == g_p1_controller || (obj_ok(self) && *(int32_t*)((uintptr_t)self + 0xF4) == 1)) {
        reset_player_attack_chain(self);
        if (strstr(g_p1_bot_id, "prowl") != NULL && g_p1_prowl_charging) {
            prowl_finish_charge(0, "special attack start (hook_153)");
        }
        // 1-based index (1=SP1, 2=SP2, 3=SP3)
        int sp_action_p1 = (index == 1) ? 16 : ((index == 2) ? 320 : 64);
        skill_dispatch_attack_start(1, 0x200 + index);
        skill_dispatch_attack_start(1, sp_action_p1);
    }
    void* r = H[153].orig(self, a1, a2, a3, a4, a5, a6, a7);
    PROTECT({
        ensure_p0_power_rounding(self);
    });
    return r;
}
static int is_pc_in_heavy_state(void* pc) {
    if (!obj_ok(pc)) return 0;
    void* cur_state = *(void**)((char*)pc + 0x48);
    if (!obj_ok(cur_state)) return 0;
    void* sname_obj = *(void**)((char*)cur_state + 0x10);
    if (!obj_ok(sname_obj)) return 0;
    char sname[32] = {0};
    read_str(sname_obj, sname, sizeof(sname));
    return (strcmp(sname, "HeavyAttack") == 0 || strcmp(sname, "HeavyCharge") == 0);
}

/*
 * Check whether Light/Dash/Heavy actions should be suppressed during finisher/heavy recovery.
 * L4/M2/Ranged-3 keep strict is_att/heavy gating; HeavyAttack return allows action 1/32 once
 * native AttackWindowMoveEvent opens CanAct && CanAttack (still blocking chained 0x100).
 */
static int should_suppress_finisher_action(void* pc, int action, int in_heavy_st, int in_combo_finisher, uint64_t now_ms,
                                           uint64_t ranged_rec_ms, int* out_is_att, int* out_can_act, int* out_can_att) {
    int is_att  = ((int(*)(void*,void*))(g_base + 0x11752C8))(pc, NULL);
    int can_act = ((int(*)(void*,void*))(g_base + 0x1175714))(pc, NULL);
    int can_att = ((int(*)(void*,void*))(g_base + 0x11737B4))(pc, NULL);
    if (out_is_att)  *out_is_att = is_att;
    if (out_can_act) *out_can_act = can_act;
    if (out_can_att) *out_can_att = can_att;

    if (!can_act || !can_att || now_ms < ranged_rec_ms) return 1;
    if (in_combo_finisher && (in_heavy_st || is_att)) return 1;
    if (action == 0x100 && in_heavy_st) return 1;
    return 0;
}

void* hook_154(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7){
    int action = (int)(intptr_t)a1;
    uint32_t pre_l = 0, pre_m = 0, pre_r = 0;
    // Set when THIS call already cleared the chain, so the POST block below cannot mistake our
    // own clear for a native combo-end (which would re-arm the flag forever).
    int did_reset = 0;
    int suppress_action = 0;
    int pre_in_melee = 0;
    float pre_dist = 0.0f;
    static uint64_t s_last_dash_dispatch_ms[2] = {0, 0};
    PROTECT({
        if (obj_ok(self) && *(int32_t*)((uintptr_t)self + 0xF4) == 0) {
            g_p0_controller = self;
            uint64_t p0_now_ms = propgo_now_ms();
            pre_l = *(uint32_t*)((uintptr_t)self + 0x1c0);
            pre_m = *(uint32_t*)((uintptr_t)self + 0x1c4);
            pre_r = *(uint32_t*)((uintptr_t)self + 0x1c8);

            // DIAGNOSTIC ONLY -- no behavior change (logs only; writes nothing, gates unchanged).
            // Closes two blind spots that made every earlier combat log unable to settle the
            // combo bugs:
            //   1) action==1 (the tap / light-attack path) was hidden by the PLAYER_ACTION
            //      filter below, so no previous log could show which action code a plain tap
            //      produces;
            //   2) the chain counters were only ever printed when a gate branch tripped, so
            //      ordinary combo progression was unobservable. +0x1c8 (_rangedAttackIndex) is
            //      read here for the first time -- until now it was write-only (reset to 0).
            flog("ACTION pre act=%d l=%u m=%u r=%u", action, pre_l, pre_m,
                 *(uint32_t*)((uintptr_t)self + 0x1c8));

            if (action == 4 && autotest_is_block_holding(0)) {
                suppress_action = 1;
                break;
            }

            if (action == 2) {
                // Action 2 = Swipe back / Dodge input request.
                // Attack chain is reset when the robot actually enters PlayerDodgeState (hook_165 @ 0x0D34E6C).
                g_p0_block_enter_ms = 0;
                g_p0_block_reset_done = 0;
            }
            if (action == 8 || action == 64 || action == 128 || (action & 192)) {
                // 8 = Dodge (back swipe), 64 (0x40) = SidestepLeft (swipe up), 128 (0x80) = SidestepRight (swipe down)
                g_p0_block_enter_ms = 0;
                g_p0_block_reset_done = 0;
                flog("PLAYER_ACTION dodge/sidestep (action=%d) on P0: reset attack chain", action);
                reset_player_attack_chain(self);
                did_reset = 1;
                g_p0_combo_ended = 0;
                g_p0_after_heavy = 0;
                g_p0_ranged_recovery_ms = 0;
                g_p0_sp_buffer_deadline_ms = 0;
            }
            if (action == 1 || action == 32 || action == 0x100) {
                // 统一终结技后摇规则 (L4 / M2 / 远程第3枪 / 重击及蓄力)：
                // L4/M2/远程第3枪后摇期间严禁取消（仅 S 技可取消）；重击在 AttackWindow 打开前严禁提前清链，
                // 返回阶段原生 CanAttack 打开后允许立即开枪 (1) / 前冲 (32)，仅继续拦截重击连点 (0x100)。
                int in_heavy_state = is_pc_in_heavy_state(self);
                int in_combo_finisher = (g_p0_combo_ended || pre_m >= 2 || pre_l >= 4 ||
                                         pre_r >= 3 || p0_now_ms < g_p0_ranged_recovery_ms);
                if (in_heavy_state || g_p0_after_heavy || in_combo_finisher) {
                    int is_att = 0, can_act = 0, can_att = 0;
                    if (should_suppress_finisher_action(self, action, in_heavy_state, in_combo_finisher,
                                                        p0_now_ms, g_p0_ranged_recovery_ms,
                                                        &is_att, &can_act, &can_att)) {
                        flog("COMBAT_RECOVERY_GATE: P0 suppressed action=%d during finisher/heavy (heavy_st=%d ended=%d heavy=%d l=%u m=%u r=%u att=%d act=%d can_att=%d)",
                             action, in_heavy_state, g_p0_combo_ended, g_p0_after_heavy, pre_l, pre_m, pre_r, is_att, can_act, can_att);
                        suppress_action = 1;
                        break;
                    }
                }
            }
            if (action == 1 || action == 32) {
                // 1 = attack / tap (Light attack L1~L4), 32 (0x20) = Dash (Forward Swipe / Medium attack M1~M2).
                // Note: action 4 is ReleaseBlock, NOT forward dash!
                if (g_p0_after_heavy) {
                    flog("COMBAT_GATE: attack following heavy attack (action=%d) -> reset attack chain to L1/M1", action);
                    reset_player_attack_chain(self);
                    did_reset = 1;
                    g_p0_after_heavy = 0;
                    g_p0_combo_ended = 0;
                    g_p0_ranged_recovery_ms = 0;
                    pre_l = *(uint32_t*)((uintptr_t)self + 0x1c0);
                    pre_m = *(uint32_t*)((uintptr_t)self + 0x1c4);
                    COMBAT_ASSERT(pre_l == 0, "GATE-02", "Light index must be 0 after heavy attack, got %u", pre_l);
                } else if (g_p0_combo_ended || pre_m >= 2 || pre_l >= 4 || pre_r >= 3) {
                    flog("COMBAT_GATE: combo ender reached (ended_flag=%d, pre_m=%u, pre_l=%u, pre_r=%u, action=%d) -> reset chain",
                         g_p0_combo_ended, pre_m, pre_l, pre_r, action);
                    reset_player_attack_chain(self);
                    did_reset = 1;
                    g_p0_combo_ended = 0;
                    g_p0_ranged_recovery_ms = 0;
                    pre_l = *(uint32_t*)((uintptr_t)self + 0x1c0);
                    pre_m = *(uint32_t*)((uintptr_t)self + 0x1c4);
                    COMBAT_ASSERT(pre_l == 0 && pre_m == 0, "GATE-01", "Attack after combo ender must start at index 0");
                }
            }
            // Post-orig action_ok path dispatches skill_dispatch_attack_start once action succeeds.
            if (action == 4 || action == 1 || action == 32 || action == 0x100) {
                // Release block (4) or Attack/Dash/ChargeHeavy: abort block timer if released before 200ms
                if (g_p0_block_enter_ms > 0) {
                    uint64_t held = propgo_now_ms() - g_p0_block_enter_ms;
                    g_p0_block_enter_ms = 0;
                    skill_dispatch_block_state(0, 0);
                    if (!g_p0_block_reset_done) {
                        flog("PLAYER_ACTION abort block (action=%d) on P0: held for %llu ms (< 200ms) -> combo chain preserved",
                             action, (unsigned long long)held);
                    }
                }
            }
            if (action == 0x200) {
                if (!g_sp_dispatching_internal && g_sp_touch_tracking) {
                    flog("PLAYER_ACTION 0x200: suppressed premature touch-down special on P0 (tracking gesture)");
                    suppress_action = 2;
                    break;
                }
                flog("PLAYER_ACTION 0x200: executing on P0 (intended_tier=%d, internal=%d)",
                     g_intended_special_tier, g_sp_dispatching_internal);
                reset_player_attack_chain(self);
                did_reset = 1;
                g_p0_combo_ended = 0;
                g_p0_after_heavy = 0;
                g_p0_ranged_recovery_ms = 0;
                g_p0_sp_buffer_deadline_ms = 0;
            }
        }

        // Prowl Melee Buff:
        // Action.Dodge = 8 (後闪 / swipe back) starts charge.
        // Action.Dash = 0x20 (32, 前冲) interrupts charge.
        // Prowl Melee Buff:
        // Action.Dodge = 8 (后闪 / swipe back) starts charge.
        // Shooting (ranged taps) does NOT interrupt charge.
        // Charge is interrupted when a melee hit connects with opponent (in hook_186) or on SP (0x200).
        int is_p0_act = (self == g_p0_controller) || (obj_ok(self) && *(int32_t*)((uintptr_t)self + 0xF4) == 0);
        int is_p1_act = (self == g_p1_controller) || (obj_ok(self) && *(int32_t*)((uintptr_t)self + 0xF4) == 1);

        // 通用特殊技封印门禁 (战术封锁 / Disable Specials: 全封或按 SP1/SP2/SP3 分档封印)
        if (action == 0x200) {
            int act_pidx = is_p0_act ? 0 : (is_p1_act ? 1 : -1);
            if (act_pidx >= 0) {
                uint64_t lock_now = propgo_now_ms();
                if (g_special_lock_end_ms[act_pidx] > 0) {
                    if (lock_now < g_special_lock_end_ms[act_pidx]) {
                        flog("SPECIAL_LOCK: P%d suppressed 0x200 SpecialAttack (remaining=%llums)",
                             act_pidx, (unsigned long long)(g_special_lock_end_ms[act_pidx] - lock_now));
                        suppress_action = 1;
                        break;
                    } else {
                        g_special_lock_end_ms[act_pidx] = 0;
                    }
                }
                int req_tier = ((autotest_is_active() || (act_pidx == 0 && tftf_get_enable_swipe_specials())) &&
                                (lock_now - g_intended_special_time_ms < 600))
                               ? g_intended_special_tier
                               : 0;
                if (skill_is_special_tier_locked(act_pidx, req_tier)) {
                    flog("SPECIAL_LOCK: P%d suppressed 0x200 SpecialAttack (tier=%d locked)", act_pidx, req_tier);
                    g_intended_special_tier = 0;
                    suppress_action = 1;
                    break;
                }
            }
        }

        // Track retreat / dodge timestamps
        if (is_p0_act && (action == 8 || action == 64 || action == 128)) {
            g_p0_last_dodge_ms = propgo_now_ms();
        } else if (is_p1_act && (action == 8 || action == 64 || action == 128)) {
            g_p1_last_dodge_ms = propgo_now_ms();
        }

        // P0 (AutoFight Friendly AI) Tactical Action Interceptions (六道狂乱 Difficulty 3):
        if (is_p0_act && tftf_is_autofight_active()) {
            uint64_t now_ms = propgo_now_ms();
            // Suppress premature Dodge/Sidestep while in a committed 5-hit combo
            if (g_p0_combo_committed && (action == 8 || action == 64 || action == 128)) {
                flog("AI_COMBO: P0 (AutoFight) suppressed premature dodge (%d) during committed combo", action);
                suppress_action = 1;
                break;
            }
        }

        if (is_p0_act && (action == 2 || action == 4)) {
            const char* bid = g_p0_bot_id;
            if (bid && strstr(bid, "motormaster") != NULL && skill_is_motormaster_dashing_unstoppable(0)) {
                flog("MOTORMASTER: P0 blocked cancellation to Block(%d) during unstoppable dash!", action);
                suppress_action = 1;
                break;
            }
        }

        if (is_p1_act) {
            g_p1_controller = self;
            uint64_t now_ms = propgo_now_ms();

            // 统一中招硬直总闸：非霸体状态下处于 HitStun / Stun 时禁止一切主动动作 (仅放行 ReleaseBlock=4)
            if (action != 4 && !skill_is_unstoppable(1)) {
                int p1_hit  = ((int(*)(void*,void*))(g_base + 0x1173D94))(self, NULL);
                int p1_stun = ((int(*)(void*,void*))(g_base + 0x1173E28))(self, NULL);
                if (p1_hit || p1_stun) {
                    flog("AI_HITSTUN_GATE: P1 suppressed action=%d during hitstun=%d stun=%d", action, p1_hit, p1_stun);
                    suppress_action = 1;
                    break;
                }
            }

            if (action == 4 && autotest_is_block_holding(1)) {
                suppress_action = 1;
                break;
            }

            // 汽车大师前冲保护：在前冲霸体有效期间，绝对禁止打断进入格挡姿态 (Action.Block 2 / ReleaseBlock 4)
            if (action == 2 || action == 4) {
                const char* bid = g_p1_bot_id;
                if (bid && strstr(bid, "motormaster") != NULL && skill_is_motormaster_dashing_unstoppable(1)) {
                    flog("MOTORMASTER: P1 blocked cancellation to Block(%d) during unstoppable dash!", action);
                    suppress_action = 1;
                    break;
                }
            }

            // Suppress premature Dodge/Sidestep while in a committed 5-hit combo
            if (g_p1_combo_committed && (action == 8 || action == 64 || action == 128)) {
                flog("AI_COMBO: P1 suppressed premature dodge (%d) during committed combo", action);
                suppress_action = 1;
                break;
            }

            // Wakeup defense gate for P1: Under meaty pressure within 350ms of wakeup,
            // if P1 has NO special attack energy, mutate suicidal slow attacks (Heavy 256 or Light 1)
            // into safe Sidestep (64/128) or Block (2)!
            if ((action == 256 || action == 1) && (g_p1_wakeup_defense_active || (g_p1_wakeup_ms > 0 && now_ms - g_p1_wakeup_ms <= 350))) {
                float dist = ((float(*)(void*,void*))(g_base + 0x1175A28))(self, NULL);
                if (dist > 0.01f && dist < 3.2f) {
                    int sp_avail = ((int(*)(void*,void*))(g_base + 0x1173FA4))(self, NULL);
                    if (sp_avail == 0) {
                        // 70% Block, 30% Sidestep
                        int safe_act = (rand() % 100 < 70) ? 2 : ((rand() % 2 == 0) ? 64 : 128);
                        flog("AI_WAKEUP: P1 intercepted suicidal wakeup attack (%d) -> converted to safe action %d (dist=%.2f)", action, safe_act, dist);
                        action = safe_act;
                        a1 = (void*)(intptr_t)action;
                        if (action == 2) {
                            g_p1_auto_unblock_ms = now_ms + 400;
                        }
                    }
                }
            }

            // P1 统一终结技后摇门禁 (L4 / M2 / 远程第3枪 / 重击)：
            // 后摇未结束时仅允许 S 技 (0x200) 取消，禁止被轻/中/远/重 (1 / 32 / 0x100) 取消或提前清链。
            uint32_t p1_l = *(uint32_t*)((uintptr_t)self + 0x1c0);
            uint32_t p1_m = *(uint32_t*)((uintptr_t)self + 0x1c4);
            uint32_t p1_r = *(uint32_t*)((uintptr_t)self + 0x1c8);
            pre_l = p1_l;
            pre_m = p1_m;
            pre_r = p1_r;
            if (action == 1 || action == 32 || action == 0x100) {
                int p1_heavy_st = is_pc_in_heavy_state(self);
                int p1_combo_finisher = (g_p1_combo_ended || p1_m >= 2 || p1_l >= 4 ||
                                         p1_r >= 3 || now_ms < g_p1_ranged_recovery_ms);
                if (p1_heavy_st || g_p1_after_heavy || p1_combo_finisher) {
                    if (!should_suppress_finisher_action(self, action, p1_heavy_st, p1_combo_finisher,
                                                         now_ms, g_p1_ranged_recovery_ms, NULL, NULL, NULL)) {
                        reset_player_attack_chain(self);
                        did_reset = 1;
                        pre_l = 0;
                        pre_m = 0;
                        pre_r = 0;
                        g_p1_combo_ended = 0;
                        g_p1_after_heavy = 0;
                        g_p1_ranged_recovery_ms = 0;
                    } else {
                        suppress_action = 1;
                        break;
                    }
                }
            }

            if (action == 0x200) {
                reset_player_attack_chain(self);
                did_reset = 1;
                g_p1_combo_ended = 0;
                g_p1_after_heavy = 0;
                g_p1_ranged_recovery_ms = 0;
            }
        }

        if (action == 8) { // Action.Dodge ONLY (Swipe back / 后闪)
            if (is_p0_act) {
                g_p0_last_backdash_ms = propgo_now_ms();
                if (strstr(g_p0_bot_id, "prowl") != NULL) prowl_start_charge(1);
            } else if (is_p1_act) {
                g_p1_last_backdash_ms = propgo_now_ms();
                if (strstr(g_p1_bot_id, "prowl") != NULL) prowl_start_charge(0);
            }
        } else if (action == 32) { // Action.Dash / Swipe Forward
            pre_in_melee = ((int(*)(void*,void*))(g_base + 0x1175078))(self, NULL);
            pre_dist = ((float(*)(void*,void*))(g_base + 0x1175A28))(self, NULL);
            if (is_p0_act && strstr(g_p0_bot_id, "prowl") != NULL && g_p0_prowl_charging) {
                prowl_finish_charge(1, "dash forward (action 32)");
            } else if (is_p1_act && strstr(g_p1_bot_id, "prowl") != NULL && g_p1_prowl_charging) {
                prowl_finish_charge(0, "dash forward (action 32)");
            }
        } else if (action == 0x200) { // 特殊技 (SP1/SP2/SP3，无论打没打中均打断)
            if (is_p0_act && strstr(g_p0_bot_id, "prowl") != NULL && g_p0_prowl_charging) {
                prowl_finish_charge(1, "special attack (0x200)");
            } else if (is_p1_act && strstr(g_p1_bot_id, "prowl") != NULL && g_p1_prowl_charging) {
                prowl_finish_charge(0, "special attack (0x200)");
            }
        }
    });

    if (suppress_action == 1) return (void*)0;
    if (suppress_action == 2) return (void*)1;

    // Widened range: filter out non-interactive high action codes (e.g. 1024), but allow action 1..32 so taps and dashes are observable.
    if (action >= 1 && action <= 32) {
        flog("PLAYER_ACTION action=%d on controller=%p (p0=%p, is_p0=%d)",
             action, self, g_p0_controller, (self == g_p0_controller));
    }
    void* r = H[154].orig(self, a1, a2, a3, a4, a5, a6, a7);
    PROTECT({
        int action_ok = ((uintptr_t)r != 0);
        if (action_ok && obj_ok(self)) {
            int p_tr = *(int32_t*)((uintptr_t)self + 0xF4);
            if (p_tr == 0 || p_tr == 1) {
                uint64_t ok_now = propgo_now_ms();
                if (action == 1 || action == 32 || action == 0x100) {
                    if (p_tr == 0) s_p0_last_melee_ms = ok_now;
                    else s_p1_last_melee_ms = ok_now;
                }
                if (p_tr == 1 && (action == 4 || action == 1 || action == 32 || action == 0x100 || action == 0x200)) {
                    if (g_p1_block_enter_ms > 0) {
                        g_p1_block_enter_ms = 0;
                        skill_dispatch_block_state(1, 0);
                    }
                }
                if (action == 1 || action == 0x100 || action == 0x200) {
                    skill_dispatch_attack_start(p_tr, action);
                } else if (action == 32) {
                    if (pre_l == 0 && pre_m == 0 && !pre_in_melee && pre_dist >= 10.0f) {
                        if (p_tr == 0) s_p0_last_dash_ms = ok_now;
                        else s_p1_last_dash_ms = ok_now;
                        if (ok_now - s_last_dash_dispatch_ms[p_tr] >= 350) {
                            s_last_dash_dispatch_ms[p_tr] = ok_now;
                            skill_dispatch_attack_start(p_tr, 2);
                        }
                    } else {
                        flog("ACTION_32_MELEE_SWIPE: P%d swipe in combo/melee (l=%u, m=%u, in_melee=%d, dist=%.2f) -> treated as Medium attack, skip dash dispatch",
                             p_tr, pre_l, pre_m, pre_in_melee, pre_dist);
                        skill_dispatch_attack_start(p_tr, 32);
                    }
                }
            }
        }
        if (action_ok && obj_ok(self) &&
            (action == 1 || action == 8 || action == 32 || action == 64 ||
             action == 128 || action == 0x100 || action == 0x200)) {
            int p_tr = *(int32_t*)((uintptr_t)self + 0xF4);
            if (p_tr == 0 || p_tr == 1) {
                uint32_t tr_l = *(uint32_t*)((uintptr_t)self + 0x1c0);
                uint32_t tr_m = *(uint32_t*)((uintptr_t)self + 0x1c4);
                uint32_t tr_r = *(uint32_t*)((uintptr_t)self + 0x1c8);
                int tr_melee = ((int(*)(void*,void*))(g_base + 0x1175078))(self, NULL);
                int tr_sp = (action == 0x200) ? ((p_tr == 0) ? g_intended_special_tier : g_p1_current_special_index) : 0;
                flog("[SIM_TRACE] ACT p=P%d act=%d l=%u m=%u r=%u in_melee=%d sp=%d tms=%llu",
                     p_tr, action, tr_l, tr_m, tr_r, tr_melee, tr_sp,
                     (unsigned long long)propgo_now_ms());
            }
        }
        if (g_p1_force_dodge_after_block && action_ok &&
            (self == g_p1_controller || (obj_ok(self) && *(int32_t*)((uintptr_t)self + 0xF4) == 1))) {
            // ONLY clear when the action was ACTUALLY Dodge or Sidestep! NEVER on ReleaseBlock(4)!
            if (action == 8 || action == 64 || action == 128) {
                g_p1_force_dodge_after_block = 0;
                g_p1_disengage_pending = 0;
                flog("AI_DIFF: Intercepted Dodge(%d) succeeded, cleared force_dodge flag", action);
            }
        }
        if (action_ok && (self == g_p1_controller || (obj_ok(self) && *(int32_t*)((uintptr_t)self + 0xF4) == 1))) {
            // ONLY reset attack chain when Dodge/Sidestep ACTUALLY succeeded!
            if (action == 8 || action == 64 || action == 128 || (action & 192)) {
                g_p1_block_enter_ms = 0;
                reset_player_attack_chain(self);
                g_p1_combo_ended = 0;
                g_p1_after_heavy = 0;
                g_p1_ranged_recovery_ms = 0;
            }
            if (action == 0x100) {
                reset_player_attack_chain(self);
                did_reset = 1;
                g_p1_after_heavy = 1;
                g_p1_combo_ended = 0;
                g_p1_ranged_recovery_ms = 0;
            }
            uint32_t post_p1_l = *(uint32_t*)((uintptr_t)self + 0x1c0);
            uint32_t post_p1_m = *(uint32_t*)((uintptr_t)self + 0x1c4);
            uint32_t post_p1_r = *(uint32_t*)((uintptr_t)self + 0x1c8);
            if (!did_reset && (post_p1_l >= 4 || post_p1_m >= 2 || post_p1_l < pre_l || post_p1_m < pre_m)) {
                g_p1_combo_ended = 1;
            }
            if (!did_reset && action == 1 && (post_p1_r >= 3 || (post_p1_r < pre_r && pre_r >= 2))) {
                g_p1_combo_ended = 1;
                g_p1_ranged_recovery_ms = propgo_now_ms() + 420;
            }
            if (action == 1 && (post_p1_l >= 4 || (post_p1_l == 0 && pre_l >= 3))) {
                g_p1_l4_active = 1;
                g_p1_m2_active = 0;
            } else if (action == 32 && (post_p1_m >= 2 || (post_p1_m < pre_m && pre_m >= 1) || (post_p1_l < pre_l && pre_l >= 1))) {
                g_p1_m2_active = 1;
                g_p1_l4_active = 0;
            } else if (action_ok && (action == 32 || action == 0x100 || action == 0x200 || (action == 1 && post_p1_l >= 1 && post_p1_l <= 3))) {
                g_p1_l4_active = 0;
                if (action != 32 || post_p1_m == 1) {
                    g_p1_m2_active = 0;
                }
            }
        }
        if (g_p0_force_dodge_after_block && action_ok &&
            (self == g_p0_controller || (obj_ok(self) && *(int32_t*)((uintptr_t)self + 0xF4) == 0))) {
            if (action == 8 || action == 64 || action == 128) {
                g_p0_force_dodge_after_block = 0;
                g_p0_disengage_pending = 0;
                flog("AI_DIFF: P0 (AutoFight) Intercepted Dodge(%d) succeeded, cleared force_dodge flag", action);
            }
        }
        if (obj_ok(self) && *(int32_t*)((uintptr_t)self + 0xF4) == 0) {
            if (action_ok && action == 0x100) {
                // 仅在原生确认接受 HeavyAttack 后才重置攻击链与置 after_heavy，避免被拒绝的 0x100 清零连击计数引发 M1 无限连
                g_p0_block_enter_ms = 0;
                g_p0_block_reset_done = 0;
                g_p0_after_heavy = 1;
                g_p0_combo_ended = 0;
                g_p0_ranged_recovery_ms = 0;
                flog("PLAYER_ACTION heavy (action=0x100) accepted on P0: reset attack chain and arm after_heavy flag");
                reset_player_attack_chain(self);
                did_reset = 1;
                COMBAT_ASSERT(*(uint32_t*)((uintptr_t)self + 0x1c4) == 0, "GATE-07",
                              "Medium index must be 0 after heavy attack so the next swipe is M1, got %u",
                              *(uint32_t*)((uintptr_t)self + 0x1c4));
            }
            uint32_t post_l = *(uint32_t*)((uintptr_t)self + 0x1c0);
            uint32_t post_m = *(uint32_t*)((uintptr_t)self + 0x1c4);
            uint32_t post_r = *(uint32_t*)((uintptr_t)self + 0x1c8);

            // Detect P0 ranged shot (independent of post_l, including native 3rd-shot index wrap/reset)
            if (action_ok && action == 1 && (post_r > pre_r || (post_r < pre_r && pre_r >= 2))) {
                uint64_t now_ms = propgo_now_ms();
                g_p0_last_shot_ms = now_ms;
                g_p0_last_shot_index = (post_r > 0) ? post_r : 3;
                if (post_r >= 3 || (post_r < pre_r && pre_r >= 2)) {
                    g_p0_ranged_recovery_ms = now_ms + 420;
                    g_p0_combo_ended = 1;
                }
                skill_dispatch_attack_start(0, 8);
                // 敌方原生行为树自动处理远程招架与侧闪，无需人工干预注入动作
            }
            // DIAGNOSTIC ONLY -- no behavior change. Prints the chain counters AFTER the native
            // handler ran for EVERY P0 action; previously these values only reached the log when
            // the ender branch below happened to trip, so the ordinary L1..L4/M1..M2 progression
            // (and the counter base: is 4 == "L4 played" or == "L4 about to play"?) was
            // unobservable. The two latch flags are dumped alongside so arming vs consumption can
            // be read in time order.
            flog("ACTION post act=%d l=%u m=%u r=%u ended=%d heavy=%d", action, post_l, post_m,
                 *(uint32_t*)((uintptr_t)self + 0x1c8), g_p0_combo_ended, g_p0_after_heavy);

            if (action_ok && (action == 1 || action == 32 || action == 0x100)) {
                g_p0_last_attack_ms = propgo_now_ms();
                flush_waiting_attack_events_for_player(0, "new_action_flush");
            }
            // Arm the ender flag only on a CONFIRMED combo end -- never on an anticipated one.
            // Root cause of "L4 unreachable" (measured 2026-09-16): the old conditions
            // (action==1 && pre_l>=3 / action==4 && pre_m>=1) hold for EVERY re-dispatch of the 3rd
            // light attack -- the game re-sends Action() ~10x per attack -- so the flag was armed
            // *during* L3 and the very next re-dispatch consumed it and zeroed the index. The 4th tap
            // therefore came out as L1 and the L4 finisher never played (l never exceeded 3 in any
            // session, while a 4-tap test produced l 0->1, 1->2, 2->3 and then 0->1 again).
            // Now the flag is armed only after the ender really happened: the counter either reached
            // its ender value (4 / 2), or the native cleared the chain itself (a decrease -- that is
            // how M2 ends the medium chain, confirmed by the M1,M2,L1 test giving L1 afterwards).
            if (!did_reset && (post_l >= 4 || post_m >= 2 || post_l < pre_l || post_m < pre_m)) {
                g_p0_combo_ended = 1;
                if (action == 1 && (post_l >= 4 || (post_l < pre_l && pre_l >= 3))) {
                    g_p0_l4_active = 1;
                }
                if (action == 32 && (post_m >= 2 || (post_m < pre_m && pre_m >= 1) || (post_l < pre_l && pre_l >= 1))) {
                    g_p0_m2_active = 1;
                }
                flog("COMBAT_GATE: combo ender CONFIRMED (action=%d, pre l=%u m=%u -> post l=%u m=%u) -> g_p0_combo_ended = 1",
                     action, pre_l, pre_m, post_l, post_m);
            } else if (action_ok && (action == 1 || action == 0x100 || action == 0x200)) {
                g_p0_m2_active = 0;
                if (action != 1 || (post_l >= 1 && post_l <= 3)) {
                    g_p0_l4_active = 0;
                }
            } else if (action_ok && action == 32) {
                g_p0_l4_active = 0;
                if (post_m == 1) {
                    g_p0_m2_active = 0;
                }
            }
        }
    });
    return r;
}
void* hook_155(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* pc = fld_p(a0, 0x18);
    void* r = H[155].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    PROTECT({
        int pidx = (obj_ok(pc)) ? *(int32_t*)((uintptr_t)pc + 0xF4) : -1;
        if (pidx == 0 || (!obj_ok(pc) && obj_ok(g_p0_controller))) {
            void* target = (pidx == 0) ? pc : g_p0_controller;
            flog("SPECIAL_EXIT (0x0E34640) on P0 (target=%p): attack chain reset", target);
            reset_player_attack_chain(target);
            ensure_p0_power_rounding(target);
            g_p0_combo_ended = 0;
            g_p0_after_heavy = 0;
            g_p0_ranged_recovery_ms = 0;
            g_p0_sp_buffer_deadline_ms = 0;
            g_p0_current_special_index = -1;
        } else if (pidx == 1) {
            flog("SPECIAL_EXIT (0x0E34640) on P1 (target=%p): attack chain reset", pc);
            reset_player_attack_chain(pc);
            g_p1_block_enter_ms = 0;
            g_p1_combo_ended = 0;
            g_p1_after_heavy = 0;
            g_p1_ranged_recovery_ms = 0;
        }
    });
    return r;
}
static volatile int g_p0_last_hit_is_crit = 0;
static float s_last_roll_crit_chance[2] = {0.0f, 0.0f};
static uint64_t s_last_roll_crit_ms[2]  = {0, 0};

int skill_has_buff(int player_index, const char* buff_id_substr);

// 实时累加角色自身活跃的暴击率增益 (crit_rate / crit_chance) 与对手身上的暴击抗性减益 (crit_resist / crit_rate_resist)
static float get_live_crit_chance_bonus(int player_index, void* fallback_pc) {
    if (player_index < 0 || player_index >= 2) return 0.0f;
    float total_bonus = 0.0f;

    // 1. 自身暴击率 Buff / Debuff
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if ((!pc || !obj_ok(pc)) && fallback_pc && obj_ok(fallback_pc)) pc = fallback_pc;
    if (pc && obj_ok(pc)) {
        void* bc = *(void**)((char*)pc + 0x88);
        if (bc && obj_ok(bc)) {
            PROTECT({
                void* list = *(void**)((char*)bc + 0x40);
                if (!list || !obj_ok(list)) list = *(void**)((char*)bc + 0x20);
                if (list && obj_ok(list)) {
                    void* items = *(void**)((char*)list + 0x10);
                    int32_t size = *(int32_t*)((char*)list + 0x18);
                    if (items && obj_ok(items) && size > 0 && size < 128) {
                        for (int i = 0; i < size; i++) {
                            void* buff = *(void**)((char*)items + 0x20 + i * 8);
                            if (!buff || !obj_ok(buff)) continue;
                            if (*(uint8_t*)((char*)buff + 0x6C)) continue; // _isStopped

                            int32_t mod_type = *(int32_t*)((char*)buff + 0x18); // 1=buff,2=debuff,4=passive,8=passive_buff,16=passive_debuff
                            void* type_obj = *(void**)((char*)buff + 0x10);     // _buffType
                            void* id_obj   = *(void**)((char*)buff + 0x28);     // _id
                            float amount   = *(float*)((char*)buff + 0x44);     // _amount

                            char b_type[64] = {0};
                            char b_id[64] = {0};
                            if (type_obj && obj_ok(type_obj)) read_str(type_obj, b_type, sizeof(b_type));
                            if (id_obj && obj_ok(id_obj)) read_str(id_obj, b_id, sizeof(b_id));

                            if (strcmp(b_type, "crit_rate") == 0 || strcmp(b_type, "crit_chance") == 0) {
                                // 排除施加在自己身上的对手暴抗减益 (它提升的是对手打我的暴击率，不是我的暴击率)
                                if (strstr(b_id, "crit_resist") != NULL) continue;
                                if (mod_type == 1 || mod_type == 4 || mod_type == 8) {
                                    total_bonus += amount;
                                } else if (mod_type == 2 || mod_type == 16) {
                                    total_bonus -= (amount >= 0.0f ? amount : -amount);
                                }
                            }
                        }
                    }
                }
            });
        }
    }

    // 2. 对手身上的暴击抗性减益 (削弱对手暴抗 => 提升我方对其暴击率)
    int opp_idx = 1 - player_index;
    void* opp_pc = (opp_idx == 0) ? g_p0_controller : g_p1_controller;
    if (opp_pc && obj_ok(opp_pc)) {
        void* opp_bc = *(void**)((char*)opp_pc + 0x88);
        if (opp_bc && obj_ok(opp_bc)) {
            PROTECT({
                void* list = *(void**)((char*)opp_bc + 0x40);
                if (!list || !obj_ok(list)) list = *(void**)((char*)opp_bc + 0x20);
                if (list && obj_ok(list)) {
                    void* items = *(void**)((char*)list + 0x10);
                    int32_t size = *(int32_t*)((char*)list + 0x18);
                    if (items && obj_ok(items) && size > 0 && size < 128) {
                        for (int i = 0; i < size; i++) {
                            void* buff = *(void**)((char*)items + 0x20 + i * 8);
                            if (!buff || !obj_ok(buff)) continue;
                            if (*(uint8_t*)((char*)buff + 0x6C)) continue; // _isStopped

                            int32_t mod_type = *(int32_t*)((char*)buff + 0x18);
                            void* type_obj = *(void**)((char*)buff + 0x10);
                            void* id_obj   = *(void**)((char*)buff + 0x28);
                            float amount   = *(float*)((char*)buff + 0x44);

                            char b_type[64] = {0};
                            char b_id[64] = {0};
                            if (type_obj && obj_ok(type_obj)) read_str(type_obj, b_type, sizeof(b_type));
                            if (id_obj && obj_ok(id_obj)) read_str(id_obj, b_id, sizeof(b_id));

                            int is_crit_resist_debuff = (
                                (strstr(b_id, "crit_resist") != NULL && (mod_type == 2 || mod_type == 16)) ||
                                (strcmp(b_type, "crit_rate_resist") == 0 && (mod_type == 2 || mod_type == 16))
                            );
                            if (is_crit_resist_debuff) {
                                total_bonus += (amount >= 0.0f ? amount : -amount);
                            }
                        }
                    }
                }
            });
        }
    }

    return total_bonus;
}

// 实时累加角色自身活跃的暴击伤害增益 (crit_damage / crit_dmg)
static float get_live_crit_damage_bonus(int player_index, void* fallback_pc) {
    if (player_index < 0 || player_index >= 2) return 0.0f;
    float total_bonus = 0.0f;

    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if ((!pc || !obj_ok(pc)) && fallback_pc && obj_ok(fallback_pc)) pc = fallback_pc;
    if (pc && obj_ok(pc)) {
        void* bc = *(void**)((char*)pc + 0x88);
        if (bc && obj_ok(bc)) {
            PROTECT({
                void* list = *(void**)((char*)bc + 0x40);
                if (!list || !obj_ok(list)) list = *(void**)((char*)bc + 0x20);
                if (list && obj_ok(list)) {
                    void* items = *(void**)((char*)list + 0x10);
                    int32_t size = *(int32_t*)((char*)list + 0x18);
                    if (items && obj_ok(items) && size > 0 && size < 128) {
                        for (int i = 0; i < size; i++) {
                            void* buff = *(void**)((char*)items + 0x20 + i * 8);
                            if (!buff || !obj_ok(buff)) continue;
                            if (*(uint8_t*)((char*)buff + 0x6C)) continue; // _isStopped

                            int32_t mod_type = *(int32_t*)((char*)buff + 0x18);
                            void* type_obj = *(void**)((char*)buff + 0x10);
                            void* id_obj   = *(void**)((char*)buff + 0x28);
                            float amount   = *(float*)((char*)buff + 0x44);

                            char b_type[64] = {0};
                            char b_id[64] = {0};
                            if (type_obj && obj_ok(type_obj)) read_str(type_obj, b_type, sizeof(b_type));
                            if (id_obj && obj_ok(id_obj)) read_str(id_obj, b_id, sizeof(b_id));

                            // 眩晕【无尽怒火】的暴击率溢出转化在 hook_179 中 1:1.5 实时动态计算，此处跳过防重复叠加
                            if (strstr(b_id, "blackout_infinite_fury") != NULL) continue;

                            if (strcmp(b_type, "crit_damage") == 0 || strcmp(b_type, "crit_dmg") == 0) {
                                if (mod_type == 1 || mod_type == 4 || mod_type == 8) {
                                    total_bonus += amount;
                                } else if (mod_type == 2 || mod_type == 16) {
                                    total_bonus -= (amount >= 0.0f ? amount : -amount);
                                }
                            }
                        }
                    }
                }
            });
        }
    }

    return total_bonus;
}

float skill_get_total_crit_chance(int player_index) {
    if (player_index < 0 || player_index >= 2) return 0.16f;
    const char* bid = (player_index == 0) ? g_p0_bot_id : g_p1_bot_id;
    float base_cc = 0.16f;
    if (bid && bid[0]) {
        calc_enemy_stats_all(bid, 5, 50, NULL, NULL, NULL, &base_cc, NULL);
    }
    float total_cc = base_cc + get_live_crit_chance_bonus(player_index, NULL);
    if (total_cc < 0.0f) total_cc = 0.0f;
    return total_cc;
}

void* hook_156(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    float base_crit_chance = 0.16f;
    void* owner = (a0 && obj_ok(a0)) ? *(void**)((char*)a0 + 0x28) : NULL;
    int player_idx = (owner && obj_ok(owner)) ? *(int32_t*)((char*)owner + 0xF4) : -1;
    const char* bid = (player_idx == 0) ? g_p0_bot_id : (player_idx == 1 ? g_p1_bot_id : NULL);

    if (!bid || !bid[0]) {
        void* bp = (a0 && obj_ok(a0)) ? *(void**)((char*)a0 + 0x48) : NULL;
        if (bp && obj_ok(bp)) {
            void* id_str = *(void**)((char*)bp + 0x10);
            static char s_bid_fallback[80];
            if (id_str && obj_ok(id_str) && read_str(id_str, s_bid_fallback, sizeof(s_bid_fallback))) {
                bid = s_bid_fallback;
            }
        }
    }

    if (bid && bid[0]) {
        calc_enemy_stats_all(bid, 5, 50, NULL, NULL, NULL, &base_crit_chance, NULL);
    }

    int atk_level = (int)(intptr_t)a1;
    float cc_bonus = (player_idx >= 0 && player_idx < 2) ? get_live_crit_chance_bonus(player_idx, owner) : 0.0f;
    if (player_idx >= 0 && player_idx < 2) {
        cc_bonus += skill_dispatch_crit_chance_mod(player_idx, atk_level);
    }

    float total_cc = base_crit_chance + cc_bonus;
    if (total_cc < 0.0f) total_cc = 0.0f;

    if (player_idx >= 0 && player_idx < 2) {
        s_last_roll_crit_chance[player_idx] = total_cc;
        s_last_roll_crit_ms[player_idx] = propgo_now_ms();
    }

    static int s_seeded = 0;
    if (!s_seeded) {
        srand((unsigned int)propgo_now_ms());
        s_seeded = 1;
    }

    float roll = (float)(rand() % 10000) / 10000.0f;
    int is_crit = (total_cc >= 1.0f) ? 1 : ((roll < total_cc) ? 1 : 0);

    if (player_idx == 0) {
        g_p0_last_hit_is_crit = is_crit;
    }
    if (player_idx >= 0 && player_idx < 2) {
        skill_dispatch_crit_rolled(player_idx, atk_level, skill_is_current_hit_last(), is_crit);
    }

    static int s_crit_log_cnt = 0;
    if (s_crit_log_cnt++ < 120) {
        flog("ROLL_CRIT: pidx=%d bid=%s al=%d (base=%.2f bonus=+%.2f total=%.2f, roll=%.4f) -> is_crit=%d (a0=%p)",
             player_idx, bid ? bid : "unknown", atk_level, base_crit_chance, cc_bonus, total_cc, roll, is_crit, a0);
    }
    return (void*)(intptr_t)is_crit;
}
float hook_157(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (tftf_pvp_is_active()) return 1.0f;
    typedef float (*fn_orig)(void*, void*, void*, void*, void*, void*, void*, void*);
    float hp = 1.0f;
    PROTECT({
        if (H[157].orig) {
            hp = ((fn_orig)H[157].orig)(self, a1, a2, a3, a4, a5, a6, a7);
        }
    });
    if (hp <= 0.001f || isnan(hp)) {
        hp = 1.0f;
    }
    static int s_log_hp157 = 0;
    if (s_log_hp157++ < 30) {
        flog("PREFIGHT_HP (0x0E3D8CC): self=%p slot=%d -> hp=%.2f", self, (int)(intptr_t)a1, hp);
    }
    return hp;
}
int32_t hook_158(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    int slot = (int)(intptr_t)a1;
    if (tftf_quest_is_leisure() || tftf_pvp_is_active()) {
        return 0; // In leisure mode or PvP, heroes are never KO!
    }
    if (slot >= 0 && slot < 5) {
        float ratio = tftf_quest_get_hero_hp_ratio(slot);
        int is_ko = (ratio <= 0.001f) ? 1 : 0;
        static int s_log_hp158 = 0;
        if (s_log_hp158++ < 20) {
            flog("TEAMDATA_IS_KO (0x10E1E54): slot=%d ratio=%.2f -> is_ko=%d", slot, ratio, is_ko);
        }
        return is_ko;
    }
    return 0;
}
float hook_159(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    int slot = (int)(intptr_t)a1;
    if (tftf_quest_is_leisure() || tftf_pvp_is_active()) {
        return 1.0f; // In leisure mode or PvP, full HP
    }
    if (slot >= 0 && slot < 5) {
        float ratio = tftf_quest_get_hero_hp_ratio(slot);
        if (ratio > 1.0f) ratio = 1.0f;
        if (ratio < 0.0f) ratio = 0.0f;
        static int s_log_hp159 = 0;
        if (s_log_hp159++ < 20) {
            flog("TEAMDATA_GET_HP (0x10E1AE4): slot=%d -> ratio=%.2f", slot, ratio);
        }
        return ratio;
    }
    return 1.0f;
}
// slot 160 SIDESTEPENTER (0x00E3349C): PlayerSidestepState.OnEnter -> reset attack chain on swipe up/down
void* hook_160(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* pc = fld_p(a0, 0x18);
    void* r = H[160].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    PROTECT({
        if (obj_ok(pc)) {
            int32_t pidx = *(int32_t*)((uintptr_t)pc + 0xF4);
            uint64_t now_ms = propgo_now_ms();
            if (pidx == 0) {
                g_p0_controller = pc;
                g_p0_block_enter_ms = 0;
                g_p0_block_reset_done = 0;
                g_p0_combo_ended = 0;
                g_p0_after_heavy = 0;
                s_p0_last_sidestep_ms = now_ms;
                flog("SIDESTEP_ENTER (0x00E3349C) on P0: reset attack chain");
                reset_player_attack_chain(pc);
                skill_dispatch_dodge_enter(0);
            } else if (pidx == 1) {
                g_p1_controller = pc;
                g_p1_block_enter_ms = 0;
                g_p1_combo_ended = 0;
                s_p1_last_sidestep_ms = now_ms;
                flog("SIDESTEP_ENTER (0x00E3349C) on P1: reset attack chain");
                reset_player_attack_chain(pc);
                skill_dispatch_dodge_enter(1);
            }
        }
    });
    return r;
}

struct ArtBaseMap { const char* bid; const char* art; };
static const struct ArtBaseMap ART_BASE_MAP[] = {
    { "acidstorm_gs_leader2015", "acidstorm" },
    { "arcee_gs_deluxe2014", "arcee_gs" },
    { "barricade_cin_dotm", "barri_c" },
    { "bitstream_gs_leader2015", "bitstream" },
    { "blackout_cin_tf", "blackout_c_tf" },
    { "blackout", "blackout_c_tf" },
    { "blaster_gs_leader2016", "blastr_gs" },
    { "blitzwing_gs", "blitzwing_gs" },
    { "blitzwing", "blitzwing_gs" },
    { "bludgeon_gs_rd20", "bludge_gs" },
    { "bonecrusher_cin_rotf", "bonec_c" },
    { "brawl_gs", "brawl_gs" },
    { "brawl", "brawl" },
    { "swindle_gs", "swindle_gs" },
    { "swindle", "swindle_gs" },
    { "blastoff_gs", "blastoff_gs" },
    { "blastoff", "blastoff_gs" },
    { "sideswipe_cin_rotf", "sideswipe_cin_rotf" },
    { "swoop_gs_deluxe2008", "swoop" },
    { "breakdown_gs", "breakdown" },
    { "breakdown", "breakdown" },
    { "bumblebee_cin_dotm", "bumbl_c" },
    { "bumblebee_gs_kabam", "bumbl_gs" },
    { "cheetor_bw_transmetal", "cheetor_bw" },
    { "chromia_gs_kabam", "chromia_gs" },
    { "cliffjumper_gs_kabam", "cliffjump_gs" },
    { "cyclonus_gs_uw06", "cyclon_gs" },
    { "deadend_gs_deluxe2015", "deadend_gs" },
    { "dinobot_bw_kabam", "dinob_bw" },
    { "dirge_gs_deluxe2008", "dirge_gs" },
    { "dragstrip_gs_deluxe2016", "dragstrip" },
    { "dragstrip_gs", "dragstrip" },
    { "dragstrip", "dragstrip" },
    { "drift_cin_aoe", "drift_c" },
    { "fte_optimus_gs_t3", "optimus_gs" },
    { "optimusprime_gs_v", "optimus_gs" },
    { "fte_stars_gs_t3", "stars_gs" },
    { "starscream_gs", "stars_gs" },
    { "galvatron_gs_voyager2016", "galvatron_gs" },
    { "grimlock_gs_mp08", "griml_gs" },
    { "grindor_cin_rotf", "grind_c_rotf" },
    { "hotlink_gs_leader2015", "hotlink" },
    { "hotrod_cin_tlk", "hotrod_c" },
    { "hound_cin_tlk", "hound_c" },
    { "ionstorm_gs_leader2015", "ionstorm" },
    { "ironhide_cin_rotf", "ironh_c_rotf" },
    { "ironhide_gs_kabam", "ironh_gs" },
    { "jazz_gs_twm05", "jazz_gs" },
    { "jetfire_gs_leader2014", "jetfire_gs" },
    { "kickback_gs_kabam", "kickb_gs" },
    { "lifeline_gs_deluxe2014", "lifeline_gs" },
    { "lifeline_gs", "lifeline_gs" },
    { "lifeline", "lifeline_gs" },
    { "megatron_cin_rotf", "megat_c" },
    { "megatron_gs_leader2015", "megat_gs" },
    { "megatronus_gs_kabam", "megatro_gs" },
    { "mirage_gs_deluxe2016", "mirag_gs" },
    { "mixmaster_cin_rotf", "mixma_c_rotf" },
    { "mods_EMImodule_01", "emi" },
    { "mods_attack_01", "attack" },
    { "mods_brawlersfury_01", "brawlersfury" },
    { "mods_demolitionscache_01", "democache" },
    { "mods_exofilter_01", "exofilter" },
    { "mods_fluxincapacitator_01", "flux" },
    { "mods_generic_def_01", "gen_def" },
    { "mods_generic_off_01", "gen_off" },
    { "mods_generic_utl_01", "gen_utl" },
    { "mods_harmaccelerator_01", "harm" },
    { "mods_health_01", "health" },
    { "mods_laserguidance_01", "laserguidance" },
    { "mods_nightbirdsmark_01", "nightbirdsmark" },
    { "mods_paralyzer_01", "paralyzer" },
    { "mods_primemodule_01", "primemodule" },
    { "mods_repairmodule_01", "repair" },
    { "mods_robotresource_01", "robotresource" },
    { "mods_scoutssentry_01", "scoutssentry" },
    { "mods_security_01", "security" },
    { "mods_strangerefractor_01", "strangerefractor" },
    { "mods_superconductor_1000", "superconductor" },
    { "mods_superconductor_2000", "superconductor" },
    { "mods_tacticianstrick_02", "tacticianstrick" },
    { "mods_techconsole_01", "techconsole" },
    { "mods_warriorscall", "warriorscall" },
    { "motormaster_gs_voyager2015", "motorm_gs" },
    { "necrotronus_gs_kabam", "necrotro_gs" },
    { "nemesisprime_gs_voyager2015", "nemesis_p" },
    { "novastorm_gs_leader2015", "novastorm" },
    { "onslaught_gs", "onslaught_gs" },
    { "optimusprimal_bw_mp32", "oprimal_bw" },
    { "optimusprime_cin_tf", "optimus_c_tf" },
    { "optimusprime_sg_voyager2015", "optimus_sg" },
    { "prowl_gs_deluxe2016", "prowl_gs" },
    { "ramjet_gs_deluxe2008", "ramjet_gs" },
    { "ratchet_gs_kabam", "ratch_gs" },
    { "relic_alliance_victory", "relic_ave_t4" },
    { "relic_allspark", "allspark" },
    { "relic_ancient_tablet", "ancient_tablet" },
    { "relic_ancienthead", "ancienthead" },
    { "relic_blaster", "relic_blaster_t4" },
    { "relic_bumblebee", "relic_bumblebee_t4" },
    { "relic_cheetor", "relic_cheetor_t4" },
    { "relic_cloaking_field", "cloaking_field" },
    { "relic_covenant_primus", "covenant_primus" },
    { "relic_dark_energon_crystal", "dark_energon_crystal" },
    { "relic_fallen_titan_hand", "fallen_titan_hand" },
    { "relic_galvatron", "relic_galvatron_t4" },
    { "relic_goldendisk", "goldendisk" },
    { "relic_hound", "relic_hound_t4" },
    { "relic_immobilizer", "immobilizer" },
    { "relic_jazz", "relic_jazz_t4" },
    { "relic_kickback", "relic_kickback_t4" },
    { "relic_matrix_of_leadership", "matrix_of_leadership" },
    { "relic_megatron", "relic_megatron_t4" },
    { "relic_optimus_primal", "relic_optimus_primal_t4" },
    { "relic_origin_matrix", "origin_matrix" },
    { "relic_raid_champion", "relic_raid_t4" },
    { "relic_shattered_disk", "shattered_disk_t4" },
    { "relic_solus_forge", "solus_forge" },
    { "relic_stasis_generator", "stasis_generator" },
    { "relic_statue_hotrod", "statue_hotrod" },
    { "relic_statue_megatron", "statue_megatron" },
    { "relic_statue_op", "statue_op_c" },
    { "relic_statue_solus", "statue_solus_g" },
    { "relic_unstable_energon_crystal", "unstable_energon_crystal" },
    { "rhinox_gs_voyager2014", "rhino_bw" },
    { "rodimusprime_gs_mp09", "rodimus_gs" },
    { "scorponok_bw_kabam", "scorponok_bw" },
    { "sharkticon_gs_brawler", "npc_shark_braw" },
    { "sharkticon_gs_demolition", "npc_shark_demo" },
    { "sharkticon_gs_kabam", "npc_shark_gold" },
    { "sharkticon_gs_scout", "npc_shark_scou" },
    { "sharkticon_gs_tactician", "npc_shark_tact" },
    { "sharkticon_gs_tech", "npc_shark_tech" },
    { "sharkticon_gs_warrior", "npc_shark_warr" },
    { "shockwave_gs", "shock_c" },
    { "sideswipe_gs", "sides_gs" },
    { "skywarp_gs_leader2015", "skywarp_gs" },
    { "slipstream_gs", "slipstream_gs" },
    { "soundblaster_gs_mp13b", "soundblast_gs" },
    { "soundwave_gs", "sound_gs" },
    { "starsaber_gs_leader2014", "starsaber" },
    { "strongarm_gs", "strongarm_gs" },
    { "tarn_gs", "tarn_gs" },
    { "sunstorm_gs_leader2015", "sunstorm" },
    { "sunstreaker_gs_deluxe2008", "sunstreak_gs" },
    { "tantrum_gs_kabam", "tantrum_gs" },
    { "thrust_gs_deluxe2008", "thrust" },
    { "thundercracker_gs_leader2015", "thunder_gs" },
    { "ultramagnus_gs_leader", "ultram_gs" },
    { "ultramagnus_sg_leader", "ultram_sg" },
    { "ultramagnus_sg", "ultram_sg" },
    { "vortex_gs", "vortex_gs" },
    { "waspinator_gs_deluxe", "wasp_bw" },
    { "wheeljack_gs_mp20", "wheelj_gs" },
    { "wildrider_gs_deluxe2016", "wildrider" },
    { "wildrider_gs", "wildrider" },
    { "wildrider", "wildrider" },
    { "windblade_gs", "windb_gs" },
};
#define NUM_ART_BASE_MAP (int)(sizeof(ART_BASE_MAP)/sizeof(ART_BASE_MAP[0]))

static const char* resolve_art_base(const char* bid) {
    if (!bid || !*bid) return bid;
    for (int i = 0; i < NUM_ART_BASE_MAP; i++) {
        if (strcmp(ART_BASE_MAP[i].bid, bid) == 0) {
            return ART_BASE_MAP[i].art;
        }
    }
    return bid;
}

void* hook_161(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7) {
    void* r = H[161].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    if (!g_strnew) return r;
    char id[80]; id[0] = 0;
    if (r && read_str(r, id, sizeof(id)) && id[0]) {
        const char* art = resolve_art_base(id);
        if (art && strcmp(art, id) != 0) {
            LOG("GET_MAP_ASSET_ID(str): %s -> %s", id, art);
            return g_strnew(art);
        }
        return r;
    }
    if (obj_ok(a0)) {
        void* ch = *(void**)((char*)a0 + 0x28);
        if (ch && read_str(ch, id, sizeof(id)) && id[0]) {
            const char* art = resolve_art_base(id);
            if (art) {
                LOG("GET_MAP_ASSET_ID(ch): %s -> %s", id, art);
                return g_strnew(art);
            }
        }
        void* bid = *(void**)((char*)a0 + 0x10);
        if (bid && read_str(bid, id, sizeof(id)) && id[0]) {
            const char* art = resolve_art_base(id);
            if (art) {
                LOG("GET_MAP_ASSET_ID(id): %s -> %s", id, art);
                return g_strnew(art);
            }
        }
    }
    return r;
}

#include "special_attacks_zh.h"
#include "character_bios_zh.h"

void* hook_162(void* a0,void* a1,void* a2,void* a3,void* a4,void* a5,void* a6,void* a7) {
    void* r = H[162].orig(a0,a1,a2,a3,a4,a5,a6,a7);
    if (!a0) return r;
    char k[256];
    if (read_str_utf8(a0, k, sizeof(k)) && k[0]) {
        if (strncmp(k, "ID_SPECIAL_", 11) == 0 || strncmp(k, "MS_ID_SPECIAL_", 14) == 0) {
            const char* tr = lookup_special_attack_zh(k);
            if (tr && tr[0]) {
                LOG("LOCALIZE sp: %s -> %s", k, tr);
                return g_strnew ? g_strnew(tr) : r;
            }
        }
        if (strncmp(k, "ID_CHARACTER_BIOS_", 18) == 0 || strncmp(k, "MS_ID_CHARACTER_BIOS_", 21) == 0) {
            const char* bio = lookup_character_bio_zh(k);
            if (bio && bio[0]) {
                LOG("LOCALIZE bio: %s -> %s", k, bio);
                return g_strnew ? g_strnew(bio) : r;
            }
        }
        const char* sub_prefix = "ID_UI_STAT_ATTRIBUTE_TRIGGER_SUBTITLE_";
        const char* p_sub = strstr(k, sub_prefix);
        if (p_sub) {
            char r_buf[16];
            r_buf[0] = 0;
            if (r && obj_ok(r)) {
                read_str_utf8(r, r_buf, sizeof(r_buf));
            }
            if (strncmp(r_buf, "MS_", 3) == 0 || !r_buf[0]) {
                const char* custom_title = p_sub + strlen(sub_prefix);
                if (custom_title[0] && g_strnew) {
                    LOG("LOCALIZE subtitle custom: %s -> %s", k, custom_title);
                    return g_strnew(custom_title);
                }
            }
        }
        if (strncmp(k, "ID_SPECIAL_", 11) != 0 && strncmp(k, "MS_ID_SPECIAL_", 14) != 0) {
            if (strstr(k, "DRAGSTRIP") || strstr(k, "dragstrip") || strstr(k, "Dragstrip")) {
                if (strstr(k, "BIO") || strstr(k, "desc") || strstr(k, "DESC") || strstr(k, "Bio")) {
                    return g_strnew ? g_strnew("飞虎队成员抢劫。他是个极度渴望胜利的战士，为了获胜不惜采用一切手段。第一名就是一切，第二名就是头号输家。") : r;
                }
                return g_strnew ? g_strnew("抢劫") : r;
            }
            if (strstr(k, "ONSLAUGHT") || strstr(k, "onslaught") || strstr(k, "Onslaught")) {
                if (strstr(k, "BIO") || strstr(k, "desc") || strstr(k, "DESC") || strstr(k, "Bio")) {
                    return g_strnew ? g_strnew("战车队冷酷沉着的战术指挥官，重装炮火专家。他擅长制定周密残忍的突袭计划，身披重甲，背负双联防空火箭炮与小臂转轮重机炮，在战场上以压倒性的火力粉碎一切阻碍。") : r;
                }
                return g_strnew ? g_strnew("袭击") : r;
            }
            if (strstr(k, "VORTEX") || strstr(k, "vortex") || strstr(k, "Vortex")) {
                if (strstr(k, "BIO") || strstr(k, "desc") || strstr(k, "DESC") || strstr(k, "Bio")) {
                    return g_strnew ? g_strnew("战车队阴险狂暴的突击兵与空中支援专家。旋风性格残忍好斗，狂热嗜杀，装备高频旋转离子切刃与重型导弹发射器，能够在半空化作杀戮旋风将一切敌人绞为碎片。") : r;
                }
                return g_strnew ? g_strnew("旋风") : r;
            }
            if (strstr(k, "STRONGARM") || strstr(k, "strongarm") || strstr(k, "Strongarm")) {
                if (strstr(k, "BIO") || strstr(k, "desc") || strstr(k, "DESC") || strstr(k, "Bio")) {
                    return g_strnew ? g_strnew("“根据塞伯坦警例，你已经违反了安全条例！”\n作为精英卫队的优秀毕业生，铁腕严守规章，时刻准备着执行长官的每道指令。这名充满热忱的年轻执法官或许偶尔显得不知变通，但在战场上，她重装突击的正义重拳从来不会对霸天虎留情。") : r;
                }
                return g_strnew ? g_strnew("铁腕") : r;
            }
            if (strstr(k, "TARN") || strstr(k, "tarn") || strstr(k, "Tarn")) {
                if (strstr(k, "BIO") || strstr(k, "desc") || strstr(k, "DESC") || strstr(k, "Bio")) {
                    return g_strnew ? g_strnew("霸天虎黑狗队 (D.J.D.) 领袖，狂热的霸天虎教条处刑者。右臂搭载标志性双联融合炮，能以谐振声波直接瓦解敌方火种，变形为塞伯坦重型战地双管坦克。") : r;
                }
                return g_strnew ? g_strnew("塔恩") : r;
            }
            if (strstr(k, "BRAWL") || strstr(k, "brawl") || strstr(k, "Brawl")) {
                if (strstr(k, "BIO") || strstr(k, "desc") || strstr(k, "DESC") || strstr(k, "Bio")) {
                    return g_strnew ? g_strnew("战车队暴躁凶悍的重装突击兵。吵闹热衷破坏，脾气火爆，搭载塞伯坦重型突击加农炮，变形为重装塞伯坦坦克，在战场上以纯粹的暴力粉碎一切敌人。") : r;
                }
                return g_strnew ? g_strnew("吵闹") : r;
            }
            if (strstr(k, "BLACKOUT") || strstr(k, "blackout") || strstr(k, "Blackout")) {
                if (strstr(k, "BIO") || strstr(k, "desc") || strstr(k, "DESC") || strstr(k, "Bio")) {
                    return g_strnew ? g_strnew("眩晕是一个巨大的霸天虎。通常会默默出现在威震天的右肩侧，他是首领的猎犬。他以不懈的效率追踪任何目标，没有什么事情可以阻止他完成任务。那些蔑视他的人要小心：他的愤怒是无止境的。他会让空气中弥漫着火焰并烧毁地面上的一切以进行报复。与他的爪牙巨蝎一起，他是一个危险而致命的敌人。") : r;
                }
                return g_strnew ? g_strnew("眩晕") : r;
            }
        }
    }
    // Check if Localization.Get prepended "MS_" on missing string lookup
    // If the input key was NOT an ID (i.e. does not start with "ID_" or "MS_ID_"),
    // it was already direct human-readable text (e.g. Chinese signature name "守卫者的残暴" or synergy desc).
    // In that case, strip the unwanted "MS_" by returning the original input string a0.
    if (r && obj_ok(r) && obj_ok(a0)) {
        uintptr_t pr = (uintptr_t)r;
        uintptr_t pa = (uintptr_t)a0;
        int32_t r_len = *(int32_t*)(pr + 0x10);
        uint16_t* r_ch = (uint16_t*)(pr + 0x14);
        if (r_len >= 3 && r_ch[0] == 'M' && r_ch[1] == 'S' && r_ch[2] == '_') {
            int32_t a_len = *(int32_t*)(pa + 0x10);
            uint16_t* a_ch = (uint16_t*)(pa + 0x14);
            int is_id = (a_len >= 3 && a_ch[0] == 'I' && a_ch[1] == 'D' && a_ch[2] == '_');
            int is_ms_id = (a_len >= 6 && a_ch[0] == 'M' && a_ch[1] == 'S' && a_ch[2] == '_' && a_ch[3] == 'I' && a_ch[4] == 'D' && a_ch[5] == '_');
            if (!is_id && !is_ms_id) {
                return a0;
            }
        }
    }
    return r;
}

// hook 163: PlayerController.AddMana(float amount)
// ABI: self in a0 (PlayerController*), amount in s0
void* hook_163(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    float amt;
    __asm__ volatile ("fmov %w0, s0" : "=r"(amt));
    if (obj_ok(a0)) {
        uint64_t now_ms = propgo_now_ms();
        int is_p0 = (a0 == g_p0_controller) || (obj_ok(a0) && *(int32_t*)((uintptr_t)a0 + 0xF4) == 0);
        if (is_p0) {
            if (g_p0_power_lock_end_ms > 0 && now_ms < g_p0_power_lock_end_ms) {
                amt = 0.0f; // P0 is power locked: amount drops to 0!
            }
        } else {
            if (g_p1_power_lock_end_ms > 0 && now_ms < g_p1_power_lock_end_ms) {
                amt = 0.0f; // P1 is power locked: amount drops to 0!
            }
        }
    }
    __asm__ volatile ("fmov s0, %w0" : : "r"(amt));
    return H[163].orig(a0, a1, a2, a3, a4, a5, a6, a7);
}

// hook 164: BCGHelper.GetTopHeroID @ 0xC1F2B8
// Intercepts the top hero ID query (which drives the COMMANDER avatar portrait and profile button)
// and returns the squad leader (team[0]) from squad_config.json, without modifying hero stats/PI.
void* hook_164(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* leader_str = NULL;
    PROTECT({
        Team current_team;
        if (tftf_get_current_team(&current_team) && current_team.count > 0 && current_team.bid[0][0]) {
            const char* leader_bid = current_team.bid[0];
            leader_str = g_strnew ? g_strnew(leader_bid) : NULL;
            if (leader_str) {
                flog("GET_TOP_HERO_ID intercepted -> returning squad leader '%s'", leader_bid);
            }
        }
    });
    if (leader_str) {
        return leader_str;
    }
    return H[164].orig(a0, a1, a2, a3, a4, a5, a6, a7);
}

// slot 165 HITREACTENTER (0x0117FEC4): PlayerHitReactState.OnEnter -> reset attack chain on real hit reaction
void* hook_165(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* pc = fld_p(a0, 0x18);
    void* r = H[165].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    PROTECT({
        if (obj_ok(pc)) {
            int32_t pidx = *(int32_t*)((uintptr_t)pc + 0xF4);
            if (pidx == 0) {
                g_p0_block_enter_ms = 0;
                g_p0_block_reset_done = 0;
                g_p0_combo_ended = 0;
                g_p0_after_heavy = 0;
                g_p0_last_hitreact_ms = propgo_now_ms();
                g_p0_combo_committed = 0;
                g_p0_combo_hit_count = 0;
                g_p0_combo_next_action = 0;
                if (tftf_is_autofight_active()) {
                    g_p0_retreat_after_combo = 0;
                    g_p0_disengage_pending = 0;
                    g_p0_force_dodge_after_block = 0;
                    g_p0_wakeup_defense_active = 0;
                    s_p0_kite_pending_action = 0;
                }
                flog("HITREACT_ENTER (0x0117FEC4) on P0: unblocked hit reaction resets attack chain");
                reset_player_attack_chain(pc);
                g_p0_ranged_recovery_ms = 0;
                g_p0_sp_buffer_deadline_ms = 0;
                skill_clear_motormaster_dash_unstoppable(0);
                skill_dispatch_hitreact_enter(0);
            } else if (pidx == 1) {
                g_p1_block_enter_ms = 0;
                g_p1_last_hitreact_ms = propgo_now_ms();
                g_p1_retreat_after_combo = 0;
                g_p1_disengage_pending = 0;
                g_p1_force_dodge_after_block = 0;
                g_p1_wakeup_defense_active = 0;
                s_p1_kite_pending_action = 0;
                g_p1_combo_committed = 0;
                g_p1_combo_hit_count = 0;
                g_p1_combo_next_action = 0;
                flog("HITREACT_ENTER (0x0117FEC4) on P1: hit reaction resets attack chain");
                reset_player_attack_chain(pc);
                g_p1_combo_ended = 0;
                g_p1_after_heavy = 0;
                g_p1_ranged_recovery_ms = 0;
                skill_clear_motormaster_dash_unstoppable(1);
                skill_dispatch_hitreact_enter(1);
            }
        }
    });
    return r;
}


// slot 171 BLOCKENTER (0x1173848): PlayerBlockState.OnEnter
void* hook_171(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* pc = fld_p(a0, 0x18);
    void* r = H[171].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    PROTECT({
        if (obj_ok(pc)) {
            int32_t pidx = *(int32_t*)((uintptr_t)pc + 0xF4);
            if (pidx == 0) {
                g_p0_controller = pc;
                g_p0_block_enter_ms = propgo_now_ms();
                g_p0_block_reset_done = 0;
                flog("BLOCK_ENTER (0x1173848): P0 started guarding at %llu ms (timer armed, hold >= 200ms required)",
                     (unsigned long long)g_p0_block_enter_ms);
                flog("[SIM_TRACE] BLOCK_ENTER p=P0 tms=%llu", (unsigned long long)g_p0_block_enter_ms);
                skill_dispatch_block_state(0, 1);
            } else if (pidx == 1) {
                g_p1_controller = pc;
                g_p1_block_enter_ms = propgo_now_ms();
                s_p1_block_hit_count = 0;
                flog("BLOCK_ENTER (0x1173848): P1 started guarding at %llu ms",
                     (unsigned long long)g_p1_block_enter_ms);
                flog("[SIM_TRACE] BLOCK_ENTER p=P1 tms=%llu", (unsigned long long)g_p1_block_enter_ms);
                skill_dispatch_block_state(1, 1);
            }
        }
    });
    return r;
}

// PlayerBlockState.OnExit (0x01173B28)
static fn8 orig_PlayerBlockState_OnExit = NULL;
static void* hooked_PlayerBlockState_OnExit(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* pc = fld_p(a0, 0x18);
    PROTECT({
        if (obj_ok(pc)) {
            int32_t pidx = *(int32_t*)((uintptr_t)pc + 0xF4);
            uint64_t exit_ms = propgo_now_ms();
            if (pidx == 0) {
                uint64_t held_ms = (g_p0_block_enter_ms > 0 && exit_ms >= g_p0_block_enter_ms) ? (exit_ms - g_p0_block_enter_ms) : 0;
                flog("[SIM_TRACE] BLOCK_EXIT p=P0 held_ms=%llu tms=%llu", (unsigned long long)held_ms, (unsigned long long)exit_ms);
                if (g_p0_block_enter_ms > 0) {
                    g_p0_block_enter_ms = 0;
                }
                skill_dispatch_block_state(0, 0);
            } else if (pidx == 1) {
                uint64_t held_ms = (g_p1_block_enter_ms > 0 && exit_ms >= g_p1_block_enter_ms) ? (exit_ms - g_p1_block_enter_ms) : 0;
                flog("[SIM_TRACE] BLOCK_EXIT p=P1 held_ms=%llu tms=%llu", (unsigned long long)held_ms, (unsigned long long)exit_ms);
                if (g_p1_block_enter_ms > 0) {
                    g_p1_block_enter_ms = 0;
                }
                skill_dispatch_block_state(1, 0);
            }
        }
    });
    void* r = NULL;
    if (orig_PlayerBlockState_OnExit) {
        r = orig_PlayerBlockState_OnExit(a0, a1, a2, a3, a4, a5, a6, a7);
    }
    return r;
}

void skill_consume_buff(int player_index, const char* mod_id, int count);

// PlayerNewHeavyAttackState.OnExit (0x011828E0) - Instant heavy attack unstoppable cleanup
static fn8 orig_PlayerNewHeavyAttackState_OnExit = NULL;
static void* hooked_PlayerNewHeavyAttackState_OnExit(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* pc = fld_p(a0, 0x18);
    PROTECT({
        if (obj_ok(pc)) {
            int32_t pidx = *(int32_t*)((uintptr_t)pc + 0xF4);
            if (pidx >= 0 && pidx < 2) {
                int had_heavy_unstop = skill_has_buff(pidx, "ramjet_heavy_unstoppable") ||
                                       skill_has_buff(pidx, "grimlock_heavy_unstoppable");
                skill_consume_buff(pidx, "ramjet_heavy_unstoppable", 99);
                skill_consume_buff(pidx, "grimlock_heavy_unstoppable", 99);
                if (had_heavy_unstop) {
                    skill_set_unstoppable(pidx, 0);
                }
                if (pidx == 0) {
                    g_p0_after_heavy = 0;
                }
                flog("HEAVY_ATTACK_EXIT (0x011828E0): P%d exited heavy attack, consumed unstoppable buff & cleared state", pidx);
            }
        }
    });
    void* r = NULL;
    if (orig_PlayerNewHeavyAttackState_OnExit) {
        r = orig_PlayerNewHeavyAttackState_OnExit(a0, a1, a2, a3, a4, a5, a6, a7);
    }
    return r;
}

// slot 172 DODGEENTER (0x0117F614): PlayerDodgeState.OnEnter -> real dodge (swipe back) resets attack chain
// (Note: former 0x117E4AC was PlayerDashState.OnEnter, which falsely treated forward dashes as dodges!)
void* hook_172(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* r = H[172].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    PROTECT({
        void* pc = fld_p(a0, 0x18);
        if (obj_ok(pc)) {
            int32_t pidx = *(int32_t*)((uintptr_t)pc + 0xF4);
            if (pidx == 0) {
                g_p0_block_enter_ms = 0;
                g_p0_block_reset_done = 0;
                g_p0_combo_ended = 0;
                g_p0_after_heavy = 0;
                g_p0_last_backdash_ms = propgo_now_ms();
                flog("DODGE_ENTER (0x0117F614) on P0: real dodge resets attack chain");
                reset_player_attack_chain(pc);
                skill_dispatch_dodge_enter(0);
            } else if (pidx == 1) {
                g_p1_last_backdash_ms = propgo_now_ms();
                g_p1_block_enter_ms = 0;
                g_p1_combo_ended = 0;
                flog("DODGE_ENTER (0x0117F614) on P1: real dodge resets attack chain");
                reset_player_attack_chain(pc);
                skill_dispatch_dodge_enter(1);
            }
        }
    });
    return r;
}

// slot 173 ONHCCLICK (0x141CD54): TransformersTopBarPresentation.OnHardCurrencyClick
// Redirect hard-currency (Energon) tap directly to OnResourceClick (0x141F8F8)
// so clicking Energon opens the Resource Overview modal instead of the broken Payouts store.
void* hook_173(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("ONHCCLICK: hard currency clicked (this=%p, go=%p) -> redirecting to OnResourceClick", a0, a1);
    if (g_base) {
        typedef void* (*OnResourceClick_fn)(void*, void*, void*);
        return ((OnResourceClick_fn)(g_base + 0x141F8F8))(a0, a1, a2);
    }
    return NULL;
}

// slot 174 GETDEFTAB (0xDA0720): PayoutsModel.GetDefaultTabId
// Prevent IndexOutOfRangeException if Payouts is ever opened with an empty tabs array.
void* hook_174(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (!a1 || !obj_ok(a1)) {
        flog("GETDEFTAB: null tabs -> return NULL");
        return NULL;
    }
    int len = *(int*)((uintptr_t)a1 + 0x18);
    if (len <= 0) {
        flog("GETDEFTAB: empty tabs array (len=%d) -> return NULL", len);
        return NULL;
    }
    return H[174].orig(a0, a1, a2, a3, a4, a5, a6, a7);
}

// ---- Matrix War (1.1.5) team clear and hero restriction ----
static void filter_heroes_list_to_rodimus(const char* tag, void* list) {
    if (!tftf_is_matrix_war_active()) return;
    if (!list || !obj_ok(list)) return;
    void* items = *(void**)((char*)list + 0x10);
    int32_t size = *(int32_t*)((char*)list + 0x18);
    flog("MATRIX_WAR: %s checking list=%p items=%p size=%d", tag, list, items, size);
    if (!items || !obj_ok(items) || size <= 0 || size > 200) return;

    void* rodimus = NULL;
    for (int i = 0; i < size; i++) {
        void* hero = *(void**)((char*)items + 0x20 + i * sizeof(void*));
        if (!hero || !obj_ok(hero)) continue;
        char bid[80]; bid[0] = 0;
        void* s10 = *(void**)((char*)hero + 0x10);
        if (obj_ok(s10)) read_str(s10, bid, sizeof(bid));
        if (!bid[0] || strstr(bid, "rodimus") == NULL) {
            void* bp = *(void**)((char*)hero + 0x48);
            if (obj_ok(bp)) {
                void* bps = *(void**)((char*)bp + 0x10);
                if (obj_ok(bps)) read_str(bps, bid, sizeof(bid));
            }
        }
        if (!bid[0] || strstr(bid, "rodimus") == NULL) {
            void* uh = *(void**)((char*)hero + 0x18);
            if (obj_ok(uh)) {
                void* uhs = *(void**)((char*)uh + 0x10);
                if (obj_ok(uhs)) read_str(uhs, bid, sizeof(bid));
            }
        }
        if (strstr(bid, "rodimus") != NULL) {
            flog("MATRIX_WAR: Found Rodimus Prime at index %d ('%s') hero=%p", i, bid, hero);
            rodimus = hero;
            break;
        }
    }
    if (rodimus) {
        g_matrix_war_rodimus_hero = rodimus;
        for (int i = 0; i < size; i++) {
            *(void**)((char*)items + 0x20 + i * sizeof(void*)) = rodimus;
        }
        *(int32_t*)((char*)list + 0x18) = 1;
        *(int32_t*)((char*)list + 0x1C) += 1;
        flog("MATRIX_WAR: %s restricted list to 1 (Rodimus) successfully!", tag);
    } else if (g_matrix_war_rodimus_hero) {
        for (int i = 0; i < size; i++) {
            *(void**)((char*)items + 0x20 + i * sizeof(void*)) = g_matrix_war_rodimus_hero;
        }
        *(int32_t*)((char*)list + 0x18) = 1;
        *(int32_t*)((char*)list + 0x1C) += 1;
        flog("MATRIX_WAR: %s used cached Rodimus hero to restrict list!", tag);
    } else {
        flog("MATRIX_WAR: %s WARNING: Rodimus NOT found in %d heroes of list %p!", tag, size, list);
    }
}

// slot 175 TS_GET_TEAM (0xF9A7F8): TeamSelectModel.get_Team
void* hook_175(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (tftf_is_matrix_war_active() && tftf_matrix_war_should_empty_team()) {
        flog("MATRIX_WAR: TeamSelectModel.get_Team -> returning NULL to clear squad on entry!");
        return NULL;
    }
    return H[175].orig(a0, a1, a2, a3, a4, a5, a6, a7);
}

// slot 176 ET_INIT_HEROES (0xB16C54): EditTeamModel.InitHeroes(this, data)
// Intercepts hero list initialization when opening Edit Squad.
// In Matrix War (1.1.5), restricts the hero list to Rodimus Prime only before and after orig.
void* hook_176(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (tftf_is_matrix_war_active()) {
        PROTECT({
            flog("MATRIX_WAR: hook_176 InitHeroes pre model=%p data=%p", a0, a1);
            if (a1 && obj_ok(a1)) {
                filter_heroes_list_to_rodimus("pre data+0x60", *(void**)((char*)a1 + 0x60));
            }
        });
    }

    void* res = H[176].orig(a0, a1, a2, a3, a4, a5, a6, a7);

    if (tftf_is_matrix_war_active()) {
        PROTECT({
            flog("MATRIX_WAR: hook_176 InitHeroes post model=%p", a0);
            if (a0 && obj_ok(a0)) {
                // model+0x20 is EditTeamModel._heroes (List<HeroData>)
                filter_heroes_list_to_rodimus("post model+0x20", *(void**)((char*)a0 + 0x20));
            }
        });
    }
    return res;
}

typedef float (*fn_get_damage_received)(void* self, float damage, void* damageType, int32_t blocked, void* isPerfectBlock, int32_t isCrit, int32_t isArmorIgnoring, void* method, float critPenetration, float armorPenetration);

// Slot 177: PlayerAttributes.GetDamageReceived @ 0xDAD5A4
// In Starscream's Picnic (1.1.7), only ranged attacks can deal damage to enemies.
// Melee attacks (light combo, medium dash, heavy charge) deal 0 damage.
float hook_177(void* self, float damage, void* damageType, int32_t blocked, void* isPerfectBlock, int32_t isCrit, int32_t isArmorIgnoring, void* method, float critPenetration, float armorPenetration) {
    int is_enemy = 0;
    int p0_invinc = 0;
    int sim_tr_direct = 0;
    int sim_tr_att = 0;
    int sim_tr_tgt = 0;
    int sim_tr_act = 0;
    int sim_tr_sp = 0;
    int sim_tr_melee = 0;
    int sim_tr_ranged = 0;
    int sim_tr_heavy = 0;
    int sim_tr_crit = 0;
    int sim_tr_blk = 0;
    float sim_tr_raw = damage;
    PROTECT({
        if (self && obj_ok(self)) {
            void* owner = *(void**)((char*)self + 0x28);
            // Target is enemy (P1)
            is_enemy = (owner && obj_ok(owner) && *(int32_t*)((char*)owner + 0xF4) == 1);
            if (!is_enemy && owner && g_p0_controller && owner != g_p0_controller) {
                is_enemy = 1;
            }
            if (!is_enemy && tftf_get_player_invincible()) {
                p0_invinc = 1;
            }
            if (is_enemy) {
                if (tftf_is_picnic_quest_active()) {
                    int is_melee = !s_current_hit_is_ranged;
                    if (g_p0_controller && obj_ok(g_p0_controller)) {
                        uint32_t r = *(uint32_t*)((char*)g_p0_controller + 0x1c8);
                        if (r > 0) is_melee = 0;
                    }
                    if (is_melee) {
                        damage = 0.0f;
                    }
                    static int s_dmg_log = 0;
                    if (s_dmg_log++ < 30 || is_melee) {
                        flog("PICNIC_DMG: enemy=%p dmg=%.1f->%.1f is_melee=%d (is_ranged_flag=%d)",
                             self, damage, is_melee ? 0.0f : damage, is_melee, s_current_hit_is_ranged);
                    }
                }

                // If damage connected on enemy:
                if (damage > 0.0f) {
                    uint64_t now_ms = propgo_now_ms();
                    // 1. Arcee SP1 hit on enemy -> activate ranged boost for 6.5s
                    if (g_p0_current_special_index == 1 && strstr(g_p0_bot_id, "arcee") != NULL) {
                        g_p0_ranged_boost_end_ms = now_ms + 6500;
                        g_p0_ranged_damage_bonus = 0.35f;
                        g_p0_ranged_speed_bonus = 0.40f;
                        flog("ARCEE_SP1_HIT: Ranged boost activated for 6.5s (until %llu)", (unsigned long long)g_p0_ranged_boost_end_ms);
                    }

                    // 2. Generic Ranged Boost: damage multiplier on ranged attacks
                    if (now_ms < g_p0_ranged_boost_end_ms && g_p0_ranged_damage_bonus > 0.0f) {
                        int is_ranged = s_current_hit_is_ranged;
                        if (g_p0_controller && obj_ok(g_p0_controller)) {
                            uint32_t r = *(uint32_t*)((char*)g_p0_controller + 0x1c8);
                            if (r > 0) is_ranged = 1;
                        }
                        if (is_ranged) {
                            float old_dmg = damage;
                            damage *= (1.0f + g_p0_ranged_damage_bonus);
                            static int s_arcee_boost_cnt = 0;
                            if (s_arcee_boost_cnt++ < 20) {
                                flog("RANGED_DAMAGE_BOOST: damage boosted %.2fx (%.1f -> %.1f)", 1.0f + g_p0_ranged_damage_bonus, old_dmg, damage);
                            }
                        }
                    }
                }
            }

            // AI Difficulty combo cancel for P0 (AutoFight) and P1:
            // When P0 in AutoFight hits P1 with M2 / combo ender, arm special attack or retreat
            if (is_enemy && g_p0_controller && obj_ok(g_p0_controller) && fld_p(g_p0_controller, 0x10) && tftf_is_autofight_active()) {
                int p0_input = *(uint8_t*)((uintptr_t)g_p0_controller + 0x139);
                if (p0_input && !blocked) {
                    uint32_t p0_m = *(uint32_t*)((char*)g_p0_controller + 0x1c4);
                    uint32_t p0_l = *(uint32_t*)((char*)g_p0_controller + 0x1c0);
                    if (p0_m >= 2 || p0_l >= 4 || (p0_l >= 3 && p0_m >= 1) || g_p0_combo_just_finished) {
                        g_p0_combo_just_finished = 0;
                        int sp_avail = ((int(*)(void*,void*))(g_base + 0x1173FA4))(g_p0_controller, NULL);
                        if (sp_avail > 0) {
                            g_p0_ai_special_cancel_pending = 1;
                            g_p0_ai_special_cancel_deadline_ms = propgo_now_ms() + 450;
                            int fired = ((int(*)(void*,int,void*))(g_base + 0x1179AF4))(g_p0_controller, 0x200, NULL);
                            if (fired) {
                                g_p0_ai_special_cancel_pending = 0;
                                flog("AI_DIFF: P0 (AutoFight) combo ender hit -> immediate SpecialAttack fired! (sp_avail=%d)", sp_avail);
                            }
                        } else {
                            // 六道狂乱: 95% retreat chance
                            if (rand() % 100 < 95) {
                                g_p0_retreat_after_combo = 1;
                                g_p0_retreat_execute_ms = propgo_now_ms() + 180;
                                flog("AI_DIFF: P0 (AutoFight) combo ender hit with no SP -> armed post-combo retreat backdash!");
                            }
                        }
                    }
                }
            }

            // AI Difficulty combo cancel: When P1 hits P0 with M2 / combo ender, arm special attack
            if (!is_enemy && g_p1_controller && obj_ok(g_p1_controller) && fld_p(g_p1_controller, 0x10)) {
                int ai_diff = tftf_get_ai_difficulty();
                int p1_input = *(uint8_t*)((uintptr_t)g_p1_controller + 0x139);
                if (ai_diff >= 1 && p1_input && !blocked) {
                    uint32_t p1_m = *(uint32_t*)((char*)g_p1_controller + 0x1c4);
                    uint32_t p1_l = *(uint32_t*)((char*)g_p1_controller + 0x1c0);
                    if (p1_m >= 2 || p1_l >= 4 || (p1_l >= 3 && p1_m >= 1) || g_p1_combo_just_finished) {
                        g_p1_combo_just_finished = 0;
                        int sp_avail = ((int(*)(void*,void*))(g_base + 0x1173FA4))(g_p1_controller, NULL);
                        if (sp_avail > 0) {
                            g_p1_ai_special_cancel_pending = 1;
                            g_p1_ai_special_cancel_deadline_ms = propgo_now_ms() + 450;
                            int fired = ((int(*)(void*,int,void*))(g_base + 0x1179AF4))(g_p1_controller, 0x200, NULL);
                            if (fired) {
                                g_p1_ai_special_cancel_pending = 0;
                                flog("AI_DIFF: P1 combo ender hit -> immediate SpecialAttack fired! (sp_avail=%d, diff=%d)", sp_avail, ai_diff);
                            }
                        } else {
                            // No Special available: Immediately backdash to safety to avoid player free retaliatory L1!
                            int retreat_chance = (ai_diff >= 3) ? 95 : ((ai_diff == 2) ? 80 : 40);
                            if (rand() % 100 < retreat_chance) {
                                g_p1_retreat_after_combo = 1;
                                g_p1_retreat_execute_ms = propgo_now_ms() + 180;
                                flog("AI_DIFF: P1 combo ender hit with no SP -> armed post-combo retreat backdash! (diff=%d, rate=%d)", ai_diff, retreat_chance);
                            }
                        }
                    }
                }
            }

            // Decoupled Bot Skill Hit Dispatch (only when a registered hit connects, not missed, and not a DOT/passive tick):
            if (s_current_hit_active && !isArmorIgnoring) {
                s_current_hit_active = 0; // Consume hit token immediately so subsequent DOT damage ticks cannot re-trigger hit logic

                int is_missed_hit = ((s_last_hit_flags & (2 | 8 | 16 | 512 | 1024 | 2048 | 4096)) != 0);
                if (!is_missed_hit) {
                    int sp_idx = is_enemy ? (g_p0_current_special_index > 0 ? g_p0_current_special_index : 0)
                                          : (g_p1_current_special_index > 0 ? g_p1_current_special_index : 0);
                    if (sp_idx == 0) {
                        if (s_last_atk_level == 16) sp_idx = 1;
                        else if (s_last_atk_level == 32) sp_idx = 2;
                        else if (s_last_atk_level == 64) sp_idx = 3;
                    }
                    int ap_idx = is_enemy ? 0 : 1;
                    int hit_is_ranged = (s_current_hit_is_ranged != 0);
                    char dt_buf[128] = {0};
                    if (damageType && obj_ok(damageType)) {
                        typedef void* (*fn_dt_tostring)(void*, void*);
                        void* dt_str = ((fn_dt_tostring)(g_base + 0x00BB0C88))(damageType, NULL);
                        if (dt_str && obj_ok(dt_str)) {
                            read_str(dt_str, dt_buf, sizeof(dt_buf));
                        }
                    }
                    if (dt_buf[0] && strstr(dt_buf, "ranged") != NULL) {
                        hit_is_ranged = 1;
                    } else if (s_last_dmg_atk_type[ap_idx] == 2 &&
                               s_last_dmg_atk_level[ap_idx] == s_last_atk_level &&
                               s_last_dmg_hit_idx[ap_idx] == s_last_hit_index &&
                               (propgo_now_ms() - s_last_dmg_type_ms[ap_idx]) <= 250ULL) {
                        hit_is_ranged = 1;
                    }
                    int hit_is_melee = (sp_idx == 0 && !hit_is_ranged);
                    SkillHitContext hit_ctx = {
                        .attacker_entity = is_enemy ? g_p0_controller : g_p1_controller,
                        .target_entity = owner,
                        .attacker_bot_id = is_enemy ? g_p0_bot_id : g_p1_bot_id,
                        .target_bot_id = is_enemy ? g_p1_bot_id : g_p0_bot_id,
                        .attacker_player_index = is_enemy ? 0 : 1,
                        .target_player_index = is_enemy ? 1 : 0,
                        .special_index = sp_idx,
                        .hit_index = s_last_hit_index,
                        .is_last_hit = (s_current_hit_is_last != 0),
                        .is_ranged = (hit_is_ranged != 0),
                        .is_melee = (hit_is_melee != 0),
                        .is_heavy = (s_current_hit_is_heavy != 0),
                        .is_crit = (isCrit != 0),
                        .is_blocked = (blocked != 0),
                        .base_damage = damage,
                        .modified_damage = damage,
                        .armor_penetration = armorPenetration,
                        .hit_flags = s_last_hit_flags,
                        .action_type = s_last_atk_level
                    };
                    skill_dispatch_hit_connected(&hit_ctx);
                    damage = hit_ctx.modified_damage;
                    armorPenetration = hit_ctx.armor_penetration;
                    if (!hit_ctx.is_crit) {
                        isCrit = 0;
                    }
                    sim_tr_direct = 1;
                    sim_tr_att = hit_ctx.attacker_player_index;
                    sim_tr_tgt = hit_ctx.target_player_index;
                    sim_tr_act = hit_ctx.action_type;
                    sim_tr_sp = hit_ctx.special_index;
                    sim_tr_melee = hit_ctx.is_melee ? 1 : 0;
                    sim_tr_ranged = hit_ctx.is_ranged ? 1 : 0;
                    sim_tr_heavy = hit_ctx.is_heavy ? 1 : 0;
                    sim_tr_crit = hit_ctx.is_crit ? 1 : 0;
                    sim_tr_blk = hit_ctx.is_blocked ? 1 : 0;
                    sim_tr_raw = damage;
                    if (hit_ctx.target_player_index >= 0 && hit_ctx.target_player_index < 2) {
                        s_last_direct_hit_ms[hit_ctx.target_player_index] = propgo_now_ms();
                    }
                    flog("SKILL_HIT_DMGTYPE: sp=%d hit=%d dt=%s melee=%d ranged=%d",
                         hit_ctx.special_index, hit_ctx.hit_index,
                         dt_buf[0] ? dt_buf : "<none>",
                         hit_ctx.is_melee ? 1 : 0, hit_ctx.is_ranged ? 1 : 0);
                    flog("[AB_TRACE] EVT=HIT_CONNECTED att=P%d tgt=P%d sp=%d hit=%d last=%d crit=%d blk=%d dmg=%.1f",
                         hit_ctx.attacker_player_index, hit_ctx.target_player_index,
                         hit_ctx.special_index, hit_ctx.hit_index,
                         hit_ctx.is_last_hit ? 1 : 0, hit_ctx.is_crit ? 1 : 0,
                         hit_ctx.is_blocked ? 1 : 0, damage);
                    autotest_notify_hit(hit_ctx.attacker_player_index, hit_ctx.special_index);
                }
                // Reset transient hit state so lingering flags cannot leak into subsequent DOT ticks or passive damage calculations
                s_current_hit_is_heavy = 0;
                s_current_hit_is_ranged = 0;
                s_current_hit_is_last = 0;
                s_last_hit_flags = 0;
                s_last_hit_index = -1;
                s_last_atk_level = 0;
            }
        }
    });

    uint8_t dummy_perfect = 0;
    if (!isPerfectBlock) isPerfectBlock = &dummy_perfect;

    if (!H[177].orig) return 0.0f;
    float res = ((fn_get_damage_received)H[177].orig)(self, damage, damageType, blocked, isPerfectBlock, isCrit, isArmorIgnoring, method, critPenetration, armorPenetration);

    if (blocked && res > 0.0f) {
        float bp = 0.0f;
        if (g_base && self && obj_ok(self)) {
            void* stat_attr = *(void**)((char*)self + 0x108);
            if (stat_attr && obj_ok(stat_attr)) {
                typedef float (*fn_get_bp_t)(void*, void*);
                static fn_get_bp_t fn_get_bp = NULL;
                if (!fn_get_bp) {
                    fn_get_bp = (fn_get_bp_t)(g_base + 0xDAC90C);
                }
                if (fn_get_bp) {
                    bp = fn_get_bp(self, NULL);
                }
            }
        }
        // If client BlockProficiency is 0 (or unconfigured), enforce official 50% block reduction fallback
        if (bp <= 0.001f) {
            float old_dmg = res;
            res *= 0.5f;
            static int s_block_log = 0;
            if (s_block_log++ < 30) {
                flog("DEFENSE_DAMAGE: blocked=1, bp=%.2f (unconfigured) -> fallback 50%% reduction: %.1f -> %.1f", bp, old_dmg, res);
            }
        } else {
            static int s_block_log2 = 0;
            if (s_block_log2++ < 30) {
                flog("DEFENSE_DAMAGE: blocked=1, official bp=%.2f active -> damage=%.1f", bp, res);
            }
        }
    }
    extern float skill_megatronus_filter_damage(int target_player_index, float final_damage);
    res = skill_megatronus_filter_damage(is_enemy ? 1 : 0, res);

    extern float skill_wheeljack_filter_damage(int target_player_index, float final_damage);
    res = skill_wheeljack_filter_damage(is_enemy ? 1 : 0, res);
    res = skill_dispatch_filter_damage(is_enemy ? 1 : 0, res);
    if (p0_invinc) {
        res = 0.0f;
    }
    if (sim_tr_direct) {
        flog("[SIM_TRACE] HIT att=P%d tgt=P%d act=%d sp=%d melee=%d ranged=%d heavy=%d crit=%d blk=%d raw=%.1f final=%.1f tms=%llu",
             sim_tr_att, sim_tr_tgt, sim_tr_act, sim_tr_sp,
             sim_tr_melee, sim_tr_ranged, sim_tr_heavy,
             sim_tr_crit, sim_tr_blk, sim_tr_raw, res,
             (unsigned long long)propgo_now_ms());
    } else if (res > 0.5f && obj_ok(g_p0_controller) && obj_ok(g_p1_controller)) {
        flog("[SIM_TRACE] DOT tgt=P%d final=%.1f tms=%llu",
             is_enemy ? 1 : 0, res, (unsigned long long)propgo_now_ms());
    }
    return res;
}

void* hook_166(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    extern int g_is_chinese_lang;
    if (g_strnew && obj_ok(a0)) {
        // Check if this ActPanel has actIndex >= 1 or is special act
        uintptr_t actData = *(uintptr_t*)((char*)a0 + 0x220);
        int actIdx = *(int*)((char*)a0 + 0x228);
        const char* name = g_is_chinese_lang ? "重生" : "Revived";
        static int logged_act_name = 0;
        if (logged_act_name < 5) {
            flog("ACT_NAME: ActPanel %p (actIdx=%d actData=%p) returning %s", a0, actIdx, (void*)actData, name);
            logged_act_name++;
        }
        return g_strnew(name);
    }
    return H[166].orig ? H[166].orig(a0, a1, a2, a3, a4, a5, a6, a7) : NULL;
}

float hook_167(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (g_in_fight_load || tftf_pvp_is_active()) {
        typedef float (*fn_orig)(void*, void*, void*, void*, void*, void*, void*, void*);
        return H[167].orig ? ((fn_orig)H[167].orig)(self, a1, a2, a3, a4, a5, a6, a7) : 1.0f;
    }
    if (!tftf_quest_is_leisure()) {
        char bid[80]; bid[0] = 0;
        if (self && obj_ok(self)) {
            void* hero_data = *(void**)((char*)self + 0xE0);
            if (hero_data && obj_ok(hero_data)) {
                void* bp = *(void**)((char*)hero_data + 0x48);
                if (obj_ok(bp)) {
                    void* bps = *(void**)((char*)bp + 0x10);
                    if (obj_ok(bps)) read_str(bps, bid, sizeof(bid));
                }
            }
        }
        float ratio = 1.0f;
        if (bid[0]) {
            ratio = tftf_quest_get_hero_hp_ratio_by_bid(bid);
        } else {
            ratio = tftf_quest_get_hero_hp_ratio(0);
        }
        if (ratio > 1.0f) ratio = 1.0f;
        if (ratio < 0.0f) ratio = 0.0f;
        static int s_log_hp167 = 0;
        if (s_log_hp167++ < 20) {
            flog("PORTRAIT_GET_HP (0x0E8F33C): hero='%s' -> ratio=%.2f", bid[0] ? bid : "?", ratio);
        }
        return ratio;
    }
    typedef float (*fn_orig)(void*, void*, void*, void*, void*, void*, void*, void*);
    return H[167].orig ? ((fn_orig)H[167].orig)(self, a1, a2, a3, a4, a5, a6, a7) : 1.0f;
}

void* hook_168(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    uint64_t now = propgo_now_ms();
    int pidx_168 = (self == g_p0_controller) ? 0 : ((autotest_is_active() && self == g_p1_controller) ? 1 : -1);
    if ((autotest_is_active() || tftf_get_enable_swipe_specials()) && pidx_168 >= 0 && g_intended_special_tier > 0 && (now - g_intended_special_time_ms < 600)) {
        int target_tier = g_intended_special_tier;
        if (skill_is_special_tier_locked(pidx_168, target_tier)) {
            flog("GET_AVAIL_SP_TIER: P%d intended tier %d is locked", pidx_168, target_tier);
            return (void*)(intptr_t)0;
        }
        void* power_meter = *(void**)((char*)self + 0x80);
        if (power_meter_can_use_special(power_meter, target_tier)) {
            flog("GET_AVAIL_SP_TIER: P%d overriding special tier to %d (valid power)", pidx_168, target_tier);
            return (void*)(intptr_t)target_tier;
        } else {
            flog("GET_AVAIL_SP_TIER: P%d intended tier %d not enough power, falling back to stock", pidx_168, target_tier);
            g_intended_special_tier = 0;
        }
    }
    void* r = H[168].orig(self, a1, a2, a3, a4, a5, a6, a7);
    if (self == g_p0_controller) {
        flog("GET_AVAIL_SP_TIER: P0 stock returned tier=%d", (int)(intptr_t)r);
    }
    return r;
}

void* hook_169(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (!tftf_get_enable_swipe_specials()) {
        return H[169].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    }
    g_sp_btn_pressed_fired = 1;
    PROTECT({
        Vector3_t mpos = unity_get_mouse_position();
        float dx = 0.0f, dy = 0.0f;
        if (g_sp_touch_tracking) {
            dx = mpos.x - g_sp_touch_start_x;
            dy = mpos.y - g_sp_touch_start_y;
        }
        int intent = 0;
        if (dx > 35.0f && dx > fabsf(dy)) {
            intent = 1; // Swipe Right -> SP1
        } else if (dy > 35.0f && dy > fabsf(dx)) {
            intent = 2; // Swipe Up -> SP2
        } else {
            intent = 0; // Tap -> Max / SP3
        }
        g_intended_special_tier = intent;
        g_intended_special_time_ms = propgo_now_ms();
        flog("HUD_SP_BUTTON_PRESSED: cur=(%.1f, %.1f), start=(%.1f, %.1f), dx=%.1f, dy=%.1f -> intended_tier=%d",
             mpos.x, mpos.y, g_sp_touch_start_x, g_sp_touch_start_y, dx, dy, intent);
    });
    return H[169].orig(a0, a1, a2, a3, a4, a5, a6, a7);
}

void* hook_170(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    PROTECT({
        if (obj_ok(a0)) {
            void* summary = *(void**)((char*)a0 + 0xB0);
            if (obj_ok(summary)) {
                void* qid_str = *(void**)((char*)summary + 0x20);
                char qid[32];
                if (read_str(qid_str, qid, sizeof(qid))) {
                    char orig_path[128] = "<null>";
                    if (a1 && obj_ok(a1)) read_str(a1, orig_path, sizeof(orig_path));
                    if (strcmp(qid, "1.1.1") == 0) {
                        if (g_strnew) {
                            a1 = g_strnew("questboard/portrait_arrival_quest");
                            a2 = (void*)0;
                            static int logged_111 = 0;
                            if (logged_111 < 5) {
                                flog("QUEST_ICON: tile %p (1.1.1, orig='%s') redirected to questboard/portrait_arrival_quest", a0, orig_path);
                                logged_111++;
                            }
                        }
                    } else if (strcmp(qid, "1.1.2") == 0) {
                        if (g_strnew) {
                            a1 = g_strnew("questboard/portrait_karmasix_quest");
                            a2 = (void*)0;
                            static int logged_112 = 0;
                            if (logged_112 < 5) {
                                flog("QUEST_ICON: tile %p (1.1.2, orig='%s') redirected to questboard/portrait_karmasix_quest", a0, orig_path);
                                logged_112++;
                            }
                        }
                    } else if (strcmp(qid, "1.1.3") == 0) {
                        if (g_strnew) {
                            a1 = g_strnew("questboard/portrait_menasor_quest");
                            a2 = (void*)0;
                        }
                    } else if (strcmp(qid, "1.1.4") == 0) {
                        if (g_strnew) {
                            a1 = g_strnew("questboard/portrait_supreme_optimus_quest");
                            a2 = (void*)0;
                        }
                    } else if (strcmp(qid, "1.1.5") == 0) {
                        if (g_strnew) {
                            a1 = g_strnew("portraits/portrait_matrix_war_small");
                            a2 = (void*)0;
                        }
                    } else if (strcmp(qid, "1.1.6") == 0) {
                        if (g_strnew) {
                            a1 = g_strnew("questboard/portrait_fembots_quest");
                            a2 = (void*)0;
                        }
                    } else if (strcmp(qid, "1.1.7") == 0) {
                        if (g_strnew) {
                            a1 = g_strnew("portraits/portrait_picnic_small");
                            a2 = (void*)0;
                        }
                    /* } else if (strcmp(qid, "1.1.8") == 0) {
                        if (g_strnew) {
                            a1 = g_strnew("questboard/portrait_optimus_sg_quest");
                            a2 = (void*)0;
                        } */
                    }
                }
            }
        }
    });
    return H[170].orig(a0, a1, a2, a3, a4, a5, a6, a7);
}

float hook_178(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (tftf_pvp_is_active()) return 1.0f;
    if (!tftf_quest_is_leisure() && tftf_quest_has_pending_enemy()) {
        float ratio = tftf_quest_get_pending_enemy_hp_ratio();
        if (ratio > 1.0f) ratio = 1.0f;
        if (ratio < 0.05f) ratio = 0.05f;
        static int s_log_hp178 = 0;
        if (s_log_hp178++ < 20) {
            flog("PFS_ENEMY_HP (0x0E3D688): returning pending ratio=%.2f", ratio);
        }
        return ratio;
    }
    typedef float (*fn_orig)(void*, void*, void*, void*, void*, void*, void*, void*);
    return H[178].orig ? ((fn_orig)H[178].orig)(self, a1, a2, a3, a4, a5, a6, a7) : 1.0f;
}

// slot 179 CRIT_DMG_MULT (0x0DAD558): PlayerAttributes.GetCritDamageMultiplier(float oppCritDamageResist)
float hook_179(void* self, float oppCritDamageResist) {
    float base_mult = 1.50f;
    void* owner = NULL;
    int player_idx = -1;
    const char* bid = NULL;

    PROTECT({
        owner = (self && obj_ok(self)) ? *(void**)((char*)self + 0x28) : NULL;
        player_idx = (owner && obj_ok(owner)) ? *(int32_t*)((char*)owner + 0xF4) : -1;
        bid = (player_idx == 0) ? g_p0_bot_id : (player_idx == 1 ? g_p1_bot_id : NULL);

        if (!bid || !bid[0]) {
            void* bp = (self && obj_ok(self)) ? *(void**)((char*)self + 0x48) : NULL;
            if (bp && obj_ok(bp)) {
                void* id_str = *(void**)((char*)bp + 0x10);
                static char s_bid_fallback[80];
                if (id_str && obj_ok(id_str) && read_str(id_str, s_bid_fallback, sizeof(s_bid_fallback))) {
                    bid = s_bid_fallback;
                }
            }
        }

        if (bid && bid[0]) {
            calc_enemy_stats_all(bid, 5, 50, NULL, NULL, NULL, NULL, &base_mult);
        }

        if (player_idx == 0 && g_combat_player_crit_mult >= 1.0f) {
            base_mult = g_combat_player_crit_mult;
        }
    });

    // 在外层 PROTECT 之外顺序调用 Buff 遍历，严禁嵌套 PROTECT！
    float cd_bonus = (player_idx >= 0 && player_idx < 2) ? get_live_crit_damage_bonus(player_idx, owner) : 0.0f;
    if (player_idx >= 0 && player_idx < 2) {
        cd_bonus += skill_dispatch_crit_damage_mod(player_idx, s_last_atk_level);
    }
    float fury_overflow = 0.0f;

    // 眩晕【无尽怒火】：当真实暴击率 > 100% 时，溢出的每 1% 暴击率按 1:1 转化为 +1% 暴击伤害增益
    if (player_idx >= 0 && player_idx < 2 && bid && strstr(bid, "blackout") != NULL) {
        uint64_t now_ms = propgo_now_ms();
        float eff_cc = skill_get_total_crit_chance(player_idx);
        if (s_last_roll_crit_ms[player_idx] > 0 && now_ms >= s_last_roll_crit_ms[player_idx] &&
            (now_ms - s_last_roll_crit_ms[player_idx] <= 100)) {
            if (s_last_roll_crit_chance[player_idx] > eff_cc) {
                eff_cc = s_last_roll_crit_chance[player_idx];
            }
        }
        if (eff_cc > 1.0f) {
            fury_overflow = (eff_cc - 1.0f) * 1.0f;
        }
    }

    float crit_mult = base_mult + cd_bonus + fury_overflow;
    if (oppCritDamageResist > 0.0f) {
        crit_mult -= oppCritDamageResist;
    }
    if (crit_mult < 1.0f) crit_mult = 1.0f;

    static int s_crit_dmg_log = 0;
    if (s_crit_dmg_log++ < 120) {
        flog("CRIT_DMG_MULT: pidx=%d bid=%s base=%.2f bonus=+%.2f fury=+%.2f -> mult=%.2f (opp_resist=%.2f)",
             player_idx, bid ? bid : "unknown", base_mult, cd_bonus, fury_overflow, crit_mult, oppCritDamageResist);
    }
    return crit_mult;
}

static int check_and_toggle_autofight(void* hud_screen) {
    if (!hud_screen || !obj_ok(hud_screen)) return 0;
    g_active_hud_screen = hud_screen;
    void* afb = *(void**)((char*)hud_screen + 0x130);
    if (!afb || !obj_ok(afb)) return 0;

    if (s_get_mouse_pos && s_get_screen_w && s_get_screen_h) {
        float pos[3] = {0};
        PROTECT({ s_get_mouse_pos(pos); });
        int sw = s_get_screen_w();
        int sh = s_get_screen_h();
        if (sw > 0 && sh > 0) {
            float nx = pos[0] / (float)sw;
            float ny = pos[1] / (float)sh;
            // AutoFight button is bottom-center: nx ~ 0.42..0.62, ny ~ 0.00..0.22
            if (nx >= 0.42f && nx <= 0.62f && ny <= 0.22f) {
                static uint64_t s_last_af_tap_ms = 0;
                uint64_t now_ms = propgo_now_ms();
                if (now_ms - s_last_af_tap_ms < 300) {
                    return 1; // 300ms debounce
                }
                s_last_af_tap_ms = now_ms;

                PROTECT({
                    // Toggle state through native AutoFightManager.ToggleAutoFight()
                    typedef void (*fn_toggle_af)(void);
                    fn_toggle_af toggle_af = (fn_toggle_af)(g_base + 0x00C9C540);
                    if (toggle_af) {
                        toggle_af();
                    }

                    // Query new state
                    typedef int (*fn_get_af)(void*);
                    fn_get_af get_af = (fn_get_af)(g_base + 0x00C9CEB0);
                    int is_active = get_af ? get_af(NULL) : 0;

                    // Fail-safe 1: refresh AutoFightButton glow immediately
                    typedef void (*fn_set_glow)(void*, int, void*);
                    fn_set_glow set_glow = (fn_set_glow)(g_base + 0x00C9BB4C);
                    if (set_glow && afb && obj_ok(afb)) {
                        set_glow(afb, is_active, NULL);
                    }

                    // Fail-safe 2: notify BattleArbiter.Instance immediately
                    typedef void* (*fn_get_arbiter)(void*);
                    fn_get_arbiter get_arbiter = (fn_get_arbiter)(g_base + 0x00CF91DC);
                    void* arbiter = get_arbiter ? get_arbiter(NULL) : NULL;
                    if (arbiter && obj_ok(arbiter)) {
                        typedef void (*fn_arbiter_toggle)(void*, int, void*);
                        fn_arbiter_toggle arbiter_toggle = (fn_arbiter_toggle)(g_base + 0x00CFD23C);
                        if (arbiter_toggle) {
                            arbiter_toggle(arbiter, is_active, NULL);
                        }
                    }

                    flog("AUTOFIGHT_HUD_TAP: toggled AutoFight -> %d (touch pos=%.1f, %.1f norm=%.2f, %.2f arbiter=%p)",
                         is_active, pos[0], pos[1], nx, ny, arbiter);
                });
                return 1;
            }
        }
    }
    return 0;
}

void* hook_180(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (a0 && obj_ok(a0)) g_active_hud_screen = a0;
    if (on_portrait_press_down(a0)) {
        return NULL;
    }
    return ((fn8)H[180].orig)(a0, a1, a2, a3, a4, a5, a6, a7);
}

void* hook_181(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (a0 && obj_ok(a0)) g_active_hud_screen = a0;
    return ((fn8)H[181].orig)(a0, a1, a2, a3, a4, a5, a6, a7);
}

void* hook_182(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    int state = (int)(intptr_t)a1;
    if (state == 1) { // eAWAY_TEAM_STATE.Away -> force Home (0)
        flog("hook_182: SetAwayTeamState Away (1) -> forcing Home (0)");
        a1 = (void*)(intptr_t)0;
    }
    if (obj_ok(a0)) {
        *(int32_t*)((uintptr_t)a0 + 0x70) = -1;
    }
    void* r = ((fn8)H[182].orig)(a0, a1, a2, a3, a4, a5, a6, a7);
    PROTECT({
        void* anim = fld_p(a0, 0x78);
        if (obj_ok(anim)) {
            void* (*comp_get_go)(void*,void*) = (void*(*)(void*,void*))(g_base + 0x1B4BD28);
            void  (*go_set_active)(void*,int,void*) = (void(*)(void*,int,void*))(g_base + 0x1B50CA8);
            void* go = comp_get_go(anim, NULL);
            if (obj_ok(go)) {
                go_set_active(go, 1, NULL);
            }
        }
    });
    return r;
}

void* hook_184(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    char tid[128]; tid[0] = 0;
    if (obj_ok(a0) && read_str(a0, tid, sizeof tid)) {
        if (!strcmp(tid, "RaidsTutorial") ||
            !strcmp(tid, "BattleCenterUnlock") ||
            !strcmp(tid, "BattleCenterVisited") ||
            !strcmp(tid, "AwayTeamUnlock") ||
            !strcmp(tid, "AwayTeamVisited") ||
            !strcmp(tid, "AllianceHelpUnlock") ||
            !strcmp(tid, "AllianceHelpVisited")) {
            flog("hook_184: IsTutorialComplete('%s') -> forced 1", tid);
            return (void*)(intptr_t)1;
        }
    }
    return ((fn8)H[184].orig)(a0, a1, a2, a3, a4, a5, a6, a7);
}

void* hook_183(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    LOG("BSPP_INIT (hook_183) this=%p gridItem=%p", a0, a1);
    PROTECT({
        if (!obj_ok(a0)) return NULL;

        void* gridItem = a1;
        if (gridItem && obj_ok(gridItem)) {
            // 1. Get Building from gridItem (BuildingPortrait.get_data @ 0xEF7A90)
            void* (*bp_get_data)(void*, void*) = (void*(*)(void*, void*))(g_base + 0xEF7A90);
            void* building = bp_get_data(gridItem, NULL);

            if (building && obj_ok(building)) {
                int showStatusIcon = 0;
                void* building_key = *(void**)((char*)building + 0x30); // Entity.key

                void* config = *(void**)((char*)a0 + 0x30); // _config
                void* buildings_list = *(void**)((char*)a0 + 0x40); // _buildings

                if (config && obj_ok(config) && buildings_list && obj_ok(buildings_list) && building_key && obj_ok(building_key)) {
                    void* activeQuest = *(void**)((char*)config + 0x18);
                    if (activeQuest && obj_ok(activeQuest)) {
                        void* map = *(void**)((char*)activeQuest + 0x30);
                        if (map && obj_ok(map)) {
                            int count = *(int*)((char*)buildings_list + 0x18);
                            void** items = *(void***)((char*)buildings_list + 0x10);
                            void* (*map_get_tile)(void*, float, float) = (void*(*)(void*, float, float))(g_base + 0x12EDA98);
                            void* (*tile_get_building)(void*, void*) = (void*(*)(void*, void*))(g_base + 0x1094230);
                            int (*str_equals)(void*, void*, void*) = (int(*)(void*, void*, void*))(g_base + 0x1D5E694);

                            if (items && count > 0 && count < 1000) {
                                for (int i = 0; i < count; i++) {
                                    void* b2 = items[i];
                                    if (!b2 || !obj_ok(b2)) continue;
                                    float px = *(float*)((char*)b2 + 0x40);
                                    float py = *(float*)((char*)b2 + 0x44);

                                    void* tile = map_get_tile(map, px, py);
                                    if (!tile || !obj_ok(tile)) continue; // SAFE GUARD: prevent NullReferenceException!

                                    void* tb = tile_get_building(tile, NULL);
                                    if (!tb || !obj_ok(tb)) continue; // SAFE GUARD

                                    void* tb_key = *(void**)((char*)tb + 0x30);
                                    if (!tb_key || !obj_ok(tb_key)) continue; // SAFE GUARD

                                    if (str_equals && str_equals(tb_key, building_key, NULL)) {
                                        showStatusIcon = 1;
                                        break;
                                    }
                                }
                            }
                        }
                    }
                }

                // 2. Set portrait size: BuildingPortrait.SetSize @ 0xEF85F8
                // Large size: Vector2(218.0f, 291.0f)
                void (*bp_set_size)(void*, float, float) = (void(*)(void*, float, float))(g_base + 0xEF85F8);
                bp_set_size(gridItem, 218.0f, 291.0f);

                // 3. Set portrait version: BuildingPortrait.SetPortraitVersion @ 0xEF80E8 (Large = 2)
                void (*bp_set_ver)(void*, int, void*) = (void(*)(void*, int, void*))(g_base + 0xEF80E8);
                bp_set_ver(gridItem, 2, NULL);

                // 4. Set enabled items: BuildingPortrait.SetEnabledItems @ 0xEF80F0 (showStatusIcon, showName=true)
                void (*bp_set_enabled)(void*, int, int, void*) = (void(*)(void*, int, int, void*))(g_base + 0xEF80F0);
                bp_set_enabled(gridItem, showStatusIcon, 1, NULL);
            }

            // 5. _grid.uiPanel.singleFrameUpdate = true
            void* grid = *(void**)((char*)a0 + 0x38);
            if (grid && obj_ok(grid)) {
                void* uiPanel = *(void**)((char*)grid + 0x58);
                if (uiPanel && obj_ok(uiPanel)) {
                    *(uint8_t*)((char*)uiPanel + 0xa4) = 1;
                }
            }
        }
    });
    return NULL;
}

void* hook_185(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (!obj_ok(a0)) {
        return NULL;
    }
    return H[185].orig ? H[185].orig(a0, a1, a2, a3, a4, a5, a6, a7) : NULL;
}


static int is_player0_attr(void* self) {
    if (!self) return 0;
    void* p0_attr = (g_p0_controller && obj_ok(g_p0_controller)) ? *(void**)((char*)g_p0_controller + 0x80) : NULL;
    void* p1_attr = (g_p1_controller && obj_ok(g_p1_controller)) ? *(void**)((char*)g_p1_controller + 0x80) : NULL;
    if (p0_attr && self == p0_attr) return 1;
    if (p1_attr && self == p1_attr) return 0;
    if (p0_attr && !p1_attr) return (self == p0_attr);
    if (!p0_attr && p1_attr) return (self != p1_attr);
    return 1;
}

static int is_player0_bc(void* self) {
    if (!self) return 0;
    void* p0_bc = (g_p0_controller && obj_ok(g_p0_controller)) ? *(void**)((char*)g_p0_controller + 0x88) : NULL;
    void* p1_bc = (g_p1_controller && obj_ok(g_p1_controller)) ? *(void**)((char*)g_p1_controller + 0x88) : NULL;
    if (p0_bc && self == p0_bc) return 1;
    if (p1_bc && self == p1_bc) return 0;
    if (p0_bc && !p1_bc) return (self == p0_bc);
    if (!p0_bc && p1_bc) return (self != p1_bc);
    return 1;
}

// slot 186 (0x11785B8): PlayerController.RegisterHitResult(HitResultData hitResult)
void* hook_186(void* this_pc, void* hitResult, void* method) {
    int suppressed = 0;
    if (this_pc && obj_ok(this_pc) && hitResult && obj_ok(hitResult)) {
        PROTECT({
            int p_idx = *(int32_t*)((uintptr_t)this_pc + 0xF4);
            int atk_level = *(int32_t*)((uintptr_t)hitResult + 0x24); // HitResultData.AttackLevel
            int flags = *(int32_t*)((uintptr_t)hitResult + 0x20);     // HitResultData.Flags
            int hit_idx = *(int32_t*)((uintptr_t)hitResult + 0x30);   // HitResultData.HitIndex
            float dmg = *(float*)((uintptr_t)hitResult + 0x3C);       // HitResultData.Damage
            if ((p_idx == 0 && tftf_get_player_invincible()) ||
                (p_idx == 1 && autotest_is_dummy_invincible())) {
                *(float*)((uintptr_t)hitResult + 0x3C) = 0.0f;
                dmg = 0.0f;
            }
            int is_crit_hit = ((flags & 32) != 0);
            static int s_hit_log_cnt = 0;
            if (s_hit_log_cnt++ < 80) {
                flog("HIT_RESULT: pidx=%d al=%d dmg=%.1f crit=%d flags=0x%x hit_idx=%d",
                     p_idx, atk_level, dmg, is_crit_hit, flags, hit_idx);
            }
            int attacker_hint = p_idx;
            const char* attacker_bot_hint = (attacker_hint == 0) ? g_p0_bot_id : g_p1_bot_id;
            int hit_is_ranged = (atk_level == 8 || (flags & 0x100) != 0 || hit_idx >= 100);
            if (!hit_is_ranged &&
                s_last_dmg_atk_type[attacker_hint] == 2 &&
                s_last_dmg_atk_level[attacker_hint] == atk_level &&
                s_last_dmg_hit_idx[attacker_hint] == hit_idx &&
                (propgo_now_ms() - s_last_dmg_type_ms[attacker_hint]) <= 250ULL) {
                hit_is_ranged = 1;
            }
            if (!hit_is_ranged) {
                void* hr_dt = fld_p(hitResult, 0x28); // HitResultData.DamageType
                if (hr_dt && obj_ok(hr_dt)) {
                    typedef void* (*fn_hr_dt_str)(void*, void*);
                    void* s_obj = ((fn_hr_dt_str)(g_base + 0x00BB0C88))(hr_dt, NULL);
                    char hr_dt_buf[96] = {0};
                    if (s_obj && obj_ok(s_obj) && read_str(s_obj, hr_dt_buf, sizeof(hr_dt_buf))) {
                        if (strstr(hr_dt_buf, "ranged") != NULL) hit_is_ranged = 1;
                    }
                }
            }
            if (!hit_is_ranged && atk_level == 4 && bot_has_ranged_heavy(attacker_bot_hint)) {
                hit_is_ranged = 1;
            }
            int is_missed = ((flags & (2 | 512 | 1024)) != 0); // 2=Missed, 512=Avoided, 1024=Evaded
            if (is_missed) {
                s_current_hit_active = 0;
                s_current_hit_is_ranged = 0;
                s_current_hit_is_heavy = 0;
                s_current_hit_is_last = 0;

                // 注：横炮闪避判定、艾丽塔与眩晕【追猎】已均迁移至统一的终态结算状态机 (ResolveHitResult + ResolveAttackEvent / Projectile.OnDisable -> on_attack_ended)
                // 严禁在 RegisterHitResult 逐帧脏回调中判定落空！
            } else {
                s_current_hit_active = 1;
                s_current_hit_is_ranged = hit_is_ranged;
                s_current_hit_is_heavy = (atk_level == 4);
                s_current_hit_is_last = ((flags & 0x80) != 0); // 0x80 = HitResultFlags.LastHit
            }
            s_last_hit_flags = flags;
            s_last_hit_index = hit_idx;
            s_last_atk_level = atk_level;
            if (atk_level == 8) {
                if (p_idx == 0) g_p1_last_shot_ms = propgo_now_ms();
                else g_p0_last_shot_ms = propgo_now_ms();
            } else if (atk_level == 32 || atk_level == 2) {
                if (p_idx == 0) s_p1_last_dash_ms = propgo_now_ms();
                else s_p0_last_dash_ms = propgo_now_ms();
            } else if (atk_level == 1 || atk_level == 4) {
                if (p_idx == 0) s_p1_last_melee_ms = propgo_now_ms();
                else s_p0_last_melee_ms = propgo_now_ms();
            }
            if (p_idx == 0 && (atk_level == 1 || atk_level == 2 || atk_level == 4 || atk_level == 8) && !skill_is_special_attacking(0)) {
                g_p0_current_special_index = -1;
            }
            skill_dispatch_hit_begin();
            int is_hit = ((flags & 5) != 0); // Hit (1) or Blocked (4)
            int is_unblocked_hit = ((flags & 1) != 0);
            int is_blocked = ((flags & 4) != 0);
            if (is_hit) {
                // Motormaster 前冲攻击一旦击中对手或被防御，前冲攻击即告结束，立即清空霸体
                // 注意：this_pc 是攻击发起方 (Attacker)！只有当发起方为汽车大师，且为中击冲锋 (atk_level == 2) 时才清空
                if (atk_level == 2 && p_idx >= 0 && p_idx < 2) {
                    const char* atkid = (p_idx == 0) ? g_p0_bot_id : g_p1_bot_id;
                    if (atkid && strstr(atkid, "motormaster") != NULL && skill_is_motormaster_dashing_unstoppable(p_idx)) {
                        skill_clear_motormaster_dash_unstoppable(p_idx);
                        skill_stop_bot_move(p_idx, "status_unstoppable");
                        flog("MOTORMASTER: P%d dash attack connected with target -> cleared dash unstoppable", p_idx);
                    }
                }
            }
            if (is_missed || is_blocked) {
                if (p_idx == 0) {
                    // P0 blocked or avoided P1 attack -> abort P1 combo
                    g_p1_combo_committed = 0;
                    g_p1_combo_hit_count = 0;
                    g_p1_combo_next_action = 0;
                } else if (p_idx == 1) {
                    // P1 blocked or avoided P0 attack -> abort P0 combo
                    g_p0_combo_committed = 0;
                    g_p0_combo_hit_count = 0;
                    g_p0_combo_next_action = 0;
                }
            }
            if (is_unblocked_hit) {
                // Real knockdown detection: Heavy attack (4) or Special attack (0x70)
                if (atk_level == 4 || (atk_level & 0x70)) {
                    if (p_idx == 0) {
                        g_p0_knockdown_active = 1;
                    } else if (p_idx == 1) {
                        g_p1_knockdown_active = 1;
                    }
                }

                if (p_idx == 0) {
                    // P0 (human player) took an unblocked hit from P1 (AI)
                    g_p1_block_enter_ms = 0;
                    if (atk_level == 4) {
                        g_p0_after_heavy = 0;
                    }
                    // Reset victim P0's attack chain
                    reset_player_attack_chain(this_pc);
                    if (tftf_is_autofight_active()) {
                        g_p0_retreat_after_combo = 0;
                        g_p0_disengage_pending = 0;
                        g_p0_force_dodge_after_block = 0;
                        g_p0_wakeup_defense_active = 0;
                        s_p0_kite_pending_action = 0;
                        g_p0_combo_committed = 0;
                        g_p0_combo_hit_count = 0;
                        g_p0_combo_next_action = 0;
                    }

                    // --- AI 5-Hit Combo Commitment System (P1 attacking P0) ---
                    if (atk_level == 1 || atk_level == 2) {
                        if (hit_idx == 0) {
                            if (!g_p1_combo_committed && !g_p1_combo_ended && !g_p1_after_heavy) {
                                int ai_diff = tftf_get_ai_difficulty();
                                // Highest difficulty (3 - 六道狂乱): 90%
                                // Difficulty 2 (噩梦): 65%
                                // Difficulty 1 (挑战): 40%
                                // Difficulty 0 (默认): 0%
                                int commit_chance = (ai_diff >= 3) ? 90 : ((ai_diff == 2) ? 65 : ((ai_diff == 1) ? 40 : 0));
                                if (commit_chance > 0 && (rand() % 100 < commit_chance)) {
                                    g_p1_combo_committed = 1;
                                    g_p1_combo_hit_count = 1;
                                    g_p1_combo_starter_is_medium = (atk_level == 2);
                                    g_p1_combo_next_action = 1; // Next is Light attack
                                    g_p1_combo_next_deadline_ms = propgo_now_ms() + 550;
                                    flog("AI_COMBO: P1 landed melee hit 1 -> COMMITTED to full 5-hit combo! (diff=%d, rate=%d%%)",
                                         ai_diff, commit_chance);
                                }
                            } else if (g_p1_combo_committed) {
                                g_p1_combo_hit_count++;
                                if (g_p1_combo_hit_count >= 5) {
                                    g_p1_combo_committed = 0;
                                    g_p1_combo_hit_count = 0;
                                    g_p1_combo_next_action = 0;
                                    g_p1_combo_just_finished = 1;
                                    g_p1_combo_ended = 1;
                                    flog("AI_COMBO: P1 5-hit combo fully completed on hit 5!");
                                } else {
                                    // Hits 2, 3 -> Action 1 (Light)
                                    // Hit 4 -> Action 32 (Medium Dash ender!)
                                    int next_act = (g_p1_combo_hit_count == 4) ? 32 : 1;
                                    g_p1_combo_next_action = next_act;
                                    g_p1_combo_next_deadline_ms = propgo_now_ms() + 550;
                                    flog("AI_COMBO: P1 combo hit %d/5 landed -> queued next action %d",
                                         g_p1_combo_hit_count, next_act);
                                }
                            }
                        }
                    } else {
                        // Heavy or Special attack hit -> reset normal combo commitment
                        g_p1_combo_committed = 0;
                        g_p1_combo_hit_count = 0;
                        g_p1_combo_next_action = 0;
                    }
                } else if (p_idx == 1) {
                    // P1 (AI) took an unblocked hit from P0 (human player)
                    // Reset victim P1's attack chain
                    reset_player_attack_chain(this_pc);
                    g_p1_combo_ended = 0;
                    // Clear all pending AI counter-actions so AI never breaks hitstun
                    g_p1_retreat_after_combo = 0;
                    g_p1_disengage_pending = 0;
                    g_p1_force_dodge_after_block = 0;
                    g_p1_wakeup_defense_active = 0;
                    s_p1_kite_pending_action = 0;
                    g_p1_combo_committed = 0;
                    g_p1_combo_hit_count = 0;
                    g_p1_combo_next_action = 0;

                    // --- AI 5-Hit Combo Commitment System for P0 (AutoFight attacking P1) ---
                    if (tftf_is_autofight_active()) {
                        if (atk_level == 1 || atk_level == 2) {
                            if (hit_idx == 0) {
                                if (!g_p0_combo_committed) {
                                    if (rand() % 100 < 90) {
                                        g_p0_combo_committed = 1;
                                        g_p0_combo_hit_count = 1;
                                        g_p0_combo_starter_is_medium = (atk_level == 2);
                                        g_p0_combo_next_action = 1;
                                        g_p0_combo_next_deadline_ms = propgo_now_ms() + 550;
                                        flog("AI_COMBO: P0 (AutoFight) landed melee hit 1 -> COMMITTED to full 5-hit combo!");
                                    }
                                } else {
                                    g_p0_combo_hit_count++;
                                    if (g_p0_combo_hit_count >= 5) {
                                        g_p0_combo_committed = 0;
                                        g_p0_combo_hit_count = 0;
                                        g_p0_combo_next_action = 0;
                                        g_p0_combo_just_finished = 1;
                                        flog("AI_COMBO: P0 (AutoFight) 5-hit combo fully completed on hit 5!");
                                    } else {
                                        int next_act = (g_p0_combo_hit_count == 4) ? 32 : 1;
                                        g_p0_combo_next_action = next_act;
                                        g_p0_combo_next_deadline_ms = propgo_now_ms() + 550;
                                        flog("AI_COMBO: P0 (AutoFight) combo hit %d/5 landed -> queued next action %d",
                                             g_p0_combo_hit_count, next_act);
                                    }
                                }
                            }
                        } else {
                            g_p0_combo_committed = 0;
                            g_p0_combo_hit_count = 0;
                            g_p0_combo_next_action = 0;
                        }
                    }
                }
            }
            int is_melee_hit = is_hit && (atk_level != 8) && ((flags & 0x100) == 0);
            if (is_melee_hit) {
                // 近战打中对手，打断充能 (p_idx 为受击方，1-p_idx 为攻击方):
                if (p_idx == 1 && strstr(g_p0_bot_id, "prowl") != NULL && g_p0_prowl_charging) {
                    prowl_finish_charge(1, "melee attack hit opponent");
                } else if (p_idx == 0 && strstr(g_p1_bot_id, "prowl") != NULL && g_p1_prowl_charging) {
                    prowl_finish_charge(0, "melee attack hit opponent");
                }
            }
            if (is_unblocked_hit) {
                // 警车被对手击中，打断充能:
                if (p_idx == 0 && strstr(g_p0_bot_id, "prowl") != NULL && g_p0_prowl_charging) {
                    prowl_finish_charge(1, "struck by opponent");
                } else if (p_idx == 1 && strstr(g_p1_bot_id, "prowl") != NULL && g_p1_prowl_charging) {
                    prowl_finish_charge(0, "struck by opponent");
                }
            }

            // Generic Skill Module Ranged Penetration & Daze Ranged Miss:
            // NOTE: In RegisterHitResult, this_pc (p_idx) is the ATTACKER; (1 - p_idx) is the DEFENDER.
            int attacker_pidx = p_idx;
            int defender_pidx = 1 - p_idx;
            if (skill_dispatch_invulnerable_check(defender_pidx)) {
                *(int32_t*)((uintptr_t)hitResult + 0x20) = 24; // HitResultFlags.Invulnerable (IgnoreDamage | IgnoreHitReaction)
                *(float*)((uintptr_t)hitResult + 0x3C) = 0.0f;   // Damage = 0
                flog("REG_HIT_RES: Skill module P%d is invulnerable -> ignored hitResult (al=%d hit_idx=%d)!",
                     defender_pidx, atk_level, hit_idx);
                suppressed = 1;
                break;
            }
            int sp_idx_hit = (attacker_pidx == 0) ? (g_p0_current_special_index > 0 ? g_p0_current_special_index : 0)
                                                  : (g_p1_current_special_index > 0 ? g_p1_current_special_index : 0);
            int is_ranged_hit = hit_is_ranged;
            if (is_ranged_hit && skill_dispatch_ranged_pierce_check(p_idx, atk_level)) {
                *(int32_t*)((uintptr_t)hitResult + 0x20) = 24; // HitResultFlags.Invulnerable (IgnoreDamage | IgnoreHitReaction)
                *(float*)((uintptr_t)hitResult + 0x3C) = 0.0f;   // Damage = 0
                flog("REG_HIT_RES: Skill module P%d penetrated incoming ranged attack (al=%d hit_idx=%d)!",
                     p_idx, atk_level, hit_idx);
                suppressed = 1;
                break;
            }
            if (is_ranged_hit && skill_dispatch_daze_miss_check(attacker_pidx, sp_idx_hit, is_ranged_hit)) {
                *(int32_t*)((uintptr_t)hitResult + 0x20) = 24; // HitResultFlags.Invulnerable (IgnoreDamage | IgnoreHitReaction)
                *(float*)((uintptr_t)hitResult + 0x3C) = 0.0f;   // Damage = 0
                flog("REG_HIT_RES: Attacker P%d missed ranged attack due to Daze (sp=%d al=%d hit_idx=%d)!",
                     attacker_pidx, sp_idx_hit, atk_level, hit_idx);
                suppressed = 1;
                break;
            }
            // Windblade Heavy Attack Ranged Penetration (穿透敌方远程普攻与远程重击):
            const char* victim_id = (p_idx == 0) ? g_p0_bot_id : g_p1_bot_id;
            if (victim_id && (strstr(victim_id, "windblade") != NULL || strstr(victim_id, "slipstream") != NULL)) {
                if (skill_is_heavy_attacking(p_idx) || skill_has_buff(p_idx, "windblade_heavy_range_immune") || skill_has_buff(p_idx, "slipstream_heavy_range_immune")) {
                    int is_ranged = hit_is_ranged;
                    if (is_ranged) {
                        *(int32_t*)((uintptr_t)hitResult + 0x20) = 24; // HitResultFlags.Invulnerable (IgnoreDamage | IgnoreHitReaction)
                        *(float*)((uintptr_t)hitResult + 0x3C) = 0.0f;   // Damage = 0
                        flog("REG_HIT_RES: Windblade (P%d) penetrated incoming ranged attack (al=%d hit_idx=%d) during heavy!",
                             p_idx, atk_level, hit_idx);
                        suppressed = 1;
                        break;
                    }
                }
            }

            if (p_idx == 0) {
                g_p0_controller = this_pc;
                
                // If P0 is currently executing a heavy attack (g_p0_after_heavy) and a projectile (Ranged=8)
                // hit arrives, DO NOT update P0's LastHitResult with the projectile result!
                // Otherwise MoveEventCondition_HitEvent in the heavy attack donut move will see
                // Flags & Hit != 0 and burst the heavy impact spark in mid-air!
                if (g_p0_after_heavy && atk_level == 8) {
                    flog("REG_HIT_RES: suppressed projectile hitResult on P0 during heavy attack (level=%d, flags=0x%x)",
                         atk_level, flags);
                    suppressed = 1;
                    break;
                }
            } else if (p_idx == 1) {
                g_p1_controller = this_pc;
            }
        });
    }
    if (suppressed) return NULL;
    typedef void* (*fn_reg_hit)(void*, void*, void*);
    return H[186].orig ? ((fn_reg_hit)H[186].orig)(this_pc, hitResult, method) : NULL;
}

// slot 187 (0x00DAD8E4): PlayerAttributes.GetProjectileSpeed(float baseSpeed)
float hook_187(void* self, float baseSpeed, void* method) {
    float spd = baseSpeed;
    if (H[187].orig) {
        typedef float (*fn_proj_spd)(void*, float, void*);
        spd = ((fn_proj_spd)H[187].orig)(self, baseSpeed, method);
    }
    PROTECT({
        if (!self || !obj_ok(self)) break;
        int is_p0 = is_player0_attr(self);
        int pidx = is_p0 ? 0 : 1;
        int is_heavy = skill_is_heavy_attacking(pidx);

        float mult = 1.0f;

        // 1. Bot-specific projectile speed (e.g. Megatron fusion cannon heavy attack)
        float bot_mult = skill_dispatch_projectile_speed(pidx, is_heavy);
        if (bot_mult > 0.0f) {
            mult *= bot_mult;
        }

        // 2. Generic timed ranged speed boost (Prowl SP2, Arcee SP1, etc.)
        uint64_t now_ms = propgo_now_ms();
        if (now_ms < g_ranged_boost_end_ms[pidx] && g_ranged_speed_bonus[pidx] > 0.0f) {
            mult *= (1.0f + g_ranged_speed_bonus[pidx]);
        }

        if (mult != 1.0f) {
            float old_spd = spd;
            spd *= mult;
            static int s_spd_log_cnt = 0;
            if (s_spd_log_cnt++ < 30) {
                flog("PROJ_SPEED_BOOST: P%d proj_speed %.2f -> %.2f (x%.2f, is_heavy=%d)",
                     pidx, old_spd, spd, mult, is_heavy);
            }
        }
    });
    return spd;
}

// ---------------------------------------------------------------------------
// Decoupled Skill Architecture Environment Bridge
// ---------------------------------------------------------------------------
void skill_log(const char* fmt, ...) {
    char buf[1024];
    va_list ap; va_start(ap, fmt); vsnprintf(buf, sizeof buf, fmt, ap); va_end(ap);
    flog("%s", buf);
}

void skill_overlay(const char* fmt, ...) {
    char buf[256];
    va_list ap; va_start(ap, fmt); vsnprintf(buf, sizeof buf, fmt, ap); va_end(ap);
    combat_overlay_push("%s", buf);
}

void skill_hud_banner(const char* text) {
    combat_overlay_show_hud(text);
}

uint64_t skill_now_ms(void) {
    return propgo_now_ms();
}

float skill_random_float(void) {
    static volatile int s_skill_rng_seeded = 0;
    if (!s_skill_rng_seeded) {
        s_skill_rng_seeded = 1;
        struct timespec ts;
        clock_gettime(CLOCK_MONOTONIC, &ts);
        srand((unsigned int)(ts.tv_nsec ^ (uint64_t)ts.tv_sec ^ propgo_now_ms()));
    }
    return ((float)rand()) / (float)RAND_MAX;
}

int skill_is_p0_bc(void* bc) {
    return is_player0_bc(bc);
}

int skill_is_p0_attr(void* attr) {
    return is_player0_attr(attr);
}

int skill_obj_ok(void* ptr) {
    return obj_ok(ptr);
}

int skill_get_p1_buffs_nullified(void) {
    return g_p1_buffs_nullified_this_attack;
}

void skill_set_p1_buffs_nullified(int val) {
    g_p1_buffs_nullified_this_attack = val;
}

void skill_set_time_scale(float scale) {
    if (!g_base) return;
    if (scale < 0.1f) scale = 0.1f;
    if (scale > 2.0f) scale = 2.0f;
    typedef void (*fn_set_ts)(float);
    fn_set_ts set_ts = (fn_set_ts)(g_base + 0x16B6DEC); // UnityEngine.Time.set_timeScale
    if (set_ts) {
        set_ts(scale);
        flog("SKILL_TIME_SCALE: Time.timeScale set to %.2f", scale);
    }
}

void skill_trigger_knockdown_hit_react(int player_index) {
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc) || !g_base || !g_strnew) return;
    PROTECT({
        typedef bool (*fn_switch_state)(void*, void*, void*, void*);
        fn_switch_state switch_st = (fn_switch_state)(g_base + 0xCBF470); // StateMachine.SwitchState(string, object)
        void* st_name = g_strnew("HitReact");
        if (switch_st && st_name) {
            switch_st(pc, st_name, NULL, NULL);
            flog("SKILL_KNOCKDOWN: P%d switched to HitReact (DefaultHitReaction=HeavyBack -> Knockdown/Standup)", player_index);
        }
    });
}

void skill_set_ranged_boost(int player_index, uint64_t duration_ms, float dmg_bonus, float spd_bonus) {
    if (player_index >= 0 && player_index < 2) {
        g_ranged_boost_end_ms[player_index] = propgo_now_ms() + duration_ms;
        g_ranged_damage_bonus[player_index] = dmg_bonus;
        g_ranged_speed_bonus[player_index] = spd_bonus;
    }
}

void skill_set_power_leak(int player_index, uint64_t duration_ms, float step) {
    if (player_index == 1) {
        g_enemy_power_leak_end_ms = propgo_now_ms() + duration_ms;
        g_enemy_power_leak_step = step;
    }
}

void skill_set_power_lock(int target_player_index, uint64_t duration_ms) {
    (void)target_player_index;
    (void)duration_ms;
}

void skill_set_special_lock(int target_player_index, uint64_t duration_ms) {
    if (target_player_index < 0 || target_player_index >= 2 || duration_ms == 0) return;
    uint64_t end = propgo_now_ms() + duration_ms;
    if (end > g_special_lock_end_ms[target_player_index]) {
        g_special_lock_end_ms[target_player_index] = end;
    }
    flog("SKILL_SPECIAL_LOCK: P%d special attacks sealed for %llums",
         target_player_index, (unsigned long long)duration_ms);
}

static volatile uint64_t g_mm_dash_unstoppable_end_ms[2] = {0, 0};
static volatile uint64_t g_mm_dash_start_ms[2] = {0, 0};
static volatile int g_mm_dash_active[2] = {0, 0};

float skill_get_opponent_distance(int player_index) {
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc) && g_base) {
        typedef float (*fn_get_dist)(void*, void*);
        return ((fn_get_dist)(g_base + 0x1175A28))(pc, NULL);
    }
    return 10.0f;
}

int skill_is_in_melee_range(int player_index) {
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc) && g_base) {
        typedef int (*fn_is_melee)(void*, void*);
        return ((fn_is_melee)(g_base + 0x1175078))(pc, NULL);
    }
    return 0;
}

int skill_is_in_combo(int player_index) {
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc)) {
        int l = *(int32_t*)((uintptr_t)pc + 0x1c0);
        int m = *(int32_t*)((uintptr_t)pc + 0x1c4);
        return (l > 0 || m > 0);
    }
    return 0;
}

void skill_consume_buff(int player_index, const char* mod_id, int count);
int skill_has_buff(int player_index, const char* buff_id_substr);

void skill_set_motormaster_dash_unstoppable(int player_index, uint64_t duration_ms) {
    if (player_index >= 0 && player_index < 2) {
        uint64_t now_ms = propgo_now_ms();
        g_mm_dash_start_ms[player_index] = now_ms;
        g_mm_dash_unstoppable_end_ms[player_index] = now_ms + duration_ms;
        g_mm_dash_active[player_index] = 1;
    }
}

void skill_clear_motormaster_dash_unstoppable(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        g_mm_dash_unstoppable_end_ms[player_index] = 0;
        g_mm_dash_start_ms[player_index] = 0;
        g_mm_dash_active[player_index] = 0;
        skill_consume_buff(player_index, "motormaster_dash_unstoppable", 99);
        skill_consume_buff(player_index, "motormaster_dash_unstoppable_vfx", 99);
        if (!skill_has_buff(player_index, "motormaster_sp2_unstoppable")) {
            if (player_index == 0) g_p0_unstoppable_end_ms = 0;
            else g_p1_unstoppable_end_ms = 0;
        }
    }
}

int skill_is_motormaster_dashing_unstoppable(int player_index) {
    if (player_index >= 0 && player_index < 2) {
        if (!g_mm_dash_active[player_index]) return 0;
        uint64_t now_ms = propgo_now_ms();
        return (now_ms < g_mm_dash_unstoppable_end_ms[player_index]);
    }
    return 0;
}

void skill_play_bot_move(int player_index, const char* move_name) {
    if (player_index < 0 || player_index >= 2 || !move_name || !move_name[0]) return;
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc) && g_base && g_strnew) {
        void* seq = *(void**)((char*)pc + 0xA8);
        if (seq && obj_ok(seq)) {
            typedef void (*fn_enter_move)(void*, void*, float, void*);
            void* str_obj = g_strnew(move_name);
            if (str_obj) {
                ((fn_enter_move)(g_base + 0x100C88C))(seq, str_obj, 0.0f, NULL);
                flog("PLAY_BOT_MOVE: P%d EnterMove('%s') executed on seq=%p", player_index, move_name, seq);
            }
        }
    }
}

void skill_stop_bot_move(int player_index, const char* move_name) {
    if (player_index < 0 || player_index >= 2 || !move_name || !move_name[0]) return;
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc) && g_base && g_strnew) {
        void* seq = *(void**)((char*)pc + 0xA8);
        if (seq && obj_ok(seq)) {
            typedef void (*fn_exit_move)(void*, void*, void*);
            void* str_obj = g_strnew(move_name);
            if (str_obj) {
                ((fn_exit_move)(g_base + 0x100C104))(seq, str_obj, NULL);
                flog("STOP_BOT_MOVE: P%d ExitMove('%s') executed on seq=%p", player_index, move_name, seq);
            }
        }
    }
}

void skill_set_unstoppable(int player_index, uint64_t duration_ms) {
    if (player_index < 0 || player_index >= 2) return;
    if (duration_ms == 0) {
        if (player_index == 0) g_p0_unstoppable_end_ms = 0;
        else g_p1_unstoppable_end_ms = 0;
        return;
    }
    uint64_t end = propgo_now_ms() + duration_ms;
    if (player_index == 0) {
        if (end > g_p0_unstoppable_end_ms) g_p0_unstoppable_end_ms = end;
    } else {
        if (end > g_p1_unstoppable_end_ms) g_p1_unstoppable_end_ms = end;
    }
}

int skill_is_unstoppable(int player_index) {
    uint64_t now_ms = propgo_now_ms();
    return (player_index == 0) ? (now_ms < g_p0_unstoppable_end_ms) : (now_ms < g_p1_unstoppable_end_ms);
}

float skill_get_hp_ratio(int player_index) {
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc)) {
        void* attr = *(void**)((char*)pc + 0x80);
        if (attr && obj_ok(attr) && g_base) {
            typedef float (*fn_get_hp)(void*, void*);
            fn_get_hp get_hp = (fn_get_hp)(g_base + 0xDAC660);
            typedef float (*fn_get_max)(void*, void*);
            fn_get_max get_max = (fn_get_max)(g_base + 0xDAC628);
            float cur = get_hp(attr, NULL);
            float max_val = get_max(attr, NULL);
            if (max_val > 0.0f) {
                float r = cur / max_val;
                return (r < 0.0f) ? 0.0f : ((r > 1.0f) ? 1.0f : r);
            }
        }
    }
    return 1.0f;
}

float skill_get_hp(int player_index) {
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc)) {
        void* attr = *(void**)((char*)pc + 0x80);
        if (attr && obj_ok(attr) && g_base) {
            typedef float (*fn_get_hp)(void*, void*);
            fn_get_hp get_hp = (fn_get_hp)(g_base + 0xDAC660);
            return get_hp(attr, NULL);
        }
    }
    return 0.0f;
}

float skill_get_max_hp(int player_index) {
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc)) {
        void* attr = *(void**)((char*)pc + 0x80);
        if (attr && obj_ok(attr) && g_base) {
            typedef float (*fn_get_max)(void*, void*);
            fn_get_max get_max = (fn_get_max)(g_base + 0xDAC628);
            return get_max(attr, NULL);
        }
    }
    return 0.0f;
}

void skill_heal(int player_index, float amount) {
    if (amount <= 0.0f) return;
    if (skill_has_buff(player_index, "repair_block") || skill_has_buff(player_index, "heal_block")) {
        flog("SKILL_HEAL_BLOCKED: Player %d heal %.1f suppressed by repair_block/heal_block", player_index, amount);
        return;
    }
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc)) {
        void* attr = *(void**)((char*)pc + 0x80);
        if (attr && obj_ok(attr) && g_base) {
            typedef float (*fn_get_hp)(void*, void*);
            fn_get_hp get_hp = (fn_get_hp)(g_base + 0xDAC660);
            typedef float (*fn_get_max)(void*, void*);
            fn_get_max get_max = (fn_get_max)(g_base + 0xDAC628);
            typedef void (*fn_set_norm)(void*, float, void*);
            fn_set_norm set_norm = (fn_set_norm)(g_base + 0xDAC6B0);
            float cur = get_hp(attr, NULL);
            float max_val = get_max(attr, NULL);
            if (max_val > 0.0f) {
                float next_hp = cur + amount;
                if (next_hp > max_val) next_hp = max_val;
                set_norm(attr, next_hp / max_val, NULL);

                // 驱动角色头顶绿色治疗跳字 (FloatingText_BuffEffect.Play @ 0x00DC7D18, style 6 = Healing)
                typedef void (*fn_play_float)(float value, void* pc, int32_t style, void* method);
                fn_play_float play_float = (fn_play_float)(g_base + 0x00DC7D18);
                play_float(amount, pc, 6, NULL);

                // 战斗统计缓存 (PlayerController.IncrementCachedValue("_fth", amount)):
                if (g_strnew) {
                    typedef void (*fn_inc_cached)(void*, void*, float, void*);
                    fn_inc_cached inc_cached = (fn_inc_cached)(g_base + 0x01173B14);
                    void* fth_key = g_strnew("_fth");
                    if (fth_key) {
                        inc_cached(pc, fth_key, amount, NULL);
                    }
                }

                combat_overlay_push("%s +%.0f HP (回血/吸血)", player_index == 0 ? "P0" : "P1", amount);
                flog("SKILL_HEAL: Player %d healed +%.1f (HP: %.1f -> %.1f / %.1f)", player_index, amount, cur, next_hp, max_val);
            }
        }
    }
}

void skill_add_mana(int player_index, float norm_mana) {
    if (player_index >= 0 && player_index < 2) {
        const char* bid = (player_index == 0) ? g_p0_bot_id : g_p1_bot_id;
        if (norm_mana < 0.0f && bid && strstr(bid, "cheetor") != NULL) {
            flog("SKILL_ADD_MANA: Blocked mana drain (%.2f) on Cheetor P%d", norm_mana, player_index);
            return;
        }
    }
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc)) {
        void* attr = *(void**)((char*)pc + 0x80);
        if (attr && obj_ok(attr) && g_base) {
            typedef float (*fn_get_norm_mana)(void*, void*);
            fn_get_norm_mana get_mana = (fn_get_norm_mana)(g_base + 0xDAC720);
            typedef void (*fn_set_norm_mana)(void*, float, void*);
            fn_set_norm_mana set_mana = (fn_set_norm_mana)(g_base + 0xDAC73C);
            float cur = get_mana(attr, NULL);
            float next_mana = cur + (norm_mana / 3.0f);
            if (next_mana > 1.0f) next_mana = 1.0f;
            if (next_mana < 0.0f) next_mana = 0.0f;
            set_mana(attr, next_mana, NULL);
#ifdef TFTF_AUTOTEST
            if (fabsf(norm_mana) >= 0.01f) {
#else
            if (fabsf(norm_mana) >= 0.1f) {
#endif
                flog("SKILL_ADD_MANA: Player %d mana +%.2f (Mana: %.2f -> %.2f)", player_index, norm_mana, cur * 3.0f, next_mana * 3.0f);
            }
        }
    }
}


void skill_set_mana(int player_index, float norm_mana) {
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc)) {
        void* attr = *(void**)((char*)pc + 0x80);
        if (attr && obj_ok(attr) && g_base) {
            typedef void (*fn_set_norm_mana)(void*, float, void*);
            fn_set_norm_mana set_mana = (fn_set_norm_mana)(g_base + 0xDAC73C);
            float target = norm_mana / 3.0f;
            if (target > 1.0f) target = 1.0f;
            if (target < 0.0f) target = 0.0f;
            set_mana(attr, target, NULL);
        }
    }
}

void skill_set_hp_ratio(int player_index, float ratio) {
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc)) {
        void* attr = *(void**)((char*)pc + 0x80);
        if (attr && obj_ok(attr) && g_base) {
            typedef void (*fn_set_norm)(void*, float, void*);
            fn_set_norm set_norm = (fn_set_norm)(g_base + 0xDAC6B0);
            float target = ratio;
            if (target > 1.0f) target = 1.0f;
            if (target < 0.01f) target = 0.01f;
            set_norm(attr, target, NULL);
        }
    }
}

const char* skill_get_bot_id(int player_index) {
    if (player_index == 0) return g_p0_bot_id;
    if (player_index == 1) return g_p1_bot_id;
    return "";
}

int skill_get_bot_class(int player_index) {
    if (player_index < 0 || player_index >= 2) return 0;
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc) && g_base) {
        void* attr = *(void**)((char*)pc + 0x80);
        if (attr && obj_ok(attr)) {
            typedef int32_t (*fn_get_class)(void*, void*);
            int32_t cls = 0;
            PROTECT({
                cls = ((fn_get_class)(g_base + 0xDAC608))(attr, NULL);
            });
            if (cls != 0) return cls;
        }
    }
    const char* bid = skill_get_bot_id(player_index);
    if (bid && bid[0]) {
        for (int i = 0; i < NUM_ENEMY_STATS; i++) {
            if (strcmp(ENEMY_STATS[i].id, bid) == 0 && ENEMY_STATS[i].klass) {
                const char* k = ENEMY_STATS[i].klass;
                if (strcmp(k, "braw") == 0) return BOT_CLASS_BRAW;
                if (strcmp(k, "tact") == 0) return BOT_CLASS_TACT;
                if (strcmp(k, "scou") == 0) return BOT_CLASS_SCOU;
                if (strcmp(k, "demo") == 0) return BOT_CLASS_DEMO;
                if (strcmp(k, "warr") == 0) return BOT_CLASS_WARR;
                if (strcmp(k, "tech") == 0) return BOT_CLASS_TECH;
            }
        }
    }
    return 0;
}

const char* skill_get_bot_faction(int player_index) {
    const char* bid = skill_get_bot_id(player_index);
    if (bid && bid[0]) {
        for (int i = 0; i < NUM_ENEMY_STATS; i++) {
            if (strcmp(ENEMY_STATS[i].id, bid) == 0 && ENEMY_STATS[i].faction) {
                return ENEMY_STATS[i].faction;
            }
        }
    }
    return "";
}

float skill_get_mana(int player_index) {
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc)) {
        void* attr = *(void**)((char*)pc + 0x80);
        if (attr && obj_ok(attr) && g_base) {
            typedef float (*fn_get_norm_mana)(void*, void*);
            fn_get_norm_mana get_mana = (fn_get_norm_mana)(g_base + 0xDAC720);
            return get_mana(attr, NULL) * 3.0f;
        }
    }
    return 0.0f;
}

float skill_get_attack(int player_index) {
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc)) {
        void* attr = *(void**)((char*)pc + 0x80);
        if (attr && obj_ok(attr) && g_base) {
            typedef float (*fn_get_atk)(void*, void*);
            fn_get_atk get_atk = (fn_get_atk)(g_base + 0xDAC774);
            float atk = get_atk(attr, NULL);
            if (atk > 0.0f) return atk;
        }
    }
    const char* bid = (player_index == 0) ? g_p0_bot_id : g_p1_bot_id;
    if (bid && bid[0]) {
        float calc_atk = 0.0f;
        calc_enemy_stats_all(bid, 5, 50, NULL, &calc_atk, NULL, NULL, NULL);
        if (calc_atk > 0.0f) return calc_atk;
    }
    return 2000.0f;
}

void skill_deal_damage(int target_player_index, float damage) {
    if (damage <= 0.0f) return;
    void* pc = (target_player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc)) {
        void* attr = *(void**)((char*)pc + 0x80);
        if (attr && obj_ok(attr) && g_base) {
            PROTECT({
                typedef float (*fn_get_hp)(void*, void*);
                fn_get_hp get_hp = (fn_get_hp)(g_base + 0xDAC660);
                typedef float (*fn_get_max)(void*, void*);
                fn_get_max get_max = (fn_get_max)(g_base + 0xDAC628);
                typedef void (*fn_set_norm)(void*, float, void*);
                fn_set_norm set_norm = (fn_set_norm)(g_base + 0xDAC6B0);
                float cur = get_hp(attr, NULL);
                float max_val = get_max(attr, NULL);
                if (max_val > 0.0f) {
                    float min_hp = (target_player_index == 1 && autotest_is_dummy_invincible()) ? 200.0f : 0.0f;
                    if (min_hp > max_val) min_hp = max_val;
                    float next_hp = cur - damage;
                    if (next_hp < min_hp) next_hp = min_hp;
                    set_norm(attr, next_hp / max_val, NULL);

                    // 驱动角色头顶红色伤害跳字 (FloatingText_BuffEffect.Play @ 0x00DC7D18, style 7 = Damage)
                    typedef void (*fn_play_float)(float value, void* pc, int32_t style, void* method);
                    fn_play_float play_float = (fn_play_float)(g_base + 0x00DC7D18);
                    play_float(damage, pc, 7, NULL);

                    // 战斗统计缓存 (PlayerController.IncrementCachedValue("_ftd", damage))
                    if (g_strnew) {
                        typedef void (*fn_inc_cached)(void*, void*, float, void*);
                        fn_inc_cached inc_cached = (fn_inc_cached)(g_base + 0x01173B14);
                        void* ftd_key = g_strnew("_ftd");
                        if (ftd_key) {
                            inc_cached(pc, ftd_key, damage, NULL);
                        }
                    }

                    combat_overlay_push("%s -%.0f (招架反伤)", target_player_index == 0 ? "P0" : "P1", damage);
                    flog("SKILL_DEAL_DAMAGE: Player %d took -%.1f reflected damage (HP: %.1f -> %.1f / %.1f)",
                         target_player_index, damage, cur, next_hp, max_val);
                }
            });
        }
    }
}

void skill_stun_player(int target_player_index, float duration_s) {
    if (duration_s <= 0.0f) return;
    void* pc = (target_player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc) && g_base) {
        typedef void (*fn_apply_hit_stun)(void*, float, void*);
        fn_apply_hit_stun apply_hit_stun = (fn_apply_hit_stun)(g_base + 0x1179730);
        apply_hit_stun(pc, duration_s, NULL);
        combat_overlay_push("%s 眩晕 %.1f秒！", target_player_index == 0 ? "P0" : "P1", duration_s);
        flog("SKILL_STUN: Player %d stunned for %.1fs via ApplyHitStun(0x1179730)", target_player_index, duration_s);
    }
}

void skill_interrupt_special(int target_player_index, float stun_duration_s) {
    if (target_player_index < 0 || target_player_index >= 2 || !g_base) return;
    void* pc = (target_player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return;
    PROTECT({
        void* seq = *(void**)((char*)pc + 0xA8);
        if (seq && obj_ok(seq)) {
            typedef void (*fn_seq_interrupt)(void*, void*);
            ((fn_seq_interrupt)(g_base + 0x100CB20))(seq, NULL);
            flog("SKILL_INTERRUPT_SPECIAL: P%d MoveSequencer.Interrupt(0x100CB20) executed", target_player_index);
        }
    });
    if (stun_duration_s > 0.0f) {
        skill_stun_player(target_player_index, stun_duration_s);
    }
}

int skill_refresh_target_debuffs(int target_player_index) {
    if (target_player_index < 0 || target_player_index >= 2 || !g_base) return 0;
    void* pc = (target_player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0;
    void* bc = *(void**)((char*)pc + 0x88);
    if (!bc || !obj_ok(bc)) return 0;
    int refreshed = 0;
    PROTECT({
        // BuffsController.RefreshBuffs(BuffModTypes modType = 2 (debuff), int numBuffsToRefresh = -1) @ 0xEEED6C
        typedef bool (*fn_refresh_mod)(void*, int32_t, int32_t, void*);
        fn_refresh_mod refresh_mod = (fn_refresh_mod)(g_base + 0xEEED6C);
        refreshed = refresh_mod(bc, 2, -1, NULL) ? 1 : 0;
        flog("SKILL_REFRESH_DEBUFFS: P%d RefreshBuffs(debuff, -1) -> %d", target_player_index, refreshed);
    });
    return refreshed;
}

int skill_accelerate_dots(int player_index, float accel_pct) {
    if (player_index < 0 || player_index >= 2 || accel_pct <= 0.0f || !g_base) return 0;
    if (accel_pct > 0.95f) accel_pct = 0.95f;
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0;
    void* bc = *(void**)((char*)pc + 0x88);
    if (!bc || !obj_ok(bc)) return 0;
    int count = 0;
    PROTECT({
        void* list = *(void**)((char*)bc + 0x40);
        if (!list || !obj_ok(list)) list = *(void**)((char*)bc + 0x20);
        if (list && obj_ok(list)) {
            void* items = *(void**)((char*)list + 0x10);
            int32_t size = *(int32_t*)((char*)list + 0x18);
            void* ref_del = *(void**)((char*)bc + 0x30); // BuffRefreshed delegate
            typedef void (*fn_action_buff_invoke)(void*, void*, void*);
            fn_action_buff_invoke del_inv = (fn_action_buff_invoke)(g_base + 0x01539C40);
            if (items && obj_ok(items) && size > 0 && size < 128) {
                for (int i = 0; i < size; i++) {
                    void* buff = *(void**)((char*)items + 0x20 + i * 8);
                    if (!buff || !obj_ok(buff)) continue;
                    if (*(uint8_t*)((char*)buff + 0x6C)) continue; // _isStopped
                    void* bt_obj = *(void**)((char*)buff + 0x10);  // _buffType
                    char bt[64] = {0};
                    if (bt_obj && obj_ok(bt_obj)) read_str(bt_obj, bt, sizeof(bt));
                    if (strncmp(bt, "dmg_", 4) != 0 && strcmp(bt, "acid") != 0) continue;
                    float dur = *(float*)((char*)buff + 0x48);
                    float elapsed = *(float*)((char*)buff + 0x50);
                    if (dur > 0.0f && elapsed < dur) {
                        float rem = dur - elapsed;
                        *(float*)((char*)buff + 0x50) = elapsed + rem * accel_pct;
                        if (ref_del && obj_ok(ref_del) && del_inv) {
                            del_inv(ref_del, buff, NULL);
                        }
                        count++;
                    }
                }
            }
        }
        if (count > 0) {
            flog("SKILL_ACCEL_DOTS: P%d accelerated %d DOT buff(s) by %.0f%%", player_index, count, accel_pct * 100.0f);
        }
    });
    return count;
}

int skill_modify_active_dots(int player_index, float dmg_mult, float rem_dur_mult) {
    if (player_index < 0 || player_index >= 2 || !g_base) return 0;
    if (dmg_mult < 0.0f) dmg_mult = 0.0f;
    if (rem_dur_mult <= 0.0f) rem_dur_mult = 1.0f;
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0;
    void* bc = *(void**)((char*)pc + 0x88);
    if (!bc || !obj_ok(bc)) return 0;
    static struct {
        void* buff;
        float mod_dur;
        float mod_elapsed;
    } s_dot_scaled[32];
    static int s_dot_scaled_next = 0;
    int count = 0;
    PROTECT({
        void* list = *(void**)((char*)bc + 0x40);
        if (!list || !obj_ok(list)) list = *(void**)((char*)bc + 0x20);
        if (list && obj_ok(list)) {
            void* items = *(void**)((char*)list + 0x10);
            int32_t size = *(int32_t*)((char*)list + 0x18);
            void* ref_del = *(void**)((char*)bc + 0x30); // BuffRefreshed delegate
            typedef void (*fn_action_buff_invoke)(void*, void*, void*);
            fn_action_buff_invoke del_inv = (fn_action_buff_invoke)(g_base + 0x01539C40);
            if (items && obj_ok(items) && size > 0 && size < 128) {
                for (int i = 0; i < size; i++) {
                    void* buff = *(void**)((char*)items + 0x20 + i * 8);
                    if (!buff || !obj_ok(buff)) continue;
                    if (*(uint8_t*)((char*)buff + 0x6C)) continue; // _isStopped
                    void* bt_obj = *(void**)((char*)buff + 0x10);  // _buffType
                    char bt[64] = {0};
                    if (bt_obj && obj_ok(bt_obj)) read_str(bt_obj, bt, sizeof(bt));
                    if (strncmp(bt, "dmg_", 4) != 0 && strcmp(bt, "acid") != 0) continue;
                    float dur = *(float*)((char*)buff + 0x48);
                    float elapsed = *(float*)((char*)buff + 0x50);
                    if (dur <= 0.0f || elapsed >= dur) continue;
                    // Guard against re-scaling the exact same extended DoT instance (works even when applied with overrideDuration)
                    if (rem_dur_mult > 1.05f) {
                        int already_scaled = 0;
                        for (int k = 0; k < 32; k++) {
                            if (s_dot_scaled[k].buff == buff) {
                                float dd = dur - s_dot_scaled[k].mod_dur;
                                if (dd < 0.0f) dd = -dd;
                                if (dd < 0.05f && elapsed >= s_dot_scaled[k].mod_elapsed) {
                                    already_scaled = 1;
                                    break;
                                }
                            }
                        }
                        if (already_scaled) continue;
                    }
                    *(float*)((char*)buff + 0x40) *= dmg_mult; // _originalModifier
                    *(float*)((char*)buff + 0x44) *= dmg_mult; // _amount
                    float rem = dur - elapsed;
                    float new_dur = elapsed + rem * rem_dur_mult;
                    *(float*)((char*)buff + 0x48) = new_dur;
                    if (rem_dur_mult > 1.05f) {
                        int slot = -1;
                        for (int k = 0; k < 32; k++) {
                            if (s_dot_scaled[k].buff == buff) { slot = k; break; }
                        }
                        if (slot < 0) {
                            slot = s_dot_scaled_next;
                            s_dot_scaled_next = (s_dot_scaled_next + 1) % 32;
                        }
                        s_dot_scaled[slot].buff = buff;
                        s_dot_scaled[slot].mod_dur = new_dur;
                        s_dot_scaled[slot].mod_elapsed = elapsed;
                    }
                    if (ref_del && obj_ok(ref_del) && del_inv) {
                        del_inv(ref_del, buff, NULL);
                    }
                    count++;
                }
            }
        }
        if (count > 0) {
            flog("SKILL_MODIFY_DOTS: P%d modified %d DOT buff(s) (dmg_mult=%.3f, rem_dur_mult=%.2f)",
                 player_index, count, dmg_mult, rem_dur_mult);
        }
    });
    return count;
}

uint64_t skill_get_block_enter_ms(int player_index) {
    return (player_index == 0) ? g_p0_block_enter_ms : g_p1_block_enter_ms;
}

void skill_apply_buff_dur(int player_index, const char* mod_id, float override_dur) {
    if (!mod_id || !g_base) return;
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return;
    void* bc = *(void**)((char*)pc + 0x88);
    if (!bc || !obj_ok(bc)) return;

    // 1. Direct apply if StatModifier pointer was cached in s_sm_cache
    void* sm = skill_cache_find_sm(player_index, mod_id);

    if (sm && obj_ok(sm)) {
        PROTECT({
            fn_apply_statmod_buff apply_buff = (fn_apply_statmod_buff)(g_base + 0x00EEFB44);
            apply_buff(bc, bc, sm, 1, override_dur > 0.0f ? 1 : 0, override_dur, NULL);
            flog("SKILL_APPLY_BUFF_DUR: Direct ApplyBuff for '%s' on P%d (dur=%.2f)", mod_id, player_index, override_dur);
        });
        return;
    }

    // 2. Dynamic resolution via StatModifierController.GetStatModifier(string) @ 0x00CCEEE0
    PROTECT({
        typedef void* (*fn_get_statmod)(void* smc, void* id_str, void* method);
        fn_get_statmod get_sm = (fn_get_statmod)(g_base + 0x00CCEEE0);
        fn_apply_statmod_buff apply_buff = (fn_apply_statmod_buff)(g_base + 0x00EEFB44);

        int opp_idx = 1 - player_index;
        void* opp_pc = (opp_idx == 0) ? g_p0_controller : g_p1_controller;
        void* opp_bc = (opp_pc && obj_ok(opp_pc)) ? *(void**)((char*)opp_pc + 0x88) : NULL;

        void* smc_self = *(void**)((char*)bc + 0xA8);
        void* smc_opp = (opp_bc && obj_ok(opp_bc)) ? *(void**)((char*)opp_bc + 0xA8) : NULL;

        void* sm_self = NULL;
        void* sm_opp = NULL;
        int32_t self_tt = 1;
        int32_t opp_tt = 1;

        if (g_strnew && get_sm) {
            void* id_str = g_strnew(mod_id);
            if (id_str) {
                if (smc_self && obj_ok(smc_self)) {
                    sm_self = get_sm(smc_self, id_str, NULL);
                    if (sm_self && obj_ok(sm_self)) {
                        void* bcg_sm = *(void**)((char*)sm_self + 0x18);
                        self_tt = (bcg_sm && obj_ok(bcg_sm)) ? *(int32_t*)((char*)bcg_sm + 0x48) : 1;
                    }
                }
                if (smc_opp && obj_ok(smc_opp)) {
                    sm_opp = get_sm(smc_opp, id_str, NULL);
                    if (sm_opp && obj_ok(sm_opp)) {
                        void* bcg_sm = *(void**)((char*)sm_opp + 0x18);
                        opp_tt = (bcg_sm && obj_ok(bcg_sm)) ? *(int32_t*)((char*)bcg_sm + 0x48) : 1;
                    }
                }
            }
        }

        // Select the StatModifier whose baked BuffEffect target matches player_index (bc):
        // - self SMC binds Effect to player_index only when target_type != opponent (2)
        // - opp SMC binds Effect to player_index only when target_type == opponent (2)
        void* found_sm = NULL;
        void* applicant_bc = bc;
        int32_t target_type = 1;

        if (sm_self && obj_ok(sm_self) && self_tt != 2) {
            found_sm = sm_self;
            applicant_bc = bc;
            target_type = self_tt;
        } else if (sm_opp && obj_ok(sm_opp) && opp_tt == 2) {
            found_sm = sm_opp;
            applicant_bc = (opp_bc && obj_ok(opp_bc)) ? opp_bc : bc;
            target_type = opp_tt;
        } else if (sm_self && obj_ok(sm_self)) {
            found_sm = sm_self;
            applicant_bc = (self_tt == 2 && opp_bc && obj_ok(opp_bc)) ? opp_bc : bc;
            target_type = self_tt;
        } else if (sm_opp && obj_ok(sm_opp)) {
            found_sm = sm_opp;
            applicant_bc = (opp_tt == 2 && opp_bc && obj_ok(opp_bc)) ? opp_bc : bc;
            target_type = opp_tt;
        }

        if (found_sm && obj_ok(found_sm) && apply_buff) {
            apply_buff(bc, applicant_bc, found_sm, 1, override_dur > 0.0f ? 1 : 0, override_dur, NULL);
            flog("SKILL_APPLY_BUFF: Applied '%s' to P%d (target_type=%d, applicant=%s, sm=%p, dur=%.2f)",
                 mod_id, player_index, target_type, (applicant_bc == bc) ? "self" : "opp", found_sm, override_dur);
            return;
        }

        // 3. Fallback to SMC.ApplyStatModifier
        if (smc_self && obj_ok(smc_self) && g_strnew) {
            void* id_str = g_strnew(mod_id);
            if (id_str) {
                typedef void (*fn_apply_sm)(void* smc, void* id_str, int32_t updateAttr, int32_t useOverrideDur, float overrideDur, void* method);
                fn_apply_sm apply_sm = (fn_apply_sm)(g_base + 0x00CCF67C);
                apply_sm(smc_self, id_str, 1, override_dur > 0.0f ? 1 : 0, override_dur, NULL);
                flog("SKILL_APPLY_BUFF: Fallback SMC.ApplyStatModifier for '%s' on P%d", mod_id, player_index);
            }
        }
    });
}

void skill_apply_buff(int player_index, const char* mod_id) {
    skill_apply_buff_dur(player_index, mod_id, -1.0f);
}

int skill_has_buff(int player_index, const char* buff_id_substr) {
    if (!buff_id_substr || !g_base) return 0;
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0;
    void* bc = *(void**)((char*)pc + 0x88);
    if (!bc || !obj_ok(bc)) return 0;

    int found = 0;
    PROTECT({
        void* list = *(void**)((char*)bc + 0x40);
        if (!list || !obj_ok(list)) list = *(void**)((char*)bc + 0x20);
        if (list && obj_ok(list)) {
            void* items = *(void**)((char*)list + 0x10);
            int32_t size = *(int32_t*)((char*)list + 0x18);
            if (items && obj_ok(items) && size > 0 && size < 128) {
                for (int i = 0; i < size; i++) {
                    void* buff = *(void**)((char*)items + 0x20 + i * 8);
                    if (!buff || !obj_ok(buff)) continue;
                    bool is_stopped = *(uint8_t*)((char*)buff + 0x6C);
                    if (is_stopped) continue;
                    void* id_str_obj = *(void**)((char*)buff + 0x28);
                    char b_id[64] = {0};
                    if (id_str_obj && obj_ok(id_str_obj)) read_str(id_str_obj, b_id, sizeof(b_id));
                    if (strstr(b_id, buff_id_substr) != NULL) {
                        found = 1;
                        break;
                    }
                }
            }
        }
    });
    return found;
}

int skill_count_buffs(int player_index, const char* buff_id_substr) {
    if (!buff_id_substr || !g_base) return 0;
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0;
    void* bc = *(void**)((char*)pc + 0x88);
    if (!bc || !obj_ok(bc)) return 0;

    int count = 0;
    PROTECT({
        void* list = *(void**)((char*)bc + 0x40);
        if (!list || !obj_ok(list)) list = *(void**)((char*)bc + 0x20);
        if (list && obj_ok(list)) {
            void* items = *(void**)((char*)list + 0x10);
            int32_t size = *(int32_t*)((char*)list + 0x18);
            if (items && obj_ok(items) && size > 0 && size < 128) {
                for (int i = 0; i < size; i++) {
                    void* buff = *(void**)((char*)items + 0x20 + i * 8);
                    if (!buff || !obj_ok(buff)) continue;
                    bool is_stopped = *(uint8_t*)((char*)buff + 0x6C);
                    if (is_stopped) continue;
                    void* id_str_obj = *(void**)((char*)buff + 0x28);
                    char b_id[64] = {0};
                    if (id_str_obj && obj_ok(id_str_obj)) read_str(id_str_obj, b_id, sizeof(b_id));
                    if (strstr(b_id, buff_id_substr) != NULL) {
                        count++;
                    }
                }
            }
        }
    });
    return count;
}

void skill_consume_buff(int player_index, const char* mod_id, int count) {
    if (!mod_id || !g_base || !g_strnew) return;
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return;
    void* bc = *(void**)((char*)pc + 0x88);
    if (!bc || !obj_ok(bc)) return;

    PROTECT({
        expire_charge_buffs_count(pc, bc, mod_id, count > 0 ? count : 1);
        flog("SKILL_CONSUME_BUFF: Consumed %d stack(s) matching '%s' on P%d",
             count > 0 ? count : 1, mod_id, player_index);
    });
}

int skill_is_heavy_attacking(int player_index) {
    if (!g_base) return 0;
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0;
    int is_heavy = 0;
    PROTECT({
        // 1. Check real-time state machine: pc + 0x48 is StateMachine._state
        void* cur_state = *(void**)((char*)pc + 0x48);
        if (cur_state && obj_ok(cur_state)) {
            void* sname_obj = *(void**)((char*)cur_state + 0x10);
            if (sname_obj && obj_ok(sname_obj)) {
                char sname[32] = {0};
                read_str(sname_obj, sname, sizeof(sname));
                if (strcmp(sname, "HeavyAttack") == 0 || strcmp(sname, "HeavyCharge") == 0) {
                    is_heavy = 1;
                }
            }
        }
        // 2. Also check g_p0_after_heavy flag for P0
        if (!is_heavy && player_index == 0 && g_p0_after_heavy) {
            is_heavy = 1;
        }
    });
    return is_heavy;
}

int skill_is_hitreacting(int player_index) {
    if (!g_base) return 0;
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0;
    int in_hr = 0;
    PROTECT({
        void* cur_state = *(void**)((char*)pc + 0x48);
        if (cur_state && obj_ok(cur_state)) {
            void* sname_obj = *(void**)((char*)cur_state + 0x10);
            if (sname_obj && obj_ok(sname_obj)) {
                char sname[32] = {0};
                read_str(sname_obj, sname, sizeof(sname));
                if (strcmp(sname, "HitReact") == 0) {
                    in_hr = 1;
                }
            }
        }
    });
    return in_hr;
}

int skill_is_current_hit_last(void) {
    return (s_current_hit_is_last != 0) ? 1 : 0;
}

int skill_get_current_hit_index(void) {
    return s_last_hit_index;
}

int skill_is_special_attacking(int player_index) {
    if (!g_base) return 0;
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0;
    int is_special = 0;
    PROTECT({
        // 1. Check real-time state machine: pc + 0x48 is StateMachine._state
        void* cur_state = *(void**)((char*)pc + 0x48);
        if (cur_state && obj_ok(cur_state)) {
            void* sname_obj = *(void**)((char*)cur_state + 0x10);
            if (sname_obj && obj_ok(sname_obj)) {
                char sname[32] = {0};
                read_str(sname_obj, sname, sizeof(sname));
                if (strcmp(sname, "SpecialAttack") == 0 || strcmp(sname, "CinematicSpecial") == 0) {
                    is_special = 1;
                }
            }
        }
        // 2. Also check PlayerController.get_IsSpecialAttacking
        if (!is_special) {
            typedef bool (*fn_is_sp)(void*, void*);
            fn_is_sp is_sp = (fn_is_sp)(g_base + 0x01173F0C); // PlayerController.get_IsSpecialAttacking
            if (is_sp && is_sp(pc, NULL)) {
                is_special = 1;
            }
        }
    });
    return is_special;
}

int skill_fuse_target_debuffs(int target_player_index) {
    if (!g_base) return 0;
    void* pc = (target_player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0;
    void* bc = *(void**)((char*)pc + 0x88);
    if (!bc || !obj_ok(bc)) return 0;

    int fused_count = 0;
    PROTECT({
        void* list = *(void**)((char*)bc + 0x40);
        if (!list || !obj_ok(list)) {
            list = *(void**)((char*)bc + 0x20);
        }
        if (list && obj_ok(list)) {
            void* items = *(void**)((char*)list + 0x10);
            int32_t size = *(int32_t*)((char*)list + 0x18);
            if (items && obj_ok(items) && size > 0 && size < 128) {
                // 预扫描：收集目标身上已存在的永久（已融合）减益 ID，确保每种减益（破甲/减攻/震击等）最多只融合 1 层
                char perm_ids[32][64];
                int perm_cnt = 0;
                for (int i = 0; i < size; i++) {
                    void* buff = *(void**)((char*)items + 0x20 + i * 8);
                    if (!buff || !obj_ok(buff)) continue;
                    if (*(uint8_t*)((char*)buff + 0x6C)) continue;
                    float dur = *(float*)((char*)buff + 0x48);
                    if (dur >= 0.0f) continue;
                    void* id_str_obj = *(void**)((char*)buff + 0x28);
                    char b_id[64] = {0};
                    if (id_str_obj && obj_ok(id_str_obj)) read_str(id_str_obj, b_id, sizeof(b_id));
                    if (!b_id[0]) continue;
                    int dup = 0;
                    for (int k = 0; k < perm_cnt; k++) {
                        if (strcmp(perm_ids[k], b_id) == 0) { dup = 1; break; }
                    }
                    if (!dup && perm_cnt < 32) {
                        strncpy(perm_ids[perm_cnt], b_id, 63);
                        perm_ids[perm_cnt][63] = '\0';
                        perm_cnt++;
                    }
                }

                for (int i = 0; i < size; i++) {
                    void* buff = *(void**)((char*)items + 0x20 + i * 8);
                    if (!buff || !obj_ok(buff)) continue;

                    bool is_stopped = *(uint8_t*)((char*)buff + 0x6C);
                    if (is_stopped) continue;

                    int32_t mod_type = *(int32_t*)((char*)buff + 0x18);
                    float dur = *(float*)((char*)buff + 0x48);

                    void* id_str_obj = *(void**)((char*)buff + 0x28);
                    char b_id[64] = {0};
                    if (id_str_obj && obj_ok(id_str_obj)) read_str(id_str_obj, b_id, sizeof(b_id));

                    // 1. 严格排除游戏底层机制修饰器 (如受击硬直/击倒硬直 gp_hit_stun、眩晕 stun 等)
                    // 严防击倒受击硬直被永久化导致对手趴地不起
                    if (strstr(b_id, "gp_") != NULL || strstr(b_id, "stun") != NULL) {
                        continue;
                    }

                    // 2. 判定是否为合法的战斗状态减益 (Debuff)
                    int is_debuff = (mod_type == 2);
                    if (!is_debuff) {
                        if (strstr(b_id, "megatron_") != NULL ||
                            strstr(b_id, "debuff") != NULL ||
                            strstr(b_id, "armor_break") != NULL ||
                            strstr(b_id, "shock") != NULL ||
                            strstr(b_id, "bleed") != NULL ||
                            strstr(b_id, "leak") != NULL ||
                            strstr(b_id, "burn") != NULL ||
                            strstr(b_id, "weakness") != NULL) {
                            is_debuff = 1;
                        }
                    }

                    if (is_debuff && dur > 0.0f) {
                        // 每种减益最多只能融合 1 层，已存在永久层时后续限时层保持倒计时不融合
                        int already_fused = 0;
                        for (int k = 0; k < perm_cnt; k++) {
                            if (strcmp(perm_ids[k], b_id) == 0) {
                                already_fused = 1;
                                break;
                            }
                        }
                        if (already_fused) {
                            flog("SKILL_FUSE: Skipped '%s' on P%d (already has 1 permanent fused stack, keeping timed)",
                                 b_id, target_player_index);
                            continue;
                        }

                        float orig_dur = *(float*)((char*)buff + 0x4C);
                        if (orig_dur <= 0.0f) orig_dur = dur;

                        // 3. 针对持续伤害类 DOT (dmg_shock, dmg_bleed, dmg_burn):
                        // 引擎底层的 BuffUtils.CalculateTickPercentage 计算公式：
                        // 当 IsIndefinite (duration < 0) 时，单跳系数为 tickInterval / 0.5f (= 1.0f)。
                        // 原始 duration > 0 时单跳系数为 tickInterval / orig_dur。
                        // 因此固化为永久时，必须将总伤害 _amount 折算为每半秒的单跳伤害，
                        // 否则每 0.5 秒都会造成全额 20 秒总伤害 (每次掉上万血导致秒杀)！
                        if (strstr(b_id, "shock") != NULL ||
                            strstr(b_id, "bleed") != NULL ||
                            strstr(b_id, "burn") != NULL ||
                            strstr(b_id, "leak") != NULL) {
                            float total_amt = *(float*)((char*)buff + 0x44);
                            if (orig_dur > 0.5f && total_amt > 0.0f) {
                                float tick_amt = total_amt * (0.5f / orig_dur);
                                *(float*)((char*)buff + 0x40) = tick_amt; // _originalModifier
                                *(float*)((char*)buff + 0x44) = tick_amt; // _amount
                                flog("SKILL_FUSE: Scaled DOT '%s' total %.1f -> per-tick %.2f (dur=%.1f)",
                                     b_id, total_amt, tick_amt, orig_dur);
                            }
                        }

                        *(float*)((char*)buff + 0x48) = -1.0f; // _duration
                        *(float*)((char*)buff + 0x4C) = -1.0f; // _originalDuration
                        *(float*)((char*)buff + 0x50) = 0.0f;  // _time
                        *(float*)((char*)buff + 0x54) = 0.0f;  // _lastTickTime
                        if (b_id[0] && perm_cnt < 32) {
                            strncpy(perm_ids[perm_cnt], b_id, 63);
                            perm_ids[perm_cnt][63] = '\0';
                            perm_cnt++;
                        }
                        fused_count++;
                        flog("SKILL_FUSE: Fused debuff '%s' on P%d to PERMANENT (-1.0s)", b_id, target_player_index);
                    }
                }
            }
        }
    });

    return fused_count;
}

int skill_get_prowl_melee_stacks(int player_index) {
    uint64_t now_ms = propgo_now_ms();
    if (player_index == 0) {
        if (now_ms < g_p0_prowl_melee_buff_end_ms) return g_p0_prowl_melee_buff_stacks;
    } else if (player_index == 1) {
        if (now_ms < g_p1_prowl_melee_buff_end_ms) return g_p1_prowl_melee_buff_stacks;
    }
    return 0;
}

int skill_prowl_is_charging(int player_index) {
    return prowl_is_charging(player_index == 0 ? 1 : 0);
}

void skill_prowl_finish_charge(int player_index, const char* reason) {
    prowl_finish_charge(player_index == 0 ? 1 : 0, reason);
}

int skill_is_attacking(int player_index) {
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc) && g_base) {
        typedef int (*fn_is_atk)(void*, void*);
        return ((fn_is_atk)(g_base + 0x11752C8))(pc, NULL);
    }
    return 0;
}

int skill_is_melee_attacking(int player_index) {
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (pc && obj_ok(pc) && g_base) {
        typedef int (*fn_is_melee_atk)(void*, void*);
        return ((fn_is_melee_atk)(g_base + 0x11753C8))(pc, NULL);
    }
    return 0;
}

uint64_t skill_get_last_dash_ms(int player_index) {
    if (player_index == 0) return s_p0_last_dash_ms;
    if (player_index == 1) return s_p1_last_dash_ms;
    return 0;
}

uint64_t skill_get_last_melee_ms(int player_index) {
    if (player_index == 0) return s_p0_last_melee_ms;
    if (player_index == 1) return s_p1_last_melee_ms;
    return 0;
}

uint64_t skill_get_last_backdash_ms(int player_index) {
    if (player_index == 0) return g_p0_last_backdash_ms;
    if (player_index == 1) return g_p1_last_backdash_ms;
    return 0;
}

uint64_t skill_get_last_sidestep_ms(int player_index) {
    if (player_index == 0) return s_p0_last_sidestep_ms;
    if (player_index == 1) return s_p1_last_sidestep_ms;
    return 0;
}

uint64_t skill_get_last_shot_ms(int player_index) {
    if (player_index == 0) return g_p0_last_shot_ms;
    if (player_index == 1) return g_p1_last_shot_ms;
    return 0;
}

int skill_is_dashing(int player_index) {
    if (!g_base || player_index < 0 || player_index > 1) return 0;
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0;
    int dashing = 0;
    PROTECT({
        void* cur_state = *(void**)((char*)pc + 0x48);
        if (cur_state && obj_ok(cur_state)) {
            void* sname_obj = *(void**)((char*)cur_state + 0x10);
            if (sname_obj && obj_ok(sname_obj)) {
                char sname[32] = {0};
                read_str(sname_obj, sname, sizeof(sname));
                if (strcmp(sname, "Dash") == 0) {
                    dashing = 1;
                }
            }
        }
    });
    if (!dashing) {
        uint64_t dms = skill_get_last_dash_ms(player_index);
        uint64_t now = propgo_now_ms();
        if (dms > 0 && now >= dms && (now - dms <= 500)) {
            dashing = 1;
        }
    }
    return dashing;
}

int skill_is_dash_attacking(int player_index) {
    if (!g_base || player_index < 0 || player_index > 1) return 0;
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0;
    int dash_atk = 0;
    PROTECT({
        typedef bool (*fn_is_dash_att)(void*, void*);
        fn_is_dash_att is_dash_att = (fn_is_dash_att)(g_base + 0x1175508); // PlayerController.get_IsDashAttacking
        if (is_dash_att && is_dash_att(pc, NULL)) {
            dash_atk = 1;
        } else {
            void* cur_state = *(void**)((char*)pc + 0x48);
            if (cur_state && obj_ok(cur_state)) {
                void* sname_obj = *(void**)((char*)cur_state + 0x10);
                if (sname_obj && obj_ok(sname_obj)) {
                    char sname[32] = {0};
                    read_str(sname_obj, sname, sizeof(sname));
                    if (strcmp(sname, "Dash") == 0) {
                        dash_atk = 1;
                    }
                }
            }
        }
    });
    if (!dash_atk) {
        uint64_t tms = (player_index == 0) ? g_p0_true_dash_enter_ms : g_p1_true_dash_enter_ms;
        uint64_t now = propgo_now_ms();
        if (tms > 0 && now >= tms && (now - tms <= 850) &&
            !skill_is_special_attacking(player_index) && !skill_is_in_combo(player_index)) {
            dash_atk = 1;
        }
    }
    return dash_atk;
}

int skill_get_current_action(int player_index) {
    (void)player_index;
    return s_last_atk_level;
}

int skill_get_combo_light_index(int player_index) {
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0;
    int l = 0;
    PROTECT({ l = *(int32_t*)((uintptr_t)pc + 0x1c0); });
    if (l == 0) {
        if (player_index == 0 && g_p0_l4_active) return 4;
        if (player_index == 1 && g_p1_l4_active) return 4;
    }
    return l;
}

int skill_get_combo_medium_index(int player_index) {
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0;
    int m = 0;
    PROTECT({ m = *(int32_t*)((uintptr_t)pc + 0x1c4); });
    if (m == 0) {
        if (player_index == 0 && g_p0_m2_active) return 2;
        if (player_index == 1 && g_p1_m2_active) return 2;
    }
    return m;
}

int skill_bot_has_ranged_heavy(const char* bot_id) {
    return bot_has_ranged_heavy(bot_id);
}

int skill_bot_is_physical_ranged(const char* bot_id) {
    if (!bot_id || !bot_id[0]) return 0;
    return (strstr(bot_id, "drift") != NULL ||
            strstr(bot_id, "kickback") != NULL ||
            strstr(bot_id, "bludgeon") != NULL);
}

static int skill_match_buff_mask(const char* b_id, const char* b_type, int32_t mod_type, int mask) {
    if (!b_id || !b_id[0]) return 0;
    if (mod_type == 2 || mod_type == 16) return 0;
    if (strstr(b_id, "debuff") != NULL || strstr(b_id, "break") != NULL ||
        strstr(b_id, "pierce") != NULL || strstr(b_id, "evade") != NULL ||
        strstr(b_id, "resist") != NULL || strstr(b_id, "gp_") != NULL) {
        return 0;
    }
    int is_armor = (b_type && strcmp(b_type, "armor_up") == 0) ||
                   strstr(b_id, "armor_up") != NULL || strstr(b_id, "armor_buff") != NULL ||
                   strstr(b_id, "block_armor") != NULL || strstr(b_id, "_armor") != NULL;
    int is_melee = (b_type && strcmp(b_type, "melee_bonus") == 0) ||
                   strstr(b_id, "melee_buff") != NULL || strstr(b_id, "melee_bonus") != NULL ||
                   strstr(b_id, "close_melee") != NULL ||
                   (strstr(b_id, "melee") != NULL && (strstr(b_id, "buff") != NULL || strstr(b_id, "boost") != NULL));
    int is_attack = ((b_type && (strcmp(b_type, "attack_buff") == 0 || strcmp(b_type, "attack_boost") == 0)) ||
                     strstr(b_id, "attack_buff") != NULL || strstr(b_id, "attack_boost") != NULL ||
                     strstr(b_id, "atk_buff") != NULL || strstr(b_id, "atk_boost") != NULL ||
                     strstr(b_id, "fury") != NULL ||
                     (strstr(b_id, "attack") != NULL && (strstr(b_id, "buff") != NULL || strstr(b_id, "boost") != NULL || strstr(b_id, "up") != NULL))) &&
                    strstr(b_id, "ranged") == NULL && !is_melee;
    return ((mask & 1) && is_melee) || ((mask & 2) && is_armor) || ((mask & 4) && is_attack);
}

static int skill_match_buff_category(const char* b_id, const char* b_type, int32_t mod_type, int want_melee, int want_armor) {
    return skill_match_buff_mask(b_id, b_type, mod_type, (want_melee ? 1 : 0) | (want_armor ? 2 : 0));
}

float skill_get_cloned_melee_damage_bonus(int player_index) {
    if (!g_base || player_index < 0 || player_index > 1) return 0.0f;
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0.0f;
    void* bc = *(void**)((char*)pc + 0x88);
    if (!bc || !obj_ok(bc)) return 0.0f;

    float total_bonus = 0.0f;
    PROTECT({
        void* list = *(void**)((char*)bc + 0x40);
        if (!list || !obj_ok(list)) list = *(void**)((char*)bc + 0x20);
        if (list && obj_ok(list)) {
            void* items = *(void**)((char*)list + 0x10);
            int32_t size = *(int32_t*)((char*)list + 0x18);
            if (items && obj_ok(items) && size > 0 && size < 128) {
                for (int i = 0; i < size; i++) {
                    void* buff = *(void**)((char*)items + 0x20 + i * 8);
                    if (!buff || !obj_ok(buff)) continue;
                    bool is_stopped = *(uint8_t*)((char*)buff + 0x6C);
                    if (is_stopped) continue;
                    int32_t mod_type = *(int32_t*)((char*)buff + 0x18);
                    void* id_str_obj = *(void**)((char*)buff + 0x28);
                    void* bt_str_obj = *(void**)((char*)buff + 0x10);
                    char b_id[64] = {0};
                    char b_type[64] = {0};
                    if (id_str_obj && obj_ok(id_str_obj)) read_str(id_str_obj, b_id, sizeof(b_id));
                    if (bt_str_obj && obj_ok(bt_str_obj)) read_str(bt_str_obj, b_type, sizeof(b_type));
                    if (!b_id[0] || strstr(b_id, "nemesisprime_") != NULL) continue;
                    if (!skill_match_buff_category(b_id, b_type, mod_type, 1, 0)) continue;
                    // C# AttributeDefs already computes native melee_bonus / fury / attack buffs.
                    if (strcmp(b_type, "melee_bonus") == 0 ||
                        strcmp(b_type, "fury") == 0 ||
                        strcmp(b_type, "attack") == 0) {
                        continue;
                    }
                    float orig_mod = *(float*)((char*)buff + 0x40);
                    if (orig_mod <= 0.0001f) {
                        if (strstr(b_id, "prowl_passive_melee_buff") != NULL) orig_mod = 0.11f;
                        else if (strstr(b_id, "elita_tactical_insight_melee_buff") != NULL) orig_mod = 0.30f;
                    }
                    if (orig_mod > 0.0f && orig_mod <= 2.0f) {
                        total_bonus += orig_mod;
                    }
                }
            }
        }
    });
    return total_bonus;
}

int skill_clone_buff_from_opponent(int dst_player_index, int src_player_index, const char* mod_id) {
    if (!g_base || !mod_id || !mod_id[0]) return 0;
    if (dst_player_index < 0 || dst_player_index > 1 || src_player_index < 0 || src_player_index > 1) return 0;
    void* dst_pc = (dst_player_index == 0) ? g_p0_controller : g_p1_controller;
    void* src_pc = (src_player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!dst_pc || !obj_ok(dst_pc) || !src_pc || !obj_ok(src_pc)) return 0;
    void* dst_bc = *(void**)((char*)dst_pc + 0x88);
    void* src_bc = *(void**)((char*)src_pc + 0x88);
    if (!dst_bc || !obj_ok(dst_bc) || !src_bc || !obj_ok(src_bc)) return 0;

    int cloned = 0;
    PROTECT({
        void* list = *(void**)((char*)src_bc + 0x40);
        if (!list || !obj_ok(list)) list = *(void**)((char*)src_bc + 0x20);
        if (list && obj_ok(list)) {
            void* items = *(void**)((char*)list + 0x10);
            int32_t size = *(int32_t*)((char*)list + 0x18);
            if (items && obj_ok(items) && size > 0 && size < 128) {
                for (int i = size - 1; i >= 0; i--) {
                    void* buff = *(void**)((char*)items + 0x20 + i * 8);
                    if (!buff || !obj_ok(buff)) continue;
                    bool is_stopped = *(uint8_t*)((char*)buff + 0x6C);
                    if (is_stopped) continue;
                    void* id_str_obj = *(void**)((char*)buff + 0x28);
                    char b_id[64] = {0};
                    if (id_str_obj && obj_ok(id_str_obj)) read_str(id_str_obj, b_id, sizeof(b_id));
                    if (strcmp(b_id, mod_id) == 0) {
                        float dur = *(float*)((char*)buff + 0x48);
                        float clone_dur = (dur < 0.0f) ? -1.0f : dur;
                        typedef int32_t (*fn_clone_apply)(void*, void*, void*, float, void*);
                        fn_clone_apply clone_apply = (fn_clone_apply)(g_base + 0x00EEFEDC);
                        int32_t res = clone_apply(dst_bc, dst_bc, buff, clone_dur, NULL);
                        if (res == 3 || res != 0) {
                            cloned = 1;
                            flog("SKILL_CLONE_BUFF: P%d <- P%d '%s' (dur=%.2f)", dst_player_index, src_player_index, b_id, clone_dur);
                        }
                        break;
                    }
                }
            }
        }
    });
    return cloned;
}

float skill_get_buff_duration(int player_index, const char* buff_id_substr) {
    if (!buff_id_substr || !buff_id_substr[0] || !g_base) return 0.0f;
    void* pc = (player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0.0f;
    void* bc = *(void**)((char*)pc + 0x88);
    if (!bc || !obj_ok(bc)) return 0.0f;

    float found_dur = 0.0f;
    PROTECT({
        void* list = *(void**)((char*)bc + 0x40);
        if (!list || !obj_ok(list)) list = *(void**)((char*)bc + 0x20);
        if (list && obj_ok(list)) {
            void* items = *(void**)((char*)list + 0x10);
            int32_t size = *(int32_t*)((char*)list + 0x18);
            if (items && obj_ok(items) && size > 0 && size < 128) {
                for (int i = size - 1; i >= 0; i--) {
                    void* buff = *(void**)((char*)items + 0x20 + i * 8);
                    if (!buff || !obj_ok(buff)) continue;
                    bool is_stopped = *(uint8_t*)((char*)buff + 0x6C);
                    if (is_stopped) continue;
                    void* id_str_obj = *(void**)((char*)buff + 0x28);
                    char b_id[64] = {0};
                    if (id_str_obj && obj_ok(id_str_obj)) read_str(id_str_obj, b_id, sizeof(b_id));
                    if (strcmp(b_id, buff_id_substr) == 0 || strstr(b_id, buff_id_substr) != NULL) {
                        found_dur = *(float*)((char*)buff + 0x4C); // _originalDuration (<0 = indefinite)
                        break;
                    }
                }
            }
        }
    });
    return found_dur;
}

int skill_dispel_random_buff_by_mask(int target_player_index, int mask, char* out_removed_id, int out_len) {
    if (out_removed_id && out_len > 0) out_removed_id[0] = '\0';
    if (!g_base || target_player_index < 0 || target_player_index > 1 || mask == 0) return 0;
    void* pc = (target_player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0;
    void* bc = *(void**)((char*)pc + 0x88);
    if (!bc || !obj_ok(bc)) return 0;

    int dispelled = 0;
    PROTECT({
        void* list = *(void**)((char*)bc + 0x40);
        if (!list || !obj_ok(list)) list = *(void**)((char*)bc + 0x20);
        if (list && obj_ok(list)) {
            void* items = *(void**)((char*)list + 0x10);
            int32_t size = *(int32_t*)((char*)list + 0x18);
            if (items && obj_ok(items) && size > 0 && size < 128) {
                void* cands[64];
                char cand_ids[64][64];
                int n = 0;
                for (int i = 0; i < size && n < 64; i++) {
                    void* buff = *(void**)((char*)items + 0x20 + i * 8);
                    if (!buff || !obj_ok(buff)) continue;
                    bool is_stopped = *(uint8_t*)((char*)buff + 0x6C);
                    if (is_stopped) continue;
                    int32_t mod_type = *(int32_t*)((char*)buff + 0x18);
                    void* id_str_obj = *(void**)((char*)buff + 0x28);
                    void* bt_str_obj = *(void**)((char*)buff + 0x10);
                    char b_id[64] = {0};
                    char b_type[64] = {0};
                    if (id_str_obj && obj_ok(id_str_obj)) read_str(id_str_obj, b_id, sizeof(b_id));
                    if (bt_str_obj && obj_ok(bt_str_obj)) read_str(bt_str_obj, b_type, sizeof(b_type));
                    if (skill_match_buff_mask(b_id, b_type, mod_type, mask)) {
                        cands[n] = buff;
                        snprintf(cand_ids[n], sizeof(cand_ids[n]), "%s", b_id);
                        n++;
                    }
                }
                if (n > 0) {
                    int pick = rand() % n;
                    void* victim_buff = cands[pick];
                    typedef void (*fn_pc_remove_buff)(void*, void*, void*);
                    typedef void (*fn_bc_stop_buff)(void*, void*, int32_t, void*);
                    typedef void (*fn_action_buff_invoke)(void*, void*, void*);
                    fn_pc_remove_buff pc_remove = (fn_pc_remove_buff)(g_base + 0x0117D8B0);
                    fn_bc_stop_buff bc_stop = (fn_bc_stop_buff)(g_base + 0x00EED3C8);
                    fn_action_buff_invoke del_inv = (fn_action_buff_invoke)(g_base + 0x01539C40);
                    void* del = *(void**)((char*)bc + 0x20);
                    if (pc_remove) pc_remove(pc, victim_buff, NULL);
                    if (del && obj_ok(del) && del_inv) del_inv(del, victim_buff, NULL);
                    if (bc_stop) bc_stop(bc, victim_buff, 1, NULL); // 1 = BuffRemoveFlags.nullify
                    float dur = *(float*)((char*)victim_buff + 0x48);
                    *(float*)((char*)victim_buff + 0x50) = dur + 10.0f;
                    *(uint8_t*)((char*)victim_buff + 0x6c) = 1;
                    if (out_removed_id && out_len > 0) {
                        snprintf(out_removed_id, out_len, "%s", cand_ids[pick]);
                    }
                    dispelled = 1;
                    flog("SKILL_DISPEL: Removed buff '%s' on P%d (mask=0x%x)", cand_ids[pick], target_player_index, mask);
                }
            }
        }
    });
    return dispelled;
}

int skill_dispel_random_buff_by_category(int target_player_index, int dispel_melee, int dispel_armor, char* out_removed_id, int out_len) {
    return skill_dispel_random_buff_by_mask(target_player_index, (dispel_melee ? 1 : 0) | (dispel_armor ? 2 : 0), out_removed_id, out_len);
}

int skill_dispel_all_armor_buffs(int target_player_index) {
    int removed = 0;
    char dummy[64];
    while (removed < 32 && skill_dispel_random_buff_by_mask(target_player_index, 2, dummy, sizeof(dummy)) > 0) {
        removed++;
    }
    return removed;
}

int skill_copy_self_debuffs_to_opponent(int src_player_index, int dst_player_index) {
    if (!g_base || src_player_index < 0 || src_player_index > 1 || dst_player_index < 0 || dst_player_index > 1) return 0;
    void* src_pc = (src_player_index == 0) ? g_p0_controller : g_p1_controller;
    void* dst_pc = (dst_player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!src_pc || !obj_ok(src_pc) || !dst_pc || !obj_ok(dst_pc)) return 0;
    void* src_bc = *(void**)((char*)src_pc + 0x88);
    void* dst_bc = *(void**)((char*)dst_pc + 0x88);
    if (!src_bc || !obj_ok(src_bc) || !dst_bc || !obj_ok(dst_bc)) return 0;

    int copied = 0;
    PROTECT({
        void* list = *(void**)((char*)src_bc + 0x40);
        if (!list || !obj_ok(list)) list = *(void**)((char*)src_bc + 0x20);
        if (list && obj_ok(list)) {
            void* items = *(void**)((char*)list + 0x10);
            int32_t size = *(int32_t*)((char*)list + 0x18);
            if (items && obj_ok(items) && size > 0 && size < 128) {
                void* snap_buffs[64];
                float snap_durs[64];
                int n = 0;
                for (int i = 0; i < size && n < 64; i++) {
                    void* buff = *(void**)((char*)items + 0x20 + i * 8);
                    if (!buff || !obj_ok(buff)) continue;
                    bool is_stopped = *(uint8_t*)((char*)buff + 0x6C);
                    if (is_stopped) continue;
                    int32_t mod_type = *(int32_t*)((char*)buff + 0x18);
                    void* id_str_obj = *(void**)((char*)buff + 0x28);
                    char b_id[64] = {0};
                    if (id_str_obj && obj_ok(id_str_obj)) read_str(id_str_obj, b_id, sizeof(b_id));
                    if (strstr(b_id, "gp_") != NULL || strstr(b_id, "stun") != NULL) continue;
                    if (mod_type == 2 || mod_type == 16) {
                        float orig_dur = *(float*)((char*)buff + 0x4C);
                        float cur_dur = *(float*)((char*)buff + 0x48);
                        float d = (orig_dur != 0.0f) ? orig_dur : cur_dur;
                        snap_buffs[n] = buff;
                        snap_durs[n] = (d < 0.0f) ? -1.0f : d;
                        n++;
                    }
                }
                typedef int32_t (*fn_clone_apply)(void*, void*, void*, float, void*);
                fn_clone_apply clone_apply = (fn_clone_apply)(g_base + 0x00EEFEDC);
                for (int k = 0; k < n; k++) {
                    // C# BuffsController.CloneBuff calls buff2.Effect.InitTarget(applicant);
                    // passing dst_bc as applicant ensures Damage_BuffEffect._player binds to dst (P1) instead of src (P0).
                    int32_t res = clone_apply(dst_bc, dst_bc, snap_buffs[k], snap_durs[k], NULL);
                    if (res == 3 || res != 0) copied++;
                }
                flog("SKILL_COPY_DEBUFFS: P%d -> P%d copied %d/%d debuffs", src_player_index, dst_player_index, copied, n);
            }
        }
    });
    return copied;
}

int skill_has_fused_debuff(int target_player_index) {
    if (!g_base || target_player_index < 0 || target_player_index > 1) return 0;
    void* pc = (target_player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!pc || !obj_ok(pc)) return 0;
    void* bc = *(void**)((char*)pc + 0x88);
    if (!bc || !obj_ok(bc)) return 0;

    int found = 0;
    PROTECT({
        void* list = *(void**)((char*)bc + 0x40);
        if (!list || !obj_ok(list)) list = *(void**)((char*)bc + 0x20);
        if (list && obj_ok(list)) {
            void* items = *(void**)((char*)list + 0x10);
            int32_t size = *(int32_t*)((char*)list + 0x18);
            if (items && obj_ok(items) && size > 0 && size < 128) {
                for (int i = 0; i < size; i++) {
                    void* buff = *(void**)((char*)items + 0x20 + i * 8);
                    if (!buff || !obj_ok(buff)) continue;
                    bool is_stopped = *(uint8_t*)((char*)buff + 0x6C);
                    if (is_stopped) continue;
                    int32_t mod_type = *(int32_t*)((char*)buff + 0x18);
                    float dur = *(float*)((char*)buff + 0x48);
                    if (dur >= 0.0f) continue;

                    void* id_str_obj = *(void**)((char*)buff + 0x28);
                    char b_id[64] = {0};
                    if (id_str_obj && obj_ok(id_str_obj)) read_str(id_str_obj, b_id, sizeof(b_id));
                    if (strstr(b_id, "gp_") != NULL || strstr(b_id, "stun") != NULL) continue;

                    int is_debuff = (mod_type == 2);
                    if (!is_debuff && mod_type != 1) {
                        if (strstr(b_id, "debuff") != NULL ||
                            strstr(b_id, "armor_break") != NULL ||
                            strstr(b_id, "shock") != NULL ||
                            strstr(b_id, "bleed") != NULL ||
                            strstr(b_id, "leak") != NULL ||
                            strstr(b_id, "burn") != NULL ||
                            strstr(b_id, "weakness") != NULL) {
                            is_debuff = 1;
                        }
                    }
                    if (is_debuff) {
                        found = 1;
                        break;
                    }
                }
            }
        }
    });
    return found;
}

int skill_steal_random_buff(int dst_player_index, int src_player_index, float duration_s, char* out_stolen_id, int out_len) {
    if (out_stolen_id && out_len > 0) out_stolen_id[0] = '\0';
    if (!g_base || dst_player_index < 0 || dst_player_index > 1 || src_player_index < 0 || src_player_index > 1) return 0;
    void* dst_pc = (dst_player_index == 0) ? g_p0_controller : g_p1_controller;
    void* src_pc = (src_player_index == 0) ? g_p0_controller : g_p1_controller;
    if (!dst_pc || !obj_ok(dst_pc) || !src_pc || !obj_ok(src_pc)) return 0;
    void* dst_bc = *(void**)((char*)dst_pc + 0x88);
    void* src_bc = *(void**)((char*)src_pc + 0x88);
    if (!dst_bc || !obj_ok(dst_bc) || !src_bc || !obj_ok(src_bc)) return 0;

    int stolen = 0;
    PROTECT({
        void* list = *(void**)((char*)src_bc + 0x40);
        if (!list || !obj_ok(list)) list = *(void**)((char*)src_bc + 0x20);
        if (list && obj_ok(list)) {
            void* items = *(void**)((char*)list + 0x10);
            int32_t size = *(int32_t*)((char*)list + 0x18);
            if (items && obj_ok(items) && size > 0 && size < 128) {
                void* cands[64];
                char cand_ids[64][64];
                int n = 0;
                for (int i = 0; i < size && n < 64; i++) {
                    void* buff = *(void**)((char*)items + 0x20 + i * 8);
                    if (!buff || !obj_ok(buff)) continue;
                    bool is_stopped = *(uint8_t*)((char*)buff + 0x6C);
                    if (is_stopped) continue;
                    int32_t mod_type = *(int32_t*)((char*)buff + 0x18);
                    if (mod_type != 1 && mod_type != 8) continue; // Only steal active positive Buffs (buff=1, passive_buff=8)
                    void* id_str_obj = *(void**)((char*)buff + 0x28);
                    void* bt_str_obj = *(void**)((char*)buff + 0x10);
                    char b_id[64] = {0};
                    char b_type[64] = {0};
                    if (id_str_obj && obj_ok(id_str_obj)) read_str(id_str_obj, b_id, sizeof(b_id));
                    if (bt_str_obj && obj_ok(bt_str_obj)) read_str(bt_str_obj, b_type, sizeof(b_type));
                    if (!b_id[0]) continue;
                    if (strstr(b_id, "gp_") != NULL || strstr(b_id, "stun") != NULL ||
                        strstr(b_id, "debuff") != NULL || strstr(b_id, "break") != NULL ||
                        strstr(b_id, "nullify") != NULL || strstr(b_id, "_vfx") != NULL ||
                        strstr(b_id, "_cd") != NULL || strstr(b_id, "callout") != NULL ||
                        strncmp(b_type, "dmg_", 4) == 0) {
                        continue;
                    }
                    cands[n] = buff;
                    snprintf(cand_ids[n], sizeof(cand_ids[n]), "%s", b_id);
                    n++;
                }
                if (n > 0) {
                    int pick = rand() % n;
                    void* victim_buff = cands[pick];
                    float steal_dur = (duration_s > 0.0f) ? duration_s : 5.0f;
                    typedef int32_t (*fn_clone_apply)(void*, void*, void*, float, void*);
                    fn_clone_apply clone_apply = (fn_clone_apply)(g_base + 0x00EEFEDC);
                    int32_t res = clone_apply(dst_bc, dst_bc, victim_buff, steal_dur, NULL);
                    if (res == 0 && g_strnew) {
                        typedef void* (*fn_get_statmod)(void*, void*, void*);
                        fn_get_statmod get_sm = (fn_get_statmod)(g_base + 0x00CCEEE0);
                        void* smc_src = *(void**)((char*)src_bc + 0xA8);
                        void* smc_dst = *(void**)((char*)dst_bc + 0xA8);
                        void* id_str = g_strnew(cand_ids[pick]);
                        void* found_sm = (id_str && get_sm && smc_src && obj_ok(smc_src)) ? get_sm(smc_src, id_str, NULL) : NULL;
                        if (!found_sm && id_str && get_sm && smc_dst && obj_ok(smc_dst)) {
                            found_sm = get_sm(smc_dst, id_str, NULL);
                        }
                        if (found_sm && obj_ok(found_sm)) {
                            typedef int32_t (*fn_apply_buff_res)(void*, void*, void*, int32_t, int32_t, float, void*);
                            fn_apply_buff_res apply_buff_res = (fn_apply_buff_res)(g_base + 0x00EEFB44);
                            int32_t ares = apply_buff_res(dst_bc, dst_bc, found_sm, 1, 1, steal_dur, NULL);
                            flog("SKILL_STEAL_DBG: clone_apply res=0 fallback ApplyBuff('%s') -> ares=%d", cand_ids[pick], ares);
                            if (ares != 0) res = ares;
                        } else {
                            flog("SKILL_STEAL_DBG: clone_apply res=0 and GetStatModifier('%s') returned NULL", cand_ids[pick]);
                        }
                    }
                    if (res == 3 || res != 0) {
                        typedef void (*fn_pc_remove_buff)(void*, void*, void*);
                        typedef void (*fn_bc_stop_buff)(void*, void*, int32_t, void*);
                        typedef void (*fn_action_buff_invoke)(void*, void*, void*);
                        fn_pc_remove_buff pc_remove = (fn_pc_remove_buff)(g_base + 0x0117D8B0);
                        fn_bc_stop_buff bc_stop = (fn_bc_stop_buff)(g_base + 0x00EED3C8);
                        fn_action_buff_invoke del_inv = (fn_action_buff_invoke)(g_base + 0x01539C40);
                        void* del = *(void**)((char*)src_bc + 0x20);
                        if (pc_remove) pc_remove(src_pc, victim_buff, NULL);
                        if (del && obj_ok(del) && del_inv) del_inv(del, victim_buff, NULL);
                        if (bc_stop) bc_stop(src_bc, victim_buff, 1, NULL);
                        float old_dur = *(float*)((char*)victim_buff + 0x48);
                        *(float*)((char*)victim_buff + 0x50) = old_dur + 10.0f;
                        *(uint8_t*)((char*)victim_buff + 0x6c) = 1;
                        if (out_stolen_id && out_len > 0) {
                            snprintf(out_stolen_id, out_len, "%s", cand_ids[pick]);
                        }
                        stolen = 1;
                        flog("SKILL_STEAL_BUFF: P%d <- P%d stole '%s' for %.2fs",
                             dst_player_index, src_player_index, cand_ids[pick], steal_dur);
                    }
                } else {
                    flog("SKILL_STEAL_DBG: src P%d had size=%d buffs but n=0 stealable candidates", src_player_index, size);
                }
            }
        }
    });
    return stolen;
}

// slot 188 (0x00EEFB44): BuffsController.ApplyBuff(BuffsController applicant, StatModifier statModifier, bool updateAttributes, bool useOverrideDuration, float overrideDuration)
int hook_188(void* self, void* applicant, void* statModifier, int32_t updateAttributes, int32_t useOverrideDuration, float overrideDuration, void* method) {
    char mod_id[80] = {0};
    void* bcg_sm = NULL;
    int suppress_buff = 0;
    PROTECT({
        if (statModifier && obj_ok(statModifier)) {
            bcg_sm = *(void**)((char*)statModifier + 0x18);
            if (bcg_sm && obj_ok(bcg_sm)) {
                void* id_str_obj = *(void**)((char*)bcg_sm + 0x10);
                if (id_str_obj && obj_ok(id_str_obj)) {
                    read_str(id_str_obj, mod_id, sizeof(mod_id));
                }
            }
        }

        // 统一委托给解耦的角色技能模块进行门禁判定 (Decoupled Skill Modules)
        if (mod_id[0]) {
            int is_target_p0 = is_player0_bc(self);
            SkillBuffGateContext gate_ctx = {
                .buffs_controller = self,
                .applicant = applicant,
                .stat_modifier = statModifier,
                .modifier_id = mod_id,
                .target_bot_id = is_target_p0 ? g_p0_bot_id : g_p1_bot_id,
                .target_player_index = is_target_p0 ? 0 : 1,
                .attacker_player_index = is_target_p0 ? 1 : 0,
                .current_special_index = (g_p0_current_special_index > 0 ? g_p0_current_special_index : 0),
                .last_hit_index = s_last_hit_index,
                .current_hit_is_last = (s_current_hit_is_last != 0),
                .is_heavy = (s_current_hit_is_heavy != 0),
                .last_hit_flags = s_last_hit_flags,
                .allow_application = true
            };
            int gate_allowed = 1;
            if (skill_dispatch_buff_gate(&gate_ctx, &gate_allowed)) {
                if (!gate_allowed) {
                    suppress_buff = 1;
                    goto buff_gate_done;
                }
            }
        }

buff_gate_done: ;
    });

    if (suppress_buff) {
        int is_tgt_p0 = is_player0_bc(self);
        flog("[AB_TRACE] EVT=APPLY_BUFF tgt=P%d mod=%s res=0 dur=%.2f gated=1",
             is_tgt_p0 ? 0 : 1, mod_id[0] ? mod_id : "unknown", overrideDuration);
        return 0; // BuffResult.Failed
    }

    typedef int (*fn_apply_buff)(void*, void*, void*, int32_t, int32_t, float, void*);
    int res = H[188].orig ? ((fn_apply_buff)H[188].orig)(self, applicant, statModifier, updateAttributes, useOverrideDuration, overrideDuration, method) : 0;

    PROTECT({
        int is_target_p0 = is_player0_bc(self);
        if (mod_id[0]) {
            flog("[AB_TRACE] EVT=APPLY_BUFF tgt=P%d mod=%s res=%d dur=%.2f gated=0",
                 is_target_p0 ? 0 : 1, mod_id, res, overrideDuration);
        }
        if (res == 3 || res != 0) { // 3 = BuffResult.Success
            if (strstr(mod_id, "optimus_") == NULL && strstr(mod_id, "ultramagnus_") == NULL && strstr(mod_id, "grindor_") == NULL) {
                combat_overlay_push("BUFF -> %s on %s (APPLIED)", mod_id[0] ? mod_id : "unknown", is_target_p0 ? "P0" : "P1");
            }

            uint64_t now_ms = propgo_now_ms();

            // 统一委托给解耦的角色技能模块处理施加后的激活与状态 (Decoupled Skill Modules)
            if (mod_id[0]) {
                SkillBuffAppliedContext app_ctx = {
                    .buffs_controller = self,
                    .applicant = applicant,
                    .stat_modifier = statModifier,
                    .modifier_id = mod_id,
                    .target_bot_id = is_target_p0 ? g_p0_bot_id : g_p1_bot_id,
                    .target_player_index = is_target_p0 ? 0 : 1,
                    .attacker_player_index = is_target_p0 ? 1 : 0,
                    .override_duration = overrideDuration,
                    .now_ms = now_ms
                };
                skill_dispatch_buff_applied(&app_ctx);

            }
            // Power Lock applied (symmetric: supports P0 locking P1, or P1 locking P0)
            if (mod_id[0] && strstr(mod_id, "power_lock") != NULL) {
                uint64_t lock_dur_ms = (uint64_t)(overrideDuration > 0.0f ? overrideDuration * 1000.0f : 16000.0f);
                int target_is_p0 = is_player0_bc(self);
                typedef float (*fn_get_norm_mana)(void*, void*);
                fn_get_norm_mana get_mana = (fn_get_norm_mana)(g_base + 0x00DAC794);
                if (target_is_p0) {
                    g_p0_power_lock_end_ms = now_ms + lock_dur_ms;
                    void* p0_attr = (g_p0_controller && obj_ok(g_p0_controller)) ? *(void**)((char*)g_p0_controller + 0x80) : NULL;
                    g_p0_power_lock_mana = (p0_attr && obj_ok(p0_attr) && g_base) ? get_mana(p0_attr, NULL) : 0.0f;
                    flog("POWER_LOCK_ACTIVATED on P0 (Player): rate=0.0 for %.1fs (locked_mana=%.2f)", lock_dur_ms / 1000.0f, g_p0_power_lock_mana);
                } else {
                    g_p1_power_lock_end_ms = now_ms + lock_dur_ms;
                    void* p1_attr = (g_p1_controller && obj_ok(g_p1_controller)) ? *(void**)((char*)g_p1_controller + 0x80) : NULL;
                    g_p1_power_lock_mana = (p1_attr && obj_ok(p1_attr) && g_base) ? get_mana(p1_attr, NULL) : 0.0f;
                    flog("POWER_LOCK_ACTIVATED on P1 (Enemy): rate=0.0 for %.1fs (locked_mana=%.2f)", lock_dur_ms / 1000.0f, g_p1_power_lock_mana);
                }
            }
            // 跟踪目标燃烧状态过期时间 (默认 4.2 秒窗口)
            if (mod_id[0] && strstr(mod_id, "burn") != NULL) {
                if (is_target_p0) {
                    s_p0_burn_expire_ms = now_ms + 4200;
                } else {
                    s_p1_burn_expire_ms = now_ms + 4200;
                }
            }
            // 不可阻挡霸体生效时间窗口跟踪 (Unstoppable Buff Activated)
            // 注意：dash 类霸体属于动作状态机约束（仅限前冲位移中有效，由 hook_194 中精确判定 state==Dash），
            // 严禁在此为 dash 类霸体设置全局定时器，否则会导致霸体持续时间溢出到普通近战轻中攻击（M1/L1），破坏正常格斗手感！
            if (mod_id[0] && strstr(mod_id, "unstoppable") != NULL && strstr(mod_id, "dash") == NULL && strstr(mod_id, "heavy") == NULL) {
                float dur_sec = 0.0f;
                if (useOverrideDuration && overrideDuration > 0.0f) {
                    dur_sec = overrideDuration;
                } else if (bcg_sm && obj_ok(bcg_sm)) {
                    dur_sec = *(float*)((char*)bcg_sm + 0xA4);
                }
                if (dur_sec <= 0.0f) dur_sec = 1.2f;
                uint64_t dur_ms = (uint64_t)(dur_sec * 1000.0f);
                if (dur_ms < 700) dur_ms = 700;
                if (is_target_p0) {
                    g_p0_unstoppable_end_ms = now_ms + dur_ms;
                    combat_overlay_push("P0 获得不可阻挡 (霸体) %.1fs", dur_ms / 1000.0f);
                    flog("UNSTOPPABLE_ACTIVATED: P0 gains unstoppable for %llu ms (mod=%s dur=%.2fs)", (unsigned long long)dur_ms, mod_id, dur_sec);
                } else {
                    g_p1_unstoppable_end_ms = now_ms + dur_ms;
                    combat_overlay_push("P1 获得不可阻挡 (霸体) %.1fs", dur_ms / 1000.0f);
                    flog("UNSTOPPABLE_ACTIVATED: P1 gains unstoppable for %llu ms (mod=%s dur=%.2fs)", (unsigned long long)dur_ms, mod_id, dur_sec);
                }
            }
        }
    });
    return res;
}

// slot 189 (0x00EEE57C): BuffsController.RemoveBuffsInternal
int hook_189(void* self, int32_t testType, void* testParams, int32_t numBuffsToRemove, int32_t removeFlags, void* method) {
    typedef int (*fn_remove_buffs)(void*, int32_t, void*, int32_t, int32_t, void*);
    int res = H[189].orig ? ((fn_remove_buffs)H[189].orig)(self, testType, testParams, numBuffsToRemove, removeFlags, method) : 0;
    PROTECT({
        if (res != 0 && removeFlags == 1) { // 1 = BuffRemoveFlags.nullify
            if (!is_player0_bc(self)) {
                g_p1_buffs_nullified_this_attack++;
                flog("NULLIFY_HIT: Successfully nullified buff from P1! count=%d", g_p1_buffs_nullified_this_attack);
            }
        }
    });
    return res;
}

static void record_evade_trace_and_dispatch(int tgt_pidx, int is_ranged, int dispatch_event) {
    if (tgt_pidx < 0 || tgt_pidx > 1) return;
    static uint64_t s_last_ev_trace_ms[2][2] = {{0, 0}, {0, 0}};
    uint64_t now_ms = propgo_now_ms();
    int r = is_ranged ? 1 : 0;
    if (now_ms - s_last_ev_trace_ms[tgt_pidx][r] >= 120) {
        s_last_ev_trace_ms[tgt_pidx][r] = now_ms;
        flog("[AB_TRACE] EVT=EVADE tgt=P%d ranged=%d res=1", tgt_pidx, r);
        if (dispatch_event) {
            skill_dispatch_evade_triggered(tgt_pidx, r);
        }
    }
}

// slot 190 (0x00DACC74): PlayerAttributes.get_EvadeMelee
int hook_190(void* self) {
    if (!self || !obj_ok(self)) return 0;
    typedef int (*fn_get_bool)(void*);
    int orig_evade = H[190].orig ? ((fn_get_bool)H[190].orig)(self) : 0;

    int is_p0 = is_player0_attr(self);
    const char* who = is_p0 ? (g_p0_bot_id[0] ? g_p0_bot_id : "P0") : (g_p1_bot_id[0] ? g_p1_bot_id : "P1");

    // Decoupled Skill Module Evade Check:
    SkillEvadeContext ev_ctx = {
        .entity_attr = self,
        .bot_id = who,
        .player_index = is_p0 ? 0 : 1,
        .is_ranged = false,
        .original_evade_result = orig_evade,
        .base_chance = 0.0f,
        .modified_chance = 0.0f,
        .force_guaranteed = false
    };
    int evade_res = 0;
    if (skill_dispatch_evade_check(&ev_ctx, &evade_res)) {
        if (evade_res) {
            record_evade_trace_and_dispatch(is_p0 ? 0 : 1, 0, 1);
        }
        return evade_res;
    }

    int charging = prowl_is_charging(is_p0);
    if (!orig_evade && !charging) return 0;

    uint64_t now_ms = propgo_now_ms();
    static uint64_t s_last_melee_ms_p0 = 0;
    static int s_last_melee_res_p0 = 0;
    static uint64_t s_last_melee_ms_p1 = 0;
    static int s_last_melee_res_p1 = 0;

    uint64_t* last_ms = is_p0 ? &s_last_melee_ms_p0 : &s_last_melee_ms_p1;
    int* last_res = is_p0 ? &s_last_melee_res_p0 : &s_last_melee_res_p1;

    if (now_ms - *last_ms < 80) {
        return *last_res;
    }

    float chance = 1.0f;
    if (charging) {
        chance = 0.54f; // 警车充能期间 54% 概率规避
    } else if (strstr(who, "bumblebee") != NULL) {
        chance = 0.32f;
    } else {
        PROTECT({
            void* stat_attr = *(void**)((uintptr_t)self + 0x1C0);
            if (stat_attr && obj_ok(stat_attr)) {
                float attr_val = *(float*)((char*)stat_attr + 0x28);
                if (attr_val > 0.001f && attr_val <= 1.0f) {
                    chance = attr_val;
                }
            }
        });
    }

    *last_ms = now_ms;
    if (chance >= 1.0f) {
        flog("EVADE_MELEE_CHECK: guaranteed 100%% for %s (chance=%.3f)", who, chance);
        combat_overlay_push("[%s] EVADE Melee (100%% GUARANTEED)", who);
        *last_res = 1;
        record_evade_trace_and_dispatch(is_p0 ? 0 : 1, 0, 0);
        if (charging) {
            prowl_finish_charge(is_p0, "evade melee triggered");
        }
        return 1;
    }

    float r = ((float)rand()) / (float)RAND_MAX;
    if (r < chance) {
        flog("EVADE_MELEE_CHECK: SUCCESS! [%s] roll=%.3f < chance=%.3f (TRIGGERED)", who, r, chance);
        combat_overlay_push("[%s] EVADE Melee PASS! (Roll: %.1f%% < %.1f%%)", who, r * 100.0f, chance * 100.0f);
        *last_res = 1;
        if (charging) {
            prowl_finish_charge(is_p0, "evade melee triggered");
        }
        record_evade_trace_and_dispatch(is_p0 ? 0 : 1, 0, 0);
        skill_dispatch_evade_triggered(is_p0 ? 0 : 1, 0);
        return 1;
    } else {
        flog("EVADE_MELEE_CHECK: MISSED! [%s] roll=%.3f >= chance=%.3f (NORMAL HIT)", who, r, chance);
        combat_overlay_push("[%s] EVADE Melee FAIL (Roll: %.1f%% >= %.1f%%)", who, r * 100.0f, chance * 100.0f);
        *last_res = 0;
        return 0;
    }
}

// slot 191 (0x00DACCA4): PlayerAttributes.get_EvadeRanged
int hook_191(void* self) {
    if (!self || !obj_ok(self)) return 0;
    typedef int (*fn_get_bool)(void*);
    int orig_evade = H[191].orig ? ((fn_get_bool)H[191].orig)(self) : 0;

    int is_p0 = is_player0_attr(self);
    const char* who = is_p0 ? (g_p0_bot_id[0] ? g_p0_bot_id : "P0") : (g_p1_bot_id[0] ? g_p1_bot_id : "P1");

    // Decoupled Skill Module Evade Check:
    SkillEvadeContext ev_ctx = {
        .entity_attr = self,
        .bot_id = who,
        .player_index = is_p0 ? 0 : 1,
        .is_ranged = true,
        .original_evade_result = orig_evade,
        .base_chance = 0.0f,
        .modified_chance = 0.0f,
        .force_guaranteed = false
    };
    int evade_res = 0;
    if (skill_dispatch_evade_check(&ev_ctx, &evade_res)) {
        if (evade_res) {
            record_evade_trace_and_dispatch(is_p0 ? 0 : 1, 1, 1);
        }
        return evade_res;
    }

    int charging = prowl_is_charging(is_p0);
    if (!orig_evade && !charging) return 0;

    uint64_t now_ms = propgo_now_ms();
    static uint64_t s_last_ranged_ms_p0 = 0;
    static int s_last_ranged_res_p0 = 0;
    static uint64_t s_last_ranged_ms_p1 = 0;
    static int s_last_ranged_res_p1 = 0;

    uint64_t* last_ms = is_p0 ? &s_last_ranged_ms_p0 : &s_last_ranged_ms_p1;
    int* last_res = is_p0 ? &s_last_ranged_res_p0 : &s_last_ranged_res_p1;

    if (now_ms - *last_ms < 80) {
        return *last_res;
    }

    float chance = 1.0f;
    if (charging) {
        chance = 0.54f; // 警车充能期间 54% 概率规避
    } else {
        PROTECT({
            void* stat_attr = *(void**)((uintptr_t)self + 0x1C8);
            if (stat_attr && obj_ok(stat_attr)) {
                float attr_val = *(float*)((char*)stat_attr + 0x28);
                if (attr_val > 0.001f && attr_val <= 1.0f) {
                    chance = attr_val;
                }
            }
        });
    }

    *last_ms = now_ms;
    if (chance >= 1.0f) {
        flog("EVADE_RANGED_CHECK: guaranteed 100%% for %s (chance=%.3f)", who, chance);
        combat_overlay_push("[%s] EVADE Ranged (100%% GUARANTEED)", who);
        *last_res = 1;
        record_evade_trace_and_dispatch(is_p0 ? 0 : 1, 1, 0);
        if (charging) {
            prowl_finish_charge(is_p0, "evade ranged triggered");
        }
        return 1;
    }

    float r = ((float)rand()) / (float)RAND_MAX;
    if (r < chance) {
        flog("EVADE_RANGED_CHECK: SUCCESS! [%s] roll=%.3f < chance=%.3f (TRIGGERED)", who, r, chance);
        combat_overlay_push("[%s] EVADE Ranged PASS! (Roll: %.1f%% < %.1f%%)", who, r * 100.0f, chance * 100.0f);
        *last_res = 1;
        if (charging) {
            prowl_finish_charge(is_p0, "evade ranged triggered");
        }
        record_evade_trace_and_dispatch(is_p0 ? 0 : 1, 1, 0);
        skill_dispatch_evade_triggered(is_p0 ? 0 : 1, 1);
        return 1;
    } else {
        flog("EVADE_RANGED_CHECK: MISSED! [%s] roll=%.3f >= chance=%.3f (NORMAL HIT)", who, r, chance);
        combat_overlay_push("[%s] EVADE Ranged FAIL (Roll: %.1f%% >= %.1f%%)", who, r * 100.0f, chance * 100.0f);
        *last_res = 0;
        return 0;
    }
}

// slot 192 (0x00CCF35C): StatModifierController.TestForConditionsAndRoll
// [FROZEN BUS] 严禁在此新增任何角色名硬编码特判，全部委托给 skill_dispatch_test_roll / on_test_roll_post
int hook_192(void* self, void* statModifier, float* pRoll, float* pChance, void* triggerParams, void* method) {
    char mod_id[80] = {0};
    void* owner_bc = NULL;
    int owner_pidx = 0;

    PROTECT({
        if (statModifier && obj_ok(statModifier)) {
            owner_bc = *(void**)((char*)statModifier + 0x10);
            owner_pidx = is_player0_bc(owner_bc) ? 0 : 1;
            void* bcg_sm = *(void**)((char*)statModifier + 0x18);
            if (bcg_sm && obj_ok(bcg_sm)) {
                void* id_str_obj = *(void**)((char*)bcg_sm + 0x10);
                if (id_str_obj && obj_ok(id_str_obj)) {
                    read_str(id_str_obj, mod_id, sizeof(mod_id));
                }
            }
            if (mod_id[0]) {
                skill_cache_store_sm(owner_pidx, mod_id, statModifier);
            }
        }
    });

    const char* owner_bot = (owner_pidx == 0) ? g_p0_bot_id : g_p1_bot_id;
    int curr_sp = 0;
    if (s_last_atk_level == 16) curr_sp = 1;
    else if (s_last_atk_level == 32) curr_sp = 2;
    else if (s_last_atk_level == 64) curr_sp = 3;
    else if (owner_pidx == 0 && g_p0_current_special_index > 0) curr_sp = g_p0_current_special_index;

    SkillTestRollContext roll_ctx = {
        .self = self,
        .stat_modifier = statModifier,
        .modifier_id = mod_id,
        .owner_bot_id = owner_bot,
        .owner_player_index = owner_pidx,
        .target_player_index = 1 - owner_pidx,
        .current_special_index = curr_sp,
        .last_hit_index = s_last_hit_index,
        .current_hit_is_last = (s_current_hit_is_last != 0),
        .is_ranged = (s_current_hit_is_ranged != 0),
        .is_heavy = (s_current_hit_is_heavy != 0),
        .p_roll = pRoll,
        .p_chance = pChance,
        .trigger_params = triggerParams,
        .method = method
    };

    int res = 0;
    int handled = 0;
    if (mod_id[0]) {
        handled = skill_dispatch_test_roll(&roll_ctx, &res);
    }

    if (!handled) {
        typedef int (*fn_test_roll)(void*, void*, float*, float*, void*, void*);
        res = H[192].orig ? ((fn_test_roll)H[192].orig)(self, statModifier, pRoll, pChance, triggerParams, method) : 0;
        if (mod_id[0]) {
            skill_dispatch_test_roll_post(&roll_ctx, res);
        }
    }

    // 通用结构化日志与骰子 HUD 播报
    PROTECT({
        if (mod_id[0]) {
            float roll_v = pRoll ? *pRoll : -1.0f;
            float chance_v = pChance ? *pChance : -1.0f;
            flog("[AB_TRACE] EVT=TEST_ROLL owner=P%d mod=%s res=%d roll=%.3f chance=%.3f handled=%d",
                 owner_pidx, mod_id, res, roll_v, chance_v, handled);

            if (pChance && *pChance < 0.999f && *pChance > 0.0001f && pRoll) {
                const char* hero = skill_dispatch_get_display_name(owner_bot);
                const char* skill = "技能";
                if (strstr(mod_id, "armor_break") != NULL) skill = "破甲";
                else if (strstr(mod_id, "armor") != NULL) skill = "护甲";
                else if (strstr(mod_id, "burn") != NULL) skill = "燃烧";
                else if (strstr(mod_id, "bleed") != NULL) skill = "流血";
                else if (strstr(mod_id, "stun") != NULL) skill = "眩晕";
                else if (strstr(mod_id, "shock") != NULL) skill = "冲击";
                else if (strstr(mod_id, "leak") != NULL) skill = "能量汲取";
                else if (strstr(mod_id, "evade") != NULL) skill = "规避";
                else if (strstr(mod_id, "nullify") != NULL) skill = "驱散";
                else skill = mod_id;

                if (res) {
                    flog("ROLL_DICE_PASS: [%s] %s PASS! (Roll: %.1f%% < %.1f%%, mod=%s)",
                         hero, skill, roll_v * 100.0f, chance_v * 100.0f, mod_id);
                    combat_overlay_push("[%s] %s PASS! (Roll: %.1f%% < %.1f%%)",
                                        hero, skill, roll_v * 100.0f, chance_v * 100.0f);
                } else {
                    flog("ROLL_DICE_FAIL: [%s] %s FAIL (Roll: %.1f%% >= %.1f%%, mod=%s)",
                         hero, skill, roll_v * 100.0f, chance_v * 100.0f, mod_id);
                    combat_overlay_push("[%s] %s FAIL (Roll: %.1f%% >= %.1f%%)",
                                        hero, skill, roll_v * 100.0f, chance_v * 100.0f);
                }
            }
        }
    });

    return res;
}

int32_t hook_193(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    static int s_log_dead = 0;
    if (s_log_dead++ < 20) {
        flog("PFS_IS_TEAM_DEAD (0x00E3D84C): self=%p -> returning 0 (alive)", self);
    }
    return 0;
}

// slot 194 (0x00DACB84): PlayerAttributes.get_Unstoppable -> unstoppable armor (immune to hit react / flinch)
int hook_194(void* self) {
    if (!self || !obj_ok(self)) return 0;
    int is_p0 = is_player0_attr(self);
    const char* bot_id = is_p0 ? g_p0_bot_id : g_p1_bot_id;
    int heavy_only_unstop = (bot_id && (strstr(bot_id, "ramjet") != NULL || strstr(bot_id, "grimlock") != NULL));
    if (heavy_only_unstop) {
        // 重击专属霸体角色（喷气机、钢锁）：严格仅在 HeavyCharge / HeavyAttack 实时状态返回 1，
        // 严禁在 HitReact/受击硬直/格挡/待机态因缓冲输入或计时器残留提前进入霸体！
        int in_heavy = 0;
        PROTECT({
            void* pc = is_p0 ? g_p0_controller : g_p1_controller;
            if (pc && obj_ok(pc)) {
                void* cur_state = *(void**)((char*)pc + 0x48);
                if (cur_state && obj_ok(cur_state)) {
                    void* sname_obj = *(void**)((char*)cur_state + 0x10);
                    if (sname_obj && obj_ok(sname_obj)) {
                        char sname[32] = {0};
                        read_str(sname_obj, sname, sizeof(sname));
                        if (strcmp(sname, "HeavyAttack") == 0 || strcmp(sname, "HeavyCharge") == 0) {
                            in_heavy = 1;
                        }
                    }
                }
            }
        });
        return in_heavy;
    }

    typedef int (*fn_get_bool)(void*);
    int orig_val = H[194].orig ? ((fn_get_bool)H[194].orig)(self) : 0;
    if (orig_val) return 1;

    int ret_val = 0;
    PROTECT({
        uint64_t now_ms = propgo_now_ms();

        // 1. Buff timer check (activated via ApplyBuff for motormaster_dash_unstoppable, motormaster_sp2_unstoppable, etc.)
        if (is_p0 && now_ms < g_p0_unstoppable_end_ms) {
            ret_val = 1;
            break;
        }
        if (!is_p0 && now_ms < g_p1_unstoppable_end_ms) {
            ret_val = 1;
            break;
        }

        // 2. Real-time StateMachine check (zero-delay safety net for Dash & Heavy)
        void* pc = is_p0 ? g_p0_controller : g_p1_controller;
        if (pc && obj_ok(pc) && bot_id && bot_id[0]) {
            void* cur_state = *(void**)((char*)pc + 0x48);
            if (cur_state && obj_ok(cur_state)) {
                void* sname_obj = *(void**)((char*)cur_state + 0x10);
                if (sname_obj && obj_ok(sname_obj)) {
                    char sname[32] = {0};
                    read_str(sname_obj, sname, sizeof(sname));
                    // Motormaster dashing:
                    // 确认只在以下两个状态获得：a)从远距离发起前冲攻击，发起到结束的过程获得不可阻挡，不能超过时间；b)sp2发动时获得，总计4秒。
                    if (strstr(bot_id, "motormaster") != NULL) {
                        int pidx = is_p0 ? 0 : 1;
                        if (strcmp(sname, "Dash") == 0) {
                            if (skill_is_motormaster_dashing_unstoppable(pidx)) {
                                ret_val = 1;
                                break;
                            }
                        } else if (strcmp(sname, "Attack") == 0) {
                            // DashAttack (从 Dash 切入的冲锋挥砍第一击)
                            if (skill_is_motormaster_dashing_unstoppable(pidx) && g_base) {
                                typedef bool (*fn_is_dash_att)(void*, void*);
                                fn_is_dash_att is_dash_att = (fn_is_dash_att)(g_base + 0x1175508); // PlayerController.get_IsDashAttacking
                                if (is_dash_att && is_dash_att(pc, NULL)) {
                                    ret_val = 1;
                                    break;
                                }
                            }
                        }
                    }
                    // Ramjet heavy attack charge or flight:
                    if (strstr(bot_id, "ramjet") != NULL && 
                        (strcmp(sname, "HeavyCharge") == 0 || strcmp(sname, "HeavyAttack") == 0)) {
                        ret_val = 1;
                        break;
                    }
                    // Grimlock heavy attack:
                    if (strstr(bot_id, "grimlock") != NULL && 
                        (strcmp(sname, "HeavyCharge") == 0 || strcmp(sname, "HeavyAttack") == 0)) {
                        ret_val = 1;
                        break;
                    }
                }
            }
        }
    });

    return ret_val;
}

// slot 195 (0x00DACA4C): PlayerAttributes.get_PowerGainRate -> power rate boost
float hook_195(void* self) {
    if (!self || !obj_ok(self)) return 1.0f;
    typedef float (*fn_get_float)(void*);
    float orig_rate = H[195].orig ? ((fn_get_float)H[195].orig)(self) : 1.0f;
    int is_p0 = is_player0_attr(self);
    float mod = skill_dispatch_power_gain_rate_mod(is_p0 ? 0 : 1);
    if (mod >= 0.0f) {
        orig_rate *= mod;
    }
    return orig_rate;
}

// slot 196 (0x00DACB04): PlayerAttributes.get_ReflectProjectileModifier -> projectile reflection
float hook_196(void* self) {
    if (!self || !obj_ok(self)) return 0.0f;
    int is_p0 = is_player0_attr(self);
    int pidx = is_p0 ? 0 : 1;
    // S 技动画期间无敌不可打断，严禁触发投射物反射以免终止 S 技动作
    if (skill_is_special_attacking(pidx)) {
        return 0.0f;
    }

    typedef float (*fn_get_float)(void*);
    float orig_val = H[196].orig ? ((fn_get_float)H[196].orig)(self) : 0.0f;
    if (orig_val > 0.0f) return orig_val;

    float reflect_mod = 0.0f;
    if (skill_dispatch_reflect_proj(pidx, &reflect_mod)) {
        return reflect_mod;
    }
    return 0.0f;
}

typedef struct {
    const char* name;
    uint8_t hits;
} SPMoveHitEntry;

static const SPMoveHitEntry s_sp_moves[] = {
    { "move_arcee_special_01", 1 },
    { "move_arcee_special_02", 2 },
    { "move_barricade_special_01", 2 },
    { "move_barricade_special_02", 3 },
    { "move_blackout_special_01", 2 },
    { "move_blaster_special_01", 1 },
    { "move_blaster_special_02", 3 },
    { "move_bludgeon_special_01", 4 },
    { "move_bludgeon_special_02", 3 },
    { "move_blitzwing_jet_s1", 2 },
    { "move_blitzwing_jet_s2", 3 },
    { "move_blitzwing_tank_s1", 1 },
    { "move_blitzwing_tank_s2", 3 },
    { "move_bonecrusher_special_01", 2 },
    { "move_bonecrusher_special_02", 3 },
    { "move_bugbite_special_01", 3 },
    { "move_bugbite_special_02", 2 },
    { "move_bumblebee_gs_special_01", 2 },
    { "move_bumblebee_gs_special_02", 2 },
    { "move_bumblebee_special_01", 3 },
    { "move_bumblebee_special_02", 3 },
    { "move_cheetor_special_01", 2 },
    { "move_cheetor_special_02", 2 },
    { "move_cliffjumper_special_01", 1 },
    { "move_cyclonus_special_01", 2 },
    { "move_cyclonus_special_02", 1 },
    { "move_deadend_special_01", 3 },
    { "move_deadend_special_02", 2 },
    { "move_dinobot_special_01", 3 },
    { "move_dinobot_special_02", 4 },
    { "move_dirge_special_01", 2 },
    { "move_dirge_special_02", 2 },
    { "move_drift_special_01", 2 },
    { "move_drift_special_02", 2 },
    { "move_galvatron_special_01", 1 },
    { "move_galvatron_special_02", 1 },
    { "move_grimlock_special_01", 2 },
    { "move_grimlock_special_02", 2 },
    { "move_grindor_special_01", 2 },
    { "move_grindor_special_02", 3 },
    { "move_hotrod_special_01", 2 },
    { "move_hotrod_special_02", 2 },
    { "move_hound_special_01", 1 },
    { "move_ironhide_gs_special_01", 3 },
    { "move_ironhide_gs_special_02", 2 },
    { "move_ironhide_special_01", 2 },
    { "move_jazz_special_01", 3 },
    { "move_jazz_special_02", 1 },
    { "move_jetfire_special_01", 1 },
    { "move_jetfire_special_02", 3 },
    { "move_kickback_special_01", 2 },
    { "move_kickback_special_02", 10 },
    { "move_lifeline_special_01", 2 },
    { "move_lifeline_special_02", 3 },
    { "move_megatron_gs_special_01", 2 },
    { "move_megatron_gs_special_02", 1 },
    { "move_megatron_special_01", 2 },
    { "move_megatron_special_02", 1 },
    { "move_megatronus_special_01", 1 },
    { "move_megatronus_special_02", 2 },
    { "move_mirage_special_01", 2 },
    { "move_mirage_special_02", 2 },
    { "move_mirage_special_02_alt", 1 },
    { "move_mirage_special_02_alt_v2", 1 },
    { "move_mixmaster_special_01", 1 },
    { "move_mixmaster_special_02", 1 },
    { "move_motormaster_special_02", 3 },
    { "move_necrotronus_special_01", 7 },
    { "move_necrotronus_special_02", 9 },
    { "move_nemesis_gs_special_01", 3 },
    { "move_nemesis_gs_special_02", 3 },
    { "move_onslaught_special_02", 2 },
    { "move_optimus_gs_special_01", 3 },
    { "move_optimus_gs_special_02", 3 },
    { "move_optimus_special_01", 1 },
    { "move_optimus_special_02", 3 },
    { "move_primal_special_01", 1 },
    { "move_primal_special_02", 4 },
    { "move_prowl_special_01", 4 },
    { "move_prowl_special_02", 2 },
    { "move_ramjet_special_02", 1 },
    { "move_ratchet_special_01", 2 },
    { "move_ratchet_special_02", 3 },
    { "move_rhinox_special_01", 2 },
    { "move_rhinox_special_02", 11 },
    { "move_rodimus_gs_special_02", 1 },
    { "move_scorponok_special_02", 1 },
    { "move_sharkticon_brawler_special_01", 2 },
    { "move_sharkticon_brawler_special_02", 3 },
    { "move_sharkticon_demolitions_special_01", 2 },
    { "move_sharkticon_demolitions_special_02", 1 },
    { "move_sharkticon_gold_special_02", 2 },
    { "move_sharkticon_scout_special_01", 4 },
    { "move_sharkticon_scout_special_02", 2 },
    { "move_sharkticon_tactician_special_01", 3 },
    { "move_sharkticon_tactician_special_02", 3 },
    { "move_sharkticon_tech_special_01", 1 },
    { "move_sharkticon_tech_special_02", 1 },
    { "move_sharkticon_warrior_special_01", 4 },
    { "move_sharkticon_warrior_special_02", 2 },
    { "move_shockwave_special_01", 1 },
    { "move_shockwave_special_02", 3 },
    { "move_sideswipe_special_01", 4 },
    { "move_sideswipe_special_02", 3 },
    { "move_skywarp_special_01", 1 },
    { "move_skywarp_special_01_alt", 2 },
    { "move_skywarp_special_02", 2 },
    { "move_skywarp_special_02_alt", 2 },
    { "move_slipstream_special_01", 3 },
    { "move_slipstream_special_02", 3 },
    { "move_soundblast_special_01", 2 },
    { "move_soundblast_special_02", 2 },
    { "move_soundwave_special_01", 1 },
    { "move_soundwave_special_02", 1 },
    { "move_starscream_special_01", 1 },
    { "move_starscream_special_02", 2 },
    { "move_sunstreak_special_01", 2 },
    { "move_sunstreak_special_02", 4 },
    { "move_tantrum_special_01", 3 },
    { "move_tantrum_special_02", 1 },
    { "move_thundercracker_special_01", 1 },
    { "move_thundercracker_special_02", 2 },
    { "move_ultramagnus_special_02", 1 },
    { "move_vortex_special_01", 1 },
    { "move_vortex_special_02", 2 },
    { "move_waspinator_special_01", 4 },
    { "move_waspinator_special_02", 1 },
    { "move_wheeljack_special_01", 1 },
    { "move_windblade_special_01", 2 },
    { "move_windblade_special_02", 2 },
};

static int get_sp_move_hits(void* attacker_pc, const char* attacker_bot, int sp_tier) {
    if (attacker_pc && obj_ok(attacker_pc)) {
        void* move_seq = *(void**)((char*)attacker_pc + 0xA8);
        if (move_seq && obj_ok(move_seq)) {
            void* move_info = *(void**)((char*)move_seq + 0x20);
            if (move_info && obj_ok(move_info)) {
                void* name_obj = *(void**)((char*)move_info + 0x10);
                if (name_obj && obj_ok(name_obj)) {
                    char mname[64] = {0};
                    if (read_str(name_obj, mname, sizeof(mname)) && mname[0]) {
                        int n = (int)(sizeof(s_sp_moves) / sizeof(s_sp_moves[0]));
                        for (int i = 0; i < n; ++i) {
                            if (strcmp(s_sp_moves[i].name, mname) == 0) {
                                return s_sp_moves[i].hits;
                            }
                        }
                    }
                }
            }
        }
    }
    if (attacker_bot && attacker_bot[0]) {
        const char* suffix = (sp_tier == 1) ? "_special_01" : "_special_02";
        int n = (int)(sizeof(s_sp_moves) / sizeof(s_sp_moves[0]));
        for (int i = 0; i < n; ++i) {
            if (strstr(s_sp_moves[i].name, suffix)) {
                char base_id[32] = {0};
                const char* us = strchr(attacker_bot, '_');
                size_t len = us ? (size_t)(us - attacker_bot) : strlen(attacker_bot);
                if (len > 0 && len < sizeof(base_id)) {
                    strncpy(base_id, attacker_bot, len);
                    base_id[len] = 0;
                    if (strstr(s_sp_moves[i].name, base_id)) {
                        return s_sp_moves[i].hits;
                    }
                }
            }
        }
    }
    return (sp_tier == 1) ? 2 : 2;
}

// slot 197 (0x00DADB68): PlayerAttributes.GetAttackerManaGain
float hook_197(void* self, int32_t attack_level, float mana_gain_pct, int32_t blocked, void* method) {
    if (!self || !obj_ok(self)) return 0.0f;
    float gain = 0.0f;

    // S技不加能量
    if (attack_level & 0x70) {
        return 0.0f;
    }

    int is_p0 = is_player0_attr(self);
    const char* atk_bot = is_p0 ? g_p0_bot_id : g_p1_bot_id;
    if (atk_bot && strstr(atk_bot, "megatronus") != NULL) {
        return 0.0f; // 震天尊主动攻击不产生能量 (仅由火种源自主充能)
    }

    if (is_p0 && g_combat_enemy_mana_gain < 0.8f) {
        // 重生快充 / 畅快压制：我方（P0）加气速度保留上游作者非官方速度（5个近战连击加一格，即 3倍速）
        // 远程小枪 55点, 近战轻 50点, 近战中 75点, 重击 120点
        // (一格 300 点: M 75 + L 50 + L 50 + L 50 + M 75 = 300)
        if (attack_level & 8) { // Ranged
            gain = 55.0f;
        } else if (attack_level & 1) { // Light
            gain = 50.0f;
        } else if (attack_level & 2) { // Medium
            gain = 75.0f;
        } else if (attack_level & 4) { // Heavy
            gain = 120.0f;
        } else {
            return 0.0f;
        }
    } else {
        // 官方原版数值（或敌方攻击）：
        // 远程小枪 0.05格 = 15点, 近战轻 0.05格 = 15点, 近战中 0.1格 = 30点, 重击 0.2格 = 60点
        if (attack_level & 8) { // Ranged
            gain = 15.0f;
        } else if (attack_level & 1) { // Light
            gain = 15.0f;
        } else if (attack_level & 2) { // Medium
            gain = 30.0f;
        } else if (attack_level & 4) { // Heavy
            gain = 60.0f;
        } else {
            return 0.0f;
        }
    }

    if (mana_gain_pct > 0.0f && mana_gain_pct < 1.0f) {
        gain *= mana_gain_pct;
    }

    // 攻击若被成功格挡，攻击方严禁获取能量 (0%)
    if (blocked) {
        return 0.0f;
    }

    // PowerGainRate modifier
    float pgr = hook_195(self);
    if (pgr <= 0.0f) return 0.0f;
    // 敌方(P1)攻击加气：必须遵循 Launcher 菜单设置，且压制突袭(Raid)基地防守节点自带的+100%膨胀，确保各模式一致
    if (!is_p0) {
        if (pgr > 1.0f) pgr = 1.0f;
        gain *= g_combat_enemy_mana_gain;
    }
    gain *= pgr;

    uint64_t now_ms = propgo_now_ms();
    if (is_p0) {
        if (g_p0_power_lock_end_ms > 0 && now_ms < g_p0_power_lock_end_ms) {
            gain = 0.0f;
        }
    } else {
        if (g_p1_power_lock_end_ms > 0 && now_ms < g_p1_power_lock_end_ms) {
            gain = 0.0f;
        }
    }

    static int s_atk_mana_log = 0;
    if (s_atk_mana_log++ < 25) {
        flog("GET_ATK_MANA: is_p0=%d al=%d blk=%d pct=%.2f gain=%.2f (mode=%.2f)", is_p0, attack_level, blocked, mana_gain_pct, gain, g_combat_enemy_mana_gain);
    }
    return gain;
}

// slot 198 (0x00DADCA8): PlayerAttributes.GetDefenderManaGain
float hook_198(void* self, int32_t attack_level, float mana_gain_pct, int32_t blocked, void* method) {
    if (!self || !obj_ok(self)) return 0.0f;
    float gain = 0.0f;

    int is_p0 = is_player0_attr(self);
    const char* def_bot = is_p0 ? g_p0_bot_id : g_p1_bot_id;
    if (def_bot && strstr(def_bot, "megatronus") != NULL) {
        return 0.0f; // 震天尊防守受击不产生能量 (仅由火种源自主充能)
    }
    void* defender_owner = *(void**)((char*)self + 0x28);
    void* attacker_pc = (defender_owner && obj_ok(defender_owner)) ? *(void**)((char*)defender_owner + 0xF8) : NULL;
    if (!attacker_pc) {
        attacker_pc = is_p0 ? g_p1_controller : g_p0_controller;
    }
    const char* attacker_bot = is_p0 ? g_p1_bot_id : g_p0_bot_id;



    if (attack_level & 0x10) {
        // S1: 0.2格 = 60点 (所有HITS打完的总能量，多HITS的每一HIT平摊)
        int hits = get_sp_move_hits(attacker_pc, attacker_bot, 1);
        if (hits < 1) hits = 1;
        gain = 60.0f / (float)hits;
    } else if (attack_level & 0x20) {
        // S2: 0.4格 = 120点 (所有HITS打完的总能量，多HITS的每一HIT平摊)
        int hits = get_sp_move_hits(attacker_pc, attacker_bot, 2);
        if (hits < 1) hits = 1;
        gain = 120.0f / (float)hits;
    } else if (attack_level & 0x40) {
        // S3: 0.5格 = 150点 (所有HITS打完的总能量，按damagePercent平摊)
        float pct = (mana_gain_pct > 0.001f) ? mana_gain_pct : (1.0f / 3.0f);
        gain = 150.0f * pct;
    } else {
        // 普攻受击
        if (is_p0 && g_combat_enemy_mana_gain < 0.8f) {
            // 重生快充 / 畅快压制：我方（P0）在攻击方上游非官方速度基础上提升 20%
            // 远程小枪 55 * 1.2 = 66点
            // 近战轻 50 * 1.2 = 60点
            // 近战中 75 * 1.2 = 90点
            // 重击 120 * 1.2 = 144点
            if (attack_level & 8) { // Ranged
                gain = 66.0f;
            } else if (attack_level & 1) { // Light
                gain = 60.0f;
            } else if (attack_level & 2) { // Medium
                gain = 90.0f;
            } else if (attack_level & 4) { // Heavy
                gain = 144.0f;
            } else {
                return 0.0f;
            }
        } else {
            // 官方基准：在官方攻击方基础提升 20%
            // 远程小枪 15 * 1.2 = 18点
            // 近战轻 15 * 1.2 = 18点
            // 近战中 30 * 1.2 = 36点
            // 重击 60 * 1.2 = 72点
            if (attack_level & 8) { // Ranged
                gain = 18.0f;
            } else if (attack_level & 1) { // Light
                gain = 18.0f;
            } else if (attack_level & 2) { // Medium
                gain = 36.0f;
            } else if (attack_level & 4) { // Heavy
                gain = 72.0f;
            } else {
                return 0.0f;
            }
        }

        if (mana_gain_pct > 0.0f && mana_gain_pct < 1.0f) {
            gain *= mana_gain_pct;
        }
    }

    // 攻击若被成功格挡，受击方能量获取减半 (50%)
    if (blocked) {
        gain *= 0.5f;
    }

    // PowerGainRate modifier
    float pgr = hook_195(self);
    if (pgr <= 0.0f) return 0.0f;
    // 敌方(P1)受击加气：压制突袭(Raid)基地防守节点自带的+100%膨胀，确保各模式一致
    if (!is_p0) {
        if (pgr > 1.0f) pgr = 1.0f;
    }
    gain *= pgr;

    // 敌方受击加气倍率 (官方原版 1.0x, 重生快充 0.5x, 畅快压制 0.2x)
    if (!is_p0) {
        gain *= g_combat_enemy_mana_gain;
    } else {
        gain *= g_combat_player_mana_gain;
    }

    uint64_t now_ms = propgo_now_ms();
    if (is_p0) {
        if (g_p0_power_lock_end_ms > 0 && now_ms < g_p0_power_lock_end_ms) {
            gain = 0.0f;
        }
    } else {
        if (g_p1_power_lock_end_ms > 0 && now_ms < g_p1_power_lock_end_ms) {
            gain = 0.0f;
        }
    }

    static int s_def_mana_log = 0;
    if (s_def_mana_log++ < 25) {
        flog("GET_DEF_MANA: is_p0=%d al=%d blk=%d enemy_mult=%.2f gain=%.2f", is_p0, attack_level, blocked, g_combat_enemy_mana_gain, gain);
    }
    return gain;
}


// ---------------- TFTF Jukebox & Custom Music Integration ----------------
static JavaVM* s_jvm = NULL;
static jclass s_music_class = NULL;
static jmethodID s_play_cat_mid = NULL;
static jmethodID s_set_vol_mid = NULL;
static jmethodID s_pause_mid = NULL;
static jmethodID s_stop_mid = NULL;
static jmethodID s_fadeout_mid = NULL;
static jmethodID s_reset_quest_mid = NULL;
static jmethodID s_complete_quest_mid = NULL;

static char s_pending_category[64] = {0};

static void native_play_music_category(const char* cat) {
    if (!cat || !cat[0]) return;
    if (!s_jvm || !s_music_class || !s_play_cat_mid) {
        LOG("[Jukebox] Not yet ready, queuing pending category: %s", cat);
        strncpy(s_pending_category, cat, sizeof(s_pending_category) - 1);
        s_pending_category[sizeof(s_pending_category) - 1] = '\0';
        return;
    }
    JNIEnv* env = NULL;
    jint res = (*s_jvm)->GetEnv(s_jvm, (void**)&env, JNI_VERSION_1_6);
    int need_detach = 0;
    if (res == JNI_EDETACHED) {
        if ((*s_jvm)->AttachCurrentThread(s_jvm, &env, NULL) != JNI_OK) return;
        need_detach = 1;
    } else if (res != JNI_OK || !env) {
        return;
    }
    LOG("[Jukebox] native_play_music_category calling JNI: %s", cat);
    jstring jcat = (*env)->NewStringUTF(env, cat);
    if (jcat) {
        (*env)->CallStaticVoidMethod(env, s_music_class, s_play_cat_mid, jcat);
        (*env)->DeleteLocalRef(env, jcat);
    }
    if (need_detach) (*s_jvm)->DetachCurrentThread(s_jvm);
}

static void native_set_custom_music_volume(float vol) {
    if (!s_jvm || !s_music_class || !s_set_vol_mid) return;
    JNIEnv* env = NULL;
    jint res = (*s_jvm)->GetEnv(s_jvm, (void**)&env, JNI_VERSION_1_6);
    int need_detach = 0;
    if (res == JNI_EDETACHED) {
        if ((*s_jvm)->AttachCurrentThread(s_jvm, &env, NULL) != JNI_OK) return;
        need_detach = 1;
    } else if (res != JNI_OK || !env) {
        return;
    }
    (*env)->CallStaticVoidMethod(env, s_music_class, s_set_vol_mid, (jfloat)vol);
    if (need_detach) (*s_jvm)->DetachCurrentThread(s_jvm);
}

static void native_pause_custom_music(int pause) {
    if (!s_jvm || !s_music_class || !s_pause_mid) return;
    JNIEnv* env = NULL;
    jint res = (*s_jvm)->GetEnv(s_jvm, (void**)&env, JNI_VERSION_1_6);
    int need_detach = 0;
    if (res == JNI_EDETACHED) {
        if ((*s_jvm)->AttachCurrentThread(s_jvm, &env, NULL) != JNI_OK) return;
        need_detach = 1;
    } else if (res != JNI_OK || !env) {
        return;
    }
    (*env)->CallStaticVoidMethod(env, s_music_class, s_pause_mid, (jboolean)(pause ? JNI_TRUE : JNI_FALSE));
    if (need_detach) (*s_jvm)->DetachCurrentThread(s_jvm);
}

static void native_stop_custom_music(void) {
    if (!s_jvm || !s_music_class || !s_stop_mid) return;
    JNIEnv* env = NULL;
    jint res = (*s_jvm)->GetEnv(s_jvm, (void**)&env, JNI_VERSION_1_6);
    int need_detach = 0;
    if (res == JNI_EDETACHED) {
        if ((*s_jvm)->AttachCurrentThread(s_jvm, &env, NULL) != JNI_OK) return;
        need_detach = 1;
    } else if (res != JNI_OK || !env) {
        return;
    }
    (*env)->CallStaticVoidMethod(env, s_music_class, s_stop_mid);
    if (need_detach) (*s_jvm)->DetachCurrentThread(s_jvm);
}

static void native_fadeout_custom_music(int duration_ms) {
    if (!s_jvm || !s_music_class || !s_fadeout_mid) return;
    JNIEnv* env = NULL;
    jint res = (*s_jvm)->GetEnv(s_jvm, (void**)&env, JNI_VERSION_1_6);
    int need_detach = 0;
    if (res == JNI_EDETACHED) {
        if ((*s_jvm)->AttachCurrentThread(s_jvm, &env, NULL) != JNI_OK) return;
        need_detach = 1;
    } else if (res != JNI_OK || !env) {
        return;
    }
    (*env)->CallStaticVoidMethod(env, s_music_class, s_fadeout_mid, (jint)duration_ms);
    if (need_detach) (*s_jvm)->DetachCurrentThread(s_jvm);
}

void native_reset_quest_music(void) {
    if (!s_jvm || !s_music_class || !s_reset_quest_mid) return;
    JNIEnv* env = NULL;
    jint res = (*s_jvm)->GetEnv(s_jvm, (void**)&env, JNI_VERSION_1_6);
    int need_detach = 0;
    if (res == JNI_EDETACHED) {
        if ((*s_jvm)->AttachCurrentThread(s_jvm, &env, NULL) != JNI_OK) return;
        need_detach = 1;
    } else if (res != JNI_OK || !env) {
        return;
    }
    LOG("[Jukebox] native_reset_quest_music calling JNI");
    (*env)->CallStaticVoidMethod(env, s_music_class, s_reset_quest_mid);
    if (need_detach) (*s_jvm)->DetachCurrentThread(s_jvm);
}

void native_on_quest_complete_music(void) {
    if (!s_jvm || !s_music_class || !s_complete_quest_mid) return;
    JNIEnv* env = NULL;
    jint res = (*s_jvm)->GetEnv(s_jvm, (void**)&env, JNI_VERSION_1_6);
    int need_detach = 0;
    if (res == JNI_EDETACHED) {
        if ((*s_jvm)->AttachCurrentThread(s_jvm, &env, NULL) != JNI_OK) return;
        need_detach = 1;
    } else if (res != JNI_OK || !env) {
        return;
    }
    LOG("[Jukebox] native_on_quest_complete_music calling JNI");
    (*env)->CallStaticVoidMethod(env, s_music_class, s_complete_quest_mid);
    if (need_detach) (*s_jvm)->DetachCurrentThread(s_jvm);
}

static int questflow_is_in_gameboard(void* qf) {
    if (!obj_ok(qf)) return 0;
    // Check Gameboard _gameBoard at offset 0x50
    void* gb = *(void**)((uintptr_t)qf + 0x50);
    if (obj_ok(gb)) return 1;
    // Check QuestFlow.State _state at offset 0x30:
    // 0=TeamSelect, 1=BeginQuest, 2=ResyncQuest, 3=UpdateBCG,
    // 4=LoadGameBoard, 5=OpenScreens, 6=SetupHud, 7=GameBoardReady, 8=Expired, 9=QuestCompleted
    int state = *(int32_t*)((uintptr_t)qf + 0x30);
    if (state == 9) {
        native_on_quest_complete_music();
    }
    if (state >= 4 && state <= 7) return 1;
    return 0;
}

static const char* get_current_flow_music_category(void) {
    if (!g_base) return "main";
    void* (*get_fm_inst)(void*) = (void*(*)(void*))(g_base + 0xDC8D58);
    void* fm = get_fm_inst ? get_fm_inst(NULL) : NULL;
    if (!obj_ok(fm)) return "main";

    // 1) First check inProgressFlow
    void* (*get_in_prog)(void*, void*) = (void*(*)(void*, void*))(g_base + 0xDC8DF4);
    void* in_prog = get_in_prog ? get_in_prog(fm, NULL) : NULL;
    if (obj_ok(in_prog)) {
        void* klass = *(void**)in_prog;
        if (obj_ok(klass)) {
            const char* kname = *(const char**)((uintptr_t)klass + 0x10);
            if (kname) {
                if (strstr(kname, "PVPRaidFlow") != NULL || strstr(kname, "Raid") != NULL) return "raid";
                if (strstr(kname, "PVPFlow") != NULL) return "arena";
                if (strstr(kname, "QuestFlow") != NULL) {
                    if (questflow_is_in_gameboard(in_prog)) return "quest";
                    return "main";
                }
                if (strstr(kname, "HomeFlow") != NULL) return "main";
            }
        }
    }

    // 2) Check active flow
    void* (*get_active)(void*, void*) = (void*(*)(void*, void*))(g_base + 0xDC913C);
    void* active = get_active ? get_active(fm, NULL) : NULL;
    if (obj_ok(active)) {
        void* klass = *(void**)active;
        if (obj_ok(klass)) {
            const char* kname = *(const char**)((uintptr_t)klass + 0x10);
            if (kname) {
                if (strstr(kname, "PVPRaidFlow") != NULL || strstr(kname, "Raid") != NULL) return "raid";
                if (strstr(kname, "PVPFlow") != NULL) return "arena";
                if (strstr(kname, "QuestFlow") != NULL) {
                    if (questflow_is_in_gameboard(active)) return "quest";
                    return "main";
                }
                if (strstr(kname, "HomeFlow") != NULL) return "main";
            }
        }
    }

    // 3) Inspect Stack<Flow> _flowStack at offset 0x18
    void* stack = *(void**)((uintptr_t)fm + 0x18);
    if (obj_ok(stack)) {
        void* arr = *(void**)((uintptr_t)stack + 0x10);
        int32_t size = *(int32_t*)((uintptr_t)stack + 0x18);
        if (obj_ok(arr) && size > 0 && size < 64) {
            void** items = (void**)((uintptr_t)arr + 0x20);
            for (int i = size - 1; i >= 0; i--) {
                void* flow = items[i];
                if (!obj_ok(flow)) continue;
                void* klass = *(void**)flow;
                if (!obj_ok(klass)) continue;
                const char* kname = *(const char**)((uintptr_t)klass + 0x10);
                if (!kname) continue;
                if (strstr(kname, "FightFlow") != NULL) continue;
                if (strstr(kname, "PVPRaidFlow") != NULL || strstr(kname, "Raid") != NULL) return "raid";
                if (strstr(kname, "PVPFlow") != NULL) return "arena";
                if (strstr(kname, "QuestFlow") != NULL) {
                    if (questflow_is_in_gameboard(flow)) return "quest";
                    return "main";
                }
                if (strstr(kname, "HomeFlow") != NULL) return "main";
            }
        }
    }

    return "main";
}

static const char* get_current_fight_music_category(void) {
    if (!g_base) return "fight";
    void* (*get_fm_inst)(void*) = (void*(*)(void*))(g_base + 0xDC8D58);
    void* fm = get_fm_inst ? get_fm_inst(NULL) : NULL;
    if (!obj_ok(fm)) return "fight";

    void* (*get_active)(void*, void*) = (void*(*)(void*, void*))(g_base + 0xDC913C);
    void* flow = get_active ? get_active(fm, NULL) : NULL;
    if (!obj_ok(flow)) {
        void* (*get_in_prog)(void*, void*) = (void*(*)(void*, void*))(g_base + 0xDC8DF4);
        flow = get_in_prog ? get_in_prog(fm, NULL) : NULL;
    }

    if (obj_ok(flow)) {
        void* klass = *(void**)flow;
        if (obj_ok(klass)) {
            const char* kname = *(const char**)((uintptr_t)klass + 0x10);
            if (kname && strstr(kname, "FightFlow") != NULL) {
                void* initInfo = *(void**)((uintptr_t)flow + 0x28);
                if (obj_ok(initInfo)) {
                    int32_t fightType = *(int32_t*)((uintptr_t)initInfo + 0x4C);
                    LOG("[Jukebox] FightFlow detected: fightType=%d", fightType);
                    if (fightType == 1 || fightType == 2) return "arena"; // PVP or DUEL
                    if (fightType == 4) return "raid";                    // PVPRAID
                    return "fight";
                }
            }
        }
    }

    const char* underlying = get_current_flow_music_category();
    if (strcmp(underlying, "arena") == 0 || strcmp(underlying, "raid") == 0) {
        return underlying;
    }

    return "fight";
}

void* hook_199(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    char name[128] = {0};
    if (obj_ok(a0)) {
        read_str(a0, name, sizeof(name));
    }
    LOG("FABRIC_PLAY_MUSIC: clip='%s'", name);

    int custom_music = tftf_get_enable_custom_music();
    if (!custom_music) {
        native_stop_custom_music();
        return H[199].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    }

    if (strcmp(name, "music_fe") == 0) {
        if (g_base) ((void(*)(void*))(g_base + 0xB5085C))(NULL); // FabricControl.StopMusic
        const char* cat = get_current_flow_music_category();
        native_play_music_category(cat);
    } else if (strcmp(name, "music_questboard") == 0) {
        if (g_base) ((void(*)(void*))(g_base + 0xB5085C))(NULL); // FabricControl.StopMusic
        native_play_music_category("quest");
    } else if (strcmp(name, "music_fight_loop") == 0) {
        if (g_base) ((void(*)(void*))(g_base + 0xB5085C))(NULL); // FabricControl.StopMusic
        const char* cat = get_current_fight_music_category();
        native_play_music_category(cat);
    } else if (strcmp(name, "music_gacha") == 0) {
        native_stop_custom_music();
        return H[199].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    } else if (strcmp(name, "music_prefight") == 0) {
        native_fadeout_custom_music(250);
    }

    return NULL;
}

void* hook_200(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* r = H[200].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    if (g_base) {
        float vol = ((float(*)(void*))(g_base + 0xB509D4))(NULL);
        native_set_custom_music_volume(vol);
    }
    return r;
}

void* hook_201(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    int bPause = (int)(uintptr_t)a0;
    LOG("[Jukebox] FabricControl.PauseMusic: pause=%d", bPause);
    native_pause_custom_music(bPause);
    return H[201].orig(a0, a1, a2, a3, a4, a5, a6, a7);
}

void* hook_202(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    volatile int was_swapping = 0;
    PROTECT({
        if (obj_ok(a0)) {
            was_swapping = (*(uint8_t*)((uintptr_t)a0 + 0x304) != 0);
        }
    });
    void* r = H[202].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    if (tftf_get_enable_custom_music()) {
        if (was_swapping) {
            LOG("[Jukebox] CHAR_DETAIL_ENTER skipped while swapping bot (_swapingActor=1)");
        } else {
            native_play_music_category("bot_showcase");
        }
    }
    return r;
}

void* hook_203(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* r = H[203].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    if (tftf_get_enable_custom_music()) {
        const char* cat = get_current_flow_music_category();
        LOG("[Jukebox] CHAR_DETAIL_EXIT -> %s", cat);
        native_play_music_category(cat);
    }
    return r;
}

void* hook_204(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    int bPause = (int)(uintptr_t)a0;
    LOG("[Jukebox] FabricControl.Pause: pause=%d", bPause);
    native_pause_custom_music(bPause);
    return H[204].orig(a0, a1, a2, a3, a4, a5, a6, a7);
}

void* hook_205(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* r = H[205].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    if (tftf_get_enable_custom_music()) {
        LOG("[Jukebox] PVPFlow.Enter -> arena");
        native_play_music_category("arena");
    }
    return r;
}

void* hook_206(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* r = H[206].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    if (tftf_get_enable_custom_music()) {
        LOG("[Jukebox] PVPFlow.Resume -> arena");
        native_play_music_category("arena");
    }
    return r;
}

void* hook_207(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* r = H[207].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    if (tftf_get_enable_custom_music()) {
        LOG("[Jukebox] PVPRaidFlow.Enter -> raid");
        native_play_music_category("raid");
    }
    return r;
}

void* hook_208(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* r = H[208].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    if (tftf_get_enable_custom_music()) {
        LOG("[Jukebox] PVPRaidFlow.Resume -> raid");
        native_play_music_category("raid");
    }
    return r;
}

void* hook_209(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* r = H[209].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    if (tftf_get_enable_custom_music()) {
        if (questflow_is_in_gameboard(a0)) {
            LOG("[Jukebox] QuestFlow.Enter (in gameboard) -> quest");
            native_play_music_category("quest");
        } else {
            LOG("[Jukebox] QuestFlow.Enter (before map) -> keep main");
        }
    }
    return r;
}

void* hook_210(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* r = H[210].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    if (tftf_get_enable_custom_music()) {
        if (questflow_is_in_gameboard(a0)) {
            LOG("[Jukebox] QuestFlow.Resume (in gameboard) -> quest");
            native_play_music_category("quest");
        } else {
            LOG("[Jukebox] QuestFlow.Resume (not in gameboard) -> main");
            native_play_music_category("main");
        }
    }
    return r;
}

void* hook_211(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* r = H[211].orig(a0, a1, a2, a3, a4, a5, a6, a7);
    if (tftf_get_enable_custom_music()) {
        LOG("[Jukebox] HomeFlow.Resume -> main");
        native_play_music_category("main");
    }
    return r;
}

// slot 212 DASH_ENTER (0x0117E4AC): PlayerDashState.OnEnter -> track dash start timestamp
void* hook_212(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* r = H[212].orig ? H[212].orig(a0, a1, a2, a3, a4, a5, a6, a7) : NULL;
    PROTECT({
        void* pc = fld_p(a0, 0x18);
        if (pc && obj_ok(pc)) {
            int32_t pidx = *(int32_t*)((uintptr_t)pc + 0xF4);
            uint64_t now_ms = propgo_now_ms();
            if (pidx == 0) {
                s_p0_last_dash_ms = now_ms;
                g_p0_true_dash_enter_ms = now_ms;
                g_p0_controller = pc;
                skill_dispatch_attack_start(0, 32);
                flog("DASH_ENTER (0x0117E4AC) on P0: dash timestamp updated (now_ms=%llu)", (unsigned long long)now_ms);
            } else if (pidx == 1) {
                s_p1_last_dash_ms = now_ms;
                g_p1_true_dash_enter_ms = now_ms;
                g_p1_controller = pc;
                skill_dispatch_attack_start(1, 32);
                flog("DASH_ENTER (0x0117E4AC) on P1: dash timestamp updated (now_ms=%llu)", (unsigned long long)now_ms);
            }
        }
    });
    return r;
}


static int il2cpp_string_equals_ascii(void* s, const char* ascii) {
    if (!s || !obj_ok(s)) return 0;
    int32_t len = *(int32_t*)((char*)s + 0x10);
    int ascii_len = (int)strlen(ascii);
    if (len != ascii_len) return 0;
    uint16_t* ch = (uint16_t*)((char*)s + 0x14);
    for (int i = 0; i < len; i++) {
        char c1 = (char)ch[i];
        char c2 = ascii[i];
        if (c1 >= 'A' && c1 <= 'Z') c1 += 32;
        if (c2 >= 'A' && c2 <= 'Z') c2 += 32;
        if (c1 != c2) return 0;
    }
    return 1;
}

// ---------------------------------------------------------------------------
// PlayerController.PlayAnimatorState (0x11799C0) Hook
// Blitzwing Triple-Changer heavy attack character animation redirection:
//   - Tank Mode (0): plays HeavyAttack (-1715759148 -> Base.HeavyAttack: megatron_GS_attackHeavy + move_heavy_megatron_gs_shoot)
//   - Jet Mode (1):  redirects HeavyAttack to Misc01 (732291567 -> Base.Misc01: Ramjet_Normal_attackHeavy + move_heavy_ramjet_donut)
// ---------------------------------------------------------------------------
extern int skill_blitzwing_get_mode(int player_index);
typedef void (*fn_pc_playanim_t)(void* pc, int32_t hash, float normalized_time, void* method);
static fn_pc_playanim_t orig_PC_PlayAnimatorState = NULL;

static void hooked_PC_PlayAnimatorState(void* pc, int32_t hash, float normalized_time, void* method) {
    if (pc && obj_ok(pc)) {
        int p = -1;
        if (pc == g_p0_controller) p = 0;
        else if (pc == g_p1_controller) p = 1;
        if (p >= 0) {
            const char* bid = (p == 0) ? g_p0_bot_id : g_p1_bot_id;
            if (bid && strstr(bid, "blitzwing") != NULL) {
                // Animator.StringToHash("HeavyAttack")     == (int32_t)2579208148u  -> "Misc01" (732291567)
                // Animator.StringToHash("SpecialAttack01") == 1809527195           -> "Misc02" ((int32_t)2997661781u)
                // Animator.StringToHash("SpecialAttack02") == (int32_t)4073873441u -> "Misc03" ((int32_t)3316351171u)
                int mode = skill_blitzwing_get_mode(p);
                if (hash == (int32_t)2579208148u) {
                    if (mode == 1) {
                        hash = 732291567;
                        flog("BLITZWING_ANIM: P%d HeavyAttack -> Misc01 (Jet Mode)", p);
                    } else {
                        flog("BLITZWING_ANIM: P%d HeavyAttack (Tank Mode)", p);
                    }
                } else if (hash == 1809527195) {
                    if (mode == 1) {
                        hash = (int32_t)2997661781u;
                        flog("BLITZWING_ANIM: P%d SpecialAttack01 -> Misc02 (Windblade S1, Jet Mode)", p);
                    } else {
                        flog("BLITZWING_ANIM: P%d SpecialAttack01 (Mixmaster S1, Tank Mode)", p);
                    }
                } else if (hash == (int32_t)4073873441u) {
                    if (mode == 1) {
                        hash = (int32_t)3316351171u;
                        flog("BLITZWING_ANIM: P%d SpecialAttack02 -> Misc03 (Sideswipe S2, Jet Mode)", p);
                    } else {
                        flog("BLITZWING_ANIM: P%d SpecialAttack02 (Bludgeon S2, Tank Mode)", p);
                    }
                }
            }
        }
    }
    if (orig_PC_PlayAnimatorState) {
        orig_PC_PlayAnimatorState(pc, hash, normalized_time, method);
    }
}

// ---------------------------------------------------------------------------
// GameplayUtils.HasRangedHeavy (0xB6D404) Hook
//   - Tank Mode (0): true (1)
//   - Jet Mode (1):  false (0)
// ---------------------------------------------------------------------------
typedef int (*fn_has_ranged_heavy_t)(void* pc, void* method);
static fn_has_ranged_heavy_t orig_HasRangedHeavy = NULL;

static int hooked_HasRangedHeavy(void* pc, void* method) {
    if (pc && obj_ok(pc)) {
        int p = -1;
        if (pc == g_p0_controller) p = 0;
        else if (pc == g_p1_controller) p = 1;
        if (p >= 0) {
            const char* bid = (p == 0) ? g_p0_bot_id : g_p1_bot_id;
            if (bid && strstr(bid, "blitzwing") != NULL) {
                int mode = skill_blitzwing_get_mode(p);
                return (mode == 0) ? 1 : 0;
            }
        }
    }
    return orig_HasRangedHeavy ? orig_HasRangedHeavy(pc, method) : 0;
}

// ---------------------------------------------------------------------------
// MoveSequencer.EnterMove (0x100C438) Hook
// Blitzwing Triple-Changer heavy attack dynamic substitution safeguard:
//   - Tank Mode (0): ensures move_heavy_megatron_gs_shoot
//   - Jet Mode (1):  ensures move_heavy_ramjet_donut
// ---------------------------------------------------------------------------
typedef void (*fn_entermove_t)(void* seq, void* move_info, float offset, int queueAll, void* method);
static fn_entermove_t orig_EnterMove = NULL;

static void hooked_EnterMove(void* seq, void* move_info, float offset, int queueAll, void* method) {
    if (move_info && obj_ok(move_info) && g_base && g_strnew) {
        void* move_name = *(void**)((char*)move_info + 0x10);
        if (move_name && obj_ok(move_name)) {
            int p = -1;
            if (g_p0_controller && obj_ok(g_p0_controller) && seq == *(void**)((char*)g_p0_controller + 0xA8)) {
                p = 0;
            } else if (g_p1_controller && obj_ok(g_p1_controller) && seq == *(void**)((char*)g_p1_controller + 0xA8)) {
                p = 1;
            } else if (g_p0_controller && obj_ok(g_p0_controller) && strstr(g_p0_bot_id, "blitzwing") != NULL) {
                if (!g_p1_controller || !obj_ok(g_p1_controller) || seq != *(void**)((char*)g_p1_controller + 0xA8)) {
                    p = 0;
                }
            }
            if (p >= 0) {
                const char* bid = (p == 0) ? g_p0_bot_id : g_p1_bot_id;
                if (bid && strstr(bid, "blitzwing") != NULL) {
                    int mode = skill_blitzwing_get_mode(p);
                    static const struct {
                        const char* tank;
                        const char* jet;
                    } bw_mode_moves[3] = {
                        { "move_heavy_megatron_gs_shoot", "move_heavy_ramjet_donut" },
                        { "move_blitzwing_tank_s1",       "move_blitzwing_jet_s1"   },
                        { "move_blitzwing_tank_s2",       "move_blitzwing_jet_s2"   },
                    };
                    for (int mi = 0; mi < 3; mi++) {
                        int is_tank_move = il2cpp_string_equals_ascii(move_name, bw_mode_moves[mi].tank);
                        int is_jet_move  = il2cpp_string_equals_ascii(move_name, bw_mode_moves[mi].jet);
                        if (!is_tank_move && !is_jet_move) continue;
                        const char* target_mv = (mode == 1 && is_tank_move) ? bw_mode_moves[mi].jet
                                              : (mode == 0 && is_jet_move)  ? bw_mode_moves[mi].tank
                                              : NULL;
                        if (target_mv) {
                            void* moveset = *(void**)((char*)seq + 0x20);
                            if (moveset && obj_ok(moveset)) {
                                typedef void* (*fn_get_move_t)(void* ms, void* name, void* method);
                                fn_get_move_t get_move = (fn_get_move_t)(g_base + 0x100A648);
                                void* swap_str = g_strnew(target_mv);
                                if (swap_str) {
                                    void* swap_move = get_move(moveset, swap_str, NULL);
                                    if (swap_move && obj_ok(swap_move)) {
                                        flog("BLITZWING_MODE: P%d swapped '%s' -> '%s' (mode=%d)",
                                             p, is_tank_move ? bw_mode_moves[mi].tank : bw_mode_moves[mi].jet, target_mv, mode);
                                        move_info = swap_move;
                                    }
                                }
                            }
                        }
                        break;
                    }
                }
            }
        }
    }
    if (orig_EnterMove) {
        orig_EnterMove(seq, move_info, offset, queueAll, method);
    }
}

// ---------------------------------------------------------------------------
// PropsController.SetScale (0xEA1090) Hook
// Blitzwing Triple-Changer dual-prop scale redirection (TransformedStateScaleEvent):
//   - For Blitzwing, applies scale factor to BOTH "transformed" and "transformed_2"
// ---------------------------------------------------------------------------
typedef void (*fn_props_setscale_t)(void* this_props, void* prop_name, float factor, void* method);
static fn_props_setscale_t orig_PropsController_SetScale = NULL;

static void hooked_PropsController_SetScale(void* this_props, void* prop_name, float factor, void* method) {
    if (prop_name && obj_ok(prop_name) && g_base && g_strnew) {
        if (il2cpp_string_equals_ascii(prop_name, "transformed")) {
            int p = -1;
            if (g_p0_controller && obj_ok(g_p0_controller) && *(void**)((char*)g_p0_controller + 0x90) == this_props) p = 0;
            else if (g_p1_controller && obj_ok(g_p1_controller) && *(void**)((char*)g_p1_controller + 0x90) == this_props) p = 1;
            if (p >= 0) {
                const char* bid = (p == 0) ? g_p0_bot_id : g_p1_bot_id;
                if (bid && strstr(bid, "blitzwing") != NULL) {
                    void* s_t2 = g_strnew("transformed_2");
                    if (s_t2 && orig_PropsController_SetScale) {
                        orig_PropsController_SetScale(this_props, s_t2, factor, method);
                    }
                }
            }
        }
    }
    if (orig_PropsController_SetScale) {
        orig_PropsController_SetScale(this_props, prop_name, factor, method);
    }
}

// ---------------------------------------------------------------------------
// PropsController.PlayAnimatorState (0xEA1734) Hook
// Blitzwing Triple-Changer dual-prop animation redirection:
//   - Jet Mode (1): redirects "transformed" animation state to "transformed_2"
// ---------------------------------------------------------------------------
typedef void (*fn_props_playanim_t)(void* this_props, void* prop_name, void* state_name, void* method);
static fn_props_playanim_t orig_PropsController_PlayAnimatorState = NULL;

static void hooked_PropsController_PlayAnimatorState(void* this_props, void* prop_name, void* state_name, void* method) {
    if (prop_name && obj_ok(prop_name) && g_base && g_strnew) {
        if (il2cpp_string_equals_ascii(prop_name, "transformed")) {
            int p = -1;
            if (g_p0_controller && obj_ok(g_p0_controller) && *(void**)((char*)g_p0_controller + 0x90) == this_props) p = 0;
            else if (g_p1_controller && obj_ok(g_p1_controller) && *(void**)((char*)g_p1_controller + 0x90) == this_props) p = 1;
            if (p >= 0) {
                const char* bid = (p == 0) ? g_p0_bot_id : g_p1_bot_id;
                if (bid && strstr(bid, "blitzwing") != NULL) {
                    char sn_buf[64] = {0};
                    if (state_name && obj_ok(state_name)) read_str(state_name, sn_buf, sizeof(sn_buf));
                    int mode = skill_blitzwing_get_mode(p);
                    flog("BLITZWING_PROP: PlayAnimatorState called for 'transformed', state='%s', mode=%d", sn_buf, mode);
                    if (mode == 1) {
                        void* s_t2 = g_strnew("transformed_2");
                        if (s_t2) {
                            prop_name = s_t2;
                        }
                    }
                }
            }
        }
    }
    if (orig_PropsController_PlayAnimatorState) {
        orig_PropsController_PlayAnimatorState(this_props, prop_name, state_name, method);
    }
}

// ---------------------------------------------------------------------------
// PropsController.SetActive (0xEA0DB8) Hook
// Blitzwing Triple-Changer dual-prop dynamic activation:
//   - Tank Mode (0): activates "transformed" (Tank), deactivates "transformed_2"
//   - Jet Mode (1):  activates "transformed_2" (Jet), deactivates "transformed"
//   - Exit transform (active=0): deactivates BOTH "transformed" and "transformed_2"
// ---------------------------------------------------------------------------
typedef void (*fn_props_setactive_t)(void* this_props, void* prop_name, int active, void* client, void* method);
static fn_props_setactive_t orig_PropsController_SetActive = NULL;

static void hooked_PropsController_SetActive(void* this_props, void* prop_name, int active, void* client, void* method) {
    if (prop_name && obj_ok(prop_name) && g_base && g_strnew) {
        int p = -1;
        if (client == g_p0_controller) p = 0;
        else if (client == g_p1_controller) p = 1;
        else if (g_p0_controller && obj_ok(g_p0_controller) && *(void**)((char*)g_p0_controller + 0x90) == this_props) p = 0;
        else if (g_p1_controller && obj_ok(g_p1_controller) && *(void**)((char*)g_p1_controller + 0x90) == this_props) p = 1;

        if (p >= 0) {
            const char* bid = (p == 0) ? g_p0_bot_id : g_p1_bot_id;
            if (bid && strstr(bid, "blitzwing") != NULL) {
                if (il2cpp_string_equals_ascii(prop_name, "transformed")) {
                    int mode = skill_blitzwing_get_mode(p);
                    if (active) {
                        if (mode == 1) {
                            // Jet Mode: redirect to transformed_2
                            void* s_t2 = g_strnew("transformed_2");
                            if (s_t2 && orig_PropsController_SetActive) {
                                orig_PropsController_SetActive(this_props, s_t2, 1, client, method);
                            }
                            if (orig_PropsController_SetActive) {
                                orig_PropsController_SetActive(this_props, prop_name, 0, client, method);
                            }
                            // Trigger HeavyAttack state on transformed_2 immediately
                            void* s_ha = g_strnew("HeavyAttack");
                            if (s_ha && orig_PropsController_PlayAnimatorState) {
                                orig_PropsController_PlayAnimatorState(this_props, s_t2, s_ha, NULL);
                                flog("BLITZWING_PROP: P%d triggered PlayAnimatorState('transformed_2', 'HeavyAttack')", p);
                            }
                            flog("BLITZWING_PROP: P%d activated transformed_2 (Jet Mode)", p);
                            return;
                        } else {
                            // Tank Mode: ensure transformed_2 is deactivated
                            void* s_t2 = g_strnew("transformed_2");
                            if (s_t2 && orig_PropsController_SetActive) {
                                orig_PropsController_SetActive(this_props, s_t2, 0, client, method);
                            }
                            flog("BLITZWING_PROP: P%d activated transformed (Tank Mode)", p);
                        }
                    } else {
                        // Exit transform: deactivate BOTH!
                        void* s_t2 = g_strnew("transformed_2");
                        if (s_t2 && orig_PropsController_SetActive) {
                            orig_PropsController_SetActive(this_props, s_t2, 0, client, method);
                        }
                        flog("BLITZWING_PROP: P%d deactivated both transform props", p);
                    }
                }
            }
        }
    }
    if (active && prop_name && obj_ok(prop_name) && g_base) {
        PROTECT({
            void* prop_data = ((void*(*)(void*, void*, void*))(g_base + 0xEA16C0))(this_props, prop_name, NULL);
            if (prop_data && obj_ok(prop_data)) {
                void* go = *(void**)((char*)prop_data + 0x60);
                if (go && obj_ok(go)) {
                    int self_act = ((int(*)(void*, void*))(g_base + 0x1B50CF8))(go, NULL) ? 1 : 0;
                    if (!self_act) {
                        ((void(*)(void*, int, void*))(g_base + 0x1B50CA8))(go, 1, NULL);
                    }
                }
            }
        });
    }
    if (orig_PropsController_SetActive) {
        orig_PropsController_SetActive(this_props, prop_name, active, client, method);
    }
    if (prop_name && obj_ok(prop_name) && g_base) {
        char pname[48] = {0};
        read_str(prop_name, pname, sizeof(pname));
        if (strcmp(pname, "axe") == 0 || strcmp(pname, "gun") == 0 ||
            strcmp(pname, "sword") == 0 || strcmp(pname, "swordLeft") == 0 ||
            strcmp(pname, "swordRight") == 0) {
            PROTECT({
                void* prop_data = ((void*(*)(void*, void*, void*))(g_base + 0xEA16C0))(this_props, prop_name, NULL);
                int prop_active = -1;
                int go_active_self = -1;
                int go_active_h = -1;
                if (prop_data && obj_ok(prop_data)) {
                    prop_active = *(uint8_t*)((char*)prop_data + 0x81) ? 1 : 0;
                    void* go = *(void**)((char*)prop_data + 0x60);
                    if (go && obj_ok(go)) {
                        go_active_self = ((int(*)(void*, void*))(g_base + 0x1B50CF8))(go, NULL) ? 1 : 0;
                        go_active_h    = ((int(*)(void*, void*))(g_base + 0x1B50D38))(go, NULL) ? 1 : 0;
                    }
                }
                int p = -1;
                if (g_p0_controller && obj_ok(g_p0_controller) && *(void**)((char*)g_p0_controller + 0x90) == this_props) p = 0;
                else if (g_p1_controller && obj_ok(g_p1_controller) && *(void**)((char*)g_p1_controller + 0x90) == this_props) p = 1;
                flog("PROP_SET_ACTIVE_STATE: P%d prop='%s' req=%d prop_is_active=%d go_self=%d go_hier=%d sp_p0=%d sp_p1=%d",
                     p, pname, active ? 1 : 0, prop_active, go_active_self, go_active_h,
                     g_p0_current_special_index, g_p1_current_special_index);
            });
        }
    }
}

// slot 213 GET_SAVE_TEAM_ID (0x01040AC8): QuestUtils.GetSaveTeamIDForCategory(string cat, Phase phase)
void* hook_213(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (a0 && obj_ok(a0)) {
        if (il2cpp_string_equals_ascii(a0, "raid")) {
            if (g_strnew) {
                return g_strnew("raid");
            }
        }
    }
    return H[213].orig(a0, a1, a2, a3, a4, a5, a6, a7);
}

typedef struct {
    int32_t isValid;
    int32_t attackBonus;
    int32_t heroRating;
    int32_t opponentAttackBonus;
    int32_t opponentHeroRating;
} RelativeContenderData;

typedef RelativeContenderData (*fn_calc_relative)(void*, void*, void*, int, void*, void*);

static int32_t get_hero_atk(void* h, int is_opp) {
    if (!h || !obj_ok(h)) return 0;
    void* attrs = NULL;
    if (g_base) {
        attrs = ((void*(*)(void*))(g_base + 0x12AD058))(h); // get_attributes
        if (!attrs && is_opp) {
            attrs = ((void*(*)(void*))(g_base + 0x12AD034))(h); // get_opponentBuffedAttributes
        } else if (!attrs) {
            attrs = ((void*(*)(void*))(g_base + 0x12ACF3C))(h); // get_buffedAttributes
        }
    }
    if (attrs && obj_ok(attrs)) {
        int32_t atk_base = *(int32_t*)((char*)attrs + 0x3C);
        if (atk_base > 0) return atk_base;
        int32_t atk = *(int32_t*)((char*)attrs + 0x38);
        if (atk > 0) return atk;
    }
    return 0;
}

// slot 214 CALC_RELATIVE_CONTENDER (0x00C2075C): BCGHelper.CalculateRelativeContenderData
RelativeContenderData hook_214(void* hero, void* opponent, void* heroTeam, int applyBuffs, void* opponentBuffs, void* method) {
    RelativeContenderData res;
    memset(&res, 0, sizeof(res));
    fn_calc_relative orig_fn = (fn_calc_relative)H[214].orig;
    if (orig_fn) {
        res = orig_fn(hero, opponent, heroTeam, applyBuffs, opponentBuffs, method);
    }
    PROTECT({
        if (res.isValid) {
            if (res.attackBonus > 0) {
                // hero is advantageous (+50% own atk)
                // opponent is disadvantageous (-17% hero atk, floor 50% own atk)
                int32_t adv_atk = get_hero_atk(hero, 0);
                if (adv_atk <= 0 && res.attackBonus > 0) {
                    adv_atk = (int32_t)((float)res.attackBonus / 0.50f + 0.5f);
                }
                int32_t dis_atk = get_hero_atk(opponent, 1);
                if (dis_atk <= 0 && res.opponentAttackBonus < 0) {
                    dis_atk = (int32_t)((float)(-res.opponentAttackBonus) / 0.17f + 0.5f);
                }

                int32_t new_hero_bonus = (int32_t)((float)adv_atk * 0.50f + 0.5f);
                int32_t penalty = (int32_t)((float)adv_atk * 0.17f + 0.5f);
                if (dis_atk > 0 && (dis_atk - penalty) <= 0) {
                    penalty = (int32_t)((float)dis_atk * 0.75f + 0.5f);
                }
                int32_t new_opp_bonus = -penalty;

                int delta_hero = new_hero_bonus - res.attackBonus;
                int delta_opp  = new_opp_bonus - res.opponentAttackBonus;

                res.attackBonus = new_hero_bonus;
                res.opponentAttackBonus = new_opp_bonus;
                res.heroRating += delta_hero;
                res.opponentHeroRating += delta_opp;
                flog("CALC_REL_ADV: hero_atk=%d opp_atk=%d -> hero_bonus=+%d opp_bonus=%d",
                     adv_atk, dis_atk, new_hero_bonus, new_opp_bonus);
            } else if (res.opponentAttackBonus > 0) {
                // opponent is advantageous (+50% own atk)
                // hero is disadvantageous (-17% opp atk, floor 50% own atk)
                int32_t adv_atk = get_hero_atk(opponent, 1);
                if (adv_atk <= 0 && res.opponentAttackBonus > 0) {
                    adv_atk = (int32_t)((float)res.opponentAttackBonus / 0.50f + 0.5f);
                }
                int32_t dis_atk = get_hero_atk(hero, 0);
                if (dis_atk <= 0 && res.attackBonus < 0) {
                    dis_atk = (int32_t)((float)(-res.attackBonus) / 0.17f + 0.5f);
                }

                int32_t new_opp_bonus = (int32_t)((float)adv_atk * 0.50f + 0.5f);
                int32_t penalty = (int32_t)((float)adv_atk * 0.17f + 0.5f);
                if (dis_atk > 0 && (dis_atk - penalty) <= 0) {
                    penalty = (int32_t)((float)dis_atk * 0.75f + 0.5f);
                }
                int32_t new_hero_bonus = -penalty;

                int delta_opp  = new_opp_bonus - res.opponentAttackBonus;
                int delta_hero = new_hero_bonus - res.attackBonus;

                res.attackBonus = new_hero_bonus;
                res.opponentAttackBonus = new_opp_bonus;
                res.heroRating += delta_hero;
                res.opponentHeroRating += delta_opp;
                flog("CALC_REL_DIS: hero_atk=%d opp_atk=%d -> hero_bonus=%d opp_bonus=+%d",
                     dis_atk, adv_atk, new_hero_bonus, new_opp_bonus);
            }
        }
    });
    return res;
}

// slot 215 GACHA_DRAG_READY_ENTER (0x0119E498): GachaRevealPresentation.DragReadyEnter
void hook_215(void* this_ptr, void* method) {
    PROTECT({
        if (this_ptr) {
            void* bounds = *(void**)((uintptr_t)this_ptr + 0x160); // _crystalDragBounds (BoxCollider*)
            if (bounds) {
                typedef struct { float x, y, z; } V3_gacha;
                V3_gacha sz = { 10000.0f, 10000.0f, 100.0f };
                // BoxCollider.set_size_Injected @ 0x21B547C
                ((void(*)(void*, V3_gacha*))(g_base + 0x21B547C))(bounds, &sz);
                V3_gacha ctr = { 0.0f, 0.0f, 0.0f };
                // BoxCollider.set_center_Injected @ 0x21B5324
                ((void(*)(void*, V3_gacha*))(g_base + 0x21B5324))(bounds, &ctr);
                LOG("GACHA_DRAG_READY_ENTER: enlarged _crystalDragBounds to 10000x10000 for widescreen follow-finger drag");
            }
            void* dragWidget = *(void**)((uintptr_t)this_ptr + 0x130); // _dragWidget (GameObject*)
            if (dragWidget) {
                // GameObject.get_transform @ 0x1B50BD8
                void* trans = ((void*(*)(void*))(g_base + 0x1B50BD8))(dragWidget);
                if (trans) {
                    typedef struct { float x, y, z; } V3_gacha;
                    V3_gacha zero = { 0.0f, 0.0f, 0.0f };
                    // Transform.set_localPosition_Injected @ 0x16B7E64
                    ((void(*)(void*, V3_gacha*))(g_base + 0x16B7E64))(trans, &zero);
                }
            }
        }
    });
    if (H[215].orig) {
        ((void(*)(void*, void*))H[215].orig)(this_ptr, method);
    }
}

// slot 216 GET_DMG_TYPE (0x00DADA04): PlayerAttributes.GetDamageType(AttackLevel level, int count, int hitIndex, AttackType type)
// Captures native per-hit AttackType (1=Melee, 2=Ranged) straight from HitData.AttackType (moves.assetbundle hd.at).
void* hook_216(void* self, int32_t level, int32_t count, int32_t hitIndex, int32_t atkType, void* method) {
    typedef void* (*fn_get_dmg_type)(void*, int32_t, int32_t, int32_t, int32_t, void*);
    void* res = H[216].orig ? ((fn_get_dmg_type)H[216].orig)(self, level, count, hitIndex, atkType, method) : NULL;
    PROTECT({
        if (self && obj_ok(self) && (atkType == 1 || atkType == 2)) {
            int pidx = is_player0_attr(self) ? 0 : 1;
            s_last_dmg_atk_type[pidx] = atkType;
            s_last_dmg_atk_level[pidx] = level;
            s_last_dmg_hit_idx[pidx] = hitIndex;
            s_last_dmg_type_ms[pidx] = propgo_now_ms();
        }
    });
    return res;
}

// slot 217 PLANAR_REFLECTION_INIT (0x01ABF290): EBPlanarReflectionManager.InitQuality()
void hook_217(void* this_ptr, void* method) {
    PROTECT({
        if (this_ptr) {
            if (!tftf_get_enable_graphics_presets()) {
                // Legacy 35e943da baseline: always [256, 512]
                void* refl_arr = *(void**)((uintptr_t)this_ptr + 0x38); // int[] _ReflectionSize
                if (refl_arr) {
                    uint64_t arr_len = *(uint64_t*)((uintptr_t)refl_arr + 0x18);
                    if (arr_len == 2) {
                        int32_t* elems = (int32_t*)((uintptr_t)refl_arr + 0x20);
                        elems[0] = 256;
                        elems[1] = 512;
                    }
                }
                LOG("SPARKFX_QUALITY: EBPlanarReflectionManager.InitQuality legacy [256,512]");
            } else {
                int refl_q = tftf_get_graphics_reflections();
                int refl_res = tftf_get_graphics_reflection_resolution();
                // Default (0) uses 256x256 to preserve floor reflections without 512x512 bandwidth burn.
                int hi_res = (refl_res == 512) ? 512 : 256;
                int lo_res = (refl_res == 512) ? 256 : 128;
                if (refl_q != 1) {
                    void* refl_arr = *(void**)((uintptr_t)this_ptr + 0x38); // int[] _ReflectionSize
                    if (refl_arr) {
                        uint64_t arr_len = *(uint64_t*)((uintptr_t)refl_arr + 0x18);
                        if (arr_len == 2) {
                            int32_t* elems = (int32_t*)((uintptr_t)refl_arr + 0x20);
                            elems[0] = lo_res;
                            elems[1] = hi_res;
                        }
                    }
                    LOG("SPARKFX_QUALITY: EBPlanarReflectionManager.InitQuality _ReflectionSize=[%d,%d]", lo_res, hi_res);
                }
            }
        }
    });
    if (H[217].orig) {
        ((void(*)(void*, void*))H[217].orig)(this_ptr, method);
    }
}

// slot 218 POSTFX_BLOOM_INIT (0x01AC166C): EBPostFXBloom.Init(EBPostFX.Config config)
void hook_218(void* this_ptr, void* config, void* method) {
    int presets_on = tftf_get_enable_graphics_presets();
    if (!presets_on) {
        // Legacy 35e943da baseline
        PROTECT({
            if (this_ptr && config) {
                void* bw_arr = *(void**)((uintptr_t)this_ptr + 0x70); // int[] _BloomBlurWidth
                void* bh_arr = *(void**)((uintptr_t)this_ptr + 0x78); // int[] _BloomBlurHeight
                if (bw_arr && bh_arr) {
                    uint64_t wl = *(uint64_t*)((uintptr_t)bw_arr + 0x18);
                    uint64_t hl = *(uint64_t*)((uintptr_t)bh_arr + 0x18);
                    if (wl == 2 && hl == 2) {
                        int32_t* bw = (int32_t*)((uintptr_t)bw_arr + 0x20);
                        int32_t* bh = (int32_t*)((uintptr_t)bh_arr + 0x20);
                        bw[0] = 256; bw[1] = 256;
                        bh[0] = 192; bh[1] = 192;
                    }
                }
                *(int32_t*)((uintptr_t)this_ptr + 0xB8) = 512; // _BloomLowResParticleWidth
                *(int32_t*)((uintptr_t)this_ptr + 0xBC) = 384; // _BloomLowResParticleHeight
            }
        });
        if (H[218].orig) {
            ((void(*)(void*, void*, void*))H[218].orig)(this_ptr, config, method);
        }
        PROTECT({
            if (this_ptr) {
                float cur_i = *(float*)((uintptr_t)this_ptr + 0x64); // _BloomIntensity
                float new_i = cur_i * 1.30f;
                if (new_i < 1.35f) new_i = 1.35f;
                if (new_i > 1.85f) new_i = 1.85f;
                *(float*)((uintptr_t)this_ptr + 0x64) = new_i;
                float cur_sig = *(float*)((uintptr_t)this_ptr + 0x88); // _BloomBlurSigma
                if (cur_sig > 2.2f) *(float*)((uintptr_t)this_ptr + 0x88) = 2.2f;
                LOG("SPARKFX_QUALITY: EBPostFXBloom.Init legacy RT=256x192/512x384 intensity=%.2f->%.2f", cur_i, new_i);
            }
        });
        return;
    }

    int postfx_cfg = tftf_get_graphics_postfx();
    int bloom_res = tftf_get_graphics_bloom_resolution();
    int fx_res = tftf_get_graphics_fx_resolution();
    int glow_cfg = tftf_get_graphics_glow();
    // Default (0) keeps crisp 256x192 bloom for sparks while keeping low-res particle RT at 256x192 unless fx_res==1
    int use_hi_bloom = (postfx_cfg != 1) && (bloom_res == 1 || bloom_res == 0);
    int part_w = (fx_res == 1) ? 512 : 256;
    int part_h = (fx_res == 1) ? 384 : 192;
    PROTECT({
        if (this_ptr && config && use_hi_bloom) {
            void* bw_arr = *(void**)((uintptr_t)this_ptr + 0x70); // int[] _BloomBlurWidth
            void* bh_arr = *(void**)((uintptr_t)this_ptr + 0x78); // int[] _BloomBlurHeight
            if (bw_arr && bh_arr) {
                uint64_t wl = *(uint64_t*)((uintptr_t)bw_arr + 0x18);
                uint64_t hl = *(uint64_t*)((uintptr_t)bh_arr + 0x18);
                if (wl == 2 && hl == 2) {
                    int32_t* bw = (int32_t*)((uintptr_t)bw_arr + 0x20);
                    int32_t* bh = (int32_t*)((uintptr_t)bh_arr + 0x20);
                    bw[0] = 256; bw[1] = 256;
                    bh[0] = 192; bh[1] = 192;
                }
            }
            *(int32_t*)((uintptr_t)this_ptr + 0xB8) = part_w; // _BloomLowResParticleWidth
            *(int32_t*)((uintptr_t)this_ptr + 0xBC) = part_h; // _BloomLowResParticleHeight
        }
    });
    if (H[218].orig) {
        ((void(*)(void*, void*, void*))H[218].orig)(this_ptr, config, method);
    }
    PROTECT({
        if (this_ptr && postfx_cfg != 1) {
            int hdr_on = (tftf_get_graphics_lighting() >= 1);
            float cur_i = *(float*)((uintptr_t)this_ptr + 0x64); // _BloomIntensity
            float new_i;
            float max_sig;
            if (hdr_on) {
                // HDR (16-bit/Float) framebuffer is unclamped: tighten intensity & sigma so sparks stay razor-sharp!
                new_i = (glow_cfg == 3) ? 0.82f : (glow_cfg == 2 ? 0.68f : 0.55f);
                max_sig = 1.15f;
            } else {
                float mult = (glow_cfg == 3) ? 1.38f : (glow_cfg == 2 ? 1.24f : 1.10f);
                new_i = cur_i * mult;
                float min_i = (glow_cfg == 3) ? 1.38f : (glow_cfg == 2 ? 1.24f : 1.10f);
                if (new_i < min_i) new_i = min_i;
                if (new_i > 1.50f) new_i = 1.50f;
                max_sig = (glow_cfg == 3) ? 2.0f : 2.2f;
            }
            *(float*)((uintptr_t)this_ptr + 0x64) = new_i;
            float cur_sig = *(float*)((uintptr_t)this_ptr + 0x88); // _BloomBlurSigma
            if (cur_sig > max_sig) *(float*)((uintptr_t)this_ptr + 0x88) = max_sig;
            LOG("SPARKFX_QUALITY: EBPostFXBloom.Init RT=256x192/%dx%d hdr=%d glow=%d intensity=%.2f->%.2f sigma<=%.2f",
                part_w, part_h, hdr_on, glow_cfg, cur_i, new_i, max_sig);
        }
    });
}

// slot 219 POSTFX_PARTICLES_INIT (0x01AC7BD0): EBPostFXParticleLowRes.Init(EBPostFX.Config config)
void hook_219(void* this_ptr, void* config, void* method) {
    PROTECT({
        if (this_ptr && config) {
            int presets_on = tftf_get_enable_graphics_presets();
            int fx_res = presets_on ? tftf_get_graphics_fx_resolution() : 1;
            int w = (fx_res == 1) ? 512 : 256;
            int h = (fx_res == 1) ? 384 : 192;
            *(int32_t*)((uintptr_t)this_ptr + 0x68) = w; // _ParticleLowResRenderTextureWidth
            *(int32_t*)((uintptr_t)this_ptr + 0x6C) = h; // _ParticleLowResRenderTextureHeight
            *(int32_t*)((uintptr_t)this_ptr + 0x80) = w; // _ParticleLowResBlurWidth
            *(int32_t*)((uintptr_t)this_ptr + 0x84) = h; // _ParticleLowResBlurHeight
            LOG("SPARKFX_QUALITY: EBPostFXParticleLowRes.Init RT=%dx%d", w, h);
        }
    });
    if (H[219].orig) {
        ((void(*)(void*, void*, void*))H[219].orig)(this_ptr, config, method);
    }
}

static void sparkfx_set_shader_lod1800(void) {
    if (!g_base || !tftf_get_enable_graphics_presets()) return;
    typedef void (*fn_set_lod_t)(int32_t, void*);
    typedef int32_t (*fn_get_lod_t)(void*);
    fn_set_lod_t set_lod = (fn_set_lod_t)(g_base + 0x016B07D4); // UnityEngine.Shader.set_globalMaximumLOD(int)
    fn_get_lod_t get_lod = (fn_get_lod_t)(g_base + 0x016B07A0); // UnityEngine.Shader.get_globalMaximumLOD()
    set_lod(1800, NULL);
    int32_t cur_lod = get_lod(NULL);
    static int s_lod_logs = 0;
    if (s_lod_logs < 8) {
        s_lod_logs++;
        LOG("SPARKFX_LOD: set_globalMaximumLOD(1800) -> actual=%d", cur_lod);
    }
}

static void sparkfx_force_high_perf_env(void* perf_mgr) {
    if (!perf_mgr || !tftf_get_enable_graphics_presets()) return;
    void* env_info = *(void**)((uintptr_t)perf_mgr + 0x20); // PerformanceInfo.EnvironmentInfo
    if (!env_info) return;
    int presets_on = 1;
    int gfx_refl = presets_on ? tftf_get_graphics_reflections() : 3;
    int gfx_fx = presets_on ? tftf_get_graphics_effects() : 3;
    int gfx_postfx = presets_on ? tftf_get_graphics_postfx() : 2;

    int32_t old_lod = *(int32_t*)((uintptr_t)env_info + 0x10);
    if (presets_on && old_lod < 1800) *(int32_t*)((uintptr_t)env_info + 0x10) = 1800; // lod >= 1800 unlocks PostFX Bloom (1700) & Deferred (1800)!
    *(int32_t*)((uintptr_t)env_info + 0x24) = 2; // gpuParticles = eDEFAULT.ForceOn -> enables EBRBParticleSimulation!
    *(int32_t*)((uintptr_t)env_info + 0x2C) = (gfx_refl == 1) ? -1 : (gfx_refl == 2 ? 0 : 1); // reflectionQuality (-1=Off, 0=Low, 1=High)
    int32_t part_q = (gfx_fx == 1) ? 0 : (gfx_fx == 2 ? 1 : 2);
    *(int32_t*)((uintptr_t)env_info + 0x38) = part_q; // particleQuality
    *(int32_t*)((uintptr_t)env_info + 0x3C) = part_q; // trailQuality
    *(int32_t*)((uintptr_t)env_info + 0x60) = (gfx_postfx == 1) ? -1 : 0; // postFXQuality (-1=Off, 0=On)
    *(int32_t*)((uintptr_t)env_info + 0x70) = 0; // RT = Default
    void* arr = *(void**)((uintptr_t)env_info + 0x68); // ePOSTFX[] postFX
    if (arr) {
        uint64_t len = *(uint64_t*)((uintptr_t)arr + 0x18);
        if (len <= 16) {
            int32_t* elems = (int32_t*)((uintptr_t)arr + 0x20);
            int has_bloom = 0;
            for (uint64_t i = 0; i < len; i++) {
                if (elems[i] == 1) { has_bloom = 1; break; }
            }
            if (!has_bloom) {
                typedef void* (*fn_arr_new_t)(void*, uintptr_t);
                static fn_arr_new_t s_arr_new = NULL;
                if (!s_arr_new) s_arr_new = (fn_arr_new_t)dlsym(RTLD_DEFAULT, "il2cpp_array_new_specific");
                void* arr_klass = *(void**)arr;
                if (arr_klass && s_arr_new) {
                    void* narr = s_arr_new(arr_klass, (uintptr_t)(len + 1));
                    if (narr) {
                        int32_t* ne = (int32_t*)((uintptr_t)narr + 0x20);
                        for (uint64_t i = 0; i < len; i++) ne[i] = elems[i];
                        ne[len] = 1; // ePOSTFX.Bloom
                        *(void**)((uintptr_t)env_info + 0x68) = narr;
                    }
                }
            }
        }
    }
    static int s_perf_logs = 0;
    if (s_perf_logs < 6) {
        s_perf_logs++;
        LOG("SPARKFX_PERF: lod %d->1800 gpuParticles=ForceOn(2) refl=High(1) part=High(2) postFX=On(0) + Bloom", old_lod);
    }
}

// slot 220 PERF_APPLY_ONCE (0x00DA65DC): PerformanceManager.ApplyOnce()
void hook_220(void* this_ptr, void* method) {
    PROTECT({ sparkfx_force_high_perf_env(this_ptr); });
    if (H[220].orig) {
        ((void(*)(void*, void*))H[220].orig)(this_ptr, method);
    }
    PROTECT({ sparkfx_set_shader_lod1800(); });
}

// slot 221 PERF_APPLY_SCENE (0x00DA68E4): PerformanceManager.ApplyWhenSceneChanges()
void hook_221(void* this_ptr, void* method) {
    PROTECT({ sparkfx_force_high_perf_env(this_ptr); });
    if (H[221].orig) {
        ((void(*)(void*, void*))H[221].orig)(this_ptr, method);
    }
    PROTECT({
        sparkfx_force_high_perf_env(this_ptr);
        sparkfx_set_shader_lod1800();
    });
}

static int sparkfx_mark_patched(void** cache, int cap, int* count, void* ptr) {
    if (!ptr || cap <= 0 || (cap & (cap - 1)) != 0) return 0;
    uintptr_t h = ((uintptr_t)ptr >> 4) * 11400714819323198485ull;
    int mask = cap - 1;
    int idx = (int)(h & (uintptr_t)mask);
    for (int step = 0; step < cap; step++) {
        void* cur = cache[idx];
        if (cur == ptr) return 0;
        if (cur == NULL) {
            // Keep >=25% free slots for O(1) probing and NEVER re-patch when full (prevents exponential multiplier runaway on pooled objects).
            if (*count >= (cap * 3) / 4) return 0;
            cache[idx] = ptr;
            (*count)++;
            return 1;
        }
        idx = (idx + 1) & mask;
    }
    return 0;
}

typedef struct { float r, g, b, a; } UnityColor_spark;

static void sparkfx_apply_sim_tier(void* sim_obj, int tier, int post_init) {
    // Static assets (97b6948d / f7f93390 / moves / character_fx) are tuned to the V10 Golden Ceiling (LDR).
    // When HDR (graphics_lighting >= 1) is active, scale overbright down cleanly across ALL tiers (incl. tier 2)
    // so unclamped HDR Bloom never blurs crisp sparks into an orange cloud.
    int hdr_on = tftf_get_enable_graphics_presets() ? (tftf_get_graphics_lighting() >= 1) : 0;
    if (!sim_obj || !obj_ok(sim_obj) || (tier >= 2 && !hdr_on)) return;
    static void* s_pre_sims[256];
    static int s_pre_cnt = 0;
    static void* s_post_sims[256];
    static int s_post_cnt = 0;

    UnityColor_spark col = hdr_on
        ? ((tier >= 2)
            ? (UnityColor_spark){ 1.0f, 0.52f, 0.08f, 1.0f }
            : ((tier == 1)
                ? (UnityColor_spark){ 1.0f, 0.58f, 0.12f, 1.0f }
                : (UnityColor_spark){ 1.0f, 0.65f, 0.18f, 1.0f }))
        : ((tier >= 2)
            ? (UnityColor_spark){ 1.0f, 0.22f, 0.015f, 1.0f }
            : ((tier == 1)
                ? (UnityColor_spark){ 1.0f, 0.28f, 0.03f, 1.0f }
                : (UnityColor_spark){ 1.0f, 0.36f, 0.06f, 1.0f }));
    float overbright = hdr_on
        ? ((tier >= 2) ? 18.0f : ((tier == 1) ? 14.0f : 10.0f))
        : ((tier == 1) ? 28.0f : 18.0f);

    if (!post_init) {
        if (!sparkfx_mark_patched(s_pre_sims, 256, &s_pre_cnt, sim_obj)) return;
        if (tier < 2) {
            float* pct = (float*)((uintptr_t)sim_obj + 0x1C); // Percentage is 0..100 (default 100f)
            if (*pct > 0.0f && *pct <= 100.0f) {
                *pct *= (tier == 1) ? 0.80f : 0.50f;
            }
            // Keep Kabam's exact -150.0 floor-bounce gravity untouched across all tiers!
            void* rprops = *(void**)((uintptr_t)sim_obj + 0x48); // EBRBParticleSimulation.RenderProperties
            if (rprops && obj_ok(rprops)) {
                float* len_s = (float*)((uintptr_t)rprops + 0x18);
                float* spd_s = (float*)((uintptr_t)rprops + 0x1C);
                if (tier == 0) {
                    *len_s *= 0.62f;
                    *spd_s *= 0.72f;
                } else if (tier == 1) {
                    *len_s *= 0.88f;
                    *spd_s *= 0.90f;
                }
            }
        }
        // Apply Material color/overbright BEFORE InitParticles() clones renderer.material!
        if (g_base && g_strnew) {
            void* s_col_prop = g_strnew("_emissive_intensity_col");
            void* s_ob_prop = g_strnew("_emissive_overbright_range");
            void* mat = *(void**)((uintptr_t)sim_obj + 0x10);
            if (mat && obj_ok(mat)) {
                if (s_col_prop) {
                    typedef void (*fn_set_col_t)(void*, void*, UnityColor_spark, void*);
                    ((fn_set_col_t)(g_base + 0x1B56594))(mat, s_col_prop, col, NULL);
                }
                if (s_ob_prop) {
                    typedef void (*fn_set_flt_t)(void*, void*, float, void*);
                    ((fn_set_flt_t)(g_base + 0x1B573A0))(mat, s_ob_prop, overbright, NULL);
                }
            }
        }
    } else if (g_base && g_strnew && sparkfx_mark_patched(s_post_sims, 256, &s_post_cnt, sim_obj)) {
        void* s_col_prop = g_strnew("_emissive_intensity_col");
        void* s_ob_prop = g_strnew("_emissive_overbright_range");
        void* mat_inst = *(void**)((uintptr_t)sim_obj + 0x70);
        if (mat_inst && obj_ok(mat_inst)) {
            if (s_col_prop) {
                typedef void (*fn_set_col_t)(void*, void*, UnityColor_spark, void*);
                ((fn_set_col_t)(g_base + 0x1B56594))(mat_inst, s_col_prop, col, NULL);
            }
            if (s_ob_prop) {
                typedef void (*fn_set_flt_t)(void*, void*, float, void*);
                ((fn_set_flt_t)(g_base + 0x1B573A0))(mat_inst, s_ob_prop, overbright, NULL);
            }
        }
    }
}

// slot 222 EBRB_SIM_INIT (0x01AD1CC8): EBRBParticleSimulation.Init()
void hook_222(void* this_ptr, void* method) {
    int presets_on = tftf_get_enable_graphics_presets();
    int spark_tier = presets_on ? tftf_get_fx_spark_tier() : 0;
    int hdr_on = presets_on ? (tftf_get_graphics_lighting() >= 1) : 0;
    PROTECT({
        if (this_ptr && (spark_tier < 2 || hdr_on)) {
            void* sims = *(void**)((uintptr_t)this_ptr + 0xE0);
            if (sims && obj_ok(sims)) {
                void* items = *(void**)((uintptr_t)sims + 0x10);
                int32_t cnt = *(int32_t*)((uintptr_t)sims + 0x18);
                if (items && obj_ok(items) && cnt > 0 && cnt <= 32) {
                    void** arr = (void**)((uintptr_t)items + 0x20);
                    for (int32_t i = 0; i < cnt; i++) {
                        sparkfx_apply_sim_tier(arr[i], spark_tier, 0);
                    }
                }
            }
        }
    });
    if (H[222].orig) {
        ((void(*)(void*, void*))H[222].orig)(this_ptr, method);
    }
    PROTECT({
        if (this_ptr && (spark_tier < 2 || hdr_on)) {
            void* sims = *(void**)((uintptr_t)this_ptr + 0xE0);
            if (sims && obj_ok(sims)) {
                void* items = *(void**)((uintptr_t)sims + 0x10);
                int32_t cnt = *(int32_t*)((uintptr_t)sims + 0x18);
                if (items && obj_ok(items) && cnt > 0 && cnt <= 32) {
                    void** arr = (void**)((uintptr_t)items + 0x20);
                    for (int32_t i = 0; i < cnt; i++) {
                        sparkfx_apply_sim_tier(arr[i], spark_tier, 1);
                    }
                }
            }
        }
        static int s_ebrb_init_logs = 0;
        if (this_ptr && s_ebrb_init_logs < 6) {
            s_ebrb_init_logs++;
            uint8_t inited = *(uint8_t*)((uintptr_t)this_ptr + 0x38);
            int32_t w = *(int32_t*)((uintptr_t)this_ptr + 0x30);
            int32_t h = *(int32_t*)((uintptr_t)this_ptr + 0x34);
            void* sims = *(void**)((uintptr_t)this_ptr + 0xE0);
            int32_t sims_cnt = sims ? *(int32_t*)((uintptr_t)sims + 0x18) : -1;
            int32_t lod = g_base ? ((int32_t(*)(void*))(g_base + 0x016B07A0))(NULL) : -1;
            LOG("SPARKFX_EBRB_INIT: sim=%p tier=%d inited=%u size=%dx%d sims=%d lod=%d", this_ptr, spark_tier, inited, w, h, sims_cnt, lod);
        }
    });
}

// slot 223 RB_PARTICLE_EMIT (0x00D712FC): RBParticleMoveEvent.Emit(MoveSequencer target)
void hook_223(void* this_ptr, void* target, void* method) {
    if (!tftf_get_enable_graphics_presets()) {
        return; // Legacy mode: suppress new EBRB floor-bouncing hit sparks completely
    }
    PROTECT({
        int presets_on = 1;
        int spark_tier = tftf_get_fx_spark_tier();
        if (this_ptr && spark_tier < 2) {
            static void* s_emit_evts[1024];
            static int s_evt_cnt = 0;
            if (sparkfx_mark_patched(s_emit_evts, 1024, &s_evt_cnt, this_ptr)) {
                int32_t* num_em = (int32_t*)((uintptr_t)this_ptr + 0x114); // NumEmitters
                if (spark_tier == 0 && *num_em > 1) {
                    *num_em = 1; // clean stock 1 emitter
                } else if (spark_tier == 1 && *num_em > 2) {
                    *num_em = (*num_em >= 5) ? 3 : 2; // balanced 2 light / 3 heavy
                }
            }
            static void* s_emit_props[1024];
            static int s_emit_cnt = 0;
            void* eprops = *(void**)((uintptr_t)this_ptr + 0x140); // EBRBEmitterProperties Properties
            if (eprops && obj_ok(eprops) && sparkfx_mark_patched(s_emit_props, 1024, &s_emit_cnt, eprops)) {
                float* life_x = (float*)((uintptr_t)eprops + 0x10);
                float* life_y = (float*)((uintptr_t)eprops + 0x14);
                float* size_x = (float*)((uintptr_t)eprops + 0x20); // Size
                float* size_y = (float*)((uintptr_t)eprops + 0x24);
                float* spr_x  = (float*)((uintptr_t)eprops + 0x30); // Spring (bounce)
                float* spr_y  = (float*)((uintptr_t)eprops + 0x34);
                if (spark_tier == 0) {
                    *size_x *= 0.58f; *size_y *= 0.58f;
                    *spr_x  *= 0.70f; *spr_y  *= 0.70f;
                    *life_x *= 0.75f; *life_y *= 0.75f;
                } else if (spark_tier == 1) {
                    *size_x *= 0.82f; *size_y *= 0.82f;
                    *life_x *= 0.92f; *life_y *= 0.92f;
                }
            }
        }
        static int s_rb_emit_logs = 0;
        if (this_ptr && s_rb_emit_logs < 8) {
            s_rb_emit_logs++;
            int32_t sys_id = *(int32_t*)((uintptr_t)this_ptr + 0x110);
            int32_t num_em = *(int32_t*)((uintptr_t)this_ptr + 0x114);
            uint8_t is_init = g_base ? ((uint8_t(*)(void*))(g_base + 0x01ACEC5C))(NULL) : 0;
            int32_t lod = g_base ? ((int32_t(*)(void*))(g_base + 0x016B07A0))(NULL) : -1;
            LOG("SPARKFX_RB_EMIT: tier=%d sys=%d numEmitters=%d EBRB_IsInit=%u lod=%d", spark_tier, sys_id, num_em, is_init, lod);
        }
    });
    if (H[223].orig) {
        ((void(*)(void*, void*, void*))H[223].orig)(this_ptr, target, method);
    }
}

// slot 224 EBLIGHT_ON_ENABLE (0x01D38504): EBLight.OnEnable()
void hook_224(void* this_ptr, void* method) {
    PROTECT({
        int added_lights = tftf_get_enable_graphics_presets() ? tftf_get_graphics_added_lights() : 0;
        if (this_ptr && added_lights >= 2) {
            int32_t ltype = *(int32_t*)((uintptr_t)this_ptr + 0x18); // 0=Point, 1=Spot
            uint8_t is_baked = *(uint8_t*)((uintptr_t)this_ptr + 0x138);
            if (!is_baked && (ltype == 0 || ltype == 1)) {
                static void* s_patched_lights[4096];
                static int s_light_cnt = 0;
                if (sparkfx_mark_patched(s_patched_lights, 4096, &s_light_cnt, this_ptr)) {
                    float* unit_int = (float*)((uintptr_t)this_ptr + 0x80); // _UnitIntensity
                    float* radius = (float*)((uintptr_t)this_ptr + 0x118);  // LightRadius
                    float i_mult = (added_lights >= 3) ? 1.50f : 1.25f;
                    float r_mult = (added_lights >= 3) ? 1.25f : 1.12f;
                    *unit_int *= i_mult;
                    *radius *= r_mult;
                }
            }
        }
    });
    if (H[224].orig) {
        ((void(*)(void*, void*))H[224].orig)(this_ptr, method);
    }
}

static int sparkfx_str_starts_with_ascii(void* il2cpp_str, const char* prefix) {
    if (!il2cpp_str || !obj_ok(il2cpp_str)) return 0;
    int32_t len = *(int32_t*)((uintptr_t)il2cpp_str + 0x10);
    const uint16_t* chars = (const uint16_t*)((uintptr_t)il2cpp_str + 0x14);
    for (int i = 0; prefix[i]; i++) {
        if (i >= len || chars[i] != (uint16_t)(uint8_t)prefix[i]) return 0;
    }
    return 1;
}

// slot 225 PARTICLE_MOVE_START (0x00B3B7F4): ParticleMoveEvent.OnStart(MoveSequencer, ActiveMoveEvent, SequencerMode)
static void sparkfx_legacy_prune_hit_tree(void* tr, int depth) {
    if (!tr || !obj_ok(tr) || depth > 2 || !g_base) return;
    typedef int32_t (*fn_cnt_t)(void*, void*);
    typedef void* (*fn_get_ch_t)(void*, int32_t, void*);
    typedef void* (*fn_get_go_t)(void*, void*);
    typedef void* (*fn_get_name_t)(void*, void*);
    typedef void (*fn_set_act_t)(void*, uint8_t, void*);
    typedef struct { float x, y, z; } Vec3_lg;
    typedef void (*fn_set_sc_t)(void*, Vec3_lg*, void*);

    fn_cnt_t get_cnt       = (fn_cnt_t)(g_base + 0x16B91F4);
    fn_get_ch_t get_ch     = (fn_get_ch_t)(g_base + 0x16B95EC);
    fn_get_go_t get_go     = (fn_get_go_t)(g_base + 0x1B4BD28);
    fn_get_name_t get_name = (fn_get_name_t)(g_base + 0x16A16A0);
    fn_set_act_t set_act   = (fn_set_act_t)(g_base + 0x1B50CA8);
    fn_set_sc_t set_sc     = (fn_set_sc_t)(g_base + 0x16B8524);

    int32_t n = get_cnt(tr, NULL);
    if (n <= 0 || n > 32) return;
    for (int32_t i = 0; i < n; i++) {
        void* ch = get_ch(tr, i, NULL);
        if (!ch || !obj_ok(ch)) continue;
        void* n_str = get_name(ch, NULL);
        char cname[64] = {0};
        if (n_str && obj_ok(n_str)) read_str(n_str, cname, sizeof(cname));
        if (strcmp(cname, "sparks_shower") == 0 ||
            strcmp(cname, "sparks_shower_rear") == 0 ||
            strcmp(cname, "forward_sparks") == 0 ||
            strcmp(cname, "centre_sparks") == 0) {
            void* go = get_go(ch, NULL);
            if (go && obj_ok(go)) set_act(go, 0, NULL);
        } else if (strcmp(cname, "rings") == 0 ||
                   strcmp(cname, "fx_p_circle_piece_large") == 0) {
            Vec3_lg v = { 0.38f, 0.38f, 0.38f };
            set_sc(ch, &v, NULL);
        } else {
            sparkfx_legacy_prune_hit_tree(ch, depth + 1);
        }
    }
}

void hook_225(void* this_ptr, void* target, void* active_ev, int32_t mode, void* method) {
    if (H[225].orig) {
        ((void(*)(void*, void*, void*, int32_t, void*))H[225].orig)(this_ptr, target, active_ev, mode, method);
    }
    PROTECT({
        int presets_on = tftf_get_enable_graphics_presets();
        int spark_tier = presets_on ? tftf_get_fx_spark_tier() : 0;
        if (this_ptr && g_base) {
            void* pname = *(void**)((uintptr_t)this_ptr + 0x70); // PrefabMoveEvent.PrefabName
            if (sparkfx_str_starts_with_ascii(pname, "fx_p_hit_")) {
                void* ps = *(void**)((uintptr_t)this_ptr + 0x110); // ParticleMoveEvent._particle
                if (ps && obj_ok(ps)) {
                    typedef void* (*fn_get_tr_t)(void*, void*);
                    typedef struct { float x, y, z; } Vec3_sc;
                    typedef void (*fn_set_sc_t)(void*, Vec3_sc*, void*);
                    void* tr = ((fn_get_tr_t)(g_base + 0x01B4BCE8))(ps, NULL);
                    if (!presets_on) {
                        // Legacy mode: disable Pillar-3 baked heavy spark showers & restore stock ring/spark scale
                        typedef void (*fn_ps_flt_t)(void*, float, void*);
                        ((fn_ps_flt_t)(g_base + 0x21B14C4))(ps, 0.22f, NULL); // set_startLifetime
                        ((fn_ps_flt_t)(g_base + 0x21B1570))(ps, 0.25f, NULL); // set_gravityModifier
                        ((fn_ps_flt_t)(g_base + 0x21B0F24))(ps, 1.50f, NULL); // set_playbackSpeed
                        if (tr && obj_ok(tr)) {
                            Vec3_sc v = { 0.55f, 0.55f, 0.55f };
                            ((fn_set_sc_t)(g_base + 0x016B8524))(tr, &v, NULL);
                            sparkfx_legacy_prune_hit_tree(tr, 0);
                        }
                        static int s_ps_leg_logs = 0;
                        if (s_ps_leg_logs < 6) {
                            s_ps_leg_logs++;
                            LOG("SPARKFX_PS_LEGACY: pruned Pillar-3 hit spark showers (localScale=0.55)");
                        }
                    } else if (tr && obj_ok(tr)) {
                        float sc = (spark_tier == 0) ? 0.42f : ((spark_tier == 1) ? 0.68f : 1.00f);
                        Vec3_sc v = { sc, sc, sc };
                        ((fn_set_sc_t)(g_base + 0x016B8524))(tr, &v, NULL);
                        static int s_ps_logs = 0;
                        if (s_ps_logs < 8) {
                            s_ps_logs++;
                            LOG("SPARKFX_PS_SCALE: tier=%d fx_p_hit_* localScale=%.2f", spark_tier, sc);
                        }
                    }
                }
            }
        }
    });
}

static void* handlers[] = { hook_0,hook_1,hook_2,hook_3,hook_4,hook_5,hook_6,hook_7,hook_8,
    hook_9,hook_10,hook_11,hook_12,hook_13,hook_14,hook_15,hook_16,hook_17,hook_18,hook_19,hook_20,hook_21,
    hook_22,hook_23,hook_24,hook_25,hook_26,hook_27,hook_28,hook_29,hook_30,
    hook_31,hook_32,hook_33,hook_34,hook_35,hook_36,hook_37,hook_38,hook_39,hook_40,hook_41,hook_42,hook_43,
    hook_44,hook_45,hook_46,hook_47,hook_48,hook_49,hook_50,hook_51,hook_52,
    hook_53,hook_54,hook_55,hook_56,hook_57,hook_58,
    hook_59,hook_60,hook_61,hook_62,hook_63,hook_64,hook_65,hook_66,
    hook_67,hook_68,hook_69,hook_70,hook_71,hook_72,hook_73,hook_74,hook_75,hook_76,hook_77,hook_78,
    hook_79,hook_80,hook_81,hook_82,hook_83,hook_84,hook_85,hook_86,hook_87,hook_88,
    hook_89,hook_90,hook_91,hook_92,hook_93,hook_94,hook_95,hook_96,
    hook_97,hook_98,hook_99,hook_100,hook_101,hook_102,
    hook_103,hook_104,hook_105,hook_106,hook_107,hook_108,hook_109,hook_110,hook_111,hook_112,hook_113,hook_114,
    hook_115,hook_116,hook_117,hook_118,hook_119,hook_120,hook_121,hook_122,hook_123,hook_124,hook_125,hook_126,hook_127,
    hook_128,hook_129,hook_130,hook_131,hook_132,hook_133,hook_134,hook_135,hook_136,hook_137,
    hook_138,hook_139,hook_140,hook_141,hook_142,hook_143,hook_144,
    hook_145,hook_146,hook_147,hook_148,hook_149,hook_150,hook_151,
    hook_152,hook_153,hook_154,hook_155,(void*)hook_156,(void*)hook_157,(void*)hook_158,
    (void*)hook_159,hook_160,hook_161,hook_162,hook_163,hook_164,
    hook_165,hook_166,(void*)hook_167,hook_168,hook_169,hook_170,
    hook_171,hook_172,hook_173,hook_174,hook_175,hook_176,(void*)hook_177,(void*)hook_178,
    (void*)hook_179,hook_180,hook_181,hook_182,hook_183,hook_184,hook_185,hook_186,(void*)hook_187,(void*)hook_188,(void*)hook_189,
    (void*)hook_190,(void*)hook_191,(void*)hook_192,(void*)hook_193,(void*)hook_194,(void*)hook_195,(void*)hook_196,(void*)hook_197,(void*)hook_198,hook_199,(void*)hook_200,(void*)hook_201,hook_202,hook_203,
    (void*)hook_204,hook_205,hook_206,hook_207,hook_208,hook_209,hook_210,hook_211,hook_212,hook_213,(void*)hook_214,
    (void*)hook_215,(void*)hook_216, (void*)hook_217, (void*)hook_218, (void*)hook_219, (void*)hook_220, (void*)hook_221, (void*)hook_222, (void*)hook_223, (void*)hook_224, (void*)hook_225 };
_Static_assert(sizeof(handlers)/sizeof(handlers[0]) == sizeof(H)/sizeof(H[0]), "handlers count must match H count");


static void write_jump(uint8_t* dst, void* target){
    uint32_t* p = (uint32_t*)dst;
    p[0] = 0x58000051;          // ldr x17, #8
    p[1] = 0xD61F0220;          // br  x17
    *(uint64_t*)(dst + 8) = (uint64_t)target;
}

// Relocate up to 4 prologue instrs from src(orig) into a trampoline tr, fixing
// PC-relative forms (b/bl/b.cond/cbz/cbnz/tbz/tbnz/adr/adrp/ldr-literal). Returns
// trampoline length in bytes. Conditional/compare branches that leave the patched
// region are converted to "<cond> over an absolute jump".
static int relocate(uint8_t* tr, uint8_t* src, int ninstr){
    int o = 0; // output byte cursor
    for (int i = 0; i < ninstr; i++){
        uint32_t in = *(uint32_t*)(src + i*4);
        uint64_t pc = (uint64_t)(src + i*4);
        uint32_t op = in >> 24;
        if ((in & 0x7C000000) == 0x14000000){ // B / BL (imm26)
            int64_t off = (int64_t)(in << 6) >> 4; uint64_t tgt = pc + off;
            uint32_t link = in & 0x80000000;
            if (o % 8 != 0) { *(uint32_t*)(tr+o) = 0xD503201F; o += 4; }
            *(uint32_t*)(tr+o)=0x58000050; o+=4;
            *(uint32_t*)(tr+o)= link?0xD63F0200:0xD61F0200; o+=4;
            *(uint64_t*)(tr+o)=tgt; o+=8;
        } else if ((in & 0xFF000010) == 0x54000000){ // B.cond (imm19)
            int64_t off = (int64_t)((in>>5)&0x7FFFF); off=(off<<45)>>43; uint64_t tgt=pc+off;
            uint32_t cond = in & 0xF;
            if (o % 8 != 0) { *(uint32_t*)(tr+o) = 0xD503201F; o += 4; }
            *(uint32_t*)(tr+o)=0x54000000 | (0x14>>2<<5) | (cond^1); o+=4;
            *(uint32_t*)(tr+o)=0x58000050; o+=4; *(uint32_t*)(tr+o)=0xD61F0200; o+=4; *(uint64_t*)(tr+o)=tgt; o+=8;
        } else if ((in & 0x7E000000) == 0x34000000){ // CBZ/CBNZ (imm19)
            int64_t off=(int64_t)((in>>5)&0x7FFFF); off=(off<<45)>>43; uint64_t tgt=pc+off;
            uint32_t inv = in ^ 0x01000000;
            if (o % 8 != 0) { *(uint32_t*)(tr+o) = 0xD503201F; o += 4; }
            *(uint32_t*)(tr+o)=(inv & 0xFF00001F) | (0x14>>2<<5); o+=4;
            *(uint32_t*)(tr+o)=0x58000050; o+=4; *(uint32_t*)(tr+o)=0xD61F0200; o+=4; *(uint64_t*)(tr+o)=tgt; o+=8;
        } else if ((in & 0x7E000000) == 0x36000000){ // TBZ/TBNZ (imm14)
            int64_t off=(int64_t)((in>>5)&0x3FFF); off=(off<<50)>>48; uint64_t tgt=pc+off;
            uint32_t inv = in ^ 0x01000000;
            if (o % 8 != 0) { *(uint32_t*)(tr+o) = 0xD503201F; o += 4; }
            *(uint32_t*)(tr+o)=(inv & 0xFFF8001F) | (0x14>>2<<5); o+=4;
            *(uint32_t*)(tr+o)=0x58000050; o+=4; *(uint32_t*)(tr+o)=0xD61F0200; o+=4; *(uint64_t*)(tr+o)=tgt; o+=8;
        } else if ((in & 0x9F000000) == 0x10000000){ // ADR (imm)
            uint32_t rd=in&0x1F; int64_t imm=(((in>>5)&0x7FFFF)<<2)|((in>>29)&3); imm=(imm<<43)>>43;
            uint64_t tgt=pc+imm;
            if (o % 8 != 0) { *(uint32_t*)(tr+o) = 0xD503201F; o += 4; }
            *(uint32_t*)(tr+o)=0x58000040|rd; o+=4; *(uint32_t*)(tr+o)=0x14000003; o+=4; *(uint64_t*)(tr+o)=tgt; o+=8;
        } else if ((in & 0x9F000000) == 0x90000000){ // ADRP
            uint32_t rd=in&0x1F; int64_t imm=(((in>>5)&0x7FFFF)<<2)|((in>>29)&3); imm=(imm<<43)>>43; imm<<=12;
            uint64_t tgt=(pc & ~0xFFFULL)+imm;
            if (o % 8 != 0) { *(uint32_t*)(tr+o) = 0xD503201F; o += 4; }
            *(uint32_t*)(tr+o)=0x58000040|rd; o+=4; *(uint32_t*)(tr+o)=0x14000003; o+=4; *(uint64_t*)(tr+o)=tgt; o+=8;
        } else if ((in & 0x3B000000) == 0x18000000){ // LDR (literal)
            uint32_t rt=in&0x1F; int64_t off=(int64_t)((in>>5)&0x7FFFF); off=(off<<45)>>43; uint64_t tgt=pc+off;
            int is64 = (in>>30)&1;
            if (o % 8 != 0) { *(uint32_t*)(tr+o) = 0xD503201F; o += 4; }
            *(uint32_t*)(tr+o)=0x58000040|rt; o+=4; *(uint32_t*)(tr+o)=0x14000003; o+=4; *(uint64_t*)(tr+o)=tgt; o+=8;
            *(uint32_t*)(tr+o)= is64 ? (0xF9400000|rt|(rt<<5)) : (0xB9400000|rt|(rt<<5)); o+=4; // ldr Rt,[Rt]
        } else {
            *(uint32_t*)(tr+o)=in; o+=4; // position-independent: copy verbatim
        }
    }
    return o;
}

static int inline_hook(void* target, void* handler, fn8* orig_out){
    uint8_t* t = (uint8_t*)target;
    uint32_t first = *(uint32_t*)t;
    uintptr_t pg = (uintptr_t)t & ~0xFFFUL;
    if (mprotect((void*)pg, 0x2000, PROT_READ|PROT_WRITE|PROT_EXEC) != 0) { LOG("mprotect fail %p", t); return -1; }
    uint8_t* tr = (uint8_t*)mmap(NULL, 256, PROT_READ|PROT_WRITE|PROT_EXEC, MAP_PRIVATE|MAP_ANONYMOUS, -1, 0);
    if (tr == MAP_FAILED) { LOG("mmap fail"); return -1; }
    int trlen = relocate(tr, t, 4);     // relocate 4 prologue instrs (PC-relative fixed up)
    if (trlen % 8 != 0) {
        *(uint32_t*)(tr + trlen) = 0xD503201F; // NOP align jump target
        trlen += 4;
    }
    write_jump(tr + trlen, t + 16);     // jump back to target+16
    __builtin___clear_cache((char*)tr, (char*)tr + trlen + 16);
    *orig_out = (fn8)tr;
    write_jump(t, handler);         // patch target -> handler
    __builtin___clear_cache((char*)t, (char*)t + 16);
    LOG("hooked %p (first was %08x) tramp=%p", t, first, tr);
    return 0;
}

static int find_cb(struct dl_phdr_info* info, size_t sz, void* data){
    if (info->dlpi_name && strstr(info->dlpi_name, "libil2cpp.so")) { g_base = (uintptr_t)info->dlpi_addr; return 1; }
    return 0;
}

// Single 32-bit instruction rewrite at (g_base+rva). Installed before the target is first
// executed (constructor thread runs at app start; the patched funcs run only later), so
// libnb's lazy translation picks up the new word -- same guarantee as the inline hooks.
static void poke32(uintptr_t rva, uint32_t word){
    uint8_t* t = (uint8_t*)(g_base + rva);
    uintptr_t pg = (uintptr_t)t & ~0xFFFUL;
    if (mprotect((void*)pg, 0x2000, PROT_READ|PROT_WRITE|PROT_EXEC) != 0){ LOG("poke mprotect fail 0x%lx", (long)rva); return; }
    uint32_t old = *(uint32_t*)t;
    *(uint32_t*)t = word;
    __builtin___clear_cache((char*)t, (char*)t + 4);
    LOG("poked 0x%lx : %08x -> %08x", (long)rva, old, word);
}

static void poke_ret_i32(uintptr_t rva, int32_t imm){
    uint32_t insn;
    if (imm == 0) {
        insn = 0x2A1F03E0u; // mov w0, wzr
    } else if (imm > 0 && imm <= 65535) {
        insn = 0x52800000u | ((uint32_t)imm << 5); // mov w0, #imm
    } else if (imm < 0 && imm >= -65536) {
        insn = 0x12800000u | ((uint32_t)(-(imm + 1)) << 5); // movn w0, #(~imm)
    } else {
        return;
    }
    poke32(rva, insn);
    poke32(rva + 4, 0xD65F03C0u); // ret
}

typedef void (*fn_set_fixedDeltaTime)(float);
static fn_set_fixedDeltaTime orig_set_fixedDeltaTime = NULL;

static void hooked_set_fixedDeltaTime(float value) {
    int target_fps = tftf_get_target_fps();
    if (target_fps >= 120) {
        // High-framerate decoupling (Option A):
        // Lock physics step to 60Hz (1/60s = 0.0166667s) so that state machines,
        // hit reactions, and heavy attack charging stay 1:1 anchored to wall-clock time.
        value = 1.0f / 60.0f;
    }
    if (orig_set_fixedDeltaTime) {
        orig_set_fixedDeltaTime(value);
    }
}

static fn8 orig_set_targetFrameRate = NULL;
static void* hooked_set_targetFrameRate(void* fps, void* m, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7){
    int req_fps = (int)(intptr_t)fps;
    int target_fps = tftf_get_target_fps();
    if (target_fps <= 0) target_fps = 60;
    LOG("Application.set_targetFrameRate: req=%d -> forcing %d", req_fps, target_fps);
    if (orig_set_targetFrameRate) {
        return orig_set_targetFrameRate((void*)(intptr_t)target_fps, m, a2, a3, a4, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_set_vSyncCount = NULL;
static void* hooked_set_vSyncCount(void* count, void* m, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7){
    int req_vsync = (int)(intptr_t)count;
    LOG("QualitySettings.set_vSyncCount: req=%d -> forcing 0", req_vsync);
    if (orig_set_vSyncCount) {
        return orig_set_vSyncCount((void*)(intptr_t)0, m, a2, a3, a4, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_ToggleAutoFight = NULL;
static void* hooked_ToggleAutoFight(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    LOG("[AUTOFIGHT] AutoFightManager.ToggleAutoFight invoked!");
    if (orig_ToggleAutoFight) return orig_ToggleAutoFight(a0, a1, a2, a3, a4, a5, a6, a7);
    return NULL;
}

static void* s_pvp_manager_instance = NULL;
static void* s_last_arena_event = NULL;

static fn8 orig_QuitArena = NULL;
static void* hooked_QuitArena(void* this_ptr, void* arenaID, void* onComplete, void* a3, void* a4, void* a5, void* a6, void* a7) {
    LOG("[PVP] PVPManager.QuitArena: this=%p arenaID=%p onComplete=%p", this_ptr, arenaID, onComplete);
    if (this_ptr) {
        s_pvp_manager_instance = this_ptr;
        *(void**)((uintptr_t)this_ptr + 0x38) = NULL;
    }
    void* ret = NULL;
    PROTECT(
        if (orig_QuitArena) {
            ret = orig_QuitArena(this_ptr, arenaID, onComplete, a3, a4, a5, a6, a7);
        }
    );
    return ret;
}

static fn8 orig_get_Arena = NULL;
static void* hooked_get_Arena(void* this_ptr, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* ret = NULL;
    PROTECT(
        if (orig_get_Arena) {
            ret = orig_get_Arena(this_ptr, a1, a2, a3, a4, a5, a6, a7);
        }
    );
    if (ret) {
        s_last_arena_event = ret;
    } else if (s_last_arena_event) {
        LOG("[PVP] PVPArenaResultsScreenModel.get_Arena: Match was null, returning cached s_last_arena_event=%p", s_last_arena_event);
        ret = s_last_arena_event;
    }
    return ret;
}

static fn8 orig_SelectArena = NULL;
static void* hooked_SelectArena(void* this_ptr, void* arena, void* scene, void* a3, void* a4, void* a5, void* a6, void* a7) {
    LOG("[PVP] PVPFlow.SelectArena: this=%p arena=%p scene=%p", this_ptr, arena, scene);
    if (arena) {
        s_last_arena_event = arena;
    } else if (s_last_arena_event) {
        LOG("[PVP] PVPFlow.SelectArena: arena was NULL, substituting cached s_last_arena_event=%p", s_last_arena_event);
        arena = s_last_arena_event;
    }

    /* Clear _currentMatchData on PVPManager so AdvanceFlowState() triggers FindMatch for the new series */
    if (s_pvp_manager_instance) {
        LOG("[PVP] PVPFlow.SelectArena: clearing _currentMatchData on PVPManager %p", s_pvp_manager_instance);
        *(void**)((uintptr_t)s_pvp_manager_instance + 0x38) = NULL;
    }

    void* ret = NULL;
    PROTECT(
        if (orig_SelectArena) {
            ret = orig_SelectArena(this_ptr, arena, scene, a3, a4, a5, a6, a7);
        }
    );
    return ret;
}

// ============================================================================
// FIX: Prevent crash when opening Energon store with empty / null payments tabs
// EB.UI.Payouts.PayoutsModel.GetDefaultTabId (RVA: 0x00D9FF50)
// ============================================================================
static fn8 orig_PayoutsModel_GetDefaultTabId = NULL;
static void* hooked_PayoutsModel_GetDefaultTabId(void* self, void* tabs, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (!tabs || !obj_ok(tabs)) {
        flog("[PAYOUTS] PayoutsModel.GetDefaultTabId: tabs is null/invalid -> return empty string");
        return g_strnew ? g_strnew("") : NULL;
    }
    // In IL2CPP 64-bit array, max_length is at offset 0x18
    int32_t len = *(int32_t*)((char*)tabs + 0x18);
    if (len <= 0) {
        flog("[PAYOUTS] PayoutsModel.GetDefaultTabId: tabs is empty (len=%d) -> return empty string", len);
        return g_strnew ? g_strnew("") : NULL;
    }
    void* ret = NULL;
    PROTECT(
        if (orig_PayoutsModel_GetDefaultTabId) {
            ret = orig_PayoutsModel_GetDefaultTabId(self, tabs, a2, a3, a4, a5, a6, a7);
        }
    );
    return ret;
}

// ============================================================================
// FIX: Prevent UI freeze when expanding Crystal (Gacha) poster/card
// EB.UI.Gacha.TFormGachaPurchaseItem.SetupStoreItems (RVA: 0x10D24C4)
// When gachaGameStoreItems is empty, _storeItemsInitialized remains false forever
// and WaitForStoreItems hangs in while(!_storeItemsInitialized) yield return null,
// leaving BusyBlockerManager (UiAnimation) permanently blocking touch input.
// ============================================================================
static fn8 orig_TFormGachaPurchaseItem_SetupStoreItems = NULL;
static void* hooked_TFormGachaPurchaseItem_SetupStoreItems(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* ret = NULL;
    PROTECT(
        if (orig_TFormGachaPurchaseItem_SetupStoreItems) {
            ret = orig_TFormGachaPurchaseItem_SetupStoreItems(self, a1, a2, a3, a4, a5, a6, a7);
        }
    );
    if (obj_ok(self)) {
        void* config = *(void**)((char*)self + 0x258);
        void* list = (config && obj_ok(config)) ? *(void**)((char*)config + 0x20) : NULL;
        int32_t count = (list && obj_ok(list)) ? *(int32_t*)((char*)list + 0x18) : 0;
        if (count <= 0) {
            *(uint8_t*)((char*)self + 0x2B8) = 1; // _storeItemsInitialized = true
            flog("[GACHA] SetupStoreItems: empty store items (count=%d) -> force _storeItemsInitialized=1", count);
        }
    }
    return ret;
}

static fn8 orig_GetPVPArenaCost = NULL;
static void* hooked_GetPVPArenaCost(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    LOG("[PVP] PVPManager.GetPVPArenaCost: this=%p pid=%p arena=%p", a0, a1, a2);
    if (a0) s_pvp_manager_instance = a0;
    if (a2) s_last_arena_event = a2;
    if (!a2) return NULL;
    void* ret = NULL;
    PROTECT(
        if (orig_GetPVPArenaCost) {
            ret = orig_GetPVPArenaCost(a0, a1, a2, a3, a4, a5, a6, a7);
        }
    );
    if (!ret) {
        ret = *(void**)((uintptr_t)a2 + 0x110); /* arena->FindOpponentCost */
        LOG("[PVP] GetPVPArenaCost fallback to FindOpponentCost=%p", ret);
    }
    return ret;
}

static fn8 orig_PVPPlayerContestantItem_Init = NULL;
static void* hooked_PVPPlayerContestantItem_Init(void* this_ptr, void* p, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (p) {
        void** p_team = (void**)((uintptr_t)p + 0x20);
        if (!*p_team) {
            typedef void* (*fn_GetSavedTeam)(void*, void*);
            fn_GetSavedTeam get_saved = (fn_GetSavedTeam)(g_base + 0x00C200EC);
            if (get_saved && g_strnew) {
                void* sid = g_strnew("0");
                PROTECT(
                    *p_team = get_saved(sid, NULL);
                );
                LOG("[PVP] PVPPlayerContestantItem.Init: p->Team was NULL, patched with GetSavedTeam('0')=%p", *p_team);
            }
        }
    }
    void* ret = NULL;
    PROTECT(
        if (orig_PVPPlayerContestantItem_Init) {
            ret = orig_PVPPlayerContestantItem_Init(this_ptr, p, a2, a3, a4, a5, a6, a7);
        }
    );
    return ret;
}

static fn8 orig_PVPPlaceHeroWidget_Init = NULL;
static void* hooked_PVPPlaceHeroWidget_Init(void* this_ptr, void* data, void* completed, void* a3, void* a4, void* a5, void* a6, void* a7) {
    LOG("[PVP] PVPPlaceHeroWidget.Init: this=%p data=%p completed=%p", this_ptr, data, completed);
    if (!data) {
        typedef void* (*fn_GetSavedTeam)(void*, void*);
        fn_GetSavedTeam get_saved = (fn_GetSavedTeam)(g_base + 0x00C200EC);
        if (get_saved && g_strnew) {
            void* sid = g_strnew("0");
            PROTECT(
                data = get_saved(sid, NULL);
            );
            LOG("[PVP] PVPPlaceHeroWidget.Init: data was NULL, patched with GetSavedTeam('0')=%p", data);
        }
    }
    void* ret = NULL;
    PROTECT(
        if (orig_PVPPlaceHeroWidget_Init) {
            ret = orig_PVPPlaceHeroWidget_Init(this_ptr, data, completed, a3, a4, a5, a6, a7);
        }
    );
    return ret;
}

typedef void* (*fn_get_gameObject)(void*);
typedef void (*fn_SetActive)(void*, int);
typedef int (*fn_get_activeSelf)(void*);
typedef int (*fn_get_activeInHierarchy)(void*);
typedef void* (*fn_get_transform)(void*);
typedef void* (*fn_GetParent)(void*);

static fn_get_gameObject s_get_gameObject = NULL;
static fn_SetActive s_SetActive = NULL;
static fn_get_activeSelf s_get_activeSelf = NULL;
static fn_get_activeInHierarchy s_get_activeInHierarchy = NULL;
static fn_get_transform s_get_transform = NULL;
static fn_GetParent s_GetParent = NULL;

static fn8 orig_il2cpp_GameObject_SetActive = NULL;
static void* hooked_il2cpp_GameObject_SetActive(void* go, void* active_arg, void* method, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (orig_il2cpp_GameObject_SetActive) {
        return orig_il2cpp_GameObject_SetActive(go, active_arg, method, a3, a4, a5, a6, a7);
    }
    return NULL;
}

static fn_SetActive orig_unity_GameObject_SetActive = NULL;
static void hooked_unity_GameObject_SetActive(void* go, int active) {
    if (orig_unity_GameObject_SetActive) {
        orig_unity_GameObject_SetActive(go, active);
    }
}

static void ensure_active_hierarchy(void* comp, const char* context);

typedef void* (*fn_StartCoroutineManaged2)(void*, void*);
static fn_StartCoroutineManaged2 orig_StartCoroutineManaged2 = NULL;
static void* hooked_StartCoroutineManaged2(void* mb, void* enumerator) {
    if (orig_StartCoroutineManaged2) {
        return orig_StartCoroutineManaged2(mb, enumerator);
    }
    return NULL;
}

typedef void* (*fn_StartCoroutineManaged)(void*, void*, void*);
static fn_StartCoroutineManaged orig_StartCoroutineManaged = NULL;
static void* hooked_StartCoroutineManaged(void* mb, void* method_name, void* val) {
    if (orig_StartCoroutineManaged) {
        return orig_StartCoroutineManaged(mb, method_name, val);
    }
    return NULL;
}

static void install_unity_icall_hooks(void) {
    // Disabled: hooking SetActive/StartCoroutine corrupted object lifecycle and UI deactivation
    return;
}

static void resolve_unity_icalls_lazy(void) {
    if (s_get_gameObject && s_SetActive) {
        return;
    }
    if (g_base) {
        s_get_gameObject = (fn_get_gameObject)(g_base + 0x1B4BD28);
        s_SetActive = (fn_SetActive)(g_base + 0x1B50CA8);
        s_get_activeSelf = (fn_get_activeSelf)(g_base + 0x1B50CF8);
        s_get_activeInHierarchy = (fn_get_activeInHierarchy)(g_base + 0x1B50D38);
        s_get_transform = (fn_get_transform)(g_base + 0x1B4BCE8);
        s_GetParent = (fn_GetParent)(g_base + 0x16AA7D8);
        flog("DIRECT_UNITY_CALLS: go=%p, act=%p, self=%p, hier=%p, trans=%p, parent=%p",
             s_get_gameObject, s_SetActive, s_get_activeSelf, s_get_activeInHierarchy, s_get_transform, s_GetParent);
    }
}

static void ensure_active_hierarchy(void* comp, const char* context) {
    if (!comp) return;
    resolve_unity_icalls_lazy();
    if (!s_get_gameObject || !s_SetActive) {
        flog("PREFIGHT_ACTIVE [%s]: icalls still NULL (go=%p, act=%p)", context ? context : "unknown", s_get_gameObject, s_SetActive);
        return;
    }
    PROTECT({
        void* go = s_get_gameObject(comp);
        if (!go) return;

        int is_act_self = s_get_activeSelf ? s_get_activeSelf(go) : 0;
        int is_act_hier = s_get_activeInHierarchy ? s_get_activeInHierarchy(go) : 0;
        if (!is_act_self || !is_act_hier) {
            flog("PREFIGHT_ACTIVE [%s]: target go=%p activeSelf=%d activeInHierarchy=%d -> activating self!",
                 context ? context : "unknown", go, is_act_self, is_act_hier);
            if (orig_unity_GameObject_SetActive) orig_unity_GameObject_SetActive(go, 1);
            else s_SetActive(go, 1);
        }

        if (s_get_transform && s_GetParent) {
            void* t = s_get_transform(comp);
            int depth = 0;
            // Only traverse immediate parent (depth < 3) to ensure Window/SCI is active, never root/scene!
            while (t && depth++ < 3) {
                void* p = s_GetParent(t);
                if (!p) break;
                void* pgo = s_get_gameObject ? s_get_gameObject(p) : NULL;
                if (pgo) {
                    int p_self = s_get_activeSelf ? s_get_activeSelf(pgo) : 0;
                    if (!p_self) {
                        flog("PREFIGHT_ACTIVE [%s]: parent go=%p (depth %d) is inactive -> activating parent!",
                             context ? context : "unknown", pgo, depth);
                        if (orig_unity_GameObject_SetActive) orig_unity_GameObject_SetActive(pgo, 1);
                        else s_SetActive(pgo, 1);
                    }
                }
                t = p;
            }
        }

        int final_hier = s_get_activeInHierarchy ? s_get_activeInHierarchy(go) : 1;
        flog("PREFIGHT_ACTIVE [%s]: completed, final activeInHierarchy=%d", context ? context : "unknown", final_hier);
    });
}

static fn8 orig_PrefightScreenPresentation_Init = NULL;
static void* hooked_PrefightScreenPresentation_Init(void* self, void* dataProvider, void* config, void* onReadyCallback, void* method, void* a5, void* a6, void* a7) {
    flog("PREFIGHT_INIT (0x0E419A8): self=%p dataProvider=%p config=%p onReadyCallback=%p", self, dataProvider, config, onReadyCallback);
    ensure_active_hierarchy(self, "PrefightScreenPresentation.Init");
    if (orig_PrefightScreenPresentation_Init) {
        return orig_PrefightScreenPresentation_Init(self, dataProvider, config, onReadyCallback, method, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_PrefightScreenPresentation_Setup = NULL;
static void* hooked_PrefightScreenPresentation_Setup(void* self, void* controller, void* method, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PREFIGHT_SETUP (0x0E40F90): self=%p controller=%p", self, controller);
    ensure_active_hierarchy(self, "PrefightScreenPresentation.Setup");
    if (orig_PrefightScreenPresentation_Setup) {
        return orig_PrefightScreenPresentation_Setup(self, controller, method, a3, a4, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_PreFightScreen_WindowEnter = NULL;
static void* hooked_PreFightScreen_WindowEnter(void* self, void* isFirstEntry, void* method, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PREFIGHT_WINDOW_ENTER (0x0E3915C): self=%p isFirstEntry=%p", self, isFirstEntry);
    ensure_active_hierarchy(self, "PreFightScreen.WindowEnter");
    if (orig_PreFightScreen_WindowEnter) {
        return orig_PreFightScreen_WindowEnter(self, isFirstEntry, method, a3, a4, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_PreFightScreen_WindowExit = NULL;
static void* hooked_PreFightScreen_WindowExit(void* self, void* method, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PREFIGHT_WINDOW_EXIT (0x0E395BC): self=%p", self);
    autotest_on_prefight_exit();
    PROTECT({
        if (self && obj_ok(self)) {
            void* pres = *(void**)((char*)self + 0xA0); // _presentation
            if (pres && obj_ok(pres)) {
                void (*unuse_bots)(void*, void*) = (void(*)(void*, void*))(g_base + 0x00E46074);
                if (unuse_bots) {
                    flog("PREFIGHT_WINDOW_EXIT: calling UnuseBots on presentation=%p", pres);
                    unuse_bots(pres, NULL);
                }
            }
        }
    });
    if (orig_PreFightScreen_WindowExit) {
        return orig_PreFightScreen_WindowExit(self, method, a2, a3, a4, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_PreFightScreen_ReleaseResources = NULL;
static void* hooked_PreFightScreen_ReleaseResources(void* self, void* method, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PREFIGHT_RELEASE_RESOURCES (0x0E395E4): self=%p", self);
    PROTECT({
        if (self && obj_ok(self)) {
            void* pres = *(void**)((char*)self + 0xA0); // _presentation
            if (pres && obj_ok(pres)) {
                void (*unuse_bots)(void*, void*) = (void(*)(void*, void*))(g_base + 0x00E46074);
                if (unuse_bots) {
                    flog("PREFIGHT_RELEASE_RESOURCES: calling UnuseBots on presentation=%p", pres);
                    unuse_bots(pres, NULL);
                }
            }
        }
    });
    if (orig_PreFightScreen_ReleaseResources) {
        return orig_PreFightScreen_ReleaseResources(self, method, a2, a3, a4, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_PrefightScreenData_IsAboutToExpire = NULL;
static void* hooked_PrefightScreenData_IsAboutToExpire(void* self, void* method, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PFS_IS_ABOUT_TO_EXPIRE (0x00E3E778): self=%p caller=%p -> returning 0 (NEVER EXPIRE)", self, __builtin_return_address(0));
    return (void*)0;
}

static fn8 orig_PrefightScreenData_QuitRaidFlow = NULL;
static void* hooked_PrefightScreenData_QuitRaidFlow(void* self, void* method, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PFS_QUIT_RAID_FLOW (0x00E3E9F8): self=%p caller=%p -> SUPPRESSED!", self, __builtin_return_address(0));
    return NULL;
}

static fn8 orig_PrefightScreenData_ForceClose = NULL;
static void* hooked_PrefightScreenData_ForceClose(void* self, void* method, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PFS_FORCE_CLOSE (0x00E3EB6C): self=%p caller=%p -> SUPPRESSED!", self, __builtin_return_address(0));
    return NULL;
}

static fn8 orig_PrefightScreenData_RequestQuitOrCancel = NULL;
static void* hooked_PrefightScreenData_RequestQuitOrCancel(void* self, void* method, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PFS_REQUEST_QUIT_OR_CANCEL (0x00E3E850): self=%p caller=%p -> SUPPRESSED!", self, __builtin_return_address(0));
    return NULL;
}

static fn8 orig_PrefightScreenData_CheckTeamDeathEarlyOut = NULL;
static void* hooked_PrefightScreenData_CheckTeamDeathEarlyOut(void* self, void* method, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PFS_CHECK_TEAM_DEATH (0x00E3E3AC): self=%p caller=%p", self, __builtin_return_address(0));
    if (orig_PrefightScreenData_CheckTeamDeathEarlyOut) {
        return orig_PrefightScreenData_CheckTeamDeathEarlyOut(self, method, a2, a3, a4, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_PreFightScreen_OnForceClose = NULL;
static void* hooked_PreFightScreen_OnForceClose(void* self, void* method, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PREFIGHT_ON_FORCE_CLOSE (0x00E39FEC): self=%p caller=%p -> SUPPRESSED!", self, __builtin_return_address(0));
    return NULL;
}

static fn8 orig_PreFightScreen_OnError = NULL;
static void* hooked_PreFightScreen_OnError(void* self, void* err, void* method, void* a3, void* a4, void* a5, void* a6, void* a7) {
    char buf[256];
    if (!read_str(err, buf, sizeof(buf))) strcpy(buf, "<null>");
    flog("PREFIGHT_ON_ERROR (0x00E3A0AC): self=%p error='%s' caller=%p", self, buf, __builtin_return_address(0));
    if (orig_PreFightScreen_OnError) {
        return orig_PreFightScreen_OnError(self, err, method, a3, a4, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_PreFightScreen_WindowReady = NULL;
static void* hooked_PreFightScreen_WindowReady(void* self, void* method, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PREFIGHT_WINDOW_READY (0x00E39078): self=%p caller=%p", self, __builtin_return_address(0));
    ensure_active_hierarchy(self, "PreFightScreen.WindowReady");
    if (orig_PreFightScreen_WindowReady) {
        return orig_PreFightScreen_WindowReady(self, method, a2, a3, a4, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_PreFightScreen_OnIntroTransitionComplete = NULL;
static void* hooked_PreFightScreen_OnIntroTransitionComplete(void* self, void* method, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PREFIGHT_INTRO_COMPLETE (0x00E393C0): self=%p caller=%p", self, __builtin_return_address(0));
    ensure_active_hierarchy(self, "PreFightScreen.OnIntroTransitionComplete");
    void* ret = NULL;
    if (orig_PreFightScreen_OnIntroTransitionComplete) {
        ret = orig_PreFightScreen_OnIntroTransitionComplete(self, method, a2, a3, a4, a5, a6, a7);
    }
    autotest_on_prefight_ready(self);
    return ret;
}

static fn8 orig_PrefightScreenPresentation_InitTowers = NULL;
static void* hooked_PrefightScreenPresentation_InitTowers(void* self, void* method, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PREFIGHT_INIT_TOWERS (0x00E42EB0): self=%p caller=%p", self, __builtin_return_address(0));
    if (orig_PrefightScreenPresentation_InitTowers) {
        return orig_PrefightScreenPresentation_InitTowers(self, method, a2, a3, a4, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_PrefightScreenPresentation_InitButtons = NULL;
static void* hooked_PrefightScreenPresentation_InitButtons(void* self, void* method, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PREFIGHT_INIT_BUTTONS (0x00E43614): self=%p caller=%p", self, __builtin_return_address(0));
    if (orig_PrefightScreenPresentation_InitButtons) {
        return orig_PrefightScreenPresentation_InitButtons(self, method, a2, a3, a4, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_Gameboard_SetupBoard = NULL;
static void* g_current_raid_opponent_data = NULL;
static void* hooked_Gameboard_SetupBoard(void* self, void* aq, void* preview, void* initialSetup, void* onComplete, void* onQuestComplete, void* modeSpecificData, void* forceReuse) {
    flog("GAMEBOARD_SETUP_BOARD (0x00A50A20): self=%p aq=%p modeSpecificData=%p", self, aq, modeSpecificData);
    if (modeSpecificData) {
        g_current_raid_opponent_data = modeSpecificData;
    }
    if (orig_Gameboard_SetupBoard) {
        return orig_Gameboard_SetupBoard(self, aq, preview, initialSetup, onComplete, onQuestComplete, modeSpecificData, forceReuse);
    }
    return NULL;
}

static fn8 orig_PreFightScreen_OnFight = NULL;
static void* hooked_PreFightScreen_OnFight(void* self, void* method, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PREFIGHT_ON_FIGHT_CLICK (0x00E397BC): self=%p", self);
    if (self && obj_ok(self)) {
        void** p_config = (void**)((uintptr_t)self + 0x88);
        if (p_config && *p_config && obj_ok(*p_config)) {
            void* cfg = *p_config;
            void** p_modeData = (void**)((uintptr_t)cfg + 0x30);
            flog("  PreFightScreen._config=%p ModeSpecificData=%p g_current_raid_opponent_data=%p",
                 cfg, *p_modeData, g_current_raid_opponent_data);
            if (!*p_modeData && g_current_raid_opponent_data) {
                flog("  Injecting cached ModeSpecificData into PreFightParams!");
                *p_modeData = g_current_raid_opponent_data;
            }
        }
    }
    if (orig_PreFightScreen_OnFight) {
        return orig_PreFightScreen_OnFight(self, method, a2, a3, a4, a5, a6, a7);
    }
    return NULL;
}

typedef void* (*fn_pfs_onfight)(
    void* self, void* player, void* opponent, void* questEnemy,
    void* sceneName, void* currentTeam, void* aiProfileName, void* aiPersonalityName,
    void* activeQuest, void* mapTile, int timeOfDay, void* modeSpecificData,
    void* opponentTower, void* postFightDialogue, void* methodInfo
);
static fn_pfs_onfight orig_PrefightScreenData_OnFight = NULL;

static void* hooked_PrefightScreenData_OnFight(
    void* self, void* player, void* opponent, void* questEnemy,
    void* sceneName, void* currentTeam, void* aiProfileName, void* aiPersonalityName,
    void* activeQuest, void* mapTile, int timeOfDay, void* modeSpecificData,
    void* opponentTower, void* postFightDialogue, void* methodInfo
) {
    char s_scene[64] = "<null>";
    char s_aiprof[64] = "<null>";
    char s_aiper[64] = "<null>";
    read_str(sceneName, s_scene, sizeof(s_scene));
    read_str(aiProfileName, s_aiprof, sizeof(s_aiprof));
    read_str(aiPersonalityName, s_aiper, sizeof(s_aiper));

    flog("PREFIGHT_SCREENDATA_ON_FIGHT (0x00E3EBA8):");
    flog("  self=%p player=%p opp=%p qEnemy=%p", self, player, opponent, questEnemy);
    flog("  scene='%s' team=%p aiProf='%s' aiPer='%s'", s_scene, currentTeam, s_aiprof, s_aiper);
    flog("  aq=%p mapTile=%p tod=%d modeSpecificData=%p oppTower=%p dialogue=%p",
         activeQuest, mapTile, timeOfDay, modeSpecificData, opponentTower, postFightDialogue);

    if (!modeSpecificData && g_current_raid_opponent_data) {
        flog("  Recovered modeSpecificData from g_current_raid_opponent_data (%p)", g_current_raid_opponent_data);
        modeSpecificData = g_current_raid_opponent_data;
    }

    if (orig_PrefightScreenData_OnFight) {
        return orig_PrefightScreenData_OnFight(
            self, player, opponent, questEnemy, sceneName, currentTeam,
            aiProfileName, aiPersonalityName, activeQuest, mapTile,
            timeOfDay, modeSpecificData, opponentTower, postFightDialogue, methodInfo
        );
    }
    return NULL;
}

static fn8 orig_PrefightOnToggleAutoFight = NULL;
static void* hooked_PrefightOnToggleAutoFight(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    LOG("[AUTOFIGHT] PrefightScreenPresentation.OnToggleAutoFight invoked (self=%p)!", a0);
    if (orig_PrefightOnToggleAutoFight) return orig_PrefightOnToggleAutoFight(a0, a1, a2, a3, a4, a5, a6, a7);
    return NULL;
}

static fn8 orig_BattleArbiterOnToggleAutoFight = NULL;
static void* hooked_BattleArbiterOnToggleAutoFight(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    LOG("[AUTOFIGHT] BattleArbiter.OnToggleAutoFight invoked (self=%p, a1=%p)!", a0, a1);
    if (orig_BattleArbiterOnToggleAutoFight) return orig_BattleArbiterOnToggleAutoFight(a0, a1, a2, a3, a4, a5, a6, a7);
    return NULL;
}

// ==================== Projectile Collision Penetration ====================
// ==================== Player Invincibility Direct Hooks ====================
// PlayerController.ApplyDamage (0x01179630)
static volatile int s_in_pc_apply_damage = 0;
static fn8 orig_PlayerController_ApplyDamage = NULL;
static bool hooked_PlayerController_ApplyDamage(void* self, float amount, bool knockoutIfDead, void* method) {
    int pidx = -1;
    if (self && obj_ok(self)) {
        pidx = *(int32_t*)((char*)self + 0xF4);
        if (pidx == 0 && tftf_get_player_invincible()) {
            return false;
        }
    }
    if ((pidx == 0 || pidx == 1) && amount > 0.0f) {
        uint64_t now_ms = propgo_now_ms();
        uint64_t last_hit = s_last_direct_hit_ms[pidx];
        if (last_hit == 0 || now_ms < last_hit || (now_ms - last_hit) > 40) {
            flog("[AB_TRACE] EVT=DOT_TICK tgt=P%d dmg=%.1f", pidx, amount);
        }
    }
    if (pidx == 1 && autotest_is_dummy_invincible()) {
        knockoutIfDead = false;
        float cur_hp = skill_get_hp(1);
        float max_dmg = (cur_hp > 200.0f) ? (cur_hp - 200.0f) : 0.0f;
        if (amount > max_dmg) amount = max_dmg;
        if (amount <= 0.0f) return false;
    }
    if (orig_PlayerController_ApplyDamage) {
        typedef bool (*fn_apply_dmg)(void*, float, bool, void*);
        s_in_pc_apply_damage++;
        bool r = ((fn_apply_dmg)orig_PlayerController_ApplyDamage)(self, amount, knockoutIfDead, method);
        s_in_pc_apply_damage--;
        return r;
    }
    return false;
}

// PlayerAttributes.ApplyDamage (0x00DAD08C)
static fn8 orig_PlayerAttributes_ApplyDamage = NULL;
static void hooked_PlayerAttributes_ApplyDamage(void* self, float amount, void* method) {
    int pidx = -1;
    if (self && obj_ok(self)) {
        void* owner = *(void**)((char*)self + 0x28);
        pidx = (owner && obj_ok(owner)) ? *(int32_t*)((char*)owner + 0xF4) : -1;
        if (pidx == 0 && tftf_get_player_invincible()) {
            return;
        }
    }
    if (!s_in_pc_apply_damage && (pidx == 0 || pidx == 1) && amount > 0.0f) {
        uint64_t now_ms = propgo_now_ms();
        uint64_t last_hit = s_last_direct_hit_ms[pidx];
        if (last_hit == 0 || now_ms < last_hit || (now_ms - last_hit) > 40) {
            flog("[AB_TRACE] EVT=DOT_TICK tgt=P%d dmg=%.1f", pidx, amount);
        }
    }
    if (pidx == 1 && autotest_is_dummy_invincible()) {
        float cur_hp = skill_get_hp(1);
        float max_dmg = (cur_hp > 200.0f) ? (cur_hp - 200.0f) : 0.0f;
        if (amount > max_dmg) amount = max_dmg;
        if (amount <= 0.0f) return;
    }
    if (orig_PlayerAttributes_ApplyDamage) {
        typedef void (*fn_pa_apply_dmg)(void*, float, void*);
        ((fn_pa_apply_dmg)orig_PlayerAttributes_ApplyDamage)(self, amount, method);
    }
}

// Projectile.IgnoreCollisionDetection (0x00E9EA00)
// When returning true, DetectPlayerCollision immediately returns without reporting hit, exploding,
// or setting IgnorePlayer. The projectile flies right past the opponent!
static fn8 orig_Projectile_IgnoreCollisionDetection = NULL;
static bool hooked_Projectile_IgnoreCollisionDetection(void* self, void* method) {
    if (!self || !obj_ok(self)) return false;
    bool res = false;
    if (orig_Projectile_IgnoreCollisionDetection) {
        typedef bool (*fn_icd)(void*, void*);
        res = ((fn_icd)orig_Projectile_IgnoreCollisionDetection)(self, method);
    }
    if (res) return true;
    PROTECT({
        // In Projectile: _owner (PlayerController*) is at offset 0x50
        void* owner = *(void**)((char*)self + 0x50);
        if (owner && obj_ok(owner)) {
            // PlayerController Id: offset 0xF4 (0 = P0, 1 = P1)
            int owner_idx = *(int32_t*)((uintptr_t)owner + 0xF4);
            int opp_idx = 1 - owner_idx;
            const char* opp_id = (opp_idx == 0) ? g_p0_bot_id : g_p1_bot_id;
            if (opp_id && (strstr(opp_id, "windblade") != NULL || strstr(opp_id, "slipstream") != NULL)) {
                // If opponent is Windblade/Slipstream and is executing heavy attack (or has range penetration active):
                if (skill_is_heavy_attacking(opp_idx) || skill_has_buff(opp_idx, "windblade_heavy_range_immune") || skill_has_buff(opp_idx, "slipstream_heavy_range_immune")) {
                    res = true;
                    flog("PROJ_PENETRATE: Projectile %p ignored collision with Windblade (P%d) during heavy attack!", self, opp_idx);
                }
            }
            if (!res && (skill_dispatch_ranged_pierce_check(opp_idx, 8) || skill_dispatch_invulnerable_check(opp_idx))) {
                res = true;
                flog("PROJ_PENETRATE: Projectile %p ignored collision via generic pierce/invuln for P%d!", self, opp_idx);
            }
        }
    });
    return res;
}

// ==================== Unified Attack-End & Special-State Tracking ====================
// 1. PlayerController.ResolveHitResult (RVA 0x01178628): 捕获 ReceiveHit 之后最终的 HitResultData
// 2. PlayerController.ResolveAttackEvent (RVA 0x01179FF4): 单次打击事件彻底结束时唯一派发 on_attack_ended
// 3. Projectile.OnDisable (RVA 0x00E9DDD4): 兜底对手前冲/近战穿弹躲过导致 2s 超时回收的远程落空
// 4. PlayerSpecialAttackState.OnEnter / OnExit (RVA 0x00E339D8 / 0x00E33D60): 精准派发 SP1/SP2 进出状态

typedef struct {
    int valid;
    int event_id;
    int instigator_id;
    int target_id;
    int attack_level;
    int hit_index;
    int attack_count;
    uint32_t flags;
    float damage;
} PendingHitResult;

typedef struct {
    int valid;
    int event_id;
    int attack_level;
    int in_special;
    uint64_t start_ms;
} WaitingAttackEvent;

typedef struct {
    int event_id;
    uint64_t resolved_ms;
} ResolvedAttackEvent;

static PendingHitResult   s_pending_hit_results[2][16];
static WaitingAttackEvent s_waiting_attack_events[2][16];
static ResolvedAttackEvent s_resolved_events[2][16];
static int                s_resolved_event_cursor[2] = {0, 0};

void reset_attack_end_tracker(void) {
    memset(s_pending_hit_results, 0, sizeof(s_pending_hit_results));
    memset(s_waiting_attack_events, 0, sizeof(s_waiting_attack_events));
    memset(s_resolved_events, 0, sizeof(s_resolved_events));
    s_resolved_event_cursor[0] = 0;
    s_resolved_event_cursor[1] = 0;
}

static int is_event_already_resolved(int p_idx, int event_id, uint64_t now_ms) {
    if (p_idx < 0 || p_idx >= 2 || event_id == 0) return 0;
    for (int i = 0; i < 16; i++) {
        if (s_resolved_events[p_idx][i].event_id == event_id &&
            s_resolved_events[p_idx][i].resolved_ms > 0 &&
            now_ms <= s_resolved_events[p_idx][i].resolved_ms + 100) {
            return 1;
        }
    }
    return 0;
}

static void mark_event_resolved(int p_idx, int event_id, uint64_t now_ms) {
    if (p_idx < 0 || p_idx >= 2 || event_id == 0) return;
    int pos = s_resolved_event_cursor[p_idx] & 15;
    s_resolved_events[p_idx][pos].event_id = event_id;
    s_resolved_events[p_idx][pos].resolved_ms = now_ms;
    s_resolved_event_cursor[p_idx] = (pos + 1) & 15;
}

static void upsert_pending_hit_result(int p_idx, const PendingHitResult* rec) {
    if (p_idx < 0 || p_idx >= 2 || !rec || rec->event_id == 0) return;
    int empty_slot = -1;
    for (int i = 0; i < 16; i++) {
        if (s_pending_hit_results[p_idx][i].valid &&
            s_pending_hit_results[p_idx][i].event_id == rec->event_id) {
            s_pending_hit_results[p_idx][i] = *rec;
            return;
        }
        if (!s_pending_hit_results[p_idx][i].valid && empty_slot < 0) {
            empty_slot = i;
        }
    }
    if (empty_slot < 0) empty_slot = 0;
    s_pending_hit_results[p_idx][empty_slot] = *rec;
}

static int pop_pending_hit_result(int p_idx, int event_id, PendingHitResult* out) {
    if (p_idx < 0 || p_idx >= 2 || event_id == 0 || !out) return 0;
    for (int i = 0; i < 16; i++) {
        if (s_pending_hit_results[p_idx][i].valid &&
            s_pending_hit_results[p_idx][i].event_id == event_id) {
            *out = s_pending_hit_results[p_idx][i];
            s_pending_hit_results[p_idx][i].valid = 0;
            return 1;
        }
    }
    return 0;
}

static void add_waiting_attack_event(int p_idx, int event_id, int al, int in_sp, uint64_t now_ms) {
    if (p_idx < 0 || p_idx >= 2 || event_id == 0) return;
    int empty_slot = -1;
    for (int i = 0; i < 16; i++) {
        if (s_waiting_attack_events[p_idx][i].valid &&
            s_waiting_attack_events[p_idx][i].event_id == event_id) {
            s_waiting_attack_events[p_idx][i].start_ms = now_ms;
            s_waiting_attack_events[p_idx][i].attack_level = al;
            s_waiting_attack_events[p_idx][i].in_special = in_sp;
            return;
        }
        if (!s_waiting_attack_events[p_idx][i].valid && empty_slot < 0) {
            empty_slot = i;
        }
    }
    if (empty_slot < 0) empty_slot = 0;
    s_waiting_attack_events[p_idx][empty_slot].valid = 1;
    s_waiting_attack_events[p_idx][empty_slot].event_id = event_id;
    s_waiting_attack_events[p_idx][empty_slot].attack_level = al;
    s_waiting_attack_events[p_idx][empty_slot].in_special = in_sp;
    s_waiting_attack_events[p_idx][empty_slot].start_ms = now_ms;
}

static int pop_waiting_attack_event(int p_idx, int event_id, WaitingAttackEvent* out) {
    if (p_idx < 0 || p_idx >= 2 || event_id == 0 || !out) return 0;
    for (int i = 0; i < 16; i++) {
        if (s_waiting_attack_events[p_idx][i].valid &&
            s_waiting_attack_events[p_idx][i].event_id == event_id) {
            *out = s_waiting_attack_events[p_idx][i];
            s_waiting_attack_events[p_idx][i].valid = 0;
            return 1;
        }
    }
    return 0;
}

static void dispatch_attack_end_event(int p_idx, int event_id, int attack_level, int hit_idx,
                                      int attack_count, uint32_t flags, float damage, const char* source) {
    if (p_idx < 0 || p_idx >= 2 || event_id == 0) return;
    uint64_t now_ms = propgo_now_ms();
    if (is_event_already_resolved(p_idx, event_id, now_ms)) return;
    mark_event_resolved(p_idx, event_id, now_ms);

    SkillAttackEndContext end_ctx;
    memset(&end_ctx, 0, sizeof(end_ctx));
    end_ctx.attacker_player_index = p_idx;
    end_ctx.target_player_index   = 1 - p_idx;
    end_ctx.attacker_bot_id       = (p_idx == 0) ? g_p0_bot_id : g_p1_bot_id;
    end_ctx.target_bot_id         = (p_idx == 0) ? g_p1_bot_id : g_p0_bot_id;
    end_ctx.event_id              = event_id;
    end_ctx.attack_level          = attack_level;
    end_ctx.hit_index             = hit_idx;
    end_ctx.attack_count          = attack_count;
    end_ctx.flags                 = flags;
    end_ctx.is_last_hit           = ((flags & HIT_FLAG_LAST_HIT) != 0);
    end_ctx.is_missed             = ((flags & (HIT_FLAG_MISSED | HIT_FLAG_AVOIDED | HIT_FLAG_EVADED | HIT_FLAG_INVULNERABLE)) != 0)
                                    && ((flags & (HIT_FLAG_HIT | HIT_FLAG_BLOCKED | HIT_FLAG_CANCELLED | HIT_FLAG_REFLECTED)) == 0);
    end_ctx.damage                = damage;

    flog("ATTACK_ENDED: P%d(%s) ev=%d al=%d hit_idx=%d flags=0x%x dmg=%.1f (src=%s)",
         p_idx, end_ctx.attacker_bot_id ? end_ctx.attacker_bot_id : "?",
         end_ctx.event_id, end_ctx.attack_level, end_ctx.hit_index, end_ctx.flags, end_ctx.damage, source);

    skill_dispatch_attack_ended(&end_ctx);
}

static void flush_waiting_whiff_event(int p_idx, WaitingAttackEvent* ev, const char* reason) {
    if (!ev || !ev->valid || ev->event_id == 0) return;
    ev->valid = 0;

    int al = ev->attack_level;
    int in_sp = ev->in_special;
    uint32_t flags = (al == 8 ? HIT_FLAG_PROJECTILE : 0) | HIT_FLAG_MISSED;

    // 若属于 S 技，flags 绝对不带普通落空，且 al 必须为 16/32/64
    if (in_sp || al == 16 || al == 32 || al == 64) {
        flags = (al == 16 ? 0x2000 : 0) | HIT_FLAG_LAST_HIT;
    }

    dispatch_attack_end_event(p_idx, ev->event_id, al, 0, 0, flags, 0.0f, reason);
}

void process_waiting_attack_events_tick(uint64_t now_ms) {
    for (int p = 0; p < 2; p++) {
        for (int i = 0; i < 16; i++) {
            if (s_waiting_attack_events[p][i].valid) {
                if (now_ms >= s_waiting_attack_events[p][i].start_ms + 120) {
                    WaitingAttackEvent ev = s_waiting_attack_events[p][i];
                    s_waiting_attack_events[p][i].valid = 0;
                    flush_waiting_whiff_event(p, &ev, "whiff_timeout_120ms");
                }
            }
        }
    }
}

void flush_waiting_attack_events_for_player(int p_idx, const char* reason) {
    if (p_idx < 0 || p_idx >= 2) return;
    for (int i = 0; i < 16; i++) {
        if (s_waiting_attack_events[p_idx][i].valid) {
            WaitingAttackEvent ev = s_waiting_attack_events[p_idx][i];
            s_waiting_attack_events[p_idx][i].valid = 0;
            flush_waiting_whiff_event(p_idx, &ev, reason);
        }
    }
}

// PlayerController.ResolveHitResult (RVA: 0x01178628)
static fn8 orig_PlayerController_ResolveHitResult = NULL;
static void hooked_PlayerController_ResolveHitResult(void* self, void* hitResult, void* method) {
    if (orig_PlayerController_ResolveHitResult) {
        typedef void (*fn_rhr)(void*, void*, void*);
        ((fn_rhr)orig_PlayerController_ResolveHitResult)(self, hitResult, method);
    }
    // Always disarm transient GetDamageReceived hit token once a hit resolves so Evaded/Invulnerable early-returns cannot leak into a subsequent DOT tick
    s_current_hit_active = 0;
    s_current_hit_is_heavy = 0;
    s_current_hit_is_ranged = 0;
    s_current_hit_is_last = 0;
    if (!self || !obj_ok(self) || !hitResult || !obj_ok(hitResult)) return;
    PROTECT({
        int p_idx = *(int32_t*)((uintptr_t)self + 0xF4);
        if (p_idx >= 0 && p_idx < 2) {
            PendingHitResult rec;
            memset(&rec, 0, sizeof(rec));
            rec.valid         = 1;
            rec.event_id      = *(int32_t*)((uintptr_t)hitResult + 0x10); // HitResultData.Id
            rec.instigator_id = *(int32_t*)((uintptr_t)hitResult + 0x18); // HitResultData.InstigatorId
            rec.target_id     = *(int32_t*)((uintptr_t)hitResult + 0x1C); // HitResultData.TargetId
            rec.flags         = *(uint32_t*)((uintptr_t)hitResult + 0x20); // HitResultData.Flags
            rec.attack_level  = *(int32_t*)((uintptr_t)hitResult + 0x24); // HitResultData.AttackLevel
            rec.hit_index     = *(int32_t*)((uintptr_t)hitResult + 0x30); // HitResultData.HitIndex
            rec.attack_count  = *(int32_t*)((uintptr_t)hitResult + 0x34); // HitResultData.AttackCount
            rec.damage        = *(float*)((uintptr_t)hitResult + 0x3C);   // HitResultData.Damage

            if (rec.instigator_id != rec.target_id && rec.event_id != 0) {
                // 1. 精确 ID 匹配此前已到达的等待事件 (时序倒挂防御)
                WaitingAttackEvent wait_ev;
                int matched = pop_waiting_attack_event(p_idx, rec.event_id, &wait_ev);

                // 2. 兜底时间窗口互锁：若精确 ID 没对上，但最近 60ms 内刚好有该玩家等待中的攻击事件
                if (!matched) {
                    uint64_t now_ms = propgo_now_ms();
                    for (int i = 0; i < 16; i++) {
                        if (s_waiting_attack_events[p_idx][i].valid &&
                            now_ms <= s_waiting_attack_events[p_idx][i].start_ms + 60) {
                            wait_ev = s_waiting_attack_events[p_idx][i];
                            s_waiting_attack_events[p_idx][i].valid = 0;
                            matched = 1;
                            break;
                        }
                    }
                }

                if (matched) {
                    // 握手成功！直接以真实受击数据结算，阻断抢跑误判挥空
                    dispatch_attack_end_event(p_idx, rec.event_id, rec.attack_level, rec.hit_index,
                                             rec.attack_count, rec.flags, rec.damage, "hit_after_event_match");
                } else {
                    // ResolveAttackEvent 尚未到达，存入 pending 供后续消费
                    upsert_pending_hit_result(p_idx, &rec);
                }
            }
        }
    });
}

// PlayerController.ResolveAttackEvent (RVA: 0x01179FF4)
static fn8 orig_PlayerController_ResolveAttackEvent = NULL;
static void hooked_PlayerController_ResolveAttackEvent(void* self, int32_t event_id, void* method) {
    if (orig_PlayerController_ResolveAttackEvent) {
        typedef void (*fn_rae)(void*, int32_t, void*);
        ((fn_rae)orig_PlayerController_ResolveAttackEvent)(self, event_id, method);
    }
    if (!self || !obj_ok(self) || event_id == 0) return;

    int p_idx = -1;
    int is_ranged = 0;
    int is_medium = 0;
    int is_light = 0;
    int in_special = 0;
    int sp_level = 0;
    PROTECT({
        p_idx = *(int32_t*)((uintptr_t)self + 0xF4);
        is_ranged = (*(uint32_t*)((uintptr_t)self + 0x1c8) > 0);
        is_medium = (*(uint32_t*)((uintptr_t)self + 0x1c4) > 0);
        is_light  = (*(uint32_t*)((uintptr_t)self + 0x1c0) > 0);

        if (p_idx == 0 && g_p0_current_special_index > 0) {
            in_special = 1;
            sp_level = g_p0_current_special_index;
        } else if (p_idx == 1 && g_p1_current_special_index > 0) {
            in_special = 1;
            sp_level = g_p1_current_special_index;
        }
    });
    if (p_idx < 0 || p_idx >= 2) return;

    // 1. 精确 ID 匹配此前已到达的受击记录
    PendingHitResult rec;
    int has_rec = pop_pending_hit_result(p_idx, event_id, &rec);

    // 2. 兜底时间窗口互锁：若精确 ID 没对上，但 pending 队列中有最近 60ms 内到达的受击记录
    if (!has_rec) {
        for (int i = 0; i < 16; i++) {
            if (s_pending_hit_results[p_idx][i].valid &&
                s_pending_hit_results[p_idx][i].event_id != 0) {
                rec = s_pending_hit_results[p_idx][i];
                s_pending_hit_results[p_idx][i].valid = 0;
                has_rec = 1;
                break;
            }
        }
    }

    if (has_rec) {
        dispatch_attack_end_event(p_idx, event_id, rec.attack_level, rec.hit_index,
                                 rec.attack_count, rec.flags, rec.damage, "hit_before_event_match");
        return;
    }

    // 3. 既无先到受击记录也无匹配：绝对不直接视作落空！加入 waiting 队列等待后续物理判定
    int al = 1;
    if (in_special) {
        al = (sp_level == 1) ? 16 : ((sp_level == 2) ? 32 : 64);
    } else if (is_ranged) {
        al = 8;
    } else if (is_medium) {
        al = 2;
    } else if (is_light) {
        al = 1;
    } else if (s_last_atk_level > 0) {
        al = s_last_atk_level;
    }

    uint64_t now_ms = propgo_now_ms();
    add_waiting_attack_event(p_idx, event_id, al, in_special, now_ms);
}

// PlayerAttributes.get_Unblockable (RVA: 0x00DACBB4, Pure-Query Getter)
extern int skill_dispatch_unblockable_check(int player_index);
static fn8 orig_PlayerAttributes_get_Unblockable = NULL;
static int hooked_PlayerAttributes_get_Unblockable(void* self) {
    if (!self || !obj_ok(self)) return 0;
    typedef int (*fn_get_bool)(void*);
    int orig_val = orig_PlayerAttributes_get_Unblockable ? ((fn_get_bool)orig_PlayerAttributes_get_Unblockable)(self) : 0;
    if (orig_val) return 1;
    int ret_val = 0;
    PROTECT({
        int pidx = is_player0_attr(self) ? 0 : 1;
        if (skill_dispatch_unblockable_check(pidx)) {
            ret_val = 1;
        }
    });
    return ret_val;
}

// PlayerSpecialAttackState.OnEnter (RVA: 0x00E339D8) & OnExit (RVA: 0x00E33D60)
static fn8 orig_PlayerSpecialAttackState_OnEnter = NULL;
static void hooked_PlayerSpecialAttackState_OnEnter(void* self, void* initArgs, void* method) {
    if (orig_PlayerSpecialAttackState_OnEnter) {
        typedef void (*fn_sp_enter)(void*, void*, void*);
        ((fn_sp_enter)orig_PlayerSpecialAttackState_OnEnter)(self, initArgs, method);
    }
    int pidx = -1;
    int sp_level = 0;
    if (self && obj_ok(self)) {
        PROTECT({
            void* pc = fld_p(self, 0x18);
            sp_level = *(int32_t*)((char*)self + 0x34); // SpecialLevel (1=SP1, 2=SP2)
            if (pc && obj_ok(pc)) {
                pidx = *(int32_t*)((uintptr_t)pc + 0xF4);
            }
        });
    }
    if (pidx >= 0 && pidx < 2 && (sp_level == 1 || sp_level == 2)) {
        if (pidx == 0) {
            g_p0_current_special_index = sp_level;
        } else if (pidx == 1) {
            g_p1_current_special_index = sp_level;
        }
        flog("SP_STATE_ENTER: P%d sp_level=%d", pidx, sp_level);
        skill_dispatch_special_state(pidx, sp_level, 1);
    }
}

static fn8 orig_PlayerSpecialAttackState_OnExit = NULL;
static void hooked_PlayerSpecialAttackState_OnExit(void* self, void* method) {
    int pidx = -1;
    int sp_level = 0;
    if (self && obj_ok(self)) {
        PROTECT({
            void* pc = fld_p(self, 0x18);
            sp_level = *(int32_t*)((char*)self + 0x34);
            if (pc && obj_ok(pc)) {
                pidx = *(int32_t*)((uintptr_t)pc + 0xF4);
            }
        });
    }
    if (orig_PlayerSpecialAttackState_OnExit) {
        typedef void (*fn_sp_exit)(void*, void*);
        ((fn_sp_exit)orig_PlayerSpecialAttackState_OnExit)(self, method);
    }
    if (pidx >= 0 && pidx < 2 && (sp_level == 1 || sp_level == 2)) {
        if (pidx == 0 && g_p0_current_special_index == sp_level) {
            g_p0_current_special_index = 0;
        } else if (pidx == 1 && g_p1_current_special_index == sp_level) {
            g_p1_current_special_index = 0;
        }
        flush_waiting_attack_events_for_player(pidx, "sp_exit_flush");
        flog("SP_STATE_EXIT: P%d sp_level=%d", pidx, sp_level);
        skill_dispatch_special_state(pidx, sp_level, 0);
    }
}

// PlayerHitReactState.OnExit (RVA: 0x01180480)
static fn8 orig_PlayerHitReactState_OnExit = NULL;
static void hooked_PlayerHitReactState_OnExit(void* self, void* method) {
    int pidx = -1;
    if (self && obj_ok(self)) {
        PROTECT({
            void* pc = fld_p(self, 0x18);
            if (pc && obj_ok(pc)) {
                pidx = *(int32_t*)((uintptr_t)pc + 0xF4);
            }
        });
    }
    if (orig_PlayerHitReactState_OnExit) {
        typedef void (*fn_hr_exit)(void*, void*);
        ((fn_hr_exit)orig_PlayerHitReactState_OnExit)(self, method);
    }
    if (pidx >= 0 && pidx < 2) {
        flog("HITREACT_EXIT: P%d finished HitReact", pidx);
        skill_dispatch_hitreact_exit(pidx);
    }
}

// ==================== FightFlow / Error Diagnostics ====================
// EB.Animation.Matinee.PlayMecanimAnimationEvent.RestoreControllerAnimClipIfNeeded (0x013B165C)
// Guard against NullReferenceException during Matinee pre-initialization / battle loading
static fn8 orig_RestoreControllerAnimClipIfNeeded = NULL;
static void* hooked_RestoreControllerAnimClipIfNeeded(void* a0, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* res = NULL;
    int can_run = 0;
    PROTECT({
        if (a0 && obj_ok(a0)) {
            void* orig_clip = *(void**)((char*)a0 + 0x90); // _origControllerOverrideAnimClip
            void* new_clip  = *(void**)((char*)a0 + 0x98); // _newControllerOverrideAnimClip
            void* anim      = *(void**)((char*)a0 + 0x68); // _animator
            void* track     = *(void**)((char*)a0 + 0x18); // track
            if (orig_clip && obj_ok(orig_clip) &&
                new_clip && obj_ok(new_clip) &&
                anim && obj_ok(anim) &&
                track && obj_ok(track)) {
                void* container = *(void**)((char*)track + 0x80); // parentContainer
                if (container && obj_ok(container)) {
                    can_run = 1;
                }
            }
            if (!can_run) {
                flog("RestoreControllerAnimClipIfNeeded: safely skipping (orig=%p, new=%p, anim=%p, a0=%p)",
                     orig_clip, new_clip, anim, a0);
            }
        }
    });
    if (can_run && orig_RestoreControllerAnimClipIfNeeded) {
        PROTECT({
            res = orig_RestoreControllerAnimClipIfNeeded(a0, a1, a2, a3, a4, a5, a6, a7);
        });
    }
    return res;
}

// BattleArbiter.get_IsInitialized (0x00CF90A0) - guard against NullReferenceException during combat UI events
static fn8 orig_BattleArbiter_get_IsInitialized = NULL;
static bool hooked_BattleArbiter_get_IsInitialized(void* method) {
    bool res = false;
    PROTECT({
        if (orig_BattleArbiter_get_IsInitialized) {
            typedef bool (*fn_is_init)(void*);
            res = ((fn_is_init)orig_BattleArbiter_get_IsInitialized)(method);
        }
    });
    return res;
}

static fn8 orig_WindowManager_ShowError1 = NULL;
static void* hooked_WindowManager_ShowError1(void* self, void* desc, void* cb, void* method, void* a4, void* a5, void* a6, void* a7) {
    char s_desc[256] = "<null>";
    PROTECT(read_str_utf8(desc, s_desc, sizeof(s_desc)););
    uintptr_t caller = (uintptr_t)__builtin_return_address(0) - g_base;
    flog("SHOW_ERROR_1: desc='%s' caller=0x%lx", s_desc, caller);
    if (strstr(s_desc, "ID_SPARX_ERROR_UNKNOWN") != NULL && (g_p0_controller != NULL || g_active_hud_screen != NULL)) {
        flog("SHOW_ERROR_1: SUPPRESSED unknown error modal during combat");
        return NULL;
    }
    if (orig_WindowManager_ShowError1) return orig_WindowManager_ShowError1(self, desc, cb, method, a4, a5, a6, a7);
    return NULL;
}

static fn8 orig_WindowManager_ShowError2 = NULL;
static void* hooked_WindowManager_ShowError2(void* self, void* title, void* desc, void* cb, void* method, void* a5, void* a6, void* a7) {
    char s_title[128] = "<null>"; char s_desc[256] = "<null>";
    PROTECT(read_str_utf8(title, s_title, sizeof(s_title)););
    PROTECT(read_str_utf8(desc, s_desc, sizeof(s_desc)););
    uintptr_t caller = (uintptr_t)__builtin_return_address(0) - g_base;
    flog("SHOW_ERROR_2: title='%s' desc='%s' caller=0x%lx", s_title, s_desc, caller);
    if (strstr(s_desc, "ID_SPARX_ERROR_UNKNOWN") != NULL && (g_p0_controller != NULL || g_active_hud_screen != NULL)) {
        flog("SHOW_ERROR_2: SUPPRESSED unknown error modal during combat");
        return NULL;
    }
    if (orig_WindowManager_ShowError2) return orig_WindowManager_ShowError2(self, title, desc, cb, method, a5, a6, a7);
    return NULL;
}

static fn8 orig_WindowManager_ShowError3 = NULL;
static void* hooked_WindowManager_ShowError3(void* self, void* title, void* desc, void* buttons, void* cb, void* method, void* a6, void* a7) {
    char s_title[128] = "<null>"; char s_desc[256] = "<null>";
    PROTECT(read_str_utf8(title, s_title, sizeof(s_title)););
    PROTECT(read_str_utf8(desc, s_desc, sizeof(s_desc)););
    uintptr_t caller = (uintptr_t)__builtin_return_address(0) - g_base;
    flog("SHOW_ERROR_3: title='%s' desc='%s' caller=0x%lx", s_title, s_desc, caller);
    if (strstr(s_desc, "ID_SPARX_ERROR_UNKNOWN") != NULL && (g_p0_controller != NULL || g_active_hud_screen != NULL)) {
        flog("SHOW_ERROR_3: SUPPRESSED unknown error modal during combat");
        return NULL;
    }
    if (orig_WindowManager_ShowError3) return orig_WindowManager_ShowError3(self, title, desc, buttons, cb, method, a6, a7);
    return NULL;
}

static void* g_saved_fight_onComplete = NULL;

static void invoke_on_complete(void* onComplete) {
    if (!onComplete) return;
    typedef void (*fn_action_bool_invoke)(void* self, int val, void* method);
    fn_action_bool_invoke action_invoke = (fn_action_bool_invoke)(g_base + 0x15390D4);
    flog("INVOKING_ON_COMPLETE: calling EB.Action<bool>.Invoke(%p, true)", onComplete);
    action_invoke(onComplete, 1, NULL);
}

static fn8 orig_FightFlow_OnFightLoadComplete = NULL;
static void* hooked_FightFlow_OnFightLoadComplete(void* self, void* onComplete, void* method, void* a4, void* a5, void* a6, void* a7, void* a8) {
    g_saved_fight_onComplete = onComplete;
    flog("FIGHTFLOW_ON_FIGHT_LOAD_COMPLETE: self=%p onComplete=%p", self, onComplete);
    if (orig_FightFlow_OnFightLoadComplete) {
        return orig_FightFlow_OnFightLoadComplete(self, onComplete, method, a4, a5, a6, a7, a8);
    }
    return NULL;
}


static fn8 orig_FightFlow_OnError = NULL;
static void* hooked_FightFlow_OnError(void* self, void* err, void* source, void* method, void* a4, void* a5, void* a6, void* a7) {
    char s_err[256] = "<null>"; char s_source[128] = "<null>";
    PROTECT(read_str_utf8(err, s_err, sizeof(s_err)););
    PROTECT(read_str_utf8(source, s_source, sizeof(s_source)););
    uintptr_t caller = (uintptr_t)__builtin_return_address(0) - g_base;
    flog("FIGHTFLOW_ON_ERROR: err='%s' source='%s' caller=0x%lx", s_err, s_source, caller);
    if (!strcmp(s_source, "OnFightLoadComplete") || strstr(s_err, "alliance") || strstr(s_err, "Kicked")) {
        flog("FIGHTFLOW_ON_ERROR: SUPPRESSED '%s' from '%s' -> forcing onComplete(true)", s_err, s_source);
        if (g_saved_fight_onComplete) {
            void* cb = g_saved_fight_onComplete;
            g_saved_fight_onComplete = NULL;
            invoke_on_complete(cb);
        }
        return NULL;
    }
    if (orig_FightFlow_OnError) return orig_FightFlow_OnError(self, err, source, method, a4, a5, a6, a7);
    return NULL;
}

static fn8 orig_FightFlow_OnFightLoadComplete_b0 = NULL;
static void* hooked_FightFlow_OnFightLoadComplete_b0(void* self, void* err, void* expiry, void* method, void* a4, void* a5, void* a6, void* a7) {
    char s_err[256] = "<null>";
    PROTECT(read_str_utf8(err, s_err, sizeof(s_err)););
    uintptr_t caller = (uintptr_t)__builtin_return_address(0) - g_base;
    flog("ONFIGHTLOADCOMPLETE_B0: err='%s' expiry=%ld caller=0x%lx", s_err, (long)(intptr_t)expiry, caller);
    if (err != NULL) {
        flog("ONFIGHTLOADCOMPLETE_B0: SUPPRESSED err='%s' -> setting err=NULL", s_err);
        err = NULL;
    }
    if ((int32_t)(uintptr_t)expiry <= 0) {
        expiry = (void*)(uintptr_t)2147483647;
    }
    if (orig_FightFlow_OnFightLoadComplete_b0) {
        return orig_FightFlow_OnFightLoadComplete_b0(self, err, expiry, method, a4, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_ActiveQuest_ResetBattleTimeout_b0 = NULL;
static void* hooked_ActiveQuest_ResetBattleTimeout_b0(void* self, void* err, void* expiry, void* method, void* a4, void* a5, void* a6, void* a7) {
    char s_err[256] = "<null>";
    PROTECT(read_str_utf8(err, s_err, sizeof(s_err)););
    uintptr_t caller = (uintptr_t)__builtin_return_address(0) - g_base;
    flog("ACTIVEQUEST_RESETBATTLETIMEOUT_B0: err='%s' expiry=%ld caller=0x%lx", s_err, (long)(intptr_t)expiry, caller);
    if (err != NULL) {
        flog("ACTIVEQUEST_RESETBATTLETIMEOUT_B0: SUPPRESSED err='%s' -> setting err=NULL", s_err);
        err = NULL;
    }
    if ((int32_t)(uintptr_t)expiry <= 0) {
        expiry = (void*)(uintptr_t)2147483647;
    }
    if (orig_ActiveQuest_ResetBattleTimeout_b0) {
        return orig_ActiveQuest_ResetBattleTimeout_b0(self, err, expiry, method, a4, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_FightFlow_OnPVPRaidFightComplete_b0 = NULL;
static void* hooked_FightFlow_OnPVPRaidFightComplete_b0(void* self, void* err, void* res, void* method, void* a4, void* a5, void* a6, void* a7) {
    char s_err[256] = "<null>";
    PROTECT(read_str_utf8(err, s_err, sizeof(s_err)););
    flog("FIGHTFLOW_ONPVPRAIDFIGHTCOMPLETE_B0: err='%s' res=%p", s_err, res);
    if (err != NULL) {
        flog("FIGHTFLOW_ONPVPRAIDFIGHTCOMPLETE_B0: SUPPRESSED err='%s' -> setting err=NULL", s_err);
        err = NULL;
    }
    if (orig_FightFlow_OnPVPRaidFightComplete_b0) {
        return orig_FightFlow_OnPVPRaidFightComplete_b0(self, err, res, method, a4, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_FightFlow_OnMatchInit = NULL;
static void* hooked_FightFlow_OnMatchInit(void* self, void* err, void* result, void* method, void* a4, void* a5, void* a6, void* a7) {
    char s_err[256] = "<null>";
    PROTECT(read_str_utf8(err, s_err, sizeof(s_err)););
    uintptr_t caller = (uintptr_t)__builtin_return_address(0) - g_base;
    flog("FIGHTFLOW_ON_MATCH_INIT: err='%s' result=%p caller=0x%lx", s_err, result, caller);
    if (orig_FightFlow_OnMatchInit) return orig_FightFlow_OnMatchInit(self, err, result, method, a4, a5, a6, a7);
    return NULL;
}

static int s_raid_needs_team_select = 0;
static fn8 orig_PVPRaidFlow_OnError = NULL;
static void* hooked_PVPRaidFlow_OnError(void* self, void* err, void* source, void* method, void* a4, void* a5, void* a6, void* a7) {
    char s_err[256] = "<null>"; char s_source[128] = "<null>";
    PROTECT(read_str_utf8(err, s_err, sizeof(s_err)););
    PROTECT(read_str_utf8(source, s_source, sizeof(s_source)););
    uintptr_t caller = (uintptr_t)__builtin_return_address(0) - g_base;
    flog("PVPRAIDFLOW_ON_ERROR: err='%s' source='%s' caller=0x%lx", s_err, s_source, caller);
    s_raid_needs_team_select = 0;
    if (strstr(s_err, "alliance") || strstr(s_err, "Kicked")) {
        flog("PVPRAIDFLOW_ON_ERROR: SUPPRESSED '%s'", s_err);
        return NULL;
    }
    if (orig_PVPRaidFlow_OnError) return orig_PVPRaidFlow_OnError(self, err, source, method, a4, a5, a6, a7);
    return NULL;
}

static fn8 orig_ActiveQuest_ActivateMatch_cb = NULL;
static void* hooked_ActiveQuest_ActivateMatch_cb(void* self, void* err, void* result, void* method, void* a4, void* a5, void* a6, void* a7) {
    char s_err[256] = "<null>";
    PROTECT(read_str_utf8(err, s_err, sizeof(s_err)););
    flog("ACTIVEQUEST_ACTIVATEMATCH_CB: err='%s' result=%p", s_err, result);
    if (orig_ActiveQuest_ActivateMatch_cb) return orig_ActiveQuest_ActivateMatch_cb(self, err, result, method, a4, a5, a6, a7);
    return NULL;
}

static fn8 orig_PVPUtil_HandleError = NULL;
static void* hooked_PVPUtil_HandleError(void* errId, void* locErr, void* res, void* method, void* a4, void* a5, void* a6, void* a7) {
    char s_err[128] = "<null>"; char s_loc[128] = "<null>";
    PROTECT(read_str_utf8(errId, s_err, sizeof(s_err)););
    PROTECT(read_str_utf8(locErr, s_loc, sizeof(s_loc)););
    uintptr_t caller = (uintptr_t)__builtin_return_address(0) - g_base;
    flog("PVPUTIL_HANDLE_ERROR: errId='%s' locErr='%s' caller=0x%lx", s_err, s_loc, caller);
    if (orig_PVPUtil_HandleError) return orig_PVPUtil_HandleError(errId, locErr, res, method, a4, a5, a6, a7);
    return NULL;
}

static fn8 orig_PVPFlow_HandleError = NULL;
static void* hooked_PVPFlow_HandleError(void* self, void* errId, void* locErr, void* res, void* method, void* a5, void* a6, void* a7) {
    char s_err[128] = "<null>"; char s_loc[128] = "<null>";
    PROTECT(read_str_utf8(errId, s_err, sizeof(s_err)););
    PROTECT(read_str_utf8(locErr, s_loc, sizeof(s_loc)););
    uintptr_t caller = (uintptr_t)__builtin_return_address(0) - g_base;
    flog("PVPFLOW_HANDLE_ERROR: errId='%s' locErr='%s' caller=0x%lx", s_err, s_loc, caller);
    if (orig_PVPFlow_HandleError) return orig_PVPFlow_HandleError(self, errId, locErr, res, method, a5, a6, a7);
    return NULL;
}

static fn8 orig_PVPRaidResultsData_GetOpponentTopBot = NULL;
static void* g_saved_player_top_bot = NULL;
static void* g_saved_player_medals = NULL;

static void* hooked_PVPRaidResultsData_GetOpponentTopBot(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* res = NULL;
    if (orig_PVPRaidResultsData_GetOpponentTopBot) {
        res = orig_PVPRaidResultsData_GetOpponentTopBot(self, a1, a2, a3, a4, a5, a6, a7);
    }
    if (!res && self) {
        typedef void* (*fn_get_player_top_bot)(void*);
        fn_get_player_top_bot get_player_top = (fn_get_player_top_bot)(g_base + 0xB272F0);
        res = get_player_top(self);
        flog("GET_OPPONENT_TOP_BOT: opponent topBot is null -> fallback to player topBot %p", res);
    }
    if (res) g_saved_player_top_bot = res;
    return res;
}

static fn8 orig_PlayerRaidDisplay_Init = NULL;
static void* hooked_PlayerRaidDisplay_Init(void* self, void* profile, void* topBot, void* won, void* medals, void* teamRating, void* a6, void* a7) {
    flog("PLAYER_RAID_DISPLAY_INIT: self=%p profile=%p topBot=%p won=%ld medals=%p teamRating=%ld",
         self, profile, topBot, (long)won, medals, (long)teamRating);

    if (topBot) {
        g_saved_player_top_bot = topBot;
    } else if (g_saved_player_top_bot) {
        flog("PLAYER_RAID_DISPLAY_INIT: topBot is null -> fallback to saved %p", g_saved_player_top_bot);
        topBot = g_saved_player_top_bot;
    }

    if (medals) {
        g_saved_player_medals = medals;
    } else if (g_saved_player_medals) {
        flog("PLAYER_RAID_DISPLAY_INIT: medals is null -> fallback to saved %p", g_saved_player_medals);
        medals = g_saved_player_medals;
    }

    if (!topBot || !medals || !self) {
        flog("PLAYER_RAID_DISPLAY_INIT: still missing topBot (%p) or medals (%p), skipping to prevent crash", topBot, medals);
        return NULL;
    }

    if (orig_PlayerRaidDisplay_Init) {
        return orig_PlayerRaidDisplay_Init(self, profile, topBot, won, medals, teamRating, a6, a7);
    }
    return NULL;
}

static void* s_opponent_gameboard_user_info = NULL;

static fn8 orig_GameboardUserInfo_Init_Uid = NULL;
static void* hooked_GameboardUserInfo_Init_Uid(void* self, void* uid, void* mdlChange, void* layout, void* onComplete, void* a5, void* a6, void* a7) {
    int64_t uid_val = (uid && obj_ok(uid)) ? *(int64_t*)((char*)uid + 0x10) : 0;
    flog("GAMEBOARD_USER_INFO_INIT_UID: self=%p uid_val=%lld g_selected_raid_opponent=%d", self, (long long)uid_val, g_selected_raid_opponent);
    if (uid_val == 10001 || uid_val == 10003 || (uid_val != 1000000000001LL && uid_val > 0)) {
        s_opponent_gameboard_user_info = self;
    }
    if (orig_GameboardUserInfo_Init_Uid) {
        return orig_GameboardUserInfo_Init_Uid(self, uid, mdlChange, layout, onComplete, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_GameboardUserInfo_Init_Profile = NULL;
static void* hooked_GameboardUserInfo_Init_Profile(void* self, void* profile, void* mdlChange, void* onComplete, void* a4, void* a5, void* a6, void* a7) {
    flog("GAMEBOARD_USER_INFO_INIT_PROFILE: self=%p profile=%p g_selected_raid_opponent=%d", self, profile, g_selected_raid_opponent);
    void* res = NULL;
    if (orig_GameboardUserInfo_Init_Profile) {
        res = orig_GameboardUserInfo_Init_Profile(self, profile, mdlChange, onComplete, a4, a5, a6, a7);
    }
    PROTECT({
        if (self && obj_ok(self)) {
            void* name_label = *(void**)((char*)self + 0x20);
            void* tag_label = *(void**)((char*)self + 0x28);
            void (*lbl_set_text)(void*, void*, void*) = (void(*)(void*, void*, void*))(g_base + 0x1B60DE0);

            int is_opp = 0;
            if (self == s_opponent_gameboard_user_info) {
                is_opp = 1;
            }
            if (profile && obj_ok(profile)) {
                void* sparx = *(void**)((char*)profile + 0x10);
                if (sparx && obj_ok(sparx)) {
                    void* uid_obj = *(void**)((char*)sparx + 0x10);
                    if (uid_obj && obj_ok(uid_obj)) {
                        int64_t uid_val = *(int64_t*)((char*)uid_obj + 0x10);
                        if (uid_val == 10001 || uid_val == 10003) is_opp = 1;
                    }
                }
            }

            if (is_opp && lbl_set_text && g_strnew) {
                const char* target_name = NULL;
                const char* target_tag = NULL;
                if (g_selected_raid_opponent == 0) {
                    target_name = "龙欣";
                    target_tag = "塞伯坦之魂";
                } else if (g_selected_raid_opponent == 2) {
                    target_name = "十三元祖随机";
                    target_tag = "塞伯坦联盟";
                }
                if (target_name && name_label && obj_ok(name_label)) {
                    lbl_set_text(name_label, g_strnew(target_name), NULL);
                    flog("GAMEBOARD_USER_INFO_INIT_PROFILE: enforced opponent name='%s' on label %p", target_name, name_label);
                }
                if (target_tag && tag_label && obj_ok(tag_label)) {
                    lbl_set_text(tag_label, g_strnew(target_tag), NULL);
                    flog("GAMEBOARD_USER_INFO_INIT_PROFILE: enforced opponent tag='%s' on label %p", target_tag, tag_label);
                }
            }
        }
    });
    return res;
}

static fn8 orig_PVPRaidFlow_SelectOpponent = NULL;
static void* hooked_PVPRaidFlow_SelectOpponent(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    int index = (int)(intptr_t)a1;
    flog("PVPRAIDFLOW_SELECT_OPPONENT: self=%p index=%d", self, index);
    PROTECT({
        g_selected_raid_opponent = index;
        s_raid_needs_team_select = 1;
        s_opponent_gameboard_user_info = NULL;
        if (self && obj_ok(self)) {
            *(uint8_t*)((char*)self + 0xB8) = 0; // _bcgDataUpdated = false
            *(void**)((char*)self + 0x60) = NULL; // _teamData = NULL
        }
    });
    if (orig_PVPRaidFlow_SelectOpponent) {
        return orig_PVPRaidFlow_SelectOpponent(self, a1, a2, a3, a4, a5, a6, a7);
    }
    return NULL;
}

static fn8 orig_PVPRaidFlow_QuitRaid = NULL;
static void* hooked_PVPRaidFlow_QuitRaid(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PVPRAIDFLOW_QUIT_RAID: self=%p reqCheck=%ld", self, (long)a1);
    s_raid_needs_team_select = 0;
    s_opponent_gameboard_user_info = NULL;
    if (orig_PVPRaidFlow_QuitRaid) return orig_PVPRaidFlow_QuitRaid(self, a1, a2, a3, a4, a5, a6, a7);
    return NULL;
}

static fn8 orig_PVPRaidFlow_GameBoardReady = NULL;
static void* hooked_PVPRaidFlow_GameBoardReady(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PVPRAIDFLOW_GAMEBOARD_READY: self=%p", self);
    s_raid_needs_team_select = 0;
    void* res = NULL;
    if (orig_PVPRaidFlow_GameBoardReady) {
        res = orig_PVPRaidFlow_GameBoardReady(self, a1, a2, a3, a4, a5, a6, a7);
    }
    PROTECT({
        if (g_saved_raidstart_str && g_wm_instance) {
            flog("PVPRAIDFLOW_GAMEBOARD_READY: auto-dismissing leaked 'RaidStart'!");
            void* saved = g_saved_raidstart_str;
            g_saved_raidstart_str = NULL;
            H[17].orig(g_wm_instance, (void*)0, saved, NULL, NULL, NULL, NULL, NULL);
        }
    });
    return res;
}

static fn8 orig_PVPRaidFlow_LeaveFlow = NULL;
static void* hooked_PVPRaidFlow_LeaveFlow(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("PVPRAIDFLOW_LEAVE_FLOW: self=%p", self);
    s_raid_needs_team_select = 0;
    s_opponent_gameboard_user_info = NULL;
    PROTECT({
        if (g_saved_raidstart_str && g_wm_instance) {
            flog("PVPRAIDFLOW_LEAVE_FLOW: auto-dismissing leaked 'RaidStart'!");
            void* saved = g_saved_raidstart_str;
            g_saved_raidstart_str = NULL;
            H[17].orig(g_wm_instance, (void*)0, saved, NULL, NULL, NULL, NULL, NULL);
        }
    });
    if (orig_PVPRaidFlow_LeaveFlow) return orig_PVPRaidFlow_LeaveFlow(self, a1, a2, a3, a4, a5, a6, a7);
    return NULL;
}

static fn8 orig_PVPRaidFlow_CalculateFlowState = NULL;
static void* hooked_PVPRaidFlow_CalculateFlowState(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* res = NULL;
    if (orig_PVPRaidFlow_CalculateFlowState) {
        res = orig_PVPRaidFlow_CalculateFlowState(self, a1, a2, a3, a4, a5, a6, a7);
    }
    void* activeQuest = self ? *(void**)((char*)self + 0x58) : NULL;
    void* teamData = self ? *(void**)((char*)self + 0x60) : NULL;
    int selOpp = self ? *(int*)((char*)self + 0x68) : -1;
    uintptr_t caller = (uintptr_t)__builtin_return_address(0) - g_base;
    flog("PVPRAIDFLOW_CALC_STATE: self=%p -> state=%ld (activeQuest=%p, teamData=%p, selOpp=%d, caller=0x%lx, needs_ts=%d)",
         self, (long)res, activeQuest, teamData, selOpp, caller, s_raid_needs_team_select);

    if (s_raid_needs_team_select && activeQuest) {
        if (!teamData) {
            flog("PVPRAIDFLOW_CALC_STATE: overriding state %ld -> 3 (TeamSelect)", (long)res);
            return (void*)3;
        } else {
            s_raid_needs_team_select = 0;
            flog("PVPRAIDFLOW_CALC_STATE: teamData=%p selected, overriding state %ld -> 4 (AddTeamData)", teamData, (long)res);
            return (void*)4;
        }
    }

    return res;
}




static fn8 orig_HudScreenAwake = NULL;
static void* hooked_HudScreenAwake(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (self && obj_ok(self)) {
        g_active_hud_screen = self;
        s_hud_hidden = 0;
        s_last_portrait_tap_ms = 0;
        s_last_touch_frame_ms = 0;
        flog("HUD_SCREEN_AWAKE: captured g_active_hud_screen=%p", self);
    }
    if (orig_HudScreenAwake) return orig_HudScreenAwake(self, a1, a2, a3, a4, a5, a6, a7);
    return NULL;
}

static fn8 orig_HudScreenSetupWindow = NULL;
static void* hooked_HudScreenSetupWindow(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    if (self && obj_ok(self)) {
        g_active_hud_screen = self;
        s_hud_hidden = 0;
        s_last_portrait_tap_ms = 0;
        s_last_touch_frame_ms = 0;
        flog("HUD_SCREEN_SETUP_WINDOW: captured g_active_hud_screen=%p", self);
    }
    void* r = orig_HudScreenSetupWindow ? orig_HudScreenSetupWindow(self, a1, a2, a3, a4, a5, a6, a7) : NULL;
    if (self && obj_ok(self) && autotest_should_hide_hud()) {
        s_hud_hidden = 1;
        typedef void (*fn_set_visible)(void*, int);
        fn_set_visible set_vis = (fn_set_visible)(g_base + 0x00FEC11C);
        set_vis(self, 0);
        flog("HUD_SCREEN_SETUP_WINDOW: autotest hide_hud=1 -> hid HUD (%p)", self);
    }
    return r;
}

// -----------------------------------------------------------------------------
// HudBuffWidget.Refresh (RVA: 0x00C645E8) - 恐惧阴影等 Buff 图标角标层数显示映射
// 原生逻辑: Count > 1 时显示 text = Count.ToString()
// 映射逻辑: dirge_fear_shadow 在 2 层时显示 "1"，3 层时显示 "2"，1 层不显示数字
// -----------------------------------------------------------------------------
static fn8 orig_HudBuffWidget_Refresh = NULL;
static void* hooked_HudBuffWidget_Refresh(void* self, void* a1, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    void* r = NULL;
    if (orig_HudBuffWidget_Refresh) {
        r = orig_HudBuffWidget_Refresh(self, a1, a2, a3, a4, a5, a6, a7);
    }
    PROTECT({
        if (self && obj_ok(self)) {
            void* buffs_list = *(void**)((uintptr_t)self + 0x70);
            if (buffs_list && obj_ok(buffs_list)) {
                int32_t count = *(int32_t*)((uintptr_t)buffs_list + 0x18);
                if (count > 0 && count < 128) {
                    void* items = *(void**)((uintptr_t)buffs_list + 0x10);
                    if (items && obj_ok(items)) {
                        void* first_buff = *(void**)((uintptr_t)items + 0x20);
                        if (first_buff && obj_ok(first_buff)) {
                            void* id_str = *(void**)((uintptr_t)first_buff + 0x28);
                            void* app_str = *(void**)((uintptr_t)first_buff + 0x38);
                            char b_id[64] = {0};
                            char a_id[64] = {0};
                            if (id_str && obj_ok(id_str)) read_str(id_str, b_id, sizeof(b_id));
                            if (app_str && obj_ok(app_str)) read_str(app_str, a_id, sizeof(a_id));

                            if (strstr(b_id, "dirge_fear_shadow") != NULL || strstr(a_id, "dirge_fear_shadow") != NULL) {
                                void* count_label = *(void**)((uintptr_t)self + 0x48);
                                void* count_glow = *(void**)((uintptr_t)self + 0x50);
                                void (*set_is_rendering)(void*, int, void*) = (void(*)(void*, int, void*))(g_base + 0x199CA34);
                                void (*set_text)(void*, void*, void*) = (void(*)(void*, void*, void*))(g_base + 0x1B60DE0);

                                if (count == 1) {
                                    if (count_label && obj_ok(count_label) && set_is_rendering) {
                                        set_is_rendering(count_label, 0, NULL);
                                    }
                                    if (count_glow && obj_ok(count_glow) && set_is_rendering) {
                                        set_is_rendering(count_glow, 0, NULL);
                                    }
                                } else if (count == 2) {
                                    if (count_label && obj_ok(count_label)) {
                                        if (set_is_rendering) set_is_rendering(count_label, 1, NULL);
                                        if (set_text && g_strnew) set_text(count_label, g_strnew("1"), NULL);
                                    }
                                    if (count_glow && obj_ok(count_glow) && set_is_rendering) {
                                        set_is_rendering(count_glow, 1, NULL);
                                    }
                                } else if (count == 3) {
                                    if (count_label && obj_ok(count_label)) {
                                        if (set_is_rendering) set_is_rendering(count_label, 1, NULL);
                                        if (set_text && g_strnew) set_text(count_label, g_strnew("2"), NULL);
                                    }
                                    if (count_glow && obj_ok(count_glow) && set_is_rendering) {
                                        set_is_rendering(count_glow, 1, NULL);
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    });
    return r;
}

static fn8 orig_CharacterAudio_LoadGenAudio = NULL;
typedef bool (*fn_hashset_add)(void*, void*, void*);
static fn_hashset_add s_hashset_string_add = NULL;

static void* hooked_CharacterAudio_LoadGenAudio(void* bLoad, void* categories, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("[AUDIO_LOADGEN] LoadGenAudio bLoad=%ld categories=%p", (long)(uintptr_t)bLoad, categories);
    if (categories && obj_ok(categories)) {
        if (!s_hashset_string_add) {
            s_hashset_string_add = (fn_hashset_add)(g_base + 0x12AADF4);
        }
        if (s_hashset_string_add && g_strnew) {
            void* agile_str = g_strnew("Agile");
            void* swords_str = g_strnew("Swords");
            s_hashset_string_add(categories, agile_str, NULL);
            s_hashset_string_add(categories, swords_str, NULL);
            flog("[AUDIO_LOADGEN] Ensured 'Agile' & 'Swords' preloaded into charGenAudioCategories");
        }
    }
    if (orig_CharacterAudio_LoadGenAudio) return orig_CharacterAudio_LoadGenAudio(bLoad, categories, a2, a3, a4, a5, a6, a7);
    return NULL;
}

static fn8 orig_CharacterAudio_PlayRawAudioEvent = NULL;
static void* hooked_CharacterAudio_PlayRawAudioEvent(void* self, void* audioEventRaw, void* eAction, void* a3, void* a4, void* a5, void* a6, void* a7) {
    char ev_buf[128] = {0};
    if (audioEventRaw && obj_ok(audioEventRaw)) {
        read_str(audioEventRaw, ev_buf, sizeof(ev_buf));
    }
    flog("[AUDIO_PLAY] CharacterAudio=%p ev='%s' action=%ld", self, ev_buf, (long)(uintptr_t)eAction);
    if (orig_CharacterAudio_PlayRawAudioEvent) return orig_CharacterAudio_PlayRawAudioEvent(self, audioEventRaw, eAction, a3, a4, a5, a6, a7);
    return NULL;
}

static fn8 orig_CharacterAudio_TranslateEvent = NULL;
static void* hooked_CharacterAudio_TranslateEvent(void* self, void* audioEvent, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    char in_buf[128] = {0};
    if (audioEvent && obj_ok(audioEvent)) {
        read_str(audioEvent, in_buf, sizeof(in_buf));
    }
    void* ret = NULL;
    if (orig_CharacterAudio_TranslateEvent) {
        ret = orig_CharacterAudio_TranslateEvent(self, audioEvent, a2, a3, a4, a5, a6, a7);
    }
    if (ret && obj_ok(ret)) {
        uintptr_t p = (uintptr_t)ret;
        int32_t len = *(int32_t*)(p + 0x18);
        if (len > 0 && len <= 16) {
            void** items = (void**)(p + 0x20);
            char out_buf[512] = {0};
            int pos = 0;
            for (int i = 0; i < len; i++) {
                char s[64] = {0};
                if (items[i] && obj_ok(items[i])) read_str(items[i], s, sizeof(s));
                pos += snprintf(out_buf + pos, sizeof(out_buf) - pos, "%s'%s'", (i > 0 ? ", " : ""), s);
            }
            flog("[AUDIO_XLATE] in='%s' -> [%s]", in_buf, out_buf);
        } else {
            flog("[AUDIO_XLATE] in='%s' -> len=%d", in_buf, len);
        }
    } else {
        flog("[AUDIO_XLATE] in='%s' -> NULL", in_buf);
    }
    return ret;
}

// ============================================================================
// Auto-enter SplashScreenOverlay (auto-click "Play Now" / OnDismiss)
// ============================================================================
static fn8 orig_SplashScreenOverlay_SetupWindow = NULL;
static fn8 orig_SplashScreenOverlay_OnIntroTransitionComplete = NULL;
static fn8 orig_SplashScreenOverlay_OnDismiss = NULL;
static int s_splash_autoclicked = 0;

static void* hooked_SplashScreenOverlay_SetupWindow(void* self, void* method, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    s_splash_autoclicked = 0;
    flog("SPLASH_SETUP_WINDOW (0x00CC49BC): self=%p (reset s_splash_autoclicked)", self);
    if (orig_SplashScreenOverlay_SetupWindow) {
        return orig_SplashScreenOverlay_SetupWindow(self, method, a2, a3, a4, a5, a6, a7);
    }
    return NULL;
}

static void* hooked_SplashScreenOverlay_OnDismiss(void* self, void* go, void* method, void* a3, void* a4, void* a5, void* a6, void* a7) {
    s_splash_autoclicked = 1;
    flog("SPLASH_ON_DISMISS (0x00CC51A4): self=%p go=%p", self, go);
    if (orig_SplashScreenOverlay_OnDismiss) {
        return orig_SplashScreenOverlay_OnDismiss(self, go, method, a3, a4, a5, a6, a7);
    }
    return NULL;
}

static void* hooked_SplashScreenOverlay_OnIntroTransitionComplete(void* self, void* method, void* a2, void* a3, void* a4, void* a5, void* a6, void* a7) {
    flog("SPLASH_INTRO_COMPLETE (0x00CC4C84): self=%p", self);
    void* ret = NULL;
    if (orig_SplashScreenOverlay_OnIntroTransitionComplete) {
        ret = orig_SplashScreenOverlay_OnIntroTransitionComplete(self, method, a2, a3, a4, a5, a6, a7);
    }
    if (!s_splash_autoclicked) {
        s_splash_autoclicked = 1;
        flog("SPLASH: auto-triggering OnDismiss(self=%p)", self);
        if (orig_SplashScreenOverlay_OnDismiss) {
            orig_SplashScreenOverlay_OnDismiss(self, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
        }
    }
    return ret;
}

static void* installer(void* arg){
    for (int i = 0; i < 1200; i++) {           // up to 60s
        g_base = 0; dl_iterate_phdr(find_cb, NULL);
        if (g_base) break;
        usleep(50000);
    }
    if (!g_base) { LOG("libil2cpp.so NOT found"); return NULL; }
    LOG("libil2cpp.so base=%p", (void*)g_base);
    g_strnew = (strnew_t)dlsym(RTLD_DEFAULT, "il2cpp_string_new");
    if (!g_strnew) { void* h = dlopen("libil2cpp.so", RTLD_NOLOAD); if (h) g_strnew = (strnew_t)dlsym(h, "il2cpp_string_new"); }
    g_arraynew = (arraynew_t)dlsym(RTLD_DEFAULT, "il2cpp_array_new");
    if (!g_arraynew) { void* h = dlopen("libil2cpp.so", RTLD_NOLOAD); if (h) g_arraynew = (arraynew_t)dlsym(h, "il2cpp_array_new"); }
    g_objnew = (objnew_t)dlsym(RTLD_DEFAULT, "il2cpp_object_new");
    if (!g_objnew) { void* h = dlopen("libil2cpp.so", RTLD_NOLOAD); if (h) g_objnew = (objnew_t)dlsym(h, "il2cpp_object_new"); }
    g_resolve_icall = (resolve_icall_t)dlsym(RTLD_DEFAULT, "il2cpp_resolve_icall");
    if (!g_resolve_icall) { void* h = dlopen("libil2cpp.so", RTLD_NOLOAD); if (h) g_resolve_icall = (resolve_icall_t)dlsym(h, "il2cpp_resolve_icall"); }
    
    // Direct RVAs for robust input and screen geometry:
    s_get_mouse_pos = (fn_get_mouse_pos)(g_base + 0x21BC22C);
    s_get_screen_w = (fn_get_screen_dim)(g_base + 0x16AFBF8);
    s_get_screen_h = (fn_get_screen_dim)(g_base + 0x16AFC2C);
    LOG("[AUTOFIGHT] Direct RVAs resolved: mouse_pos=%p, screen_w=%p, screen_h=%p", s_get_mouse_pos, s_get_screen_w, s_get_screen_h);

    s_get_gameObject = (fn_get_gameObject)(g_base + 0x1B4BD28);
    s_SetActive = (fn_SetActive)(g_base + 0x1B50CA8);
    s_get_activeSelf = (fn_get_activeSelf)(g_base + 0x1B50CF8);
    s_get_activeInHierarchy = (fn_get_activeInHierarchy)(g_base + 0x1B50D38);
    s_get_transform = (fn_get_transform)(g_base + 0x1B4BCE8);
    s_GetParent = (fn_GetParent)(g_base + 0x16AA7D8);
    LOG("[PREFIGHT_FIX] Direct RVAs resolved: go=%p, act=%p, self=%p, hier=%p, trans=%p, parent=%p",
        s_get_gameObject, s_SetActive, s_get_activeSelf, s_get_activeInHierarchy, s_get_transform, s_GetParent);
    for (int i = 0; i < NH; i++) {
        if (!H[i].rva) continue;
        inline_hook((void*)(g_base + H[i].rva), handlers[i], &H[i].orig);
    }
    // FIXSYN (session 10): BCGBlueprintBase.get_SynergyBonuses (@0xC17198) throws
    // NullReferenceException when this._synergyBonuses (List<string> @0xE0) is null -- which it
    // ALWAYS is offline (the blueprint ctor never parses a synergy key). Adding a bot to the STORY
    // squad runs TeamData.RefreshSynergyBonusData -> b__56_0 -> get_SynergyBonuses on each hero's
    // blueprint and the throw surfaces as the "unknown error" dialog. The getter already allocates
    // a fresh empty result List<string> (x19) BEFORE the null-check and returns it at 0xC17340;
    // the null branch instead jumps to the throw at 0xC17370. Redirect that one `cbz x0` from the
    // throw to the normal empty-list return -> get_SynergyBonuses returns an empty list for a null
    // field instead of throwing. (Same spirit as the Tags empty-collection fix; done as a targeted
    // instruction poke rather than fabricating a List<string> whose RGCTX may be uninitialized.)
    poke32(0xC17278, 0xB4000640);   // cbz x0, 0xC17370 (throw) -> cbz x0, 0xC17340 (return empty)
    // FIXSIG: BCGHeroBase.get_IsSignatureUnlocked (@0xC1C4A0) throws NullReferenceException
    // when this._heroData (offset 0x50) is null. Redirect cbz x8 to return 0 (signature locked / white stars).
    poke32(0xC1C4D8, 0xB40000A8);   // cbz x8, 0xC1C4FC (throw) -> cbz x8, 0xC1C4EC (return 0)

    // UNLOCK_EVENT_BUTTON:
    // 1) LevelLock.get_Locked (@0xF0C820): force return 0 (unlocked).
    // The Event button on FightLandingScreen checks get_Locked; offline account level/CL
    // makes this return true, branching to ShowLevelLockAlert and skipping OnSpecialEventsClicked.
    poke32(0xF0C820, 0x2A1F03E0);   // mov w0, wzr (return false)
    poke32(0xF0C824, 0xD65F03C0);   // ret

    // 2) FightLandingPresentation.StartPendingTutorial (@0xEA8E30): force return 0 (no tutorial pending).
    // OnSpecialEventsClicked checks StartPendingTutorial("SpecialEventsTutorial"); offline the
    // uncompleted tutorial state returns true and ret-exits before ProcessQuestModeClick.
    poke32(0xEA8E30, 0x2A1F03E0);   // mov w0, wzr (return false)
    poke32(0xEA8E34, 0xD65F03C0);   // ret

    // FIXROSTER_DECO:
    // 1) HeroPortrait.RefreshFromData (@0xE8DF9C): nop mUserOwned==0 branch so rarity frame & child widgets update.
    poke32(0xE8E0FC, 0xD503201F);   // cbz w9, 0xE8E1E0 -> nop

    // 2) HeroPortrait.SetEnabledItems (@0xE8002C): suppress empty level progress bar (pass w1=0 to GameUtil.SetActive).
    poke32(0xE80238, 0x52800001);   // ldrb w1, [x19, #0xa9] -> mov w1, #0

    // 3) HeroesScreen.OnGridItemInitialized (@0xC5BC3C): pass mask 0x1B (HERO_NAME | HERO_RATING | HERO_RARITY | HERO_ICONS).
    poke32(0xC5C1C0, 0x52800361);   // csel w1, w9, w8, ne -> mov w1, #0x1b

    // 4) HeroesScreen.OnGridItemInitialized (@0xC5BC3C): force 5-star frame natively
    poke32(0xC5C250, 0x528000A1);   // mov w1, #5 (instead of mov w1, wzr)
    poke32(0xC5C258, 0x9408D540);   // bl 0xE91758 (ForceSetRarityFrame(hp, 5))

    // 5) HeroPortrait.RefreshFromData (@0x0E8DF9C): nop mUserOwned==0 check
    poke32(0xE8E0FC, 0xD503201F);   // HeroPortrait.RefreshFromData: nop mUserOwned==0

    // 6) HeroPortrait.SetEnabledItems (@0xE8002C): nop child widgets deactivation loop.
    poke32(0xE80220, 0xD503201F);   // bl 0xDE0D18 -> nop

    // 7) HeroesScreen.<OnGridItemInitialized>b__99_1: REMOVED.
    // 0xC5D888 is actually HexHeroRedeemerDisplay.OnHeroReady (gacha spinner card), which originally passes 8 (stars only).
    // Poking 0x1B forced bot name, rating, and class badge onto the spinner card, causing duplicate display with GachaBotOverlay.
    // poke32(0xC5D888, 0x52800361);   // mov w1, #8 -> mov w1, #0x1b

    // =========================================================================
    // FPS & GRAPHICS ENHANCEMENT (iOS High-Tier Graphics + Thermal Optimization)
    // =========================================================================
    int target_fps = tftf_get_target_fps();
    int gfx_presets_on = tftf_get_enable_graphics_presets();

    // 1) PerformanceManager..cctor (@0xDA5168): default targetFrameRate (30, 60, 120, 144) & vSyncCount 0 (was 2)
    if (target_fps == 30) {
        poke32(0xDA52E0, 0x528003C0);   // mov w0, #30 (0x1e)
    } else if (target_fps == 120) {
        poke32(0xDA52E0, 0x52800F00);   // mov w0, #120 (0x78)
    } else if (target_fps == 144) {
        poke32(0xDA52E0, 0x52801200);   // mov w0, #144 (0x90)
    } else {
        poke32(0xDA52E0, 0x52800780);   // mov w0, #60 (0x3c)
    }
    poke32(0xDA52F8, 0x2A1F03E0);   // mov w0, wzr (vSyncCount = 0)

    // 2) PerformanceManager.ApplyOnce (@0xDA65DC): branch to _30NoVSync (0xDA6750) or _60NoVSync (0xDA6724)
    if (target_fps == 30) {
        poke32(0xDA6700, 0x14000014);   // b 0xDA6750 (_30NoVSync)
    } else {
        poke32(0xDA6700, 0x14000009);   // b 0xDA6724 (_60NoVSync)
    }

    // 3) GPU Particles, MRT, RT & Scene Destruction (Hardware Capability Gates)
    poke_ret_i32(0xDA7E68, 1);      // CanDeviceRunGPUParticles
    poke_ret_i32(0xDA7DF0, 1);      // CanDeviceRunDestruction
    poke_ret_i32(0xDA7EE0, 1);      // CanDeviceRenderToMRT
    poke_ret_i32(0xDA7FA8, 1);      // CanDeviceRenderToRT
    poke_ret_i32(0xDA7FC0, 1);      // RemapCanRenderToRT
    poke_ret_i32(0xDA7A08, 1);      // RemapDestruction
    poke_ret_i32(0xDA7A14, 1);      // RemapGPUParticles

    if (!gfx_presets_on) {
        // Legacy 35e943da baseline: no HDR / RenderScale overrides, High FX, 4x MSAA, Every-frame shadows
        LOG("Applying legacy 35e943da baseline: target_fps=%d (custom graphics presets disabled)", target_fps);

        // 4) Particle, Trail & Flare Quality (Force High = 2)
        poke_ret_i32(0xDA7230, 2);  // RemapParticleQuality
        poke_ret_i32(0xDA74F0, 2);  // GetParticlePalQuality
        poke_ret_i32(0xDA7240, 2);  // RemapTrailQuality
        poke_ret_i32(0xDA7628, 2);  // GetTrailQuality
        poke_ret_i32(0xDA7254, 2);  // RemapLensFlareQuality

        // 5) Contact Shadows & Realtime Shadows (iOS High Quality)
        poke_ret_i32(0xDA7264, 1);  // RemapContactShadowQuality: High
        poke_ret_i32(0xDA79D0, 3);  // RemapShadowQuality: High
        poke_ret_i32(0xDA79DC, 2);  // RemapShadowCount: 2 casters
        poke_ret_i32(0xDA79F4, 1);  // RemapShadowUpdate: Every frame

        // 6) PostFX, Bloom & Tone Mapping (iOS High Quality)
        poke_ret_i32(0xDA7840, 1);  // RemapPostFXQuality: High
        poke32(0xDA8154, 0x14000004);
        poke32(0xDA8170, 0x52800049);
        poke32(0xDA8174, 0x14000003);

        // 7) Planar Reflections & MSAA Anti-Aliasing (iOS High Quality)
        poke_ret_i32(0xDA74DC, 1);  // RemapPlanarReflectionQuality: High
        poke_ret_i32(0xDA83A8, 4);  // GetMSAA: 4x MSAA
        poke_ret_i32(0xDA8414, 2);  // GetPlanarReflectionMSAA: 2x MSAA

        // 8) Anisotropic Texture Filtering (ForceEnable)
        poke_ret_i32(0xDA7298, 1);  // RemapAnisotropicFiltering
        poke32(0xDA6BA0, 0x52800040);

        // 9) PBR Material Maximum Shader LOD (Full 1500 LOD fidelity)
        poke32(0xDA6940, 0x14000003);

        // 10) Disable Low-End & Low-Memory Device Throttling
        poke_ret_i32(0xDA7BC0, 0);
        poke_ret_i32(0xDA7CA4, 0);

        // 11) Character Damage System
        poke32(0xDA6640, 0xD503201F);
        poke32(0xD19E2C, 0xD503201F);

        // 12) PerformanceManager.ApplyWhenSceneChanges: Force High (2)
        poke32(0xDA6978, 0x52800055);
        poke32(0xDA69F4, 0x52800055);
    } else {
        int gfx_scale = tftf_get_graphics_render_scale();
        int gfx_msaa = tftf_get_graphics_msaa();
        int gfx_shadows = tftf_get_graphics_shadows();
        int gfx_refl = tftf_get_graphics_reflections();
        int gfx_fx = tftf_get_graphics_effects();
        int gfx_postfx = tftf_get_graphics_postfx();
        int gfx_filter = tftf_get_graphics_filtering();

        // Default (0) uses thermal-balanced iOS-tier profile:
        // 85% render scale + PostFX AA (1x hardware MSAA) + High shadows (LastIsStatic) + High reflections/PostFX/Effects
        int eff_scale = (gfx_scale == 0) ? 85 : gfx_scale;
        int eff_msaa = (gfx_msaa == 0) ? 1 : gfx_msaa;
        int eff_shadows = (gfx_shadows == 0) ? 4 : gfx_shadows;
        int eff_refl = (gfx_refl == 0) ? 3 : gfx_refl;
        int eff_fx = (gfx_fx == 0) ? 3 : gfx_fx;
        int eff_postfx = (gfx_postfx == 0) ? 2 : gfx_postfx;
        int eff_filter = (gfx_filter == 0) ? 2 : gfx_filter;

        LOG("Applying target_fps=%d, gfx(scale=%d msaa=%d shd=%d refl=%d fx=%d postfx=%d filter=%d)",
            target_fps, eff_scale, eff_msaa, eff_shadows, eff_refl, eff_fx, eff_postfx, eff_filter);

        // 3.1) HDR Lighting & Precision (0=Stock, 1=16-bit Half HDR, 2=Float Full Precision HDR)
        int gfx_lighting = tftf_get_graphics_lighting();
        if (gfx_lighting >= 1) {
            poke_ret_i32(0xDA7CE4, 1);  // CanDeviceRun16BitLighting: true
            poke_ret_i32(0xDA7D6C, 1);  // CanDeviceRun10BitLighting: true
            poke_ret_i32(0xDA83E4, (gfx_lighting >= 2) ? 1 : 0); // GetLightingPrecision: 1=Float, 0=Half
        }

        // 3.5) Render Resolution Scaling (avoids full 1.5K/2K G-Buffer bandwidth burn when < 100%)
        if (eff_scale > 0 && eff_scale < 100) {
            poke_ret_i32(0xDA8244, 1);          // GetRenderResolution: eRENDER_RESOLUTION.Percentage (1)
            poke_ret_i32(0xDA838C, eff_scale);  // GetRenderResolutionPercentage: 50/75/85
        } else {
            poke_ret_i32(0xDA8244, 0);          // GetRenderResolution: eRENDER_RESOLUTION.Native (0)
            poke_ret_i32(0xDA838C, 100);
        }

        // 4) Particle, Trail & Flare Quality (1=Low->0, 2=Med->1, 3=High->2)
        int fx_val = (eff_fx == 1) ? 0 : (eff_fx == 2 ? 1 : 2);
        poke_ret_i32(0xDA7230, fx_val);     // RemapParticleQuality
        poke_ret_i32(0xDA74F0, fx_val);     // GetParticlePalQuality
        poke_ret_i32(0xDA7240, fx_val);     // RemapTrailQuality
        poke_ret_i32(0xDA7628, fx_val);     // GetTrailQuality
        poke_ret_i32(0xDA7254, fx_val);     // RemapLensFlareQuality

        // 5) Contact Shadows & Realtime Shadows (1=Off, 2=Low, 3=Med, 4=High; LastIsStatic=2 caches static env shadows)
        if (eff_shadows == 1) {
            poke_ret_i32(0xDA7264, 0);      // RemapContactShadowQuality: Off
            poke_ret_i32(0xDA79D0, 0);      // RemapShadowQuality: Off
            poke_ret_i32(0xDA79DC, 1);      // RemapShadowCount: 1
            poke_ret_i32(0xDA79F4, 1);      // RemapShadowUpdate: Static
        } else {
            int shd_q = (eff_shadows == 2) ? 1 : (eff_shadows == 3 ? 2 : 3);
            int shd_cnt = (eff_shadows >= 4) ? 2 : 1;
            poke_ret_i32(0xDA7264, 1);      // RemapContactShadowQuality: High
            poke_ret_i32(0xDA79D0, shd_q);  // RemapShadowQuality
            poke_ret_i32(0xDA79DC, shd_cnt);// RemapShadowCount
            poke_ret_i32(0xDA79F4, 2);      // RemapShadowUpdate: LastIsStatic (2) -> dynamic fighters + cached env
        }

        // 6) PostFX, Bloom & Tone Mapping (1=Off, 2=On)
        if (eff_postfx == 1) {
            poke_ret_i32(0xDA7840, 0);      // RemapPostFXQuality: Off
        } else {
            poke_ret_i32(0xDA7840, 1);      // RemapPostFXQuality: Base/On
            // In LoadPostFXConfig (@0xDA8048): bypass throttle disable (0xDA8154) and force PostFX Quality = 2 (0xDA8170-0xDA8174)
            poke32(0xDA8154, 0x14000004);   // b 0xDA8164 (bypass w9 = -1 disable branch)
            poke32(0xDA8170, 0x52800049);   // mov w9, #2 (force PostFX Quality = 2: Bloom + ToneMapping + ColorGrading + FXAA)
            poke32(0xDA8174, 0x14000003);   // b 0xDA8180
        }

        // 7) Planar Reflections & MSAA Anti-Aliasing
        // Note: In Deferred Rendering (5 G-Buffers), hardware MSAA multiplies bandwidth by Nx while PostFX already runs FXAA.
        int refl_val = (eff_refl == 1) ? -1 : (eff_refl == 2 ? 0 : 1);
        poke_ret_i32(0xDA74DC, refl_val);   // RemapPlanarReflectionQuality (-1=Off, 0=Low, 1=High)
        poke_ret_i32(0xDA83A8, eff_msaa);   // GetMSAA (1=Off, 2=2x, 4=4x, 8=8x)
        poke_ret_i32(0xDA8414, (eff_msaa >= 2) ? 2 : 1); // GetPlanarReflectionMSAA

        // 8) Anisotropic Texture Filtering (1=Off, 2=ForceEnable)
        if (eff_filter == 1) {
            poke_ret_i32(0xDA7298, 0);      // RemapAnisotropicFiltering: Disable
            poke32(0xDA6BA0, 0x2A1F03E0);   // mov w0, wzr
        } else {
            poke_ret_i32(0xDA7298, 1);      // RemapAnisotropicFiltering: Enable
            poke32(0xDA6BA0, 0x52800040);   // mov w0, #2 (AnisotropicFiltering.ForceEnable)
        }

        // 9) PBR Material Maximum Shader LOD (Full 1500 LOD fidelity)
        // In PerformanceManager.ApplyWhenSceneChanges: bypass low-LOD 100 branch
        poke32(0xDA6940, 0x14000003);   // cbz w9, #0xDA694C -> b 0xDA694C (always read full LOD @ [x8, #0x10])

        // 10) Disable Low-End & Low-Memory Device Throttling
        poke_ret_i32(0xDA7BC0, 0);      // IsLowMemoryDevice: false
        poke_ret_i32(0xDA7CA4, 0);      // IsSlowDevice: false

        // 11) Character Damage System (Battle damage textures, dents, scratches & smoke)
        poke32(0xDA6640, 0xD503201F);   // PerformanceManager.ApplyOnce: nop cbnz w9, 0xDA66C8 -> force CharacterDamageManager.Init
        poke32(0xD19E2C, 0xD503201F);   // CharacterDamageManager.Init (@0xD19E2C): nop tbz w0, #0, 0xD19EF8 -> force enable & allocate texture pool

        // 12) PerformanceManager.ApplyWhenSceneChanges (@0xDA68E4): Force scene-loaded particle/trail quality
        uint32_t mov_w21_fx = (fx_val == 0) ? 0x2A1F03F5u : (0x52800015u | ((uint32_t)fx_val << 5));
        poke32(0xDA6978, mov_w21_fx);   // force EBParticlePal.quality
        poke32(0xDA69F4, mov_w21_fx);   // force TrailQuality
    }

    // 13) Global hooks on Application.set_targetFrameRate (@0x1B46108), QualitySettings.set_vSyncCount (@0x16A71C0),
    // and Time.set_fixedDeltaTime (@0x16B6D0C) for high-framerate physics decoupling
    inline_hook((void*)(g_base + 0x1B46108), (void*)hooked_set_targetFrameRate, &orig_set_targetFrameRate);
    inline_hook((void*)(g_base + 0x16A71C0), (void*)hooked_set_vSyncCount, &orig_set_vSyncCount);
    inline_hook((void*)(g_base + 0x16B6D0C), (void*)hooked_set_fixedDeltaTime, (fn8*)&orig_set_fixedDeltaTime);

    // 14) AutoFight (WatchFight) Global Unlock:
    // Enables the native in-combat and pre-fight AutoFight button and AI takeover
    // AutoFightManager checks:
    poke32(0xC9CF80, 0x52800020);   // AutoFightManager.get_UnlockLevel (@0xC9CF80): mov w0, #1
    poke32(0xC9CF84, 0xD65F03C0);   // ret
    poke32(0xC9C5E4, 0x52800020);   // AutoFightManager.HasLevelRequirement (@0xC9C5E4): mov w0, #1
    poke32(0xC9C5E8, 0xD65F03C0);   // ret
    poke32(0xC9BDF0, 0x52800020);   // AutoFightManager.AutoFightIsEnabled (@0xC9BDF0): mov w0, #1
    poke32(0xC9BDF4, 0xD65F03C0);   // ret
    poke32(0xC9D2F4, 0x52800020);   // AutoFightManager.AutoFightIsEnabledForActiveQuest() (@0xC9D2F4): mov w0, #1
    poke32(0xC9D2F8, 0xD65F03C0);   // ret
    poke32(0xC9D3F0, 0x52800020);   // AutoFightManager.AutoFightIsEnabledForActiveQuest(Quest) (@0xC9D3F0): mov w0, #1
    poke32(0xC9D3F4, 0xD65F03C0);   // ret
    poke32(0xC9D534, 0x52800020);   // AutoFightManager.AutoFightIsEnabledForModes (@0xC9D534): mov w0, #1
    poke32(0xC9D538, 0xD65F03C0);   // ret
    poke32(0xC9BE48, 0x52800020);   // AutoFightManager.EnabledModesContain (@0xC9BE48): mov w0, #1
    poke32(0xC9BE4C, 0xD65F03C0);   // ret

    // AIProfilesManager / AIWatchFight checks:
    poke32(0xDB4128, 0x52800020);   // AIWatchFight.IsWatchFightEnabled (@0xDB4128): mov w0, #1
    poke32(0xDB412C, 0xD65F03C0);   // ret
    poke32(0xDB4118, 0x52800020);   // AIProfilesManager.IsWatchFightEnabled (@0xDB4118): mov w0, #1
    poke32(0xDB411C, 0xD65F03C0);   // ret
    poke32(0xDB4190, 0x52800020);   // AIProfilesManager.IsWatchFightEnabledForModes (@0xDB4190): mov w0, #1
    poke32(0xDB4194, 0xD65F03C0);   // ret
    poke32(0xDB4268, 0x52800020);   // AIProfilesManager.WatchFightModesContain (@0xDB4268): mov w0, #1
    poke32(0xDB426C, 0xD65F03C0);   // ret

    // Force AutoFightButton.Init (@0xC9BEA8): bypass level/quest/tutorial checks and force _enabled = 1
    poke32(0xC9BEF0, 0x52800028);   // mov w8, #1
    poke32(0xC9BEF4, 0x14000013);   // b 0xC9BF40 (sets this._enabled = 1, activates full alpha & registers delegates)

    // Suppress BusyBlockerManager.AddBlocker in BaseEditBuildingPopupPresentation:
    // Prevents full-screen blocker from permanently freezing touch input after relic swap/remove
    poke32(0x121F5D8, 0xD503201F); // NOP bl AddBlocker in OnBuildingSelected
    poke32(0x121FC8C, 0xD503201F); // NOP bl AddBlocker in OnRemovePressed

    // Diagnostic hooks for AutoFight actions:
    inline_hook((void*)(g_base + 0x00FEFC24), (void*)hooked_HudScreenAwake, &orig_HudScreenAwake);
    inline_hook((void*)(g_base + 0x00FEDEC4), (void*)hooked_HudScreenSetupWindow, &orig_HudScreenSetupWindow);
    inline_hook((void*)(g_base + 0x00C645E8), (void*)hooked_HudBuffWidget_Refresh, &orig_HudBuffWidget_Refresh);
    inline_hook((void*)(g_base + 0x00C9C540), (void*)hooked_ToggleAutoFight, &orig_ToggleAutoFight);
    inline_hook((void*)(g_base + 0x01179630), (void*)hooked_PlayerController_ApplyDamage, &orig_PlayerController_ApplyDamage);
    inline_hook((void*)(g_base + 0x00DAD08C), (void*)hooked_PlayerAttributes_ApplyDamage, &orig_PlayerAttributes_ApplyDamage);

    // PVP hooks:
    inline_hook((void*)(g_base + 0x11FA254), (void*)hooked_QuitArena, &orig_QuitArena);
    inline_hook((void*)(g_base + 0xD90670), (void*)hooked_get_Arena, &orig_get_Arena);
    inline_hook((void*)(g_base + 0x11F9B6C), (void*)hooked_SelectArena, &orig_SelectArena);
    inline_hook((void*)(g_base + 0x11FCD30), (void*)hooked_GetPVPArenaCost, &orig_GetPVPArenaCost);
    inline_hook((void*)(g_base + 0x00F19D60), (void*)hooked_PVPPlayerContestantItem_Init, &orig_PVPPlayerContestantItem_Init);
    inline_hook((void*)(g_base + 0x1204900), (void*)hooked_PVPPlaceHeroWidget_Init, &orig_PVPPlaceHeroWidget_Init);

    // Prefight screen GameObject activation & lifecycle hooks:
    inline_hook((void*)(g_base + 0x00E419A8), (void*)hooked_PrefightScreenPresentation_Init, &orig_PrefightScreenPresentation_Init);
    inline_hook((void*)(g_base + 0x00E40F90), (void*)hooked_PrefightScreenPresentation_Setup, &orig_PrefightScreenPresentation_Setup);
    inline_hook((void*)(g_base + 0x00E3915C), (void*)hooked_PreFightScreen_WindowEnter, &orig_PreFightScreen_WindowEnter);
    inline_hook((void*)(g_base + 0x00E395BC), (void*)hooked_PreFightScreen_WindowExit, &orig_PreFightScreen_WindowExit);
    inline_hook((void*)(g_base + 0x00E395E4), (void*)hooked_PreFightScreen_ReleaseResources, &orig_PreFightScreen_ReleaseResources);
    inline_hook((void*)(g_base + 0x00E3E778), (void*)hooked_PrefightScreenData_IsAboutToExpire, &orig_PrefightScreenData_IsAboutToExpire);
    inline_hook((void*)(g_base + 0x00E3E9F8), (void*)hooked_PrefightScreenData_QuitRaidFlow, &orig_PrefightScreenData_QuitRaidFlow);
    inline_hook((void*)(g_base + 0x00E3EB6C), (void*)hooked_PrefightScreenData_ForceClose, &orig_PrefightScreenData_ForceClose);
    inline_hook((void*)(g_base + 0x00E3E850), (void*)hooked_PrefightScreenData_RequestQuitOrCancel, &orig_PrefightScreenData_RequestQuitOrCancel);
    inline_hook((void*)(g_base + 0x00E3E3AC), (void*)hooked_PrefightScreenData_CheckTeamDeathEarlyOut, &orig_PrefightScreenData_CheckTeamDeathEarlyOut);
    inline_hook((void*)(g_base + 0x00E39FEC), (void*)hooked_PreFightScreen_OnForceClose, &orig_PreFightScreen_OnForceClose);
    inline_hook((void*)(g_base + 0x00E3A0AC), (void*)hooked_PreFightScreen_OnError, &orig_PreFightScreen_OnError);
    inline_hook((void*)(g_base + 0x00E39078), (void*)hooked_PreFightScreen_WindowReady, &orig_PreFightScreen_WindowReady);
    inline_hook((void*)(g_base + 0x00E393C0), (void*)hooked_PreFightScreen_OnIntroTransitionComplete, &orig_PreFightScreen_OnIntroTransitionComplete);
    inline_hook((void*)(g_base + 0x00E42EB0), (void*)hooked_PrefightScreenPresentation_InitTowers, &orig_PrefightScreenPresentation_InitTowers);
    inline_hook((void*)(g_base + 0x00E43614), (void*)hooked_PrefightScreenPresentation_InitButtons, &orig_PrefightScreenPresentation_InitButtons);
    inline_hook((void*)(g_base + 0x00A50A20), (void*)hooked_Gameboard_SetupBoard, &orig_Gameboard_SetupBoard);
    inline_hook((void*)(g_base + 0x00E397BC), (void*)hooked_PreFightScreen_OnFight, &orig_PreFightScreen_OnFight);
    inline_hook((void*)(g_base + 0x00E3EBA8), (void*)hooked_PrefightScreenData_OnFight, (fn8*)&orig_PrefightScreenData_OnFight);

    // FightFlow & Error UI diagnostics:
    inline_hook((void*)(g_base + 0x158C4C4), (void*)hooked_WindowManager_ShowError1, &orig_WindowManager_ShowError1);
    inline_hook((void*)(g_base + 0x158C528), (void*)hooked_WindowManager_ShowError2, &orig_WindowManager_ShowError2);
    inline_hook((void*)(g_base + 0x158C600), (void*)hooked_WindowManager_ShowError3, &orig_WindowManager_ShowError3);
    inline_hook((void*)(g_base + 0x00B5CDB4), (void*)hooked_FightFlow_OnError, &orig_FightFlow_OnError);
    inline_hook((void*)(g_base + 0x00B5D4D0), (void*)hooked_FightFlow_OnFightLoadComplete, &orig_FightFlow_OnFightLoadComplete);
    inline_hook((void*)(g_base + 0x00AE76BC), (void*)hooked_FightFlow_OnFightLoadComplete_b0, &orig_FightFlow_OnFightLoadComplete_b0);
    inline_hook((void*)(g_base + 0x00C8112C), (void*)hooked_ActiveQuest_ResetBattleTimeout_b0, &orig_ActiveQuest_ResetBattleTimeout_b0);
    inline_hook((void*)(g_base + 0x00AE7F88), (void*)hooked_FightFlow_OnPVPRaidFightComplete_b0, &orig_FightFlow_OnPVPRaidFightComplete_b0);
    inline_hook((void*)(g_base + 0x00B5C620), (void*)hooked_FightFlow_OnMatchInit, &orig_FightFlow_OnMatchInit);
    inline_hook((void*)(g_base + 0x00F20FF4), (void*)hooked_PVPRaidFlow_OnError, &orig_PVPRaidFlow_OnError);
    inline_hook((void*)(g_base + 0x00C80FB4), (void*)hooked_ActiveQuest_ActivateMatch_cb, &orig_ActiveQuest_ActivateMatch_cb);
    inline_hook((void*)(g_base + 0x00B35318), (void*)hooked_PVPUtil_HandleError, &orig_PVPUtil_HandleError);
    inline_hook((void*)(g_base + 0x011FCBCC), (void*)hooked_PVPFlow_HandleError, &orig_PVPFlow_HandleError);
    inline_hook((void*)(g_base + 0x00B272CC), (void*)hooked_PVPRaidResultsData_GetOpponentTopBot, &orig_PVPRaidResultsData_GetOpponentTopBot);
    inline_hook((void*)(g_base + 0x00E3112C), (void*)hooked_PlayerRaidDisplay_Init, &orig_PlayerRaidDisplay_Init);
    inline_hook((void*)(g_base + 0x00F20410), (void*)hooked_PVPRaidFlow_GameBoardReady, &orig_PVPRaidFlow_GameBoardReady);
    inline_hook((void*)(g_base + 0x00F1EB9C), (void*)hooked_PVPRaidFlow_LeaveFlow, &orig_PVPRaidFlow_LeaveFlow);
    inline_hook((void*)(g_base + 0x00F1F158), (void*)hooked_PVPRaidFlow_CalculateFlowState, &orig_PVPRaidFlow_CalculateFlowState);
    inline_hook((void*)(g_base + 0x00F1ED64), (void*)hooked_PVPRaidFlow_SelectOpponent, &orig_PVPRaidFlow_SelectOpponent);
    inline_hook((void*)(g_base + 0x00F1E8C4), (void*)hooked_PVPRaidFlow_QuitRaid, &orig_PVPRaidFlow_QuitRaid);
    inline_hook((void*)(g_base + 0x00B6CB44), (void*)hooked_GameboardUserInfo_Init_Uid, &orig_GameboardUserInfo_Init_Uid);
    inline_hook((void*)(g_base + 0x00B6CD1C), (void*)hooked_GameboardUserInfo_Init_Profile, &orig_GameboardUserInfo_Init_Profile);

    // CharacterAudio diagnostics & category preload:
    inline_hook((void*)(g_base + 0x00D16648), (void*)hooked_CharacterAudio_LoadGenAudio, &orig_CharacterAudio_LoadGenAudio);
    inline_hook((void*)(g_base + 0x00D1759C), (void*)hooked_CharacterAudio_PlayRawAudioEvent, &orig_CharacterAudio_PlayRawAudioEvent);
    inline_hook((void*)(g_base + 0x00D17678), (void*)hooked_CharacterAudio_TranslateEvent, &orig_CharacterAudio_TranslateEvent);
    // Fix Energon / Payouts store empty tab crash:
    inline_hook((void*)(g_base + 0x00D9FF50), (void*)hooked_PayoutsModel_GetDefaultTabId, &orig_PayoutsModel_GetDefaultTabId);
    // Fix Crystal / Gacha poster expansion freeze when store items empty:
    inline_hook((void*)(g_base + 0x010D24C4), (void*)hooked_TFormGachaPurchaseItem_SetupStoreItems, &orig_TFormGachaPurchaseItem_SetupStoreItems);
    // Hook PlayerBlockState.OnExit (0x01173B28) for symmetric block state exit dispatch:
    inline_hook((void*)(g_base + 0x01173B28), (void*)hooked_PlayerBlockState_OnExit, &orig_PlayerBlockState_OnExit);
    // Hook PlayerNewHeavyAttackState.OnExit (0x011828E0) for instant heavy attack unstoppable expiration:
    inline_hook((void*)(g_base + 0x011828E0), (void*)hooked_PlayerNewHeavyAttackState_OnExit, &orig_PlayerNewHeavyAttackState_OnExit);
    // Guard BattleArbiter.get_IsInitialized (0x00CF90A0) against NRE on UI touch
    inline_hook((void*)(g_base + 0x00CF90A0), (void*)hooked_BattleArbiter_get_IsInitialized, &orig_BattleArbiter_get_IsInitialized);
    // Hook Projectile.IgnoreCollisionDetection (0x00E9EA00) for Windblade Heavy Attack ranged penetration
    inline_hook((void*)(g_base + 0x00E9EA00), (void*)hooked_Projectile_IgnoreCollisionDetection, &orig_Projectile_IgnoreCollisionDetection);
    // Unified Attack-End / Miss State Machine & Special State Hooks (verified in dump.cs):
    inline_hook((void*)(g_base + 0x01178628), (void*)hooked_PlayerController_ResolveHitResult, &orig_PlayerController_ResolveHitResult);
    inline_hook((void*)(g_base + 0x01179FF4), (void*)hooked_PlayerController_ResolveAttackEvent, &orig_PlayerController_ResolveAttackEvent);
    inline_hook((void*)(g_base + 0x00E339D8), (void*)hooked_PlayerSpecialAttackState_OnEnter, &orig_PlayerSpecialAttackState_OnEnter);
    inline_hook((void*)(g_base + 0x00E33D60), (void*)hooked_PlayerSpecialAttackState_OnExit, &orig_PlayerSpecialAttackState_OnExit);
    inline_hook((void*)(g_base + 0x01180480), (void*)hooked_PlayerHitReactState_OnExit, &orig_PlayerHitReactState_OnExit);
    // Guard EB.Animation.Matinee.PlayMecanimAnimationEvent.RestoreControllerAnimClipIfNeeded (0x013B165C)
    inline_hook((void*)(g_base + 0x013B165C), (void*)hooked_RestoreControllerAnimClipIfNeeded, &orig_RestoreControllerAnimClipIfNeeded);
    // Hook PlayerController.PlayAnimatorState (0x11799C0), GameplayUtils.HasRangedHeavy (0xB6D404),
    // and MoveSequencer.EnterMove (0x100C438) for Blitzwing Triple-Changer heavy attack dynamic substitution:
    inline_hook((void*)(g_base + 0x011799C0), (void*)hooked_PC_PlayAnimatorState, (fn8*)&orig_PC_PlayAnimatorState);
    inline_hook((void*)(g_base + 0x00B6D404), (void*)hooked_HasRangedHeavy, (fn8*)&orig_HasRangedHeavy);
    inline_hook((void*)(g_base + 0x0100C438), (void*)hooked_EnterMove, (fn8*)&orig_EnterMove);
    // Hook PropsController.SetActive (0xEA0DB8), PlayAnimatorState (0xEA1734), & SetScale (0xEA1090) for Blitzwing dual-prop activation:
    inline_hook((void*)(g_base + 0x00EA0DB8), (void*)hooked_PropsController_SetActive, (fn8*)&orig_PropsController_SetActive);
    inline_hook((void*)(g_base + 0x00EA1734), (void*)hooked_PropsController_PlayAnimatorState, (fn8*)&orig_PropsController_PlayAnimatorState);
    inline_hook((void*)(g_base + 0x00EA1090), (void*)hooked_PropsController_SetScale, (fn8*)&orig_PropsController_SetScale);
    inline_hook((void*)(g_base + 0x00DACBB4), (void*)hooked_PlayerAttributes_get_Unblockable, (fn8*)&orig_PlayerAttributes_get_Unblockable);

    // Auto-enter on splash screen overlay (Play Now / OnDismiss):
    inline_hook((void*)(g_base + 0x00CC49BC), (void*)hooked_SplashScreenOverlay_SetupWindow, &orig_SplashScreenOverlay_SetupWindow);
    inline_hook((void*)(g_base + 0x00CC4C84), (void*)hooked_SplashScreenOverlay_OnIntroTransitionComplete, &orig_SplashScreenOverlay_OnIntroTransitionComplete);
    inline_hook((void*)(g_base + 0x00CC51A4), (void*)hooked_SplashScreenOverlay_OnDismiss, &orig_SplashScreenOverlay_OnDismiss);

    LOG("install done (%d hooks)", NH);
    skill_dispatcher_init(g_base);
    autotest_install_hooks(g_base, (autotest_inline_hook_fn)inline_hook, (autotest_strnew_fn)g_strnew, (autotest_objnew_fn)g_objnew);
    return NULL;
}

static void inapk_log(const char* fmt, ...){
    char line[2048]; va_list ap;
    va_start(ap, fmt); vsnprintf(line, sizeof line, fmt, ap); va_end(ap);
    LOG("%s", line);
}

static void* launcher_thread(void* arg) {
    (void)arg;
    LOG("[Launcher] Launcher thread started, waiting for g_base...");
    for (int i = 0; i < 600; i++) {
        if (g_base) break;
        usleep(50000);
    }
    if (!g_base) {
        LOG("[Launcher] g_base not found");
        return NULL;
    }
    LOG("[Launcher] g_base found: %p, waiting for il2cpp JavaVM pointer...", (void*)g_base);

    JavaVM* vm = NULL;
    for (int i = 0; i < 200; i++) {
        vm = *(JavaVM**)(g_base + 0x2E4A1F8);
        if (vm) break;
        usleep(50000);
    }
    if (!vm) {
        LOG("[Launcher] JavaVM pointer at %p is null after timeout", (void*)(g_base + 0x2E4A1F8));
        return NULL;
    }
    LOG("[Launcher] JavaVM obtained: %p", vm);

    JNIEnv* env = NULL;
    jint res = (*vm)->AttachCurrentThread(vm, &env, NULL);
    if (res != JNI_OK || !env) {
        LOG("[Launcher] AttachCurrentThread failed: %d", res);
        return NULL;
    }

    // 1. Get Application ClassLoader via ActivityThread.currentApplication()
    jclass atClass = (*env)->FindClass(env, "android/app/ActivityThread");
    if (!atClass) {
        LOG("[Launcher] ActivityThread class not found");
        (*vm)->DetachCurrentThread(vm);
        return NULL;
    }
    jmethodID curAppMethod = (*env)->GetStaticMethodID(env, atClass, "currentApplication", "()Landroid/app/Application;");
    if (!curAppMethod) {
        LOG("[Launcher] ActivityThread.currentApplication method not found");
        (*vm)->DetachCurrentThread(vm);
        return NULL;
    }

    jobject app = NULL;
    for (int retry = 0; retry < 50; retry++) {
        app = (*env)->CallStaticObjectMethod(env, atClass, curAppMethod);
        if (app) break;
        usleep(100000);
    }
    if (!app) {
        LOG("[Launcher] currentApplication is null after timeout");
        (*vm)->DetachCurrentThread(vm);
        return NULL;
    }
    LOG("[Launcher] Found Application: %p", app);

    jclass appClass = (*env)->GetObjectClass(env, app);
    jmethodID getClMethod = (*env)->GetMethodID(env, appClass, "getClassLoader", "()Ljava/lang/ClassLoader;");
    jobject classLoader = (*env)->CallObjectMethod(env, app, getClMethod);
    LOG("[Launcher] Found ClassLoader: %p", classLoader);

    jclass clClass = (*env)->FindClass(env, "java/lang/ClassLoader");
    jmethodID loadClassMethod = (*env)->GetMethodID(env, clClass, "loadClass", "(Ljava/lang/String;)Ljava/lang/Class;");

    // 2. Load UnityPlayer and wait for currentActivity
    jstring upName = (*env)->NewStringUTF(env, "com.unity3d.player.UnityPlayer");
    jclass upClass = (jclass)(*env)->CallObjectMethod(env, classLoader, loadClassMethod, upName);
    (*env)->DeleteLocalRef(env, upName);

    if (!upClass || (*env)->ExceptionCheck(env)) {
        (*env)->ExceptionClear(env);
        LOG("[Launcher] Failed to load com.unity3d.player.UnityPlayer via ClassLoader");
        (*vm)->DetachCurrentThread(vm);
        return NULL;
    }

    jfieldID actField = (*env)->GetStaticFieldID(env, upClass, "currentActivity", "Landroid/app/Activity;");
    if (!actField) {
        LOG("[Launcher] currentActivity field not found");
        (*vm)->DetachCurrentThread(vm);
        return NULL;
    }

    jobject act = NULL;
    for (int retry = 0; retry < 100; retry++) {
        act = (*env)->GetStaticObjectField(env, upClass, actField);
        if (act) break;
        usleep(100000);
    }
    if (!act) {
        LOG("[Launcher] UnityPlayer.currentActivity is null after timeout");
        (*vm)->DetachCurrentThread(vm);
        return NULL;
    }
    LOG("[Launcher] Found UnityPlayer.currentActivity: %p", act);

    // 3. Load com.kabam.bigrobot.LauncherDialog
    jstring ldName = (*env)->NewStringUTF(env, "com.kabam.bigrobot.LauncherDialog");
    jclass launcherClass = (jclass)(*env)->CallObjectMethod(env, classLoader, loadClassMethod, ldName);
    (*env)->DeleteLocalRef(env, ldName);

    if (!launcherClass || (*env)->ExceptionCheck(env)) {
        (*env)->ExceptionDescribe(env);
        (*env)->ExceptionClear(env);
        LOG("[Launcher] Failed to load com.kabam.bigrobot.LauncherDialog");
        (*vm)->DetachCurrentThread(vm);
        return NULL;
    }
    LOG("[Launcher] Loaded LauncherDialog class: %p", launcherClass);

#ifndef TFTF_AUTOTEST
    jmethodID showMethod = (*env)->GetStaticMethodID(env, launcherClass, "show", "(Landroid/app/Activity;)V");
    if (showMethod) {
        (*env)->CallStaticVoidMethod(env, launcherClass, showMethod, act);
        LOG("[Launcher] Called LauncherDialog.show successfully!");
    } else {
        LOG("[Launcher] LauncherDialog.show method not found");
    }
#else
    (void)launcherClass;
    LOG("[AUTOTEST] Skipped LauncherDialog.show");
#endif

    // Cache JavaVM and CustomMusicPlayer JNI references
    s_jvm = vm;
    jstring cmpName = (*env)->NewStringUTF(env, "com.kabam.bigrobot.CustomMusicPlayer");
    jclass cmpClass = (jclass)(*env)->CallObjectMethod(env, classLoader, loadClassMethod, cmpName);
    (*env)->DeleteLocalRef(env, cmpName);
    if (cmpClass && !(*env)->ExceptionCheck(env)) {
        s_music_class = (jclass)(*env)->NewGlobalRef(env, cmpClass);
        s_play_cat_mid = (*env)->GetStaticMethodID(env, cmpClass, "playCategory", "(Ljava/lang/String;)V");
        s_set_vol_mid = (*env)->GetStaticMethodID(env, cmpClass, "setVolume", "(F)V");
        s_pause_mid = (*env)->GetStaticMethodID(env, cmpClass, "pauseMusic", "(Z)V");
        s_stop_mid = (*env)->GetStaticMethodID(env, cmpClass, "stopMusic", "()V");
        s_fadeout_mid = (*env)->GetStaticMethodID(env, cmpClass, "fadeOut", "(I)V");
        s_reset_quest_mid = (*env)->GetStaticMethodID(env, cmpClass, "resetQuestTrack", "()V");
        s_complete_quest_mid = (*env)->GetStaticMethodID(env, cmpClass, "onQuestComplete", "()V");
        jmethodID init_mid = (*env)->GetStaticMethodID(env, cmpClass, "init", "(Landroid/app/Activity;)V");
        if (init_mid && act) {
            (*env)->CallStaticVoidMethod(env, cmpClass, init_mid, act);
            LOG("[Jukebox] CustomMusicPlayer.init(act) called successfully!");
        }
        LOG("[Jukebox] Successfully initialized CustomMusicPlayer JNI references!");
        if (s_pending_category[0] != '\0') {
            LOG("[Jukebox] Playing pending queued category: %s", s_pending_category);
            char pending[64];
            strncpy(pending, s_pending_category, sizeof(pending));
            s_pending_category[0] = '\0';
            native_play_music_category(pending);
        }
    } else {
        if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
        LOG("[Jukebox] Could not find CustomMusicPlayer class");
    }

    usleep(500000);
    (*vm)->DetachCurrentThread(vm);
    return NULL;
}

__attribute__((constructor))
static void init(void){
    struct sigaction sa; memset(&sa, 0, sizeof sa);
    sa.sa_sigaction = seg_handler; sa.sa_flags = SA_SIGINFO | SA_ONSTACK;
    sigemptyset(&sa.sa_mask);
    sigaction(SIGSEGV, &sa, &g_oldsegv);
    sigaction(SIGBUS,  &sa, &g_oldbus);
    LOG("TFTFHOOK loaded (segv-guarded)");
    tftf_server_set_logger(inapk_log);
    int inapk_rc = tftf_server_start_from_apk();
    LOG("in-apk server start: %d", inapk_rc);
    pthread_t th; pthread_create(&th, NULL, installer, NULL);
    pthread_t lth; pthread_create(&lth, NULL, launcher_thread, NULL);
}
