"""Complete Mooer GE200 (Firmware V2.0.3) hardware catalog with real-world prototypes and parameter specs."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass(frozen=True)
class ParamSpec:
    key: str
    label: str
    min_val: int = 0
    max_val: int = 100
    default: int = 50
    unit: str = ""
    byte_index: int = 0  # 0..5 inside the 6 parameter bytes of the 8-byte block, or special (>=10)
    options: tuple[str, ...] = ()
    display_offset: int = 0  # e.g., -12 for EQ bands stored as 0..24


@dataclass(frozen=True)
class GearModel:
    id: int
    code: str
    prototype: str
    character: str
    tags: tuple[str, ...] = ()
    params: tuple[ParamSpec, ...] = ()


@dataclass(frozen=True)
class BlockDef:
    id: int  # 1..9 in .mo chain order
    key: str  # internal key
    label: str  # display label
    exp_module_id: int  # 0..8 in EXP assignment byte
    color: str  # studio UI accent color
    payload_offset: int  # offset relative to 0x0200
    default_params: tuple[ParamSpec, ...] = ()


BLOCK_DEFS: tuple[BlockDef, ...] = (
    BlockDef(1, "fx", "FX / COMP", 0, "#eab308", 0x1C),
    BlockDef(2, "ds", "DS / OD", 1, "#ef4444", 0x24),
    BlockDef(3, "amp", "AMP", 2, "#f97316", 0x2C),
    BlockDef(4, "cab", "CAB / IR", 3, "#a855f7", 0x34),
    BlockDef(5, "ns", "NS GATE", 4, "#64748b", 0x3C),
    BlockDef(6, "eq", "EQ", 5, "#3b82f6", 0x44),
    BlockDef(7, "mod", "MOD", 6, "#fb923c", 0x4C),
    BlockDef(8, "delay", "DELAY", 7, "#10b981", 0x54),
    BlockDef(9, "reverb", "REVERB", 8, "#06b6d4", 0x5C),
)

BLOCK_BY_KEY: dict[str, BlockDef] = {b.key: b for b in BLOCK_DEFS}
BLOCK_BY_ID: dict[int, BlockDef] = {b.id: b for b in BLOCK_DEFS}

# Common parameter templates
_WAH_PARAMS = (
    ParamSpec("p1", "Q", 0, 100, 50, "", 0),
    ParamSpec("p2", "POSITION", 0, 100, 50, "", 1),
    ParamSpec("p3", "PEAK", 0, 100, 50, "", 2),
    ParamSpec("p4", "LEVEL", 0, 100, 50, "", 3),
)

_AUTOWAH_PARAMS = (
    ParamSpec("p1", "RATE", 0, 100, 50, "", 0),
    ParamSpec("p2", "RANGE", 0, 100, 50, "", 1),
    ParamSpec("p3", "Q", 0, 100, 50, "", 2),
    ParamSpec("p4", "LEVEL", 0, 100, 50, "", 3),
)

_TOUCHWAH_PARAMS = (
    ParamSpec("p1", "SENS", 0, 100, 50, "", 0),
    ParamSpec("p2", "RANGE", 0, 100, 50, "", 1),
    ParamSpec("p3", "Q", 0, 100, 50, "", 2),
    ParamSpec("p4", "LEVEL", 0, 100, 50, "", 3),
)

_COMP_PARAMS = (
    ParamSpec("p1", "ATTACK", 0, 100, 50, "", 0),
    ParamSpec("p2", "THRES", 0, 100, 50, "", 1),
    ParamSpec("p3", "RATIO", 0, 100, 50, "", 2),
    ParamSpec("p4", "LEVEL", 0, 100, 50, "", 3),
)

_DS_PARAMS = (
    ParamSpec("p1", "VOLUME", 0, 100, 50, "", 0),
    ParamSpec("p2", "TONE", 0, 100, 50, "", 1),
    ParamSpec("p3", "GAIN", 0, 100, 50, "", 2),
)

_AMP_PARAMS = (
    ParamSpec("p1", "GAIN", 0, 100, 50, "", 0),
    ParamSpec("p2", "BASS", 0, 100, 50, "", 1),
    ParamSpec("p3", "MID", 0, 100, 50, "", 2),
    ParamSpec("p4", "TREBLE", 0, 100, 50, "", 3),
    ParamSpec("p5", "PRES", 0, 100, 50, "", 4),
    ParamSpec("p6", "MST", 0, 100, 50, "", 5),
)

CAB_MICS: tuple[str, ...] = (
    "SM57",
    "U47",
    "U87",
    "NT1",
    "MD421",
    "MD441",
    "MXL2001",
    "MXL2003",
    "C3000",
    "C4000B",
)

CAB_TUBES: tuple[str, ...] = (
    "OFF",
    "EL34",
    "EL84",
    "6L6",
    "6V6",
)

_CAB_PARAMS = (
    ParamSpec("p1", "MIC", 0, 9, 0, "", 0, options=CAB_MICS),
    ParamSpec("p2", "CENTER", 0, 100, 20, "", 1),
    ParamSpec("p3", "DISTANCE", 0, 100, 35, "", 2),
    ParamSpec("p4", "TUBE", 0, 4, 0, "", 3, options=CAB_TUBES),
)

_USER_IR_PARAMS = (
    ParamSpec("p4", "TUBE", 0, 4, 0, "", 3, options=CAB_TUBES),
)

_NS_PARAMS = (
    ParamSpec("p1", "ATTACK", 0, 100, 20, "", 0),
    ParamSpec("p2", "RELEASE", 0, 100, 20, "", 1),
    ParamSpec("p3", "THRES", 0, 100, 20, "", 2),
)

_EQ_MOOER_G_PARAMS = (
    ParamSpec("p1", "100Hz", 0, 24, 12, "dB", 0, display_offset=-12),
    ParamSpec("p2", "250Hz", 0, 24, 12, "dB", 1, display_offset=-12),
    ParamSpec("p3", "630Hz", 0, 24, 12, "dB", 2, display_offset=-12),
    ParamSpec("p4", "1.6kHz", 0, 24, 12, "dB", 3, display_offset=-12),
    ParamSpec("p5", "4kHz", 0, 24, 12, "dB", 4, display_offset=-12),
)

_EQ_MOOER_HM_PARAMS = (
    ParamSpec("p1", "80Hz", 0, 24, 12, "dB", 0, display_offset=-12),
    ParamSpec("p2", "240Hz", 0, 24, 12, "dB", 1, display_offset=-12),
    ParamSpec("p3", "750Hz", 0, 24, 12, "dB", 2, display_offset=-12),
    ParamSpec("p4", "2.2kHz", 0, 24, 12, "dB", 3, display_offset=-12),
    ParamSpec("p5", "6.6kHz", 0, 24, 12, "dB", 4, display_offset=-12),
)

_EQ_MOOER_G6_PARAMS = (
    ParamSpec("p1", "100Hz", 0, 24, 12, "dB", 0, display_offset=-12),
    ParamSpec("p2", "200Hz", 0, 24, 12, "dB", 1, display_offset=-12),
    ParamSpec("p3", "400Hz", 0, 24, 12, "dB", 2, display_offset=-12),
    ParamSpec("p4", "800Hz", 0, 24, 12, "dB", 3, display_offset=-12),
    ParamSpec("p5", "1.6kHz", 0, 24, 12, "dB", 4, display_offset=-12),
    ParamSpec("p6", "3.2kHz", 0, 24, 12, "dB", 5, display_offset=-12),
)

_EQ_CUSTOM_PARAMS = (
    ParamSpec("p1", "LOW GAIN", 0, 24, 12, "dB", 0, display_offset=-12),
    ParamSpec("p2", "MID GAIN", 0, 24, 12, "dB", 1, display_offset=-12),
    ParamSpec("p3", "HIGH GAIN", 0, 24, 12, "dB", 2, display_offset=-12),
    ParamSpec("eq_freq_1", "LOW FREQ", 60, 18000, 100, "Hz", 10),
    ParamSpec("eq_freq_2", "MID FREQ", 60, 18000, 600, "Hz", 11),
    ParamSpec("eq_freq_3", "HIGH FREQ", 60, 18000, 1250, "Hz", 12),
)

_MOD_RATE_LVL_DEPTH = (
    ParamSpec("p1", "RATE", 0, 100, 50, "", 0),
    ParamSpec("p2", "LEVEL", 0, 100, 50, "", 1),
    ParamSpec("p3", "DEPTH", 0, 100, 50, "", 2),
)

_MOD_FLANGER_PARAMS = (
    ParamSpec("p1", "RATE", 0, 100, 50, "", 0),
    ParamSpec("p2", "MIX", 0, 100, 50, "", 1),
    ParamSpec("p3", "FEEDBACK", 0, 100, 50, "", 2),
)

_MOD_CHORUS_PARAMS = (
    ParamSpec("p1", "RATE", 0, 100, 50, "", 0),
    ParamSpec("p2", "MIX", 0, 100, 50, "", 1),
    ParamSpec("p3", "TONE", 0, 100, 50, "", 2),
    ParamSpec("p4", "DEPTH", 0, 100, 50, "", 3),
)

_MOD_RINGMOD_PARAMS = (
    ParamSpec("p1", "RATE", 0, 100, 50, "", 0),
    ParamSpec("p2", "MIX", 0, 100, 50, "", 1),
    ParamSpec("p3", "TONE", 0, 100, 50, "", 2),
)

_MOD_FILTER_PARAMS = (
    ParamSpec("p1", "RATE", 0, 100, 50, "", 0),
    ParamSpec("p2", "MIX", 0, 100, 50, "", 1),
    ParamSpec("p3", "Q", 0, 100, 50, "", 2),
)

_MOD_PITCH_PARAMS = (
    ParamSpec("p1", "PITCH", 0, 24, 12, "st", 0, display_offset=-12),
    ParamSpec("p2", "MIX", 0, 100, 50, "", 1),
    ParamSpec("p3", "TONE", 0, 100, 50, "", 2),
)

_MOD_DETUNE_PARAMS = (
    ParamSpec("p1", "PITCH", 0, 100, 50, "", 0),
    ParamSpec("p2", "MIX", 0, 100, 50, "", 1),
    ParamSpec("p3", "TONE", 0, 100, 50, "", 2),
)

_MOD_SLOWGEAR_PARAMS = (
    ParamSpec("p1", "RISE", 0, 100, 50, "", 0),
    ParamSpec("p2", "LEVEL", 0, 100, 50, "", 1),
)

_MOD_LOFI_PARAMS = (
    ParamSpec("p1", "SAMPLE", 0, 100, 50, "", 0),
    ParamSpec("p2", "MIX", 0, 100, 50, "", 1),
    ParamSpec("p3", "BIT", 0, 100, 50, "", 2),
)

DELAY_SUBDIVISIONS: tuple[str, ...] = (
    "OFF",
    "1/4",
    "1/4T",
    "1/4D",
    "1/8",
    "1/8T",
    "1/8D",
    "1/16",
    "1/16T",
    "1/16D",
)

_DELAY_STD_PARAMS = (
    ParamSpec("p1", "LEVEL", 0, 100, 35, "", 0),
    ParamSpec("p2", "F.BACK", 0, 100, 35, "", 1),
    ParamSpec("delay_time_a", "TIME", 40, 2500, 480, "ms", 13),
    ParamSpec("p4", "SUB", 0, 9, 1, "", 3, options=DELAY_SUBDIVISIONS),
)

_DELAY_DUAL_PARAMS = (
    ParamSpec("p1", "LEVEL", 0, 100, 35, "", 0),
    ParamSpec("p2", "F.BACK", 0, 100, 35, "", 1),
    ParamSpec("delay_time_a", "TIME A", 40, 2500, 480, "ms", 13),
    ParamSpec("delay_time_b", "TIME B", 40, 2500, 1000, "ms", 14),
    ParamSpec("p4", "SUB A", 0, 9, 1, "", 3, options=DELAY_SUBDIVISIONS),
    ParamSpec("p6", "SUB B", 0, 9, 1, "", 5, options=DELAY_SUBDIVISIONS),
)

_REVERB_PARAMS = (
    ParamSpec("p1", "PRE DELAY", 0, 100, 20, "", 0),
    ParamSpec("p2", "LEVEL", 0, 100, 25, "", 1),
    ParamSpec("p3", "DECAY", 0, 100, 40, "", 2),
    ParamSpec("p4", "TONE", 0, 100, 40, "", 3),
)

# ---------------------------------------------------------------------------
# 1. FX / COMP (IDs 1..8)
# ---------------------------------------------------------------------------
FX_MODELS: tuple[GearModel, ...] = (
    GearModel(1, "CRY WAH", "Dunlop Cry Baby GCB95", "Classic vocal rock wah sweep with focused midrange.", ("wah", "classic", "rock"), _WAH_PARAMS),
    GearModel(2, "535 WAH", "Dunlop Cry Baby 535Q", "Modern customizable wah with tighter Q and boostable peak.", ("wah", "modern", "solo"), _WAH_PARAMS),
    GearModel(3, "AUTO WAH", "Mooer @Wah", "LFO-driven automatic wah sweep for funk and synth textures.", ("wah", "funk", "auto"), _AUTOWAH_PARAMS),
    GearModel(4, "TALK WAH AH", "Mooer Redkid (AH vowel)", "Vocal formant filter producing expressive 'AH' talk-box vowel.", ("wah", "vocal", "filter"), _WAH_PARAMS),
    GearModel(5, "TALK WAH OH", "Mooer Redkid (OH vowel)", "Vocal formant filter producing rounded 'OH' talk-box vowel.", ("wah", "vocal", "filter"), _WAH_PARAMS),
    GearModel(6, "TOUCH WAH", "Mooer Envelope Optical", "Pick-dynamics sensitive envelope filter for funky quack.", ("wah", "funk", "envelope"), _TOUCHWAH_PARAMS),
    GearModel(7, "YELLOW COMP", "Diamond CPR-1 Optical Compressor", "Warm, transparent optical compression with subtle tilt EQ.", ("compressor", "clean", "transparent"), _COMP_PARAMS),
    GearModel(8, "BLUE COMP", "Boss CS-2 Compression Sustainer", "Punchy, snappy studio compression with long sustain.", ("compressor", "country", "funk", "sustain"), _COMP_PARAMS),
)

# ---------------------------------------------------------------------------
# 2. DS / OD (IDs 1..20)
# ---------------------------------------------------------------------------
DS_MODELS: tuple[GearModel, ...] = (
    GearModel(1, "TUBE DR", "B.K. Butler Tube Driver", "Smooth, creamy tube-style overdrive favored by David Gilmour & Eric Johnson.", ("overdrive", "smooth", "lead"), _DS_PARAMS),
    GearModel(2, "808", "Ibanez TS808 Tube Screamer", "Classic mid-humped green overdrive; tightens low end in front of high-gain amps.", ("overdrive", "boost", "mid-hump", "rock", "metal"), _DS_PARAMS),
    GearModel(3, "PURE BOOST", "Xotic RC Booster", "Ultra-clean transparent boost for pushing amp preamp tubes without coloring.", ("boost", "clean", "transparent"), _DS_PARAMS),
    GearModel(4, "FLEX BOOST", "Xotic AC Booster", "Warm, slightly compressed musical boost with mild breakup.", ("boost", "overdrive", "warm"), _DS_PARAMS),
    GearModel(5, "DDRIVE", "Barber Direct Drive", "British-voiced crunchy overdrive bridging Plexi and hot-rodded Marshall.", ("overdrive", "british", "crunch"), _DS_PARAMS),
    GearModel(6, "BLACKRAT", "ProCo RAT", "Gritty, aggressive distortion/fuzz-bordering bite; indie, grunge & classic rock.", ("distortion", "gritty", "rock", "grunge"), _DS_PARAMS),
    GearModel(7, "GREY FAZE", "Dunlop Fuzz Face", "Vintage silicon/germanium woolly fuzz that cleans up with guitar volume.", ("fuzz", "vintage", "hendrix", "psychedelic"), _DS_PARAMS),
    GearModel(8, "MUFFY", "Electro-Harmonix Big Muff Pi", "Thick, violin-like sustaining wall-of-sound fuzz with scooped mids.", ("fuzz", "sustain", "shoegaze", "gilmour", "smashing-pumpkins"), _DS_PARAMS),
    GearModel(9, "MTL ZONE", "Boss MT-2 Metal Zone", "Extreme chainsaw high-gain metal distortion with razor-sharp attack.", ("distortion", "metal", "high-gain"), _DS_PARAMS),
    GearModel(10, "MTL MASTER", "DigiTech Metal Master", "Heavy, saturated scooped modern metal distortion.", ("distortion", "metal", "scooped"), _DS_PARAMS),
    GearModel(11, "OBSESSIVE DIST", "Fulltone OCD", "Dynamic, amp-like crunchy overdrive/distortion with open harmonics.", ("overdrive", "distortion", "amp-like", "rock"), _DS_PARAMS),
    GearModel(12, "JIMMY OD", "Paul Cochrane Timmy OD", "Transparent, non-mid-humped overdrive preserving natural guitar chime.", ("overdrive", "transparent", "blues", "indie"), _DS_PARAMS),
    GearModel(13, "FULL DRV", "Fulltone Fulldrive 2", "Fat, open Tube-Screamer evolution with richer lows and singing sustain.", ("overdrive", "blues", "rock"), _DS_PARAMS),
    GearModel(14, "SHRED", "Marshall Shredmaster", "Dark, thick 90s British high-gain pedal (Radiohead / My Bloody Valentine).", ("distortion", "british", "90s", "alt-rock"), _DS_PARAMS),
    GearModel(15, "BEEBEE PRE", "Xotic BB Preamp", "Smooth, compressed amp-like overdrive great for fusion and singing leads.", ("overdrive", "lead", "fusion", "warm"), _DS_PARAMS),
    GearModel(16, "BEEBEE +", "Xotic BB Plus", "Higher-gain, punchier BB Preamp channel with extra harmonic saturation.", ("overdrive", "distortion", "lead"), _DS_PARAMS),
    GearModel(17, "RIET", "Suhr Riot", "Tight, responsive modern high-gain Marshall-in-a-box distortion.", ("distortion", "modern", "hard-rock", "lead"), _DS_PARAMS),
    GearModel(18, "TIGHT DS", "Amptweaker TightRock", "Ultra-tight, chug-ready modern rock & metal distortion.", ("distortion", "tight", "metal", "hard-rock"), _DS_PARAMS),
    GearModel(19, "FULL DS", "Fulltone GT-500", "Aggressive, edgy FET distortion with strong high-mid bite.", ("distortion", "fet", "rock"), _DS_PARAMS),
    GearModel(20, "GOLD CLON", "Klon Centaur", "Legendary transparent overdrive/boost with magical upper-mid clarity and sparkle.", ("overdrive", "boost", "klon", "blues", "classic"), _DS_PARAMS),
)

# ---------------------------------------------------------------------------
# 3. AMP (IDs 1..55 Stock + 56..65 User AMP 1..10 — EXACT GE200 V2.0.x order)
# ---------------------------------------------------------------------------
AMP_MODELS: tuple[GearModel, ...] = (
    GearModel(1, "65 US DX", "Fender '65 Deluxe Reverb", "Glassy American clean with warm natural edge-of-breakup.", ("clean", "fender", "blues", "indie"), _AMP_PARAMS),
    GearModel(2, "65 US TW", "Fender '65 Twin Reverb", "Ultra-high-headroom sparkling clean pedal platform with deep bass.", ("clean", "fender", "pedal-platform", "surf", "jazz"), _AMP_PARAMS),
    GearModel(3, "59 US BASS", "Fender '59 Bassman", "Fat, woody tweed crunch with lush midrange and touch sensitivity.", ("clean", "crunch", "tweed", "blues", "classic-rock"), _AMP_PARAMS),
    GearModel(4, "US SONIC", "Fender Super-Sonic (Burn/Vibrolux)", "Punchy modern Fender crunch with thick low-mids.", ("crunch", "fender", "rock", "blues"), _AMP_PARAMS),
    GearModel(5, "US BLUES CL", "Fender Blues Deluxe (Clean)", "Warm, rounded American clean tailored for blues and pedals.", ("clean", "fender", "blues"), _AMP_PARAMS),
    GearModel(6, "US BLUES OD", "Fender Blues Deluxe (Drive)", "Gritty tweed-flavored blues overdrive with spongy feel.", ("overdrive", "fender", "blues"), _AMP_PARAMS),
    GearModel(7, "J800", "Marshall JCM800 2203", "Iconic 80s British bark, tight upper-mid crunch for hard rock & classic metal.", ("crunch", "marshall", "hard-rock", "80s", "metal"), _AMP_PARAMS),
    GearModel(8, "J900", "Marshall JCM900", "Brighter, more saturated 90s Marshall roar great for punk, grunge & rock.", ("crunch", "high-gain", "marshall", "90s", "punk"), _AMP_PARAMS),
    GearModel(9, "PLX100", "Marshall 1959 Super Lead Plexi 100", "Legendary 60s/70s raw British stack roar (Hendrix, AC/DC, Van Halen).", ("crunch", "marshall", "plexi", "classic-rock"), _AMP_PARAMS),
    GearModel(10, "E650 CL", "ENGL Blackmore E650 (Clean)", "Crisp, articulate German hi-fi clean with tight bottom end.", ("clean", "engl", "modern"), _AMP_PARAMS),
    GearModel(11, "E650 DS", "ENGL Blackmore E650 (Lead)", "Focused, aggressive German high-gain with singing midrange.", ("high-gain", "engl", "metal", "hard-rock"), _AMP_PARAMS),
    GearModel(12, "POWERBELL CL", "ENGL Powerball E645 (Clean)", "Pristine modern metal clean channel with punchy clarity.", ("clean", "engl", "modern"), _AMP_PARAMS),
    GearModel(13, "POWERBELL DS", "ENGL Powerball E645 (Lead)", "Compressed, saturated ultra-tight German metal high-gain.", ("high-gain", "engl", "metal", "djent"), _AMP_PARAMS),
    GearModel(14, "BLACKNIGHT CL", "ENGL Blackmore/Savage Style (Clean)", "Clear, bright European clean channel.", ("clean", "engl"), _AMP_PARAMS),
    GearModel(15, "BLACKNIGHT DS", "ENGL Blackmore/Savage Style (Lead)", "Searing high-gain rhythm and lead tone with strong presence.", ("high-gain", "engl", "metal"), _AMP_PARAMS),
    GearModel(16, "MARKIII CL", "Mesa/Boogie Mark III (Clean)", "Warm, glassy California clean with rich harmonic body.", ("clean", "mesa", "california"), _AMP_PARAMS),
    GearModel(17, "MARKIII DS", "Mesa/Boogie Mark III (Lead)", "Tight, liquid thrash/prog lead & rhythm (80s Metallica, Dream Theater).", ("high-gain", "mesa", "thrash", "metallica", "prog"), _AMP_PARAMS),
    GearModel(18, "MARKV CL", "Mesa/Boogie Mark V (Clean)", "Sparkling modern California clean with wide dynamic range.", ("clean", "mesa", "prog"), _AMP_PARAMS),
    GearModel(19, "MARKV DS", "Mesa/Boogie Mark V (Extreme/IIC+)", "Razor-tight, articulate progressive metal & singing lead machine.", ("high-gain", "mesa", "prog", "metal", "lead"), _AMP_PARAMS),
    GearModel(20, "TRI REC CL", "Mesa/Boogie Triple Rectifier (Clean)", "Thick, big-bottomed clean channel with warm highs.", ("clean", "mesa", "rectifier"), _AMP_PARAMS),
    GearModel(21, "TRI REC DS", "Mesa/Boogie Triple Rectifier (Modern)", "Massive, aggressive low-end wall-of-sound for nu-metal, alt-rock & heavy riffs.", ("high-gain", "mesa", "rectifier", "metal", "alt-rock"), _AMP_PARAMS),
    GearModel(22, "ROCK VE B CL", "Orange Rockerverb 100 (Clean)", "Chiming, thick British clean with warm midrange.", ("clean", "orange", "british"), _AMP_PARAMS),
    GearModel(23, "ROCK VE B DS", "Orange Rockerverb 100 (Dirty)", "Fuzzy, dark, roaring British grind for stoner, punk & alt-rock.", ("high-gain", "crunch", "orange", "stoner", "rock"), _AMP_PARAMS),
    GearModel(24, "CITRUS 30", "Orange AD30", "Vintage-flavored crunchy Class-A British midrange growl.", ("crunch", "orange", "british", "indie"), _AMP_PARAMS),
    GearModel(25, "CITRUS 50", "Orange OR50", "Classic 70s heavy Orange roar with fat, chewy saturation.", ("crunch", "orange", "classic-rock", "stoner"), _AMP_PARAMS),
    GearModel(26, "SLOW 100 CR", "Soldano SLO-100 (Crunch)", "Muscular, articulate hot-rodded crunch with huge harmonic bloom.", ("crunch", "soldano", "hard-rock", "blues-rock"), _AMP_PARAMS),
    GearModel(27, "SLOW 100 DS", "Soldano SLO-100 (Overdrive)", "Legendary liquid, harmonically rich 80s/90s lead & heavy rock tone.", ("high-gain", "soldano", "lead", "hard-rock"), _AMP_PARAMS),
    GearModel(28, "DE.ZEE 18 JR", "Dr. Z Maz 18 Jr.", "Chimey, touch-responsive boutique EL84 clean-to-crunch.", ("clean", "crunch", "boutique", "country", "indie"), _AMP_PARAMS),
    GearModel(29, "DE.ZEE RECK", "Dr. Z Z-Wreck", "Dynamic, harmonically explosive boutique Americana clean & edge-of-breakup.", ("clean", "crunch", "boutique", "country", "rock"), _AMP_PARAMS),
    GearModel(30, "JET 100H CL", "Jet City JCA100H (Clean)", "Clear, slightly warm Soldano-designed clean channel.", ("clean", "rock"), _AMP_PARAMS),
    GearModel(31, "JET 100H OD", "Jet City JCA100H (Overdrive)", "Punchy, raw Soldano-derived rock/hard-rock overdrive.", ("crunch", "high-gain", "rock"), _AMP_PARAMS),
    GearModel(32, "JAZZ 120", "Roland JC-120 Jazz Chorus", "Ultra-clean, crisp solid-state icon (Metallica cleans, Cure, Smiths, jazz).", ("clean", "solid-state", "jazz", "80s", "post-punk"), _AMP_PARAMS),
    GearModel(33, "UK30 CL", "Vox AC30 (Normal/Clean)", "Iconic British chime and jangle with sweet EL84 shimmer.", ("clean", "vox", "british", "indie", "beatles"), _AMP_PARAMS),
    GearModel(34, "UK30 OD", "Vox AC30 (Top Boost Drive)", "Barking, glassy Class-A crunch (Brian May, U2, Radiohead).", ("crunch", "vox", "british", "classic-rock", "indie"), _AMP_PARAMS),
    GearModel(35, "HWT 103", "Hiwatt DR103", "Massive headroom, punchy, bold British clean/crunch (David Gilmour, Pete Townshend).", ("clean", "crunch", "hiwatt", "pink-floyd", "classic-rock"), _AMP_PARAMS),
    GearModel(36, "PV 5050 CL", "Peavey 5150 (Rhythm/Clean)", "Tight, slightly gritty American rock clean/crunch.", ("clean", "peavey", "rock"), _AMP_PARAMS),
    GearModel(37, "PV 5050 DS", "Peavey 5150 (Lead)", "Benchmark modern metal & hard-rock chainsaw mid-growl (Van Halen, modern metal).", ("high-gain", "peavey", "5150", "metal", "hard-rock"), _AMP_PARAMS),
    GearModel(38, "REGAL TONE CL", "Tone King Falcon (Rhythm)", "Warm vintage 50s/60s boutique American clean.", ("clean", "boutique", "vintage", "blues"), _AMP_PARAMS),
    GearModel(39, "REGAL TONE OD1", "Tone King Falcon (Tweed)", "Juicy vintage tweed breakup with sweet compression.", ("crunch", "boutique", "tweed", "blues"), _AMP_PARAMS),
    GearModel(40, "REGAL TONE OD2", "Tone King Falcon (Lead)", "Thick, singing vintage-voiced overdrive.", ("overdrive", "boutique", "lead"), _AMP_PARAMS),
    GearModel(41, "CAROL CL", "Two-Rock Coral (Clean)", "Lush, three-dimensional Dumble-inspired clean (John Mayer style).", ("clean", "two-rock", "dumble", "blues", "fusion"), _AMP_PARAMS),
    GearModel(42, "CAROL OD", "Two-Rock Coral (Overdrive)", "Smooth, vocal, harmonically sweet boutique fusion/blues lead.", ("overdrive", "two-rock", "dumble", "blues", "fusion"), _AMP_PARAMS),
    GearModel(43, "CARDEFF", "Two-Rock Cardiff", "Chimey, punchy British-voiced boutique EL84 crunch.", ("crunch", "two-rock", "boutique", "british"), _AMP_PARAMS),
    GearModel(44, "EV 5150 CL", "EVH 5150 III (Clean)", "Sparkling, modern high-headroom clean channel.", ("clean", "evh", "modern"), _AMP_PARAMS),
    GearModel(45, "EV 5050 DS", "EVH 5150 III (Blue/Red Lead)", "Ultra-tight, refined, blazing modern high-gain metal & shred.", ("high-gain", "evh", "5150", "metal", "shred"), _AMP_PARAMS),
    GearModel(46, "HT CLUB CL", "Blackstar HT Club 40 (Clean)", "Balanced boutique clean bridging American sparkle and British warmth.", ("clean", "blackstar", "modern"), _AMP_PARAMS),
    GearModel(47, "HT CLUB DS", "Blackstar HT Club 40 (Overdrive)", "Thick, punchy modern British rock/hard-rock drive.", ("crunch", "high-gain", "blackstar", "rock"), _AMP_PARAMS),
    GearModel(48, "HUGEN CL", "Diezel Hagen (Clean)", "Huge, clear, hi-fi German clean with piano-like lows.", ("clean", "diezel", "modern"), _AMP_PARAMS),
    GearModel(49, "HUGEN OD", "Diezel Hagen (Crunch)", "Tight, dark, authoritative modern rock rhythm crunch.", ("crunch", "diezel", "modern-rock", "tool"), _AMP_PARAMS),
    GearModel(50, "HUGEN DS", "Diezel Hagen (Lead/Heavy)", "Massive, articulated, punishing German modern metal & prog high-gain.", ("high-gain", "diezel", "metal", "prog"), _AMP_PARAMS),
    GearModel(51, "KOCHE OD", "Koch Powertone (Crunch)", "Dynamic, articulate European crunch with crisp attack.", ("crunch", "european", "rock"), _AMP_PARAMS),
    GearModel(52, "KOCHE DS", "Koch Powertone (Ultra Gain)", "Tight, punchy European high-gain saturation.", ("high-gain", "european", "metal", "rock"), _AMP_PARAMS),
    GearModel(53, "ACOUSTIC 1", "Acoustic Sim (Bright Dreadnought)", "Crisp acoustic guitar simulation for electric guitar.", ("acoustic", "clean"), _AMP_PARAMS),
    GearModel(54, "ACOUSTIC 2", "Acoustic Sim (Warm Jumbo)", "Full-bodied, warm acoustic guitar simulation.", ("acoustic", "clean", "warm"), _AMP_PARAMS),
    GearModel(55, "ACOUSTIC 3", "Acoustic Sim (Piezo/Studio)", "Balanced studio acoustic preamp voice.", ("acoustic", "clean", "studio"), _AMP_PARAMS),
    *(
        GearModel(
            55 + slot,
            f"AMP-{slot}",
            f"User AMP Slot {slot}",
            "Custom 3rd-party GE200 AMP / Tone Capture slot.",
            ("user-amp", "custom-amp"),
            _AMP_PARAMS,
        )
        for slot in range(1, 11)
    ),
)

# ---------------------------------------------------------------------------
# 4. CAB (IDs 1..26 Stock + 27..36 User IR 1..10 — EXACT V2.0.3 order)
# ---------------------------------------------------------------------------
CAB_MODELS: tuple[GearModel, ...] = (
    GearModel(1, "US DLX 112", "1x12 Fender '65 Deluxe Reverb", "Open-back bright 1x12 American combo cab.", ("1x12", "fender", "clean"), _CAB_PARAMS),
    GearModel(2, "US TWN 212", "2x12 Fender '65 Twin Reverb", "Wide, sparkling 2x12 clean American cab.", ("2x12", "fender", "clean"), _CAB_PARAMS),
    GearModel(3, "US BASS 410", "4x10 Fender '59 Bassman", "Punchy, woody 4x10 tweed cab.", ("4x10", "fender", "blues"), _CAB_PARAMS),
    GearModel(4, "SONIC 112", "1x12 Fender Super-Sonic", "Tight, focused 1x12 modern Fender cab.", ("1x12", "fender"), _CAB_PARAMS),
    GearModel(5, "BLUES 112", "1x12 Fender Blues Deluxe", "Warm, mid-focused 1x12 blues cab.", ("1x12", "fender", "blues"), _CAB_PARAMS),
    GearModel(6, "1960 412", "4x12 Marshall 1960A (Greenback/G12T-75)", "Classic rock & hard-rock British 4x12 slant cab.", ("4x12", "marshall", "rock"), _CAB_PARAMS),
    GearModel(7, "EAGLE P412", "4x12 ENGL Pro XXL (V30)", "Tight, punchy German V30 4x12 metal cab.", ("4x12", "engl", "v30", "metal"), _CAB_PARAMS),
    GearModel(8, "EAGLE S412", "4x12 ENGL Standard XXL", "Slightly brighter, aggressive German 4x12 cab.", ("4x12", "engl", "metal"), _CAB_PARAMS),
    GearModel(9, "MARK 112", "1x12 Mesa/Boogie Mark", "Focused, mid-heavy 1x12 compact combo cab.", ("1x12", "mesa", "lead"), _CAB_PARAMS),
    GearModel(10, "REC 412", "4x12 Mesa/Boogie Rectifier Oversized (V30)", "Deep, authoritative industry-standard V30 rock & metal 4x12.", ("4x12", "mesa", "v30", "metal", "rock"), _CAB_PARAMS),
    GearModel(11, "CITRUS 412", "4x12 Orange PPC412 (V30)", "Dark, thick, woody British V30 4x12 cab.", ("4x12", "orange", "v30", "rock"), _CAB_PARAMS),
    GearModel(12, "CITRUS 212", "2x12 Orange PPC212 (V30)", "Punchy, tight closed-back 2x12 V30 cab.", ("2x12", "orange", "v30"), _CAB_PARAMS),
    GearModel(13, "SLOW 412", "4x12 Soldano SLO 412", "Smooth, balanced 4x12 great for singing leads & 80s/90s rock.", ("4x12", "soldano", "rock"), _CAB_PARAMS),
    GearModel(14, "DR.ZEE 112", "1x12 Dr. Z MAZ 112", "Articulate, airy boutique 1x12 cab.", ("1x12", "boutique", "clean"), _CAB_PARAMS),
    GearModel(15, "DR.ZEE 212", "2x12 Dr. Z Z-Wreck 212", "Chimey, resonant boutique 2x12 cab.", ("2x12", "boutique", "clean"), _CAB_PARAMS),
    GearModel(16, "JAZZ 212", "2x12 Roland JC-120", "Flat, crisp 2x12 clean cab for sparkling cleans & chorus.", ("2x12", "roland", "clean"), _CAB_PARAMS),
    GearModel(17, "UK 212", "2x12 Vox AC30 (Alnico Blue)", "Chimey, sweet British 2x12 with iconic upper-mid shimmer.", ("2x12", "vox", "british", "indie"), _CAB_PARAMS),
    GearModel(18, "HWT 412", "4x12 Hiwatt AP412 (Fane)", "Bold, clear, punchy classic rock 4x12 (Pink Floyd / The Who).", ("4x12", "hiwatt", "classic-rock"), _CAB_PARAMS),
    GearModel(19, "PV 5150 412", "4x12 Peavey 5150 (Sheffield)", "Raw, mid-focused metal & hard-rock 4x12.", ("4x12", "peavey", "metal"), _CAB_PARAMS),
    GearModel(20, "REGAL TONE 110", "1x10 Tone King Falcon", "Vintage boxy 1x10 American combo cab.", ("1x10", "vintage", "blues"), _CAB_PARAMS),
    GearModel(21, "TWO STONES 212", "2x12 Two-Rock", "Warm, lush, balanced boutique 2x12 for clean & blues lead.", ("2x12", "two-rock", "blues"), _CAB_PARAMS),
    GearModel(22, "CARDEFF 112", "1x12 Two-Rock Cardiff", "Crisp British-style boutique 1x12.", ("1x12", "two-rock", "british"), _CAB_PARAMS),
    GearModel(23, "EV 5050 412", "4x12 EVH 5150 III", "Tight, focused modern rock & metal 4x12.", ("4x12", "evh", "metal", "rock"), _CAB_PARAMS),
    GearModel(24, "HT 412", "4x12 Blackstar HTV 412", "Smooth modern British 4x12 cab.", ("4x12", "blackstar", "rock"), _CAB_PARAMS),
    GearModel(25, "GAS STATION 412", "4x12 Diezel 412 (V30/K100)", "Massive, clear modern prog/metal 4x12.", ("4x12", "diezel", "metal"), _CAB_PARAMS),
    GearModel(26, "ACOUSTIC112", "Acoustic Body Resonance IR", "Full-range acoustic guitar body IR.", ("acoustic",), _CAB_PARAMS),
    *(
        GearModel(26 + slot, f"IR-{slot}", f"User IR Slot {slot}", "Custom 3rd-party Impulse Response slot on GE200.", ("user-ir", "ir"), _USER_IR_PARAMS)
        for slot in range(1, 11)
    ),
)

# ---------------------------------------------------------------------------
# 5. NS GATE (IDs 1..3)
# ---------------------------------------------------------------------------
NS_MODELS: tuple[GearModel, ...] = (
    GearModel(1, "NOISE KILLER", "ISP Decimator", "Fast, natural hard/soft noise gate ideal for high-gain metal.", ("gate", "metal", "tight"), _NS_PARAMS),
    GearModel(2, "INTEL REDUCER", "Mooer Intelligent Noise Reduction", "Smooth spectral noise reduction preserving clean sustain.", ("gate", "clean", "smooth"), _NS_PARAMS),
    GearModel(3, "NOISE GATE", "Mooer Digital Noise Gate", "Classic threshold noise gate for hum and hiss suppression.", ("gate", "classic"), _NS_PARAMS),
)

# ---------------------------------------------------------------------------
# 6. EQ (IDs 1..4)
# ---------------------------------------------------------------------------
EQ_MODELS: tuple[GearModel, ...] = (
    GearModel(1, "MOOER G", "5-Band Guitar Graphic EQ (100Hz–4kHz)", "Classic 5-band guitar tone shaper (great for Mesa V-curve or solo mid-boost).", ("eq", "graphic", "guitar"), _EQ_MOOER_G_PARAMS),
    GearModel(2, "MOOER HM", "5-Band Wide/Bass Graphic EQ (80Hz–6.6kHz)", "Extended lows & presence shelf for drop-tuned guitars or bass.", ("eq", "graphic", "wide", "drop-tune"), _EQ_MOOER_HM_PARAMS),
    GearModel(3, "MOOER G-6", "6-Band Guitar Graphic EQ (100Hz–3.2kHz)", "Finer midrange control across 6 octaves (MXR 6-band style).", ("eq", "graphic", "midrange"), _EQ_MOOER_G6_PARAMS),
    GearModel(4, "CUSTOM EQ", "3-Band Parametric EQ", "Sweepable Low/Mid/High frequencies (60Hz–18kHz) with ±12dB surgical cuts/boosts.", ("eq", "parametric", "surgical"), _EQ_CUSTOM_PARAMS),
)

# ---------------------------------------------------------------------------
# 7. MOD (IDs 1..20 — EXACT V2.0.3 order)
# ---------------------------------------------------------------------------
MOD_MODELS: tuple[GearModel, ...] = (
    GearModel(1, "PHASER", "MXR Phase 90 / Mooer Ninety Orange", "Warm, swirly 4-stage analog phaser (Van Halen, Gilmour).", ("phaser", "classic", "rock"), _MOD_RATE_LVL_DEPTH),
    GearModel(2, "STEP PHASER", "Step/Sample-Hold Phaser", "Rhythmic stepped phase sweeps for electronic and experimental textures.", ("phaser", "experimental"), _MOD_RATE_LVL_DEPTH),
    GearModel(3, "FAT PHASER", "Deep Multi-Stage Phaser", "Thick, chewy low-end phaser sweep.", ("phaser", "deep"), _MOD_RATE_LVL_DEPTH),
    GearModel(4, "FLANGER", "EHX Electric Mistress / Mooer E-Lady", "Lush, jet-like analog flanger (Gilmour, Andy Summers).", ("flanger", "classic", "80s"), _MOD_FLANGER_PARAMS),
    GearModel(5, "JET-FLANGER", "High-Resonance Jet Flanger", "Aggressive metallic jet-plane sweep for heavy rock & solos.", ("flanger", "jet", "rock"), _MOD_FLANGER_PARAMS),
    GearModel(6, "TREMOLO", "Demeter Tremulator", "Warm optical amp-style volume pulsing.", ("tremolo", "vintage", "surf", "blues"), _MOD_RATE_LVL_DEPTH),
    GearModel(7, "STUTTER", "Square-Wave Killswitch Tremolo", "Hard rhythmic helicopter chop effect.", ("tremolo", "chop", "experimental"), _MOD_RATE_LVL_DEPTH),
    GearModel(8, "VIBRATO", "Boss VB-2 / Mooer Varimolo", "True pitch vibrato for dreamy, warbly indie and vintage tones.", ("vibrato", "indie", "vintage"), _MOD_RATE_LVL_DEPTH),
    GearModel(9, "PITCH SHIFT", "Boss PS-5 Polyphonic Pitch Shifter", "Polyphonic pitch shifting (-12 to +12 semitones) for octaves & drop tuning.", ("pitch", "octave", "poly"), _MOD_PITCH_PARAMS),
    GearModel(10, "DETUNE", "Micro-Pitch Stereo Detune", "Thick 80s Van Halen / Petrucci chorus-like doubling without LFO wobble.", ("detune", "80s", "wide", "lead"), _MOD_DETUNE_PARAMS),
    GearModel(11, "ROTARY", "Leslie Rotating Speaker", "Swirling Hammond/Leslie horn & drum modulation (SRV, Beatles, Gilmour).", ("rotary", "leslie", "classic"), _MOD_RATE_LVL_DEPTH),
    GearModel(12, "ANA-CHORUS", "Boss CE-2 Analog Chorus", "Warm, lush 80s analog chorus (Nirvana, Metallica cleans, Police).", ("chorus", "analog", "80s", "90s", "clean"), _MOD_CHORUS_PARAMS),
    GearModel(13, "TRI-CHORUS", "Dytronics / Mooer Tri-Chorus", "Huge, liquid 3-voice rack chorus for shimmering cleans & leads.", ("chorus", "rack", "ambient", "clean"), _MOD_CHORUS_PARAMS),
    GearModel(14, "RING MOD", "Moog MF-102 Ring Modulator", "Metallic bell-like sideband synthesis for experimental passages.", ("ring-mod", "experimental"), _MOD_RINGMOD_PARAMS),
    GearModel(15, "Q-FILTER", "Fixed Cocked-Wah Filter", "Static resonant midrange filter (Michael Schenker, Mark Knopfler 'Money for Nothing').", ("filter", "cocked-wah"), _MOD_FILTER_PARAMS),
    GearModel(16, "HIGH PASS", "Static High-Pass Filter", "Cuts muddy sub-lows for radio/lo-fi effects or tight mixes.", ("filter", "lofi"), _MOD_FILTER_PARAMS),
    GearModel(17, "LOW PASS", "Static Low-Pass Filter", "Rolls off highs for warm underwater or synth-like pad tones.", ("filter", "warm"), _MOD_FILTER_PARAMS),
    GearModel(18, "SLOW GEAR", "Boss SG-1 Slow Gear", "Automatic volume-swell violin effect.", ("swell", "ambient", "violin"), _MOD_SLOWGEAR_PARAMS),
    GearModel(19, "LOFI", "Mooer LoFi Machine", "Bit-crusher & sample-rate reducer for retro gritty textures.", ("lofi", "bitcrush", "experimental"), _MOD_LOFI_PARAMS),
    GearModel(20, "MONO PITCH", "V2.0 Monophonic Pitch Shifter", "Fast-tracking monophonic pitch shifter for single-note octaves & bass lines.", ("pitch", "mono", "octave"), _MOD_PITCH_PARAMS),
)

# ---------------------------------------------------------------------------
# 8. DELAY (IDs 1..8 — EXACT V2.0.3 order)
# ---------------------------------------------------------------------------
DELAY_MODELS: tuple[GearModel, ...] = (
    GearModel(1, "DIGITAL", "Boss DD-2 / Clean Digital Delay", "Pristine, exact repeats for rhythmic dotted-eighth & crisp solos.", ("delay", "digital", "clean", "u2"), _DELAY_STD_PARAMS),
    GearModel(2, "ANALOG", "Boss DM-2 Bucket-Brigade Delay", "Warm, dark, gently degrading repeats that sit behind your playing.", ("delay", "analog", "warm", "lead"), _DELAY_STD_PARAMS),
    GearModel(3, "REAL", "Natural Acoustic Echo", "Organic, room-blended natural delay repeats.", ("delay", "natural", "ambient"), _DELAY_STD_PARAMS),
    GearModel(4, "TAPE", "Roland RE-201 / Echoplex Tape Echo", "Lush, slightly saturated vintage tape repeats (Gilmour, Page, Van Halen).", ("delay", "tape", "vintage", "classic-rock"), _DELAY_STD_PARAMS),
    GearModel(5, "REVERSE", "Reverse Delay", "Backwards psychedelic repeats for ambient soundscapes.", ("delay", "reverse", "psychedelic", "ambient"), _DELAY_STD_PARAMS),
    GearModel(6, "PINGPONG", "Stereo Ping-Pong Delay", "Alternating Left/Right stereo repeats for huge spatial width.", ("delay", "stereo", "wide"), _DELAY_STD_PARAMS),
    GearModel(7, "DYNAMIC", "TC Electronic 2290 Dynamic Delay", "Ducks repeats while you play and swells in pauses — ultra clean for fast solos.", ("delay", "ducking", "lead", "studio"), _DELAY_STD_PARAMS),
    GearModel(8, "DUAL DELAY", "Dual Independent Stereo Delay", "Two independent delay lines (Time A & Time B) for lush layered rhythms.", ("delay", "dual", "stereo", "ambient"), _DELAY_DUAL_PARAMS),
)

# ---------------------------------------------------------------------------
# 9. REVERB (IDs 1..7 — EXACT V2.0.3 order)
# ---------------------------------------------------------------------------
REVERB_MODELS: tuple[GearModel, ...] = (
    GearModel(1, "ROOM", "Small Studio Room", "Natural tight acoustic space that brings direct tones to life.", ("reverb", "room", "natural"), _REVERB_PARAMS),
    GearModel(2, "HALL", "Concert Hall Reverb", "Lush, wide, smooth decay for ballads, cleans, and soaring solos.", ("reverb", "hall", "lead", "clean"), _REVERB_PARAMS),
    GearModel(3, "CHURCH", "Cathedral Reverb", "Enormous, ethereal ambient tail for worship, shoegaze, and post-rock.", ("reverb", "church", "ambient", "shoegaze"), _REVERB_PARAMS),
    GearModel(4, "PLATE", "EMT 140 Studio Plate", "Dense, bright classic recording-studio sheen (60s/70s/80s records).", ("reverb", "plate", "studio", "classic-rock"), _REVERB_PARAMS),
    GearModel(5, "SPRING", "Fender Spring Tank", "Drippy, splashy vintage combo amp spring reverb (surf, blues, indie).", ("reverb", "spring", "vintage", "blues", "surf"), _REVERB_PARAMS),
    GearModel(6, "MOD", "Modulated Shimmer/Chorus Reverb", "Dreamy, subtly swirling ambient reverb.", ("reverb", "modulated", "ambient"), _REVERB_PARAMS),
    GearModel(7, "CAVE", "Deep Atmospheric Cave", "Dark, cavernous echoic space for atmospheric swells.", ("reverb", "cave", "ambient", "dark"), _REVERB_PARAMS),
)

MODELS_BY_BLOCK: dict[str, tuple[GearModel, ...]] = {
    "fx": FX_MODELS,
    "ds": DS_MODELS,
    "amp": AMP_MODELS,
    "cab": CAB_MODELS,
    "ns": NS_MODELS,
    "eq": EQ_MODELS,
    "mod": MOD_MODELS,
    "delay": DELAY_MODELS,
    "reverb": REVERB_MODELS,
}

# EXP parameter labels per module (0..8) matching Mooer Studio V2.0.3
EXP_TARGETS: dict[int, tuple[str, tuple[str, ...]]] = {
    0: ("FX/COMP", ("POSITION", "Q", "PEAK", "LEVEL", "RATE", "RANGE")),
    1: ("DS/OD", ("VOLUME", "TONE", "GAIN")),
    2: ("AMP", ("GAIN", "BASS", "MID", "TREBLE", "PRES", "MST")),
    3: ("CAB", ("CENTER", "DISTANCE")),
    4: ("NS", ("ATTACK", "RELEASE", "THRES")),
    5: ("EQ", ("BAND 1", "BAND 2", "BAND 3", "BAND 4", "BAND 5", "BAND 6")),
    6: ("MOD", ("RATE", "DEPTH", "TONE", "MIX", "PITCH")),
    7: ("DELAY", ("LEVEL", "F.BACK", "TIME", "TIME A", "TIME B")),
    8: ("REVERB", ("PRE DELAY", "LEVEL", "DECAY", "TONE")),
}


def get_model(block_key: str, model_id: int) -> GearModel | None:
    models = MODELS_BY_BLOCK.get(block_key, ())
    for m in models:
        if m.id == model_id:
            return m
    return None


def search_catalog(query: str, block_key: str | None = None) -> list[dict[str, Any]]:
    """Search GE200 models by code, real-world prototype, character, or tags."""
    q = query.strip().lower()
    results: list[dict[str, Any]] = []
    keys = [block_key] if block_key and block_key in MODELS_BY_BLOCK else list(MODELS_BY_BLOCK.keys())
    for bk in keys:
        for m in MODELS_BY_BLOCK[bk]:
            haystack = " ".join([m.code, m.prototype, m.character, " ".join(m.tags)]).lower()
            if not q or all(tok in haystack for tok in q.split()):
                results.append(
                    {
                        "block": bk,
                        "id": m.id,
                        "code": m.code,
                        "prototype": m.prototype,
                        "character": m.character,
                        "tags": list(m.tags),
                    }
                )
    return results


def export_catalog_dict() -> dict[str, Any]:
    """Serialize full GE200 V2.0.3 catalog for UI and MCP clients."""
    return {
        "firmware": "V2.0.3",
        "blocks": [
            {
                "id": b.id,
                "key": b.key,
                "label": b.label,
                "exp_module_id": b.exp_module_id,
                "color": b.color,
            }
            for b in BLOCK_DEFS
        ],
        "models": {
            bk: [
                {
                    "id": m.id,
                    "code": m.code,
                    "prototype": m.prototype,
                    "character": m.character,
                    "tags": list(m.tags),
                    "params": [asdict(p) for p in m.params],
                }
                for m in models
            ]
            for bk, models in MODELS_BY_BLOCK.items()
        },
        "cab_mics": list(CAB_MICS),
        "cab_tubes": list(CAB_TUBES),
        "delay_subdivisions": list(DELAY_SUBDIVISIONS),
        "exp_targets": {
            str(k): {"module": v[0], "params": list(v[1])}
            for k, v in EXP_TARGETS.items()
        },
    }
